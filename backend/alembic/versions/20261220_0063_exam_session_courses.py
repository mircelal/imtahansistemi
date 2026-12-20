"""Sessiyanı sata bilən kurslar və onların fərdi tarifi.

Revision ID: 20261220_0063
Revises: 20261220_0062
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261220_0063"
down_revision = "20261220_0062"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "exam_session_courses",
        sa.Column(
            "session_id",
            sa.Integer(),
            sa.ForeignKey("exam_sessions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "course_id",
            sa.Integer(),
            sa.ForeignKey("courses.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("per_ticket_amount", sa.Float(), nullable=True),
        sa.Column("per_scan_amount", sa.Float(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_exam_session_courses_course_id", "exam_session_courses", ["course_id"])


def downgrade() -> None:
    op.drop_index("ix_exam_session_courses_course_id", table_name="exam_session_courses")
    op.drop_table("exam_session_courses")
