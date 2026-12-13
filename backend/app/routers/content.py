"""Public feed + engagement (like/comment) + admin CMS for xəbərlər / elanlar / reklamlar."""

from __future__ import annotations

import re
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user, get_optional_user, require_admin
from app.models.entities import (
    ContentKind,
    ContentPost,
    ContentPostComment,
    ContentPostLike,
    User,
    UserRole,
)
from app.schemas.content import (
    ContentCommentCreate,
    ContentCommentOut,
    ContentLikeOut,
    ContentPostCreate,
    ContentPostOut,
    ContentPostUpdate,
    HomeFeedOut,
)
from app.services.storage import StorageService

router = APIRouter(tags=["content"])

_settings = get_settings()
MAX_COVER_BYTES = 5 * 1024 * 1024
ALLOWED_COVER_TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif"}
_COVER_FILE_RE = re.compile(r"^[a-f0-9]{32}\.(png|jpg|jpeg|webp|gif)$", re.IGNORECASE)



async def _engagement_maps(
    db: AsyncSession,
    post_ids: list[int],
    user_id: int | None,
) -> tuple[dict[int, int], dict[int, int], set[int]]:
    if not post_ids:
        return {}, {}, set()
    like_rows = (
        await db.execute(
            select(ContentPostLike.post_id, func.count())
            .where(ContentPostLike.post_id.in_(post_ids))
            .group_by(ContentPostLike.post_id)
        )
    ).all()
    comment_rows = (
        await db.execute(
            select(ContentPostComment.post_id, func.count())
            .where(ContentPostComment.post_id.in_(post_ids))
            .group_by(ContentPostComment.post_id)
        )
    ).all()
    likes = {int(pid): int(n) for pid, n in like_rows}
    comments = {int(pid): int(n) for pid, n in comment_rows}
    liked: set[int] = set()
    if user_id is not None:
        liked_rows = (
            await db.scalars(
                select(ContentPostLike.post_id).where(
                    ContentPostLike.post_id.in_(post_ids),
                    ContentPostLike.user_id == user_id,
                )
            )
        ).all()
        liked = {int(x) for x in liked_rows}
    return likes, comments, liked


def _serialize(
    row: ContentPost,
    *,
    likes_count: int = 0,
    comments_count: int = 0,
    liked_by_me: bool = False,
) -> ContentPostOut:
    base = ContentPostOut.model_validate(row)
    return base.model_copy(
        update={
            "likes_count": likes_count,
            "comments_count": comments_count,
            "liked_by_me": liked_by_me,
        }
    )


async def _serialize_many(
    db: AsyncSession,
    rows: list[ContentPost],
    user: User | None,
) -> list[ContentPostOut]:
    likes, comments, liked = await _engagement_maps(
        db, [r.id for r in rows], user.id if user else None
    )
    return [
        _serialize(
            r,
            likes_count=likes.get(r.id, 0),
            comments_count=comments.get(r.id, 0),
            liked_by_me=r.id in liked,
        )
        for r in rows
    ]


def _published_filter():
    return ContentPost.is_published.is_(True)


@router.get("/api/public/feed", response_model=HomeFeedOut)
async def public_home_feed(
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(get_optional_user),
    limit: int = Query(default=12, ge=1, le=50),
):
    """Şagird app ana səhifə — elan, reklam, xəbərlər."""
    q = (
        select(ContentPost)
        .where(_published_filter())
        .order_by(
            ContentPost.is_pinned.desc(),
            ContentPost.published_at.desc().nullslast(),
            ContentPost.id.desc(),
        )
    )
    rows = list((await db.scalars(q)).all())
    ann_rows = [r for r in rows if r.kind == ContentKind.ANNOUNCEMENT.value][:8]
    promo_rows = [r for r in rows if r.kind == ContentKind.PROMO.value][:6]
    post_rows = [r for r in rows if r.kind == ContentKind.BLOG.value][:limit]
    announcements = await _serialize_many(db, ann_rows, user)
    promos = await _serialize_many(db, promo_rows, user)
    posts = await _serialize_many(db, post_rows, user)
    return HomeFeedOut(announcements=announcements, promos=promos, posts=posts)


