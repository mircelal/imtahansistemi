"""AI Beyni bilik bazası chunk-ları + material.chunk_count

Revision ID: 20261219_0052
Revises: 20261219_0051
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261219_0052"
down_revision = "20261219_0051"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ai_brain_materials",
        sa.Column("chunk_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_table(
        "ai_brain_chunks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "material_id",
            sa.Integer(),
            sa.ForeignKey("ai_brain_materials.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("exam_kind", sa.String(length=32), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_ai_brain_chunks_material_id", "ai_brain_chunks", ["material_id"])
    op.create_index("ix_ai_brain_chunks_exam_kind", "ai_brain_chunks", ["exam_kind"])


def downgrade() -> None:
    op.drop_index("ix_ai_brain_chunks_exam_kind", table_name="ai_brain_chunks")
    op.drop_index("ix_ai_brain_chunks_material_id", table_name="ai_brain_chunks")
    op.drop_table("ai_brain_chunks")
    op.drop_column("ai_brain_materials", "chunk_count")
