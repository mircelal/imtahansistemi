"""Kassa satışında şagird profili: bölmə, xarici dil, imtahan növü, blok

Revision ID: 20261215_0049
Revises: 20261210_0048
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261215_0049"
down_revision = "20261210_0048"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("students", sa.Column("foreign_language", sa.String(length=16), nullable=True))
    op.add_column("ticket_orders", sa.Column("language_section", sa.String(length=8), nullable=True))
    op.add_column("ticket_orders", sa.Column("foreign_language", sa.String(length=16), nullable=True))
    op.add_column("ticket_orders", sa.Column("sale_exam_type", sa.String(length=32), nullable=True))
    op.add_column("ticket_orders", sa.Column("sale_block", sa.String(length=8), nullable=True))
    op.add_column("ticket_orders", sa.Column("sale_subblock", sa.String(length=32), nullable=True))


def downgrade() -> None:
    op.drop_column("ticket_orders", "sale_subblock")
    op.drop_column("ticket_orders", "sale_block")
    op.drop_column("ticket_orders", "sale_exam_type")
    op.drop_column("ticket_orders", "foreign_language")
    op.drop_column("ticket_orders", "language_section")
    op.drop_column("students", "foreign_language")
