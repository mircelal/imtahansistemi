"""N4: admin B2C monitorinq — kassa/resale/B2B gəlirindən ayrı."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    Area,
    BookletCatalogItem,
    Course,
    CourseExamListing,
    Exam,
    ExamSaleApplication,
    ExamSaleApplicationStatus,
    ExamSession,
    Region,
    User,
)
from app.services.course_exam_listings import (
    list_grade_prices,
    listing_entitlement_valid,
    resolve_listing_price,
)

SOURCE = "course_exam_b2c"


async def _region_name(db: AsyncSession, region_id: int | None) -> str | None:
    if region_id is None:
        return None
    row = await db.get(Region, int(region_id))
    return row.name if row else None


async def _area_name(db: AsyncSession, area_id: int | None) -> str | None:
    if area_id is None:
        return None
    row = await db.get(Area, int(area_id))
    return row.name if row else None


async def _user_name(db: AsyncSession, user_id: int | None) -> str | None:
    if user_id is None:
        return None
    row = await db.get(User, int(user_id))
    return row.full_name if row else None


async def admin_b2c_stats(db: AsyncSession) -> dict:
    active_listings = int(
        await db.scalar(
            select(func.count()).select_from(CourseExamListing).where(
                CourseExamListing.is_active.is_(True)
            )
        )
        or 0
    )
    selling_courses = int(
        await db.scalar(
            select(func.count(func.distinct(CourseExamListing.course_id))).where(
                CourseExamListing.is_active.is_(True)
            )
        )
        or 0
    )

    async def _status_count(status: str) -> int:
        return int(
            await db.scalar(
                select(func.count())
                .select_from(ExamSaleApplication)
                .where(ExamSaleApplication.status == status)
            )
            or 0
        )

    pending = await _status_count(ExamSaleApplicationStatus.PENDING.value)
    confirmed = await _status_count(ExamSaleApplicationStatus.CONFIRMED.value)
    rejected = await _status_count(ExamSaleApplicationStatus.REJECTED.value)
    cancelled = await _status_count(ExamSaleApplicationStatus.CANCELLED.value)
    total = pending + confirmed + rejected + cancelled
    return {
        "active_listings": active_listings,
        "selling_courses": selling_courses,
        "applications_total": total,
        "confirmed_participants": confirmed,
        "pending_applications": pending,
        "rejected_applications": rejected,
        "cancelled_applications": cancelled,
        "source": SOURCE,
    }


async def admin_list_listings(
    db: AsyncSession,
    *,
    course_id: int | None = None,
    session_id: int | None = None,
    exam_id: int | None = None,
    region_id: int | None = None,
    area_id: int | None = None,
    exam_type_slug: str | None = None,
    grade_level: int | None = None,
    is_active: bool | None = None,
    q: str | None = None,
    limit: int = 200,
) -> list[dict]:
    stmt = (
        select(CourseExamListing, Course, BookletCatalogItem, ExamSession, Exam)
        .join(Course, Course.id == CourseExamListing.course_id)
        .join(BookletCatalogItem, BookletCatalogItem.id == CourseExamListing.catalog_item_id)
        .outerjoin(ExamSession, ExamSession.id == CourseExamListing.session_id)
        .outerjoin(Exam, Exam.id == BookletCatalogItem.exam_id)
        .order_by(CourseExamListing.id.desc())
    )
    if course_id is not None:
        stmt = stmt.where(CourseExamListing.course_id == int(course_id))
    if session_id is not None:
        stmt = stmt.where(CourseExamListing.session_id == int(session_id))
    if exam_id is not None:
        stmt = stmt.where(BookletCatalogItem.exam_id == int(exam_id))
    if region_id is not None:
        stmt = stmt.where(Course.region_id == int(region_id))
    if area_id is not None:
        stmt = stmt.where(Course.area_id == int(area_id))
    if exam_type_slug:
        stmt = stmt.where(CourseExamListing.exam_type_slug == exam_type_slug.strip())
    if grade_level is not None:
        stmt = stmt.where(BookletCatalogItem.grade_level == int(grade_level))
    if is_active is not None:
        stmt = stmt.where(CourseExamListing.is_active.is_(bool(is_active)))
    search = (q or "").strip()
    if search:
        needle = f"%{search}%"
        stmt = stmt.where(
            or_(
                Course.name.ilike(needle),
                BookletCatalogItem.title.ilike(needle),
                Exam.title.ilike(needle),
            )
        )

    rows = list((await db.execute(stmt.limit(max(1, min(int(limit), 500))))).all())
    out: list[dict] = []
    for listing, course, cat, session, exam in rows:
        grades = await list_grade_prices(db, int(listing.id))
        grade_out = []
        for g in grades:
            resolved, _src = resolve_listing_price(
                float(listing.default_price_amount or 0), grades, int(g.grade_level)
            )
            grade_out.append(
                {
                    "grade_level": int(g.grade_level),
                    "price_amount": float(g.price_amount),
                    "resolved_price_amount": float(resolved),
                }
            )
        out.append(
            {
                "listing_id": int(listing.id),
                "course_id": int(course.id),
                "course_name": course.name,
                "region_id": course.region_id,
                "region_name": await _region_name(db, course.region_id),
                "area_id": course.area_id,
                "area_name": await _area_name(db, course.area_id),
                "catalog_item_id": int(cat.id),
                "exam_id": int(cat.exam_id) if cat.exam_id is not None else None,
                "exam_title": (exam.title if exam else None) or cat.title,
                "session_id": int(listing.session_id),
                "session_title": session.title if session else None,
                "exam_type_slug": listing.exam_type_slug,
                "grade_level": int(cat.grade_level) if cat.grade_level is not None else None,
                "default_price_amount": float(listing.default_price_amount or 0),
                "currency": listing.currency or "AZN",
                "is_active": bool(listing.is_active),
                "entitlement_valid": await listing_entitlement_valid(db, listing),
                "grade_prices": grade_out,
                "created_by_id": listing.created_by_id,
                "created_at": listing.created_at,
                "updated_at": listing.updated_at,
            }
        )
    return out


async def admin_list_applications(
    db: AsyncSession,
    *,
    status: str | None = None,
    course_id: int | None = None,
    exam_id: int | None = None,
    session_id: int | None = None,
    region_id: int | None = None,
    area_id: int | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    q: str | None = None,
    include_fin: bool = False,
    limit: int = 200,
) -> list[dict]:
    stmt = (
        select(ExamSaleApplication, Course, Exam, CourseExamListing, ExamSession)
        .join(Course, Course.id == ExamSaleApplication.course_id)
        .outerjoin(Exam, Exam.id == ExamSaleApplication.exam_id)
        .outerjoin(CourseExamListing, CourseExamListing.id == ExamSaleApplication.listing_id)
        .outerjoin(ExamSession, ExamSession.id == CourseExamListing.session_id)
        .order_by(ExamSaleApplication.id.desc())
    )
    if status:
        stmt = stmt.where(ExamSaleApplication.status == status.strip().lower())
    if course_id is not None:
        stmt = stmt.where(ExamSaleApplication.course_id == int(course_id))
    if exam_id is not None:
        stmt = stmt.where(ExamSaleApplication.exam_id == int(exam_id))
    if session_id is not None:
        stmt = stmt.where(CourseExamListing.session_id == int(session_id))
    if region_id is not None:
        stmt = stmt.where(Course.region_id == int(region_id))
    if area_id is not None:
        stmt = stmt.where(Course.area_id == int(area_id))
    if date_from is not None:
        stmt = stmt.where(ExamSaleApplication.created_at >= date_from)
    if date_to is not None:
        stmt = stmt.where(ExamSaleApplication.created_at <= date_to)
    search = (q or "").strip()
    if search:
        needle = f"%{search}%"
        clauses = [
            ExamSaleApplication.student_full_name.ilike(needle),
            Course.name.ilike(needle),
            Exam.title.ilike(needle),
        ]
        if include_fin:
            clauses.append(ExamSaleApplication.fin_code.ilike(needle))
        stmt = stmt.where(or_(*clauses))

    rows = list((await db.execute(stmt.limit(max(1, min(int(limit), 500))))).all())
    out: list[dict] = []
    for app, course, exam, listing, session in rows:
        out.append(
            {
                "id": int(app.id),
                "listing_id": int(app.listing_id),
                "course_id": int(app.course_id),
                "course_name": course.name if course else None,
                "region_id": course.region_id if course else None,
                "region_name": await _region_name(db, course.region_id if course else None),
                "area_id": course.area_id if course else None,
                "area_name": await _area_name(db, course.area_id if course else None),
                "exam_id": int(app.exam_id),
                "exam_title": exam.title if exam else None,
                "session_id": int(listing.session_id) if listing else None,
                "session_title": session.title if session else None,
                "student_id": int(app.student_id),
                "student_full_name": app.student_full_name,
                "fin_code": app.fin_code if include_fin else None,
                "grade_level": int(app.grade_level),
                "price_amount": float(app.price_amount or 0),
                "currency": app.currency or "AZN",
                "status": app.status,
                "reject_reason": app.reject_reason,
                "cancel_reason": app.cancel_reason,
                "ticket_id": app.ticket_id,
                "ticket_order_id": app.ticket_order_id,
                "confirmed_at": app.confirmed_at,
                "confirmed_by_id": app.confirmed_by_id,
                "confirmed_by_name": await _user_name(db, app.confirmed_by_id),
                "rejected_at": app.rejected_at,
                "rejected_by_id": app.rejected_by_id,
                "rejected_by_name": await _user_name(db, app.rejected_by_id),
                "cancelled_at": app.cancelled_at,
                "cancelled_by_id": app.cancelled_by_id,
                "cancelled_by_name": await _user_name(db, app.cancelled_by_id),
                "created_at": app.created_at,
                "updated_at": app.updated_at,
                "source": SOURCE,
            }
        )
    return out
