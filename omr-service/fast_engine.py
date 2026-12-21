"""Sürətli OMR oxuma: fiducial warp + illuminasiya-normalizasiya olunmuş bubble intensivliyi.

OMRChecker subprocess-i (15–90 s) əvəzinə ~1–3 s. Əmin olmayanda "doubtful" / "multi" işarələyir,
səssiz səhv qaytarmamağa üstünlük verir. Direction-aware (vertical/horizontal bloklar).
"""
from __future__ import annotations

import re
from typing import Any

import cv2
import numpy as np

SCALE = 0.5  # işləmə miqyası (yarı-rezolyusiya)

# Qərar hədləri (normallaşdırılmış 0..255 qrayda; baseline = boş bubble)
T_MARK = 40.0  # bundan tünd → dolu
T_DOUBT = 22.0  # bu ilə T_MARK arası → zəif iz (şübhəli)
T_STRONG = 60.0  # bundan zəif dolu → "light mark" şübhəli
MULTI_RATIO = 0.7  # ikinci/birinci ≥ bu → MULTI

_Q_RE = re.compile(r"^q(\d+)$", re.I)

_DEFAULT_VALUES = {
    "QTYPE_MCQ2": ["A", "B"],
    "QTYPE_MCQ3": ["A", "B", "C"],
    "QTYPE_MCQ4": ["A", "B", "C", "D"],
    "QTYPE_MCQ5": ["A", "B", "C", "D", "E"],
    "QTYPE_INT": [str(i) for i in range(10)],
    "QTYPE_INT_FROM_1": [str(i) for i in range(1, 10)] + ["0"],
}


def _block_values(block: dict[str, Any]) -> list[str]:
    vals = block.get("bubbleValues")
    if not vals:
        vals = _DEFAULT_VALUES.get(str(block.get("fieldType") or ""), [])
    return [str(v) for v in vals]


def _block_direction(block: dict[str, Any]) -> str:
    """QTYPE_INT rəqəm sütunları PDF-də şaquli 0–9; köhnə şablonlarda direction yoxdursa vertical."""
    raw = str(block.get("direction") or "").strip().lower()
    if raw in ("vertical", "horizontal"):
        return raw
    ft = str(block.get("fieldType") or "")
    if ft in ("QTYPE_INT", "QTYPE_INT_FROM_1"):
        return "vertical"
    return "horizontal"


def bubble_xy(block: dict[str, Any], i: int, j: int, bd: float) -> tuple[float, float]:
    """Label i, value j → bubble mərkəzi (tam rezolyusiya piksel)."""
    ox, oy = block.get("origin") or [0, 0]
    bg = float(block.get("bubblesGap") or 35)
    lg = float(block.get("labelsGap") or bg)
    if _block_direction(block) == "vertical":
        return float(ox) + i * lg + bd / 2, float(oy) + j * bg + bd / 2
    return float(ox) + j * bg + bd / 2, float(oy) + i * lg + bd / 2


DOT_R = 4  # mərkəz nöqtəsi (300 dpi: fiducial nöqtə radiusu ≈ 6 px; içəridə 4)
ANN_IN, ANN_OUT = 10, 16  # nöqtə ətrafındakı ağ boşluq (halqalara qədər)
MARKER_MIN_CONTRAST = 0.25  # (halqa − nöqtə) / halqa


