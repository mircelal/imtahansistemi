"""AI chat ayarları — system_settings (admin panel)."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.entities import SystemSetting

KEY_ENABLED = "ai.enabled"
KEY_PROVIDER = "ai.provider"
KEY_API_KEY = "ai.api_key"
KEY_MODEL = "ai.model"
KEY_BASE_URL = "ai.base_url"

SECRET_UNCHANGED = "********"

PROVIDER_GEMINI = "gemini"
PROVIDER_OPENAI = "openai"
PROVIDER_ANTHROPIC = "anthropic"
KNOWN_PROVIDERS = (PROVIDER_GEMINI, PROVIDER_OPENAI, PROVIDER_ANTHROPIC)

DEFAULT_PROVIDER = PROVIDER_GEMINI

GEMINI_MODELS = (
    "gemini-2.0-flash",
    "gemini-2.5-flash",
    "gemini-2.5-pro",
    "gemini-1.5-flash",
    "gemini-1.5-pro",
    "gemini-2.0-flash-lite",
)
OPENAI_MODELS = (
    "gpt-4o-mini",
    "gpt-4o",
    "gpt-4.1-mini",
    "gpt-4.1",
    "o4-mini",
)
# Ortam / standart Sonnet — sual yaratma və yoxlama üçün
ANTHROPIC_MODELS = (
    "claude-sonnet-5-5",
    "claude-sonnet-4-6",
    "claude-haiku-4-5",
    "claude-opus-5-5",
)

DEFAULT_MODELS = {
    PROVIDER_GEMINI: "gemini-2.0-flash",
    PROVIDER_OPENAI: "gpt-4o-mini",
    PROVIDER_ANTHROPIC: "claude-sonnet-5-5",
}

DEFAULT_BASE_URLS = {
    PROVIDER_GEMINI: "https://generativelanguage.googleapis.com/v1beta/openai",
    PROVIDER_OPENAI: "https://api.openai.com/v1",
    # OpenAI-compatible Claude endpoint
    PROVIDER_ANTHROPIC: "https://api.anthropic.com/v1",
}


def _is_secret_placeholder(value: str | None) -> bool:
    if value is None:
        return True
    sk = value.strip()
    return not sk or sk == SECRET_UNCHANGED or sk.startswith(SECRET_UNCHANGED)


def _mask_secret(value: str | None) -> str | None:
    if not value:
        return None
    v = value.strip()
    if len(v) <= 4:
        return SECRET_UNCHANGED
    return f"{SECRET_UNCHANGED}{v[-4:]}"


async def get_setting(db: AsyncSession, key: str) -> str | None:
    row = await db.get(SystemSetting, key)
    return row.value if row else None


async def set_setting(db: AsyncSession, key: str, value: str) -> None:
    row = await db.get(SystemSetting, key)
    if row:
        row.value = value
    else:
        db.add(SystemSetting(key=key, value=value))


@dataclass
class ResolvedAISettings:
    enabled: bool
    provider: str
    api_key: str | None
    model: str
    base_url: str
    configured: bool


async def resolve_ai_settings(db: AsyncSession) -> ResolvedAISettings:
    """DB üstün, sonra .env fallback."""
    env = get_settings()

    enabled_raw = await get_setting(db, KEY_ENABLED)
    if enabled_raw is None:
        enabled = bool(env.ai_chat_enabled)
    else:
        enabled = enabled_raw.strip().lower() in {"1", "true", "yes", "on"}

    provider = ((await get_setting(db, KEY_PROVIDER)) or "").strip().lower()
    if provider not in KNOWN_PROVIDERS:
        # env açarına görə default
        if (getattr(env, "anthropic_api_key", None) or "").strip() and not (await get_setting(db, KEY_API_KEY)):
            provider = PROVIDER_ANTHROPIC
        elif (env.openai_api_key or "").strip() and not (await get_setting(db, KEY_API_KEY)):
            provider = PROVIDER_OPENAI
        else:
            provider = DEFAULT_PROVIDER

    api_key = ((await get_setting(db, KEY_API_KEY)) or "").strip() or None
    if not api_key:
        if provider == PROVIDER_ANTHROPIC:
            api_key = (getattr(env, "anthropic_api_key", None) or "").strip() or None
        else:
            api_key = (env.openai_api_key or "").strip() or None
    if not api_key:
        api_key = (
            (getattr(env, "anthropic_api_key", None) or "").strip()
            or (env.openai_api_key or "").strip()
            or None
        )

    model = ((await get_setting(db, KEY_MODEL)) or "").strip()
    if not model:
        if provider == PROVIDER_OPENAI:
            model = (env.openai_model or "").strip() or DEFAULT_MODELS[PROVIDER_OPENAI]
        elif provider == PROVIDER_ANTHROPIC:
            model = (getattr(env, "anthropic_model", None) or "").strip() or DEFAULT_MODELS[
                PROVIDER_ANTHROPIC
            ]
        else:
            model = DEFAULT_MODELS[PROVIDER_GEMINI]

    base_url = ((await get_setting(db, KEY_BASE_URL)) or "").strip()
    if not base_url:
        if provider == PROVIDER_OPENAI:
            base_url = (env.openai_base_url or "").strip() or DEFAULT_BASE_URLS[PROVIDER_OPENAI]
        elif provider == PROVIDER_ANTHROPIC:
            base_url = DEFAULT_BASE_URLS[PROVIDER_ANTHROPIC]
        else:
            base_url = DEFAULT_BASE_URLS[PROVIDER_GEMINI]

    return ResolvedAISettings(
        enabled=enabled,
        provider=provider,
        api_key=api_key,
        model=model,
        base_url=base_url.rstrip("/"),
        configured=bool(api_key),
    )


async def get_ai_settings_admin(db: AsyncSession) -> dict:
    resolved = await resolve_ai_settings(db)
    stored_key = await get_setting(db, KEY_API_KEY)
    return {
        "enabled": resolved.enabled,
        "provider": resolved.provider,
        "model": resolved.model,
        "base_url": resolved.base_url,
        "api_key_hint": _mask_secret(stored_key) or _mask_secret(resolved.api_key),
        "configured": resolved.configured,
        "providers": [
            {
                "id": PROVIDER_GEMINI,
                "label": "Google Gemini",
                "models": list(GEMINI_MODELS),
                "default_model": DEFAULT_MODELS[PROVIDER_GEMINI],
                "default_base_url": DEFAULT_BASE_URLS[PROVIDER_GEMINI],
            },
            {
                "id": PROVIDER_OPENAI,
                "label": "OpenAI",
                "models": list(OPENAI_MODELS),
                "default_model": DEFAULT_MODELS[PROVIDER_OPENAI],
                "default_base_url": DEFAULT_BASE_URLS[PROVIDER_OPENAI],
            },
            {
                "id": PROVIDER_ANTHROPIC,
                "label": "Anthropic (Claude)",
                "models": list(ANTHROPIC_MODELS),
                "default_model": DEFAULT_MODELS[PROVIDER_ANTHROPIC],
                "default_base_url": DEFAULT_BASE_URLS[PROVIDER_ANTHROPIC],
            },
        ],
    }


async def save_ai_settings(
    db: AsyncSession,
    *,
    enabled: bool | None = None,
    provider: str | None = None,
    model: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
) -> dict:
    if enabled is not None:
        await set_setting(db, KEY_ENABLED, "true" if enabled else "false")

    if provider is not None:
        p = provider.strip().lower()
        if p not in KNOWN_PROVIDERS:
            raise ValueError("Naməlum AI provayder")
        await set_setting(db, KEY_PROVIDER, p)

    if model is not None and model.strip():
        await set_setting(db, KEY_MODEL, model.strip())

    if base_url is not None:
        await set_setting(db, KEY_BASE_URL, base_url.strip())

    if api_key is not None and not _is_secret_placeholder(api_key):
        await set_setting(db, KEY_API_KEY, api_key.strip())

    await db.commit()
    return await get_ai_settings_admin(db)
