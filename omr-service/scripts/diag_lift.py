import json, random, sys
import cv2, numpy as np
sys.path.insert(0, "/app"); sys.path.insert(0, "/app/scripts")
import processor as P
import fast_engine as F
import stress_random as R

rng = random.Random(11); np.random.seed(11)
tmpl = json.load(open("/tmp/tmpl.json")); full = P._resolve_template(tmpl)
pw, ph = full["pageDimensions"]; half_h = ph // 2; ins = P._fiducial_inset_px(pw, ph)
blank = cv2.imread("/tmp/blank.png"); H = blank.shape[0]
img = blank.copy()
for qn, block, i, values, bd in R.question_blocks(full):
    j = rng.randrange(len(values)); cx, cy = F.bubble_xy(block, i, j, bd); R.draw_mark(img, cx, cy, bd, "full", rng)

def report(name, st):
    Hs = st.shape[0]
    for hn, sub, o0 in (("top", st[:Hs//2], 0), ("bot", st[Hs//2:], half_h)):
        tp = F.crop_template_y(full, o0, o0 + half_h)
        quads = P._detect_fiducial_quad_candidates(sub)
        rows = []
        for q in quads[:4]:
            w = P._warp_quad_to_page(sub, q, pw, half_h, ins); g = F.to_gray_half(w)
            rh, bh = F.edge_lift(g, tp)
            rows.append((round(F.alignment_score(g, tp), 2), round(rh, 2), round(bh, 2), round(rh / max(bh, 1e-3), 2)))
        print(f"{name:20s}{hn}", rows)

def dec(b): return cv2.imdecode(np.frombuffer(b, np.uint8), 1)
report("clean scan", dec(R.degrade_pages(img, rng, "scan")[1]))
report("phone", dec(R.degrade_pages(img, rng, "phone")[1]))
report("phone_hard", dec(R.degrade_pages(img, rng, "phone_hard")[1]))
o = img.copy(); cv2.rectangle(o, (0, 0), (160, 160), (255, 255, 255), -1)
report("p1 marker occl", dec(R.degrade_pages(o, rng, "scan")[1]))
noise = (np.random.rand(7416, 2881, 3) * 255).astype(np.uint8)
report("noise", noise)
