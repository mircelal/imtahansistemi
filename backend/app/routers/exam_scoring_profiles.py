"""İmtahan hesablama profilləri — DİM qrupları, buraxılış və sərbəst profil CRUD."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import ensure_exam_write, get_current_user
from app.models.entities import ExamScoringProfile, User, UserRole
from app.services.course_menu import owner_clause, staff_course_ids, staff_menu_course
from app.schemas.exam_scoring_profiles import (
    ApplyScoringProfileRequest,
    ExamScoringProfileCreate,
    ExamScoringProfileOut,
    ExamScoringProfileUpdate,
)
from app.services.exam_lifecycle import assert_exam_content_editable
from app.services.exam_scoring_profiles import (
    apply_scoring_profile_to_grading_config,
    canonical_formula_config,
    exam_fields_from_formula_config,
    merge_profile_into_grading_policy,
)
from app.services.exam_types import normalize_exam_category
from app.services.grading_config import validate_grading_config
from app.services.omr_template_stale import mark_exam_omr_templates_stale

router = APIRouter(prefix="/api/exam-scoring-profiles", tags=["exam-scoring-profiles"])


def _require_staff(user: User) -> None:
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        raise HTTPException(status_code=403, detail="Bu əməliyyat üçün icazə yoxdur")


async def _write_scope(db: AsyncSession, user: User, course_id: int | None) -> int | None:
    """Admin → platforma profilləri (None); kurs heyəti → yalnız öz kursunun profilləri."""
    course = await staff_menu_course(db, user, "scoring", course_id)
    return None if course is None else course.id


async def _owned_profile(db: AsyncSession, profile_id: int, scope: int | None) -> ExamScoringProfile:
    row = await db.get(ExamScoringProfile, profile_id)
    if row is None or row.course_id != scope:
        raise HTTPException(status_code=404, detail="Profil tapılmadı")
    return row


async def _can_read_profile(db: AsyncSession, user: User, row: ExamScoringProfile) -> bool:
    if user.role == UserRole.ADMIN or row.course_id is None:
        return True
    return int(row.course_id) in await staff_course_ids(db, user)


@router.get("/", response_model=list[ExamScoringProfileOut])
async def list_scoring_profiles(
    category: str | None = Query(None),
    active_only: bool = Query(True),
    owned_only: bool = Query(False),
    course_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_staff(user)
    from app.services.exam_scoring_profiles import ensure_builtin_scoring_profiles

    n = await ensure_builtin_scoring_profiles(db)
    if n:
        await db.commit()
    stmt = select(ExamScoringProfile).order_by(ExamScoringProfile.is_builtin.desc(), ExamScoringProfile.name.asc())
    if owned_only:
        stmt = stmt.where(owner_clause(ExamScoringProfile.course_id, await _write_scope(db, user, course_id)))
    elif user.role != UserRole.ADMIN:
        own_ids = await staff_course_ids(db, user)
        stmt = stmt.where(
            or_(ExamScoringProfile.course_id.is_(None), ExamScoringProfile.course_id.in_(own_ids or [-1]))
        )
    if active_only:
        stmt = stmt.where(ExamScoringProfile.is_active.is_(True))
    if category:
        cat = await normalize_exam_category(db, category)
        stmt = stmt.where(ExamScoringProfile.category == cat)
    rows = list((await db.scalars(stmt)).all())
    items: list[ExamScoringProfileOut] = []
    for row in rows:
        item = ExamScoringProfileOut.model_validate(row)
        item = item.model_copy(update={"formula_config": canonical_formula_config(dict(item.formula_config or {}))})
        items.append(item)
    return items


@router.get("/{profile_id}", response_model=ExamScoringProfileOut)
async def get_scoring_profile(
    profile_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_staff(user)
    row = await db.get(ExamScoringProfile, profile_id)
    if row is None or not await _can_read_profile(db, user, row):
        raise HTTPException(status_code=404, detail="Profil tapılmadı")
    return ExamScoringProfileOut.model_validate(row)


@router.post("/", response_model=ExamScoringProfileOut)
async def create_scoring_profile(
    payload: ExamScoringProfileCreate,
    course_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    scope = await _write_scope(db, user, course_id)
    entity = ExamScoringProfile(
        course_id=scope,
        name=payload.name.strip(),
        category=await normalize_exam_category(db, payload.category),
        description=payload.description,
        formula_config=dict(payload.formula_config or {}),
        is_builtin=False,
        is_active=bool(payload.is_active),
        created_by_id=user.id,
    )
    db.add(entity)
    await db.commit()
    await db.refresh(entity)
    return ExamScoringProfileOut.model_validate(entity)


@router.put("/{profile_id}", response_model=ExamScoringProfileOut)
async def update_scoring_profile(
    profile_id: int,
    payload: ExamScoringProfileUpdate,
    course_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await _owned_profile(db, profile_id, await _write_scope(db, user, course_id))
    if row.is_builtin:
        raise HTTPException(status_code=400, detail="Sistem (DİM) profilləri redaktə olunmur — klonlayın")
    data = payload.model_dump(exclude_unset=True)
    if "category" in data and data["category"] is not None:
        data["category"] = await normalize_exam_category(db, data["category"])
    if "name" in data and data["name"] is not None:
        data["name"] = str(data["name"]).strip()
    for k, v in data.items():
        setattr(row, k, v)
    await db.commit()
    await db.refresh(row)
    return ExamScoringProfileOut.model_validate(row)


@router.post("/{profile_id}/clone", response_model=ExamScoringProfileOut)
async def clone_scoring_profile(
    profile_id: int,
    course_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    scope = await _write_scope(db, user, course_id)
    src = await db.get(ExamScoringProfile, profile_id)
    if src is None or not await _can_read_profile(db, user, src):
        raise HTTPException(status_code=404, detail="Profil tapılmadı")
    entity = ExamScoringProfile(
        course_id=scope,
        name=f"{src.name} (klon)",
        category=src.category,
        description=src.description,
        formula_config=dict(src.formula_config or {}),
        is_builtin=False,
        is_active=True,
        created_by_id=user.id,
    )
    db.add(entity)
    await db.commit()
    await db.refresh(entity)
    return ExamScoringProfileOut.model_validate(entity)


@router.delete("/{profile_id}")
async def delete_scoring_profile(
    profile_id: int,
    course_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await _owned_profile(db, profile_id, await _write_scope(db, user, course_id))
    if row.is_builtin:
        raise HTTPException(status_code=400, detail="Sistem (DİM) profilləri silinmir")
    row.is_active = False
    await db.commit()
    return {"message": "Profil deaktiv edildi", "id": profile_id}


# Apply endpoint lives under /api/exams — registered from exams router for path consistency
async def apply_scoring_profile_to_exam(
    exam_id: int,
    profile_id: int,
    payload: ApplyScoringProfileRequest,
    db: AsyncSession,
    user: User,
) -> dict:
    exam = await ensure_exam_write(exam_id, user, db)
    assert_exam_content_editable(exam)
    profile = await db.get(ExamScoringProfile, profile_id)
    if profile is None or not profile.is_active or profile.course_id not in (None, exam.course_id):
        raise HTTPException(status_code=404, detail="Profil tapılmadı")

    fc = canonical_formula_config(dict(profile.formula_config or {}))
    gc = apply_scoring_profile_to_grading_config(
        fc,
        dict(exam.grading_config or {}),
        replace_blocks=bool(payload.replace_blocks),
    )
    q_count = int(exam.question_count or 0)
    if payload.update_exam_fields:
        fields = exam_fields_from_formula_config(fc)
        if "question_count" in fields:
            q_count = int(fields["question_count"])
            exam.question_count = q_count
        if "options_per_question" in fields:
            exam.options_per_question = int(fields["options_per_question"])
        if "negative_marking" in fields:
            exam.negative_marking = bool(fields["negative_marking"])
        if "negative_ratio" in fields:
            exam.negative_ratio = float(fields["negative_ratio"])

    validate_grading_config(gc, q_count)
    exam.grading_config = gc
    exam.grading_policy = merge_profile_into_grading_policy(
        dict(exam.grading_policy or {}), fc, gc
    )
    exam.exam_category = profile.category
    exam.scoring_profile_id = profile.id
    await mark_exam_omr_templates_stale(db, exam_id)
    await db.commit()
    await db.refresh(exam)
    return {
        "message": "Hesablama profili tətbiq olundu",
        "exam_id": exam.id,
        "scoring_profile_id": profile.id,
        "exam_category": exam.exam_category,
        "grading_config": exam.grading_config,
        "grading_policy": exam.grading_policy,
        "question_count": exam.question_count,
        "options_per_question": exam.options_per_question,
        "negative_marking": exam.negative_marking,
    }
