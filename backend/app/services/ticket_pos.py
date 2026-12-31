"""FIN-based in-person ticket POS and public course-pickup helpers."""

from __future__ import annotations

import secrets
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.student_course import students_of
from app.models.entities import (
    Course,
    Exam,
    ExamTicket,
    RefreshToken,
    Student,
    TicketOrder,
    TicketOrderStatus,
    User,
    UserRole,
)
from app.schemas.tickets import KassaExamOut, SellingCourseOut, StudentFinLookupOut
from app.security import hash_password, verify_password
from app.services.course_wallet import amount_to_cents, credit_ticket_sale
from app.services.datetime_utils import as_utc_aware
from app.services.fin_identity import normalize_fin, synthetic_email_for_fin
from app.services.student_codes import allocate_course_student_number, allocate_work_number
from app.services.ticket_helpers import (
    confirmed_count_for_ticket,
    ensure_platform_seat_quota,
    exam_has_ended,  # noqa: F401 — re-export (tests)
    exam_scope,
    platform_exam_confirmed_total,
    platform_exam_confirmed_totals,
)
from app.services.session_courses import course_list_price, course_may_sell_exam
from app.services.ticket_split import (
    apply_complimentary_snapshot,
    apply_split_snapshot,
    assert_price_floor,
    exam_list_price,
)

TICKET_STAFF_ROLES = frozenset({UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR})
IN_PERSON_PAYMENT_METHOD = "in_person"
FREE_PAYMENT_METHOD = "free"


def require_ticket_staff(user: User) -> None:
    if user.role not in TICKET_STAFF_ROLES:
        raise HTTPException(status_code=403, detail="Forbidden")


def ticket_on_sale(ticket: ExamTicket, *, now: datetime, confirmed_count: int) -> bool:
    if not ticket.is_active:
        return False
    if ticket.starts_at and ticket.starts_at > now:
        return False
    if ticket.ends_at and ticket.ends_at < now:
        return False
    if ticket.quota is not None and confirmed_count >= ticket.quota:
        return False
    return True


def assert_exam_sellable_for_course(
    exam: Exam | None,
    course_id: int,
    *,
    now: datetime | None = None,
) -> Exam:
    if exam is None:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")
    now = now or datetime.utcnow()
    if not exam.is_active:
        raise HTTPException(status_code=400, detail="İmtahan aktiv deyil")
    if exam_has_ended(exam, now=now):
        raise HTTPException(status_code=400, detail="İmtahan bitib")
    if exam.course_id is None:
        if not exam.resale_enabled:
            raise HTTPException(
                status_code=400,
                detail="Bu ümumi imtahan üçün kurs bilet satışı aktiv deyil",
            )
        return exam
    if exam.course_id != course_id:
        raise HTTPException(status_code=400, detail="İmtahan seçilmiş kursa aid deyil")
    return exam


def _pick_course_exam_ticket(tickets: list[ExamTicket]) -> ExamTicket | None:
    if not tickets:
        return None
    active = [t for t in tickets if t.is_active]
    pool = active or tickets
    return max(pool, key=lambda t: t.id)


async def find_course_exam_ticket(
    db: AsyncSession, course_id: int, exam_id: int
) -> ExamTicket | None:
    rows = list(
        (
            await db.scalars(
                select(ExamTicket).where(
                    ExamTicket.course_id == course_id,
                    ExamTicket.exam_id == exam_id,
                )
            )
        ).all()
    )
    return _pick_course_exam_ticket(rows)


def _kassa_ticket_quota(exam: Exam) -> int | None:
    if exam.course_id is not None:
        return exam.seat_quota
    return None


def _reopen_ticket_for_kassa(ticket: ExamTicket, exam: Exam, *, now: datetime) -> None:
    ticket.is_active = True
    if ticket.starts_at and ticket.starts_at > now:
        ticket.starts_at = None
    if ticket.ends_at and ticket.ends_at < now:
        ticket.ends_at = None


