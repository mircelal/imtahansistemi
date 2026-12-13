from sqlalchemy import select, inspect
from app.database_sync import SyncSessionLocal
from app.models.entities import Student, User, ExamVenue
from app.database_sync import sync_engine

db = SyncSessionLocal()
try:
    u = db.get(User, 7)
    print("USER", u.id, u.email, u.fin_code, u.linked_student_id, u.full_name)
    s = db.get(Student, u.linked_student_id) if u and u.linked_student_id else None
    print("STU", None if not s else (s.id, s.student_number, s.full_name, s.course_id))
    insp = inspect(sync_engine)
    print("exam_venues cols", [c["name"] for c in insp.get_columns("exam_venues")])
    print("exams has region", "region_id" in [c["name"] for c in insp.get_columns("exams")])
finally:
    db.close()
