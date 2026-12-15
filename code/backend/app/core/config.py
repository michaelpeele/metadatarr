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
    AUTH_DISABLED: bool = False

    # Browser UI login. Set ADMIN_USERNAME and ADMIN_PASSWORD_HASH to require a
    # password instead of an API key for the UI; the session cookie keeps the
    # browser signed in for SESSION_TTL_DAYS. API consumers keep using keys.
    ADMIN_USERNAME: Optional[str] = None
    ADMIN_PASSWORD_HASH: Optional[str] = None
    SESSION_SECRET: Optional[str] = None
    SESSION_TTL_DAYS: int = Field(default=30, ge=1, le=365)

    # Login throttling. Attempts are counted per client IP and a successful
    # login clears the counter; defaults allow 5 attempts every 15 minutes.
    LOGIN_MAX_ATTEMPTS: int = Field(default=5, ge=1)
    LOGIN_LOCKOUT_WINDOW_SECONDS: int = Field(default=900, ge=1)

    # CORS: explicit, comma-separated allow-list of origins (wildcard is not used)
    CORS_ALLOWED_ORIGINS: str = "https://metadatarr.tail0307d.ts.net,http://localhost:5253,http://127.0.0.1:5253"

    # Plex
    PLEX_TOKEN_ENCRYPTION_KEY: Optional[str] = None

    # Provider API keys stored in the Setting table
    PROVIDER_KEY_ENCRYPTION_KEY: Optional[str] = None

    # TMDB
    TMDB_API_KEY: Optional[str] = None

    # TVDB
    TVDB_API_KEY: Optional[str] = None
    TVDB_PIN: Optional[str] = None

    # OMDb
    OMDB_API_KEY: Optional[str] = None

    # AniList (optional token; public GraphQL needs no auth)
    ANILIST_API_KEY: Optional[str] = None
    DEFAULT_ENABLED_PROVIDERS: str = "tmdb,tvdb,omdb,anilist"

    # Third-party provider adapter plugins (disabled by default)
    PLUGINS_ENABLED: bool = False
    PLUGINS_PATH: str = "/data/plugins"

    # Background refresh of frequently accessed metadata cache entries
    CACHE_REFRESH_ENABLED: bool = True
    CACHE_REFRESH_THRESHOLD: int = Field(default=3, ge=2, le=1000)
    CACHE_REFRESH_WINDOW_MINUTES: int = Field(default=1440, ge=1, le=10080)
    CACHE_REFRESH_LEAD_MINUTES: int = Field(default=60, ge=1, le=1440)
    CACHE_REFRESH_INTERVAL_MINUTES: int = Field(default=15, ge=1, le=10080)
    CACHE_REFRESH_MAX_ENTRIES: int = Field(default=25, ge=1, le=500)
    CACHE_REFRESH_FAILURE_COOLDOWN_MINUTES: int = Field(default=60, ge=1, le=10080)

    # Outbound webhook notifications (disabled by default)
    WEBHOOKS_ENABLED: bool = False
    WEBHOOK_TIMEOUT_SECONDS: int = Field(default=5, ge=1, le=30)
    WEBHOOK_MAX_ATTEMPTS: int = Field(default=3, ge=1, le=10)
    WEBHOOK_RETRY_BACKOFF_SECONDS: int = Field(default=2, ge=0, le=300)
    WEBHOOK_ALLOW_PRIVATE_TARGETS: bool = False

    # Request log retention / rotation
    REQUEST_LOG_ENABLED: bool = True
    REQUEST_LOG_RETENTION_DAYS: int = Field(default=30, ge=1, le=3650)
    REQUEST_LOG_MAX_ROWS: int = Field(default=100000, ge=1000, le=10000000)
    REQUEST_LOG_SWEEP_INTERVAL_MINUTES: int = Field(default=60, ge=1, le=10080)
    REQUEST_LOG_BATCH_SIZE: int = Field(default=1000, ge=100, le=10000)

    # Per-client API rate limiting (in-memory, fixed window, per-process)
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_MAX_REQUESTS: int = Field(default=600, ge=1)
    RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60, ge=1)
    RATE_LIMIT_EXEMPT_PATHS: str = "/health,/docs,/redoc,/openapi.json"
    RATE_LIMIT_TRUST_PROXY: bool = False

    # Per-API-key quotas (in-memory, fixed window, per-process)
    RATE_LIMIT_PER_KEY_ENABLED: bool = True
    RATE_LIMIT_PER_KEY_MAX_REQUESTS: int = Field(default=300, ge=1)
    RATE_LIMIT_PER_KEY_WINDOW_SECONDS: int = Field(default=60, ge=1)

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
