"""Online imtahan — şagird cəhdi və admin açıq sual qiymətləndirməsi."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import ensure_exam_access, ensure_exam_write, get_current_user, require_roles
from app.models.entities import (
    AnswerKey,
    Exam,
    ExamAttempt,
    ExamAttemptStatus,
    OnlineEnrollmentStatus,
    OnlineEssayGrade,
    OnlineExamEnrollment,
    PaymentIntent,
    Question,
    QuestionType,
    User,
    UserRole,
)
from app.schemas.online_exams import (
    AdminAttemptDetailOut,
    AdminAttemptListItem,
    GradeEssayIn,
    HeartbeatIn,
    OnlineAccessOut,
    OnlineAttemptOut,
    OnlineCheckoutOut,
    OnlineQuestionOut,
    SaveAnswersIn,
    SubmitOut,
)
from app.services.course_wallet import amount_to_cents
from app.services.exam_score_rules.common import multi_select_questions
from app.services.online_exam import (
    append_proctor_event,
    attempt_is_open,
    attempts_summary,
    build_attempt_layout,
    compute_deadline,
    ensure_entitled,
    ensure_free_enrollment,
    exam_is_free,
    get_attempt_for_user,
    is_online_exam,
    leave_limit_exceeded,
    list_attempts_for_user,
    navigation_mode,
    online_cohort_for_attempt,
    online_gradable_ready,
    public_question_payload,
    results_policy,
    results_visible_db,
    score_attempt,
    window_phase,
)

router = APIRouter(tags=["online-exams"])


async def _require_student(user: User) -> None:
    if user.role != UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Yalnız şagirdlər üçün")
    if user.linked_student_id is None:
        raise HTTPException(status_code=400, detail="Şagird profili bağlı deyil")


async def _load_online_exam(db: AsyncSession, exam_id: int) -> Exam:
    exam = await db.get(Exam, exam_id)
    if exam is None or not exam.is_active:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")
    if not is_online_exam(exam):
        raise HTTPException(status_code=400, detail="Bu imtahan onlayn rejimdə deyil")
    return exam


def _seconds_remaining(deadline: datetime, now: datetime) -> int:
    return max(0, int((deadline - now).total_seconds()))


async def _ticket_min(db: AsyncSession, exam_id: int) -> float | None:
    from app.models.entities import ExamTicket

    rows = (
        await db.scalars(
            select(ExamTicket).where(ExamTicket.exam_id == exam_id, ExamTicket.is_active.is_(True))
        )
    ).all()
    if not rows:
        return None
    return min(float(t.price_amount or 0) for t in rows)


@router.get("/api/student/online-exams/{exam_id}/access", response_model=OnlineAccessOut)
async def online_exam_access(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_student(user)
    exam = await _load_online_exam(db, exam_id)
    now = datetime.utcnow()
    phase = window_phase(exam, now)
    tmin = await _ticket_min(db, exam.id)
    free = exam_is_free(exam, tmin)
    list_price = float(exam.list_price_amount or 0)
    has_paid_tickets = tmin is not None and tmin > 0
    if list_price > 0:
        payment_path = "list_price"
        price = list_price
    elif has_paid_tickets:
        payment_path = "ticket"
        price = float(tmin or 0)
    else:
        payment_path = "free"
        price = 0.0

    entitled = False
    reason: str | None = None
    try:
        await ensure_entitled(db, exam, user)
        entitled = True
    except PermissionError as exc:
        entitled = False
        reason = str(exc)

    all_attempts = await list_attempts_for_user(db, exam.id, user.id)
    attempt = await get_attempt_for_user(db, exam.id, user.id)
    # auto-close expired
    if attempt and attempt.status == ExamAttemptStatus.IN_PROGRESS and now > attempt.deadline_at:
        await score_attempt(db, attempt, exam)
        attempt.status = ExamAttemptStatus.AUTO_SUBMITTED
        attempt.submitted_at = now
        attempt.close_reason = attempt.close_reason or "timeout"
        await db.commit()
        await db.refresh(attempt)
        all_attempts = await list_attempts_for_user(db, exam.id, user.id)
        attempt = await get_attempt_for_user(db, exam.id, user.id)

    used, left, can_start_new = attempts_summary(exam, all_attempts)
    can_resume = bool(
        entitled
        and attempt is not None
        and attempt.status == ExamAttemptStatus.IN_PROGRESS
        and now <= attempt.deadline_at
    )
    done_attempt = None
    for a in reversed(all_attempts):
        if a.status in (ExamAttemptStatus.SUBMITTED, ExamAttemptStatus.AUTO_SUBMITTED):
            done_attempt = a
            break
    results_ok = bool(done_attempt and await results_visible_db(db, exam, done_attempt, now))
    can_view = bool(done_attempt is not None and results_ok)

    from sqlalchemy import func

    qcount = int(
        await db.scalar(select(func.count()).select_from(Question).where(Question.exam_id == exam.id)) or 0
    )
    qrows = (
        await db.scalars(select(Question).where(Question.exam_id == exam.id).order_by(Question.order_index))
    ).all()
    keys = (
        await db.scalars(select(AnswerKey).where(AnswerKey.exam_id == exam.id, AnswerKey.variant == "A"))
    ).all()
    if not keys:
        keys = (await db.scalars(select(AnswerKey).where(AnswerKey.exam_id == exam.id))).all()
    ready_ok, ready_msg = online_gradable_ready(list(qrows), list(keys))

    can_start = bool(entitled and phase == "open" and can_start_new and qcount > 0 and ready_ok)

    return OnlineAccessOut(
        exam_id=exam.id,
        title=exam.title,
        description=exam.description,
        delivery_mode=exam.delivery_mode,
        is_free=free,
        price_amount=price,
        currency=exam.list_price_currency or "AZN",
        scheduled_at=exam.scheduled_at,
        ends_at=exam.ends_at,
        duration_minutes=exam.duration_minutes,
        max_leave_count=exam.max_leave_count,
        timing_mode=(getattr(exam, "timing_mode", None) or "sync"),
        max_attempts=max(1, int(getattr(exam, "max_attempts", None) or 1)),
        attempts_used=used,
        attempts_left=left,
        navigation_mode=navigation_mode(exam),
        results_policy=results_policy(exam),
        results_available=results_ok,
        shuffle_questions=bool(getattr(exam, "shuffle_questions", False)),
        shuffle_options=bool(getattr(exam, "shuffle_options", False)),
        question_pool_size=getattr(exam, "question_pool_size", None),
        server_now=now,
        window_phase=phase,
        entitled=entitled,
        entitlement_reason=reason,
        payment_path=payment_path,
        has_paid_tickets=has_paid_tickets,
        attempt_id=attempt.id if attempt else None,
        attempt_status=attempt.status.value if attempt else None,
        attempt_no=int(attempt.attempt_no) if attempt else None,
        question_count=qcount,
        can_start=can_start,
        can_resume=can_resume,
        can_view_result=can_view,
        ready_for_start=ready_ok,
        ready_message=ready_msg,
    )


@router.post("/api/student/online-exams/{exam_id}/enroll", response_model=OnlineCheckoutOut)
async def online_exam_enroll(
    exam_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Ödənişsiz — dərhal confirmed; ödənişli — checkout URL."""
    await _require_student(user)
    exam = await _load_online_exam(db, exam_id)
    tmin = await _ticket_min(db, exam.id)
    free = exam_is_free(exam, tmin)
    list_price = float(exam.list_price_amount or 0)

    existing = await db.scalar(
        select(OnlineExamEnrollment).where(
            OnlineExamEnrollment.exam_id == exam.id,
            OnlineExamEnrollment.user_id == user.id,
        )
    )
    now = datetime.utcnow()
    if free:
        enr = await ensure_free_enrollment(db, exam, user)
        await db.commit()
        return OnlineCheckoutOut(
            enrollment_id=enr.id if enr else (existing.id if existing else 0),
            status="confirmed",
            is_free=True,
        )

    if list_price <= 0:
        raise HTTPException(
            status_code=400,
            detail="Bu imtahan bilet ilə ödənilir — kataloqdan bilet alın",
        )

    if existing and existing.status == OnlineEnrollmentStatus.CONFIRMED:
        return OnlineCheckoutOut(
            enrollment_id=existing.id,
            status="confirmed",
            is_free=False,
        )

    from app.config import get_settings
    from app.payments.registry import get_active_driver
    from app.payments.settings_store import get_active_driver_name
    from app.services.public_app_url import resolve_public_app_base

    if existing is None:
        existing = OnlineExamEnrollment(
            exam_id=exam.id,
            user_id=user.id,
            student_id=user.linked_student_id,
            status=OnlineEnrollmentStatus.PENDING,
            amount_cents=amount_to_cents(list_price),
            currency=exam.list_price_currency or "AZN",
            created_at=now,
        )
        db.add(existing)
        await db.flush()

    intent = PaymentIntent(
        public_id=str(uuid4()),
        purpose="online_exam",
        amount_cents=amount_to_cents(list_price),
        currency=exam.list_price_currency or "AZN",
        status="pending",
        driver=await get_active_driver_name(db),
        course_id=exam.course_id,
        buyer_email=user.email,
        meta={
            "exam_id": exam.id,
            "enrollment_id": existing.id,
            "user_id": user.id,
            "student_id": user.linked_student_id,
        },
        created_at=now,
    )
    db.add(intent)
    await db.flush()
    existing.payment_intent_id = intent.id
    existing.amount_cents = intent.amount_cents

    cfg = get_settings()
    scheme = (cfg.mobile_app_scheme or "imtahansistemi").strip() or "imtahansistemi"
    return_url = f"{scheme}://payments/return?paid=1&intent={intent.public_id}&exam={exam.id}"
    cancel_url = f"{scheme}://payments/return?paid=0&intent={intent.public_id}&exam={exam.id}"
    try:
        # Web fallback absolute URLs when scheme deep-link not preferred by driver
        base = resolve_public_app_base(request)
        web_return = f"{base}/payments/return?paid=1&intent={intent.public_id}&exam={exam.id}"
        web_cancel = f"{base}/payments/return?paid=0&intent={intent.public_id}&exam={exam.id}"
        # Prefer https return for PSP; app still deep-links via intent poll
        return_url, cancel_url = web_return, web_cancel
    except HTTPException:
        pass

    driver = await get_active_driver(db)
    if driver.name == "offline":
        raise HTTPException(
            status_code=400,
            detail="Offline rejimdə online ödəniş yoxdur. Admin-də ödəniş driver seçin.",
        )
    session = await driver.create_checkout(intent, return_url=return_url, cancel_url=cancel_url)
    intent.driver = driver.name
    intent.external_id = session.external_id
    intent.checkout_url = session.checkout_url
    intent.status = "redirected"
    intent.updated_at = now
    await db.commit()
    return OnlineCheckoutOut(
        enrollment_id=existing.id,
        status="pending",
        checkout_url=session.checkout_url,
        intent_public_id=intent.public_id,
        driver=driver.name,
        is_free=False,
    )


