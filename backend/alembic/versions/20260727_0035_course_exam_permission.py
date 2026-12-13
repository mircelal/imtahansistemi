"""Course can_create_own_exams permission flag

Revision ID: 20260727_0035
Revises: 20260725_0034
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20260727_0035"
down_revision = "20260725_0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "courses",
        sa.Column(
            "can_create_own_exams",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )


def downgrade() -> None:
    op.drop_column("courses", "can_create_own_exams")
