"""B2C imtahan satışı seçilmiş kurslara və ya hamısına yayımlanır.

Revision ID: 20261220_0059
Revises: 20261220_0058
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261220_0059"
down_revision = "20261220_0058"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "exams",
        sa.Column("b2c_sale_all_courses", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_exams_b2c_sale_all_courses", "exams", ["b2c_sale_all_courses"])
    op.create_table(
        "exam_b2c_sale_courses",
        sa.Column("exam_id", sa.Integer(), sa.ForeignKey("exams.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True),
    )
    op.create_index("ix_exam_b2c_sale_courses_course_id", "exam_b2c_sale_courses", ["course_id"])
    op.execute("UPDATE exams SET b2c_sale_all_courses = true WHERE b2c_sale_published = true")


def downgrade() -> None:
    op.drop_index("ix_exam_b2c_sale_courses_course_id", table_name="exam_b2c_sale_courses")
    op.drop_table("exam_b2c_sale_courses")
    op.drop_index("ix_exams_b2c_sale_all_courses", table_name="exams")
    op.drop_column("exams", "b2c_sale_all_courses")
