"""Print→scan smoke: sheet PDF → raster → synthetic marks → omr-service → expected vs read.

Examine-class outcomes: ok / manual_review (+review_codes) / error.
Usage (inside backend container): python scripts/parity_smoke_ck.py [exam_id]
"""
from __future__ import annotations

import io
import json
import sys

import fitz  # PyMuPDF
import httpx
from PIL import Image, ImageDraw
from sqlalchemy import select

from app.config import get_settings
from app.database_sync import SyncSessionLocal
from app.models.entities import AnswerSheetTemplate
from app.services.pdf_generator import get_omr_template
from app.services.storage import StorageService

DPI = 300


_STACK = False


def raster_page(pdf: bytes, page_index: int = 0) -> Image.Image:
    doc = fitz.open(stream=pdf, filetype="pdf")

    def one(i: int) -> Image.Image:
        pix = doc[i].get_pixmap(dpi=DPI, alpha=False)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

    if _STACK and len(doc) >= 2:
        a, b = one(0), one(1)
        out = Image.new("RGB", (a.width, a.height + b.height), (255, 255, 255))
        out.paste(a, (0, 0))
        out.paste(b, (0, a.height))
        return out
    return one(page_index)


def call_omr(img: Image.Image, tmpl: dict, settings) -> dict:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    r = httpx.post(
        f"{settings.omr_service_url}/process",
        files={"file": ("scan.jpg", buf.getvalue(), "image/jpeg")},
        data={"template_config": json.dumps(tmpl), "skip_qr": "1"},
        timeout=180.0,
    )
    r.raise_for_status()
    return r.json()


def mark_mcq(img: Image.Image, tmpl: dict, qs: list[int]) -> dict[str, str]:
    """Fill bubble A..E pattern for given questions using template fieldBlocks."""
    draw = ImageDraw.Draw(img)
    bd = int((tmpl.get("bubbleDimensions") or [28, 28])[0])
    expected: dict[str, str] = {}
    blocks = tmpl.get("fieldBlocks") or {}
    letters = "ABCDE"
    for block in blocks.values():
        if not isinstance(block, dict):
            continue
        labels = block.get("fieldLabels") or []
        values = block.get("bubbleValues") or []
        if not labels or not values:
            continue
        ox, oy = block.get("origin") or [0, 0]
        bg = float(block.get("bubblesGap") or 35)
        lg = float(block.get("labelsGap") or bg)
        direction = str(block.get("direction") or "horizontal")
        for i, lab in enumerate(labels):
            key = str(lab)
            if not key.lower().startswith("q"):
                continue
            try:
                qn = int(key[1:])
            except ValueError:
                continue
            if qn not in qs:
                continue
            choice = letters[(qn - 1) % 5]
            if choice not in values:
                continue
            j = values.index(choice)
            if direction == "vertical":
                cx = ox + i * lg + bd / 2
                cy = oy + j * bg + bd / 2
            else:
                cx = ox + j * bg + bd / 2
                cy = oy + i * lg + bd / 2
            r = bd * 0.42
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(15, 15, 15))
            expected[f"Q{qn}"] = choice
    return expected


