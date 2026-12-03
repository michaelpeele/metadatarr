"""Outbound webhook subscriptions and cache-updated delivery.

The service keeps the request path cheap: ``emit_cache_write_event`` only
persists one delivery row per active subscription and schedules the outbound
POST as an ``asyncio`` task. Delivery re-validates the target on every attempt,
signs the exact stored JSON body with HMAC-SHA256, and records bounded retries.
"""

import asyncio
import hashlib
import hmac
import ipaddress
import json
import logging
import socket
import uuid
from datetime import datetime
from typing import Any, Awaitable, Callable, Dict, List, Optional
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings as app_settings
from app.core.crypto import decrypt_webhook_secret
from app.core.database import async_session_maker
from app.models import Setting, WebhookDelivery, WebhookSubscription

logger = logging.getLogger(__name__)

EVENT_TYPE = "cache.updated"
SIGNATURE_HEADER = "X-MetaDatarr-Signature"
EVENT_HEADER = "X-MetaDatarr-Event"
DELIVERY_HEADER = "X-MetaDatarr-Delivery"

CONFIG_KEYS = {
    "webhooks_enabled": "enabled",
    "webhook_timeout_seconds": "timeout_seconds",
    "webhook_max_attempts": "max_attempts",
    "webhook_retry_backoff_seconds": "retry_backoff_seconds",
    "webhook_allow_private_targets": "allow_private_targets",
}

INT_BOUNDS = {
    "timeout_seconds": (1, 30),
    "max_attempts": (1, 10),
    "retry_backoff_seconds": (0, 300),
}

# Background tasks are referenced here so they are not garbage-collected while
# still running. The done callback logs failures and drops the reference.
_background_tasks: set = set()


def default_config() -> Dict[str, Any]:
    """Env-backed defaults, also used to fill missing Setting rows."""
    return {
        "enabled": bool(app_settings.WEBHOOKS_ENABLED),
        "timeout_seconds": app_settings.WEBHOOK_TIMEOUT_SECONDS,
        "max_attempts": app_settings.WEBHOOK_MAX_ATTEMPTS,
        "retry_backoff_seconds": app_settings.WEBHOOK_RETRY_BACKOFF_SECONDS,
        "allow_private_targets": bool(app_settings.WEBHOOK_ALLOW_PRIVATE_TARGETS),
    }


def _coerce_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def validate_webhook_config(values: Dict[str, Any]) -> Dict[str, Any]:
    """Validate persisted/env values and return a complete config dictionary."""
    config = default_config()
    for name, value in (values or {}).items():
        if name in config:
            config[name] = value

    config["enabled"] = _coerce_bool(config["enabled"])
    config["allow_private_targets"] = _coerce_bool(config["allow_private_targets"])
    for name, (minimum, maximum) in INT_BOUNDS.items():
        try:
            parsed = int(config[name])
        except (TypeError, ValueError):
            raise ValueError(f"{name} must be an integer between {minimum} and {maximum}")
        if not minimum <= parsed <= maximum:
            raise ValueError(f"{name} must be between {minimum} and {maximum}")
        config[name] = parsed
    return config


async def get_webhook_config(db: AsyncSession) -> Dict[str, Any]:
    """Read webhook settings, falling back to env defaults."""
    result = await db.execute(select(Setting).where(Setting.key.in_(list(CONFIG_KEYS))))
    stored = {
        CONFIG_KEYS[row.key]: row.value
        for row in result.scalars().all()
        if row.key in CONFIG_KEYS
    }
    return validate_webhook_config(stored)


async def set_webhook_config(
    db: AsyncSession, updates: Dict[str, Any]
) -> Dict[str, Any]:
    """Persist validated webhook settings and return the full config."""
    unknown = set(updates or {}) - set(default_config())
    if unknown:
        raise ValueError(f"Unknown webhook setting: {sorted(unknown)[0]}")

    current = await get_webhook_config(db)
    config = validate_webhook_config({**current, **updates})

    result = await db.execute(select(Setting).where(Setting.key.in_(list(CONFIG_KEYS))))
    rows = {row.key: row for row in result.scalars().all()}
    for key, name in CONFIG_KEYS.items():
        if name not in updates:
            continue
        value = config[name]
        serialized = "true" if value is True else "false" if value is False else str(value)
        row = rows.get(key)
        if row:
            row.value = serialized
            row.updated_at = datetime.utcnow()
        else:
            db.add(Setting(key=key, value=serialized))
    await db.commit()
    return config


def _is_forbidden_address(address: str) -> bool:
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return True
    return any(
        (
            parsed.is_loopback,
            parsed.is_private,
            parsed.is_link_local,
            parsed.is_multicast,
            parsed.is_reserved,
            parsed.is_unspecified,
        )
    )


