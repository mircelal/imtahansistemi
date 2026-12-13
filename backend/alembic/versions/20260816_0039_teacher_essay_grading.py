"""Teacher role, exam grading assignments, essay submit lock

Revision ID: 20260816_0039
Revises: 20260807_0038
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20260816_0039"
down_revision = "20260807_0038"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    if conn.dialect.name == "postgresql":
        op.execute(sa.text("ALTER TYPE userrole ADD VALUE IF NOT EXISTS 'TEACHER'"))

    op.add_column(
        "exams",
        sa.Column("essay_grading_status", sa.String(length=32), nullable=False, server_default="not_required"),
    )
    op.create_index("ix_exams_essay_grading_status", "exams", ["essay_grading_status"])
    op.add_column("exams", sa.Column("essay_results_submitted_at", sa.DateTime(), nullable=True))
    op.add_column(
        "exams",
        sa.Column(
            "essay_results_submitted_by",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_exams_essay_results_submitted_by", "exams", ["essay_results_submitted_by"])

    op.create_table(
        "exam_grading_assignments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exam_id", sa.Integer(), sa.ForeignKey("exams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("teacher_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("assigned_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("assigned_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("unassigned_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("exam_id", "teacher_id", name="uq_exam_grading_exam_teacher"),
    )
    op.create_index("ix_exam_grading_assignments_exam_id", "exam_grading_assignments", ["exam_id"])
    op.create_index("ix_exam_grading_assignments_teacher_id", "exam_grading_assignments", ["teacher_id"])
    op.create_index("ix_exam_grading_assignments_assigned_by", "exam_grading_assignments", ["assigned_by"])
    op.create_index("ix_exam_grading_assignments_unassigned_at", "exam_grading_assignments", ["unassigned_at"])

    # Essay suallı mövcud imtahanlar — təyin gözləyir
    op.execute(
        sa.text(
            """
            UPDATE exams
            SET essay_grading_status = 'awaiting_assignment'
            WHERE id IN (
                SELECT DISTINCT exam_id FROM questions
                WHERE lower(cast(qtype AS varchar)) IN ('essay', 'ESSAY')
            )
            """
        )
    )


def downgrade() -> None:
    op.drop_index("ix_exam_grading_assignments_unassigned_at", table_name="exam_grading_assignments")
    op.drop_index("ix_exam_grading_assignments_assigned_by", table_name="exam_grading_assignments")
    op.drop_index("ix_exam_grading_assignments_teacher_id", table_name="exam_grading_assignments")
    op.drop_index("ix_exam_grading_assignments_exam_id", table_name="exam_grading_assignments")
    op.drop_table("exam_grading_assignments")
    op.drop_index("ix_exams_essay_results_submitted_by", table_name="exams")
    op.drop_column("exams", "essay_results_submitted_by")
    op.drop_column("exams", "essay_results_submitted_at")
    op.drop_index("ix_exams_essay_grading_status", table_name="exams")
    op.drop_column("exams", "essay_grading_status")
