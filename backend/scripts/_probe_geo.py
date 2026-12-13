from sqlalchemy import select
from app.database_sync import SyncSessionLocal
from app.models.entities import Area, ExamVenue, Student, User

db = SyncSessionLocal()
try:
    s = db.get(Student, 9)
    print("stu", s.id, s.student_number, s.full_name, s.course_id)
    for a in db.execute(select(Area).where(Area.region_id==1).order_by(Area.sort_order)).scalars():
        print("area", a.id, a.name, a.slug)
    for v in db.execute(select(ExamVenue)).scalars():
        print("venue", v.id, v.name, v.region_id, v.area_id, v.latitude, v.longitude, v.address)
finally:
    db.close()
