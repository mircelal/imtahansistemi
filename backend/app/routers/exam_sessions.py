"""İmtahan sessiyası — Payız kimi ana konteyner + sinif/bölmə uşaq-imtahanları."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import ensure_course_access, ensure_course_write, get_current_user
from app.models.entities import (
    AnswerKey,
    AnswerSheetTemplate,
    BookletCatalogItem,
    BookletCourseEntitlement,
    BookletCourseOffer,
    BookletOrder,
    BookletOrderStatus,
    Course,
    CourseExamGrant,
    CourseOperator,
    Exam,
    ExamAttempt,
    ExamB2cSaleCourse,
    ExamSession,
    ExamSessionCourse,
    ExamTicket,
    Question,
    ScanResult,
    ScanSession,
    TicketOrder,
    TicketOrderStatus,
    User,
    UserRole,
    WalletTransaction,
    WalletTransactionType,
)
from app.schemas.exam_sessions import (
    ExamSessionChildrenAdd,
    ExamSessionCreate,
    ExamSessionCreateOut,
    ExamSessionDetailOut,
    ExamSessionOut,
    ExamSessionUpdate,
    SessionGradeSpec,
)
from app.routers.exams import _validate_exam_window
from app.schemas.exams import ExamListRowOut, ExamOut
from app.services.answer_key_excel import (
    apply_rows_to_exam,
    build_bulk_template,
    parse_bulk_workbook,
)
from app.services.answer_sheet_preset_merge import validate_exam_preset_assignment
from app.services.datetime_utils import as_utc_naive
from app.services.dim_exam_preset import apply_dim_exam_fields
from app.services.exam_score_rules import (
    SESSION_SCORING_MODES,
    get_rule,
    manual_grading_policy,
    resolve_score_rule,
)
from app.services.exam_scoring_profiles import exam_updates_from_rule, scoring_profile_id_by_slug
from app.services.exam_delete import delete_block_reason, purge_exams
from app.services.exam_lifecycle import lifecycle_payload
from app.services.exam_readiness import compute_exam_readiness
from app.services.exam_types import normalize_exam_category
from app.services.grading_config import validate_grading_config
from app.services.course_sale_access import (
    CHECK_BLOCKED_KEY,
    blocked_course_ids,
    infer_course_mode,
    write_blocked_course_ids,
)
from app.services.session_courses import session_course_rows

router = APIRouter(prefix="/api/exam-sessions", tags=["exam-sessions"])


def _lang_label(section: str) -> str:
    return "Azərbaycan" if section == "az" else "Rus"


def _child_title(session_title: str, grade: int, section: str, label: str | None = None) -> str:
    prefix = f"{label.strip()} · " if label and label.strip() else ""
    return f"{session_title} — {prefix}{grade}-ci sinif ({_lang_label(section)})"


def _session_out(row: ExamSession, *, children_count: int = 0, children_ready: int = 0) -> ExamSessionOut:
    return ExamSessionOut(
        id=row.id,
        title=row.title,
        description=row.description,
        course_id=row.course_id,
        scheduled_at=row.scheduled_at,
        ends_at=row.ends_at,
        venue=row.venue,
        city=row.city,
        region_id=row.region_id,
        area_id=row.area_id,
        venue_id=row.venue_id,
        exam_category=row.exam_category,
        delivery_mode=row.delivery_mode,
        list_price_amount=float(row.list_price_amount or 0),
        list_price_currency=row.list_price_currency or "AZN",
        resale_enabled=bool(row.resale_enabled),
        capacity_matrix=dict(row.capacity_matrix or {}),
        created_by_id=row.created_by_id,
        is_active=bool(row.is_active),
        created_at=row.created_at,
        children_count=children_count,
        children_ready=children_ready,
    )


def _exam_out(row: Exam) -> ExamOut:
    base = ExamOut.model_validate(row)
    return base.model_copy(update=lifecycle_payload(row))


async def _exam_list_rows(db: AsyncSession, rows: list[Exam]) -> list[ExamListRowOut]:
    if not rows:
        return []
    ids = [r.id for r in rows]
    q_rows = (
        await db.execute(
            select(Question.exam_id, func.count(Question.id))
            .where(Question.exam_id.in_(ids))
            .group_by(Question.exam_id)
        )
    ).all()
    qmap = {int(a): int(b) for a, b in q_rows}
    ak_rows = (
        await db.execute(
            select(AnswerKey.exam_id, func.count(AnswerKey.id))
            .where(AnswerKey.exam_id.in_(ids))
            .group_by(AnswerKey.exam_id)
        )
    ).all()
    akmap = {int(a): int(b) for a, b in ak_rows}
    tpl_rows = (
        await db.execute(
            select(AnswerSheetTemplate.exam_id, func.count(AnswerSheetTemplate.id))
            .where(
                AnswerSheetTemplate.exam_id.in_(ids),
                AnswerSheetTemplate.is_draft.is_(False),
                AnswerSheetTemplate.pdf_path.is_not(None),
            )
            .group_by(AnswerSheetTemplate.exam_id)
        )
    ).all()
    tplmap = {int(a): int(b) for a, b in tpl_rows}
    out: list[ExamListRowOut] = []
    for row in rows:
        eid = row.id
        base = _exam_out(row)
        out.append(
            ExamListRowOut(
                **base.model_dump(),
                questions_registered=qmap.get(eid, 0),
                answer_key_rows=akmap.get(eid, 0),
                confirmed_sheet_templates=tplmap.get(eid, 0),
            )
        )
    return out


async def _ensure_session_access(session: ExamSession, user: User, db: AsyncSession) -> None:
    if user.role == UserRole.ADMIN:
        return
    if session.course_id is not None:
        await ensure_course_access(session.course_id, user, db)
        return
    if user.role == UserRole.MANAGER and session.created_by_id == user.id:
        return
    if user.role == UserRole.MANAGER:
        return
    raise HTTPException(status_code=403, detail="Forbidden")


async def _ensure_session_write(session: ExamSession, user: User, db: AsyncSession) -> None:
    if session.course_id is None:
        if user.role != UserRole.ADMIN:
            raise HTTPException(
                status_code=403,
                detail="Platform sessiyasını yalnız administrator redaktə edə bilər",
            )
        return
    if user.role == UserRole.ADMIN:
        return
    await ensure_course_write(session.course_id, user, db)


def _session_scope_query(user: User):
    query = select(ExamSession)
    if user.role == UserRole.MANAGER:
        managed = select(Course.id).where(Course.manager_id == user.id)
        query = query.where(
            or_(
                ExamSession.course_id.in_(managed),
                (ExamSession.course_id.is_(None)) & (ExamSession.created_by_id == user.id),
            )
        )
    elif user.role == UserRole.OPERATOR:
        assigned = select(CourseOperator.course_id).where(CourseOperator.operator_user_id == user.id)
        query = query.where(ExamSession.course_id.in_(assigned))
    elif user.role == UserRole.STUDENT:
        return None
    return query


def _inherited_scoring_mode(first: Exam | None, explicit: str | None) -> str:
    raw = str(explicit or "").strip().lower()
    if raw:
        return raw
    if first is not None and isinstance(first.grading_policy, dict):
        inherited = str(first.grading_policy.get("session_scoring_mode") or "").strip().lower()
        if inherited:
            return inherited
    return "manual"


async def _build_child_exam(
    *,
    db: AsyncSession,
    session: ExamSession,
    grade: SessionGradeSpec,
    user: User,
    question_count: int,
    options_per_question: int,
    columns_count: int,
    content_mode: str,
    use_dim_preset: bool,
    answer_sheet_preset_id: int | None,
    exam_category: str,
    scoring_mode: str = "manual",
    duration_minutes: int | None = None,
) -> Exam:
    mode = (session.delivery_mode or "in_person").strip().lower()
    preset_id = None if mode == "online" else answer_sheet_preset_id
    await validate_exam_preset_assignment(db, course_id=session.course_id, preset_id=preset_id)
    validate_grading_config({}, question_count)

    grading_policy: dict = {}
    grading_config: dict = {}
    opts = int(grade.options_per_question) if grade.options_per_question is not None else options_per_question
    neg = False
    neg_r = 0.0
    qc = question_count
    effective_category = (grade.exam_category or exam_category or "sinif").strip().lower()
    mode_key = str(grade.scoring_mode or scoring_mode or "manual").strip().lower()
    effective_dim = grade.use_dim_preset if grade.use_dim_preset is not None else use_dim_preset
    if mode_key not in SESSION_SCORING_MODES:
        raise HTTPException(
            status_code=400,
            detail="scoring_mode: manual | buraxilis | monitorinq_iv | monitorinq_vi | monitorinq_4 | monitorinq_6",
        )
    rule = resolve_score_rule(
        score_rule_slug=grade.score_rule_slug,
        exam_category=effective_category,
        grade_level=grade.grade_level,
        scoring_mode=mode_key,
    )
    profile_id = None
    child_category = effective_category
    if rule is not None:
        updates = exam_updates_from_rule(rule, grading_policy={}, grading_config={})
        qc = int(updates.get("question_count") or qc)
        opts = int(updates.get("options_per_question") or opts)
        neg = bool(updates.get("negative_marking", False))
        neg_r = float(updates.get("negative_ratio") or 0)
        grading_config = dict(updates.get("grading_config") or {})
        grading_policy = dict(updates.get("grading_policy") or {})
        grading_policy["session_scoring_mode"] = mode_key
        child_category = str(updates.get("exam_category") or effective_category)
        profile_id = await scoring_profile_id_by_slug(db, rule.slug)
        validate_grading_config(grading_config, qc)
    elif effective_dim and mode_key == "manual":
        dim = apply_dim_exam_fields(
            grading_policy=grading_policy,
            question_count=qc,
            force_question_count=False,
        )
        opts = int(dim["options_per_question"])
        neg = bool(dim["negative_marking"])
        neg_r = float(dim["negative_ratio"])
        grading_policy = dict(dim["grading_policy"])
        grading_policy["session_scoring_mode"] = mode_key
        grading_policy["scoring_locked"] = False
    else:
        grading_policy = manual_grading_policy({}, session_scoring_mode=mode_key)

    cm = (content_mode or "questions").strip().lower()
    if cm not in ("questions", "answer_key_only"):
        cm = "questions"
    if cm == "answer_key_only" and mode in ("online", "hybrid"):
        cm = "questions"

    cat = await normalize_exam_category(db, child_category)
    child_title = _child_title(session.title, grade.grade_level, grade.language_section, grade.label)
    dup_q = select(Exam.id).where(Exam.session_id == session.id)
    if grade.label and grade.label.strip():
        dup_q = dup_q.where(Exam.title == child_title)
    else:
        dup_q = dup_q.where(
            Exam.grade_level == grade.grade_level,
            Exam.language_section == grade.language_section,
            Exam.exam_category == cat,
        )
    exists = await db.scalar(dup_q)
    if exists is not None:
        raise HTTPException(
            status_code=400,
            detail=f"{child_title} artıq var",
        )

    child = Exam(
        course_id=session.course_id,
        session_id=session.id,
        grade_level=grade.grade_level,
        language_section=grade.language_section,
        title=child_title,
        description=session.description,
        question_count=qc,
        options_per_question=opts,
        columns_count=columns_count,
        negative_marking=neg,
        negative_ratio=neg_r,
        grading_config=grading_config,
        grading_policy=grading_policy,
        exam_category=cat,
        scoring_profile_id=profile_id,
        scheduled_at=session.scheduled_at,
        ends_at=session.ends_at,
        resale_enabled=bool(session.resale_enabled) if session.course_id is None else False,
        delivery_mode=mode,
        venue=session.venue,
        city=session.city,
        region_id=session.region_id,
        area_id=session.area_id,
        venue_id=session.venue_id,
        list_price_amount=float(session.list_price_amount or 0),
        list_price_currency=session.list_price_currency or "AZN",
        content_mode=cm,
        duration_minutes=duration_minutes if mode in ("online", "hybrid") else None,
        capacity_matrix={},
        answer_sheet_preset_id=preset_id,
        created_by_id=user.id,
        is_active=True,
    )
    db.add(child)
    return child


@router.get("/", response_model=list[ExamSessionOut])
async def list_sessions(
    course_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = _session_scope_query(user)
    if query is None:
        return []
    if course_id is not None:
        await ensure_course_access(course_id, user, db)
        query = query.where(ExamSession.course_id == course_id)
    rows = (await db.scalars(query.order_by(ExamSession.id.desc()))).all()
    if not rows:
        return []

    sids = [r.id for r in rows]
    counts = (
        await db.execute(
            select(Exam.session_id, func.count(Exam.id))
            .where(Exam.session_id.in_(sids))
            .group_by(Exam.session_id)
        )
    ).all()
    cmap = {int(a): int(b) for a, b in counts if a is not None}

    out: list[ExamSessionOut] = []
    for row in rows:
        children = (
            await db.scalars(select(Exam).where(Exam.session_id == row.id).order_by(Exam.grade_level, Exam.language_section))
        ).all()
        ready = 0
        for ch in children:
            rd = await compute_exam_readiness(db, ch)
            if rd.get("ready_for_scan") or rd.get("ready_for_online"):
                ready += 1
        out.append(
            _session_out(
                row,
                children_count=cmap.get(row.id, len(children)),
                children_ready=ready,
            )
        )
    return out


@router.post("/", response_model=ExamSessionCreateOut)
async def create_session(
    payload: ExamSessionCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if payload.course_id is None:
        if user.role != UserRole.ADMIN:
            raise HTTPException(
                status_code=403,
                detail="Platform sessiyasını yalnız administrator yaradır. Kurs öz imtahanını yaradır və ya bilet satır.",
            )
    else:
        course = await ensure_course_write(payload.course_id, user, db)
        if user.role != UserRole.ADMIN and not bool(getattr(course, "can_create_own_exams", True)):
            raise HTTPException(
                status_code=403,
                detail="Bu kursun öz imtahan yaratmaq icazəsi yoxdur",
            )

    # Deduplicate grades (sinif + bölmə + növ/qayda + label — Sərbəst-1..4 ayrı qalır)
    seen: set[tuple[int, str, str, str, str]] = set()
    grades: list[SessionGradeSpec] = []
    for g in payload.grades:
        key = (
            g.grade_level,
            g.language_section,
            (g.exam_category or "").strip().lower(),
            (g.score_rule_slug or "").strip().lower(),
            (g.label or "").strip().lower(),
        )
        if key in seen:
            continue
        seen.add(key)
        grades.append(g)
    if not grades and not (payload.course_id is None and user.role == UserRole.ADMIN):
        raise HTTPException(status_code=400, detail="Ən azı bir sinif/bölmə seçin")

    delivery_mode = (payload.delivery_mode or "in_person").strip().lower()
    scheduled_at = as_utc_naive(payload.scheduled_at)
    ends_at = as_utc_naive(payload.ends_at)
    if delivery_mode in ("online", "hybrid"):
        _validate_exam_window(scheduled_at, ends_at, delivery_mode=delivery_mode)
        if payload.duration_minutes is None:
            raise HTTPException(status_code=400, detail="Onlayn imtahan üçün müddət (dəqiqə) mütləqdir")

    cat = await normalize_exam_category(db, payload.exam_category)
    session = ExamSession(
        title=payload.title.strip(),
        description=payload.description,
        course_id=payload.course_id,
        scheduled_at=scheduled_at,
        ends_at=ends_at,
        venue=payload.venue,
        city=payload.city,
        region_id=payload.region_id,
        area_id=payload.area_id,
        venue_id=payload.venue_id,
        exam_category=cat,
        delivery_mode=delivery_mode,
        list_price_amount=float(payload.list_price_amount or 0),
        list_price_currency=payload.list_price_currency or "AZN",
        resale_enabled=bool(payload.resale_enabled) if payload.course_id is None else False,
        capacity_matrix=dict(payload.capacity_matrix or {}),
        created_by_id=user.id,
        is_active=True,
    )
    db.add(session)
    await db.flush()

    children: list[Exam] = []
    for g in grades:
        child_qc = int(g.question_count) if g.question_count is not None else int(payload.question_count)
        child = await _build_child_exam(
            db=db,
            session=session,
            grade=g,
            user=user,
            question_count=child_qc,
            options_per_question=payload.options_per_question,
            columns_count=payload.columns_count,
            content_mode=payload.content_mode,
            use_dim_preset=payload.use_dim_preset,
            answer_sheet_preset_id=payload.answer_sheet_preset_id,
            exam_category=cat,
            scoring_mode=payload.scoring_mode,
            duration_minutes=payload.duration_minutes,
        )
        children.append(child)

    if session.course_id is None and (
        bool(session.resale_enabled) or float(session.list_price_amount or 0) > 0
    ):
        await db.flush()
        await _sync_session_sale_publishing(db, session)

    await db.commit()
    await db.refresh(session)
    for ch in children:
        await db.refresh(ch)

    return ExamSessionCreateOut(
        session=_session_out(session, children_count=len(children), children_ready=0),
        children=[_exam_out(c) for c in children],
    )


class CoursePricingRowOut(BaseModel):
    key: str
    course_id: int | None = None
    course_name: str
    scope_type: str  # session | pdf_offer | scan_grant
    session_id: int | None = None
    exam_id: int | None = None
    title: str
    sale_type: str  # ticket | pdf_and_scan | scan_only
    ticket_price: float | None = None
    pdf_price: float | None = None
    scan_price: float | None = None
    currency: str = "AZN"
    is_custom_price: bool = False
    updated_at: datetime | None = None


_VALID_COURSE_SALE_MODES = ("ticket", "pdf_and_scan", "scan_only")


def _read_course_sale_modes(session: ExamSession | None) -> dict[int, str]:
    cm = session.capacity_matrix if (session is not None and isinstance(session.capacity_matrix, dict)) else {}
    raw = cm.get("_course_sale_modes")
    if not isinstance(raw, dict):
        return {}
    out: dict[int, str] = {}
    for k, v in raw.items():
        if v in _VALID_COURSE_SALE_MODES:
            try:
                out[int(k)] = str(v)
            except (TypeError, ValueError):
                continue
    return out


def _write_course_sale_modes(session: ExamSession, modes: dict[int, str]) -> None:
    cm = dict(session.capacity_matrix) if isinstance(session.capacity_matrix, dict) else {}
    cleaned = {str(int(k)): str(v) for k, v in modes.items() if v in _VALID_COURSE_SALE_MODES}
    if cleaned:
        cm["_course_sale_modes"] = cleaned
    else:
        cm.pop("_course_sale_modes", None)
    session.capacity_matrix = cm


def _session_plan_values(session: ExamSession) -> tuple[str, float, float, bool]:
    cm = session.capacity_matrix if isinstance(session.capacity_matrix, dict) else {}
    plan = cm.get("_sales_fee_plan") if isinstance(cm.get("_sales_fee_plan"), dict) else None
    if plan:
        mode = str(plan.get("mode") or "ticket")
        if mode not in _VALID_COURSE_SALE_MODES:
            mode = "ticket"
        pt = max(0.0, float(plan.get("per_ticket_amount") or 0.0))
        ps = max(0.0, float(plan.get("per_scan_amount") or 0.0))
        if mode == "pdf_and_scan" and ps <= 0 and pt > 0:
            ps = pt
        return mode, pt, ps, True
    lp = max(0.0, float(session.list_price_amount or 0.0))
    return "ticket", lp, 0.0, lp > 0


async def _sync_session_sale_publishing(db: AsyncSession, session: ExamSession) -> None:
    """Tarif və ya kurs siyahısı saxlananda kassa (resale) və B2C yayımlamanı avtomatik sinxronlaşdırır."""
    if session.course_id is not None:
        return
    sc_rows = list(
        (await db.scalars(select(ExamSessionCourse).where(ExamSessionCourse.session_id == session.id))).all()
    )
    _mode, plan_ticket, plan_scan, _has_plan = _session_plan_values(session)
    has_course_pricing = any(
        (r.per_ticket_amount is not None and float(r.per_ticket_amount) > 0)
        or (r.per_scan_amount is not None and float(r.per_scan_amount) > 0)
        for r in sc_rows
    )
    has_session_pricing = (
        float(session.list_price_amount or 0) > 0 or plan_ticket > 0 or plan_scan > 0
    )
    if has_course_pricing and not session.resale_enabled:
        session.resale_enabled = True

    children = list(
        (
            await db.scalars(
                select(Exam).where(Exam.session_id == session.id, Exam.course_id.is_(None))
            )
        ).all()
    )
    for ch in children:
        ch.list_price_amount = float(session.list_price_amount or 0)
        ch.list_price_currency = session.list_price_currency or "AZN"
        ch.resale_enabled = bool(session.resale_enabled)

    if bool(session.resale_enabled) or has_course_pricing or has_session_pricing:
        selected_cids = sorted({int(r.course_id) for r in sc_rows})
        for ch in children:
            if not ch.is_active or ch.grade_level is None:
                continue
            ch.b2c_sale_published = True
            ch.b2c_sale_all_courses = len(selected_cids) == 0
            await db.execute(delete(ExamB2cSaleCourse).where(ExamB2cSaleCourse.exam_id == ch.id))
            for cid in selected_cids:
                db.add(ExamB2cSaleCourse(exam_id=int(ch.id), course_id=cid))


@router.get("/course-pricing-summary", response_model=list[CoursePricingRowOut])
async def get_course_pricing_summary(
    course_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Admin üçün: hansı kursa hansı sessiya/imtahanın hansı növlə və neçə AZN-ə verildiyi."""
    if user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Yalnız administrator")

    courses_by_id = {
        int(c.id): c.name
        for c in (await db.scalars(select(Course))).all()
    }
    out: list[CoursePricingRowOut] = []

    # 1) Platform sessiyaları və ExamSessionCourse fərdi tarifləri
    sessions = list(
        (
            await db.scalars(
                select(ExamSession)
                .where(ExamSession.course_id.is_(None))
                .order_by(ExamSession.id.desc())
            )
        ).all()
    )
    sc_all = list((await db.scalars(select(ExamSessionCourse))).all())
    sc_by_session: dict[int, list[ExamSessionCourse]] = {}
    for row in sc_all:
        sc_by_session.setdefault(int(row.session_id), []).append(row)

    for s in sessions:
        s_mode, s_ticket, s_scan, has_plan = _session_plan_values(s)
        stored_modes = _read_course_sale_modes(s)
        cur = s.list_price_currency or "AZN"
        assigned = sc_by_session.get(int(s.id), [])
        if assigned:
            for sc in assigned:
                cid = int(sc.course_id)
                if course_id is not None and cid != course_id:
                    continue
                explicit_mode = stored_modes.get(cid)
                is_custom = (
                    sc.per_ticket_amount is not None
                    or sc.per_scan_amount is not None
                    or explicit_mode is not None
                )
                if is_custom:
                    eff_mode = explicit_mode or _infer_course_mode(sc.per_ticket_amount, sc.per_scan_amount)
                    if eff_mode == "session_default":
                        eff_mode = s_mode
                    if eff_mode == "ticket":
                        t_val = float(sc.per_ticket_amount) if sc.per_ticket_amount is not None else s_ticket
                        s_val = 0.0
                    else:
                        if sc.per_scan_amount is not None:
                            s_val = float(sc.per_scan_amount)
                        elif sc.per_ticket_amount is not None and float(sc.per_ticket_amount) > 0:
                            s_val = float(sc.per_ticket_amount)
                        else:
                            s_val = s_scan
                        t_val = 0.0
                else:
                    eff_mode = s_mode
                    t_val = s_ticket if eff_mode == "ticket" else 0.0
                    s_val = s_scan if eff_mode != "ticket" else 0.0

                out.append(
                    CoursePricingRowOut(
                        key=f"session:{s.id}:course:{cid}",
                        course_id=cid,
                        course_name=courses_by_id.get(cid, f"Kurs #{cid}"),
                        scope_type="session",
                        session_id=s.id,
                        title=s.title,
                        sale_type=eff_mode,
                        ticket_price=round(t_val, 2) if eff_mode == "ticket" else None,
                        pdf_price=None,
                        scan_price=round(s_val, 2) if eff_mode in ("scan_only", "pdf_and_scan") else None,
                        currency=cur,
                        is_custom_price=is_custom,
                        updated_at=sc.updated_at or s.created_at,
                    )
                )
        elif has_plan and course_id is None:
            out.append(
                CoursePricingRowOut(
                    key=f"session:{s.id}:all",
                    course_id=None,
                    course_name="Bütün kurslar",
                    scope_type="session",
                    session_id=s.id,
                    title=s.title,
                    sale_type=s_mode,
                    ticket_price=round(s_ticket, 2) if s_mode == "ticket" else None,
                    pdf_price=None,
                    scan_price=round(s_scan, 2) if s_mode in ("scan_only", "pdf_and_scan") else None,
                    currency=cur,
                    is_custom_price=False,
                    updated_at=s.created_at,
                )
            )

    # 2) PDF kitabça kurs təklifləri (BookletCourseOffer)
    offer_q = (
        select(BookletCourseOffer, BookletCatalogItem)
        .join(BookletCatalogItem, BookletCatalogItem.id == BookletCourseOffer.catalog_item_id)
        .where(BookletCourseOffer.is_active.is_(True))
        .order_by(BookletCourseOffer.updated_at.desc())
    )
    if course_id is not None:
        offer_q = offer_q.where(BookletCourseOffer.course_id == course_id)
    for offer, cat in (await db.execute(offer_q)).all():
        cid = int(offer.course_id)
        out.append(
            CoursePricingRowOut(
                key=f"pdf_offer:{offer.id}",
                course_id=cid,
                course_name=courses_by_id.get(cid, f"Kurs #{cid}"),
                scope_type="pdf_offer",
                session_id=cat.session_id,
                exam_id=cat.exam_id,
                title=cat.title,
                sale_type="pdf_and_scan",
                ticket_price=None,
                pdf_price=round(float(offer.price_amount or 0.0), 2),
                scan_price=None,
                currency=offer.currency or "AZN",
                is_custom_price=True,
                updated_at=offer.updated_at or offer.created_at,
            )
        )

    # 3) İmtahan üzrə fərdi skan icazələri (CourseExamGrant)
    grant_q = (
        select(CourseExamGrant, Exam)
        .join(Exam, Exam.id == CourseExamGrant.exam_id)
        .where(or_(CourseExamGrant.can_check.is_(True), CourseExamGrant.scan_price_cents.is_not(None)))
        .order_by(CourseExamGrant.id.desc())
    )
    if course_id is not None:
        grant_q = grant_q.where(CourseExamGrant.course_id == course_id)
    for grant, ex in (await db.execute(grant_q)).all():
        cid = int(grant.course_id)
        sp = (
            round(int(grant.scan_price_cents) / 100.0, 2)
            if grant.scan_price_cents is not None
            else None
        )
        out.append(
            CoursePricingRowOut(
                key=f"scan_grant:{grant.id}",
                course_id=cid,
                course_name=courses_by_id.get(cid, f"Kurs #{cid}"),
                scope_type="scan_grant",
                session_id=ex.session_id,
                exam_id=ex.id,
                title=ex.title,
                sale_type="scan_only",
                ticket_price=None,
                pdf_price=None,
                scan_price=sp,
                currency="AZN",
                is_custom_price=sp is not None,
                updated_at=grant.created_at,
            )
        )

    out.sort(key=lambda r: (r.course_name.lower(), -(r.session_id or 0), r.title.lower()))
    return out


