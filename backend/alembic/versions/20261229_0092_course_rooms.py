"""Kurs otaqları və bilet yerləri.

Revision ID: 20261229_0092
Revises: 20261229_0091
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261229_0092"
down_revision = "20261229_0091"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "course_rooms",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(32), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
    )
    op.create_index("ix_course_rooms_course_id", "course_rooms", ["course_id"])
    op.create_table(
        "ticket_seats",
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("ticket_orders.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("room_id", sa.Integer(), sa.ForeignKey("course_rooms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scope_key", sa.String(32), nullable=False),
        sa.Column("seat_number", sa.Integer(), nullable=False),
        sa.UniqueConstraint("room_id", "scope_key", "seat_number", name="uq_ticket_seats_room_scope_seat"),
    )
    op.create_index("ix_ticket_seats_room_id", "ticket_seats", ["room_id"])


def downgrade() -> None:
    op.drop_table("ticket_seats")
    op.drop_table("course_rooms")