def verify_markers(
    warped_bgr: np.ndarray, pw: int, ph: int, inset: int, search: int = 10
) -> tuple[int, list[bool]]:
    """Warp-dan sonra 4 künc fiducial-ının (mərkəz nöqtəsi + ağ boşluq) gözlənilən yerdə olduğunu yoxla.

    Stray dairəni marker kimi qəbul etməməyin əsas qoruması. Yalnız 300 dpi nominal sahələr üçün.
    """
    gray = cv2.cvtColor(warped_bgr, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape[:2]
    centers = [
        (inset, inset),
        (pw - 1 - inset, inset),
        (pw - 1 - inset, ph - 1 - inset),
        (inset, ph - 1 - inset),
    ]
    flags: list[bool] = []
    pad = search + ANN_OUT + 2
    yy, xx = np.mgrid[-pad : pad + 1, -pad : pad + 1]
    rr = np.hypot(xx, yy)
    dot_mask = rr <= DOT_R
    ann_mask = (rr >= ANN_IN) & (rr <= ANN_OUT)
    for cx, cy in centers:
        x0, y0 = int(cx) - pad, int(cy) - pad
        patch = np.full((2 * pad + 1, 2 * pad + 1), 255, np.uint8)
        sx0, sy0 = max(0, x0), max(0, y0)
        sx1, sy1 = min(w, x0 + 2 * pad + 1), min(h, y0 + 2 * pad + 1)
        if sx1 <= sx0 or sy1 <= sy0:
            flags.append(False)
            continue
        patch[sy0 - y0 : sy1 - y0, sx0 - x0 : sx1 - x0] = gray[sy0:sy1, sx0:sx1]
        bl = cv2.GaussianBlur(patch, (0, 0), 1.0)
        best = 1.0
        # nöqtənin dəqiq yerini ±search px-də axtar
        for dy in range(-search, search + 1, 2):
            for dx in range(-search, search + 1, 2):
                sh = np.roll(np.roll(bl, dy, axis=0), dx, axis=1)
                dm = float(sh[dot_mask].mean())
                am = float(sh[ann_mask].mean())
                if am < 120:  # ətraf tünddür — marker deyil (ağ boşluq olmalıdır)
                    continue
                c = (am - dm) / max(am, 1.0)
                # contrast böyükdürsə daha yaxşı → best = max
                if best == 1.0 or c > best:
                    best = c
        flags.append(best != 1.0 and best >= MARKER_MIN_CONTRAST)
    return sum(flags), flags


def crop_template_y(template: dict[str, Any], y0: float, y1: float) -> dict[str, Any]:
    """Yalnız origin.y ∈ [y0, y1) olan bloklar; origin.y y0-a görə sürüşdürülür (yarı-səhifə warp üçün)."""
    out = dict(template)
    blocks: dict[str, Any] = {}
    for name, block in (template.get("fieldBlocks") or {}).items():
        if not isinstance(block, dict):
            continue
        ox, oy = block.get("origin") or [0, 0]
        if y0 <= float(oy) < y1:
            nb = dict(block)
            nb["origin"] = [float(ox), float(oy) - y0]
            blocks[name] = nb
    out["fieldBlocks"] = blocks
    return out


def to_gray_half(sheet_bgr: np.ndarray) -> np.ndarray:
    g = cv2.cvtColor(sheet_bgr, cv2.COLOR_BGR2GRAY)
    return cv2.resize(g, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_AREA)


def flatten(gray_half: np.ndarray, bd: float) -> np.ndarray:
    """Qeyri-bərabər işığı (telefon) düzəlt: g / lokal fon * 255."""
    k = int(max(15, bd * SCALE * 2.2)) | 1
    bg = cv2.dilate(gray_half, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    bg = cv2.GaussianBlur(bg, (0, 0), k / 3.0)
    bg = np.maximum(bg, 40)
    out = gray_half.astype(np.float32) / bg.astype(np.float32) * 255.0
    return np.clip(out, 0, 255).astype(np.uint8)


def _disc_mean(img: np.ndarray, cx: float, cy: float, r: float) -> float:
    x0, y0 = int(round(cx - r)), int(round(cy - r))
    x1, y1 = int(round(cx + r)) + 1, int(round(cy + r)) + 1
    h, w = img.shape[:2]
    if x1 <= 0 or y1 <= 0 or x0 >= w or y0 >= h:
        return 255.0
    x0c, y0c, x1c, y1c = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
    patch = img[y0c:y1c, x0c:x1c]
    if patch.size == 0:
        return 255.0
    yy, xx = np.ogrid[y0c:y1c, x0c:x1c]
    mask = (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r
    if not mask.any():
        return float(patch.mean())
    return float(patch[mask].mean())


def ring_contrast_score(gray_half: np.ndarray, template: dict[str, Any]) -> float:
    """Bubble halqası xarici zolaqdan nə qədər tünddür (bulanıqlığa dözümlü, ~0..1).

    Düzgün hizada çap olunmuş halqa xarici zolaqdan tünd olur; yanlış warp-da ≈ 0.
    """
    bd = float((template.get("bubbleDimensions") or [28, 28])[0] or 28)
    flat = flatten(gray_half, bd)
    R = max(4, int(round(bd * SCALE / 2)))
    ring = np.zeros(flat.shape[:2], np.uint8)
    outer = np.zeros_like(ring)
    blocks = template.get("fieldBlocks") or {}
    n = 0
    for block in blocks.values():
        if not isinstance(block, dict):
            continue
        labels = block.get("fieldLabels") or []
        if isinstance(labels, str):
            labels = [labels]
        values = _block_values(block)
        if not labels or not values:
            continue
        for i in range(len(labels)):
            for j in range(len(values)):
                cx, cy = bubble_xy(block, i, j, bd)
                c = (int(round(cx * SCALE)), int(round(cy * SCALE)))
                cv2.circle(ring, c, R, 255, 3)
                cv2.circle(outer, c, R + 8, 255, 3)
                n += 1
    if n == 0:
        return 0.0
    # xarici zolağın halqa ilə kəsişən hissəsini çıxar
    outer[cv2.dilate(ring, np.ones((5, 5), np.uint8)) > 0] = 0
    rm, om = ring > 0, outer > 0
    if not rm.any() or not om.any():
        return 0.0
    ring_mean = float(flat[rm].mean())
    out_mean = float(flat[om].mean())
    return max(0.0, (out_mean - ring_mean) / max(out_mean, 1.0))


def ring_gradient_ratio(gray_half: np.ndarray, template: dict[str, Any]) -> float:
    """Halqa üzərində gradient / bubble bölgəsi fonunda gradient (≈1 yanlış hiza, >1.5 düzgün).

    Hər iki tərəf eyni bulanıqlığı görür, ona görə telefon bulanıqlığına dözümlüdür.
    """
    bd = float((template.get("bubbleDimensions") or [28, 28])[0] or 28)
    flat = flatten(gray_half, bd)
    sig = 1.5
    bl = cv2.GaussianBlur(flat, (0, 0), sig).astype(np.float32)
    gx = cv2.Sobel(bl, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(bl, cv2.CV_32F, 0, 1, ksize=3)
    mag = cv2.magnitude(gx, gy)
    R = max(4, int(round(bd * SCALE / 2)))
    ring = np.zeros(flat.shape[:2], np.uint8)
    region = np.zeros_like(ring)
    blocks = template.get("fieldBlocks") or {}
    n = 0
    for block in blocks.values():
        if not isinstance(block, dict):
            continue
        labels = block.get("fieldLabels") or []
        if isinstance(labels, str):
            labels = [labels]
        values = _block_values(block)
        if not labels or not values:
            continue
        for i in range(len(labels)):
            for j in range(len(values)):
                cx, cy = bubble_xy(block, i, j, bd)
                c = (int(round(cx * SCALE)), int(round(cy * SCALE)))
                cv2.circle(ring, c, R, 255, 2)
                cv2.circle(region, c, R + 6, 255, -1)
                n += 1
    if n == 0:
        return 0.0
    region[ring > 0] = 0
    rm, bm = ring > 0, region > 0
    if not rm.any() or not bm.any():
        return 0.0
    return float(mag[rm].mean() / max(float(mag[bm].mean()), 1e-3))


def edge_lift(gray_half: np.ndarray, template: dict[str, Any]) -> tuple[float, float]:
    """(halqa kənar-vurma nisbəti, bubble bölgəsi fonunda kənar sıxlığı). Səs-küydə ikisi bərabərdir."""
    bd = float((template.get("bubbleDimensions") or [28, 28])[0] or 28)
    edges = cv2.Canny(cv2.GaussianBlur(gray_half, (3, 3), 0), 40, 120)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8))
    R = max(4, int(round(bd * SCALE / 2)))
    ring = np.zeros_like(edges)
    region = np.zeros_like(edges)
    for block in (template.get("fieldBlocks") or {}).values():
        if not isinstance(block, dict):
            continue
        labels = block.get("fieldLabels") or []
        if isinstance(labels, str):
            labels = [labels]
        values = _block_values(block)
        for i in range(len(labels)):
            for j in range(len(values)):
                cx, cy = bubble_xy(block, i, j, bd)
                c = (int(round(cx * SCALE)), int(round(cy * SCALE)))
                cv2.circle(ring, c, R, 255, 1)
                cv2.circle(region, c, R + 5, 255, -1)
    region[cv2.dilate(ring, np.ones((5, 5), np.uint8)) > 0] = 0
    rm, bm = ring > 0, region > 0
    if not rm.any() or not bm.any():
        return 0.0, 0.0
    return float((edges[rm] > 0).mean()), float((edges[bm] > 0).mean())


def alignment_score(gray_half: np.ndarray, template: dict[str, Any]) -> float:
    """Template bubble halqaları ilə şəkil kənarlarının üst-üstə düşməsi (0..1)."""
    bd = float((template.get("bubbleDimensions") or [28, 28])[0] or 28)
    edges = cv2.Canny(cv2.GaussianBlur(gray_half, (3, 3), 0), 40, 120)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8))
    ring = np.zeros_like(edges)
    n = 0
    blocks = template.get("fieldBlocks") or {}
    for block in blocks.values():
        if not isinstance(block, dict):
            continue
        labels = block.get("fieldLabels") or []
        if isinstance(labels, str):
            labels = [labels]
        values = _block_values(block)
        if not labels or not values:
            continue
        for i in range(len(labels)):
            for j in range(len(values)):
                cx, cy = bubble_xy(block, i, j, bd)
                cv2.circle(ring, (int(cx * SCALE), int(cy * SCALE)), max(2, int(bd * SCALE / 2)), 255, 1)
                n += 1
    if n == 0:
        return 0.0
    m = ring > 0
    return float((edges[m] > 0).mean())


