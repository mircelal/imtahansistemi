"""N5: yekun hazırlıq qapıları — flag OFF, FIN sızması, migration zənciri."""

from __future__ import annotations

from pathlib import Path

from app.config import Settings
from app.schemas.exam_sale_admin import ExamSaleAdminApplicationOut
from app.schemas.exam_sale_marketplace import MarketplaceListingOut


def test_b2c_flag_default_off():
    assert Settings().course_exam_b2c_sales_enabled is False


def test_marketplace_listing_schema_has_no_fin():
    assert "fin_code" not in MarketplaceListingOut.model_fields


def test_admin_application_fin_optional():
    assert "fin_code" in ExamSaleAdminApplicationOut.model_fields


def test_migration_chain_0054_to_0057():
    root = Path(__file__).resolve().parents[1] / "alembic" / "versions"
    files = {
        "20261219_0054": "20261219_0053",
        "20261219_0055": "20261219_0054",
        "20261219_0056": "20261219_0055",
        "20261219_0057": "20261219_0056",
    }
    for rev, down in files.items():
        matches = list(root.glob(f"*_{rev.split('_')[-1]}_*.py"))
        assert matches, rev
        src = matches[0].read_text(encoding="utf-8")
        assert f'revision = "{rev}"' in src
        assert f'down_revision = "{down}"' in src
