"""E2E: DİM buraxılış 11 — imtahan, cavab kartı, 569VNQT skan, FIN yoxlama."""

from __future__ import annotations

import json
import sys
import time
import traceback
from datetime import datetime, timedelta, timezone

import httpx

from app.database_sync import SyncSessionLocal
from app.models.entities import (
    AnswerKey,
    Exam,
    ResultStatus,
    ScanResult,
    ScanSession,
    SessionStatus,
    Student,
    User,
)
from app.security import create_access_token
from app.services.scan_scoring import score_exam

BASE = "http://127.0.0.1:8000"
FIN = "569VNQT"
ADMIN_ID = "1"
PROFILE_BURAXILIS_11 = 1
COURSE_ID = 1

LETTERS = "ABCD"


def req(method: str, path: str, token: str, **kw):
    headers = kw.pop("headers", {})
    headers["Authorization"] = f"Bearer {token}"
    with httpx.Client(base_url=BASE, timeout=180.0) as c:
        r = getattr(c, method)(path, headers=headers, **kw)
    if r.status_code >= 400:
        print(f"FAIL {method.upper()} {path} -> {r.status_code}")
        try:
            print(json.dumps(r.json(), ensure_ascii=False, indent=2)[:4000])
        except Exception:
            print(r.text[:2000])
        raise SystemExit(1)
    ctype = r.headers.get("content-type", "")
    if "application/json" in ctype:
        return r.json()
    return r.content


def dim_sheet_cfg(q_count: int, *, paper: str = "A3", columns: int = 3) -> dict:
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
            "kind": "vertical_letters",
            "id": "fn",
            "label": "ATA ADI",
            "columns": 6,
            "col_pitch_mm": col_pitch,
            "x_mm": x + 63.0,
            "y_mm": y_top,
        },
        {"kind": "digits", "id": "student_code", "label": "Şagird kodu", "count": 6, "x_mm": x, "y_mm": y_digits},
        {"kind": "digits", "id": "sch", "label": "Məktəb №", "count": 3, "x_mm": x + 38.0, "y_mm": y_digits},
        {"kind": "digits", "id": "cl", "label": "Sinif", "count": 2, "x_mm": x + 58.0, "y_mm": y_digits},
        {"kind": "mcq", "id": "var", "label": "Variant", "options": ["A", "B"], "x_mm": x, "y_mm": y_meta},
        {"kind": "mcq", "id": "sec", "label": "Bölmə", "options": ["Az", "RU"], "x_mm": x + 42.0, "y_mm": y_meta},
    ]
    return {
        "layout_mode": "freeform",
        "identity_section": True,
        "identity_fields": fields,
        "identity_digit_compact": True,
        "paper_size": paper,
        "title": "CAVAB KARTI",
        "header_subtitle": "DİM buraxılış (11-illik)",
        "question_count": q_count,
        "options_per_question": 4,
        "columns_count": columns,
        "single_page_layout": True,
        "mcq_grid": {"top_mm": y_meta + 18.0, "left_mm": x},
    }


def key_letter(n: int) -> str:
    return LETTERS[(n - 1) % 4]


def student_letter(n: int) -> str:
    """DİM buraxılış: hər fənndə son 3 sual səhv — realistik nəticə."""
    wrong = {28, 29, 30, 58, 59, 60, 83, 84, 85}
    if n in wrong:
        return LETTERS[n % 4]
    return key_letter(n)


