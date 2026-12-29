"""Operator / admin door check — verify admit QR and check-in."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import ensure_course_access, get_current_user
from app.models.entities import (
    Exam,
    ExamTicket,
    Student,
    TicketOrder,
    TicketOrderStatus,
    User,
    UserRole,
)

router = APIRouter(prefix="/api/operator/tickets", tags=["operator-tickets"])

_STAFF = (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)


def _require_staff(user: User) -> User:
    if user.role not in _STAFF:
        raise HTTPException(status_code=403, detail="Yalnız operator / admin üçün")
    return user


def parse_admit_qr(payload: str) -> tuple[int, int, int, str]:
    """IMT|{order_id}|{student_id}|{exam_id}|{student_number}"""
    raw = (payload or "").strip()
    parts = raw.split("|")
    if len(parts) < 5 or parts[0].upper() != "IMT":
        raise HTTPException(status_code=400, detail="QR formatı yanlışdır (IMT|…)")
    try:
        order_id = int(parts[1])
        student_id = int(parts[2])
        exam_id = int(parts[3])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="QR rəqəmləri oxunmadı") from exc
    student_number = parts[4].strip()
    return order_id, student_id, exam_id, student_number


class VerifyBody(BaseModel):
    qr_payload: str | None = None
    order_id: int | None = None


class VerifyOut(BaseModel):
    valid: bool
    order_id: int
    status: str
    message: str
    student_id: int | None = None
    student_number: str | None = None
    student_name: str | None = None
    exam_id: int | None = None
    exam_title: str | None = None
    venue: str | None = None
    city: str | None = None
    scheduled_at: datetime | None = None
    checked_in_at: datetime | None = None
    already_checked_in: bool = False
    admit_qr_payload: str | None = None
    room_name: str | None = None
    seat_number: int | None = None


async def _with_seat(db: AsyncSession, out: VerifyOut) -> VerifyOut:
    from app.services.seating import seats_for

    out.room_name, out.seat_number = (await seats_for(db, [out.order_id])).get(out.order_id, (None, None))
    return out


class CheckInBody(BaseModel):
    qr_payload: str | None = None
    order_id: int | None = None
    force: bool = False


async def _load_order_context(
    db: AsyncSession,
    *,
    order_id: int | None,
    qr_payload: str | None,
) -> tuple[TicketOrder, ExamTicket, Exam | None, Student | None, str]:
    expected_student_id: int | None = None
    expected_exam_id: int | None = None
    expected_number: str | None = None
    if qr_payload and "/bilet/" in qr_payload:
        from app.services.admit_card import parse_admit_token

        try:
            order_id = parse_admit_token(qr_payload.split("/bilet/", 1)[1].split("?")[0].strip("/ "))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    elif qr_payload:
        order_id, expected_student_id, expected_exam_id, expected_number = parse_admit_qr(qr_payload)
    if order_id is None:
        raise HTTPException(status_code=400, detail="order_id və ya qr_payload lazımdır")

    order = await db.get(TicketOrder, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Bilet sifarişi tapılmadı")
    ticket = await db.get(ExamTicket, order.ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Bilet tapılmadı")
    exam = await db.get(Exam, ticket.exam_id) if ticket.exam_id else None
    student = await db.get(Student, order.student_id) if order.student_id else None

    if expected_student_id is not None and order.student_id and order.student_id != expected_student_id:
        raise HTTPException(status_code=400, detail="QR şagird ID uyğunsuzluğu")
    if expected_exam_id is not None and ticket.exam_id and expected_exam_id and ticket.exam_id != expected_exam_id:
        raise HTTPException(status_code=400, detail="QR imtahan ID uyğunsuzluğu")
    if expected_number and student and student.student_number != expected_number:
        raise HTTPException(status_code=400, detail="QR şagird nömrəsi uyğunsuzluğu")

    qr = None
    if student and order.status == TicketOrderStatus.CONFIRMED:
        qr = f"IMT|{order.id}|{student.id}|{ticket.exam_id or 0}|{student.student_number}"
    return order, ticket, exam, student, qr or ""


def _verify_out(
    order: TicketOrder,
    ticket: ExamTicket,
    exam: Exam | None,
    student: Student | None,
    qr: str,
) -> VerifyOut:
    confirmed = order.status == TicketOrderStatus.CONFIRMED
    already = order.checked_in_at is not None
    if not confirmed:
        msg = "Bilet təsdiqlənməyib — girişə icazə yoxdur"
        valid = False
    elif already:
        msg = "Artıq yoxlanılıb / daxil edilib"
        valid = True
    else:
        msg = "Bilet keçərlidir — daxil edilə bilər"
        valid = True
    return VerifyOut(
        valid=valid,
        order_id=order.id,
        status=order.status.value,
        message=msg,
        student_id=student.id if student else order.student_id,
        student_number=student.student_number if student else None,
        student_name=(student.full_name if student else order.buyer_name),
        exam_id=exam.id if exam else ticket.exam_id,
        exam_title=exam.title if exam else ticket.title,
        venue=exam.venue if exam else None,
        city=exam.city if exam else None,
        scheduled_at=exam.scheduled_at if exam else None,
        checked_in_at=order.checked_in_at,
        already_checked_in=already,
        admit_qr_payload=qr or None,
    )


@router.post("/verify", response_model=VerifyOut)
async def verify_ticket(
    payload: VerifyBody,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_staff(user)
    order, ticket, exam, student, qr = await _load_order_context(
        db, order_id=payload.order_id, qr_payload=payload.qr_payload
    )
    await ensure_course_access(ticket.course_id, user, db)
    return await _with_seat(db, _verify_out(order, ticket, exam, student, qr))


@router.post("/check-in", response_model=VerifyOut)
async def check_in_ticket(
    payload: CheckInBody,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_staff(user)
    order, ticket, exam, student, qr = await _load_order_context(
        db, order_id=payload.order_id, qr_payload=payload.qr_payload
    )
    await ensure_course_access(ticket.course_id, user, db)
    if order.status != TicketOrderStatus.CONFIRMED:
        raise HTTPException(status_code=409, detail="Yalnız təsdiqlənmiş biletlər daxil edilə bilər")
    if order.checked_in_at is not None and not payload.force:
        return await _with_seat(db, _verify_out(order, ticket, exam, student, qr))
    order.checked_in_at = datetime.utcnow()
    order.checked_in_by_id = user.id
    await db.commit()
    await db.refresh(order)
    out = await _with_seat(db, _verify_out(order, ticket, exam, student, qr))
    out.message = "Giriş qeydə alındı"
    out.already_checked_in = True
    return out
