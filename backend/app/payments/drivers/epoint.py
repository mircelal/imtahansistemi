"""ePoint.az payment driver — hosted redirect.

API: https://epoint.az/api/1/request
Auth: data=base64(JSON), signature=base64(sha1(private+data+private, raw))
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
from typing import Any

import httpx
from fastapi import HTTPException
from starlette.requests import Request

from app.payments.base import CheckoutSession, PaymentStatus, WebhookEvent
from app.payments.settings_store import resolve_epoint_credentials

logger = logging.getLogger(__name__)

API_REQUEST = "https://epoint.az/api/1/request"
API_STATUS = "https://epoint.az/api/1/get-status"


def _amount_str(cents: int) -> str:
    return f"{int(cents) / 100.0:.2f}"


class EpointPaymentDriver:
    name = "epoint"

    def _configured(self) -> bool:
        c = resolve_epoint_credentials()
        return bool(c.get("public_key") and c.get("private_key"))

    def _raise_if_not_configured(self) -> None:
        if not self._configured():
            raise HTTPException(
                status_code=503,
                detail="ePoint konfiqurasiya olunmayıb (Sistem ayarları → Public/Private Key)",
            )

    def _keys(self) -> tuple[str, str]:
        c = resolve_epoint_credentials()
        return (c.get("public_key") or "").strip(), (c.get("private_key") or "").strip()

    def _sign(self, params: dict[str, Any]) -> dict[str, str]:
        _, private_key = self._keys()
        data = base64.b64encode(json.dumps(params, ensure_ascii=False).encode("utf-8")).decode("ascii")
        digest = hashlib.sha1((private_key + data + private_key).encode("utf-8")).digest()
        signature = base64.b64encode(digest).decode("ascii")
        return {"data": data, "signature": signature}

    def _verify_signature(self, data: str, signature: str) -> bool:
        _, private_key = self._keys()
        expected = base64.b64encode(
            hashlib.sha1((private_key + data + private_key).encode("utf-8")).digest()
        ).decode("ascii")
        return hmac_compare(expected, signature)

    async def _post(self, url: str, body: dict[str, str]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, data=body)
        try:
            data = resp.json()
        except Exception as exc:
            raise HTTPException(
                status_code=502,
                detail=f"ePoint cavabı JSON deyil (HTTP {resp.status_code})",
            ) from exc
        if not isinstance(data, dict):
            raise HTTPException(status_code=502, detail="ePoint cavabı gözlənilən formatda deyil")
        return data

    async def create_checkout(
        self,
        intent: Any,
        *,
        return_url: str,
        cancel_url: str,
    ) -> CheckoutSession:
        self._raise_if_not_configured()
        public_key, _ = self._keys()
        order_id = str(getattr(intent, "public_id", "") or "")
        if not order_id:
            raise HTTPException(status_code=500, detail="Intent public_id yoxdur")

        sep = "&" if "?" in return_url else "?"
        success_url = f"{return_url}{sep}order_id={order_id}"
        error_sep = "&" if "?" in cancel_url else "?"
        error_url = f"{cancel_url}{error_sep}order_id={order_id}&epoint_error=1"

        params = {
            "public_key": public_key,
            "amount": _amount_str(int(intent.amount_cents)),
            "currency": (getattr(intent, "currency", None) or "AZN"),
            "language": "az",
            "order_id": order_id,
            "description": f"Ödəniş {order_id}",
            "success_redirect_url": success_url,
            "error_redirect_url": error_url,
        }
        body = self._sign(params)
        try:
            resp = await self._post(API_REQUEST, body)
        except HTTPException:
            raise
        except Exception as exc:
            logger.exception("ePoint request failed")
            raise HTTPException(status_code=502, detail=f"ePoint xətası: {exc}") from exc

        if str(resp.get("status") or "") != "success":
            msg = str(resp.get("message") or resp.get("description") or "ePoint sifariş uğursuz")
            raise HTTPException(status_code=502, detail=msg)

        transaction_id = str(resp.get("transaction") or resp.get("transaction_id") or "")
        if not transaction_id:
            raise HTTPException(status_code=502, detail="ePoint cavabında transaction yoxdur")

        checkout_url = resp.get("redirect_url") or f"https://epoint.az/api/1/checkout?transaction={transaction_id}"
        return CheckoutSession(
            checkout_url=str(checkout_url),
            external_id=transaction_id,
            raw={"epoint": resp, "order_id": order_id},
        )

    async def parse_webhook(self, request: Request) -> WebhookEvent:
        self._raise_if_not_configured()
        content_type = (request.headers.get("content-type") or "").lower()
        data_b64 = ""
        signature = ""
        if "application/json" in content_type:
            body = await request.json()
            if isinstance(body, dict):
                data_b64 = str(body.get("data") or "")
                signature = str(body.get("signature") or "")
        else:
            form = await request.form()
            data_b64 = str(form.get("data") or "")
            signature = str(form.get("signature") or "")

        if not data_b64 or not signature:
            raise HTTPException(status_code=400, detail="ePoint callback data/signature yoxdur")
        if not self._verify_signature(data_b64, signature):
            raise HTTPException(status_code=401, detail="ePoint imza yalnışdır")

        try:
            payload = json.loads(base64.b64decode(data_b64).decode("utf-8"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail="ePoint callback parse xətası") from exc
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="ePoint callback formatı yalnışdır")

        transaction_id = str(payload.get("transaction") or payload.get("transaction_id") or "")
        if not transaction_id:
            raise HTTPException(status_code=400, detail="ePoint transaction tapılmadı")

        epoint_status = str(payload.get("status") or "").lower()
        code = str(payload.get("code") or "").strip()
        is_paid = epoint_status == "success" or (code == "000" and epoint_status != "failed")
        status = "paid" if is_paid else "failed"
        amount = payload.get("amount")
        amount_cents = int(round(float(amount) * 100)) if amount is not None else None
        return WebhookEvent(
            external_id=transaction_id,
            status=status,
            amount_cents=amount_cents,
            raw=payload,
        )

    async def fetch_status(self, external_id: str) -> PaymentStatus:
        self._raise_if_not_configured()
        public_key, _ = self._keys()
        params = {"public_key": public_key, "transaction": external_id}
        body = self._sign(params)
        try:
            resp = await self._post(API_STATUS, body)
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"ePoint status xətası: {exc}") from exc

        epoint_status = str(resp.get("status") or "")
        if epoint_status == "success":
            status = "paid"
        elif epoint_status in {"new"}:
            status = "pending"
        else:
            status = "failed"
        amount = resp.get("amount")
        amount_cents = int(round(float(amount) * 100)) if amount is not None else None
        return PaymentStatus(status=status, external_id=external_id, amount_cents=amount_cents, raw=resp)


def hmac_compare(a: str, b: str) -> bool:
    import hmac

    return hmac.compare_digest(a, b)
