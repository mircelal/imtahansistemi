"""İstifadəçi və operator fəaliyyət jurnalı (giriş, bilet satışı, QR yoxlama, skan, kitabça, imtahan)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    AuditLog,
    Course,
    CourseBookletEntry,
    Exam,
    ExamTicket,
    ScanSession,
    TicketOrder,
    TicketOrderStatus,
    User,
    WalletTransaction,
)
from app.schemas.users_admin import UserActivityItemOut
from app.services.ticket_split import snapshot_or_live

_AUDIT_TITLES: dict[str, str] = {
    "login_ok": "Sistemə daxil oldu",
    "login_failed": "Uğursuz giriş cəhdi",
    "password_changed": "Şifrəsini dəyişdi",
    "student_register": "Şagird qeydiyyatı",
    "account_deleted": "Hesabını sildi",
    "booklet_order_created": "PDF kitabça sifarişi yaratdı",
    "booklet_order_approved": "PDF kitabça sifarişini təsdiqlədi",
    "booklet_order_rejected": "PDF kitabça sifarişini rədd etdi",
    "booklet_view_opened": "PDF kitabçanı açdı",
    "booklet_catalog_created": "Kitabça kataloqu əlavə etdi",
}

_SCAN_STATUS_LABELS: dict[str, str] = {
    "pending": "gözləyir",
    "processing": "emal olunur",
    "completed": "tamamlandı",
    "failed": "xəta",
}


def _naive(dt: datetime | None) -> datetime | None:
    return dt.replace(tzinfo=None) if dt is not None else None


def _role_str(u: User | None) -> str | None:
    if u is None:
        return None
    return str(u.role.value if hasattr(u.role, "value") else u.role)


async def build_user_activity_feed(
    db: AsyncSession,
    *,
    user_id: int | None = None,
    course_id: int | None = None,
    category: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    limit: int = 150,
) -> list[UserActivityItemOut]:
    lim = max(1, min(int(limit), 300))
    d_from = _naive(date_from)
    d_to = _naive(date_to)
    wanted_cat = (category or "").strip().lower() or None

    target_user: User | None = await db.get(User, user_id) if user_id is not None else None
    per_source = min(lim, 120)

    events: list[UserActivityItemOut] = []
    need_user_ids: set[int] = set()
    need_course_ids: set[int] = set()
    raw_items: list[dict] = []

    # 1. Audit logs (giriş, şifrə, kitabça auditi)
    if wanted_cat in (None, "auth"):
        q = select(AuditLog)
        if user_id is not None:
            q = q.where(AuditLog.actor_user_id == user_id)
        if d_from is not None:
            q = q.where(AuditLog.created_at >= d_from)
        if d_to is not None:
            q = q.where(AuditLog.created_at <= d_to)
        rows = (await db.scalars(q.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(per_source))).all()
        for row in rows:
            if row.actor_user_id:
                need_user_ids.add(int(row.actor_user_id))
            title = _AUDIT_TITLES.get(row.action, row.action)
            meta = row.meta or {}
            parts: list[str] = []
            if meta.get("via"):
                parts.append(f"Üsul: {meta['via']}")
            if meta.get("email") and row.action == "login_failed":
                parts.append(str(meta["email"]))
            if row.resource_type and row.resource_id:
                parts.append(f"{row.resource_type} #{row.resource_id}")
            raw_items.append(
                {
                    "id": f"audit:{row.id}",
                    "created_at": row.created_at,
                    "category": "auth",
                    "title": title,
                    "detail": " · ".join(parts) if parts else "Sistem əməliyyatı",
                    "user_id": int(row.actor_user_id) if row.actor_user_id else None,
                    "course_id": None,
                    "ip_address": row.ip_address,
                }
            )

    # 2. Bilet satışları
    if wanted_cat in (None, "sale"):
        q = (
            select(TicketOrder, ExamTicket, Exam)
            .join(ExamTicket, ExamTicket.id == TicketOrder.ticket_id)
            .outerjoin(Exam, Exam.id == ExamTicket.exam_id)
            .where(
                TicketOrder.status == TicketOrderStatus.CONFIRMED,
                TicketOrder.payment_method != "course_exam_b2c",
            )
        )
        if course_id is not None:
            q = q.where(ExamTicket.course_id == course_id)
        if d_from is not None:
            q = q.where(TicketOrder.created_at >= d_from)
        if d_to is not None:
            q = q.where(TicketOrder.created_at <= d_to)
        sale_rows = (
            await db.execute(q.order_by(TicketOrder.created_at.desc(), TicketOrder.id.desc()).limit(per_source * 2))
        ).all()
        order_ids = [int(o.id) for o, _t, _e in sale_rows]
        tx_by_order: dict[int, int] = {}
        if order_ids:
            tx_rows = (
                await db.execute(
                    select(WalletTransaction.ref_id, WalletTransaction.created_by).where(
                        WalletTransaction.ref_type == "ticket_order",
                        WalletTransaction.ref_id.in_(order_ids),
                        WalletTransaction.created_by.is_not(None),
                    )
                )
            ).all()
            for ref_id, created_by in tx_rows:
                if ref_id is not None and created_by is not None:
                    tx_by_order[int(ref_id)] = int(created_by)

        target_name = (target_user.full_name or "").strip().lower() if target_user else ""
        added_sales = 0
        for order, ticket, exam in sale_rows:
            actor_uid = (
                int(order.cashier_user_id)
                if order.cashier_user_id is not None
                else tx_by_order.get(int(order.id))
            )
            if user_id is not None:
                cname = (order.cashier_name or "").strip().lower()
                if actor_uid != user_id and not (actor_uid is None and target_name and cname == target_name):
                    continue
                actor_uid = user_id
            elif actor_uid is None and not (order.cashier_name or "").strip():
                continue

            if actor_uid:
                need_user_ids.add(actor_uid)
            if ticket.course_id:
                need_course_ids.add(int(ticket.course_id))
            split = snapshot_or_live(order, ticket, exam)
            curr = order.currency or ticket.currency or "AZN"
            exam_label = exam.title if exam else ticket.title
            raw_items.append(
                {
                    "id": f"sale:{order.id}",
                    "created_at": order.created_at,
                    "category": "sale",
                    "title": "Bilet satdı",
                    "detail": f"{order.buyer_name} · {exam_label} · {float(split.line_total or 0):.2f} {curr}",
                    "user_id": actor_uid,
                    "fallback_user_name": order.cashier_name,
                    "course_id": int(ticket.course_id) if ticket.course_id else None,
                    "ip_address": None,
                }
            )
            added_sales += 1
            if added_sales >= per_source:
                break

    # 3. QR Bilet yoxlama (check-in)
    if wanted_cat in (None, "checkin"):
        q = (
            select(TicketOrder, ExamTicket, Exam)
            .join(ExamTicket, ExamTicket.id == TicketOrder.ticket_id)
            .outerjoin(Exam, Exam.id == ExamTicket.exam_id)
            .where(TicketOrder.checked_in_at.is_not(None), TicketOrder.checked_in_by_id.is_not(None))
        )
        if user_id is not None:
            q = q.where(TicketOrder.checked_in_by_id == user_id)
        if course_id is not None:
            q = q.where(ExamTicket.course_id == course_id)
        if d_from is not None:
            q = q.where(TicketOrder.checked_in_at >= d_from)
        if d_to is not None:
            q = q.where(TicketOrder.checked_in_at <= d_to)
        rows = (
            await db.execute(q.order_by(TicketOrder.checked_in_at.desc(), TicketOrder.id.desc()).limit(per_source))
        ).all()
        for order, ticket, exam in rows:
            uid = int(order.checked_in_by_id)
            need_user_ids.add(uid)
            if ticket.course_id:
                need_course_ids.add(int(ticket.course_id))
            raw_items.append(
                {
                    "id": f"checkin:{order.id}",
                    "created_at": order.checked_in_at,
                    "category": "checkin",
                    "title": "Bilet yoxladı (QR giriş)",
                    "detail": f"{order.buyer_name} · {exam.title if exam else ticket.title}",
                    "user_id": uid,
                    "course_id": int(ticket.course_id) if ticket.course_id else None,
                    "ip_address": None,
                }
            )

    # 4. Skan sessiyaları
    if wanted_cat in (None, "scan"):
        q = select(ScanSession, Exam).join(Exam, Exam.id == ScanSession.exam_id)
        if user_id is not None:
            q = q.where(ScanSession.operator_id == user_id)
        if course_id is not None:
            q = q.where((Exam.course_id == course_id) | (Exam.course_id.is_(None)))
        if d_from is not None:
            q = q.where(ScanSession.created_at >= d_from)
        if d_to is not None:
            q = q.where(ScanSession.created_at <= d_to)
        rows = (
            await db.execute(q.order_by(ScanSession.created_at.desc(), ScanSession.id.desc()).limit(per_source))
        ).all()
        for sess, exam in rows:
            uid = int(sess.operator_id)
            need_user_ids.add(uid)
            if exam.course_id:
                need_course_ids.add(int(exam.course_id))
            st_raw = str(sess.status.value if hasattr(sess.status, "value") else sess.status).lower()
            st_label = _SCAN_STATUS_LABELS.get(st_raw, st_raw)
            raw_items.append(
                {
                    "id": f"scan:{sess.id}",
                    "created_at": sess.created_at,
                    "category": "scan",
                    "title": "Cavab vərəqi skan etdi",
                    "detail": f"{exam.title} · {sess.processed_images}/{sess.total_images} vərəq ({st_label})",
                    "user_id": uid,
                    "course_id": int(exam.course_id) if exam.course_id else None,
                    "ip_address": None,
                }
            )

    # 5. Kitabça qeydləri
    if wanted_cat in (None, "booklet"):
        q = select(CourseBookletEntry).where(CourseBookletEntry.created_by_id.is_not(None))
        if user_id is not None:
            q = q.where(CourseBookletEntry.created_by_id == user_id)
        if course_id is not None:
            q = q.where(CourseBookletEntry.course_id == course_id)
        if d_from is not None:
            q = q.where(CourseBookletEntry.created_at >= d_from)
        if d_to is not None:
            q = q.where(CourseBookletEntry.created_at <= d_to)
        rows = (
            await db.scalars(
                q.order_by(CourseBookletEntry.created_at.desc(), CourseBookletEntry.id.desc()).limit(per_source)
            )
        ).all()
        for entry in rows:
            uid = int(entry.created_by_id)
            need_user_ids.add(uid)
            need_course_ids.add(int(entry.course_id))
            who = (
                entry.display_name
                or " ".join(p for p in (entry.first_name, entry.last_name) if p).strip()
                or "Adsız"
            )
            raw_items.append(
                {
                    "id": f"booklet:{entry.id}",
                    "created_at": entry.created_at,
                    "category": "booklet",
                    "title": "Kitabça qeydiyyatı əlavə etdi",
                    "detail": f"{who} · {entry.grade_level}-ci sinif ({entry.language_section.upper()})",
                    "user_id": uid,
                    "course_id": int(entry.course_id),
                    "ip_address": None,
                }
            )

    # 6. İmtahan yaratma
    if wanted_cat in (None, "exam"):
        q = select(Exam).where(Exam.created_by_id.is_not(None))
        if user_id is not None:
            q = q.where(Exam.created_by_id == user_id)
        if course_id is not None:
            q = q.where(Exam.course_id == course_id)
        if d_from is not None:
            q = q.where(Exam.created_at >= d_from)
        if d_to is not None:
            q = q.where(Exam.created_at <= d_to)
        rows = (await db.scalars(q.order_by(Exam.created_at.desc(), Exam.id.desc()).limit(per_source))).all()
        for exam in rows:
            uid = int(exam.created_by_id)
            need_user_ids.add(uid)
            if exam.course_id:
                need_course_ids.add(int(exam.course_id))
            raw_items.append(
                {
                    "id": f"exam:{exam.id}",
                    "created_at": exam.created_at,
                    "category": "exam",
                    "title": "İmtahan yaratdı",
                    "detail": exam.title,
                    "user_id": uid,
                    "course_id": int(exam.course_id) if exam.course_id else None,
                    "ip_address": None,
                }
            )

    users_map: dict[int, User] = {}
    if need_user_ids:
        u_rows = (await db.scalars(select(User).where(User.id.in_(need_user_ids)))).all()
        users_map = {int(u.id): u for u in u_rows}

    courses_map: dict[int, str] = {}
    if need_course_ids:
        c_rows = (await db.execute(select(Course.id, Course.name).where(Course.id.in_(need_course_ids)))).all()
        courses_map = {int(cid): str(cname) for cid, cname in c_rows}

    for item in raw_items:
        uid = item["user_id"]
        u = users_map.get(uid) if uid is not None else None
        cid = item["course_id"]
        events.append(
            UserActivityItemOut(
                id=item["id"],
                created_at=item["created_at"],
                category=item["category"],
                title=item["title"],
                detail=item["detail"],
                user_id=uid,
                user_name=(u.full_name if u else item.get("fallback_user_name")),
                user_role=_role_str(u),
                course_name=courses_map.get(cid) if cid is not None else None,
                ip_address=item["ip_address"],
            )
        )

    events.sort(key=lambda x: x.created_at, reverse=True)
    return events[:lim]
