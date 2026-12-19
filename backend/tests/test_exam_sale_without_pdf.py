"""PDF olmadan imtahan satışı: migration və B2B toxunulmazlığı."""

from __future__ import annotations

import inspect
from pathlib import Path

from app.models.entities import CourseExamListing, Exam, ExamSaleApplication
from app.routers import booklet_sales
from app.services import course_exam_listings as listing_svc


def test_migration_0058_keeps_history_and_drops_required_catalog():
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "20261220_0058_exam_sale_without_pdf.py"
    src = path.read_text(encoding="utf-8")
    assert 'revision = "20261220_0058"' in src
    assert 'down_revision = "20261219_0057"' in src
    assert "b2c_sale_published" in src
    assert "exam_id" in src
    assert "nullable=True" in src
    assert "drop_table" not in src
    assert "booklet_orders" not in src
    assert "booklet_course_entitlements" not in src


def test_listing_and_application_models_allow_missing_pdf():
    assert CourseExamListing.__table__.c.catalog_item_id.nullable is True
    assert CourseExamListing.__table__.c.exam_id.nullable is False
    assert ExamSaleApplication.__table__.c.catalog_item_id.nullable is True
    assert Exam.__table__.c.b2c_sale_published.nullable is False


def test_b2b_publish_still_requires_pdf():
    src = inspect.getsource(booklet_sales.patch_catalog_publish)
    assert "PDF olmadan yayımlamaq olmaz" in src
    assert "booklet_course_sales_enabled" in inspect.getsource(booklet_sales._require_flag)


def test_b2c_sellable_does_not_require_pdf_or_entitlement():
    src = inspect.getsource(listing_svc.exam_is_b2c_sellable)
    assert "b2c_sale_published" in src
    assert "object_key" not in src
    create_src = inspect.getsource(listing_svc.create_listing)
    assert "assert_course_can_list_catalog" not in create_src
    assert "assert_exam_can_be_listed" in inspect.getsource(listing_svc._resolve_exam_for_create)
