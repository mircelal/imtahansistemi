"""Payment API schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ORMModel


class WalletTopupCreate(BaseModel):
    course_id: int
    amount: float = Field(gt=0, description="AZN məbləği")
    return_url: str | None = None
    cancel_url: str | None = None


class PublicTicketCheckoutCreate(BaseModel):
    buyer_name: str = Field(min_length=1, max_length=255)
    buyer_email: EmailStr
    buyer_phone: str | None = Field(default=None, max_length=64)
    quantity: int = Field(ge=1, default=1)
    notes: str | None = None
    return_url: str | None = None
    cancel_url: str | None = None


class StudentTicketCheckoutCreate(BaseModel):
    quantity: int = Field(ge=1, default=1)
    notes: str | None = None
    return_url: str | None = None
    cancel_url: str | None = None
    idempotency_key: str | None = Field(default=None, max_length=128)


class PaymentIntentOut(ORMModel):
    id: int
    public_id: str
    purpose: str
    amount_cents: int
    currency: str
    status: str
    driver: str
    external_id: str | None = None
    checkout_url: str | None = None
    course_id: int | None = None
    ticket_order_id: int | None = None
    buyer_email: str | None = None
    meta: dict[str, Any] | None = None
    paid_at: datetime | None = None
    created_at: datetime


class CheckoutResponse(BaseModel):
    intent: PaymentIntentOut
    checkout_url: str
    driver: str


class ProviderStatus(BaseModel):
    id: str
    label: str
    configured: bool
    enabled: bool


class PayriffCredentialsOut(BaseModel):
    merchant_id: str | None = None
    secret_configured: bool = False
    secret_hint: str | None = None
    api_base: str | None = None
    source: str | None = None


class EpointCredentialsOut(BaseModel):
    public_key: str | None = None
    private_configured: bool = False
    private_hint: str | None = None
    source: str | None = None


class KapitalCredentialsOut(BaseModel):
    username: str | None = None
    password_configured: bool = False
    password_hint: str | None = None
    test_mode: bool = True
    source: str | None = None


class PaymentSettingsOut(BaseModel):
    active_driver: str
    drivers: list[str]
    enabled_drivers: list[str]
    providers: list[ProviderStatus]
    config: dict[str, Any]
    wallet_enabled: bool
    payriff_configured: bool
    payriff: PayriffCredentialsOut | None = None
    epoint_configured: bool = False
    epoint: EpointCredentialsOut | None = None
    kapital_configured: bool = False
    kapital: KapitalCredentialsOut | None = None
    mock_available: bool = True
    web_checkout_base: str | None = None


class PaymentSettingsUpdate(BaseModel):
    active_driver: str
    config: dict[str, Any] = Field(default_factory=dict)
    wallet_enabled: bool | None = None
    enabled_drivers: list[str] | None = None
    payriff_merchant_id: str | None = None
    payriff_secret_key: str | None = None
    payriff_api_base: str | None = None
    epoint_public_key: str | None = None
    epoint_private_key: str | None = None
    kapital_username: str | None = None
    kapital_password: str | None = None
    kapital_test_mode: bool | None = None


class WebPayLinkOut(BaseModel):
    """Mobil tətbiq üçün — ödəniş saytda (IAP yox, Apple/Google faiz yox)."""

    checkout_url: str
    ticket_id: int
    channel: str = "web"
