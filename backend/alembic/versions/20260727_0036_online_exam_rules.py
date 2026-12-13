"""Online exam rules engine: timing, attempts, shuffle, navigation, results, pool

Revision ID: 20260727_0036
Revises: 20260727_0035
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20260727_0036"
down_revision = "20260727_0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "exams",
        sa.Column("timing_mode", sa.String(length=16), nullable=False, server_default="sync"),
    )
    op.add_column(
        "exams",
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "exams",
        sa.Column("shuffle_questions", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "exams",
        sa.Column("shuffle_options", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "exams",
        sa.Column("navigation_mode", sa.String(length=16), nullable=False, server_default="free"),
    )
    op.add_column(
        "exams",
        sa.Column("results_policy", sa.String(length=16), nullable=False, server_default="immediate"),
    )
    op.add_column(
        "exams",
        sa.Column("results_published_at", sa.DateTime(), nullable=True),
    )
    op.add_column(
        "exams",
        sa.Column("question_pool_size", sa.Integer(), nullable=True),
    )

    op.add_column(
        "exam_attempts",
        sa.Column("attempt_no", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "exam_attempts",
        sa.Column("question_order", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )
    op.add_column(
        "exam_attempts",
        sa.Column("option_order", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
    )

    op.drop_constraint("uq_exam_attempts_exam_user", "exam_attempts", type_="unique")
    op.create_index("ix_exam_attempts_exam_user", "exam_attempts", ["exam_id", "user_id"])
    op.create_unique_constraint(
        "uq_exam_attempts_exam_user_attempt_no",
        "exam_attempts",
        ["exam_id", "user_id", "attempt_no"],
    )

    op.add_column(
        "answer_keys",
        sa.Column("accepted_answers", sa.JSON(), nullable=True),
    )
    op.add_column(
        "answer_keys",
        sa.Column("tolerance", sa.Float(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("answer_keys", "tolerance")
    op.drop_column("answer_keys", "accepted_answers")

    op.drop_constraint("uq_exam_attempts_exam_user_attempt_no", "exam_attempts", type_="unique")
    op.drop_index("ix_exam_attempts_exam_user", table_name="exam_attempts")
    op.create_unique_constraint(
        "uq_exam_attempts_exam_user",
        "exam_attempts",
        ["exam_id", "user_id"],
    )
    op.drop_column("exam_attempts", "option_order")
    op.drop_column("exam_attempts", "question_order")
    op.drop_column("exam_attempts", "attempt_no")

    op.drop_column("exams", "question_pool_size")
    op.drop_column("exams", "results_published_at")
    op.drop_column("exams", "results_policy")
    op.drop_column("exams", "navigation_mode")
    op.drop_column("exams", "shuffle_options")
    op.drop_column("exams", "shuffle_questions")
    op.drop_column("exams", "max_attempts")
    op.drop_column("exams", "timing_mode")
