import json, sys
import cv2, numpy as np
sys.path.insert(0, "/app"); sys.path.insert(0, "/app/scripts")
import processor as P
import stress_bench as S

tmpl = P._resolve_template(json.load(open("/tmp/tmpl.json")))
exp = json.load(open("/tmp/exp.json"))
base0 = cv2.imread("/tmp/base.png")
base = cv2.copyMakeBorder(base0, 200, 200, 200, 200, cv2.BORDER_CONSTANT, value=(255, 255, 255))
pw, ph = tmpl["pageDimensions"]
print("page", pw, ph, "img", base.shape, "inset", P._fiducial_inset_px(pw, ph))
cases = [("clean", lambda a: a), ("rot1.5", lambda a: S.rotate(a, 1.5)), ("rot-3", lambda a: S.rotate(a, -3)),
         ("persp", lambda a: S.perspective(a, 0.015)), ("phone", S.phone), ("phone+rot+persp", lambda a: S.phone(S.rotate(S.perspective(a, 0.012), 1.2)))]
for name, fn in cases:
    img = fn(base.copy())
    quads = P._detect_fiducial_quad_candidates(img)
    res = []
    for qi, q in enumerate(quads[:4]):
        w = P._warp_quad_to_page(img, q, pw, ph, P._fiducial_inset_px(pw, ph))
        dec = P._intensity_decode_sheet(w, tmpl)
        good = sum(1 for k, v in exp.items() if str(dec.get(k.lower(), dec.get(k, ""))).upper() == v)
        res.append(good)
    print(name, "quads", len(quads), "intensity acc per quad", res)
    if quads:
        print("   q0", quads[0].round().tolist())
