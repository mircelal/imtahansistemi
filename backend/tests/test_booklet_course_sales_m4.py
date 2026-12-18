"""M4: rol icazələri, PDF view/print, token, object_key gizlətmə, flag OFF."""

from __future__ import annotations

import asyncio
import inspect
from datetime import datetime, timedelta, timezone
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import fitz
import pytest
from fastapi import HTTPException
from jose import jwt

from app.config import Settings
from app.models.entities import (
    BookletCatalogItem,
    BookletCourseEntitlement,
    BookletCourseOffer,
    UserRole,
)
from app.schemas.booklet_sales import BookletCatalogItemOut
from app.services import booklet_view as view_svc


def _settings(*, flag: bool = True, secret: str = "m4-secret-key", minutes: int = 5) -> Settings:
    return Settings(
        secret_key=secret,
        database_url="postgresql+asyncpg://t:t@127.0.0.1:5432/t",
        sync_database_url="postgresql://t:t@127.0.0.1:5432/t",
        celery_broker_url="redis://127.0.0.1:6379/0",
        celery_result_backend="redis://127.0.0.1:6379/0",
        minio_endpoint="127.0.0.1:9000",
        minio_root_user="minio",
        minio_root_password="minio12345",
        booklet_course_sales_enabled=flag,
        booklet_view_token_expire_minutes=minutes,
    )


def _user(role: str, uid: int = 1, **kw):
    base = dict(
        id=uid,
        role=UserRole(role),
        full_name=kw.pop("full_name", f"{role.title()} User"),
        email=kw.pop("email", f"{role}@test.local"),
        deleted_at=None,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def _minimal_pdf() -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "booklet test", fontsize=12)
    buf = BytesIO()
    doc.save(buf)
    doc.close()
    return buf.getvalue()


