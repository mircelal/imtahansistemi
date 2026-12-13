import json, sys, time
import cv2, numpy as np
sys.path.insert(0, "/app"); sys.path.insert(0, "/app/scripts")
import processor as P
import stress_bench as S

tmpl = json.load(open("/tmp/tmpl.json"))
full = P._resolve_template(tmpl)
base = cv2.copyMakeBorder(cv2.imread("/tmp/base.png"), 200, 200, 200, 200, cv2.BORDER_CONSTANT, value=(255, 255, 255))
img = S.phone(base)
ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])
b = buf.tobytes()
dec = P._decode_bgr(b)
quads = P._detect_fiducial_quad_candidates(dec)
print("quads", [q.round().tolist() for q in quads])
import fast_engine as F
pw, ph = full["pageDimensions"]
for q in quads:
    w = P._warp_quad_to_page(dec, q, pw, ph, P._fiducial_inset_px(pw, ph))
    print(F.alignment_score(F.to_gray_half(w), full))
t0 = time.time()
r = P._fast_path(b, full, full["outputColumns"], 85, None, None)
print(time.time() - t0, None if r is None else (r["status"], r["alignment_score"]))
