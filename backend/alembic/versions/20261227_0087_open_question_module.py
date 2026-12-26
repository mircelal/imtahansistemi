"""Açıq suallar modulu: marker profilləri, operator icazələri, tapşırıq bölgüsü və balans jurnalı.

Revision ID: 20261227_0087
Revises: 20261226_0086
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261227_0087"
down_revision = "20261226_0086"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "marker_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subjects_json", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("grades_json", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("default_rate_azn", sa.Float(), nullable=False, server_default="0.03"),
        sa.Column("subject_rates_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("daily_limit", sa.Integer(), nullable=False, server_default="200"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", name="uq_marker_profiles_user_id"),
    )
    op.create_index("ix_marker_profiles_user_id", "marker_profiles", ["user_id"])
    op.create_index("ix_marker_profiles_is_active", "marker_profiles", ["is_active"])

    op.create_table(
        "essay_operator_permissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("course_ids_json", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("subjects_json", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("can_view_courses", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("can_assign_tasks", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("can_manage_markers", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("can_approve_results", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("can_view_finance", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("can_pay_markers", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", name="uq_essay_operator_permissions_user_id"),
    )
    op.create_index("ix_essay_operator_permissions_user_id", "essay_operator_permissions", ["user_id"])
    op.create_index("ix_essay_operator_permissions_is_active", "essay_operator_permissions", ["is_active"])

    op.create_table(
        "essay_task_assignments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exam_id", sa.Integer(), sa.ForeignKey("exams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("item_id", sa.String(length=128), nullable=False),
        sa.Column("subject_name", sa.String(length=128), nullable=True),
        sa.Column("grade_level", sa.Integer(), nullable=True),
        sa.Column("question_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("grading_mode", sa.String(length=24), nullable=False, server_default="marker"),
        sa.Column("distribution_mode", sa.String(length=24), nullable=False, server_default="manual"),
        sa.Column("marker_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("rate_azn", sa.Float(), nullable=False, server_default="0.03"),
        sa.Column("marker_points", sa.Float(), nullable=True),
        sa.Column("ai_points", sa.Float(), nullable=True),
        sa.Column("approved_points", sa.Float(), nullable=True),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("assigned_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("assigned_at", sa.DateTime(), nullable=True),
        sa.Column("graded_at", sa.DateTime(), nullable=True),
        sa.Column("reviewed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("exam_id", "item_id", name="uq_essay_task_exam_item"),
    )
    op.create_index("ix_essay_task_assignments_exam_id", "essay_task_assignments", ["exam_id"])
    op.create_index("ix_essay_task_assignments_course_id", "essay_task_assignments", ["course_id"])
    op.create_index("ix_essay_task_assignments_item_id", "essay_task_assignments", ["item_id"])
    op.create_index("ix_essay_task_assignments_subject_name", "essay_task_assignments", ["subject_name"])
    op.create_index("ix_essay_task_assignments_grade_level", "essay_task_assignments", ["grade_level"])
    op.create_index("ix_essay_task_assignments_grading_mode", "essay_task_assignments", ["grading_mode"])
    op.create_index("ix_essay_task_assignments_marker_user_id", "essay_task_assignments", ["marker_user_id"])
    op.create_index("ix_essay_task_assignments_status", "essay_task_assignments", ["status"])

    op.create_table(
        "marker_wallet_transactions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("marker_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tx_type", sa.String(length=24), nullable=False),
        sa.Column("amount_azn", sa.Float(), nullable=False, server_default="0"),
        sa.Column(
            "task_assignment_id",
            sa.Integer(),
            sa.ForeignKey("essay_task_assignments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("exam_id", sa.Integer(), sa.ForeignKey("exams.id", ondelete="SET NULL"), nullable=True),
        sa.Column("subject_name", sa.String(length=128), nullable=True),
        sa.Column("question_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("rate_azn", sa.Float(), nullable=False, server_default="0"),
        sa.Column("idempotency_key", sa.String(length=160), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("idempotency_key", name="uq_marker_wallet_tx_idempotency"),
    )
    op.create_index("ix_marker_wallet_transactions_marker_user_id", "marker_wallet_transactions", ["marker_user_id"])
    op.create_index("ix_marker_wallet_transactions_tx_type", "marker_wallet_transactions", ["tx_type"])
    op.create_index(
        "ix_marker_wallet_transactions_task_assignment_id",
        "marker_wallet_transactions",
        ["task_assignment_id"],
    )
    op.create_index("ix_marker_wallet_transactions_exam_id", "marker_wallet_transactions", ["exam_id"])
    op.create_index("ix_marker_wallet_transactions_created_at", "marker_wallet_transactions", ["created_at"])


def downgrade() -> None:
    op.drop_table("marker_wallet_transactions")
    op.drop_table("essay_task_assignments")
    op.drop_table("essay_operator_permissions")
    op.drop_table("marker_profiles")
