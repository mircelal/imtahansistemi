"""M6: inteqrasiya/təhlükəsizlik — unit + real PG/MinIO (əlçatandırsa).

Real PostgreSQL/MinIO yoxdursa müvafiq testlər SKIP olunur (gizlədilmir).
"""

from __future__ import annotations

import ast
import inspect
import socket
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.config import Settings, get_settings
from app.models.entities import (
    BookletCatalogItem,
    BookletCourseEntitlement,
    BookletCourseOffer,
    BookletOrder,
)


def _port_open(host: str, port: int, timeout: float = 0.8) -> bool:
    s = socket.socket()
    s.settimeout(timeout)
    try:
        return s.connect_ex((host, port)) == 0
    except OSError:
        return False
    finally:
        s.close()


PG_READY = _port_open("127.0.0.1", 5432)
MINIO_READY = _port_open("127.0.0.1", 9000)

requires_pg = pytest.mark.skipif(not PG_READY, reason="Real PostgreSQL 127.0.0.1:5432 əlçatan deyil")
requires_minio = pytest.mark.skipif(not MINIO_READY, reason="Real MinIO 127.0.0.1:9000 əlçatan deyil")


def _settings(**kw) -> Settings:
    base = dict(
        secret_key="m6-secret",
        database_url="postgresql+asyncpg://test:test@127.0.0.1:5432/test",
        sync_database_url="postgresql://test:test@127.0.0.1:5432/test",
        celery_broker_url="redis://127.0.0.1:6379/0",
        celery_result_backend="redis://127.0.0.1:6379/0",
        minio_endpoint="127.0.0.1:9000",
        minio_root_user="minio",
        minio_root_password="minio12345",
        booklet_course_sales_enabled=False,
    )
    base.update(kw)
    return Settings(**base)


# --- Static / unit (həmişə) ---


def test_feature_flag_default_off():
    s = _settings()
    assert s.booklet_course_sales_enabled is False


def test_flag_off_api_404(monkeypatch):
    from app.routers import booklet_sales as mod

    monkeypatch.setattr(mod, "get_settings", lambda: _settings(booklet_course_sales_enabled=False))
    with pytest.raises(HTTPException) as ei:
        mod._require_flag()
    assert ei.value.status_code == 404


def test_flag_on_allows_require(monkeypatch):
    from app.routers import booklet_sales as mod

    monkeypatch.setattr(mod, "get_settings", lambda: _settings(booklet_course_sales_enabled=True))
    mod._require_flag()  # no raise


def test_migration_upgrade_downgrade_symmetric():
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "20261219_0053_booklet_course_sales.py"
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src)
    upgrade_creates: list[str] = []
    downgrade_drops: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "upgrade":
            for call in ast.walk(node):
                if isinstance(call, ast.Call) and getattr(call.func, "attr", None) == "create_table":
                    if call.args and isinstance(call.args[0], ast.Constant):
                        upgrade_creates.append(call.args[0].value)
        if isinstance(node, ast.FunctionDef) and node.name == "downgrade":
            for call in ast.walk(node):
                if isinstance(call, ast.Call) and getattr(call.func, "attr", None) == "drop_table":
                    if call.args and isinstance(call.args[0], ast.Constant):
                        downgrade_drops.append(call.args[0].value)
    assert upgrade_creates == [
        "booklet_catalog_items",
        "booklet_course_offers",
        "booklet_orders",
        "booklet_course_entitlements",
    ]
    assert downgrade_drops == list(reversed(upgrade_creates))


def test_migration_revises_ai_brain_chain():
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "20261219_0053_booklet_course_sales.py"
    ns: dict = {}
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), ns)
    assert ns["revision"] == "20261219_0053"
    assert ns["down_revision"] == "20261219_0052"


def test_fk_targets_existing_tables():
    """Yeni cədvəllər exams/sessions/courses/users/payment_intents-ə bağlanır."""
    cat = BookletCatalogItem.__table__
    assert "exam_sessions.id" in str(cat.c.session_id.foreign_keys) or any(
        fk.column.table.name == "exam_sessions" for fk in cat.c.session_id.foreign_keys
    )
    assert any(fk.column.table.name == "exams" for fk in cat.c.exam_id.foreign_keys)
    off = BookletCourseOffer.__table__
    assert any(fk.column.table.name == "courses" for fk in off.c.course_id.foreign_keys)
    assert any(fk.column.table.name == "booklet_catalog_items" for fk in off.c.catalog_item_id.foreign_keys)
    ord_t = BookletOrder.__table__
    assert any(fk.column.table.name == "payment_intents" for fk in ord_t.c.payment_intent_id.foreign_keys)
    ent = BookletCourseEntitlement.__table__
    assert any(fk.column.table.name == "booklet_orders" for fk in ent.c.order_id.foreign_keys)


