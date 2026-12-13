import asyncio
from io import BytesIO
from openpyxl import load_workbook
from sqlalchemy import select
from app.database import AsyncSessionLocal
from app.models.entities import Exam
from app.services.answer_key_excel import build_single_template, parse_single_workbook, apply_rows_to_exam
from app.services.exam_readiness import exam_booklet_variants
from app.services.dim_exam_preset import points_map_from_grading_policy

async def main():
    async with AsyncSessionLocal() as db:
        exam = await db.get(Exam, 225)
        print("exam", exam.id, exam.question_count, exam.content_mode, exam.options_per_question)
        print("variants", exam_booklet_variants(exam))
        variants = exam_booklet_variants(exam)
        qc = int(exam.question_count or 10)
        pts_map = points_map_from_grading_policy(dict(exam.grading_policy or {}), qc)
        raw = build_single_template(question_count=qc, variants=variants[:1] or ["A"], points_by_q=pts_map)
        empty = parse_single_workbook(raw)
        print("empty parse", len(empty))
        try:
            await apply_rows_to_exam(db, exam, empty)
        except Exception as e:
            print("empty apply", type(e).__name__, getattr(e, "detail", e))
        wb = load_workbook(BytesIO(raw))
        ws = wb["Açar"]
        for row in range(2, qc + 2):
            ws.cell(row, 3).value = "A"
        buf = BytesIO(); wb.save(buf)
        filled = parse_single_workbook(buf.getvalue())
        print("filled parse", len(filled))
        try:
            result = await apply_rows_to_exam(db, exam, filled)
            print("filled apply", result)
            await db.rollback()
        except Exception as e:
            print("filled apply ERR", type(e).__name__, getattr(e, "detail", e))
            await db.rollback()

asyncio.run(main())
