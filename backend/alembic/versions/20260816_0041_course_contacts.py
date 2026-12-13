"""Course public contact fields for in-person ticket pickup

Revision ID: 20260816_0041
Revises: 20260816_0040
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20260816_0041"
down_revision = "20260816_0040"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("courses", sa.Column("address", sa.String(length=512), nullable=True))
    op.add_column("courses", sa.Column("phone", sa.String(length=64), nullable=True))
    op.add_column("courses", sa.Column("email", sa.String(length=255), nullable=True))
    op.add_column("courses", sa.Column("map_url", sa.String(length=1024), nullable=True))


def downgrade() -> None:
    op.drop_column("courses", "map_url")
    op.drop_column("courses", "email")
    op.drop_column("courses", "phone")
    op.drop_column("courses", "address")
