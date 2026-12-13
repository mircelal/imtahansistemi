import json, sys
import cv2, numpy as np
sys.path.insert(0, "/app"); sys.path.insert(0, "/app/scripts")
import processor as P
import fast_engine as F

full = P._resolve_template(json.load(open("/tmp/tmpl.json")))
pw, ph = full["pageDimensions"]; half_h = ph // 2; ins = P._fiducial_inset_px(pw, ph)
img = cv2.imread("/tmp/blank.png"); H = img.shape[0]
print("img", img.shape, "page", pw, ph, "inset", ins)
for name, sub, o0 in (("top", img[:H//2], 0), ("bot", img[H//2:], half_h)):
    tp = F.crop_template_y(full, o0, o0 + half_h)
    quads = P._detect_fiducial_quad_candidates(sub)
    print(name, "blocks", len(tp["fieldBlocks"]), "quads", [q.round().tolist() for q in quads])
    for q in quads:
        w = P._warp_quad_to_page(sub, q, pw, half_h, ins)
        n, fl = F.verify_markers(w, pw, half_h, ins)
        g = F.to_gray_half(w)
        print("   verify", n, fl, "edge", round(F.alignment_score(g, tp), 3), "grad", round(F.ring_gradient_ratio(g, tp), 2))
