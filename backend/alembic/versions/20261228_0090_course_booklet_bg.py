"""Kursun kitabça üzlüyü fonu.

Revision ID: 20261228_0090
Revises: 20261227_0089
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261228_0090"
down_revision = "20261227_0089"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("courses", sa.Column("booklet_bg_object_key", sa.String(512), nullable=True))


def downgrade() -> None:
    op.drop_column("courses", "booklet_bg_object_key")
