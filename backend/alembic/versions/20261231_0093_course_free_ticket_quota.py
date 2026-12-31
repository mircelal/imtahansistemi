"""Kursun ödənişsiz bilet icazəsi.

Revision ID: 20261231_0093
Revises: 20261229_0092
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261231_0093"
down_revision = "20261229_0092"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "courses",
        sa.Column("free_ticket_quota", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("courses", "free_ticket_quota")
