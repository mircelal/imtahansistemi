"""AI Beyni materialları cədvəli

Revision ID: 20261218_0050
Revises: 20261215_0049
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261218_0050"
down_revision = "20261215_0049"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_brain_materials",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exam_kind", sa.String(length=32), nullable=False),
        sa.Column("monitor_variant", sa.String(length=16), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("grade_level", sa.Integer(), nullable=True),
        sa.Column("subject_name", sa.String(length=128), nullable=True),
        sa.Column("material_date", sa.String(length=32), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("original_filename", sa.String(length=512), nullable=False),
        sa.Column("content_type", sa.String(length=128), nullable=True),
        sa.Column("byte_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("object_key", sa.String(length=512), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("status_message", sa.Text(), nullable=True),
        sa.Column("uploaded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_ai_brain_materials_exam_kind", "ai_brain_materials", ["exam_kind"])
    op.create_index("ix_ai_brain_materials_grade_level", "ai_brain_materials", ["grade_level"])
    op.create_index("ix_ai_brain_materials_status", "ai_brain_materials", ["status"])


def downgrade() -> None:
    op.drop_index("ix_ai_brain_materials_status", table_name="ai_brain_materials")
    op.drop_index("ix_ai_brain_materials_grade_level", table_name="ai_brain_materials")
    op.drop_index("ix_ai_brain_materials_exam_kind", table_name="ai_brain_materials")
    op.drop_table("ai_brain_materials")
