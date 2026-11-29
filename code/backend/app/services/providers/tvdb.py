import httpx
from typing import Any, Dict, List, Optional

from app.services.providers.base import BaseProvider

TVDB_BASE_URL = "https://api4.thetvdb.com/v4"
TVDB_IMAGE_BASE_URL = "https://artworks.thetvdb.com"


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


def _image_url(value: Any) -> Optional[str]:
    if not value:
        return None
    text = str(value)
    if text.startswith(("http://", "https://")):
        return text
    if text.startswith("//"):
        return f"https:{text}"
    if text.startswith("/"):
        return f"{TVDB_IMAGE_BASE_URL}{text}"
    return f"{TVDB_IMAGE_BASE_URL}/{text}"


def _payload_data(payload: Any) -> Any:
    """Unwrap the TVDB v4 ``data`` envelope when present."""
    if not isinstance(payload, dict):
        return payload
    if "data" in payload:
        return payload["data"]
    return payload


def _genre_ids(value: Any) -> List[int]:
    result: List[int] = []
    if not isinstance(value, (list, tuple)):
        return result
    for entry in value:
        candidate = _first(entry, "id", "genre_id") if isinstance(entry, dict) else entry
        if candidate is None:
            continue
        try:
            result.append(int(candidate))
        except (TypeError, ValueError):
            continue
    return result


def _genres(value: Any) -> List[Dict[str, Any]]:
    result: List[Dict[str, Any]] = []
    if not isinstance(value, (list, tuple)):
        return result
    for entry in value:
        if isinstance(entry, dict):
            result.append(
                {
                    "id": _as_int(_first(entry, "id", "genre_id")),
                    "name": _as_text(_first(entry, "name", "genre", "description")),
                }
            )
        else:
            text = _as_text(entry)
            if text.isdigit():
                result.append({"id": int(text), "name": text})
            else:
                result.append({"name": text})
    return result


def _list_of_dicts(value: Any) -> List[Dict[str, Any]]:
    if isinstance(value, dict):
        return [value]
    if not isinstance(value, (list, tuple)):
        return []
    result: List[Dict[str, Any]] = []
    for entry in value:
        if isinstance(entry, dict):
            result.append(entry)
        elif entry is not None:
            result.append({"name": _as_text(entry)})
    return result


def _as_mapping(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, (list, tuple)):
        return {"results": list(value)}
    return {}


