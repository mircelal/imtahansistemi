"""N2: exam_sale_applications. B2B/kassa cədvəllərinə toxunmur.

Revision ID: 20261219_0056
Revises: 20261219_0055
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261219_0056"
down_revision = "20261219_0055"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "exam_sale_applications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "listing_id",
            sa.Integer(),
            sa.ForeignKey("course_exam_listings.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "course_id",
            sa.Integer(),
            sa.ForeignKey("courses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "catalog_item_id",
            sa.Integer(),
            sa.ForeignKey("booklet_catalog_items.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "exam_id",
            sa.Integer(),
            sa.ForeignKey("exams.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Integer(),
            sa.ForeignKey("students.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("student_full_name", sa.String(length=255), nullable=False),
        sa.Column("fin_code", sa.String(length=7), nullable=True),
        sa.Column("grade_level", sa.Integer(), nullable=False),
        sa.Column("price_amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="AZN"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("reject_reason", sa.String(length=512), nullable=True),
        sa.Column(
            "ticket_id",
            sa.Integer(),
            sa.ForeignKey("exam_tickets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "ticket_order_id",
            sa.Integer(),
            sa.ForeignKey("ticket_orders.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("confirmed_at", sa.DateTime(), nullable=True),
        sa.Column(
            "confirmed_by_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("rejected_at", sa.DateTime(), nullable=True),
        sa.Column(
            "rejected_by_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("cancelled_at", sa.DateTime(), nullable=True),
        sa.Column(
            "cancelled_by_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("ticket_order_id", name="uq_exam_sale_applications_ticket_order_id"),
    )
    op.create_index("ix_exam_sale_applications_listing_id", "exam_sale_applications", ["listing_id"])
    op.create_index("ix_exam_sale_applications_course_id", "exam_sale_applications", ["course_id"])
    op.create_index(
        "ix_exam_sale_applications_catalog_item_id", "exam_sale_applications", ["catalog_item_id"]
    )
    op.create_index("ix_exam_sale_applications_exam_id", "exam_sale_applications", ["exam_id"])
    op.create_index("ix_exam_sale_applications_user_id", "exam_sale_applications", ["user_id"])
    op.create_index("ix_exam_sale_applications_student_id", "exam_sale_applications", ["student_id"])
    op.create_index("ix_exam_sale_applications_fin_code", "exam_sale_applications", ["fin_code"])
    op.create_index("ix_exam_sale_applications_grade_level", "exam_sale_applications", ["grade_level"])
    op.create_index("ix_exam_sale_applications_status", "exam_sale_applications", ["status"])
    op.create_index("ix_exam_sale_applications_ticket_id", "exam_sale_applications", ["ticket_id"])
    op.create_index(
        "ix_exam_sale_applications_ticket_order_id", "exam_sale_applications", ["ticket_order_id"]
    )
    op.create_index(
        "uq_exam_sale_applications_active_student_course_exam",
        "exam_sale_applications",
        ["student_id", "course_id", "exam_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'confirmed')"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_exam_sale_applications_active_student_course_exam",
        table_name="exam_sale_applications",
    )
    op.drop_index("ix_exam_sale_applications_ticket_order_id", table_name="exam_sale_applications")
    op.drop_index("ix_exam_sale_applications_ticket_id", table_name="exam_sale_applications")
    op.drop_index("ix_exam_sale_applications_status", table_name="exam_sale_applications")
    op.drop_index("ix_exam_sale_applications_grade_level", table_name="exam_sale_applications")
    op.drop_index("ix_exam_sale_applications_fin_code", table_name="exam_sale_applications")
    op.drop_index("ix_exam_sale_applications_student_id", table_name="exam_sale_applications")
    op.drop_index("ix_exam_sale_applications_user_id", table_name="exam_sale_applications")
    op.drop_index("ix_exam_sale_applications_exam_id", table_name="exam_sale_applications")
    op.drop_index("ix_exam_sale_applications_catalog_item_id", table_name="exam_sale_applications")
    op.drop_index("ix_exam_sale_applications_course_id", table_name="exam_sale_applications")
    op.drop_index("ix_exam_sale_applications_listing_id", table_name="exam_sale_applications")
    op.drop_table("exam_sale_applications")
