"""Ümumi beyin: «bilet yoxla» — FİN və ya bilet kodu, sonra biletin vəziyyəti."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Exam, ExamTicket, Student, TicketOrder, TicketOrderStatus, User, UserRole
from app.services.fin_identity import normalize_fin
from app.services.voice_brain_tools import BrainActionResult, norm_az, scoped_course_ids

_PENDING = "ticketcheck:"
_CHECK_RE = re.compile(r"\bbilet\w*\s+yoxla")
_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_CONFIRM = {"beli", "beli daxil et", "daxil et", "tesdiq", "he", "ok"}
_FIN_RE = re.compile(r"\b([A-Za-z0-9]{7})\b")
_TOKEN_RE = re.compile(r"\b(\d+\.[0-9a-f]{8,})\b", re.I)
_ORDER_RE = re.compile(r"\b(?:bilet|sifaris|nomre|no)\s*(\d{1,6})\b")


@dataclass
class CheckDraft:
    stage: str = "code"
    order_ids: list[int] | None = None


def looks_like_check(text: str) -> bool:
    return bool(_CHECK_RE.search(norm_az(text)))


def _ask(draft: CheckDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last(db: AsyncSession, user: User) -> CheckDraft | None:
    from app.models.entities import SystemBrainMessage
    from app.services.system_brain import unpack_message_content

    row = await db.scalar(
        select(SystemBrainMessage).where(SystemBrainMessage.user_id == user.id).order_by(SystemBrainMessage.id.desc()).limit(1)
    )
    if row is None or "assistant" not in row.role:
        return None
    for card in unpack_message_content(row.content)[1]:
        to = str(card.get("to") or "")
        if card.get("kind") == "pending" and to.startswith(_PENDING):
            try:
                data = json.loads(to[len(_PENDING) :])
                return CheckDraft(stage=str(data.get("stage") or "code"), order_ids=data.get("order_ids"))
            except (TypeError, ValueError, json.JSONDecodeError):
                return None
    return None


def _status(order: TicketOrder) -> str:
    if order.status != TicketOrderStatus.CONFIRMED:
        return "Bilet təsdiqlənməyib, girişə icazə yoxdur."
    if order.checked_in_at is not None:
        return "Bilet keçərlidir, artıq daxil edilib."
    return "Bilet keçərlidir, daxil edilə bilər."


async def _orders_for(db: AsyncSession, user: User, order_id: int | None, student_id: int | None) -> list[tuple[TicketOrder, ExamTicket]]:
    stmt = (
        select(TicketOrder, ExamTicket)
        .join(ExamTicket, ExamTicket.id == TicketOrder.ticket_id)
        .order_by(TicketOrder.id.desc())
        .limit(8)
    )
    if order_id is not None:
        stmt = stmt.where(TicketOrder.id == order_id)
    elif student_id is not None:
        stmt = stmt.where(TicketOrder.student_id == student_id)
    else:
        return []
    cids = await scoped_course_ids(db, user)
    if cids is not None:
        if not cids:
            return []
        stmt = stmt.where(ExamTicket.course_id.in_(cids))
    return list((await db.execute(stmt)).all())


async def _show(db: AsyncSession, order: TicketOrder, ticket: ExamTicket) -> BrainActionResult:
    student = await db.get(Student, order.student_id) if order.student_id else None
    exam = await db.get(Exam, ticket.exam_id) if ticket.exam_id else None
    name = (student.full_name if student else order.buyer_name) or "şagird"
    title = (exam.title if exam else ticket.title) or "imtahan"
    from app.services.seating import seats_for

    room, seat = (await seats_for(db, [order.id])).get(order.id, (None, None))
    place = f" {room}, yer {seat}." if room and seat else ""
    msg = f"{name}, {title}. {_status(order)}{place}"
    card = {"kind": "exam", "title": title, "subtitle": name, "metric": _status(order).split(",")[0], "to": "/bilet-yoxla"}
    if order.status == TicketOrderStatus.CONFIRMED and order.checked_in_at is None:
        asked = _ask(CheckDraft(stage="confirm", order_ids=[order.id]), f"{msg} Daxil edim?", "Daxil edim?", ["Bəli, daxil et", "Ləğv et"])
        asked.cards = [card, *(asked.cards or [])]
        return asked
    return BrainActionResult(answer=msg, spoken_text=msg, cards=[card])


async def _admit(db: AsyncSession, user: User, order_id: int) -> BrainActionResult:
    from fastapi import HTTPException
    from app.routers.operator_tickets import CheckInBody, check_in_ticket

    try:
        out = await check_in_ticket(CheckInBody(order_id=order_id), db, user)
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, str) else "Giriş qeydə alınmadı."
        return BrainActionResult(answer=detail, spoken_text=detail)
    msg = f"Giriş qeydə alındı: {out.student_name or 'şagird'}, {out.exam_title or 'imtahan'}."
    return BrainActionResult(answer=msg, spoken_text=msg, cards=[{"kind": "exam", "title": out.exam_title or "Bilet", "subtitle": out.student_name or "", "metric": "Daxil", "to": "/bilet-yoxla"}])


async def try_ticket_check_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last(db, user)
    if pending is None and not looks_like_check(text):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Bileti kassa işçisi yoxlaya bilər.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Bilet yoxlaması dayandırıldı.", spoken_text="Dayandırıldı.")
    draft = pending or CheckDraft()
    if draft.stage == "confirm" and draft.order_ids and norm in _CONFIRM:
        return await _admit(db, user, int(draft.order_ids[0]))
    if draft.stage == "confirm":
        return _ask(draft, "Daxil edim?", "Daxil edim?", ["Bəli, daxil et", "Ləğv et"])

    if draft.stage == "pick" and draft.order_ids:
        hit = next((oid for oid in draft.order_ids if f"№{oid}" in text or text.strip().endswith(str(oid))), None)
        if hit is None:
            return _ask(draft, "Hansı bileti yoxlayaq?", "Hansı bilet?", [f"Bilet №{oid}" for oid in draft.order_ids])
        rows = await _orders_for(db, user, hit, None)
        if not rows:
            return BrainActionResult(answer="Bilet tapılmadı.", spoken_text="Bilet tapılmadı.")
        return await _show(db, rows[0][0], rows[0][1])

    order_id = None
    student_id = None
    token = _TOKEN_RE.search(text)
    if token:
        from app.services.admit_card import parse_admit_token

        try:
            order_id = parse_admit_token(token.group(1))
        except ValueError:
            return BrainActionResult(answer="Bilet kodu yanlışdır.", spoken_text="Bilet kodu yanlışdır.")
    elif text.strip().upper().startswith("IMT|"):
        from fastapi import HTTPException
        from app.routers.operator_tickets import parse_admit_qr

        try:
            order_id = parse_admit_qr(text.strip())[0]
        except HTTPException as exc:
            return BrainActionResult(answer=str(exc.detail), spoken_text="Bilet kodu yanlışdır.")
    else:
        fin_hit = _FIN_RE.search(text.replace(" ", "").upper())
        if fin_hit and (re.search(r"[A-Z]", fin_hit.group(1)) or draft.stage == "code"):
            try:
                fin = normalize_fin(fin_hit.group(1))
            except ValueError:
                fin = ""
            if fin:
                account = await db.scalar(select(User).where(func.upper(User.fin_code) == fin, User.deleted_at.is_(None)))
                student_id = account.linked_student_id if account else None
                if student_id is None:
                    return BrainActionResult(answer="Bu FİN ilə bilet tapılmadı.", spoken_text="Bilet tapılmadı.")
        if order_id is None and student_id is None:
            order_hit = _ORDER_RE.search(norm) or (re.fullmatch(r"\d{1,6}", text.strip()) if draft.stage == "code" else None)
            if order_hit:
                order_id = int(order_hit.group(1) if order_hit.lastindex else order_hit.group(0))

    if order_id is None and student_id is None:
        draft.stage = "code"
        return _ask(draft, "FİN və ya bilet kodunu deyin.", "FİN və ya bilet kodunu deyin.", ["Ləğv et"])

    rows = await _orders_for(db, user, order_id, student_id)
    if not rows:
        return BrainActionResult(answer="Bilet tapılmadı.", spoken_text="Bilet tapılmadı.")
    if len(rows) > 1:
        ids = [order.id for order, _ticket in rows]
        labels = []
        for order, ticket in rows:
            exam = await db.get(Exam, ticket.exam_id) if ticket.exam_id else None
            labels.append(f"{(exam.title if exam else ticket.title)} №{order.id}")
        return _ask(CheckDraft(stage="pick", order_ids=ids), "Hansı bileti yoxlayaq?", "Hansı bilet?", labels)
    return await _show(db, rows[0][0], rows[0][1])
