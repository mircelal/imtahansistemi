"""10–11 cavab kartına uyğun 11-ci sinif imtahanı: suallar + açar + stok PDF."""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import httpx

from app.security import create_access_token
from app.services.exam_score_rules.common import normalize_kind_run_row
from app.services.exam_score_rules.dim_buraxilis_10_11 import _KIND_RUNS, ANSWER_CARD

BASE = "http://localhost:8000"
STOCK_ID = 23
TOKEN = create_access_token("1")
H = {"Authorization": f"Bearer {TOKEN}"}
OUT = Path("/tmp/prepare_grade11")
OUT.mkdir(parents=True, exist_ok=True)
HOST_HINT = Path("/tmp/prepare_grade11")
RNG = random.Random(20261210)

TITLE = "11-ci sinif buraxılış sınağı — 10 dekabr 2026"


def kind_for(n: int) -> str:
    for raw in _KIND_RUNS:
        run = normalize_kind_run_row(raw)
        if int(run["from_q"]) <= n <= int(run["to_q"]):
            return str(run["qtype"])
    return "mcq"


def req(method: str, path: str, **kw):
    timeout = kw.pop("timeout", 180.0)
    with httpx.Client(base_url=BASE, timeout=timeout) as c:
        r = getattr(c, method)(path, headers=H, **kw)
    if r.status_code >= 400:
        print(f"FAIL {method.upper()} {path} -> {r.status_code}")
        try:
            print(json.dumps(r.json(), ensure_ascii=False, indent=2)[:4000])
        except Exception:
            print(r.text[:2000])
        raise SystemExit(1)
    ct = r.headers.get("content-type", "")
    if "application/json" in ct:
        return r.json()
    return r.content


def create_exam() -> dict:
    body = {
        "title": TITLE,
        "description": (
            "DİM 10–11 cavab kartı formatı (81 sual): qapalı, uyğunluq (4/21/25), "
            "rəqəm-açıq 70–74, yazılı. Çap və skan üçün hazırdır."
        ),
        "question_count": 81,
        "options_per_question": 5,
        "columns_count": 4,
        "negative_marking": False,
        "delivery_mode": "in_person",
        "exam_category": "buraxilis",
        "grade_level": 11,
        "score_rule_slug": "buraxilis_11_format",
        "content_mode": "questions",
        "is_active": True,
        "duration_minutes": 180,
    }
    exam = req("post", "/api/exams/", json=body)
    print("created exam", exam.get("id"), exam.get("title"), "rule", exam.get("score_rule_slug"))
    return exam


def question_payload(n: int) -> dict:
    kind = kind_for(n)
    if kind == "mcq":
        ans = RNG.choice(list("ABCDE"))
        return {
            "stem": f"<p><strong>{n}.</strong> Qapalı sual (A–E). Düzgün cavabı seçin.</p>",
            "qtype": "mcq",
            "points": 1.0,
            "order_index": n,
            "options": {
                "choices": [{"key": k, "html": f"<p>Variant {k}</p>"} for k in "ABCDE"],
                "correct_key": ans,
            },
        }
    if kind == "choice_group":
        # «1, 3, 4» → ABAA — kartda 4 bənd × A/B
        return {
            "stem": (
                f"<p><strong>{n}.</strong> Uyğunluq: hər bənd üçün A və ya B seçin "
                "(nümunə düzgün: 1-A, 2-B, 3-A, 4-A).</p>"
            ),
            "qtype": "grid_in",
            "points": 1.0,
            "order_index": n,
            "options": {
                "answer_length": 4,
                "alphabet": "choice_2",
                "correct_key": "ABAA",
            },
        }
    if kind == "grid_in":
        # 70–74: digits_dot — bəzən onluq nöqtə
        if n % 2 == 0:
            key = f"{RNG.randint(1, 9)}.{RNG.randint(0, 9)}"
        else:
            key = "".join(str(RNG.randint(0, 9)) for _ in range(3))
        return {
            "stem": f"<p><strong>{n}.</strong> Rəqəm-açıq cavab (0–9 və nöqtə).</p>",
            "qtype": "grid_in",
            "points": 1.0,
            "order_index": n,
            "options": {
                "answer_length": 5,
                "alphabet": "digits_dot",
                "correct_key": key,
            },
        }
    models = {
        26: "Mətndə əsas fikir — vətənpərvərlik və əməksevərlikdir.",
        42: "Tənliyi həll edib kökü yoxlayırıq; cavab müsbət ədəddir.",
        43: "Fiqurun sahəsi düsturla hesablanır.",
        44: "Verilmiş şərtlərə görə ehtimalı tapırıq.",
        45: "Funksiyanın qiymətini cədvəldən oxuyuruq.",
        46: "Həndəsi fiqurun perimetrini hesablayırıq.",
        52: "Qısa əsaslandırma: verilənlər və nəticə.",
        53: "Məsələnin həllini addım-addım yazırıq.",
        54: "Nəticəni vahidlərlə göstəririk.",
        55: "Cavabı sadə kəsr və ya onluq şəklində yazırıq.",
        56: "The passage mainly discusses healthy lifestyle habits.",
        75: "Write 2–3 sentences about your favourite season.",
        76: "Describe a place you enjoy visiting with family.",
        77: "Explain why learning languages is useful today.",
        78: "Give advice to a friend who wants to study harder.",
        79: "What is your favourite school subject and why?",
        80: "Describe a memorable day from last summer.",
        81: "How do you usually spend weekends?",
    }
    model = models.get(n, f"Nümunə yazılı cavab — sual {n}.")
    return {
        "stem": f"<p><strong>{n}.</strong> Yazılı cavab tələb olunur. Qısa və aydın yazın.</p>",
        "qtype": "essay",
        "points": 2.0,
        "order_index": n,
        "options": {"model_answer": model, "max_lines": 8},
    }


