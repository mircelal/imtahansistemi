"""Kursun imtahanları: satış növünə görə cavab kartı, yoxlama və öz imtahanını yaratma."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import ensure_course_access, get_current_user
from app.models.entities import (
    AnswerKey,
    Course,
    CourseExamGrant,
    Exam,
    ExamSession,
    ExamTicket,
    TicketOrder,
    TicketOrderStatus,
    User,
    UserRole,
)
from app.services.course_menu import MENU_KEYS, normalize_menu_permissions, staff_menu_course
from app.services.course_sale_access import check_allowed, course_can_check, sale_access, sale_access_map, staff_menus

router = APIRouter(prefix="/api/course-exams", tags=["course-exams"])

_CARD_MENUS = ("scan", "exam_structure", "answer_sheet")
_FORMATS = ("buraxilis_9", "buraxilis_11_format", "blok", "monitorinq_iv", "monitorinq_vi", "serbest_1")


class CourseExamOut(BaseModel):
    exam_id: int
    course_id: int
    title: str
    session_id: int | None = None
    session_title: str | None = None
    question_count: int = 0
    sale_mode: str  # own | ticket | pdf_and_scan | scan_only
    can_check: bool = False
    can_card: bool = False
    can_pdf: bool = False
    can_edit_key: bool = False
    has_key: bool = False
    tickets: int = 0
    scan_price: float | None = None


class CourseExamsOut(BaseModel):
    course_id: int
    can_create: bool = False
    exams: list[CourseExamOut] = []


async def _menu(db, user: User, course: Course) -> set[str]:
    if user.role == UserRole.ADMIN:
        return set(MENU_KEYS) & set(normalize_menu_permissions(course.menu_permissions))
    return set((await staff_menus(db, user)).get(int(course.id), []))


async def _exams_for_course(db, user: User, course: Course) -> list[CourseExamOut]:
    from app.services.course_exam_listings import exam_offered_to_course
    from app.services.course_wallet import resolve_scan_price_for_billing

    cid = int(course.id)
    menu = await _menu(db, user, course)
    grants = {
        int(g.exam_id): g
        for g in (await db.scalars(select(CourseExamGrant).where(CourseExamGrant.course_id == cid))).all()
    }
    exams = list(
        (
            await db.scalars(
                select(Exam)
                .where(
                    Exam.is_active.is_(True),
                    or_(
                        Exam.course_id == cid,
                        Exam.course_id.is_(None) & or_(Exam.session_id.is_not(None), Exam.id.in_(list(grants) or [-1])),
                    ),
                )
                .order_by(Exam.id.desc())
            )
        ).all()
    )
    exams = [e for e in exams if (e.delivery_mode or "in_person").lower() != "online"]
    access = await sale_access_map(db, exams, cid)
    exams = [
        e for e in exams
        if e.course_id is not None or e.id in access or (e.id in grants and grants[e.id].can_check)
    ]
    if not exams:
        return []
    ids = [e.id for e in exams]
    sids = {e.session_id for e in exams if e.session_id}
    titles = dict((await db.execute(select(ExamSession.id, ExamSession.title).where(ExamSession.id.in_(sids or {-1})))).all())
    keyed = set((await db.scalars(select(AnswerKey.exam_id).where(AnswerKey.exam_id.in_(ids)).distinct())).all())
    tickets = dict(
        (
            await db.execute(
                select(ExamTicket.exam_id, func.count(TicketOrder.id))
                .join(TicketOrder, TicketOrder.ticket_id == ExamTicket.id)
                .where(ExamTicket.course_id == cid, ExamTicket.exam_id.in_(ids), TicketOrder.status == TicketOrderStatus.CONFIRMED)
                .group_by(ExamTicket.exam_id)
            )
        ).all()
    )
    own_price = None
    out: list[CourseExamOut] = []
    for e in exams:
        acc = access.get(e.id)
        g = grants.get(e.id)
        own = e.course_id is not None
        allowed = own or check_allowed(e, acc, g)
        mode = "own" if own else (acc.mode if acc else "scan_only")
        price = None
        if g is not None and g.scan_price_cents is not None and not own:
            price = g.scan_price_cents
        elif acc is not None:
            price = acc.scan_cents
        else:
            if own_price is None:
                own_price, _ = await resolve_scan_price_for_billing(db, billing_course_id=cid, exam_id=None)
            price = own_price
        pdf = False
        if acc is not None and acc.pdf_allowed and "question_booklets" in menu and (e.external_booklet_object_key or "").strip():
            pdf = await exam_offered_to_course(db, e, cid)
        out.append(
            CourseExamOut(
                exam_id=e.id,
                course_id=cid,
                title=e.title,
                session_id=e.session_id,
                session_title=titles.get(e.session_id),
                question_count=int(e.question_count or 0),
                sale_mode=mode,
                can_check=allowed and "scan" in menu,
                can_card=allowed and any(k in menu for k in _CARD_MENUS),
                can_pdf=pdf,
                can_edit_key=own and "answers" in menu and user.role != UserRole.OPERATOR,
                has_key=e.id in keyed,
                tickets=int(tickets.get(e.id, 0)),
                scan_price=round(price / 100, 2),
            )
        )
    return out


@router.get("", response_model=CourseExamsOut)
async def list_course_exams(
    course_id: int = Query(...), db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    course = await ensure_course_access(course_id, user, db)
    menu = await _menu(db, user, course)
    return CourseExamsOut(
        course_id=course.id,
        can_create="answers" in menu and user.role != UserRole.OPERATOR,
        exams=await _exams_for_course(db, user, course),
    )


@router.get("/checkable", response_model=list[CourseExamOut])
async def list_checkable(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Skan siyahısı üçün: işçinin yoxlaya bildiyi imtahanlar."""
    seen: dict[int, CourseExamOut] = {}
    for cid, menu in (await staff_menus(db, user)).items():
        if "scan" not in menu:
            continue
        course = await db.get(Course, cid)
        for row in await _exams_for_course(db, user, course):
            if row.can_check:
                seen.setdefault(row.exam_id, row)
    return list(seen.values())


