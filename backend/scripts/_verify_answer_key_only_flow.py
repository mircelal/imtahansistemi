"""Verify answer_key_only flow: no questions, keys, skip booklet, generate sheet."""
from __future__ import annotations

import json
import time

import httpx

from app.security import create_access_token

BASE = "http://127.0.0.1:8000"
TOKEN = create_access_token("1")
H = {"Authorization": f"Bearer {TOKEN}"}


def dim_template_cfg(q_count: int = 5) -> dict:
    x = 19.0
    y_top = 16.85 + 10.0
    col_pitch = max(3.05 + 0.12, 3.35)
    name_h = 5.0 + 6.0 + 32 * 3.0 + 5.0
    y_digits = y_top + name_h + 3.0
    y_meta = y_digits + 22.0
    fields = [
        {
            "kind": "vertical_letters",
            "id": "ad",
            "label": "ADINIZ",
            "columns": 7,
            "col_pitch_mm": col_pitch,
            "x_mm": x,
            "y_mm": y_top,
        },
        {
            "kind": "vertical_letters",
            "id": "sn",
            "label": "SOYADINIZ",
            "columns": 8,
            "col_pitch_mm": col_pitch,
            "x_mm": x + 30.0,
            "y_mm": y_top,
        },
        {
            "kind": "digits",
            "id": "student_code",
            "label": "Sagird kodu",
            "count": 6,
            "x_mm": x,
            "y_mm": y_digits,
        },
        {
            "kind": "mcq",
            "id": "var",
            "label": "Variant",
            "options": ["A", "B", "C", "D"],
            "x_mm": x + 42.0,
            "y_mm": y_meta,
        },
    ]
    return {
        "layout_mode": "freeform",
        "identity_section": True,
        "identity_fields": fields,
        "identity_digit_compact": True,
        "paper_size": "A4",
        "title": "CAVAB KARTI",
        "question_count": q_count,
        "options_per_question": 4,
        "columns_count": 1,
        "single_page_layout": True,
        "mcq_grid": {"top_mm": y_meta + 18.0, "left_mm": x},
    }


def req(method: str, path: str, **kw):
    with httpx.Client(base_url=BASE, timeout=120.0) as c:
        r = getattr(c, method)(path, headers=H, **kw)
    print(f"{method.upper()} {path} -> {r.status_code}")
    if r.status_code >= 400:
        print(r.text[:2500])
        raise SystemExit(1)
    ct = r.headers.get("content-type", "")
    if "json" in ct:
        return r.json()
    return r.content


def main() -> None:
    courses = req("get", "/api/courses/")
    # Prefer a course that already has students (sheet may require student_code)
    course_id = None
    for c in courses:
        cid = c["id"]
        # cheap probe via readiness not available; use students list if exists
        course_id = cid
        break
    # Prefer course 1 if present (seeded students)
    if any(c["id"] == 1 for c in courses):
        course_id = 1
    print("course_id", course_id)

    # 1) Create
    exam = req(
        "post",
        "/api/exams/",
        json={
            "course_id": course_id,
            "title": f"Acar-only test {int(time.time())}",
            "description": "Sual metni olmadan — cavab karti",
            "question_count": 5,
            "options_per_question": 4,
            "columns_count": 1,
            "delivery_mode": "in_person",
            "content_mode": "answer_key_only",
            "exam_category": "custom",
            "grading_config": {
                "booklet_config": {"variants": ["A"]},
                "subjects": [{"code": "GEN", "title": "Umumi", "weight": 1, "formula": "raw_sum"}],
                "question_blocks": [{"subject_code": "GEN", "from_q": 1, "to_q": 5}],
            },
        },
    )
    exam_id = exam["id"]
    assert exam.get("content_mode") == "answer_key_only", exam
    print("exam_id", exam_id)

    ready0 = req("get", f"/api/exams/{exam_id}/readiness")
    q_step = next(s for s in ready0["steps"] if s["id"] == "questions")
    assert q_step.get("skipped") is True, q_step
    print("questions skipped OK")

    qs = req("get", f"/api/exams/{exam_id}/questions")
    assert len(qs) == 0
    print("questions count 0 OK")

    # 2) Keys
    rows = [
        {"question_number": 1, "correct_answer": "C", "points": 1.0},
        {"question_number": 2, "correct_answer": "D", "points": 1.0},
        {"question_number": 3, "correct_answer": "A", "points": 1.0},
        {"question_number": 4, "correct_answer": "B", "points": 1.0},
        {"question_number": 5, "correct_answer": "C", "points": 1.0},
    ]
    req("post", f"/api/exams/{exam_id}/answer-key", params={"variant": "A"}, json=rows)
    got = req("get", f"/api/exams/{exam_id}/answer-key", params={"variant": "A"})
    assert [r["correct_answer"] for r in got] == ["C", "D", "A", "B", "C"]
    print("answer key A OK")

    ready1 = req("get", f"/api/exams/{exam_id}/readiness")
    ak = next(s for s in ready1["steps"] if s["id"] == "answer_key")
    assert ak["complete"] is True, ak
    print("answer_key complete:", ak.get("detail"))

    # 3) Booklet optional — skip
    print("booklet PDF skipped OK")

    # 4) Sheet generate
    gen = req(
        "post",
        "/api/answer-sheets/generate",
        json={"exam_id": exam_id, "template_config": dim_template_cfg(5)},
    )
    print("sheet_uuid", gen.get("sheet_uuid"), "pdf", gen.get("pdf_path"))
    pdf = req("get", gen["download_url"])
    assert len(pdf) > 1000, len(pdf)
    print("pdf bytes", len(pdf))

    # Sheet identity includes student_code → course needs at least one student
    if course_id is not None:
        st = req(
            "post",
            "/api/admin/students",
            json={
                "course_id": course_id,
                "full_name": "Test Sagird AcarOnly",
                "student_number": f"{int(time.time()) % 1000000:06d}",
            },
        )
        print("student", st.get("id"), st.get("student_number"))

    ready2 = req("get", f"/api/exams/{exam_id}/readiness")
    print("ready_for_scan", ready2.get("ready_for_scan"), "missing", ready2.get("missing"))
    assert ready2.get("ready_for_scan") is True, ready2

    # Score simulation: variant A key grades Q1=C
    from app.models.entities import AnswerKey, Exam
    from app.services.scan_scoring import score_exam
    from app.services.scan_reading_payload import select_answer_keys_for_scan

    exam_obj = Exam(
        id=exam_id,
        title="t",
        question_count=5,
        options_per_question=4,
        columns_count=1,
        grading_config={
            "booklet_config": {"variants": ["A"]},
            "question_blocks": [{"subject_code": "GEN", "from_q": 1, "to_q": 5}],
            "subjects": [{"code": "GEN", "title": "Umumi", "weight": 1, "formula": "raw_sum"}],
        },
    )
    keys = [
        AnswerKey(exam_id=exam_id, question_number=i, correct_answer=a, points=1.0, variant="A")
        for i, a in enumerate(["C", "D", "A", "B", "C"], start=1)
    ]
    detected = {"Q1": "C", "Q2": "D", "Q3": "A", "Q4": "B", "Q5": "C", "id_var": "A"}
    keys_sel, var, err = select_answer_keys_for_scan(exam_obj, keys, detected)
    assert err is None and var == "A", (var, err)
    score, max_s, _bd = score_exam(detected, keys_sel, exam_obj)
    print("score", score, "max", max_s)
    assert score == 5.0, score

    print("SUCCESS", json.dumps({"exam_id": exam_id, "sheet_uuid": gen.get("sheet_uuid")}))


if __name__ == "__main__":
    main()
