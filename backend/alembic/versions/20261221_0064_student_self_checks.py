"""Şagirdin öz kitabçasına görə yoxlaması (tətbiqdəki «Yoxlama»).

Revision ID: 20261221_0064
Revises: 20261220_0063
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261221_0064"
down_revision = "20261220_0063"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "student_self_checks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "student_id",
            sa.Integer(),
            sa.ForeignKey("students.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "exam_id",
            sa.Integer(),
            sa.ForeignKey("exams.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("variant", sa.String(8), nullable=True),
        sa.Column("answers", sa.JSON(), nullable=False),
        sa.Column("essay_ai_used", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("essay_scores", sa.JSON(), nullable=False),
        sa.Column("score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("max_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("breakdown", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index(
        "ix_student_self_checks_student_exam", "student_self_checks", ["student_id", "exam_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_student_self_checks_student_exam", table_name="student_self_checks")
    op.drop_table("student_self_checks")
