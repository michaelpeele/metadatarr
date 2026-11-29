import re
from typing import Any, Dict, List, Optional

import httpx

from app.services.providers.base import BaseProvider

ANILIST_BASE_URL = "https://graphql.anilist.co"

_TAG_RE = re.compile(r"<[^>]+>")

_SEARCH_QUERY = """
query ($search: String, $type: MediaType, $page: Int, $perPage: Int) {
  Page(page: $page, perPage: $perPage) {
    media(search: $search, type: $type) {
      id
      idMal
      title {
        english
        romaji
        native
      }
      description
      format
      status
      startDate {
        year
        month
        day
      }
      seasonYear
      coverImage {
        extraLarge
        large
      }
      bannerImage
      averageScore
      popularity
      genres
      episodes
      duration
      siteUrl
    }
  }
}
"""

_MEDIA_QUERY = """
query ($id: Int) {
  Media(id: $id) {
    id
    idMal
    title {
      english
      romaji
      native
    }
    description
    format
    status
    startDate {
      year
      month
      day
    }
    seasonYear
    coverImage {
      extraLarge
      large
    }
    bannerImage
    averageScore
    popularity
    genres
    episodes
    duration
    siteUrl
    countryOfOrigin
    studios {
      nodes {
        name
      }
    }
  }
}
"""


def _first(payload: Dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in payload and payload[key] is not None:
            return payload[key]
    return None


def _as_int(value: Any, default: int = 0) -> int:
    if value is None or value == "":
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value: Any, default: float = 0.0) -> float:
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, dict):
        return _as_text(_first(value, "name", "value", "text"))
    return str(value)


