"""İmtahan / sessiya silinməsi — FK asılılıqlarını əvvəlcədən təmizlə."""

from __future__ import annotations

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    AnswerSheetTemplate,
    CourseExamListing,
    EssayGrade,
    Exam,
    ExamB2cSaleCourse,
    ExamSaleApplication,
    ExamTicket,
    ManualCorrection,
    ScanResult,
    ScanSession,
)


async def delete_block_reason(db: AsyncSession, exam_ids: list[int], fallback: str) -> str:
    """Silinməni bağlayan satış qeydlərini adi dillə izah edir."""
    if not exam_ids:
        return fallback
    apps = await db.scalar(
        select(func.count()).select_from(ExamSaleApplication).where(ExamSaleApplication.exam_id.in_(exam_ids))
    )
    listings = await db.scalar(
        select(func.count()).select_from(CourseExamListing).where(CourseExamListing.exam_id.in_(exam_ids))
    )
    parts = []
    if apps:
        parts.append(f"{apps} şagird müraciəti/alışı var")
    if listings:
        parts.append(f"{listings} kursda satışa çıxarılıb")
    if not parts:
        return fallback
    return "Silinmədi: " + ", ".join(parts) + ". Satış qeydləri qorunur."


async def purge_exams(db: AsyncSession, exam_ids: list[int]) -> None:
    """Verilmiş imtahan ID-lərini və skan/şablon asılılıqlarını silir."""
    if not exam_ids:
        return

    session_ids = list(
        (await db.scalars(select(ScanSession.id).where(ScanSession.exam_id.in_(exam_ids)))).all()
    )
    if session_ids:
        result_ids = list(
            (await db.scalars(select(ScanResult.id).where(ScanResult.session_id.in_(session_ids)))).all()
        )
        if result_ids:
            await db.execute(delete(ManualCorrection).where(ManualCorrection.scan_result_id.in_(result_ids)))
            await db.execute(delete(EssayGrade).where(EssayGrade.scan_result_id.in_(result_ids)))
            await db.execute(delete(ScanResult).where(ScanResult.id.in_(result_ids)))
        await db.execute(delete(ScanSession).where(ScanSession.id.in_(session_ids)))

    await db.execute(delete(ExamB2cSaleCourse).where(ExamB2cSaleCourse.exam_id.in_(exam_ids)))
    await db.execute(delete(AnswerSheetTemplate).where(AnswerSheetTemplate.exam_id.in_(exam_ids)))
    await db.execute(
        update(ExamTicket).where(ExamTicket.exam_id.in_(exam_ids)).values(exam_id=None)
    )
    await db.execute(delete(Exam).where(Exam.id.in_(exam_ids)))
