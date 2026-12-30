"""Sessiyanı sata bilən kurslar və onların fərdi tarifi.

Sessiyada heç bir kurs seçilməyibsə hamı ümumi tariflə satır; seçilibsə yalnız seçilənlər.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Exam, ExamSessionCourse


async def session_course_rows(db: AsyncSession, session_id: int) -> list[ExamSessionCourse]:
    return list(
        (
            await db.scalars(
                select(ExamSessionCourse)
                .where(ExamSessionCourse.session_id == int(session_id))
                .order_by(ExamSessionCourse.course_id.asc())
            )
        ).all()
    )


async def _restriction(db: AsyncSession, exam: Exam | None, course_id: int) -> tuple[bool, ExamSessionCourse | None]:
    session_id = getattr(exam, "session_id", None)
    if exam is None or session_id is None or exam.course_id is not None:
        return False, None
    rows = await session_course_rows(db, int(session_id))
    if not rows:
        return False, None
    return True, next((r for r in rows if int(r.course_id) == int(course_id)), None)


async def course_may_sell_exam(db: AsyncSession, exam: Exam | None, course_id: int) -> bool:
    restricted, row = await _restriction(db, exam, course_id)
    return not restricted or row is not None


async def course_list_price(db: AsyncSession, exam: Exam | None, course_id: int) -> float:
    if exam is None:
        return 0.0
    _, row = await _restriction(db, exam, course_id)
    if row is not None and row.per_ticket_amount is not None:
        return max(0.0, float(row.per_ticket_amount))
    return max(0.0, float(exam.list_price_amount or 0))


async def course_scan_price_cents(db: AsyncSession, exam_id: int | None, course_id: int) -> int | None:
    if exam_id is None:
        return None
    from app.services.course_sale_access import sale_access

    exam = await db.get(Exam, int(exam_id))
    _, row = await _restriction(db, exam, course_id)
    acc = await sale_access(db, exam, course_id)
    if acc is not None and (acc.explicit or acc.mode == "ticket"):
        return acc.scan_cents
    if row is None or row.per_scan_amount is None:
        return None
    return max(0, round(float(row.per_scan_amount) * 100))


def course_scan_price_cents_sync(db, exam_id: int | None, course_id: int) -> int | None:
    if exam_id is None:
        return None
    exam = db.get(Exam, int(exam_id))
    session_id = getattr(exam, "session_id", None)
    if exam is None or session_id is None or exam.course_id is not None:
        return None
    from app.services.course_sale_access import sale_access_sync

    acc = sale_access_sync(db, exam, course_id)
    if acc is not None and (acc.explicit or acc.mode == "ticket"):
        return acc.scan_cents
    row = db.get(ExamSessionCourse, (int(session_id), int(course_id)))
    if row is None or row.per_scan_amount is None:
        return None
    return max(0, round(float(row.per_scan_amount) * 100))
