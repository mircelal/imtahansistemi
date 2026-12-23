"""AI Beyni: format nümunələri (nümunə imtahan PDF-i, nömrə-nömrə).

Revision ID: 20261223_0074
Revises: 20261223_0073
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261223_0074"
down_revision = "20261223_0073"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_brain_samples",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("format", sa.String(32), nullable=False),
        sa.Column("sector", sa.String(8), nullable=False, server_default="az"),
        sa.Column("grade_level", sa.Integer(), nullable=True),
        sa.Column("original_filename", sa.String(512), nullable=False),
        sa.Column("object_key", sa.String(512), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("page_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(16), nullable=False, server_default="queued"),
        sa.Column("status_message", sa.Text(), nullable=True),
        sa.Column("n_questions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("lease_until", sa.DateTime(), nullable=True),
        sa.Column("uploaded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_ai_brain_samples_format", "ai_brain_samples", ["format"])
    op.create_index("ix_ai_brain_samples_status", "ai_brain_samples", ["status"])
    op.create_table(
        "ai_brain_sample_questions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sample_id", sa.Integer(), sa.ForeignKey("ai_brain_samples.id", ondelete="CASCADE"), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(32), nullable=True),
        sa.Column("text", sa.Text(), nullable=False, server_default=""),
        sa.Column("pages", sa.JSON(), nullable=True),
        sa.UniqueConstraint("sample_id", "number", name="uq_ai_brain_sample_questions_number"),
    )
    op.create_index("ix_ai_brain_sample_questions_sample_id", "ai_brain_sample_questions", ["sample_id"])


def downgrade() -> None:
    op.drop_table("ai_brain_sample_questions")
    op.drop_table("ai_brain_samples")
