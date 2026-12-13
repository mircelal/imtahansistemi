"""Create missing q4 + ensure open qtypes match buraxilis_9."""
from __future__ import annotations

import httpx
from app.security import create_access_token
from app.services.exam_score_rules.dim_buraxilis_9 import _KIND_RUNS

BASE = "http://localhost:8000"
EXAM_ID = 256
H = {"Authorization": f"Bearer {create_access_token('1')}"}


def kind_for(n: int) -> str:
    for lo, hi, kind in _KIND_RUNS:
        if lo <= n <= hi:
            return kind
    return "mcq"


def main() -> int:
    with httpx.Client(base_url=BASE, timeout=60) as c:
        questions = c.get(f"/api/exams/{EXAM_ID}/questions", headers=H).json()
        by_order = {int(q["order_index"]): q for q in questions}
        print("count", len(questions), "missing", [n for n in range(1, 82) if n not in by_order])

        if 4 not in by_order:
            body = {
                "stem": "<p>Uyğunluq: hansı bəndlər doğrudur? (1, 3, 4)</p>",
                "qtype": "grid_in",
                "points": 1.0,
                "order_index": 4,
                "options": {"answer_length": 4, "alphabet": "choice_2", "correct_key": "ABAA"},
            }
            r = c.post(f"/api/exams/{EXAM_ID}/questions", headers=H, json=body)
            print("create4", r.status_code, r.text[:300])

        questions = c.get(f"/api/exams/{EXAM_ID}/questions", headers=H).json()
        by_order = {int(q["order_index"]): q for q in questions}

        for n in range(1, 82):
            want = kind_for(n)
            db_type = "grid_in" if want == "choice_group" else want
            q = by_order.get(n)
            if not q:
                print("still missing", n)
                continue
            cur = str(q.get("qtype") or "")
            if cur == db_type:
                continue
            opts = dict(q.get("options") or {})
            if db_type == "grid_in" and want == "choice_group":
                opts = {"answer_length": 4, "alphabet": "choice_2", "correct_key": "ABAA"}
            elif db_type == "grid_in":
                digits = "".join(ch for ch in str(opts.get("correct_key") or "042") if ch.isdigit()) or "042"
                opts = {"answer_length": 3, "alphabet": "digits", "correct_key": digits.zfill(3)}
            elif db_type == "essay":
                opts.setdefault("model_answer", str(q.get("explanation_text") or f"Nümunə {n}"))
            r = c.put(f"/api/exams/{EXAM_ID}/questions/{q['id']}", headers=H, json={"qtype": db_type, "options": opts})
            print(f"fix q{n} {cur}->{db_type}", r.status_code, "" if r.status_code < 400 else r.text[:180])

        # summary
        questions = c.get(f"/api/exams/{EXAM_ID}/questions", headers=H).json()
        kinds = {}
        for q in questions:
            kinds[str(q["qtype"])] = kinds.get(str(q["qtype"]), 0) + 1
        print("qtypes", kinds, "total", len(questions))
        exam = c.get(f"/api/exams/{EXAM_ID}", headers=H).json()
        print("stock", exam.get("stock_sheet_id"), (exam.get("stock_sheet") or {}).get("name"))
        ak = c.get(f"/api/exams/{EXAM_ID}/answer-key", headers=H).json()
        print("ak", len(ak))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