def fill_questions(exam_id: int) -> None:
    for n in range(1, 82):
        body = question_payload(n)
        r = None
        with httpx.Client(base_url=BASE, timeout=60.0) as c:
            r = c.post(f"/api/exams/{exam_id}/questions", headers=H, json=body)
        if r.status_code >= 400:
            print(f"create q{n} fail", r.status_code, r.text[:300])
            raise SystemExit(1)
        if n in (1, 4, 21, 25, 26, 70, 81) or n % 20 == 0:
            print(f"  q{n} {kind_for(n)} ok")
    qs = req("get", f"/api/exams/{exam_id}/questions")
    print("questions total:", len(qs) if isinstance(qs, list) else qs)


def build_answer_key(exam_id: int) -> None:
    qs = req("get", f"/api/exams/{exam_id}/questions")
    by_order = {int(q["order_index"]): q for q in qs}
    items = []
    for n in range(1, 82):
        kind = kind_for(n)
        q = by_order.get(n) or {}
        opts = q.get("options") or {}
        if kind == "mcq":
            ans = str(opts.get("correct_key") or "A").strip().upper()[:1]
            if ans not in "ABCDE":
                ans = "A"
            items.append({"question_number": n, "correct_answer": ans, "points": 1.0})
        elif kind == "choice_group":
            items.append({"question_number": n, "correct_answer": "ABAA", "points": 1.0})
        elif kind == "grid_in":
            key = str(opts.get("correct_key") or "042").strip().upper()
            items.append({"question_number": n, "correct_answer": key[:5], "points": 1.0})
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
    r = req("post", f"/api/exams/{exam_id}/answer-key?variant=A", json=items)
    print("answer-key:", r if isinstance(r, dict) else "ok", "rows", len(items))


def link_stock(exam_id: int) -> None:
    try:
        req("post", "/api/answer-sheet-stocks/ensure-universal")
    except SystemExit:
        print("ensure-universal warning — continue")
    exam = req("get", f"/api/exams/{exam_id}")
    body = {
        "title": exam["title"],
        "question_count": exam["question_count"],
        "options_per_question": exam["options_per_question"],
        "stock_sheet_id": STOCK_ID,
    }
    r = req("put", f"/api/exams/{exam_id}", json=body)
    print("linked stock", STOCK_ID, "→", (r.get("stock_sheet") or {}).get("name") if isinstance(r, dict) else r)
    exam = req("get", f"/api/exams/{exam_id}")
    print("verify stock_sheet_id", exam.get("stock_sheet_id"), ANSWER_CARD)


def download_pdf(exam_id: int) -> Path:
    path = OUT / f"exam_{exam_id}_cavab_karti.pdf"
    with httpx.Client(base_url=BASE, timeout=180.0) as c:
        r = c.get(
            f"/api/answer-sheet-stocks/{STOCK_ID}/pdf",
            headers=H,
            params={"exam_id": exam_id},
        )
        if r.status_code >= 400:
            print("stock pdf fail", r.status_code, r.text[:2000])
            raise SystemExit(1)
        path.write_bytes(r.content)
    print("PDF:", path, "bytes", path.stat().st_size)
    return path


def main() -> int:
    exam = create_exam()
    exam_id = int(exam["id"])
    print("=== questions ===")
    fill_questions(exam_id)
    print("=== answer key ===")
    build_answer_key(exam_id)
    print("=== stock ===")
    link_stock(exam_id)
    print("=== pdf ===")
    download_pdf(exam_id)
    print("DONE exam_id=", exam_id, "title=", TITLE)
    print("PDF_PATH=", OUT / f"exam_{exam_id}_cavab_karti.pdf")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