async def _sync_b2c_listing_from_ticket(
    db: AsyncSession, *, course_id: int, exam: Exam, ticket: ExamTicket
) -> None:
    """Kassada bilet qiyməti təyin ediləndə B2C vitrinini (CourseExamListing) eyni qiymətlə yeniləyir."""
    if (
        not bool(getattr(exam, "b2c_sale_published", False))
        or getattr(exam, "session_id", None) is None
        or getattr(exam, "grade_level", None) is None
    ):
        return
    from app.models.entities import CourseExamListing
    from app.services.course_exam_listings import (
        catalog_for_exam,
        exam_offered_to_course,
        exam_type_slug_for,
        get_listing_for_course_exam,
    )

    if not await exam_offered_to_course(db, exam, int(course_id)):
        return
    price = round(max(0.0, float(ticket.price_amount or 0)), 2)
    cur = (ticket.currency or exam.list_price_currency or "AZN")[:8]
    now = datetime.utcnow()
    listing = await get_listing_for_course_exam(db, course_id=int(course_id), exam_id=int(exam.id))
    if listing is not None:
        listing.default_price_amount = price
        listing.currency = cur
        listing.is_active = True
        listing.updated_at = now
    else:
        cat = await catalog_for_exam(db, int(exam.id))
        db.add(
            CourseExamListing(
                course_id=int(course_id),
                exam_id=int(exam.id),
                catalog_item_id=int(cat.id) if cat is not None else None,
                session_id=int(exam.session_id),
                exam_type_slug=exam_type_slug_for(exam),
                default_price_amount=price,
                currency=cur,
                is_active=True,
                created_by_id=None,
                created_at=now,
                updated_at=now,
            )
        )
    await db.flush()


async def ensure_course_ticket_for_exam(
    db: AsyncSession,
    *,
    course_id: int,
    exam_id: int,
    price_amount: float | None = None,
    allow_below_floor: bool = False,
) -> ExamTicket:
    exam = await db.get(Exam, exam_id)
    exam = assert_exam_sellable_for_course(exam, course_id)
    if not await course_may_sell_exam(db, exam, course_id):
        raise HTTPException(status_code=400, detail="Bu sessiya kursunuza satış üçün verilməyib")
    list_p = await course_list_price(db, exam, course_id)
    now = datetime.utcnow()
    ticket = await find_course_exam_ticket(db, course_id, exam.id)
    if ticket is None:
        retail = list_p if price_amount is None else float(price_amount)
        assert_price_floor(retail, exam, allow_below=allow_below_floor, list_price=list_p)
        ticket = ExamTicket(
            course_id=course_id,
            exam_id=exam.id,
            title=f"{exam.title} — bilet",
            price_amount=retail,
            currency=exam.list_price_currency or "AZN",
            quota=_kassa_ticket_quota(exam),
            is_active=True,
        )
        db.add(ticket)
        await db.flush()
        await _sync_b2c_listing_from_ticket(db, course_id=course_id, exam=exam, ticket=ticket)
        return ticket

    _reopen_ticket_for_kassa(ticket, exam, now=now)
    if price_amount is not None:
        assert_price_floor(float(price_amount), exam, allow_below=allow_below_floor, list_price=list_p)
        ticket.price_amount = float(price_amount)
    else:
        assert_price_floor(
            float(ticket.price_amount or 0), exam, allow_below=allow_below_floor, list_price=list_p
        )
    await db.flush()
    await _sync_b2c_listing_from_ticket(db, course_id=course_id, exam=exam, ticket=ticket)
    return ticket


