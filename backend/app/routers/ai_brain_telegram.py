"""AI Beyni — Telegram hesabının bağlanması (yalnız admin). Nömrə, kod və şifrə burada saxlanmır və jurnala yazılmır."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import require_admin
from app.models.entities import User
from app.services import ai_brain_telegram as tg
from app.services.ai_brain_sources import SourceError

router = APIRouter(prefix="/api/ai-brain/telegram", tags=["ai-brain"])


class PhoneIn(BaseModel):
    phone: str = Field(min_length=8, max_length=20)


class CodeIn(BaseModel):
    code: str = Field(min_length=3, max_length=10)


class PasswordIn(BaseModel):
    password: str = Field(min_length=1, max_length=256)


async def _run(coro) -> dict:
    try:
        return await coro
    except SourceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/status")
async def telegram_status(db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    return await tg.status(db)


@router.post("/send-code")
async def telegram_send_code(body: PhoneIn, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    return await _run(tg.send_code(db, body.phone))


@router.post("/sign-in")
async def telegram_sign_in(body: CodeIn, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    return await _run(tg.sign_in(db, body.code))


@router.post("/password")
async def telegram_password(body: PasswordIn, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    return await _run(tg.check_password(db, body.password))


@router.post("/logout")
async def telegram_logout(db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    return await tg.logout(db)
