"""N1: kurs imtahan listing/qiymət — feature flag OFF olanda 404."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import ensure_course_access, ensure_course_write, get_current_user
from app.models.entities import (
    BookletCatalogItem,
    CourseExamListing,
    ExamSaleApplication,
    Exam,
    ExamSession,
    Student,
    User,
    UserRole,
)
from app.schemas.course_exam_sales import (
    CourseExamEligibleOut,
    CourseExamGradePriceOut,
    CourseExamGradePriceUpsert,
    CourseExamListingCreate,
    CourseExamListingOut,
    CourseExamListingPatch,
    CourseExamResolvedPriceOut,
    CourseExamTime,
)
from app.schemas.exam_sale_applications import (
    ExamSaleApplicationCancel,
    ExamSaleApplicationCreate,
    ExamSaleApplicationOut,
    ExamSaleApplicationReject,
    ExamSaleParticipantOut,
)
from app.schemas.exam_sale_marketplace import (
    MarketplaceCompareOut,
    MarketplaceCourseDetailOut,
    MarketplaceCourseOut,
    MarketplaceListingOut,
)
from app.services import course_exam_listings as svc
from app.services import exam_sale_applications as app_svc
from app.services import exam_sale_marketplace as market_svc
from app.services import seating
from app.services.storage import StorageService

router = APIRouter(prefix="/api/course-exam-sales", tags=["course-exam-sales"])

_STAFF = (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)


def _require_flag() -> None:
    if not get_settings().course_exam_b2c_sales_enabled:
        raise HTTPException(status_code=404, detail="Kurs imtahan satışı aktiv deyil")


def _require_staff(user: User) -> None:
    if user.role not in _STAFF:
        raise HTTPException(status_code=403, detail="Forbidden")


async def _staff_course_read(course_id: int, user: User, db: AsyncSession):
    _require_flag()
    _require_staff(user)
    return await ensure_course_access(course_id, user, db)


async def _staff_course_write(course_id: int, user: User, db: AsyncSession):
    _require_flag()
    _require_staff(user)
    return await ensure_course_write(course_id, user, db)


async def _listing_or_404(db: AsyncSession, listing_id: int) -> CourseExamListing:
    row = await db.get(CourseExamListing, listing_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Listing tapılmadı")
    return row


async def _listing_out(db: AsyncSession, row: CourseExamListing) -> CourseExamListingOut:
    exam = await db.get(Exam, int(row.exam_id)) if getattr(row, "exam_id", None) else None
    cat = await db.get(BookletCatalogItem, int(row.catalog_item_id)) if row.catalog_item_id else None
    if exam is None and cat is not None:
        exam = await db.get(Exam, int(cat.exam_id))
    sess = await db.get(ExamSession, int(row.session_id))
    grades = await svc.list_grade_prices(db, int(row.id))
    grade_out: list[CourseExamGradePriceOut] = []
    for g in grades:
        resolved, _src = svc.resolve_listing_price(
            float(row.default_price_amount or 0), grades, int(g.grade_level)
        )
        grade_out.append(
            CourseExamGradePriceOut(
                grade_level=int(g.grade_level),
                price_amount=float(g.price_amount),
                resolved_price_amount=resolved,
            )
        )
    return CourseExamListingOut(
        id=int(row.id),
        course_id=int(row.course_id),
        exam_id=int(row.exam_id),
        catalog_item_id=int(row.catalog_item_id) if row.catalog_item_id else None,
        session_id=int(row.session_id),
        exam_type_slug=row.exam_type_slug,
        default_price_amount=float(row.default_price_amount or 0),
        currency=row.currency,
        is_active=bool(row.is_active),
        created_by_id=row.created_by_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
        title=(exam.title if exam else None) or (cat.title if cat else None),
        grade_level=exam.grade_level if exam and exam.grade_level is not None else (cat.grade_level if cat else None),
        language_section=(exam.language_section if exam else None) or (cat.language_section if cat else None),
        session_title=sess.title if sess else None,
        has_pdf=bool(exam and (exam.external_booklet_object_key or "").strip()),
        grade_prices=grade_out,
        entitlement_valid=await svc.listing_entitlement_valid(db, row),
    )


@router.get("/courses/{course_id}/eligible", response_model=list[CourseExamEligibleOut])
async def list_eligible(
    course_id: int,
    session_id: int | None = Query(None),
    exam_type_slug: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _staff_course_read(course_id, user, db)
    rows = await svc.list_eligible_catalog(
        db, course_id, session_id=session_id, exam_type_slug=exam_type_slug
    )
    return [CourseExamEligibleOut(**r) for r in rows]


@router.put("/courses/{course_id}/exams/{exam_id}/time", response_model=CourseExamTime)
async def set_exam_time(
    course_id: int,
    exam_id: int,
    body: CourseExamTime,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _staff_course_write(course_id, user, db)
    if user.role != UserRole.MANAGER:
        raise HTTPException(status_code=403, detail="Vaxtı yalnız kursun meneceri təyin edir")
    at = await svc.set_course_exam_time(db, course_id, exam_id, body.starts_at)
    await db.commit()
    return CourseExamTime(starts_at=at)


@router.get("/courses/{course_id}/listings", response_model=list[CourseExamListingOut])
async def list_listings(
    course_id: int,
    session_id: int | None = Query(None),
    exam_type_slug: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _staff_course_read(course_id, user, db)
    rows = await svc.list_course_listings(
        db, course_id, session_id=session_id, exam_type_slug=exam_type_slug
    )
    return [await _listing_out(db, r) for r in rows]


@router.post("/courses/{course_id}/listings", response_model=CourseExamListingOut)
async def create_listing(
    course_id: int,
    body: CourseExamListingCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _staff_course_write(course_id, user, db)
    row = await svc.create_listing(
        db,
        course_id=course_id,
        exam_id=body.exam_id,
        catalog_item_id=body.catalog_item_id,
        default_price_amount=body.default_price_amount,
        currency=body.currency,
        created_by_id=user.id,
        is_active=body.is_active,
    )
    await db.commit()
    await db.refresh(row)
    return await _listing_out(db, row)


@router.get("/listings/{listing_id}", response_model=CourseExamListingOut)
async def get_listing(
    listing_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await _listing_or_404(db, listing_id)
    await _staff_course_read(int(row.course_id), user, db)
    return await _listing_out(db, row)


@router.patch("/listings/{listing_id}", response_model=CourseExamListingOut)
async def patch_listing(
    listing_id: int,
    body: CourseExamListingPatch,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await _listing_or_404(db, listing_id)
    await _staff_course_write(int(row.course_id), user, db)
    await svc.patch_listing(
        db,
        row,
        default_price_amount=body.default_price_amount,
        currency=body.currency,
        is_active=body.is_active,
    )
    await db.commit()
    await db.refresh(row)
    return await _listing_out(db, row)


@router.put("/listings/{listing_id}/grade-prices/{grade_level}", response_model=CourseExamListingOut)
async def upsert_grade_price(
    listing_id: int,
    grade_level: int,
    body: CourseExamGradePriceUpsert,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await _listing_or_404(db, listing_id)
    await _staff_course_write(int(row.course_id), user, db)
    await svc.upsert_grade_price(
        db, row, grade_level=grade_level, price_amount=body.price_amount
    )
    await db.commit()
    await db.refresh(row)
    return await _listing_out(db, row)


@router.delete("/listings/{listing_id}/grade-prices/{grade_level}", response_model=CourseExamListingOut)
async def delete_grade_price(
    listing_id: int,
    grade_level: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await _listing_or_404(db, listing_id)
    await _staff_course_write(int(row.course_id), user, db)
    await svc.delete_grade_price(db, row, grade_level=grade_level)
    await db.commit()
    await db.refresh(row)
    return await _listing_out(db, row)


@router.get("/listings/{listing_id}/price", response_model=CourseExamResolvedPriceOut)
async def resolve_price(
    listing_id: int,
    grade_level: int = Query(..., ge=1, le=11),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await _listing_or_404(db, listing_id)
    await _staff_course_read(int(row.course_id), user, db)
    grades = await svc.list_grade_prices(db, int(row.id))
    amount, source = svc.resolve_listing_price(
        float(row.default_price_amount or 0), grades, grade_level
    )
    return CourseExamResolvedPriceOut(
        listing_id=int(row.id),
        course_id=int(row.course_id),
        grade_level=int(grade_level),
        price_amount=amount,
        currency=row.currency,
        source=source,
    )


async def _app_out(
    db: AsyncSession, row: ExamSaleApplication, *, include_fin: bool
) -> ExamSaleApplicationOut:
    checked = await app_svc.application_checked_in_at(db, row)
    return ExamSaleApplicationOut(
        **app_svc.application_out_dict(row, include_fin=include_fin, checked_in_at=checked)
    )


@router.get("/marketplace/courses", response_model=list[MarketplaceCourseOut])
async def marketplace_courses(
    q: str | None = Query(None, max_length=120),
    region_id: int | None = Query(None),
    area_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Şagird: region/ərazi və ya ad axtarışı ilə kurslar."""
    student = await _require_student(user, db)
    # Profil default-ları: caller preferred_* göndərir; boş q axtarışında region məcburi deyil
    rows = await market_svc.list_marketplace_courses(
        db, q=q, region_id=region_id, area_id=area_id, student=student
    )
    return [MarketplaceCourseOut(**r) for r in rows]


