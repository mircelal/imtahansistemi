from __future__ import annotations

from io import BytesIO
from statistics import mean, pstdev

import openpyxl
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.student_course import result_of, staff_scope
from app.database import get_db
from app.deps import ensure_exam_access, ensure_course_access, get_current_user
from app.models.entities import AnswerKey, Exam, ResultStatus, ScanResult, ScanSession, Student, User, UserRole
from app.schemas.reports import ReportExamDetailOut, ReportOverviewOut
from app.services.report_analytics import (
    build_exam_report_detail,
    build_reports_overview,
    visible_scan_session_ids_for_exam,
)
from app.services.report_pdf import build_exam_report_pdf

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("/overview", response_model=ReportOverviewOut)
async def reports_overview(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Bütün əlçatan imtahanların xülasəsi — səhifə açılanda boş qalmır."""
    return await build_reports_overview(db, user)


@router.get("/exams/{exam_id}/detail", response_model=ReportExamDetailOut)
async def exam_report_detail(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Seçilmiş imtahan üçün tam analitika paneli."""
    exam = await ensure_exam_access(exam_id, user, db)
    sids = await visible_scan_session_ids_for_exam(db, user, exam)
    return await build_exam_report_detail(db, exam, session_ids=sids)


async def _build_summary(
    db: AsyncSession, exam_id: int, *, session_ids: list[int] | None = None
) -> dict:
    if session_ids is None:
        sessions = (await db.scalars(select(ScanSession.id).where(ScanSession.exam_id == exam_id))).all()
    else:
        sessions = list(session_ids)
    if not sessions:
        return {
            "average": 0,
            "minimum": 0,
            "maximum": 0,
            "std_dev": 0,
            "participation": 0,
            "unique_students": 0,
            "scan_rows": 0,
            "histogram": [],
        }
    rows = (
        await db.execute(
            select(ScanResult.score, ScanResult.student_id).where(ScanResult.session_id.in_(sessions))
        )
    ).all()
    values = [float(v) for v, _ in rows if v is not None]
    unique_students = len({sid for _, sid in rows if sid is not None})
    scan_rows = len(rows)
    if not values:
        return {
            "average": 0,
            "minimum": 0,
            "maximum": 0,
            "std_dev": 0,
            "participation": 0,
            "unique_students": 0,
            "scan_rows": 0,
            "histogram": [],
        }
    return {
        "average": mean(values),
        "minimum": min(values),
        "maximum": max(values),
        "std_dev": pstdev(values) if len(values) > 1 else 0,
        "participation": unique_students,
        "unique_students": unique_students,
        "scan_rows": scan_rows,
        "histogram": _score_histogram(values),
    }


async def _build_item_analysis(
    db: AsyncSession,
    exam_id: int,
    *,
    include_correct_answer: bool = True,
    session_ids: list[int] | None = None,
) -> dict:
    keys = (
        await db.scalars(
            select(AnswerKey)
            .where(AnswerKey.exam_id == exam_id, AnswerKey.variant == "A")
            .order_by(AnswerKey.question_number)
        )
    ).all()
    if session_ids is None:
        sessions = (await db.scalars(select(ScanSession.id).where(ScanSession.exam_id == exam_id))).all()
    else:
        sessions = list(session_ids)
    results: list[ScanResult] = []
    if sessions:
        results = (
            await db.scalars(select(ScanResult).where(ScanResult.session_id.in_(sessions)).order_by(ScanResult.id))
        ).all()
    items = []
    for k in keys:
        correct = 0
        attempted = 0
        for r in results:
            if r.status == ResultStatus.ERROR:
                continue
            ans = str(r.detected_answers.get(f"Q{k.question_number}", "") or "").strip().upper()
            ca = (k.correct_answer or "").strip().upper()
            if ans:
                attempted += 1
            if ans and ans == ca:
                correct += 1
        p = (correct / attempted) if attempted else 0.0
        item = {
            "question_number": k.question_number,
            "correct_count": correct,
            "attempted_count": attempted,
            "difficulty_p": round(p, 4),
        }
        if include_correct_answer:
            item["correct_answer"] = k.correct_answer
        items.append(item)
    return {"exam_id": exam_id, "items": items}


def _score_histogram(values: list[float], bins: int = 10) -> list[dict]:
    if not values:
        return []
    mn, mx = min(values), max(values)
    if mx == mn:
        return [{"from": mn, "to": mx, "count": len(values)}]
    step = (mx - mn) / bins
    out = [{"from": round(mn + i * step, 4), "to": round(mn + (i + 1) * step, 4), "count": 0} for i in range(bins)]
    for v in values:
        i = min(bins - 1, int((v - mn) / step)) if step > 0 else 0
        out[i]["count"] += 1
    return out


@router.get("/exams/{exam_id}/summary")
async def exam_summary(
    exam_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    exam = await ensure_exam_access(exam_id, user, db)
    sids = await visible_scan_session_ids_for_exam(db, user, exam)
    return await _build_summary(db, exam_id, session_ids=sids)


@router.get("/exams/{exam_id}/item-analysis")
async def item_analysis(
    exam_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    exam = await ensure_exam_access(exam_id, user, db)
    sids = await visible_scan_session_ids_for_exam(db, user, exam)
    # Operator cavab açarını görməməli (GET /answer-key ilə eyni siyasət)
    return await _build_item_analysis(
        db, exam_id, include_correct_answer=user.role != UserRole.OPERATOR, session_ids=sids
    )


@router.get("/students/{student_id}/history")
async def student_history(
    student_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    student = await db.get(Student, student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found")
    scope = await staff_scope(db, user, student_id)
    stmt = (
        select(ScanResult, ScanSession)
        .join(ScanSession, ScanResult.session_id == ScanSession.id)
        .where(ScanResult.student_id == student_id)
        .where(*([result_of(scope, ScanResult.student_id, ScanSession.exam_id)] if scope is not None else []))
        .order_by(ScanResult.processed_at.desc())
    )
    rows = (await db.execute(stmt)).all()
    history = [
        {
            "scan_result_id": r.id,
            "exam_id": s.exam_id,
            "session_id": s.id,
            "score": r.score,
            "max_score": r.max_score,
            "score_breakdown": r.score_breakdown,
            "status": r.status.value,
            "processed_at": r.processed_at.isoformat() if r.processed_at else None,
        }
        for r, s in rows
    ]
    return {"student_id": student_id, "history": history}


@router.get("/exams/{exam_id}/export/excel")
async def export_excel(
    exam_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    exam = await ensure_exam_access(exam_id, user, db)
    sids = await visible_scan_session_ids_for_exam(db, user, exam)
    if sids is None:
        sessions = (await db.scalars(select(ScanSession.id).where(ScanSession.exam_id == exam_id))).all()
    else:
        sessions = list(sids)
    results: list[ScanResult] = []
    if sessions:
        results = (
            await db.scalars(select(ScanResult).where(ScanResult.session_id.in_(sessions)).order_by(ScanResult.id))
        ).all()

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Nəticələr"
    headers = ["id", "session_id", "image_path", "score", "max_score", "status"] + [
        f"Q{i}" for i in range(1, exam.question_count + 1)
    ]
    ws.append(headers)
    for r in results:
        row = [
            r.id,
            r.session_id,
            r.image_path,
            r.score,
            r.max_score,
            r.status.value,
        ]
        for i in range(1, exam.question_count + 1):
            row.append(r.detected_answers.get(f"Q{i}", "") if r.detected_answers else "")
        ws.append(row)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    filename = f"imtahan-{exam_id}-neticeler.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/exams/{exam_id}/export/pdf")
async def export_pdf(
    exam_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    exam = await ensure_exam_access(exam_id, user, db)
    sids = await visible_scan_session_ids_for_exam(db, user, exam)
    detail = await build_exam_report_detail(db, exam, session_ids=sids)
    include_key = user.role != UserRole.OPERATOR
    if not include_key:
        items = (detail.get("item_analysis") or {}).get("items") or []
        for it in items:
            it.pop("correct_answer", None)

    pdf_bytes = build_exam_report_pdf(detail, include_correct_answer=include_key)
    filename = f"imtahan-{exam_id}-hesabat.pdf"
    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
