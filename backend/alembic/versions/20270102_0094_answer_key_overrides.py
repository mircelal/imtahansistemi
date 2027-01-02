"""Fərdi və kurs üzrə cavab açarı.

Revision ID: 20270102_0094
Revises: 20261231_0093
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20270102_0094"
down_revision = "20261231_0093"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "answer_key_overrides",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exam_id", sa.Integer(), sa.ForeignKey("exams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scope", sa.String(16), nullable=False),
        sa.Column("scope_id", sa.Integer(), nullable=False),
        sa.Column("question_number", sa.Integer(), nullable=False),
        sa.Column("correct_answer", sa.String(64), nullable=False, server_default=""),
        sa.Column("accepted_answers", sa.JSON(), nullable=True),
        sa.Column("updated_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("exam_id", "scope", "scope_id", "question_number", name="uq_answer_key_override_scope_q"),
    )
    op.create_index("ix_answer_key_overrides_exam_id", "answer_key_overrides", ["exam_id"])
    op.create_index("ix_answer_key_overrides_scope", "answer_key_overrides", ["scope"])
    op.create_index("ix_answer_key_overrides_scope_id", "answer_key_overrides", ["scope_id"])


def downgrade() -> None:
    op.drop_index("ix_answer_key_overrides_scope_id", table_name="answer_key_overrides")
    op.drop_index("ix_answer_key_overrides_scope", table_name="answer_key_overrides")
    op.drop_index("ix_answer_key_overrides_exam_id", table_name="answer_key_overrides")
    op.drop_table("answer_key_overrides")
