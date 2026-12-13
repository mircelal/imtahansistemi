"""9-cu sinif imtahanı #256: AI suallar (mümkün qədər) + tam cavab açarı + kart PDF."""
from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

import httpx

from app.security import create_access_token
from app.services.exam_score_rules.dim_buraxilis_9 import RULE

BASE = "http://localhost:8000"
EXAM_ID = 256
TOKEN = create_access_token("1")
H = {"Authorization": f"Bearer {TOKEN}"}
OUT = Path("/tmp/prepare_grade9")
OUT.mkdir(parents=True, exist_ok=True)

# Deterministik açar — sabah çap / skan üçün sabit
RNG = random.Random(20261210)


def req(method: str, path: str, **kw):
    timeout = kw.pop("timeout", 300.0)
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


def kind_for(n: int) -> str:
    from app.services.exam_score_rules.dim_buraxilis_9 import _KIND_RUNS

    for lo, hi, kind in _KIND_RUNS:
        if lo <= n <= hi:
            return kind
    return "mcq"


def build_answer_key_items() -> list[dict]:
    items: list[dict] = []
    for n in range(1, 82):
        kind = kind_for(n)
        if kind == "mcq":
            ans = RNG.choice(list("ABCDE"))
            items.append({"question_number": n, "correct_answer": ans, "points": 1.0, "variant": "A"})
        elif kind == "choice_group":
            # «1, 3, 4» → ABAA
            items.append({"question_number": n, "correct_answer": "ABAA", "points": 1.0, "variant": "A"})
        elif kind == "grid_in":
            digits = "".join(str(RNG.randint(0, 9)) for _ in range(3))
            items.append({"question_number": n, "correct_answer": digits, "points": 1.0, "variant": "A"})
        else:
            model = {
                26: "Mətndə əsas fikir müəllifin vətənpərvərlik hissini ifadə etməsidir.",
                45: "Həll: tənliyi sadələşdirib kökü tapırıq; cavab müsbət ədəddir.",
                46: "Fiqurun sahəsi düsturla hesablanır; vahidlər sm²-dir.",
                55: "Şagird qısa əsaslandırma yazır: verilənlər və nəticə.",
                56: "The main idea is the importance of friendship and honesty.",
                78: "Write 2–3 sentences about your favorite season and why.",
                79: "Describe a place you like visiting with your family.",
                80: "Explain why learning languages is useful today.",
                81: "Give advice to a friend who wants to study harder.",
            }.get(n, f"Nümunə yazılı cavab — sual {n}.")
            items.append(
                {
                    "question_number": n,
                    "correct_answer": model[:64],
                    "accepted_answers": [model],
                    "points": 2.0,
                    "variant": "A",
                }
            )
    return items


def save_answer_key(items: list[dict]) -> None:
    # POST body = list[AnswerKeyItem]; variant query
    clean = []
    for it in items:
        row = {
            "question_number": it["question_number"],
            "correct_answer": it["correct_answer"],
            "points": it.get("points", 1.0),
        }
        if it.get("accepted_answers"):
            row["accepted_answers"] = it["accepted_answers"]
        clean.append(row)
    r = req("post", f"/api/exams/{EXAM_ID}/answer-key?variant=A", json=clean)
    print("answer-key saved:", r if isinstance(r, dict) else "ok")


def ai_generate_batch(*, count: int, qtype: str, dim_subject: str, dim_block: str, prompt: str) -> list[dict]:
    data = {
        "source_type": "prompt",
        "prompt": prompt,
        "count": str(count),
        "qtype": qtype,
        "difficulty": "medium",
        "dim_model": "buraxilis_9_2026",
        "dim_subject": dim_subject,
        "dim_block": dim_block,
    }
    with httpx.Client(base_url=BASE, timeout=300.0) as c:
        r = c.post("/api/question-bank/ai/generate", headers=H, data=data)
    if r.status_code >= 400:
        print("AI generate fail", r.status_code, r.text[:1500])
        return []
    payload = r.json()
    qs = payload.get("questions") or []
    print(f"  AI {qtype} {dim_subject}/{dim_block}: {len(qs)} draft, warnings={payload.get('warnings')}")
    return qs


