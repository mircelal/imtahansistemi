"""Course capability flags, scan tariff, exam grants, sheet assignments

Revision ID: 20261210_0047
Revises: 20261126_0046
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261210_0047"
down_revision = "20261126_0046"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "courses",
        sa.Column(
            "can_check_answers",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    op.add_column(
        "courses",
        sa.Column(
            "can_design_sheets",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    op.add_column(
        "courses",
        sa.Column("scan_price_cents", sa.Integer(), nullable=True),
    )

    op.create_table(
        "course_exam_grants",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "course_id",
            sa.Integer(),
            sa.ForeignKey("courses.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "exam_id",
            sa.Integer(),
            sa.ForeignKey("exams.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("can_check", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("scan_price_cents", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("course_id", "exam_id", name="uq_course_exam_grants_course_exam"),
    )

    op.create_table(
        "course_sheet_assignments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "course_id",
            sa.Integer(),
            sa.ForeignKey("courses.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "preset_id",
            sa.Integer(),
            sa.ForeignKey("answer_sheet_layout_presets.id", ondelete="SET NULL"),
            nullable=True,
            index=True,
        ),
        sa.Column(
            "stock_id",
            sa.Integer(),
            sa.ForeignKey("answer_sheet_stocks.id", ondelete="SET NULL"),
            nullable=True,
            index=True,
        ),
        sa.Column(
            "exam_id",
            sa.Integer(),
            sa.ForeignKey("exams.id", ondelete="SET NULL"),
            nullable=True,
            index=True,
        ),
        sa.Column("note", sa.String(length=512), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column(
            "created_by_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_table("course_sheet_assignments")
    op.drop_table("course_exam_grants")
    op.drop_column("courses", "scan_price_cents")
    op.drop_column("courses", "can_design_sheets")
    op.drop_column("courses", "can_check_answers")
