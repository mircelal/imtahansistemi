"""Exam 256: sual tiplərini kartla uyğunlaşdır + stok bağla + açarı yenilə."""
from __future__ import annotations

import httpx

from app.security import create_access_token
from app.services.exam_score_rules.dim_buraxilis_9 import _KIND_RUNS

BASE = "http://localhost:8000"
EXAM_ID = 256
STOCK_ID = 22
H = {"Authorization": f"Bearer {create_access_token('1')}"}


def kind_for(n: int) -> str:
    for lo, hi, kind in _KIND_RUNS:
        if lo <= n <= hi:
            return kind
    return "mcq"


def main() -> int:
    with httpx.Client(base_url=BASE, timeout=120.0) as c:
        questions = c.get(f"/api/exams/{EXAM_ID}/questions", headers=H).json()
        by_order = {int(q["order_index"]): q for q in questions}
        print("questions", len(questions), "missing", [n for n in range(1, 82) if n not in by_order])

        # Create missing slots as stubs (esp. q4 choice_group)
        for n in range(1, 82):
            if n in by_order:
                continue
            want = kind_for(n)
            db_type = "grid_in" if want in ("choice_group", "grid_in") else want
            if want == "mcq":
                opts = {
                    "choices": [{"key": k, "html": f"<p>{k}</p>"} for k in "ABCDE"],
                    "correct_key": "A",
                }
            elif want == "choice_group":
                opts = {"answer_length": 4, "alphabet": "AB", "correct_key": "ABAA"}
            elif want == "grid_in":
                opts = {"answer_length": 3, "alphabet": "digits", "correct_key": "042"}
            else:
                opts = {"model_answer": f"Nümunə yazılı cavab {n}.", "max_lines": 8}
            body = {
                "stem": f"<p>Sual {n} (uyğunluq/açıq stub)</p>" if want != "essay" else f"<p>Yazılı sual {n}</p>",
                "qtype": db_type if want != "essay" else "essay",
                "points": 2.0 if want == "essay" else 1.0,
                "order_index": n,
                "options": opts,
            }
            r = c.post(f"/api/exams/{EXAM_ID}/questions", headers=H, json=body)
            print("create", n, r.status_code, r.text[:180])

        questions = c.get(f"/api/exams/{EXAM_ID}/questions", headers=H).json()
        by_order = {int(q["order_index"]): q for q in questions}

        fixed = 0
        for n in range(1, 82):
            want = kind_for(n)
            db_type = "grid_in" if want == "choice_group" else want
            q = by_order.get(n)
            if not q:
                continue
            cur = str(q.get("qtype") or "mcq")
            if cur == db_type:
                continue
            opts = dict(q.get("options") or {})
            if db_type == "grid_in":
                if want == "choice_group":
                    opts = {"answer_length": 4, "alphabet": "AB", "correct_key": "ABAA"}
                else:
                    key = str(opts.get("correct_key") or "042")
                    digits = "".join(ch for ch in key if ch.isdigit()) or "042"
                    opts = {
                        "answer_length": max(3, len(digits)),
                        "alphabet": "digits",
                        "correct_key": digits.zfill(3)[:6],
                    }
            elif db_type == "essay":
                if not opts.get("model_answer"):
                    opts["model_answer"] = str(q.get("explanation_text") or f"Nümunə cavab {n}")
            body = {"qtype": db_type, "options": opts}
            r = c.put(f"/api/exams/{EXAM_ID}/questions/{q['id']}", headers=H, json=body)
            print(f"  q{n}: {cur}->{db_type}", r.status_code, "" if r.status_code < 400 else r.text[:200])
            if r.status_code < 400:
                fixed += 1
        print("fixed", fixed)

        # Answer key from questions
        questions = c.get(f"/api/exams/{EXAM_ID}/questions", headers=H).json()
        by_order = {int(q["order_index"]): q for q in questions}
        items = []
        for n in range(1, 82):
            want = kind_for(n)
            q = by_order.get(n) or {}
            opts = q.get("options") or {}
            if want == "mcq":
                ans = str(opts.get("correct_key") or "A").strip().upper()[:1]
                if ans not in "ABCDE":
                    ans = "A"
                items.append({"question_number": n, "correct_answer": ans, "points": 1.0})
            elif want == "choice_group":
                items.append({"question_number": n, "correct_answer": "ABAA", "points": 1.0})
            elif want == "grid_in":
                key = "".join(ch for ch in str(opts.get("correct_key") or "042") if ch.isdigit()) or "042"
                items.append({"question_number": n, "correct_answer": key.zfill(3)[:6], "points": 1.0})
            else:
                model = str(opts.get("model_answer") or f"Nümunə yazılı cavab {n}.")
                items.append(
                    {
                        "question_number": n,
                        "correct_answer": model[:64],
                        "accepted_answers": [model],
                        "points": 2.0,
                    }
                )
        r = c.post(f"/api/exams/{EXAM_ID}/answer-key?variant=A", headers=H, json=items)
        print("answer-key", r.status_code, r.text[:300])

        r = c.put(f"/api/exams/{EXAM_ID}", headers=H, json={"stock_sheet_id": STOCK_ID})
        print("link stock", r.status_code, r.text[:400])
        if r.status_code >= 400:
            exam = c.get(f"/api/exams/{EXAM_ID}", headers=H).json()
            r2 = c.put(
                f"/api/exams/{EXAM_ID}",
                headers=H,
                json={
                    "title": exam["title"],
                    "question_count": exam["question_count"],
                    "options_per_question": exam["options_per_question"],
                    "stock_sheet_id": STOCK_ID,
                },
            )
            print("retry", r2.status_code, r2.text[:400])

        exam = c.get(f"/api/exams/{EXAM_ID}", headers=H).json()
        print("stock", exam.get("stock_sheet_id"), (exam.get("stock_sheet") or {}).get("name"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
