"""Skan foto retention — cutoff və purge məntiqi."""

from datetime import datetime
from unittest.mock import MagicMock, patch

from app.services.scan_storage_cleanup import (
    DEFAULT_RETENTION_MONTHS,
    _parse_session_id_from_key,
    delete_session_storage,
    retention_cutoff,
    scan_prefix,
)
from app.services.storage import StoredObject


def test_retention_cutoff_default_months():
    now = datetime(2026, 7, 18, 12, 0, 0)
    cut = retention_cutoff(DEFAULT_RETENTION_MONTHS, now=now)
    assert cut == datetime(2025, 7, 18, 12, 0, 0)


def test_retention_cutoff_zero_disabled():
    assert retention_cutoff(0) is None


def test_retention_cutoff_day_clamp():
    # Mar 31 - 1 month → Feb 28 (non-leap)
    now = datetime(2025, 3, 31, 10, 0, 0)
    cut = retention_cutoff(1, now=now)
    assert cut == datetime(2025, 2, 28, 10, 0, 0)


def test_scan_prefix():
    assert scan_prefix(42) == "scans/42/"


def test_parse_session_id_from_key():
    assert _parse_session_id_from_key("scans/15/files/a.jpg") == 15
    assert _parse_session_id_from_key("branding/logo.png") is None
    assert _parse_session_id_from_key("scans/x/y") is None


def test_delete_session_storage_lists_and_deletes():
    storage = MagicMock()
    storage.list_objects.return_value = [
        StoredObject(name="scans/9/files/a.jpg", size=100),
        StoredObject(name="scans/9/work/b.jpg", size=50),
    ]
    storage.delete_prefix.return_value = 2
    deleted, nbytes = delete_session_storage(storage, "uploads", 9)
    assert deleted == 2
    assert nbytes == 150
    storage.list_objects.assert_called_once_with("uploads", "scans/9/")
    storage.delete_prefix.assert_called_once_with("uploads", "scans/9/")


def test_delete_session_storage_empty_skips_delete():
    storage = MagicMock()
    storage.list_objects.return_value = []
    deleted, nbytes = delete_session_storage(storage, "uploads", 1)
    assert deleted == 0
    assert nbytes == 0
    storage.delete_prefix.assert_not_called()


@patch("app.services.scan_storage_cleanup.StorageService")
def test_purge_expired_sync_respects_disabled(mock_storage_cls):
    from app.services.scan_storage_cleanup import KEY_RETENTION_ENABLED, KEY_RETENTION_MONTHS

    class FakeSetting:
        def __init__(self, value: str):
            self.value = value

    class FakeDb:
        def get(self, _model, key):
            if key == KEY_RETENTION_ENABLED:
                return FakeSetting("false")
            if key == KEY_RETENTION_MONTHS:
                return FakeSetting("12")
            return None

        def scalars(self, *_a, **_k):
            raise AssertionError("should not query sessions when disabled")

        def commit(self):
            pass

        def rollback(self):
            pass

        def close(self):
            pass

    with patch("app.database_sync.SyncSessionLocal", return_value=FakeDb()):
        from app.services.scan_storage_cleanup import purge_expired_sync

        result = purge_expired_sync()
    assert result == {"sessions": 0, "objects_deleted": 0, "bytes_deleted": 0}
    mock_storage_cls.assert_not_called()
