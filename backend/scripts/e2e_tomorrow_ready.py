"""Sabah hazırlığı: imtahan yarat → kart PDF → qarala → skan → AI esse yoxla.

Backend konteynerdə: PYTHONPATH=/app python scripts/e2e_tomorrow_ready.py
"""
from __future__ import annotations

import io
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

import httpx
from PIL import Image, ImageDraw, ImageFont

from app.security import create_access_token

BASE = "http://localhost:8000"
TOKEN = create_access_token("1")
H = {"Authorization": f"Bearer {TOKEN}"}
OUT = Path("/tmp/e2e_tomorrow")
OUT.mkdir(parents=True, exist_ok=True)


def req(method: str, path: str, **kw):
    with httpx.Client(base_url=BASE, timeout=180.0) as c:
        r = getattr(c, method)(path, headers=H, **kw)
    if r.status_code >= 400:
        print(f"FAIL {method.upper()} {path} -> {r.status_code}")
        try:
            print(json.dumps(r.json(), ensure_ascii=False, indent=2)[:3000])
        except Exception:
            print(r.text[:2000])
        raise SystemExit(1)
    ct = r.headers.get("content-type", "")
    if "application/json" in ct:
        return r.json()
    return r.content


def bubble_xy(block: dict[str, Any], i: int, j: int, bd: float) -> tuple[float, float]:
    ox, oy = block.get("origin") or [0, 0]
    bg = float(block.get("bubblesGap") or 35)
    lg = float(block.get("labelsGap") or bg)
    direction = str(block.get("direction") or "").strip().lower()
    if direction not in ("vertical", "horizontal"):
        ft = str(block.get("fieldType") or "")
        direction = "vertical" if ft in ("QTYPE_INT", "QTYPE_INT_FROM_1") else "horizontal"
    if direction == "vertical":
        return float(ox) + i * lg + bd / 2, float(oy) + j * bg + bd / 2
    return float(ox) + j * bg + bd / 2, float(oy) + i * lg + bd / 2


def fill_circle(draw: ImageDraw.ImageDraw, cx: float, cy: float, bd: float) -> None:
    r = max(4, int(bd * 0.42))
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(20, 20, 20))


def _block_values(block: dict[str, Any]) -> list[str]:
    vals = block.get("bubbleValues") or block.get("values")
    if vals:
        return [str(x) for x in vals]
    ft = str(block.get("fieldType") or "")
    if ft in ("QTYPE_INT", "QTYPE_INT_FROM_1"):
        return [str(i) for i in range(10)] if ft == "QTYPE_INT" else [str(i) for i in range(1, 10)] + ["0"]
    if ft.startswith("QTYPE_MCQ"):
        n = int(ft.replace("QTYPE_MCQ", "") or 4)
        return list("ABCDE"[:n])
    return []


