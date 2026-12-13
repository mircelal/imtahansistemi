import json, sys, time
import cv2, numpy as np
sys.path.insert(0, "/app"); sys.path.insert(0, "/app/scripts")
import processor as P
import fast_engine as F
import stress_bench as S

tmpl = P._resolve_template(json.load(open("/tmp/tmpl.json")))
exp = json.load(open("/tmp/exp.json"))
base0 = cv2.imread("/tmp/base.png")
base = cv2.copyMakeBorder(base0, 200, 200, 200, 200, cv2.BORDER_CONSTANT, value=(255, 255, 255))
pw, ph = tmpl["pageDimensions"]
ins = P._fiducial_inset_px(pw, ph)
cases = [("clean", lambda a: a), ("rot1.5", lambda a: S.rotate(a, 1.5)), ("rot-3", lambda a: S.rotate(a, -3)),
         ("persp", lambda a: S.perspective(a, 0.015)), ("phone", S.phone), ("faint", S.faint),
         ("phone+rot+persp", lambda a: S.phone(S.rotate(S.perspective(a, 0.012), 1.2)))]
for name, fn in cases:
    img = fn(base.copy())
    t0 = time.time()
    quads = P._detect_fiducial_quad_candidates(img)
    row = []
    for q in quads[:4]:
        w = P._warp_quad_to_page(img, q, pw, ph, ins)
        g = F.to_gray_half(w)
        sc = F.alignment_score(g, tmpl)
        dec = F.decode_mcq(g, tmpl)
        good = sum(1 for k, v in exp.items() if dec.get(k.lower(), {}).get("answer") == v)
        wrong = sum(1 for k, v in exp.items() if dec.get(k.lower(), {}).get("answer") not in ("", v))
        extra = sum(1 for k, d in dec.items() if k.upper() not in exp and d["answer"] not in ("",))
        row.append((round(sc, 3), good, wrong, extra))
    print(name, f"{time.time()-t0:.1f}s", row)