def ai_commit(questions: list[dict], start_order: int) -> int:
    if not questions:
        return 0
    body = {
        "questions": [
            {
                "qtype": q.get("qtype") or "mcq",
                "difficulty": q.get("difficulty") or "medium",
                "stem": q.get("stem") or "",
                "options": q.get("options"),
                "points": float(q.get("points") or 1),
                "explanation_text": q.get("explanation_text"),
                "metadata": q.get("metadata"),
            }
            for q in questions[:20]
        ],
        "exam_id": EXAM_ID,
        "start_order_index": start_order,
    }
    r = req("post", "/api/question-bank/ai/commit", json=body, timeout=120.0)
    print("  commit:", r)
    return int(r.get("exam_imported") or 0)


def fill_ai_questions() -> None:
    """Mümkün bloklar üzrə AI — choice_group ayrıca əl ilə stub."""
    plan = [
        # (start_order, count, qtype, subject, block, prompt)
        (1, 3, "mcq", "tedris_dili", "dil_qaydalari", "9-cu sinif dil qaydaları: orfoqrafiya və punktuasiya."),
        (5, 7, "mcq", "tedris_dili", "dil_qaydalari", "9-cu sinif morfologiya və sintaksis qapalı suallar."),
        (13, 12, "mcq", "tedris_dili", "oxu_qapali", "Oxuyub-anlama qapalı suallar; qısa mətn əlavə et."),
        (12, 1, "grid_in", "tedris_dili", "dil_qaydalari", "Kod tipli rəqəm cavablı dil sualı (cəmi söz sayı və s.)."),
        (25, 1, "grid_in", "tedris_dili", "dil_qaydalari", "Kod tipli rəqəm cavab."),
        (26, 1, "essay", "tedris_dili", "oxu_yazili", "Qısa yazılı oxu sualı; nümunə cavab da ver."),
        (27, 15, "mcq", "riyaziyyat", "qapali", "9-cu sinif riyaziyyat qapalı: cəbr və həndəsə."),
        (42, 3, "mcq", "riyaziyyat", "qapali", "Riyaziyyat qapalı davam."),
        (45, 2, "essay", "riyaziyyat", "yazili", "Riyaziyyat yazılı həll sualları."),
        (47, 8, "mcq", "riyaziyyat", "qapali", "Riyaziyyat qapalı: ehtimal və funksiya."),
        (55, 2, "essay", "riyaziyyat", "yazili", "Riyaziyyat yazılı."),
        (57, 15, "mcq", "xarici_dil", "oxu_qapali", "English MCQ for grade 9 Azerbaijani students."),
        (72, 2, "grid_in", "xarici_dil", "kod", "English grid-in / code style numeric answers."),
        (74, 4, "grid_in", "riyaziyyat", "kod", "Riyaziyyat kod/rəqəm cavablı suallar."),
        (78, 1, "essay", "xarici_dil", "esse", "English short writing prompt with model answer."),
        (79, 3, "essay", "tedris_dili", "oxu_yazili", "Qısa yazılı cavab sualları."),
    ]
    # Check dim subject ids
    models = req("get", "/api/question-bank/ai/dim-models")
    print("dim models:", [m.get("id") for m in (models.get("models") or [])])

    imported_total = 0
    for start, count, qtype, subj, block, prompt in plan:
        drafts = ai_generate_batch(
            count=count, qtype=qtype, dim_subject=subj, dim_block=block, prompt=prompt
        )
        if not drafts:
            # retry without dim block
            drafts = ai_generate_batch(
                count=count, qtype=qtype, dim_subject=subj, dim_block="", prompt=prompt
            )
        n = ai_commit(drafts, start)
        imported_total += n
        time.sleep(0.5)
    # choice_group q4 stub via direct question API if needed
    print("AI imported total:", imported_total)


