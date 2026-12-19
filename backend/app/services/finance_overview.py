"""Platform maliyyə ümumi baxışı — admin."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Course, Exam, ExamTicket, TicketOrder, TicketOrderStatus
from app.services.course_wallet import course_revenue_stats
from app.services.ticket_split import snapshot_or_live


async def build_admin_finance_overview(db: AsyncSession) -> dict:
    courses = list((await db.scalars(select(Course).order_by(Course.name))).all())

    pending_orders = int(
        await db.scalar(
            select(func.count())
            .select_from(TicketOrder)
            .where(TicketOrder.status == TicketOrderStatus.PENDING)
        )
        or 0
    )

    course_rows: list[dict] = []
    total_wallet = 0.0
    revenue_today = 0.0
    tickets_sold = 0

    for c in courses:
        rev = await course_revenue_stats(db, c.id)
        total_wallet += rev["wallet_balance"]
        revenue_today += rev["revenue_today"]
        tickets_sold += rev["tickets_sold_total"]
        course_rows.append(
            {
                "course_id": c.id,
                "course_name": c.name,
                "wallet_balance": rev["wallet_balance"],
                "currency": rev["wallet_currency"],
                "revenue_total": rev["revenue_total"],
                "tickets_sold": rev["tickets_sold_total"],
            }
        )

    course_rows.sort(key=lambda x: -x["revenue_total"])

    plat = 0.0
    course_share = 0.0
    confirmed = (
        await db.execute(
            select(TicketOrder, ExamTicket, Exam)
            .join(ExamTicket, ExamTicket.id == TicketOrder.ticket_id)
            .outerjoin(Exam, Exam.id == ExamTicket.exam_id)
            .where(
                TicketOrder.status == TicketOrderStatus.CONFIRMED,
                TicketOrder.payment_method != "course_exam_b2c",
            )
        )
    ).all()
    for order, ticket, exam in confirmed:
        split = snapshot_or_live(order, ticket, exam)
        plat += split.platform_amount
        course_share += split.course_amount

    return {
        "total_wallet_balance": round(total_wallet, 2),
        "total_revenue": round(plat + course_share, 2),
        "revenue_today": round(revenue_today, 2),
        "tickets_sold_total": tickets_sold,
        "pending_orders": pending_orders,
        "platform_revenue": round(plat, 2),
        "course_revenue": round(course_share, 2),
        "courses": course_rows,
    }