async def list_kassa_exams(db: AsyncSession, course_id: int) -> list[KassaExamOut]:
    now = datetime.utcnow()
    not_ended = or_(Exam.ends_at.is_(None), Exam.ends_at >= now)
    platform = list(
        (
            await db.scalars(
                select(Exam)
                .where(
                    Exam.course_id.is_(None),
                    Exam.resale_enabled.is_(True),
                    Exam.is_active.is_(True),
                    not_ended,
                )
                .order_by(Exam.scheduled_at.asc().nullslast(), Exam.id.desc())
            )
        ).all()
    )
    own = list(
        (
            await db.scalars(
                select(Exam)
                .where(
                    Exam.course_id == course_id,
                    Exam.is_active.is_(True),
                    not_ended,
                )
                .order_by(Exam.scheduled_at.asc().nullslast(), Exam.id.desc())
            )
        ).all()
    )
    tickets = list(
        (
            await db.scalars(
                select(ExamTicket).where(
                    ExamTicket.course_id == course_id,
                    ExamTicket.exam_id.is_not(None),
                )
            )
        ).all()
    )
    by_exam: dict[int, ExamTicket] = {}
    for t in tickets:
        if t.exam_id is None:
            continue
        prev = by_exam.get(t.exam_id)
        picked = _pick_course_exam_ticket([prev, t] if prev is not None else [t])
        if picked is not None:
            by_exam[t.exam_id] = picked

    platform_relevant: list[Exam] = []
    for e in platform:
        if not await course_may_sell_exam(db, e, course_id):
            continue
        if await course_list_price(db, e, course_id) > 0 or e.id in by_exam:
            platform_relevant.append(e)
    own_relevant = [e for e in own if exam_list_price(e) > 0 or e.id in by_exam]
    exams = platform_relevant + own_relevant
    seat_ids = [e.id for e in exams if e.seat_quota is not None and by_exam.get(e.id) is None]
    confirmed_by_exam = await platform_exam_confirmed_totals(db, seat_ids)
    out: list[KassaExamOut] = []
    for exam in exams:
        ticket = by_exam.get(exam.id)
        remaining: int | None = None
        if ticket is not None and ticket.quota is not None:
            confirmed = await confirmed_count_for_ticket(db, ticket.id)
            remaining = max(0, ticket.quota - confirmed)
        elif exam.seat_quota is not None:
            total = int(confirmed_by_exam.get(exam.id, 0))
            remaining = max(0, exam.seat_quota - total)
        list_p = await course_list_price(db, exam, course_id)
        currency = (ticket.currency if ticket else None) or exam.list_price_currency or "AZN"
        retail = float(ticket.price_amount) if ticket is not None else list_p
        out.append(
            KassaExamOut(
                exam_id=exam.id,
                title=exam.title,
                grade_level=getattr(exam, "grade_level", None),
                language_section=getattr(exam, "language_section", None),
                exam_category=getattr(exam, "exam_category", None),
                scheduled_at=as_utc_aware(exam.scheduled_at),
                ends_at=as_utc_aware(exam.ends_at),
                city=exam.city,
                venue=exam.venue,
                event_starts_at=as_utc_aware(getattr(ticket, "event_starts_at", None)) if ticket else None,
                event_venue=getattr(ticket, "event_venue", None) if ticket else None,
                event_city=getattr(ticket, "event_city", None) if ticket else None,
                scope=exam_scope(exam) or "course",
                list_price_amount=list_p,
                list_price_currency=exam.list_price_currency or "AZN",
                retail_price_amount=retail,
                currency=currency,
                remaining_quota=remaining,
                ticket_id=ticket.id if ticket else None,
                checkout_url=f"/biletle/{ticket.id}" if ticket else None,
                can_sell=remaining is None or remaining > 0,
            )
        )
    return out


def build_lookup_out(
    fin: str,
    account: User | None,
    student: Student | None,
    course: Course | None,
) -> StudentFinLookupOut:
    if account is None:
        return StudentFinLookupOut(found=False, fin_code=fin)
    return StudentFinLookupOut(
        found=True,
        fin_code=fin,
        user_id=account.id,
        student_id=student.id if student else None,
        full_name=(student.full_name if student else None) or account.full_name,
        phone=account.phone,
        email=None if account.email.endswith("@fin.local") else account.email,
        student_number=student.student_number if student else None,
        course_id=course.id if course else None,
        course_name=course.name if course else None,
        grade_level=student.grade_level if student else None,
        language_section=student.language_section if student else None,
        foreign_language=student.foreign_language if student else None,
    )


async def lookup_student_by_fin(db: AsyncSession, raw_fin: str) -> StudentFinLookupOut:
    try:
        fin = normalize_fin(raw_fin)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    account = await db.scalar(
        select(User).where(func.upper(User.fin_code) == fin, User.deleted_at.is_(None))
    )
    student = None
    course = None
    if account is not None and account.linked_student_id is not None:
        student = await db.get(Student, account.linked_student_id)
    return build_lookup_out(fin, account, student, course)


