"""TicketOrder üzərində satışı edən istifadəçi (operator/kassir) ID-si.

Revision ID: 20261226_0086
Revises: 20261226_0085
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261226_0086"
down_revision = "20261226_0085"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ticket_orders",
        sa.Column(
            "cashier_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_ticket_orders_cashier_user_id", "ticket_orders", ["cashier_user_id"])


def downgrade() -> None:
    op.drop_index("ix_ticket_orders_cashier_user_id", table_name="ticket_orders")
    op.drop_column("ticket_orders", "cashier_user_id")
