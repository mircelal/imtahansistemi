"""BLOK cavab açarı: qrup və altqrup üzrə ayrı siyahı.

Revision ID: 20261226_0083
Revises: 20261225_0082
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261226_0083"
down_revision = "20261225_0082"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "answer_keys",
        sa.Column("block_scope", sa.String(length=16), nullable=False, server_default=""),
    )
    op.create_index("ix_answer_keys_block_scope", "answer_keys", ["block_scope"])
    op.drop_constraint("uq_answer_keys_exam_variant_question", "answer_keys", type_="unique")
    op.create_unique_constraint(
        "uq_answer_keys_exam_variant_scope_question",
        "answer_keys",
        ["exam_id", "variant", "block_scope", "question_number"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_answer_keys_exam_variant_scope_question", "answer_keys", type_="unique")
    op.execute("DELETE FROM answer_keys WHERE block_scope <> ''")
    op.create_unique_constraint(
        "uq_answer_keys_exam_variant_question",
        "answer_keys",
        ["exam_id", "variant", "question_number"],
    )
    op.drop_index("ix_answer_keys_block_scope", table_name="answer_keys")
    op.drop_column("answer_keys", "block_scope")
