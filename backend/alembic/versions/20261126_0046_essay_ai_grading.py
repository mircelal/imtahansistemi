"""Essay AI grading fields + OCR text

Revision ID: 20261126_0046
Revises: 20261121_0045
"""

from alembic import op
import sqlalchemy as sa

revision = "20261126_0046"
down_revision = "20261121_0045"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("essay_grades", "online_essay_grades"):
        op.add_column(table, sa.Column("ai_status", sa.String(length=32), nullable=True))
        op.add_column(table, sa.Column("ai_confidence", sa.Float(), nullable=True))
        op.add_column(table, sa.Column("ai_reason", sa.Text(), nullable=True))
        op.add_column(table, sa.Column("ai_suggested_points", sa.Float(), nullable=True))
        op.add_column(table, sa.Column("ai_ocr_text", sa.Text(), nullable=True))
        op.alter_column(table, "graded_by", existing_type=sa.Integer(), nullable=True)


def downgrade() -> None:
    for table in ("essay_grades", "online_essay_grades"):
        # graded_by-ni geri NOT NULL etmək üçün əvvəl NULL sətirləri doldurmaq lazım ola bilər —
        # downgrade sadəcə sütunları silir və graded_by-ni toxunmur (təhlükəsizlik).
        op.drop_column(table, "ai_ocr_text")
        op.drop_column(table, "ai_suggested_points")
        op.drop_column(table, "ai_reason")
        op.drop_column(table, "ai_confidence")
        op.drop_column(table, "ai_status")
