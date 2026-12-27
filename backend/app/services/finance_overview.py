"""Platform maliyyə ümumi baxışı — admin (3 satış mənbəyi).

1. Kursa satış (B2B, sistemin əsas gəliri):
   - 1.1 Biletə görə (təsdiqlənmiş kağız/ümumi bilet sifarişlərinin rəsmi qiymət payı)
   - 1.2 PDF + skan (təsdiqlənmiş PDF kitabça sifarişləri + həmin kitabça imtahanlarının skan debitləri)
   - 1.3 Yalnız skan (PDF kitabça alınmamış imtahanların skan debitləri)
2. Onlayn imtahanlardan (sistem qiyməti, gəlir sistemə):
   - Təsdiqlənmiş ödənişli OnlineExamEnrollment + delivery_mode == "online" təsdiqlənmiş bilet sifarişləri
3. Kursların şagirdlərə satışları (yalnız nəzarət):
   - Menecerlərin şagirdlərə satdıqları bilet (gross, kurs payı) və B2C imtahan müraciətləri (ExamSaleApplication)
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    BookletCatalogItem,
    BookletCourseEntitlement,
    BookletOrder,
    BookletOrderStatus,
    Course,
    CourseWallet,
    Exam,
    ExamDeliveryMode,
    ExamSaleApplication,
    ExamSaleApplicationStatus,
    ExamTicket,
    OnlineEnrollmentStatus,
    OnlineExamEnrollment,
    ScanResult,
    ScanSession,
    TicketOrder,
    TicketOrderStatus,
    WalletTransaction,
    WalletTransactionType,
)
from app.services.ticket_split import snapshot_or_live


def _is_today(dt: datetime | None, today_start: datetime) -> bool:
    return bool(dt is not None and dt >= today_start)


def _is_online_exam(exam: Exam | None) -> bool:
    if exam is None:
        return False
    return str(getattr(exam, "delivery_mode", "") or "").lower() == ExamDeliveryMode.ONLINE.value


async def build_admin_finance_overview(db: AsyncSession) -> dict:
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

    courses = list((await db.scalars(select(Course).order_by(Course.name))).all())
    wallets = {
        w.course_id: w
        for w in (await db.scalars(select(CourseWallet))).all()
    }

    pending_orders = int(
        await db.scalar(
            select(func.count())
            .select_from(TicketOrder)
            .where(TicketOrder.status == TicketOrderStatus.PENDING)
        )
        or 0
    )

    per_course: dict[int, dict] = {}
    total_wallet = 0.0
    for c in courses:
        w = wallets.get(c.id)
        bal = round(int(w.balance_cents or 0) / 100.0, 2) if w else 0.0
        cur = (w.currency if w and w.currency else "AZN")
        total_wallet += bal
        per_course[c.id] = {
            "course_id": c.id,
            "course_name": c.name,
            "wallet_balance": bal,
            "currency": cur,
            "b2b_ticket_revenue": 0.0,
            "b2b_ticket_count": 0,
            "b2b_pdf_revenue": 0.0,
            "b2b_pdf_orders_count": 0,
            "b2b_pdf_scan_revenue": 0.0,
            "b2b_pdf_scan_sheets": 0,
            "b2b_scan_only_revenue": 0.0,
            "b2b_scan_only_sheets": 0,
            "student_gross_sales": 0.0,
            "student_sales_count": 0,
            "b2c_sales_revenue": 0.0,
            "b2c_sales_count": 0,
            "course_ticket_share": 0.0,
            "tickets_sold": 0,
        }

    # ── 1) Təsdiqlənmiş bilet sifarişləri (non-B2C) ──────────────────────────
    b2b_ticket_rev = 0.0
    b2b_ticket_today = 0.0
    b2b_ticket_cnt = 0

    online_rev = 0.0
    online_today = 0.0
    online_cnt = 0
    online_by_exam: dict[int, dict] = {}

    ctrl_gross = 0.0
    ctrl_course_share = 0.0
    ctrl_today_income = 0.0
    ctrl_sales_cnt = 0

    from app.services.session_courses import course_list_price

    b2c_apps = list(
        (
            await db.scalars(
                select(ExamSaleApplication).where(
                    ExamSaleApplication.status == ExamSaleApplicationStatus.CONFIRMED.value
                )
            )
        ).all()
    )
    b2c_app_by_order: dict[int, ExamSaleApplication] = {
        int(a.ticket_order_id): a for a in b2c_apps if a.ticket_order_id is not None
    }
    seen_b2c_order_ids: set[int] = set()
    b2c_rev = 0.0
    b2c_cnt = 0

    confirmed_orders = (
        await db.execute(
            select(TicketOrder, ExamTicket, Exam)
            .join(ExamTicket, ExamTicket.id == TicketOrder.ticket_id)
            .outerjoin(Exam, Exam.id == ExamTicket.exam_id)
            .where(TicketOrder.status == TicketOrderStatus.CONFIRMED)
        )
    ).all()

    for order, ticket, exam in confirmed_orders:
        qty = max(1, int(order.quantity or 1))
        is_td = _is_today(order.created_at, today_start)
        is_b2c = order.payment_method == "course_exam_b2c"
        legacy_app = b2c_app_by_order.get(int(order.id)) if is_b2c else None
        if is_b2c:
            seen_b2c_order_ids.add(int(order.id))

        if (
            is_b2c
            and float(order.unit_price_amount or 0) <= 0
            and legacy_app is not None
            and float(legacy_app.price_amount or 0) > 0
        ):
            unit = round(float(legacy_app.price_amount), 2)
            list_p = round(max(0.0, float(await course_list_price(db, exam, ticket.course_id) or 0)), 2)
            line_tot = round(unit * qty, 2)
            plat_amt = round(min(unit, list_p) * qty, 2) if list_p > 0 else 0.0
            c_amt = round(max(0.0, line_tot - plat_amt), 2)
            unit_p = unit
        else:
            split = snapshot_or_live(order, ticket, exam)
            line_tot = float(split.line_total or 0.0)
            plat_amt = float(split.platform_amount or 0.0)
            c_amt = float(split.course_amount or 0.0)
            unit_p = float(split.unit_price or 0.0)

        if _is_online_exam(exam):
            # 2. Onlayn imtahan (sistem gəliri)
            onl_amt = plat_amt if plat_amt > 0 else line_tot
            online_rev += onl_amt
            if is_td:
                online_today += onl_amt
            online_cnt += qty
            if exam is not None:
                eb = online_by_exam.setdefault(
                    exam.id,
                    {
                        "exam_id": exam.id,
                        "exam_title": exam.title,
                        "participants_count": 0,
                        "unit_price": unit_p,
                        "revenue": 0.0,
                    },
                )
                eb["participants_count"] += qty
                eb["revenue"] += onl_amt
        else:
            # 1.1 Kursa satış: biletə görə (sistemin rəsmi qiymət payı — kassa + B2C)
            b2b_ticket_rev += plat_amt
            if is_td:
                b2b_ticket_today += plat_amt
            b2b_ticket_cnt += qty
            cid = ticket.course_id
            if cid in per_course:
                per_course[cid]["b2b_ticket_revenue"] += plat_amt
                per_course[cid]["b2b_ticket_count"] += qty

        # 3. Kursların şagirdlərə satışı (nəzarət — dövriyyə)
        ctrl_gross += line_tot
        ctrl_course_share += c_amt
        if is_td:
            ctrl_today_income += c_amt
        ctrl_sales_cnt += qty
        cid = ticket.course_id
        if cid in per_course:
            per_course[cid]["student_gross_sales"] += line_tot
            per_course[cid]["student_sales_count"] += qty
            per_course[cid]["course_ticket_share"] += c_amt
            per_course[cid]["tickets_sold"] += qty
            if is_b2c:
                per_course[cid]["b2c_sales_revenue"] += line_tot
                per_course[cid]["b2c_sales_count"] += qty
        if is_b2c:
            b2c_rev += line_tot
            b2c_cnt += qty

    # ── 2) PDF kitabça sifarişləri (1.2 PDF hissəsi) ─────────────────────────
    b2b_pdf_rev = 0.0
    b2b_pdf_today = 0.0
    b2b_pdf_cnt = 0

    pdf_orders = list(
        (
            await db.scalars(
                select(BookletOrder).where(
                    BookletOrder.status == BookletOrderStatus.CONFIRMED.value
                )
            )
        ).all()
    )
    for bo in pdf_orders:
        amt = max(0.0, float(bo.unit_price_amount or 0.0))
        b2b_pdf_rev += amt
        if _is_today(bo.confirmed_at or bo.created_at, today_start):
            b2b_pdf_today += amt
        b2b_pdf_cnt += 1
        if bo.course_id in per_course:
            per_course[bo.course_id]["b2b_pdf_revenue"] += amt
            per_course[bo.course_id]["b2b_pdf_orders_count"] += 1

    # PDF entitlement olan (course_id, exam_id) cütlükləri → skan debitini "PDF+skan" vs "Yalnız skan" ayırır
    ent_rows = (
        await db.execute(
            select(BookletCourseEntitlement.course_id, BookletCatalogItem.exam_id).join(
                BookletCatalogItem,
                BookletCatalogItem.id == BookletCourseEntitlement.catalog_item_id,
            )
        )
    ).all()
    pdf_course_exams: set[tuple[int, int]] = {(int(cid), int(eid)) for cid, eid in ent_rows}

    # ── 3) Skan debitləri (1.2 PDF+skan vs 1.3 Yalnız skan) ─────────────────
    b2b_pdf_scan_rev = 0.0
    b2b_pdf_scan_today = 0.0
    b2b_pdf_scan_sheets = 0

    b2b_scan_only_rev = 0.0
    b2b_scan_only_today = 0.0
    b2b_scan_only_sheets = 0

    scan_tx_rows = (
        await db.execute(
            select(WalletTransaction, ScanSession.exam_id)
            .outerjoin(
                ScanResult,
                (WalletTransaction.ref_type == "scan_result")
                & (ScanResult.id == WalletTransaction.ref_id),
            )
            .outerjoin(ScanSession, ScanSession.id == ScanResult.session_id)
            .where(WalletTransaction.tx_type == WalletTransactionType.SCAN_DEBIT.value)
        )
    ).all()

    for tx, exam_id in scan_tx_rows:
        amt = round(abs(int(tx.amount_cents or 0)) / 100.0, 4)
        is_td = _is_today(tx.created_at, today_start)
        is_pdf_exam = exam_id is not None and (int(tx.course_id), int(exam_id)) in pdf_course_exams
        if is_pdf_exam:
            b2b_pdf_scan_rev += amt
            if is_td:
                b2b_pdf_scan_today += amt
            b2b_pdf_scan_sheets += 1
            if tx.course_id in per_course:
                per_course[tx.course_id]["b2b_pdf_scan_revenue"] += amt
                per_course[tx.course_id]["b2b_pdf_scan_sheets"] += 1
        else:
            b2b_scan_only_rev += amt
            if is_td:
                b2b_scan_only_today += amt
            b2b_scan_only_sheets += 1
            if tx.course_id in per_course:
                per_course[tx.course_id]["b2b_scan_only_revenue"] += amt
                per_course[tx.course_id]["b2b_scan_only_sheets"] += 1

    # ── 4) Onlayn imtahan qeydiyyatları (OnlineExamEnrollment) ──────────────
    online_enrolls = (
        await db.execute(
            select(OnlineExamEnrollment, Exam)
            .join(Exam, Exam.id == OnlineExamEnrollment.exam_id)
            .where(
                OnlineExamEnrollment.status == OnlineEnrollmentStatus.CONFIRMED,
                OnlineExamEnrollment.amount_cents > 0,
            )
        )
    ).all()
    for enr, exam in online_enrolls:
        amt = round(int(enr.amount_cents or 0) / 100.0, 2)
        online_rev += amt
        if _is_today(enr.confirmed_at or enr.created_at, today_start):
            online_today += amt
        online_cnt += 1
        eb = online_by_exam.setdefault(
            exam.id,
            {
                "exam_id": exam.id,
                "exam_title": exam.title,
                "participants_count": 0,
                "unit_price": amt,
                "revenue": 0.0,
            },
        )
        eb["participants_count"] += 1
        eb["revenue"] += amt

    # ── 5) TicketOrder-siz qalmış köhnə B2C müraciətləri (ikili saymadan) ───
    for app_row in b2c_apps:
        if app_row.ticket_order_id is not None and int(app_row.ticket_order_id) in seen_b2c_order_ids:
            continue
        amt = max(0.0, float(app_row.price_amount or 0.0))
        b2c_rev += amt
        b2c_cnt += 1
        ctrl_gross += amt
        ctrl_sales_cnt += 1
        if _is_today(app_row.confirmed_at or app_row.created_at, today_start):
            ctrl_today_income += amt
        if app_row.course_id in per_course:
            per_course[app_row.course_id]["b2c_sales_revenue"] += amt
            per_course[app_row.course_id]["b2c_sales_count"] += 1
            per_course[app_row.course_id]["student_gross_sales"] += amt
            per_course[app_row.course_id]["student_sales_count"] += 1
            per_course[app_row.course_id]["tickets_sold"] += 1

    # ── Yekun cədvəl və cəmlər (Dövriyyə - Sistemə verilən = Xalis gəlir) ───
    course_rows: list[dict] = []
    for row in per_course.values():
        pdf_plus_scan = row["b2b_pdf_revenue"] + row["b2b_pdf_scan_revenue"]
        b2b_tot = row["b2b_ticket_revenue"] + pdf_plus_scan + row["b2b_scan_only_revenue"]
        course_income = row["student_gross_sales"] - b2b_tot
        sales_cnt = int(row["student_sales_count"])
        avg_price = (row["student_gross_sales"] / sales_cnt) if sales_cnt > 0 else 0.0
        course_rows.append(
            {
                "course_id": row["course_id"],
                "course_name": row["course_name"],
                "wallet_balance": round(row["wallet_balance"], 2),
                "currency": row["currency"],
                "revenue_total": round(course_income, 2),
                "tickets_sold": int(row["tickets_sold"]),
                "b2b_ticket_revenue": round(row["b2b_ticket_revenue"], 2),
                "b2b_ticket_count": int(row["b2b_ticket_count"]),
                "b2b_pdf_revenue": round(row["b2b_pdf_revenue"], 2),
                "b2b_pdf_orders_count": int(row["b2b_pdf_orders_count"]),
                "b2b_pdf_scan_revenue": round(row["b2b_pdf_scan_revenue"], 2),
                "b2b_pdf_scan_sheets": int(row["b2b_pdf_scan_sheets"]),
                "b2b_pdf_plus_scan_total": round(pdf_plus_scan, 2),
                "b2b_scan_only_revenue": round(row["b2b_scan_only_revenue"], 2),
                "b2b_scan_only_sheets": int(row["b2b_scan_only_sheets"]),
                "b2b_total_revenue": round(b2b_tot, 2),
                "student_gross_sales": round(row["student_gross_sales"], 2),
                "student_sales_count": sales_cnt,
                "student_avg_price": round(avg_price, 2),
                "b2c_sales_revenue": round(row["b2c_sales_revenue"], 2),
                "b2c_sales_count": int(row["b2c_sales_count"]),
                "course_ticket_share": round(row["course_ticket_share"], 2),
                "course_total_income": round(course_income, 2),
            }
        )
    course_rows.sort(key=lambda r: (-r["b2b_total_revenue"], -r["student_gross_sales"], r["course_name"].lower()))

    b2b_pdf_plus_scan_tot = b2b_pdf_rev + b2b_pdf_scan_rev
    b2b_total = b2b_ticket_rev + b2b_pdf_plus_scan_tot + b2b_scan_only_rev
    b2b_today = b2b_ticket_today + b2b_pdf_today + b2b_pdf_scan_today + b2b_scan_only_today

    system_total = b2b_total + online_rev
    system_today = b2b_today + online_today
    course_total_income = ctrl_gross - b2b_total

    online_exam_rows = sorted(
        [
            {
                "exam_id": eb["exam_id"],
                "exam_title": eb["exam_title"],
                "participants_count": int(eb["participants_count"]),
                "unit_price": round(
                    (eb["revenue"] / eb["participants_count"])
                    if eb["participants_count"] > 0
                    else eb["unit_price"],
                    2,
                ),
                "revenue": round(eb["revenue"], 2),
            }
            for eb in online_by_exam.values()
        ],
        key=lambda x: (-x["revenue"], -x["exam_id"]),
    )

    return {
        "total_wallet_balance": round(total_wallet, 2),
        "total_revenue": round(system_total + course_total_income, 2),
        "revenue_today": round(ctrl_today_income, 2),
        "tickets_sold_total": ctrl_sales_cnt,
        "pending_orders": pending_orders,
        "platform_revenue": round(system_total, 2),
        "course_revenue": round(course_total_income, 2),
        "system_total_revenue": round(system_total, 2),
        "system_today_revenue": round(system_today, 2),
        "b2b": {
            "total_revenue": round(b2b_total, 2),
            "today_revenue": round(b2b_today, 2),
            "ticket_revenue": round(b2b_ticket_rev, 2),
            "ticket_count": b2b_ticket_cnt,
            "pdf_revenue": round(b2b_pdf_rev, 2),
            "pdf_orders_count": b2b_pdf_cnt,
            "pdf_scan_revenue": round(b2b_pdf_scan_rev, 2),
            "pdf_scan_sheets": b2b_pdf_scan_sheets,
            "pdf_plus_scan_total": round(b2b_pdf_plus_scan_tot, 2),
            "scan_only_revenue": round(b2b_scan_only_rev, 2),
            "scan_only_sheets": b2b_scan_only_sheets,
        },
        "online": {
            "total_revenue": round(online_rev, 2),
            "today_revenue": round(online_today, 2),
            "participants_count": online_cnt,
            "exams": online_exam_rows,
        },
        "course_control": {
            "student_gross_sales": round(ctrl_gross, 2),
            "course_total_income": round(course_total_income, 2),
            "today_course_income": round(ctrl_today_income, 2),
            "sales_count": ctrl_sales_cnt,
            "b2c_sales_revenue": round(b2c_rev, 2),
            "b2c_sales_count": b2c_cnt,
            "ticket_course_share": round(ctrl_course_share, 2),
        },
        "courses": course_rows,
    }
