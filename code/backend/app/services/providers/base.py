import abc
from typing import Any, Dict, List, Optional


class BaseProvider(abc.ABC):
    """Contract shared by every metadata provider adapter."""

    provider: str

    @abc.abstractmethod
    async def search(
        self, query: str, media_type: str, year: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Return TMDB-shaped candidate records."""

    @abc.abstractmethod
    async def get_details(self, tmdb_id: int, media_type: str) -> Dict[str, Any]:
        """Return TMDB-shaped detail records."""

    @abc.abstractmethod
    async def get_images(self, tmdb_id: int, media_type: str) -> Dict[str, Any]:
        """Return posters/backdrops/logos with file_path values."""

    @abc.abstractmethod
    async def close(self) -> None:
        """Release the provider's HTTP resources."""

    async def get_season(self, tmdb_id: int, season_number: int) -> Optional[Dict[str, Any]]:
        return None
