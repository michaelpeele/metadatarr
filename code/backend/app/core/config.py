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
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )

settings = Settings()
