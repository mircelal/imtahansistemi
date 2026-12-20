"""Kursun öz sual bazası, fənləri və hesablama profilləri.

Revision ID: 20261220_0062
Revises: 20261220_0061
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261220_0062"
down_revision = "20261220_0061"
branch_labels = None
depends_on = None

_TABLES = ("bank_subjects", "bank_questions", "exam_scoring_profiles")


def upgrade() -> None:
    for table in _TABLES:
        op.add_column(
            table,
            sa.Column(
                "course_id",
                sa.Integer(),
                sa.ForeignKey("courses.id", ondelete="CASCADE", name=f"fk_{table}_course_id"),
                nullable=True,
            ),
        )
        op.create_index(f"ix_{table}_course_id", table, ["course_id"])
    op.drop_constraint("uq_bank_subjects_short_code", "bank_subjects", type_="unique")
    op.create_index("ix_bank_subjects_short_code", "bank_subjects", ["short_code"])


def downgrade() -> None:
    op.drop_index("ix_bank_subjects_short_code", table_name="bank_subjects")
    op.create_unique_constraint("uq_bank_subjects_short_code", "bank_subjects", ["short_code"])
    for table in reversed(_TABLES):
        op.drop_index(f"ix_{table}_course_id", table_name=table)
        op.drop_constraint(f"fk_{table}_course_id", table, type_="foreignkey")
        op.drop_column(table, "course_id")
