"""Discovery and loading of third-party metadata provider adapters.

Plugins are inert unless ``PLUGINS_ENABLED`` is true and ``PLUGINS_PATH``
points at a directory. Loading is a local, filesystem-only operation: nothing
here touches the network or installs packages. Each plugin module is imported
in-process, so a plugin runs with the same privileges as the backend and can
read decrypted provider API keys. See ``docs/PLUGINS.md`` for the trust model.
"""

import importlib.util
import logging
import sys
from pathlib import Path
from typing import Dict, Optional, Type

from app.core.config import settings
from app.services.providers.base import BaseProvider

logger = logging.getLogger(__name__)

_MODULE_PREFIX = "metadatarr_plugin_"


def _module_name(stem: str) -> str:
    return f"{_MODULE_PREFIX}{stem}"


def _import_module(path: Path, stem: str):
    """Import ``path`` under a namespaced module name and return the module."""
    module_name = _module_name(stem)
    spec = importlib.util.spec_from_file_location(module_name, str(path))
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot build import spec for {stem}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(module_name, None)
        raise
    return module


def _providers_from_module(module) -> Dict[str, Type[BaseProvider]]:
    """Extract ``name -> BaseProvider subclass`` entries from a plugin module.

    A module may expose either a ``PROVIDER`` class or a ``register(registry)``
    callable that inserts entries into the supplied mapping.
    """
    found: Dict[str, Type[BaseProvider]] = {}

    provider = getattr(module, "PROVIDER", None)
    if provider is not None:
        if not (isinstance(provider, type) and issubclass(provider, BaseProvider)):
            raise TypeError("PROVIDER is not a BaseProvider subclass")
        name = getattr(provider, "provider", None)
        if not name:
            raise ValueError("PROVIDER is missing a provider name")
        found[name] = provider
        return found

    register = getattr(module, "register", None)
    if callable(register):
        register(found)
        return found

    raise AttributeError("module exposes neither PROVIDER nor register")


def _resolve_within(path: Path, root: Path) -> Optional[Path]:
    """Resolve ``path`` and confirm it stays inside ``root``."""
    resolved = path.resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError:
        return None
    return resolved


def load_plugins() -> Dict[str, Type[BaseProvider]]:
    """Return ``name -> provider class`` for every discovered plugin.

    Reads ``settings.PLUGINS_ENABLED`` / ``settings.PLUGINS_PATH`` on each call
    so tests and operators can change them without re-importing this module.
    """
    if not settings.PLUGINS_ENABLED:
        return {}

    root = Path(settings.PLUGINS_PATH)
    if not root.is_dir():
        return {}

    loaded: Dict[str, Type[BaseProvider]] = {}
    for entry in sorted(root.glob("*.py")):
        if entry.name.startswith("_"):
            continue
        stem = entry.stem

        resolved = _resolve_within(entry, root)
        if resolved is None:
            logger.warning("plugin %s skipped: invalid path", stem)
            continue

        try:
            module = _import_module(resolved, stem)
            found = _providers_from_module(module)
        except Exception as exc:  # noqa: BLE001 - one bad plugin must not stop the rest
            logger.warning("plugin %s skipped: %s", stem, type(exc).__name__)
            continue

        for name, provider_cls in found.items():
            if not (
                isinstance(provider_cls, type)
                and issubclass(provider_cls, BaseProvider)
            ):
                logger.warning(
                    "plugin %s skipped: provider %s is not a BaseProvider subclass",
                    stem,
                    name,
                )
                continue
            loaded[name] = provider_cls

    return loaded