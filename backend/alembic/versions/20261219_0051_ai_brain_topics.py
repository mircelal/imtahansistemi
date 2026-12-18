"""AI Beyni mövzular cədvəli

Revision ID: 20261219_0051
Revises: 20261218_0050
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261219_0051"
down_revision = "20261218_0050"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_brain_topics",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exam_kind", sa.String(length=32), nullable=False),
        sa.Column("grade_level", sa.Integer(), nullable=True),
        sa.Column("subject_name", sa.String(length=128), nullable=False),
        sa.Column("topic_title", sa.String(length=512), nullable=False),
        sa.Column("subtopic_title", sa.String(length=512), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("source", sa.String(length=32), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_ai_brain_topics_exam_kind", "ai_brain_topics", ["exam_kind"])
    op.create_index("ix_ai_brain_topics_grade_level", "ai_brain_topics", ["grade_level"])
    op.create_index("ix_ai_brain_topics_subject_name", "ai_brain_topics", ["subject_name"])
    op.create_index(
        "ix_ai_brain_topics_kind_grade_subject",
        "ai_brain_topics",
        ["exam_kind", "grade_level", "subject_name"],
    )


def downgrade() -> None:
    op.drop_index("ix_ai_brain_topics_kind_grade_subject", table_name="ai_brain_topics")
    op.drop_index("ix_ai_brain_topics_subject_name", table_name="ai_brain_topics")
    op.drop_index("ix_ai_brain_topics_grade_level", table_name="ai_brain_topics")
    op.drop_index("ix_ai_brain_topics_exam_kind", table_name="ai_brain_topics")
    op.drop_table("ai_brain_topics")
