"""Son nəticəli imtahanda işarə, açar və açıq sual balının fərdi/ümumi redaktəsi."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.models.entities import (
    AnswerKey,
    AnswerKeyOverride,
    AnswerSheetTemplate,
    Course,
    EssayGrade,
    Exam,
    ManualCorrection,
    Question,
    ResultStatus,
    ScanResult,
    ScanSession,
    Student,
    User,
    UserRole,
)
from app.services.essay_ai_grading import grade_is_final
from app.services.scan_reading_payload import select_answer_keys_for_scan
from app.services.scan_scoring import (
    essay_question_numbers_for_scan,
    merge_corrected_mcqs,
    question_types_from_questions,
    score_exam,
)
from app.services.student_course import result_of


def _norm_answer(value: str | None) -> str:
    return str(value or "").strip().upper()


def _extras(values: list[str] | None, primary: str) -> list[str]:
    out: list[str] = []
    for raw in values or []:
        item = _norm_answer(raw)
        if item and item != primary and item not in out:
            out.append(item)
    return out


def _override_map(rows: list[AnswerKeyOverride], student_id: int, course_id: int | None) -> dict[int, dict[str, Any]]:
    course_rows = [r for r in rows if r.scope == "course" and course_id and int(r.scope_id) == int(course_id)]
    student_rows = [r for r in rows if r.scope == "student" and int(r.scope_id) == int(student_id)]
    out: dict[int, dict[str, Any]] = {}
    for row in course_rows + student_rows:
        out[int(row.question_number)] = {
            "correct": row.correct_answer,
            "accepted": list(row.accepted_answers or []),
        }
    return out


async def key_overrides_for_result(db: AsyncSession, exam_id: int, student_id: int | None) -> dict[int, dict[str, Any]]:
    if not student_id:
        return {}
    from app.models.entities import ExamTicket, TicketOrder, TicketOrderStatus

    course_id = await db.scalar(
        select(ExamTicket.course_id)
        .join(TicketOrder, TicketOrder.ticket_id == ExamTicket.id)
        .where(
            TicketOrder.student_id == int(student_id),
            TicketOrder.status == TicketOrderStatus.CONFIRMED,
            ExamTicket.exam_id == int(exam_id),
        )
        .order_by(TicketOrder.id.desc())
        .limit(1)
    )
    if not course_id:
        course_id = await db.scalar(select(Exam.course_id).where(Exam.id == int(exam_id)))
    rows = list(
        (
            await db.scalars(
                select(AnswerKeyOverride).where(
                    AnswerKeyOverride.exam_id == exam_id,
                    or_(
                        (AnswerKeyOverride.scope == "student") & (AnswerKeyOverride.scope_id == int(student_id)),
                        (AnswerKeyOverride.scope == "course") & (AnswerKeyOverride.scope_id == int(course_id or 0)),
                    ),
                )
            )
        ).all()
    )
    return _override_map(rows, int(student_id), int(course_id) if course_id else None)


def key_overrides_for_result_sync(db: Session, exam_id: int, student_id: int | None) -> dict[int, dict[str, Any]]:
    if not student_id:
        return {}
    from app.models.entities import ExamTicket, TicketOrder, TicketOrderStatus

    course_id = db.scalar(
        select(ExamTicket.course_id)
        .join(TicketOrder, TicketOrder.ticket_id == ExamTicket.id)
        .where(
            TicketOrder.student_id == int(student_id),
            TicketOrder.status == TicketOrderStatus.CONFIRMED,
            ExamTicket.exam_id == int(exam_id),
        )
        .order_by(TicketOrder.id.desc())
        .limit(1)
    )
    if not course_id:
        course_id = db.scalar(select(Exam.course_id).where(Exam.id == int(exam_id)))
    rows = list(
        db.scalars(
            select(AnswerKeyOverride).where(
                AnswerKeyOverride.exam_id == exam_id,
                or_(
                    (AnswerKeyOverride.scope == "student") & (AnswerKeyOverride.scope_id == int(student_id)),
                    (AnswerKeyOverride.scope == "course") & (AnswerKeyOverride.scope_id == int(course_id or 0)),
                ),
            )
        ).all()
    )
    return _override_map(rows, int(student_id), int(course_id) if course_id else None)


async def _manager_course_ids(db: AsyncSession, user: User) -> list[int]:
    rows = (await db.scalars(select(Course.id).where(Course.manager_id == user.id))).all()
    return [int(x) for x in rows]


async def _visible_result_rows(db: AsyncSession, user: User, exam_id: int | None = None):
    stmt = (
        select(ScanResult, ScanSession, Exam, Student)
        .join(ScanSession, ScanResult.session_id == ScanSession.id)
        .join(Exam, ScanSession.exam_id == Exam.id)
        .outerjoin(Student, ScanResult.student_id == Student.id)
        .where(ScanResult.status != ResultStatus.ERROR, ScanResult.student_id.is_not(None))
        .order_by(ScanResult.processed_at.desc(), ScanResult.id.desc())
    )
    if exam_id is not None:
        stmt = stmt.where(Exam.id == exam_id)
    if user.role == UserRole.MANAGER:
        cids = await _manager_course_ids(db, user)
        if not cids:
            return []
        stmt = stmt.where(or_(Exam.course_id.in_(cids), result_of(cids, ScanResult.student_id, Exam.id)))
    elif user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Cavab redaktəsi administrator və menecer üçündür")
    return list((await db.execute(stmt)).all())


async def latest_edit_exam(db: AsyncSession, user: User) -> Exam | None:
    rows = await _visible_result_rows(db, user)
    if not rows:
        return None
    return rows[0][2]


async def edit_board(db: AsyncSession, user: User) -> dict[str, Any]:
    exam = await latest_edit_exam(db, user)
    if exam is None:
        return {"exam": None, "students": [], "questions": []}
    rows = await _visible_result_rows(db, user, exam.id)
    keys = list((await db.scalars(select(AnswerKey).where(AnswerKey.exam_id == exam.id).order_by(AnswerKey.question_number))).all())
    questions = list((await db.scalars(select(Question).where(Question.exam_id == exam.id).order_by(Question.order_index))).all())
    essay_nums = essay_question_numbers_for_scan(questions, None)
    q_out = []
    seen: set[int] = set()
    for key in keys:
        num = int(key.question_number)
        if num in seen:
            continue
        seen.add(num)
        q_out.append(
            {
                "question_number": num,
                "kind": "open" if num in essay_nums else "closed",
                "correct_answer": key.correct_answer,
                "accepted_answers": list(key.accepted_answers or []),
                "points": float(key.points or 1),
            }
        )
    for q in questions:
        num = int(q.order_index)
        if num in seen:
            continue
        seen.add(num)
        q_out.append(
            {
                "question_number": num,
                "kind": "open" if num in essay_nums or str(getattr(q.qtype, "value", q.qtype)).lower() == "essay" else "closed",
                "correct_answer": "",
                "accepted_answers": [],
                "points": float(q.points or 1),
            }
        )
    students = []
    seen_students: set[int] = set()
    for result, _session, _exam, student in rows:
        if student is None or student.id in seen_students:
            continue
        seen_students.add(student.id)
        detected = result.detected_answers if isinstance(result.detected_answers, dict) else {}
        marks = {str(n): str(detected.get(f"Q{n}") or detected.get(f"q{n}") or "") for n in sorted(seen)}
        grades = list((await db.scalars(select(EssayGrade).where(EssayGrade.scan_result_id == result.id))).all())
        students.append(
            {
                "student_id": student.id,
                "student_name": student.full_name,
                "student_number": student.student_number,
                "result_id": result.id,
                "score": result.score,
                "marks": marks,
                "grades": {str(g.question_number): g.awarded_points for g in grades if grade_is_final(g)},
                "ai_suggested": {str(g.question_number): g.ai_suggested_points for g in grades if g.ai_suggested_points is not None},
            }
        )
    return {
        "exam": {"id": exam.id, "title": exam.title, "course_id": exam.course_id},
        "role": user.role.value,
        "students": students,
        "questions": sorted(q_out, key=lambda r: r["question_number"]),
    }


async def _sheet_key(db: AsyncSession, exam_id: int, detected: dict[str, Any]) -> dict[str, Any] | None:
    su = (detected or {}).get("__sheet_uuid__")
    if not su:
        return None
    sheet = await db.scalar(
        select(AnswerSheetTemplate).where(
            AnswerSheetTemplate.exam_id == exam_id,
            AnswerSheetTemplate.sheet_uuid == str(su),
            AnswerSheetTemplate.is_draft.is_(False),
        )
    )
    if sheet and isinstance(sheet.template_config, dict):
        raw = sheet.template_config.get("sheet_answer_key")
        return raw if isinstance(raw, dict) else None
    return None


async def rescore_result(db: AsyncSession, exam: Exam, result: ScanResult) -> None:
    keys = list((await db.scalars(select(AnswerKey).where(AnswerKey.exam_id == exam.id).order_by(AnswerKey.question_number))).all())
    questions = list((await db.scalars(select(Question).where(Question.exam_id == exam.id).order_by(Question.order_index))).all())
    detected = dict(result.detected_answers or {})
    keys_for_score, variant, _err = select_answer_keys_for_scan(exam, keys, detected)
    if variant:
        detected["__booklet_variant__"] = variant
        result.detected_answers = detected
    essay_nums = essay_question_numbers_for_scan(questions, None)
    essay_max = {int(q.order_index): float(q.points or 1) for q in questions if int(q.order_index) in essay_nums}
    grades = list((await db.scalars(select(EssayGrade).where(EssayGrade.scan_result_id == result.id))).all())
    grade_map = {int(g.question_number): float(g.awarded_points) for g in grades if grade_is_final(g)}
    overrides = await key_overrides_for_result(db, exam.id, result.student_id)
    score, max_score, breakdown = score_exam(
        detected,
        keys_for_score,
        exam,
        sheet_answer_key=await _sheet_key(db, exam.id, detected),
        essay_grades=grade_map or None,
        essay_question_numbers=essay_nums,
        essay_max_points=essay_max,
        question_types=question_types_from_questions(questions),
        key_overrides=overrides or None,
    )
    result.score = score
    result.max_score = max_score
    result.score_breakdown = breakdown


async def _upsert_override(
    db: AsyncSession,
    *,
    exam_id: int,
    scope: str,
    scope_id: int,
    question_number: int,
    correct: str,
    accepted: list[str],
    user_id: int,
) -> None:
    row = await db.scalar(
        select(AnswerKeyOverride).where(
            AnswerKeyOverride.exam_id == exam_id,
            AnswerKeyOverride.scope == scope,
            AnswerKeyOverride.scope_id == scope_id,
            AnswerKeyOverride.question_number == question_number,
        )
    )
    if row is None:
        row = AnswerKeyOverride(
            exam_id=exam_id,
            scope=scope,
            scope_id=scope_id,
            question_number=question_number,
            updated_at=datetime.utcnow(),
        )
        db.add(row)
    row.correct_answer = correct
    row.accepted_answers = accepted
    row.updated_by_id = user_id
    row.updated_at = datetime.utcnow()


async def apply_edit(db: AsyncSession, user: User, payload: dict[str, Any]) -> dict[str, Any]:
    exam = await latest_edit_exam(db, user)
    if exam is None or int(payload.get("exam_id") or 0) != exam.id:
        raise HTTPException(status_code=400, detail="Redaktə yalnız nəticəsi çıxmış son imtahanda olur")
    mode = str(payload.get("mode") or "")
    kind = str(payload.get("kind") or "")
    qn = int(payload.get("question_number") or 0)
    if mode not in ("individual", "general") or kind not in ("mark", "key", "grade") or qn < 1:
        raise HTTPException(status_code=400, detail="Redaktə növü düzgün deyil")
    board_questions = (await edit_board(db, user))["questions"]
    qmeta = next((q for q in board_questions if int(q["question_number"]) == qn), None)
    if qmeta is None:
        raise HTTPException(status_code=404, detail="Sual tapılmadı")
    if kind == "grade" and qmeta["kind"] != "open":
        raise HTTPException(status_code=400, detail="Bal yalnız açıq suala yazılır")
    if kind in ("mark", "key") and qmeta["kind"] == "open":
        raise HTTPException(status_code=400, detail="Açıq sualda işarə və açar dəyişmir, bal yazılır")

    rows = await _visible_result_rows(db, user, exam.id)
    if mode == "individual":
        sid = int(payload.get("student_id") or 0)
        rows = [row for row in rows if row[0].student_id == sid]
        if not rows:
            raise HTTPException(status_code=403, detail="Bu şagird sizin redaktə əhatənizdə deyil")
    results = [row[0] for row in rows]
    if not results:
        raise HTTPException(status_code=400, detail="Redaktə üçün şagird yoxdur")

    if kind == "mark":
        mark = _norm_answer(payload.get("value"))
        for result in results:
            merged = merge_corrected_mcqs(result.detected_answers or {}, {f"Q{qn}": mark})
            result.detected_answers = merged
            db.add(ManualCorrection(scan_result_id=result.id, corrected_answers={f"Q{qn}": mark}, corrected_by=user.id))
    elif kind == "key":
        correct = _norm_answer(payload.get("value"))
        if not correct:
            raise HTTPException(status_code=400, detail="Cavab açarı boş ola bilməz")
        accepted = _extras(payload.get("extra_answers"), correct)
        if user.role == UserRole.ADMIN and mode == "general":
            keys = list((await db.scalars(select(AnswerKey).where(AnswerKey.exam_id == exam.id, AnswerKey.question_number == qn))).all())
            if not keys:
                raise HTTPException(status_code=404, detail="Bu sualın cavab açarı yoxdur")
            for key in keys:
                key.correct_answer = correct
                key.accepted_answers = accepted
        elif mode == "individual":
            await _upsert_override(
                db,
                exam_id=exam.id,
                scope="student",
                scope_id=int(results[0].student_id),
                question_number=qn,
                correct=correct,
                accepted=accepted,
                user_id=user.id,
            )
        else:
            cids = await _manager_course_ids(db, user)
            if not cids:
                raise HTTPException(status_code=403, detail="Menecerin kursu yoxdur")
            for cid in cids:
                await _upsert_override(
                    db,
                    exam_id=exam.id,
                    scope="course",
                    scope_id=cid,
                    question_number=qn,
                    correct=correct,
                    accepted=accepted,
                    user_id=user.id,
                )
    else:
        if payload.get("points") is None:
            raise HTTPException(status_code=400, detail="Açıq sual balı yazılmayıb")
        points = float(payload.get("points"))
        question = await db.scalar(select(Question).where(Question.exam_id == exam.id, Question.order_index == qn))
        max_pts = float(question.points or 1) if question is not None else 1.0
        if points < 0 or points > max_pts + 1e-6:
            raise HTTPException(status_code=400, detail=f"Bal 0–{max_pts} aralığında olmalıdır")
        for result in results:
            grade = await db.scalar(
                select(EssayGrade).where(EssayGrade.scan_result_id == result.id, EssayGrade.question_number == qn)
            )
            if grade is None:
                grade = EssayGrade(
                    scan_result_id=result.id,
                    question_id=question.id if question is not None else None,
                    question_number=qn,
                    max_points=max_pts,
                )
                db.add(grade)
            grade.awarded_points = points
            grade.max_points = max_pts
            grade.graded_by = user.id
            grade.graded_at = datetime.utcnow()

    await db.flush()
    for result in results:
        await rescore_result(db, exam, result)
    await db.commit()
    return await edit_board(db, user)
