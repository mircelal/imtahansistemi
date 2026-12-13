import glob, json, sys
import cv2, numpy as np
sys.path.insert(0, "/app"); sys.path.insert(0, "/app/scripts")
import processor as P
import fast_engine as F

full = P._resolve_template(json.load(open("/tmp/tmpl.json")))
pw, ph = full["pageDimensions"]; half_h = ph // 2
ins = P._fiducial_inset_px(pw, ph)
for f in sorted(glob.glob("/tmp/hard_*.jpg")):
    st = cv2.imread(f); H = st.shape[0]
    print(f, st.shape)
    for name, sub, o0 in (("top", st[:H//2], 0), ("bot", st[H//2:], half_h)):
        tp = F.crop_template_y(full, o0, o0 + half_h)
        quads = P._detect_fiducial_quad_candidates(sub)
        cc = P._corner_fiducial_candidates(sub)
        row = []
        for q in quads[:4]:
            w = P._warp_quad_to_page(sub, q, pw, half_h, ins); g = F.to_gray_half(w)
            row.append((round(F.alignment_score(g, tp), 3), round(F.ring_gradient_ratio(g, tp), 2)))
        print("  ", name, "cands", None if cc is None else [len(c) for c in cc], row)
