"""Kurs PDF kitabça — entitlement view/print (MinIO stream, token, watermark)."""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path

import fitz
from fastapi import HTTPException
from jose import JWTError, jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.deps import ensure_course_access
from app.models.entities import BookletCatalogItem, BookletCourseEntitlement, Course, User
from app.services.audit import write_audit
from app.services.storage import StorageService

VIEW_TOKEN_TYP = "booklet_view"
REF_TYPE = "booklet_entitlement"


def create_view_token(
    *,
    entitlement_id: int,
    user_id: int,
    course_id: int,
    expire_minutes: int | None = None,
) -> tuple[str, int]:
    settings = get_settings()
    minutes = int(expire_minutes or getattr(settings, "booklet_view_token_expire_minutes", 5) or 5)
    minutes = max(1, min(minutes, 60))
    expire = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    payload = {
        "sub": str(user_id),
        "eid": int(entitlement_id),
        "cid": int(course_id),
        "typ": VIEW_TOKEN_TYP,
        "exp": expire,
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)
    return token, minutes * 60


def verify_view_token(token: str) -> dict:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
    except JWTError as exc:
        raise HTTPException(status_code=401, detail="Baxış tokeni etibarsızdır və ya müddəti bitib") from exc
    if payload.get("typ") != VIEW_TOKEN_TYP:
        raise HTTPException(status_code=401, detail="Baxış tokeni etibarsızdır")
    try:
        return {
            "user_id": int(payload["sub"]),
            "entitlement_id": int(payload["eid"]),
            "course_id": int(payload["cid"]),
        }
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="Baxış tokeni etibarsızdır") from exc


_BAKU_TZ = timezone(timedelta(hours=4))
_UNICODE_FONT_CACHE: str | None | bool = False


def _find_unicode_font() -> str | None:
    global _UNICODE_FONT_CACHE
    if _UNICODE_FONT_CACHE is not False:
        return _UNICODE_FONT_CACHE  # type: ignore[return-value]
    candidates: list[Path] = []
    env_dir = (os.environ.get("DEJAVU_FONT_DIR") or "").strip()
    if env_dir:
        candidates.append(Path(env_dir) / "DejaVuSans.ttf")
    candidates.extend(
        [
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
            Path("C:/Windows/Fonts/arial.ttf"),
        ]
    )
    for p in candidates:
        if p.is_file():
            _UNICODE_FONT_CACHE = str(p)
            return _UNICODE_FONT_CACHE
    _UNICODE_FONT_CACHE = None
    return None


def _watermark_label(course_name: str, user_label: str, stamp_time: str | None = None) -> str:
    ts = stamp_time or datetime.now(_BAKU_TZ).strftime("%d.%m.%Y %H:%M")
    parts = [p for p in [(course_name or "").strip(), (user_label or "").strip(), ts] if p]
    return " | ".join(parts)[:180]


def _stamp_page(page: fitz.Page, *, course_name: str, user_label: str, stamp_time: str | None = None) -> None:
    label = _watermark_label(course_name, user_label, stamp_time=stamp_time)
    if not label:
        return
    fname = "helv"
    if not label.isascii():
        fontfile = _find_unicode_font()
        if fontfile:
            try:
                page.insert_font(fontname="wmfont", fontfile=fontfile)
                fname = "wmfont"
            except Exception:  # noqa: BLE001
                fname = "helv"
    rect = page.rect
    # Alt sətir watermark
    page.insert_text(
        fitz.Point(28, max(20, rect.height - 14)),
        label,
        fontsize=8,
        fontname=fname,
        color=(0.45, 0.45, 0.45),
        fill_opacity=0.75,
        overlay=True,
    )
    # Diaqonal şəffaf watermark (3 səviyyədə)
    diag_size = max(14, min(22, rect.width / 26))
    for y_ratio in (0.28, 0.56, 0.84):
        anchor = fitz.Point(rect.width * 0.14, rect.height * y_ratio)
        page.insert_text(
            anchor,
            label,
            fontsize=diag_size,
            fontname=fname,
            color=(0.45, 0.45, 0.45),
            fill_opacity=0.14,
            morph=(anchor, fitz.Matrix(-30)),
            overlay=True,
        )


def apply_watermark(pdf_bytes: bytes, *, course_name: str, user_label: str) -> bytes:
    """Hər səhifəyə diaqonal + alt sətir watermark yazır; xəta olsa orijinal qaytarılır."""
    if not ((course_name or "").strip() or (user_label or "").strip()) or not pdf_bytes:
        return pdf_bytes
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    except Exception:  # noqa: BLE001
        return pdf_bytes
    try:
        ts = datetime.now(_BAKU_TZ).strftime("%d.%m.%Y %H:%M")
        for page in doc:
            _stamp_page(page, course_name=course_name, user_label=user_label, stamp_time=ts)
        out = BytesIO()
        doc.save(out, deflate=True)
        return out.getvalue()
    except Exception:  # noqa: BLE001
        return pdf_bytes
    finally:
        doc.close()


def get_pdf_page_count(pdf_bytes: bytes) -> int:
    if not pdf_bytes:
        return 0
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        return len(doc)
    finally:
        doc.close()


