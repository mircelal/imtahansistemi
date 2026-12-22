"""Sertifikat proqramları (sistem / kurs) və verilmiş sertifikatlar.

Revision ID: 20261222_0066
Revises: 20261222_0065
"""

from __future__ import annotations

from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision = "20261222_0066"
down_revision = "20261222_0065"
branch_labels = None
depends_on = None

DEFAULT_FIELDS = ["student_name", "grade", "exam", "score", "percent", "rank", "date", "code", "qr"]


def upgrade() -> None:
    programs = op.create_table(
        "certificate_programs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="CASCADE"), nullable=True, index=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true(), index=True),
        sa.Column("rule_type", sa.String(16), nullable=False, server_default="percent"),
        sa.Column("rule_value", sa.Float(), nullable=True),
        sa.Column("title", sa.String(120), nullable=False, server_default="SERTİFİKAT"),
        sa.Column("subtitle", sa.String(255), nullable=True),
        sa.Column("body_text", sa.Text(), nullable=True),
        sa.Column("signer_name", sa.String(120), nullable=True),
        sa.Column("signer_title", sa.String(120), nullable=True),
        sa.Column("fields", sa.JSON(), nullable=False),
        sa.Column("background_object", sa.String(512), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_table(
        "certificates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(32), nullable=False, unique=True, index=True),
        sa.Column("verify_token", sa.String(64), nullable=False, unique=True, index=True),
        sa.Column(
            "program_id", sa.Integer(), sa.ForeignKey("certificate_programs.id", ondelete="CASCADE"),
            nullable=False, index=True,
        ),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="CASCADE"), nullable=True, index=True),
        sa.Column(
            "student_id", sa.Integer(), sa.ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True
        ),
        sa.Column("exam_id", sa.Integer(), sa.ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("rank", sa.Integer(), nullable=True),
        sa.Column("participants", sa.Integer(), nullable=True),
        sa.Column("tier", sa.String(16), nullable=True),
        sa.Column("source", sa.String(16), nullable=False, server_default="scan"),
        sa.Column("student_name", sa.String(255), nullable=False),
        sa.Column("grade_level", sa.Integer(), nullable=True),
        sa.Column("exam_title", sa.String(255), nullable=False),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("max_score", sa.Float(), nullable=True),
        sa.Column("percent", sa.Float(), nullable=True),
        sa.Column("is_auto", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("status", sa.String(16), nullable=False, server_default="active", index=True),
        sa.Column("issued_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("revoked_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("revoked_reason", sa.String(255), nullable=True),
        sa.Column("issued_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP"), index=True),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("program_id", "student_id", "exam_id", name="uq_certificates_program_student_exam"),
    )
    op.bulk_insert(
        programs,
        [{
            "course_id": None, "name": "Uğur sertifikatı", "is_active": True, "rule_type": "percent",
            "rule_value": 50.0, "title": "SERTİFİKAT", "subtitle": "UĞUR SERTİFİKATI", "fields": DEFAULT_FIELDS,
        }],
    )
    # Avtomatik sertifikat yalnız bu andan sonrakı nəticələrə verilir (köhnələrə toplu bildiriş getməsin).
    settings = sa.table("system_settings", sa.column("key", sa.String), sa.column("value", sa.Text))
    op.bulk_insert(settings, [{"key": "certificate_auto_since", "value": datetime.utcnow().isoformat()}])


def downgrade() -> None:
    op.execute("DELETE FROM system_settings WHERE key = 'certificate_auto_since'")
    op.drop_table("certificates")
    op.drop_table("certificate_programs")
