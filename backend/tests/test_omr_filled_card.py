"""Doldurulmuş cavab kartı — real OMR servisi və bal.

OMR_SERVICE_URL (default http://127.0.0.1:8001) əlçatan deyilsə test keçilir.
"""

from __future__ import annotations

import io
import os
from types import SimpleNamespace

import httpx
import pytest
from PIL import Image

from app.services.a3_fold_imposition import panel_origin_on_face_mm, split_scan_face_to_panels
from app.services.omr_fill_card import image_png, mark_bubbles, mm_offset_px, render_pdf_page
from app.services.pdf_generator import generate_answer_sheet_pdf, get_omr_template
from app.services.scan_scoring import score_exam
from app.services.student_resolve import extract_student_code_from_detected
from tests.test_dim_az_answer_sheet_pdf import _minimal_dim_az_freeform_cfg

OMR = os.environ.get("OMR_SERVICE_URL", "http://127.0.0.1:8001").rstrip("/")
STUDENT = "123456"


def _omr_up() -> bool:
    try:
        r = httpx.get(f"{OMR}/health", timeout=3)
        return r.status_code == 200
    except httpx.HTTPError:
        return False


pytestmark = pytest.mark.skipif(not _omr_up(), reason="OMR servisi işləmir")


def _call_omr(png: bytes, template_config: dict) -> dict:
    r = httpx.post(
        f"{OMR}/process",
        files={"file": ("card.png", png, "image/png")},
        data={
            "template_config": __import__("json").dumps(template_config),
            "skip_qr": "1",
            "exam_id_hint": "1",
        },
        timeout=120,
    )
    r.raise_for_status()
    return r.json()


def _keys(n: int, letter: str):
    return [
        SimpleNamespace(question_number=i, correct_answer=letter, points=1.0) for i in range(1, n + 1)
    ]


def _exam(n: int):
    return SimpleNamespace(
        question_count=n,
        options_per_question=4,
        negative_marking=False,
        negative_ratio=0.0,
        grading_config={},
        grading_policy={"scoring_mode": "manual"},
    )


def _mcq_answers(body: dict) -> dict[int, str]:
    raw = body.get("answers") or {}
    out: dict[int, str] = {}
    for k, v in raw.items():
        ks = str(k)
        if ks.lower().startswith("q") and ks[1:].isdigit():
            out[int(ks[1:])] = str(v or "").strip().upper()
    return out


def test_filled_a4_card_scores_and_matches_student():
    cfg = _minimal_dim_az_freeform_cfg()
    n = int(cfg["question_count"])
    mcq = {i: "A" for i in range(1, n + 1)}
    pdf, _uuid = generate_answer_sheet_pdf(cfg, exam_id=1)
    tmpl = get_omr_template(cfg)
    img = mark_bubbles(render_pdf_page(pdf, 0), tmpl, mcq=mcq, student_code=STUDENT)
    body = _call_omr(image_png(img), {"omr_template": tmpl, "question_count": n})
    got = _mcq_answers(body)
    missing = [i for i in range(1, n + 1) if got.get(i) != "A"]
    assert not missing, f"OMR A4 uyğunsuz: { {i: got.get(i) for i in missing} } status={body.get('status')} detail={body.get('detail')}"
    detected = {f"Q{i}": "A" for i in range(1, n + 1)}
    # şagird kodu sahələrini OMR cavabından götür
    for k, v in (body.get("answers") or {}).items():
        detected[str(k)] = v
    code = extract_student_code_from_detected(detected, cfg)
    assert code == STUDENT, f"şagird kodu {code!r} gözlənilən {STUDENT}"
    score, mx, _bd = score_exam(detected, _keys(n, "A"), _exam(n))
    assert score == mx == float(n)


def test_filled_a3_booklet_scores_and_matches_student():
    base = _minimal_dim_az_freeform_cfg()
    n = 8
    base.update(
        {
            "sheet_format": "a3_duplex_fold",
            "paper_size": "A3L",
            "question_count": n,
            "columns_count": 2,
            "options_per_question": 4,
            "single_page_layout": True,
        }
    )
    mcq = {i: "C" for i in range(1, n + 1)}
    pdf, _uuid = generate_answer_sheet_pdf(base, exam_id=2)
    full = get_omr_template(base)
    panels = full.get("fold_panel_templates") or {}
    assert set(panels) >= {"1", "2", "3", "4"}

    faces: dict[int, Image.Image] = {}
    doc_pages = 2
    for page_i in range(doc_pages):
        faces[page_i + 1] = render_pdf_page(pdf, page_i)

    for panel_s, ptpl in panels.items():
        panel = int(panel_s)
        face, x_mm, y_mm = panel_origin_on_face_mm(panel)
        img = faces[face]
        faces[face] = mark_bubbles(
            img,
            ptpl,
            mcq=mcq,
            student_code=STUDENT if panel == 1 else "",
            offset_px=mm_offset_px(x_mm, y_mm),
        )

    merged: dict[str, str] = {}
    for face, img in faces.items():
        png = image_png(img)
        boxes = split_scan_face_to_panels(img.width, img.height, face)
        im = Image.open(io.BytesIO(png))
        for panel, box in boxes.items():
            crop = im.crop(box)
            body = _call_omr(image_png(crop), {"omr_template": panels[str(panel)], "question_count": n})
            for k, v in (body.get("answers") or {}).items():
                if str(v or "").strip():
                    merged[str(k)] = str(v)

    got = _mcq_answers({"answers": merged})
    missing = [i for i in range(1, n + 1) if got.get(i) != "C"]
    assert not missing, f"OMR A3 uyğunsuz: { {i: got.get(i) for i in missing} } keys={list(merged)[:30]}"
    detected = {f"Q{i}": "C" for i in range(1, n + 1)}
    detected.update(merged)
    code = extract_student_code_from_detected(detected, base)
    assert code == STUDENT, f"A3 şagird kodu {code!r}"
    score, mx, _bd = score_exam(detected, _keys(n, "C"), _exam(n))
    assert score == mx == float(n)
