"""Satılmış biletlər üçün A3 qatlama kitabça üz qapağı PDF-ləri."""

from __future__ import annotations

from dataclasses import dataclass

import fitz
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Course, Exam, ExamTicket, Student, TicketOrder, User
from app.services.booklet_layout_spec import resolve_booklet_config
from app.services.exam_branding import load_header_logo_reader_for_exam
from app.services.question_booklet_pdf import generate_booklet_fold_cover_a3_pdf


@dataclass
class CoverOrderRow:
    order: TicketOrder
    ticket: ExamTicket
    exam: Exam | None
    course: Course
    student: Student | None
    account: User | None


async def load_cover_orders(db: AsyncSession, order_ids: list[int]) -> list[CoverOrderRow]:
    if not order_ids:
        return []
    rows = (
        await db.execute(
            select(TicketOrder, ExamTicket, Exam, Course, Student, User)
            .join(ExamTicket, ExamTicket.id == TicketOrder.ticket_id)
            .join(Course, Course.id == ExamTicket.course_id)
            .outerjoin(Exam, Exam.id == ExamTicket.exam_id)
            .outerjoin(Student, Student.id == TicketOrder.student_id)
            .outerjoin(User, User.linked_student_id == Student.id)
            .where(TicketOrder.id.in_(order_ids))
        )
    ).all()
    by_id = {
        order.id: CoverOrderRow(
            order=order,
            ticket=ticket,
            exam=exam,
            course=course,
            student=student,
            account=account,
        )
        for order, ticket, exam, course, student, account in rows
    }
    return [by_id[oid] for oid in order_ids if oid in by_id]


def _course_contact(course: Course) -> dict[str, str]:
    return {
        "course_address": (course.address or "").strip(),
        "course_phone": (course.phone or "").strip(),
        "course_email": (course.email or "").strip(),
        "course_map_url": (course.map_url or "").strip(),
    }


async def generate_ticket_order_covers_pdf(
    db: AsyncSession,
    *,
    rows: list[CoverOrderRow],
    variant: str = "A",
) -> bytes:
    """Hər bilet üçün bir A3 landscape səhifə: sol arxa (ünvan), sağ ön (qapaq)."""
    if not rows:
        raise ValueError("Seçilmiş bilet yoxdur")

    out = fitz.open()
    try:
        for row in rows:
            contact = _course_contact(row.course)
            exam = row.exam
            from app.services.ticket_helpers import sale_grade_level, sale_language_section

            student_kwargs = {
                "student_name": row.order.buyer_name,
                "fin_code": (row.account.fin_code if row.account else "") or "",
                "grade_level": sale_grade_level(row.student, exam),
                "language_section": getattr(row.order, "language_section", None)
                or sale_language_section(row.student, exam)
                or "",
                "institution": row.course.name,
                **contact,
            }
            if exam is None:
                pdf_bytes = generate_booklet_fold_cover_a3_pdf(
                    exam_title=row.ticket.title or "Bilet",
                    exam_code=f"TKT-{row.order.id}",
                    exam_id=0,
                    variant=variant,
                    **student_kwargs,
                )
            else:
                bc = resolve_booklet_config(dict(exam.grading_config or {}))
                logo_reader = await load_header_logo_reader_for_exam(db, exam)
                from app.services.datetime_utils import format_baku
                from app.services.ticket_event import ticket_sitting

                sitting_at, venue, city = ticket_sitting(row.ticket, exam)
                pdf_bytes = generate_booklet_fold_cover_a3_pdf(
                    exam_title=exam.title,
                    exam_code=f"IMT-{exam.id}",
                    exam_id=exam.id,
                    variant=variant,
                    organiser=str(bc.get("organiser") or ""),
                    sector=str(bc.get("sector") or ""),
                    exam_series=str(bc.get("exam_series") or ""),
                    scheduled_label=format_baku(sitting_at),
                    venue=venue or "",
                    city=city or "",
                    question_count=int(exam.question_count or 0),
                    logo_reader=logo_reader,
                    **student_kwargs,
                )
            with fitz.open(stream=pdf_bytes, filetype="pdf") as page_doc:
                out.insert_pdf(page_doc)
        return out.tobytes()
    finally:
        out.close()
