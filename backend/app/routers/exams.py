import asyncio
from io import BytesIO

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import ensure_course_access, ensure_course_write, ensure_exam_access, ensure_exam_write, get_current_user
from app.models.entities import (
    AnswerKey,
    AnswerSheetLayoutPreset,
    AnswerSheetStock,
    AnswerSheetTemplate,
    Course,
    CourseOperator,
    Exam,
    ExamScoringProfile,
    ExamTicket,
    Question,
    ScanSession,
    SessionStatus,
    User,
    UserRole,
)
from app.schemas.exams import (
    AnswerKeyItem,
    ExamCreate,
    ExamDashboardOut,
    ExamIntegrationsOut,
    ExamListRowOut,
    ExamOut,
    ExamUpdate,
)
from app.schemas.answer_sheet_stocks import AnswerSheetStockBrief
from app.schemas.sheet_presets import AnswerSheetPresetBrief
from app.services.answer_key_excel import apply_rows_to_exam, build_single_template, parse_single_workbook
from app.services.answer_key_validation import validate_answer_key_item
from app.services.answer_sheet_preset_merge import validate_exam_preset_assignment
from app.services.answer_sheet_stock import validate_exam_stock_assignment
from app.services.exam_dashboard import build_exam_dashboard
from app.services.exam_delete import delete_block_reason, purge_exams
from app.services.exam_lifecycle import assert_exam_content_editable, lifecycle_payload
from app.services.exam_readiness import compute_exam_readiness
from app.services.grading_config import validate_grading_config
from app.services.omr_template_stale import mark_exam_omr_templates_stale
from app.services.exam_branding import load_header_logo_reader_for_exam
from app.services.question_booklet_pdf import generate_booklet_cover_pdf, generate_full_question_booklet_pdf
from app.services.question_booklet_docx import generate_question_booklet_docx
from app.services.question_booklet_html import build_booklet_html
from app.services.question_booklet_render import (
    BookletRenderError,
    chromium_available,
    generate_enterprise_booklet_pdf,
)
from app.services.booklet_ai_analyze import (
    analyze_booklet_pdf,
    parse_profile_subjects,
    persist_initial_answer_keys,
)
from app.services.exam_ai_compose import (
    compose_exam_from_materials,
    persist_initial_questions,
    store_ai_booklet_pdf,
)
from app.services.booklet_layout_audit import audit_booklet_config
from app.services.booklet_layout_spec import resolve_booklet_config
from app.services.dim_exam_preset import (
    apply_dim_answer_key_points,
    apply_dim_exam_fields,
    apply_dim_question_points,
    apply_policy_answer_key_points,
    points_map_from_grading_policy,
)
from app.services.exam_score_rules import all_rules, get_rule, manual_grading_policy, resolve_score_rule
from app.services.exam_scoring_profiles import (
    apply_scoring_profile_to_grading_config,
    canonical_formula_config,
    exam_fields_from_formula_config,
    exam_updates_from_rule,
    merge_profile_into_grading_policy,
    scoring_profile_id_by_slug,
)
from app.services.exam_types import normalize_exam_category
from app.services.subject_order import (
    apply_create_subjects,
    apply_kind_runs,
    apply_subject_order,
    realign_grading_blocks,
    remap_exam_questions,
    sync_exam_sheet_templates,
    sync_question_types,
)
from app.services.datetime_utils import PAST_GRACE, as_utc_naive, format_baku, utc_now_naive
from app.schemas.exam_scoring_profiles import ApplyScoringProfileRequest
from app.schemas.tickets import ExamTicketOut
from app.services.scan_scoring import essay_question_numbers_from_questions
from app.routers.exam_scoring_profiles import apply_scoring_profile_to_exam as _apply_profile_impl

router = APIRouter(prefix="/api/exams", tags=["exams"])

_ONLINE_MODES = frozenset({"online", "hybrid"})


def assert_staff_exam_mode(user: User, mode: str | None) -> None:
    """Kurs heyəti yalnız əyani imtahan yaradır. Onlayn/hibrid administratora qalır."""
    if user.role == UserRole.ADMIN:
        return
    if (mode or "in_person").strip().lower() in _ONLINE_MODES:
        raise HTTPException(
            status_code=403,
            detail="Onlayn imtahan yalnız administrator üçündür",
        )


def assert_admin_ai_exam(user: User) -> None:
    """Süni intellektlə imtahan hazırlamaq yalnız administratora açıqdır."""
    if user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=403,
            detail="Süni intellektlə imtahan yaratmaq yalnız administratora açıqdır",
        )


def _exam_out(row: Exam) -> ExamOut:
    base = ExamOut.model_validate(row)
    return base.model_copy(update=lifecycle_payload(row))


def _validate_exam_window(
    scheduled_at,
    ends_at,
    *,
    delivery_mode: str = "in_person",
    timing_mode: str = "sync",
    allow_past_start: bool = False,
) -> None:
    """Azərbaycan vaxtı ilə pəncərə yoxlaması.

    - Əyani: başlama + bitmə istəyə bağlı (kurs biletdə sitting yazır)
    - Onlayn/hibrid + flexible + tarixsiz: vaxtsız (istəyəndə) icazə
    - Keçmiş başlama/bitmə qadağandır (kiçik güzəşt istisna)
    """
    mode = (delivery_mode or "in_person").strip().lower()
    tm = (timing_mode or "sync").strip().lower()
    online = mode in ("online", "hybrid")
    anytime = online and tm == "flexible" and scheduled_at is None

    if anytime:
        if ends_at is not None:
            now = utc_now_naive()
            if ends_at <= now:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "Son iştirak tarixi keçmişdə ola bilməz "
                        f"(Azərbaycan vaxtı, indi: {format_baku(now)})"
                    ),
                )
        return

    if scheduled_at is None and ends_at is None:
        if not online:
            return
        raise HTTPException(
            status_code=400,
            detail="Planlı onlayn imtahan üçün başlama və bitmə tarixi mütləqdir",
        )

    if scheduled_at is None or ends_at is None:
        if online and tm == "flexible":
            raise HTTPException(
                status_code=400,
                detail="Vaxtsız imtahan üçün başlama tarixini boş buraxın; "
                "planlı imtahan üçün hər iki tarixi doldurun",
            )
        raise HTTPException(
            status_code=400,
            detail="Başlama və bitmə birlikdə doldurulmalıdır (və ya hər ikisi boş qalmalıdır)",
        )
    if ends_at <= scheduled_at:
        raise HTTPException(status_code=400, detail="Bitmə vaxtı başlama vaxtından sonra olmalıdır")

    now = utc_now_naive()
    if not allow_past_start and scheduled_at < now - PAST_GRACE:
        raise HTTPException(
            status_code=400,
            detail=(
                "Başlama vaxtı keçmişdə ola bilməz "
                f"(Azərbaycan vaxtı: {format_baku(scheduled_at)}; indi: {format_baku(now)})"
            ),
        )
    if ends_at <= now:
        raise HTTPException(
            status_code=400,
            detail=(
                "Bitmə vaxtı keçmişdə ola bilməz "
                f"(Azərbaycan vaxtı: {format_baku(ends_at)}; indi: {format_baku(now)})"
            ),
        )

