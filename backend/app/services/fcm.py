"""Firebase Cloud Messaging HTTP v1 sender."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

_UNREGISTERED_MARKERS = (
    "UNREGISTERED",
    "NOT_FOUND",
    "INVALID_ARGUMENT",
    "registration-token-not-registered",
)


def credentials_available() -> bool:
    settings = get_settings()
    path = (settings.firebase_credentials_path or "").strip()
    if not path:
        return False
    return Path(path).is_file()


def _access_token() -> str | None:
    settings = get_settings()
    path = (settings.firebase_credentials_path or "").strip()
    if not path or not Path(path).is_file():
        return None
    try:
        from google.auth.transport.requests import Request
        from google.oauth2 import service_account
    except ImportError:
        logger.error("google-auth paketi yoxdur — FCM göndərilə bilməz")
        return None
    scopes = ["https://www.googleapis.com/auth/firebase.messaging"]
    creds = service_account.Credentials.from_service_account_file(path, scopes=scopes)
    creds.refresh(Request())
    return creds.token


def send_to_token(
    token: str,
    *,
    title: str,
    body: str,
    data: dict[str, str] | None = None,
) -> tuple[bool, str | None]:
    """
    Returns (ok, error_code).
    error_code 'UNREGISTERED' means token should be deactivated.
    """
    settings = get_settings()
    if not settings.push_enabled:
        return True, None
    project_id = (settings.firebase_project_id or "").strip()
    if not project_id:
        return False, "NO_PROJECT"
    access = _access_token()
    if not access:
        return False, "NO_CREDENTIALS"

    str_data = {str(k): str(v) for k, v in (data or {}).items()}
    payload: dict[str, Any] = {
        "message": {
            "token": token,
            "notification": {"title": title, "body": body},
            "data": str_data,
            "android": {"priority": "high"},
            "apns": {
                "headers": {"apns-priority": "10"},
                "payload": {"aps": {"sound": "default", "badge": 1}},
            },
        }
    }
    url = f"https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"
    try:
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(
                url,
                json=payload,
                headers={
                    "Authorization": f"Bearer {access}",
                    "Content-Type": "application/json",
                },
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("FCM network error: %s", exc)
        return False, "NETWORK"

    if resp.status_code < 300:
        return True, None

    text = resp.text or ""
    code = "HTTP_%s" % resp.status_code
    try:
        err = resp.json().get("error") or {}
        details = err.get("details") or []
        for d in details:
            if isinstance(d, dict) and d.get("errorCode"):
                code = str(d["errorCode"])
                break
        if not code.startswith("HTTP_") and err.get("status"):
            code = str(err["status"])
    except Exception:  # noqa: BLE001
        pass

    upper = (text + " " + code).upper()
    if any(m in upper for m in _UNREGISTERED_MARKERS):
        return False, "UNREGISTERED"
    logger.warning("FCM send failed token=…%s status=%s body=%s", token[-8:], resp.status_code, text[:200])
    return False, code


def send_to_tokens(
    tokens: list[str],
    *,
    title: str,
    body: str,
    data: dict[str, str] | None = None,
) -> tuple[int, int, list[str]]:
    """Returns (sent, failed, unregistered_tokens)."""
    sent = 0
    failed = 0
    dead: list[str] = []
    for tok in tokens:
        ok, err = send_to_token(tok, title=title, body=body, data=data)
        if ok:
            sent += 1
        else:
            failed += 1
            if err == "UNREGISTERED":
                dead.append(tok)
    return sent, failed, dead
