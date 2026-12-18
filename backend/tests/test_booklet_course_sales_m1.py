"""M1: kurs PDF satış schema + feature flag OFF."""

from __future__ import annotations

from app.config import Settings
from app.models.entities import (
    BookletCatalogItem,
    BookletCourseEntitlement,
    BookletCourseOffer,
    BookletOrder,
    BookletOrderStatus,
    BookletPaymentMethod,
    WalletTransactionType,
)


def test_feature_flag_defaults_off():
    s = Settings(
        secret_key="x",
        database_url="postgresql+asyncpg://t:t@127.0.0.1:5432/t",
        sync_database_url="postgresql://t:t@127.0.0.1:5432/t",
        celery_broker_url="redis://127.0.0.1:6379/0",
        celery_result_backend="redis://127.0.0.1:6379/0",
        minio_endpoint="127.0.0.1:9000",
        minio_root_user="minio",
        minio_root_password="minio12345",
    )
    assert s.booklet_course_sales_enabled is False


def test_wallet_booklet_tx_types_exist():
    assert WalletTransactionType.BOOKLET_DEBIT.value == "booklet_debit"
    assert WalletTransactionType.BOOKLET_REFUND.value == "booklet_refund"


def test_booklet_order_enums():
    assert BookletOrderStatus.PENDING.value == "pending"
    assert BookletPaymentMethod.WALLET.value == "wallet"
    assert BookletPaymentMethod.FREE.value == "free"


def test_new_tables_registered_on_metadata():
    names = {
        BookletCatalogItem.__tablename__,
        BookletCourseOffer.__tablename__,
        BookletOrder.__tablename__,
        BookletCourseEntitlement.__tablename__,
    }
    assert names == {
        "booklet_catalog_items",
        "booklet_course_offers",
        "booklet_orders",
        "booklet_course_entitlements",
    }


def test_catalog_exam_unique_constraint_named():
    assert any(
        getattr(c, "name", None) == "uq_booklet_catalog_items_exam_id"
        for c in BookletCatalogItem.__table_args__
        if c is not None
    )


def test_entitlement_unique_course_item():
    assert any(
        getattr(c, "name", None) == "uq_booklet_course_entitlements_course_item"
        for c in BookletCourseEntitlement.__table_args__
        if c is not None
    )