@router.post("/api/student/online-exams/{exam_id}/start", response_model=OnlineAttemptOut)
async def start_online_exam(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_student(user)
    exam = await _load_online_exam(db, exam_id)
    now = datetime.utcnow()
    phase = window_phase(exam, now)
    if phase == "before":
        raise HTTPException(status_code=400, detail="İmtahan hələ başlamayıb")
    if phase == "after":
        raise HTTPException(status_code=400, detail="İmtahan vaxtı bitib")

    try:
        await ensure_entitled(db, exam, user)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    all_attempts = await list_attempts_for_user(db, exam.id, user.id)
    existing = await get_attempt_for_user(db, exam.id, user.id)
    if existing:
        if existing.status == ExamAttemptStatus.IN_PROGRESS and now > existing.deadline_at:
            await score_attempt(db, existing, exam)
            existing.status = ExamAttemptStatus.AUTO_SUBMITTED
            existing.submitted_at = now
            existing.close_reason = existing.close_reason or "timeout"
            await db.commit()
            all_attempts = await list_attempts_for_user(db, exam.id, user.id)
        elif existing.status == ExamAttemptStatus.IN_PROGRESS:
            return await _attempt_payload(db, existing, exam, include_questions=True, show_results=False)

    used, left, can_start_new = attempts_summary(exam, all_attempts)
    if not can_start_new or left <= 0:
        raise HTTPException(status_code=400, detail="Bu imtahana artıq cəhd etmisiniz")

    qrows = (
        await db.scalars(select(Question).where(Question.exam_id == exam.id).order_by(Question.order_index))
    ).all()
    if not qrows:
        raise HTTPException(status_code=400, detail="İmtahanda sual yoxdur")
    keys = (
        await db.scalars(select(AnswerKey).where(AnswerKey.exam_id == exam.id, AnswerKey.variant == "A"))
    ).all()
    if not keys:
        keys = (await db.scalars(select(AnswerKey).where(AnswerKey.exam_id == exam.id))).all()
    ready_ok, ready_msg = online_gradable_ready(list(qrows), list(keys))
    if not ready_ok:
        raise HTTPException(status_code=400, detail=ready_msg or "İmtahanı başlatmaq üçün hazır deyil")

    attempt_no = used + 1
    timing = (getattr(exam, "timing_mode", None) or "sync").strip().lower()
    if timing == "flexible":
        deadline = compute_deadline(exam, started_at=now)
    else:
        deadline = compute_deadline(exam, started_at=exam.scheduled_at or now)
    if now >= deadline:
        raise HTTPException(status_code=400, detail="İmtahan vaxtı bitib")

    seed = f"{exam.id}:{user.id}:{attempt_no}"
    q_order, opt_order = build_attempt_layout(exam, list(qrows), seed)

    attempt = ExamAttempt(
        exam_id=exam.id,
        user_id=user.id,
        student_id=user.linked_student_id,
        attempt_no=attempt_no,
        status=ExamAttemptStatus.IN_PROGRESS,
        started_at=now,
        deadline_at=deadline,
        question_order=q_order,
        option_order=opt_order,
        answers={},
        proctor_events=[{"event": "started", "at": now.isoformat() + "Z"}],
        leave_count=0,
        leave_seconds_total=0,
        score_breakdown={},
        created_at=now,
    )
    db.add(attempt)
    await db.commit()
    await db.refresh(attempt)
    return await _attempt_payload(db, attempt, exam, include_questions=True, show_results=False)


async def _attempt_payload(
    db: AsyncSession,
    attempt: ExamAttempt,
    exam: Exam,
    *,
    include_questions: bool,
    show_results: bool | None = None,
) -> OnlineAttemptOut:
    now = datetime.utcnow()
    if show_results is None:
        done = attempt.status in (ExamAttemptStatus.SUBMITTED, ExamAttemptStatus.AUTO_SUBMITTED)
        show_results = bool(done and await results_visible_db(db, exam, attempt, now))
    elif show_results:
        show_results = await results_visible_db(db, exam, attempt, now)

    # Köhnə cəhdlər / yarımçıq breakdown — şagird hesabatı üçün yenidən hesabla
    if show_results:
        bd = attempt.score_breakdown if isinstance(attempt.score_breakdown, dict) else {}
        if "summary" not in bd:
            await score_attempt(db, attempt, exam)
            await db.commit()
            await db.refresh(attempt)

    questions: list[OnlineQuestionOut] = []
    if include_questions:
        qrows = (
            await db.scalars(
                select(Question).where(Question.exam_id == exam.id).order_by(Question.order_index)
            )
        ).all()
        by_id = {q.id: q for q in qrows}
        order = list(attempt.question_order or [])
        if order:
            ordered = [by_id[qid] for qid in order if qid in by_id]
        else:
            ordered = list(qrows)
        opt_map = dict(attempt.option_order or {})
        multi_q = multi_select_questions(exam.grading_config)
        for i, q in enumerate(ordered):
            opt_order = opt_map.get(str(q.id))
            if not isinstance(opt_order, list):
                opt_order = None
            payload = public_question_payload(q, option_order=opt_order, display_no=i + 1, multi_q=multi_q)
            questions.append(OnlineQuestionOut(**payload))

    flat: dict = {}
    for k, v in (attempt.answers or {}).items():
        if isinstance(v, dict):
            flat[str(k)] = v.get("value")
        else:
            flat[str(k)] = v

    breakdown: dict = {}
    review_questions: list = []
    if show_results:
        breakdown = dict(attempt.score_breakdown or {})
        cohort = await online_cohort_for_attempt(db, exam, attempt)
        if cohort:
            breakdown["cohort"] = cohort
        from app.schemas.online_exams import OnlineReviewQuestionOut
        from app.services.answer_review import enrich_online_question_review

        by_q = breakdown.get("by_question") if isinstance(breakdown.get("by_question"), dict) else {}
        qrows = (
            await db.scalars(
                select(Question).where(Question.exam_id == exam.id).order_by(Question.order_index)
            )
        ).all()
        by_id = {q.id: q for q in qrows}
        order = list(attempt.question_order or [])
        ordered = [by_id[qid] for qid in order if qid in by_id] if order else list(qrows)
        opt_map = dict(attempt.option_order or {})
        for i, q in enumerate(ordered):
            opt_order = opt_map.get(str(q.id))
            if not isinstance(opt_order, list):
                opt_order = None
            row = by_q.get(str(q.id)) if isinstance(by_q.get(str(q.id)), dict) else {}
            if not row:
                row = {"display_no": i + 1}
            else:
                row = {**row, "display_no": row.get("display_no") or i + 1}
            review_questions.append(
                OnlineReviewQuestionOut(**enrich_online_question_review(q, row, option_order=opt_order))
            )

    return OnlineAttemptOut(
        id=attempt.id,
        exam_id=attempt.exam_id,
        attempt_no=int(getattr(attempt, "attempt_no", None) or 1),
        status=attempt.status.value,
        started_at=attempt.started_at,
        deadline_at=attempt.deadline_at,
        submitted_at=attempt.submitted_at,
        server_now=now,
        seconds_remaining=_seconds_remaining(attempt.deadline_at, now),
        leave_count=int(attempt.leave_count or 0),
        leave_seconds_total=int(attempt.leave_seconds_total or 0),
        max_leave_count=exam.max_leave_count,
        navigation_mode=navigation_mode(exam),
        close_reason=attempt.close_reason,
        answers=flat,
        questions=questions,
        review_questions=review_questions,
        score=attempt.score if show_results else None,
        max_score=attempt.max_score if show_results else None,
        score_breakdown=breakdown,
        show_results=bool(show_results),
    )


@router.get("/api/student/online-exams/attempts/{attempt_id}", response_model=OnlineAttemptOut)
async def get_online_attempt(
    attempt_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_student(user)
    attempt = await db.get(ExamAttempt, attempt_id)
    if attempt is None or attempt.user_id != user.id:
        raise HTTPException(status_code=404, detail="Cəhd tapılmadı")
    exam = await db.get(Exam, attempt.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")

    now = datetime.utcnow()
    if attempt.status == ExamAttemptStatus.IN_PROGRESS and now > attempt.deadline_at:
        await score_attempt(db, attempt, exam)
        attempt.status = ExamAttemptStatus.AUTO_SUBMITTED
        attempt.submitted_at = now
        attempt.close_reason = attempt.close_reason or "timeout"
        await db.commit()
        await db.refresh(attempt)

    done = attempt.status in (ExamAttemptStatus.SUBMITTED, ExamAttemptStatus.AUTO_SUBMITTED)
    return await _attempt_payload(
        db,
        attempt,
        exam,
        include_questions=True,
        show_results=done,
    )


@router.put("/api/student/online-exams/attempts/{attempt_id}/answers", response_model=dict)
async def save_answers(
    attempt_id: int,
    payload: SaveAnswersIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_student(user)
    attempt = await db.get(ExamAttempt, attempt_id)
    if attempt is None or attempt.user_id != user.id:
        raise HTTPException(status_code=404, detail="Cəhd tapılmadı")
    if not attempt_is_open(attempt):
        raise HTTPException(status_code=400, detail="Cəhd bağlıdır və ya vaxt bitib")

    exam = await db.get(Exam, attempt.exam_id)
    order = list(attempt.question_order or [])
    if order:
        valid_ids = set(int(x) for x in order)
    else:
        valid_ids = set(
            (
                await db.scalars(select(Question.id).where(Question.exam_id == attempt.exam_id))
            ).all()
        )
    merged = dict(attempt.answers or {})
    now_iso = datetime.utcnow().isoformat() + "Z"
    nav = navigation_mode(exam) if exam else "free"
    multi_ids: set[int] = set()
    multi_q = multi_select_questions(exam.grading_config) if exam and nav == "no_back" else set()
    if multi_q:
        multi_ids = set(
            (
                await db.scalars(
                    select(Question.id).where(
                        Question.exam_id == attempt.exam_id, Question.order_index.in_(sorted(multi_q))
                    )
                )
            ).all()
        )
    for k, v in (payload.answers or {}).items():
        try:
            qid = int(k)
        except (TypeError, ValueError):
            continue
        if qid not in valid_ids:
            continue
        new_val = "" if v is None else str(v)
        prev = merged.get(str(qid))
        prev_val = ""
        if isinstance(prev, dict):
            prev_val = str(prev.get("value") or "")
        elif prev is not None:
            prev_val = str(prev)
        if (
            nav == "no_back"
            and qid not in multi_ids
            and prev_val.strip() != ""
            and new_val.strip() != prev_val.strip()
        ):
            raise HTTPException(
                status_code=409,
                detail="Naviqasiya kilidi: cavablanmış sualı dəyişmək olmaz",
            )
        merged[str(qid)] = {"value": new_val, "updated_at": now_iso}
    attempt.answers = merged
    await db.commit()
    return {"ok": True, "saved": len(payload.answers or {}), "server_now": datetime.utcnow().isoformat() + "Z"}


@router.post("/api/student/online-exams/attempts/{attempt_id}/heartbeat", response_model=dict)
async def heartbeat(
    attempt_id: int,
    payload: HeartbeatIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_student(user)
    attempt = await db.get(ExamAttempt, attempt_id)
    if attempt is None or attempt.user_id != user.id:
        raise HTTPException(status_code=404, detail="Cəhd tapılmadı")

    exam = await db.get(Exam, attempt.exam_id)
    now = datetime.utcnow()
    auto_submitted = False
    disqualified = False
    if attempt.status == ExamAttemptStatus.IN_PROGRESS and now > attempt.deadline_at:
        if exam:
            await score_attempt(db, attempt, exam)
        attempt.status = ExamAttemptStatus.AUTO_SUBMITTED
        attempt.submitted_at = now
        attempt.close_reason = attempt.close_reason or "timeout"
        append_proctor_event(attempt, "auto_submitted", meta={"reason": "timeout"})
        auto_submitted = True
    elif attempt.status == ExamAttemptStatus.IN_PROGRESS:
        for ev in payload.events or []:
            append_proctor_event(
                attempt,
                ev.event,
                leave_seconds=ev.leave_seconds,
                meta=ev.meta,
            )
        if exam and leave_limit_exceeded(attempt, exam):
            await score_attempt(db, attempt, exam)
            attempt.status = ExamAttemptStatus.AUTO_SUBMITTED
            attempt.submitted_at = now
            attempt.close_reason = "leave_limit"
            append_proctor_event(attempt, "auto_submitted", meta={"reason": "leave_limit"})
            auto_submitted = True
            disqualified = True

    leave_limit = exam.max_leave_count if exam else None
    await db.commit()
    return {
        "ok": True,
        "status": attempt.status.value,
        "seconds_remaining": _seconds_remaining(attempt.deadline_at, now),
        "leave_count": attempt.leave_count,
        "leave_seconds_total": attempt.leave_seconds_total,
        "leave_limit": leave_limit,
        "auto_submitted": auto_submitted,
        "disqualified": disqualified,
        "close_reason": attempt.close_reason,
    }


@router.post("/api/student/online-exams/attempts/{attempt_id}/submit", response_model=SubmitOut)
async def submit_attempt(
    attempt_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_student(user)
    attempt = await db.get(ExamAttempt, attempt_id)
    if attempt is None or attempt.user_id != user.id:
        raise HTTPException(status_code=404, detail="Cəhd tapılmadı")
    if attempt.status != ExamAttemptStatus.IN_PROGRESS:
        raise HTTPException(status_code=400, detail="Cəhd artıq təhvil verilib")

    exam = await db.get(Exam, attempt.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")

    now = datetime.utcnow()
    auto = now > attempt.deadline_at
    attempt.status = ExamAttemptStatus.AUTO_SUBMITTED if auto else ExamAttemptStatus.SUBMITTED
    attempt.submitted_at = now
    attempt.close_reason = "timeout" if auto else "manual"
    append_proctor_event(attempt, "submitted" if not auto else "auto_submitted")
    await db.flush()
    try:
        from app.services.essay_ai_grading import grade_online_attempt_essays

        await grade_online_attempt_essays(db, attempt)
    except Exception:  # noqa: BLE001
        pass
    breakdown = await score_attempt(db, attempt, exam)
    await db.commit()
    await db.refresh(attempt)

    if user.linked_student_id and attempt.score is not None and attempt.max_score:
        try:
            from app.services.bonus_awards import evaluate_automatic_bonuses
            from app.services.student_helpers import percent_for_result

            class _Pct:
                score = attempt.score
                max_score = attempt.max_score
                status = None

            # percent_for_result expects ResultStatus — compute inline
            pct = (
                round(100.0 * float(attempt.score) / float(attempt.max_score), 2)
                if float(attempt.max_score) > 0
                else None
            )
            del percent_for_result, _Pct
            await evaluate_automatic_bonuses(
                db,
                student_id=int(user.linked_student_id),
                exam=exam,
                percent=pct,
                breakdown=breakdown if isinstance(breakdown, dict) else {},
            )
            await db.commit()
        except Exception:
            pass

    show = await results_visible_db(db, exam, attempt, now)
    out_bd: dict = {}
    if show:
        out_bd = dict(breakdown)
        cohort = await online_cohort_for_attempt(db, exam, attempt)
        if cohort:
            out_bd["cohort"] = cohort
    return SubmitOut(
        attempt_id=attempt.id,
        status=attempt.status.value,
        score=attempt.score if show else None,
        max_score=attempt.max_score if show else None,
        essay_pending=int(breakdown.get("essay_pending") or 0),
        leave_count=int(attempt.leave_count or 0),
        leave_seconds_total=int(attempt.leave_seconds_total or 0),
        close_reason=attempt.close_reason,
        score_breakdown=out_bd,
        show_results=show,
    )


# ── Admin ──────────────────────────────────────────────────────────

admin_router = APIRouter(prefix="/api/admin/online-exams", tags=["online-exams-admin"])


def _require_online_admin(user: User) -> None:
    if user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Onlayn imtahan yalnız administrator üçündür")


@admin_router.post("/{exam_id}/publish-results", response_model=dict)
async def publish_results(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)),
):
    _require_online_admin(user)
    exam = await ensure_exam_write(exam_id, user, db)
    if not is_online_exam(exam):
        raise HTTPException(status_code=400, detail="Bu imtahan onlayn rejimdə deyil")
    exam.results_published_at = datetime.utcnow()
    await db.commit()
    return {
        "ok": True,
        "results_published_at": exam.results_published_at.isoformat() + "Z",
        "results_policy": results_policy(exam),
    }


@admin_router.get("/{exam_id}/attempts", response_model=list[AdminAttemptListItem])
async def list_attempts(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_online_admin(user)
    await ensure_exam_access(exam_id, user, db)
    rows = (
        await db.scalars(
            select(ExamAttempt).where(ExamAttempt.exam_id == exam_id).order_by(ExamAttempt.id.desc())
        )
    ).all()
    user_ids = {r.user_id for r in rows}
    users = {
        u.id: u
        for u in (
            await db.scalars(select(User).where(User.id.in_(user_ids)))
        ).all()
    } if user_ids else {}
    out: list[AdminAttemptListItem] = []
    for r in rows:
        u = users.get(r.user_id)
        pending = int((r.score_breakdown or {}).get("essay_pending") or 0)
        out.append(
            AdminAttemptListItem(
                id=r.id,
                exam_id=r.exam_id,
                user_id=r.user_id,
                student_id=r.student_id,
                attempt_no=int(getattr(r, "attempt_no", None) or 1),
                status=r.status.value,
                started_at=r.started_at,
                deadline_at=r.deadline_at,
                submitted_at=r.submitted_at,
                score=r.score,
                max_score=r.max_score,
                leave_count=r.leave_count,
                leave_seconds_total=r.leave_seconds_total,
                close_reason=r.close_reason,
                essay_pending=pending,
                buyer_name=u.full_name if u else None,
                buyer_email=u.email if u else None,
            )
        )
    return out


@admin_router.get("/attempts/{attempt_id}", response_model=AdminAttemptDetailOut)
async def get_attempt_admin(
    attempt_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_online_admin(user)
    attempt = await db.get(ExamAttempt, attempt_id)
    if attempt is None:
        raise HTTPException(status_code=404, detail="Cəhd tapılmadı")
    await ensure_exam_access(attempt.exam_id, user, db)
    u = await db.get(User, attempt.user_id)
    qrows = (
        await db.scalars(
            select(Question).where(Question.exam_id == attempt.exam_id).order_by(Question.order_index)
        )
    ).all()
    by_id = {q.id: q for q in qrows}
    order = list(attempt.question_order or [])
    if order:
        ordered = [by_id[qid] for qid in order if qid in by_id]
    else:
        ordered = list(qrows)
    opt_map = dict(attempt.option_order or {})
    grades = (
        await db.scalars(select(OnlineEssayGrade).where(OnlineEssayGrade.attempt_id == attempt.id))
    ).all()
    flat_answers = {}
    for k, v in (attempt.answers or {}).items():
        flat_answers[str(k)] = v.get("value") if isinstance(v, dict) else v
    return AdminAttemptDetailOut(
        id=attempt.id,
        exam_id=attempt.exam_id,
        user_id=attempt.user_id,
        student_id=attempt.student_id,
        attempt_no=int(getattr(attempt, "attempt_no", None) or 1),
        status=attempt.status.value,
        started_at=attempt.started_at,
        deadline_at=attempt.deadline_at,
        submitted_at=attempt.submitted_at,
        score=attempt.score,
        max_score=attempt.max_score,
        leave_count=attempt.leave_count,
        leave_seconds_total=attempt.leave_seconds_total,
        close_reason=attempt.close_reason,
        essay_pending=int((attempt.score_breakdown or {}).get("essay_pending") or 0),
        buyer_name=u.full_name if u else None,
        buyer_email=u.email if u else None,
        answers=flat_answers,
        proctor_events=list(attempt.proctor_events or []),
        score_breakdown=dict(attempt.score_breakdown or {}),
        questions=[
            {
                **public_question_payload(
                    q,
                    option_order=opt_map.get(str(q.id)) if isinstance(opt_map.get(str(q.id)), list) else None,
                    display_no=i + 1,
                ),
                "student_answer": flat_answers.get(str(q.id)),
            }
            for i, q in enumerate(ordered)
        ],
        essay_grades=[
            {
                "id": g.id,
                "question_id": g.question_id,
                "question_number": g.question_number,
                "awarded_points": g.awarded_points,
                "max_points": g.max_points,
                "notes": g.notes,
                "graded_at": g.graded_at.isoformat() if g.graded_at else None,
            }
            for g in grades
        ],
    )


@admin_router.post("/attempts/{attempt_id}/grade-essay", response_model=dict)
async def grade_essay(
    attempt_id: int,
    payload: GradeEssayIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)),
):
    _require_online_admin(user)
    attempt = await db.get(ExamAttempt, attempt_id)
    if attempt is None:
        raise HTTPException(status_code=404, detail="Cəhd tapılmadı")
    exam = await ensure_exam_write(attempt.exam_id, user, db)
    from app.services.essay_grading import assert_grading_unlocked

    assert_grading_unlocked(exam)
    q = await db.get(Question, payload.question_id)
    if q is None or q.exam_id != attempt.exam_id:
        raise HTTPException(status_code=404, detail="Sual tapılmadı")
    if q.qtype != QuestionType.ESSAY:
        raise HTTPException(status_code=400, detail="Yalnız açıq suallar qiymətləndirilir")

    max_pts = float(q.points or 1.0)
    if payload.awarded_points > max_pts:
        raise HTTPException(status_code=400, detail=f"Maksimum bal: {max_pts}")

    existing = await db.scalar(
        select(OnlineEssayGrade).where(
            OnlineEssayGrade.attempt_id == attempt.id,
            OnlineEssayGrade.question_id == q.id,
        )
    )
    now = datetime.utcnow()
    if existing:
        existing.awarded_points = float(payload.awarded_points)
        existing.max_points = max_pts
        existing.notes = payload.notes
        existing.graded_by = user.id
        existing.graded_at = now
    else:
        db.add(
            OnlineEssayGrade(
                attempt_id=attempt.id,
                question_id=q.id,
                question_number=int(q.order_index),
                awarded_points=float(payload.awarded_points),
                max_points=max_pts,
                notes=payload.notes,
                graded_by=user.id,
                graded_at=now,
            )
        )
    await db.flush()
    breakdown = await score_attempt(db, attempt, exam)
    await db.commit()
    return {"ok": True, "score": attempt.score, "max_score": attempt.max_score, "breakdown": breakdown}
