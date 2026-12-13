"""Cavab açarına kitabça variantı (A–D)

Revision ID: 20260908_0044
Revises: 20260901_0043
"""

from alembic import op
import sqlalchemy as sa

revision = "20260908_0044"
down_revision = "20260901_0043"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "answer_keys",
        sa.Column("variant", sa.String(length=8), nullable=False, server_default="A"),
    )
    op.create_index("ix_answer_keys_variant", "answer_keys", ["variant"])
    op.drop_constraint("uq_answer_keys_exam_question", "answer_keys", type_="unique")
    op.create_unique_constraint(
        "uq_answer_keys_exam_variant_question",
        "answer_keys",
        ["exam_id", "variant", "question_number"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_answer_keys_exam_variant_question", "answer_keys", type_="unique")
    # Keep only variant=A rows so unique (exam_id, question_number) can be restored
    op.execute("DELETE FROM answer_keys WHERE variant <> 'A'")
    op.create_unique_constraint(
        "uq_answer_keys_exam_question",
        "answer_keys",
        ["exam_id", "question_number"],
    )
    op.drop_index("ix_answer_keys_variant", table_name="answer_keys")
    op.drop_column("answer_keys", "variant")
