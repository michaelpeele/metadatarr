import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field, field_validator, model_validator
from typing import List, Optional

from app.core.config import settings as app_settings
from app.core.crypto import decrypt_provider_key, encrypt_provider_key
from app.core.database import get_db
from app.core.security import get_current_api_key
from app.core.validation import MAX_API_KEY_LENGTH, ensure_non_blank
from app.models import Setting
from app.services.cache_refresh import (
    default_config as cache_refresh_defaults,
    get_cache_refresh_config,
    set_cache_refresh_config,
)
from app.api.v1 import metadata as metadata_api
from app.services.metadata import CacheService
from app.services.providers import (
    PROVIDER_ORDER,
    load_plugins,
    parse_enabled_providers,
    serialize_enabled_providers,
)
from app.services.providers import registry as providers_registry
from app.services.webhooks import (
    get_webhook_config,
    set_webhook_config,
)

router = APIRouter()

PROVIDER_KEY_FIELDS = (
    "tmdb_api_key",
    "tvdb_api_key",
    "omdb_api_key",
    "anilist_api_key",
)


class SettingsResponse(BaseModel):
    tmdb_api_key: Optional[str] = None
    tvdb_api_key: Optional[str] = None
    omdb_api_key: Optional[str] = None
    anilist_api_key: Optional[str] = None
    enabled_providers: List[str]
    cache_ttl_days: int = 30
    image_cache_enabled: bool = True
    cache_refresh_enabled: bool = True
    cache_refresh_threshold: int = 3
    cache_refresh_window_minutes: int = 1440
    cache_refresh_lead_minutes: int = 60
    cache_refresh_interval_minutes: int = 15
    cache_refresh_max_entries: int = 25
    cache_refresh_failure_cooldown_minutes: int = 60
    webhooks_enabled: bool = False
    webhook_timeout_seconds: int = 5
    webhook_max_attempts: int = 3
    webhook_retry_backoff_seconds: int = 2
    webhook_allow_private_targets: bool = False
    plugins: List[str] = []
    plugins_enabled: bool = False

