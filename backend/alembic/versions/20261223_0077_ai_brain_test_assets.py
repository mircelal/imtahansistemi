"""AI Beyni: köhnə testlərdən şəkil və oxu mətni, «kitab» mənbəli bank sualı.

Revision ID: 20261223_0077
Revises: 20261223_0076
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261223_0077"
down_revision = "20261223_0076"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("ai_brain_assets", "book_id", existing_type=sa.Integer(), nullable=True)
    op.add_column("ai_brain_assets", sa.Column("test_id", sa.Integer(), sa.ForeignKey("ai_brain_tests.id", ondelete="CASCADE"), nullable=True))
    op.add_column("ai_brain_assets", sa.Column("subject", sa.String(32), nullable=True))
    op.create_index("ix_ai_brain_assets_test_id", "ai_brain_assets", ["test_id"])

    op.add_column("ai_brain_tests", sa.Column("page_texts", sa.JSON(), nullable=True))
    op.add_column("ai_brain_tests", sa.Column("assets_status", sa.String(16), nullable=True))
    op.add_column("ai_brain_tests", sa.Column("assets_message", sa.Text(), nullable=True))
    op.add_column("ai_brain_tests", sa.Column("assets_lease_until", sa.DateTime(), nullable=True))
    op.create_index("ix_ai_brain_tests_assets_status", "ai_brain_tests", ["assets_status"])
    op.execute("UPDATE ai_brain_tests SET assets_status = 'queued' WHERE status = 'ready'")

    op.add_column(
        "ai_brain_set_items",
        sa.Column("source_item_id", sa.Integer(), sa.ForeignKey("ai_brain_set_items.id", ondelete="SET NULL"), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("ai_brain_set_items", "source_item_id")
    op.drop_index("ix_ai_brain_tests_assets_status", table_name="ai_brain_tests")
    for col in ("assets_lease_until", "assets_message", "assets_status", "page_texts"):
        op.drop_column("ai_brain_tests", col)
    op.drop_index("ix_ai_brain_assets_test_id", table_name="ai_brain_assets")
    op.drop_column("ai_brain_assets", "subject")
    op.drop_column("ai_brain_assets", "test_id")
    op.alter_column("ai_brain_assets", "book_id", existing_type=sa.Integer(), nullable=False)
