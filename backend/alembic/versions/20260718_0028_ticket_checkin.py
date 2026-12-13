"""ticket_orders check-in fields for door verification"""

from alembic import op
import sqlalchemy as sa

revision = "20260718_0028"
down_revision = "20260718_0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ticket_orders", sa.Column("checked_in_at", sa.DateTime(), nullable=True))
    op.add_column(
        "ticket_orders",
        sa.Column("checked_in_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_ticket_orders_checked_in_at", "ticket_orders", ["checked_in_at"])


def downgrade() -> None:
    op.drop_index("ix_ticket_orders_checked_in_at", table_name="ticket_orders")
    op.drop_column("ticket_orders", "checked_in_by_id")
    op.drop_column("ticket_orders", "checked_in_at")
