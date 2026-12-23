"""AI Beyni köhnə testlər: imtahan növü, bir neçə fənn, sualın öz fənni.

Revision ID: 20261223_0075
Revises: 20261223_0074
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261223_0075"
down_revision = "20261223_0074"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ai_brain_tests", sa.Column("subjects", sa.JSON(), nullable=True))
    op.add_column("ai_brain_tests", sa.Column("format", sa.String(32), nullable=True))
    op.add_column("ai_brain_test_questions", sa.Column("subject", sa.String(32), nullable=True))
    op.create_index("ix_ai_brain_test_questions_subject", "ai_brain_test_questions", ["subject"])
    op.execute(
        "UPDATE ai_brain_test_questions SET subject = "
        "(SELECT t.subject FROM ai_brain_tests t WHERE t.id = ai_brain_test_questions.test_id)"
    )


def downgrade() -> None:
    op.drop_index("ix_ai_brain_test_questions_subject", table_name="ai_brain_test_questions")
    op.drop_column("ai_brain_test_questions", "subject")
    op.drop_column("ai_brain_tests", "format")
    op.drop_column("ai_brain_tests", "subjects")
