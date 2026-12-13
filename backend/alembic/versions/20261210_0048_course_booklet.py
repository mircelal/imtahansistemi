"""Course booklet mode, price, and registration entries

Revision ID: 20261210_0048
Revises: 20261210_0047
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261210_0048"
down_revision = "20261210_0047"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "courses",
        sa.Column(
            "booklet_mode",
            sa.String(length=16),
            nullable=False,
            server_default="anonymous",
        ),
    )
    op.add_column(
        "courses",
        sa.Column(
            "booklet_unit_price",
            sa.Float(),
            nullable=False,
            server_default="0",
        ),
    )

    op.create_table(
        "course_booklet_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "course_id",
            sa.Integer(),
            sa.ForeignKey("courses.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column("grade_level", sa.Integer(), nullable=False, index=True),
        sa.Column("language_section", sa.String(length=8), nullable=False, index=True),
        sa.Column("exam_type_slug", sa.String(length=32), nullable=False, index=True),
        sa.Column("block_code", sa.String(length=32), nullable=True),
        sa.Column("display_name", sa.String(length=255), nullable=True),
        sa.Column("first_name", sa.String(length=128), nullable=True),
        sa.Column("last_name", sa.String(length=128), nullable=True),
        sa.Column("father_name", sa.String(length=128), nullable=True),
        sa.Column("fin_code", sa.String(length=7), nullable=True, index=True),
        sa.Column("unit_price", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column(
            "created_by_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_table("course_booklet_entries")
    op.drop_column("courses", "booklet_unit_price")
    op.drop_column("courses", "booklet_mode")
