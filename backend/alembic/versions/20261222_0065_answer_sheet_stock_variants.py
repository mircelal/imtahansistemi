"""Sual tiplərinə görə uyğunlaşdırılmış stok kartların şablonu (skan QR-dakı variant_uuid ilə tapır).

Revision ID: 20261222_0065
Revises: 20261221_0064
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261222_0065"
down_revision = "20261221_0064"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "answer_sheet_stock_variants",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "stock_id",
            sa.Integer(),
            sa.ForeignKey("answer_sheet_stocks.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("variant_uuid", sa.String(64), nullable=False, unique=True, index=True),
        sa.Column("template_config", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )


def downgrade() -> None:
    op.drop_table("answer_sheet_stock_variants")
