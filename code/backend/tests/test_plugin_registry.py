"""Discovery and registry behavior for third-party provider plugins."""

import logging
from pathlib import Path

import pytest

from app.core.config import settings
from app.services.providers import registry as providers_registry
from app.services.providers.plugins import load_plugins
from app.services.providers.registry import (
    PROVIDER_ORDER,
    build_provider,
    parse_enabled_providers,
    registered_provider_names,
    serialize_enabled_providers,
)

VALID_PLUGIN = '''
from typing import Any, Dict, List, Optional

from app.services.providers.base import BaseProvider


class DemoProvider(BaseProvider):
    provider = "demo"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key

    async def search(self, query, media_type, year=None) -> List[Dict[str, Any]]:
        return []

    async def get_details(self, tmdb_id, media_type) -> Dict[str, Any]:
        return {}

    async def get_images(self, tmdb_id, media_type) -> Dict[str, Any]:
        return {}

    async def close(self) -> None:
        return None


PROVIDER = DemoProvider
'''

REGISTER_PLUGIN = '''
from typing import Any, Dict, List, Optional

from app.services.providers.base import BaseProvider


class RegisteredProvider(BaseProvider):
    provider = "registered"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key

    async def search(self, query, media_type, year=None) -> List[Dict[str, Any]]:
        return []

    async def get_details(self, tmdb_id, media_type) -> Dict[str, Any]:
        return {}

    async def get_images(self, tmdb_id, media_type) -> Dict[str, Any]:
        return {}

    async def close(self) -> None:
        return None


def register(registry):
    registry["registered"] = RegisteredProvider
'''

NO_CONTRACT_PLUGIN = "value = 1\n"

BAD_PROVIDER_PLUGIN = '''
class NotAProvider:
    pass


PROVIDER = NotAProvider
'''


def _write_plugin(directory: Path, name: str, source: str) -> Path:
    path = directory / name
    path.write_text(source, encoding="utf-8")
    return path


@pytest.fixture
def plugin_dir(tmp_path, monkeypatch):
    directory = tmp_path / "plugins"
    directory.mkdir()
    monkeypatch.setattr(settings, "PLUGINS_ENABLED", True)
    monkeypatch.setattr(settings, "PLUGINS_PATH", str(directory))
    return directory


def test_valid_plugin_is_loaded_and_ordered(plugin_dir):
    _write_plugin(plugin_dir, "demo.py", VALID_PLUGIN)

    loaded = load_plugins()

    assert "demo" in loaded
    names = registered_provider_names()
    assert names[: len(PROVIDER_ORDER)] == list(PROVIDER_ORDER)
    assert names[len(PROVIDER_ORDER):] == ["demo"]


def test_register_callable_plugin_is_loaded(plugin_dir):
    _write_plugin(plugin_dir, "registered.py", REGISTER_PLUGIN)

    loaded = load_plugins()

    assert "registered" in loaded
    assert registered_provider_names()[-1] == "registered"


def test_disabled_plugins_are_never_imported(tmp_path, monkeypatch):
    directory = tmp_path / "plugins"
    directory.mkdir()
    sentinel = tmp_path / "imported.txt"
    source = (
        "from pathlib import Path\n"
        f"Path({str(sentinel)!r}).write_text('imported')\n"
    )
    _write_plugin(directory, "sentinel.py", source)

    monkeypatch.setattr(settings, "PLUGINS_ENABLED", False)
    monkeypatch.setattr(settings, "PLUGINS_PATH", str(directory))

    assert load_plugins() == {}
    assert not sentinel.exists()


def test_missing_path_is_a_noop(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "PLUGINS_ENABLED", True)
    monkeypatch.setattr(settings, "PLUGINS_PATH", str(tmp_path / "does-not-exist"))

    assert load_plugins() == {}


def test_modules_without_contract_are_skipped(plugin_dir, caplog):
    _write_plugin(plugin_dir, "broken.py", NO_CONTRACT_PLUGIN)
    _write_plugin(plugin_dir, "badprovider.py", BAD_PROVIDER_PLUGIN)
    _write_plugin(plugin_dir, "demo.py", VALID_PLUGIN)

    with caplog.at_level(logging.WARNING):
        loaded = load_plugins()

    assert "demo" in loaded
    assert "broken" not in loaded
    assert "badprovider" not in loaded
    warnings = [record.getMessage() for record in caplog.records]
    assert any("broken" in message and "AttributeError" in message for message in warnings)
    assert any("badprovider" in message for message in warnings)


def test_plugin_cannot_escape_plugins_path(tmp_path, monkeypatch):
    root = tmp_path / "plugins"
    root.mkdir()
    outside = tmp_path / "escape.py"
    outside.write_text(VALID_PLUGIN, encoding="utf-8")
    link = root / "link.py"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unsupported")

    monkeypatch.setattr(settings, "PLUGINS_ENABLED", True)
    monkeypatch.setattr(settings, "PLUGINS_PATH", str(root))

    assert load_plugins() == {}


def test_parse_and_serialize_accept_plugin_names(plugin_dir):
    _write_plugin(plugin_dir, "demo.py", VALID_PLUGIN)

    parsed = parse_enabled_providers("anilist,tmdb,demo,bogus")
    assert parsed == ["tmdb", "anilist", "demo"]

    assert parse_enabled_providers("omdb,tmdb") == ["tmdb", "omdb"]
    assert serialize_enabled_providers(["demo", "tmdb"]) == "tmdb,demo"


def test_build_provider_constructs_builtins_and_plugins(plugin_dir):
    _write_plugin(plugin_dir, "demo.py", VALID_PLUGIN)

    assert build_provider("tmdb", "key").provider == "tmdb"
    assert build_provider("tvdb", "key", "pin").provider == "tvdb"
    assert build_provider("omdb", "key").provider == "omdb"
    assert build_provider("anilist", None).provider == "anilist"
    assert build_provider("demo", "key").provider == "demo"

    with pytest.raises(ValueError):
        build_provider("nope", "key")


def test_settings_patch_accepts_registered_plugin_and_rejects_unknown(
    client, auth_headers, monkeypatch
):
    monkeypatch.setattr(
        providers_registry,
        "registered_provider_names",
        lambda: list(PROVIDER_ORDER) + ["demo"],
    )

    accepted = client.patch(
        "/v1/settings",
        headers=auth_headers,
        json={"enabled_providers": ["demo", "tmdb"]},
    )
    assert accepted.status_code == 200
    assert accepted.json()["enabled_providers"] == ["tmdb", "demo"]

    rejected = client.patch(
        "/v1/settings",
        headers=auth_headers,
        json={"enabled_providers": ["bogus"]},
    )
    assert rejected.status_code == 422