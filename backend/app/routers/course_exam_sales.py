"""N1: kurs imtahan listing/qiymət — feature flag OFF olanda 404."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import ensure_course_access, ensure_course_write, get_current_user
from app.models.entities import (
    BookletCatalogItem,
    CourseExamListing,
    ExamSession,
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
)
from app.services import course_exam_listings as svc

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
    cat = await db.get(BookletCatalogItem, int(row.catalog_item_id))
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
        catalog_item_id=int(row.catalog_item_id),
        session_id=int(row.session_id),
        exam_type_slug=row.exam_type_slug,
        default_price_amount=float(row.default_price_amount or 0),
        currency=row.currency,
        is_active=bool(row.is_active),
        created_by_id=row.created_by_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
        title=cat.title if cat else None,
        grade_level=cat.grade_level if cat else None,
        language_section=cat.language_section if cat else None,
        session_title=sess.title if sess else None,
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
