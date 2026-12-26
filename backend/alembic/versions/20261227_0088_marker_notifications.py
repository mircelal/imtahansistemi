"""Marker bildirişləri cədvəli (yeni tapşırıq, düzəlişə qaytarma, ödəniş).

Revision ID: 20261227_0088
Revises: 20261227_0087
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261227_0088"
down_revision = "20261227_0087"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "marker_notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("marker_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("body", sa.String(length=600), nullable=False),
        sa.Column("exam_id", sa.Integer(), sa.ForeignKey("exams.id", ondelete="SET NULL"), nullable=True),
        sa.Column("task_id", sa.Integer(), sa.ForeignKey("essay_task_assignments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_marker_notifications_marker_user_id", "marker_notifications", ["marker_user_id"])
    op.create_index("ix_marker_notifications_kind", "marker_notifications", ["kind"])
    op.create_index("ix_marker_notifications_is_read", "marker_notifications", ["is_read"])
    op.create_index("ix_marker_notifications_created_at", "marker_notifications", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_marker_notifications_created_at", table_name="marker_notifications")
    op.drop_index("ix_marker_notifications_is_read", table_name="marker_notifications")
    op.drop_index("ix_marker_notifications_kind", table_name="marker_notifications")
    op.drop_index("ix_marker_notifications_marker_user_id", table_name="marker_notifications")
    op.drop_table("marker_notifications")
