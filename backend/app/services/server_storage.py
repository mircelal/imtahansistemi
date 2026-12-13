"""Server disk və obyekt anbarı həcmi."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from typing import Any

from app.config import get_settings
from app.services.storage import StorageService


@dataclass
class DiskUsage:
    path: str
    total_bytes: int
    used_bytes: int
    free_bytes: int

    @property
    def used_percent(self) -> float:
        if self.total_bytes <= 0:
            return 0.0
        return round(100.0 * self.used_bytes / self.total_bytes, 1)


def read_disk_usage(path: str | None = None) -> DiskUsage:
    settings = get_settings()
    probe = (path or settings.storage_disk_path or "/").strip() or "/"
    try:
        u = shutil.disk_usage(probe)
    except OSError:
        u = shutil.disk_usage("/")
        probe = "/"
    return DiskUsage(
        path=probe,
        total_bytes=int(u.total),
        used_bytes=int(u.used),
        free_bytes=int(u.free),
    )


def _sum_prefix(storage: StorageService, bucket: str, prefix: str = "") -> tuple[int, int]:
    try:
        objs = storage.list_objects(bucket, prefix)
    except Exception:
        return 0, 0
    return len(objs), sum(o.size for o in objs)


def collect_capacity_overview() -> dict[str, Any]:
    settings = get_settings()
    disk = read_disk_usage()
    storage = StorageService()

    scans_n, scans_b = _sum_prefix(storage, settings.minio_bucket_uploads, "scans/")
    uploads_n, uploads_b = _sum_prefix(storage, settings.minio_bucket_uploads, "")
    reports_n, reports_b = _sum_prefix(storage, settings.minio_bucket_reports, "")
    sheets_n, sheets_b = _sum_prefix(storage, settings.minio_bucket_sheets, "")

    other_uploads_b = max(0, uploads_b - scans_b)
    other_uploads_n = max(0, uploads_n - scans_n)
    object_total = uploads_b + reports_b + sheets_b

    return {
        "disk": {
            "path": disk.path,
            "total_bytes": disk.total_bytes,
            "used_bytes": disk.used_bytes,
            "free_bytes": disk.free_bytes,
            "used_percent": disk.used_percent,
        },
        "object_storage": {
            "scans_bytes": scans_b,
            "scans_objects": scans_n,
            "other_uploads_bytes": other_uploads_b,
            "other_uploads_objects": other_uploads_n,
            "reports_bytes": reports_b,
            "reports_objects": reports_n,
            "sheets_bytes": sheets_b,
            "sheets_objects": sheets_n,
            "total_bytes": object_total,
            "total_objects": uploads_n + reports_n + sheets_n,
        },
    }
