"""İmtahan mövzuları — Admin -> Menecer -> Şagird axını və kurs brendli PNG poster."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models.entities import (
    Course,
    CourseOperator,
    ExamTopicCourseShare,
    ExamTopicPack,
    Student,
    StudentTopicProgress,
    User,
    UserRole,
)
from app.services.exam_topic_poster import (
    POSTER_THEMES,
    build_poster_html,
    fallback_structure_topics,
    load_course_logo_data_uri,
    normalize_structured,
    render_poster_png,
    structure_topic_text_with_ai,
)

router = APIRouter(prefix="/api/exam-topics", tags=["exam-topics"])


# ----- Schemas -----


class AiStructureIn(BaseModel):
    raw_text: str = Field(..., min_length=1, max_length=20000)
    title: str | None = None
    grade_level: int | None = Field(default=None, ge=1, le=11)


class AiStructureOut(BaseModel):
    structured: dict[str, Any]
    used_ai: bool


class AdminPackCreateIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    subtitle: str | None = Field(default=None, max_length=255)
    session_id: int | None = None
    grade_level: int | None = Field(default=None, ge=1, le=11)
    exam_date_label: str | None = Field(default=None, max_length=64)
    raw_text: str = Field(default="", max_length=20000)
    structured_json: dict[str, Any] | None = None
    default_theme: str = "emerald_gold"
    target_all_courses: bool = True
    course_ids: list[int] = Field(default_factory=list)
    is_published_to_courses: bool = True


class AdminPackUpdateIn(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    subtitle: str | None = Field(default=None, max_length=255)
    session_id: int | None = None
    grade_level: int | None = Field(default=None, ge=1, le=11)
    exam_date_label: str | None = Field(default=None, max_length=64)
    raw_text: str | None = Field(default=None, max_length=20000)
    structured_json: dict[str, Any] | None = None
    default_theme: str | None = None
    target_all_courses: bool | None = None
    course_ids: list[int] | None = None
    is_published_to_courses: bool | None = None


class AdminPackOut(BaseModel):
    id: int
    title: str
    subtitle: str | None
    session_id: int | None
    grade_level: int | None
    exam_date_label: str | None
    raw_text: str
    structured_json: dict[str, Any]
    default_theme: str
    target_all_courses: bool
    course_ids: list[int]
    is_published_to_courses: bool
    opened_courses_count: int
    created_at: datetime
    updated_at: datetime


class ManagerPackPatchIn(BaseModel):
    is_open_to_students: bool | None = None
    poster_theme: str | None = None
    custom_note: str | None = Field(default=None, max_length=300)


class CoursePackOut(BaseModel):
    id: int
    title: str
    subtitle: str | None
    session_id: int | None
    grade_level: int | None
    exam_date_label: str | None
    structured_json: dict[str, Any]
    default_theme: str
    poster_theme: str
    custom_note: str | None
    is_open_to_students: bool
    opened_at: datetime | None
    course_id: int
    course_name: str
    course_address: str | None
    course_phone: str | None
    course_has_logo: bool
    created_at: datetime


class StudentPackOut(BaseModel):
    id: int
    title: str
    subtitle: str | None
    grade_level: int | None
    exam_date_label: str | None
    structured_json: dict[str, Any]
    poster_theme: str
    custom_note: str | None
    course_id: int
    course_name: str
    course_address: str | None
    course_phone: str | None
    course_has_logo: bool
    checked_keys: list[str]
    opened_at: datetime | None


class StudentProgressIn(BaseModel):
    checked_keys: list[str] = Field(default_factory=list)


# ----- Helpers -----


def _require_admin(user: User) -> None:
    if user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Yalnız administrator")


async def _user_courses(db: AsyncSession, user: User) -> list[Course]:
    if user.role == UserRole.ADMIN:
        return list((await db.scalars(select(Course).where(Course.is_active.is_(True)).order_by(Course.name.asc()))).all())
    if user.role == UserRole.MANAGER:
        return list((await db.scalars(select(Course).where(Course.manager_id == user.id).order_by(Course.id.asc()))).all())
    if user.role == UserRole.OPERATOR:
        cids = list(
            (await db.scalars(select(CourseOperator.course_id).where(CourseOperator.operator_user_id == user.id))).all()
        )
        if not cids:
            return []
        return list((await db.scalars(select(Course).where(Course.id.in_(cids)).order_by(Course.id.asc()))).all())
    raise HTTPException(status_code=403, detail="İcazə yoxdur")


async def _resolve_staff_course(db: AsyncSession, user: User, course_id: int | None) -> Course:
    courses = await _user_courses(db, user)
    if not courses:
        raise HTTPException(status_code=404, detail="Kurs tapılmadı")
    if course_id is not None:
        for c in courses:
            if int(c.id) == int(course_id):
                return c
        raise HTTPException(status_code=403, detail="Bu kursa giriş icazəniz yoxdur")
    return courses[0]


async def _ensure_course_has_pack_access(
    db: AsyncSession, pack: ExamTopicPack, course_id: int
) -> ExamTopicCourseShare | None:
    if not pack.is_published_to_courses:
        raise HTTPException(status_code=404, detail="Mövzu paketi hələ kurslara açılmayıb")
    share = await db.scalar(
        select(ExamTopicCourseShare).where(
            ExamTopicCourseShare.pack_id == pack.id,
            ExamTopicCourseShare.course_id == course_id,
        )
    )
    if pack.target_all_courses:
        if share is not None and not share.is_enabled_for_course:
            raise HTTPException(status_code=403, detail="Bu paket kursunuz üçün deaktivdir")
        return share
    if share is None or not share.is_enabled_for_course:
        raise HTTPException(status_code=403, detail="Bu mövzu paketi kursunuza təyin edilməyib")
    return share


def _clean_theme(theme: str | None, fallback: str = "emerald_gold") -> str:
    if theme and theme in POSTER_THEMES:
        return theme
    return fallback if fallback in POSTER_THEMES else "emerald_gold"


async def _admin_pack_out(db: AsyncSession, pack: ExamTopicPack) -> AdminPackOut:
    shares = list(
        (await db.scalars(select(ExamTopicCourseShare).where(ExamTopicCourseShare.pack_id == pack.id))).all()
    )
    course_ids = [int(s.course_id) for s in shares if s.is_enabled_for_course]
    opened = sum(1 for s in shares if s.is_enabled_for_course and s.is_open_to_students)
    norm = normalize_structured(pack.structured_json, pack.title, pack.grade_level)
    if not norm["sections"] and pack.raw_text.strip():
        norm = fallback_structure_topics(pack.raw_text, pack.title, pack.grade_level)
    return AdminPackOut(
        id=pack.id,
        title=pack.title,
        subtitle=pack.subtitle,
        session_id=pack.session_id,
        grade_level=pack.grade_level,
        exam_date_label=pack.exam_date_label,
        raw_text=pack.raw_text,
        structured_json=norm,
        default_theme=_clean_theme(pack.default_theme),
        target_all_courses=bool(pack.target_all_courses),
        course_ids=course_ids,
        is_published_to_courses=bool(pack.is_published_to_courses),
        opened_courses_count=opened,
        created_at=pack.created_at,
        updated_at=pack.updated_at,
    )


# ----- Meta -----


@router.get("/themes")
async def list_poster_themes():
    return [
        {"key": k, "label": v["label"], "accent": v["accent"], "bg": v["bg"]}
        for k, v in POSTER_THEMES.items()
    ]


# ----- Admin Endpoints -----


@router.post("/ai-structure", response_model=AiStructureOut)
async def ai_structure_topics(
    body: AiStructureIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Mətn formasındakı mövzunu AI (ChatGPT) ilə poster strukturuna çevirir."""
    _require_admin(user)
    structured, used_ai = await structure_topic_text_with_ai(
        db, body.raw_text, title=body.title, grade_level=body.grade_level
    )
    return AiStructureOut(structured=structured, used_ai=used_ai)


