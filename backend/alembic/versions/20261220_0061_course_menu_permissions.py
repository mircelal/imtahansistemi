"""Kurs heyətinə açılan menyu icazələri.

Revision ID: 20261220_0061
Revises: 20261220_0060
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261220_0061"
down_revision = "20261220_0060"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "courses",
        sa.Column("menu_permissions", sa.JSON(), nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    op.drop_column("courses", "menu_permissions")
