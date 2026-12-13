"""Online exams: duration, attempts, enrollments, essay grades

Revision ID: 20260719_0033
Revises: 20260719_0032
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20260719_0033"
down_revision = "20260719_0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("exams", sa.Column("duration_minutes", sa.Integer(), nullable=True))

    op.create_table(
        "online_exam_enrollments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exam_id", sa.Integer(), sa.ForeignKey("exams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id", ondelete="SET NULL"), nullable=True),
        sa.Column(
            "status",
            sa.Enum("pending", "confirmed", "cancelled", name="onlineenrollmentstatus"),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("amount_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="AZN"),
        sa.Column(
            "payment_intent_id",
            sa.Integer(),
            sa.ForeignKey("payment_intents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("exam_id", "user_id", name="uq_online_enroll_exam_user"),
    )
    op.create_index("ix_online_exam_enrollments_exam_id", "online_exam_enrollments", ["exam_id"])
    op.create_index("ix_online_exam_enrollments_user_id", "online_exam_enrollments", ["user_id"])
    op.create_index("ix_online_exam_enrollments_student_id", "online_exam_enrollments", ["student_id"])
    op.create_index("ix_online_exam_enrollments_status", "online_exam_enrollments", ["status"])
    op.create_index(
        "ix_online_exam_enrollments_payment_intent_id", "online_exam_enrollments", ["payment_intent_id"]
    )

    op.create_table(
        "exam_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exam_id", sa.Integer(), sa.ForeignKey("exams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id", ondelete="SET NULL"), nullable=True),
        sa.Column(
            "status",
            sa.Enum("in_progress", "submitted", "auto_submitted", name="examattemptstatus"),
            nullable=False,
            server_default="in_progress",
        ),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("deadline_at", sa.DateTime(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(), nullable=True),
        sa.Column("answers", sa.JSON(), nullable=False),
        sa.Column("proctor_events", sa.JSON(), nullable=False),
        sa.Column("leave_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("leave_seconds_total", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("max_score", sa.Float(), nullable=True),
        sa.Column("score_breakdown", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("exam_id", "user_id", name="uq_exam_attempts_exam_user"),
    )
    op.create_index("ix_exam_attempts_exam_id", "exam_attempts", ["exam_id"])
    op.create_index("ix_exam_attempts_user_id", "exam_attempts", ["user_id"])
    op.create_index("ix_exam_attempts_student_id", "exam_attempts", ["student_id"])
    op.create_index("ix_exam_attempts_status", "exam_attempts", ["status"])
    op.create_index("ix_exam_attempts_started_at", "exam_attempts", ["started_at"])
    op.create_index("ix_exam_attempts_deadline_at", "exam_attempts", ["deadline_at"])

    op.create_table(
        "online_essay_grades",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "attempt_id",
            sa.Integer(),
            sa.ForeignKey("exam_attempts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "question_id",
            sa.Integer(),
            sa.ForeignKey("questions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("question_number", sa.Integer(), nullable=False),
        sa.Column("awarded_points", sa.Float(), nullable=False, server_default="0"),
        sa.Column("max_points", sa.Float(), nullable=False, server_default="1"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("graded_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("graded_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("attempt_id", "question_id", name="uq_online_essay_attempt_question"),
    )
    op.create_index("ix_online_essay_grades_attempt_id", "online_essay_grades", ["attempt_id"])
    op.create_index("ix_online_essay_grades_question_id", "online_essay_grades", ["question_id"])


def downgrade() -> None:
    op.drop_table("online_essay_grades")
    op.drop_table("exam_attempts")
    op.drop_table("online_exam_enrollments")
    op.drop_column("exams", "duration_minutes")
    sa.Enum(name="examattemptstatus").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="onlineenrollmentstatus").drop(op.get_bind(), checkfirst=True)
