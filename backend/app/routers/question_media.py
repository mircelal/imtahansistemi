"""Sual şəkilləri və izah media (audio/video) — yükləmə və oxuma."""

from __future__ import annotations

import mimetypes
import uuid
from pathlib import PurePosixPath

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response

from app.config import get_settings
from app.deps import get_current_user, require_roles
from app.models.entities import User, UserRole
from app.services.storage import StorageService

router = APIRouter(tags=["question-media"])

_IMAGE_MIME = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/svg+xml": ".svg",
}
_AUDIO_MIME = {
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/ogg": ".ogg",
    "audio/webm": ".weba",
    "audio/mp4": ".m4a",
    "audio/aac": ".aac",
}
_VIDEO_MIME = {
    "video/mp4": ".mp4",
    "video/webm": ".webm",
    "video/ogg": ".ogv",
    "video/quicktime": ".mov",
}
_ALLOWED_MIME = {**_IMAGE_MIME, **_AUDIO_MIME, **_VIDEO_MIME}
_MAX_IMAGE_BYTES = 8 * 1024 * 1024
_MAX_AUDIO_BYTES = 30 * 1024 * 1024
_MAX_VIDEO_BYTES = 120 * 1024 * 1024


def _storage() -> StorageService:
    return StorageService()


def _max_bytes_for(content_type: str) -> int:
    if content_type in _IMAGE_MIME:
        return _MAX_IMAGE_BYTES
    if content_type in _AUDIO_MIME:
        return _MAX_AUDIO_BYTES
    if content_type in _VIDEO_MIME:
        return _MAX_VIDEO_BYTES
    return _MAX_IMAGE_BYTES


@router.post("/api/questions/media")
async def upload_question_media(
    file: UploadFile = File(...),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)),
):
    del user  # role-gated
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if content_type not in _ALLOWED_MIME:
        guess, _ = mimetypes.guess_type(file.filename or "")
        content_type = (guess or "").lower()
    if content_type not in _ALLOWED_MIME:
        raise HTTPException(
            status_code=400,
            detail="Yalnız şəkil (png/jpg/gif/webp/svg), audio (mp3/wav/ogg/m4a) və ya video (mp4/webm/mov) qəbul olunur",
        )

    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Boş fayl")
    max_bytes = _max_bytes_for(content_type)
    if len(data) > max_bytes:
        mb = max_bytes // (1024 * 1024)
        raise HTTPException(status_code=400, detail=f"Fayl ən çox {mb} MB ola bilər")

    ext = _ALLOWED_MIME[content_type]
    object_name = f"questions/{uuid.uuid4().hex}{ext}"
    cfg = get_settings()
    bucket = cfg.minio_bucket_uploads
    _storage().upload_bytes(bucket, object_name, data, content_type)
    media_id = PurePosixPath(object_name).name
    url = f"/api/media/questions/{media_id}"
    kind = "image" if content_type in _IMAGE_MIME else "audio" if content_type in _AUDIO_MIME else "video"
    return {
        "ok": True,
        "url": url,
        "media_id": media_id,
        "object_name": object_name,
        "content_type": content_type,
        "kind": kind,
        "size": len(data),
    }


@router.get("/api/media/questions/{media_id}")
async def get_question_media(
    media_id: str,
    user: User = Depends(get_current_user),
):
    """Media yalnız autentifikasiya olunmuş istifadəçilərə."""
    del user  # auth-gated
    safe = PurePosixPath(media_id).name
    if safe != media_id or ".." in media_id or "/" in media_id or "\\" in media_id:
        raise HTTPException(status_code=400, detail="Yanlış media id")
    if not any(safe.lower().endswith(ext) for ext in _ALLOWED_MIME.values()):
        raise HTTPException(status_code=400, detail="Yanlış media tipi")

    cfg = get_settings()
    object_name = f"questions/{safe}"
    try:
        data = _storage().get_bytes(cfg.minio_bucket_uploads, object_name)
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Media tapılmadı") from exc

    ctype = mimetypes.guess_type(safe)[0] or "application/octet-stream"
    return Response(
        content=data,
        media_type=ctype,
        headers={"Cache-Control": "private, max-age=86400"},
    )
