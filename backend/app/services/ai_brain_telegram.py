"""AI Beyni — Telegram hesabı ilə açıq kanallardan fayl götürmək.

Hesab yalnız oxuyur: kanaldakı faylların siyahısı və endirilməsi. Mesaj göndərilmir.
Giriş addımları (nömrə, kod, iki addımlı şifrə) admin tərəfindən saytda yazılır; sessiya şifrələnmiş saxlanır.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import re
from datetime import datetime

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.entities import AiBrainTelegramAuth
from app.services.ai_brain_sources import FoundBook, SourceError

FILE_EXT = (".pdf", ".png", ".jpg", ".jpeg", ".docx")
BOOK_EXT = (".pdf", ".png", ".jpg", ".jpeg")
TEST_EXT = (".pdf", ".docx")
MAX_FILE_BYTES = 100 * 1024 * 1024
SCAN_MESSAGES = 3000
SCAN_FILES = 500
_LINK = re.compile(r"^(?:https?://)?(?:www\.)?(?:t|telegram)\.me/(?:s/)?([A-Za-z][A-Za-z0-9_]{3,31})(?:/(\d+))?/?$", re.I)
_lock = asyncio.Lock()


def parse_link(url: str) -> tuple[str, int | None] | None:
    """t.me linki → (kanal adı, paylaşım nömrəsi). Telegram linki deyilsə None."""
    m = _LINK.match(url.strip())
    if not m or m.group(1).lower() in ("joinchat", "share", "addstickers"):
        return None
    return m.group(1), int(m.group(2)) if m.group(2) else None


def is_telegram(url: str) -> bool:
    return bool(re.match(r"^(?:https?://)?(?:www\.)?(?:t|telegram)\.me/", url.strip(), re.I))


def _fernet() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("tg:" + get_settings().secret_key).encode()).digest()))


def _enc(data: dict | str) -> str:
    raw = data if isinstance(data, str) else json.dumps(data)
    return _fernet().encrypt(raw.encode()).decode()


def _dec(token: str | None) -> str | None:
    if not token:
        return None
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return None


def configured() -> bool:
    s = get_settings()
    return bool(s.telegram_api_id and s.telegram_api_hash)


async def _auth(db: AsyncSession) -> AiBrainTelegramAuth:
    row = await db.get(AiBrainTelegramAuth, 1)
    if row is None:
        row = AiBrainTelegramAuth(id=1, status="none")
        db.add(row)
        await db.flush()
    return row


async def status(db: AsyncSession) -> dict:
    row = await _auth(db)
    ready = row.status == "ready" and bool(_dec(row.session_enc))
    return {
        "configured": configured(),
        "status": "ready" if ready else (row.status if row.status != "ready" else "none"),
        "phone": row.phone_masked,
        "account": row.account_name if ready else None,
    }


def _client(session: str = ""):
    from telethon import TelegramClient
    from telethon.sessions import StringSession

    s = get_settings()
    if not configured():
        raise SourceError("Telegram açarları (TELEGRAM_API_ID, TELEGRAM_API_HASH) serverdə yazılmayıb")
    return TelegramClient(StringSession(session), int(s.telegram_api_id), s.telegram_api_hash, device_model="Bilik", app_version="1.0")


def _mask(phone: str) -> str:
    return phone[:4] + "•••" + phone[-2:] if len(phone) > 6 else "•••"


def _friendly(exc: Exception) -> SourceError:
    name = type(exc).__name__
    table = {
        "PhoneNumberInvalidError": "Telefon nömrəsi yanlışdır",
        "PhoneNumberBannedError": "Bu nömrə Telegram tərəfindən bağlanıb",
        "PhoneCodeInvalidError": "Kod yanlışdır",
        "PhoneCodeExpiredError": "Kodun vaxtı bitib — yenidən kod istəyin",
        "PasswordHashInvalidError": "İki addımlı şifrə yanlışdır",
        "FloodWaitError": f"Telegram çox sayda cəhdə görə gözləməyi tələb edir ({getattr(exc, 'seconds', '?')} san)",
        "UsernameNotOccupiedError": "Belə kanal tapılmadı",
        "UsernameInvalidError": "Kanal adı yanlışdır",
        "ChannelPrivateError": "Kanal bağlıdır — yalnız açıq kanallar oxunur",
    }
    return SourceError(table.get(name, f"Telegram xətası: {name}"))


async def send_code(db: AsyncSession, phone: str) -> dict:
    phone = re.sub(r"[^\d+]", "", phone)
    if not re.fullmatch(r"\+\d{8,15}", phone):
        raise SourceError("Nömrəni beynəlxalq formada yazın, məsələn +994...")
    async with _lock:
        client = _client()
        await client.connect()
        try:
            sent = await client.send_code_request(phone)
            pending = {"phone": phone, "hash": sent.phone_code_hash, "session": client.session.save()}
        except Exception as exc:  # noqa: BLE001
            raise _friendly(exc) from exc
        finally:
            await client.disconnect()
        row = await _auth(db)
        row.status, row.phone_masked, row.pending_enc, row.session_enc, row.account_name = "code", _mask(phone), _enc(pending), None, None
        await db.commit()
    return await status(db)


async def _pending(db: AsyncSession, want: str) -> tuple[AiBrainTelegramAuth, dict]:
    row = await _auth(db)
    raw = _dec(row.pending_enc)
    if row.status != want or not raw:
        raise SourceError("Əvvəlcə nömrəni yazıb kod istəyin")
    return row, json.loads(raw)


async def _finish(db: AsyncSession, row: AiBrainTelegramAuth, client) -> dict:
    me = await client.get_me()
    row.status = "ready"
    row.session_enc = _enc(client.session.save())
    row.pending_enc = None
    row.account_name = " ".join(x for x in (getattr(me, "first_name", ""), getattr(me, "last_name", "")) if x)[:128] or None
    await db.commit()
    return await status(db)


async def sign_in(db: AsyncSession, code: str) -> dict:
    from telethon.errors import SessionPasswordNeededError

    async with _lock:
        row, p = await _pending(db, "code")
        client = _client(p["session"])
        await client.connect()
        try:
            await client.sign_in(p["phone"], re.sub(r"\D", "", code), phone_code_hash=p["hash"])
        except SessionPasswordNeededError:
            row.status = "password"
            row.pending_enc = _enc({**p, "session": client.session.save()})
            await db.commit()
            return await status(db)
        except Exception as exc:  # noqa: BLE001
            raise _friendly(exc) from exc
        else:
            return await _finish(db, row, client)
        finally:
            await client.disconnect()


async def check_password(db: AsyncSession, password: str) -> dict:
    async with _lock:
        row, p = await _pending(db, "password")
        client = _client(p["session"])
        await client.connect()
        try:
            await client.sign_in(password=password)
            return await _finish(db, row, client)
        except Exception as exc:  # noqa: BLE001
            raise _friendly(exc) from exc
        finally:
            await client.disconnect()


async def logout(db: AsyncSession) -> dict:
    async with _lock:
        row = await _auth(db)
        session = _dec(row.session_enc)
        if session and configured():
            client = _client(session)
            try:
                await client.connect()
                await client.log_out()
            except Exception:  # noqa: BLE001
                pass
            finally:
                await client.disconnect()
        row.status, row.session_enc, row.pending_enc, row.account_name, row.phone_masked = "none", None, None, None, None
        await db.commit()
    return await status(db)


async def _ready_client(db: AsyncSession):
    row = await _auth(db)
    session = _dec(row.session_enc) if row.status == "ready" else None
    if not session:
        raise SourceError("Əvvəlcə Telegram hesabını bağlayın")
    client = _client(session)
    await client.connect()
    if not await client.is_user_authorized():
        await client.disconnect()
        raise SourceError("Telegram girişi bitib — hesabı yenidən bağlayın")
    return client


def _file_name(msg) -> str | None:
    f = getattr(msg, "file", None)
    if f is None:
        return None
    name = f.name
    if not name and getattr(msg, "photo", None):
        name = f"sekil_{msg.id}.jpg"
    if not name and f.mime_type == "application/pdf":
        name = f"sened_{msg.id}.pdf"
    if not name:
        return None
    name = name.replace("\\", "_").replace("/", "_")[:180]
    return name if name.lower().endswith(FILE_EXT) else None


def _caption(msg, fallback: str) -> str:
    text = " ".join((msg.message or "").split())
    return (text[:200] if text else fallback)


async def scan(db: AsyncSession, url: str) -> tuple[str, str, list[FoundBook]]:
    link = parse_link(url)
    if not link:
        raise SourceError("Telegram linki tanınmadı. Nümunə: https://t.me/kanaladi və ya https://t.me/kanaladi/123")
    channel, post = link
    async with _lock:
        client = await _ready_client(db)
        try:
            entity = await client.get_entity(channel)
            title = getattr(entity, "title", None) or channel
            found: list[FoundBook] = []
            if post:
                messages = [await client.get_messages(entity, ids=post)]
            else:
                messages = [m async for m in client.iter_messages(entity, limit=SCAN_MESSAGES)]
            for msg in messages:
                name = _file_name(msg) if msg is not None else None
                if not name or (msg.file.size or 0) > MAX_FILE_BYTES:
                    continue
                found.append(FoundBook(f"https://t.me/{channel}/{msg.id}", f"{_caption(msg, name)} [{name}]"))
                if len(found) >= SCAN_FILES:
                    break
        except SourceError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise _friendly(exc) from exc
        finally:
            await client.disconnect()
    if not found:
        raise SourceError("Bu linkdə PDF, şəkil və ya Word (.docx) faylı tapılmadı")
    return "telegram", f"Telegram: {title}", found


def file_name_of(title: str) -> str | None:
    m = re.search(r"\[([^\[\]]+)\]$", title)
    return m.group(1) if m else None


async def download(db: AsyncSession, url: str) -> tuple[bytes, str]:
    link = parse_link(url)
    if not link or not link[1]:
        raise SourceError("Telegram paylaşım linki yanlışdır")
    channel, post = link
    async with _lock:
        client = await _ready_client(db)
        try:
            msg = await client.get_messages(channel, ids=post)
            name = _file_name(msg) if msg is not None else None
            if not name:
                raise SourceError("Paylaşımda uyğun fayl yoxdur")
            if (msg.file.size or 0) > MAX_FILE_BYTES:
                raise SourceError("Fayl 100 MB-dan böyükdür")
            data = await client.download_media(msg, file=bytes)
        except SourceError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise _friendly(exc) from exc
        finally:
            await client.disconnect()
    if not data:
        raise SourceError("Fayl endirilmədi")
    return bytes(data), name


def stamp() -> datetime:
    return datetime.utcnow()
