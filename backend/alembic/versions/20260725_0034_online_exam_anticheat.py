"""Online exam anti-cheat: max_leave_count, close_reason

Revision ID: 20260725_0034
Revises: 20260719_0033
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20260725_0034"
down_revision = "20260719_0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("exams", sa.Column("max_leave_count", sa.Integer(), nullable=True))
    op.add_column(
        "exam_attempts",
        sa.Column("close_reason", sa.String(length=32), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("exam_attempts", "close_reason")
    op.drop_column("exams", "max_leave_count")