def mark_answers(
    img: Image.Image,
    tmpl: dict[str, Any],
    *,
    mcq: dict[int, str],
    student_code: str,
    variant: str = "A",
    essay_text_by_q: dict[int, str] | None = None,
) -> Image.Image:
    out = img.convert("RGB")
    draw = ImageDraw.Draw(out)
    bd = float((tmpl.get("bubbleDimensions") or [28, 28])[0])
    blocks = tmpl.get("fieldBlocks") or {}

    for block in blocks.values():
        if not isinstance(block, dict):
            continue
        labels = [str(x) for x in (block.get("fieldLabels") or [])]
        values = _block_values(block)
        if not labels or not values:
            continue
        values_u = [v.upper() for v in values]
        for i, lab in enumerate(labels):
            lab_l = lab.lower()
            # MCQ qN
            m = re.match(r"^q(\d+)$", lab_l)
            if m:
                qn = int(m.group(1))
                letter = (mcq.get(qn) or "").upper()
                if letter and letter in values_u:
                    j = values_u.index(letter)
                    cx, cy = bubble_xy(block, i, j, bd)
                    fill_circle(draw, cx, cy, bd)
                continue
            # student code digits id_student_codeN OR student_code columns
            m2 = re.match(r"^id_student_code(\d+)$", lab_l) or re.match(r"^student_code(\d+)$", lab_l)
            if m2 and student_code:
                pos = int(m2.group(1)) - 1
                if 0 <= pos < len(student_code):
                    ch = student_code[pos]
                    if ch in values:
                        j = values.index(ch)
                        cx, cy = bubble_xy(block, i, j, bd)
                        fill_circle(draw, cx, cy, bd)
                continue
            # variant
            if lab_l in ("id_var", "var", "variant") and variant:
                v = variant.upper()
                if v in values_u:
                    j = values_u.index(v)
                    cx, cy = bubble_xy(block, 0 if len(labels) == 1 else i, j, bd)
                    fill_circle(draw, cx, cy, bd)

    # Essay handwritten text into open boxes (approx from open_blocks in page mm → px)
    essay_text_by_q = essay_text_by_q or {}
    page = tmpl.get("pageDimensions") or [out.width, out.height]
    if isinstance(page, dict):
        ph = float(page.get("height") or out.height)
    else:
        ph = float(page[1] if len(page) > 1 else out.height)
    # Prefer absolute px open boxes if present in template meta
    open_meta = tmpl.get("_open_blocks_px") or []
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 18)
    except Exception:
        font = ImageFont.load_default()
    for box in open_meta:
        qn = int(box.get("qn") or 0)
        text = essay_text_by_q.get(qn)
        if not text:
            continue
        x0, y0, x1, y1 = box["xyxy"]
        draw.rectangle((x0, y0, x1, y1), outline=(180, 80, 120), width=2)
        # wrap text
        words = text.split()
        lines: list[str] = []
        cur = ""
        for w in words:
            trial = (cur + " " + w).strip()
            try:
                too_long = font.getlength(trial) > (x1 - x0 - 8)
            except Exception:
                too_long = len(trial) * 10 > (x1 - x0 - 8)
            if not too_long:
                cur = trial
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        ty = y0 + 6
        for line in lines[:12]:
            draw.text((x0 + 4, ty), line, fill=(10, 10, 80), font=font)
            ty += 22

    # If no open meta, still stamp essay text at bottom for OCR crop fallback visibility
    if essay_text_by_q and not open_meta:
        ty = int(ph * 0.82)
        for qn, text in essay_text_by_q.items():
            draw.text((40, ty), f"Q{qn}: {text}", fill=(10, 10, 80), font=font)
            ty += 28

    return out


