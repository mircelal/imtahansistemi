from datetime import datetime, timedelta
from sqlalchemy import select, func
from app.database_sync import SyncSessionLocal
from app.models.entities import (
    User, Student, Exam, Course, Region, Area, ExamVenue,
    ExamTicket, TicketOrder, ScanResult, ScanSession, AnswerKey
)

db = SyncSessionLocal()
try:
    u = db.get(User, 7)
    s = db.get(Student, 9)
    print("USER", u.id, u.email, u.fin_code, u.full_name, u.bio, u.school_name, u.preferred_region_id)
    print("STU", s.id if s else None, getattr(s,"student_number",None), getattr(s,"full_name",None), getattr(s,"course_id",None))
    # existing results for student 9
    rows = db.execute(
        select(ScanResult, ScanSession).join(ScanSession, ScanResult.session_id==ScanSession.id).where(ScanResult.student_id==9)
    ).all()
    print("results", len(rows))
    for r, sess in rows:
        print("  res", r.id, sess.exam_id, r.score, r.max_score, r.status)
    orders = db.execute(select(TicketOrder).where(TicketOrder.student_id==9)).scalars().all()
    print("orders", len(orders))
    for o in orders:
        print("  ord", o.id, o.ticket_id, o.status, o.buyer_email)
    for c in db.execute(select(Course)).scalars():
        print("course", c.id, c.name)
    for r in db.execute(select(Region).where(Region.is_active==True).order_by(Region.sort_order)).scalars():
        print("region", r.id, r.name, r.latitude, r.longitude)
    tickets = db.execute(select(ExamTicket).limit(10)).scalars().all()
    print("tickets", len(tickets))
    for t in tickets:
        print("  t", t.id, t.title, t.exam_id, t.course_id, t.price_amount, t.is_active)
    # answer keys count per exam
    for eid in [2,3,4,5,6,9]:
        n = db.scalar(select(func.count()).select_from(AnswerKey).where(AnswerKey.exam_id==eid))
        e = db.get(Exam, eid)
        print("ak", eid, n, e.title if e else None, getattr(e,"question_count",None), getattr(e,"grading_config",None))
    admins = db.execute(select(User).where(User.role=="admin")).scalars().all()
    print("admins", [(a.id,a.email) for a in admins])
finally:
    db.close()