def _strip_html(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = _TAG_RE.sub("", str(value)).strip()
    return text or None


def _media_type(format_value: Any) -> str:
    """Map an AniList ``format`` to the movie/tv provider contract."""
    text = _as_text(format_value).strip().upper()
    if text == "MOVIE":
        return "movie"
    return "tv"


def _year_of(item: Dict[str, Any]) -> Optional[int]:
    start = item.get("startDate")
    if isinstance(start, dict) and start.get("year") is not None:
        return _as_int(start.get("year"))
    season = item.get("seasonYear")
    if season is not None:
        return _as_int(season)
    return None


def _date_from_start(start: Any) -> Optional[str]:
    if not isinstance(start, dict):
        return None
    year = start.get("year")
    if year is None:
        return None
    month = start.get("month")
    day = start.get("day")
    if month is None:
        return f"{_as_int(year):04d}"
    if day is None:
        return f"{_as_int(year):04d}-{_as_int(month):02d}"
    return f"{_as_int(year):04d}-{_as_int(month):02d}-{_as_int(day):02d}"


def _cover(item: Dict[str, Any]) -> Optional[str]:
    cover = item.get("coverImage")
    if not isinstance(cover, dict):
        return None
    return _first(cover, "extraLarge", "large")


def _backdrop(item: Dict[str, Any]) -> Optional[str]:
    return _as_text(item.get("bannerImage")) or None


def _title(item: Dict[str, Any]) -> str:
    title = item.get("title")
    if isinstance(title, dict):
        return _as_text(_first(title, "english", "romaji"))
    return _as_text(title)


def _original_title(item: Dict[str, Any]) -> Optional[str]:
    title = item.get("title")
    if isinstance(title, dict):
        return _as_text(_first(title, "native", "romaji")) or None
    return None


def _vote_average(item: Dict[str, Any]) -> float:
    score = _as_float(item.get("averageScore"))
    if score <= 0:
        return 0.0
    return round(score / 10.0, 1)


class AniListProvider(BaseProvider):
    """AniList GraphQL adapter that normalizes responses to the TMDB shape."""

    provider = "anilist"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key
        self.client = httpx.AsyncClient(timeout=30.0)

    async def close(self) -> None:
        await self.client.aclose()

    def _headers(self) -> Dict[str, str]:
        headers = {"content-type": "application/json", "accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    async def _request(self, query: str, variables: Dict[str, Any]) -> Dict[str, Any]:
        response = await self.client.post(
            ANILIST_BASE_URL,
            json={"query": query, "variables": variables},
            headers=self._headers(),
        )
        response.raise_for_status()
        return response.json()

    @staticmethod
    def _has_errors(payload: Any) -> bool:
        return isinstance(payload, dict) and bool(payload.get("errors"))

    def _normalize_search_result(
        self, item: Dict[str, Any], media_type: str
    ) -> Dict[str, Any]:
        item_type = _media_type(item.get("format"))
        is_series = item_type != "movie"
        release_date = _date_from_start(item.get("startDate"))
        return {
            "id": _as_int(item.get("id")),
            "title": _title(item),
            "name": _title(item),
            "original_title": _original_title(item),
            "original_name": _original_title(item),
            "overview": _strip_html(item.get("description")),
            "release_date": None if is_series else release_date,
            "first_air_date": release_date if is_series else None,
            "poster_path": _cover(item),
            "backdrop_path": _backdrop(item),
            "vote_average": _vote_average(item),
            "vote_count": _as_int(item.get("popularity")),
            "genre_ids": [],
        }

    def _normalize_details(
        self, payload: Dict[str, Any], tmdb_id: int, media_type: str
    ) -> Dict[str, Any]:
        item_type = _media_type(payload.get("format"))
        is_series = item_type != "movie"
        release_date = _date_from_start(payload.get("startDate"))
        duration = _as_int(payload.get("duration")) or None
        genres = [
            {"name": _as_text(genre)}
            for genre in (payload.get("genres") or [])
            if _as_text(genre)
        ]
        studios = payload.get("studios")
        companies: List[Dict[str, Any]] = []
        if isinstance(studios, dict):
            for node in studios.get("nodes") or []:
                name = _as_text(node.get("name")) if isinstance(node, dict) else ""
                if name:
                    companies.append({"name": name})
        countries: List[Dict[str, Any]] = []
        country = _as_text(payload.get("countryOfOrigin"))
        if country:
            countries.append({"name": country})
        external_ids: Dict[str, Any] = {"ANILIST": _as_int(payload.get("id"))}
        id_mal = payload.get("idMal")
        if id_mal is not None:
            external_ids["MAL"] = id_mal

        return {
            "tmdb_id": tmdb_id,
            "provider": self.provider,
            "title": _title(payload),
            "original_title": _original_title(payload),
            "overview": _strip_html(payload.get("description")),
            "release_date": None if is_series else release_date,
            "first_air_date": release_date if is_series else None,
            "poster_path": _cover(payload),
            "backdrop_path": _backdrop(payload),
            "vote_average": _vote_average(payload),
            "vote_count": _as_int(payload.get("popularity")),
            "genres": genres,
            "runtime": None if is_series else duration,
            "episode_run_time": [duration] if is_series and duration is not None else [],
            "number_of_seasons": None,
            "number_of_episodes": _as_int(payload.get("episodes")) or None,
            "status": _as_text(payload.get("status")) or None,
            "tagline": None,
            "homepage": _as_text(payload.get("siteUrl")) or None,
            "production_companies": companies,
            "production_countries": countries,
            "spoken_languages": [],
            "external_ids": external_ids,
            "credits": {},
            "videos": {},
            "keywords": {},
        }

    async def search(
        self, query: str, media_type: str, year: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Search AniList for anime and return TMDB-shaped candidates."""
        payload = await self._request(
            _SEARCH_QUERY,
            {"search": query, "type": "ANIME", "page": 1, "perPage": 25},
        )
        if self._has_errors(payload):
            return []
        page = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(page, dict):
            return []
        media = page.get("Page")
        items = media.get("media") if isinstance(media, dict) else None
        if not isinstance(items, (list, tuple)):
            return []

        results: List[Dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            if _media_type(item.get("format")) != (
                "movie" if media_type == "movie" else "tv"
            ):
                continue
            if year and _year_of(item) != year:
                continue
            results.append(self._normalize_search_result(item, media_type))
        return results

    async def get_details(self, tmdb_id: int, media_type: str) -> Dict[str, Any]:
        """Get normalized AniList detail metadata for an anime."""
        payload = await self._request(_MEDIA_QUERY, {"id": tmdb_id})
        media = payload.get("data") if isinstance(payload, dict) else None
        item = media.get("Media") if isinstance(media, dict) else None
        if not isinstance(item, dict) or self._has_errors(payload):
            item = {}
        details = self._normalize_details(item, tmdb_id, media_type)
        details["images"] = await self.get_images(tmdb_id, media_type)
        return details

    async def get_images(self, tmdb_id: int, media_type: str) -> Dict[str, Any]:
        """Get AniList artwork reusing the single Media query."""
        payload = await self._request(_MEDIA_QUERY, {"id": tmdb_id})
        media = payload.get("data") if isinstance(payload, dict) else None
        item = media.get("Media") if isinstance(media, dict) else None
        if not isinstance(item, dict) or self._has_errors(payload):
            item = {}

        images: Dict[str, List[Dict[str, str]]] = {
            "posters": [],
            "backdrops": [],
            "logos": [],
        }
        poster = _cover(item)
        if poster:
            images["posters"].append({"file_path": poster})
        banner = _backdrop(item)
        if banner:
            images["backdrops"].append({"file_path": banner})
        return images