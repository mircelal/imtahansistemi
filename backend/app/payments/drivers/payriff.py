"""Payriff Gateway API V3 — hosted ödəniş səhifəsi (redirect).

Docs: https://docs.payriff.com/
Base: https://api.payriff.com/api/v3
Auth: Authorization header = merchant secret key
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
from fastapi import HTTPException
from starlette.requests import Request

from app.payments.base import CheckoutSession, PaymentStatus, WebhookEvent
from app.payments.settings_store import resolve_payriff_credentials

logger = logging.getLogger(__name__)

API_BASE_DEFAULT = "https://api.payriff.com/api/v3"
SUCCESS_CODES = {"00000", "00"}


def _amount_azn(cents: int) -> float:
    return round(int(cents) / 100.0, 2)


def _map_status(payment_status: str) -> str:
    s = (payment_status or "").strip().upper()
    if s in {"APPROVED", "PAID", "PREAUTH_APPROVED"}:
        return "paid"
    if s in {"CREATED"}:
        return "pending"
    if s in {"CANCELED", "CANCELLED", "DECLINED", "EXPIRED", "FAILED"}:
        return "failed"
    if s in {"REFUNDED", "REVERSE", "PARTIAL_REFUND"}:
        return "cancelled"
    return "failed"


class PayriffPaymentDriver:
    name = "payriff"

    def _creds(self) -> dict[str, str | None]:
        return resolve_payriff_credentials()

    def _configured(self) -> bool:
        return bool((self._creds().get("secret_key") or "").strip())

    def _api_base(self) -> str:
        base = (self._creds().get("api_base") or API_BASE_DEFAULT).rstrip("/")
        # Allow legacy env pointing at host without /api/v3
        if base.endswith("/api/v2") or base.endswith("/api/v2/checkout"):
            return API_BASE_DEFAULT
        if "/api/v3" not in base:
            return API_BASE_DEFAULT
        return base

    def _headers(self) -> dict[str, str]:
        secret = (self._creds().get("secret_key") or "").strip()
        return {
            "Authorization": secret,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _raise_if_not_configured(self) -> None:
        if not self._configured():
            raise HTTPException(
                status_code=503,
                detail="Payriff konfiqurasiya olunmayıb (Sistem ayarları → Secret Key)",
            )

    async def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{self._api_base()}{path}"
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.request(method, url, headers=self._headers(), json=body)
        try:
            data = resp.json()
        except Exception as exc:
            raise HTTPException(
                status_code=502,
                detail=f"Payriff cavabı JSON deyil (HTTP {resp.status_code})",
            ) from exc
        if not isinstance(data, dict):
            raise HTTPException(status_code=502, detail="Payriff cavabı gözlənilən formatda deyil")
        return data

    def _api_ok(self, resp: dict[str, Any]) -> bool:
        return str(resp.get("code") or "") in SUCCESS_CODES

    def _api_error(self, resp: dict[str, Any], fallback: str) -> str:
        msg = str(resp.get("message") or resp.get("internalMessage") or fallback).strip()
        code = str(resp.get("code") or "")
        if code and code not in SUCCESS_CODES:
            msg = f"{msg} [code: {code}]"
        return msg

    async def create_checkout(
        self,
        intent: Any,
        *,
        return_url: str,
        cancel_url: str,
    ) -> CheckoutSession:
        self._raise_if_not_configured()
        amount = _amount_azn(int(intent.amount_cents))
        currency = (getattr(intent, "currency", None) or "AZN").upper()
        if currency not in {"AZN", "USD", "EUR"}:
            currency = "AZN"
        desc = f"Ödəniş {getattr(intent, 'public_id', '')}"
        body = {
            "amount": amount,
            "language": "AZ",
            "currency": currency,
            "description": desc,
            "callbackUrl": return_url,
            "cardSave": False,
            "operation": "PURCHASE",
            "metadata": {
                "intent_public_id": str(getattr(intent, "public_id", "")),
                "purpose": str(getattr(intent, "purpose", "")),
                "cancel_url": cancel_url,
            },
        }
        merchant = (self._creds().get("merchant_id") or "").strip()
        if merchant:
            body["metadata"]["merchant"] = merchant

        try:
            resp = await self._request("POST", "/orders", body)
        except HTTPException:
            raise
        except Exception as exc:
            logger.exception("Payriff create order failed")
            raise HTTPException(status_code=502, detail=f"Payriff xətası: {exc}") from exc

        if not self._api_ok(resp):
            raise HTTPException(status_code=502, detail=self._api_error(resp, "Payriff sifariş yaradıla bilmədi"))

        payload = resp.get("payload") if isinstance(resp.get("payload"), dict) else {}
        order_id = str(payload.get("orderId") or "")
        payment_url = payload.get("paymentUrl")
        if not order_id or not payment_url:
            raise HTTPException(status_code=502, detail="Payriff cavabında orderId/paymentUrl yoxdur")

        return CheckoutSession(
            checkout_url=str(payment_url),
            external_id=order_id,
            raw={"payriff": payload, "cancel_url": cancel_url},
        )

    def _extract_order_id(self, body: dict[str, Any]) -> str:
        payload = body.get("payload") if isinstance(body.get("payload"), dict) else {}
        for key in ("orderId", "orderID", "order_id", "paymentId"):
            for src in (body, payload):
                val = src.get(key)
                if val:
                    return str(val).strip()
        return ""

    async def parse_webhook(self, request: Request) -> WebhookEvent:
        self._raise_if_not_configured()
        raw_body = await request.body()
        body: dict[str, Any] = {}
        if raw_body:
            try:
                import json

                parsed = json.loads(raw_body.decode() or "{}")
                if isinstance(parsed, dict):
                    body = parsed
            except Exception:
                body = dict(await request.form())  # type: ignore[arg-type]
        if not body:
            body = dict(request.query_params)

        order_id = self._extract_order_id(body)
        if not order_id:
            raise HTTPException(status_code=400, detail="Payriff orderId tapılmadı")

        # Trusted status from Order Information API
        try:
            status_info = await self.fetch_status(order_id)
            status = status_info.status
            amount_cents = status_info.amount_cents
            raw = status_info.raw or body
        except HTTPException:
            status_raw = str(
                body.get("paymentStatus")
                or body.get("status")
                or (body.get("payload") or {}).get("paymentStatus")
                or ""
            )
            status = _map_status(status_raw)
            amount = body.get("amount")
            amount_cents = None
            if amount is not None:
                try:
                    amount_cents = int(round(float(amount) * 100))
                except (TypeError, ValueError):
                    amount_cents = None
            raw = body

        return WebhookEvent(external_id=order_id, status=status, amount_cents=amount_cents, raw=raw)

    async def fetch_status(self, external_id: str) -> PaymentStatus:
        self._raise_if_not_configured()
        external_id = (external_id or "").strip()
        if not external_id:
            raise HTTPException(status_code=400, detail="Payriff orderId boşdur")
        try:
            resp = await self._request("GET", f"/orders/{external_id}")
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Payriff status xətası: {exc}") from exc

        if not self._api_ok(resp):
            raise HTTPException(status_code=502, detail=self._api_error(resp, "Payriff status uğursuz"))

        payload = resp.get("payload") if isinstance(resp.get("payload"), dict) else {}
        payment_status = str(payload.get("paymentStatus") or "")
        status = _map_status(payment_status)
        amount = payload.get("amount")
        amount_cents = int(round(float(amount) * 100)) if amount is not None else None
        return PaymentStatus(
            status=status if status != "pending" else "pending",
            external_id=external_id,
            amount_cents=amount_cents,
            raw=payload,
        )
