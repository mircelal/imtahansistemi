"""AI Beyni: dərslik idxalı (mənbə linkləri, tapılan kitablar) və kitab mövzuları.

Revision ID: 20261222_0068
Revises: 20261222_0067
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261222_0068"
down_revision = "20261222_0067"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_brain_sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("url", sa.String(1024), nullable=False, unique=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("item_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status_message", sa.Text(), nullable=True),
        sa.Column("scanned_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "ai_brain_source_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("ai_brain_sources.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("ref", sa.String(64), nullable=False),
        sa.Column("url", sa.String(1024), nullable=False),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("sector", sa.String(8), nullable=True),
        sa.Column("subject", sa.String(32), nullable=True),
        sa.Column("grade_level", sa.Integer(), nullable=True),
        sa.Column("part", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("source_id", "ref", name="uq_ai_brain_source_items_source_ref"),
    )
    op.add_column("ai_brain_books", sa.Column("topics_status", sa.String(16), nullable=False, server_default="pending"))
    op.add_column("ai_brain_books", sa.Column("topics_message", sa.Text(), nullable=True))
    op.create_table(
        "ai_brain_book_topics",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("book_id", sa.Integer(), sa.ForeignKey("ai_brain_books.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("order_no", sa.Integer(), nullable=False),
        sa.Column("section", sa.String(255), nullable=True),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("printed_page", sa.Integer(), nullable=True),
        sa.Column("start_page", sa.Integer(), nullable=True),
        sa.Column("end_page", sa.Integer(), nullable=True),
        sa.Column("source", sa.String(16), nullable=False, server_default="toc"),
    )


def downgrade() -> None:
    op.drop_table("ai_brain_book_topics")
    op.drop_column("ai_brain_books", "topics_message")
    op.drop_column("ai_brain_books", "topics_status")
    op.drop_table("ai_brain_source_items")
    op.drop_table("ai_brain_sources")