def main() -> None:
    exam_id = int(sys.argv[1]) if len(sys.argv) > 1 else 233
    settings = get_settings()
    storage = StorageService()
    with SyncSessionLocal() as db:
        sheet = db.scalar(
            select(AnswerSheetTemplate)
            .where(
                AnswerSheetTemplate.exam_id == exam_id,
                AnswerSheetTemplate.is_draft.is_(False),
                AnswerSheetTemplate.pdf_path.is_not(None),
            )
            .order_by(AnswerSheetTemplate.id.desc())
        )
    if not sheet:
        print("NO SHEET for exam", exam_id)
        sys.exit(1)
    cfg = dict(sheet.template_config or {})
    tmpl = cfg.get("omr_template") or get_omr_template(cfg)
    pdf = storage.get_bytes(settings.minio_bucket_sheets, sheet.pdf_path)
    doc = fitz.open(stream=pdf, filetype="pdf")
    print(f"pdf pages={len(doc)} page0={doc[0].rect.width:.0f}x{doc[0].rect.height:.0f}pt")
    print("template page dims:", tmpl.get("pageDimensions"), "blocks:", len(tmpl.get("fieldBlocks") or {}))

    global _STACK
    pd = tmpl.get("pageDimensions") or [1, 1]
    r0 = doc[0].rect
    _STACK = len(doc) >= 2 and (pd[1] / pd[0]) > 1.4 * (r0.height / r0.width)
    print("stitched two pages:", _STACK)
    report: dict[str, dict] = {}

    # 1) blank print (Examine: all empty / doubtful)
    blank = raster_page(pdf, 0)
    out = call_omr(blank, tmpl, settings)
    report["blank"] = {
        "status": out.get("status"),
        "codes": out.get("review_codes"),
        "conf": out.get("confidence"),
        "blank_ratio": out.get("blank_ratio"),
    }

    # 2) clean marks Q1..24 (class: ok)
    img = raster_page(pdf, 0)
    exp = mark_mcq(img, tmpl, list(range(1, 25)))
    out = call_omr(img, tmpl, settings)
    ans = out.get("answers") or {}
    ok = sum(1 for k, v in exp.items() if str(ans.get(k, "")).upper() == v)
    report["marked_clean"] = {
        "status": out.get("status"),
        "codes": out.get("review_codes"),
        "expected": len(exp),
        "matched": ok,
        "acc": round(ok / len(exp), 3) if exp else None,
        "conf": out.get("confidence"),
    }

    # 3) markers occluded (Examine: Markers not found)
    bad = raster_page(pdf, 0)
    d = ImageDraw.Draw(bad)
    w, h = bad.size
    m = int(min(w, h) * 0.07)
    for box in ([0, 0, m, m], [w - m, 0, w, m], [0, h - m, m, h], [w - m, h - m, w, h]):
        d.rectangle(box, fill=(255, 255, 255))
    out = call_omr(bad, tmpl, settings)
    report["no_markers"] = {
        "status": out.get("status"),
        "codes": out.get("review_codes"),
        "detail": out.get("detail"),
    }

    # 4) double mark Q1 (Examine: MULTI)
    dbl = raster_page(pdf, 0)
    exp2 = mark_mcq(dbl, tmpl, [1])
    draw = ImageDraw.Draw(dbl)
    bd = int((tmpl.get("bubbleDimensions") or [28, 28])[0])
    # extra B on Q1 if Q1 is horizontal block
    for block in (tmpl.get("fieldBlocks") or {}).values():
        if isinstance(block, dict) and "Q1" in [str(x) for x in (block.get("fieldLabels") or [])] or "q1" in [
            str(x).lower() for x in (block.get("fieldLabels") or [])
        ]:
            ox, oy = block.get("origin") or [0, 0]
            bg = float(block.get("bubblesGap") or 35)
            lg = float(block.get("labelsGap") or bg)
            vals = block.get("bubbleValues") or []
            labels = [str(x).lower() for x in (block.get("fieldLabels") or [])]
            i = labels.index("q1")
            j = vals.index("B") if "B" in vals else 1
            if str(block.get("direction") or "") == "vertical":
                cx, cy = ox + i * lg + bd / 2, oy + j * bg + bd / 2
            else:
                cx, cy = ox + j * bg + bd / 2, oy + i * lg + bd / 2
            r = bd * 0.42
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(15, 15, 15))
            break
    out = call_omr(dbl, tmpl, settings)
    report["double_mark_q1"] = {
        "status": out.get("status"),
        "codes": out.get("review_codes"),
        "q1": (out.get("answers") or {}).get("Q1"),
        "multi": out.get("multi_marked"),
    }

    print(json.dumps(report, ensure_ascii=False, indent=2))
    # Parity classes
    verdict = []
    if "blank_sheet" in (report["blank"]["codes"] or []):
        verdict.append("blank→review ✓")
    else:
        verdict.append("blank→ok ✗")
    acc = report["marked_clean"].get("acc") or 0
    verdict.append(f"marked acc={acc} {'✓' if acc >= 0.9 else '✗'}")
    nm = report["no_markers"]
    verdict.append(
        "no_markers→review ✓" if nm["status"] == "manual_review" else "no_markers→" + str(nm["status"]) + " ✗"
    )
    dm = report["double_mark_q1"]
    verdict.append(
        "double→MULTI/review ✓"
        if (dm.get("q1") == "MULTI" or dm["status"] != "ok" or "multi_marked" in (dm["codes"] or []))
        else "double→ok ✗"
    )
    print("VERDICT:", " | ".join(verdict))


if __name__ == "__main__":
    main()
