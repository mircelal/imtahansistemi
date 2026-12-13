from sqlalchemy import select
from app.database_sync import SyncSessionLocal
from app.models.entities import User, Student, ScanResult
from app.services.student_helpers import percent_for_result
import asyncio
from app.database import AsyncSessionLocal
from app.services.student_profile import build_student_profile

async def main():
    async with AsyncSessionLocal() as db:
        u = (await db.execute(select(User).where(User.fin_code=="569VNQT"))).scalar_one()
        s = await db.get(Student, u.linked_student_id)
        p = await build_student_profile(db, s, account_user=u)
        print("avg", p.stats.average_percent, "band", p.analytics.performance_band)
        print("trend", len(p.analytics.progress_trend), "subjects", [(x.subject_name, x.percent) for x in p.analytics.subject_breakdown])
        print("results", len(p.results), "insights", len(p.analytics.insights))
        if p.results:
            r = p.results[0]
            print("first result subjects", [(s.subject_name, s.percent) for s in r.subjects])
            d = await __import__("app.services.student_profile", fromlist=["build_student_exam_detail"]).build_student_exam_detail(db, s, r.exam_id)
            print("detail attempts", d.attempt_count if d else None, "cohort", d.cohort_average_percent if d else None)

asyncio.run(main())
