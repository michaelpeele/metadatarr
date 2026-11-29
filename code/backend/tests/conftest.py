import atexit
import asyncio
import os
import shutil
import sys
import tempfile
from pathlib import Path

from cryptography.fernet import Fernet

TESTS_DIR = Path(__file__).resolve().parent
BACKEND_DIR = TESTS_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TEMP_DIR = Path(tempfile.mkdtemp(prefix="metadatarr-tests-"))
atexit.register(shutil.rmtree, TEMP_DIR, ignore_errors=True)

TEST_API_KEY = "mdt_test_initial_key_1234567890"
TEST_DATABASE_PATH = TEMP_DIR / "metadatarr-test.db"
TEST_DATABASE_URL = f"sqlite+aiosqlite:///{TEST_DATABASE_PATH}"
TEST_IMAGE_CACHE_DIR = TEMP_DIR / "image_cache"
TEST_IMAGE_CACHE_DIR.mkdir(parents=True, exist_ok=True)

os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["INITIAL_API_KEY"] = TEST_API_KEY
os.environ["IMAGE_CACHE_DIR"] = str(TEST_IMAGE_CACHE_DIR)
os.environ["PROVIDER_KEY_ENCRYPTION_KEY"] = Fernet.generate_key().decode()

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1 import matches as matches_api
from app.api.v1 import metadata as metadata_api
from app.core.database import Base
from app.main import app
from app.models import Setting


class StubTVDBProvider:
    """In-memory TVDB service used at the get_tvdb_provider dependency boundary."""

    provider = "tvdb"

    def __init__(self):
        self.search_results = []
        self.details = {}
        self.images = {"posters": [], "backdrops": [], "logos": []}
        self.search_calls = []
        self.detail_calls = []
        self.image_calls = []

    async def search(self, query, media_type, year=None):
        self.search_calls.append((query, media_type, year))
        return [dict(item) for item in self.search_results]

    async def get_details(self, tmdb_id, media_type):
        self.detail_calls.append((tmdb_id, media_type))
        return dict(self.details)

    async def get_images(self, tmdb_id, media_type):
        self.image_calls.append((tmdb_id, media_type))
        return dict(self.images)

    async def close(self):
        return None


class StubOMDBProvider:
    """In-memory OMDb service used at the get_omdb_provider dependency boundary."""

    provider = "omdb"

    def __init__(self):
        self.search_results = []
        self.details = {}
        self.images = {"posters": [], "backdrops": [], "logos": []}
        self.search_calls = []
        self.detail_calls = []
        self.image_calls = []

    async def search(self, query, media_type, year=None):
        self.search_calls.append((query, media_type, year))
        return [dict(item) for item in self.search_results]

    async def get_details(self, tmdb_id, media_type):
        self.detail_calls.append((tmdb_id, media_type))
        return dict(self.details)

    async def get_images(self, tmdb_id, media_type):
        self.image_calls.append((tmdb_id, media_type))
        return dict(self.images)

    async def close(self):
        return None


class StubAniListProvider:
    """In-memory AniList service used at the get_anilist_provider dependency boundary."""

    provider = "anilist"

    def __init__(self):
        self.search_results = []
        self.details = {}
        self.images = {"posters": [], "backdrops": [], "logos": []}
        self.search_calls = []
        self.detail_calls = []
        self.image_calls = []

    async def search(self, query, media_type, year=None):
        self.search_calls.append((query, media_type, year))
        return [dict(item) for item in self.search_results]

    async def get_details(self, tmdb_id, media_type):
        self.detail_calls.append((tmdb_id, media_type))
        return dict(self.details)

    async def get_images(self, tmdb_id, media_type):
        self.image_calls.append((tmdb_id, media_type))
        return dict(self.images)

    async def close(self):
        return None


class StubTMDBProvider:
    """In-memory TMDB service used at the get_tmdb_provider dependency boundary."""

    def __init__(self):
        self.search_results = []
        self.details = {}
        self.images = {"posters": [], "backdrops": [], "logos": []}
        self.search_calls = []
        self.detail_calls = []
        self.image_calls = []

    async def search(self, query, media_type, year=None):
        self.search_calls.append((query, media_type, year))
        return [dict(item) for item in self.search_results]

    async def get_details(self, tmdb_id, media_type):
        self.detail_calls.append((tmdb_id, media_type))
        return dict(self.details)

    async def get_images(self, tmdb_id, media_type):
        self.image_calls.append((tmdb_id, media_type))
        return dict(self.images)


