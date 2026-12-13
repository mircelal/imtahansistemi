from sqlalchemy import select, or_, func
from app.database_sync import SyncSessionLocal
from app.models.entities import User, Student, Exam, Course, Region, ExamTicket, TicketOrder, ScanResult

db = SyncSessionLocal()
try:
    users = db.execute(select(User).where(or_(
        User.fin_code.ilike("%569%"),
        User.email.ilike("%569%"),
        User.full_name.ilike("%vnqt%"),
        User.fin_code.ilike("%vnqt%"),
    ))).scalars().all()
    print("MATCH", len(users))
    for u in users:
        print(u.id, u.email, u.fin_code, u.full_name, u.role, u.linked_student_id)
    print("users", db.scalar(select(func.count()).select_from(User)))
    print("students", db.scalar(select(func.count()).select_from(Student)))
    print("exams", db.scalar(select(func.count()).select_from(Exam)))
    print("courses", db.scalar(select(func.count()).select_from(Course)))
    print("regions", db.scalar(select(func.count()).select_from(Region)))
    for e in db.execute(select(Exam).order_by(Exam.id.desc()).limit(8)).scalars():
        print("exam", e.id, e.title, e.course_id, e.is_active, e.scheduled_at, e.city)
    for s in db.execute(select(Student).limit(5)).scalars():
        print("stu", s.id, s.student_number, s.full_name, s.course_id)
    for u in db.execute(select(User).where(User.role == "student").limit(10)).scalars():
        print("stu_user", u.id, u.email, u.fin_code, u.full_name, u.linked_student_id)
finally:
    db.close()
