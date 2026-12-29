"""Admin xəritəsi: istifadəçilər qeydiyyatdakı ərazi və ya bağlı olduqları kurs üzrə qruplaşır."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.student_course import latest_course_id
from app.models.entities import Area, Course, CourseOperator, Region, Student, User, UserRole

# Ərazilərin təxmini mərkəzləri; siyahıda olmayan ərazi bölgənin mərkəzinə düşür.
_AREA_CENTERS: dict[str, tuple[float, float]] = {
    "yasamal": (40.3886, 49.8131),
    "nasimi": (40.3895, 49.8420),
    "narimanov": (40.4035, 49.8705),
    "xetai": (40.3820, 49.9530),
    "sabail": (40.3550, 49.8350),
    "bineqedi": (40.4650, 49.8270),
    "suraxani": (40.4210, 50.0100),
    "sabuncu": (40.4425, 49.9480),
    "qaradag": (40.3260, 49.7300),
    "pirallahi": (40.4700, 50.3250),
    "sumqayit": (40.5897, 49.6686),
    "xirdalan": (40.4481, 49.7550),
    "gence": (40.6828, 46.3606),
    "naxcivan-seher": (39.2089, 45.4122),
}


def _coords(obj) -> tuple[float, float] | None:
    if obj is None or obj.latitude is None or obj.longitude is None:
        return None
    return (float(obj.latitude), float(obj.longitude))


async def build_user_map(db: AsyncSession) -> dict:
    regions = {r.id: r for r in (await db.scalars(select(Region))).all()}
    areas = {a.id: a for a in (await db.scalars(select(Area))).all()}
    courses = {
        c.id: c
        for c in (await db.scalars(select(Course).where(Course.is_active.is_(True)).order_by(Course.id))).all()
    }
    staff_course: dict[int, Course] = {}
    for c in courses.values():
        staff_course.setdefault(c.manager_id, c)
    for op in (await db.scalars(select(CourseOperator).order_by(CourseOperator.course_id))).all():
        if op.course_id in courses:
            staff_course.setdefault(op.operator_user_id, courses[op.course_id])

    rows = (
        await db.execute(
            select(User, latest_course_id(Student.id))
            .outerjoin(Student, Student.id == User.linked_student_id)
            .where(User.deleted_at.is_(None))
            .order_by(User.full_name, User.id)
        )
    ).all()

    groups: dict[str, dict] = {}
    unplaced: list[dict] = []

    def area_group(region_id: int | None, area_id: int | None) -> dict | None:
        area = areas.get(area_id) if area_id else None
        region = regions.get(area.region_id if area else region_id)
        if region is None:
            return None
        center = _AREA_CENTERS.get(area.slug) if area else None
        if center:
            key, label = f"area-{area.id}", f"{area.name}, {region.name}"
        else:
            center = _coords(region)
            if center is None:
                return None
            key, label = f"region-{region.id}", region.name
        return groups.setdefault(
            key,
            {"key": key, "kind": "area", "label": label, "latitude": center[0], "longitude": center[1], "users": []},
        )

    def course_group(course: Course | None) -> dict | None:
        if course is None:
            return None
        point = _coords(course)
        if point is None:
            return area_group(course.region_id, course.area_id)
        key = f"course-{course.id}"
        return groups.setdefault(
            key,
            {"key": key, "kind": "course", "label": course.name, "latitude": point[0], "longitude": point[1], "users": []},
        )

    for user, student_course_id in rows:
        item = {"id": user.id, "full_name": user.full_name, "role": user.role.value, "email": user.email}
        if user.role == UserRole.STUDENT:
            group = area_group(user.preferred_region_id, user.preferred_area_id) or course_group(
                courses.get(student_course_id)
            )
        else:
            group = course_group(staff_course.get(user.id)) or area_group(
                user.preferred_region_id, user.preferred_area_id
            )
        (group["users"] if group else unplaced).append(item)

    return {"groups": list(groups.values()), "unplaced": unplaced}
