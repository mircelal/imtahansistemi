"""AI Beyni: format nümunəsinin sual analizi.

Revision ID: 20261224_0079
Revises: 20261224_0078
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261224_0079"
down_revision = "20261224_0078"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ai_brain_samples", sa.Column("analysis", sa.JSON(), nullable=True))
    op.add_column("ai_brain_sample_questions", sa.Column("analysis", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("ai_brain_sample_questions", "analysis")
    op.drop_column("ai_brain_samples", "analysis")
