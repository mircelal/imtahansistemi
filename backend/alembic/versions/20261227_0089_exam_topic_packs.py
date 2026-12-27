"""İmtahan mövzuları (Admin -> Menecer -> Şagird) və brendli poster cədvəlləri.

Revision ID: 20261227_0089
Revises: 20261227_0088
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261227_0089"
down_revision = "20261227_0088"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "exam_topic_packs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("subtitle", sa.String(length=255), nullable=True),
        sa.Column(
            "session_id",
            sa.Integer(),
            sa.ForeignKey("exam_sessions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("grade_level", sa.Integer(), nullable=True),
        sa.Column("exam_date_label", sa.String(length=64), nullable=True),
        sa.Column("raw_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("structured_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("default_theme", sa.String(length=32), nullable=False, server_default="emerald_gold"),
        sa.Column("target_all_courses", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_published_to_courses", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "created_by_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_exam_topic_packs_session_id", "exam_topic_packs", ["session_id"])
    op.create_index("ix_exam_topic_packs_grade_level", "exam_topic_packs", ["grade_level"])
    op.create_index("ix_exam_topic_packs_published", "exam_topic_packs", ["is_published_to_courses"])

    op.create_table(
        "exam_topic_course_shares",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "pack_id",
            sa.Integer(),
            sa.ForeignKey("exam_topic_packs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "course_id",
            sa.Integer(),
            sa.ForeignKey("courses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("is_enabled_for_course", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_open_to_students", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("poster_theme", sa.String(length=32), nullable=True),
        sa.Column("custom_note", sa.String(length=300), nullable=True),
        sa.Column("opened_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.UniqueConstraint("pack_id", "course_id", name="uq_exam_topic_course_shares_pack_course"),
    )
    op.create_index("ix_exam_topic_course_shares_pack_id", "exam_topic_course_shares", ["pack_id"])
    op.create_index("ix_exam_topic_course_shares_course_id", "exam_topic_course_shares", ["course_id"])
    op.create_index("ix_exam_topic_course_shares_open", "exam_topic_course_shares", ["is_open_to_students"])

    op.create_table(
        "student_topic_progress",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "student_id",
            sa.Integer(),
            sa.ForeignKey("students.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "pack_id",
            sa.Integer(),
            sa.ForeignKey("exam_topic_packs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("checked_keys", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.UniqueConstraint("student_id", "pack_id", name="uq_student_topic_progress_student_pack"),
    )
    op.create_index("ix_student_topic_progress_student_id", "student_topic_progress", ["student_id"])
    op.create_index("ix_student_topic_progress_pack_id", "student_topic_progress", ["pack_id"])


def downgrade() -> None:
    op.drop_table("student_topic_progress")
    op.drop_table("exam_topic_course_shares")
    op.drop_table("exam_topic_packs")
