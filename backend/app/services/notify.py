"""Enqueue push / in-app notification jobs (safe from API + Celery)."""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def enqueue_result_ready(scan_result_id: int) -> None:
    try:
        from app.worker.notify_tasks import notify_result_ready

        notify_result_ready.delay(int(scan_result_id))
    except Exception:  # noqa: BLE001
        logger.exception("enqueue notify.result_ready failed id=%s", scan_result_id)


def enqueue_content_published(post_id: int) -> None:
    try:
        from app.worker.notify_tasks import notify_content_published

        notify_content_published.delay(int(post_id))
    except Exception:  # noqa: BLE001
        logger.exception("enqueue notify.content_published failed id=%s", post_id)


def enqueue_broadcast(campaign_id: int) -> None:
    try:
        from app.worker.notify_tasks import notify_broadcast

        notify_broadcast.delay(int(campaign_id))
    except Exception:  # noqa: BLE001
        logger.exception("enqueue notify.broadcast failed id=%s", campaign_id)


def enqueue_ticket_confirmed(order_id: int) -> None:
    try:
        from app.worker.notify_tasks import notify_ticket_confirmed

        notify_ticket_confirmed.delay(int(order_id))
    except Exception:  # noqa: BLE001
        logger.exception("enqueue notify.ticket_confirmed failed id=%s", order_id)


def enqueue_session_results_ready(session_id: int) -> None:
    """After scan session DONE — notify each OK result (dedupe in task)."""
    try:
        from app.worker.notify_tasks import notify_session_results_ready

        notify_session_results_ready.delay(int(session_id))
    except Exception:  # noqa: BLE001
        logger.exception("enqueue notify.session_results_ready failed id=%s", session_id)


def enqueue_exam_start_reminders() -> None:
    """Beat: onlayn imtahana yazılanlara başlama bildirişi."""
    try:
        from app.worker.notify_tasks import notify_upcoming_online_exams

        notify_upcoming_online_exams.delay()
    except Exception:  # noqa: BLE001
        logger.exception("enqueue notify.upcoming_online_exams failed")
