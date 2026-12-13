"""Kapital Bank HPP (Order_SMS) — hosted redirect.

Docs: https://pg.kapitalbank.az/docs
Test: https://txpgtst.kapitalbank.az/api
Prod: https://e-commerce.kapitalbank.az/api
Auth: HTTP Basic (username:password)
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
from fastapi import HTTPException
from starlette.requests import Request

from app.payments.base import CheckoutSession, PaymentStatus, WebhookEvent
from app.payments.settings_store import resolve_kapital_credentials

logger = logging.getLogger(__name__)

STATUS_MAP = {
    "FullyPaid": "paid",
    "Preparing": "pending",
    "Pending": "pending",
    "Processing": "pending",
    "Declined": "failed",
    "Voided": "cancelled",
    "Refunded": "cancelled",
    "Cancelled": "cancelled",
    "Expired": "failed",
    "Error": "failed",
}


def _amount_str(cents: int) -> str:
    return f"{int(cents) / 100.0:.2f}"


class KapitalPaymentDriver:
    name = "kapital"

    def _creds(self) -> dict:
        return resolve_kapital_credentials()

    def _configured(self) -> bool:
        c = self._creds()
        return bool(c.get("username") and c.get("password"))

    def _raise_if_not_configured(self) -> None:
        if not self._configured():
            raise HTTPException(
                status_code=503,
                detail="Kapital Bank konfiqurasiya olunmayıb (Sistem ayarları → Username/Password)",
            )

    def _base_url(self) -> str:
        if self._creds().get("test_mode", True):
            return "https://txpgtst.kapitalbank.az/api"
        return "https://e-commerce.kapitalbank.az/api"

    def _auth(self) -> tuple[str, str]:
        c = self._creds()
        return (c.get("username") or "").strip(), (c.get("password") or "").strip()

    async def _request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        query: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self._base_url()}{path}"
        user, password = self._auth()
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.request(
                method,
                url,
                auth=(user, password),
                json=body,
                params=query,
                headers={"Accept": "application/json", "Content-Type": "application/json"},
            )
        try:
            data = resp.json()
        except Exception as exc:
            raise HTTPException(
                status_code=502,
                detail=f"Kapital Bank cavabı JSON deyil (HTTP {resp.status_code})",
            ) from exc
        if not isinstance(data, dict):
            raise HTTPException(status_code=502, detail="Kapital Bank cavabı gözlənilən formatda deyil")
        if data.get("errorCode"):
            msg = data.get("errorDescription") or data.get("errorCode")
            raise HTTPException(status_code=502, detail=f"Kapital Bank API: {msg}")
        return data

    async def create_checkout(
        self,
        intent: Any,
        *,
        return_url: str,
        cancel_url: str,
    ) -> CheckoutSession:
        self._raise_if_not_configured()
        public_id = str(getattr(intent, "public_id", "") or "")
        currency = (getattr(intent, "currency", None) or "AZN").upper()
        body = {
            "order": {
                "typeRid": "Order_SMS",
                "amount": _amount_str(int(intent.amount_cents)),
                "currency": currency if currency else "AZN",
                "language": "az",
                "title": f"Ödəniş {public_id}",
                "description": f"Intent #{public_id}",
                "hppRedirectUrl": return_url or cancel_url,
            }
        }
        try:
            resp = await self._request("POST", "/order", body)
        except HTTPException:
            raise
        except Exception as exc:
            logger.exception("Kapital create order failed")
            raise HTTPException(status_code=502, detail=f"Kapital Bank xətası: {exc}") from exc

        order = resp.get("order") if isinstance(resp.get("order"), dict) else {}
        order_id = str(order.get("id") or "")
        hpp_url = order.get("hppUrl")
        password = order.get("password")
        if not order_id or not hpp_url or not password:
            raise HTTPException(status_code=502, detail="Kapital Bank cavabında id/hppUrl/password yoxdur")

        checkout_url = f"{hpp_url}/flex?id={order_id}&password={password}"
        return CheckoutSession(
            checkout_url=checkout_url,
            external_id=order_id,
            raw={"kapital": order, "cancel_url": cancel_url},
        )

    async def parse_webhook(self, request: Request) -> WebhookEvent:
        self._raise_if_not_configured()
        params = dict(request.query_params)
        if request.method.upper() == "POST":
            content_type = (request.headers.get("content-type") or "").lower()
            if "application/json" in content_type:
                body = await request.json()
                if isinstance(body, dict):
                    params.update({str(k): str(v) for k, v in body.items()})
            else:
                form = await request.form()
                params.update({str(k): str(v) for k, v in form.items()})

        order_id = str(params.get("ID") or params.get("id") or params.get("orderId") or "").strip()
        if not order_id:
            raise HTTPException(status_code=400, detail="Kapital callback: order ID yoxdur")

        status_info = await self.fetch_status(order_id)
        return WebhookEvent(
            external_id=order_id,
            status=status_info.status,
            amount_cents=status_info.amount_cents,
            raw=status_info.raw or params,
        )

    async def fetch_status(self, external_id: str) -> PaymentStatus:
        self._raise_if_not_configured()
        external_id = (external_id or "").strip()
        # Support legacy "{orderId}_{invoice}" encoding
        if "_" in external_id and external_id.split("_", 1)[0].isdigit():
            external_id = external_id.split("_", 1)[0]
        try:
            resp = await self._request(
                "GET",
                f"/order/{external_id}",
                query={"tranDetailLevel": 2, "orderDetailLevel": 2},
            )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Kapital status xətası: {exc}") from exc

        order = resp.get("order") if isinstance(resp.get("order"), dict) else {}
        k_status = str(order.get("status") or "unknown")
        status = STATUS_MAP.get(k_status, "failed")
        amount = order.get("amount")
        amount_cents = int(round(float(amount) * 100)) if amount is not None else None
        return PaymentStatus(status=status, external_id=external_id, amount_cents=amount_cents, raw=order)
