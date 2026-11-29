from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


def read(relative_path):
    return (ROOT / relative_path).read_text(encoding="utf-8")


def test_api_prefix():
    config = read("code/backend/app/core/config.py")
    main = read("code/backend/app/main.py")
    assert 'API_V1_STR: str = "/v1"' in config
    assert "app.include_router(api_router, prefix=settings.API_V1_STR)" in main


def test_auth_status_route():
    auth = read("code/backend/app/api/v1/auth.py")
    assert '@router.get("/keys/status", response_model=KeyStatusResponse)' in auth
    assert "current_key: str = Depends(get_current_api_key)" in auth
    assert "active=True" in auth


def test_settings_contract():
    settings = read("code/backend/app/api/v1/settings.py")
    assert '@router.get("", response_model=SettingsResponse)' in settings
    assert '@router.patch("", response_model=SettingsResponse)' in settings
    assert "def mask_api_key(key: Optional[str]) -> Optional[str]:" in settings
    assert "cache_ttl_days: int = 30" in settings
    assert "@router.post(\"/cache/cleanup\", status_code=status.HTTP_200_OK)" in settings
    for field in (
        "cache_refresh_enabled", "cache_refresh_threshold",
        "cache_refresh_window_minutes", "cache_refresh_lead_minutes",
        "cache_refresh_interval_minutes", "cache_refresh_max_entries",
        "cache_refresh_failure_cooldown_minutes",
    ):
        assert field in settings


def test_cache_refresh_contract():
    router = read("code/backend/app/api/v1/cache_refresh.py")
    api_init = read("code/backend/app/api/v1/__init__.py")
    service = read("code/backend/app/services/cache_refresh.py")

    assert '@router.get("/status", response_model=CacheRefreshStatusResponse)' in router
    assert 'status_code=status.HTTP_202_ACCEPTED' in router
    assert 'include_router(cache_refresh.router, prefix="/cache-refresh"' in api_init
    assert 'RUNNING_KEY = "cache_refresh_running"' in service
    assert 'STATUS_KEY = "cache_refresh_status"' in service


@pytest.mark.parametrize(
    "decorator",
    [
        '@router.post("", response_model=SourceResponse',
        '@router.get("", response_model=List[SourceResponse])',
        '@router.get("/{source_id}", response_model=SourceDetailResponse)',
        '@router.patch("/{source_id}", response_model=SourceResponse)',
        '@router.get("/{source_id}/items", response_model=SourceItemsResponse)',
        '@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)',
    ],
)
def test_source_contract(decorator):
    sources = read("code/backend/app/api/v1/sources.py")
    assert decorator in sources


@pytest.mark.parametrize(
    "decorator",
    [
        '@router.get("/search", response_model=SearchMatchesResponse)',
        '@router.get("", response_model=List[MatchResponse])',
        '@router.post("", response_model=MatchResponse',
        '@router.delete("/{match_id}", status_code=status.HTTP_204_NO_CONTENT)',
        '@router.post("/unmatch", status_code=status.HTTP_204_NO_CONTENT)',
    ],
)
def test_match_contract(decorator):
    matches = read("code/backend/app/api/v1/matches.py")
    assert decorator in matches


@pytest.mark.parametrize(
    "decorator",
    [
        '@router.get("/search", response_model=MediaSearchResult)',
        '@router.get("/{tmdb_id}", response_model=MetadataResponse)',
        '@router.get("/{tmdb_id}/images")',
    ],
)
def test_metadata_alpha_contract(decorator):
    metadata = read("code/backend/app/api/v1/metadata.py")
    assert decorator in metadata


def test_single_health_route():
    main = read("code/backend/app/main.py")
    api_init = read("code/backend/app/api/v1/__init__.py")
    assert '@app.get("/health")' in main
    assert "health" not in api_init
    assert not (ROOT / "code/backend/app/api/health.py").exists()