def _resolve_addresses(hostname: str) -> List[str]:
    try:
        infos = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError("Webhook URL hostname could not be resolved") from exc
    addresses = []
    for info in infos:
        address = info[4][0]
        if address not in addresses:
            addresses.append(address)
    return addresses


def validate_target_url(url: str, *, allow_private_targets: bool = False) -> str:
    """Validate an outbound webhook URL and enforce the SSRF guard.

    Only http/https URLs without userinfo are accepted. Unless explicitly opted
    in, every resolved address must be public (no loopback, private, link-local,
    multicast, reserved, or unspecified address).
    """
    candidate = (url or "").strip()
    if not candidate:
        raise ValueError("Webhook URL is required")

    parts = urlsplit(candidate)
    if parts.scheme not in {"http", "https"}:
        raise ValueError("Webhook URL must use http or https")
    if not parts.hostname:
        raise ValueError("Webhook URL must include a hostname")
    if parts.username or parts.password:
        raise ValueError("Webhook URL must not include username or password")

    if allow_private_targets:
        return candidate

    for address in _resolve_addresses(parts.hostname):
        if _is_forbidden_address(address):
            raise ValueError("Webhook URL targets a private or reserved address")
    return candidate


def sanitize_url(url: str) -> str:
    """Return the URL without any userinfo component."""
    parts = urlsplit(url or "")
    if not parts.username and not parts.password:
        return url or ""
    hostname = parts.hostname or ""
    if ":" in hostname and not hostname.startswith("["):
        hostname = f"[{hostname}]"
    netloc = hostname
    if parts.port:
        netloc = f"{netloc}:{parts.port}"
    return parts._replace(netloc=netloc).geturl()