@router.get("/{session_id}", response_model=ExamSessionDetailOut)
async def get_session(
    session_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = await db.get(ExamSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Sessiya tapılmadı")
    await _ensure_session_access(session, user, db)
    children = (
        await db.scalars(
            select(Exam)
            .where(Exam.session_id == session_id)
            .order_by(Exam.grade_level.asc(), Exam.language_section.asc())
        )
    ).all()
    child_rows = await _exam_list_rows(db, list(children))
    ready = 0
    for ch in children:
        rd = await compute_exam_readiness(db, ch)
        if rd.get("ready_for_scan") or rd.get("ready_for_online"):
            ready += 1
    base = _session_out(session, children_count=len(children), children_ready=ready)
    return ExamSessionDetailOut(**base.model_dump(), children=child_rows)


@router.post("/{session_id}/children", response_model=list[ExamOut])
async def add_children(
    session_id: int,
    payload: ExamSessionChildrenAdd,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = await db.get(ExamSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Sessiya tapılmadı")
    await _ensure_session_write(session, user, db)

    seen: set[tuple[int, str, str, str, str]] = set()
    grades: list[SessionGradeSpec] = []
    for g in payload.grades:
        key = (
            g.grade_level,
            g.language_section,
            (g.exam_category or "").strip().lower(),
            (g.score_rule_slug or "").strip().lower(),
            (g.label or "").strip().lower(),
        )
        if key in seen:
            continue
        seen.add(key)
        grades.append(g)

    # Defaults from first existing child or payload
    first = await db.scalar(select(Exam).where(Exam.session_id == session_id).limit(1))
    qc = payload.question_count or (first.question_count if first else 100)
    opts = payload.options_per_question or (first.options_per_question if first else 5)
    cols = payload.columns_count or (first.columns_count if first else 4)
    cm = payload.content_mode or (first.content_mode if first else "questions")
    preset = payload.answer_sheet_preset_id
    if preset is None and first is not None:
        preset = first.answer_sheet_preset_id

    created: list[Exam] = []
    for g in grades:
        child_qc = int(g.question_count) if g.question_count is not None else int(qc)
        child = await _build_child_exam(
            db=db,
            session=session,
            grade=g,
            user=user,
            question_count=child_qc,
            options_per_question=int(opts),
            columns_count=int(cols),
            content_mode=str(cm),
            use_dim_preset=payload.use_dim_preset,
            answer_sheet_preset_id=preset,
            exam_category=session.exam_category,
            scoring_mode=_inherited_scoring_mode(first, payload.scoring_mode),
            duration_minutes=first.duration_minutes if first else None,
        )
        created.append(child)
    if session.course_id is None:
        await db.flush()
        await _sync_session_sale_publishing(db, session)
    await db.commit()
    for ch in created:
        await db.refresh(ch)
    return [_exam_out(c) for c in created]


@router.put("/{session_id}", response_model=ExamSessionOut)
async def update_session(
    session_id: int,
    payload: ExamSessionUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = await db.get(ExamSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Sessiya tapılmadı")
    await _ensure_session_write(session, user, db)

    data = payload.model_dump(exclude_unset=True)
    propagate = bool(data.pop("propagate_schedule", False))
    if "scheduled_at" in data:
        data["scheduled_at"] = as_utc_naive(data["scheduled_at"])
    if "ends_at" in data:
        data["ends_at"] = as_utc_naive(data["ends_at"])
    if "exam_category" in data and data["exam_category"] is not None:
        data["exam_category"] = await normalize_exam_category(db, data["exam_category"])
    if "title" in data and data["title"]:
        data["title"] = str(data["title"]).strip()

    if isinstance(data.get("capacity_matrix"), dict):
        # Köhnəlmiş forma kurs üzrə satış növünü və yoxlama qadağasını silməsin.
        old = session.capacity_matrix if isinstance(session.capacity_matrix, dict) else {}
        new = dict(data["capacity_matrix"])
        for key in ("_course_sale_modes", CHECK_BLOCKED_KEY):
            new.pop(key, None)
            if key in old:
                new[key] = old[key]
        data["capacity_matrix"] = new

    for k, v in data.items():
        setattr(session, k, v)

    tariff_keys = {"list_price_amount", "list_price_currency", "resale_enabled", "capacity_matrix"}
    if session.course_id is None and tariff_keys.intersection(data):
        await _sync_session_sale_publishing(db, session)

    if propagate:
        children = (await db.scalars(select(Exam).where(Exam.session_id == session_id))).all()
        for ch in children:
            ch.scheduled_at = session.scheduled_at
            ch.ends_at = session.ends_at
            ch.venue = session.venue
            ch.city = session.city
            ch.region_id = session.region_id
            ch.area_id = session.area_id
            ch.venue_id = session.venue_id
            if "title" in data:
                if ch.grade_level and ch.language_section:
                    ch.title = _child_title(session.title, ch.grade_level, ch.language_section)

    await db.commit()
    await db.refresh(session)
    n = int(
        await db.scalar(select(func.count()).select_from(Exam).where(Exam.session_id == session_id)) or 0
    )
    return _session_out(session, children_count=n)


class SessionCourseSoldExamOut(BaseModel):
    exam_id: int
    exam_title: str
    sale_types: list[str] = Field(default_factory=list)
    ticket_count: int = 0
    ticket_platform_amount: float = 0.0
    has_pdf: bool = False
    pdf_amount: float = 0.0
    scan_sheets: int = 0
    scan_amount: float = 0.0
    has_check_grant: bool = False


class SessionCourseIn(BaseModel):
    course_id: int
    per_ticket_amount: float | None = Field(default=None, ge=0)
    per_scan_amount: float | None = Field(default=None, ge=0)
    effective_mode: str | None = None
    check_enabled: bool | None = None


class SessionCourseOut(SessionCourseIn):
    course_name: str | None = None
    effective_mode: str = "session_default"
    sold_ticket_count: int = 0
    sold_pdf_count: int = 0
    sold_scan_sheets: int = 0
    total_platform_revenue: float = 0.0
    detected_sale_types: list[str] = Field(default_factory=list)
    sold_exams: list[SessionCourseSoldExamOut] = Field(default_factory=list)


_infer_course_mode = infer_course_mode


async def _admin_platform_session(session_id: int, user: User, db: AsyncSession) -> ExamSession:
    if user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Yalnız administrator")
    session = await db.get(ExamSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Sessiya tapılmadı")
    if session.course_id is not None:
        raise HTTPException(status_code=400, detail="Kurs seçimi yalnız platform sessiyası üçündür")
    return session


async def _session_courses_out(db: AsyncSession, session_id: int) -> list[SessionCourseOut]:
    from app.services.ticket_split import snapshot_or_live

    session = await db.get(ExamSession, session_id)
    stored_modes = _read_course_sale_modes(session)
    blocked = blocked_course_ids(session)
    rows = await session_course_rows(db, session_id)
    if not rows:
        return []
    course_ids = [int(r.course_id) for r in rows]
    names = dict(
        (await db.execute(select(Course.id, Course.name).where(Course.id.in_(course_ids)))).all()
    )

    exams = list((await db.scalars(select(Exam).where(Exam.session_id == session_id))).all())
    exams_by_id = {int(e.id): e for e in exams}
    exam_ids = list(exams_by_id.keys())

    # (course_id, exam_id) -> stats bucket
    by_ce: dict[tuple[int, int], dict] = {}

    def bucket(cid: int, eid: int) -> dict:
        return by_ce.setdefault(
            (cid, eid),
            {
                "ticket_count": 0,
                "ticket_platform_amount": 0.0,
                "has_pdf": False,
                "pdf_amount": 0.0,
                "scan_sheets": 0,
                "scan_amount": 0.0,
                "has_check_grant": False,
            },
        )

    if exam_ids:
        # 1) PDF kitabça hüquqları və təsdiqlənmiş sifarişlər
        ent_rows = (
            await db.execute(
                select(
                    BookletCourseEntitlement.course_id,
                    BookletCatalogItem.exam_id,
                    BookletOrder.unit_price_amount,
                )
                .join(
                    BookletCatalogItem,
                    BookletCatalogItem.id == BookletCourseEntitlement.catalog_item_id,
                )
                .outerjoin(BookletOrder, BookletOrder.id == BookletCourseEntitlement.order_id)
                .where(
                    BookletCourseEntitlement.course_id.in_(course_ids),
                    BookletCatalogItem.exam_id.in_(exam_ids),
                )
            )
        ).all()
        for cid, eid, price in ent_rows:
            b = bucket(int(cid), int(eid))
            b["has_pdf"] = True
            b["pdf_amount"] = max(b["pdf_amount"], float(price or 0.0))

        # Həmçinin confirmed BookletOrder (əgər entitlement ayrıca yoxdursa)
        bo_rows = (
            await db.execute(
                select(BookletOrder.course_id, BookletCatalogItem.exam_id, BookletOrder.unit_price_amount)
                .join(BookletCatalogItem, BookletCatalogItem.id == BookletOrder.catalog_item_id)
                .where(
                    BookletOrder.course_id.in_(course_ids),
                    BookletCatalogItem.exam_id.in_(exam_ids),
                    BookletOrder.status == BookletOrderStatus.CONFIRMED.value,
                )
            )
        ).all()
        for cid, eid, price in bo_rows:
            b = bucket(int(cid), int(eid))
            b["has_pdf"] = True
            b["pdf_amount"] = max(b["pdf_amount"], float(price or 0.0))

        # 2) Bilet satışları (kassa + B2C)
        t_rows = (
            await db.execute(
                select(TicketOrder, ExamTicket)
                .join(ExamTicket, ExamTicket.id == TicketOrder.ticket_id)
                .where(
                    ExamTicket.course_id.in_(course_ids),
                    ExamTicket.exam_id.in_(exam_ids),
                    TicketOrder.status == TicketOrderStatus.CONFIRMED,
                )
            )
        ).all()
        for order, ticket in t_rows:
            eid = int(ticket.exam_id)
            ex = exams_by_id.get(eid)
            split = snapshot_or_live(order, ticket, ex)
            b = bucket(int(ticket.course_id), eid)
            b["ticket_count"] += max(1, int(order.quantity or 1))
            b["ticket_platform_amount"] += float(split.platform_amount or 0.0)

        # 3) Skan debitləri
        s_rows = (
            await db.execute(
                select(WalletTransaction.course_id, ScanSession.exam_id, WalletTransaction.amount_cents)
                .join(
                    ScanResult,
                    (WalletTransaction.ref_type == "scan_result")
                    & (ScanResult.id == WalletTransaction.ref_id),
                )
                .join(ScanSession, ScanSession.id == ScanResult.session_id)
                .where(
                    WalletTransaction.tx_type == WalletTransactionType.SCAN_DEBIT.value,
                    WalletTransaction.course_id.in_(course_ids),
                    ScanSession.exam_id.in_(exam_ids),
                )
            )
        ).all()
        for cid, eid, cents in s_rows:
            if eid is None:
                continue
            b = bucket(int(cid), int(eid))
            b["scan_sheets"] += 1
            b["scan_amount"] += abs(int(cents or 0)) / 100.0

        # 4) Yoxlama icazəsi (CourseExamGrant)
        g_rows = (
            await db.execute(
                select(CourseExamGrant.course_id, CourseExamGrant.exam_id).where(
                    CourseExamGrant.course_id.in_(course_ids),
                    CourseExamGrant.exam_id.in_(exam_ids),
                    CourseExamGrant.can_check.is_(True),
                )
            )
        ).all()
        for cid, eid in g_rows:
            b = bucket(int(cid), int(eid))
            b["has_check_grant"] = True

    out: list[SessionCourseOut] = []
    for r in rows:
        cid = int(r.course_id)
        sold_exams: list[SessionCourseSoldExamOut] = []
        tot_tickets = 0
        tot_pdfs = 0
        tot_scans = 0
        tot_rev = 0.0
        detected: set[str] = set()

        for (bcid, eid), b in by_ce.items():
            if bcid != cid:
                continue
            ex = exams_by_id.get(eid)
            types: list[str] = []
            if b["ticket_count"] > 0:
                types.append("ticket")
                detected.add("ticket")
            if b["has_pdf"]:
                types.append("pdf_and_scan")
                detected.add("pdf_and_scan")
            elif b["scan_sheets"] > 0 or b["has_check_grant"]:
                types.append("scan_only")
                detected.add("scan_only")

            tot_tickets += b["ticket_count"]
            if b["has_pdf"]:
                tot_pdfs += 1
            tot_scans += b["scan_sheets"]
            tot_rev += b["ticket_platform_amount"] + b["pdf_amount"] + b["scan_amount"]

            sold_exams.append(
                SessionCourseSoldExamOut(
                    exam_id=eid,
                    exam_title=ex.title if ex else f"İmtahan #{eid}",
                    sale_types=types,
                    ticket_count=b["ticket_count"],
                    ticket_platform_amount=round(b["ticket_platform_amount"], 2),
                    has_pdf=bool(b["has_pdf"]),
                    pdf_amount=round(b["pdf_amount"], 2),
                    scan_sheets=b["scan_sheets"],
                    scan_amount=round(b["scan_amount"], 2),
                    has_check_grant=bool(b["has_check_grant"]),
                )
            )
        sold_exams.sort(key=lambda x: x.exam_title.lower())

        out.append(
            SessionCourseOut(
                course_id=r.course_id,
                course_name=names.get(r.course_id),
                per_ticket_amount=r.per_ticket_amount,
                per_scan_amount=r.per_scan_amount,
                effective_mode=stored_modes.get(int(r.course_id))
                or _infer_course_mode(r.per_ticket_amount, r.per_scan_amount),
                check_enabled=int(r.course_id) not in blocked,
                sold_ticket_count=tot_tickets,
                sold_pdf_count=tot_pdfs,
                sold_scan_sheets=tot_scans,
                total_platform_revenue=round(tot_rev, 2),
                detected_sale_types=sorted(detected),
                sold_exams=sold_exams,
            )
        )
    return out


@router.get("/{session_id}/courses", response_model=list[SessionCourseOut])
async def get_session_courses(
    session_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _admin_platform_session(session_id, user, db)
    return await _session_courses_out(db, session_id)


@router.put("/{session_id}/courses", response_model=list[SessionCourseOut])
async def put_session_courses(
    session_id: int,
    payload: list[SessionCourseIn],
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = await _admin_platform_session(session_id, user, db)
    by_course = {int(p.course_id): p for p in payload}
    if by_course:
        found = set((await db.scalars(select(Course.id).where(Course.id.in_(list(by_course))))).all())
        missing = sorted(set(by_course) - found)
        if missing:
            raise HTTPException(status_code=400, detail=f"Kurs tapılmadı: {missing}")
    await db.execute(delete(ExamSessionCourse).where(ExamSessionCourse.session_id == session_id))
    now = datetime.utcnow()
    next_modes: dict[int, str] = {}
    for cid, p in by_course.items():
        if p.effective_mode in _VALID_COURSE_SALE_MODES:
            next_modes[cid] = p.effective_mode
        db.add(
            ExamSessionCourse(
                session_id=session_id,
                course_id=cid,
                per_ticket_amount=p.per_ticket_amount,
                per_scan_amount=p.per_scan_amount,
                updated_at=now,
            )
        )
    _write_course_sale_modes(session, next_modes)
    was_blocked = blocked_course_ids(session)
    write_blocked_course_ids(
        session,
        {
            cid
            for cid, p in by_course.items()
            if p.check_enabled is False or (p.check_enabled is None and cid in was_blocked)
        },
    )
    await db.flush()
    await _sync_session_sale_publishing(db, session)
    await db.commit()
    return await _session_courses_out(db, session_id)


class SessionCoursePatchIn(BaseModel):
    per_ticket_amount: float | None = Field(default=None, ge=0)
    per_scan_amount: float | None = Field(default=None, ge=0)
    effective_mode: str | None = None


@router.patch("/{session_id}/courses/{course_id}", response_model=SessionCourseOut)
async def patch_session_course(
    session_id: int,
    course_id: int,
    payload: SessionCoursePatchIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Tək bir kursun bu sessiya üzrə fərdi qiymətini/satış növünü redaktə et."""
    session = await _admin_platform_session(session_id, user, db)
    course = await db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Kurs tapılmadı")
    row = await db.get(ExamSessionCourse, (int(session_id), int(course_id)))
    now = datetime.utcnow()
    if row is None:
        db.add(
            ExamSessionCourse(
                session_id=int(session_id),
                course_id=int(course_id),
                per_ticket_amount=payload.per_ticket_amount,
                per_scan_amount=payload.per_scan_amount,
                updated_at=now,
            )
        )
    else:
        row.per_ticket_amount = payload.per_ticket_amount
        row.per_scan_amount = payload.per_scan_amount
        row.updated_at = now

    modes = _read_course_sale_modes(session)
    if payload.effective_mode in _VALID_COURSE_SALE_MODES:
        modes[int(course_id)] = payload.effective_mode
    elif payload.effective_mode == "session_default" or (
        payload.per_ticket_amount is None and payload.per_scan_amount is None
    ):
        modes.pop(int(course_id), None)
    _write_course_sale_modes(session, modes)
    await db.flush()
    await _sync_session_sale_publishing(db, session)

    await db.commit()
    rows = await _session_courses_out(db, session_id)
    for r in rows:
        if int(r.course_id) == int(course_id):
            return r
    raise HTTPException(status_code=404, detail="Kurs tarifi yenilənmədi")


def kind_rule_for_child(exam: Exam):
    """Uşaq imtahanın növünü saxlanmış sessiya rejimindən bərpa edir (Sərbəst → None)."""
    gp = exam.grading_policy if isinstance(exam.grading_policy, dict) else {}
    mode = str(gp.get("session_scoring_mode") or "manual").strip().lower()
    if mode == "buraxilis" and exam.grade_level in (10, 11):
        return get_rule("buraxilis_11_format")
    return resolve_score_rule(
        exam_category=exam.exam_category,
        grade_level=exam.grade_level,
        scoring_mode=mode,
    )


@router.post("/{session_id}/reapply-format")
async def reapply_session_format(
    session_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Köhnə sessiyanın imtahanlarına növün formatını (sual sayı, növlər, bal) yenidən tətbiq edir."""
    session = await db.get(ExamSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Sessiya tapılmadı")
    await _ensure_session_write(session, user, db)
    children = list(
        (await db.scalars(select(Exam).where(Exam.session_id == session_id).order_by(Exam.id))).all()
    )
    updated: list[str] = []
    skipped: list[dict[str, str]] = []
    for exam in children:
        rule = kind_rule_for_child(exam)
        if rule is None:
            skipped.append({"title": exam.title, "reason": "Sərbəst növ — sabit format yoxdur"})
            continue
        started = await db.scalar(select(ExamAttempt.id).where(ExamAttempt.exam_id == exam.id).limit(1))
        if started is not None:
            skipped.append({"title": exam.title, "reason": "Artıq iştirakçı var — dəyişdirilmədi"})
            continue
        mode = (exam.grading_policy or {}).get("session_scoring_mode")
        updates = exam_updates_from_rule(rule, grading_policy={}, grading_config={})
        qc = int(updates.get("question_count") or exam.question_count)
        gc = dict(updates.get("grading_config") or {})
        validate_grading_config(gc, qc)
        gp = dict(updates.get("grading_policy") or {})
        if mode:
            gp["session_scoring_mode"] = mode
        exam.question_count = qc
        exam.options_per_question = int(updates.get("options_per_question") or exam.options_per_question)
        exam.negative_marking = bool(updates.get("negative_marking", False))
        exam.negative_ratio = float(updates.get("negative_ratio") or 0)
        exam.grading_config = gc
        exam.grading_policy = gp
        exam.exam_category = await normalize_exam_category(
            db, str(updates.get("exam_category") or exam.exam_category)
        )
        exam.scoring_profile_id = await scoring_profile_id_by_slug(db, rule.slug)
        extra = await db.scalar(
            select(func.count(AnswerKey.id)).where(
                AnswerKey.exam_id == exam.id, AnswerKey.question_number > qc
            )
        )
        title = exam.title
        if extra:
            title += f" (diqqət: {qc}-dən sonrakı {extra} açar sətri qalıb)"
        updated.append(title)
    await db.commit()
    return {"updated": updated, "skipped": skipped}


@router.delete("/{session_id}")
async def delete_session(
    session_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = await db.get(ExamSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Sessiya tapılmadı")
    await _ensure_session_write(session, user, db)

    child_ids = list(
        (await db.scalars(select(Exam.id).where(Exam.session_id == session_id))).all()
    )
    try:
        await purge_exams(db, child_ids)
        await db.delete(session)
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        detail = await delete_block_reason(
            db, child_ids, "Sessiya silinə bilmədi — əlaqəli qeydlər qalıb (bilet, skan və s.)."
        )
        raise HTTPException(status_code=409, detail=detail) from exc
    return {"message": "Deleted"}


@router.get("/{session_id}/answer-key/template.xlsx")
async def download_session_answer_key_template(
    session_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = await db.get(ExamSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Sessiya tapılmadı")
    await _ensure_session_write(session, user, db)
    children = list(
        (
            await db.scalars(
                select(Exam)
                .where(Exam.session_id == session_id)
                .order_by(Exam.grade_level.asc(), Exam.language_section.asc())
            )
        ).all()
    )
    from app.services.blok_answer_scope import exam_uses_blok_scopes

    grades = [
        (
            int(ch.grade_level or 0),
            str(ch.language_section or "az"),
            int(ch.question_count or 100),
            exam_uses_blok_scopes(ch),
        )
        for ch in children
        if ch.grade_level and ch.language_section
    ]
    if not grades:
        raise HTTPException(status_code=400, detail="Sessiyada uşaq imtahan yoxdur")
    data = build_bulk_template(grades)
    return StreamingResponse(
        iter([data]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="cavab-acari-sessiya-{session_id}.xlsx"'},
    )


@router.post("/{session_id}/answer-key/import")
async def import_session_answer_key_excel(
    session_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = await db.get(ExamSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Sessiya tapılmadı")
    await _ensure_session_write(session, user, db)
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Fayl boşdur")
    grouped = parse_bulk_workbook(raw)
    children = list(
        (
            await db.scalars(select(Exam).where(Exam.session_id == session_id))
        ).all()
    )
    by_key = {
        (int(ch.grade_level or 0), str(ch.language_section or "").lower()): ch
        for ch in children
        if ch.grade_level and ch.language_section
    }
    results: list[dict] = []
    missing: list[str] = []
    for (grade, lang), rows in grouped.items():
        exam = by_key.get((grade, lang))
        if exam is None:
            missing.append(f"{grade}-{lang}")
            continue
        r = await apply_rows_to_exam(db, exam, rows)
        results.append({"grade": grade, "language": lang, "exam_id": exam.id, **r})
    await db.commit()
    return {"message": "Imported", "results": results, "missing_children": missing}
