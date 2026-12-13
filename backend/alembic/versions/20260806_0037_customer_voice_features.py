"""Customer voice requirements: student class/section, answer-key-only exams, booklet upload, capacity matrix

Revision ID: 20260806_0037
Revises: 20260727_0036
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20260806_0037"
down_revision = "20260727_0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("students", sa.Column("grade_level", sa.Integer(), nullable=True))
    op.add_column("students", sa.Column("language_section", sa.String(length=8), nullable=True))
    op.create_index("ix_students_grade_level", "students", ["grade_level"])
    op.create_index("ix_students_language_section", "students", ["language_section"])

    op.add_column(
        "exams",
        sa.Column("content_mode", sa.String(length=32), nullable=False, server_default="questions"),
    )
    op.add_column(
        "exams",
        sa.Column("capacity_matrix", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
    )
    op.add_column(
        "exams",
        sa.Column("external_booklet_object_key", sa.String(length=512), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("exams", "external_booklet_object_key")
    op.drop_column("exams", "capacity_matrix")
    op.drop_column("exams", "content_mode")
    op.drop_index("ix_students_language_section", table_name="students")
    op.drop_index("ix_students_grade_level", table_name="students")
    op.drop_column("students", "language_section")
    op.drop_column("students", "grade_level")
