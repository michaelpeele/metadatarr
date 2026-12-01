from typing import Callable, Dict, List, Optional, Type

from sqlalchemy import select

from app.core.config import settings
from app.models import Setting
from app.services.providers.anilist import AniListProvider
from app.services.providers.base import BaseProvider
from app.services.providers.omdb import OMDBProvider
from app.services.providers.plugins import load_plugins
from app.services.providers.tmdb import TMDBProvider
from app.services.providers.tvdb import TVDBProvider

PROVIDER_ORDER = ("tmdb", "tvdb", "omdb", "anilist")
DEFAULT_ENABLED_PROVIDERS = settings.DEFAULT_ENABLED_PROVIDERS
DISABLED_PROVIDERS_SENTINEL = "disabled"

# Built-in provider factories. Each takes an api_key (and an optional pin used
# only by TVDB) and returns a ready-to-use provider instance.
BuiltInFactory = Callable[[Optional[str], Optional[str]], BaseProvider]

_BUILTIN_FACTORIES: Dict[str, BuiltInFactory] = {
    "tmdb": lambda api_key, pin=None: TMDBProvider(api_key),
    "tvdb": lambda api_key, pin=None: TVDBProvider(
        api_key, pin if pin is not None else settings.TVDB_PIN
    ),
    "omdb": lambda api_key, pin=None: OMDBProvider(api_key),
    "anilist": lambda api_key, pin=None: AniListProvider(api_key),
}


def registered_provider_names() -> List[str]:
    """Return built-in names in ``PROVIDER_ORDER`` then plugin names sorted."""
    names = list(PROVIDER_ORDER)
    for name in sorted(load_plugins().keys()):
        if name not in names:
            names.append(name)
    return names


def build_provider(
    name: str,
    api_key: Optional[str],
    pin: Optional[str] = None,
    provider_cls: Optional[Type[BaseProvider]] = None,
) -> BaseProvider:
    """Construct a provider by name from the built-in or plugin registry.

    ``provider_cls`` lets an API seam inject its module-level provider class so
    the class stays monkeypatchable at that boundary; when omitted the built-in
    or plugin class is resolved from the registry.
    """
    if provider_cls is not None:
        if name == "tvdb":
            return provider_cls(
                api_key, pin if pin is not None else settings.TVDB_PIN
            )
        return provider_cls(api_key)

    factory = _BUILTIN_FACTORIES.get(name)
    if factory is not None:
        return factory(api_key, pin)

    plugin_cls: Optional[Type[BaseProvider]] = load_plugins().get(name)
    if plugin_cls is not None:
        return plugin_cls(api_key)

    raise ValueError(f"Unknown provider: {name}")


def parse_enabled_providers(value: Optional[str]) -> List[str]:
    """Return enabled providers ordered by the registered provider order.

    Missing or empty values fall back to the configured default. The
    `disabled` sentinel persists an intentionally empty enabled set. Unknown
    names (for example stale rows referencing uninstalled plugins) are dropped.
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

    return [provider for provider in registered_provider_names() if provider in names]


def serialize_enabled_providers(providers: List[str]) -> str:
    """Serialize enabled providers to one Setting value."""
    ordered = [
        provider for provider in registered_provider_names() if provider in providers
    ]
    return ",".join(ordered) if ordered else DISABLED_PROVIDERS_SENTINEL


async def load_enabled_providers(db) -> List[str]:
    """Load enabled providers from settings, with the config default fallback."""
    result = await db.execute(
        select(Setting.value).where(Setting.key == "provider_enabled")
    )
    return parse_enabled_providers(result.scalar_one_or_none())