"""Kurs otaqları və təsdiqlənmiş biletlərə yer bölgüsü."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    Course,
    CourseRoom,
    Exam,
    ExamSaleApplication,
    ExamSession,
    ExamTicket,
    Student,
    TicketOrder,
    TicketOrderStatus,
    TicketSeat,
)
from app.services.ticket_helpers import sale_grade_level, sale_language_section

FULL_MESSAGE = "Otaqlarda boş yer qalmayıb. Yeni otaq əlavə edin və ya tutumu artırın."


def scope_of(exam: Exam) -> str:
    return f"s:{exam.session_id}" if exam.session_id else f"e:{exam.id}"


def _group(order: TicketOrder, exam: Exam, student: Student | None) -> tuple:
    return (sale_grade_level(student, exam), order.language_section or sale_language_section(student, exam))


async def _lock_course(db: AsyncSession, course_id: int) -> None:
    await db.execute(select(Course.id).where(Course.id == course_id).with_for_update())
    # Ləğv olunmuş biletlərin yeri boşalır.
    stale = select(TicketOrder.id).where(TicketOrder.status != TicketOrderStatus.CONFIRMED)
    rooms = select(CourseRoom.id).where(CourseRoom.course_id == course_id)
    await db.execute(
        delete(TicketSeat)
        .where(TicketSeat.room_id.in_(rooms), TicketSeat.order_id.in_(stale))
        .execution_options(synchronize_session=False)
    )


async def list_rooms(db: AsyncSession, course_id: int) -> list[CourseRoom]:
    return list(
        (await db.scalars(select(CourseRoom).where(CourseRoom.course_id == course_id).order_by(CourseRoom.id))).all()
    )


async def _participants(db: AsyncSession, course_id: int) -> list:
    return list(
        (
            await db.execute(
                select(TicketOrder, Exam, Student, TicketSeat)
                .join(ExamSaleApplication, ExamSaleApplication.ticket_order_id == TicketOrder.id)
                .join(ExamTicket, ExamTicket.id == TicketOrder.ticket_id)
                .join(Exam, Exam.id == ExamTicket.exam_id)
                .outerjoin(Student, Student.id == TicketOrder.student_id)
                .outerjoin(TicketSeat, TicketSeat.order_id == TicketOrder.id)
                .where(
                    ExamSaleApplication.course_id == course_id,
                    ExamSaleApplication.status == "confirmed",
                    TicketOrder.status == TicketOrderStatus.CONFIRMED,
                )
                .order_by(TicketOrder.id)
            )
        ).all()
    )


def _free_seat(room: CourseRoom, taken: set[int]) -> int | None:
    return next((n for n in range(1, room.capacity + 1) if n not in taken), None)


def pick_seat(rooms: list[CourseRoom], occupancy: dict[int, list[tuple[int, tuple]]], group: tuple):
    """Əvvəl eyni sinif/bölmənin otağı, sonra boş otaq, sonda qarışıq otaq."""
    best = None
    for room in rooms:
        people = occupancy.get(room.id, [])
        seat = _free_seat(room, {n for n, _ in people})
        if seat is None:
            continue
        rank = 0 if any(g == group for _, g in people) else (1 if not people else 2)
        if best is None or rank < best[0]:
            best = (rank, room.id, seat)
    return (best[1], best[2]) if best else None


async def auto_assign(db: AsyncSession, course_id: int, *, order_id: int | None = None, strict: bool = True) -> int:
    """Yeri olmayan biletlərə yer verir. Kursun otağı yoxdursa heç nə etmir."""
    rooms = await list_rooms(db, course_id)
    if not rooms:
        return 0
    await _lock_course(db, course_id)
    rows = await _participants(db, course_id)
    occupancy: dict[str, dict[int, list]] = {}
    for order, exam, student, seat in rows:
        if seat is not None:
            occupancy.setdefault(seat.scope_key, {}).setdefault(seat.room_id, []).append(
                (seat.seat_number, _group(order, exam, student))
            )
    count = 0
    for order, exam, student, seat in rows:
        if seat is not None or (order_id is not None and order.id != order_id):
            continue
        scope, group = scope_of(exam), _group(order, exam, student)
        occ = occupancy.setdefault(scope, {})
        picked = pick_seat(rooms, occ, group)
        if picked is None:
            if strict:
                raise HTTPException(status_code=409, detail=FULL_MESSAGE)
            continue
        room_id, number = picked
        db.add(TicketSeat(order_id=order.id, room_id=room_id, scope_key=scope, seat_number=number))
        occ.setdefault(room_id, []).append((number, group))
        count += 1
    await db.flush()
    return count


async def move_seat(db: AsyncSession, course_id: int, order_id: int, room_id: int, number: int | None) -> None:
    await _lock_course(db, course_id)
    room = await db.get(CourseRoom, room_id)
    if room is None or room.course_id != course_id:
        raise HTTPException(status_code=404, detail="Otaq tapılmadı")
    rows = await _participants(db, course_id)
    target = next((r for r in rows if r[0].id == order_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail="Bilet tapılmadı")
    scope = scope_of(target[1])
    taken = {
        s.seat_number
        for o, _e, _st, s in rows
        if s is not None and s.room_id == room_id and s.scope_key == scope and o.id != order_id
    }
    if number is None:
        number = _free_seat(room, taken)
        if number is None:
            raise HTTPException(status_code=409, detail="Bu otaqda boş yer yoxdur")
    elif number < 1 or number > room.capacity:
        raise HTTPException(status_code=400, detail=f"Yer nömrəsi 1–{room.capacity} aralığında olmalıdır")
    elif number in taken:
        raise HTTPException(status_code=409, detail="Bu yer tutulub")
    seat = target[3]
    if seat is None:
        db.add(TicketSeat(order_id=order_id, room_id=room_id, scope_key=scope, seat_number=number))
    else:
        seat.room_id, seat.scope_key, seat.seat_number = room_id, scope, number
    await db.flush()


async def update_room(db: AsyncSession, course_id: int, room_id: int, name: str, capacity: int) -> None:
    await _lock_course(db, course_id)
    room = await db.get(CourseRoom, room_id)
    if room is None or room.course_id != course_id:
        raise HTTPException(status_code=404, detail="Otaq tapılmadı")
    over = await db.scalar(
        select(TicketSeat.order_id).where(TicketSeat.room_id == room_id, TicketSeat.seat_number > capacity).limit(1)
    )
    if over is not None:
        raise HTTPException(status_code=409, detail="Bu otaqda daha böyük nömrəli yerlər tutulub")
    room.name, room.capacity = name, capacity


async def delete_room(db: AsyncSession, course_id: int, room_id: int) -> None:
    room = await db.get(CourseRoom, room_id)
    if room is None or room.course_id != course_id:
        raise HTTPException(status_code=404, detail="Otaq tapılmadı")
    await db.execute(delete(TicketSeat).where(TicketSeat.room_id == room_id))
    await db.delete(room)


async def overview(db: AsyncSession, course_id: int) -> dict:
    rooms = await list_rooms(db, course_id)
    rows = await _participants(db, course_id)
    session_ids = {exam.session_id for _o, exam, _s, _t in rows if exam.session_id}
    titles = {}
    if session_ids:
        titles = dict((await db.execute(select(ExamSession.id, ExamSession.title).where(ExamSession.id.in_(session_ids)))).all())
    people = []
    for order, exam, student, seat in rows:
        grade, section = _group(order, exam, student)
        people.append({
            "order_id": order.id,
            "scope": scope_of(exam),
            "scope_title": titles.get(exam.session_id) or exam.title,
            "student_name": (student.full_name if student else None) or order.buyer_name,
            "work_number": student.student_number if student else None,
            "grade_level": grade,
            "language_section": section,
            "room_id": seat.room_id if seat else None,
            "seat_number": seat.seat_number if seat else None,
        })
    return {
        "rooms": [{"id": r.id, "name": r.name, "capacity": r.capacity} for r in rooms],
        "participants": people,
    }


async def seats_for(db: AsyncSession, order_ids: list[int]) -> dict[int, tuple[str, int]]:
    if not order_ids:
        return {}
    rows = await db.execute(
        select(TicketSeat.order_id, CourseRoom.name, TicketSeat.seat_number)
        .join(CourseRoom, CourseRoom.id == TicketSeat.room_id)
        .where(TicketSeat.order_id.in_(order_ids))
    )
    return {oid: (name, n) for oid, name, n in rows.all()}
