from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Boolean, Float, Index, ForeignKey, UniqueConstraint
)
from sqlalchemy.orm import relationship, declarative_base
from datetime import datetime
from typing import Optional

Base = declarative_base()

class Setting(Base):
    __tablename__ = "settings"
    
    key = Column(String(100), primary_key=True)
    value = Column(Text, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class ApiKey(Base):
    __tablename__ = "api_keys"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    key_hash = Column(String(255), nullable=False, unique=True)
    key_prefix = Column(String(16), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    revoked_at = Column(DateTime, nullable=True)
    last_used_at = Column(DateTime, nullable=True)

class CachedMetadata(Base):
    __tablename__ = "cached_metadata"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    media_type = Column(String(10), nullable=False)  # 'movie' or 'tv'
    tmdb_id = Column(Integer, nullable=False)
    provider = Column(String(20), nullable=False, default='tmdb')
    raw_json = Column(Text, nullable=False)
    fetched_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)
    hit_count = Column(Integer, nullable=False, default=0)
    
    __table_args__ = (
        UniqueConstraint('media_type', 'tmdb_id', 'provider', name='uq_cached_metadata'),
        Index('ix_cached_metadata_expires', 'expires_at'),
    )

class CachedMetadataAccess(Base):
    """Explicit read counters for cached metadata entries (background refresh input)."""

    __tablename__ = "cached_metadata_access"

    id = Column(Integer, primary_key=True, autoincrement=True)
    media_type = Column(String(10), nullable=False)
    tmdb_id = Column(Integer, nullable=False)
    provider = Column(String(20), nullable=False, default='tmdb')
    access_count = Column(Integer, nullable=False, default=1)
    window_started_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    last_accessed_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    last_refresh_attempt_at = Column(DateTime, nullable=True)
    last_refreshed_at = Column(DateTime, nullable=True)

    __table_args__ = (
        UniqueConstraint(
            'media_type', 'tmdb_id', 'provider',
            name='uq_cached_metadata_access',
        ),
        Index('ix_cached_metadata_access_window', 'window_started_at'),
        Index('ix_cached_metadata_access_last_accessed', 'last_accessed_at'),
        Index('ix_cached_metadata_access_attempt', 'last_refresh_attempt_at'),
    )


class CachedSearch(Base):
    """Cached provider search results keyed by provider/query/media/year/page."""

    __tablename__ = "cached_searches"

    id = Column(Integer, primary_key=True, autoincrement=True)
    provider = Column(String(20), nullable=False)
    query = Column(String(500), nullable=False)
    search_type = Column(String(50), nullable=False)
    language = Column(String(10), nullable=False, default='en-US')
    page = Column(Integer, nullable=False, default=1)
    year = Column(Integer, nullable=False, default=0)
    results_json = Column(Text, nullable=False)
    total_results = Column(Integer, nullable=False, default=0)
    fetched_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)
    hit_count = Column(Integer, nullable=False, default=0)

    __table_args__ = (
        UniqueConstraint(
            'provider', 'query', 'search_type', 'language', 'page', 'year',
            name='uq_cached_searches',
        ),
        Index('ix_cached_searches_expires', 'expires_at'),
    )


class RequestLog(Base):
    """One row per handled request, used for stats and retention/rotation."""

    __tablename__ = "request_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    method = Column(String(10), nullable=False)
    path = Column(String(500), nullable=False)  # path only, never the query string
    status_code = Column(Integer, nullable=False)
    latency_ms = Column(Integer, nullable=True)
    api_key_id = Column(Integer, ForeignKey('api_keys.id'), nullable=True)
    client_host = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_request_log_created_at', 'created_at'),
    )


class WebhookSubscription(Base):
    """Outbound consumer subscription for cache-updated notifications."""

    __tablename__ = "webhook_subscriptions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    url = Column(Text, nullable=False)
    description = Column(String(500), nullable=True)
    signing_secret = Column(Text, nullable=False)  # Fernet-encrypted at rest
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    deliveries = relationship(
        "WebhookDelivery",
        back_populates="subscription",
        cascade="all, delete-orphan",
    )


