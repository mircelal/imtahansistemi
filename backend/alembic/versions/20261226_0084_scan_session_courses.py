"""Skan partiyası üçün hədəf kurs(lar) — nəticələr seçilmiş kurs menecerlərinə gedir.

Revision ID: 20261226_0084
Revises: 20261226_0083
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261226_0084"
down_revision = "20261226_0083"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "scan_session_courses",
        sa.Column(
            "scan_session_id",
            sa.Integer(),
            sa.ForeignKey("scan_sessions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "course_id",
            sa.Integer(),
            sa.ForeignKey("courses.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_scan_session_courses_course_id", "scan_session_courses", ["course_id"])


def downgrade() -> None:
    op.drop_index("ix_scan_session_courses_course_id", table_name="scan_session_courses")
    op.drop_table("scan_session_courses")