def decode_mcq(
    gray_half: np.ndarray, template: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    """Hər sual üçün: answer ('' / hərf / 'MULTI'), state, darkness siyahısı."""
    bd = float((template.get("bubbleDimensions") or [28, 28])[0] or 28)
    flat = flatten(gray_half, bd)
    r = max(3.0, bd * SCALE / 2 - 3.0)
    out: dict[str, dict[str, Any]] = {}
    blocks = template.get("fieldBlocks") or {}
    for block in blocks.values():
        if not isinstance(block, dict):
            continue
        labels = block.get("fieldLabels") or []
        if isinstance(labels, str):
            labels = [labels]
        values = _block_values(block)
        if not labels or not values:
            continue
        for i, lab in enumerate(labels):
            key = str(lab)
            if not _Q_RE.match(key):
                continue
            means = []
            for j in range(len(values)):
                cx, cy = bubble_xy(block, i, j, bd)
                means.append(_disc_mean(flat, cx * SCALE, cy * SCALE, r))
            arr = np.array(means, dtype=np.float32)
            base = float(np.percentile(arr, 70))
            dark = base - arr
            order = np.argsort(-dark)
            top, second = float(dark[order[0]]), float(dark[order[1]]) if len(order) > 1 else 0.0
            state = "blank"
            answer = ""
            if top >= T_MARK:
                if second >= T_MARK and second >= MULTI_RATIO * top:
                    state, answer = "multi", "MULTI"
                else:
                    answer = values[int(order[0])]
                    state = "ok"
                    if top < T_STRONG or (second >= T_DOUBT and second >= 0.5 * top):
                        state = "doubtful"
            elif top >= T_DOUBT:
                state = "doubtful"
                answer = ""  # zəif iz: cavab yazma, operator baxsın
            # Çoxseçimli tapşırıqlar: fon ən açıq dairədir (3–4 işarədə persentil fonu qaraldır).
            bright = float(arr.max())
            marks = "".join(str(values[j]) for j in range(len(values)) if bright - float(arr[j]) >= T_MARK)
            out[key.lower()] = {
                "answer": answer,
                "state": state,
                "dark": [round(float(x), 1) for x in dark],
                "values": values,
                "candidate": values[int(order[0])] if top >= T_DOUBT else "",
                "marks": marks if len(marks) >= 2 else "",
            }
    return out