class SettingsUpdate(BaseModel):
    tmdb_api_key: Optional[str] = Field(None, min_length=1, max_length=MAX_API_KEY_LENGTH)
    tvdb_api_key: Optional[str] = Field(None, min_length=1, max_length=MAX_API_KEY_LENGTH)
    omdb_api_key: Optional[str] = Field(None, min_length=1, max_length=MAX_API_KEY_LENGTH)
    anilist_api_key: Optional[str] = Field(None, min_length=1, max_length=MAX_API_KEY_LENGTH)
    enabled_providers: Optional[List[str]] = None
    cache_ttl_days: Optional[int] = Field(None, ge=1, le=365)
    image_cache_enabled: Optional[bool] = None
    cache_refresh_enabled: Optional[bool] = None
    cache_refresh_threshold: Optional[int] = Field(None, ge=2, le=1000)
    cache_refresh_window_minutes: Optional[int] = Field(None, ge=1, le=10080)
    cache_refresh_lead_minutes: Optional[int] = Field(None, ge=1, le=1440)
    cache_refresh_interval_minutes: Optional[int] = Field(None, ge=1, le=10080)
    cache_refresh_max_entries: Optional[int] = Field(None, ge=1, le=500)
    cache_refresh_failure_cooldown_minutes: Optional[int] = Field(None, ge=1, le=10080)
    webhooks_enabled: Optional[bool] = None
    webhook_timeout_seconds: Optional[int] = Field(None, ge=1, le=30)
    webhook_max_attempts: Optional[int] = Field(None, ge=1, le=10)
    webhook_retry_backoff_seconds: Optional[int] = Field(None, ge=0, le=300)
    webhook_allow_private_targets: Optional[bool] = None

    @field_validator("tmdb_api_key", "tvdb_api_key", "omdb_api_key", "anilist_api_key")
    @classmethod
    def validate_provider_keys(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return ensure_non_blank(value, "api_key")

    @field_validator("enabled_providers")
    @classmethod
    def validate_enabled_providers(cls, value: Optional[List[str]]) -> Optional[List[str]]:
        if value is None:
            return None
        registered = providers_registry.registered_provider_names()
        for provider in value:
            if provider not in registered:
                raise ValueError(f"Unknown enabled provider: {provider}")
        return value

    @model_validator(mode="after")
    def validate_refresh_window(self):
        lead = self.cache_refresh_lead_minutes
        window = self.cache_refresh_window_minutes
        if lead is not None and window is not None and lead > window:
            raise ValueError("cache_refresh_lead_minutes must not exceed cache_refresh_window_minutes")
        if lead is None and window is not None and window < cache_refresh_defaults()["lead_minutes"]:
            raise ValueError("cache_refresh_lead_minutes must not exceed cache_refresh_window_minutes")
        return self

class CacheStatsResponse(BaseModel):
    metadata_entries: int
    image_entries: int
    search_entries: int
    expired_entries: int
    hits: int
    misses: int
    hit_rate: float
    db_size_bytes: int


class CachePurgeResponse(BaseModel):
    deleted_count: int
    deleted_metadata: int
    deleted_images: int
    deleted_searches: int
    deleted_access: int


class ProviderTestResponse(BaseModel):
    provider: str
    ok: bool


_PROVIDER_TEST_UNAVAILABLE = {
    "tmdb": "TMDB API key not configured",
    "tvdb": "TVDB API key not configured",
    "omdb": "OMDb API key not configured",
    "anilist": "AniList provider not available",
}


async def _resolve_provider_for_test(
    request: Request, db: AsyncSession, provider: str
):
    if provider == "tmdb":
        return await metadata_api._optional_tmdb(request, db)
    if provider == "tvdb":
        return await metadata_api._optional_tvdb(request, db)
    if provider == "omdb":
        return await metadata_api._optional_omdb(request, db)
    return await metadata_api._optional_anilist(request, db)


def mask_api_key(key: Optional[str]) -> Optional[str]:
    """Mask API key for secure response (show first 4 and last 4 chars)."""
    if not key or len(key) < 8:
        return key
    return f"{key[:4]}{'*' * (len(key) - 8)}{key[-4:]}"

@router.get("", response_model=SettingsResponse)
async def get_settings(
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Get current settings."""
    cache = CacheService(db)
    ttl = await cache.get_ttl_days()
    refresh_config = await get_cache_refresh_config(db)
    webhook_config = await get_webhook_config(db)

    tmdb_key_result = await db.execute(
        select(Setting).where(Setting.key == "tmdb_api_key")
    )
    tmdb_key_setting = tmdb_key_result.scalar_one_or_none()

    tvdb_key_result = await db.execute(
        select(Setting).where(Setting.key == "tvdb_api_key")
    )
    tvdb_key_setting = tvdb_key_result.scalar_one_or_none()

    omdb_key_result = await db.execute(
        select(Setting).where(Setting.key == "omdb_api_key")
    )
    omdb_key_setting = omdb_key_result.scalar_one_or_none()

    anilist_key_result = await db.execute(
        select(Setting).where(Setting.key == "anilist_api_key")
    )
    anilist_key_setting = anilist_key_result.scalar_one_or_none()

    image_cache_result = await db.execute(
        select(Setting).where(Setting.key == "image_cache_enabled")
    )
    image_cache_setting = image_cache_result.scalar_one_or_none()

    enabled_providers_result = await db.execute(
        select(Setting).where(Setting.key == "provider_enabled")
    )
    enabled_providers_setting = enabled_providers_result.scalar_one_or_none()
    enabled_providers = (
        parse_enabled_providers(enabled_providers_setting.value)
        if enabled_providers_setting
        else list(PROVIDER_ORDER)
    )
    
    tmdb_key_value = (
        decrypt_provider_key(tmdb_key_setting.value) if tmdb_key_setting else None
    )

    tvdb_key_value = (
        decrypt_provider_key(tvdb_key_setting.value)
        if tvdb_key_setting
        else (app_settings.TVDB_API_KEY or None)
    )

    omdb_key_value = (
        decrypt_provider_key(omdb_key_setting.value)
        if omdb_key_setting
        else (app_settings.OMDB_API_KEY or None)
    )

    anilist_key_value = (
        decrypt_provider_key(anilist_key_setting.value)
        if anilist_key_setting
        else (app_settings.ANILIST_API_KEY or None)
    )

    return SettingsResponse(
        tmdb_api_key=mask_api_key(tmdb_key_value),
        tvdb_api_key=mask_api_key(tvdb_key_value),
        omdb_api_key=mask_api_key(omdb_key_value),
        anilist_api_key=mask_api_key(anilist_key_value),
        enabled_providers=enabled_providers,
        cache_ttl_days=ttl,
        image_cache_enabled=image_cache_setting.value == "true" if image_cache_setting else True,
        **{f"cache_refresh_{name}": value for name, value in refresh_config.items()},
        webhooks_enabled=webhook_config["enabled"],
        webhook_timeout_seconds=webhook_config["timeout_seconds"],
        webhook_max_attempts=webhook_config["max_attempts"],
        webhook_retry_backoff_seconds=webhook_config["retry_backoff_seconds"],
        webhook_allow_private_targets=webhook_config["allow_private_targets"],
        plugins=sorted(load_plugins().keys()),
        plugins_enabled=app_settings.PLUGINS_ENABLED,
    )

@router.patch("", response_model=SettingsResponse)
async def update_settings(
    settings_update: SettingsUpdate,
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Update settings."""
    cache = CacheService(db)

    # Encrypt every submitted key before mutating the session so a missing or
    # invalid encryption key can never leave a plaintext row behind.
    encrypted_provider_keys = {}
    for key in PROVIDER_KEY_FIELDS:
        value = getattr(settings_update, key)
        if value is not None:
            encrypted_provider_keys[key] = encrypt_provider_key(value)

    if settings_update.tmdb_api_key is not None:
        result = await db.execute(select(Setting).where(Setting.key == "tmdb_api_key"))
        setting = result.scalar_one_or_none()
        if setting:
            setting.value = encrypted_provider_keys["tmdb_api_key"]
            setting.updated_at = __import__('datetime').datetime.utcnow()
        else:
            setting = Setting(
                key="tmdb_api_key", value=encrypted_provider_keys["tmdb_api_key"]
            )
            db.add(setting)
    
    if settings_update.tvdb_api_key is not None:
        result = await db.execute(select(Setting).where(Setting.key == "tvdb_api_key"))
        setting = result.scalar_one_or_none()
        if setting:
            setting.value = encrypted_provider_keys["tvdb_api_key"]
            setting.updated_at = __import__('datetime').datetime.utcnow()
        else:
            setting = Setting(
                key="tvdb_api_key", value=encrypted_provider_keys["tvdb_api_key"]
            )
            db.add(setting)

    if settings_update.omdb_api_key is not None:
        result = await db.execute(select(Setting).where(Setting.key == "omdb_api_key"))
        setting = result.scalar_one_or_none()
        if setting:
            setting.value = encrypted_provider_keys["omdb_api_key"]
            setting.updated_at = __import__('datetime').datetime.utcnow()
        else:
            setting = Setting(
                key="omdb_api_key", value=encrypted_provider_keys["omdb_api_key"]
            )
            db.add(setting)

    if settings_update.anilist_api_key is not None:
        result = await db.execute(select(Setting).where(Setting.key == "anilist_api_key"))
        setting = result.scalar_one_or_none()
        if setting:
            setting.value = encrypted_provider_keys["anilist_api_key"]
            setting.updated_at = __import__('datetime').datetime.utcnow()
        else:
            setting = Setting(
                key="anilist_api_key", value=encrypted_provider_keys["anilist_api_key"]
            )
            db.add(setting)

    if settings_update.enabled_providers is not None:
        value = serialize_enabled_providers(settings_update.enabled_providers)
        result = await db.execute(select(Setting).where(Setting.key == "provider_enabled"))
        setting = result.scalar_one_or_none()
        if setting:
            setting.value = value
            setting.updated_at = __import__('datetime').datetime.utcnow()
        else:
            db.add(Setting(key="provider_enabled", value=value))

    if settings_update.cache_ttl_days is not None:
        await cache.set_ttl_days(settings_update.cache_ttl_days)
    
    if settings_update.image_cache_enabled is not None:
        result = await db.execute(select(Setting).where(Setting.key == "image_cache_enabled"))
        setting = result.scalar_one_or_none()
        if setting:
            setting.value = "true" if settings_update.image_cache_enabled else "false"
            setting.updated_at = __import__('datetime').datetime.utcnow()
        else:
            setting = Setting(
                key="image_cache_enabled",
                value="true" if settings_update.image_cache_enabled else "false"
            )
            db.add(setting)
    
    refresh_updates = {
        name: value
        for name in cache_refresh_defaults()
        if (value := getattr(settings_update, f"cache_refresh_{name}")) is not None
    }
    if refresh_updates:
        try:
            await set_cache_refresh_config(db, refresh_updates)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    webhook_updates = {
        name: value
        for name, value in (
            ("enabled", settings_update.webhooks_enabled),
            ("timeout_seconds", settings_update.webhook_timeout_seconds),
            ("max_attempts", settings_update.webhook_max_attempts),
            ("retry_backoff_seconds", settings_update.webhook_retry_backoff_seconds),
            ("allow_private_targets", settings_update.webhook_allow_private_targets),
        )
        if value is not None
    }
    if webhook_updates:
        try:
            await set_webhook_config(db, webhook_updates)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    await db.commit()

    return await get_settings(db, current_key)

@router.post("/cache/cleanup", status_code=status.HTTP_200_OK)
async def cleanup_cache(
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Clean up expired cache entries."""
    cache = CacheService(db)
    deleted = await cache.cleanup_expired()
    return {"deleted_count": deleted}


@router.get("/cache/stats", response_model=CacheStatsResponse)
async def get_cache_stats(
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key),
):
    """Report cache entry counts, hit/miss ratio, and database size."""
    cache = CacheService(db)
    return await cache.get_stats()


@router.post("/cache/purge", response_model=CachePurgeResponse)
async def purge_cache(
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key),
):
    """Delete every cached metadata, image, and search row."""
    cache = CacheService(db)
    return await cache.purge_all()


@router.post("/providers/{provider}/test", response_model=ProviderTestResponse)
async def test_provider_connection(
    provider: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key),
):
    """Test a configured provider connection with a lightweight search."""
    if provider not in _PROVIDER_TEST_UNAVAILABLE:
        raise HTTPException(status_code=404, detail="Unknown provider")
    service = await _resolve_provider_for_test(request, db, provider)
    if service is None:
        raise HTTPException(
            status_code=503,
            detail=_PROVIDER_TEST_UNAVAILABLE[provider],
        )
    try:
        await service.search("test", "movie")
    except httpx.HTTPError:
        raise HTTPException(
            status_code=502,
            detail=f"{provider.upper()} connection failed",
        )
    return ProviderTestResponse(provider=provider, ok=True)
