from typing import List, Optional

from sqlalchemy import select

from app.core.config import settings
from app.models import Setting

PROVIDER_ORDER = ("tmdb", "tvdb", "omdb", "anilist")
DEFAULT_ENABLED_PROVIDERS = settings.DEFAULT_ENABLED_PROVIDERS
DISABLED_PROVIDERS_SENTINEL = "disabled"


def parse_enabled_providers(value: Optional[str]) -> List[str]:
    """Return enabled providers ordered by PROVIDER_ORDER.

    Missing or empty values fall back to the configured default. The
    `disabled` sentinel persists an intentionally empty enabled set.
    """
    raw = value if value is not None else ""
    names = [item.strip().lower() for item in raw.split(",") if item.strip()]

    if not names:
        names = [
            item.strip().lower()
            for item in DEFAULT_ENABLED_PROVIDERS.split(",")
            if item.strip()
        ]

    if names == [DISABLED_PROVIDERS_SENTINEL]:
        return []

    return [provider for provider in PROVIDER_ORDER if provider in names]


def serialize_enabled_providers(providers: List[str]) -> str:
    """Serialize enabled providers to one Setting value."""
    ordered = [provider for provider in PROVIDER_ORDER if provider in providers]
    return ",".join(ordered) if ordered else DISABLED_PROVIDERS_SENTINEL


async def load_enabled_providers(db) -> List[str]:
    """Load enabled providers from settings, with the config default fallback."""
    result = await db.execute(
        select(Setting.value).where(Setting.key == "provider_enabled")
    )
    return parse_enabled_providers(result.scalar_one_or_none())
