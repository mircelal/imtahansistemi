"""Ümumi beyin — söhbət və şəxsi yaddaş."""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.limiter import limiter
from app.models.entities import User
from app.services import system_brain
from app.services.voice_brain_tools import get_ai_quota

router = APIRouter(prefix="/api/system-brain", tags=["system-brain"])


class BrainChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=8000)


@router.get("/history")
async def brain_history(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if current_user.deleted_at is not None:
        raise HTTPException(status_code=401, detail="Account deleted")
    messages = await system_brain.history(db, current_user.id)
    notes = await system_brain.notes_for(db, current_user.id)
    quota = await get_ai_quota(db, current_user)
    return {
        "messages": [
            {
                "role": "user" if "user" in m.role else "assistant",
                "content": unpacked[0],
                "cards": unpacked[1],
                "used_ai": m.role == "assistant",
            }
            for m in messages
            for unpacked in (system_brain.unpack_message_content(m.content),)
        ],
        "notes": [n.content for n in notes],
        "quota": quota,
    }


@router.post("/chat")
@limiter.limit("30/minute")
async def brain_chat(
    request: Request,
    payload: BrainChatIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.deleted_at is not None:
        raise HTTPException(status_code=401, detail="Account deleted")
    return await system_brain.answer_rich(db, current_user, payload.message)
