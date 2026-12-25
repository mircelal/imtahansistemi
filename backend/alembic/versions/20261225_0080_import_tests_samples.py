"""AI Beyni: linkdən köhnə test və format nümunəsi idxalı.

Revision ID: 20261225_0080
Revises: 20261224_0079
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261225_0080"
down_revision = "20261224_0079"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("ai_brain_tests", "ai_brain_samples"):
        op.add_column(table, sa.Column("source_url", sa.String(1024), nullable=True))
        op.add_column(table, sa.Column("source_ref", sa.String(64), nullable=True))
        op.create_index(f"ix_{table}_source_ref", table, ["source_ref"])


def downgrade() -> None:
    for table in ("ai_brain_tests", "ai_brain_samples"):
        op.drop_index(f"ix_{table}_source_ref", table_name=table)
        op.drop_column(table, "source_ref")
        op.drop_column(table, "source_url")
