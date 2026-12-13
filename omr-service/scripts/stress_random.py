"""Təsadüfi çap-skan simulyasiyası: müxtəlif işarə üslubları + degradasiya + ground truth.

Inputs in /tmp: blank.png, tmpl.json (backend/scripts/parity_dump_base.py).
Usage: python scripts/stress_random.py [N=20] [seed=1]
Hesabat: silent_wrong (səhv cavab, amma bayraqsız) hədəf = 0.
"""
from __future__ import annotations

import json
import random
import re
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, "/app")
sys.path.insert(0, "/app/scripts")
import fast_engine as F  # noqa: E402
import processor as P  # noqa: E402
import stress_bench as S  # noqa: E402


def draw_mark(img, cx, cy, bd, style, rng):
    r = bd * 0.42
    if style == "full":
        cv2.circle(img, (int(cx), int(cy)), int(r), (15, 15, 15), -1)
    elif style == "partial":
        cv2.circle(img, (int(cx), int(cy)), int(bd * 0.30), (45, 45, 45), -1)
    elif style == "pencil":
        cv2.circle(img, (int(cx), int(cy)), int(bd * 0.40), (105, 105, 105), -1)
    elif style == "tick":
        d = int(bd * 0.38)
        cv2.line(img, (int(cx - d), int(cy - d)), (int(cx + d), int(cy + d)), (20, 20, 20), 7)
        cv2.line(img, (int(cx - d), int(cy + d)), (int(cx + d), int(cy - d)), (20, 20, 20), 7)
    elif style == "sloppy":
        ox, oy = rng.uniform(-0.15, 0.15) * bd, rng.uniform(-0.15, 0.15) * bd
        cv2.circle(img, (int(cx + ox), int(cy + oy)), int(bd * 0.46), (25, 25, 25), -1)


def question_blocks(tmpl):
    bd = float((tmpl.get("bubbleDimensions") or [28, 28])[0])
    for block in (tmpl.get("fieldBlocks") or {}).values():
        if not isinstance(block, dict):
            continue
        labels = block.get("fieldLabels") or []
        values = F._block_values(block)
        for i, lab in enumerate(labels):
            m = re.match(r"^q(\d+)$", str(lab), re.I)
            if m and values:
                yield int(m.group(1)), block, i, values, bd


