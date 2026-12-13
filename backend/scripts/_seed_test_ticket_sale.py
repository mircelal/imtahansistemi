
"""One-off: TEST exam + course retail ticket for live ticket-sales tryout."""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select, text

from app.database_sync import SyncSessionLocal
from app.models.entities import Course, Exam, ExamDeliveryMode, ExamTicket, User, UserRole

MARKER = "TEST — Bilet satışı"
TICKET_TITLE = "TEST — Pərakəndə bilet"


def main() -> None:
    db = SyncSessionLocal()
    try:
        admin = db.scalar(select(User).where(User.role == UserRole.ADMIN).order_by(User.id.asc()))
        if admin is None:
            raise SystemExit("No admin user in DB")

        course = db.scalar(
            select(Course)
            .where(Course.is_active.is_(True), Course.manager_id.is_not(None))
            .order_by(Course.id.asc())
        )
        if course is None:
            raise SystemExit("No active course with manager")

        now = datetime.utcnow()
        scheduled = now + timedelta(days=7)
        ends = scheduled + timedelta(hours=3)

        exam = db.scalar(select(Exam).where(Exam.title == MARKER).order_by(Exam.id.desc()))
        if exam is None:
            exam = Exam(
                course_id=None,
                title=MARKER,
                description=(
                    "TEST tədbiri — onlayn checkout, kursdan al (pickup) və panel FIN POS yoxlamaq üçün."
                ),
                question_count=40,
                options_per_question=5,
                columns_count=4,
                negative_marking=False,
                negative_ratio=0.0,
                grading_config={},
                grading_policy={},
                exam_category="custom",
                scheduled_at=scheduled,
                ends_at=ends,
                seat_quota=80,
                resale_enabled=True,
                delivery_mode=ExamDeliveryMode.IN_PERSON.value,
                venue="TEST imtahan zalı",
                city="Bakı",
                list_price_amount=10.0,
                list_price_currency="AZN",
                is_active=True,
                created_by_id=admin.id,
            )
            db.add(exam)
            db.flush()
            exam_action = "created"
        else:
            exam.resale_enabled = True
            exam.list_price_amount = 10.0
            exam.list_price_currency = "AZN"
            exam.seat_quota = exam.seat_quota or 80
            exam.is_active = True
            exam.course_id = None
            exam.scheduled_at = exam.scheduled_at or scheduled
            exam.ends_at = exam.ends_at or ends
            exam.delivery_mode = ExamDeliveryMode.IN_PERSON.value
            exam_action = "updated"

        ticket = db.scalar(
            select(ExamTicket).where(
                ExamTicket.exam_id == exam.id,
                ExamTicket.course_id == course.id,
                ExamTicket.title == TICKET_TITLE,
            )
        )
        if ticket is None:
            ticket = ExamTicket(
                course_id=course.id,
                exam_id=exam.id,
                title=TICKET_TITLE,
                description="TEST pərakəndə bilet — rəsmi 10 AZN, satış 15 AZN (5 AZN kurs cüzdanına).",
                price_amount=15.0,
                currency="AZN",
                quota=40,
                starts_at=now - timedelta(hours=1),
                ends_at=ends + timedelta(days=1),
                is_active=True,
            )
            db.add(ticket)
            db.flush()
            ticket_action = "created"
        else:
            ticket.price_amount = 15.0
            ticket.currency = "AZN"
            ticket.quota = ticket.quota or 40
            ticket.starts_at = now - timedelta(hours=1)
            ticket.ends_at = ends + timedelta(days=1)
            ticket.is_active = True
            ticket_action = "updated"

        # Contact columns (migration 0041); raw SQL so older ORM still works.
        db.execute(
            text(
                "UPDATE courses SET "
                "address = COALESCE(NULLIF(address, ''), :address), "
                "phone = COALESCE(NULLIF(phone, ''), :phone), "
                "email = COALESCE(NULLIF(email, ''), :email), "
                "map_url = COALESCE(NULLIF(map_url, ''), :map_url) "
                "WHERE id = :cid"
            ),
            {
                "cid": course.id,
                "address": "Bakı, Nəsimi rayonu, TEST küç. 1 (pickup)",
                "phone": "+994501112233",
                "email": "pickup@demo-kurs.test",
                "map_url": "https://maps.google.com/?q=Baku",
            },
        )

        db.commit()

        contacts = db.execute(
            text("SELECT address, phone, email, map_url FROM courses WHERE id = :id"),
            {"id": course.id},
        ).one()

        fin_user = db.execute(
            text(
                "SELECT id, email, role, full_name, fin_code, linked_student_id "
                "FROM users WHERE fin_code = '569VNQT'"
            )
        ).first()

        print("OK")
        print(f"exam_id={exam.id} exam_action={exam_action} title={exam.title}")
        print(f"ticket_id={ticket.id} ticket_action={ticket_action} title={ticket.title}")
        print(f"course_id={course.id} course_name={course.name}")
        print(f"list_price={exam.list_price_amount} {exam.list_price_currency}")
        print(f"retail_price={ticket.price_amount} {ticket.currency}")
        print(f"resale_enabled={exam.resale_enabled} seat_quota={exam.seat_quota} ticket_quota={ticket.quota}")
        print(f"scheduled_at={exam.scheduled_at} ticket_starts={ticket.starts_at} ticket_ends={ticket.ends_at}")
        print(f"admin_id={admin.id} admin_email={admin.email} admin_role={admin.role}")
        print(f"course_contacts={tuple(contacts)}")
        print(f"fin_569VNQT={tuple(fin_user) if fin_user else None}")
        print(f"public_url=/biletle/{ticket.id}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
