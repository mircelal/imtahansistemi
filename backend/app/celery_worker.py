from celery import Celery

from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "omr_worker",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.worker.scan_tasks", "app.worker.storage_tasks", "app.worker.notify_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    # Uzun OMR task-ları — ehtiyatda çox iş toplamamaq
    worker_prefetch_multiplier=1,
    beat_schedule={
        "scan-purge-expired-storage-daily": {
            "task": "scan.purge_expired_storage",
            "schedule": 86400.0,  # hər 24 saat
        },
        "notify-upcoming-online-exams": {
            "task": "notify.upcoming_online_exams",
            "schedule": 60.0,  # hər dəqiqə — yazılmışlara başlama bildirişi
        },
        "scan-requeue-stuck-sessions": {
            "task": "scan.requeue_stuck_sessions",
            "schedule": 120.0,
        },
    },
)