async def _assert_no_duplicate_sale(
    db: AsyncSession,
    *,
    ticket: ExamTicket,
    student_id: int,
) -> None:
    statuses = (TicketOrderStatus.PENDING, TicketOrderStatus.CONFIRMED)
    if ticket.exam_id is not None:
        ticket_ids = (
            await db.scalars(select(ExamTicket.id).where(ExamTicket.exam_id == ticket.exam_id))
        ).all()
        if not ticket_ids:
            return
        existing = await db.scalar(
            select(TicketOrder.id).where(
                TicketOrder.ticket_id.in_(list(ticket_ids)),
                TicketOrder.student_id == student_id,
                TicketOrder.status.in_(statuses),
            )
        )
    else:
        existing = await db.scalar(
            select(TicketOrder.id).where(
                TicketOrder.ticket_id == ticket.id,
                TicketOrder.student_id == student_id,
                TicketOrder.status.in_(statuses),
            )
        )
    if existing is not None:
        raise HTTPException(
            status_code=400,
            detail="Bu FIN üçün bu imtahana artıq bilet sifarişi var",
        )


async def ensure_app_password(db: AsyncSession, account: User, student: Student) -> None:
    """Kassada açılıb tətbiqə heç girilməmiş hesabın şifrəsi = iş nömrəsi (giriş biletində yazılır).

    Şagird bir dəfə də giribsə (refresh token varsa) öz şifrəsinə toxunulmur.
    """
    code = (student.student_number or "").strip()
    if account.role != UserRole.STUDENT or not code:
        return
    if await db.scalar(select(RefreshToken.id).where(RefreshToken.user_id == account.id).limit(1)) is not None:
        return
    if not verify_password(code, account.password_hash):
        account.password_hash = hash_password(code)


async def _new_student_code(db: AsyncSession, course_id: int, preferred: str | None) -> str:
    """Əl ilə kod yazılıbsa köhnə (kurs daxili 6 rəqəm) qayda, yoxsa ömürlük iş nömrəsi."""
    if preferred and preferred.strip():
        return await allocate_course_student_number(db, course_id, preferred)
    return await allocate_work_number(db)


async def _student_in_course_by_number(
    db: AsyncSession, course_id: int, student_number: str | None
) -> Student | None:
    raw = (student_number or "").strip()
    if not raw:
        return None
    return await db.scalar(
        select(Student).where(students_of(course_id), Student.student_number == raw)
    )


def _stamp_student_profile(
    student: Student,
    *,
    grade_level: int | None,
    language_section: str | None,
    foreign_language: str | None,
) -> None:
    if grade_level is not None:
        student.grade_level = grade_level
    if language_section:
        student.language_section = language_section
    if foreign_language:
        student.foreign_language = foreign_language