def build_event_payload(
    *,
    delivery_id: str,
    provider: str,
    media_type: str,
    provider_item_id: int,
    fetched_at: datetime,
    expires_at: datetime,
    occurred_at: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Build the documented ``cache.updated`` JSON payload."""
    return {
        "event": EVENT_TYPE,
        "delivery_id": delivery_id,
        "provider": provider,
        "media_type": media_type,
        "provider_item_id": provider_item_id,
        "fetched_at": fetched_at.isoformat(),
        "expires_at": expires_at.isoformat(),
        "occurred_at": (occurred_at or datetime.utcnow()).isoformat(),
    }


def _signature(secret: str, body: str) -> str:
    digest = hmac.new(
        secret.encode("utf-8"), body.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return f"sha256={digest}"


def _task_done(task: asyncio.Task) -> None:
    _background_tasks.discard(task)
    try:
        exc = task.exception()
    except asyncio.CancelledError:
        return
    if exc is not None:
        logger.warning("Webhook delivery task failed (%s)", type(exc).__name__)


def schedule_delivery(delivery_id: str) -> asyncio.Task:
    """Schedule one delivery in the background and track the task."""
    task = asyncio.create_task(
        deliver_delivery(delivery_id), name=f"metadatarr-webhook-{delivery_id}"
    )
    _background_tasks.add(task)
    task.add_done_callback(_task_done)
    return task


async def emit_cache_write_event(
    *,
    media_type: str,
    provider: str,
    provider_item_id: int,
    fetched_at: datetime,
    expires_at: datetime,
) -> List[str]:
    """Create one delivery row per active subscription and schedule delivery.

    Returns the created delivery ids. This runs after the cache commit; a
    failure here is caught by the caller and never fails the cache write.
    """
    async with async_session_maker() as db:
        config = await get_webhook_config(db)
        if not config["enabled"]:
            return []

        result = await db.execute(
            select(WebhookSubscription).where(
                WebhookSubscription.is_active.is_(True)
            )
        )
        subscriptions = result.scalars().all()
        if not subscriptions:
            return []

        occurred_at = datetime.utcnow()
        delivery_ids: List[str] = []
        for subscription in subscriptions:
            delivery_id = str(uuid.uuid4())
            payload = build_event_payload(
                delivery_id=delivery_id,
                provider=provider,
                media_type=media_type,
                provider_item_id=provider_item_id,
                fetched_at=fetched_at,
                expires_at=expires_at,
                occurred_at=occurred_at,
            )
            db.add(
                WebhookDelivery(
                    id=delivery_id,
                    subscription_id=subscription.id,
                    event_type=EVENT_TYPE,
                    media_type=media_type,
                    provider=provider,
                    provider_item_id=provider_item_id,
                    payload=json.dumps(payload),
                    status="pending",
                    attempt_count=0,
                )
            )
            delivery_ids.append(delivery_id)

        await db.commit()

    for delivery_id in delivery_ids:
        schedule_delivery(delivery_id)
    return delivery_ids


async def _load_delivery(
    db: AsyncSession, delivery_id: str
) -> Optional[tuple[WebhookDelivery, WebhookSubscription]]:
    result = await db.execute(
        select(WebhookDelivery).where(WebhookDelivery.id == delivery_id)
    )
    delivery = result.scalar_one_or_none()
    if delivery is None:
        return None

    subscription_result = await db.execute(
        select(WebhookSubscription).where(
            WebhookSubscription.id == delivery.subscription_id
        )
    )
    subscription = subscription_result.scalar_one_or_none()
    if subscription is None:
        return None
    return delivery, subscription


async def deliver_delivery(
    delivery_id: str,
    *,
    client: Optional[httpx.AsyncClient] = None,
    sleep: Optional[Callable[[float], Awaitable[None]]] = None,
) -> Optional[Dict[str, Any]]:
    """Deliver one stored webhook event with bounded retries.

    ``client`` and ``sleep`` are injectable test seams. Every attempt is
    persisted on the delivery row; the target URL is re-validated immediately
    before each outbound POST.
    """
    sleep = sleep or asyncio.sleep

    async with async_session_maker() as db:
        loaded = await _load_delivery(db, delivery_id)
        if loaded is None:
            return None
        delivery, subscription = loaded

        config = await get_webhook_config(db)
        secret = decrypt_webhook_secret(subscription.signing_secret)
        body = delivery.payload
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "MetaDatarr-Webhooks/1.0",
            EVENT_HEADER: delivery.event_type,
            DELIVERY_HEADER: delivery.id,
            SIGNATURE_HEADER: _signature(secret or "", body),
        }

        owns_client = client is None
        if owns_client:
            client = httpx.AsyncClient(
                follow_redirects=False,
                timeout=config["timeout_seconds"],
            )

        max_attempts = config["max_attempts"]
        response_status: Optional[int] = None
        last_error: Optional[str] = None
        status = "failed"

        try:
            for attempt in range(1, max_attempts + 1):
                try:
                    validate_target_url(
                        subscription.url,
                        allow_private_targets=config["allow_private_targets"],
                    )
                except ValueError as exc:
                    last_error = str(exc)
                    break

                delivery.attempt_count = attempt
                response_status = None
                last_error = None
                retryable = False

                try:
                    response = await client.post(
                        subscription.url,
                        content=body.encode("utf-8"),
                        headers=headers,
                    )
                    response_status = response.status_code
                    delivery.response_status = response_status
                    if 200 <= response_status < 300:
                        status = "success"
                        break
                    if response_status == 429 or 500 <= response_status < 600:
                        retryable = True
                        last_error = f"HTTP {response_status}"
                    else:
                        last_error = f"HTTP {response_status}"
                except httpx.RequestError as exc:
                    retryable = True
                    response_status = None
                    delivery.response_status = None
                    last_error = type(exc).__name__
                except Exception as exc:  # never let one delivery crash the task
                    retryable = False
                    last_error = type(exc).__name__

                delivery.status = "pending"
                delivery.error = last_error
                delivery.updated_at = datetime.utcnow()
                await db.commit()

                if not retryable or attempt >= max_attempts:
                    break

                backoff = config["retry_backoff_seconds"] * (2 ** (attempt - 1))
                if backoff:
                    await sleep(backoff)

            delivery.status = status
            delivery.error = None if status == "success" else last_error
            delivery.response_status = response_status
            delivery.completed_at = datetime.utcnow()
            delivery.updated_at = datetime.utcnow()
            await db.commit()
        finally:
            if owns_client and client is not None:
                await client.aclose()

        return {
            "id": delivery.id,
            "status": delivery.status,
            "attempt_count": delivery.attempt_count,
            "response_status": delivery.response_status,
        }


async def send_test_delivery(subscription_id: int) -> Optional[Dict[str, Any]]:
    """Create and synchronously deliver one test event for a subscription."""
    async with async_session_maker() as db:
        result = await db.execute(
            select(WebhookSubscription).where(WebhookSubscription.id == subscription_id)
        )
        subscription = result.scalar_one_or_none()
        if subscription is None:
            return None

        now = datetime.utcnow()
        delivery_id = str(uuid.uuid4())
        payload = build_event_payload(
            delivery_id=delivery_id,
            provider="test",
            media_type="test",
            provider_item_id=0,
            fetched_at=now,
            expires_at=now,
            occurred_at=now,
        )
        db.add(
            WebhookDelivery(
                id=delivery_id,
                subscription_id=subscription.id,
                event_type=EVENT_TYPE,
                media_type="test",
                provider="test",
                provider_item_id=0,
                payload=json.dumps(payload),
                status="pending",
                attempt_count=0,
            )
        )
        await db.commit()

    delivery = await deliver_delivery(delivery_id)
    if delivery is None:
        return None
    return delivery
