"""AI Beyni: formata uyğun sual dəstləri.

Revision ID: 20261222_0072
Revises: 20261222_0071
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261222_0072"
down_revision = "20261222_0071"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_brain_sets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("format", sa.String(32), nullable=False),
        sa.Column("sector", sa.String(8), nullable=False),
        sa.Column("grade_level", sa.Integer(), nullable=False),
        sa.Column("config", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="queued"),
        sa.Column("status_message", sa.Text(), nullable=True),
        sa.Column("n_items", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("n_done", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("n_flagged", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("lease_until", sa.DateTime(), nullable=True),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "ai_brain_set_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("set_id", sa.Integer(), sa.ForeignKey("ai_brain_sets.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("section", sa.String(64), nullable=False),
        sa.Column("subject", sa.String(32), nullable=True),
        sa.Column("qtype", sa.String(16), nullable=False),
        sa.Column("multi", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("target", sa.String(8), nullable=False),
        sa.Column("topic_id", sa.Integer(), sa.ForeignKey("ai_brain_book_topics.id", ondelete="SET NULL"), nullable=True),
        sa.Column("topic_title", sa.String(500), nullable=True),
        sa.Column("origin", sa.String(16), nullable=False, server_default="ai"),
        sa.Column("group_no", sa.Integer(), nullable=True),
        sa.Column(
            "source_question_id",
            sa.Integer(),
            sa.ForeignKey("ai_brain_test_questions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("asset_id", sa.Integer(), sa.ForeignKey("ai_brain_assets.id", ondelete="SET NULL"), nullable=True),
        sa.Column("want_image", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("passage", sa.Text(), nullable=True),
        sa.Column("stem", sa.Text(), nullable=True),
        sa.Column("image_url", sa.String(255), nullable=True),
        sa.Column("options", sa.JSON(), nullable=True),
        sa.Column("answer_1", sa.String(255), nullable=True),
        sa.Column("answer_2", sa.String(255), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("bloom", sa.Integer(), nullable=True),
        sa.Column("steps", sa.Integer(), nullable=True),
        sa.Column("difficulty", sa.Float(), nullable=True),
        sa.Column("source_page", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("flag_reason", sa.Text(), nullable=True),
        sa.Column("bank_question_id", sa.Integer(), sa.ForeignKey("bank_questions.id", ondelete="SET NULL"), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("ai_brain_set_items")
    op.drop_table("ai_brain_sets")
