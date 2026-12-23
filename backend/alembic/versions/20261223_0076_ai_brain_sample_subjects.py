"""AI Beyni format nümunələri: fənlər.

Revision ID: 20261223_0076
Revises: 20261223_0075
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261223_0076"
down_revision = "20261223_0075"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ai_brain_samples", sa.Column("subjects", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("ai_brain_samples", "subjects")