@router.get("/api/public/feed/{post_id}", response_model=ContentPostOut)
async def public_feed_detail(
    post_id: int,
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    row = await db.get(ContentPost, post_id)
    if row is None or not row.is_published:
        raise HTTPException(status_code=404, detail="Məzmun tapılmadı")
    out = (await _serialize_many(db, [row], user))[0]
    return out


@router.get("/api/public/feed/{post_id}/comments", response_model=list[ContentCommentOut])
async def public_feed_comments(
    post_id: int,
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    row = await db.get(ContentPost, post_id)
    if row is None or not row.is_published:
        raise HTTPException(status_code=404, detail="Məzmun tapılmadı")
    q = (
        select(ContentPostComment, User.full_name)
        .join(User, User.id == ContentPostComment.user_id)
        .where(ContentPostComment.post_id == post_id)
        .order_by(ContentPostComment.created_at.asc())
        .limit(400)
    )
    rows = (await db.execute(q)).all()
    me = user.id if user else None
    by_id: dict[int, ContentPostComment] = {c.id: c for c, _ in rows}
    names: dict[int, str] = {c.id: (name or "İstifadəçi") for c, name in rows}
    reply_counts: dict[int, int] = {}
    for c, _ in rows:
        if c.parent_id is not None:
            reply_counts[c.parent_id] = reply_counts.get(c.parent_id, 0) + 1

    out: list[ContentCommentOut] = []
    for c, name in rows:
        parent_author = None
        if c.parent_id is not None:
            parent_author = names.get(c.parent_id)
            if parent_author is None and c.parent_id in by_id:
                parent_author = "İstifadəçi"
        out.append(
            ContentCommentOut(
                id=c.id,
                post_id=c.post_id,
                user_id=c.user_id,
                author_name=name or "İstifadəçi",
                body=c.body,
                created_at=c.created_at,
                is_mine=me is not None and c.user_id == me,
                parent_id=c.parent_id,
                parent_author_name=parent_author,
                reply_count=reply_counts.get(c.id, 0),
            )
        )
    return out


@router.post("/api/student/feed/{post_id}/like", response_model=ContentLikeOut)
async def toggle_feed_like(
    post_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    row = await db.get(ContentPost, post_id)
    if row is None or not row.is_published:
        raise HTTPException(status_code=404, detail="Məzmun tapılmadı")
    existing = await db.scalar(
        select(ContentPostLike).where(
            ContentPostLike.post_id == post_id,
            ContentPostLike.user_id == user.id,
        )
    )
    if existing:
        await db.delete(existing)
        liked = False
    else:
        db.add(ContentPostLike(post_id=post_id, user_id=user.id, created_at=datetime.utcnow()))
        liked = True
    await db.commit()
    count = int(
        await db.scalar(
            select(func.count()).select_from(ContentPostLike).where(ContentPostLike.post_id == post_id)
        )
        or 0
    )
    return ContentLikeOut(likes_count=count, liked_by_me=liked)


@router.post("/api/student/feed/{post_id}/comments", response_model=ContentCommentOut)
async def create_feed_comment(
    post_id: int,
    payload: ContentCommentCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    row = await db.get(ContentPost, post_id)
    if row is None or not row.is_published:
        raise HTTPException(status_code=404, detail="Məzmun tapılmadı")
    body = payload.body.strip()
    if not body:
        raise HTTPException(status_code=400, detail="Şərh boş ola bilməz")

    parent_id = payload.parent_id
    parent_author: str | None = None
    if parent_id is not None:
        parent = await db.get(ContentPostComment, parent_id)
        if parent is None or parent.post_id != post_id:
            raise HTTPException(status_code=400, detail="Cavab verilən şərh tapılmadı")
        parent_user = await db.get(User, parent.user_id)
        parent_author = (parent_user.full_name if parent_user else None) or "İstifadəçi"
        # Max depth 2: cavabın cavabı eyni thread-də (kökün altında) saxlanır
        if parent.parent_id is not None:
            parent_id = parent.parent_id
            root = await db.get(ContentPostComment, parent_id)
            if root is None or root.post_id != post_id:
                raise HTTPException(status_code=400, detail="Cavab verilən şərh tapılmadı")

    c = ContentPostComment(
        post_id=post_id,
        user_id=user.id,
        parent_id=parent_id,
        body=body,
        created_at=datetime.utcnow(),
    )
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return ContentCommentOut(
        id=c.id,
        post_id=c.post_id,
        user_id=c.user_id,
        author_name=user.full_name or "İstifadəçi",
        body=c.body,
        created_at=c.created_at,
        is_mine=True,
        parent_id=c.parent_id,
        parent_author_name=parent_author,
        reply_count=0,
    )


@router.delete("/api/student/feed/comments/{comment_id}")
async def delete_feed_comment(
    comment_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    c = await db.get(ContentPostComment, comment_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Şərh tapılmadı")
    if c.user_id != user.id and user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Forbidden")
    await db.execute(delete(ContentPostComment).where(ContentPostComment.id == comment_id))
    await db.commit()
    return {"ok": True}


@router.post("/api/admin/content/upload-cover")
async def admin_upload_content_cover(
    _: User = Depends(require_admin),
    file: UploadFile = File(...),
):
    """Örtük şəkli — MinIO-ya yüklənir, public URL qaytarır."""
    ctype = (file.content_type or "").split(";")[0].strip().lower()
    if ctype not in ALLOWED_COVER_TYPES:
        raise HTTPException(status_code=400, detail="Yalnız PNG, JPEG, WEBP və ya GIF qəbul edilir")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Fayl boşdur")
    if len(raw) > MAX_COVER_BYTES:
        raise HTTPException(status_code=400, detail="Şəkil çox böyükdür (max 5 MB)")
    ext = {
        "image/png": ".png",
        "image/jpeg": ".jpg",
        "image/webp": ".webp",
        "image/gif": ".gif",
    }[ctype]
    filename = f"{uuid.uuid4().hex}{ext}"
    object_name = f"content/covers/{filename}"
    storage = StorageService()
    storage.upload_bytes(_settings.minio_bucket_uploads, object_name, raw, ctype)
    url = f"/api/public/content/media/{filename}"
    return {"ok": True, "url": url, "content_type": ctype}


@router.get("/api/public/content/media/{filename}")
async def public_content_media(filename: str):
    name = (filename or "").strip().lower()
    if not _COVER_FILE_RE.match(name):
        raise HTTPException(status_code=404, detail="Tapılmadı")
    # normalize jpeg → stored as .jpg
    if name.endswith(".jpeg"):
        name = name[:-5] + ".jpg"
    object_name = f"content/covers/{name}"
    storage = StorageService()
    try:
        data = storage.get_bytes(_settings.minio_bucket_uploads, object_name)
    except Exception:
        raise HTTPException(status_code=404, detail="Şəkil tapılmadı")
    ctype = "image/jpeg"
    if name.endswith(".png"):
        ctype = "image/png"
    elif name.endswith(".webp"):
        ctype = "image/webp"
    elif name.endswith(".gif"):
        ctype = "image/gif"
    return Response(
        content=data,
        media_type=ctype,
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.get("/api/admin/content", response_model=list[ContentPostOut])
async def admin_list_content(
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    kind: str | None = None,
    q: str | None = Query(default=None, description="Başlıq / mətn / badge axtarışı"),
    published: str | None = Query(default=None, description="all | yes | no"),
    pinned: bool | None = None,
):
    stmt = select(ContentPost).order_by(
        ContentPost.is_pinned.desc(),
        ContentPost.published_at.desc().nullslast(),
        ContentPost.id.desc(),
    )
    if kind:
        stmt = stmt.where(ContentPost.kind == kind.strip().lower())
    pub = (published or "all").strip().lower()
    if pub in {"yes", "true", "1", "published"}:
        stmt = stmt.where(ContentPost.is_published.is_(True))
    elif pub in {"no", "false", "0", "draft"}:
        stmt = stmt.where(ContentPost.is_published.is_(False))
    if pinned is True:
        stmt = stmt.where(ContentPost.is_pinned.is_(True))
    elif pinned is False:
        stmt = stmt.where(ContentPost.is_pinned.is_(False))
    needle = (q or "").strip()
    if needle:
        like = f"%{needle}%"
        stmt = stmt.where(
            or_(
                ContentPost.title.ilike(like),
                ContentPost.summary.ilike(like),
                ContentPost.body.ilike(like),
                ContentPost.badge.ilike(like),
            )
        )
    rows = list((await db.scalars(stmt)).all())
    return await _serialize_many(db, rows, None)


@router.post("/api/admin/content", response_model=ContentPostOut)
def _should_send_content_push(kind: str, send_push: bool | None) -> bool:
    if send_push is not None:
        return bool(send_push)
    return (kind or "blog").lower() != "promo"


async def admin_create_content(
    payload: ContentPostCreate,
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.utcnow()
    row = ContentPost(
        kind=payload.kind,
        title=payload.title.strip(),
        summary=(payload.summary or "").strip() or None,
        body=payload.body or "",
        cover_image_url=(payload.cover_image_url or "").strip() or None,
        cta_label=(payload.cta_label or "").strip() or None,
        cta_url=(payload.cta_url or "").strip() or None,
        badge=(payload.badge or "").strip() or None,
        is_published=payload.is_published,
        is_pinned=payload.is_pinned,
        sort_order=payload.sort_order,
        published_at=now if payload.is_published else None,
        created_by_id=user.id,
        created_at=now,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    if row.is_published and _should_send_content_push(row.kind, payload.send_push):
        from app.services.notify import enqueue_content_published

        enqueue_content_published(row.id)
    return _serialize(row)


@router.put("/api/admin/content/{post_id}", response_model=ContentPostOut)
async def admin_update_content(
    post_id: int,
    payload: ContentPostUpdate,
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    row = await db.get(ContentPost, post_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Tapılmadı")
    data = payload.model_dump(exclude_unset=True)
    send_push = data.pop("send_push", None)
    was_pub = row.is_published
    for key, val in data.items():
        if isinstance(val, str):
            val = val.strip() or None if key != "title" and key != "body" else val.strip()
            if key == "title" and not val:
                raise HTTPException(status_code=400, detail="Başlıq boş ola bilməz")
        setattr(row, key, val)
    row.updated_at = datetime.utcnow()
    just_published = False
    if row.is_published and (not was_pub or row.published_at is None):
        row.published_at = datetime.utcnow()
        just_published = not was_pub
    await db.commit()
    await db.refresh(row)
    if just_published and _should_send_content_push(row.kind, send_push):
        from app.services.notify import enqueue_content_published

        enqueue_content_published(row.id)
    return (await _serialize_many(db, [row], None))[0]


@router.delete("/api/admin/content/{post_id}")
async def admin_delete_content(
    post_id: int,
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    row = await db.get(ContentPost, post_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Tapılmadı")
    await db.delete(row)
    await db.commit()
    return {"ok": True}


@router.post("/api/admin/content/seed-demo", response_model=list[ContentPostOut])
async def admin_seed_demo_content(
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Demo xəbər / elan / reklam — yalnız boşdursa əlavə edir."""
    existing = await db.scalar(select(ContentPost.id).limit(1))
    if existing is not None:
        rows = list((await db.scalars(select(ContentPost).order_by(ContentPost.id))).all())
        return await _serialize_many(db, rows, None)

    now = datetime.utcnow()
    demos = [
        ContentPost(
            kind=ContentKind.ANNOUNCEMENT.value,
            title="Yeni buraxılış imtahanı açıldı",
            summary="Bakı və regionlar üzrə qeydiyyat başladı. Yerini xəritədən seç.",
            body="Buraxılış imtahanı üçün biletlər satışdadır. Təqvimə baxın, yaxın mərkəzi seçin və onlayn ödəniş edin.",
            badge="Elan",
            is_published=True,
            is_pinned=True,
            sort_order=1,
            published_at=now,
            created_by_id=user.id,
        ),
        ContentPost(
            kind=ContentKind.ANNOUNCEMENT.value,
            title="Nəticələr 24 saat ərzində",
            summary="Skan bitəndən sonra analitika kabinetinizdə görünür.",
            body="OMR skan tamamlandıqdan sonra faiz, fənn bölgüsü və kohort müqayisəsi avtomatik yenilənir.",
            badge="Yenilik",
            is_published=True,
            is_pinned=False,
            sort_order=2,
            published_at=now,
            created_by_id=user.id,
        ),
        ContentPost(
            kind=ContentKind.PROMO.value,
            title="Erkən qeydiyyat endirimi",
            summary="Seçilmiş imtahanlarda 10% endirim — bu həftə.",
            body="Kampaniya yalnız onlayn ödənişlə keçərlidir. Şərtlər biletdə göstərilir.",
            badge="Kampaniya",
            cta_label="İmtahanlara bax",
            cta_url="/exams",
            is_published=True,
            is_pinned=True,
            sort_order=1,
            published_at=now,
            created_by_id=user.id,
        ),
        ContentPost(
            kind=ContentKind.PROMO.value,
            title="Kurs tərəfdaşlığı",
            summary="Kursunuz Bilik platformasına qoşulsun.",
            body="Menecer paneli, bilet satışı və skan axını bir yerdə. Əlaqə: admin.",
            badge="Reklam",
            cta_label="Ətraflı",
            cta_url="/",
            is_published=True,
            sort_order=2,
            published_at=now,
            created_by_id=user.id,
        ),
        ContentPost(
            kind=ContentKind.BLOG.value,
            title="İmtahana necə hazırlaşmalı?",
            summary="3 praktiki addım: plan, məşq, nəticə analizi.",
            body=(
                "1) Həftəlik mövzu planı qurun.\n\n"
                "2) Keçmiş nəticələrə baxın — zəif fənnləri seçin.\n\n"
                "3) Hər imtahandan sonra analitikanı oxuyun və növbəti hədəfi təyin edin.\n\n"
                "Bilik kabinetində trend qrafiki və fənn barları bu prosesi asanlaşdırır."
            ),
            badge="Xəbər",
            is_published=True,
            sort_order=1,
            published_at=now,
            created_by_id=user.id,
        ),
        ContentPost(
            kind=ContentKind.BLOG.value,
            title="Bilet QR və giriş qaydaları",
            summary="Mərkəzdə QR skanı — telefon ekranı kifayətdir.",
            body=(
                "Ödənişdən sonra biletlər bölməsində QR görünür. "
                "Operator skanı təsdiqləyir. PDF qəbul vərəqini paylaşa bilərsiniz.\n\n"
                "Telefon batareyasını yoxlayın — şəbəkə olmasa da QR offline işləyir."
            ),
            badge="Bələdçi",
            is_published=True,
            sort_order=2,
            published_at=now,
            created_by_id=user.id,
        ),
        ContentPost(
            kind=ContentKind.BLOG.value,
            title="Nəticələr və analitika yeniləndi",
            summary="Daha aydın skor, fənn bölgüsü və trend.",
            body=(
                "Tətbiqdə ödəniş App Store / Play Billing olmadan sayta yönləndirilir — "
                "komissiya yoxdur.\n\n"
                "Nəticələr və profil peşəkar dizaynla yenilənib — skoru, fənnləri və "
                "zaman içində inkişafı bir baxışda görə bilərsiniz."
            ),
            badge="Məhsul",
            is_published=True,
            sort_order=3,
            published_at=now,
            created_by_id=user.id,
        ),
    ]
    for row in demos:
        db.add(row)
    await db.commit()
    rows = list((await db.scalars(select(ContentPost).order_by(ContentPost.id))).all())
    return await _serialize_many(db, rows, None)
