"""Saxlanmış sessiya tarifini uşaq imtahanlara köçürür.

Revision ID: 20261220_0060
Revises: 20261220_0059
"""

from __future__ import annotations

from alembic import op

revision = "20261220_0060"
down_revision = "20261220_0059"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE exams AS e
        SET list_price_amount = s.list_price_amount,
            list_price_currency = COALESCE(s.list_price_currency, 'AZN'),
            resale_enabled = s.resale_enabled
        FROM exam_sessions AS s
        WHERE e.session_id = s.id
          AND e.course_id IS NULL
          AND s.course_id IS NULL
          AND s.capacity_matrix -> '_sales_fee_plan' IS NOT NULL
        """
    )


def downgrade() -> None:
    pass