@router.get("/{exam_id}/card.pdf")
async def course_exam_card(
    exam_id: int,
    course_id: int = Query(...),
    title: str = Query("", max_length=72),
    subtitle: str = Query("", max_length=120),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    from app.services.card_registry import exam_card

    await ensure_course_access(course_id, user, db)
    await staff_menu_course(db, user, _CARD_MENUS, course_id)
    exam = await db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")
    if exam.course_id is not None:
        if int(exam.course_id) != int(course_id):
            raise HTTPException(status_code=403, detail="Bu imtahan başqa kursa aiddir")
    else:
        if not await course_can_check(db, exam, course_id):
            raise HTTPException(status_code=403, detail="Bu imtahan kursa açılmayıb")
        acc = await sale_access(db, exam, course_id)
        if acc is not None and acc.ticket_required:
            raise HTTPException(status_code=400, detail="Biletə görə satışda şagirdlərin adına kartlar istifadə olunur")
    pdf = await exam_card(db, exam, title=title, subtitle=subtitle)
    return Response(content=pdf, media_type="application/pdf")


class SubjectIn(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    count: int = Field(ge=1, le=100)


class NewExamIn(BaseModel):
    course_id: int
    title: str = Field(min_length=2, max_length=200)
    format: str
    subjects: list[SubjectIn] = Field(default_factory=list, max_length=12)


@router.get("/formats")
async def list_formats(user: User = Depends(get_current_user)):
    from app.services.exam_score_rules import get_rule

    names = {"buraxilis_11_format": "Buraxılış imtahanı (10–11-ci sinif)", "serbest_1": "Sərbəst"}
    return [
        {"slug": s, "name": names.get(s, get_rule(s).name), "question_count": get_rule(s).question_count}
        for s in _FORMATS
    ]


@router.post("")
async def create_course_exam(
    body: NewExamIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    from app.routers.exams import create_exam
    from app.schemas.exams import ExamCreate
    from app.services.exam_score_rules import get_rule

    if user.role == UserRole.OPERATOR:
        raise HTTPException(status_code=403, detail="İmtahanı kurs meneceri yaradır")
    await ensure_course_access(body.course_id, user, db)
    await staff_menu_course(db, user, "answers", body.course_id)
    if body.format not in _FORMATS:
        raise HTTPException(status_code=400, detail="Format seçin")
    rule = get_rule(body.format)
    subjects = runs = None
    if body.format == "serbest_1" and body.subjects:
        total = sum(s.count for s in body.subjects)
        if total > 100:
            raise HTTPException(status_code=400, detail="Sərbəst kartda ən çox 100 sual olur")
        subjects, start = [], 1
        for i, s in enumerate(body.subjects, 1):
            subjects.append({"code": f"fenn_{i}", "title": s.title.strip(), "from_q": start, "to_q": start + s.count - 1})
            start += s.count
        runs = [{"from_q": 1, "to_q": total, "qtype": "mcq"}]
    grades = list(rule.grades)
    out = await create_exam(
        ExamCreate(
            course_id=body.course_id,
            title=body.title.strip(),
            question_count=rule.question_count,
            options_per_question=5,
            columns_count=4,
            resale_enabled=False,
            content_mode="answer_key_only",
            score_rule_slug=rule.slug,
            grade_level=grades[-1] if grades and body.format != "serbest_1" else None,
            subjects=subjects,
            kind_runs=runs,
        ),
        db=db,
        user=user,
    )
    if subjects:
        exam = await db.get(Exam, out.id)
        from app.services.exam_scoring_profiles import exam_updates_from_rule

        base = exam_updates_from_rule(rule)["grading_config"]["subjects"][0]
        gc = dict(exam.grading_config)
        gc["subjects"] = [{**base, **{k: s[k] for k in ("code", "title", "from_q", "to_q", "priority")}} for s in gc["subjects"]]
        exam.grading_config = gc
        await db.commit()
    return {"exam_id": out.id}
