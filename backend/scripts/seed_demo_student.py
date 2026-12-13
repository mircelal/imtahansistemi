"""Demo şagird hesabını yaradır və ya şifrəni yeniləyir (idempotent).

FIN: DEM0001
Şifrə: BilikDemo2026!
"""

from __future__ import annotations

from sqlalchemy import select

from app.database_sync import SyncSessionLocal
from app.models.entities import Student, User, UserRole
from app.security import hash_password
from app.services.demo_student import DEMO_FIN_CODE, DEMO_FULL_NAME, DEMO_PASSWORD
from app.services.fin_identity import synthetic_email_for_fin


def main() -> None:
    db = SyncSessionLocal()
    try:
        fin = DEMO_FIN_CODE.upper()
        email = synthetic_email_for_fin(fin)
        user = db.scalar(select(User).where(User.fin_code == fin))
        pwd_hash = hash_password(DEMO_PASSWORD)

        if user is None:
            student = Student(course_id=None, student_number="900001", full_name=DEMO_FULL_NAME)
            db.add(student)
            db.flush()
            user = User(
                email=email,
                full_name=DEMO_FULL_NAME,
                password_hash=pwd_hash,
                role=UserRole.STUDENT,
                fin_code=fin,
                linked_student_id=student.id,
            )
            db.add(user)
            db.commit()
            print(f"OK created demo student fin={fin} user_id={user.id}")
            return

        user.full_name = DEMO_FULL_NAME
        user.password_hash = pwd_hash
        user.role = UserRole.STUDENT
        user.deleted_at = None
        if user.linked_student_id:
            st = db.get(Student, user.linked_student_id)
            if st:
                st.full_name = DEMO_FULL_NAME
        else:
            student = Student(course_id=None, student_number="900001", full_name=DEMO_FULL_NAME)
            db.add(student)
            db.flush()
            user.linked_student_id = student.id
        db.commit()
        print(f"OK updated demo student fin={fin} user_id={user.id}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