def _external_ids(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return value
    result: Dict[str, Any] = {}
    if isinstance(value, (list, tuple)):
        for entry in value:
            if not isinstance(entry, dict):
                continue
            key = _first(entry, "sourceName", "source", "name", "type")
            item_id = _first(entry, "id", "value", "externalId")
            if key is not None and item_id is not None:
                result[_as_text(key)] = item_id
    return result


def _count(value: Any, items: Any) -> Optional[int]:
    if value is not None:
        return _as_int(value)
    if isinstance(items, (list, tuple)):
        return len(items)
    return None


class TVDBProvider(BaseProvider):
    """TVDB v4 adapter that normalizes responses to the TMDB provider shape."""

    provider = "tvdb"

    def __init__(self, api_key: str, pin: Optional[str] = None):
        self.api_key = api_key
        self.pin = pin
        self.client = httpx.AsyncClient(timeout=30.0)
        self._token: Optional[str] = None

    async def close(self) -> None:
        await self.client.aclose()

    async def _login(self) -> None:
        payload: Dict[str, Any] = {"apikey": self.api_key}
        if self.pin:
            payload["pin"] = self.pin
        response = await self.client.post(
            f"{TVDB_BASE_URL}/login",
            json=payload,
            headers={"accept": "application/json"},
        )
        response.raise_for_status()
        token = _payload_data(response.json())
        token_value = token.get("token") if isinstance(token, dict) else None
        if not token_value:
            raise ValueError("TVDB login did not return a token")
        self._token = str(token_value)

    def _auth_headers(self, headers: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        result = dict(headers or {})
        result["Authorization"] = f"Bearer {self._token}"
        result["accept"] = "application/json"
        return result

    async def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        """Send an authenticated request, refreshing the token once on a 401."""
        if self._token is None:
            await self._login()
        headers = dict(kwargs.pop("headers", None) or {})
        url = f"{TVDB_BASE_URL}{path}"

        response = await self.client.request(
            method, url, headers=self._auth_headers(headers), **kwargs
        )
        if response.status_code == 401:
            await self._login()
            response = await self.client.request(
                method, url, headers=self._auth_headers(headers), **kwargs
            )
        response.raise_for_status()
        return response

    @staticmethod
    def _media_key(media_type: str) -> str:
        return "series" if media_type in ("tv", "series", "show") else "movie"

    @classmethod
    def _collection(cls, media_type: str) -> str:
        return "series" if cls._media_key(media_type) == "series" else "movies"

    def _normalize_search_result(
        self, item: Dict[str, Any], media_type: str
    ) -> Dict[str, Any]:
        is_series = self._media_key(media_type) == "series"
        title = _as_text(
            _first(item, "title", "name", "movieName", "seriesName")
        )
        original = _as_text(_first(item, "original_title", "original_name", "originalName"))
        overview = _as_text(_first(item, "overview", "description"))
        release_date = _as_date(
            _first(item, "release_date", "first_air_date", "firstAired", "aired", "year")
        )
        genre_value = _first(item, "genre_ids", "genres")

        result: Dict[str, Any] = {
            "id": _as_int(_first(item, "id", "tvdb_id", "objectID")),
            "title": title,
            "name": title,
            "original_title": original or None,
            "original_name": original or None,
            "overview": overview or None,
            "release_date": None if is_series else release_date,
            "first_air_date": release_date if is_series else None,
            "poster_path": _image_url(
                _first(item, "poster_path", "image_url", "image", "thumbnail", "thumb")
            ),
            "backdrop_path": _image_url(
                _first(item, "backdrop_path", "fanart", "background")
            ),
            "vote_average": _as_float(_first(item, "vote_average", "rating", "score")),
            "vote_count": _as_int(_first(item, "vote_count", "votes", "ratingCount")),
        }
        if genre_value is not None:
            result["genre_ids"] = _genre_ids(genre_value)
        return result

    def _normalize_details(
        self, payload: Dict[str, Any], media_type: str
    ) -> Dict[str, Any]:
        is_series = self._media_key(media_type) == "series"
        title = _as_text(_first(payload, "title", "name", "movieName", "seriesName"))
        original = _as_text(_first(payload, "original_title", "original_name", "originalName"))
        overview = _as_text(_first(payload, "overview", "description"))
        release_date = _as_date(
            _first(payload, "release_date", "first_air_date", "firstAired", "aired", "year")
        )
        runtime_value = _first(payload, "runtime", "length", "duration")
        runtime = _as_int(runtime_value) if runtime_value is not None else None
        seasons = _first(payload, "seasons")
        episodes = _first(payload, "episodes")

        return {
            "tmdb_id": _as_int(_first(payload, "id", "tvdb_id", "objectID")),
            "provider": self.provider,
            "title": title,
            "original_title": original or None,
            "overview": overview or None,
            "release_date": None if is_series else release_date,
            "first_air_date": release_date if is_series else None,
            "poster_path": _image_url(
                _first(payload, "poster_path", "image_url", "image", "thumbnail")
            ),
            "backdrop_path": _image_url(
                _first(payload, "backdrop_path", "fanart", "background")
            ),
            "vote_average": _as_float(_first(payload, "vote_average", "rating", "score")),
            "vote_count": _as_int(_first(payload, "vote_count", "votes", "ratingCount")),
            "genres": _genres(_first(payload, "genres", "genre_ids")),
            "runtime": None if is_series else runtime,
            "episode_run_time": [runtime] if is_series and runtime is not None else [],
            "number_of_seasons": _count(
                _first(payload, "number_of_seasons"), seasons
            ),
            "number_of_episodes": _count(
                _first(payload, "number_of_episodes"), episodes
            ),
            "status": _as_text(_first(payload, "status")) or None,
            "tagline": _as_text(_first(payload, "tagline", "slogan")) or None,
            "homepage": _as_text(_first(payload, "homepage", "site", "url")) or None,
            "production_companies": _list_of_dicts(
                _first(payload, "production_companies", "companies", "studios")
            ),
            "production_countries": _list_of_dicts(
                _first(payload, "production_countries", "countries")
            ),
            "spoken_languages": _list_of_dicts(
                _first(payload, "spoken_languages", "languages")
            ),
            "external_ids": _external_ids(
                _first(payload, "external_ids", "externalIds", "remoteIds")
            ),
            "credits": _as_mapping(_first(payload, "credits", "cast", "characters")),
            "videos": _as_mapping(_first(payload, "videos")),
            "keywords": _as_mapping(_first(payload, "keywords", "tags")),
        }

    async def search(
        self, query: str, media_type: str, year: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Search TVDB for movies or series and return TMDB-shaped candidates."""
        params: Dict[str, Any] = {
            "query": query,
            "type": "series" if self._media_key(media_type) == "series" else "movie",
        }
        if year:
            params["year"] = year

        response = await self._request("GET", "/search", params=params)
        payload = _payload_data(response.json())
        if isinstance(payload, dict):
            payload = payload.get("results", payload.get("items", []))
        if not isinstance(payload, (list, tuple)):
            return []
        return [
            self._normalize_search_result(item, media_type)
            for item in payload
            if isinstance(item, dict)
        ]

    async def get_details(self, tmdb_id: int, media_type: str) -> Dict[str, Any]:
        """Get normalized TVDB detail metadata for a movie or series."""
        response = await self._request(
            "GET", f"/{self._collection(media_type)}/{tmdb_id}", params={"meta": "images"}
        )
        payload = _payload_data(response.json())
        if not isinstance(payload, dict):
            payload = {}
        details = self._normalize_details(payload, media_type)
        details["images"] = await self.get_images(tmdb_id, media_type)
        return details

    async def get_images(self, tmdb_id: int, media_type: str) -> Dict[str, Any]:
        """Get TVDB images with absolute image URLs as ``file_path`` values."""
        response = await self._request(
            "GET", f"/{self._collection(media_type)}/{tmdb_id}/images"
        )
        payload = _payload_data(response.json())
        if not isinstance(payload, dict):
            payload = {}

        images: Dict[str, List[Dict[str, str]]] = {
            "posters": [],
            "backdrops": [],
            "logos": [],
        }
        seen: Dict[str, set] = {key: set() for key in images}
        for source_key, target_key in (
            ("posters", "posters"),
            ("backdrops", "backdrops"),
            ("fanart", "backdrops"),
            ("logos", "logos"),
        ):
            entries = payload.get(source_key) or []
            if not isinstance(entries, (list, tuple)):
                continue
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                image_url = _image_url(
                    _first(entry, "file_path", "image", "url", "thumbnail")
                )
                if image_url and image_url not in seen[target_key]:
                    seen[target_key].add(image_url)
                    images[target_key].append({"file_path": image_url})
        return images