@router.get("/admin/packs", response_model=list[AdminPackOut])
async def admin_list_packs(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_admin(user)
    packs = list((await db.scalars(select(ExamTopicPack).order_by(ExamTopicPack.id.desc()))).all())
    return [await _admin_pack_out(db, p) for p in packs]


@router.post("/admin/packs", response_model=AdminPackOut)
async def admin_create_pack(
    body: AdminPackCreateIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_admin(user)
    structured = (
        normalize_structured(body.structured_json, body.title, body.grade_level)
        if body.structured_json
        else fallback_structure_topics(body.raw_text, body.title, body.grade_level)
    )
    pack = ExamTopicPack(
        title=body.title.strip(),
        subtitle=(body.subtitle or "").strip() or None,
        session_id=body.session_id,
        grade_level=body.grade_level,
        exam_date_label=(body.exam_date_label or "").strip() or None,
        raw_text=body.raw_text or "",
        structured_json=structured,
        default_theme=_clean_theme(body.default_theme),
        target_all_courses=bool(body.target_all_courses),
        is_published_to_courses=bool(body.is_published_to_courses),
        created_by_id=user.id,
    )
    db.add(pack)
    await db.flush()

    if not pack.target_all_courses and body.course_ids:
        valid_cids = list(
            (await db.scalars(select(Course.id).where(Course.id.in_(list(set(body.course_ids)))))).all()
        )
        for cid in valid_cids:
            db.add(
                ExamTopicCourseShare(
                    pack_id=pack.id,
                    course_id=int(cid),
                    is_enabled_for_course=True,
                    is_open_to_students=False,
                )
            )
    await db.commit()
    await db.refresh(pack)
    return await _admin_pack_out(db, pack)


@router.patch("/admin/packs/{pack_id}", response_model=AdminPackOut)
async def admin_update_pack(
    pack_id: int,
    body: AdminPackUpdateIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_admin(user)
    pack = await db.get(ExamTopicPack, pack_id)
    if pack is None:
        raise HTTPException(status_code=404, detail="Mövzu paketi tapılmadı")

    data = body.model_dump(exclude_unset=True)
    course_ids = data.pop("course_ids", None)

    if "title" in data and data["title"] is not None:
        pack.title = data["title"].strip()
    if "subtitle" in data:
        pack.subtitle = (data["subtitle"] or "").strip() or None
    if "session_id" in data:
        pack.session_id = data["session_id"]
    if "grade_level" in data:
        pack.grade_level = data["grade_level"]
    if "exam_date_label" in data:
        pack.exam_date_label = (data["exam_date_label"] or "").strip() or None
    if "raw_text" in data and data["raw_text"] is not None:
        pack.raw_text = data["raw_text"]
    if "structured_json" in data and data["structured_json"] is not None:
        pack.structured_json = normalize_structured(data["structured_json"], pack.title, pack.grade_level)
    if "default_theme" in data and data["default_theme"] is not None:
        pack.default_theme = _clean_theme(data["default_theme"])
    if "target_all_courses" in data and data["target_all_courses"] is not None:
        pack.target_all_courses = bool(data["target_all_courses"])
    if "is_published_to_courses" in data and data["is_published_to_courses"] is not None:
        pack.is_published_to_courses = bool(data["is_published_to_courses"])

    if course_ids is not None and not pack.target_all_courses:
        wanted = {int(c) for c in course_ids}
        existing = list(
            (await db.scalars(select(ExamTopicCourseShare).where(ExamTopicCourseShare.pack_id == pack.id))).all()
        )
        ex_by_cid = {int(s.course_id): s for s in existing}
        for cid, sh in ex_by_cid.items():
            sh.is_enabled_for_course = cid in wanted
        new_cids = wanted - set(ex_by_cid.keys())
        if new_cids:
            valid = list((await db.scalars(select(Course.id).where(Course.id.in_(list(new_cids))))).all())
            for cid in valid:
                db.add(
                    ExamTopicCourseShare(
                        pack_id=pack.id,
                        course_id=int(cid),
                        is_enabled_for_course=True,
                        is_open_to_students=False,
                    )
                )

    pack.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(pack)
    return await _admin_pack_out(db, pack)


@router.delete("/admin/packs/{pack_id}")
async def admin_delete_pack(
    pack_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_admin(user)
    pack = await db.get(ExamTopicPack, pack_id)
    if pack is None:
        raise HTTPException(status_code=404, detail="Mövzu paketi tapılmadı")
    await db.execute(delete(ExamTopicPack).where(ExamTopicPack.id == pack_id))
    await db.commit()
    return {"message": "Deleted"}


@router.get("/admin/packs/{pack_id}/poster.html", response_class=HTMLResponse)
async def admin_poster_html(
    pack_id: int,
    course_id: int | None = None,
    theme: str | None = None,
    aspect: str = Query("post", pattern="^(post|story)$"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_admin(user)
    pack = await db.get(ExamTopicPack, pack_id)
    if pack is None:
        raise HTTPException(status_code=404, detail="Mövzu paketi tapılmadı")
    course = await db.get(Course, course_id) if course_id else None
    share = (
        await db.scalar(
            select(ExamTopicCourseShare).where(
                ExamTopicCourseShare.pack_id == pack.id,
                ExamTopicCourseShare.course_id == course.id,
            )
        )
        if course
        else None
    )
    eff_theme = _clean_theme(theme or (share.poster_theme if share else None) or pack.default_theme)
    logo = load_course_logo_data_uri(course)
    html = build_poster_html(
        pack,
        course,
        theme_key=eff_theme,
        aspect=aspect,
        custom_note=share.custom_note if share else None,
        logo_data_uri=logo,
    )
    return HTMLResponse(content=html)


@router.get("/admin/packs/{pack_id}/poster.png")
async def admin_poster_png(
    pack_id: int,
    course_id: int | None = None,
    theme: str | None = None,
    aspect: str = Query("post", pattern="^(post|story)$"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_admin(user)
    pack = await db.get(ExamTopicPack, pack_id)
    if pack is None:
        raise HTTPException(status_code=404, detail="Mövzu paketi tapılmadı")
    course = await db.get(Course, course_id) if course_id else None
    share = (
        await db.scalar(
            select(ExamTopicCourseShare).where(
                ExamTopicCourseShare.pack_id == pack.id,
                ExamTopicCourseShare.course_id == course.id,
            )
        )
        if course
        else None
    )
    eff_theme = _clean_theme(theme or (share.poster_theme if share else None) or pack.default_theme)
    logo = load_course_logo_data_uri(course)
    html = build_poster_html(
        pack,
        course,
        theme_key=eff_theme,
        aspect=aspect,
        custom_note=share.custom_note if share else None,
        logo_data_uri=logo,
    )
    png = await render_poster_png(html, aspect=aspect)
    fname = f"movzular-{pack.id}-kurs-{course.id if course else 'platform'}-{aspect}.png"
    return Response(
        content=png,
        media_type="image/png",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ----- Manager / Operator (Course) Endpoints -----


@router.get("/course/packs", response_model=list[CoursePackOut])
async def manager_list_packs(
    course_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    course = await _resolve_staff_course(db, user, course_id)
    packs = list(
        (
            await db.scalars(
                select(ExamTopicPack)
                .where(ExamTopicPack.is_published_to_courses.is_(True))
                .order_by(ExamTopicPack.id.desc())
            )
        ).all()
    )
    shares = list(
        (
            await db.scalars(
                select(ExamTopicCourseShare).where(ExamTopicCourseShare.course_id == course.id)
            )
        ).all()
    )
    share_by_pack = {int(s.pack_id): s for s in shares}

    out: list[CoursePackOut] = []
    for p in packs:
        sh = share_by_pack.get(int(p.id))
        if p.target_all_courses:
            if sh is not None and not sh.is_enabled_for_course:
                continue
        else:
            if sh is None or not sh.is_enabled_for_course:
                continue
        norm = normalize_structured(p.structured_json, p.title, p.grade_level)
        if not norm["sections"] and p.raw_text.strip():
            norm = fallback_structure_topics(p.raw_text, p.title, p.grade_level)
        out.append(
            CoursePackOut(
                id=p.id,
                title=p.title,
                subtitle=p.subtitle,
                session_id=p.session_id,
                grade_level=p.grade_level,
                exam_date_label=p.exam_date_label,
                structured_json=norm,
                default_theme=_clean_theme(p.default_theme),
                poster_theme=_clean_theme(sh.poster_theme if sh else None, p.default_theme),
                custom_note=sh.custom_note if sh else None,
                is_open_to_students=bool(sh.is_open_to_students) if sh else False,
                opened_at=sh.opened_at if sh else None,
                course_id=course.id,
                course_name=course.name,
                course_address=course.address,
                course_phone=course.phone,
                course_has_logo=bool(course.logo_object_key),
                created_at=p.created_at,
            )
        )
    return out


@router.patch("/course/packs/{pack_id}", response_model=CoursePackOut)
async def manager_update_pack(
    pack_id: int,
    body: ManagerPackPatchIn,
    course_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    course = await _resolve_staff_course(db, user, course_id)
    pack = await db.get(ExamTopicPack, pack_id)
    if pack is None:
        raise HTTPException(status_code=404, detail="Mövzu paketi tapılmadı")
    share = await _ensure_course_has_pack_access(db, pack, int(course.id))
    now = datetime.utcnow()
    if share is None:
        share = ExamTopicCourseShare(
            pack_id=pack.id,
            course_id=course.id,
            is_enabled_for_course=True,
            is_open_to_students=False,
        )
        db.add(share)
        await db.flush()

    data = body.model_dump(exclude_unset=True)
    if "is_open_to_students" in data and data["is_open_to_students"] is not None:
        val = bool(data["is_open_to_students"])
        if val and not share.is_open_to_students:
            share.opened_at = now
        share.is_open_to_students = val
    if "poster_theme" in data:
        share.poster_theme = _clean_theme(data["poster_theme"], pack.default_theme) if data["poster_theme"] else None
    if "custom_note" in data:
        share.custom_note = (data["custom_note"] or "").strip() or None
    share.updated_at = now

    await db.commit()
    await db.refresh(share)
    norm = normalize_structured(pack.structured_json, pack.title, pack.grade_level)
    if not norm["sections"] and pack.raw_text.strip():
        norm = fallback_structure_topics(pack.raw_text, pack.title, pack.grade_level)
    return CoursePackOut(
        id=pack.id,
        title=pack.title,
        subtitle=pack.subtitle,
        session_id=pack.session_id,
        grade_level=pack.grade_level,
        exam_date_label=pack.exam_date_label,
        structured_json=norm,
        default_theme=_clean_theme(pack.default_theme),
        poster_theme=_clean_theme(share.poster_theme, pack.default_theme),
        custom_note=share.custom_note,
        is_open_to_students=bool(share.is_open_to_students),
        opened_at=share.opened_at,
        course_id=course.id,
        course_name=course.name,
        course_address=course.address,
        course_phone=course.phone,
        course_has_logo=bool(course.logo_object_key),
        created_at=pack.created_at,
    )


@router.get("/course/packs/{pack_id}/poster.html", response_class=HTMLResponse)
async def manager_poster_html(
    pack_id: int,
    course_id: int | None = None,
    theme: str | None = None,
    aspect: str = Query("post", pattern="^(post|story)$"),
    note: str | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    course = await _resolve_staff_course(db, user, course_id)
    pack = await db.get(ExamTopicPack, pack_id)
    if pack is None:
        raise HTTPException(status_code=404, detail="Mövzu paketi tapılmadı")
    share = await _ensure_course_has_pack_access(db, pack, int(course.id))
    eff_theme = _clean_theme(theme or (share.poster_theme if share else None) or pack.default_theme)
    eff_note = note if note is not None else (share.custom_note if share else None)
    logo = load_course_logo_data_uri(course)
    html = build_poster_html(
        pack,
        course,
        theme_key=eff_theme,
        aspect=aspect,
        custom_note=eff_note,
        logo_data_uri=logo,
    )
    return HTMLResponse(content=html)


@router.get("/course/packs/{pack_id}/poster.png")
async def manager_poster_png(
    pack_id: int,
    course_id: int | None = None,
    theme: str | None = None,
    aspect: str = Query("post", pattern="^(post|story)$"),
    note: str | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    course = await _resolve_staff_course(db, user, course_id)
    pack = await db.get(ExamTopicPack, pack_id)
    if pack is None:
        raise HTTPException(status_code=404, detail="Mövzu paketi tapılmadı")
    share = await _ensure_course_has_pack_access(db, pack, int(course.id))
    eff_theme = _clean_theme(theme or (share.poster_theme if share else None) or pack.default_theme)
    eff_note = note if note is not None else (share.custom_note if share else None)
    logo = load_course_logo_data_uri(course)
    html = build_poster_html(
        pack,
        course,
        theme_key=eff_theme,
        aspect=aspect,
        custom_note=eff_note,
        logo_data_uri=logo,
    )
    png = await render_poster_png(html, aspect=aspect)
    fname = f"movzular-{pack.id}-{aspect}.png"
    return Response(
        content=png,
        media_type="image/png",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ----- Student Endpoints -----


async def _require_student_with_course(db: AsyncSession, user: User) -> tuple[Student, Course | None]:
    if user.role != UserRole.STUDENT or user.linked_student_id is None:
        raise HTTPException(status_code=403, detail="Yalnız şagird kabineti üçündür")
    st = await db.get(Student, user.linked_student_id)
    if st is None:
        raise HTTPException(status_code=404, detail="Şagird profili tapılmadı")
    course = await db.get(Course, st.course_id) if st.course_id else None
    return st, course


@router.get("/student/packs", response_model=list[StudentPackOut])
async def student_list_packs(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    st, course = await _require_student_with_course(db, user)
    if course is None:
        return []

    rows = (
        await db.execute(
            select(ExamTopicPack, ExamTopicCourseShare)
            .join(ExamTopicCourseShare, ExamTopicCourseShare.pack_id == ExamTopicPack.id)
            .where(
                ExamTopicPack.is_published_to_courses.is_(True),
                ExamTopicCourseShare.course_id == course.id,
                ExamTopicCourseShare.is_enabled_for_course.is_(True),
                ExamTopicCourseShare.is_open_to_students.is_(True),
            )
            .order_by(ExamTopicCourseShare.opened_at.desc(), ExamTopicPack.id.desc())
        )
    ).all()

    prog_rows = list(
        (await db.scalars(select(StudentTopicProgress).where(StudentTopicProgress.student_id == st.id))).all()
    )
    prog_by_pack = {int(pr.pack_id): list(pr.checked_keys or []) for pr in prog_rows}

    out: list[StudentPackOut] = []
    for pack, share in rows:
        if st.grade_level is not None and pack.grade_level is not None and int(pack.grade_level) != int(st.grade_level):
            continue
        norm = normalize_structured(pack.structured_json, pack.title, pack.grade_level)
        if not norm["sections"] and pack.raw_text.strip():
            norm = fallback_structure_topics(pack.raw_text, pack.title, pack.grade_level)
        out.append(
            StudentPackOut(
                id=pack.id,
                title=pack.title,
                subtitle=pack.subtitle,
                grade_level=pack.grade_level,
                exam_date_label=pack.exam_date_label,
                structured_json=norm,
                poster_theme=_clean_theme(share.poster_theme, pack.default_theme),
                custom_note=share.custom_note,
                course_id=course.id,
                course_name=course.name,
                course_address=course.address,
                course_phone=course.phone,
                course_has_logo=bool(course.logo_object_key),
                checked_keys=prog_by_pack.get(int(pack.id), []),
                opened_at=share.opened_at,
            )
        )
    return out


@router.put("/student/packs/{pack_id}/progress")
async def student_save_progress(
    pack_id: int,
    body: StudentProgressIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    st, course = await _require_student_with_course(db, user)
    if course is None:
        raise HTTPException(status_code=403, detail="Kursunuz təyin edilməyib")
    share = await db.scalar(
        select(ExamTopicCourseShare).where(
            ExamTopicCourseShare.pack_id == pack_id,
            ExamTopicCourseShare.course_id == course.id,
            ExamTopicCourseShare.is_open_to_students.is_(True),
        )
    )
    if share is None:
        raise HTTPException(status_code=404, detail="Mövzu paketi açıq deyil")

    cleaned = sorted({str(k).strip()[:32] for k in body.checked_keys if str(k).strip()})
    prog = await db.scalar(
        select(StudentTopicProgress).where(
            StudentTopicProgress.student_id == st.id,
            StudentTopicProgress.pack_id == pack_id,
        )
    )
    now = datetime.utcnow()
    if prog is None:
        prog = StudentTopicProgress(student_id=st.id, pack_id=pack_id, checked_keys=cleaned, updated_at=now)
        db.add(prog)
    else:
        prog.checked_keys = cleaned
        prog.updated_at = now
    await db.commit()
    return {"checked_keys": cleaned}


@router.get("/student/packs/{pack_id}/poster.html", response_class=HTMLResponse)
async def student_poster_html(
    pack_id: int,
    aspect: str = Query("post", pattern="^(post|story)$"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    st, course = await _require_student_with_course(db, user)
    if course is None:
        raise HTTPException(status_code=404, detail="Kurs tapılmadı")
    pack = await db.get(ExamTopicPack, pack_id)
    share = await db.scalar(
        select(ExamTopicCourseShare).where(
            ExamTopicCourseShare.pack_id == pack_id,
            ExamTopicCourseShare.course_id == course.id,
            ExamTopicCourseShare.is_open_to_students.is_(True),
        )
    )
    if pack is None or not pack.is_published_to_courses or share is None:
        raise HTTPException(status_code=404, detail="Mövzu paketi tapılmadı")
    eff_theme = _clean_theme(share.poster_theme, pack.default_theme)
    logo = load_course_logo_data_uri(course)
    html = build_poster_html(
        pack,
        course,
        theme_key=eff_theme,
        aspect=aspect,
        custom_note=share.custom_note,
        logo_data_uri=logo,
    )
    return HTMLResponse(content=html)


@router.get("/student/packs/{pack_id}/poster.png")
async def student_poster_png(
    pack_id: int,
    aspect: str = Query("post", pattern="^(post|story)$"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    st, course = await _require_student_with_course(db, user)
    if course is None:
        raise HTTPException(status_code=404, detail="Kurs tapılmadı")
    pack = await db.get(ExamTopicPack, pack_id)
    share = await db.scalar(
        select(ExamTopicCourseShare).where(
            ExamTopicCourseShare.pack_id == pack_id,
            ExamTopicCourseShare.course_id == course.id,
            ExamTopicCourseShare.is_open_to_students.is_(True),
        )
    )
    if pack is None or not pack.is_published_to_courses or share is None:
        raise HTTPException(status_code=404, detail="Mövzu paketi tapılmadı")
    eff_theme = _clean_theme(share.poster_theme, pack.default_theme)
    logo = load_course_logo_data_uri(course)
    html = build_poster_html(
        pack,
        course,
        theme_key=eff_theme,
        aspect=aspect,
        custom_note=share.custom_note,
        logo_data_uri=logo,
    )
    png = await render_poster_png(html, aspect=aspect)
    fname = f"movzular-{pack.id}-{aspect}.png"
    return Response(
        content=png,
        media_type="image/png",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
