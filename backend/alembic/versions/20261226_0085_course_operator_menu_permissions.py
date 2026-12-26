"""Kurs operatorları üçün menecerin açdığı menyu icazələri.

Revision ID: 20261226_0085
Revises: 20261226_0084
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261226_0085"
down_revision = "20261226_0084"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "course_operators",
        sa.Column("menu_permissions", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("course_operators", "menu_permissions")
