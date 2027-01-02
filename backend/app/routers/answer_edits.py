from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models.entities import User
from app.services.answer_edits import apply_edit, edit_board

router = APIRouter(prefix="/api/answer-edits", tags=["answer-edits"])


class AnswerEditIn(BaseModel):
    exam_id: int
    mode: str
    kind: str
    question_number: int
    student_id: int | None = None
    value: str | None = None
    extra_answers: list[str] = Field(default_factory=list)
    points: float | None = None


@router.get("/latest")
async def get_latest_answer_edit_board(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    return await edit_board(db, user)


@router.post("/apply")
async def post_apply_answer_edit(
    payload: AnswerEditIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    return await apply_edit(db, user, payload.model_dump())
