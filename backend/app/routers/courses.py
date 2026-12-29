import csv
import uuid
from datetime import datetime
from io import StringIO

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import (
    ensure_course_access,
    ensure_course_manager_or_admin,
    ensure_course_write,
    get_current_user,
    require_admin,
)
from app.models.entities import (
    AnswerSheetLayoutPreset,
    AnswerSheetStock,
    BonusReward,
    BonusRule,
    Course,
    CourseBookletEntry,
    CourseExamGrant,
    CourseOperator,
    CourseSheetAssignment,
    CourseWallet,
    Exam,
    ExamSession,
    ExamTicket,
    ExamType,
    PaymentIntent,
    ScanResult,
    ScanSession,
    ScanSessionCourse,
    Student,
    TicketOrder,
    TicketOrderStatus,
    User,
    UserRole,
    WalletTransaction,
)
from app.security import revoke_all_user_refresh_tokens
from app.services.exam_delete import purge_exams
from app.schemas.auth import UserOut
from app.schemas.courses import (
    CourseBookletEntryCreate,
    CourseBookletEntryOut,
    CourseBookletSummaryOut,
    CourseCreate,
    CourseDashboardOut,
    CourseDashboardPlatformExam,
    CourseExamGrantOut,
    CourseOperatorAttachRequest,
    CourseOperatorInviteRequest,
    CourseOperatorMemberOut,
    CourseOperatorSaleOrderItem,
    CourseOperatorSalesOverviewItem,
    CourseOut,
    CourseStaffMemberOut,
    CourseStaffPasswordReset,
    CourseStaffUpdate,
    CourseSetupOut,
    CourseSetupRequest,
    CourseSheetAssignmentCreate,
    CourseSheetAssignmentOut,
    CourseStudentResultOut,
    CourseUpdate,
    CourseWalletAdjustRequest,
    CourseWalletOut,
    CourseWalletTransactionOut,
    StudentCreate,
    StudentListPageOut,
    StudentLoginCreate,
    StudentOut,
    StudentPasswordReset,
    StudentsSummaryOut,
    StudentUpdate,
)
from app.schemas.student_portal import StudentProfileOut
from app.schemas.users_admin import UserActivityItemOut
from app.security import hash_password
from app.services.course_booklet import (
    booklet_entries_query,
    booklet_summary,
    entry_out,
    generate_student_booklet_covers_pdf,
    list_booklet_entries,
    sort_booklet_entries,
    validate_and_build_entry,
)
from app.services.course_dashboard import build_course_dashboard, list_platform_exams_for_course
from app.services.course_menu import caps_from_menu, effective_operator_menu, normalize_menu_permissions
from app.services.course_wallet import (
    adjust_wallet_balance,
    amount_to_cents,
    cents_to_amount,
    course_revenue_stats,
    ensure_course_wallet,
    estimated_sheets_remaining,
    resolve_scan_price_cents_for_course,
)
from app.services.storage import StorageService
from app.services.student_codes import allocate_course_student_number
from app.services.student_profile import build_student_profile
from app.services.students_list import StudentListParams, query_students_page, query_students_summary
from app.services.ticket_split import snapshot_or_live
from app.services.user_activity import build_user_activity_feed

router = APIRouter(prefix="/api/courses", tags=["courses"])
_settings = get_settings()
_MAX_LOGO = 2 * 1024 * 1024
_ALLOWED_LOGO = frozenset({"image/png", "image/jpeg", "image/webp"})


_ADMIN_ONLY_COURSE_CAPS = frozenset(
    {
        "can_create_own_exams",
        "can_check_answers",
        "can_design_sheets",
        "menu_permissions",
        "scan_price_cents",
        "booklet_mode",
        "booklet_unit_price",
    }
)


def _course_out(row: Course, *, operator_menu_permissions: list[str] | None = None) -> CourseOut:
    eff_menu = (
        effective_operator_menu(getattr(row, "menu_permissions", None), operator_menu_permissions)
        if operator_menu_permissions is not None
        else normalize_menu_permissions(getattr(row, "menu_permissions", None))
    )
    eff_caps = caps_from_menu(eff_menu) if operator_menu_permissions is not None else None
    return CourseOut(
        id=row.id,
        name=row.name,
        description=row.description,
        manager_id=row.manager_id,
        has_logo=bool(row.logo_object_key),
        created_at=row.created_at,
        is_active=row.is_active,
        can_create_own_exams=(
            bool(getattr(row, "can_create_own_exams", True))
            and (eff_caps["can_create_own_exams"] if eff_caps else True)
        ),
        can_check_answers=(
            bool(getattr(row, "can_check_answers", True))
            and (eff_caps["can_check_answers"] if eff_caps else True)
        ),
        can_design_sheets=(
            bool(getattr(row, "can_design_sheets", True))
            and (eff_caps["can_design_sheets"] if eff_caps else True)
        ),
        menu_permissions=eff_menu,
        scan_price_cents=getattr(row, "scan_price_cents", None),
        booklet_mode=getattr(row, "booklet_mode", None) or "anonymous",
        booklet_unit_price=float(getattr(row, "booklet_unit_price", 0) or 0),
        address=getattr(row, "address", None),
        phone=getattr(row, "phone", None),
        email=getattr(row, "email", None),
        map_url=getattr(row, "map_url", None),
        region_id=getattr(row, "region_id", None),
        area_id=getattr(row, "area_id", None),
    )


async def _operator_menu_for(db: AsyncSession, course_id: int, user: User) -> list[str] | None:
    if user.role != UserRole.OPERATOR:
        return None
    return await db.scalar(
        select(CourseOperator.menu_permissions).where(
            CourseOperator.course_id == course_id,
            CourseOperator.operator_user_id == user.id,
        )
    )


