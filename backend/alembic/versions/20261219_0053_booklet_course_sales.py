"""Kurs PDF kitabça satışı: catalog, offers, orders, entitlements

Revision ID: 20261219_0053
Revises: 20261219_0052
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261219_0053"
down_revision = "20261219_0052"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "booklet_catalog_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "session_id",
            sa.Integer(),
            sa.ForeignKey("exam_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "exam_id",
            sa.Integer(),
            sa.ForeignKey("exams.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("exam_type_slug", sa.String(length=32), nullable=False),
        sa.Column("grade_level", sa.Integer(), nullable=False),
        sa.Column("language_section", sa.String(length=8), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("object_key", sa.String(length=512), nullable=False),
        sa.Column("is_published", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("exam_id", name="uq_booklet_catalog_items_exam_id"),
    )
    op.create_index("ix_booklet_catalog_items_session_id", "booklet_catalog_items", ["session_id"])
    op.create_index("ix_booklet_catalog_items_exam_id", "booklet_catalog_items", ["exam_id"])
    op.create_index("ix_booklet_catalog_items_exam_type_slug", "booklet_catalog_items", ["exam_type_slug"])
    op.create_index("ix_booklet_catalog_items_grade_level", "booklet_catalog_items", ["grade_level"])
    op.create_index(
        "ix_booklet_catalog_items_language_section", "booklet_catalog_items", ["language_section"]
    )
    op.create_index("ix_booklet_catalog_items_is_published", "booklet_catalog_items", ["is_published"])

    op.create_table(
        "booklet_course_offers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "catalog_item_id",
            sa.Integer(),
            sa.ForeignKey("booklet_catalog_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "course_id",
            sa.Integer(),
            sa.ForeignKey("courses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("price_amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="AZN"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint(
            "catalog_item_id", "course_id", name="uq_booklet_course_offers_item_course"
        ),
    )
    op.create_index(
        "ix_booklet_course_offers_catalog_item_id", "booklet_course_offers", ["catalog_item_id"]
    )
    op.create_index("ix_booklet_course_offers_course_id", "booklet_course_offers", ["course_id"])
    op.create_index("ix_booklet_course_offers_is_active", "booklet_course_offers", ["is_active"])

    op.create_table(
        "booklet_orders",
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
            sa.ForeignKey("booklet_catalog_items.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "offer_id",
            sa.Integer(),
            sa.ForeignKey("booklet_course_offers.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("unit_price_amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="AZN"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("payment_method", sa.String(length=16), nullable=True),
        sa.Column(
            "payment_intent_id",
            sa.Integer(),
            sa.ForeignKey("payment_intents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_by_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("confirmed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_booklet_orders_course_id", "booklet_orders", ["course_id"])
    op.create_index("ix_booklet_orders_catalog_item_id", "booklet_orders", ["catalog_item_id"])
    op.create_index("ix_booklet_orders_offer_id", "booklet_orders", ["offer_id"])
    op.create_index("ix_booklet_orders_status", "booklet_orders", ["status"])
    op.create_index("ix_booklet_orders_payment_intent_id", "booklet_orders", ["payment_intent_id"])

    op.create_table(
        "booklet_course_entitlements",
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
            "order_id",
            sa.Integer(),
            sa.ForeignKey("booklet_orders.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("acquired_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint(
            "course_id",
            "catalog_item_id",
            name="uq_booklet_course_entitlements_course_item",
        ),
    )
    op.create_index(
        "ix_booklet_course_entitlements_course_id", "booklet_course_entitlements", ["course_id"]
    )
    op.create_index(
        "ix_booklet_course_entitlements_catalog_item_id",
        "booklet_course_entitlements",
        ["catalog_item_id"],
    )
    op.create_index(
        "ix_booklet_course_entitlements_order_id", "booklet_course_entitlements", ["order_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_booklet_course_entitlements_order_id", table_name="booklet_course_entitlements")
    op.drop_index(
        "ix_booklet_course_entitlements_catalog_item_id", table_name="booklet_course_entitlements"
    )
    op.drop_index("ix_booklet_course_entitlements_course_id", table_name="booklet_course_entitlements")
    op.drop_table("booklet_course_entitlements")

    op.drop_index("ix_booklet_orders_payment_intent_id", table_name="booklet_orders")
    op.drop_index("ix_booklet_orders_status", table_name="booklet_orders")
    op.drop_index("ix_booklet_orders_offer_id", table_name="booklet_orders")
    op.drop_index("ix_booklet_orders_catalog_item_id", table_name="booklet_orders")
    op.drop_index("ix_booklet_orders_course_id", table_name="booklet_orders")
    op.drop_table("booklet_orders")

    op.drop_index("ix_booklet_course_offers_is_active", table_name="booklet_course_offers")
    op.drop_index("ix_booklet_course_offers_course_id", table_name="booklet_course_offers")
    op.drop_index("ix_booklet_course_offers_catalog_item_id", table_name="booklet_course_offers")
    op.drop_table("booklet_course_offers")

    op.drop_index("ix_booklet_catalog_items_is_published", table_name="booklet_catalog_items")
    op.drop_index("ix_booklet_catalog_items_language_section", table_name="booklet_catalog_items")
    op.drop_index("ix_booklet_catalog_items_grade_level", table_name="booklet_catalog_items")
    op.drop_index("ix_booklet_catalog_items_exam_type_slug", table_name="booklet_catalog_items")
    op.drop_index("ix_booklet_catalog_items_exam_id", table_name="booklet_catalog_items")
    op.drop_index("ix_booklet_catalog_items_session_id", table_name="booklet_catalog_items")
    op.drop_table("booklet_catalog_items")
