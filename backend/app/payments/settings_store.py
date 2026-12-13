"""Aktiv driver və görünən config — system_settings."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import SystemSetting

KEY_ACTIVE_DRIVER = "payment.active_driver"
KEY_CONFIG_JSON = "payment.config_json"
KEY_WALLET_ENABLED = "payment.wallet_enabled"
KEY_ENABLED_DRIVERS = "payment.enabled_drivers"
KEY_PAYRIFF_MERCHANT = "payment.payriff.merchant_id"
KEY_PAYRIFF_SECRET = "payment.payriff.secret_key"
KEY_PAYRIFF_BASE = "payment.payriff.api_base"
KEY_EPOINT_PUBLIC = "payment.epoint.public_key"
KEY_EPOINT_PRIVATE = "payment.epoint.private_key"
KEY_KAPITAL_USER = "payment.kapital.username"
KEY_KAPITAL_PASS = "payment.kapital.password"
KEY_KAPITAL_TEST = "payment.kapital.test_mode"

DEFAULT_DRIVER = "mock"
KNOWN_DRIVERS = ("offline", "mock", "payriff", "epoint", "kapital")
DEFAULT_ENABLED = ("mock",)
SECRET_UNCHANGED = "********"


def _is_secret_placeholder(value: str) -> bool:
    sk = value.strip()
    return not sk or sk == SECRET_UNCHANGED or sk.startswith(SECRET_UNCHANGED)


async def get_setting(db: AsyncSession, key: str) -> str | None:
    row = await db.get(SystemSetting, key)
    return row.value if row else None


async def set_setting(db: AsyncSession, key: str, value: str) -> None:
    row = await db.get(SystemSetting, key)
    if row:
        row.value = value
    else:
        db.add(SystemSetting(key=key, value=value))


async def get_enabled_drivers(db: AsyncSession) -> list[str]:
    raw = await get_setting(db, KEY_ENABLED_DRIVERS)
    if not raw:
        return list(DEFAULT_ENABLED)
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            out = [str(x).strip().lower() for x in data if str(x).strip().lower() in KNOWN_DRIVERS]
            return out or list(DEFAULT_ENABLED)
    except json.JSONDecodeError:
        pass
    return list(DEFAULT_ENABLED)


async def get_active_driver_name(db: AsyncSession) -> str:
    enabled = await get_enabled_drivers(db)
    raw = (await get_setting(db, KEY_ACTIVE_DRIVER) or DEFAULT_DRIVER).strip().lower()
    if raw in KNOWN_DRIVERS and raw in enabled:
        return raw
    if DEFAULT_DRIVER in enabled:
        return DEFAULT_DRIVER
    return enabled[0] if enabled else DEFAULT_DRIVER


async def get_payment_config(db: AsyncSession) -> dict[str, Any]:
    raw = await get_setting(db, KEY_CONFIG_JSON)
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


async def is_wallet_payments_enabled(db: AsyncSession) -> bool:
    from app.config import get_settings

    env_on = bool(get_settings().wallet_enabled)
    raw = await get_setting(db, KEY_WALLET_ENABLED)
    if raw is None:
        return env_on
    return raw.strip().lower() in {"1", "true", "yes", "on"} or env_on


def _mask_secret(value: str | None) -> str | None:
    if not value:
        return None
    v = value.strip()
    if len(v) <= 4:
        return SECRET_UNCHANGED
    return f"{SECRET_UNCHANGED}{v[-4:]}"


def resolve_payriff_credentials() -> dict[str, str | None]:
    """DB (system_settings) üstün, sonra .env. Sync — driver çağırışları üçün."""
    from app.config import get_settings
    from app.database_sync import SyncSessionLocal
    from app.models.entities import SystemSetting

    env = get_settings()
    merchant = (env.payriff_merchant_id or "").strip() or None
    secret = (env.payriff_secret_key or "").strip() or None
    base = (env.payriff_checkout_base or "").strip() or None
    db = SyncSessionLocal()
    try:
        for key, attr in (
            (KEY_PAYRIFF_MERCHANT, "merchant_id"),
            (KEY_PAYRIFF_SECRET, "secret_key"),
            (KEY_PAYRIFF_BASE, "api_base"),
        ):
            row = db.get(SystemSetting, key)
            if row and (row.value or "").strip():
                if attr == "merchant_id":
                    merchant = row.value.strip()
                elif attr == "secret_key":
                    secret = row.value.strip()
                else:
                    base = row.value.strip()
    finally:
        db.close()
    return {"merchant_id": merchant, "secret_key": secret, "api_base": base}


def payriff_is_configured() -> bool:
    return bool((resolve_payriff_credentials().get("secret_key") or "").strip())


async def get_payriff_admin_view(db: AsyncSession) -> dict[str, Any]:
    from app.config import get_settings

    env = get_settings()
    db_merchant = await get_setting(db, KEY_PAYRIFF_MERCHANT)
    db_secret = await get_setting(db, KEY_PAYRIFF_SECRET)
    db_base = await get_setting(db, KEY_PAYRIFF_BASE)
    merchant = (db_merchant or env.payriff_merchant_id or "").strip() or None
    secret = (db_secret or env.payriff_secret_key or "").strip() or None
    base = (db_base or env.payriff_checkout_base or "").strip() or None
    return {
        "merchant_id": merchant,
        "secret_configured": bool(secret),
        "secret_hint": _mask_secret(secret),
        "api_base": base,
        "source": "database" if db_secret else ("env" if env.payriff_secret_key else None),
    }


async def save_payriff_credentials(
    db: AsyncSession,
    *,
    merchant_id: str | None = None,
    secret_key: str | None = None,
    api_base: str | None = None,
) -> None:
    if merchant_id is not None:
        await set_setting(db, KEY_PAYRIFF_MERCHANT, merchant_id.strip())
    if api_base is not None:
        await set_setting(db, KEY_PAYRIFF_BASE, api_base.strip())
    if secret_key is not None and not _is_secret_placeholder(secret_key):
        await set_setting(db, KEY_PAYRIFF_SECRET, secret_key.strip())


def resolve_epoint_credentials() -> dict[str, str | None]:
    from app.config import get_settings
    from app.database_sync import SyncSessionLocal

    env = get_settings()
    public = (env.epoint_public_key or "").strip() or None
    private = (env.epoint_private_key or "").strip() or None
    db = SyncSessionLocal()
    try:
        row_p = db.get(SystemSetting, KEY_EPOINT_PUBLIC)
        row_s = db.get(SystemSetting, KEY_EPOINT_PRIVATE)
        if row_p and (row_p.value or "").strip():
            public = row_p.value.strip()
        if row_s and (row_s.value or "").strip():
            private = row_s.value.strip()
    finally:
        db.close()
    return {"public_key": public, "private_key": private}


def epoint_is_configured() -> bool:
    c = resolve_epoint_credentials()
    return bool(c.get("public_key") and c.get("private_key"))


async def get_epoint_admin_view(db: AsyncSession) -> dict[str, Any]:
    from app.config import get_settings

    env = get_settings()
    db_pub = await get_setting(db, KEY_EPOINT_PUBLIC)
    db_priv = await get_setting(db, KEY_EPOINT_PRIVATE)
    public = (db_pub or env.epoint_public_key or "").strip() or None
    private = (db_priv or env.epoint_private_key or "").strip() or None
    return {
        "public_key": public,
        "private_configured": bool(private),
        "private_hint": _mask_secret(private),
        "source": "database" if db_priv else ("env" if env.epoint_private_key else None),
    }


async def save_epoint_credentials(
    db: AsyncSession,
    *,
    public_key: str | None = None,
    private_key: str | None = None,
) -> None:
    if public_key is not None:
        await set_setting(db, KEY_EPOINT_PUBLIC, public_key.strip())
    if private_key is not None and not _is_secret_placeholder(private_key):
        await set_setting(db, KEY_EPOINT_PRIVATE, private_key.strip())


def resolve_kapital_credentials() -> dict[str, Any]:
    from app.config import get_settings
    from app.database_sync import SyncSessionLocal

    env = get_settings()
    username = (env.kapital_username or "").strip() or None
    password = (env.kapital_password or "").strip() or None
    test_mode = bool(env.kapital_test_mode)
    db = SyncSessionLocal()
    try:
        row_u = db.get(SystemSetting, KEY_KAPITAL_USER)
        row_p = db.get(SystemSetting, KEY_KAPITAL_PASS)
        row_t = db.get(SystemSetting, KEY_KAPITAL_TEST)
        if row_u and (row_u.value or "").strip():
            username = row_u.value.strip()
        if row_p and (row_p.value or "").strip():
            password = row_p.value.strip()
        if row_t is not None and row_t.value is not None:
            test_mode = row_t.value.strip().lower() in {"1", "true", "yes", "on"}
    finally:
        db.close()
    return {"username": username, "password": password, "test_mode": test_mode}


def kapital_is_configured() -> bool:
    c = resolve_kapital_credentials()
    return bool(c.get("username") and c.get("password"))


async def get_kapital_admin_view(db: AsyncSession) -> dict[str, Any]:
    from app.config import get_settings

    env = get_settings()
    db_u = await get_setting(db, KEY_KAPITAL_USER)
    db_p = await get_setting(db, KEY_KAPITAL_PASS)
    db_t = await get_setting(db, KEY_KAPITAL_TEST)
    username = (db_u or env.kapital_username or "").strip() or None
    password = (db_p or env.kapital_password or "").strip() or None
    if db_t is not None:
        test_mode = db_t.strip().lower() in {"1", "true", "yes", "on"}
    else:
        test_mode = bool(env.kapital_test_mode)
    return {
        "username": username,
        "password_configured": bool(password),
        "password_hint": _mask_secret(password),
        "test_mode": test_mode,
        "source": "database" if db_p else ("env" if env.kapital_password else None),
    }


async def save_kapital_credentials(
    db: AsyncSession,
    *,
    username: str | None = None,
    password: str | None = None,
    test_mode: bool | None = None,
) -> None:
    if username is not None:
        await set_setting(db, KEY_KAPITAL_USER, username.strip())
    if password is not None and not _is_secret_placeholder(password):
        await set_setting(db, KEY_KAPITAL_PASS, password.strip())
    if test_mode is not None:
        await set_setting(db, KEY_KAPITAL_TEST, "true" if test_mode else "false")


async def save_payment_settings(
    db: AsyncSession,
    *,
    active_driver: str,
    config: dict[str, Any],
    wallet_enabled: bool | None = None,
    enabled_drivers: list[str] | None = None,
    payriff_merchant_id: str | None = None,
    payriff_secret_key: str | None = None,
    payriff_api_base: str | None = None,
    epoint_public_key: str | None = None,
    epoint_private_key: str | None = None,
    kapital_username: str | None = None,
    kapital_password: str | None = None,
    kapital_test_mode: bool | None = None,
) -> None:
    driver = active_driver.strip().lower()
    if driver not in KNOWN_DRIVERS:
        raise ValueError(f"Naməlum driver: {active_driver}")

    # Tək aktiv driver: UI birini seçir — enabled = yalnız o
    if enabled_drivers is not None:
        enabled = [d.strip().lower() for d in enabled_drivers if d.strip().lower() in KNOWN_DRIVERS]
    else:
        enabled = [driver]
    if not enabled:
        enabled = [driver]
    if driver not in enabled:
        enabled = [driver]
    # Force single selection for online PSPs
    enabled = [driver]
    await set_setting(db, KEY_ENABLED_DRIVERS, json.dumps(enabled, ensure_ascii=False))

    await set_setting(db, KEY_ACTIVE_DRIVER, driver)
    secret_keys = {
        "secret_key",
        "api_secret",
        "webhook_secret",
        "private_key",
        "password",
        "client_secret",
        "payriff_secret_key",
        "epoint_private_key",
        "kapital_password",
    }
    safe = {k: v for k, v in config.items() if k not in secret_keys}
    await set_setting(db, KEY_CONFIG_JSON, json.dumps(safe, ensure_ascii=False))
    if wallet_enabled is not None:
        await set_setting(db, KEY_WALLET_ENABLED, "true" if wallet_enabled else "false")

    await save_payriff_credentials(
        db,
        merchant_id=payriff_merchant_id,
        secret_key=payriff_secret_key,
        api_base=payriff_api_base,
    )
    await save_epoint_credentials(db, public_key=epoint_public_key, private_key=epoint_private_key)
    await save_kapital_credentials(
        db,
        username=kapital_username,
        password=kapital_password,
        test_mode=kapital_test_mode,
    )
