# Provider adapter plugins

MetaDatarr ships with built-in metadata provider adapters (TMDB, TVDB, OMDb,
AniList). The plugin system lets a third party add another adapter without
forking MetaDatarr. Plugins are **disabled by default** and are inert unless an
operator explicitly enables them and installs a module on disk.

## Trust model

- Plugins are imported **in-process** and run with the same privileges as the
  backend (the non-root `metadatarr` user, uid 10001).
- A plugin can execute arbitrary code and can read the **decrypted** provider
  API keys that the backend holds. Treat a plugin as trusted code you would
  install as a package, not as untrusted user input.
- Plugins are **operator-installed only**. MetaDatarr never downloads a plugin,
  never fetches from the network, and never auto-installs anything.
- Loading is local filesystem work only. Discovery reads `PLUGINS_PATH` on each
  call and imports `*.py` files directly from that directory.
- Because plugins are disabled by default and a missing/invalid path is a no-op,
  an upgrade that does not configure plugins behaves exactly as before.

## Enabling plugins

Set the following environment variables (see `code/.env.example`):

```
PLUGINS_ENABLED=true
PLUGINS_PATH=/data/plugins
```

`/data/plugins` is created by the image and owned by the runtime user, so a
bind-mounted plugin directory is readable by the non-root process. The
`metadatarr_data:/data` volume in `code/docker-compose.yml` persists the
directory across restarts. Mount your plugin modules into that directory, for
example:

```yaml
services:
  metadatarr:
    volumes:
      - metadatarr_data:/data
      - ./my-plugins:/data/plugins:ro
```

## Module contract

Each plugin is a single `*.py` file in `PLUGINS_PATH`. Files whose names start
with `_` are ignored. A module must expose **one** of the following:

### Option A: a `PROVIDER` class

```python
from typing import Any, Dict, List, Optional

from app.services.providers.base import BaseProvider


class MyProvider(BaseProvider):
    provider = "myprovider"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key

    async def search(self, query, media_type, year=None) -> List[Dict[str, Any]]:
        ...

    async def get_details(self, tmdb_id, media_type) -> Dict[str, Any]:
        ...

    async def get_images(self, tmdb_id, media_type) -> Dict[str, Any]:
        ...

    async def close(self) -> None:
        ...


PROVIDER = MyProvider
```

### Option B: a `register(registry)` callable

```python
def register(registry):
    registry["myprovider"] = MyProvider
```

`registry` is a `dict[str, type[BaseProvider]]` that the loader passes in; the
callable inserts one or more `name -> class` entries.

## Constructor signature

Plugin classes **must** be constructible as `Cls(api_key: Optional[str])`. The
factory calls `Cls(api_key)` with the resolved key (which may be `None` for
providers that need no credential, such as AniList). The class must set a
`provider` attribute (a lowercase name) so the registry can key it.

## Discovery and error handling

- `load_plugins()` returns `dict[str, type[BaseProvider]]` (name -> class).
- It is a no-op (empty dict) when `PLUGINS_ENABLED` is false or `PLUGINS_PATH`
  is missing / not a directory.
- Each module is imported under a namespaced module name
  (`metadatarr_plugin_<stem>`). A module that raises on import, exposes neither
  `PROVIDER` nor `register`, or exposes a `PROVIDER` that is not a
  `BaseProvider` subclass is skipped with a warning that contains only the
  module name and the exception type. Other modules still load.
- File paths are resolved and required to stay inside `PLUGINS_PATH`; `..`
  escapes are rejected.

## Registry and factory

`app.services.providers.registry` exposes:

- `PROVIDER_ORDER` — the built-in order, unchanged.
- `registered_provider_names()` — built-ins in `PROVIDER_ORDER` order, then
  plugin names sorted alphabetically.
- `build_provider(name, api_key, pin=None)` — constructs any built-in or plugin
  provider, raising `ValueError` for unknown names.
- `parse_enabled_providers` / `serialize_enabled_providers` — accept registered
  plugin names and drop unknown names (stale rows referencing uninstalled
  plugins disappear).

The settings API reports the loaded plugin names read-only via `plugins` and
`plugins_enabled`, and accepts registered plugin names in `enabled_providers`.