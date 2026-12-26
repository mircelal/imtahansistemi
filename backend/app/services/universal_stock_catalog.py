"""Hazır universal cavab kartları (stok) kataloqu.

Nümunə kartlara (1–8 sinif CK, monitorinq, buraxılış) uyğun: ad/soyad/ata adı (A–Z hərf cədvəli),
iş nömrəsi, sinif, məktəb, variant, bölmə, xarici dil, qrup. Eyni kart bütün imtahanlarda işləyir —
imtahan skan zamanı seçilir (və ya imtahandan skan açılır). Kart yalnız tutum (sual sayı) və
variant sayı (A–E) ilə məhdudlanır; A–E kart A–D imtahana da yarayır.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AnswerSheetStock, User, UserRole

# Eyni ad ilə yenidən yaradılmır (ensure idempotentdir).
UNIVERSAL_PREFIX = "Universal"


_BASE: dict[str, Any] = {
    "identity_section": True,
    "layout_mode": "freeform",
    "paper_size": "A4",
    "title": "CAVAB KARTI",
    "options_per_question": 5,
    "columns_count": 4,
    "sheet_format": "standard",
    "open_blocks": [],
    "header_subtitle": "",
    "identity_ad_rows": 4,
    "identity_sn_rows": 5,
    "identity_fn_rows": 4,
    "identity_letter_d_mm": 3.05,
    "identity_letter_hgap_mm": 3.35,
    "identity_letter_vgap_mm": 5,
    "identity_digit_d_mm": 4,
    "identity_digit_vgap_mm": 4.15,
    "identity_digit_col_gap_mm": 7.2,
    "identity_digit_compact": True,
    "identity_handwrite_w_mm": 13,
    "identity_handwrite_h_mm": 5,
    "identity_handwrite_gap_mm": 1.4,
    "single_page_layout": True,
    "identity_match_mcq_bubbles": True,
    "identity_show_notice": True,
    "mcq_auto_fit": True,
    "mcq_bubble_d_mm": 6,
    "mcq_hgap_mm": 3.35,
    "mcq_vgap_mm": 8,
    "mcq_options_layout": "vertical",
    "mcq_grid_label": "CAVABLAR",
}


_PAGE_MM = {"A4": (210.0, 297.0), "A3L": (420.0, 297.0)}

# Nümunə kartlara (1–8 sinif, 9-cu, 10–11-ci, Blok) uyğun ölçülər (mm):
#   bd — balon Ø, p — hərf/rəqəm sütun və sətir addımı, vg — MCQ variantlar arası addım, clear — balonlar arası min boşluq.
# Nümunələrdə: A4 → Ø3.5 / addım 4.0; A3 → Ø3.7 / addım 4.3. 125 sual bir A4 vərəqinə sığsın deyə kiçik fərq (Ø3.3).
_PROFILES: dict[str, dict[str, float]] = {
    "A4": {"bd": 3.5, "p": 4.0, "vg": 4.0, "clear": 0.5},
    "A4D": {"bd": 3.3, "p": 3.8, "vg": 3.6, "clear": 0.3},
    "A3L": {"bd": 3.7, "p": 4.3, "vg": 4.3, "clear": 0.6},
}

_BOTTOM_MM = 275.0  # məzmun üçün aşağı hədd (footer və QR-dan əvvəl)
_A4_RIGHT_MM = 195.5


def _profile_cfg(prof: str) -> dict[str, Any]:
    s = _PROFILES[prof]
    bd, p = s["bd"], s["p"]
    return {
        "mcq_auto_fit": False,
        "mcq_bubble_d_mm": bd,
        "mcq_vgap_mm": s["vg"],
        "mcq_hgap_mm": round(p - (bd + 0.12), 3),
        "mcq_tight_strips": True,
        "mcq_tower_opt_min_clear_mm": s["clear"],
        "mcq_grid_label": "",
        "mcq_grid_label_hidden": True,
        "mcq_section_titles": False,
        "identity_match_mcq_bubbles": True,
        "identity_letter_d_mm": bd,
        "identity_letter_hgap_mm": p,
        "identity_letter_vgap_mm": p,
        "identity_digit_d_mm": bd,
        "identity_digit_vgap_mm": p,
        "identity_digit_col_gap_mm": 1.0,
    }


def _ranges(nums: list[int]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for n in sorted(nums):
        if out and n == out[-1][1] + 1:
            out[-1] = (out[-1][0], n)
        else:
            out.append((n, n))
    return out


class _PanelFlow:
    """Panellər (A3-də qatın iki yarısı) üzrə sətir-sətir yerləşdirmə; element qat xəttini keçmir."""

    def __init__(self, panels: list[tuple[float, float]], y0: float, ymax: float, gx: float = 2.5, gy: float = 1.5):
        self.panels = panels
        self.pi = 0
        self.y0, self.ymax, self.gx, self.gy = y0, ymax, gx, gy
        self.x, self.y, self.rh = panels[0][0], y0, 0.0

    def next_panel(self) -> None:
        self.pi += 1
        if self.pi >= len(self.panels):
            raise ValueError("Kartın sahəsi çatmır (məzmun səhifəyə sığmır)")
        self.x, self.y, self.rh = self.panels[self.pi][0], self.y0, 0.0

    def newline(self) -> None:
        x0 = self.panels[self.pi][0]
        if self.x > x0:
            self.y += self.rh + self.gy
            self.x, self.rh = x0, 0.0

    def place(self, w: float, h: float) -> tuple[float, float]:
        x0, x1 = self.panels[self.pi]
        if self.x > x0 and self.x + w > x1 + 0.01:
            self.y += self.rh + self.gy
            self.x, self.rh = x0, 0.0
        if self.y + h > self.ymax + 0.01:
            if self.y > self.y0 or self.x > x0:
                self.next_panel()
                x0 = self.panels[self.pi][0]
            if self.y + h > self.ymax + 0.01:
                raise ValueError("Element panelə sığmır")
        pos = (self.x, self.y)
        self.x += w + self.gx
        self.rh = max(self.rh, h)
        return pos

    def essays(
        self,
        nums: list[int],
        page: int,
        cols: int | None,
        *,
        min_h: float = 42.0,
        max_h: float = 130.0,
        gap: float = 3.0,
        preferred_lines: dict[int, int] | None = None,
    ):
        out: list[dict[str, Any]] = []
        rest = list(nums)
        if not rest:
            return out
        prefs = preferred_lines or {}
        self.newline()
        while rest:
            x0, x1 = self.panels[self.pi]
            avail = self.ymax - self.y
            # Seçilmiş sətir ölçüsü varsa həmin chunk üçün min hündürlüyü qaldır.
            peek = rest[: max(1, min(len(rest), (cols or 3) * 4))]
            pref_hs = [max(28.0, min(max_h, 8.0 + int(prefs[q]) * 5.5)) for q in peek if q in prefs]
            use_min = max([min_h, *pref_hs]) if pref_hs else min_h
            c = min(cols or (1 if len(rest) == 1 else 2 if len(rest) <= 4 else 3), len(rest))
            rows_fit = int((avail + gap) // (use_min + gap))
            if rows_fit < 1:
                self.next_panel()
                continue
            take = min(len(rest), rows_fit * c)
            chunk, rest = rest[:take], rest[take:]
            c = min(c, len(chunk))
            rows = -(-len(chunk) // c)
            w = (x1 - x0 - gap * (c - 1)) / c
            h = min(max_h, (avail - gap * (rows - 1)) / rows)
            chunk_pref = [max(28.0, min(max_h, 8.0 + int(prefs[q]) * 5.5)) for q in chunk if q in prefs]
            if chunk_pref:
                h = max(min(h, max(chunk_pref)), min(chunk_pref))
                h = min(max_h, max(use_min, h))
            for i, q in enumerate(chunk):
                r, cc = divmod(i, c)
                lines = int(prefs.get(q) or max(3, int(h // 6.5)))
                lines = max(1, min(40, lines))
                out.append({
                    "kind": "essay", "question_number": q, "page": page,
                    "x_mm": round(x0 + cc * (w + gap), 2), "y_mm": round(self.y + r * (h + gap), 2),
                    "box_w_mm": round(w, 2), "box_h_mm": round(h, 2),
                    "max_lines": lines,
                })
            self.y += rows * h + (rows - 1) * gap + gap
            self.x, self.rh = x0, 0.0
            if rest:
                self.next_panel()
        return out


def _identity_layout(paper: str, prof: str, cfg: dict[str, Any]) -> dict[str, Any]:
    """Nümunə 1–8 CK kimi: yuxarıda 3 hərf cədvəli, sağda dar sütun (sinif/məktəb/variant/bölmə),
    aşağıda iş nömrəsi, xarici dil, qrup + əlyazma qutusu."""
    from app.services.dim_identity import _field_height_mm, _field_width_mm
    from app.services.dim_sheet_layout import config_with_identity_matched_to_mcq, identity_zone_top_mm

    s = _PROFILES[prof]
    bd, p = s["bd"], s["p"]
    eff = config_with_identity_matched_to_mcq(dict(cfg), bd, True)

    def vl(i: str, label: str, cols: int, x: float, y: float) -> dict[str, Any]:
        return {"kind": "vertical_letters", "id": i, "label": label, "columns": cols, "col_pitch_mm": p, "bubble_pitch_mm": p, "x_mm": round(x, 2), "y_mm": round(y, 2)}

    def dg(i: str, label: str, n: int, x: float, y: float) -> dict[str, Any]:
        return {"kind": "digits", "id": i, "label": label, "count": n, "x_mm": round(x, 2), "y_mm": round(y, 2)}

    def mc(i: str, label: str, opts: list[str], x: float, y: float) -> dict[str, Any]:
        return {"kind": "mcq", "id": i, "label": label, "options": opts, "x_mm": round(x, 2), "y_mm": round(y, 2)}

    def W(f: dict[str, Any]) -> float:
        return _field_width_mm(f, eff)

    def H(f: dict[str, Any]) -> float:
        return _field_height_mm(f, eff)

    y0 = identity_zone_top_mm() + 3.0
    x0, right = (19.0, 195.5) if paper == "A4" else (216.0, 405.5)
    gap = 3.0 if paper == "A4" else 2.0
    langs = ["En", "Ru", "Fr", "De", "—"]

    ad = vl("ad", "ADINIZ", 11, x0, y0)
    sn = vl("sn", "SOYADINIZ", 12, x0 + W(ad) + gap, y0)
    fn = vl("fn", "ATA ADI", 11, sn["x_mm"] + W(sn) + gap, y0)
    fn_end = fn["x_mm"] + W(fn)

    cl = dg("cl", "Sinif", 2, 0, y0)
    sch = dg("sch", "Məktəb №", 3, 0, y0)
    var = mc("var", "Variant", ["A", "B", "C", "D"], 0, y0)
    sec = mc("sec", "Bölmə", ["Az", "RU"], 0, y0)
    col_x = right - max(W(cl), W(sch), W(var), W(sec))
    if col_x < fn_end + 2.0:
        raise ValueError("Şəxsiyyət sütunları eninə sığmır")
    y = y0
    for f in (cl, sch, var, sec):
        f["x_mm"], f["y_mm"] = round(col_x, 2), round(y, 2)
        y += H(f) + 2.0
    col_bottom = y

    y1 = y0 + H(ad) + 0.3  # hərf cədvəllərinin altı
    xl = x0 if paper == "A3L" else 120.0
    sc = dg("student_code", "İş nömrəsi", 6, xl, y1)
    lang = mc("lang", "Xarici dil", langs, xl + W(sc) + 3.0, y1)
    grp = mc("grp", "Qrup", ["1", "2", "3", "4", "5"], lang["x_mm"], y1 + H(lang) + 2.0)
    if paper == "A4":
        info = {"page": 1, "x_mm": xl, "y_mm": round(y1 + H(sc) + 2.0, 2), "w_mm": 76.0, "row_mm": 4.8}
    else:
        info = {"page": 1, "x_mm": round(lang["x_mm"] + W(lang) + 6.0, 2), "y_mm": round(y1, 2), "w_mm": 92.0, "row_mm": 5.4}
    fields = [ad, sn, fn, sc, cl, sch, var, sec, lang, grp]
    return {"fields": fields, "y1": y1, "info": info, "col_bottom": col_bottom, "x0": x0}


def _blok_identity_layout(cfg: dict[str, Any]) -> dict[str, Any]:
    """8–11 blok nümunəsi: ad və soyad, bölmə A/R, sinif 9–11, variant A/B, iş nömrəsi, qrup, alt qrup."""
    from app.services.dim_identity import _field_height_mm, _field_width_mm
    from app.services.dim_sheet_layout import config_with_identity_matched_to_mcq, identity_zone_top_mm

    s = _PROFILES["A3L"]
    bd, p = s["bd"], s["p"]
    eff = config_with_identity_matched_to_mcq(dict(cfg), bd, True)

    def vl(i: str, label: str, cols: int, x: float, y: float) -> dict[str, Any]:
        return {"kind": "vertical_letters", "id": i, "label": label, "columns": cols, "col_pitch_mm": p, "bubble_pitch_mm": p, "x_mm": round(x, 2), "y_mm": round(y, 2)}

    def dg(i: str, label: str, n: int, x: float, y: float) -> dict[str, Any]:
        return {"kind": "digits", "id": i, "label": label, "count": n, "x_mm": round(x, 2), "y_mm": round(y, 2)}

    def mc(i: str, label: str, opts: list[str], x: float, y: float) -> dict[str, Any]:
        return {"kind": "mcq", "id": i, "label": label, "options": opts, "x_mm": round(x, 2), "y_mm": round(y, 2)}

    def W(f: dict[str, Any]) -> float:
        return _field_width_mm(f, eff)

    def H(f: dict[str, Any]) -> float:
        return _field_height_mm(f, eff)

    y0 = identity_zone_top_mm() + 3.0
    x0 = 216.0
    ad = vl("ad", "ADINIZ", 12, x0, y0)
    sn = vl("sn", "SOYADINIZ", 14, x0 + W(ad) + 2.0, y0)
    sec = mc("sec", "Bölmə", ["A", "R"], 0, y0)
    cl = mc("cl", "Sinif", ["9", "10", "11"], 0, y0)
    var = mc("var", "Variant", ["A", "B"], 0, y0)
    sc = dg("student_code", "İş nömrəsi", 7, 0, y0)
    grp = mc("grp", "Qrup", ["1", "2", "3", "4"], 0, y0)
    alt = mc("alt", "Alt qrup", ["K", "İ", "S", "C"], 0, y0)
    name_end = sn["x_mm"] + W(sn) + 2.0
    rx = max(name_end, 330.0)
    sec["x_mm"], sec["y_mm"] = round(rx, 2), round(y0, 2)
    cl["x_mm"], cl["y_mm"] = round(rx + W(sec) + 1.4, 2), round(y0, 2)
    var["x_mm"], var["y_mm"] = round(cl["x_mm"] + W(cl) + 1.4, 2), round(y0, 2)
    top_h = max(H(sec), H(cl), H(var))
    sc["x_mm"], sc["y_mm"] = round(rx, 2), round(y0 + top_h + 1.4, 2)
    grp["x_mm"], grp["y_mm"] = round(sc["x_mm"] + W(sc) + 4.0, 2), round(sc["y_mm"], 2)
    alt["x_mm"], alt["y_mm"] = round(grp["x_mm"], 2), round(grp["y_mm"] + H(grp) + 1.2, 2)
    info_y = sc["y_mm"] + H(sc) + 1.2
    info_w = max(46.0, min(72.0, 405.5 - rx))
    info = {"page": 1, "x_mm": round(rx, 2), "y_mm": round(info_y, 2), "w_mm": round(info_w, 2), "row_mm": 4.6}
    y1 = y0 + max(H(ad), H(sn)) + 1.0
    return {"fields": [ad, sn, sec, cl, var, sc, grp, alt], "y1": y1, "info": info, "col_bottom": info_y, "x0": x0}


def _b9_identity_layout(cfg: dict[str, Any]) -> dict[str, Any]:
    """9-cu sinif buraxılış nümunəsi: ad, soyad, bölmə A/R, sinif 8/9, variant A/B, iş nömrəsi, xarici dil."""
    from app.services.dim_identity import _field_height_mm, _field_width_mm
    from app.services.dim_sheet_layout import config_with_identity_matched_to_mcq, identity_zone_top_mm

    p = _PROFILES["A3L"]["p"]
    eff = config_with_identity_matched_to_mcq(dict(cfg), _PROFILES["A3L"]["bd"], True)

    def W(f: dict[str, Any]) -> float:
        return _field_width_mm(f, eff)

    def H(f: dict[str, Any]) -> float:
        return _field_height_mm(f, eff)

    def vl(i: str, label: str, cols: int, x: float, y: float) -> dict[str, Any]:
        return {"kind": "vertical_letters", "id": i, "label": label, "columns": cols, "col_pitch_mm": p, "bubble_pitch_mm": p, "x_mm": round(x, 2), "y_mm": round(y, 2)}

    def mc(i: str, label: str, opts: list[str]) -> dict[str, Any]:
        return {"kind": "mcq", "id": i, "label": label, "options": opts, "x_mm": 0.0, "y_mm": 0.0}

    y0 = identity_zone_top_mm() + 3.0
    ad = vl("ad", "ADINIZ", 12, 216.0, y0)
    sn = vl("sn", "SOYADINIZ", 13, 216.0 + W(ad) + 2.0, y0)
    sec, cl, var = mc("sec", "Bölmə", ["A", "R"]), mc("cl", "Sinif", ["8", "9"]), mc("var", "Variant", ["A", "B"])
    sc = {"kind": "digits", "id": "student_code", "label": "İş nömrəsi", "count": 7, "x_mm": 0.0, "y_mm": 0.0}
    lang = mc("lang", "Xarici dil", ["En", "De", "Fr", "Ru", "Ar", "Fa"])
    rx = max(sn["x_mm"] + W(sn) + 2.0, 330.0)
    x = rx
    for f in (sec, cl, var):
        f["x_mm"], f["y_mm"] = round(x, 2), round(y0, 2)
        x += W(f) + 1.4
    top_h = max(H(sec), H(cl), H(var))
    sc["x_mm"], sc["y_mm"] = round(rx, 2), round(y0 + top_h + 1.4, 2)
    lang["x_mm"], lang["y_mm"] = round(rx + W(sc) + 4.0, 2), sc["y_mm"]
    info_y = sc["y_mm"] + max(H(sc), H(lang)) + 1.2
    info = {"page": 1, "x_mm": round(rx, 2), "y_mm": round(info_y, 2), "w_mm": round(max(46.0, min(72.0, 405.5 - rx)), 2), "row_mm": 4.6}
    y1 = y0 + max(H(ad), H(sn)) + 1.0
    return {"fields": [ad, sn, sec, cl, var, sc, lang], "y1": y1, "info": info, "col_bottom": info_y, "x0": 216.0}


def _layout_b9_answers(cfg: dict[str, Any], y_start: float, side_top: float | None = None) -> None:
    """9-cu sinif nümunəsi: 1-ci üz sol riyaziyyat (57–81), sağ şəxsiyyət + xarici dil (1–25);
    2-ci üz sol xarici dil essesi (26), sağ tədris dili (27–56)."""
    from app.services.bank_question_options import grid_in_bubble_values
    from app.services.open_question_layout import choice_group_block_size_mm, grid_in_block_size_mm

    cfg["mcq_force_horizontal"] = True
    cfg["mcq_vgap_mm"] = 5.6
    cfg["mcq_hgap_mm"] = 6.2
    row, title_h, bottom = 6.6, 6.6, _BOTTOM_MM
    digits = grid_in_bubble_values("digits")
    grid_len = 6
    gw, gh = grid_in_block_size_mm({"kind": "grid_in", "answer_length": grid_len, "bubble_values": digits})
    if 6 * gw + 5 * 2.0 > 188.0:
        grid_len = 5
        gw, gh = grid_in_block_size_mm({"kind": "grid_in", "answer_length": grid_len, "bubble_values": digits})
    cw, ch = choice_group_block_size_mm({"kind": "choice_group", "answer_length": 4, "choices": 2})

    def sec(page: int, fq: int, tq: int, x: float, y: float, w: float, cols: int, title: str = "") -> dict[str, Any]:
        return {"title": title, "from_q": fq, "to_q": tq, "page": page, "top_mm": round(y, 2),
                "left_mm": round(x, 2), "width_mm": round(w, 2), "columns_count": cols}

    def rows(fq: int, tq: int, cols: int) -> int:
        return -(-(tq - fq + 1) // cols)

    def grid(q: int, page: int, x: float, y: float) -> dict[str, Any]:
        return {"kind": "grid_in", "question_number": q, "page": page, "x_mm": round(x, 2), "y_mm": round(y, 2),
                "answer_length": grid_len, "alphabet": "digits"}

    def essay(q: int, page: int, x: float, y: float, w: float, h: float, fewer: int = 0) -> dict[str, Any]:
        return {"kind": "essay", "question_number": q, "page": page, "x_mm": round(x, 2), "y_mm": round(y, 2),
                "box_w_mm": round(w, 2), "box_h_mm": round(h, 2), "max_lines": max(3, min(40, int(h // 6.5) - fewer))}

    sections: list[dict[str, Any]] = []
    blocks: list[dict[str, Any]] = []

    # 1-ci üz, sol: riyaziyyat
    sections.append(sec(1, 57, 71, 14.0, 16.0, 188.0, 5, "RİYAZİYYAT — 57–81 nömrəli suallar"))
    y = 16.0 + title_h + rows(57, 71, 5) * row + 3.0
    step = (188.0 - gw) / 5
    blocks += [grid(q, 1, 14.0 + i * step, y) for i, q in enumerate(range(72, 78))]
    y += gh + 4.0
    ew, eh = (188.0 - 4.0) / 2, (bottom - y - 4.0) / 2
    blocks += [essay(q, 1, 14.0 + (i % 2) * (ew + 4.0), y + (i // 2) * (eh + 4.0), ew, eh) for i, q in enumerate(range(78, 82))]

    # 1-ci üz, sağ: xarici dil 1–25 (26 esse 2-ci üzdə)
    mw = 132.0
    y = y_start
    sections.append(sec(1, 1, 3, 216.0, y, mw, 4, "XARİCİ DİL — 1–26 nömrəli suallar"))
    gx = 216.0 + mw + 3.0
    if side_top is not None and side_top + 2 * gh + 3.0 <= bottom:
        blocks += [grid(12, 1, gx, side_top), grid(25, 1, gx, side_top + gh + 3.0)]
    else:
        blocks += [grid(12, 1, gx, y), grid(25, 1, gx + gw + 3.0, y)]
    y += title_h + row + 1.5
    blocks.append({"kind": "choice_group", "question_number": 4, "page": 1, "x_mm": 216.0, "y_mm": round(y, 2),
                   "answer_length": 4, "choices": 2})
    y += ch + 2.0
    sections.append(sec(1, 5, 11, 216.0, y, mw, 4, "5–11 nömrəli suallar"))
    y += title_h + rows(5, 11, 4) * row + 1.5
    sections.append(sec(1, 13, 24, 216.0, y, mw, 4, "13–24 nömrəli suallar"))

    # 2-ci üz, sol: xarici dil essesi
    blocks.append(essay(26, 2, 14.0, 16.0, 191.0, bottom - 16.0))

    # 2-ci üz, sağ: tədris dili
    tw = 189.5
    sections.append(sec(2, 27, 44, 216.0, 16.0, tw, 5, "TƏDRİS DİLİ — 27–56 nömrəli suallar"))
    y = 16.0 + title_h + rows(27, 44, 5) * row + 3.0
    hw = (tw - 4.0) / 2
    y2 = y + (bottom - y) * 0.48
    blocks += [essay(45, 2, 216.0, y, hw, y2 - y - 4.0), essay(46, 2, 216.0 + hw + 4.0, y, hw, y2 - y - 4.0)]
    sections.append(sec(2, 47, 54, 216.0, y2, tw, 5, "47–54 nömrəli suallar"))
    y = y2 + title_h + rows(47, 54, 5) * row + 3.0
    # 55–56: alt kənar 26-nın alt kənarı ilə bir xətdə (QR-dən yuxarıda bitir).
    # normalize esse hündürlüyünü ≤ 250 mm kəsir — 26 kağızda bu hündürlükdə çəkilir.
    e26 = next(b for b in blocks if b["question_number"] == 26)
    bottom26 = float(e26["y_mm"]) + min(250.0, float(e26["box_h_mm"]))
    n = 12
    sh = min(bottom, bottom26) - y
    for q, x in ((55, 216.0), (56, 216.0 + hw + 4.0)):
        b = essay(q, 2, x, y, hw, sh)
        # Xətlər sətir aralarında çəkilir (max_lines − 1); yazı çəkilən xəttin sayını göstərir.
        b["max_lines"], b["hint_lines"] = n, n - 1
        blocks.append(b)

    cfg["mcq_sections"] = sections
    cfg["open_blocks"] = blocks


# 10–11 nümunəsi: sıx hərf sütunları və MCQ sətirləri (balon Ø 3.7 mm).
_B10_LETTER_PITCH_MM = 4.1
_B10_MCQ_ROW_MM = 4.6


def _b10_identity_layout(cfg: dict[str, Any]) -> dict[str, Any]:
    """10–11-ci sinif nümunəsi: ad, soyad, bölmə, sinif 10/11, variant, cins, iş nömrəsi, xarici dil.

    Hərf sütunları sıx (nümunədəki kimi) — altında «CAVABLAR» sütunu və 26 essesi yerləşməlidir.
    """
    from app.services.dim_identity import _field_height_mm, _field_width_mm
    from app.services.dim_sheet_layout import config_with_identity_matched_to_mcq, identity_zone_top_mm

    p = _PROFILES["A3L"]["p"]
    eff = config_with_identity_matched_to_mcq(dict(cfg), _PROFILES["A3L"]["bd"], True)

    def W(f: dict[str, Any]) -> float:
        return _field_width_mm(f, eff)

    def H(f: dict[str, Any]) -> float:
        return _field_height_mm(f, eff)

    def vl(i: str, label: str, cols: int, x: float, y: float) -> dict[str, Any]:
        return {"kind": "vertical_letters", "id": i, "label": label, "columns": cols, "col_pitch_mm": p,
                "bubble_pitch_mm": _B10_LETTER_PITCH_MM, "x_mm": round(x, 2), "y_mm": round(y, 2)}

    def mc(i: str, label: str, opts: list[str]) -> dict[str, Any]:
        return {"kind": "mcq", "id": i, "label": label, "options": opts, "x_mm": 0.0, "y_mm": 0.0}

    y0 = identity_zone_top_mm() + 3.0
    ad = vl("ad", "ADINIZ", 12, 216.0, y0)
    sn = vl("sn", "SOYADINIZ", 13, 216.0 + W(ad) + 2.0, y0)
    top = [mc("sec", "Bölmə", ["A", "R"]), mc("cl", "Sinif", ["10", "11"]), mc("var", "Variant", ["A", "B"]),
           mc("sex", "Cins", ["K", "Q"])]
    sc = {"kind": "digits", "id": "student_code", "label": "İş nömrəsi", "count": 7, "x_mm": 0.0, "y_mm": 0.0}
    lang = mc("lang", "Xarici dil", ["En", "Fr", "De", "Ru", "—"])
    rx = max(sn["x_mm"] + W(sn) + 2.0, 330.0)
    x = rx
    for f in top:
        f["x_mm"], f["y_mm"] = round(x, 2), round(y0, 2)
        x += W(f) + 1.4
    top_h = max(H(f) for f in top)
    sc["x_mm"], sc["y_mm"] = round(rx, 2), round(y0 + top_h + 1.4, 2)
    lang["x_mm"], lang["y_mm"] = round(rx + W(sc) + 4.0, 2), sc["y_mm"]
    info_y = sc["y_mm"] + max(H(sc), H(lang)) + 1.2
    info = {"page": 1, "x_mm": round(rx, 2), "y_mm": round(info_y, 2), "w_mm": round(max(46.0, min(72.0, 405.5 - rx)), 2), "row_mm": 4.6}
    y1 = y0 + max(H(ad), H(sn)) + 1.0
    return {"fields": [ad, sn, *top, sc, lang], "y1": y1, "info": info, "col_bottom": info_y, "x0": 216.0}


def _layout_b10_answers(cfg: dict[str, Any], y_ans: float) -> None:
    """10–11-ci sinif nümunəsi (10_11-ci sinif_CK.pdf).

    1-ci üz: sol — riyaziyyat esseləri 77–81; sağ — şəxsiyyət, altında «CAVABLAR» (1–25) və 26 essesi.
    2-ci üz: sol — tədris dili 27–53; sağ — 54–56, riyaziyyat 57–74 (qapalı + kod), 75–76.
    """
    from app.services.bank_question_options import grid_in_bubble_values
    from app.services.open_question_layout import choice_group_block_size_mm, grid_in_block_size_mm

    cfg["mcq_force_horizontal"] = True
    cfg["mcq_vgap_mm"] = _B10_MCQ_ROW_MM
    cfg["mcq_hgap_mm"] = 6.2
    row, title_h, gap = _B10_MCQ_ROW_MM, 6.6, 4.0
    bottom1 = _BOTTOM_MM
    # 2-ci üzdə QR sağ altdadır; esse ≤ 250 mm — üz 2 blokları 26-nın kağızdakı alt kənarında bitir.
    bottom2 = 16.0 + 250.0
    vals = grid_in_bubble_values("digits_dot")
    cw, ch = choice_group_block_size_mm({"kind": "choice_group", "answer_length": 4, "choices": 2})

    def sec(page: int, fq: int, tq: int, x: float, y: float, w: float, cols: int, title: str = "") -> dict[str, Any]:
        return {"title": title, "from_q": fq, "to_q": tq, "page": page, "top_mm": round(y, 2),
                "left_mm": round(x, 2), "width_mm": round(w, 2), "columns_count": cols}

    def sec_h(n_rows: int) -> float:
        return title_h + n_rows * row

    def essay(q: int, page: int, x: float, y: float, w: float, h: float) -> dict[str, Any]:
        return {"kind": "essay", "question_number": q, "page": page, "x_mm": round(x, 2), "y_mm": round(y, 2),
                "box_w_mm": round(w, 2), "box_h_mm": round(h, 2), "max_lines": max(3, min(40, int(h // 6.5)))}

    def pair(a: int, b: int, page: int, x: float, y: float, w: float, h: float) -> list[dict[str, Any]]:
        hw = (w - gap) / 2
        return [essay(a, page, x, y, hw, h), essay(b, page, x + hw + gap, y, hw, h)]

    def cg(q: int, x: float, y: float) -> dict[str, Any]:
        return {"kind": "choice_group", "question_number": q, "page": 1, "x_mm": round(x, 2), "y_mm": round(y, 2),
                "answer_length": 4, "choices": 2}

    sections: list[dict[str, Any]] = []
    blocks: list[dict[str, Any]] = []
    LW, RX, RW = 188.0, 216.0, 189.5

    # 1-ci üz, sol: 77–78, 79–80, 81
    eh = (bottom1 - 16.0 - 2 * gap) / 3
    blocks += pair(77, 78, 1, 14.0, 16.0, LW, eh)
    blocks += pair(79, 80, 1, 14.0, 16.0 + eh + gap, LW, eh)
    blocks.append(essay(81, 1, 14.0, 16.0 + 2 * (eh + gap), LW, eh))

    # 1-ci üz, sağ: «CAVABLAR» sütunu (xarici dil 1–25) + 26 essesi
    qw = 37.0
    colw = 2 * qw
    y = y_ans
    sections.append(sec(1, 1, 3, RX, y, qw, 1, "Dinləmə mətni (1–4)"))
    blocks.append(cg(4, RX + qw + 1.0, y + title_h))
    y += max(sec_h(3), title_h + ch) + 0.8
    # Başlıqsız bölməyə PDF «Sual X–Y» zolağı çəkir və sətirlər yuxarı sürüşür — qısa başlıq ver.
    sections.append(sec(1, 5, 11, RX, y, qw, 1, "Dil qaydaları (5–17)"))
    sections.append(sec(1, 12, 17, RX + qw, y, qw, 1, "12–17"))
    y += sec_h(7) + 0.8
    sections.append(sec(1, 18, 20, RX, y, qw, 1, "I mətn (18–21)"))
    blocks.append(cg(21, RX + qw + 1.0, y + title_h))
    y += max(sec_h(3), title_h + ch) + 0.8
    sections.append(sec(1, 22, 24, RX, y, qw, 1, "II mətn (22–25)"))
    blocks.append(cg(25, RX + qw + 1.0, y + title_h))
    ex = RX + colw + 3.0
    blocks.append(essay(26, 1, ex, y_ans, 405.5 - ex, bottom2 - y_ans))

    # 2-ci üz, sol: tədris dili 27–53
    y = 16.0
    sections.append(sec(2, 27, 36, 14.0, y, LW, 5, "Dil qaydaları (27–36)"))
    y += sec_h(2) + 1.5
    sections.append(sec(2, 37, 41, 14.0, y, LW, 5, "I mətnə aid (37–41)"))
    y += sec_h(1) + 3.0
    mid = sec_h(1) + 1.5 + 3.0
    unit = (bottom2 - y - mid - 3 * gap) / 7
    blocks += pair(42, 43, 2, 14.0, y, LW, 2 * unit)
    y += 2 * unit + gap
    blocks += pair(44, 45, 2, 14.0, y, LW, 2 * unit)
    y += 2 * unit + gap
    blocks.append(essay(46, 2, 14.0, y, LW, unit))
    y += unit + gap
    sections.append(sec(2, 47, 51, 14.0, y, LW, 5, "II mətnə aid (47–51)"))
    y += sec_h(1) + 3.0
    blocks += pair(52, 53, 2, 14.0, y, LW, bottom2 - y)

    # 2-ci üz, sağ: 54–55, 56, riyaziyyat 57–69 (3 sətir) + 70–74 bir sırada, 75–76.
    # Nümunədə 57–69 kodların yanındadır; 5 kod bloku (hər biri ≥ 34 mm) yanında sütuna yer qoymur.
    grid_len = 5
    gw, gh = grid_in_block_size_mm({"kind": "grid_in", "answer_length": grid_len, "bubble_values": vals})
    math_h = sec_h(3) + 3.0 + gh
    unit = (bottom2 - 16.0 - math_h - 3 * gap) / 5
    y = 16.0
    blocks += pair(54, 55, 2, RX, y, RW, 2 * unit)
    y += 2 * unit + gap
    blocks.append(essay(56, 2, RX, y, RW, unit))
    y += unit + gap
    sections.append(sec(2, 57, 69, RX, y, RW, 5, "Riyaziyyat (57–81)"))
    gy = y + sec_h(3) + 3.0
    step = (RW - gw) / 4
    blocks += [
        {"kind": "grid_in", "question_number": q, "page": 2, "x_mm": round(RX + i * step, 2),
         "y_mm": round(gy, 2), "answer_length": grid_len, "alphabet": "digits_dot"}
        for i, q in enumerate(range(70, 75))
    ]
    y += math_h + gap
    blocks += pair(75, 76, 2, RX, y, RW, bottom2 - y)

    cfg["mcq_sections"] = sections
    cfg["open_blocks"] = blocks


def _m4_identity_layout(cfg: dict[str, Any], classes: tuple[str, str] = ("3", "4")) -> dict[str, Any]:
    """ARTİ monitorinq nümunəsi (A4): ad, soyad, bölmə, sinif (3/4 və ya 5/6), variant, iş nömrəsi."""
    from app.services.dim_identity import _field_height_mm, _field_width_mm
    from app.services.dim_sheet_layout import config_with_identity_matched_to_mcq, identity_zone_top_mm

    p = _PROFILES["A4"]["p"]
    eff = config_with_identity_matched_to_mcq(dict(cfg), _PROFILES["A4"]["bd"], True)

    def W(f: dict[str, Any]) -> float:
        return _field_width_mm(f, eff)

    def H(f: dict[str, Any]) -> float:
        return _field_height_mm(f, eff)

    def vl(i: str, label: str, cols: int, x: float, y: float) -> dict[str, Any]:
        return {"kind": "vertical_letters", "id": i, "label": label, "columns": cols, "col_pitch_mm": p,
                "bubble_pitch_mm": p, "x_mm": round(x, 2), "y_mm": round(y, 2)}

    def mc(i: str, label: str, opts: list[str]) -> dict[str, Any]:
        return {"kind": "mcq", "id": i, "label": label, "options": opts, "x_mm": 0.0, "y_mm": 0.0}

    y0 = identity_zone_top_mm() + 3.0
    ad = vl("ad", "ADINIZ", 12, 14.0, y0)
    sn = vl("sn", "SOYADINIZ", 13, 14.0 + W(ad) + 2.0, y0)
    top = [mc("sec", "Bölmə", ["A", "R"]), mc("cl", "Sinif", list(classes)), mc("var", "Variant", ["A", "B"])]
    sc = {"kind": "digits", "id": "student_code", "label": "İş nömrəsi", "count": 7, "x_mm": 0.0, "y_mm": 0.0}
    rx = sn["x_mm"] + W(sn) + 2.0
    x = rx
    for f in top:
        f["x_mm"], f["y_mm"] = round(x, 2), round(y0, 2)
        x += W(f) + 1.4
    sc["x_mm"], sc["y_mm"] = round(rx, 2), round(y0 + max(H(f) for f in top) + 1.4, 2)
    info_y = sc["y_mm"] + H(sc) + 1.2
    info = {"page": 1, "x_mm": round(rx, 2), "y_mm": round(info_y, 2), "w_mm": round(min(72.0, _A4_RIGHT_MM - rx), 2), "row_mm": 4.6}
    y1 = y0 + max(H(ad), H(sn)) + 1.0
    return {"fields": [ad, sn, *top, sc], "y1": y1, "info": info, "col_bottom": info_y, "x0": 14.0}


def _layout_m4_answers(cfg: dict[str, Any], y_ans: float) -> None:
    """III–IV sinif ARTİ monitorinq nümunəsi (4 MON.pdf).

    1-ci üz: şəxsiyyət, altında tədris dili 1–15, 17–29 və riyaziyyat 31–39, 41–56 + kod 58–60.
    2-ci üz: yazılı 16, 30 (tədris dili) və 40, 57 (riyaziyyat).
    """
    from app.services.bank_question_options import grid_in_bubble_values
    from app.services.open_question_layout import grid_in_block_size_mm

    row, title_h, gap = 4.4, 6.6, 4.0
    cfg["mcq_force_horizontal"] = True
    cfg["mcq_vgap_mm"] = row
    cfg["mcq_hgap_mm"] = 6.2
    cfg["mcq_q_num_w_mm"] = 6.0
    x0, w = 14.0, _A4_RIGHT_MM - 14.0
    grid_len = 4
    gw, gh = grid_in_block_size_mm(
        {"kind": "grid_in", "answer_length": grid_len, "bubble_values": grid_in_bubble_values("digits_dot")}
    )

    def sec(page: int, fq: int, tq: int, x: float, y: float, sw: float, cols: int, title: str) -> dict[str, Any]:
        return {"title": title, "from_q": fq, "to_q": tq, "page": page, "top_mm": round(y, 2),
                "left_mm": round(x, 2), "width_mm": round(sw, 2), "columns_count": cols}

    # Başlıq zolağı mətnin eni qədərdir — qonşu bölmənin başlığına çıxmasın deyə qısa yazılır.
    half = w / 2
    y = y_ans
    sections = [
        sec(1, 1, 15, x0, y, half, 3, "Tədris dili 1–15"),
        sec(1, 17, 29, x0 + half, y, half, 3, "17–29 (16, 30 — 2-ci üzdə)"),
    ]
    y += title_h + 5 * row + 3.0
    qw = 31.0
    sections += [
        sec(1, 31, 39, x0, y, qw, 1, "Riyaziyyat 31–39"),
        sec(1, 41, 56, x0 + qw, y, 2 * qw, 2, "41–56 (40, 57 — 2-ci üzdə)"),
    ]
    gx0 = x0 + 3 * qw + 2.0
    step = (_A4_RIGHT_MM - gx0 - gw) / 2
    blocks: list[dict[str, Any]] = [
        {"kind": "grid_in", "question_number": q, "page": 1, "x_mm": round(gx0 + i * step, 2),
         "y_mm": round(y + title_h, 2), "answer_length": grid_len, "alphabet": "digits_dot"}
        for i, q in enumerate((58, 59, 60))
    ]

    # 2-ci üz: QR sağ altdadır — esselər 266 mm-də bitir.
    bottom2 = 16.0 + 250.0
    eh, ew = (bottom2 - 16.0 - gap) / 2, (w - gap) / 2
    for i, q in enumerate((16, 30, 40, 57)):
        blocks.append({"kind": "essay", "question_number": q, "page": 2,
                       "x_mm": round(x0 + (i % 2) * (ew + gap), 2), "y_mm": round(16.0 + (i // 2) * (eh + gap), 2),
                       "box_w_mm": round(ew, 2), "box_h_mm": round(eh, 2), "max_lines": max(3, min(40, int(eh // 6.5)))})

    cfg["mcq_sections"] = sections
    cfg["open_blocks"] = blocks


def _layout_m6_answers(cfg: dict[str, Any], y_ans: float) -> None:
    """V–VI sinif ARTİ monitorinq nümunəsi (6 MON.pdf).

    1-ci üz: şəxsiyyət, altında tədris dili 1–12, 14–24; təbiət 26–50; riyaziyyat 51–59, 61–71.
    2-ci üz: yazılı 13, 25 (tədris dili) və 60, 72 (riyaziyyat); kod 73–75.
    """
    from app.services.bank_question_options import grid_in_bubble_values
    from app.services.open_question_layout import grid_in_block_size_mm

    row, title_h, gap = 4.4, 6.6, 4.0
    cfg["mcq_force_horizontal"] = True
    cfg["mcq_vgap_mm"] = row
    cfg["mcq_hgap_mm"] = 6.2
    cfg["mcq_q_num_w_mm"] = 6.0
    x0, w = 14.0, _A4_RIGHT_MM - 14.0
    half = w / 2

    def sec(fq: int, tq: int, x: float, y: float, sw: float, cols: int, title: str) -> dict[str, Any]:
        return {"title": title, "from_q": fq, "to_q": tq, "page": 1, "top_mm": round(y, 2),
                "left_mm": round(x, 2), "width_mm": round(sw, 2), "columns_count": cols}

    # Başlıq zolağı mətnin eni qədərdir — qonşu bölmənin başlığına çıxmasın deyə qısa yazılır.
    y = y_ans
    sections = [
        sec(1, 12, x0, y, half, 3, "Tədris dili 1–12"),
        sec(14, 24, x0 + half, y, half, 3, "14–24 (13, 25 — 2-ci üzdə)"),
    ]
    y += title_h + 4 * row + 3.0
    sections.append(sec(26, 50, x0, y, w, 5, "Təbiət 26–50"))
    y += title_h + 5 * row + 3.0
    sections += [
        sec(51, 59, x0, y, half, 3, "Riyaziyyat 51–59"),
        sec(61, 71, x0 + half, y, half, 3, "61–71 (60, 72, 73–75 — 2-ci üzdə)"),
    ]

    # 2-ci üz: esselər yuxarıda, kod blokları altda (QR sağ altda — bloklar solda qalır).
    grid_len = 6
    gw, gh = grid_in_block_size_mm(
        {"kind": "grid_in", "answer_length": grid_len, "bubble_values": grid_in_bubble_values("digits_dot")}
    )
    gy = _BOTTOM_MM - gh
    blocks: list[dict[str, Any]] = [
        {"kind": "grid_in", "question_number": q, "page": 2, "x_mm": round(x0 + i * (gw + gap), 2),
         "y_mm": round(gy, 2), "answer_length": grid_len, "alphabet": "digits_dot"}
        for i, q in enumerate((73, 74, 75))
    ]
    eh, ew = (gy - gap - 16.0 - gap) / 2, (w - gap) / 2
    for i, q in enumerate((13, 25, 60, 72)):
        blocks.append({"kind": "essay", "question_number": q, "page": 2,
                       "x_mm": round(x0 + (i % 2) * (ew + gap), 2), "y_mm": round(16.0 + (i // 2) * (eh + gap), 2),
                       "box_w_mm": round(ew, 2), "box_h_mm": round(eh, 2), "max_lines": max(3, min(40, int(eh // 6.5)))})

    cfg["mcq_sections"] = sections
    cfg["open_blocks"] = blocks


def _row_height(cfg: dict[str, Any], paper: str) -> tuple[float, float]:
    """(MCQ sətir hündürlüyü, zolaq addımı) — publish qoruyucularından sonrakı real ölçülərlə.

    `grid_top_pad` daxil edilməlidir: tower `row_y0 = top_mm + pad`, əks halda E balonları
    növbəti blokun (uyğunluq/grid) üstünə düşür.
    """
    from app.services.dim_sheet_layout import L_BASE, resolve_mcq_spacing
    from app.services.layout_normalize import apply_layout_publish_guards

    pw, ph = _PAGE_MM[paper]
    cfg_g = apply_layout_publish_guards(dict(cfg), preserve_identity_positions=True)
    bd, vg, hg, nc = resolve_mcq_spacing(ph, 1, 20, 40.0, cfg_g, pw_mm=pw, left_mm=14.0)
    strip = max(nc, bd) + hg
    opts = max(2, min(5, int(cfg_g.get("options_per_question", 5))))
    pad_top = float(L_BASE.get("grid_top_pad", 1.25))
    row_h = pad_top + nc + 0.48 + (opts - 1) * vg + bd
    return row_h, strip


def _mcq_items(secs: list[tuple[int, int]], strip: float, panel_w: float) -> list[tuple[int, int]]:
    per_row = max(1, int((panel_w - 1.0) // strip))
    out: list[tuple[int, int]] = []
    for a, b in secs:
        while b - a + 1 > per_row:
            out.append((a, a + per_row - 1))
            a += per_row
        out.append((a, b))
    return out


def _finish(cfg: dict[str, Any], layout: dict[str, Any], paper: str) -> dict[str, Any]:
    cfg["identity_fields"] = layout["fields"]
    cfg["info_boxes"] = [layout["info"]]
    cfg["mcq_grid"] = {"top_mm": round(layout["y1"], 2), "left_mm": 14}
    return cfg


def _c18_identity_layout(cfg: dict[str, Any], rx: float) -> dict[str, Any]:
    """1–8 sinif CK nümunəsi: yuxarıda ad, soyad, ata adı; cavabların sağında məktəb və iş nömrəsi,
    xarici dil, sinif 0–11, bölmə, variant və məlumat qutusu."""
    from app.services.dim_identity import _field_height_mm, _field_width_mm
    from app.services.dim_sheet_layout import config_with_identity_matched_to_mcq, identity_zone_top_mm

    s = _PROFILES["A4D"]
    p = s["p"]
    eff = config_with_identity_matched_to_mcq(dict(cfg), s["bd"], True)

    def W(f: dict[str, Any]) -> float:
        return _field_width_mm(f, eff)

    def H(f: dict[str, Any]) -> float:
        return _field_height_mm(f, eff)

    def vl(i: str, label: str, x: float, y: float) -> dict[str, Any]:
        return {"kind": "vertical_letters", "id": i, "label": label, "columns": 13, "col_pitch_mm": p,
                "bubble_pitch_mm": p, "x_mm": round(x, 2), "y_mm": round(y, 2)}

    def dg(i: str, label: str, n: int) -> dict[str, Any]:
        return {"kind": "digits", "id": i, "label": label, "count": n, "x_mm": 0.0, "y_mm": 0.0}

    def mc(i: str, label: str, opts: list[str]) -> dict[str, Any]:
        return {"kind": "mcq", "id": i, "label": label, "options": opts, "x_mm": 0.0, "y_mm": 0.0}

    def put(f: dict[str, Any], x: float, y: float) -> None:
        f["x_mm"], f["y_mm"] = round(x, 2), round(y, 2)

    y0 = identity_zone_top_mm() + 3.0
    ad = vl("ad", "ADINIZ", 14.0, y0)
    gap = (_A4_RIGHT_MM - 14.0 - 3 * W(ad)) / 2
    sn = vl("sn", "SOYADINIZ", 14.0 + W(ad) + gap, y0)
    fn = vl("fn", "ATA ADINIZ", sn["x_mm"] + W(sn) + gap, y0)
    y1 = y0 + H(ad) + 1.5

    sch, sc = dg("sch", "Məktəb №", 3), dg("student_code", "İş nömrəsi", 7)
    lang = mc("lang", "Xarici dil", ["En", "Ru", "Fr", "De", "—"])
    put(sch, rx, y1)
    put(sc, rx + W(sch) + 3.0, y1)
    put(lang, sc["x_mm"] + W(sc) + 3.0, y1)
    if lang["x_mm"] + W(lang) > _A4_RIGHT_MM:
        raise ValueError("Şəxsiyyət sütunları eninə sığmır")
    sec, var = mc("sec", "Bölmə", ["A", "R"]), mc("var", "Variant", ["A", "B", "C", "D"])
    put(var, lang["x_mm"], lang["y_mm"] + H(lang) + 2.0)
    put(sec, lang["x_mm"], var["y_mm"] + H(var) + 2.0)
    if var["x_mm"] + W(var) > _A4_RIGHT_MM:
        raise ValueError("Variant sahəsi eninə sığmır")
    cl = mc("cl", "Sinif", [str(n) for n in range(12)])
    put(cl, rx, max(y1 + max(H(sch), H(sc)), sec["y_mm"] + H(sec)) + 2.0)
    info_y = cl["y_mm"] + H(cl) + 2.0
    info = {"page": 1, "x_mm": round(rx, 2), "y_mm": round(info_y, 2), "w_mm": 74.0, "row_mm": 4.4}
    return {"fields": [ad, sn, fn, sch, sc, lang, cl, sec, var], "y1": y1, "info": info, "col_bottom": info_y, "x0": 14.0}


def universal_card_config(question_count: int) -> dict[str, Any]:
    """Tək A4 vərəq (1–8 sinif CK nümunəsi): yuxarıda ad/soyad/ata adı, aşağı solda 25-lik «CAVABLAR»
    sıraları, sağda məktəb/iş nömrəsi, sinif, bölmə, variant. Tutum 125/100/75/50/30 — yalnız sıra sayı."""
    qc = int(question_count)
    cfg = dict(_BASE)
    cfg.update(_profile_cfg("A4D"))
    cfg.update({"question_count": qc, "two_page_layout": False, "single_page_layout": True})
    row_h, strip = _row_height(cfg, "A4")
    rx = round(14.0 + 25 * strip + 1.0 + 3.0, 2)
    cfg["mcq_beside_identity_from_x_mm"] = rx
    layout = _c18_identity_layout(cfg, rx)
    flow = _PanelFlow([(14.0, rx - 3.0)], layout["y1"], _BOTTOM_MM, gx=2.5, gy=0.15)
    sections = []
    for a in range(1, qc + 1, 25):
        b = min(a + 24, qc)
        x, y = flow.place((b - a + 1) * strip + 1.0, row_h)
        sections.append({"title": "", "from_q": a, "to_q": b, "top_mm": round(y, 2), "left_mm": round(x, 2)})
    cfg["mcq_sections"] = sections
    cfg["open_blocks"] = []
    decl_y = flow.y + flow.rh + 2.0
    info = layout["info"]
    # info qutusu: 6 sətir + 3 mm, 2 mm ara, 15 mm qaralama nümunəsi (pdf_generator._draw_info_boxes)
    decl_bottom = info["y_mm"] + info["row_mm"] * 6 + 3.0 + 2.0 + 15.0
    cfg = _finish(cfg, layout, "A4")
    if decl_bottom - decl_y >= 12.0:
        cfg["info_boxes"].append({
            "kind": "declaration", "page": 1, "label": "Qeyd", "text": "", "signature_label": "",
            "x_mm": 14.0, "y_mm": round(decl_y, 2),
            "w_mm": round(rx - 3.0 - 14.0, 2), "h_mm": round(decl_bottom - decl_y, 2),
        })
    return cfg


def _choice_group_specs(raw: list[Any] | None) -> list[dict[str, int]]:
    """choice_group siyahısı: int və ya {q|question_number, parts?, choices?}."""
    out: list[dict[str, int]] = []
    for item in raw or []:
        if isinstance(item, dict):
            try:
                q = int(item.get("q") or item.get("question_number") or 0)
            except (TypeError, ValueError):
                continue
            try:
                parts = int(item.get("parts") or 4)
            except (TypeError, ValueError):
                parts = 4
            try:
                choices = int(item.get("choices") or 2)
            except (TypeError, ValueError):
                choices = 2
        else:
            try:
                q = int(item)
            except (TypeError, ValueError):
                continue
            parts, choices = 4, 2
        if q < 1:
            continue
        out.append({"q": q, "parts": max(1, min(12, parts)), "choices": max(2, min(5, choices))})
    return out


def _layout_blok_answers(cfg: dict[str, Any], y_first: float) -> None:
    """Nümunə: 1-ci üz sol III fənn + 88–90, sağ şəxsiyyət + I fənn; 2-ci üz sol 28–30, sağ II fənn + 58–60."""
    from app.services.bank_question_options import grid_in_bubble_values
    from app.services.open_question_layout import grid_in_block_size_mm

    from app.services.open_question_layout import choice_group_block_size_mm

    cfg["mcq_force_horizontal"] = True
    cfg["mcq_vgap_mm"] = _B10_MCQ_ROW_MM
    cfg["mcq_hgap_mm"] = 6.2
    # Nümunədəki kimi: hər kod sualı 4 xanalı, 0–9 və nöqtə (DİM qəbul II).
    gw, gh = grid_in_block_size_mm(
        {"kind": "grid_in", "answer_length": 4, "bubble_values": grid_in_bubble_values("digits_dot")}
    )
    cw, _ch = choice_group_block_size_mm({"kind": "choice_group", "answer_length": 3, "choices": 5})
    mcq_w, title_h, gap = 132.0, 6.6, 4.0
    mcq_h = title_h + 6 * _B10_MCQ_ROW_MM
    # 2-ci üz sağda QR var; esse ≤ 250 mm — sağ panellər 26-ci sətirdəki kimi 266 mm-də bitir.
    bottom_r = 16.0 + 250.0

    def subject(page: int, x: float, y: float, fq: int, tq: int, grids: range, choice_q: int, title: str) -> tuple[dict, list[dict], float]:
        """Qapalı suallar yuxarıda; altında bir sırada 4 kod bloku və uyğunluq. Qaytarır: (bölmə, bloklar, alt kənar)."""
        sec = {
            "title": title, "from_q": fq, "to_q": tq, "page": page,
            "top_mm": round(y, 2), "left_mm": round(x, 2), "width_mm": mcq_w, "columns_count": 4,
        }
        gy = y + mcq_h + 3.0
        blocks: list[dict] = [
            {
                "kind": "grid_in", "question_number": q, "page": page,
                "x_mm": round(x + i * (gw + 2.0), 2), "y_mm": round(gy, 2),
                "answer_length": 4, "alphabet": "digits_dot",
            }
            for i, q in enumerate(grids)
        ]
        blocks.append({
            "kind": "choice_group", "question_number": choice_q, "page": page,
            "x_mm": round(x + 4 * (gw + 2.0) + 2.0, 2), "y_mm": round(gy, 2),
            "answer_length": 3, "choices": 5,
        })
        return sec, blocks, gy + gh

    def stack(nums: list[int], page: int, x: float, y: float, w: float, bottom: float) -> list[dict]:
        h = (bottom - y - 2 * gap) / 3
        return [
            {
                "kind": "essay", "question_number": q, "page": page,
                "x_mm": round(x, 2), "y_mm": round(y + i * (h + gap), 2),
                "box_w_mm": round(w, 2), "box_h_mm": round(h, 2), "max_lines": max(3, min(40, int(h // 6.5))),
            }
            for i, q in enumerate(nums)
        ]

    sec3, b3, end3 = subject(1, 14.0, 16.0, 61, 82, range(83, 87), 87, "III FƏNN — 61–90 nömrəli suallar")
    sec1, b1, _ = subject(1, 216.0, y_first, 1, 22, range(23, 27), 27, "I FƏNN — 1–30 nömrəli suallar")
    sec2, b2, end2 = subject(2, 216.0, 16.0, 31, 52, range(53, 57), 57, "II FƏNN — 31–60 nömrəli suallar")
    cfg["mcq_sections"] = [sec3, sec1, sec2]
    cfg["open_blocks"] = (
        b3 + b1 + b2
        + stack([88, 89, 90], 1, 14.0, end3 + gap, 188.0, _BOTTOM_MM)
        + stack([28, 29, 30], 2, 14.0, 16.0, 188.0, _BOTTOM_MM)
        + stack([58, 59, 60], 2, 216.0, end2 + gap, 189.5, bottom_r)
    )


def two_face_card_config(
    *,
    paper: str,
    question_count: int,
    mcq: list[int],
    grid_in: list[int],
    essay_p1: list[int],
    essay_p2: list[int],
    grid_p1: list[int] | None = None,
    choice_group: list[Any] | None = None,
    cols_p1: int | None = None,
    cols_p2: int | None = None,
    grid_len: int = 5,
    grid_alphabet: str = "digits",
    essay_lines: dict[int, int] | None = None,
    identity: str = "default",
    title: str | None = None,
) -> dict[str, Any]:
    """İki üzlü kart: 1-ci üz şəxsiyyət (+ açıq zonalar), 2-ci üz MCQ + açıq zonalar.
    A3 üfüqi: hər üz qatla iki panelə (A4) bölünür — məzmun qat xəttini (x=210) keçmir."""
    from app.services.bank_question_options import grid_in_bubble_values
    from app.services.open_question_layout import choice_group_block_size_mm, grid_in_block_size_mm

    pw, ph = _PAGE_MM[paper]
    prof = "A4" if paper == "A4" else "A3L"
    grid_p1 = list(grid_p1 or [])
    cg_specs = _choice_group_specs(choice_group)
    alphabet = str(grid_alphabet or "digits").strip().lower()
    bubble_vals = grid_in_bubble_values(alphabet)
    cfg = dict(_BASE)
    cfg.update(_profile_cfg(prof))
    cfg.update({
        "paper_size": paper,
        "question_count": int(question_count),
        "two_page_layout": True,
        "single_page_layout": False,
        "omr_two_page_stitched": True,
        "two_page_hide_hint": True,
    })
    if title:
        cfg["title"] = title
    if identity == "b9":
        layout = _b9_identity_layout(cfg)
        info = layout["info"]
        info_h = float(info["row_mm"]) * 6 + 3.0 + 2.0 + 15.0
        _layout_b9_answers(cfg, layout["y1"] + 2.0, float(info["y_mm"]) + info_h + 3.0)
        return _finish(cfg, layout, paper)
    if identity in ("m4", "m6"):
        layout = _m4_identity_layout(cfg, ("3", "4") if identity == "m4" else ("5", "6"))
        info = layout["info"]
        info_h = float(info["row_mm"]) * 6 + 3.0 + 2.0 + 15.0
        y_ans = max(layout["y1"], float(info["y_mm"]) + info_h) + 2.0
        (_layout_m4_answers if identity == "m4" else _layout_m6_answers)(cfg, y_ans)
        return _finish(cfg, layout, paper)
    if identity == "b10":
        layout = _b10_identity_layout(cfg)
        info = layout["info"]
        info_h = float(info["row_mm"]) * 6 + 3.0 + 2.0 + 15.0
        _layout_b10_answers(cfg, max(layout["y1"], float(info["y_mm"]) + info_h) + 2.0)
        return _finish(cfg, layout, paper)
    layout = _blok_identity_layout(cfg) if identity == "blok" else _identity_layout(paper, prof, cfg)
    if identity == "blok":
        _layout_blok_answers(cfg, layout["y1"] + 2.0)
        return _finish(cfg, layout, paper)
    probe = {"kind": "grid_in", "answer_length": grid_len, "bubble_values": bubble_vals}
    gw, gh = grid_in_block_size_mm(probe)
    open_blocks: list[dict[str, Any]] = []

    # --- 1-ci üz: açıq zonalar ---
    if paper == "A4":
        p1_panels, p1_y0 = [(14.0, 116.0)], layout["y1"]
    else:
        p1_panels, p1_y0 = [(14.0, 205.0)], 20.5
    f1 = _PanelFlow(p1_panels, p1_y0, _BOTTOM_MM, gx=3.0, gy=4.0)
    for q in grid_p1:
        gx_, gy_ = f1.place(gw, gh)
        open_blocks.append({
            "kind": "grid_in", "question_number": q, "page": 1,
            "x_mm": round(gx_, 2), "y_mm": round(gy_, 2),
            "answer_length": grid_len, "alphabet": alphabet,
        })
    open_blocks += f1.essays(essay_p1, 1, cols_p1, preferred_lines=essay_lines)

    # --- 2-ci üz: MCQ → uyğunluq → rəqəm-açıq → esse ---
    row_h, strip = _row_height(cfg, paper)
    panels = [(14.0, 198.0)] if paper == "A4" else [(14.0, 205.0), (216.0, 408.0)]
    from app.services.dim_sheet_layout import identity_zone_top_mm

    # MCQ sətirləri bir-birinə yaxın ola bilər; açıq bloklar (uyğunluq/grid) üçün daha böyük boşluq.
    f2 = _PanelFlow(panels, identity_zone_top_mm() + 3.0, _BOTTOM_MM, gx=3.0, gy=2.2)
    split = _mcq_items(_ranges(mcq), strip, min(b - a for a, b in panels))
    sections = []
    for a, b in split:
        x, y = f2.place((b - a + 1) * strip + 1.0, row_h)
        sections.append({"title": "", "from_q": a, "to_q": b, "top_mm": round(y, 2), "left_mm": round(x, 2)})
    cfg["mcq_sections"] = sections
    # newline-dən ƏVVƏL gap artır — əks halda MCQ→uyğunluq arası köhnə kiçik gy qalırdı.
    f2.gx = 6.0
    f2.gy = 5.5
    f2.newline()
    for spec in cg_specs:
        probe_cg = {"kind": "choice_group", "answer_length": spec["parts"], "choices": spec["choices"]}
        cw, ch = choice_group_block_size_mm(probe_cg)
        gx_, gy_ = f2.place(cw, ch)
        open_blocks.append({
            "kind": "choice_group",
            "question_number": spec["q"],
            "page": 2,
            "x_mm": round(gx_, 2),
            "y_mm": round(gy_, 2),
            "answer_length": spec["parts"],
            "choices": spec["choices"],
        })
    # Uyğunluq qısa, grid hündür — eyni sətirdə yan-yana olanda bitişik görünür.
    if cg_specs and grid_in:
        f2.newline()
    for q in grid_in:
        gx_, gy_ = f2.place(gw, gh)
        open_blocks.append({
            "kind": "grid_in", "question_number": q, "page": 2,
            "x_mm": round(gx_, 2), "y_mm": round(gy_, 2),
            "answer_length": grid_len, "alphabet": alphabet,
        })
    open_blocks += f2.essays(essay_p2, 2, cols_p2, preferred_lines=essay_lines)
    cfg["open_blocks"] = open_blocks
    return _finish(cfg, layout, paper)


# (tutum, ad, təsvir)
UNIVERSAL_CARDS: list[tuple[int, str, str]] = [
    (125, "Universal · 125 sual · A4", "1–8 sinif tipli böyük kart: 125 sual (A–E), şəxsi məlumat, variant, bölmə, xarici dil."),
    (100, "Universal · 100 sual · A4", "Sərbəst imtahanların kartı (1–8 sinif CK nümunəsi): 100 sual (A–E), ad/soyad/ata adı, məktəb və iş nömrəsi, sinif 0–11."),
    (75, "Universal · 75 sual · A4 (monitorinq)", "3–6 sinif monitorinq tipli kart: 75 suala qədər (A–E)."),
    (50, "Universal · 50 sual · A4", "50 suala qədər qısa imtahanlar (A–E)."),
    (30, "Universal · 30 sual · A4", "30 suala qədər sınaq/test (A–E)."),
]


def _excl(total: int, *skip: tuple[int, int]) -> list[int]:
    gone: set[int] = set()
    for a, b in skip:
        gone.update(range(a, b + 1))
    return [q for q in range(1, total + 1) if q not in gone]


def _rng(*pairs: tuple[int, int]) -> list[int]:
    out: list[int] = []
    for a, b in pairs:
        out.extend(range(a, b + 1))
    return out


# İki üzlü strukturlu kartlar: (ad, təsvir, konfiq parametrləri). Tutum = question_count.
TWO_FACE_CARDS: list[tuple[str, str, dict[str, Any]]] = [
    (
        "Universal · A3 · 81 sual · 9-cu sinif buraxılış (esse + açıq)",
        "A3 üfüqi (qatlanır: 4 A4 üz), 2 vərəq üzü. Qapalı: 1–3, 5–11, 13–24, 27–44, 47–54, 57–71. "
        "Uyğunluq: 4 (4×A/B). Rəqəm-açıq: 12, 25, 72–77. Esse: 26, 45, 46, 55, 56, 78–81.",
        dict(
            paper="A3L", question_count=81,
            title="CAVAB KARTI - VIII-IX SİNİF BURAXILIŞ",
            identity="b9",
            mcq=_excl(81, (4, 4), (12, 12), (25, 26), (45, 46), (55, 56), (72, 81)),
            choice_group=[4],
            grid_in=[12, 25, 72, 73, 74, 75, 76, 77], essay_p1=[78, 79, 80, 81], essay_p2=[26, 45, 46, 55, 56],
        ),
    ),
    (
        "Universal · A3 · 81 sual · 10–11-ci sinif buraxılış (esse + açıq)",
        "A3 üfüqi (qatlanır). Qapalı: 1–3, 5–20, 22–24, 27–41, 47–51, 57–69. "
        "Uyğunluq: 4, 21, 25 (hər biri 4×A/B). Rəqəm-açıq: 70–74 (0–9 və nöqtə). "
        "Esse: 26, 42–46, 52–56, 75–81.",
        dict(
            paper="A3L", question_count=81,
            title="CAVAB KARTI - X-XI SİNİF BURAXILIŞ",
            identity="b10",
            mcq=_rng((1, 3), (5, 20), (22, 24), (27, 41), (47, 51), (57, 69)),
            choice_group=[4, 21, 25],
            grid_in=_rng((70, 74)),
            grid_alphabet="digits_dot",
            essay_p1=[26] + _rng((42, 46), (52, 56)), essay_p2=_rng((75, 81)), cols_p1=3, cols_p2=4,
        ),
    ),
    (
        "Universal · A3 · 90 sual · Blok imtahanı (3 fənn, esse + açıq)",
        "A3 üfüqi. Hər fənn: 22 qapalı (A–E) + 4 kod (4 xana, 0–9 və nöqtə) + 1 uyğunluq (3×A–E) + 3 esse. "
        "Nümunə: 9–11-ci sinif BLOK. Sinif dairələri 9, 10, 11. Uyğunluq: 27, 57, 87.",
        dict(
            paper="A3L", question_count=90,
            title="CAVAB KARTI - BLOK İMTAHANI",
            identity="blok",
            mcq=_rng((1, 22), (31, 52), (61, 82)),
            choice_group=[
                {"q": 27, "parts": 3, "choices": 5},
                {"q": 57, "parts": 3, "choices": 5},
                {"q": 87, "parts": 3, "choices": 5},
            ],
            grid_in=[], grid_p1=_rng((23, 26), (53, 56), (83, 86)), grid_len=1,
            essay_p1=[], essay_p2=_rng((28, 30), (58, 60), (88, 90)), cols_p2=3,
        ),
    ),
    (
        "Universal · A4 · 60 sual · Monitorinq 3–4 sinif (açıq suallı)",
        "A4, 2 üz. Qapalı: 1–15, 17–29, 31–39, 41–56. Rəqəm-açıq: 58–60. Esse: 16, 30, 40, 57.",
        dict(
            paper="A4", question_count=60,
            mcq=_excl(60, (16, 16), (30, 30), (40, 40), (57, 60)),
            grid_in=[58, 59, 60], essay_p1=[16, 30, 40, 57], essay_p2=[], cols_p1=2,
        ),
    ),
    (
        "Universal · A4 · 60 sual · III–IV sinif monitorinq (ARTİ)",
        "A4, 2 üz (nümunə). Tədris dili: qapalı 1–15, 17–29, yazılı 16, 30. "
        "Riyaziyyat: qapalı 31–39, 41–56, yazılı 40, 57, kod 58–60 (0–9 və nöqtə).",
        dict(
            paper="A4", question_count=60,
            title="CAVAB KARTI - III-IV SİNİF MONİTORİNQ",
            identity="m4",
            mcq=_excl(60, (16, 16), (30, 30), (40, 40), (57, 60)),
            grid_in=[58, 59, 60], essay_p1=[], essay_p2=[16, 30, 40, 57],
        ),
    ),
    (
        "Universal · A4 · 75 sual · V–VI sinif monitorinq (ARTİ)",
        "A4, 2 üz (nümunə). Tədris dili: qapalı 1–12, 14–24, yazılı 13, 25. Təbiət: qapalı 26–50. "
        "Riyaziyyat: qapalı 51–59, 61–71, yazılı 60, 72, kod 73–75 (0–9 və nöqtə).",
        dict(
            paper="A4", question_count=75,
            title="CAVAB KARTI - V-VI SİNİF MONİTORİNQ",
            identity="m6",
            mcq=_excl(75, (13, 13), (25, 25), (60, 60), (72, 75)),
            grid_in=[73, 74, 75], essay_p1=[], essay_p2=[13, 25, 60, 72],
        ),
    ),
    (
        "Universal · A4 · 30 test + 5 esse (31–35)",
        "A4, 2 üz. 1–30 qapalı (A–E), 31–35 esse (AI yoxlayır).",
        dict(paper="A4", question_count=35, mcq=_rng((1, 30)), grid_in=[], essay_p1=[], essay_p2=_rng((31, 35))),
    ),
    (
        "Universal · A4 · 50 test + 5 esse (51–55)",
        "A4, 2 üz. 1–50 qapalı (A–E), 51–55 esse (AI yoxlayır).",
        dict(paper="A4", question_count=55, mcq=_rng((1, 50)), grid_in=[], essay_p1=[], essay_p2=_rng((51, 55))),
    ),
    (
        "Universal · A4 · 30 test + 5 açıq rəqəm cavab (31–35)",
        "A4, 2 üz. 1–30 qapalı (A–E), 31–35 rəqəmlə açıq cavab (avtomatik yoxlanır).",
        dict(paper="A4", question_count=35, mcq=_rng((1, 30)), grid_in=_rng((31, 35)), essay_p1=[], essay_p2=[]),
    ),
]


def catalog_template_config_by_name(card_name: str) -> tuple[dict[str, Any], int] | None:
    """Katalogdakı universal kartı ada görə DB yaratmadan hazırlayır (önizləmə/PDF üçün)."""
    from app.services.answer_sheet_stock import prepare_stock_template_config
    from app.services.pdf_generator import CARD_PALETTE, get_omr_template

    wanted = (card_name or "").strip()
    if not wanted:
        return None
    for cap, name, _desc in UNIVERSAL_CARDS:
        if name == wanted:
            cfg = {**prepare_stock_template_config(universal_card_config(cap), cap), "palette": CARD_PALETTE}
            cfg["omr_template"] = get_omr_template(cfg)
            return cfg, cap
    for name, _desc, params in TWO_FACE_CARDS:
        if name == wanted:
            q = int(params["question_count"])
            cfg = prepare_stock_template_config(two_face_card_config(**params), q)
            cfg = {**cfg, "omr_template": get_omr_template(cfg)}
            return cfg, q
    return None


async def ensure_universal_stocks(db: AsyncSession, admin: User) -> list[AnswerSheetStock]:
    """Katalogda olub bazada olmayan universal kartları nəşr edir; mövcud iki üzlü kartların
    template_config-ini kataloqla sinxron saxlayır (uyğunluq/grid yeniləmələri)."""
    from app.config import get_settings
    from app.services.answer_sheet_stock import prepare_stock_template_config, publish_answer_sheet_stock
    from app.services.pdf_generator import CARD_PALETTE, generate_answer_sheet_pdf, get_omr_template
    from app.services.storage import StorageService

    if admin.role != UserRole.ADMIN:
        raise PermissionError("Universal kartları yalnız administrator yarada bilər")
    rows = list(
        (
            await db.scalars(
                select(AnswerSheetStock)
                .where(AnswerSheetStock.name.like(f"{UNIVERSAL_PREFIX}%"))
                .order_by(AnswerSheetStock.is_active.desc(), AnswerSheetStock.id.desc())
            )
        ).all()
    )
    by_name: dict[str, AnswerSheetStock] = {}
    for r in rows:
        by_name.setdefault(r.name, r)
    touched: list[AnswerSheetStock] = []
    settings = get_settings()
    storage = StorageService()
    for cap, name, desc in UNIVERSAL_CARDS:
        existing = by_name.get(name)
        if existing is not None:
            if not existing.is_active:
                continue
            old_cfg = dict(existing.template_config or {})
            fresh = prepare_stock_template_config(universal_card_config(cap), cap)
            layout_keys = ("identity_fields", "mcq_sections", "info_boxes", "mcq_beside_identity_from_x_mm")
            if old_cfg.get("palette") != CARD_PALETTE or any(old_cfg.get(k) != fresh.get(k) for k in layout_keys):
                new_cfg = {**fresh, "palette": CARD_PALETTE}
                new_cfg["omr_template"] = get_omr_template(new_cfg)
                pdf_bytes, _ = generate_answer_sheet_pdf(
                    new_cfg, exam_id=0, sheet_uuid=str(existing.stock_uuid), stock_mode=True
                )
                pdf_path = existing.pdf_path or f"stocks/{existing.stock_uuid}.pdf"
                storage.upload_bytes(settings.minio_bucket_sheets, pdf_path, pdf_bytes, "application/pdf")
                existing.template_config = new_cfg
                existing.description = desc
                existing.pdf_path = pdf_path
                touched.append(existing)
            continue
        row = await publish_answer_sheet_stock(
            db=db,
            user=admin,
            name=name,
            description=desc,
            course_id=None,
            layout_preset_id=None,
            template_config=universal_card_config(cap),
            max_question_count=cap,
        )
        touched.append(row)
    for name, desc, params in TWO_FACE_CARDS:
        cfg = two_face_card_config(**params)
        existing = by_name.get(name)
        if existing is not None and not existing.is_active:
            continue
        if existing is None:
            row = await publish_answer_sheet_stock(
                db=db,
                user=admin,
                name=name,
                description=desc,
                course_id=None,
                layout_preset_id=None,
                template_config=cfg,
                max_question_count=int(params["question_count"]),
            )
            touched.append(row)
            continue
        prepared = prepare_stock_template_config(cfg, int(params["question_count"]))
        prepared = {**prepared, "omr_template": get_omr_template(prepared)}
        pdf_bytes, _ = generate_answer_sheet_pdf(
            prepared, exam_id=0, sheet_uuid=str(existing.stock_uuid), stock_mode=True
        )
        pdf_path = existing.pdf_path or f"stocks/{existing.stock_uuid}.pdf"
        storage.upload_bytes(settings.minio_bucket_sheets, pdf_path, pdf_bytes, "application/pdf")
        existing.description = desc
        existing.max_question_count = int(params["question_count"])
        existing.template_config = prepared
        existing.pdf_path = pdf_path
        touched.append(existing)
    if touched:
        await db.commit()
        for row in touched:
            await db.refresh(row)
    return touched


