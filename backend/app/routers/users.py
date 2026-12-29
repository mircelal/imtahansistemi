import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user, require_admin, require_roles
from app.models.entities import Student, User, UserRole
from app.schemas.auth import UserOut
from app.schemas.common import MessageResponse
from app.schemas.users_admin import AdminUserCreate, AdminUserPasswordSet, UserActivityItemOut
from app.security import hash_password
from app.services.storage import StorageService
from app.services.user_activity import build_user_activity_feed
from app.services.user_map import build_user_map

router = APIRouter(prefix="/api/users", tags=["users"])
_settings = get_settings()
_storage = StorageService()
_MAX_AVATAR = 2 * 1024 * 1024
_AVATAR_TYPES = frozenset({"image/png", "image/jpeg", "image/webp"})


@router.get("/", response_model=list[UserOut])
async def list_users(_: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    rows = (await db.scalars(select(User).where(User.deleted_at.is_(None)).order_by(User.id.desc()))).all()
    return [UserOut.model_validate(u) for u in rows]


@router.get("/map")
async def users_map(_: User = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> dict:
    return await build_user_map(db)


@router.get("/activity", response_model=list[UserActivityItemOut])
async def list_users_activity(
    user_id: int | None = None,
    category: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    limit: int = Query(default=150, ge=1, le=300),
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Administrator üçün bütün istifadəçilərin (və ya seçilmiş istifadəçinin) fəaliyyət jurnalı."""
    return await build_user_activity_feed(
        db,
        user_id=user_id,
        category=category,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
    )


@router.get("/teachers", response_model=list[UserOut])
async def list_teachers(
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
    db: AsyncSession = Depends(get_db),
):
    """Yoxlama təyini üçün müəllim siyahısı — admin və menecer."""
    rows = (
        await db.scalars(
            select(User)
            .where(User.role == UserRole.TEACHER, User.deleted_at.is_(None))
            .order_by(User.full_name.asc(), User.id.asc())
        )
    ).all()
    return [UserOut.model_validate(u) for u in rows]


@router.post("/", response_model=UserOut)
async def create_user(
    payload: AdminUserCreate,
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    exists = await db.scalar(select(User).where(User.email == payload.email))
    if exists:
        raise HTTPException(status_code=400, detail="Bu e-poçt artıq qeydiyyatdadır")
    role_map = {
        "admin": UserRole.ADMIN,
        "operator": UserRole.OPERATOR,
        "teacher": UserRole.TEACHER,
        "student": UserRole.STUDENT,
    }
    role = role_map[payload.role]
    linked_student_id: int | None = None
    if role == UserRole.STUDENT:
        st = await db.get(Student, payload.linked_student_id)
        if st is None:
            raise HTTPException(status_code=404, detail="Şagird tapılmadı")
        taken = await db.scalar(select(User).where(User.linked_student_id == payload.linked_student_id))
        if taken is not None:
            raise HTTPException(status_code=400, detail="Bu şagird artıq başqa istifadəçi hesabına bağlıdır")
        linked_student_id = payload.linked_student_id
    user = User(
        email=payload.email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=role,
        linked_student_id=linked_student_id,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return UserOut.model_validate(user)


@router.post("/{user_id}/password", response_model=MessageResponse)
async def set_user_password(
    user_id: int,
    payload: AdminUserPasswordSet,
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Administrator yeni şifrə qoyur. Köhnə şifrə hash-də saxlanır və geri oxunmur."""
    user = await db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        raise HTTPException(status_code=404, detail="İstifadəçi tapılmadı")
    user.password_hash = hash_password(payload.password)
    await db.commit()
    return MessageResponse(message="Şifrə yeniləndi")


def _can_set_avatar(actor: User, target: User) -> bool:
    if actor.id == target.id:
        return True
    if actor.role == UserRole.ADMIN:
        return True
    return False


@router.post("/{user_id}/avatar", response_model=MessageResponse)
async def upload_user_avatar(
    user_id: int,
    file: UploadFile = File(...),
    actor: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    target = await db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="İstifadəçi tapılmadı")
    if not _can_set_avatar(actor, target):
        raise HTTPException(status_code=403, detail="Forbidden")
    if not file.content_type or file.content_type not in _AVATAR_TYPES:
        raise HTTPException(status_code=400, detail="Yalnız PNG, JPEG və ya WEBP qəbul edilir")
    raw = await file.read()
    if len(raw) > _MAX_AVATAR:
        raise HTTPException(status_code=400, detail="Şəkil çox böyükdür (max 2 MB)")
    ext = Path(file.filename or "avatar.jpg").suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        ext = ".jpg" if file.content_type == "image/jpeg" else ".png"
        if file.content_type == "image/webp":
            ext = ".webp"
    object_name = f"avatars/user-{target.id}-{uuid.uuid4().hex}{ext}"
    _storage.upload_bytes(_settings.minio_bucket_uploads, object_name, raw, file.content_type)
    target.avatar_object_key = object_name
    await db.commit()
    return MessageResponse(message="Profil şəkli yeniləndi")


@router.get("/{user_id}/avatar")
async def get_user_avatar(
    user_id: int,
    actor: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    target = await db.get(User, user_id)
    if target is None or not target.avatar_object_key:
        raise HTTPException(status_code=404, detail="Avatar yoxdur")
    if actor.role == UserRole.STUDENT and actor.id != target.id:
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        data = _storage.get_bytes(_settings.minio_bucket_uploads, target.avatar_object_key)
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Avatar tapılmadı") from exc
    key = target.avatar_object_key
    ct = "image/jpeg"
    if key.endswith(".png"):
        ct = "image/png"
    elif key.endswith(".webp"):
        ct = "image/webp"
    return Response(content=data, media_type=ct)


@router.delete("/{user_id}")
async def delete_user(
    user_id: int,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Öz hesabınızı silə bilməzsiniz")
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="İstifadəçi tapılmadı")
    if user.role == UserRole.ADMIN:
        admin_count = await db.scalar(select(func.count()).select_from(User).where(User.role == UserRole.ADMIN))
        if admin_count is not None and admin_count <= 1:
            raise HTTPException(status_code=400, detail="Son administrator silinə bilməz")
    await db.delete(user)
    await db.commit()
    return {"ok": True}