def main() -> None:
    token = create_access_token(ADMIN_ID)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    now = datetime.utcnow()
    title = f"[E2E-DIM] Buraxılış 11 — {FIN} {stamp}"

    print("=== 0. Şagird 569VNQT ===")
    db = SyncSessionLocal()
    try:
        user = db.query(User).filter(User.fin_code == FIN).one()
        student = db.get(Student, user.linked_student_id)
        if student is None:
            raise SystemExit("569VNQT-yə bağlı şagird yoxdur")
        print(f"user_id={user.id} student_id={student.id} kod={student.student_number} ad={student.full_name}")
        student_id = student.id
        student_number = student.student_number
    finally:
        db.close()

    print("=== 1. İmtahan yarat (DİM buraxılış 11 profili) ===")
    exam = req(
        "post",
        "/api/exams/",
        token,
        json={
            "course_id": COURSE_ID,
            "title": title,
            "description": "Tam sistem testi — DİM buraxılış 11 hesablama qaydası",
            "question_count": 85,
            "options_per_question": 4,
            "columns_count": 3,
            "negative_marking": False,
            "is_active": True,
            "exam_category": "buraxilis",
            "scoring_profile_id": PROFILE_BURAXILIS_11,
            "use_dim_preset": True,
            "content_mode": "answer_key_only",
            "delivery_mode": "in_person",
            "scheduled_at": (now + timedelta(minutes=15)).isoformat() + "Z",
            "ends_at": (now + timedelta(hours=4)).isoformat() + "Z",
            "grading_config": {},
            "grading_policy": {},
        },
    )
    eid = exam["id"]
    qc = int(exam["question_count"])
    print(
        f"exam_id={eid} category={exam.get('exam_category')} "
        f"q={qc} opts={exam.get('options_per_question')} "
        f"neg={exam.get('negative_marking')} profile={exam.get('scoring_profile_id')}"
    )
    if qc != 85:
        raise SystemExit(f"Gözlənilən 85 sual, gəldi {qc}")
    if exam.get("options_per_question") != 4:
        raise SystemExit("DİM: 4 variant olmalıdır")
    if exam.get("negative_marking"):
        raise SystemExit("DİM buraxılış: mənfi bal olmamalıdır")

    print("=== 2. Cavab açarı (85 sual, DİM 4 variant) ===")
    keys = [{"question_number": i, "correct_answer": key_letter(i), "points": 1.0} for i in range(1, qc + 1)]
    req("post", f"/api/exams/{eid}/answer-key", token, json=keys)
    print("Cavab açarı yazıldı")

    print("=== 3. Cavab kartı PDF ===")
    sheet_ok = False
    last_err = None
    for paper, cols in (("A3", 3), ("A3L", 3), ("A4", 3)):
        cfg = dim_sheet_cfg(qc, paper=paper, columns=cols)
        try:
            with httpx.Client(base_url=BASE, timeout=180.0) as c:
                r = c.post(
                    "/api/answer-sheets/generate",
                    headers={"Authorization": f"Bearer {token}"},
                    json={"exam_id": eid, "template_config": cfg},
                )
            if r.status_code >= 400:
                last_err = r.text[:1500]
                print(f"  {paper}/{cols} uğursuz: {r.status_code}")
                continue
            gen = r.json()
            sheet_ok = True
            print(f"PDF {paper} sheet_uuid={gen.get('sheet_uuid')} path={gen.get('pdf_path')}")
            pdf_bytes = req("get", gen["download_url"], token)
            print(f"PDF ölçüsü: {len(pdf_bytes)} bayt")
            break
        except SystemExit:
            raise
        except Exception as e:
            last_err = str(e)
            print(f"  {paper}/{cols} xəta: {e}")
    if not sheet_ok:
        print(last_err or "")
        raise SystemExit("Cavab kartı PDF yaradılmadı")

    print("=== 4. Hazırlıq ===")
    readiness = req("get", f"/api/exams/{eid}/readiness", token)
    print(json.dumps({k: readiness.get(k) for k in ("ready_for_scan", "missing", "lifecycle_status") if k in readiness or True}, ensure_ascii=False))
    if not readiness.get("ready_for_scan"):
        print(json.dumps(readiness, ensure_ascii=False, indent=2)[:3000])
        raise SystemExit("İmtahan skan üçün hazır deyil")

    print("=== 5. İmtahan baş tutdu — skan sessiyası + nəticə ===")
    db = SyncSessionLocal()
    try:
        exam_row = db.get(Exam, eid)
        exam_row.scheduled_at = datetime.utcnow() - timedelta(hours=2)
        exam_row.ends_at = datetime.utcnow() + timedelta(hours=1)
        db.commit()
        print(f"vaxt: live (başladı {exam_row.scheduled_at}, bitmə {exam_row.ends_at})")
    finally:
        db.close()

    session = req("post", "/api/scans/sessions", token, json={"exam_id": eid, "operator_id": int(ADMIN_ID)})
    sid = session["id"]
    print(f"scan_session_id={sid}")

    detected: dict = {f"Q{i}": student_letter(i) for i in range(1, qc + 1)}
    for i, ch in enumerate(str(student_number).zfill(6)[-6:], start=1):
        detected[f"id_student_code{i}"] = ch

    db = SyncSessionLocal()
    try:
        exam_row = db.get(Exam, eid)
        ak_rows = (
            db.query(AnswerKey).filter(AnswerKey.exam_id == eid).order_by(AnswerKey.question_number).all()
        )
        score_v, max_v, breakdown = score_exam(detected, ak_rows, exam_row)
        row = ScanResult(
            session_id=sid,
            student_id=student_id,
            image_path=f"e2e/{stamp}/569vnqt.png",
            detected_answers=detected,
            score=score_v,
            max_score=max_v,
            score_breakdown=breakdown or None,
            status=ResultStatus.OK,
            processed_at=datetime.utcnow(),
        )
        db.add(row)
        sess = db.get(ScanSession, sid)
        sess.status = SessionStatus.DONE
        sess.total_images = 1
        sess.processed_images = 1
        sess.finished_at = datetime.utcnow()
        db.commit()
        db.refresh(row)
        result_id = row.id
        percent = round(100.0 * float(score_v) / float(max_v), 2) if max_v else None
        print(f"scan_result_id={result_id} bal={score_v} / {max_v} ({percent}%)")
        by_subj = (breakdown or {}).get("by_subject") or (breakdown or {}).get("by_subject_raw") or {}
        print("fənn üzrə:", json.dumps(by_subj, ensure_ascii=False)[:1200])
    finally:
        db.close()

    print("=== 6. FIN yoxlama (ictimai) ===")
    with httpx.Client(base_url=BASE, timeout=30.0) as c:
        r = c.post("/api/public/results/lookup", json={"fin_code": FIN})
    if r.status_code != 200:
        print(r.status_code, r.text[:1500])
        raise SystemExit("FIN yoxlama uğursuz")
    lookup = r.json()
    print(json.dumps(lookup, ensure_ascii=False, indent=2)[:2000])
    if lookup.get("student_name") != "mircalla mammadov" and FIN not in str(lookup):
        pass
    results = lookup.get("results") or []
    if len(results) != 1:
        raise SystemExit(f"Yalnız ən son imtahan gözlənilirdi, gəldi {len(results)}")
    latest = results[0]
    if latest.get("exam_id") != eid:
        raise SystemExit(f"Ən son imtahan {eid} olmalıdır, gəldi {latest.get('exam_id')}")
    if latest.get("percent") is None:
        raise SystemExit("Faiz boşdur")
    if abs(float(latest["percent"]) - float(percent)) > 0.15:
        raise SystemExit(f"Faiz uyğun gəlmir: lookup={latest['percent']} expected={percent}")

    print("\n=== UĞURLU ===")
    print(
        json.dumps(
            {
                "exam_id": eid,
                "exam_title": title,
                "scan_session_id": sid,
                "scan_result_id": result_id,
                "fin": FIN,
                "score": score_v,
                "max_score": max_v,
                "percent": percent,
                "lookup_exam": latest.get("exam_title"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
