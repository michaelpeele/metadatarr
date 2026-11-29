from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional

class Settings(BaseSettings):
    PROJECT_NAME: str = "MetaDatarr"
    API_V1_STR: str = "/v1"
    
    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:////data/metadatarr.db"
    
    # Image cache storage
    IMAGE_CACHE_DIR: str = "/data/image_cache"
    
    # Auth
    INITIAL_API_KEY: Optional[str] = None

    # Plex
    PLEX_TOKEN_ENCRYPTION_KEY: Optional[str] = None

    # Provider API keys stored in the Setting table
    PROVIDER_KEY_ENCRYPTION_KEY: Optional[str] = None

    # TVDB
    TVDB_API_KEY: Optional[str] = None
    TVDB_PIN: Optional[str] = None

    # OMDb
    OMDB_API_KEY: Optional[str] = None

    # AniList (optional token; public GraphQL needs no auth)
    ANILIST_API_KEY: Optional[str] = None
    DEFAULT_ENABLED_PROVIDERS: str = "tmdb,tvdb,omdb,anilist"

    # Background refresh of frequently accessed metadata cache entries
    CACHE_REFRESH_ENABLED: bool = True
    CACHE_REFRESH_THRESHOLD: int = Field(default=3, ge=2, le=1000)
    CACHE_REFRESH_WINDOW_MINUTES: int = Field(default=1440, ge=1, le=10080)
    CACHE_REFRESH_LEAD_MINUTES: int = Field(default=60, ge=1, le=1440)
    CACHE_REFRESH_INTERVAL_MINUTES: int = Field(default=15, ge=1, le=10080)
    CACHE_REFRESH_MAX_ENTRIES: int = Field(default=25, ge=1, le=500)
    CACHE_REFRESH_FAILURE_COOLDOWN_MINUTES: int = Field(default=60, ge=1, le=10080)

    @model_validator(mode="after")
    def _validate_cache_refresh_window(self):
        if self.CACHE_REFRESH_LEAD_MINUTES > self.CACHE_REFRESH_WINDOW_MINUTES:
            raise ValueError("CACHE_REFRESH_LEAD_MINUTES must not exceed CACHE_REFRESH_WINDOW_MINUTES")
        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )

settings = Settings()
