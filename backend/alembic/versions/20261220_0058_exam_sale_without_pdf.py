"""B2C listing imtahana bağlanır; PDF kataloqu istəyə bağlı qalır.

Revision ID: 20261220_0058
Revises: 20261219_0057
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261220_0058"
down_revision = "20261219_0057"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "exams",
        sa.Column("b2c_sale_published", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_exams_b2c_sale_published", "exams", ["b2c_sale_published"])

    op.add_column("course_exam_listings", sa.Column("exam_id", sa.Integer(), nullable=True))
    op.execute(
        """
        UPDATE course_exam_listings AS listing
        SET exam_id = catalog.exam_id
        FROM booklet_catalog_items AS catalog
        WHERE listing.catalog_item_id = catalog.id
        """
    )
    op.alter_column("course_exam_listings", "exam_id", nullable=False)
    op.create_foreign_key(
        "fk_course_exam_listings_exam_id",
        "course_exam_listings",
        "exams",
        ["exam_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_course_exam_listings_exam_id", "course_exam_listings", ["exam_id"])
    op.drop_constraint("uq_course_exam_listings_course_item", "course_exam_listings", type_="unique")
    op.create_unique_constraint(
        "uq_course_exam_listings_course_exam",
        "course_exam_listings",
        ["course_id", "exam_id"],
    )
    op.alter_column("course_exam_listings", "catalog_item_id", existing_type=sa.Integer(), nullable=True)

    op.alter_column("exam_sale_applications", "catalog_item_id", existing_type=sa.Integer(), nullable=True)

    op.execute(
        """
        UPDATE exams
        SET b2c_sale_published = true
        WHERE id IN (SELECT exam_id FROM course_exam_listings WHERE exam_id IS NOT NULL)
        """
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE course_exam_listings AS listing
        SET catalog_item_id = catalog.id
        FROM booklet_catalog_items AS catalog
        WHERE listing.catalog_item_id IS NULL
          AND catalog.exam_id = listing.exam_id
        """
    )
    op.execute(
        """
        UPDATE exam_sale_applications AS application
        SET catalog_item_id = listing.catalog_item_id
        FROM course_exam_listings AS listing
        WHERE application.listing_id = listing.id
          AND application.catalog_item_id IS NULL
        """
    )
    op.alter_column("exam_sale_applications", "catalog_item_id", existing_type=sa.Integer(), nullable=False)
    op.alter_column("course_exam_listings", "catalog_item_id", existing_type=sa.Integer(), nullable=False)
    op.drop_constraint("uq_course_exam_listings_course_exam", "course_exam_listings", type_="unique")
    op.create_unique_constraint(
        "uq_course_exam_listings_course_item",
        "course_exam_listings",
        ["course_id", "catalog_item_id"],
    )
    op.drop_index("ix_course_exam_listings_exam_id", table_name="course_exam_listings")
    op.drop_constraint("fk_course_exam_listings_exam_id", "course_exam_listings", type_="foreignkey")
    op.drop_column("course_exam_listings", "exam_id")
    op.drop_index("ix_exams_b2c_sale_published", table_name="exams")
    op.drop_column("exams", "b2c_sale_published")