def generate_pdf() -> Path:
    exam = req("get", f"/api/exams/{EXAM_ID}")
    stock_id = exam.get("stock_sheet_id")
    print("exam title:", exam.get("title"), "stock_sheet_id", stock_id)

    # Ensure universal stocks exist, then pick 9-cu sinif 81
    try:
        ensured = req("post", "/api/answer-sheet-stocks/ensure-universal")
        print("ensure-universal:", len(ensured) if isinstance(ensured, list) else ensured)
    except SystemExit:
        print("ensure-universal skipped/failed")

    stocks = req("get", f"/api/answer-sheet-stocks/?exam_id={EXAM_ID}")
    stock_list = stocks if isinstance(stocks, list) else stocks.get("items") or []
    target = None
    for s in stock_list:
        name = str(s.get("name") or "")
        low = name.lower()
        if "9" in name and ("burax" in low or "81" in name or "esse" in low):
            target = s
            break
    if not target:
        for s in stock_list:
            if int(s.get("max_question_count") or 0) >= 81:
                target = s
                break
    print(
        "stock pick:",
        (target or {}).get("id"),
        (target or {}).get("name"),
        "max_q",
        (target or {}).get("max_question_count"),
    )

    if target and stock_id != target.get("id"):
        # PATCH exam stock_sheet_id
        try:
            req("patch", f"/api/exams/{EXAM_ID}", json={"stock_sheet_id": target["id"]})
            stock_id = target["id"]
            print("linked stock", stock_id)
        except SystemExit:
            print("patch stock failed — try put")
            try:
                req("put", f"/api/exams/{EXAM_ID}", json={"stock_sheet_id": target["id"]})
                stock_id = target["id"]
            except SystemExit:
                pass

    if not stock_id and target:
        stock_id = target["id"]

    path = OUT / f"exam_{EXAM_ID}_cavab_karti.pdf"
    with httpx.Client(base_url=BASE, timeout=180.0) as c:
        if stock_id:
            r = c.get(
                f"/api/answer-sheet-stocks/{stock_id}/pdf",
                headers=H,
                params={"exam_id": EXAM_ID},
            )
            if r.status_code >= 400:
                print("stock pdf fail", r.status_code, r.text[:1500])
                raise SystemExit(1)
            path.write_bytes(r.content)
        else:
            # Custom per-exam PDF
            r = c.post("/api/answer-sheets/generate", headers=H, json={"exam_id": EXAM_ID})
            if r.status_code >= 400:
                print("generate fail", r.status_code, r.text[:2000])
                raise SystemExit(1)
            data = r.json()
            print("generate:", data)
            dl = data.get("download_url") or ""
            pdf = c.get(dl if dl.startswith("http") else dl, headers=H)
            if pdf.status_code >= 400:
                print("download fail", pdf.status_code, pdf.text[:1000])
                raise SystemExit(1)
            path.write_bytes(pdf.content)
    print("PDF:", path, "size", path.stat().st_size)
    return path


def main() -> int:
    exam = req("get", f"/api/exams/{EXAM_ID}")
    print("=== Exam", EXAM_ID, exam.get("title"), "===")
    items = build_answer_key_items()
    save_answer_key(items)
    ak = req("get", f"/api/exams/{EXAM_ID}/answer-key")
    print("answer key rows:", len(ak) if isinstance(ak, list) else ak)

    print("=== AI questions ===")
    try:
        fill_ai_questions()
    except Exception as exc:
        print("AI phase error (continue with key+PDF):", exc)

    print("=== PDF ===")
    generate_pdf()

    # Host copy hint
    host = Path("/app")  # inside container
    print("DONE exam_id=", EXAM_ID, "title=", exam.get("title"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
