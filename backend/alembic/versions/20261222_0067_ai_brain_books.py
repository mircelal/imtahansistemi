"""AI Beyni dərslikləri və səhifə mətnləri.

Revision ID: 20261222_0067
Revises: 20261222_0066
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261222_0067"
down_revision = "20261222_0066"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_brain_books",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("sector", sa.String(8), nullable=False, server_default="az"),
        sa.Column("subject", sa.String(32), nullable=False),
        sa.Column("grade_level", sa.Integer(), nullable=True),
        sa.Column("source", sa.String(16), nullable=False, server_default="upload"),
        sa.Column("source_url", sa.String(1024), nullable=True),
        sa.Column("source_ref", sa.String(64), nullable=True, unique=True),
        sa.Column("original_filename", sa.String(512), nullable=True),
        sa.Column("object_key", sa.String(512), nullable=True),
        sa.Column("byte_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("page_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("pages_done", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(16), nullable=False, server_default="queued", index=True),
        sa.Column("status_message", sa.Text(), nullable=True),
        sa.Column("n_text", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("n_tesseract", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("n_claude", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("n_empty", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("n_failed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("lease_until", sa.DateTime(), nullable=True),
        sa.Column("uploaded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_ai_brain_books_scope", "ai_brain_books", ["sector", "subject", "grade_level"])
    op.create_table(
        "ai_brain_book_pages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("book_id", sa.Integer(), sa.ForeignKey("ai_brain_books.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("page_no", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("method", sa.String(16), nullable=False),
        sa.Column("quality", sa.Float(), nullable=True),
        sa.Column("weak", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("book_id", "page_no", name="uq_ai_brain_book_pages_book_page"),
    )


def downgrade() -> None:
    op.drop_table("ai_brain_book_pages")
    op.drop_index("ix_ai_brain_books_scope", table_name="ai_brain_books")
    op.drop_table("ai_brain_books")
