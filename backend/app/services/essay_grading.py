"""Açıq sual (essay) yoxlaması — təyin, növbə, göndərmə, kilid."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    EssayGrade,
    Exam,
    ExamAttempt,
    ExamAttemptStatus,
    ExamGradingAssignment,
    OnlineEssayGrade,
    Question,
    QuestionType,
    ResultStatus,
    ScanResult,
    ScanSession,
    Student,
    User,
    UserRole,
)
from app.services.datetime_utils import utc_now_naive
from app.services.essay_ai_grading import snap_essay_points
from app.services.exam_score_rules.common import essay_scale_for
from app.services.scan_scoring import (
    blok_pick_for_student,
    essay_question_numbers_from_questions,
    question_types_from_questions,
    score_exam,
)

ESSAY_STATUS_NOT_REQUIRED = "not_required"
ESSAY_STATUS_AWAITING = "awaiting_assignment"
ESSAY_STATUS_IN_REVIEW = "in_review"
ESSAY_STATUS_SUBMITTED = "submitted"

SourceKind = Literal["online", "paper"]


def encode_item_id(source: SourceKind, source_pk: int, question_ref: int) -> str:
    prefix = "o" if source == "online" else "p"
    return f"{prefix}-{int(source_pk)}-{int(question_ref)}"


def parse_item_id(item_id: str) -> tuple[SourceKind, int, int]:
    raw = (item_id or "").strip()
    parts = raw.split("-")
    if len(parts) != 3 or parts[0] not in ("o", "p"):
        raise HTTPException(status_code=400, detail="Yanlış cavab identifikatoru")
    try:
        source_pk = int(parts[1])
        question_ref = int(parts[2])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Yanlış cavab identifikatoru") from exc
    source: SourceKind = "online" if parts[0] == "o" else "paper"
    return source, source_pk, question_ref


def essay_results_released(exam: Exam) -> bool:
    """Saxlanmış statusa görə tələbə yekun nəticəsi açıla bilərmi?"""
    if getattr(exam, "essay_results_submitted_at", None):
        return True
    status = (getattr(exam, "essay_grading_status", None) or ESSAY_STATUS_NOT_REQUIRED).strip().lower()
    if status in (ESSAY_STATUS_AWAITING, ESSAY_STATUS_IN_REVIEW):
        return False
    return True


async def exam_has_essay_questions(db: AsyncSession, exam_id: int) -> bool:
    qid = await db.scalar(
        select(Question.id).where(Question.exam_id == exam_id, Question.qtype == QuestionType.ESSAY).limit(1)
    )
    return qid is not None


async def essay_results_released_db(db: AsyncSession, exam: Exam) -> bool:
    """DB ilə yoxlama — status köhnə qalsa belə essay-li imtahan gizlədilir."""
    if getattr(exam, "essay_results_submitted_at", None):
        return True
    status = (getattr(exam, "essay_grading_status", None) or ESSAY_STATUS_NOT_REQUIRED).strip().lower()
    if status in (ESSAY_STATUS_AWAITING, ESSAY_STATUS_IN_REVIEW):
        return False
    if status == ESSAY_STATUS_SUBMITTED:
        return True
    has = await exam_has_essay_questions(db, exam.id)
    return not has


def assert_grading_unlocked(exam: Exam) -> None:
    st = (getattr(exam, "essay_grading_status", None) or "").strip().lower()
    if st == ESSAY_STATUS_SUBMITTED or getattr(exam, "essay_results_submitted_at", None):
        raise HTTPException(
            status_code=409,
            detail="Nəticələr göndərilib — qiymətləndirmə kilidlənib. Açmaq üçün administratora müraciət edin.",
        )


async def count_active_assignments(db: AsyncSession, exam_id: int) -> int:
    n = await db.scalar(
        select(func.count())
        .select_from(ExamGradingAssignment)
        .where(
            ExamGradingAssignment.exam_id == exam_id,
            ExamGradingAssignment.unassigned_at.is_(None),
        )
    )
    return int(n or 0)


async def teacher_is_assigned(db: AsyncSession, exam_id: int, teacher_id: int) -> bool:
    row = await db.scalar(
        select(ExamGradingAssignment.id).where(
            ExamGradingAssignment.exam_id == exam_id,
            ExamGradingAssignment.teacher_id == teacher_id,
            ExamGradingAssignment.unassigned_at.is_(None),
        )
    )
    return row is not None


async def sync_exam_essay_grading_status(db: AsyncSession, exam: Exam) -> str:
    """essay_grading_status sahəsini suallar və təyinlərə görə yenilə."""
    has = await exam_has_essay_questions(db, exam.id)
    if not has:
        exam.essay_grading_status = ESSAY_STATUS_NOT_REQUIRED
        return exam.essay_grading_status
    if exam.essay_results_submitted_at:
        exam.essay_grading_status = ESSAY_STATUS_SUBMITTED
        return exam.essay_grading_status
    n = await count_active_assignments(db, exam.id)
    exam.essay_grading_status = ESSAY_STATUS_IN_REVIEW if n else ESSAY_STATUS_AWAITING
    return exam.essay_grading_status


def _qtype_is_essay(q: Question) -> bool:
    raw = q.qtype.value if hasattr(q.qtype, "value") else str(q.qtype)
    return str(raw).lower() == "essay" or str(getattr(q.qtype, "name", "")).upper() == "ESSAY"


def _rubric_from_options(options: dict | None) -> str | None:
    if not isinstance(options, dict):
        return None
    rub = options.get("rubric")
    if rub is None:
        return None
    text = str(rub).strip()
    return text or None


def _model_answer_from_options(options: dict | None) -> str | None:
    if not isinstance(options, dict):
        return None
    text = str(options.get("model_answer") or "").strip()
    return text or None


def _item_ai_fields(grade: EssayGrade | OnlineEssayGrade | None) -> dict[str, Any]:
    if grade is None:
        return {
            "ai_status": None,
            "ai_confidence": None,
            "ai_reason": None,
            "ai_suggested_points": None,
            "ai_ocr_text": None,
            "model_answer": None,
        }
    return {
        "ai_status": grade.ai_status,
        "ai_confidence": grade.ai_confidence,
        "ai_reason": grade.ai_reason,
        "ai_suggested_points": grade.ai_suggested_points,
        "ai_ocr_text": grade.ai_ocr_text,
    }


async def _essay_questions(db: AsyncSession, exam_id: int) -> list[Question]:
    rows = list(
        (
            await db.scalars(
                select(Question).where(Question.exam_id == exam_id).order_by(Question.order_index.asc())
            )
        ).all()
    )
    return [q for q in rows if _qtype_is_essay(q)]


def _student_answer_text(attempt: ExamAttempt, question_id: int) -> str:
    answers = dict(attempt.answers or {})
    entry = answers.get(str(question_id)) or answers.get(question_id) or {}
    if isinstance(entry, dict):
        raw = entry.get("value", "")
    else:
        raw = entry
    return "" if raw is None else str(raw)


async def list_grading_items(db: AsyncSession, exam: Exam) -> list[dict[str, Any]]:
    questions = await _essay_questions(db, exam.id)
    if not questions:
        return []

    items: list[dict[str, Any]] = []

    attempts = list(
        (
            await db.scalars(
                select(ExamAttempt)
                .where(
                    ExamAttempt.exam_id == exam.id,
                    ExamAttempt.status.in_((ExamAttemptStatus.SUBMITTED, ExamAttemptStatus.AUTO_SUBMITTED)),
                )
                .order_by(ExamAttempt.id.asc())
            )
        ).all()
    )
    attempt_user_ids = {a.user_id for a in attempts}
    attempt_student_ids = {a.student_id for a in attempts if a.student_id}
    users_map: dict[int, User] = {}
    if attempt_user_ids:
        for u in (await db.scalars(select(User).where(User.id.in_(list(attempt_user_ids))))).all():
            users_map[u.id] = u
    students_map: dict[int, Student] = {}
    extra_student_ids = set(attempt_student_ids)

    sessions = list((await db.scalars(select(ScanSession).where(ScanSession.exam_id == exam.id))).all())
    session_ids = [s.id for s in sessions]
    results: list[ScanResult] = []
    if session_ids:
        results = list(
            (
                await db.scalars(
                    select(ScanResult)
                    .where(
                        ScanResult.session_id.in_(session_ids),
                        ScanResult.student_id.is_not(None),
                        ScanResult.status != ResultStatus.ERROR,
                    )
                    .order_by(ScanResult.id.asc())
                )
            ).all()
        )
        extra_student_ids.update(r.student_id for r in results if r.student_id)

    if extra_student_ids:
        for st in (await db.scalars(select(Student).where(Student.id.in_(list(extra_student_ids))))).all():
            students_map[st.id] = st

    online_grades = list(
        (
            await db.scalars(
                select(OnlineEssayGrade).where(
                    OnlineEssayGrade.attempt_id.in_([a.id for a in attempts] or [0])
                )
            )
        ).all()
    )
    online_grade_map = {(g.attempt_id, g.question_id): g for g in online_grades}

    paper_grades = list(
        (
            await db.scalars(
                select(EssayGrade).where(EssayGrade.scan_result_id.in_([r.id for r in results] or [0]))
            )
        ).all()
    )
    paper_grade_map = {(g.scan_result_id, int(g.question_number)): g for g in paper_grades}

    for attempt in attempts:
        user = users_map.get(attempt.user_id)
        st = students_map.get(attempt.student_id) if attempt.student_id else None
        student_name = (st.full_name if st else None) or (user.full_name if user else None) or f"İstifadəçi #{attempt.user_id}"
        student_number = st.student_number if st else None
        from app.services.essay_ai_grading import grade_is_final

        for q in questions:
            grade = online_grade_map.get((attempt.id, q.id))
            item_id = encode_item_id("online", attempt.id, q.id)
            opts = q.options if isinstance(q.options, dict) else None
            ai_fields = _item_ai_fields(grade)
            ai_fields["model_answer"] = _model_answer_from_options(opts)
            student_ans = _student_answer_text(attempt, q.id)
            if grade and grade.ai_ocr_text and not student_ans:
                student_ans = grade.ai_ocr_text
            items.append(
                {
                    "item_id": item_id,
                    "source": "online",
                    "exam_id": exam.id,
                    "question_id": q.id,
                    "question_number": int(q.order_index),
                    "stem": q.stem,
                    "rubric": _rubric_from_options(opts),
                    "max_points": float(q.points or 1.0),
                    "scale": essay_scale_for(exam.grading_config, int(q.order_index)),
                    "student_id": attempt.student_id,
                    "student_name": student_name,
                    "student_number": student_number,
                    "student_answer": student_ans,
                    "has_crop": False,
                    "crop_url": None,
                    "awarded_points": float(grade.awarded_points) if grade_is_final(grade) else (
                        float(grade.ai_suggested_points) if grade and grade.ai_suggested_points is not None else None
                    ),
                    "notes": grade.notes if grade else None,
                    "graded_at": grade.graded_at if grade else None,
                    "graded_by": grade.graded_by if grade else None,
                    "is_graded": grade_is_final(grade),
                    **ai_fields,
                }
            )

    from app.services.essay_ai_grading import grade_is_final as _paper_final

    for result in results:
        st = students_map.get(result.student_id) if result.student_id else None
        student_name = st.full_name if st else f"Şagird #{result.student_id}"
        student_number = st.student_number if st else None
        crops = result.essay_crops if isinstance(result.essay_crops, dict) else {}
        for q in questions:
            qn = int(q.order_index)
            grade = paper_grade_map.get((result.id, qn))
            item_id = encode_item_id("paper", result.id, qn)
            has_crop = str(qn) in crops and bool(crops.get(str(qn)))
            opts = q.options if isinstance(q.options, dict) else None
            ai_fields = _item_ai_fields(grade)
            ai_fields["model_answer"] = _model_answer_from_options(opts)
            items.append(
                {
                    "item_id": item_id,
                    "source": "paper",
                    "exam_id": exam.id,
                    "question_id": q.id,
                    "question_number": qn,
                    "stem": q.stem,
                    "rubric": _rubric_from_options(opts),
                    "max_points": float(q.points or 1.0),
                    "scale": essay_scale_for(exam.grading_config, qn),
                    "student_id": result.student_id,
                    "student_name": student_name,
                    "student_number": student_number,
                    "student_answer": grade.ai_ocr_text if grade else None,
                    "has_crop": has_crop,
                    "crop_url": f"/api/teacher/exams/{exam.id}/items/{item_id}/crop" if has_crop else None,
                    "awarded_points": float(grade.awarded_points) if _paper_final(grade) else (
                        float(grade.ai_suggested_points) if grade and grade.ai_suggested_points is not None else None
                    ),
                    "notes": grade.notes if grade else None,
                    "graded_at": grade.graded_at if grade else None,
                    "graded_by": grade.graded_by if grade else None,
                    "is_graded": _paper_final(grade),
                    **ai_fields,
                }
            )

    items.sort(key=lambda x: (int(x["question_number"]), str(x["student_name"]).lower(), str(x["item_id"])))
    return items


def _counts_from_items(items: list[dict[str, Any]]) -> dict[str, int]:
    total = len(items)
    graded = sum(1 for it in items if it.get("is_graded"))
    doubtful = sum(
        1
        for it in items
        if not it.get("is_graded") and str(it.get("ai_status") or "").lower() in ("doubtful", "mismatch", "error")
    )
    return {"total": total, "graded": graded, "pending": total - graded, "doubtful": doubtful}


async def grading_progress(db: AsyncSession, exam: Exam) -> dict[str, int]:
    items = await list_grading_items(db, exam)
    return _counts_from_items(items)


async def list_active_graders(db: AsyncSession, exam_id: int) -> list[dict[str, Any]]:
    rows = list(
        (
            await db.execute(
                select(ExamGradingAssignment, User)
                .join(User, User.id == ExamGradingAssignment.teacher_id)
                .where(
                    ExamGradingAssignment.exam_id == exam_id,
                    ExamGradingAssignment.unassigned_at.is_(None),
                )
                .order_by(User.full_name.asc())
            )
        ).all()
    )
    out = []
    for asg, teacher in rows:
        out.append(
            {
                "assignment_id": asg.id,
                "teacher_id": teacher.id,
                "full_name": teacher.full_name,
                "email": teacher.email,
                "assigned_at": asg.assigned_at,
            }
        )
    return out


async def replace_graders(db: AsyncSession, exam: Exam, teacher_ids: list[int], assigned_by: int) -> list[dict[str, Any]]:
    unique_ids = []
    seen: set[int] = set()
    for tid in teacher_ids:
        if tid in seen:
            continue
        seen.add(tid)
        unique_ids.append(int(tid))

    if unique_ids:
        teachers = list(
            (await db.scalars(select(User).where(User.id.in_(unique_ids), User.deleted_at.is_(None)))).all()
        )
        by_id = {t.id: t for t in teachers}
        missing = [tid for tid in unique_ids if tid not in by_id]
        if missing:
            raise HTTPException(status_code=404, detail="Müəllim tapılmadı")
        bad = [t.id for t in teachers if t.role != UserRole.TEACHER]
        if bad:
            raise HTTPException(status_code=400, detail="Yalnız müəllim rolu təyin oluna bilər")

    existing = list(
        (await db.scalars(select(ExamGradingAssignment).where(ExamGradingAssignment.exam_id == exam.id))).all()
    )
    now = utc_now_naive()
    wanted = set(unique_ids)
    for row in existing:
        if row.teacher_id in wanted:
            if row.unassigned_at is not None:
                row.unassigned_at = None
                row.assigned_by = assigned_by
                row.assigned_at = now
            wanted.discard(row.teacher_id)
        elif row.unassigned_at is None:
            row.unassigned_at = now
    for tid in unique_ids:
        if tid in wanted:
            db.add(
                ExamGradingAssignment(
                    exam_id=exam.id,
                    teacher_id=tid,
                    assigned_by=assigned_by,
                    assigned_at=now,
                )
            )
    await db.flush()
    await sync_exam_essay_grading_status(db, exam)
    return await list_active_graders(db, exam.id)


async def save_item_grade(
    db: AsyncSession,
    exam: Exam,
    item_id: str,
    *,
    awarded_points: float,
    notes: str | None,
    graded_by: int,
) -> dict[str, Any]:
    assert_grading_unlocked(exam)
    source, source_pk, question_ref = parse_item_id(item_id)
    if awarded_points < 0:
        raise HTTPException(status_code=400, detail="Bal mənfi ola bilməz")

    now = utc_now_naive()
    if source == "online":
        attempt = await db.get(ExamAttempt, source_pk)
        if attempt is None or attempt.exam_id != exam.id:
            raise HTTPException(status_code=404, detail="Cəhd tapılmadı")
        if attempt.status == ExamAttemptStatus.IN_PROGRESS:
            raise HTTPException(status_code=400, detail="Cəhd hələ təhvil verilməyib")
        q = await db.get(Question, question_ref)
        if q is None or q.exam_id != exam.id or not _qtype_is_essay(q):
            raise HTTPException(status_code=404, detail="Açıq sual tapılmadı")
        max_pts = float(q.points or 1.0)
        if awarded_points > max_pts + 1e-6:
            raise HTTPException(status_code=400, detail=f"Maksimum bal: {max_pts}")
        awarded_points = snap_essay_points(
            awarded_points, max_pts, essay_scale_for(exam.grading_config, int(q.order_index))
        )
        existing = await db.scalar(
            select(OnlineEssayGrade).where(
                OnlineEssayGrade.attempt_id == attempt.id,
                OnlineEssayGrade.question_id == q.id,
            )
        )
        if existing:
            existing.awarded_points = float(awarded_points)
            existing.max_points = max_pts
            existing.notes = notes
            existing.graded_by = graded_by
            existing.graded_at = now
        else:
            db.add(
                OnlineEssayGrade(
                    attempt_id=attempt.id,
                    question_id=q.id,
                    question_number=int(q.order_index),
                    awarded_points=float(awarded_points),
                    max_points=max_pts,
                    notes=notes,
                    graded_by=graded_by,
                    graded_at=now,
                )
            )
        await db.flush()
        from app.services.online_exam import score_attempt

        await score_attempt(db, attempt, exam)
    else:
        result = await db.get(ScanResult, source_pk)
        if result is None:
            raise HTTPException(status_code=404, detail="Skan nəticəsi tapılmadı")
        session = await db.get(ScanSession, result.session_id)
        if session is None or session.exam_id != exam.id:
            raise HTTPException(status_code=404, detail="Skan nəticəsi tapılmadı")
        q = await db.scalar(
            select(Question).where(Question.exam_id == exam.id, Question.order_index == question_ref)
        )
        if q is None or not _qtype_is_essay(q):
            raise HTTPException(status_code=404, detail="Açıq sual tapılmadı")
        max_pts = float(q.points or 1.0)
        if awarded_points > max_pts + 1e-6:
            raise HTTPException(status_code=400, detail=f"Maksimum bal: {max_pts}")
        awarded_points = snap_essay_points(
            awarded_points, max_pts, essay_scale_for(exam.grading_config, int(question_ref))
        )
        existing = await db.scalar(
            select(EssayGrade).where(
                EssayGrade.scan_result_id == result.id,
                EssayGrade.question_number == question_ref,
            )
        )
        if existing:
            existing.awarded_points = float(awarded_points)
            existing.max_points = max_pts
            existing.notes = notes
            existing.graded_by = graded_by
            existing.graded_at = now
            existing.question_id = q.id
        else:
            db.add(
                EssayGrade(
                    scan_result_id=result.id,
                    question_id=q.id,
                    question_number=question_ref,
                    awarded_points=float(awarded_points),
                    max_points=max_pts,
                    notes=notes,
                    graded_by=graded_by,
                    graded_at=now,
                )
            )
        await db.flush()
        await _rescore_scan_result(db, exam, result)

    items = await list_grading_items(db, exam)
    found = next((it for it in items if it["item_id"] == item_id), None)
    if found is None:
        raise HTTPException(status_code=404, detail="Cavab tapılmadı")
    return found


async def _rescore_scan_result(db: AsyncSession, exam: Exam, result: ScanResult) -> None:
    from app.models.entities import AnswerKey

    keys = list(
        (
            await db.scalars(
                select(AnswerKey)
                .where(AnswerKey.exam_id == exam.id, AnswerKey.variant == "A")
                .order_by(AnswerKey.question_number)
            )
        ).all()
    )
    q_rows = list(
        (await db.scalars(select(Question).where(Question.exam_id == exam.id).order_by(Question.order_index))).all()
    )
    from app.services.essay_ai_grading import grade_is_final as _final

    all_grades = list((await db.scalars(select(EssayGrade).where(EssayGrade.scan_result_id == result.id))).all())
    grade_map = {
        int(g.question_number): float(g.awarded_points) for g in all_grades if _final(g)
    }
    essay_qnums = essay_question_numbers_from_questions(q_rows)
    essay_max = {int(q.order_index): float(q.points or 1.0) for q in q_rows if int(q.order_index) in essay_qnums}
    from app.services.answer_edits import key_overrides_for_result

    score_v, max_v, breakdown = score_exam(
        result.detected_answers or {},
        keys,
        exam,
        essay_grades=grade_map,
        essay_question_numbers=essay_qnums,
        essay_max_points=essay_max,
        question_types=question_types_from_questions(q_rows),
        blok_pick=await blok_pick_for_student(db, exam.id, result.student_id),
        key_overrides=await key_overrides_for_result(db, exam.id, result.student_id) or None,
    )
    result.score = score_v
    result.max_score = max_v
    result.score_breakdown = breakdown
    pending = int((breakdown or {}).get("pending_manual_count") or 0)
    if pending == 0 and result.status == ResultStatus.MANUAL_REVIEW and result.student_id is not None:
        result.status = ResultStatus.OK
        result.error_message = None
    elif pending > 0:
        result.status = ResultStatus.MANUAL_REVIEW


async def rescore_exam_all(db: AsyncSession, exam: Exam) -> None:
    from app.services.online_exam import score_attempt

    attempts = list(
        (
            await db.scalars(
                select(ExamAttempt).where(
                    ExamAttempt.exam_id == exam.id,
                    ExamAttempt.status.in_((ExamAttemptStatus.SUBMITTED, ExamAttemptStatus.AUTO_SUBMITTED)),
                )
            )
        ).all()
    )
    for attempt in attempts:
        await score_attempt(db, attempt, exam)

    sessions = list((await db.scalars(select(ScanSession).where(ScanSession.exam_id == exam.id))).all())
    session_ids = [s.id for s in sessions]
    if session_ids:
        results = list((await db.scalars(select(ScanResult).where(ScanResult.session_id.in_(session_ids)))).all())
        for result in results:
            if result.status == ResultStatus.ERROR:
                continue
            await _rescore_scan_result(db, exam, result)


async def submit_essay_results(db: AsyncSession, exam: Exam, user_id: int) -> dict[str, Any]:
    assert_grading_unlocked(exam)
    has = await exam_has_essay_questions(db, exam.id)
    if not has:
        raise HTTPException(status_code=400, detail="Bu imtahanda açıq sual yoxdur")
    items = await list_grading_items(db, exam)
    pending = [it for it in items if not it.get("is_graded")]
    if pending:
        raise HTTPException(
            status_code=400,
            detail=f"Bütün açıq suallar qiymətləndirilməyib ({len(pending)} cavab qalıb)",
        )
    now = utc_now_naive()
    exam.essay_results_submitted_at = now
    exam.essay_results_submitted_by = user_id
    exam.essay_grading_status = ESSAY_STATUS_SUBMITTED
    await rescore_exam_all(db, exam)
    await db.flush()

    sessions = list((await db.scalars(select(ScanSession).where(ScanSession.exam_id == exam.id))).all())
    session_ids = [s.id for s in sessions]
    if session_ids:
        try:
            from app.services.notify import enqueue_result_ready

            ok_rows = list(
                (
                    await db.scalars(
                        select(ScanResult).where(
                            ScanResult.session_id.in_(session_ids),
                            ScanResult.status == ResultStatus.OK,
                            ScanResult.student_id.is_not(None),
                        )
                    )
                ).all()
            )
            for row in ok_rows:
                enqueue_result_ready(row.id)
        except Exception:  # noqa: BLE001
            pass

    counts = _counts_from_items(items)
    return {
        "exam_id": exam.id,
        "essay_grading_status": exam.essay_grading_status,
        "essay_results_submitted_at": exam.essay_results_submitted_at,
        "counts": counts,
    }


async def reopen_essay_results(db: AsyncSession, exam: Exam) -> str:
    exam.essay_results_submitted_at = None
    exam.essay_results_submitted_by = None
    return await sync_exam_essay_grading_status(db, exam)


async def queue_exams_for_user(db: AsyncSession, user: User, *, status_filter: str) -> list[Exam]:
    """Müəllim: təyin olunmuş. Admin/menecer: icazəli essay imtahanları."""
    from app.models.entities import Course, CourseOperator

    want_done = status_filter == "done"
    query = select(Exam)
    if user.role == UserRole.TEACHER:
        assigned = select(ExamGradingAssignment.exam_id).where(
            ExamGradingAssignment.teacher_id == user.id,
            ExamGradingAssignment.unassigned_at.is_(None),
        )
        query = query.where(Exam.id.in_(assigned))
    elif user.role == UserRole.MANAGER:
        managed = select(Course.id).where(Course.manager_id == user.id)
        query = query.where(
            or_(
                Exam.course_id.in_(managed),
                (Exam.course_id.is_(None)) & (Exam.created_by_id == user.id),
            )
        )
    elif user.role == UserRole.ADMIN:
        pass
    else:
        return []

    rows = list((await db.scalars(query.order_by(Exam.id.desc()))).all())
    out: list[Exam] = []
    for exam in rows:
        await sync_exam_essay_grading_status(db, exam)
        st = (exam.essay_grading_status or ESSAY_STATUS_NOT_REQUIRED).strip().lower()
        if st == ESSAY_STATUS_NOT_REQUIRED:
            continue
        is_done = st == ESSAY_STATUS_SUBMITTED
        if want_done and is_done:
            out.append(exam)
        elif not want_done and not is_done:
            out.append(exam)
    return out
