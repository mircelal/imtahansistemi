"""Synthetic scan-degradation benchmark (run inside omr-service container).

Inputs in /tmp: base.png, tmpl.json, exp.json (see backend/scripts/parity_dump_base.py).
"""
from __future__ import annotations

import json
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, "/app")
import processor as P  # noqa: E402


def rotate(a, deg):
    h, w = a.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), deg, 1.0)
    return cv2.warpAffine(a, m, (w, h), borderValue=(255, 255, 255))


def perspective(a, k):
    h, w = a.shape[:2]
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = np.float32(
        [[w * k, h * k], [w * (1 - k * 0.5), h * k * 0.3], [w * (1 - k), h * (1 - k * 0.4)], [w * k * 0.4, h * (1 - k)]]
    )
    return cv2.warpPerspective(a, cv2.getPerspectiveTransform(src, dst), (w, h), borderValue=(200, 200, 200))


def phone(a):
    h, w = a.shape[:2]
    grad = np.tile(np.linspace(0.65, 1.05, w, dtype=np.float32), (h, 1))[:, :, None]
    out = np.clip(a.astype(np.float32) * grad, 0, 255)
    out = cv2.GaussianBlur(out, (0, 0), 2.2)
    out += np.random.normal(0, 6, out.shape).astype(np.float32)
    out = np.clip(out, 0, 255).astype(np.uint8)
    small = cv2.resize(out, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)


def faint(a):
    return np.clip(70 + a.astype(np.float32) * 0.72, 0, 255).astype(np.uint8)


def main():
    only = sys.argv[1:] 
    tmpl = json.load(open("/tmp/tmpl.json"))
    pass
    exp = json.load(open("/tmp/exp.json"))
    base = cv2.imread("/tmp/base.png")
    # real skan: vərəq ətrafında kənar boşluq olur (fiducial kəsilməsin)
    if "--nopad" in only:
        only = [x for x in only if x != "--nopad"]
    else:
        base = cv2.copyMakeBorder(base, 200, 200, 200, 200, cv2.BORDER_CONSTANT, value=(255, 255, 255))
    cases = {
        "clean": lambda a: a,
        "rot_1.5deg": lambda a: rotate(a, 1.5),
        "rot_-3deg": lambda a: rotate(a, -3.0),
        "perspective_light": lambda a: perspective(a, 0.015),
        "phone_blur_light": phone,
        "faint_pencil": faint,
        "phone+rot+persp": lambda a: phone(rotate(perspective(a, 0.012), 1.2)),
    }
    for name, fn in cases.items():
        if only and name not in only:
            continue
        arr = fn(base.copy())
        ok, buf = cv2.imencode(".jpg", arr, [cv2.IMWRITE_JPEG_QUALITY, 90])
        t0 = time.time()
        out = P.process_omr(buf.tobytes(), dict(tmpl))
        dt = time.time() - t0
        ans = out.get("answers") or {}
        good = sum(1 for k, v in exp.items() if str(ans.get(k, "")).upper() == v)
        wrong = sum(1 for k, v in exp.items() if str(ans.get(k, "")) not in ("", v))
        print(
            json.dumps(
                {
                    "case": name,
                    "acc": round(good / len(exp), 3),
                    "wrong": wrong,
                    "blank": len(exp) - good - wrong,
                    "status": out.get("status"),
                    "codes": out.get("review_codes"),
                    "sec": round(dt, 1), "qr": bool(out.get("sheet_uuid")), "engine": out.get("engine", "omrchecker"),
                },
                ensure_ascii=False,
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
