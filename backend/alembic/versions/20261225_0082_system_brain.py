"""Ümumi beyin: söhbət və istifadəçi yaddaşı.

Revision ID: 20261225_0082
Revises: 20261225_0081
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261225_0082"
down_revision = "20261225_0081"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "system_brain_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_system_brain_messages_user_id", "system_brain_messages", ["user_id"])
    op.create_table(
        "system_brain_notes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("content", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_system_brain_notes_user_id", "system_brain_notes", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_system_brain_notes_user_id", table_name="system_brain_notes")
    op.drop_table("system_brain_notes")
    op.drop_index("ix_system_brain_messages_user_id", table_name="system_brain_messages")
    op.drop_table("system_brain_messages")
