"""Celery tasks: scan storage retention purge."""

from __future__ import annotations

import logging

from app.celery_worker import celery_app
from app.services.scan_storage_cleanup import purge_expired_sync

logger = logging.getLogger(__name__)


@celery_app.task(name="scan.purge_expired_storage")
def purge_expired_storage() -> dict:
    result = purge_expired_sync()
    logger.info(
        "scan.purge_expired_storage sessions=%s objects=%s bytes=%s",
        result.get("sessions"),
        result.get("objects_deleted"),
        result.get("bytes_deleted"),
    )
    return result
