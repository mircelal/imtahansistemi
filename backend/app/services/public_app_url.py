"""Resolve the public website base URL for pay-links and payment returns."""

from __future__ import annotations

from urllib.parse import urlparse

from fastapi import HTTPException, Request

from app.config import get_settings


def _is_loopback(url: str) -> bool:
    try:
        host = (urlparse(url).hostname or "").lower()
    except Exception:
        return True
    return host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".localhost")


def _normalize(url: str) -> str:
    return url.strip().rstrip("/")


def resolve_public_app_base(request: Request | None = None) -> str:
    """
    Prefer PUBLIC_APP_URL / PUBLIC_URL, then first non-loopback CORS origin
    (https preferred), then request.base_url if not loopback.
    """
    cfg = get_settings()
    if cfg.public_app_url:
        return _normalize(cfg.public_app_url)

    origins = cfg.cors_origins_list
    https_public = [
        _normalize(o) for o in origins if o.startswith("https://") and not _is_loopback(o)
    ]
    if https_public:
        return https_public[0]
    http_public = [
        _normalize(o) for o in origins if o.startswith("http://") and not _is_loopback(o)
    ]
    if http_public:
        return http_public[0]

    if request is not None:
        base = _normalize(str(request.base_url))
        if base and not _is_loopback(base):
            return base

    if cfg.environment == "development" and origins:
        return _normalize(origins[0])

    raise HTTPException(
        status_code=500,
        detail=(
            "PUBLIC_APP_URL (və ya PUBLIC_URL) təyin olunmayıb. "
            "Mobil bilet ödənişi üçün ictimai sayt ünvanını .env-də yazın."
        ),
    )
