"""AI Beyni: köhnə testlərin daxil edilməsi (sənəd + suallar).

Revision ID: 20261222_0070
Revises: 20261222_0069
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261222_0070"
down_revision = "20261222_0069"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_brain_tests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("sector", sa.String(8), nullable=False, server_default="az"),
        sa.Column("subject", sa.String(32), nullable=False),
        sa.Column("grade_level", sa.Integer(), nullable=True),
        sa.Column("original_filename", sa.String(512), nullable=False),
        sa.Column("object_key", sa.String(512), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(16), nullable=False, server_default="queued", index=True),
        sa.Column("status_message", sa.Text(), nullable=True),
        sa.Column("n_questions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("n_flagged", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("lease_until", sa.DateTime(), nullable=True),
        sa.Column("uploaded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "ai_brain_test_questions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("test_id", sa.Integer(), sa.ForeignKey("ai_brain_tests.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("order_no", sa.Integer(), nullable=False),
        sa.Column("qtype", sa.String(16), nullable=False, server_default="mcq"),
        sa.Column("stem", sa.Text(), nullable=False),
        sa.Column("options", sa.JSON(), nullable=True),
        sa.Column("answer_1", sa.String(64), nullable=True),
        sa.Column("answer_2", sa.String(64), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("topic_id", sa.Integer(), sa.ForeignKey("ai_brain_book_topics.id", ondelete="SET NULL"), nullable=True),
        sa.Column("topic_title", sa.String(512), nullable=True),
        sa.Column("bloom", sa.Integer(), nullable=True),
        sa.Column("steps", sa.Integer(), nullable=True),
        sa.Column("difficulty", sa.Float(), nullable=True),
        sa.Column("has_image", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft", index=True),
        sa.Column("flag_reason", sa.String(255), nullable=True),
        sa.Column("stem_hash", sa.String(40), nullable=False, index=True),
        sa.Column("bank_question_id", sa.Integer(), sa.ForeignKey("bank_questions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("ai_brain_test_questions")
    op.drop_table("ai_brain_tests")
