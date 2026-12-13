"""Kurs bileti üzrə keçirilmə (sitting) — platform imtahan vaxtından üstün tutulur."""

from __future__ import annotations

from datetime import datetime

from app.models.entities import Exam, ExamTicket


def ticket_sitting(
    ticket: ExamTicket | None,
    exam: Exam | None,
) -> tuple[datetime | None, str | None, str | None]:
    """(tarix/saat, məkan, şəhər) — bilet sitting, yoxdursa imtahan fallback."""
    if ticket is not None and ticket.event_starts_at is not None:
        venue = (ticket.event_venue or "").strip() or None
        city = (ticket.event_city or "").strip() or None
        if exam is not None:
            venue = venue or exam.venue
            city = city or exam.city
        return ticket.event_starts_at, venue, city
    if exam is not None:
        return exam.scheduled_at, exam.venue, exam.city
    return None, None, None