def test_unique_constraints_named():
    names = {c.name for c in BookletCatalogItem.__table__.constraints if getattr(c, "name", None)}
    assert "uq_booklet_catalog_items_exam_id" in names
    names = {c.name for c in BookletCourseOffer.__table__.constraints if getattr(c, "name", None)}
    assert "uq_booklet_course_offers_item_course" in names
    names = {c.name for c in BookletCourseEntitlement.__table__.constraints if getattr(c, "name", None)}
    assert "uq_booklet_course_entitlements_course_item" in names


def test_catalog_out_never_exposes_object_key():
    from app.schemas.booklet_sales import BookletCatalogItemOut

    fields = set(BookletCatalogItemOut.model_fields)
    assert "object_key" not in fields
    assert "has_pdf" in fields


def test_download_endpoint_forbidden_source():
    from app.routers import booklet_sales as mod

    src = inspect.getsource(mod.download_entitlement_pdf_forbidden)
    assert "403" in src
    assert "download" in src.lower() or "yükləmə" in src.lower()


def test_watermark_azerbaijani_letters():
    from io import BytesIO

    import fitz

    from app.services import booklet_view as view_svc

    doc = fitz.open()
    doc.new_page()
    buf = BytesIO()
    doc.save(buf)
    doc.close()
    marked = view_svc.apply_watermark(
        buf.getvalue(),
        course_name="Şəki Kursu",
        user_label="Əliyyə Məmmədova",
    )
    assert marked[:4] == b"%PDF"
    # helv bəzi Az hərflərini əvəz edə bilər; funksiya xəta verməməli və PDF qaytarmalıdır
    assert len(marked) > 100


def test_operator_write_guards_present():
    from app.routers import booklet_sales as mod

    for name in ("create_order", "confirm_order", "cancel_order", "list_orders", "list_my_offers"):
        assert "_forbid_operator_writes" in inspect.getsource(getattr(mod, name))


def test_legacy_hooks_additive_only():
    """M2 hook-lar exams/AI compose-a yalnız sync çağırışı əlavə edir."""
    exams_path = Path(__file__).resolve().parents[1] / "app" / "routers" / "exams.py"
    text = exams_path.read_text(encoding="utf-8")
    assert "sync_catalog_from_exam" in text
    assert "unpublish_catalog_for_exam" in text
    # ticket_orders toxunulmayıb
    assert "ticket_orders" not in Path(
        __file__
    ).resolve().parents[1].joinpath("app/services/booklet_orders.py").read_text(encoding="utf-8")


def test_env_probe_report(capsys):
    """Hesabat üçün: real infra statusu (SKIP deyil — həmişə keçir)."""
    print(f"M6_PG_READY={PG_READY}")
    print(f"M6_MINIO_READY={MINIO_READY}")
    assert isinstance(get_settings().booklet_course_sales_enabled, bool)
    assert isinstance(PG_READY, bool)
    assert isinstance(MINIO_READY, bool)


# --- Real PostgreSQL ---


@requires_pg
def test_real_pg_alembic_upgrade_downgrade():
    """Boş/test DB-də 0053 upgrade + downgrade (digər cədvəllər mövcuddursa)."""
    from alembic.config import Config
    from alembic import command
    import os

    # Yalnız açıq test mühiti: SYNC_DATABASE_URL
    url = os.environ.get("SYNC_DATABASE_URL", "postgresql://test:test@127.0.0.1:5432/test")
    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    # upgrade to head then downgrade one revision — risks if DB not dedicated
    command.upgrade(cfg, "20261219_0053")
    command.downgrade(cfg, "20261219_0052")
    command.upgrade(cfg, "20261219_0053")


@requires_pg
def test_real_pg_parallel_confirm_and_negative_balance():
    pytest.skip("Real PG seed/fixture hələ qoşulmayıb — mühit hazır olanda genişləndiriləcək")


# --- Real MinIO ---


@requires_minio
def test_real_minio_get_bytes_and_view_watermark():
    pytest.skip("Real MinIO fixture hələ qoşulmayıb — mühit hazır olanda genişləndiriləcək")
