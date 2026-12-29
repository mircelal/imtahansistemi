"""Kursun xəritədəki dəqiq yeri.

Revision ID: 20261229_0091
Revises: 20261228_0090
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261229_0091"
down_revision = "20261228_0090"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("courses", sa.Column("latitude", sa.Float(), nullable=True))
    op.add_column("courses", sa.Column("longitude", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("courses", "longitude")
    op.drop_column("courses", "latitude")