def _new_engine():
    return create_async_engine(
        TEST_DATABASE_URL,
        echo=False,
        future=True,
        connect_args={"check_same_thread": False},
    )


def reset_database():
    async def _reset():
        engine = _new_engine()
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.drop_all)
                await connection.run_sync(Base.metadata.create_all)
        finally:
            await engine.dispose()

    asyncio.run(_reset())


def run_with_db(operation):
    async def _run():
        engine = _new_engine()
        try:
            async with AsyncSession(engine, expire_on_commit=False) as db:
                return await operation(db)
        finally:
            await engine.dispose()

    return asyncio.run(_run())


@pytest.fixture(autouse=True)
def isolate_database():
    reset_database()


@pytest.fixture
def api_key():
    return TEST_API_KEY


@pytest.fixture
def auth_headers(api_key):
    return {"Authorization": f"Bearer {api_key}"}


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def stub_tmdb():
    stub = StubTMDBProvider()

    async def metadata_override():
        return stub

    async def matches_override():
        return stub

    app.dependency_overrides[metadata_api.get_tmdb_provider] = metadata_override
    app.dependency_overrides[matches_api.get_tmdb_provider] = matches_override
    yield stub
    app.dependency_overrides.clear()


@pytest.fixture
def stub_tvdb():
    stub = StubTVDBProvider()

    async def metadata_override():
        return stub

    async def matches_override():
        return stub

    app.dependency_overrides[metadata_api.get_tvdb_provider] = metadata_override
    app.dependency_overrides[matches_api.get_tvdb_provider] = matches_override
    yield stub
    app.dependency_overrides.clear()


@pytest.fixture
def stub_omdb():
    stub = StubOMDBProvider()

    async def metadata_override():
        return stub

    async def matches_override():
        return stub

    app.dependency_overrides[metadata_api.get_omdb_provider] = metadata_override
    app.dependency_overrides[matches_api.get_omdb_provider] = matches_override
    yield stub
    app.dependency_overrides.clear()


@pytest.fixture
def stub_anilist():
    stub = StubAniListProvider()

    async def metadata_override():
        return stub

    async def matches_override():
        return stub

    app.dependency_overrides[metadata_api.get_anilist_provider] = metadata_override
    app.dependency_overrides[matches_api.get_anilist_provider] = matches_override
    yield stub
    app.dependency_overrides.clear()


@pytest.fixture
def run_db():
    return run_with_db


@pytest.fixture
def set_enabled_providers(run_db):
    def setter(providers):
        async def update(db):
            value = ",".join(providers) if providers else "disabled"
            setting = (
                await db.execute(
                    select(Setting).where(Setting.key == "provider_enabled")
                )
            ).scalar_one_or_none()
            if setting:
                setting.value = value
            else:
                db.add(Setting(key="provider_enabled", value=value))
            await db.commit()

        run_db(update)

    return setter


@pytest.fixture
def image_cache_dir():
    return TEST_IMAGE_CACHE_DIR


@pytest.fixture
def source_factory(client, auth_headers):
    def create_source(**overrides):
        payload = {
            "name": "Test Source",
            "source_type": "manual",
            "base_path": "/tmp/metadatarr-source",
            "host_path": "/host/metadatarr-source",
        }
        payload.update(overrides)
        response = client.post("/v1/sources", json=payload, headers=auth_headers)
        assert response.status_code == 201, response.text
        return response.json()

    return create_source


@pytest.fixture
def match_factory(client, auth_headers):
    def create_match(**overrides):
        payload = {
            "source_id": 1,
            "media_type": "movie",
            "local_title": "Stub Title",
            "local_year": 2020,
            "local_folder_path": "Stub Title (2020)",
            "tmdb_id": 101,
        }
        payload.update(overrides)
        response = client.post("/v1/matches", json=payload, headers=auth_headers)
        assert response.status_code == 201, response.text
        return response.json()

    return create_match
