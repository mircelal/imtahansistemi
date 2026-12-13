"""Seed rich demo data for FIN 569VNQT (jalal@mir.az).

Creates platform marketplace exams (upcoming + live), confirmed tickets,
past exam attempts with graded results and subject breakdowns.
Idempotent: skips if marker exam title already exists.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select

from app.database_sync import SyncSessionLocal
from app.models.entities import (
    Course,
    Exam,
    ExamCategory,
    ExamDeliveryMode,
    ExamTicket,
    ExamVenue,
    ResultStatus,
    ScanResult,
    ScanSession,
    SessionStatus,
    Student,
    TicketOrder,
    TicketOrderStatus,
    User,
    UserRole,
)

MARKER = "[DEMO-569VNQT]"


def _grading(subjects: list[tuple[str, str]]) -> dict:
    return {
        "subjects": [{"code": c, "name": n} for c, n in subjects],
        "question_blocks": [],
    }


def _breakdown(rows: dict[str, tuple[float, float]]) -> dict:
    return {
        "by_subject_raw": {
            code: {"earned": earned, "max": mx} for code, (earned, mx) in rows.items()
        }
    }


def main() -> None:
    db = SyncSessionLocal()
    try:
        user = db.scalar(select(User).where(User.fin_code == "569VNQT"))
        if user is None:
            raise SystemExit("User FIN 569VNQT not found")
        if user.role != UserRole.STUDENT:
            raise SystemExit(f"User {user.id} is not student")

        existing = db.scalar(select(Exam).where(Exam.title.like(f"{MARKER}%")).limit(1))
        if existing is not None:
            print(f"Already seeded (exam id={existing.id}). Abort.")
            return

        student = db.get(Student, user.linked_student_id) if user.linked_student_id else None
        if student is None:
            student = Student(
                course_id=1,
                student_number="390316",
                full_name=user.full_name or "Demo Şagird",
            )
            db.add(student)
            db.flush()
            user.linked_student_id = student.id
        else:
            student.course_id = student.course_id or 1
            student.full_name = user.full_name or student.full_name

        course = db.get(Course, 1) or db.scalar(select(Course).limit(1))
        if course is None:
            raise SystemExit("No course available for tickets")

        admin = db.scalar(select(User).where(User.role == UserRole.ADMIN))
        operator_id = admin.id if admin else user.id

        # Profile polish
        user.bio = (
            "11-ci sinif — buraxılış və blok imtahanlarına hazırlaşıram. "
            "Məqsəd: riyaziyyat və fizika üzrə 80%+"
        )
        user.school_name = "Bakı şəhəri 145 nömrəli tam orta məktəb"
        user.grade_label = "11-ci sinif"
        user.phone = user.phone or "+994501112233"
        user.preferred_region_id = 1
        user.preferred_area_id = 9  # Nəsimi

        # Venues
        v1 = ExamVenue(
            area_id=9,
            name="DİM Bakı İmtahan Mərkəzi — Nəsimi",
            address="Nəsimi rayonu, Azadlıq pr. 28",
            latitude=40.3895,
            longitude=49.8420,
            is_active=True,
        )
        v2 = ExamVenue(
            area_id=8,
            name="Akademik Kitabxana İmtahan Zalı",
            address="Nərimanov, Atatürk pr. 12",
            latitude=40.4035,
            longitude=49.8705,
            is_active=True,
        )
        v3 = ExamVenue(
            area_id=6,
            name="İçərişəhər Təhsil Kompleksi",
            address="Səbail, İçərişəhər",
            latitude=40.3661,
            longitude=49.8352,
            is_active=True,
        )
        db.add_all([v1, v2, v3])
        db.flush()

        now = datetime.utcnow()
        subjects_blok = [("MATH", "Riyaziyyat"), ("PHYS", "Fizika"), ("CHEM", "Kimya")]
        subjects_burax = [("AZ", "Azərbaycan dili"), ("MATH", "Riyaziyyat"), ("FL", "Xarici dil")]

        # --- Past exams (ended) with results ---
        past_specs = [
            {
                "title": f"{MARKER} Buraxılış sınağı — Mart 2026",
                "desc": "11-ci sinif buraxılış imtahanı sınaq nəticəsi.",
                "scheduled": now - timedelta(days=55),
                "ends": now - timedelta(days=55, hours=-3),
                "category": ExamCategory.BURAXILIS.value,
                "venue": v1,
                "city": "Bakı",
                "q": 60,
                "subjects": subjects_burax,
                "score": 48.0,
                "max": 60.0,
                "bd": {"AZ": (16, 20), "MATH": (18, 20), "FL": (14, 20)},
                "price": 15.0,
            },
            {
                "title": f"{MARKER} Blok (I qrup) — Aprel 2026",
                "desc": "Riyaziyyat–fizika–kimya blok sınağı.",
                "scheduled": now - timedelta(days=28),
                "ends": now - timedelta(days=28, hours=-3),
                "category": ExamCategory.BLOK.value,
                "venue": v2,
                "city": "Bakı",
                "q": 90,
                "subjects": subjects_blok,
                "score": 71.5,
                "max": 90.0,
                "bd": {"MATH": (28, 30), "PHYS": (24, 30), "CHEM": (19.5, 30)},
                "price": 25.0,
            },
            {
                "title": f"{MARKER} Sinif yoxlaması — May 2026",
                "desc": "Kursdaxili riyaziyyat və fizika yoxlaması.",
                "scheduled": now - timedelta(days=10),
                "ends": now - timedelta(days=10, hours=-2),
                "category": ExamCategory.SINIF.value,
                "venue": v3,
                "city": "Bakı",
                "q": 40,
                "subjects": [("MATH", "Riyaziyyat"), ("PHYS", "Fizika")],
                "score": 34.0,
                "max": 40.0,
                "bd": {"MATH": (18, 20), "PHYS": (16, 20)},
                "price": 10.0,
            },
        ]

        past_exams: list[Exam] = []
        for spec in past_specs:
            ex = Exam(
                course_id=None,
                title=spec["title"],
                description=spec["desc"],
                question_count=spec["q"],
                options_per_question=5,
                columns_count=4,
                grading_config=_grading(spec["subjects"]),
                exam_category=spec["category"],
                scheduled_at=spec["scheduled"],
                ends_at=spec["ends"],
                delivery_mode=ExamDeliveryMode.IN_PERSON.value,
                venue=spec["venue"].name,
                city=spec["city"],
                region_id=1,
                area_id=spec["venue"].area_id,
                venue_id=spec["venue"].id,
                list_price_amount=spec["price"],
                list_price_currency="AZN",
                is_active=True,
                created_by_id=operator_id,
            )
            db.add(ex)
            db.flush()
            past_exams.append(ex)

            ticket = ExamTicket(
                course_id=course.id,
                exam_id=ex.id,
                title=f"Standart bilet — {ex.title.replace(MARKER + ' ', '')}",
                description="Demo bilet",
                price_amount=spec["price"],
                currency="AZN",
                quota=200,
                is_active=True,
            )
            db.add(ticket)
            db.flush()

            order = TicketOrder(
                ticket_id=ticket.id,
                buyer_name=user.full_name,
                buyer_email=user.email,
                buyer_phone=user.phone,
                quantity=1,
                status=TicketOrderStatus.CONFIRMED,
                student_id=student.id,
                payment_method="demo",
                cashier_name="Demo kassa",
            )
            db.add(order)

            sess = ScanSession(
                exam_id=ex.id,
                operator_id=operator_id,
                status=SessionStatus.DONE,
                total_images=1,
                processed_images=1,
                created_at=spec["scheduled"] + timedelta(hours=4),
                finished_at=spec["scheduled"] + timedelta(hours=5),
            )
            db.add(sess)
            db.flush()

            result = ScanResult(
                session_id=sess.id,
                student_id=student.id,
                image_path=f"demo/569vnqt/exam-{ex.id}.jpg",
                detected_answers={"demo": True},
                score=spec["score"],
                max_score=spec["max"],
                score_breakdown=_breakdown(spec["bd"]),
                status=ResultStatus.OK,
                processed_at=spec["scheduled"] + timedelta(hours=6),
            )
            db.add(result)

            # Cohort peers for ranking (2 fake students results)
            for i, (sc, mx) in enumerate([(spec["score"] * 0.85, spec["max"]), (spec["score"] * 1.05, spec["max"])]):
                peer = db.scalar(
                    select(Student).where(Student.student_number == f"DEMO569-{i+1}")
                )
                if peer is None:
                    peer = Student(
                        course_id=course.id,
                        student_number=f"DEMO569-{i+1}",
                        full_name=f"Demo İştirakçı {i+1}",
                    )
                    db.add(peer)
                    db.flush()
                peer_score = min(float(mx), max(0.0, float(sc)))
                db.add(
                    ScanResult(
                        session_id=sess.id,
                        student_id=peer.id,
                        image_path=f"demo/peer-{peer.id}.jpg",
                        detected_answers={},
                        score=round(peer_score, 1),
                        max_score=float(mx),
                        score_breakdown=_breakdown(
                            {k: (round(v[0] * (0.85 + 0.2 * i), 1), v[1]) for k, v in spec["bd"].items()}
                        ),
                        status=ResultStatus.OK,
                        processed_at=spec["scheduled"] + timedelta(hours=6, minutes=10 + i),
                    )
                )

        # --- Upcoming / live marketplace exams ---
        live = Exam(
            course_id=None,
            title=f"{MARKER} Yay buraxılış qeydiyyatı — açıq",
            description="Canlı qeydiyyat. Bakı Nəsimi mərkəzi. Kontingent məhduddur.",
            question_count=60,
            options_per_question=5,
            columns_count=4,
            grading_config=_grading(subjects_burax),
            exam_category=ExamCategory.BURAXILIS.value,
            scheduled_at=now - timedelta(hours=2),
            ends_at=now + timedelta(days=14),
            seat_quota=120,
            delivery_mode=ExamDeliveryMode.IN_PERSON.value,
            venue=v1.name,
            city="Bakı",
            region_id=1,
            area_id=v1.area_id,
            venue_id=v1.id,
            list_price_amount=18.0,
            list_price_currency="AZN",
            is_active=True,
            created_by_id=operator_id,
        )
        upcoming = Exam(
            course_id=None,
            title=f"{MARKER} Blok sınağı — Avqust 2026",
            description="Qeydiyyat tezliklə açılacaq. Nərimanov mərkəzi.",
            question_count=90,
            options_per_question=5,
            columns_count=5,
            grading_config=_grading(subjects_blok),
            exam_category=ExamCategory.BLOK.value,
            scheduled_at=now + timedelta(days=21),
            ends_at=now + timedelta(days=21, hours=4),
            seat_quota=200,
            delivery_mode=ExamDeliveryMode.IN_PERSON.value,
            venue=v2.name,
            city="Bakı",
            region_id=1,
            area_id=v2.area_id,
            venue_id=v2.id,
            list_price_amount=28.0,
            list_price_currency="AZN",
            is_active=True,
            created_by_id=operator_id,
        )
        gence = Exam(
            course_id=None,
            title=f"{MARKER} Gəncə regional sınaq",
            description="Regional buraxılış sınağı — Gəncə mərkəzi.",
            question_count=50,
            options_per_question=5,
            columns_count=4,
            grading_config=_grading(subjects_burax),
            exam_category=ExamCategory.QEBUL.value,
            scheduled_at=now + timedelta(days=7),
            ends_at=now + timedelta(days=7, hours=3),
            seat_quota=80,
            delivery_mode=ExamDeliveryMode.IN_PERSON.value,
            venue="Gəncə Təhsil Mərkəzi",
            city="Gəncə",
            region_id=3,
            area_id=None,
            venue_id=None,
            list_price_amount=12.0,
            list_price_currency="AZN",
            is_active=True,
            created_by_id=operator_id,
        )
        db.add_all([live, upcoming, gence])
        db.flush()

        for ex, price, title in [
            (live, 18.0, "Standart bilet — Yay buraxılış"),
            (upcoming, 28.0, "Erkən bilet — Blok Avqust"),
            (gence, 12.0, "Regional bilet — Gəncə"),
        ]:
            t = ExamTicket(
                course_id=course.id,
                exam_id=ex.id,
                title=title,
                description="Marketplace demo bileti",
                price_amount=price,
                currency="AZN",
                quota=150,
                starts_at=now - timedelta(days=1),
                ends_at=ex.ends_at,
                is_active=True,
            )
            db.add(t)
            db.flush()
            if ex is live:
                # upcoming ticket already purchased (no result yet)
                db.add(
                    TicketOrder(
                        ticket_id=t.id,
                        buyer_name=user.full_name,
                        buyer_email=user.email,
                        buyer_phone=user.phone,
                        quantity=1,
                        status=TicketOrderStatus.CONFIRMED,
                        student_id=student.id,
                        payment_method="demo",
                        cashier_name="Online",
                    )
                )

        db.commit()
        print("OK seeded for", user.fin_code, "student_id=", student.id)
        print("past exams:", [e.id for e in past_exams])
        print("live/upcoming:", live.id, upcoming.id, gence.id)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
