import hashlib
from datetime import datetime
from typing import Any, Dict, List, Optional

import httpx

from app.services.providers.base import BaseProvider

OMDB_BASE_URL = "https://www.omdbapi.com/"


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


def _as_date(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value)
    if len(text) == 4 and text.isdigit():
        return f"{text}-01-01"
    return text


def _poster_url(value: Any) -> Optional[str]:
    """Return an absolute poster URL, treating ``N/A`` and blanks as absent."""
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.upper() == "N/A":
        return None
    if text.startswith(("http://", "https://")):
        return text
    return None


def _normalize_imdb_id(value: Any) -> int:
    """Normalize an ``imdbID`` to a deterministic integer, even for odd values."""
    text = _as_text(value).strip()
    digits = "".join(character for character in text if character.isdigit())
    if digits:
        return int(digits)
    digest = int(hashlib.sha256(text.encode()).hexdigest()[:12], 16)
    return digest % (2**31 - 1) or 1


def _imdb_id_for(tmdb_id: int) -> str:
    """Build the ``i=`` lookup value so the mapping round-trips for real IDs."""
    return f"tt{tmdb_id}"


def _genres_from_text(value: Any) -> List[Dict[str, Any]]:
    text = _as_text(value).strip()
    if not text or text.upper() == "N/A":
        return []
    return [{"name": part.strip()} for part in text.split(",") if part.strip()]


def _names_from_text(value: Any) -> List[Dict[str, Any]]:
    text = _as_text(value).strip()
    if not text or text.upper() == "N/A":
        return []
    return [{"name": part.strip()} for part in text.split(",") if part.strip()]


def _parse_runtime(value: Any) -> Optional[int]:
    """Parse a ``"120 min"`` runtime into minutes."""
    text = _as_text(value).strip()
    if not text or text.upper() == "N/A":
        return None
    digits = "".join(character for character in text if character.isdigit())
    if not digits:
        return None
    return int(digits)


def _parse_votes(value: Any) -> int:
    text = _as_text(value).strip()
    if not text or text.upper() == "N/A":
        return 0
    return _as_int(text.replace(",", ""))


def _parse_rating(value: Any) -> float:
    text = _as_text(value).strip()
    if not text or text.upper() == "N/A":
        return 0.0
    return _as_float(text)


def _parse_released(value: Any) -> Optional[str]:
    text = _as_text(value).strip()
    if not text or text.upper() == "N/A":
        return None
    try:
        return datetime.strptime(text, "%d %b %Y").strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return None


def _year_matches(value: Any, year: Optional[int]) -> bool:
    """Keep items whose ``Year`` is a matching single year, a range, or unknown."""
    if not year:
        return True
    text = _as_text(value).strip()
    if len(text) == 4 and text.isdigit():
        return int(text) == year
    return True


def _is_error_payload(payload: Any) -> bool:
    if not isinstance(payload, dict):
        return True
    if _as_text(payload.get("Response")).strip().lower() == "false":
        return True
    return "Error" in payload