def _validate_online_rules(
    *,
    mode: str,
    timing_mode: str | None,
    navigation_mode: str | None,
    results_policy: str | None,
    max_attempts: int | None,
    question_pool_size: int | None,
    question_count: int | None,
    duration_minutes: int | None,
) -> None:
    tm = (timing_mode or "sync").strip().lower()
    if tm not in ("sync", "flexible"):
        raise HTTPException(status_code=400, detail="timing_mode: sync və ya flexible olmalıdır")
    nm = (navigation_mode or "free").strip().lower()
    if nm not in ("free", "no_back"):
        raise HTTPException(status_code=400, detail="navigation_mode: free və ya no_back olmalıdır")
    rp = (results_policy or "immediate").strip().lower()
    if rp not in ("immediate", "after_close", "manual"):
        raise HTTPException(
            status_code=400, detail="results_policy: immediate, after_close və ya manual olmalıdır"
        )
    if max_attempts is not None and (int(max_attempts) < 1 or int(max_attempts) > 10):
        raise HTTPException(status_code=400, detail="max_attempts 1–10 aralığında olmalıdır")
    if mode in ("online", "hybrid") and tm == "flexible":
        if duration_minutes is None or int(duration_minutes) < 1:
            raise HTTPException(
                status_code=400, detail="Çevik taymer (flexible) üçün müddət (dəqiqə) mütləqdir"
            )
    if question_pool_size is not None:
        ps = int(question_pool_size)
        qc = int(question_count or 0)
        if ps < 1:
            raise HTTPException(status_code=400, detail="question_pool_size ən azı 1 olmalıdır")
        if qc > 0 and ps > qc:
            raise HTTPException(
                status_code=400,
                detail=f"Sual hovuzu ({ps}) sual sayından ({qc}) böyük ola bilməz",
            )


@router.get("/score-rules")
async def list_score_rules(user: User = Depends(get_current_user)):
    """Sinif / DİM hesablama kodları — UI siyahısı. Sərbəst mətn qəbul olunmur."""
    del user
    return [
        {
            "slug": r.slug,
            "name": r.name,
            "category": r.category,
            "grades": list(r.grades),
            "question_count": r.question_count,
            "answer_card": r.answer_card,
        }
        for r in all_rules()
    ]


