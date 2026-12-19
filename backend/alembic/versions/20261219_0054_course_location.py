"""Course region_id / area_id (nullable) — N0 yerləşmə. Mövcud sətirlər NULL qalır.

Revision ID: 20261219_0054
Revises: 20261219_0053
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261219_0054"
down_revision = "20261219_0053"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "courses",
        sa.Column("region_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "courses",
        sa.Column("area_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_courses_region_id",
        "courses",
        "regions",
        ["region_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_courses_area_id",
        "courses",
        "areas",
        ["area_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_courses_region_id", "courses", ["region_id"])
    op.create_index("ix_courses_area_id", "courses", ["area_id"])
    # Mövcud kurslarda region/area təxmin edilmir — NULL qalır.


def downgrade() -> None:
    op.drop_index("ix_courses_area_id", table_name="courses")
    op.drop_index("ix_courses_region_id", table_name="courses")
    op.drop_constraint("fk_courses_area_id", "courses", type_="foreignkey")
    op.drop_constraint("fk_courses_region_id", "courses", type_="foreignkey")
    op.drop_column("courses", "area_id")
    op.drop_column("courses", "region_id")