def degrade_pages(img, rng, kind=None):
    """İki səhifəni ayrı-ayrı skan et (hər biri öz əyriliyi/işığı), sonra worker kimi şaquli birləşdir."""
    h = img.shape[0] // 2
    kind = kind or rng.choice(["scan", "scan_rot", "phone", "phone_hard", "lowjpeg", "shadow"])
    outs = []
    for part in (img[:h], img[h:]):
        part = cv2.copyMakeBorder(part, 200, 200, 200, 200, cv2.BORDER_CONSTANT, value=(255, 255, 255))
        _, jpg = degrade(part, rng, kind)
        outs.append(cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR))
    w = max(o.shape[1] for o in outs)
    canvas = np.full((outs[0].shape[0] + outs[1].shape[0], w, 3), 255, np.uint8)
    canvas[: outs[0].shape[0], : outs[0].shape[1]] = outs[0]
    canvas[outs[0].shape[0] :, : outs[1].shape[1]] = outs[1]
    ok, buf = cv2.imencode(".jpg", canvas, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return kind, buf.tobytes()


def degrade(a, rng, kind=None):
    k = kind or rng.choice(["scan", "scan_rot", "phone", "phone_hard", "lowjpeg", "shadow"])
    if k == "scan":
        out = a
    elif k == "scan_rot":
        out = S.rotate(a, rng.uniform(-2.5, 2.5))
    elif k == "phone":
        out = S.phone(S.rotate(S.perspective(a, rng.uniform(0.005, 0.015)), rng.uniform(-1.5, 1.5)))
    elif k == "phone_hard":
        out = S.phone(S.rotate(S.perspective(a, rng.uniform(0.015, 0.025)), rng.uniform(-3, 3)))
        out = cv2.GaussianBlur(out, (0, 0), 2.0)
    elif k == "lowjpeg":
        out = S.rotate(a, rng.uniform(-1, 1))
    else:  # shadow
        h, w = a.shape[:2]
        g = np.tile(np.linspace(rng.uniform(0.45, 0.7), 1.0, h, dtype=np.float32)[:, None], (1, w))[:, :, None]
        out = np.clip(S.rotate(a, rng.uniform(-1, 1)).astype(np.float32) * g, 0, 255).astype(np.uint8)
    q = 35 if k == "lowjpeg" else rng.choice([70, 85, 92])
    ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, q])
    return k, buf.tobytes()


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    rng = random.Random(seed)
    np.random.seed(seed)
    tmpl = json.load(open("/tmp/tmpl.json"))
    blank = cv2.imread("/tmp/blank.png")
    pad = 0  # işarələr boş vərəqin üzərinə çəkilir; kənar boşluq səhifə-başına degrade_pages-də əlavə olunur
    qs = list(question_blocks(P._resolve_template(tmpl)))
    tot = dict(q=0, correct=0, silent_wrong=0, flagged_wrong=0, missed=0, multi_ok=0, multi_total=0,
               false_multi=0, sheets=0, review_sheets=0, sec=0.0, fallback=0)
    by_kind: dict[str, dict] = {}
    for s in range(n):
        img = blank.copy()
        truth: dict[int, str] = {}
        for qn, block, i, values, bd in qs:
            roll = rng.random()
            if roll < 0.08:
                truth[qn] = ""  # blank
                continue
            if roll < 0.12:
                a, b = rng.sample(range(len(values)), 2)
                for j in (a, b):
                    cx, cy = F.bubble_xy(block, i, j, bd)
                    draw_mark(img, cx + pad, cy + pad, bd, "full", rng)
                truth[qn] = "MULTI"
                continue
            j = rng.randrange(len(values))
            cx, cy = F.bubble_xy(block, i, j, bd)
            draw_mark(img, cx + pad, cy + pad, bd, rng.choices(["full", "partial", "pencil", "tick", "sloppy"], [5, 1, 2, 1, 2])[0], rng)
            truth[qn] = values[j]
            if rng.random() < 0.06:  # pozulma qalığı başqa bubble-da
                jj = (j + 1) % len(values)
                cx, cy = F.bubble_xy(block, i, jj, bd)
                cv2.circle(img, (int(cx + pad), int(cy + pad)), int(bd * 0.4), (212, 212, 212), -1)
        kind, jpg = degrade_pages(img, rng)
        if kind == "phone_hard":
            open(f"/tmp/hard_{s}.jpg", "wb").write(jpg)
        t0 = time.time()
        out = P.process_omr(jpg, dict(tmpl))
        dt = time.time() - t0
        ans = out.get("answers") or {}
        dbt = set(out.get("doubtful_questions") or [])
        st = by_kind.setdefault(kind, dict(sheets=0, q=0, correct=0, silent_wrong=0))
        st["sheets"] += 1
        tot["sheets"] += 1
        tot["sec"] += dt
        if out.get("engine") != "fast":
            tot["fallback"] += 1
        if out.get("status") != "ok":
            tot["review_sheets"] += 1
        for qn, t in truth.items():
            got = str(ans.get(f"q{qn}") or ans.get(f"Q{qn}") or "")
            tot["q"] += 1
            st["q"] += 1
            if t == "MULTI":
                tot["multi_total"] += 1
            if got == t:
                tot["correct"] += 1
                st["correct"] += 1
                if t == "MULTI":
                    tot["multi_ok"] += 1
            else:
                flagged = qn in dbt or got == "MULTI" or got == ""
                if t == "" and got == "MULTI":
                    tot["false_multi"] += 1
                elif got == "":
                    tot["missed"] += 1  # boş qaldı: operatora gedir (səssiz səhv deyil)
                elif qn in dbt:
                    tot["flagged_wrong"] += 1
                else:
                    tot["silent_wrong"] += 1
                    st["silent_wrong"] += 1
                    print(f"  silent wrong sheet{s} {kind} q{qn}: truth={t!r} got={got!r}", flush=True)
    print(json.dumps({"totals": tot, "by_kind": by_kind}, ensure_ascii=False, indent=1))
    print("avg sec/sheet", round(tot["sec"] / max(1, tot["sheets"]), 2))


if __name__ == "__main__":
    main()
