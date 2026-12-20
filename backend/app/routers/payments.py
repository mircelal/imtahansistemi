"""Online ödəniş API — top-up, public checkout, webhook, mock, admin settings."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import ensure_course_write, get_current_user, require_admin
from app.models.entities import Course, Exam, ExamTicket, PaymentIntent, TicketOrder, TicketOrderStatus, User, UserRole
from app.payments.registry import get_active_driver, get_driver, list_driver_names
from app.payments.settings_store import (
    epoint_is_configured,
    get_active_driver_name,
    get_enabled_drivers,
    get_epoint_admin_view,
    get_kapital_admin_view,
    get_payment_config,
    get_payriff_admin_view,
    is_wallet_payments_enabled,
    kapital_is_configured,
    payriff_is_configured,
    save_payment_settings,
)
from app.schemas.payments import (
    CheckoutResponse,
    EpointCredentialsOut,
    KapitalCredentialsOut,
    PaymentIntentOut,
    PayriffCredentialsOut,
    PaymentSettingsOut,
    PaymentSettingsUpdate,
    ProviderStatus,
    PublicTicketCheckoutCreate,
    StudentTicketCheckoutCreate,
    WalletTopupCreate,
    WebPayLinkOut,
)
from app.schemas.tickets import ExamTicketOut
from app.services.course_wallet import amount_to_cents, credit_ticket_sale
from app.services.payment_fulfillment import fulfill_intent, mark_intent_failed
from app.services.public_app_url import resolve_public_app_base
from app.services.ticket_helpers import (
    confirmed_count_for_ticket,
    enrich_ticket,
    ensure_platform_seat_quota,
)
from app.services.session_courses import course_list_price
from app.services.ticket_split import apply_split_snapshot

router = APIRouter(tags=["payments"])


def _app_base(request: Request) -> str:
    return resolve_public_app_base(request)


def _default_return(request: Request, path: str = "/") -> str:
    return f"{_app_base(request)}{path}"


PROVIDER_LABELS = {
    "offline": "Offline (kassa)",
    "mock": "Mock (test)",
    "payriff": "Payriff",
    "epoint": "ePoint",
    "kapital": "Kapital Bank",
}


def _provider_configured(name: str) -> bool:
    if name == "payriff":
        return payriff_is_configured()
    if name == "epoint":
        return epoint_is_configured()
    if name == "kapital":
        return kapital_is_configured()
    if name in {"mock", "offline"}:
        return True
    return False


async def _confirm_free_ticket_checkout(
    db: AsyncSession,
    *,
    ticket: ExamTicket,
    order: TicketOrder,
    request: Request,
    meta: dict | None = None,
) -> CheckoutResponse:
    """0 AZN bilet — ödəniş olmadan dərhal CONFIRMED + success URL."""
    now = datetime.utcnow()
    exam = await db.get(Exam, ticket.exam_id) if ticket.exam_id else None
    from app.services.exam_participation import guard_student_exam_participation

    await guard_student_exam_participation(
        db,
        student_id=order.student_id,
        exam_id=ticket.exam_id,
        ticket_id=ticket.id,
    )
    order.status = TicketOrderStatus.CONFIRMED
    order.payment_method = order.payment_method or "free"
    db.add(order)
    await db.flush()
    split = apply_split_snapshot(
        order, ticket, exam, list_price=await course_list_price(db, exam, ticket.course_id)
    )
    if ticket.course_id is not None and split.course_amount:
        await credit_ticket_sale(
            db,
            course_id=ticket.course_id,
            order_id=order.id,
            amount_cents=amount_to_cents(split.course_amount),
            created_by=None,
            note=f"Pulsuz bilet: {ticket.title} × {order.quantity}",
        )
    intent = PaymentIntent(
        public_id=str(uuid4()),
        purpose="ticket_order",
        amount_cents=0,
        currency=ticket.currency or "AZN",
        status="paid",
        driver="free",
        course_id=ticket.course_id,
        ticket_order_id=order.id,
        buyer_email=order.buyer_email,
        meta=meta or {"ticket_id": ticket.id, "quantity": order.quantity, "free": True},
        paid_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(intent)
    await db.flush()
    order.payment_intent_id = intent.id
    success = f"{_app_base(request)}/biletle/{ticket.id}?paid=1&intent={intent.public_id}"
    intent.checkout_url = success
    try:
        from app.services.notify import enqueue_ticket_confirmed

        enqueue_ticket_confirmed(order.id)
    except Exception:  # noqa: BLE001
        pass
    await db.commit()
    await db.refresh(intent)
    return CheckoutResponse(
        intent=PaymentIntentOut.model_validate(intent),
        checkout_url=success,
        driver="free",
    )


async def _start_checkout(
    db: AsyncSession,
    intent: PaymentIntent,
    *,
    return_url: str,
    cancel_url: str,
) -> CheckoutResponse:
    driver = await get_active_driver(db)
    if driver.name == "offline":
        raise HTTPException(
            status_code=400,
            detail="Offline rejimdə online ödəniş yoxdur. Kassada təsdiqləyin və ya admin-də driver seçin.",
        )
    session = await driver.create_checkout(intent, return_url=return_url, cancel_url=cancel_url)
    intent.driver = driver.name
    intent.external_id = session.external_id
    intent.checkout_url = session.checkout_url
    intent.status = "redirected"
    intent.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(intent)
    return CheckoutResponse(
        intent=PaymentIntentOut.model_validate(intent),
        checkout_url=session.checkout_url,
        driver=driver.name,
    )


@router.post("/api/payments/wallet-topup", response_model=CheckoutResponse)
async def wallet_topup(
    payload: WalletTopupCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_course_write(payload.course_id, user, db)
    amount_cents = amount_to_cents(payload.amount)
    if amount_cents < 100:
        raise HTTPException(status_code=400, detail="Minimum 1.00 AZN")
    intent = PaymentIntent(
        public_id=str(uuid4()),
        purpose="wallet_topup",
        amount_cents=amount_cents,
        currency="AZN",
        status="pending",
        driver=await get_active_driver_name(db),
        course_id=payload.course_id,
        buyer_email=user.email,
        meta={"created_by": user.id},
        created_at=datetime.utcnow(),
    )
    db.add(intent)
    await db.flush()
    cid = payload.course_id
    return_url = payload.return_url or _default_return(request, f"/courses/{cid}?tab=finance&topup=ok")
    cancel_url = payload.cancel_url or _default_return(request, f"/courses/{cid}?tab=finance&topup=cancel")
    return await _start_checkout(db, intent, return_url=return_url, cancel_url=cancel_url)


async def _reject_inactive_course(db: AsyncSession, course_id: int | None) -> None:
    if course_id is None:
        return
    course = await db.get(Course, course_id)
    if course is None or not course.is_active:
        raise HTTPException(status_code=400, detail="Bu kurs hazırda aktiv deyil")


@router.get("/api/public/tickets/{ticket_id}", response_model=ExamTicketOut)
async def public_get_ticket(ticket_id: int, db: AsyncSession = Depends(get_db)):
    ticket = await db.get(ExamTicket, ticket_id)
    if ticket is None or not ticket.is_active:
        raise HTTPException(status_code=404, detail="Bilet tapılmadı")
    await _reject_inactive_course(db, ticket.course_id)
    now = datetime.utcnow()
    if ticket.starts_at and ticket.starts_at > now:
        raise HTTPException(status_code=400, detail="Bilet hələ satışda deyil")
    if ticket.ends_at and ticket.ends_at < now:
        raise HTTPException(status_code=400, detail="Bilet satış müddəti bitib")
    return await enrich_ticket(db, ticket)


@router.post("/api/public/tickets/{ticket_id}/checkout", response_model=CheckoutResponse)
async def public_ticket_checkout(
    ticket_id: int,
    payload: PublicTicketCheckoutCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    ticket = await db.get(ExamTicket, ticket_id)
    if ticket is None or not ticket.is_active:
        raise HTTPException(status_code=404, detail="Bilet tapılmadı")
    await _reject_inactive_course(db, ticket.course_id)
    now = datetime.utcnow()
    if ticket.starts_at and ticket.starts_at > now:
        raise HTTPException(status_code=400, detail="Bilet hələ satışda deyil")
    if ticket.ends_at and ticket.ends_at < now:
        raise HTTPException(status_code=400, detail="Bilet satış müddəti bitib")
    if ticket.quota is not None:
        used = await confirmed_count_for_ticket(db, ticket_id)
        if used + payload.quantity > ticket.quota:
            raise HTTPException(status_code=400, detail="Kontingent kifayət etmir")
    exam = await db.get(Exam, ticket.exam_id) if ticket.exam_id else None
    if exam and exam.course_id is None and exam.seat_quota is not None:
        try:
            await ensure_platform_seat_quota(db, exam, payload.quantity)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    line_cents = amount_to_cents(float(ticket.price_amount) * payload.quantity)
    order = TicketOrder(
        ticket_id=ticket_id,
        buyer_name=payload.buyer_name.strip(),
        buyer_email=str(payload.buyer_email),
        buyer_phone=payload.buyer_phone,
        quantity=payload.quantity,
        status=TicketOrderStatus.PENDING,
        notes=payload.notes,
        payment_method="online" if line_cents > 0 else "free",
        created_at=datetime.utcnow(),
    )
    if line_cents <= 0:
        return await _confirm_free_ticket_checkout(
            db,
            ticket=ticket,
            order=order,
            request=request,
            meta={"ticket_id": ticket_id, "quantity": payload.quantity, "free": True, "channel": "public"},
        )
    db.add(order)
    await db.flush()

    intent = PaymentIntent(
        public_id=str(uuid4()),
        purpose="ticket_order",
        amount_cents=line_cents,
        currency=ticket.currency or "AZN",
        status="pending",
        driver=await get_active_driver_name(db),
        course_id=ticket.course_id,
        ticket_order_id=order.id,
        buyer_email=str(payload.buyer_email),
        meta={"ticket_id": ticket_id, "quantity": payload.quantity},
        created_at=datetime.utcnow(),
    )
    db.add(intent)
    await db.flush()
    order.payment_intent_id = intent.id

    return_url = payload.return_url or _default_return(
        request, f"/biletle/{ticket_id}?paid=1&intent={intent.public_id}"
    )
    cancel_url = payload.cancel_url or _default_return(
        request, f"/biletle/{ticket_id}?paid=0&intent={intent.public_id}"
    )
    return await _start_checkout(db, intent, return_url=return_url, cancel_url=cancel_url)


@router.get("/api/payments/intents/{public_id}", response_model=PaymentIntentOut)
async def get_intent(public_id: str, db: AsyncSession = Depends(get_db)):
    intent = await db.scalar(select(PaymentIntent).where(PaymentIntent.public_id == public_id))
    if intent is None:
        raise HTTPException(status_code=404, detail="Intent tapılmadı")
    return PaymentIntentOut.model_validate(intent)


@router.post("/api/payments/webhook/{driver_name}")
async def payment_webhook(
    driver_name: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    driver = get_driver(driver_name)
    event = await driver.parse_webhook(request)
    if not event.external_id:
        raise HTTPException(status_code=400, detail="external_id yoxdur")
    intent = await db.scalar(
        select(PaymentIntent).where(
            PaymentIntent.driver == driver.name,
            PaymentIntent.external_id == event.external_id,
        )
    )
    # ePoint order_id = intent.public_id fallback
    if intent is None and driver.name == "epoint":
        raw = event.raw or {}
        order_id = str(raw.get("order_id") or "")
        if order_id:
            intent = await db.scalar(select(PaymentIntent).where(PaymentIntent.public_id == order_id))
    if intent is None:
        raise HTTPException(status_code=404, detail="Intent tapılmadı")
    if event.status == "paid":
        try:
            await fulfill_intent(db, intent)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    else:
        await mark_intent_failed(intent, event.status if event.status in {"failed", "cancelled"} else "failed")
    await db.commit()
    return {"ok": True, "status": intent.status, "public_id": intent.public_id}


@router.post("/api/payments/mock/complete/{public_id}", response_model=PaymentIntentOut)
async def mock_complete(public_id: str, db: AsyncSession = Depends(get_db)):
    active = await get_active_driver_name(db)
    if active != "mock":
        raise HTTPException(status_code=400, detail="Yalnız mock driver aktiv ikən işləyir")
    intent = await db.scalar(select(PaymentIntent).where(PaymentIntent.public_id == public_id))
    if intent is None:
        raise HTTPException(status_code=404, detail="Intent tapılmadı")
    if intent.driver != "mock":
        raise HTTPException(status_code=400, detail="Bu intent mock deyil")
    try:
        await fulfill_intent(db, intent)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await db.commit()
    await db.refresh(intent)
    return PaymentIntentOut.model_validate(intent)


@router.get("/api/admin/payments/manual-review", response_model=list[PaymentIntentOut])
async def list_payment_manual_review(
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
):
    """PSP pul tutub bilet verilməyən intent-lər — avtomatik refund yoxdur."""
    rows = (
        await db.scalars(
            select(PaymentIntent)
            .where(PaymentIntent.status == "needs_manual_review")
            .order_by(PaymentIntent.id.desc())
            .limit(limit)
        )
    ).all()
    return [PaymentIntentOut.model_validate(r) for r in rows]


@router.get("/api/admin/settings/payments", response_model=PaymentSettingsOut)
async def get_payment_settings_admin(
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    enabled = await get_enabled_drivers(db)
    drivers = list_driver_names()
    providers = [
        ProviderStatus(
            id=name,
            label=PROVIDER_LABELS.get(name, name),
            configured=_provider_configured(name),
            enabled=name in enabled,
        )
        for name in drivers
    ]
    payriff_view = await get_payriff_admin_view(db)
    epoint_view = await get_epoint_admin_view(db)
    kapital_view = await get_kapital_admin_view(db)
    try:
        web_base = resolve_public_app_base()
    except HTTPException:
        web_base = None
    return PaymentSettingsOut(
        active_driver=await get_active_driver_name(db),
        drivers=drivers,
        enabled_drivers=enabled,
        providers=providers,
        config=await get_payment_config(db),
        wallet_enabled=await is_wallet_payments_enabled(db),
        payriff_configured=_provider_configured("payriff"),
        payriff=PayriffCredentialsOut(**payriff_view),
        epoint_configured=_provider_configured("epoint"),
        epoint=EpointCredentialsOut(**epoint_view),
        kapital_configured=_provider_configured("kapital"),
        kapital=KapitalCredentialsOut(**kapital_view),
        mock_available=True,
        web_checkout_base=web_base,
    )


@router.put("/api/admin/settings/payments", response_model=PaymentSettingsOut)
async def put_payment_settings_admin(
    payload: PaymentSettingsUpdate,
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        await save_payment_settings(
            db,
            active_driver=payload.active_driver,
            config=payload.config,
            wallet_enabled=payload.wallet_enabled,
            enabled_drivers=[payload.active_driver],
            payriff_merchant_id=payload.payriff_merchant_id,
            payriff_secret_key=payload.payriff_secret_key,
            payriff_api_base=payload.payriff_api_base,
            epoint_public_key=payload.epoint_public_key,
            epoint_private_key=payload.epoint_private_key,
            kapital_username=payload.kapital_username,
            kapital_password=payload.kapital_password,
            kapital_test_mode=payload.kapital_test_mode,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await db.commit()
    return await get_payment_settings_admin(user, db)


@router.get("/api/student/tickets/{ticket_id}/pay-link", response_model=WebPayLinkOut)
async def student_web_pay_link(
    ticket_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Mobil/app: ödənişi brauzerdə sayta yönləndir (IAP / Apple-Google faiz yox)."""
    if user.role != UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Yalnız şagirdlər üçün")
    ticket = await db.get(ExamTicket, ticket_id)
    if ticket is None or not ticket.is_active:
        raise HTTPException(status_code=404, detail="Bilet tapılmadı")
    now = datetime.utcnow()
    if ticket.starts_at and ticket.starts_at > now:
        raise HTTPException(status_code=400, detail="Bilet hələ satışda deyil")
    if ticket.ends_at and ticket.ends_at < now:
        raise HTTPException(status_code=400, detail="Bilet satış müddəti bitib")
    base = _app_base(request)
    return WebPayLinkOut(checkout_url=f"{base}/biletle/{ticket_id}", ticket_id=ticket_id)


