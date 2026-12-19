"""N1: course_exam_listings + grade prices. B2B booklet cədvəllərinə toxunmur.

Revision ID: 20261219_0055
Revises: 20261219_0054
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261219_0055"
down_revision = "20261219_0054"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "course_exam_listings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "course_id",
            sa.Integer(),
            sa.ForeignKey("courses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "catalog_item_id",
            sa.Integer(),
            sa.ForeignKey("booklet_catalog_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "session_id",
            sa.Integer(),
            sa.ForeignKey("exam_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("exam_type_slug", sa.String(length=32), nullable=False),
        sa.Column("default_price_amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="AZN"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_by_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint(
            "course_id", "catalog_item_id", name="uq_course_exam_listings_course_item"
        ),
    )
    op.create_index("ix_course_exam_listings_course_id", "course_exam_listings", ["course_id"])
    op.create_index(
        "ix_course_exam_listings_catalog_item_id", "course_exam_listings", ["catalog_item_id"]
    )
    op.create_index("ix_course_exam_listings_session_id", "course_exam_listings", ["session_id"])
    op.create_index(
        "ix_course_exam_listings_exam_type_slug", "course_exam_listings", ["exam_type_slug"]
    )
    op.create_index("ix_course_exam_listings_is_active", "course_exam_listings", ["is_active"])

    op.create_table(
        "course_exam_listing_grade_prices",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "listing_id",
            sa.Integer(),
            sa.ForeignKey("course_exam_listings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("grade_level", sa.Integer(), nullable=False),
        sa.Column("price_amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint(
            "listing_id",
            "grade_level",
            name="uq_course_exam_listing_grade_prices_listing_grade",
        ),
    )
    op.create_index(
        "ix_course_exam_listing_grade_prices_listing_id",
        "course_exam_listing_grade_prices",
        ["listing_id"],
    )
    op.create_index(
        "ix_course_exam_listing_grade_prices_grade_level",
        "course_exam_listing_grade_prices",
        ["grade_level"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_course_exam_listing_grade_prices_grade_level",
        table_name="course_exam_listing_grade_prices",
    )
    op.drop_index(
        "ix_course_exam_listing_grade_prices_listing_id",
        table_name="course_exam_listing_grade_prices",
    )
    op.drop_table("course_exam_listing_grade_prices")

    op.drop_index("ix_course_exam_listings_is_active", table_name="course_exam_listings")
    op.drop_index("ix_course_exam_listings_exam_type_slug", table_name="course_exam_listings")
    op.drop_index("ix_course_exam_listings_session_id", table_name="course_exam_listings")
    op.drop_index("ix_course_exam_listings_catalog_item_id", table_name="course_exam_listings")
    op.drop_index("ix_course_exam_listings_course_id", table_name="course_exam_listings")
    op.drop_table("course_exam_listings")
