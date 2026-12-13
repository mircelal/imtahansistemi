"""ticket_sitting — bilet sitting platform imtahan vaxtından üstündür."""

from datetime import datetime

from app.models.entities import Exam, ExamTicket
from app.services.ticket_event import ticket_sitting


def test_ticket_sitting_prefers_ticket_event():
    exam = Exam(
        id=1,
        title="Platform",
        scheduled_at=datetime(2026, 11, 15, 10, 0),
        venue="Mərkəz",
        city="Bakı",
    )
    ticket = ExamTicket(
        id=2,
        course_id=5,
        exam_id=1,
        title="Bilet",
        event_starts_at=datetime(2026, 11, 16, 15, 0),
        event_venue="Kurs binası",
        event_city="Sumqayıt",
    )
    at, venue, city = ticket_sitting(ticket, exam)
    assert at == ticket.event_starts_at
    assert venue == "Kurs binası"
    assert city == "Sumqayıt"


def test_ticket_sitting_falls_back_to_exam():
    exam = Exam(
        id=1,
        title="Platform",
        scheduled_at=datetime(2026, 11, 15, 10, 0),
        venue="Mərkəz",
        city="Bakı",
    )
    ticket = ExamTicket(id=2, course_id=5, exam_id=1, title="Bilet")
    at, venue, city = ticket_sitting(ticket, exam)
    assert at == exam.scheduled_at
    assert venue == "Mərkəz"
    assert city == "Bakı"