@router.get("/", response_model=list[ExamListRowOut])
async def list_exams(
    course_id: int | None = None,
    session_id: int | None = None,
    grade_level: int | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = select(Exam)
    if user.role == UserRole.MANAGER:
        managed = select(Course.id).where(Course.manager_id == user.id)
        # Öz kurs imtahanları + yaratdığı ümumi + satışa açıq platform (bilet satışı üçün görünsün)
        query = query.where(
            or_(
                Exam.course_id.in_(managed),
                (Exam.course_id.is_(None)) & (Exam.created_by_id == user.id),
                (Exam.course_id.is_(None))
                & (Exam.resale_enabled.is_(True))
                & (Exam.is_active.is_(True))
                & ((Exam.list_price_amount > 0) | (Exam.session_id.is_not(None))),
            )
        )
    elif user.role == UserRole.OPERATOR:
        assigned = select(CourseOperator.course_id).where(CourseOperator.operator_user_id == user.id)
        query = query.where(
            or_(
                Exam.course_id.in_(assigned),
                (Exam.course_id.is_(None))
                & (Exam.resale_enabled.is_(True))
                & (Exam.is_active.is_(True))
                & ((Exam.list_price_amount > 0) | (Exam.session_id.is_not(None))),
            )
        )
    elif user.role in (UserRole.STUDENT, UserRole.TEACHER):
        return []
    if course_id is not None:
        await ensure_course_access(course_id, user, db)
        query = query.where(Exam.course_id == course_id)
    if session_id is not None:
        query = query.where(Exam.session_id == session_id)
    if grade_level is not None:
        query = query.where(Exam.grade_level == grade_level)
    rows = (await db.scalars(query.order_by(Exam.id.desc()))).all()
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


@router.post("/analyze-booklet")
async def analyze_booklet(
    file: UploadFile = File(...),
    profile_subjects: str = Form(""),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Seçilmiş sual kitabçasını Sonnet ilə oxuyur. İmtahan sətri yaratmır."""
    assert_admin_ai_exam(user)
    if user.role == UserRole.OPERATOR:
        raise HTTPException(status_code=403, detail="Forbidden")
    name = (file.filename or "").lower()
    ctype = (file.content_type or "").split(";")[0].strip().lower()
    if not name.endswith(".pdf") and ctype not in ("", "application/pdf", "application/octet-stream"):
        raise HTTPException(status_code=400, detail="Yalnız PDF qəbul olunur")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="PDF boşdur")
    return await analyze_booklet_pdf(db, raw, parse_profile_subjects(profile_subjects))


@router.post("/compose-from-materials")
async def compose_from_materials(
    prompt: str = Form(""),
    text: str = Form(""),
    count: int = Form(10),
    qtype: str = Form("mcq"),
    difficulty: str = Form("medium"),
    source_type: str = Form("prompt"),
    profile_subjects: str = Form(""),
    file: UploadFile | None = File(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Prompt + material → sual, tip, açar və fənn aralıqları. İmtahan sətri yaratmır."""
    assert_admin_ai_exam(user)
    if user.role == UserRole.OPERATOR:
        raise HTTPException(status_code=403, detail="Forbidden")
    file_bytes: bytes | None = None
    file_ctype: str | None = None
    st = (source_type or "prompt").strip().lower()
    if file is not None and file.filename:
        file_bytes = await file.read()
        file_ctype = (file.content_type or "").split(";")[0].strip().lower() or None
        name = (file.filename or "").lower()
        if st not in ("pdf", "image"):
            if name.endswith(".pdf") or (file_ctype or "").endswith("pdf"):
                st = "pdf"
            elif (file_ctype or "").startswith("image/") or name.endswith(
                (".png", ".jpg", ".jpeg", ".webp", ".gif")
            ):
                st = "image"
            else:
                st = "pdf"
    elif (text or "").strip() and st == "prompt":
        # Uzun material mətni gəlirsə text rejiminə keç
        if len((text or "").strip()) > 400:
            st = "text"
    return await compose_exam_from_materials(
        db,
        prompt=prompt or None,
        text=text or None,
        file_bytes=file_bytes,
        file_content_type=file_ctype,
        source_type=st,
        count=count,
        qtype=qtype,
        difficulty=difficulty,
        profile_subjects_json=profile_subjects,
    )


@router.post("/", response_model=ExamOut)
async def create_exam(
    payload: ExamCreate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    mode = (payload.delivery_mode or "in_person").strip().lower()
    assert_staff_exam_mode(user, mode)
    if payload.bundled_ticket is not None and payload.course_id is None and mode not in ("online", "hybrid"):
        raise HTTPException(status_code=400, detail="Kurs seçilmədən bilet əlavə etmək olmaz")
    if payload.course_id is None:
        if user.role != UserRole.ADMIN:
            raise HTTPException(
                status_code=403,
                detail="Platform imtahanını yalnız administrator yaradır. Kurs öz imtahanını və ya bileti satır.",
            )
    else:
        course = await ensure_course_write(payload.course_id, user, db)
        if user.role != UserRole.ADMIN and not bool(getattr(course, "can_create_own_exams", True)):
            raise HTTPException(
                status_code=403,
                detail="Bu kursun öz imtahan yaratmaq icazəsi yoxdur — administratorla əlaqə saxlayın",
            )
    sched = as_utc_naive(payload.scheduled_at)
    ends = as_utc_naive(payload.ends_at)
    tm = (payload.timing_mode or "sync").strip().lower()
    # Vaxtsız: flexible + tarixsiz; əks halda sync üçün tarix mütləq
    if mode in ("online", "hybrid") and tm == "flexible" and sched is None:
        ends = ends  # optional cutoff
    _validate_exam_window(
        sched,
        ends,
        delivery_mode=mode,
        timing_mode=tm,
        allow_past_start=False,
    )
    if mode in ("online", "hybrid"):
        if payload.duration_minutes is None or int(payload.duration_minutes) < 1:
            raise HTTPException(status_code=400, detail="Onlayn imtahan üçün müddət (dəqiqə) mütləqdir")
    _validate_online_rules(
        mode=mode,
        timing_mode=tm,
        navigation_mode=payload.navigation_mode,
        results_policy=payload.results_policy,
        max_attempts=payload.max_attempts,
        question_pool_size=payload.question_pool_size,
        question_count=payload.question_count,
        duration_minutes=payload.duration_minutes,
    )
    content_mode = (payload.content_mode or "questions").strip().lower()
    if content_mode not in ("questions", "answer_key_only"):
        raise HTTPException(status_code=400, detail="content_mode: questions | answer_key_only")
    if content_mode == "answer_key_only" and mode in ("online", "hybrid"):
        raise HTTPException(
            status_code=400,
            detail="Onlayn imtahanda sual mətni tələb olunur — yalnız cavab açarı rejimi uyğun deyil",
        )
    # Onlayn: cavab kartı şablonu lazım deyil
    preset_id = None if mode == "online" else payload.answer_sheet_preset_id
    await validate_exam_preset_assignment(
        db, course_id=payload.course_id, preset_id=preset_id
    )
    validate_grading_config(dict(payload.grading_config or {}), payload.question_count)
    data = payload.model_dump(
        exclude={
            "bundled_ticket",
            "use_dim_preset",
            "score_rule_slug",
            "subject_order",
            "subjects",
            "kind_runs",
            "booklet_variants",
            "initial_answer_keys",
            "initial_questions",
            "generate_booklet_pdf",
        }
    )
    data["content_mode"] = content_mode
    data["capacity_matrix"] = dict(payload.capacity_matrix or {})
    data["answer_sheet_preset_id"] = preset_id
    data["delivery_mode"] = mode
    data["scheduled_at"] = sched
    data["ends_at"] = ends
    data["timing_mode"] = tm
    data["navigation_mode"] = (payload.navigation_mode or "free").strip().lower()
    data["results_policy"] = (payload.results_policy or "immediate").strip().lower()
    data["max_attempts"] = max(1, int(payload.max_attempts or 1))
    data["exam_category"] = await normalize_exam_category(db, data.get("exam_category"))
    if payload.use_dim_preset:
        dim = apply_dim_exam_fields(
            grading_policy=dict(data.get("grading_policy") or {}),
            question_count=int(data.get("question_count") or 0),
            force_question_count=False,
        )
        data["options_per_question"] = dim["options_per_question"]
        data["negative_marking"] = dim["negative_marking"]
        data["negative_ratio"] = dim["negative_ratio"]
        data["grading_policy"] = dim["grading_policy"]
    requested_slug = str(payload.score_rule_slug or "").strip()
    if requested_slug and get_rule(requested_slug) is None:
        known = ", ".join(r.slug for r in all_rules())
        raise HTTPException(
            status_code=400,
            detail=(
                f"Hesablama kodu tanınmır: «{requested_slug}». "
                f"Siyahıdan seçin. Mövcud kodlar: {known}"
            ),
        )
    rule = resolve_score_rule(
        score_rule_slug=requested_slug or None,
        exam_category=str(data.get("exam_category") or ""),
        grade_level=data.get("grade_level"),
        scoring_mode="manual",
    )
    profile_id = data.get("scoring_profile_id")
    if rule is not None:
        updates = exam_updates_from_rule(
            rule,
            grading_policy=dict(data.get("grading_policy") or {}),
            grading_config=dict(data.get("grading_config") or {}),
        )
        data.update(updates)
        data["scoring_profile_id"] = await scoring_profile_id_by_slug(db, rule.slug)
        validate_grading_config(
            dict(data["grading_config"]),
            int(data.get("question_count") or payload.question_count),
        )
    elif profile_id is not None:
        profile = await db.get(ExamScoringProfile, int(profile_id))
        if profile is None or not profile.is_active:
            raise HTTPException(status_code=404, detail="Hesablama profili tapılmadı")
        fc = canonical_formula_config(dict(profile.formula_config or {}))
        gc = apply_scoring_profile_to_grading_config(
            fc, dict(data.get("grading_config") or {}), replace_blocks=True
        )
        fields = exam_fields_from_formula_config(fc)
        data.update(fields)
        data["grading_config"] = gc
        data["grading_policy"] = merge_profile_into_grading_policy(
            dict(data.get("grading_policy") or {}), fc, gc
        )
        data["exam_category"] = profile.category
        data["scoring_profile_id"] = profile.id
        validate_grading_config(gc, int(data.get("question_count") or payload.question_count))
    elif not payload.use_dim_preset:
        grade = data.get("grade_level")
        cat = str(data.get("exam_category") or "")
        lower = grade is not None and int(grade) <= 8
        if lower or cat in ("sinif", "custom"):
            data["grading_policy"] = manual_grading_policy(dict(data.get("grading_policy") or {}))
    if payload.subjects:
        patched = apply_create_subjects(
            dict(data.get("grading_config") or {}),
            list(payload.subjects),
            int(data.get("question_count") or payload.question_count),
        )
        data["grading_config"] = patched
        # Fənn aralıqları dəyişibsə sual sayını ona uyğunlaşdır (qayda 60 qalsa belə)
        subj_max = 0
        for row in patched.get("subjects") or []:
            if isinstance(row, dict):
                try:
                    subj_max = max(subj_max, int(row.get("to_q") or 0))
                except (TypeError, ValueError):
                    pass
        if subj_max >= 1:
            data["question_count"] = subj_max
        validate_grading_config(patched, int(data.get("question_count") or payload.question_count))
    elif payload.subject_order:
        ordered = apply_subject_order(dict(data.get("grading_config") or {}), list(payload.subject_order))
        data["grading_config"] = ordered
        validate_grading_config(ordered, int(data.get("question_count") or payload.question_count))
    if payload.kind_runs:
        try:
            typed = apply_kind_runs(dict(data.get("grading_config") or {}), list(payload.kind_runs))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        data["grading_config"] = typed
        validate_grading_config(typed, int(data.get("question_count") or payload.question_count))
    if payload.booklet_variants:
        variants: list[str] = []
        for raw_variant in payload.booklet_variants:
            token = str(raw_variant or "").strip().upper()[:8]
            if token and token not in variants:
                variants.append(token)
        if variants:
            gc = dict(data.get("grading_config") or {})
            raw_bc = gc.get("booklet_config")
            bc = dict(raw_bc) if isinstance(raw_bc, dict) else {}
            bc["variants"] = variants
            gc["booklet_config"] = bc
            data["grading_config"] = gc
    if payload.initial_questions:
        # AI material axını — sual mətni ilə yaradılır
        content_mode = "questions"
        data["content_mode"] = "questions"
    if payload.course_id is None:
        # Ümumi imtahan: kurslar görə/sata bilsin; admin istəsə bağlayır
        if user.role == UserRole.ADMIN:
            data["resale_enabled"] = bool(payload.resale_enabled)
            if float(payload.list_price_amount or 0) > 0:
                data["resale_enabled"] = True
        else:
            data["resale_enabled"] = False
    else:
        data["resale_enabled"] = False
    entity = Exam(**data, created_by_id=user.id)
    db.add(entity)
    await db.flush()
    wrote_questions = 0
    if payload.initial_questions:
        wrote_questions = await persist_initial_questions(
            db,
            entity,
            [q.model_dump() if hasattr(q, "model_dump") else dict(q) for q in payload.initial_questions],
        )
    # Suallar yazılıbsa açarlar artıq mövcuddur — təkrar insert etmə
    if payload.initial_answer_keys and wrote_questions < 1:
        await persist_initial_answer_keys(db, entity, list(payload.initial_answer_keys))
    if payload.bundled_ticket and entity.course_id is not None:
        ticket_data = payload.bundled_ticket.model_dump()
        from app.services.ticket_split import assert_price_floor

        assert_price_floor(float(ticket_data.get("price_amount") or 0), entity)
        ticket_data["starts_at"] = as_utc_naive(ticket_data.get("starts_at"))
        ticket_data["ends_at"] = as_utc_naive(ticket_data.get("ends_at"))
        db.add(
            ExamTicket(
                course_id=entity.course_id,
                exam_id=entity.id,
                **ticket_data,
            )
        )
    await db.commit()
    await db.refresh(entity)

    if wrote_questions >= 1 and payload.generate_booklet_pdf:
        try:
            rows = (
                await db.scalars(
                    select(Question).where(Question.exam_id == entity.id).order_by(Question.order_index.asc())
                )
            ).all()
            by_order = _questions_by_order(list(rows))
            params = _booklet_doc_params(
                entity,
                cover_subtitle="",
                cover_line1="",
                cover_line2="",
                cover_institution="",
                exam_code=str(entity.id),
                variant="A",
                duration_minutes=entity.duration_minutes,
                columns=1,
                shuffle_questions=False,
                shuffle_choices=False,
            )
            pdf_bytes: bytes
            if chromium_available():
                try:
                    pdf_bytes = await generate_enterprise_booklet_pdf(
                        **params, db_questions_by_order=by_order
                    )
                except BookletRenderError:
                    logo_reader = await load_header_logo_reader_for_exam(db, entity)
                    pdf_bytes = generate_full_question_booklet_pdf(
                        **{
                            k: v
                            for k, v in params.items()
                            if k not in ("columns", "shuffle_questions", "shuffle_choices")
                        },
                        db_questions_by_order=by_order,
                        logo_reader=logo_reader,
                    )
            else:
                logo_reader = await load_header_logo_reader_for_exam(db, entity)
                pdf_bytes = generate_full_question_booklet_pdf(
                    **{
                        k: v
                        for k, v in params.items()
                        if k not in ("columns", "shuffle_questions", "shuffle_choices")
                    },
                    db_questions_by_order=by_order,
                    logo_reader=logo_reader,
                )
            await store_ai_booklet_pdf(db, entity, pdf_bytes=pdf_bytes)
            await db.commit()
            await db.refresh(entity)
        except Exception as exc:
            # İmtahan yaradılsın; PDF sonra sənədlər addımından çıxa bilər
            import logging

            logging.getLogger(__name__).warning(
                "AI booklet PDF failed for exam %s: %s", entity.id, exc
            )

    return _exam_out(entity)


@router.post("/{exam_id}/apply-scoring-profile/{profile_id}", response_model=dict)
async def apply_scoring_profile(
    exam_id: int,
    profile_id: int,
    payload: ApplyScoringProfileRequest | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """İmtahana hesablama profili (fənn çəkiləri, formula, üstünlük) tətbiq et."""
    return await _apply_profile_impl(
        exam_id,
        profile_id,
        payload or ApplyScoringProfileRequest(),
        db,
        user,
    )


@router.post("/{exam_id}/apply-dim-preset", response_model=dict)
async def apply_dim_preset(
    exam_id: int,
    force_question_count: bool = Query(False, description="Sual sayını 30 et"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Mövcud imtahana DİM standartı: 4 variant, mənfi bal off, differential xallar."""
    exam = await ensure_exam_write(exam_id, user, db)
    assert_exam_content_editable(exam)
    dim = apply_dim_exam_fields(
        grading_policy=dict(exam.grading_policy or {}),
        question_count=int(exam.question_count or 0),
        force_question_count=force_question_count,
    )
    exam.options_per_question = int(dim["options_per_question"])
    exam.negative_marking = bool(dim["negative_marking"])
    exam.negative_ratio = float(dim["negative_ratio"])
    exam.grading_policy = dim["grading_policy"]
    if "question_count" in dim:
        exam.question_count = int(dim["question_count"])

    q_rows = (
        await db.scalars(select(Question).where(Question.exam_id == exam_id).order_by(Question.order_index.asc()))
    ).all()
    essay_q = essay_question_numbers_from_questions(list(q_rows))
    q_updated = apply_dim_question_points(q_rows)

    ak_rows = (
        await db.scalars(select(AnswerKey).where(AnswerKey.exam_id == exam_id).order_by(AnswerKey.question_number))
    ).all()
    ak_updated = apply_dim_answer_key_points(ak_rows, essay_question_numbers=essay_q)

    await mark_exam_omr_templates_stale(db, exam_id)
    await db.commit()
    await db.refresh(exam)
    return {
        "message": "DİM standartı tətbiq olundu",
        "options_per_question": exam.options_per_question,
        "negative_marking": exam.negative_marking,
        "question_count": exam.question_count,
        "questions_updated": q_updated,
        "answer_keys_updated": ak_updated,
        "grading_policy": exam.grading_policy,
    }


@router.get("/{exam_id}/integrations", response_model=ExamIntegrationsOut)
async def get_exam_integrations(
    exam_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    exam = await ensure_exam_access(exam_id, user, db)
    ticket_rows = (
        await db.scalars(
            select(ExamTicket).where(ExamTicket.exam_id == exam_id).order_by(ExamTicket.id.desc())
        )
    ).all()
    n_templates = int(
        await db.scalar(
            select(func.count())
            .select_from(AnswerSheetTemplate)
            .where(
                AnswerSheetTemplate.exam_id == exam_id,
                AnswerSheetTemplate.is_draft.is_(False),
            )
        )
        or 0
    )
    n_sessions = int(
        await db.scalar(select(func.count()).select_from(ScanSession).where(ScanSession.exam_id == exam_id)) or 0
    )
    n_active = int(
        await db.scalar(
            select(func.count())
            .select_from(ScanSession)
            .where(
                ScanSession.exam_id == exam_id,
                ScanSession.status.in_((SessionStatus.PENDING, SessionStatus.PROCESSING)),
            )
        )
        or 0
    )
    return ExamIntegrationsOut(
        exam_id=exam.id,
        course_id=exam.course_id,
        exam_title=exam.title,
        linked_tickets=[ExamTicketOut.model_validate(t) for t in ticket_rows],
        answer_sheet_templates_count=n_templates,
        scan_sessions_total=n_sessions,
        scan_sessions_active=n_active,
    )


@router.get("/{exam_id}/dashboard", response_model=ExamDashboardOut)
async def get_exam_dashboard(
    exam_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    """Dövlət imtahanı səviyyəsində iştirak / nəticə paneli."""
    exam = await ensure_exam_access(exam_id, user, db)
    return await build_exam_dashboard(db, exam, user=user)


@router.get("/{exam_id}", response_model=ExamOut)
async def get_exam(exam_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    row = await ensure_exam_access(exam_id, user, db)
    out = _exam_out(row)
    brief = None
    if row.answer_sheet_preset_id:
        pr = await db.get(AnswerSheetLayoutPreset, row.answer_sheet_preset_id)
        if pr:
            brief = AnswerSheetPresetBrief(id=pr.id, name=pr.name)
    stock_brief = None
    if row.stock_sheet_id:
        st = await db.get(AnswerSheetStock, row.stock_sheet_id)
        if st:
            stock_brief = AnswerSheetStockBrief(
                id=st.id,
                name=st.name,
                stock_uuid=st.stock_uuid,
                max_question_count=st.max_question_count,
            )
    return out.model_copy(update={"answer_sheet_preset": brief, "stock_sheet": stock_brief})


@router.get("/{exam_id}/readiness")
async def get_exam_readiness(
    exam_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    exam = await ensure_exam_access(exam_id, user, db)
    return await compute_exam_readiness(db, exam)


@router.get("/{exam_id}/booklet-audit")
async def get_exam_booklet_audit(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    variant: str = Query("A", max_length=8),
):
    exam = await ensure_exam_access(exam_id, user, db)
    return audit_booklet_config(dict(exam.grading_config or {}), variant=variant)


@router.get("/{exam_id}/documents/booklet-cover")
async def download_question_booklet_cover(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    subtitle: str = Query("", max_length=400),
    line1: str = Query("", max_length=400),
    line2: str = Query("", max_length=400),
    institution: str = Query("", max_length=400),
    exam_code: str = Query("", max_length=64),
    variant: str = Query("A", max_length=8),
    duration_minutes: int | None = Query(None, ge=1, le=600),
    course_id: int | None = Query(None, ge=1, description="Kurs adı üz qapağına yazılsın"),
):
    exam = await ensure_exam_access(exam_id, user, db)
    inst = institution.strip()
    if not inst:
        cid = course_id or exam.course_id
        if cid:
            course = await db.get(Course, cid)
            if course:
                inst = course.name
    bc = resolve_booklet_config(dict(exam.grading_config or {}))
    logo_reader = await load_header_logo_reader_for_exam(db, exam)
    pdf_bytes = generate_booklet_cover_pdf(
        exam_title=exam.title,
        subtitle=subtitle,
        line1=line1,
        line2=line2,
        institution=inst,
        exam_code=exam_code or f"IMT-{exam_id}",
        exam_id=exam_id,
        variant=variant.upper(),
        organiser=str(bc.get("organiser") or ""),
        sector=str(bc.get("sector") or ""),
        exam_series=str(bc.get("exam_series") or ""),
        scheduled_label=exam.scheduled_at.strftime("%d.%m.%Y %H:%M") if exam.scheduled_at else "",
        venue=exam.venue or "",
        city=exam.city or "",
        question_count=int(exam.question_count or 0),
        duration_minutes=duration_minutes,
        logo_reader=logo_reader,
    )
    fn = f"imtahan-{exam_id}-v{variant.upper()}-kitabc-qapaq.pdf"
    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fn}"'},
    )


@router.post("/{exam_id}/documents/external-booklet")
async def upload_external_booklet(
    exam_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Xaricdə hazırlanmış sual kitabçası PDF yüklə."""
    exam = await ensure_exam_write(exam_id, user, db)
    assert_exam_content_editable(exam)
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Boş fayl")
    if len(raw) > 40 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="PDF 40 MB-dan böyük ola bilməz")
    ctype = (file.content_type or "").lower()
    name = (file.filename or "").lower()
    if "pdf" not in ctype and not name.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Yalnız PDF qəbul olunur")
    from app.services.storage import StorageService

    settings = get_settings()
    key = f"booklets/exam-{exam_id}/external.pdf"
    storage = StorageService()
    await asyncio.to_thread(
        storage.upload_bytes,
        settings.minio_bucket_uploads,
        key,
        raw,
        "application/pdf",
    )
    from app.routers.course_booklets import invalidate_course_booklet_cache

    invalidate_course_booklet_cache(key)
    exam.external_booklet_object_key = key
    # Kurs PDF kataloqu (M2): exam_id üzrə upsert; mövcud upload cavabı dəyişmir
    from app.services.booklet_catalog import sync_catalog_from_exam

    cat = await sync_catalog_from_exam(db, exam, publish=True)
    if cat is not None:
        from sqlalchemy import select
        from app.models.entities import CourseExamListing

        listings = (
            await db.scalars(select(CourseExamListing).where(CourseExamListing.exam_id == int(exam.id)))
        ).all()
        for listing in listings:
            listing.catalog_item_id = int(cat.id)
    await db.commit()
    return {"ok": True, "object_key": key, "bytes": len(raw)}


@router.get("/{exam_id}/documents/external-booklet")
async def download_external_booklet(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    exam = await ensure_exam_access(exam_id, user, db)
    if exam.course_id is None and user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Kitabçaya «Sual kitabçaları» bölməsindən baxın")
    key = exam.external_booklet_object_key
    if not key:
        raise HTTPException(status_code=404, detail="Xarici kitabça PDF yüklənməyib")
    from app.services.storage import StorageService

    settings = get_settings()
    storage = StorageService()
    try:
        data = await asyncio.to_thread(storage.get_bytes, settings.minio_bucket_uploads, key)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=404, detail="PDF tapılmadı") from exc
    fn = f"imtahan-{exam_id}-kitabca-external.pdf"
    return StreamingResponse(
        BytesIO(data),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fn}"'},
    )


@router.delete("/{exam_id}/documents/external-booklet")
async def delete_external_booklet(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    exam = await ensure_exam_write(exam_id, user, db)
    assert_exam_content_editable(exam)
    key = exam.external_booklet_object_key
    if key:
        from app.services.storage import StorageService

        settings = get_settings()
        try:
            StorageService().delete_object(settings.minio_bucket_uploads, key)
        except Exception:  # noqa: BLE001
            pass
        from app.routers.course_booklets import invalidate_course_booklet_cache

        invalidate_course_booklet_cache(key)
    exam.external_booklet_object_key = None
    from app.services.booklet_catalog import unpublish_catalog_for_exam

    await unpublish_catalog_for_exam(db, exam)
    await db.commit()
    return {"ok": True}


def _questions_by_order(rows: list[Question]) -> dict[int, dict]:
    by_order: dict[int, dict] = {}
    for r in rows:
        by_order[int(r.order_index)] = {
            "order_index": int(r.order_index),
            "stem": r.stem or "",
            "qtype": r.qtype.value if hasattr(r.qtype, "value") else str(r.qtype),
            "options": dict(r.options) if isinstance(r.options, dict) else None,
        }
    return by_order


def _booklet_doc_params(exam: Exam, **kwargs: str | int | None) -> dict:
    gc = dict(exam.grading_config or {})
    bc = resolve_booklet_config(gc)
    policy = dict(exam.grading_policy or {})
    dur = kwargs.pop("duration_minutes", None)
    if dur is None and isinstance(policy.get("duration_minutes"), (int, float)):
        dur = int(policy["duration_minutes"])
    variant = str(kwargs.get("variant") or "A").upper()[:8]
    columns = kwargs.get("columns")
    try:
        columns_i = int(columns) if columns is not None else 1
    except (TypeError, ValueError):
        columns_i = 1
    columns_i = 2 if columns_i >= 2 else 1
    return {
        "exam_title": exam.title,
        "question_count": int(exam.question_count or 0),
        "options_per_question": int(exam.options_per_question or 4),
        "grading_config": gc,
        "cover_subtitle": str(kwargs.get("cover_subtitle") or exam.description or ""),
        "cover_line1": str(kwargs.get("cover_line1") or ""),
        "cover_line2": str(kwargs.get("cover_line2") or ""),
        "cover_institution": str(kwargs.get("cover_institution") or ""),
        "exam_code": str(kwargs.get("exam_code") or f"IMT-{exam.id}"),
        "exam_id": int(exam.id),
        "variant": variant,
        "scheduled_at": exam.scheduled_at,
        "venue": exam.venue or "",
        "city": exam.city or "",
        "duration_minutes": dur,
        "organiser": str(bc.get("organiser") or "Dövlət İmtahan Mərkəzi"),
        "sector": str(bc.get("sector") or ""),
        "exam_series": str(bc.get("exam_series") or ""),
        "columns": columns_i,
        "shuffle_questions": bool(kwargs.get("shuffle_questions", True)),
        "shuffle_choices": bool(kwargs.get("shuffle_choices", True)),
    }


@router.get("/{exam_id}/documents/question-booklet.html")
async def preview_question_booklet_html(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    cover_subtitle: str = Query("", max_length=400),
    cover_line1: str = Query("", max_length=400),
    cover_line2: str = Query("", max_length=400),
    cover_institution: str = Query("", max_length=400),
    exam_code: str = Query("", max_length=64),
    variant: str = Query("A", max_length=8),
    duration_minutes: int | None = Query(None, ge=1, le=600),
    columns: int = Query(1, ge=1, le=2),
    shuffle_questions: bool = Query(True),
    shuffle_choices: bool = Query(True),
):
    """Admin canlı preview — enterprise HTML (KaTeX + şəkil)."""
    exam = await ensure_exam_access(exam_id, user, db)
    qc = int(exam.question_count or 0)
    if qc < 1:
        raise HTTPException(status_code=400, detail="İmtahan üçün sual sayı sıfırdır")
    rows = (
        await db.scalars(select(Question).where(Question.exam_id == exam_id).order_by(Question.order_index.asc()))
    ).all()
    by_order = _questions_by_order(list(rows))
    params = _booklet_doc_params(
        exam,
        cover_subtitle=cover_subtitle,
        cover_line1=cover_line1,
        cover_line2=cover_line2,
        cover_institution=cover_institution,
        exam_code=exam_code,
        variant=variant,
        duration_minutes=duration_minutes,
        columns=columns,
        shuffle_questions=shuffle_questions,
        shuffle_choices=shuffle_choices,
    )
    html = build_booklet_html(**params, db_questions_by_order=by_order)
    return StreamingResponse(BytesIO(html.encode("utf-8")), media_type="text/html; charset=utf-8")


@router.get("/{exam_id}/documents/question-booklet")
async def download_question_booklet_full(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    cover_subtitle: str = Query("", max_length=400),
    cover_line1: str = Query("", max_length=400),
    cover_line2: str = Query("", max_length=400),
    cover_institution: str = Query("", max_length=400),
    exam_code: str = Query("", max_length=64),
    variant: str = Query("A", max_length=8),
    duration_minutes: int | None = Query(None, ge=1, le=600),
    columns: int = Query(1, ge=1, le=2),
    shuffle_questions: bool = Query(True),
    shuffle_choices: bool = Query(True),
    engine: str = Query("auto", pattern="^(auto|chromium|reportlab)$"),
):
    exam = await ensure_exam_access(exam_id, user, db)
    qc = int(exam.question_count or 0)
    if qc < 1:
        raise HTTPException(status_code=400, detail="İmtahan üçün sual sayı sıfırdır")
    rows = (
        await db.scalars(select(Question).where(Question.exam_id == exam_id).order_by(Question.order_index.asc()))
    ).all()
    by_order = _questions_by_order(list(rows))
    params = _booklet_doc_params(
        exam,
        cover_subtitle=cover_subtitle,
        cover_line1=cover_line1,
        cover_line2=cover_line2,
        cover_institution=cover_institution,
        exam_code=exam_code,
        variant=variant,
        duration_minutes=duration_minutes,
        columns=columns,
        shuffle_questions=shuffle_questions,
        shuffle_choices=shuffle_choices,
    )
    use_chromium = engine == "chromium" or (engine == "auto" and chromium_available())
    if use_chromium:
        try:
            pdf_bytes = await generate_enterprise_booklet_pdf(**params, db_questions_by_order=by_order)
        except BookletRenderError as exc:
            if engine == "chromium":
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            logo_reader = await load_header_logo_reader_for_exam(db, exam)
            pdf_bytes = generate_full_question_booklet_pdf(
                **{k: v for k, v in params.items() if k not in ("columns", "shuffle_questions", "shuffle_choices")},
                db_questions_by_order=by_order,
                logo_reader=logo_reader,
            )
    else:
        logo_reader = await load_header_logo_reader_for_exam(db, exam)
        pdf_bytes = generate_full_question_booklet_pdf(
            **{k: v for k, v in params.items() if k not in ("columns", "shuffle_questions", "shuffle_choices")},
            db_questions_by_order=by_order,
            logo_reader=logo_reader,
        )
    fn = f"imtahan-{exam_id}-v{variant.upper()}-sual-kitabcasi.pdf"
    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fn}"'},
    )


@router.get("/{exam_id}/documents/question-booklet.docx")
async def download_question_booklet_docx(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    cover_subtitle: str = Query("", max_length=400),
    cover_line1: str = Query("", max_length=400),
    cover_line2: str = Query("", max_length=400),
    cover_institution: str = Query("", max_length=400),
    exam_code: str = Query("", max_length=64),
    variant: str = Query("A", max_length=8),
    duration_minutes: int | None = Query(None, ge=1, le=600),
):
    exam = await ensure_exam_access(exam_id, user, db)
    qc = int(exam.question_count or 0)
    if qc < 1:
        raise HTTPException(status_code=400, detail="İmtahan üçün sual sayı sıfırdır")
    rows = (
        await db.scalars(select(Question).where(Question.exam_id == exam_id).order_by(Question.order_index.asc()))
    ).all()
    by_order = _questions_by_order(list(rows))
    params = _booklet_doc_params(
        exam,
        cover_subtitle=cover_subtitle,
        cover_line1=cover_line1,
        cover_line2=cover_line2,
        cover_institution=cover_institution,
        exam_code=exam_code,
        variant=variant,
        duration_minutes=duration_minutes,
    )
    docx_keys = (
        "exam_title",
        "question_count",
        "options_per_question",
        "grading_config",
        "cover_subtitle",
        "cover_line1",
        "cover_line2",
        "cover_institution",
        "exam_code",
        "exam_id",
        "variant",
        "scheduled_at",
        "venue",
        "city",
        "duration_minutes",
        "organiser",
        "sector",
        "exam_series",
    )
    docx_bytes = generate_question_booklet_docx(
        **{key: params[key] for key in docx_keys},
        db_questions_by_order=by_order,
    )
    fn = f"imtahan-{exam_id}-v{variant.upper()}-sual-kitabcasi.docx"
    return StreamingResponse(
        BytesIO(docx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{fn}"'},
    )


@router.put("/{exam_id}", response_model=ExamOut)
async def update_exam(
    exam_id: int, payload: ExamUpdate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    row = await ensure_exam_write(exam_id, user, db)
    assert_exam_content_editable(row)
    data = payload.model_dump(exclude_unset=True)
    if "content_mode" in data and data["content_mode"] is not None:
        cm = str(data["content_mode"]).strip().lower()
        if cm not in ("questions", "answer_key_only"):
            raise HTTPException(status_code=400, detail="content_mode: questions | answer_key_only")
        data["content_mode"] = cm
    if "scheduled_at" in data:
        data["scheduled_at"] = as_utc_naive(data["scheduled_at"])
    if "ends_at" in data:
        data["ends_at"] = as_utc_naive(data["ends_at"])
    if "results_published_at" in data:
        data["results_published_at"] = as_utc_naive(data["results_published_at"])
    if "exam_category" in data and data["exam_category"] is not None:
        data["exam_category"] = await normalize_exam_category(db, data["exam_category"])
    sched = data["scheduled_at"] if "scheduled_at" in data else row.scheduled_at
    ends = data["ends_at"] if "ends_at" in data else row.ends_at
    mode = (data.get("delivery_mode") if "delivery_mode" in data else row.delivery_mode) or "in_person"
    mode = str(mode).strip().lower()
    assert_staff_exam_mode(user, mode)
    if data.get("content_mode") == "answer_key_only" and mode in ("online", "hybrid"):
        raise HTTPException(
            status_code=400,
            detail="Onlayn imtahanda yalnız cavab açarı rejimi uyğun deyil",
        )
    tm = (
        data["timing_mode"]
        if "timing_mode" in data
        else getattr(row, "timing_mode", "sync")
    ) or "sync"
    tm = str(tm).strip().lower()
    # Artıq başlamış imtahanda başlama vaxtını keçmişdə saxlamağa icazə
    existing_start = row.scheduled_at
    allow_past = bool(
        existing_start is not None and existing_start < utc_now_naive() - PAST_GRACE
    )
    _validate_exam_window(
        sched,
        ends,
        delivery_mode=mode,
        timing_mode=tm,
        allow_past_start=allow_past,
    )
    if "resale_enabled" in data and row.course_id is not None:
        raise HTTPException(status_code=400, detail="Kurs imtahanında bilet satışı flag-i yalnız platform imtahanları üçündür")
    if "resale_enabled" in data and user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Yalnız administrator bilet satışını idarə edə bilər")
    # Rəsmi qiymət qoyulanda satış avtomatik açılsın (admin kill-switch ayrıca söndürə bilər)
    if (
        row.course_id is None
        and user.role == UserRole.ADMIN
        and "list_price_amount" in data
        and float(data.get("list_price_amount") or 0) > 0
        and "resale_enabled" not in data
    ):
        data["resale_enabled"] = True
    dur = data["duration_minutes"] if "duration_minutes" in data else row.duration_minutes
    if mode in ("online", "hybrid"):
        if dur is None or int(dur) < 1:
            raise HTTPException(status_code=400, detail="Onlayn imtahan üçün müddət (dəqiqə) mütləqdir")
    _validate_online_rules(
        mode=mode,
        timing_mode=tm,
        navigation_mode=data["navigation_mode"]
        if "navigation_mode" in data
        else getattr(row, "navigation_mode", "free"),
        results_policy=data["results_policy"]
        if "results_policy" in data
        else getattr(row, "results_policy", "immediate"),
        max_attempts=data["max_attempts"] if "max_attempts" in data else getattr(row, "max_attempts", 1),
        question_pool_size=data["question_pool_size"]
        if "question_pool_size" in data
        else getattr(row, "question_pool_size", None),
        question_count=data["question_count"] if "question_count" in data else row.question_count,
        duration_minutes=dur,
    )
    if mode == "online" and "answer_sheet_preset_id" not in data:
        data["answer_sheet_preset_id"] = None
    if mode == "online" and "stock_sheet_id" not in data:
        data["stock_sheet_id"] = None
    if "answer_sheet_preset_id" in data:
        preset_id = None if mode == "online" else data["answer_sheet_preset_id"]
        data["answer_sheet_preset_id"] = preset_id
        await validate_exam_preset_assignment(
            db, course_id=row.course_id, preset_id=preset_id
        )
    if "stock_sheet_id" in data:
        stock_id = None if mode == "online" else data["stock_sheet_id"]
        data["stock_sheet_id"] = stock_id
    new_qc = int(data["question_count"]) if "question_count" in data else int(row.question_count or 0)
    if "grading_config" in data and data["grading_config"] is not None:
        incoming = dict(data["grading_config"])
        previous = dict(row.grading_config or {}) if isinstance(row.grading_config, dict) else {}
        client_runs = incoming.get("kind_runs") if isinstance(incoming.get("kind_runs"), list) else None
        merged_input = {**previous, **incoming}
        if client_runs is not None:
            merged_input["booklet_sections"] = previous.get("booklet_sections")
            merged_input["kind_runs"] = previous.get("kind_runs")
        merged, question_map = realign_grading_blocks(previous, merged_input)
        if client_runs is not None:
            try:
                merged = apply_kind_runs(merged, client_runs)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        data["grading_config"] = merged
        validate_grading_config(merged, new_qc)
        if question_map:
            await remap_exam_questions(db, exam_id, question_map)
        if question_map or client_runs is not None:
            await sync_exam_sheet_templates(db, exam_id, merged)
            await sync_question_types(db, exam_id, merged)
    old_qc = int(row.question_count or 0)
    answer_key_cleared = False
    if "question_count" in data and int(data["question_count"]) != old_qc:
        ak_primary = int(
            await db.scalar(
                select(func.count())
                .select_from(AnswerKey)
                .where(
                    AnswerKey.exam_id == exam_id,
                    AnswerKey.variant == "A",
                    AnswerKey.block_scope == "",
                )
            )
            or 0
        )
        if ak_primary == 0:
            ak_primary = int(
                await db.scalar(
                    select(func.count())
                    .select_from(AnswerKey)
                    .where(
                        AnswerKey.exam_id == exam_id,
                        AnswerKey.variant == "A",
                        AnswerKey.block_scope == "I-RK",
                    )
                )
                or 0
            )
        ak_total = int(
            await db.scalar(select(func.count()).select_from(AnswerKey).where(AnswerKey.exam_id == exam_id)) or 0
        )
        if ak_total > 0 and ak_primary != new_qc:
            await db.execute(delete(AnswerKey).where(AnswerKey.exam_id == exam_id))
            answer_key_cleared = True
    if "timing_mode" in data and data["timing_mode"] is not None:
        data["timing_mode"] = str(data["timing_mode"]).strip().lower()
    if "navigation_mode" in data and data["navigation_mode"] is not None:
        data["navigation_mode"] = str(data["navigation_mode"]).strip().lower()
    if "results_policy" in data and data["results_policy"] is not None:
        data["results_policy"] = str(data["results_policy"]).strip().lower()
    stale_fields = {"question_count", "options_per_question", "columns_count", "grading_config"}
    should_mark_stale = bool(stale_fields.intersection(data.keys()))
    for key, value in data.items():
        setattr(row, key, value)
    if "stock_sheet_id" in data:
        await validate_exam_stock_assignment(db, exam=row, stock_id=row.stock_sheet_id)
    if should_mark_stale:
        await mark_exam_omr_templates_stale(db, exam_id)
    await db.commit()
    await db.refresh(row)
    out = _exam_out(row)
    if answer_key_cleared:
        note = " [Cavab açarı sual sayı dəyişdiyi üçün silindi]"
        return out.model_copy(update={"description": (out.description or "") + note})
    return out


@router.delete("/{exam_id}")
async def delete_exam(exam_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    await ensure_exam_write(exam_id, user, db)
    try:
        await purge_exams(db, [exam_id])
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        detail = await delete_block_reason(db, [exam_id], "İmtahan silinə bilmədi — əlaqəli qeydlər qalıb.")
        raise HTTPException(status_code=409, detail=detail) from exc
    return {"message": "Deleted"}


@router.post("/{exam_id}/answer-key", response_model=dict)
async def save_answer_key(
    exam_id: int,
    payload: list[AnswerKeyItem],
    variant: str = Query("A", max_length=8, description="Kitabça variantı A–D"),
    block_scope: str = Query("", max_length=16, description="BLOK qrupu: I-RK, II, ..."),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_exam_write(exam_id, user, db)
    if user.role == UserRole.OPERATOR:
        raise HTTPException(status_code=403, detail="Forbidden")
    exam_row = await db.get(Exam, exam_id)
    if exam_row is None:
        raise HTTPException(status_code=404, detail="Exam not found")
    assert_exam_content_editable(exam_row)
    from app.services.blok_answer_scope import require_scope_for_exam

    scope_u = require_scope_for_exam(exam_row, block_scope)
    expected = int(exam_row.question_count or 0)
    if expected < 1:
        raise HTTPException(status_code=400, detail="İmtahan üçün sual sayı təyin edilməyib")
    if len(payload) != expected:
        raise HTTPException(
            status_code=400,
            detail=f"Cavab açarı uzunluğu ({len(payload)}) imtahanın sual sayına ({expected}) bərabər olmalıdır",
        )
    variant_u = (variant or "A").strip().upper()[:8] or "A"
    opts = int(exam_row.options_per_question or 4)
    q_rows = (
        await db.scalars(
            select(Question).where(Question.exam_id == exam_id).order_by(Question.order_index.asc())
        )
    ).all()
    by_order: dict[int, Question] = {int(q.order_index): q for q in q_rows}

    from app.services.answer_key_validation import open_kind_map_for_exam

    open_kind_by_qn = await open_kind_map_for_exam(db, exam_row)

    seen_q: set[int] = set()
    normalized: list[tuple[int, str, float, list[str] | None, float | None]] = []
    for item in payload:
        qn = int(item.question_number)
        if qn < 1 or qn > expected:
            raise HTTPException(
                status_code=400,
                detail=f"Sual nömrəsi 1–{expected} aralığında olmalıdır (alınan: {qn})",
            )
        if qn in seen_q:
            raise HTTPException(status_code=400, detail=f"Təkrarlanan sual nömrəsi: {qn}")
        seen_q.add(qn)
        ca = validate_answer_key_item(
            question_number=qn,
            correct_answer=str(item.correct_answer or ""),
            points=float(item.points),
            question=by_order.get(qn),
            options_per_question=opts,
            open_kind=open_kind_by_qn.get(qn),
        )
        accepted = None
        if item.accepted_answers:
            accepted = [str(a).strip()[:20_000] for a in item.accepted_answers if str(a).strip()]
            if not accepted:
                accepted = None
        tol = float(item.tolerance) if item.tolerance is not None else None
        normalized.append((qn, ca, float(item.points), accepted, tol))
    pts_map = points_map_from_grading_policy(
        dict(exam_row.grading_policy or {}),
        expected,
    )
    await db.execute(
        delete(AnswerKey).where(
            AnswerKey.exam_id == exam_id,
            AnswerKey.variant == variant_u,
            AnswerKey.block_scope == scope_u,
        )
    )
    for qn, ca, pts, accepted, tol in normalized:
        q_row = by_order.get(qn)
        final_pts = float(pts_map[qn]) if pts_map and qn in pts_map else pts
        db.add(
            AnswerKey(
                exam_id=exam_id,
                question_id=q_row.id if q_row is not None else None,
                question_number=qn,
                variant=variant_u,
                block_scope=scope_u,
                correct_answer=ca,
                points=final_pts,
                accepted_answers=accepted,
                tolerance=tol,
            )
        )
        qtype_val = ""
        if q_row is not None and q_row.qtype is not None:
            qtype_val = q_row.qtype.value if hasattr(q_row.qtype, "value") else str(q_row.qtype)
        is_essay = (open_kind_by_qn.get(qn) or "").strip().lower() == "essay" or qtype_val.lower() == "essay"
        if q_row is not None and is_essay and not scope_u:
            from app.services.essay_ai_grading import best_model_answer

            full_model = best_model_answer(accepted or [], ca)
            opts_now = dict(q_row.options) if isinstance(q_row.options, dict) else {}
            if full_model:
                opts_now["model_answer"] = full_model[:50_000]
            else:
                opts_now.pop("model_answer", None)
            q_row.options = opts_now
    await db.commit()
    return {"message": "Saved", "count": len(payload), "variant": variant_u, "block_scope": scope_u}


@router.get("/{exam_id}/answer-key", response_model=list[AnswerKeyItem])
async def get_answer_key(
    exam_id: int,
    variant: str = Query("A", max_length=8, description="Kitabça variantı A–D"),
    block_scope: str = Query("", max_length=16, description="BLOK qrupu: I-RK, II, ..."),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # Write-level access; operators must not read answer keys
    await ensure_exam_write(exam_id, user, db)
    if user.role == UserRole.OPERATOR:
        raise HTTPException(status_code=403, detail="Forbidden")
    exam_row = await db.get(Exam, exam_id)
    if exam_row is None:
        raise HTTPException(status_code=404, detail="Exam not found")
    from app.services.blok_answer_scope import exam_uses_blok_scopes, normalize_block_scope

    variant_u = (variant or "A").strip().upper()[:8] or "A"
    scope_u = normalize_block_scope(block_scope) if exam_uses_blok_scopes(exam_row) else ""
    if exam_uses_blok_scopes(exam_row) and not scope_u:
        scope_u = "I-RK"
    rows = (
        await db.scalars(
            select(AnswerKey)
            .where(
                AnswerKey.exam_id == exam_id,
                AnswerKey.variant == variant_u,
                AnswerKey.block_scope == scope_u,
            )
            .order_by(AnswerKey.question_number)
        )
    ).all()
    # Köhnə tək siyahı: qrup açarı hələ yazılmayıbsa boş scope göstərilir.
    if not rows and scope_u:
        rows = (
            await db.scalars(
                select(AnswerKey)
                .where(
                    AnswerKey.exam_id == exam_id,
                    AnswerKey.variant == variant_u,
                    AnswerKey.block_scope == "",
                )
                .order_by(AnswerKey.question_number)
            )
        ).all()
    return [
        AnswerKeyItem(
            question_number=r.question_number,
            correct_answer=r.correct_answer,
            points=r.points,
            accepted_answers=r.accepted_answers,
            tolerance=r.tolerance,
            variant=getattr(r, "variant", None) or variant_u,
            block_scope=getattr(r, "block_scope", None) or "",
        )
        for r in rows
    ]


@router.get("/{exam_id}/answer-key/template.xlsx")
async def download_answer_key_template(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_exam_write(exam_id, user, db)
    if user.role == UserRole.OPERATOR:
        raise HTTPException(status_code=403, detail="Forbidden")
    exam = await db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found")
    from app.services.exam_readiness import exam_booklet_variants

    variants = exam_booklet_variants(exam) or ["A"]
    # Seçilmiş kitabça variantlarının hamısı Excel-ə düşür (1 → yalnız A, 4 → A–D)
    ako = (getattr(exam, "content_mode", None) or "questions") == "answer_key_only"
    tpl_variants = list(variants) if ako else [variants[0]]
    qc = int(exam.question_count or 10)
    pts_map = points_map_from_grading_policy(dict(exam.grading_policy or {}), qc)
    from app.services.blok_answer_scope import BLOK_ANSWER_SCOPES, exam_uses_blok_scopes

    scopes = [code for code, _label in BLOK_ANSWER_SCOPES] if exam_uses_blok_scopes(exam) else None
    data = build_single_template(
        question_count=qc,
        variants=tpl_variants,
        points_by_q=pts_map,
        block_scopes=scopes,
    )
    return StreamingResponse(
        iter([data]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="cavab-acari-{exam_id}.xlsx"'},
    )


@router.post("/{exam_id}/answer-key/import")
async def import_answer_key_excel(
    exam_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_exam_write(exam_id, user, db)
    if user.role == UserRole.OPERATOR:
        raise HTTPException(status_code=403, detail="Forbidden")
    exam = await db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found")
    assert_exam_content_editable(exam)
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Fayl boşdur")
    rows = parse_single_workbook(raw)
    result = await apply_rows_to_exam(db, exam, rows)

    # İmtahan şablonu (DİM) xal cədvəlini cavab açarına yaz
    pts_map = points_map_from_grading_policy(
        dict(exam.grading_policy or {}),
        int(exam.question_count or 0),
    )
    points_updated = 0
    if pts_map:
        ak_rows = list(
            (
                await db.scalars(select(AnswerKey).where(AnswerKey.exam_id == exam.id))
            ).all()
        )
        points_updated = apply_policy_answer_key_points(ak_rows, pts_map)

    from app.services.exam_readiness import answer_key_completeness

    ako = (getattr(exam, "content_mode", None) or "questions") == "answer_key_only"
    is_online = (getattr(exam, "delivery_mode", None) or "").lower() == "online"
    complete, total, detail = await answer_key_completeness(
        db, exam, answer_key_only=ako, is_online=is_online
    )

    await db.commit()
    return {
        "message": "Imported",
        **result,
        "points_updated": points_updated,
        "answer_key_complete": complete,
        "answer_key_detail": detail,
        "answer_key_rows": total,
    }
