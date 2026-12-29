from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models.entities import CourseRoom, User
from app.routers.course_exam_sales import _staff_course_read, _staff_course_write
from app.services import seating

router = APIRouter(prefix="/api/course-exam-sales/courses/{course_id}/seating", tags=["course-rooms"])


class RoomIn(BaseModel):
    name: str = Field(min_length=1, max_length=32)
    capacity: int = Field(ge=1, le=1000)

    def clean_name(self) -> str:
        name = self.name.strip()
        if not name:
            raise HTTPException(status_code=400, detail="Otağın adını yazın")
        return name


class SeatIn(BaseModel):
    room_id: int
    seat_number: int | None = None


async def _done(db: AsyncSession, course_id: int) -> dict:
    await db.commit()
    return await seating.overview(db, course_id)


@router.get("")
async def get_seating(course_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    await _staff_course_read(course_id, user, db)
    return await seating.overview(db, course_id)


@router.post("/rooms")
async def add_room(course_id: int, body: RoomIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    await _staff_course_write(course_id, user, db)
    db.add(CourseRoom(course_id=course_id, name=body.clean_name(), capacity=body.capacity))
    await db.flush()
    await seating.auto_assign(db, course_id, strict=False)
    return await _done(db, course_id)


@router.put("/rooms/{room_id}")
async def edit_room(course_id: int, room_id: int, body: RoomIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    await _staff_course_write(course_id, user, db)
    await seating.update_room(db, course_id, room_id, body.clean_name(), body.capacity)
    await db.flush()
    await seating.auto_assign(db, course_id, strict=False)
    return await _done(db, course_id)


@router.delete("/rooms/{room_id}")
async def remove_room(course_id: int, room_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    await _staff_course_write(course_id, user, db)
    await seating.delete_room(db, course_id, room_id)
    return await _done(db, course_id)


@router.post("/auto")
async def auto_seat(course_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    await _staff_course_write(course_id, user, db)
    await seating.auto_assign(db, course_id, strict=False)
    return await _done(db, course_id)


@router.put("/seats/{order_id}")
async def set_seat(course_id: int, order_id: int, body: SeatIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    await _staff_course_write(course_id, user, db)
    await seating.move_seat(db, course_id, order_id, body.room_id, body.seat_number)
    return await _done(db, course_id)
