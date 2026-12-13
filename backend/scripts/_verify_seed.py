from sqlalchemy import select
from app.database_sync import SyncSessionLocal
from app.models.entities import User, ScanResult, TicketOrder, Exam

db = SyncSessionLocal()
u = db.scalar(select(User).where(User.fin_code=="569VNQT"))
print("profile", u.school_name, u.grade_label, u.bio[:40] if u.bio else None)
sid = u.linked_student_id
print("results", db.execute(select(ScanResult).where(ScanResult.student_id==sid)).scalars().all().__len__())
print("orders", db.execute(select(TicketOrder).where(TicketOrder.student_id==sid)).scalars().all().__len__())
print("demo exams", [e.id for e in db.execute(select(Exam).where(Exam.title.like("[DEMO-569VNQT]%"))).scalars()])
db.close()
