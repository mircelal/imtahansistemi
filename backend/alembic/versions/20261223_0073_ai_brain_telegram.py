"""AI Beyni: Telegram hesabı girişi və mənbə faylının adı.

Revision ID: 20261223_0073
Revises: 20261222_0072
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261223_0073"
down_revision = "20261222_0072"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ai_brain_source_items", sa.Column("file_name", sa.String(255), nullable=True))
    op.create_table(
        "ai_brain_telegram_auth",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="none"),
        sa.Column("phone_masked", sa.String(32), nullable=True),
        sa.Column("account_name", sa.String(128), nullable=True),
        sa.Column("session_enc", sa.Text(), nullable=True),
        sa.Column("pending_enc", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("ai_brain_telegram_auth")
    op.drop_column("ai_brain_source_items", "file_name")