class WebhookDelivery(Base):
    """One row per attempted webhook event delivery."""

    __tablename__ = "webhook_deliveries"

    id = Column(String(36), primary_key=True)  # stable UUID string
    subscription_id = Column(
        Integer,
        ForeignKey("webhook_subscriptions.id", ondelete="CASCADE"),
        nullable=False,
    )
    event_type = Column(String(50), nullable=False, default="cache.updated")
    media_type = Column(String(20), nullable=False)
    provider = Column(String(20), nullable=False)
    provider_item_id = Column(Integer, nullable=False)
    payload = Column(Text, nullable=False)  # exact JSON request body
    status = Column(String(20), nullable=False, default="pending")
    attempt_count = Column(Integer, nullable=False, default=0)
    response_status = Column(Integer, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)

    subscription = relationship("WebhookSubscription", back_populates="deliveries")

    __table_args__ = (
        Index('ix_webhook_deliveries_subscription', 'subscription_id'),
        Index('ix_webhook_deliveries_status', 'status'),
        Index('ix_webhook_deliveries_created_at', 'created_at'),
    )


class CachedImage(Base):
    __tablename__ = "cached_images"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    image_path = Column(String(500), nullable=False, unique=True)  # TMDB path like /xBHvZcjRiWyobQ9kxBhO6B2dtRI.jpg
    provider = Column(String(20), nullable=False, default='tmdb')
    content_type = Column(String(50), nullable=False)  # 'image/jpeg', 'image/webp'
    file_size = Column(Integer, nullable=False)
    file_path = Column(String(500), nullable=False)  # Local filesystem path
    fetched_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)
    hit_count = Column(Integer, nullable=False, default=0)
    
    __table_args__ = (
        Index('ix_cached_images_expires', 'expires_at'),
    )

class ManualMatch(Base):
    __tablename__ = "manual_matches"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    source_id = Column(Integer, ForeignKey('registered_sources.id', ondelete='CASCADE'), nullable=False)
    media_type = Column(String(10), nullable=False)  # 'movie' or 'tv'
    local_title = Column(String(500), nullable=False)
    local_year = Column(Integer, nullable=True)
    local_folder_path = Column(String(1000), nullable=False)
    tmdb_id = Column(Integer, nullable=False)
    matched_at = Column(DateTime, default=datetime.utcnow)
    matched_by = Column(String(100), nullable=True)  # 'ui' or 'api'
    
    __table_args__ = (
        UniqueConstraint('source_id', 'media_type', 'local_folder_path', name='uq_manual_match'),
        Index('ix_manual_matches_tmdb', 'tmdb_id'),
    )
    
    source = relationship("RegisteredSource", back_populates="matches")

class RegisteredSource(Base):
    __tablename__ = "registered_sources"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200), nullable=False, unique=True)
    source_type = Column(String(50), nullable=False)  # 'curatarr', 'splitarr', 'manual', 'plex'
    base_path = Column(String(1000), nullable=False)  # Container path to media root
    host_path = Column(String(1000), nullable=True)   # Host path for path translation
    is_active = Column(Boolean, default=True, nullable=False)
    registered_at = Column(DateTime, default=datetime.utcnow)
    last_scanned_at = Column(DateTime, nullable=True)
    
    matches = relationship("ManualMatch", back_populates="source", cascade="all, delete-orphan")

class ScanFingerprint(Base):
    __tablename__ = "scan_fingerprints"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_id = Column(Integer, ForeignKey('registered_sources.id', ondelete='CASCADE'), nullable=False)
    folder_key = Column(String(1000), nullable=False)
    fingerprint = Column(String(64), nullable=True)
    entry_count = Column(Integer, nullable=True)
    mapped_count = Column(Integer, nullable=True)
    dir_mtime = Column(Float, nullable=True)
    last_attempt_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint('source_id', 'folder_key', name='uq_scan_fingerprint'),
        Index('ix_scan_fingerprints_source', 'source_id'),
    )