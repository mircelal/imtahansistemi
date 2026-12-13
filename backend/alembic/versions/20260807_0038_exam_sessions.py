"""Exam sessions (campaigns) with per-class child exams

Revision ID: 20260807_0038
Revises: 20260806_0037
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20260807_0038"
down_revision = "20260806_0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "exam_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id"), nullable=True, index=True),
        sa.Column("scheduled_at", sa.DateTime(), nullable=True, index=True),
        sa.Column("ends_at", sa.DateTime(), nullable=True),
        sa.Column("venue", sa.String(length=255), nullable=True),
        sa.Column("city", sa.String(length=128), nullable=True),
        sa.Column("region_id", sa.Integer(), sa.ForeignKey("regions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("area_id", sa.Integer(), sa.ForeignKey("areas.id", ondelete="SET NULL"), nullable=True),
        sa.Column("venue_id", sa.Integer(), sa.ForeignKey("exam_venues.id", ondelete="SET NULL"), nullable=True),
        sa.Column("exam_category", sa.String(length=32), nullable=False, server_default="custom"),
        sa.Column("delivery_mode", sa.String(length=16), nullable=False, server_default="in_person"),
        sa.Column("list_price_amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("list_price_currency", sa.String(length=8), nullable=False, server_default="AZN"),
        sa.Column("resale_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "capacity_matrix",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'::json"),
        ),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_exam_sessions_exam_category", "exam_sessions", ["exam_category"])

    op.add_column(
        "exams",
        sa.Column(
            "session_id",
            sa.Integer(),
            sa.ForeignKey("exam_sessions.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_exams_session_id", "exams", ["session_id"])
    op.add_column("exams", sa.Column("grade_level", sa.Integer(), nullable=True))
    op.add_column("exams", sa.Column("language_section", sa.String(length=8), nullable=True))
    op.create_index("ix_exams_grade_level", "exams", ["grade_level"])
    op.create_index("ix_exams_language_section", "exams", ["language_section"])


def downgrade() -> None:
    op.drop_index("ix_exams_language_section", table_name="exams")
    op.drop_index("ix_exams_grade_level", table_name="exams")
    op.drop_column("exams", "language_section")
    op.drop_column("exams", "grade_level")
    op.drop_index("ix_exams_session_id", table_name="exams")
    op.drop_column("exams", "session_id")
    op.drop_index("ix_exam_sessions_exam_category", table_name="exam_sessions")
    op.drop_table("exam_sessions")
