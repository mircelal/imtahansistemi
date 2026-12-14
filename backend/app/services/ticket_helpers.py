"""Bilet satışı üçün hesablanmış sahələr və platform kontingent yoxlaması."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Exam, ExamTicket, Student, TicketOrder, TicketOrderStatus
from app.schemas.tickets import ExamTicketOut
from app.services.ticket_split import exam_list_price


def compute_sale_status(
    ticket: ExamTicket,
    confirmed_count: int,
    *,
    now: datetime | None = None,
) -> str:
    now = now or datetime.utcnow()
    if ticket.quota is not None and confirmed_count >= ticket.quota:
        return "sold_out"
    if ticket.starts_at and ticket.starts_at > now:
        return "upcoming"
    if ticket.ends_at and ticket.ends_at < now:
        return "ended"
    if not ticket.is_active:
        return "ended"
    return "active"


_FOREIGN_LANGS = (
    ("ingilis", "İngilis"),
    ("alman", "Alman"),
    ("frans", "Fransız"),
    ("rus dili", "Rus"),
)


def detect_foreign_language(exam: Exam | None) -> str | None:
    """İmtahan başlığı və ya fənn siyahısından şagirdin xarici dilini çıxarır."""
    if exam is None:
        return None
    parts = [exam.title or "", exam.description or ""]
    subjects = (exam.grading_config or {}).get("subjects") or []
    if isinstance(subjects, list):
        for subject in subjects:
            if isinstance(subject, dict):
                parts.append(str(subject.get("title") or ""))
                parts.append(str(subject.get("code") or ""))
    blob = " ".join(parts).lower()
    for needle, label in _FOREIGN_LANGS:
        if needle in blob:
            return label
    return None


def sale_grade_level(student: Student | None, exam: Exam | None) -> int | None:
    if student is not None and student.grade_level is not None:
        return student.grade_level
    if exam is not None:
        return exam.grade_level
    return None


def sale_language_section(student: Student | None, exam: Exam | None) -> str | None:
    if student is not None and student.language_section:
        return student.language_section
    if exam is not None and exam.language_section:
        return exam.language_section
    return None


_FOREIGN_NEEDLES = {
    "ingilis": "%ingilis%",
    "alman": "%alman%",
    "fransiz": "%frans%",
    "rus": "%rus dili%",
}


def apply_sold_student_filters(
    q,
    *,
    grade_level: int | None = None,
    language_section: str | None = None,
    exam_category: str | None = None,
    foreign_language: str | None = None,
):
    if grade_level is not None:
        q = q.where(func.coalesce(Student.grade_level, Exam.grade_level) == grade_level)
    if language_section:
        q = q.where(
            func.lower(
                func.coalesce(TicketOrder.language_section, Student.language_section, Exam.language_section)
            )
            == language_section.strip().lower()
        )
    if exam_category and exam_category.strip():
        cat = exam_category.strip().lower()
        q = q.where(
            or_(
                func.lower(Exam.exam_category) == cat,
                func.lower(TicketOrder.sale_exam_type) == cat,
            )
        )
    lang_key = (foreign_language or "").strip().lower()
    needle = _FOREIGN_NEEDLES.get(lang_key)
    if needle:
        q = q.where(
            or_(
                TicketOrder.foreign_language == lang_key,
                Exam.title.ilike(needle),
                Exam.description.ilike(needle),
                cast(Exam.grading_config, String).ilike(needle),
            )
        )
    return q


def exam_scope(exam: Exam | None) -> str | None:
    if exam is None:
        return None
    return "platform" if exam.course_id is None else "course"


def exam_has_ended(exam: Exam, *, now: datetime | None = None) -> bool:
    now = now or datetime.utcnow()
    return bool(exam.ends_at and exam.ends_at < now)


async def confirmed_count_for_ticket(db: AsyncSession, ticket_id: int) -> int:
    n = await db.scalar(
        select(func.coalesce(func.sum(TicketOrder.quantity), 0)).where(
            TicketOrder.ticket_id == ticket_id,
            TicketOrder.status == TicketOrderStatus.CONFIRMED,
        )
    )
    return int(n or 0)


async def platform_exam_confirmed_total(db: AsyncSession, exam_id: int) -> int:
    totals = await platform_exam_confirmed_totals(db, [exam_id])
    return int(totals.get(exam_id, 0))


async def platform_exam_confirmed_totals(db: AsyncSession, exam_ids: list[int]) -> dict[int, int]:
    """Bir neçə platform imtahanı üçün təsdiqlənmiş bilet sayı (batch)."""
    ids = [int(i) for i in exam_ids if i is not None]
    if not ids:
        return {}
    rows = (
        await db.execute(
            select(ExamTicket.exam_id, func.coalesce(func.sum(TicketOrder.quantity), 0))
            .select_from(ExamTicket)
            .outerjoin(
                TicketOrder,
                (TicketOrder.ticket_id == ExamTicket.id)
                & (TicketOrder.status == TicketOrderStatus.CONFIRMED),
            )
            .where(ExamTicket.exam_id.in_(ids))
            .group_by(ExamTicket.exam_id)
        )
    ).all()
    out = {int(eid): 0 for eid in ids}
    for eid, total in rows:
        if eid is None:
            continue
        out[int(eid)] = int(total or 0)
    return out


async def ensure_platform_seat_quota(
    db: AsyncSession, exam: Exam, additional_quantity: int
) -> None:
    if exam.course_id is not None or exam.seat_quota is None:
        return
    total = await platform_exam_confirmed_total(db, exam.id)
    if total + additional_quantity > exam.seat_quota:
        raise ValueError("Platform imtahanının ümumi kontingenti dolub")


async def enrich_ticket(
    db: AsyncSession,
    ticket: ExamTicket,
    exam: Exam | None = None,
    confirmed: int | None = None,
) -> ExamTicketOut:
    if exam is None and ticket.exam_id is not None:
        exam = await db.get(Exam, ticket.exam_id)
    if confirmed is None:
        confirmed = await confirmed_count_for_ticket(db, ticket.id)
    remaining = None if ticket.quota is None else max(0, ticket.quota - confirmed)
    base = ExamTicketOut.model_validate(ticket)
    return base.model_copy(
        update={
            "confirmed_count": confirmed,
            "remaining_quota": remaining,
            "sale_status": compute_sale_status(ticket, confirmed),
            "exam_title": exam.title if exam else None,
            "exam_scope": exam_scope(exam),
            "list_price_amount": exam_list_price(exam),
            "checkout_url": f"/biletle/{ticket.id}",
        }
    )


async def enrich_tickets(db: AsyncSession, tickets: list[ExamTicket]) -> list[ExamTicketOut]:
    if not tickets:
        return []
    exam_ids = {t.exam_id for t in tickets if t.exam_id is not None}
    exams: dict[int, Exam] = {}
    if exam_ids:
        rows = (await db.scalars(select(Exam).where(Exam.id.in_(exam_ids)))).all()
        exams = {e.id: e for e in rows}
    ticket_ids = [t.id for t in tickets]
    counts_rows = (
        await db.execute(
            select(TicketOrder.ticket_id, func.coalesce(func.sum(TicketOrder.quantity), 0))
            .where(
                TicketOrder.ticket_id.in_(ticket_ids),
                TicketOrder.status == TicketOrderStatus.CONFIRMED,
            )
            .group_by(TicketOrder.ticket_id)
        )
    ).all()
    counts = {int(tid): int(cnt) for tid, cnt in counts_rows}
    out: list[ExamTicketOut] = []
    for t in tickets:
        exam = exams.get(t.exam_id) if t.exam_id else None
        confirmed = counts.get(t.id, 0)
        remaining = None if t.quota is None else max(0, (t.quota or 0) - confirmed)
        base = ExamTicketOut.model_validate(t)
        out.append(
            base.model_copy(
                update={
                    "confirmed_count": confirmed,
                    "remaining_quota": remaining,
                    "sale_status": compute_sale_status(t, confirmed),
                    "exam_title": exam.title if exam else None,
                    "exam_scope": exam_scope(exam),
                    "list_price_amount": exam_list_price(exam),
                    "checkout_url": f"/biletle/{t.id}",
                }
            )
        )
    return out


async def resolve_student_for_order(
    db: AsyncSession, course_id: int, buyer_name: str, buyer_phone: str | None
) -> int | None:
    """Təsdiqlənmiş sifariş üçün kurs şagirdinə bağlantı (kod/telefon, sonra ad)."""
    import re

    if buyer_phone:
        digits = re.sub(r"\D", "", buyer_phone.strip())
        if len(digits) == 6:
            row = await db.scalar(
                select(Student.id).where(
                    Student.course_id == course_id,
                    Student.student_number == digits,
                )
            )
            if row is not None:
                return int(row)
    name = (buyer_name or "").strip()
    if not name:
        return None
    row = await db.scalar(
        select(Student.id)
        .where(Student.course_id == course_id, Student.full_name.ilike(name))
        .limit(1)
    )
    return int(row) if row is not None else None