@router.get("/", response_model=list[CourseOut])
async def list_courses(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role == UserRole.STUDENT:
        return []
    if user.role == UserRole.OPERATOR:
        rows = (
            await db.execute(
                select(Course, CourseOperator.menu_permissions)
                .join(CourseOperator, CourseOperator.course_id == Course.id)
                .where(CourseOperator.operator_user_id == user.id)
                .order_by(Course.id.desc())
            )
        ).all()
        return [_course_out(row, operator_menu_permissions=op_perms) for row, op_perms in rows]
    query = select(Course).order_by(Course.id.desc())
    if user.role == UserRole.MANAGER:
        query = query.where(Course.manager_id == user.id)
    rows = (await db.scalars(query)).all()
    return [_course_out(row) for row in rows]


@router.post("/", response_model=CourseOut)
async def create_course(
    payload: CourseCreate, db: AsyncSession = Depends(get_db), user: User = Depends(require_admin)
):
    """Yalnız administrator yeni kurs yaradır — menecer/kurs özü kurs aça bilməz."""
    data = payload.model_dump()
    from app.services.course_location import resolve_course_location

    region_id, area_id = await resolve_course_location(
        db, region_id=data.pop("region_id", None), area_id=data.pop("area_id", None)
    )
    entity = Course(**data, region_id=region_id, area_id=area_id)
    db.add(entity)
    await db.commit()
    await db.refresh(entity)
    from app.services.course_wallet import ensure_course_wallet

    await ensure_course_wallet(db, entity.id)
    await db.commit()
    return _course_out(entity)


@router.post("/setup", response_model=CourseSetupOut)
async def setup_course(
    payload: CourseSetupRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Kurs + menecer hesabı bir addımda. Yalnız administrator. Logo ayrıca yüklənir."""
    if user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Kurs yaratmaq yalnız administratora icazəlidir")

    manager_created = False
    mgr: User

    if payload.manager_mode == "self":
        mgr = user
    elif payload.manager_mode == "existing":
        found = await db.get(User, payload.manager_user_id)
        if found is None or found.deleted_at is not None:
            raise HTTPException(status_code=404, detail="Menecer tapılmadı")
        if found.role not in (UserRole.MANAGER, UserRole.ADMIN):
            raise HTTPException(status_code=400, detail="Yalnız menecer və ya administrator təyin oluna bilər")
        mgr = found
    else:
        assert payload.manager is not None
        email = str(payload.manager.email).strip().lower()
        dup = await db.scalar(select(User).where(func.lower(User.email) == email))
        if dup is not None:
            raise HTTPException(status_code=400, detail="Bu e-poçt artıq qeydiyyatdadır")
        phone = (payload.manager.phone or "").strip() or None
        mgr = User(
            email=email,
            full_name=payload.manager.full_name.strip(),
            password_hash=hash_password(payload.manager.password),
            role=UserRole.MANAGER,
            phone=phone,
        )
        db.add(mgr)
        await db.flush()
        manager_created = True

    can_own = payload.can_create_own_exams
    can_check = payload.can_check_answers
    can_design = payload.can_design_sheets
    menu_perms = normalize_menu_permissions(payload.menu_permissions)
    if "menu_permissions" in payload.model_fields_set:
        caps = caps_from_menu(menu_perms)
        can_own = caps["can_create_own_exams"]
        can_check = caps["can_check_answers"]
        can_design = caps["can_design_sheets"]
    scan_price = payload.scan_price_cents
    is_active = bool(payload.is_active)
    initial_wallet = payload.initial_wallet_amount
    booklet_mode = (
        payload.booklet_mode
        if payload.booklet_mode in ("named", "anonymous", "both")
        else "anonymous"
    )
    booklet_unit_price = float(payload.booklet_unit_price or 0)
    entity = Course(
        name=payload.name.strip(),
        description=(payload.description or "").strip() or None,
        manager_id=mgr.id,
        is_active=is_active,
        can_create_own_exams=can_own,
        can_check_answers=can_check,
        can_design_sheets=can_design,
        menu_permissions=menu_perms,
        scan_price_cents=scan_price,
        booklet_mode=booklet_mode,
        booklet_unit_price=booklet_unit_price,
        address=(payload.address or "").strip() or None,
        phone=(payload.phone or "").strip() or None,
        email=(payload.email or "").strip() or None,
        map_url=(payload.map_url or "").strip() or None,
    )
    from app.services.course_location import resolve_course_location

    entity.region_id, entity.area_id = await resolve_course_location(
        db, region_id=payload.region_id, area_id=payload.area_id
    )
    db.add(entity)
    await db.flush()
    await ensure_course_wallet(db, entity.id)
    if initial_wallet is not None and float(initial_wallet) > 0:
        cents = amount_to_cents(float(initial_wallet))
        if cents > 0:
            await adjust_wallet_balance(
                db,
                course_id=entity.id,
                amount_cents=cents,
                created_by=user.id,
                note="Kurs yaradılanda ilkin balans",
            )
    manager_email = mgr.email
    manager_name = mgr.full_name
    await db.commit()
    await db.refresh(entity)
    return CourseSetupOut(
        **_course_out(entity).model_dump(),
        manager_email=manager_email,
        manager_name=manager_name,
        manager_created=manager_created,
    )


@router.post("/{course_id}/logo")
async def upload_course_logo(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    file: UploadFile = File(...),
):
    row = await ensure_course_write(course_id, user, db)
    if not file.content_type or file.content_type not in _ALLOWED_LOGO:
        raise HTTPException(status_code=400, detail="Yalnız PNG, JPEG və ya WEBP qəbul edilir")
    raw = await file.read()
    if len(raw) > _MAX_LOGO:
        raise HTTPException(status_code=400, detail="Logo çox böyükdür (max 2 MB)")
    ext = ".png"
    if file.content_type == "image/jpeg":
        ext = ".jpg"
    elif file.content_type == "image/webp":
        ext = ".webp"
    object_name = f"course-{course_id}/logo-{uuid.uuid4().hex}{ext}"
    StorageService().upload_bytes(_settings.minio_bucket_uploads, object_name, raw, file.content_type)
    row.logo_object_key = object_name
    row.logo_content_type = file.content_type
    await db.commit()
    await db.refresh(row)
    return {"ok": True, "has_logo": bool(row.logo_object_key)}


@router.delete("/{course_id}/logo")
async def delete_course_logo(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await ensure_course_write(course_id, user, db)
    row.logo_object_key = None
    row.logo_content_type = None
    await db.commit()
    return {"ok": True}


@router.post("/{course_id}/booklet-background")
async def upload_booklet_background(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    file: UploadFile = File(...),
):
    row = await ensure_course_write(course_id, user, db)
    if file.content_type not in ("image/png", "image/jpeg"):
        raise HTTPException(status_code=400, detail="Yalnız PNG və ya JPEG qəbul edilir")
    raw = await file.read()
    if len(raw) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Şəkil çox böyükdür (max 8 MB)")
    key = f"course-{course_id}/booklet-bg-{uuid.uuid4().hex}{'.jpg' if file.content_type == 'image/jpeg' else '.png'}"
    StorageService().upload_bytes(_settings.minio_bucket_uploads, key, raw, file.content_type)
    row.booklet_bg_object_key = key
    await db.commit()
    return {"ok": True, "has_background": True}


@router.delete("/{course_id}/booklet-background")
async def delete_booklet_background(
    course_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    row = await ensure_course_write(course_id, user, db)
    row.booklet_bg_object_key = None
    await db.commit()
    return {"ok": True, "has_background": False}


@router.get("/{course_id}/booklet-background")
async def get_booklet_background(course_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    row = await ensure_course_access(course_id, user, db)
    if not row.booklet_bg_object_key:
        return {"has_background": False}
    return {"has_background": True}


@router.get("/{course_id}/logo")
async def download_course_logo(course_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    row = await ensure_course_access(course_id, user, db)
    if not row.logo_object_key:
        raise HTTPException(status_code=404, detail="Logo yoxdur")
    storage = StorageService()
    try:
        data = storage.get_bytes(_settings.minio_bucket_uploads, row.logo_object_key)
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Logo oxuna bilmədi") from exc
    ct = row.logo_content_type or "image/png"
    return Response(content=data, media_type=ct)


@router.get("/{course_id}/operators", response_model=list[CourseOperatorMemberOut])
async def list_course_operators(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    course = await ensure_course_manager_or_admin(course_id, user, db)
    stmt = (
        select(User, CourseOperator.menu_permissions)
        .join(CourseOperator, CourseOperator.operator_user_id == User.id)
        .where(CourseOperator.course_id == course_id)
        .order_by(User.full_name, User.id)
    )
    rows = (await db.execute(stmt)).all()
    return [
        CourseOperatorMemberOut(
            user_id=u.id,
            email=u.email,
            full_name=u.full_name,
            menu_permissions=effective_operator_menu(course.menu_permissions, op_perms),
        )
        for u, op_perms in rows
    ]


async def _load_course_operator_order_rows(
    db: AsyncSession,
    *,
    course_id: int,
    date_from: datetime | None,
    date_to: datetime | None,
):
    q = (
        select(TicketOrder, ExamTicket, Exam)
        .join(ExamTicket, ExamTicket.id == TicketOrder.ticket_id)
        .outerjoin(Exam, Exam.id == ExamTicket.exam_id)
        .where(
            ExamTicket.course_id == course_id,
            TicketOrder.status == TicketOrderStatus.CONFIRMED,
        )
    )
    if date_from is not None:
        q = q.where(TicketOrder.created_at >= date_from.replace(tzinfo=None))
    if date_to is not None:
        q = q.where(TicketOrder.created_at <= date_to.replace(tzinfo=None))
    order_rows = (await db.execute(q.order_by(TicketOrder.created_at.desc(), TicketOrder.id.desc()))).all()
    order_ids = [int(o.id) for o, _t, _e in order_rows]
    tx_by_order: dict[int, int] = {}
    if order_ids:
        tx_rows = (
            await db.execute(
                select(WalletTransaction.ref_id, WalletTransaction.created_by).where(
                    WalletTransaction.course_id == course_id,
                    WalletTransaction.ref_type == "ticket_order",
                    WalletTransaction.ref_id.in_(order_ids),
                    WalletTransaction.created_by.is_not(None),
                )
            )
        ).all()
        for ref_id, created_by in tx_rows:
            if ref_id is not None and created_by is not None:
                tx_by_order[int(ref_id)] = int(created_by)
    return order_rows, tx_by_order


def _resolve_order_operator_id(
    order: TicketOrder,
    *,
    tx_by_order: dict[int, int],
    op_ids: set[int],
    op_by_name: dict[str, int],
) -> int | None:
    if order.cashier_user_id is not None and int(order.cashier_user_id) in op_ids:
        return int(order.cashier_user_id)
    tx_uid = tx_by_order.get(int(order.id))
    if tx_uid is not None and tx_uid in op_ids:
        return tx_uid
    cname = (order.cashier_name or "").strip().lower()
    if cname and cname in op_by_name:
        return op_by_name[cname]
    return None


@router.get("/{course_id}/operators/sales-overview", response_model=list[CourseOperatorSalesOverviewItem])
async def list_course_operators_sales_overview(
    course_id: int,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Kurs operatorlarının dövr üzrə bilet satışı, şagird və gəlir icmalı."""
    course = await ensure_course_manager_or_admin(course_id, user, db)
    course_menus = normalize_menu_permissions(course.menu_permissions)
    ops = (
        await db.execute(
            select(User, CourseOperator.menu_permissions)
            .join(CourseOperator, CourseOperator.operator_user_id == User.id)
            .where(CourseOperator.course_id == course_id, User.deleted_at.is_(None))
            .order_by(User.full_name, User.id)
        )
    ).all()
    op_ids = {int(u.id) for u, _p in ops}
    op_by_name: dict[str, int] = {}
    for u, _p in ops:
        key = (u.full_name or "").strip().lower()
        if key and key not in op_by_name:
            op_by_name[key] = int(u.id)

    order_rows, tx_by_order = await _load_course_operator_order_rows(
        db, course_id=course_id, date_from=date_from, date_to=date_to
    )
    buckets: dict[int, dict] = {}
    for order, ticket, exam in order_rows:
        op_uid = _resolve_order_operator_id(
            order, tx_by_order=tx_by_order, op_ids=op_ids, op_by_name=op_by_name
        )
        if op_uid is None:
            continue
        split = snapshot_or_live(order, ticket, exam)
        b = buckets.setdefault(
            op_uid,
            {
                "student_keys": set(),
                "tickets": 0,
                "revenue": 0.0,
                "course_share": 0.0,
                "last_sale_at": None,
            },
        )
        b["student_keys"].add(f"s:{order.student_id}" if order.student_id else f"o:{order.id}")
        b["tickets"] += int(order.quantity or 1)
        b["revenue"] += float(split.line_total or 0)
        b["course_share"] += float(split.course_amount or 0)
        if b["last_sale_at"] is None or (order.created_at and order.created_at > b["last_sale_at"]):
            b["last_sale_at"] = order.created_at

    out: list[CourseOperatorSalesOverviewItem] = []
    for u, op_perms in ops:
        b = buckets.get(int(u.id), {})
        out.append(
            CourseOperatorSalesOverviewItem(
                user_id=int(u.id),
                full_name=u.full_name,
                email=u.email,
                phone=u.phone,
                is_active=u.deleted_at is None,
                menu_permissions=effective_operator_menu(course_menus, op_perms),
                students_count=len(b.get("student_keys", ())),
                tickets=int(b.get("tickets", 0)),
                revenue=round(float(b.get("revenue", 0)), 2),
                course_share=round(float(b.get("course_share", 0)), 2),
                last_sale_at=b.get("last_sale_at"),
            )
        )
    out.sort(key=lambda x: (-x.tickets, x.full_name.lower()))
    return out


@router.get("/{course_id}/operators/{operator_user_id}/sales", response_model=list[CourseOperatorSaleOrderItem])
async def list_course_operator_sales(
    course_id: int,
    operator_user_id: int,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Seçilmiş operatorun verilmiş dövrdə satdığı biletlər."""
    await ensure_course_manager_or_admin(course_id, user, db)
    target, kind = await _resolve_course_staff_user(db, course_id, operator_user_id)
    if kind != "operator":
        raise HTTPException(status_code=404, detail="Operator tapılmadı")
    op_ids = {int(target.id)}
    cname_key = (target.full_name or "").strip().lower()
    op_by_name = {cname_key: int(target.id)} if cname_key else {}

    order_rows, tx_by_order = await _load_course_operator_order_rows(
        db, course_id=course_id, date_from=date_from, date_to=date_to
    )
    out: list[CourseOperatorSaleOrderItem] = []
    for order, ticket, exam in order_rows:
        op_uid = _resolve_order_operator_id(
            order, tx_by_order=tx_by_order, op_ids=op_ids, op_by_name=op_by_name
        )
        if op_uid != int(target.id):
            continue
        split = snapshot_or_live(order, ticket, exam)
        out.append(
            CourseOperatorSaleOrderItem(
                order_id=int(order.id),
                created_at=order.created_at,
                buyer_name=order.buyer_name,
                buyer_phone=order.buyer_phone,
                exam_title=exam.title if exam else None,
                ticket_title=ticket.title,
                quantity=int(order.quantity or 1),
                amount=round(float(split.line_total or 0), 2),
                course_share=round(float(split.course_amount or 0), 2),
                currency=order.currency or ticket.currency or "AZN",
            )
        )
        if len(out) >= 200:
            break
    return out


@router.get(
    "/{course_id}/operators/{operator_user_id}/activity",
    response_model=list[UserActivityItemOut],
)
async def list_course_operator_activity(
    course_id: int,
    operator_user_id: int,
    category: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    limit: int = Query(default=150, ge=1, le=300),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Menecer və admin üçün seçilmiş operatorun fəaliyyət tarixçəsi."""
    await ensure_course_manager_or_admin(course_id, user, db)
    target, kind = await _resolve_course_staff_user(db, course_id, operator_user_id)
    if kind != "operator":
        raise HTTPException(status_code=404, detail="Operator tapılmadı")
    return await build_user_activity_feed(
        db,
        user_id=int(target.id),
        course_id=course_id,
        category=category,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
    )


@router.post("/{course_id}/operators", response_model=CourseOperatorMemberOut)
async def attach_course_operator(
    course_id: int,
    payload: CourseOperatorAttachRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    course = await ensure_course_manager_or_admin(course_id, user, db)
    op_user = await db.get(User, payload.operator_user_id)
    if op_user is None or op_user.role != UserRole.OPERATOR:
        raise HTTPException(status_code=400, detail="Yalnız operator rolundakı istifadəçi təyin oluna bilər")
    exists = await db.scalar(
        select(CourseOperator.course_id).where(
            CourseOperator.course_id == course_id,
            CourseOperator.operator_user_id == payload.operator_user_id,
        )
    )
    if exists is not None:
        raise HTTPException(status_code=400, detail="Bu operator artıq bu kursa təyin olunub")
    op_perms = (
        effective_operator_menu(course.menu_permissions, payload.menu_permissions)
        if payload.menu_permissions is not None
        else None
    )
    db.add(
        CourseOperator(
            course_id=course_id,
            operator_user_id=payload.operator_user_id,
            menu_permissions=op_perms,
        )
    )
    await db.commit()
    return CourseOperatorMemberOut(
        user_id=op_user.id,
        email=op_user.email,
        full_name=op_user.full_name,
        menu_permissions=effective_operator_menu(course.menu_permissions, op_perms),
    )


@router.post("/{course_id}/operators/invite", response_model=CourseOperatorMemberOut)
async def invite_course_operator(
    course_id: int,
    payload: CourseOperatorInviteRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    course = await ensure_course_manager_or_admin(course_id, user, db)
    dup = await db.scalar(select(User).where(User.email == payload.email))
    if dup is not None:
        raise HTTPException(status_code=400, detail="Bu e-poçt artıq sistemdə qeydiyyatdadır — mövcud operatoru təyin edin")
    op_user = User(
        email=payload.email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=UserRole.OPERATOR,
    )
    db.add(op_user)
    await db.flush()
    op_perms = (
        effective_operator_menu(course.menu_permissions, payload.menu_permissions)
        if payload.menu_permissions is not None
        else None
    )
    db.add(
        CourseOperator(
            course_id=course_id,
            operator_user_id=op_user.id,
            menu_permissions=op_perms,
        )
    )
    await db.commit()
    await db.refresh(op_user)
    return CourseOperatorMemberOut(
        user_id=op_user.id,
        email=op_user.email,
        full_name=op_user.full_name,
        menu_permissions=effective_operator_menu(course.menu_permissions, op_perms),
    )


async def _resolve_course_staff_user(
    db: AsyncSession, course_id: int, staff_user_id: int
) -> tuple[User, str]:
    course = await db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Kurs tapılmadı")
    target = await db.get(User, staff_user_id)
    if target is None or target.deleted_at is not None:
        raise HTTPException(status_code=404, detail="İstifadəçi tapılmadı")
    if course.manager_id == staff_user_id:
        return target, "manager"
    linked = await db.scalar(
        select(CourseOperator.course_id).where(
            CourseOperator.course_id == course_id,
            CourseOperator.operator_user_id == staff_user_id,
        )
    )
    if linked is not None:
        return target, "operator"
    raise HTTPException(status_code=404, detail="Bu istifadəçi bu kursa aid deyil")


@router.get("/{course_id}/staff", response_model=list[CourseStaffMemberOut])
async def list_course_staff(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Kurs meneceri + operatorlar (admin/menecer)."""
    course = await ensure_course_manager_or_admin(course_id, user, db)
    course_menus = normalize_menu_permissions(course.menu_permissions)
    out: list[CourseStaffMemberOut] = []
    mgr = await db.get(User, course.manager_id)
    if mgr is not None and mgr.deleted_at is None:
        out.append(
            CourseStaffMemberOut(
                user_id=mgr.id,
                email=mgr.email,
                full_name=mgr.full_name,
                phone=mgr.phone,
                role=str(mgr.role.value if hasattr(mgr.role, "value") else mgr.role),
                kind="manager",
                menu_permissions=course_menus,
            )
        )
    ops = (
        await db.execute(
            select(User, CourseOperator.menu_permissions)
            .join(CourseOperator, CourseOperator.operator_user_id == User.id)
            .where(CourseOperator.course_id == course_id, User.deleted_at.is_(None))
            .order_by(User.full_name, User.id)
        )
    ).all()
    for u, op_perms in ops:
        out.append(
            CourseStaffMemberOut(
                user_id=u.id,
                email=u.email,
                full_name=u.full_name,
                phone=u.phone,
                role=str(u.role.value if hasattr(u.role, "value") else u.role),
                kind="operator",
                menu_permissions=effective_operator_menu(course_menus, op_perms),
            )
        )
    return out


@router.put("/{course_id}/staff/{staff_user_id}", response_model=CourseStaffMemberOut)
async def update_course_staff(
    course_id: int,
    staff_user_id: int,
    payload: CourseStaffUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    course = await ensure_course_manager_or_admin(course_id, user, db)
    target, kind = await _resolve_course_staff_user(db, course_id, staff_user_id)
    data = payload.model_dump(exclude_unset=True)
    has_menu_update = "menu_permissions" in data
    raw_menu_perms = data.pop("menu_permissions", None)
    if "email" in data and data["email"] is not None:
        new_email = str(data["email"]).strip().lower()
        if new_email != target.email.lower():
            dup = await db.scalar(select(User).where(User.email == new_email, User.id != target.id))
            if dup is not None:
                raise HTTPException(status_code=400, detail="Bu e-poçt artıq istifadə olunur")
            data["email"] = new_email
    if "full_name" in data and data["full_name"] is not None:
        data["full_name"] = str(data["full_name"]).strip()
    if "phone" in data and data["phone"] is not None:
        phone = str(data["phone"]).strip()
        data["phone"] = phone or None
    for key, value in data.items():
        setattr(target, key, value)
    eff_menu = normalize_menu_permissions(course.menu_permissions)
    if kind == "operator":
        link = await db.scalar(
            select(CourseOperator).where(
                CourseOperator.course_id == course_id,
                CourseOperator.operator_user_id == staff_user_id,
            )
        )
        if link is not None:
            if has_menu_update:
                link.menu_permissions = (
                    effective_operator_menu(course.menu_permissions, raw_menu_perms)
                    if raw_menu_perms is not None
                    else None
                )
            eff_menu = effective_operator_menu(course.menu_permissions, link.menu_permissions)
    await db.commit()
    await db.refresh(target)
    return CourseStaffMemberOut(
        user_id=target.id,
        email=target.email,
        full_name=target.full_name,
        phone=target.phone,
        role=str(target.role.value if hasattr(target.role, "value") else target.role),
        kind=kind,  # type: ignore[arg-type]
        menu_permissions=eff_menu,
    )


@router.post("/{course_id}/staff/{staff_user_id}/reset-password")
async def reset_course_staff_password(
    course_id: int,
    staff_user_id: int,
    payload: CourseStaffPasswordReset,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_course_manager_or_admin(course_id, user, db)
    target, _kind = await _resolve_course_staff_user(db, course_id, staff_user_id)
    target.password_hash = hash_password(payload.password)
    await db.commit()
    return {"ok": True}


@router.delete("/{course_id}/operators/{operator_user_id}")
async def detach_course_operator(
    course_id: int,
    operator_user_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_course_manager_or_admin(course_id, user, db)
    row = (
        await db.scalars(
            select(CourseOperator).where(
                CourseOperator.course_id == course_id,
                CourseOperator.operator_user_id == operator_user_id,
            )
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Təyinat tapılmadı")
    await db.delete(row)
    await db.commit()
    return {"ok": True}


@router.get("/{course_id}/booklet-entries", response_model=list[CourseBookletEntryOut])
async def get_booklet_entries(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    grade: int | None = Query(default=None, ge=1, le=11),
    section: str | None = Query(default=None, pattern="^(az|rus)$"),
):
    await ensure_course_access(course_id, user, db)
    return await list_booklet_entries(db, course_id, grade=grade, section=section)


@router.post("/{course_id}/booklet-entries", response_model=CourseBookletEntryOut, status_code=201)
async def create_booklet_entry(
    course_id: int,
    payload: CourseBookletEntryCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    course = await ensure_course_write(course_id, user, db)
    entity = await validate_and_build_entry(db, course, payload, created_by_id=user.id)
    db.add(entity)
    await db.commit()
    await db.refresh(entity)
    return entry_out(entity)


@router.get("/{course_id}/booklet-entries/summary", response_model=CourseBookletSummaryOut)
async def get_booklet_summary(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    course = await ensure_course_access(course_id, user, db)
    return await booklet_summary(db, course)


@router.get("/{course_id}/booklet-covers.pdf")
async def download_booklet_covers_pdf(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    grade: int | None = Query(default=None, ge=1, le=11),
    section: str | None = Query(default=None, pattern="^(az|rus)$"),
):
    course = await ensure_course_access(course_id, user, db)
    rows = (await db.scalars(booklet_entries_query(course_id, grade=grade, section=section))).all()
    ordered = sort_booklet_entries(rows)
    type_rows = (await db.scalars(select(ExamType))).all()
    labels = {t.slug: t.label for t in type_rows}
    pdf = generate_student_booklet_covers_pdf(
        course_name=course.name,
        entries=ordered,
        exam_type_labels=labels,
    )
    filename = f"kitabca-uzluk-kurs-{course_id}"
    if grade is not None:
        filename += f"-sinif-{grade}"
    if section:
        filename += f"-{section}"
    filename += ".pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{course_id}/dashboard", response_model=CourseDashboardOut)
async def get_course_dashboard(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await ensure_course_access(course_id, user, db)
    op_perms = await _operator_menu_for(db, course_id, user)
    return await build_course_dashboard(db, row, operator_menu_permissions=op_perms)


@router.get("/{course_id}/wallet", response_model=CourseWalletOut)
async def get_course_wallet(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    course = await ensure_course_access(course_id, user, db)
    stats = await course_revenue_stats(db, course_id)
    wallet = await ensure_course_wallet(db, course_id)
    price_cents = await resolve_scan_price_cents_for_course(db, course)
    return CourseWalletOut(
        course_id=course_id,
        balance=stats["wallet_balance"],
        currency=stats["wallet_currency"],
        gross_turnover_total=stats.get("gross_turnover_total", 0),
        gross_turnover_today=stats.get("gross_turnover_today", 0),
        system_fee_total=stats.get("system_fee_total", 0),
        system_fee_today=stats.get("system_fee_today", 0),
        net_profit_total=stats.get("net_profit_total", 0),
        net_profit_today=stats.get("net_profit_today", 0),
        booklet_fee_total=stats.get("booklet_fee_total", 0),
        scan_fee_total=stats.get("scan_fee_total", 0),
        revenue_total=stats["revenue_total"],
        revenue_today=stats["revenue_today"],
        platform_owed_total=stats.get("platform_owed_total", 0),
        platform_owed_today=stats.get("platform_owed_today", 0),
        tickets_sold_total=stats["tickets_sold_total"],
        updated_at=wallet.updated_at,
        scan_price_per_sheet=cents_to_amount(price_cents),
        estimated_sheets_remaining=estimated_sheets_remaining(int(wallet.balance_cents or 0), price_cents),
    )


@router.get("/{course_id}/wallet/transactions", response_model=list[CourseWalletTransactionOut])
async def list_course_wallet_transactions(
    course_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_course_access(course_id, user, db)
    rows = (
        await db.scalars(
            select(WalletTransaction)
            .where(WalletTransaction.course_id == course_id)
            .order_by(WalletTransaction.id.desc())
            .limit(limit)
        )
    ).all()
    user_ids = {r.created_by for r in rows if r.created_by}
    names: dict[int, str] = {}
    if user_ids:
        for u in (await db.scalars(select(User).where(User.id.in_(user_ids)))).all():
            names[u.id] = u.full_name or u.email
    return [
        CourseWalletTransactionOut(
            id=r.id,
            amount=cents_to_amount(r.amount_cents),
            amount_cents=r.amount_cents,
            tx_type=r.tx_type,
            ref_type=r.ref_type,
            ref_id=r.ref_id,
            note=r.note,
            created_at=r.created_at,
            created_by_name=names.get(r.created_by) if r.created_by else None,
        )
        for r in rows
    ]


@router.post("/{course_id}/wallet/adjust", response_model=CourseWalletOut)
async def adjust_course_wallet(
    course_id: int,
    payload: CourseWalletAdjustRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_admin),
):
    course = await ensure_course_access(course_id, user, db)
    cents = amount_to_cents(payload.amount)
    if cents == 0:
        raise HTTPException(status_code=400, detail="Məbləğ sıfır ola bilməz")
    await adjust_wallet_balance(db, course_id=course_id, amount_cents=cents, created_by=user.id, note=payload.note)
    await db.commit()
    stats = await course_revenue_stats(db, course_id)
    wallet = await ensure_course_wallet(db, course_id)
    price_cents = await resolve_scan_price_cents_for_course(db, course)
    return CourseWalletOut(
        course_id=course_id,
        balance=stats["wallet_balance"],
        currency=stats["wallet_currency"],
        gross_turnover_total=stats.get("gross_turnover_total", 0),
        gross_turnover_today=stats.get("gross_turnover_today", 0),
        system_fee_total=stats.get("system_fee_total", 0),
        system_fee_today=stats.get("system_fee_today", 0),
        net_profit_total=stats.get("net_profit_total", 0),
        net_profit_today=stats.get("net_profit_today", 0),
        booklet_fee_total=stats.get("booklet_fee_total", 0),
        scan_fee_total=stats.get("scan_fee_total", 0),
        revenue_total=stats["revenue_total"],
        revenue_today=stats["revenue_today"],
        platform_owed_total=stats.get("platform_owed_total", 0),
        platform_owed_today=stats.get("platform_owed_today", 0),
        tickets_sold_total=stats["tickets_sold_total"],
        updated_at=wallet.updated_at,
        scan_price_per_sheet=cents_to_amount(price_cents),
        estimated_sheets_remaining=estimated_sheets_remaining(int(wallet.balance_cents or 0), price_cents),
    )


@router.get("/{course_id}/platform-exams", response_model=list[CourseDashboardPlatformExam])
async def get_course_platform_exams(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_course_access(course_id, user, db)
    return await list_platform_exams_for_course(db, course_id)


@router.get("/{course_id}/exam-grants", response_model=list[CourseExamGrantOut])
async def list_course_exam_grants(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_course_access(course_id, user, db)
    rows = (
        await db.scalars(
            select(CourseExamGrant)
            .where(CourseExamGrant.course_id == course_id)
            .order_by(CourseExamGrant.id.desc())
        )
    ).all()
    exam_ids = {r.exam_id for r in rows}
    titles: dict[int, str] = {}
    if exam_ids:
        for e in (await db.scalars(select(Exam).where(Exam.id.in_(exam_ids)))).all():
            titles[e.id] = e.title
    course = await db.get(Course, course_id)
    return [
        CourseExamGrantOut(
            id=r.id,
            course_id=r.course_id,
            course_name=course.name if course else None,
            exam_id=r.exam_id,
            exam_title=titles.get(r.exam_id),
            can_check=bool(r.can_check),
            scan_price_cents=r.scan_price_cents,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/{course_id}/sheet-assignments", response_model=list[CourseSheetAssignmentOut])
async def list_course_sheet_assignments(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_course_access(course_id, user, db)
    rows = (
        await db.scalars(
            select(CourseSheetAssignment)
            .where(CourseSheetAssignment.course_id == course_id)
            .order_by(CourseSheetAssignment.id.desc())
        )
    ).all()
    return await _sheet_assignment_outs(db, rows)


@router.post("/{course_id}/sheet-assignments", response_model=CourseSheetAssignmentOut)
async def create_course_sheet_assignment(
    course_id: int,
    payload: CourseSheetAssignmentCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_admin),
):
    await ensure_course_access(course_id, user, db)
    if payload.preset_id is not None:
        preset = await db.get(AnswerSheetLayoutPreset, payload.preset_id)
        if preset is None:
            raise HTTPException(status_code=404, detail="Preset tapılmadı")
    if payload.stock_id is not None:
        stock = await db.get(AnswerSheetStock, payload.stock_id)
        if stock is None:
            raise HTTPException(status_code=404, detail="Stock tapılmadı")
    if payload.exam_id is not None:
        exam = await db.get(Exam, payload.exam_id)
        if exam is None:
            raise HTTPException(status_code=404, detail="İmtahan tapılmadı")
    row = CourseSheetAssignment(
        course_id=course_id,
        preset_id=payload.preset_id,
        stock_id=payload.stock_id,
        exam_id=payload.exam_id,
        note=(payload.note or "").strip() or None,
        created_by_id=user.id,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    outs = await _sheet_assignment_outs(db, [row])
    return outs[0]


@router.delete("/{course_id}/sheet-assignments/{assignment_id}")
async def delete_course_sheet_assignment(
    course_id: int,
    assignment_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_admin),
):
    await ensure_course_access(course_id, user, db)
    row = await db.get(CourseSheetAssignment, assignment_id)
    if row is None or row.course_id != course_id:
        raise HTTPException(status_code=404, detail="Təyinat tapılmadı")
    await db.delete(row)
    await db.commit()
    return {"message": "Deleted"}


@router.get("/{course_id}/student-results", response_model=list[CourseStudentResultOut])
async def list_course_student_results(
    course_id: int,
    exam_id: int | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Kursun öz şagirdlərinin və kursa göndərilmiş skan partiyalarının nəticələri."""
    from app.services.scan_reading_payload import compose_card_identity

    await ensure_course_access(course_id, user, db)
    shared_session_ids = select(ScanSessionCourse.scan_session_id).where(
        ScanSessionCourse.course_id == course_id
    )
    q = (
        select(ScanResult, ScanSession, Exam, Student)
        .join(ScanSession, ScanResult.session_id == ScanSession.id)
        .join(Exam, ScanSession.exam_id == Exam.id)
        .outerjoin(Student, ScanResult.student_id == Student.id)
        .where(
            or_(
                Student.course_id == course_id,
                ScanSession.id.in_(shared_session_ids),
            )
        )
        .order_by(ScanResult.id.desc())
        .limit(limit)
    )
    if exam_id is not None:
        q = q.where(Exam.id == exam_id)
    rows = (await db.execute(q)).all()
    out: list[CourseStudentResultOut] = []
    for result, session, exam, student in rows:
        card = (
            compose_card_identity(
                result.detected_answers if isinstance(result.detected_answers, dict) else {}
            )
            if student is None
            else {}
        )
        out.append(
            CourseStudentResultOut(
                result_id=result.id,
                session_id=session.id,
                exam_id=exam.id,
                exam_title=exam.title,
                exam_is_platform=exam.course_id is None,
                student_id=student.id if student is not None else None,
                student_number=student.student_number if student is not None else (card.get("student_code") or None),
                student_name=student.full_name if student is not None else (card.get("full_name") or None),
                score=result.score,
                status=str(result.status.value if hasattr(result.status, "value") else result.status),
                created_at=result.processed_at,
            )
        )
    return out


async def _sheet_assignment_outs(
    db: AsyncSession, rows: list[CourseSheetAssignment]
) -> list[CourseSheetAssignmentOut]:
    preset_ids = {r.preset_id for r in rows if r.preset_id}
    stock_ids = {r.stock_id for r in rows if r.stock_id}
    exam_ids = {r.exam_id for r in rows if r.exam_id}
    presets: dict[int, str] = {}
    stocks: dict[int, str] = {}
    exams: dict[int, str] = {}
    if preset_ids:
        for p in (await db.scalars(select(AnswerSheetLayoutPreset).where(AnswerSheetLayoutPreset.id.in_(preset_ids)))).all():
            presets[p.id] = p.name
    if stock_ids:
        for s in (await db.scalars(select(AnswerSheetStock).where(AnswerSheetStock.id.in_(stock_ids)))).all():
            stocks[s.id] = s.name
    if exam_ids:
        for e in (await db.scalars(select(Exam).where(Exam.id.in_(exam_ids)))).all():
            exams[e.id] = e.title
    return [
        CourseSheetAssignmentOut(
            id=r.id,
            course_id=r.course_id,
            preset_id=r.preset_id,
            preset_name=presets.get(r.preset_id) if r.preset_id else None,
            stock_id=r.stock_id,
            stock_name=stocks.get(r.stock_id) if r.stock_id else None,
            exam_id=r.exam_id,
            exam_title=exams.get(r.exam_id) if r.exam_id else None,
            note=r.note,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/{course_id}", response_model=CourseOut)
async def get_course(
    course_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    row = await ensure_course_access(course_id, user, db)
    op_perms = await _operator_menu_for(db, course_id, user)
    return _course_out(row, operator_menu_permissions=op_perms)


@router.put("/{course_id}", response_model=CourseOut)
async def update_course(
    course_id: int,
    payload: CourseUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await ensure_course_write(course_id, user, db)
    data = payload.model_dump(exclude_unset=True)
    if user.role == UserRole.OPERATOR and "manager_id" in data:
        raise HTTPException(status_code=403, detail="Menecer dəyişdirilə bilməz")
    if user.role == UserRole.MANAGER and payload.manager_id is not None and payload.manager_id != user.id:
        raise HTTPException(status_code=403, detail="Cannot reassign course manager")
    capped = _ADMIN_ONLY_COURSE_CAPS.intersection(data)
    if capped and user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=403,
            detail="Kurs icazələrini və yoxlama tarifini yalnız administrator dəyişə bilər",
        )
    from app.services.course_location import (
        LOCATION_FIELDS,
        apply_course_location,
        assert_can_edit_course_location,
    )

    if LOCATION_FIELDS.intersection(data):
        assert_can_edit_course_location(user)
        await apply_course_location(db, row, data)
    if "menu_permissions" in data:
        data["menu_permissions"] = normalize_menu_permissions(data["menu_permissions"])
        data.update(caps_from_menu(data["menu_permissions"]))
    for key, value in data.items():
        setattr(row, key, value)
    await db.commit()
    await db.refresh(row)
    return _course_out(row)


class CourseCoordinates(BaseModel):
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


@router.get("/{course_id}/coordinates", response_model=CourseCoordinates)
async def get_course_coordinates(
    course_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    row = await ensure_course_access(course_id, user, db)
    return CourseCoordinates(latitude=row.latitude, longitude=row.longitude)


@router.put("/{course_id}/coordinates", response_model=CourseCoordinates)
async def set_course_coordinates(
    course_id: int,
    payload: CourseCoordinates,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await ensure_course_manager_or_admin(course_id, user, db)
    if (payload.latitude is None) != (payload.longitude is None):
        raise HTTPException(status_code=400, detail="Enlik və uzunluq birlikdə verilməlidir")
    row.latitude = payload.latitude
    row.longitude = payload.longitude
    await db.commit()
    return payload


@router.delete("/{course_id}")
async def delete_course(course_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role == UserRole.OPERATOR:
        raise HTTPException(status_code=403, detail="Kursu yalnız administrator və ya menecer silə bilər")
    row = await ensure_course_write(course_id, user, db)
    manager_id = int(row.manager_id)

    try:
        # Biletlər + sifarişlər
        ticket_ids = list(
            (await db.scalars(select(ExamTicket.id).where(ExamTicket.course_id == course_id))).all()
        )
        if ticket_ids:
            await db.execute(delete(TicketOrder).where(TicketOrder.ticket_id.in_(ticket_ids)))
            await db.execute(delete(ExamTicket).where(ExamTicket.id.in_(ticket_ids)))

        # Şagirdlər — course_id=NULL unique indeksə dəyir; sil
        student_ids = list(
            (await db.scalars(select(Student.id).where(Student.course_id == course_id))).all()
        )
        if student_ids:
            logins = list(
                (await db.scalars(select(User).where(User.linked_student_id.in_(student_ids)))).all()
            )
            for login in logins:
                login.linked_student_id = None
                await db.delete(login)
            await db.execute(
                update(ScanResult).where(ScanResult.student_id.in_(student_ids)).values(student_id=None)
            )
            await db.execute(delete(Student).where(Student.id.in_(student_ids)))

        # Kurs imtahanları + sessiyalar
        exam_ids = list((await db.scalars(select(Exam.id).where(Exam.course_id == course_id))).all())
        await purge_exams(db, exam_ids)
        session_ids = list(
            (await db.scalars(select(ExamSession.id).where(ExamSession.course_id == course_id))).all()
        )
        if session_ids:
            orphan_kids = list(
                (await db.scalars(select(Exam.id).where(Exam.session_id.in_(session_ids)))).all()
            )
            await purge_exams(db, orphan_kids)
            await db.execute(delete(ExamSession).where(ExamSession.id.in_(session_ids)))

        # Digər kurs FK-ləri (DB-də CASCADE olmaya bilər)
        await db.execute(delete(CourseOperator).where(CourseOperator.course_id == course_id))
        await db.execute(delete(CourseExamGrant).where(CourseExamGrant.course_id == course_id))
        await db.execute(delete(CourseSheetAssignment).where(CourseSheetAssignment.course_id == course_id))
        await db.execute(delete(CourseBookletEntry).where(CourseBookletEntry.course_id == course_id))
        await db.execute(delete(WalletTransaction).where(WalletTransaction.course_id == course_id))
        await db.execute(delete(CourseWallet).where(CourseWallet.course_id == course_id))
        await db.execute(delete(BonusRule).where(BonusRule.course_id == course_id))
        await db.execute(delete(BonusReward).where(BonusReward.course_id == course_id))
        await db.execute(
            update(PaymentIntent).where(PaymentIntent.course_id == course_id).values(course_id=None)
        )
        await db.execute(
            update(AnswerSheetLayoutPreset)
            .where(AnswerSheetLayoutPreset.course_id == course_id)
            .values(course_id=None)
        )
        await db.execute(
            update(AnswerSheetStock).where(AnswerSheetStock.course_id == course_id).values(course_id=None)
        )

        await db.delete(row)
        await db.flush()
        remaining = await db.scalar(select(Course.id).where(Course.manager_id == manager_id).limit(1))
        manager = await db.get(User, manager_id)
        if (
            remaining is None
            and manager is not None
            and manager.deleted_at is None
            and manager.role == UserRole.MANAGER
        ):
            manager.deleted_at = datetime.utcnow()
            manager.email = f"deleted+{manager.id}@deleted.local"
            manager.fin_code = None
            manager.phone = None
            await revoke_all_user_refresh_tokens(db, int(manager.id))
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Kurs silinə bilmədi — əlaqəli qeydlər qalıb.",
        ) from exc
    return {"message": "Deleted"}


@router.get("/{course_id}/students/summary", response_model=StudentsSummaryOut)
async def students_summary(
    course_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    await ensure_course_access(course_id, user, db)
    return await query_students_summary(db, course_id=course_id)


@router.get("/{course_id}/students", response_model=StudentListPageOut)
async def list_students(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    search: str | None = None,
    has_login: bool | None = None,
    sort: str = Query(default="full_name", pattern="^(full_name|student_number|created_at|last_result_at)$"),
    order: str = Query(default="asc", pattern="^(asc|desc)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    await ensure_course_access(course_id, user, db)
    params = StudentListParams(
        course_id=course_id,
        search=search,
        has_login=has_login,
        sort=sort,
        order=order,
        limit=limit,
        offset=offset,
    )
    return await query_students_page(db, params)


@router.get("/{course_id}/students/{student_id}/profile", response_model=StudentProfileOut)
async def get_student_profile(
    course_id: int,
    student_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_course_access(course_id, user, db)
    st = await db.get(Student, student_id)
    if st is None or st.course_id != course_id:
        raise HTTPException(status_code=404, detail="Şagird tapılmadı")
    return await build_student_profile(db, st)


@router.patch("/{course_id}/students/{student_id}", response_model=StudentOut)
async def update_student(
    course_id: int,
    student_id: int,
    payload: StudentUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_course_write(course_id, user, db)
    st = await db.get(Student, student_id)
    if st is None or st.course_id != course_id:
        raise HTTPException(status_code=404, detail="Şagird tapılmadı")
    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(status_code=400, detail="Yenilənəcək sahə yoxdur")
    for key, value in data.items():
        setattr(st, key, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=400, detail="Bu kursda eyni 6 rəqəmli kod artıq mövcuddur") from exc
    await db.refresh(st)
    login_user = await db.scalar(select(User).where(User.linked_student_id == st.id))
    return StudentOut(
        id=st.id,
        course_id=st.course_id,
        student_number=st.student_number,
        full_name=st.full_name,
        created_at=st.created_at,
        login_user_id=login_user.id if login_user else None,
        login_email=login_user.email if login_user else None,
    )


@router.delete("/{course_id}/students/{student_id}")
async def delete_student(
    course_id: int,
    student_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_course_write(course_id, user, db)
    st = await db.get(Student, student_id)
    if st is None or st.course_id != course_id:
        raise HTTPException(status_code=404, detail="Şagird tapılmadı")
    login_user = await db.scalar(select(User).where(User.linked_student_id == student_id))
    if login_user is not None:
        login_user.linked_student_id = None
        await db.delete(login_user)
    await db.execute(update(ScanResult).where(ScanResult.student_id == student_id).values(student_id=None))
    try:
        await db.delete(st)
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Şagird silinə bilmədi — əlaqəli qeydlər qalıb.") from exc
    return {"ok": True}


@router.delete("/{course_id}/students/{student_id}/login")
async def delete_student_login(
    course_id: int,
    student_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_course_write(course_id, user, db)
    st = await db.get(Student, student_id)
    if st is None or st.course_id != course_id:
        raise HTTPException(status_code=404, detail="Şagird tapılmadı")
    login_user = await db.scalar(select(User).where(User.linked_student_id == student_id))
    if login_user is None:
        raise HTTPException(status_code=404, detail="Kabinet hesabı yoxdur")
    await db.delete(login_user)
    await db.commit()
    return {"ok": True}


@router.post("/{course_id}/students/{student_id}/reset-password")
async def reset_student_password(
    course_id: int,
    student_id: int,
    payload: StudentPasswordReset,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_course_write(course_id, user, db)
    st = await db.get(Student, student_id)
    if st is None or st.course_id != course_id:
        raise HTTPException(status_code=404, detail="Şagird tapılmadı")
    login_user = await db.scalar(select(User).where(User.linked_student_id == student_id))
    if login_user is None:
        raise HTTPException(status_code=404, detail="Kabinet hesabı yoxdur")
    login_user.password_hash = hash_password(payload.password)
    await db.commit()
    return {"ok": True}


@router.post("/{course_id}/students", response_model=StudentOut)
async def add_student(
    course_id: int,
    payload: StudentCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_course_write(course_id, user, db)
    number = payload.student_number
    if not number:
        try:
            number = await allocate_course_student_number(db, course_id)
        except RuntimeError as exc:
            raise HTTPException(status_code=500, detail="Şagird kodu yaradıla bilmədi") from exc
    # Kurssuz eyni kodlu şagird varsa — kursa yaz
    orphan = await db.scalar(
        select(Student).where(
            Student.course_id.is_(None),
            Student.student_number == number,
        )
    )
    if orphan is not None:
        orphan.course_id = course_id
        orphan.student_number = number
        if payload.full_name.strip():
            orphan.full_name = payload.full_name.strip()
        if payload.grade_level is not None:
            orphan.grade_level = payload.grade_level
        if payload.language_section is not None:
            orphan.language_section = payload.language_section
        try:
            await db.commit()
        except IntegrityError as exc:
            await db.rollback()
            raise HTTPException(
                status_code=400,
                detail="Bu kursda eyni 6 rəqəmli kod artıq mövcuddur",
            ) from exc
        await db.refresh(orphan)
        return StudentOut.model_validate(orphan)

    entity = Student(
        course_id=course_id,
        student_number=number,
        full_name=payload.full_name,
        grade_level=payload.grade_level,
        language_section=payload.language_section,
    )
    db.add(entity)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Bu kursda eyni 6 rəqəmli kod artıq mövcuddur",
        ) from exc
    await db.refresh(entity)
    return StudentOut.model_validate(entity)


@router.post("/{course_id}/students/{student_id}/login", response_model=UserOut)
async def create_student_login(
    course_id: int,
    student_id: int,
    payload: StudentLoginCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Kurs şagirdi üçün kabinet (login) hesabı — qeydiyyat + istifadəçi bir yerdə idarə olunur."""
    await ensure_course_write(course_id, user, db)
    st = await db.get(Student, student_id)
    if st is None or st.course_id != course_id:
        raise HTTPException(status_code=404, detail="Şagird tapılmadı")
    taken = await db.scalar(select(User).where(User.linked_student_id == student_id))
    if taken is not None:
        raise HTTPException(status_code=400, detail="Bu şagirdin artıq kabinet hesabı var")
    exists = await db.scalar(select(User).where(User.email == payload.email))
    if exists:
        raise HTTPException(status_code=400, detail="Bu e-poçt artıq qeydiyyatdadır")
    display_name = (payload.full_name or st.full_name).strip()
    login_user = User(
        email=payload.email,
        full_name=display_name,
        password_hash=hash_password(payload.password),
        role=UserRole.STUDENT,
        linked_student_id=student_id,
    )
    db.add(login_user)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=400, detail="Kabinet yaradılmadı — e-poçt və ya şagird bağlantısı artıq mövcuddur") from exc
    await db.refresh(login_user)
    return UserOut.model_validate(login_user)


@router.post("/{course_id}/students/bulk", response_model=dict)
async def add_students_bulk(
    course_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_course_write(course_id, user, db)
    content = (await file.read()).decode("utf-8")
    reader = csv.DictReader(StringIO(content))
    count = 0
    for row in reader:
        grade_raw = (row.get("grade_level") or row.get("sinif") or "").strip()
        lang_raw = (row.get("language_section") or row.get("bolme") or row.get("section") or "").strip()
        grade_level = int(grade_raw) if grade_raw.isdigit() else None
        language_section = None
        if lang_raw:
            s = lang_raw.lower()
            if s in ("az", "azərbaycan", "azerbaycan", "a"):
                language_section = "az"
            elif s in ("rus", "ru", "r"):
                language_section = "rus"
        payload = StudentCreate(
            student_number=row["student_number"],
            full_name=row["full_name"],
            grade_level=grade_level,
            language_section=language_section,
        )
        db.add(
            Student(
                course_id=course_id,
                student_number=payload.student_number,
                full_name=payload.full_name,
                grade_level=payload.grade_level,
                language_section=payload.language_section,
            )
        )
        count += 1
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=400,
            detail="CSV-də təkrarlanan və ya mövcud şagird kodu var",
        ) from exc
    return {"inserted": count}
