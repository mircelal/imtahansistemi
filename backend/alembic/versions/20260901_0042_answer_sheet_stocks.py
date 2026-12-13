"""Universal (stock) answer sheets — reusable printed blanks

Revision ID: 20260901_0042
Revises: 20260816_0041
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20260901_0042"
down_revision = "20260816_0041"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "answer_sheet_stocks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("stock_uuid", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("course_id", sa.Integer(), nullable=True),
        sa.Column("layout_preset_id", sa.Integer(), nullable=True),
        sa.Column("template_config", sa.JSON(), nullable=False),
        sa.Column("pdf_path", sa.String(length=512), nullable=True),
        sa.Column("max_question_count", sa.Integer(), nullable=False),
        sa.Column("options_per_question", sa.Integer(), nullable=False),
        sa.Column("columns_count", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("paper_size", sa.String(length=16), nullable=False, server_default="A4"),
        sa.Column("sheet_format", sa.String(length=32), nullable=False, server_default="standard"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("published_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["layout_preset_id"], ["answer_sheet_layout_presets.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_answer_sheet_stocks_stock_uuid", "answer_sheet_stocks", ["stock_uuid"], unique=True)
    op.create_index("ix_answer_sheet_stocks_course_id", "answer_sheet_stocks", ["course_id"])
    op.create_index("ix_answer_sheet_stocks_layout_preset_id", "answer_sheet_stocks", ["layout_preset_id"])

    op.add_column(
        "exams",
        sa.Column("stock_sheet_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_exams_stock_sheet_id",
        "exams",
        "answer_sheet_stocks",
        ["stock_sheet_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_exams_stock_sheet_id", "exams", ["stock_sheet_id"])


def downgrade() -> None:
    op.drop_index("ix_exams_stock_sheet_id", table_name="exams")
    op.drop_constraint("fk_exams_stock_sheet_id", "exams", type_="foreignkey")
    op.drop_column("exams", "stock_sheet_id")

    op.drop_index("ix_answer_sheet_stocks_layout_preset_id", table_name="answer_sheet_stocks")
    op.drop_index("ix_answer_sheet_stocks_course_id", table_name="answer_sheet_stocks")
    op.drop_index("ix_answer_sheet_stocks_stock_uuid", table_name="answer_sheet_stocks")
    op.drop_table("answer_sheet_stocks")