def render_watermarked_page_png(
    pdf_bytes: bytes,
    *,
    page_number: int,
    course_name: str,
    user_label: str,
    dpi: int = 150,
    stamp_time: str | None = None,
) -> bytes:
    """1-based page_number səhifəsini watermark həkk olunmuş PNG şəkil kimi qaytarır."""
    if not pdf_bytes:
        raise HTTPException(status_code=404, detail="PDF tapılmadı")
    clamped_dpi = max(96, min(220, int(dpi or 150)))
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        total = len(doc)
        if page_number < 1 or page_number > total:
            raise HTTPException(status_code=404, detail="Səhifə tapılmadı")
        page = doc[page_number - 1]
        _stamp_page(page, course_name=course_name, user_label=user_label, stamp_time=stamp_time)
        pix = page.get_pixmap(dpi=clamped_dpi, alpha=False)
        return pix.tobytes("png")
    finally:
        doc.close()


def reject_download_attempt(*, disposition: str | None = None, download: bool | None = None) -> None:
    disp = (disposition or "").strip().lower()
    if download is True or disp in {"attachment", "download"}:
        raise HTTPException(status_code=403, detail="PDF yükləmə icazəsi yoxdur")


async def load_entitlement_or_404(
    db: AsyncSession, entitlement_id: int
) -> BookletCourseEntitlement:
    ent = await db.get(BookletCourseEntitlement, entitlement_id)
    if ent is None:
        raise HTTPException(status_code=404, detail="Hüquq tapılmadı və ya ləğv edilib")
    return ent


async def assert_entitlement_course_access(
    db: AsyncSession, ent: BookletCourseEntitlement, user: User
) -> Course:
    return await ensure_course_access(int(ent.course_id), user, db)


async def issue_view_token_for_user(
    db: AsyncSession,
    *,
    entitlement_id: int,
    actor: User,
    ip_address: str | None = None,
) -> tuple[str, int, BookletCourseEntitlement]:
    ent = await load_entitlement_or_404(db, entitlement_id)
    await assert_entitlement_course_access(db, ent, actor)
    token, expires_in = create_view_token(
        entitlement_id=int(ent.id),
        user_id=int(actor.id),
        course_id=int(ent.course_id),
    )
    await write_audit(
        db,
        action="booklet_entitlement.view_token",
        actor_user_id=actor.id,
        resource_type=REF_TYPE,
        resource_id=ent.id,
        ip_address=ip_address,
        meta={"course_id": ent.course_id, "catalog_item_id": ent.catalog_item_id},
    )
    return token, expires_in, ent


async def build_view_pdf_bytes(
    db: AsyncSession,
    *,
    entitlement_id: int,
    actor: User,
    ip_address: str | None = None,
) -> bytes:
    """Aktiv entitlement + kurs icazəsi ilə MinIO-dan oxuyur, watermark tətbiq edir."""
    ent = await load_entitlement_or_404(db, entitlement_id)
    course = await assert_entitlement_course_access(db, ent, actor)
    catalog = await db.get(BookletCatalogItem, int(ent.catalog_item_id))
    if catalog is None or not (catalog.object_key or "").strip():
        raise HTTPException(status_code=404, detail="PDF tapılmadı")

    settings = get_settings()
    try:
        raw = StorageService().get_bytes(settings.minio_bucket_uploads, catalog.object_key)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=404, detail="PDF tapılmadı") from exc

    user_label = (getattr(actor, "full_name", None) or getattr(actor, "email", None) or f"user-{actor.id}")
    marked = apply_watermark(raw, course_name=course.name, user_label=str(user_label))

    await write_audit(
        db,
        action="booklet_entitlement.view",
        actor_user_id=actor.id,
        resource_type=REF_TYPE,
        resource_id=ent.id,
        ip_address=ip_address,
        meta={
            "course_id": ent.course_id,
            "catalog_item_id": ent.catalog_item_id,
            # object_key heç vaxt audit/meta-ya yazılmır
            "bytes": len(marked),
        },
    )
    return marked


async def resolve_view_actor(
    db: AsyncSession,
    *,
    entitlement_id: int,
    user: User | None,
    token: str | None,
) -> User:
    """Auth istifadəçi və ya müvəqqəti view token; token eid uyğun olmalıdır."""
    if token:
        claims = verify_view_token(token)
        if int(claims["entitlement_id"]) != int(entitlement_id):
            raise HTTPException(status_code=403, detail="Token bu PDF üçün keçərli deyil")
        token_user = await db.get(User, int(claims["user_id"]))
        if token_user is None or token_user.deleted_at is not None:
            raise HTTPException(status_code=401, detail="Baxış tokeni etibarsızdır")
        # Token-dəki course_id ilə entitlement uyğunluğu
        ent = await load_entitlement_or_404(db, entitlement_id)
        if int(ent.course_id) != int(claims["course_id"]):
            raise HTTPException(status_code=403, detail="Token bu PDF üçün keçərli deyil")
        await assert_entitlement_course_access(db, ent, token_user)
        return token_user
    if user is None:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    return user
