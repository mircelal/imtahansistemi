"""AI Beyni: dərslik şəkilləri/sxemləri və oxu mətnləri.

Revision ID: 20261222_0071
Revises: 20261222_0070
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261222_0071"
down_revision = "20261222_0070"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ai_brain_books", sa.Column("assets_status", sa.String(16), nullable=False, server_default="pending"))
    op.add_column("ai_brain_books", sa.Column("assets_message", sa.Text(), nullable=True))
    op.create_table(
        "ai_brain_assets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("book_id", sa.Integer(), sa.ForeignKey("ai_brain_books.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("topic_id", sa.Integer(), sa.ForeignKey("ai_brain_book_topics.id", ondelete="SET NULL"), nullable=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("page_no", sa.Integer(), nullable=False),
        sa.Column("object_key", sa.String(512), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("category", sa.String(32), nullable=True),
        sa.Column("title", sa.String(255), nullable=True),
        sa.Column("caption", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("word_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("hidden", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("ai_brain_assets")
    op.drop_column("ai_brain_books", "assets_message")
    op.drop_column("ai_brain_books", "assets_status")
