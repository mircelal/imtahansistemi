"""AI Beyni: dərslik və mövzu çətinlik analizi.

Revision ID: 20261222_0069
Revises: 20261222_0068
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261222_0069"
down_revision = "20261222_0068"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ai_brain_books", sa.Column("analysis_status", sa.String(16), nullable=False, server_default="pending"))
    op.add_column("ai_brain_books", sa.Column("analysis_message", sa.Text(), nullable=True))
    op.add_column("ai_brain_books", sa.Column("difficulty", sa.Float(), nullable=True))
    op.add_column("ai_brain_books", sa.Column("analysis_json", sa.Text(), nullable=True))
    op.add_column("ai_brain_book_topics", sa.Column("difficulty", sa.Float(), nullable=True))
    op.add_column("ai_brain_book_topics", sa.Column("metrics_json", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("ai_brain_book_topics", "metrics_json")
    op.drop_column("ai_brain_book_topics", "difficulty")
    op.drop_column("ai_brain_books", "analysis_json")
    op.drop_column("ai_brain_books", "difficulty")
    op.drop_column("ai_brain_books", "analysis_message")
    op.drop_column("ai_brain_books", "analysis_status")