@router.get("/marketplace/courses/{course_id}", response_model=MarketplaceCourseDetailOut)
async def marketplace_course_detail(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    student = await _require_student(user, db)
    return MarketplaceCourseDetailOut(**await market_svc.get_marketplace_course(db, course_id, student))


@router.get("/marketplace/courses/{course_id}/logo")
async def marketplace_course_logo(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_student(user, db)
    key, content_type = await market_svc.get_marketplace_course_logo(db, course_id)
    try:
        data = StorageService().get_bytes(get_settings().minio_bucket_uploads, key)
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Logo oxuna bilmədi") from exc
    return Response(content=data, media_type=content_type)


@router.get(
    "/marketplace/courses/{course_id}/listings",
    response_model=list[MarketplaceListingOut],
)
async def marketplace_course_listings(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    student = await _require_student(user, db)
    rows = await market_svc.list_marketplace_listings(db, course_id=course_id, student=student)
    return [MarketplaceListingOut(**r) for r in rows]


@router.get(
    "/marketplace/listings/{listing_id}/compare",
    response_model=list[MarketplaceCompareOut],
)
async def marketplace_compare_listing(
    listing_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    student = await _require_student(user, db)
    rows = await market_svc.compare_listing_offers(db, listing_id=listing_id, student=student)
    return [MarketplaceCompareOut(**r) for r in rows]


async def _require_student(user: User, db: AsyncSession) -> Student:
    _require_flag()
    if user.role != UserRole.STUDENT or user.linked_student_id is None:
        raise HTTPException(status_code=403, detail="Bu əməliyyat yalnız şagird üçündür")
    student = await db.get(Student, user.linked_student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Şagird qeydiyyatı tapılmadı")
    return student


async def _application_or_404(db: AsyncSession, application_id: int) -> ExamSaleApplication:
    row = await db.get(ExamSaleApplication, application_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Müraciət tapılmadı")
    return row


@router.post("/applications", response_model=ExamSaleApplicationOut)
async def create_application(
    body: ExamSaleApplicationCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    student = await _require_student(user, db)
    row = await app_svc.create_application(db, listing_id=body.listing_id, user=user, student=student)
    await db.commit()
    await db.refresh(row)
    return await _app_out(db, row, include_fin=True)


@router.get("/applications/mine", response_model=list[ExamSaleApplicationOut])
async def list_my_applications(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_student(user, db)
    rows = await app_svc.list_student_applications(db, int(user.id))
    return [await _app_out(db, r, include_fin=True) for r in rows]


@router.post("/applications/{application_id}/cancel", response_model=ExamSaleApplicationOut)
async def cancel_application(
    application_id: int,
    body: ExamSaleApplicationCancel | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_flag()
    row = await _application_or_404(db, application_id)
    reason = body.reason if body else None
    try:
        if user.role == UserRole.STUDENT:
            if int(row.user_id) != int(user.id):
                raise HTTPException(status_code=403, detail="Forbidden")
            if row.status == "confirmed":
                raise HTTPException(
                    status_code=403, detail="Təsdiqlənmiş müraciəti şagird ləğv edə bilməz"
                )
            row = await app_svc.cancel_pending_application(
                db, application_id=application_id, actor=user, reason=reason
            )
        else:
            await _staff_course_write(int(row.course_id), user, db)
            if row.status == "confirmed":
                row = await app_svc.cancel_confirmed_application(
                    db, application_id=application_id, actor=user, reason=reason
                )
            else:
                row = await app_svc.cancel_pending_application(
                    db, application_id=application_id, actor=user, reason=reason
                )
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    await db.refresh(row)
    include_fin = user.role != UserRole.STUDENT or int(row.user_id) == int(user.id)
    return await _app_out(db, row, include_fin=include_fin)


@router.get("/courses/{course_id}/applications", response_model=list[ExamSaleApplicationOut])
async def list_course_applications(
    course_id: int,
    status: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _staff_course_read(course_id, user, db)
    rows = await app_svc.list_course_applications(db, course_id, status=status)
    return [await _app_out(db, r, include_fin=True) for r in rows]


@router.get("/applications/{application_id}", response_model=ExamSaleApplicationOut)
async def get_application(
    application_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_flag()
    row = await _application_or_404(db, application_id)
    if user.role == UserRole.STUDENT:
        if int(row.user_id) != int(user.id):
            raise HTTPException(status_code=403, detail="Forbidden")
        return await _app_out(db, row, include_fin=True)
    await _staff_course_read(int(row.course_id), user, db)
    return await _app_out(db, row, include_fin=True)


@router.post("/applications/{application_id}/confirm", response_model=ExamSaleApplicationOut)
async def confirm_application(
    application_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await _application_or_404(db, application_id)
    await _staff_course_write(int(row.course_id), user, db)
    try:
        row = await app_svc.confirm_application(db, application_id=application_id, actor=user)
        await seating.auto_assign(db, int(row.course_id), order_id=int(row.ticket_order_id))
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    await db.refresh(row)
    return await _app_out(db, row, include_fin=True)


@router.post("/applications/{application_id}/reject", response_model=ExamSaleApplicationOut)
async def reject_application(
    application_id: int,
    body: ExamSaleApplicationReject | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await _application_or_404(db, application_id)
    await _staff_course_write(int(row.course_id), user, db)
    reason = body.reason if body else None
    row = await app_svc.reject_application(
        db, application_id=application_id, actor=user, reason=reason
    )
    await db.commit()
    await db.refresh(row)
    return await _app_out(db, row, include_fin=True)


@router.get("/courses/{course_id}/participants", response_model=list[ExamSaleParticipantOut])
async def list_participants(
    course_id: int,
    exam_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _staff_course_read(course_id, user, db)
    rows = await app_svc.list_confirmed_participants(db, course_id, exam_id=exam_id)
    out: list[ExamSaleParticipantOut] = []
    for r in rows:
        out.append(
            ExamSaleParticipantOut(
                application_id=int(r.id),
                course_id=int(r.course_id),
                exam_id=int(r.exam_id),
                student_id=int(r.student_id),
                student_full_name=r.student_full_name,
                fin_code=r.fin_code,
                grade_level=int(r.grade_level),
                price_amount=float(r.price_amount or 0),
                currency=r.currency,
                ticket_order_id=r.ticket_order_id,
                confirmed_at=r.confirmed_at,
                checked_in_at=await app_svc.application_checked_in_at(db, r),
            )
        )
    return out