async def ensure_student_for_fin_sale(
    db: AsyncSession,
    *,
    ticket: ExamTicket,
    fin: str,
    full_name: str | None,
    buyer_phone: str | None,
    buyer_email: str | None,
    student_number: str | None,
    grade_level: int | None = None,
    language_section: str | None = None,
    foreign_language: str | None = None,
) -> tuple[Student, User]:
    account = await db.scalar(
        select(User).where(func.upper(User.fin_code) == fin, User.deleted_at.is_(None))
    )
    if account is not None:
        student = None
        if account.linked_student_id is not None:
            student = await db.get(Student, account.linked_student_id)
        if student is None:
            existing = await _student_in_course_by_number(db, ticket.course_id, student_number)
            if existing is not None:
                holder = await db.scalar(
                    select(User.id).where(
                        User.linked_student_id == existing.id,
                        User.id != account.id,
                        User.deleted_at.is_(None),
                    )
                )
                if holder is not None:
                    raise HTTPException(status_code=400, detail="Bu şagird kodu başqa hesaba bağlıdır")
                account.linked_student_id = existing.id
                typed = (full_name or "").strip()
                if typed:
                    existing.full_name = typed
                    account.full_name = typed
                _stamp_student_profile(
                    existing,
                    grade_level=grade_level,
                    language_section=language_section,
                    foreign_language=foreign_language,
                )
                return existing, account
            name = (full_name or account.full_name or "").strip()
            if not name:
                raise HTTPException(status_code=400, detail="Ad soyad tələb olunur")
            try:
                code = await _new_student_code(db, ticket.course_id, student_number)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            student = Student(
                course_id=None,
                student_number=code,
                full_name=name,
                grade_level=grade_level,
                language_section=language_section,
                foreign_language=foreign_language,
            )
            db.add(student)
            await db.flush()
            account.linked_student_id = student.id
            if not account.full_name:
                account.full_name = name
        else:
            typed = (full_name or "").strip()
            if typed:
                student.full_name = typed
                account.full_name = typed
            _stamp_student_profile(
                student,
                grade_level=grade_level,
                language_section=language_section,
                foreign_language=foreign_language,
            )
        if buyer_phone and not account.phone:
            account.phone = buyer_phone.strip() or None
        return student, account

    name = (full_name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Qeydiyyatsız şagird üçün ad soyad tələb olunur")
    existing = await _student_in_course_by_number(db, ticket.course_id, student_number)
    if existing is not None:
        linked = await db.scalar(
            select(User).where(User.linked_student_id == existing.id, User.deleted_at.is_(None))
        )
        if linked is not None:
            other_fin = (linked.fin_code or "").strip().upper()
            if other_fin and other_fin != fin:
                raise HTTPException(status_code=400, detail="Bu şagird kodu başqa FIN-ə bağlıdır")
            if not linked.fin_code:
                linked.fin_code = fin
            typed = name
            existing.full_name = typed
            linked.full_name = typed
            _stamp_student_profile(
                existing,
                grade_level=grade_level,
                language_section=language_section,
                foreign_language=foreign_language,
            )
            if buyer_phone and not linked.phone:
                linked.phone = buyer_phone.strip() or None
            return existing, linked
        email = str(buyer_email) if buyer_email else synthetic_email_for_fin(fin)
        exists_email = await db.scalar(select(User.id).where(User.email == email))
        if exists_email:
            raise HTTPException(status_code=400, detail="Bu e-poçt artıq qeydiyyatdadır")
        existing.full_name = name
        _stamp_student_profile(
            existing,
            grade_level=grade_level,
            language_section=language_section,
            foreign_language=foreign_language,
        )
        account = User(
            email=email,
            full_name=name,
            password_hash=hash_password(secrets.token_urlsafe(18)),
            role=UserRole.STUDENT,
            fin_code=fin,
            phone=(buyer_phone or "").strip() or None,
            linked_student_id=existing.id,
        )
        db.add(account)
        await db.flush()
        return existing, account
    try:
        code = await _new_student_code(db, ticket.course_id, student_number)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    student = Student(
        course_id=None,
        student_number=code,
        full_name=name,
        grade_level=grade_level,
        language_section=language_section,
        foreign_language=foreign_language,
    )
    db.add(student)
    await db.flush()
    email = str(buyer_email) if buyer_email else synthetic_email_for_fin(fin)
    exists_email = await db.scalar(select(User.id).where(User.email == email))
    if exists_email:
        raise HTTPException(status_code=400, detail="Bu e-poçt artıq qeydiyyatdadır")
    account = User(
        email=email,
        full_name=name,
        password_hash=hash_password(secrets.token_urlsafe(18)),
        role=UserRole.STUDENT,
        fin_code=fin,
        phone=(buyer_phone or "").strip() or None,
        linked_student_id=student.id,
    )
    db.add(account)
    await db.flush()
    return student, account


async def create_in_person_order(
    db: AsyncSession,
    *,
    ticket: ExamTicket,
    fin_code: str,
    full_name: str | None,
    buyer_phone: str | None,
    buyer_email: str | None,
    student_number: str | None,
    notes: str | None,
    cashier: User,
    grade_level: int | None = None,
    language_section: str | None = None,
    foreign_language: str | None = None,
    sale_exam_type: str | None = None,
    sale_block: str | None = None,
    sale_subblock: str | None = None,
    complimentary: bool = False,
) -> TicketOrder:
    try:
        fin = normalize_fin(fin_code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    now = datetime.utcnow()
    confirmed = await confirmed_count_for_ticket(db, ticket.id)
    if not ticket_on_sale(ticket, now=now, confirmed_count=confirmed):
        raise HTTPException(status_code=400, detail="Bilet satışda deyil və ya kontingent dolub")

    exam = await db.get(Exam, ticket.exam_id) if ticket.exam_id else None
    if exam and exam.course_id is None and exam.seat_quota is not None:
        try:
            await ensure_platform_seat_quota(db, exam, 1)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    student, account = await ensure_student_for_fin_sale(
        db,
        ticket=ticket,
        fin=fin,
        full_name=full_name,
        buyer_phone=buyer_phone,
        buyer_email=buyer_email,
        student_number=student_number,
        grade_level=grade_level,
        language_section=language_section,
        foreign_language=foreign_language,
    )
    await ensure_app_password(db, account, student)
    from app.services.exam_participation import guard_student_exam_participation

    await guard_student_exam_participation(
        db,
        student_id=student.id,
        exam_id=ticket.exam_id,
        ticket_id=ticket.id,
    )
    await _assert_no_duplicate_sale(db, ticket=ticket, student_id=student.id)
    if complimentary:
        from app.services.free_ticket_allowance import assert_manager_free_ticket_quota

        await assert_manager_free_ticket_quota(db, ticket.course_id, cashier)

    email = buyer_email or account.email
    order = TicketOrder(
        ticket_id=ticket.id,
        buyer_name=student.full_name,
        buyer_email=str(email),
        buyer_phone=buyer_phone or account.phone,
        quantity=1,
        status=TicketOrderStatus.CONFIRMED,
        notes=notes,
        student_id=student.id,
        payment_method=FREE_PAYMENT_METHOD if complimentary else IN_PERSON_PAYMENT_METHOD,
        cashier_name=cashier.full_name,
        cashier_user_id=cashier.id,
        created_at=now,
        language_section=language_section,
        foreign_language=foreign_language,
        sale_exam_type=sale_exam_type,
        sale_block=sale_block,
        sale_subblock=sale_subblock,
    )
    db.add(order)
    await db.flush()
    list_price = await course_list_price(db, exam, ticket.course_id)
    if complimentary:
        split = apply_complimentary_snapshot(order, ticket, exam, list_price=list_price)
    else:
        split = apply_split_snapshot(order, ticket, exam, list_price=list_price)
    await credit_ticket_sale(
        db,
        course_id=ticket.course_id,
        order_id=order.id,
        amount_cents=amount_to_cents(split.course_amount),
        created_by=cashier.id,
        note=(
            f"Ödənişsiz bilet: {ticket.title} · FIN {fin}"
            if complimentary
            else f"Kursda satış: {ticket.title} · FIN {fin}"
        ),
    )
    return order


def selling_course_out(
    course: Course,
    ticket: ExamTicket,
    exam: Exam | None,
    *,
    confirmed_count: int,
) -> SellingCourseOut:
    remaining = None if ticket.quota is None else max(0, ticket.quota - confirmed_count)
    return SellingCourseOut(
        course_id=course.id,
        course_name=course.name,
        address=course.address,
        phone=course.phone,
        email=course.email,
        map_url=course.map_url,
        ticket_id=ticket.id,
        ticket_title=ticket.title,
        price_amount=float(ticket.price_amount or 0),
        currency=ticket.currency or "AZN",
        remaining_quota=remaining,
        list_price_amount=exam_list_price(exam),
        exam_id=exam.id if exam else None,
        exam_title=exam.title if exam else None,
    )


async def list_selling_courses_for_ticket(db: AsyncSession, ticket: ExamTicket) -> list[SellingCourseOut]:
    now = datetime.utcnow()
    exam = await db.get(Exam, ticket.exam_id) if ticket.exam_id else None
    if ticket.exam_id is None:
        rows = [ticket]
    else:
        rows = list(
            (
                await db.scalars(
                    select(ExamTicket).where(
                        ExamTicket.exam_id == ticket.exam_id,
                        ExamTicket.is_active.is_(True),
                        or_(ExamTicket.starts_at.is_(None), ExamTicket.starts_at <= now),
                        or_(ExamTicket.ends_at.is_(None), ExamTicket.ends_at >= now),
                    )
                )
            ).all()
        )
    out: list[SellingCourseOut] = []
    for t in rows:
        confirmed = await confirmed_count_for_ticket(db, t.id)
        if not ticket_on_sale(t, now=now, confirmed_count=confirmed):
            continue
        course = await db.get(Course, t.course_id)
        if course is None or not course.is_active:
            continue
        out.append(selling_course_out(course, t, exam, confirmed_count=confirmed))
    out.sort(key=lambda x: (x.course_name.lower(), x.ticket_id))
    return out