class OMDBProvider(BaseProvider):
    """OMDb adapter that normalizes responses to the TMDB provider shape."""

    provider = "omdb"

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.client = httpx.AsyncClient(timeout=30.0)

    async def close(self) -> None:
        await self.client.aclose()

    @staticmethod
    def _media_key(media_type: str) -> str:
        return "series" if media_type in ("tv", "series", "show") else "movie"

    @staticmethod
    def _safe_request(params: Dict[str, Any]) -> httpx.Request:
        """Rebuild the request without the ``apikey`` query parameter."""
        safe_params = {
            key: value for key, value in params.items() if key != "apikey"
        }
        return httpx.Request("GET", OMDB_BASE_URL, params=safe_params)

    async def _request(self, params: Dict[str, Any]) -> httpx.Response:
        response = await self.client.get(OMDB_BASE_URL, params=params)
        if response.is_error:
            raise httpx.HTTPStatusError(
                f"OMDb request failed with status {response.status_code}",
                request=self._safe_request(params),
                response=response,
            )
        return response

    def _normalize_search_result(
        self, item: Dict[str, Any], media_type: str
    ) -> Dict[str, Any]:
        is_series = self._media_key(media_type) == "series"
        title = _as_text(_first(item, "Title", "title", "name"))
        release_date = _as_date(_first(item, "Year", "year"))
        return {
            "id": _normalize_imdb_id(_first(item, "imdbID", "imdbId", "id")),
            "title": title,
            "name": title,
            "original_title": None,
            "original_name": None,
            "overview": None,
            "release_date": None if is_series else release_date,
            "first_air_date": release_date if is_series else None,
            "poster_path": _poster_url(_first(item, "Poster", "poster")),
            "backdrop_path": None,
            "vote_average": 0.0,
            "vote_count": 0,
            "genre_ids": [],
        }

    def _normalize_details(
        self, payload: Dict[str, Any], tmdb_id: int, media_type: str
    ) -> Dict[str, Any]:
        is_series = self._media_key(media_type) == "series"
        title = _as_text(_first(payload, "Title", "title", "name"))
        overview = _as_text(_first(payload, "Plot", "plot", "overview"))
        runtime = _parse_runtime(_first(payload, "Runtime", "runtime"))
        released = _parse_released(_first(payload, "Released", "released")) or _as_date(
            _first(payload, "Year", "year")
        )
        imdb_id = _as_text(_first(payload, "imdbID", "imdbId"))
        seasons = _as_int(_first(payload, "totalSeasons", "seasons")) or None

        return {
            "tmdb_id": tmdb_id,
            "provider": self.provider,
            "title": title,
            "original_title": title or None,
            "overview": overview or None,
            "release_date": None if is_series else released,
            "first_air_date": released if is_series else None,
            "poster_path": _poster_url(_first(payload, "Poster", "poster")),
            "backdrop_path": None,
            "vote_average": _parse_rating(_first(payload, "imdbRating", "rating")),
            "vote_count": _parse_votes(_first(payload, "imdbVotes", "votes")),
            "genres": _genres_from_text(_first(payload, "Genre", "genre")),
            "runtime": None if is_series else runtime,
            "episode_run_time": [runtime] if is_series and runtime is not None else [],
            "number_of_seasons": seasons,
            "number_of_episodes": None,
            "status": None,
            "tagline": None,
            "homepage": _as_text(_first(payload, "Website", "website")) or None,
            "production_companies": _names_from_text(
                _first(payload, "Production", "production")
            ),
            "production_countries": _names_from_text(
                _first(payload, "Country", "country")
            ),
            "spoken_languages": _names_from_text(
                _first(payload, "Language", "language")
            ),
            "external_ids": {"IMDB": imdb_id} if imdb_id else {},
            "credits": {"cast": _names_from_text(_first(payload, "Actors", "actors"))},
            "videos": {},
            "keywords": {},
        }

    async def search(
        self, query: str, media_type: str, year: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Search OMDb for movies or series and return TMDB-shaped candidates."""
        params: Dict[str, Any] = {
            "apikey": self.api_key,
            "s": query,
            "type": "series" if self._media_key(media_type) == "series" else "movie",
            "page": 1,
        }
        if year:
            params["y"] = year

        response = await self._request(params)
        payload = response.json()
        if _is_error_payload(payload):
            return []
        items = payload.get("Search")
        if not isinstance(items, (list, tuple)):
            return []
        return [
            self._normalize_search_result(item, media_type)
            for item in items
            if isinstance(item, dict) and _year_matches(item.get("Year"), year)
        ]

    async def get_details(self, tmdb_id: int, media_type: str) -> Dict[str, Any]:
        """Get normalized OMDb detail metadata for a movie or series."""
        params: Dict[str, Any] = {
            "apikey": self.api_key,
            "i": _imdb_id_for(tmdb_id),
            "plot": "full",
        }
        response = await self._request(params)
        payload = response.json()
        if _is_error_payload(payload):
            payload = {}
        details = self._normalize_details(payload, tmdb_id, media_type)
        details["images"] = await self.get_images(tmdb_id, media_type)
        return details

    async def get_images(self, tmdb_id: int, media_type: str) -> Dict[str, Any]:
        """Get OMDb artwork; OMDb exposes posters only."""
        params: Dict[str, Any] = {
            "apikey": self.api_key,
            "i": _imdb_id_for(tmdb_id),
        }
        response = await self._request(params)
        payload = response.json()
        poster = None if _is_error_payload(payload) else _poster_url(
            _first(payload, "Poster", "poster")
        )

        images: Dict[str, List[Dict[str, str]]] = {
            "posters": [],
            "backdrops": [],
            "logos": [],
        }
        if poster:
            images["posters"].append({"file_path": poster})
        return images