def pdf_to_png(pdf_bytes: bytes, dpi: int = 300) -> Image.Image:
    import fitz

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page = doc[0]
    mat = fitz.Matrix(dpi / 72.0, dpi / 72.0)
    pix = page.get_pixmap(matrix=mat, alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    doc.close()
    return img


def open_blocks_px_from_cfg(cfg: dict[str, Any], page_w_px: int, page_h_px: int) -> list[dict[str, Any]]:
    """template_config.open_blocks mm → PDF render px (origin top-left)."""
    from app.services.open_question_layout import resolve_open_blocks

    paper = str(cfg.get("paper_size") or "A4").upper()
    # A4 mm
    pw_mm, ph_mm = (210.0, 297.0) if paper.startswith("A4") else (420.0, 297.0)
    sx, sy = page_w_px / pw_mm, page_h_px / ph_mm
    out = []
    for b in resolve_open_blocks(cfg):
        if b.get("kind") != "essay":
            continue
        qn = int(b.get("question_number") or 0)
        x = float(b.get("x_mm") or 0) * sx
        y = float(b.get("y_mm") or 0) * sy
        w = float(b.get("box_w_mm") or 55) * sx
        h = float(b.get("box_h_mm") or 45) * sy
        out.append({"qn": qn, "xyxy": (x, y, x + w, y + h)})
    return out


def main() -> int:
    ts = int(time.time())
    print("=== 1. Kurs + şagird ===")
    course = req(
        "post",
        "/api/courses/",
        json={
            "name": f"Sabah E2E {ts}",
            "description": "Tam axın testi",
            "manager_id": 1,
            "is_active": True,
        },
    )
    cid = course["id"]
    st = req(
        "post",
        f"/api/courses/{cid}/students",
        json={"student_number": "000001", "full_name": "E2E Test Şagird"},
    )
    print(f"course={cid} student={st['id']} code=000001")

    # wallet top-up (scan billing)
    with httpx.Client(base_url=BASE, timeout=60.0) as c:
        wr = c.post(
            f"/api/courses/{cid}/wallet/adjust",
            headers=H,
            json={"amount": 1000, "note": "e2e topup"},
        )
        print("wallet", wr.status_code, wr.text[:200] if wr.status_code >= 400 else wr.json().get("balance"))

    print("=== 2. İmtahan ===")
    exam = req(
        "post",
        "/api/exams/",
        json={
            "course_id": cid,
            "title": f"Sabah hazırlıq E2E {ts}",
            "description": "10 MCQ + 1 esse",
            "question_count": 11,
            "options_per_question": 4,
            "columns_count": 2,
            "negative_marking": False,
            "negative_ratio": 0,
            "is_active": True,
            "content_mode": "questions",
            "grading_config": {
                "booklet_config": {"variants": ["A"]},
                "subjects": [{"code": "BIO", "name": "Biologiya", "weight": 1}],
                "question_blocks": [
                    {"subject_code": "BIO", "from_q": 1, "to_q": 10},
                    {"subject_code": "BIO", "from_q": 11, "to_q": 11},
                ],
            },
        },
    )
    eid = exam["id"]
    print(f"exam={eid}")

    print("=== 3. Suallar (10 MCQ + 1 esse) ===")
    letters = "ABCD"
    for i in range(1, 11):
        correct = letters[(i - 1) % 4]
        req(
            "post",
            f"/api/exams/{eid}/questions",
            json={
                "order_index": i,
                "qtype": "mcq",
                "stem": f"<p>Sual {i}: düzgün variantı seçin.</p>",
                "points": 1,
                "options": {
                    "choices": [
                        {"key": "A", "html": "<p>A</p>"},
                        {"key": "B", "html": "<p>B</p>"},
                        {"key": "C", "html": "<p>C</p>"},
                        {"key": "D", "html": "<p>D</p>"},
                    ],
                    "correct_key": correct,
                },
            },
        )
    req(
        "post",
        f"/api/exams/{eid}/questions",
        json={
            "order_index": 11,
            "qtype": "essay",
            "stem": "<p>Fotosintezi qısa izah edin.</p>",
            "points": 5,
            "options": {
                "max_lines": 8,
                "max_words": 60,
                "rubric": "Əsas ideya 2; günəş/qlükoza 2; dil 1",
                "model_answer": "Fotosintez yaşıl bitkilərdə günəş enerjisi ilə qlükoza əmələ gətirmə prosesidir.",
            },
        },
    )

    print("=== 4. Cavab açarı ===")
    keys = [
        {"question_number": i, "correct_answer": letters[(i - 1) % 4], "points": 1.0, "variant": "A"}
        for i in range(1, 11)
    ]
    # essay key placeholder
    keys.append({"question_number": 11, "correct_answer": "-", "points": 5.0, "variant": "A"})
    req("post", f"/api/exams/{eid}/answer-key", json=keys)

    print("=== 5. Cavab kartı (layout + open_blocks) ===")
    from app.services.open_question_layout import open_blocks_from_questions
    from app.models.entities import QuestionType
    from types import SimpleNamespace

    qs_meta = [
        SimpleNamespace(
            qtype=QuestionType.MCQ,
            order_index=i,
            options={},
        )
        for i in range(1, 11)
    ]
    qs_meta.append(
        SimpleNamespace(
            qtype=QuestionType.ESSAY,
            order_index=11,
            options={"max_lines": 8, "max_words": 60},
        )
    )
    open_blocks = open_blocks_from_questions(qs_meta, start_y_mm=245.0, max_row_w_mm=170.0)

    # Compact A4 single page template
    template = {
        "layout_mode": "freeform",
        "identity_section": True,
        "identity_fields": [
            {
                "kind": "digits",
                "id": "student_code",
                "label": "İş nömrəsi",
                "count": 6,
                "x_mm": 19.0,
                "y_mm": 40.0,
            },
            {
                "kind": "mcq",
                "id": "var",
                "label": "Variant",
                "options": ["A", "B", "C", "D"],
                "x_mm": 120.0,
                "y_mm": 40.0,
            },
        ],
        "paper_size": "A4",
        "title": "CAVAB KARTI",
        "question_count": 10,
        "options_per_question": 4,
        "columns_count": 2,
        "single_page_layout": True,
        "mcq_grid": {"top_mm": 70.0, "left_mm": 19.0},
        "mcq_sections": [{"title": "Biologiya", "from_q": 1, "to_q": 10, "columns_count": 2}],
        "open_blocks": open_blocks,
    }
    gen = req("post", "/api/answer-sheets/generate", json={"exam_id": eid, "template_config": template})
    sheet_uuid = gen["sheet_uuid"]
    print(f"sheet={sheet_uuid}")
    pdf_bytes = req("get", gen["download_url"])
    (OUT / "blank.pdf").write_bytes(pdf_bytes)
    print(f"PDF {len(pdf_bytes)} bayt → {OUT/'blank.pdf'}")

    # fetch template_config with omr_template
    templates = req("get", f"/api/answer-sheets/exam/{eid}/templates")
    row = next((t for t in templates if t.get("sheet_uuid") == sheet_uuid), templates[0])
    # templates list may be brief — download via DB helper endpoint if needed
    # Use generate response only; pull OMR from latest sheet detail
    detail = None
    for path in (
        f"/api/answer-sheets/exam/{eid}/templates",
    ):
        detail = req("get", path)
        break
    # Get full config from generate audit path: re-read via internal SQL in next step if needed
    # Workaround: call preview/audit won't give omr. Use sheet lookup.
    try:
        lookup = req("get", f"/api/answer-sheets/sheets/{sheet_uuid}")
        cfg = lookup.get("template_config") or {}
    except SystemExit:
        # fallback: regenerate omr locally
        from app.services.omr_template import get_omr_template
        from app.services.student_resolve import merge_student_identity_into_config

        cfg = merge_student_identity_into_config(dict(template))
        cfg["omr_template"] = get_omr_template(cfg)

    omr = cfg.get("omr_template") or {}
    if not omr.get("fieldBlocks"):
        from app.services.omr_template import get_omr_template
        from app.services.student_resolve import merge_student_identity_into_config

        cfg2 = merge_student_identity_into_config(dict(template))
        omr = get_omr_template(cfg2)
        cfg = cfg2
        cfg["omr_template"] = omr

    print(f"OMR blocks={len(omr.get('fieldBlocks') or {})}")

    print("=== 6. PDF → şəkil + qaralama ===")
    blank = pdf_to_png(pdf_bytes, dpi=300)
    blank.save(OUT / "blank.png")
    open_px = open_blocks_px_from_cfg(cfg if isinstance(cfg, dict) else template, blank.width, blank.height)
    omr = dict(omr)
    omr["_open_blocks_px"] = open_px

    mcq_truth = {i: letters[(i - 1) % 4] for i in range(1, 11)}
    essay = {
        11: "Fotosintez bitkilərin günəş işığı ilə qlükoza hazırlaması prosesidir."
    }
    filled = mark_answers(
        blank,
        omr,
        mcq=mcq_truth,
        student_code="000001",
        variant="A",
        essay_text_by_q=essay,
    )
    jpg_path = OUT / "filled.jpg"
    filled.save(jpg_path, quality=92)
    print(f"filled → {jpg_path} ({jpg_path.stat().st_size} bayt)")

    print("=== 7. Readiness ===")
    ready = req("get", f"/api/exams/{eid}/readiness")
    print("ready_for_scan=", ready.get("ready_for_scan"), "missing=", ready.get("missing"))

    print("=== 8. Skan partiya + upload ===")
    sess = req("post", "/api/scans/sessions/ensure", json={"exam_id": eid, "force_new": True})
    sid = sess["id"]
    print(f"session={sid}")
    with jpg_path.open("rb") as f:
        up = req(
            "post",
            f"/api/scans/sessions/{sid}/upload",
            params={"auto_process": "true"},
            files={"files": ("filled.jpg", f, "image/jpeg")},
        )
    print("upload=", up)

    print("=== 9. Emal gözlə ===")
    result = None
    for i in range(60):
        time.sleep(2)
        sess2 = req("get", f"/api/scans/sessions/{sid}")
        stt = sess2.get("status")
        print(f"  [{i*2}s] status={stt} processed={sess2.get('processed_images')}/{sess2.get('total_images')}")
        if stt in ("done", "error"):
            rows = req("get", f"/api/scans/sessions/{sid}/results")
            result = rows[0] if rows else None
            break
    if not result:
        print("FAIL: emal bitmədi / nəticə yoxdur")
        return 2

    rid = result["id"]
    print(
        f"result={rid} status={result.get('status')} score={result.get('score')}/{result.get('max_score')} "
        f"student={result.get('student_number')} err={result.get('error_message')}"
    )
    det = result.get("detected_answers") or {}
    ok_n = 0
    for qn, letter in mcq_truth.items():
        got = str(det.get(f"Q{qn}") or det.get(f"q{qn}") or "").upper()
        mark = "OK" if got == letter else f"BAD({got})"
        if got == letter:
            ok_n += 1
        print(f"  Q{qn}: expect {letter} got {got} {mark}")
    print(f"MCQ oxunuş: {ok_n}/10")

    print("=== 10. Esse AI ===")
    grades = []
    full = req("get", f"/api/scans/results/{rid}")
    for i in range(30):
        grades = req("get", f"/api/scans/results/{rid}/essay-grades")
        full = req("get", f"/api/scans/results/{rid}")
        if grades:
            break
        time.sleep(1)
        print(f"  essay wait {i+1}s …")
    print("essay_grades=", json.dumps(grades, ensure_ascii=False)[:1500])
    print(
        "final score=",
        full.get("score"),
        "/",
        full.get("max_score"),
        "status=",
        full.get("status"),
        "student_id=",
        full.get("student_id"),
    )

    summary = {
        "exam_id": eid,
        "session_id": sid,
        "result_id": rid,
        "mcq_ok": ok_n,
        "score": full.get("score"),
        "max_score": full.get("max_score"),
        "student_number": full.get("student_number"),
        "student_id": full.get("student_id"),
        "error_message": full.get("error_message"),
        "essay_grades": grades,
        "scan_url": f"https://bilik.sayt.cam/scan?exam={eid}&step=3&session={sid}",
    }
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SUMMARY", json.dumps(summary, ensure_ascii=False, indent=2))

    problems = []
    if ok_n < 8:
        problems.append(f"MCQ oxunuş zəif: {ok_n}/10")
    if full.get("student_id") is None:
        problems.append("Şagird DB-yə bağlanmadı (000001)")
    if not grades:
        problems.append("Esse AI grade yoxdur (crop/AI)")
    else:
        g0 = grades[0]
        if (g0.get("ai_status") or "").lower() in ("error",):
            problems.append(f"Esse AI xəta: {g0.get('ai_reason')}")
        if not (g0.get("ai_ocr_text") or "").strip() and (g0.get("ai_status") or "") != "confirmed":
            # OCR boş ola bilər
            problems.append("Esse OCR boş / təsdiqlənməyib")

    if problems:
        print("PROBLEMS:")
        for p in problems:
            print(" -", p)
        return 3
    print("PASS: axın hazır görünür")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
