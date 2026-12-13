"""Ticket order hybrid split snapshot

Revision ID: 20260816_0040
Revises: 20260816_0039
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20260816_0040"
down_revision = "20260816_0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ticket_orders", sa.Column("unit_price_amount", sa.Float(), nullable=True))
    op.add_column("ticket_orders", sa.Column("list_price_amount", sa.Float(), nullable=True))
    op.add_column("ticket_orders", sa.Column("platform_amount", sa.Float(), nullable=True))
    op.add_column("ticket_orders", sa.Column("course_amount", sa.Float(), nullable=True))
    op.add_column("ticket_orders", sa.Column("currency", sa.String(length=8), nullable=True))

    op.execute(
        sa.text(
            """
            UPDATE ticket_orders AS o
            SET
              unit_price_amount = t.price_amount,
              list_price_amount = 0,
              platform_amount = 0,
              course_amount = t.price_amount * o.quantity,
              currency = COALESCE(t.currency, 'AZN')
            FROM exam_tickets AS t
            WHERE o.ticket_id = t.id
              AND o.course_amount IS NULL
              AND CAST(o.status AS text) IN ('confirmed', 'CONFIRMED')
            """
        )
    )


def downgrade() -> None:
    op.drop_column("ticket_orders", "currency")
    op.drop_column("ticket_orders", "course_amount")
    op.drop_column("ticket_orders", "platform_amount")
    op.drop_column("ticket_orders", "list_price_amount")
    op.drop_column("ticket_orders", "unit_price_amount")