@router.post("/api/student/tickets/{ticket_id}/checkout", response_model=CheckoutResponse)
async def student_ticket_checkout(
    ticket_id: int,
    request: Request,
    payload: StudentTicketCheckoutCreate = StudentTicketCheckoutCreate(),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    """Authenticated student checkout — yalnız HTTPS sayt return URL (deep-link yox)."""
    if user.role != UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Yalnız şagirdlər üçün")
    if user.linked_student_id is None:
        raise HTTPException(status_code=400, detail="Şagird profili bağlı deyil")

    key = (idempotency_key or payload.idempotency_key or "").strip() or None
    if key:
        existing_order = await db.scalar(
            select(TicketOrder).where(TicketOrder.idempotency_key == key)
        )
        if existing_order is not None:
            intent = None
            if existing_order.payment_intent_id:
                intent = await db.get(PaymentIntent, existing_order.payment_intent_id)
            if intent and intent.checkout_url:
                return CheckoutResponse(
                    intent=PaymentIntentOut.model_validate(intent),
                    checkout_url=intent.checkout_url,
                    driver=intent.driver,
                )

    ticket = await db.get(ExamTicket, ticket_id)
    if ticket is None or not ticket.is_active:
        raise HTTPException(status_code=404, detail="Bilet tapılmadı")
    now = datetime.utcnow()
    if ticket.starts_at and ticket.starts_at > now:
        raise HTTPException(status_code=400, detail="Bilet hələ satışda deyil")
    if ticket.ends_at and ticket.ends_at < now:
        raise HTTPException(status_code=400, detail="Bilet satış müddəti bitib")
    qty = payload.quantity
    if ticket.quota is not None:
        used = await confirmed_count_for_ticket(db, ticket_id)
        if used + qty > ticket.quota:
            raise HTTPException(status_code=400, detail="Kontingent kifayət etmir")
    exam = await db.get(Exam, ticket.exam_id) if ticket.exam_id else None
    if exam and exam.course_id is None and exam.seat_quota is not None:
        try:
            await ensure_platform_seat_quota(db, exam, qty)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    line_cents = amount_to_cents(float(ticket.price_amount) * qty)
    from app.services.exam_participation import guard_student_exam_participation

    await guard_student_exam_participation(
        db,
        student_id=user.linked_student_id,
        exam_id=ticket.exam_id,
        ticket_id=ticket.id,
    )
    order = TicketOrder(
        ticket_id=ticket_id,
        buyer_name=user.full_name,
        buyer_email=user.email,
        buyer_phone=user.phone or (user.fin_code or None),
        quantity=qty,
        status=TicketOrderStatus.PENDING,
        notes=payload.notes,
        student_id=user.linked_student_id,
        payment_method="online" if line_cents > 0 else "free",
        idempotency_key=key,
        created_at=datetime.utcnow(),
    )
    if line_cents <= 0:
        return await _confirm_free_ticket_checkout(
            db,
            ticket=ticket,
            order=order,
            request=request,
            meta={
                "ticket_id": ticket_id,
                "quantity": qty,
                "user_id": user.id,
                "student_id": user.linked_student_id,
                "channel": "web",
                "free": True,
            },
        )
    db.add(order)
    await db.flush()

    intent = PaymentIntent(
        public_id=str(uuid4()),
        purpose="ticket_order",
        amount_cents=line_cents,
        currency=ticket.currency or "AZN",
        status="pending",
        driver=await get_active_driver_name(db),
        course_id=ticket.course_id,
        ticket_order_id=order.id,
        buyer_email=user.email,
        meta={
            "ticket_id": ticket_id,
            "quantity": qty,
            "user_id": user.id,
            "student_id": user.linked_student_id,
            "channel": "web",
        },
        created_at=datetime.utcnow(),
    )
    db.add(intent)
    await db.flush()
    order.payment_intent_id = intent.id

    # Always HTTPS web return — never mobile deep-link (Apple/Google IAP bypass)
    base = _app_base(request)
    default_return = f"{base}/biletle/{ticket_id}?paid=1&intent={intent.public_id}"
    default_cancel = f"{base}/biletle/{ticket_id}?paid=0&intent={intent.public_id}"
    return_url = payload.return_url or default_return
    cancel_url = payload.cancel_url or default_cancel
    if not return_url.startswith("https://") and not return_url.startswith("http://"):
        return_url, cancel_url = default_return, default_cancel
    elif "intent=" not in return_url:
        rsep = "&" if "?" in return_url else "?"
        csep = "&" if "?" in cancel_url else "?"
        return_url = f"{return_url}{rsep}intent={intent.public_id}"
        cancel_url = f"{cancel_url}{csep}intent={intent.public_id}"
    return await _start_checkout(db, intent, return_url=return_url, cancel_url=cancel_url)


@router.post("/api/payments/intents/{public_id}/sync", response_model=PaymentIntentOut)
async def sync_payment_intent(public_id: str, db: AsyncSession = Depends(get_db)):
    """Return səhifəsindən PSP statusunu yoxla və lazım olsa fulfill et."""
    intent = await db.scalar(select(PaymentIntent).where(PaymentIntent.public_id == public_id))
    if intent is None:
        raise HTTPException(status_code=404, detail="Intent tapılmadı")
    if intent.status in {"paid", "needs_manual_review"}:
        return PaymentIntentOut.model_validate(intent)
    if not intent.external_id or intent.driver in {"offline", "mock"}:
        return PaymentIntentOut.model_validate(intent)
    driver = get_driver(intent.driver)
    status = await driver.fetch_status(intent.external_id)
    if status.status == "paid":
        try:
            await fulfill_intent(db, intent)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        await db.commit()
        await db.refresh(intent)
    elif status.status in {"failed", "cancelled"}:
        await mark_intent_failed(intent, status.status)
        await db.commit()
        await db.refresh(intent)
    return PaymentIntentOut.model_validate(intent)
