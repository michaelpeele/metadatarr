"""Authenticated CRUD and test-send routes for outbound webhooks."""

import secrets
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.settings import mask_api_key
from app.core.crypto import (
    decrypt_webhook_secret,
    encrypt_webhook_secret,
)
from app.core.database import get_db
from app.core.security import get_current_api_key
from app.core.validation import ensure_non_blank
from app.models import WebhookSubscription
from app.services import webhooks as webhook_service
from app.services.webhooks import (
    get_webhook_config,
    sanitize_url,
    validate_target_url,
)

router = APIRouter()

MAX_URL_LENGTH = 2000
MAX_SECRET_LENGTH = 500


def _blank_to_none(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    value = value.strip()
    return value or None


class WebhookSubscriptionCreate(BaseModel):
    url: str = Field(..., min_length=1, max_length=MAX_URL_LENGTH)
    description: Optional[str] = Field(None, max_length=500)
    signing_secret: Optional[str] = Field(None, min_length=1, max_length=MAX_SECRET_LENGTH)
    is_active: bool = True

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        return ensure_non_blank(value, "url")

    @field_validator("signing_secret", mode="before")
    @classmethod
    def normalize_secret(cls, value: Optional[str]) -> Optional[str]:
        return _blank_to_none(value)


class WebhookSubscriptionUpdate(BaseModel):
    url: Optional[str] = Field(None, min_length=1, max_length=MAX_URL_LENGTH)
    description: Optional[str] = Field(None, max_length=500)
    signing_secret: Optional[str] = Field(None, min_length=1, max_length=MAX_SECRET_LENGTH)
    is_active: Optional[bool] = None

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return ensure_non_blank(value, "url")

    @field_validator("signing_secret", mode="before")
    @classmethod
    def normalize_secret(cls, value: Optional[str]) -> Optional[str]:
        return _blank_to_none(value)


class WebhookSubscriptionResponse(BaseModel):
    id: int
    url: str
    description: Optional[str] = None
    signing_secret: Optional[str] = None
    is_active: bool
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class WebhookTestResponse(BaseModel):
    delivery_id: str
    status: str


def _masked_secret(subscription: WebhookSubscription) -> Optional[str]:
    try:
        plaintext = decrypt_webhook_secret(subscription.signing_secret)
    except RuntimeError:
        return None
    if not plaintext:
        return plaintext
    # ``mask_api_key`` returns short values unchanged, but a webhook secret must
    # never be echoed in plaintext even when the caller chose a short value.
    if len(plaintext) < 8:
        return "*" * len(plaintext)
    return mask_api_key(plaintext)


def _to_response(subscription: WebhookSubscription) -> WebhookSubscriptionResponse:
    return WebhookSubscriptionResponse(
        id=subscription.id,
        url=sanitize_url(subscription.url),
        description=subscription.description,
        signing_secret=_masked_secret(subscription),
        is_active=subscription.is_active,
        created_at=subscription.created_at,
        updated_at=subscription.updated_at,
    )


async def _validate_url(db: AsyncSession, url: str) -> str:
    config = await get_webhook_config(db)
    try:
        return validate_target_url(
            url, allow_private_targets=config["allow_private_targets"]
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )


async def _get_subscription(db: AsyncSession, webhook_id: int) -> WebhookSubscription:
    result = await db.execute(
        select(WebhookSubscription).where(WebhookSubscription.id == webhook_id)
    )
    subscription = result.scalar_one_or_none()
    if subscription is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Webhook not found"
        )
    return subscription


@router.get("", response_model=List[WebhookSubscriptionResponse])
async def list_webhooks(
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key),
):
    """List webhook subscriptions with masked signing secrets."""
    result = await db.execute(
        select(WebhookSubscription).order_by(WebhookSubscription.id)
    )
    return [_to_response(row) for row in result.scalars().all()]


@router.post(
    "", response_model=WebhookSubscriptionResponse, status_code=status.HTTP_201_CREATED
)
async def create_webhook(
    payload: WebhookSubscriptionCreate,
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key),
):
    """Create a webhook subscription; a random secret is generated if omitted."""
    url = await _validate_url(db, payload.url)
    secret = payload.signing_secret or secrets.token_urlsafe(32)
    subscription = WebhookSubscription(
        url=url,
        description=payload.description,
        signing_secret=encrypt_webhook_secret(secret),
        is_active=payload.is_active,
    )
    db.add(subscription)
    await db.commit()
    await db.refresh(subscription)
    return _to_response(subscription)


@router.patch("/{webhook_id}", response_model=WebhookSubscriptionResponse)
async def update_webhook(
    webhook_id: int,
    payload: WebhookSubscriptionUpdate,
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key),
):
    """Update a webhook URL, description, active flag, or signing secret."""
    subscription = await _get_subscription(db, webhook_id)

    if payload.url is not None:
        subscription.url = await _validate_url(db, payload.url)
    if payload.description is not None:
        subscription.description = payload.description
    if payload.is_active is not None:
        subscription.is_active = payload.is_active
    if payload.signing_secret is not None:
        subscription.signing_secret = encrypt_webhook_secret(payload.signing_secret)

    subscription.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(subscription)
    return _to_response(subscription)


@router.delete("/{webhook_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_webhook(
    webhook_id: int,
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key),
):
    """Delete a webhook subscription and its delivery log rows."""
    subscription = await _get_subscription(db, webhook_id)
    await db.delete(subscription)
    await db.commit()


@router.post("/{webhook_id}/test", response_model=WebhookTestResponse)
async def test_webhook(
    webhook_id: int,
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key),
):
    """Send one test delivery and return its delivery id and status."""
    await _get_subscription(db, webhook_id)
    delivery = await webhook_service.send_test_delivery(webhook_id)
    if delivery is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Webhook not found"
        )
    return WebhookTestResponse(
        delivery_id=delivery["id"], status=delivery["status"]
    )
