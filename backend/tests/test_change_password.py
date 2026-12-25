from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.deps import get_current_user, get_db
from app.limiter import limiter
from app.routers import auth
from app.security import hash_password, verify_password


def _client(user, db):
    app = FastAPI()
    app.state.limiter = limiter
    app.include_router(auth.router)

    async def _db():
        yield db

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


def test_change_password_rejects_wrong_current_password():
    user = SimpleNamespace(id=7, deleted_at=None, password_hash=hash_password("old-secret"))
    db = AsyncMock()
    res = _client(user, db).post(
        "/api/auth/change-password",
        json={"current_password": "wrong-secret", "new_password": "new-secret"},
    )
    assert res.status_code == 400
    assert res.json()["detail"] == "İndiki şifrə yanlışdır"
    assert verify_password("old-secret", user.password_hash)
    db.commit.assert_not_called()


def test_change_password_updates_hash_and_revokes_refresh(monkeypatch):
    user = SimpleNamespace(id=7, deleted_at=None, password_hash=hash_password("old-secret"))
    db = AsyncMock()
    revoked: list[int] = []

    async def _revoke(_db, user_id):
        revoked.append(user_id)

    monkeypatch.setattr(auth, "revoke_all_user_refresh_tokens", _revoke)
    monkeypatch.setattr(auth, "write_audit", AsyncMock())

    res = _client(user, db).post(
        "/api/auth/change-password",
        json={"current_password": "old-secret", "new_password": "new-secret"},
    )
    assert res.status_code == 200
    assert res.json()["message"] == "Şifrə dəyişdi"
    assert verify_password("new-secret", user.password_hash)
    assert not verify_password("old-secret", user.password_hash)
    assert revoked == [7]
    db.commit.assert_awaited()
