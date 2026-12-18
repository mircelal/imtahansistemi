"""Kurs PDF kitabça — entitlement view/print (MinIO stream, token, watermark)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from io import BytesIO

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


def apply_watermark(pdf_bytes: bytes, *, course_name: str, user_label: str) -> bytes:
    """Hər səhifənin altına kurs + istifadəçi watermark yazır; xəta olsa orijinal qaytarılır."""
    label = f"{(course_name or '').strip()} | {(user_label or '').strip()}".strip(" |")
    if not label or not pdf_bytes:
        return pdf_bytes
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    except Exception:  # noqa: BLE001
        return pdf_bytes
    try:
        for page in doc:
            rect = page.rect
            page.insert_text(
                fitz.Point(36, max(24, rect.height - 18)),
                label[:180],
                fontsize=8,
                fontname="helv",
                color=(0.55, 0.55, 0.55),
            )
        out = BytesIO()
        doc.save(out, deflate=True)
        return out.getvalue()
    except Exception:  # noqa: BLE001
        return pdf_bytes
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
