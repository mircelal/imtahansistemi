import json, random, sys
import cv2, numpy as np
sys.path.insert(0, "/app"); sys.path.insert(0, "/app/scripts")
import processor as P
import fast_engine as F
import stress_random as R
import stress_bench as S

kind = sys.argv[1] if len(sys.argv) > 1 else "phone"
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 3
rng = random.Random(seed); np.random.seed(seed)
tmpl = json.load(open("/tmp/tmpl.json")); full = P._resolve_template(tmpl)
pw, ph = full["pageDimensions"]
blank = cv2.imread("/tmp/blank.png")
img = blank.copy()
truth = {}
for qn, block, i, values, bd in R.question_blocks(full):
    j = rng.randrange(len(values)); cx, cy = F.bubble_xy(block, i, j, bd)
    R.draw_mark(img, cx, cy, bd, "full", rng); truth[qn] = values[j]
k, jpg = R.degrade_pages(img, rng, kind)
cv2.imwrite("/tmp/pg.jpg", cv2.imdecode(np.frombuffer(jpg, np.uint8), 1))
st = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
H = st.shape[0]; half_h = ph // 2
ins = P._fiducial_inset_px(pw, ph)
for name, sub, o0 in (("top", st[:H//2], 0), ("bot", st[H//2:], half_h)):
    quads = P._detect_fiducial_quad_candidates(sub)
    tp = F.crop_template_y(full, o0, o0 + half_h)
    print(name, sub.shape, "quads", len(quads))
    for q in quads[:4]:
        w = P._warp_quad_to_page(sub, q, pw, half_h, ins)
        g = F.to_gray_half(w)
        dec = F.decode_mcq(g, tp)
        # truth by label
        good = tot = 0
        for key, d in dec.items():
            qn = int(key[1:]); tot += 1
            good += d["answer"] == truth.get(qn)
        print("   ", q.round().tolist(), "edge", round(F.alignment_score(g, tp), 3), "grad", round(F.ring_gradient_ratio(g, tp), 3), "acc", good, "/", tot)

