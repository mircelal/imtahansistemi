"""Celery tasks: in-app inbox + FCM fan-out."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.celery_worker import celery_app
from app.config import get_settings
from app.database_sync import SyncSessionLocal
from app.models.entities import (
    ContentPost,
    Exam,
    ExamTicket,
    OnlineEnrollmentStatus,
    OnlineExamEnrollment,
    ResultStatus,
    ScanResult,
    ScanSession,
    StudentDevice,
    StudentNotification,
    StudentNotificationPrefs,
    TicketOrder,
    User,
    UserRole,
    PushCampaign,
)
from app.services.fcm import send_to_tokens

logger = logging.getLogger(__name__)

_FCM_PLATFORMS = frozenset({"ios", "android"})


def _default_prefs() -> StudentNotificationPrefs:
    return StudentNotificationPrefs(
        results=True,
        news=True,
        promos=False,
        broadcast=True,
        tickets=True,
    )


def _get_prefs(db: Any, user_id: int) -> StudentNotificationPrefs:
    row = db.get(StudentNotificationPrefs, user_id)
    if row is None:
        return _default_prefs()
    return row


def _pref_allows(prefs: StudentNotificationPrefs, kind: str) -> bool:
    return {
        "result": prefs.results,
        "news": prefs.news,
        "promo": prefs.promos,
        "broadcast": prefs.broadcast,
        "ticket": prefs.tickets,
        "exam": True,  # onlayn imtahan başlama — default açıq
        "system": True,
    }.get(kind, True)


def _insert_inbox(
    db: Any,
    *,
    user_id: int,
    kind: str,
    title: str,
    body: str,
    data: dict[str, Any],
    dedupe_key: str | None,
) -> StudentNotification | None:
    if dedupe_key:
        exists = db.scalar(
            select(StudentNotification.id).where(
                StudentNotification.user_id == user_id,
                StudentNotification.dedupe_key == dedupe_key,
            )
        )
        if exists is not None:
            return None
    row = StudentNotification(
        user_id=user_id,
        kind=kind,
        title=title,
        body=body or "",
        data=data or {},
        dedupe_key=dedupe_key,
        is_read=False,
        created_at=datetime.utcnow(),
    )
    try:
        with db.begin_nested():
            db.add(row)
            db.flush()
        return row
    except IntegrityError:
        return None


def _user_id_for_student(db: Any, student_id: int) -> int | None:
    uid = db.scalar(
        select(User.id).where(
            User.linked_student_id == student_id,
            User.role == UserRole.STUDENT,
        )
    )
    return int(uid) if uid is not None else None


def _active_tokens(db: Any, user_id: int) -> list[str]:
    rows = db.scalars(
        select(StudentDevice).where(
            StudentDevice.user_id == user_id,
            StudentDevice.is_active.is_(True),
            StudentDevice.platform.in_(list(_FCM_PLATFORMS)),
        )
    ).all()
    return [r.push_token for r in rows if r.push_token]


def _deactivate_tokens(db: Any, tokens: list[str]) -> None:
    if not tokens:
        return
    rows = db.scalars(select(StudentDevice).where(StudentDevice.push_token.in_(tokens))).all()
    now = datetime.utcnow()
    for r in rows:
        r.is_active = False
        r.updated_at = now


def _deliver_to_user(
    db: Any,
    *,
    user_id: int,
    kind: str,
    title: str,
    body: str,
    data: dict[str, Any],
    dedupe_key: str | None,
) -> tuple[int, int]:
    """Inbox + FCM. Returns (sent, failed)."""
    prefs = _get_prefs(db, user_id)
    if not _pref_allows(prefs, kind):
        return 0, 0

    notif = _insert_inbox(
        db,
        user_id=user_id,
        kind=kind,
        title=title,
        body=body,
        data=data,
        dedupe_key=dedupe_key,
    )
    if notif is None:
        # duplicate — already delivered
        return 0, 0

    payload_data = {str(k): str(v) for k, v in (data or {}).items()}
    payload_data["kind"] = kind
    payload_data["notification_id"] = str(notif.id)

    settings = get_settings()
    tokens = _active_tokens(db, user_id)
    if not tokens or not settings.push_enabled:
        db.commit()
        return 0, 0

    sent, failed, dead = send_to_tokens(tokens, title=title, body=body, data=payload_data)
    _deactivate_tokens(db, dead)
    db.commit()
    return sent, failed


def _student_user_ids(db: Any) -> list[int]:
    rows = db.scalars(
        select(User.id).where(
            User.role == UserRole.STUDENT,
            User.linked_student_id.is_not(None),
        )
    ).all()
    return [int(x) for x in rows]


@celery_app.task(name="notify.result_ready", ignore_result=True)
def notify_result_ready(scan_result_id: int) -> dict[str, Any]:
    with SyncSessionLocal() as db:
        row = db.get(ScanResult, scan_result_id)
        if row is None or row.student_id is None:
            return {"ok": False, "reason": "no_result"}
        if row.status == ResultStatus.ERROR:
            return {"ok": False, "reason": "error_status"}
        session = db.get(ScanSession, row.session_id)
        if session is None:
            return {"ok": False, "reason": "no_session"}
        exam = db.get(Exam, session.exam_id)
        exam_title = exam.title if exam else "İmtahan"
        exam_id = session.exam_id
        user_id = _user_id_for_student(db, row.student_id)
        if user_id is None:
            return {"ok": False, "reason": "no_user"}

        pct = ""
        if row.score is not None and row.max_score and float(row.max_score) > 0:
            pct = f" — {round(100.0 * float(row.score) / float(row.max_score))}%"

        title = "Nəticəniz hazırdır"
        body = f"{exam_title}{pct}"
        data = {
            "kind": "result",
            "route": f"/results/{exam_id}",
            "exam_id": str(exam_id),
            "scan_result_id": str(row.id),
        }
        sent, failed = _deliver_to_user(
            db,
            user_id=user_id,
            kind="result",
            title=title,
            body=body,
            data=data,
            dedupe_key=f"result:{row.id}",
        )
        return {"ok": True, "sent": sent, "failed": failed}


@celery_app.task(name="notify.session_results_ready", ignore_result=True)
def notify_session_results_ready(session_id: int) -> dict[str, Any]:
    with SyncSessionLocal() as db:
        ids = list(
            db.scalars(
                select(ScanResult.id).where(
                    ScanResult.session_id == session_id,
                    ScanResult.student_id.is_not(None),
                    ScanResult.status.notin_([ResultStatus.ERROR, ResultStatus.MANUAL_REVIEW]),
                )
            ).all()
        )
    n = 0
    for rid in ids:
        notify_result_ready.delay(int(rid))
        n += 1
    return {"queued": n}


@celery_app.task(name="notify.content_published", ignore_result=True)
def notify_content_published(post_id: int) -> dict[str, Any]:
    with SyncSessionLocal() as db:
        post = db.get(ContentPost, post_id)
        if post is None or not post.is_published:
            return {"ok": False, "reason": "not_published"}

        kind_map = {
            "blog": "news",
            "announcement": "news",
            "promo": "promo",
        }
        notif_kind = kind_map.get((post.kind or "blog").lower(), "news")
        title = post.title
        body = (post.summary or "").strip() or "Yeni məzmun — oxumaq üçün toxunun"
        data = {
            "kind": notif_kind,
            "route": f"/home/feed/{post.id}",
            "post_id": str(post.id),
        }
        dedupe = f"content:{post.id}:pub"
        user_ids = _student_user_ids(db)
        total_sent = 0
        total_failed = 0
        for uid in user_ids:
            s, f = _deliver_to_user(
                db,
                user_id=uid,
                kind=notif_kind,
                title=title,
                body=body,
                data=data,
                dedupe_key=dedupe,
            )
            total_sent += s
            total_failed += f
        return {"ok": True, "users": len(user_ids), "sent": total_sent, "failed": total_failed}


@celery_app.task(name="notify.broadcast", ignore_result=True)
def notify_broadcast(campaign_id: int) -> dict[str, Any]:
    with SyncSessionLocal() as db:
        camp = db.get(PushCampaign, campaign_id)
        if camp is None:
            return {"ok": False, "reason": "missing"}
        camp.status = "sending"
        db.commit()

        user_ids = _student_user_ids(db)
        camp.targeted_count = len(user_ids)
        db.commit()

        title = camp.title
        body = camp.body or ""
        data = dict(camp.data or {})
        data.setdefault("kind", "broadcast")
        data.setdefault("route", "/home")
        data["campaign_id"] = str(camp.id)
        dedupe = f"campaign:{camp.id}"

        total_sent = 0
        total_failed = 0
        for uid in user_ids:
            s, f = _deliver_to_user(
                db,
                user_id=uid,
                kind="broadcast",
                title=title,
                body=body,
                data=data,
                dedupe_key=dedupe,
            )
            total_sent += s
            total_failed += f

        camp = db.get(PushCampaign, campaign_id)
        if camp:
            camp.sent_count = total_sent
            camp.failed_count = total_failed
            camp.status = "done"
            camp.finished_at = datetime.utcnow()
            db.commit()
        return {
            "ok": True,
            "targeted": len(user_ids),
            "sent": total_sent,
            "failed": total_failed,
        }


@celery_app.task(name="notify.ticket_confirmed", ignore_result=True)
def notify_ticket_confirmed(order_id: int) -> dict[str, Any]:
    with SyncSessionLocal() as db:
        order = db.get(TicketOrder, order_id)
        if order is None:
            return {"ok": False, "reason": "no_order"}
        ticket = db.get(ExamTicket, order.ticket_id)
        exam_title = ""
        if ticket and ticket.exam_id:
            exam = db.get(Exam, ticket.exam_id)
            exam_title = exam.title if exam else (ticket.title or "Bilet")
        else:
            exam_title = (ticket.title if ticket else "Bilet") or "Bilet"

        user_id: int | None = None
        if order.student_id is not None:
            user_id = _user_id_for_student(db, order.student_id)
        if user_id is None and order.buyer_phone:
            # best-effort: skip if no linked student user
            pass
        if user_id is None:
            return {"ok": False, "reason": "no_user"}

        title = "Biletiniz təsdiqləndi"
        body = exam_title
        data = {
            "kind": "ticket",
            "route": "/tickets",
            "order_id": str(order.id),
        }
        sent, failed = _deliver_to_user(
            db,
            user_id=user_id,
            kind="ticket",
            title=title,
            body=body,
            data=data,
            dedupe_key=f"ticket:{order.id}",
        )
        return {"ok": True, "sent": sent, "failed": failed}


@celery_app.task(name="notify.count_active_devices", ignore_result=True)
def count_active_devices() -> int:
    with SyncSessionLocal() as db:
        n = db.scalar(
            select(func.count()).select_from(StudentDevice).where(
                StudentDevice.is_active.is_(True),
                StudentDevice.platform.in_(list(_FCM_PLATFORMS)),
            )
        )
        return int(n or 0)


@celery_app.task(name="notify.upcoming_online_exams", ignore_result=True)
def notify_upcoming_online_exams() -> dict[str, Any]:
    """Qeydiyyatlı şagirdlərə: ~15 dəq əvvəl və başlama anında bildiriş."""
    from app.services.online_exam import exam_start_notify_phase

    now = datetime.utcnow()

    with SyncSessionLocal() as db:
        exams = list(
            db.scalars(
                select(Exam).where(
                    Exam.is_active.is_(True),
                    Exam.delivery_mode.in_(["online", "hybrid"]),
                    Exam.scheduled_at.is_not(None),
                )
            ).all()
        )
        total_sent = 0
        total_failed = 0
        notified_exams = 0

        for exam in exams:
            sched = exam.scheduled_at
            if sched is None:
                continue
            phase = exam_start_notify_phase(sched, now)
            if phase is None:
                continue

            user_ids = list(
                db.scalars(
                    select(OnlineExamEnrollment.user_id).where(
                        OnlineExamEnrollment.exam_id == exam.id,
                        OnlineExamEnrollment.status == OnlineEnrollmentStatus.CONFIRMED,
                    )
                ).all()
            )
            if not user_ids:
                continue

            notified_exams += 1
            route = f"/exams/{exam.id}/online"
            if phase == "soon":
                title = "İmtahan tezliklə başlayır"
                body = f"«{exam.title}» təxminən 15 dəqiqəyə başlayır."
                dedupe_prefix = "exam_soon"
            else:
                title = "İmtahan başladı"
                body = f"«{exam.title}» açıldı — zala keçib başlaya bilərsiniz."
                dedupe_prefix = "exam_starting"

            data = {
                "kind": "exam",
                "route": route,
                "exam_id": str(exam.id),
                "phase": phase,
            }
            for uid in user_ids:
                s, f = _deliver_to_user(
                    db,
                    user_id=int(uid),
                    kind="exam",
                    title=title,
                    body=body,
                    data=data,
                    dedupe_key=f"{dedupe_prefix}:{exam.id}:{uid}",
                )
                total_sent += s
                total_failed += f

        return {
            "ok": True,
            "exams": notified_exams,
            "sent": total_sent,
            "failed": total_failed,
        }
