import httpx
from typing import Optional, List, Dict, Any

from app.services.providers.base import BaseProvider

TMDB_BASE_URL = "https://api.themoviedb.org/3"
TMDB_IMAGE_BASE_URL = "https://image.tmdb.org/t/p"

class TMDBProvider(BaseProvider):
    provider = "tmdb"

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.client = httpx.AsyncClient(timeout=30.0)
    
    async def close(self):
        await self.client.aclose()
    
    def _headers(self) -> Dict[str, str]:
        return {"accept": "application/json"}

    def _params(self, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        # Settings store the TMDB v3 API key, which TMDB only accepts as the
        # ``api_key`` query parameter; a Bearer header needs a v4 read token.
        merged = dict(params or {})
        merged["api_key"] = self.api_key
        return merged
    
    async def search(self, query: str, media_type: str, year: Optional[int] = None) -> List[Dict[str, Any]]:
        """Search TMDB for movies or TV shows."""
        endpoint = f"/search/{media_type}"
        params = {"query": query, "language": "en-US", "page": 1}
        if year:
            if media_type == "movie":
                params["year"] = year
            else:
                params["first_air_date_year"] = year
        
        response = await self.client.get(
            f"{TMDB_BASE_URL}{endpoint}",
            headers=self._headers(),
            params=self._params(params)
        )
        response.raise_for_status()
        data = response.json()
        return data.get("results", [])
    
    async def get_details(self, tmdb_id: int, media_type: str) -> Dict[str, Any]:
        """Get detailed metadata for a specific TMDB ID."""
        endpoint = f"/{media_type}/{tmdb_id}"
        params = {
            "append_to_response": "credits,external_ids,images,videos,keywords,release_dates" if media_type == "movie" else "credits,external_ids,images,videos,keywords,content_ratings",
            "language": "en-US"
        }
        
        response = await self.client.get(
            f"{TMDB_BASE_URL}{endpoint}",
            headers=self._headers(),
            params=self._params(params)
        )
        response.raise_for_status()
        return response.json()
    
    async def get_images(self, tmdb_id: int, media_type: str) -> Dict[str, Any]:
        """Get all images (posters, backdrops, logos) for a TMDB ID."""
        endpoint = f"/{media_type}/{tmdb_id}/images"
        params = {"include_image_language": "en,null"}
        
        response = await self.client.get(
            f"{TMDB_BASE_URL}{endpoint}",
            headers=self._headers(),
            params=self._params(params)
        )
        response.raise_for_status()
        return response.json()
    
    async def get_season(self, tmdb_id: int, season_number: int) -> Dict[str, Any]:
        """Get one season payload for a TV show."""
        endpoint = f"/tv/{tmdb_id}/season/{season_number}"
        
        response = await self.client.get(
            f"{TMDB_BASE_URL}{endpoint}",
            headers=self._headers(),
            params=self._params()
        )
        response.raise_for_status()
        return response.json()
