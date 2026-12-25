"""AI Beyni: yazılmış suallar yaddaşa düşür.

Revision ID: 20261225_0081
Revises: 20261225_0080
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261225_0081"
down_revision = "20261225_0080"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_brain_memory",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("ai_brain_set_items.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sector", sa.String(8), nullable=False),
        sa.Column("grade_level", sa.Integer(), nullable=False),
        sa.Column("subject", sa.String(32), nullable=True),
        sa.Column("topic_title", sa.String(500), nullable=True),
        sa.Column("qtype", sa.String(16), nullable=False),
        sa.Column("multi", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("target", sa.String(8), nullable=False, server_default="medium"),
        sa.Column("stem", sa.Text(), nullable=False),
        sa.Column("answer", sa.String(255), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("choices", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("item_id"),
    )
    op.create_index("ix_ai_brain_memory_sector", "ai_brain_memory", ["sector"])
    op.create_index("ix_ai_brain_memory_grade_level", "ai_brain_memory", ["grade_level"])
    op.create_index("ix_ai_brain_memory_subject", "ai_brain_memory", ["subject"])


def downgrade() -> None:
    op.drop_index("ix_ai_brain_memory_subject", table_name="ai_brain_memory")
    op.drop_index("ix_ai_brain_memory_grade_level", table_name="ai_brain_memory")
    op.drop_index("ix_ai_brain_memory_sector", table_name="ai_brain_memory")
    op.drop_table("ai_brain_memory")
