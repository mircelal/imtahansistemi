"""Hibrid bilet payı: rəsmi qiymət platformaya, fərq kursa; endirim platform payından düşür."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import HTTPException

from app.models.entities import Exam, ExamTicket, TicketOrder


@dataclass(frozen=True)
class TicketSplit:
    unit_price: float
    list_price: float
    quantity: int
    platform_amount: float
    course_amount: float
    line_total: float
    currency: str


def exam_list_price(exam: Exam | None) -> float:
    if exam is None:
        return 0.0
    return max(0.0, float(exam.list_price_amount or 0))


def assert_price_floor(
    price_amount: float,
    exam: Exam | None,
    *,
    allow_below: bool = False,
    list_price: float | None = None,
) -> None:
    """Kurslar üçün rəsmi qiymət floor; admin `allow_below=True` ilə keçə bilər."""
    if allow_below:
        return
    list_p = exam_list_price(exam) if list_price is None else max(0.0, float(list_price))
    if list_p > 0 and float(price_amount) + 1e-9 < list_p:
        raise HTTPException(
            status_code=400,
            detail=f"Bilet qiyməti rəsmi qiymətdən ({list_p:.2f} AZN) aşağı ola bilməz",
        )


def compute_split(
    ticket: ExamTicket, exam: Exam | None, quantity: int, *, list_price: float | None = None
) -> TicketSplit:
    qty = max(1, int(quantity))
    unit = round(float(ticket.price_amount or 0), 2)
    list_p = round(exam_list_price(exam) if list_price is None else max(0.0, float(list_price)), 2)
    # Endirim (unit < list) platform payından düşür; artım kursa gedir.
    platform = round(min(unit, list_p) * qty, 2) if list_p > 0 else 0.0
    if list_p <= 0:
        course = round(unit * qty, 2)
        platform = 0.0
    else:
        course = round(max(0.0, unit - list_p) * qty, 2)
    return TicketSplit(
        unit_price=unit,
        list_price=list_p,
        quantity=qty,
        platform_amount=platform,
        course_amount=course,
        line_total=round(unit * qty, 2),
        currency=(getattr(ticket, "currency", None) or "AZN"),
    )


def apply_split_snapshot(
    order: TicketOrder, ticket: ExamTicket, exam: Exam | None, *, list_price: float | None = None
) -> TicketSplit:
    split = compute_split(ticket, exam, order.quantity, list_price=list_price)
    order.unit_price_amount = split.unit_price
    order.list_price_amount = split.list_price
    order.platform_amount = split.platform_amount
    order.course_amount = split.course_amount
    order.currency = split.currency
    return split


def apply_complimentary_snapshot(
    order: TicketOrder, ticket: ExamTicket, exam: Exam | None, *, list_price: float | None = None
) -> TicketSplit:
    """Şagird ödəmir; rəsmi qiymət platform payı kimi qalır. Biletin satış qiyməti dəyişmir."""
    qty = max(1, int(order.quantity or 1))
    list_p = round(exam_list_price(exam) if list_price is None else max(0.0, float(list_price)), 2)
    split = TicketSplit(
        unit_price=0.0,
        list_price=list_p,
        quantity=qty,
        platform_amount=round(list_p * qty, 2),
        course_amount=0.0,
        line_total=0.0,
        currency=(getattr(ticket, "currency", None) or "AZN"),
    )
    order.unit_price_amount = split.unit_price
    order.list_price_amount = split.list_price
    order.platform_amount = split.platform_amount
    order.course_amount = split.course_amount
    order.currency = split.currency
    return split


def snapshot_or_live(order: TicketOrder, ticket: ExamTicket, exam: Exam | None) -> TicketSplit:
    """Təsdiqlənmiş sifariş snapshot-u; yoxdursa canlı hesablama (köhnə sətirlər)."""
    if order.unit_price_amount is not None and order.course_amount is not None:
        qty = max(1, int(order.quantity))
        unit = float(order.unit_price_amount)
        return TicketSplit(
            unit_price=unit,
            list_price=float(order.list_price_amount or 0),
            quantity=qty,
            platform_amount=float(order.platform_amount or 0),
            course_amount=float(order.course_amount or 0),
            line_total=round(unit * qty, 2),
            currency=order.currency or ticket.currency or "AZN",
        )
    return compute_split(ticket, exam, order.quantity)
