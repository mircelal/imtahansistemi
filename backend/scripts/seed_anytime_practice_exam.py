"""Mövcud bank suallarından vaxtsız (anytime) pulsuz onlayn imtahan yarat."""

from __future__ import annotations

import sys

from sqlalchemy import select

from app.database_sync import SyncSessionLocal
from app.models.entities import (
    AnswerKey,
    BankQuestion,
    Exam,
    ExamDeliveryMode,
    Question,
    User,
    UserRole,
)


def main() -> int:
    title = "Özünü sına — vaxtsız təcrübə"
    with SyncSessionLocal() as db:
        admin = db.scalar(select(User).where(User.role == UserRole.ADMIN).order_by(User.id.asc()))
        if admin is None:
            print("Admin tapılmadı", file=sys.stderr)
            return 1

        banks = list(
            db.scalars(select(BankQuestion).order_by(BankQuestion.id.asc()).limit(20)).all()
        )
        if not banks:
            print("Bankda sual yoxdur", file=sys.stderr)
            return 1

        exam = Exam(
            course_id=None,
            title=title,
            description=(
                "Sərbəst vaxtsız onlayn imtahan. İstədiyiniz anda qeydiyyatdan keçib "
                "özünüzü sınaya bilərsiniz. Taymer start anından işləyir."
            ),
            question_count=len(banks),
            options_per_question=4,
            columns_count=2,
            negative_marking=False,
            negative_ratio=0.0,
            grading_config={},
            grading_policy={},
            exam_category="custom",
            scheduled_at=None,
            ends_at=None,
            resale_enabled=False,
            delivery_mode=ExamDeliveryMode.ONLINE.value,
            list_price_amount=0.0,
            list_price_currency="AZN",
            duration_minutes=45,
            max_leave_count=5,
            timing_mode="flexible",
            max_attempts=3,
            shuffle_questions=True,
            shuffle_options=True,
            navigation_mode="free",
            results_policy="immediate",
            is_active=True,
            created_by_id=admin.id,
        )
        db.add(exam)
        db.flush()

        for i, bank in enumerate(banks, start=1):
            q = Question(
                exam_id=exam.id,
                bank_question_id=bank.id,
                order_index=i,
                qtype=bank.qtype,
                stem=bank.stem,
                options=bank.options,
                points=float(bank.points or 1),
                metadata_json=dict(bank.metadata_json or {}),
            )
            db.add(q)
            db.flush()
            opts = bank.options if isinstance(bank.options, dict) else {}
            correct = str(opts.get("correct_key") or "A").strip().upper() or "A"
            db.add(
                AnswerKey(
                    exam_id=exam.id,
                    question_id=q.id,
                    question_number=i,
                    correct_answer=correct,
                    points=float(bank.points or 1),
                    accepted_answers=[],
                    tolerance=None,
                )
            )

        db.commit()
        print(
            f"OK exam_id={exam.id} title={exam.title!r} "
            f"questions={len(banks)} mode=online anytime flexible free"
        )
        print(f"Lobby: /exams/{exam.id}/online  (mobil) | admin: /exams/yarat?exam={exam.id}")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
