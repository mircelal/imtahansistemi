"""N2.1: confirmed student+exam unique index və cancel_reason.

Revision ID: 20261219_0057
Revises: 20261219_0056
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261219_0057"
down_revision = "20261219_0056"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    dupes = bind.execute(
        sa.text(
            """
            SELECT student_id, exam_id, COUNT(*) AS n
            FROM exam_sale_applications
            WHERE status = 'confirmed'
            GROUP BY student_id, exam_id
            HAVING COUNT(*) > 1
            """
        )
    ).fetchall()
    if dupes:
        details = ", ".join(f"student={r[0]} exam={r[1]} count={r[2]}" for r in dupes)
        raise RuntimeError(
            "N2.1 migration dayandı: eyni şagird+imtahan üçün birdən çox confirmed müraciət var. "
            "Avtomatik status dəyişilmədi. " + details
        )
    op.add_column(
        "exam_sale_applications",
        sa.Column("cancel_reason", sa.String(length=512), nullable=True),
    )
    op.create_index(
        "uq_exam_sale_applications_confirmed_student_exam",
        "exam_sale_applications",
        ["student_id", "exam_id"],
        unique=True,
        postgresql_where=sa.text("status = 'confirmed'"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_exam_sale_applications_confirmed_student_exam",
        table_name="exam_sale_applications",
    )
    op.drop_column("exam_sale_applications", "cancel_reason")
