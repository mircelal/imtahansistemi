"""AI Beyni: sual dəstində «AI» mənbəyi — bank sualına istinad.

Revision ID: 20261224_0078
Revises: 20261223_0077
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261224_0078"
down_revision = "20261223_0077"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ai_brain_set_items",
        sa.Column("source_bank_id", sa.Integer(), sa.ForeignKey("bank_questions.id", ondelete="SET NULL"), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("ai_brain_set_items", "source_bank_id")
