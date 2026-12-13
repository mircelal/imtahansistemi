"""Neqativ testlər: səssiz səhv yox, düzgün bayraq olmalıdır."""
import json, random, sys, time
import cv2, numpy as np
sys.path.insert(0, "/app"); sys.path.insert(0, "/app/scripts")
import processor as P
import fast_engine as F
import stress_random as R

rng = random.Random(11); np.random.seed(11)
tmpl = json.load(open("/tmp/tmpl.json")); full = P._resolve_template(tmpl)
blank = cv2.imread("/tmp/blank.png")
H = blank.shape[0]

def run(name, img_bytes):
    t0 = time.time()
    out = P.process_omr(img_bytes, dict(tmpl))
    nfill = sum(1 for k, v in (out.get("answers") or {}).items() if k.startswith("q") and v not in ("", None))
    print(f"{name:28s} engine={out.get('engine','legacy')} status={out['status']} codes={out['review_codes']} filled_q={nfill} {time.time()-t0:.1f}s", flush=True)

def stitched(img, kind="phone"):
    return R.degrade_pages(img, rng, kind)[1]

# 1) boş kart
run("blank phone", stitched(blank.copy()))
run("blank scan", stitched(blank.copy(), "scan"))

# 2) işarəli kart, page-2 sol-yuxarı marker silinib (üzərinə ağ)
img = blank.copy()
truth = {}
for qn, block, i, values, bd in R.question_blocks(full):
    j = rng.randrange(len(values)); cx, cy = F.bubble_xy(block, i, j, bd)
    R.draw_mark(img, cx, cy, bd, "full", rng)
occ = img.copy()
h = H // 2
cv2.rectangle(occ, (0, h), (160, h + 160), (255, 255, 255), -1)
run("marked, p2 marker occluded", stitched(occ, "scan"))
occ2 = img.copy()
cv2.rectangle(occ2, (0, 0), (160, 160), (255, 255, 255), -1)
run("marked, p1 marker occluded", stitched(occ2, "scan"))

# 3) kart deyil (səs-küylü foto)
noise = (np.random.rand(7416, 2881, 3) * 255).astype(np.uint8)
ok, buf = cv2.imencode(".jpg", noise)
run("random noise image", buf.tobytes())
white = np.full((7416, 2881, 3), 255, np.uint8)
ok, buf = cv2.imencode(".jpg", white)
run("white image", buf.tobytes())
