from sqlalchemy import text
from app.database_sync import SyncSessionLocal

with SyncSessionLocal() as db:
    print("---COURSES---")
    courses = db.execute(text(
        "SELECT c.id, c.name, c.is_active, c.manager_id, u.email, u.role, u.full_name "
        "FROM courses c LEFT JOIN users u ON u.id = c.manager_id "
        "ORDER BY c.id LIMIT 20"
    )).fetchall()
    for r in courses:
        print(dict(r._mapping))

    print("---ADMINS---")
    admins = db.execute(text(
        "SELECT id, email, role, full_name, fin_code FROM users "
        "WHERE role IN ('admin','manager') ORDER BY id LIMIT 10"
    )).fetchall()
    for r in admins:
        print(tuple(r))

    print("---STUDENT 569VNQT---")
    st = db.execute(text(
        "SELECT id, email, role, full_name, fin_code, linked_student_id FROM users WHERE fin_code='569VNQT'"
    )).fetchall()
    for r in st:
        print(tuple(r))

    print("---COURSE COLS---")
    cols = db.execute(text(
        "SELECT column_name FROM information_schema.columns WHERE table_name='courses' ORDER BY ordinal_position"
    )).fetchall()
    print([c[0] for c in cols])