class ViewDb:
    def __init__(self):
        self.ents: dict[int, BookletCourseEntitlement] = {}
        self.catalog: dict[int, BookletCatalogItem] = {}
        self.courses: dict[int, SimpleNamespace] = {}
        self.users: dict[int, SimpleNamespace] = {}
        self.offers: list[BookletCourseOffer] = []
        self.audits: list = []
        self._added: list = []

    def seed_course(self, cid: int, name: str = "Kurs A", manager_id: int = 10):
        self.courses[cid] = SimpleNamespace(id=cid, name=name, manager_id=manager_id, is_active=True)

    def seed_catalog(self, cid: int = 1, key: str = "private/booklets/x.pdf"):
        row = BookletCatalogItem(
            id=cid,
            session_id=1,
            exam_id=10,
            exam_type_slug="buraxilis",
            grade_level=9,
            language_section="az",
            title="9 buraxılış",
            object_key=key,
            is_published=True,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        self.catalog[cid] = row
        return row

    def seed_ent(self, eid: int, course_id: int, catalog_item_id: int = 1, order_id: int = 1):
        ent = BookletCourseEntitlement(
            id=eid,
            course_id=course_id,
            catalog_item_id=catalog_item_id,
            order_id=order_id,
            acquired_at=datetime.utcnow(),
        )
        self.ents[eid] = ent
        return ent

    async def get(self, model, pk):
        if model is BookletCourseEntitlement:
            return self.ents.get(pk)
        if model is BookletCatalogItem:
            return self.catalog.get(pk)
        if model.__name__ == "User":
            return self.users.get(pk)
        if model.__name__ == "Course":
            return self.courses.get(pk)
        return None

    def add(self, obj):
        self._added.append(obj)
        self.audits.append(obj)

    async def flush(self):
        return None


def test_feature_flag_off_404(monkeypatch):
    from app.routers import booklet_sales as mod

    monkeypatch.setattr(mod, "get_settings", lambda: _settings(flag=False))
    with pytest.raises(HTTPException) as ei:
        mod._require_flag()
    assert ei.value.status_code == 404


def test_operator_write_helpers_403():
    from app.routers import booklet_sales as mod

    op = _user("operator", 5)
    with pytest.raises(HTTPException) as ei:
        mod._forbid_operator_writes(op)
    assert ei.value.status_code == 403

    mgr = _user("manager", 2)
    mod._forbid_operator_writes(mgr)  # no raise


def test_operator_cannot_reach_write_routes():
    from app.routers import booklet_sales as mod

    src = inspect.getsource(mod)
    for name in ("create_order", "confirm_order", "cancel_order", "list_orders", "list_my_offers"):
        assert "_forbid_operator_writes" in inspect.getsource(getattr(mod, name))
    assert "download_entitlement_pdf_forbidden" in src
    assert 'detail="PDF yükləmə icazəsi yoxdur"' in src


def test_catalog_out_hides_object_key():
    row = BookletCatalogItem(
        id=1,
        session_id=1,
        exam_id=10,
        exam_type_slug="buraxilis",
        grade_level=9,
        title="T",
        object_key="secret/path.pdf",
        is_published=True,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    out = BookletCatalogItemOut.from_row(row)
    payload = out.model_dump()
    assert "object_key" not in payload
    assert out.has_pdf is True
    empty = BookletCatalogItemOut.from_row(
        BookletCatalogItem(
            id=2,
            session_id=1,
            exam_id=11,
            exam_type_slug="buraxilis",
            grade_level=9,
            title="E",
            object_key="",
            is_published=False,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
    )
    assert empty.has_pdf is False


def test_reject_download_attempt():
    view_svc.reject_download_attempt(disposition="inline")
    with pytest.raises(HTTPException) as ei:
        view_svc.reject_download_attempt(disposition="attachment")
    assert ei.value.status_code == 403
    with pytest.raises(HTTPException) as ei2:
        view_svc.reject_download_attempt(download=True)
    assert ei2.value.status_code == 403


def test_watermark_embeds_course_and_user():
    raw = _minimal_pdf()
    marked = view_svc.apply_watermark(raw, course_name="Alpha Kurs", user_label="Ali Operator")
    assert marked and marked[:4] == b"%PDF"
    doc = fitz.open(stream=marked, filetype="pdf")
    text = "".join(page.get_text() for page in doc)
    doc.close()
    assert "Alpha Kurs" in text
    assert "Ali Operator" in text


def test_view_token_roundtrip_and_expiry(monkeypatch):
    monkeypatch.setattr(view_svc, "get_settings", lambda: _settings(secret="tok-sec", minutes=5))
    token, expires_in = view_svc.create_view_token(entitlement_id=7, user_id=3, course_id=50)
    assert expires_in == 300
    claims = view_svc.verify_view_token(token)
    assert claims == {"user_id": 3, "entitlement_id": 7, "course_id": 50}

    expired = jwt.encode(
        {
            "sub": "3",
            "eid": 7,
            "cid": 50,
            "typ": view_svc.VIEW_TOKEN_TYP,
            "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
            "jti": "x",
        },
        "tok-sec",
        algorithm="HS256",
    )
    with pytest.raises(HTTPException) as ei:
        view_svc.verify_view_token(expired)
    assert ei.value.status_code == 401


def test_build_view_requires_entitlement_and_hides_key(monkeypatch):
    db = ViewDb()
    db.seed_course(50, "Kurs A")
    db.seed_catalog(1, key="minio/secret-key.pdf")
    db.seed_ent(9, course_id=50)
    actor = _user("manager", 10)

    async def fake_access(course_id, user, db_):
        if int(course_id) != 50 or user.role == UserRole.MANAGER and user.id != 10:
            raise HTTPException(status_code=403, detail="Forbidden")
        return db.courses[course_id]

    monkeypatch.setattr(view_svc, "ensure_course_access", fake_access)
    monkeypatch.setattr(view_svc, "get_settings", lambda: _settings())
    monkeypatch.setattr(view_svc, "write_audit", AsyncMock())

    class FakeStorage:
        def get_bytes(self, bucket, key):
            assert key == "minio/secret-key.pdf"
            assert "secret" in key  # server-side only
            return _minimal_pdf()

    monkeypatch.setattr(view_svc, "StorageService", FakeStorage)

    async def run():
        data = await view_svc.build_view_pdf_bytes(db, entitlement_id=9, actor=actor)
        assert data[:4] == b"%PDF"
        # revoked
        del db.ents[9]
        with pytest.raises(HTTPException) as ei:
            await view_svc.build_view_pdf_bytes(db, entitlement_id=9, actor=actor)
        assert ei.value.status_code == 404

    asyncio.run(run())


def test_manager_other_course_pdf_forbidden(monkeypatch):
    db = ViewDb()
    db.seed_course(50, "Kurs A", manager_id=10)
    db.seed_course(99, "Kurs B", manager_id=20)
    db.seed_catalog(1)
    db.seed_ent(1, course_id=99)
    outsider = _user("manager", 10)

    async def fake_access(course_id, user, db_):
        course = db.courses[course_id]
        if user.role == UserRole.ADMIN:
            return course
        if user.role == UserRole.MANAGER and course.manager_id == user.id:
            return course
        raise HTTPException(status_code=403, detail="Forbidden")

    monkeypatch.setattr(view_svc, "ensure_course_access", fake_access)

    async def run():
        with pytest.raises(HTTPException) as ei:
            await view_svc.assert_entitlement_course_access(db, db.ents[1], outsider)
        assert ei.value.status_code == 403

    asyncio.run(run())


def test_operator_other_course_pdf_forbidden(monkeypatch):
    db = ViewDb()
    db.seed_course(50, "Kurs A")
    db.seed_catalog(1)
    db.seed_ent(2, course_id=50)
    op = _user("operator", 8)

    async def fake_access(course_id, user, db_):
        # operator yalnız course 77-yə bağlıdır
        if user.role == UserRole.OPERATOR and int(course_id) == 77:
            return db.courses.get(course_id) or SimpleNamespace(id=course_id, name="X")
        raise HTTPException(status_code=403, detail="Forbidden")

    monkeypatch.setattr(view_svc, "ensure_course_access", fake_access)

    async def run():
        with pytest.raises(HTTPException) as ei:
            await view_svc.assert_entitlement_course_access(db, db.ents[2], op)
        assert ei.value.status_code == 403

    asyncio.run(run())


def test_view_without_entitlement_404(monkeypatch):
    db = ViewDb()
    actor = _user("admin", 1)

    async def run():
        with pytest.raises(HTTPException) as ei:
            await view_svc.load_entitlement_or_404(db, 404)
        assert ei.value.status_code == 404
        assert "ləğv" in ei.value.detail.lower() or "tapılmadı" in ei.value.detail.lower()

    asyncio.run(run())


def test_download_route_always_403(monkeypatch):
    from app.routers import booklet_sales as mod

    monkeypatch.setattr(mod, "get_settings", lambda: _settings(flag=True))

    async def run():
        with pytest.raises(HTTPException) as ei:
            await mod.download_entitlement_pdf_forbidden(
                entitlement_id=1,
                db=ViewDb(),
                user=_user("manager", 1),
            )
        assert ei.value.status_code == 403

    asyncio.run(run())


def test_resolve_view_actor_token_mismatch(monkeypatch):
    db = ViewDb()
    db.seed_course(50)
    db.seed_ent(5, course_id=50)
    u = _user("manager", 10)
    db.users[10] = u
    monkeypatch.setattr(view_svc, "get_settings", lambda: _settings(secret="tok-sec"))
    token, _ = view_svc.create_view_token(entitlement_id=99, user_id=10, course_id=50)

    async def fake_access(course_id, user, db_):
        return db.courses[course_id]

    monkeypatch.setattr(view_svc, "ensure_course_access", fake_access)

    async def run():
        with pytest.raises(HTTPException) as ei:
            await view_svc.resolve_view_actor(db, entitlement_id=5, user=None, token=token)
        assert ei.value.status_code == 403

    asyncio.run(run())


def test_audit_meta_excludes_object_key(monkeypatch):
    db = ViewDb()
    db.seed_course(50, "Kurs A")
    db.seed_catalog(1, key="never-leak.pdf")
    db.seed_ent(3, course_id=50)
    actor = _user("operator", 8)
    captured = {}

    async def fake_access(course_id, user, db_):
        return db.courses[course_id]

    async def capture_audit(db_, **kw):
        captured.update(kw)
        return SimpleNamespace(id=1)

    class FakeStorage:
        def get_bytes(self, bucket, key):
            return _minimal_pdf()

    monkeypatch.setattr(view_svc, "ensure_course_access", fake_access)
    monkeypatch.setattr(view_svc, "get_settings", lambda: _settings())
    monkeypatch.setattr(view_svc, "write_audit", capture_audit)
    monkeypatch.setattr(view_svc, "StorageService", FakeStorage)

    async def run():
        await view_svc.build_view_pdf_bytes(db, entitlement_id=3, actor=actor)
        meta = captured.get("meta") or {}
        blob = str(meta) + str(captured)
        assert "never-leak" not in blob
        assert "object_key" not in meta

    asyncio.run(run())


def test_router_view_sets_inline_disposition():
    from app.routers import booklet_sales as mod

    src = inspect.getsource(mod.view_entitlement_pdf)
    assert "inline" in src
    assert "attachment" not in src or "reject_download" in inspect.getsource(mod)
