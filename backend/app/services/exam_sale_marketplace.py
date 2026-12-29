"""N3: şagird B2C imtahan marketplace — region/axtarış/listing. Online imtahan deyil."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    Area,
    Course,
    CourseExamListing,
    CourseExamListingGradePrice,
    Exam,
    ExamB2cSaleCourse,
    ExamSaleApplication,
    ExamSession,
    Region,
    Student,
)
from app.services.course_exam_listings import (
    exam_is_b2c_sellable,
    exam_offered_to_course,
    list_grade_prices,
    resolve_listing_price,
)
from app.services.datetime_utils import as_utc_aware
from app.services.ticket_event import course_tickets, ticket_sitting


def _listing_offered_to_course():
    return or_(
        Exam.b2c_sale_all_courses.is_(True),
        exists().where(
            ExamB2cSaleCourse.exam_id == Exam.id,
            ExamB2cSaleCourse.course_id == CourseExamListing.course_id,
        ),
    )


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


def _active_listing_exists_subq():
    """Aktiv listing + satışa yayımlanmış imtahan. PDF entitlement tələb olunmur."""
    return (
        select(CourseExamListing.course_id)
        .join(Exam, Exam.id == CourseExamListing.exam_id)
        .where(
            CourseExamListing.is_active.is_(True),
            Exam.is_active.is_(True),
            Exam.b2c_sale_published.is_(True),
            _listing_offered_to_course(),
        )
        .distinct()
    )


def _section_matches(exam: Exam, student: Student) -> bool:
    want = getattr(student, "language_section", None)
    have = getattr(exam, "language_section", None)
    return not want or not have or want == have


async def _course_exam_ids(db: AsyncSession, course_id: int, student: Student | None) -> list[int]:
    stmt = (
        select(Exam.id)
        .join(CourseExamListing, CourseExamListing.exam_id == Exam.id)
        .where(
            CourseExamListing.course_id == int(course_id),
            CourseExamListing.is_active.is_(True),
            Exam.is_active.is_(True),
            Exam.b2c_sale_published.is_(True),
            _listing_offered_to_course(),
        )
    )
    if student is not None:
        if student.grade_level is None:
            return []
        stmt = stmt.where(Exam.session_id.isnot(None), Exam.grade_level == int(student.grade_level))
        section = getattr(student, "language_section", None)
        if section:
            stmt = stmt.where(
                or_(Exam.language_section.is_(None), Exam.language_section == "", Exam.language_section == section)
            )
    return [int(i) for i in (await db.scalars(stmt)).all()]


async def _course_out(db: AsyncSession, c: Course, exam_ids: list[int]) -> dict:
    return {
        "course_id": int(c.id),
        "course_name": c.name,
        "address": c.address,
        "phone": c.phone,
        "region_id": c.region_id,
        "region_name": await _region_name(db, c.region_id),
        "area_id": c.area_id,
        "area_name": await _area_name(db, c.area_id),
        "active_listing_count": len(exam_ids),
        "latitude": c.latitude,
        "longitude": c.longitude,
        "description": c.description,
        "has_logo": bool(c.logo_object_key),
        "exam_ids": sorted(set(exam_ids)),
    }


async def list_marketplace_courses(
    db: AsyncSession,
    *,
    q: str | None,
    region_id: int | None,
    area_id: int | None,
    student: Student | None = None,
) -> list[dict]:
    """Ad axtarışı ərazi filtrini keçir; region seçilibsə regiona görə, seçilməyibsə bütün aktiv kurslar."""
    search = (q or "").strip()
    subq = _active_listing_exists_subq()
    stmt = (
        select(Course)
        .where(
            Course.is_active.is_(True),
            Course.id.in_(subq),
        )
    )
    if search:
        stmt = stmt.where(Course.name.ilike(f"%{search}%")).order_by(Course.name.asc())
    elif region_id is None:
        stmt = stmt.order_by(Course.name.asc())
    else:
        stmt = stmt.where(
            Course.region_id.isnot(None),
            Course.region_id == int(region_id),
        )
        if area_id is not None:
            stmt = stmt.order_by(
                (Course.area_id == int(area_id)).desc(),
                Course.name.asc(),
            )
        else:
            stmt = stmt.order_by(Course.name.asc())

    courses = list((await db.scalars(stmt.limit(100))).all())
    out: list[dict] = []
    for c in courses:
        exam_ids = await _course_exam_ids(db, int(c.id), student)
        if student is not None and student.grade_level is not None and not exam_ids:
            continue
        out.append(await _course_out(db, c, exam_ids))
    return out


async def get_marketplace_course(db: AsyncSession, course_id: int, student: Student | None = None) -> dict:
    course = await db.get(Course, int(course_id))
    if course is None or not course.is_active:
        raise HTTPException(status_code=404, detail="Kurs tapılmadı")
    return await _course_out(db, course, await _course_exam_ids(db, int(course.id), student))


async def get_marketplace_course_logo(db: AsyncSession, course_id: int) -> tuple[str, str]:
    course = await db.scalar(
        select(Course).where(
            Course.id == int(course_id),
            Course.is_active.is_(True),
            Course.id.in_(_active_listing_exists_subq()),
        )
    )
    if course is None or not course.logo_object_key:
        raise HTTPException(status_code=404, detail="Logo yoxdur")
    return course.logo_object_key, course.logo_content_type or "image/png"


async def _student_app_status(
    db: AsyncSession, *, student_id: int, course_id: int, exam_id: int
) -> str | None:
    row = await db.scalar(
        select(ExamSaleApplication)
        .where(
            ExamSaleApplication.student_id == int(student_id),
            ExamSaleApplication.course_id == int(course_id),
            ExamSaleApplication.exam_id == int(exam_id),
            ExamSaleApplication.status.in_(("pending", "confirmed")),
        )
        .order_by(ExamSaleApplication.id.desc())
        .limit(1)
    )
    return row.status if row else None


async def list_marketplace_listings(
    db: AsyncSession,
    *,
    course_id: int,
    student: Student,
) -> list[dict]:
    course = await db.get(Course, int(course_id))
    if course is None or not course.is_active:
        raise HTTPException(status_code=404, detail="Kurs tapılmadı")
    if student.grade_level is None:
        raise HTTPException(status_code=400, detail="Şagirdin sinfi təyin edilməyib")

    rows = (
        await db.execute(
            select(CourseExamListing, ExamSession, Exam)
            .join(Exam, Exam.id == CourseExamListing.exam_id)
            .outerjoin(ExamSession, ExamSession.id == CourseExamListing.session_id)
            .where(
                CourseExamListing.course_id == int(course_id),
                CourseExamListing.is_active.is_(True),
            )
            .order_by(CourseExamListing.id.desc())
        )
    ).all()

    tickets = await course_tickets(db, course_id)
    out: list[dict] = []
    for listing, session, exam in rows:
        if not exam_is_b2c_sellable(exam) or not await exam_offered_to_course(db, exam, int(course_id)):
            continue
        # Şagird yalnız öz sinfinə uyğun listing görür
        if int(exam.grade_level) != int(student.grade_level) or not _section_matches(exam, student):
            continue
        grades = await list_grade_prices(db, int(listing.id))
        price, source = resolve_listing_price(
            float(listing.default_price_amount or 0), grades, int(student.grade_level)
        )
        status = await _student_app_status(
            db,
            student_id=int(student.id),
            course_id=int(course_id),
            exam_id=int(exam.id),
        )
        starts_at, venue, city = ticket_sitting(tickets.get(int(exam.id)), exam)
        out.append(
            {
                "listing_id": int(listing.id),
                "course_id": int(course.id),
                "course_name": course.name,
                "region_id": course.region_id,
                "region_name": await _region_name(db, course.region_id),
                "area_id": course.area_id,
                "area_name": await _area_name(db, course.area_id),
                "catalog_item_id": int(listing.catalog_item_id) if listing.catalog_item_id else None,
                "exam_id": int(exam.id),
                "exam_title": exam.title,
                "session_id": int(listing.session_id),
                "session_title": session.title if session else None,
                "exam_type_slug": listing.exam_type_slug,
                "grade_level": int(exam.grade_level),
                "scheduled_at": as_utc_aware(starts_at),
                "venue": venue or course.address,
                "city": city,
                "price_amount": float(price),
                "currency": listing.currency or "AZN",
                "price_source": source,
                "application_status": status,
            }
        )
    return out


async def compare_listing_offers(
    db: AsyncSession,
    *,
    listing_id: int,
    student: Student,
) -> list[dict]:
    """Eyni imtahanı satan digər kursların qiymət müqayisəsi."""
    base = await db.get(CourseExamListing, int(listing_id))
    if base is None or not base.is_active:
        raise HTTPException(status_code=404, detail="Listing tapılmadı")
    exam = await db.get(Exam, int(base.exam_id))
    if not exam_is_b2c_sellable(exam) or not await exam_offered_to_course(db, exam, int(base.course_id)):
        raise HTTPException(status_code=404, detail="Listing satıla bilməz")
    if student.grade_level is None:
        raise HTTPException(status_code=400, detail="Şagirdin sinfi təyin edilməyib")
    if int(exam.grade_level) != int(student.grade_level):
        raise HTTPException(status_code=400, detail="İmtahan şagirdin sinfinə uyğun deyil")

    rows = (
        await db.execute(
            select(CourseExamListing, Course)
            .join(Course, Course.id == CourseExamListing.course_id)
            .where(
                CourseExamListing.exam_id == int(exam.id),
                CourseExamListing.is_active.is_(True),
                Course.is_active.is_(True),
            )
            .order_by(CourseExamListing.id.asc())
        )
    ).all()

    out: list[dict] = []
    for listing, course in rows:
        if not await exam_offered_to_course(db, exam, int(course.id)):
            continue
        grades = await list_grade_prices(db, int(listing.id))
        price, source = resolve_listing_price(
            float(listing.default_price_amount or 0), grades, int(student.grade_level)
        )
        status = await _student_app_status(
            db,
            student_id=int(student.id),
            course_id=int(course.id),
            exam_id=int(exam.id),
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
                "exam_id": int(exam.id),
                "price_amount": float(price),
                "currency": listing.currency or "AZN",
                "price_source": source,
                "application_status": status,
                "is_current": int(listing.id) == int(listing_id),
            }
        )
    out.sort(key=lambda x: (x["price_amount"], x["course_name"]))
    return out


async def listing_prices_for_linked_student(
    db: AsyncSession, linked_student_id: int | None
) -> dict[int, float]:
    """Menecerin saxladığı aktiv satış qiyməti. Kursu olmayan şagird də görür."""
    if linked_student_id is None:
        return {}
    student = await db.get(Student, int(linked_student_id))
    if student is None:
        return {}
    stmt = (
        select(CourseExamListing, Exam)
        .join(Exam, Exam.id == CourseExamListing.exam_id)
        .where(CourseExamListing.is_active.is_(True))
    )
    if student.course_id is not None:
        stmt = stmt.where(CourseExamListing.course_id == int(student.course_id))
    rows = (await db.execute(stmt)).all()
    listing_ids = [int(listing.id) for listing, _exam in rows]
    grade_map: dict[int, list[CourseExamListingGradePrice]] = {lid: [] for lid in listing_ids}
    if listing_ids:
        grade_rows = (
            await db.scalars(
                select(CourseExamListingGradePrice).where(
                    CourseExamListingGradePrice.listing_id.in_(listing_ids)
                )
            )
        ).all()
        for grade_row in grade_rows:
            grade_map.setdefault(int(grade_row.listing_id), []).append(grade_row)
    out: dict[int, float] = {}
    for listing, exam in rows:
        if not exam_is_b2c_sellable(exam) or not await exam_offered_to_course(
            db, exam, int(listing.course_id)
        ):
            continue
        if (
            student.grade_level is not None
            and exam.grade_level is not None
            and int(exam.grade_level) != int(student.grade_level)
        ):
            continue
        grade = int(student.grade_level or exam.grade_level or 0)
        price, _source = resolve_listing_price(
            float(listing.default_price_amount or 0),
            grade_map.get(int(listing.id), []),
            grade,
        )
        exam_id = int(exam.id)
        price = float(price)
        if exam_id not in out or price < out[exam_id]:
            out[exam_id] = price
    return out


async def listing_price_for_linked_student(
    db: AsyncSession, linked_student_id: int | None, exam_id: int
) -> float | None:
    prices = await listing_prices_for_linked_student(db, linked_student_id)
    return prices.get(int(exam_id))
