"""
DIM-standartında OMR cavab kartı generator.

Şəxsiyyət bölməsi: iş nömrəsi (INT), məktəb indeksi, sinif, qrup, variant, bölmə,
ad / soyad / ata adı — hərf baloncuqları (QTYPE_MCQ32).

OMRChecker üçün origin: hər blokda ilk baloncuğun SOL-ÜST küncü (piksel, yuxarıdan).
"""
from __future__ import annotations

import uuid
from io import BytesIO
from typing import Any

import fitz
import qrcode
from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, A4, landscape
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.services.pdf_fonts import register_pdf_fonts
from app.services.a3_fold_imposition import (
    compose_a3_fold_pdf_from_panel_pdfs,
    is_a3_duplex_fold,
    panel_config,
)
from app.services.dim_identity import (
    DIGIT_GROUP_HANDWRITE_TO_BUBBLE_GAP_MM,
    DIGIT_GROUP_ROW_HEADER_MM,
    DIGIT_GROUP_TOP_GAP_AFTER_BAR_MM,
    MCQ_SINGLE_GAP_AFTER_HEADER_MM,
    _IDENTITY_FIELD_HEADER_MM,
    build_identity_omr_field_blocks,
    digit_group_row_chunks,
    digit_group_show_handwrite_box,
    digits_field_outer_width_mm,
    identity_mcq_single_first_bubble_center_mm,
    iter_mcq_groups_bubble_layouts,
    mcq_single_block_width_mm,
    resolve_identity_fields,
)
from app.services.mcq_sections import (
    MCQ_SECTION_TITLE_H_MM,
    compute_stacked_mcq_blocks,
    enrich_mcq_sections_from_grading,
    mcq_grid_handle_width_mm,
    prepare_mcq_grid_blocks,
    resolve_mcq_sections,
    should_show_mcq_grid_label,
)
from app.services.open_question_layout import (
    GRID_IN_BUBBLE_D_MM,
    GRID_IN_COL_GAP_MM,
    GRID_IN_HANDWRITE_H_MM,
    GRID_IN_LABEL_H_MM,
    GRID_IN_PAD_MM,
    CHOICE_GROUP_BUBBLE_D_MM,
    CHOICE_GROUP_CELL_MM,
    CHOICE_GROUP_LABEL_CELLS,
    GRID_IN_VGAP_MM,
    build_open_omr_field_blocks,
    choice_group_bubble_center_mm,
    choice_group_block_size_mm,
    essay_block_size_mm,
    grid_in_block_size_mm,
    grid_in_row_count,
    grid_in_stack_line_mm,
    grid_in_stacked,
    resolve_open_blocks,
)
from app.services.dim_sheet_layout import (
    PX_PER_MM,
    AZ_LATIN,
    ID_DIGIT_COL_GAP,
    ID_DIGIT_D,
    ID_DIGIT_VGAP,
    L_BASE,
    TIMING_TRACK_MM,
    compute_mcquestion_blocks_with_gt,
    compute_mcquestion_tower_rows,
    config_with_identity_matched_to_mcq,
    content_left_mm,
    identity_left_min_mm,
    digit_col_height_mm_from_metrics,
    fiducial_corner_center_from_edge_mm,
    fiducial_outer_bottom_from_page_top_mm,
    horizontal_letter_block_height_mm,
    horizontal_letter_row_pitch_mm,
    horizontal_letters_body_top_mm,
    HORIZONTAL_LETTERS_HEADER_MM,
    HORIZONTAL_LETTERS_ROW_LABEL_LEFT_MM,
    header_magenta_horizontal_inset_mm,
    header_magenta_top_from_page_top_mm,
    identity_draw_metrics,
    identity_enabled,
    identity_height_mm,
    identity_zone_top_mm,
    freeform_mcq_grid_top_anchor_mm,
    first_page_mcq_min_top_mm,
    letter_row_bubble_center_mm,
    letter_row_first_bubble_x_mm,
    mm_to_px,
    resolve_mcq_spacing,
    answer_sheet_two_page_required,
    is_a4_duplex,
    tower_num_label_box_width_mm,
    vertical_letters_block_height_mm,
    vertical_letters_handwrite_square_side_mm,
    vertical_letters_row_pitch_mm,
)

PAPERS: dict[str, tuple[float, float]] = {
    "A4":  A4,
    "A3":  A3,
    "A4L": landscape(A4),
    "A3L": landscape(A3),
}

# Kart yaşıldır; boz tonda parlaqlıq köhnə magenta ilə eynidir — OMR həddləri buna kalibrlənib.
# Rəng dəyişəndə CARD_PALETTE-i dəyiş ki, saxlanmış stok PDF-ləri yenidən yaradılsın.
CARD_PALETTE = "green-5"
# Çapda kart hər tərəfdən bu qədər (eninə görə) mərkəzə çəkilir.
PRINT_INSET_MM = 3.0
C_GRID = colors.Color(0.96, 0.985, 0.965)
C_LINE = colors.Color(0.70, 0.82, 0.74)
C_MAG  = colors.Color(0.0, 0.42, 0.24)
C_MAG_LT = colors.Color(0.88, 0.96, 0.90)
C_MAG_ST = colors.Color(0.0, 0.37, 0.21)

_FN = "Helvetica"
_FB = "Helvetica-Bold"


def _ensure_pdf_fonts() -> None:
    global _FN, _FB
    _FN, _FB = register_pdf_fonts()


def _rl(ph: float, y_mm: float) -> float:
    return ph - y_mm * mm


def _center_to_origin_tl(cx_mm: float, cy_mm: float, d_mm: float) -> tuple[float, float]:
    return cx_mm - d_mm / 2.0, cy_mm - d_mm / 2.0


def _draw_corners(c: canvas.Canvas, pw: float, ph: float) -> None:
    """Kağız kənarında fiducial — üstlər kağızın ən yuxarı küncündə (dairədən yuxarı heç nə yox), altdakılar aşağı küncdə."""
    ro = float(L_BASE.get("fiducial_outer_r_mm", 3.0)) * mm
    rm = float(L_BASE.get("fiducial_mid_r_mm", 1.65)) * mm
    rd = float(L_BASE.get("fiducial_dot_r_mm", 0.55)) * mm
    cx_mm = fiducial_corner_center_from_edge_mm()
    cx_side = cx_mm * mm
    cy_top = ph - cx_mm * mm
    c.saveState()
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.4)

    def _bull(cx: float, cy: float) -> None:
        c.setFillColorRGB(1, 1, 1)
        c.circle(cx, cy, ro, fill=0, stroke=1)
        c.circle(cx, cy, rm, fill=0, stroke=1)
        c.setFillColorRGB(0, 0, 0)
        c.circle(cx, cy, rd, fill=1, stroke=0)

    _bull(cx_side, cy_top)
    _bull(pw - cx_side, cy_top)
    _bull(cx_side, cx_side)
    _bull(pw - cx_side, cx_side)
    c.restoreState()


def _draw_timing_strip(c: canvas.Canvas, ph: float) -> None:
    """Sol kənar — qara üfüqi zolaqlar (DİM skan hizalaması). Üst fiducial zonasından aşağıdan başlayır."""
    w = TIMING_TRACK_MM * mm * 0.92
    gap = 2.2 * mm
    bar_h = 2.0 * mm
    fid_edge = fiducial_outer_bottom_from_page_top_mm() * mm
    gap_f = float(L_BASE.get("timing_strip_gap_below_fiducial_mm", 0.75)) * mm
    y = fid_edge + gap_f
    c.saveState()
    c.setFillColorRGB(0, 0, 0)
    while y < ph - L_BASE["margin"] * mm:
        top = ph - y - bar_h
        if top < 0:
            break
        c.rect(0.3 * mm, top, w, bar_h, fill=1, stroke=0)
        y += bar_h + gap
    c.restoreState()


def _draw_header_dim(
    c: canvas.Canvas,
    pw: float,
    ph: float,
    title: str,
    header_subtitle: str,
    participant_label: str,
    logo_reader: ImageReader | None = None,
) -> None:
    h = L_BASE["header_h"] * mm
    top_mm = header_magenta_top_from_page_top_mm()
    x_in = header_magenta_horizontal_inset_mm() * mm
    # A3 landscape (420×297): lent bütün eni tutur. Yazı sağ A4 panelinin
    # ortasındadır — ortadan qatlananda üstdə qalan tərəfdə görünür.
    pw_mm = float(pw) / float(mm)
    fold_mm = 210.0
    a3_fold = pw_mm >= 400.0
    w_mag = pw - 2.0 * x_in
    y_bl = ph - (top_mm + float(L_BASE["header_h"])) * mm
    region_left = float(x_in)
    if logo_reader is not None:
        try:
            iw, ih = logo_reader.getSize()
            logo_h = min(float(h) * 0.78, 13.5 * mm)
            logo_w_max = 22 * mm
            sc = min(logo_w_max / float(iw), logo_h / float(ih))
            lw, lh = float(iw) * sc, float(ih) * sc
            lx = x_in + 2.2 * mm
            ly = y_bl + (float(h) - lh) / 2.0
            c.drawImage(logo_reader, lx, ly, width=lw, height=lh, preserveAspectRatio=True, mask="auto")
            region_left = float(lx + lw + 2.5 * mm)
        except Exception:
            region_left = float(x_in)
    if a3_fold:
        cx_txt = ((fold_mm + pw_mm) / 2.0) * mm
    else:
        cx_txt = region_left + (float(x_in + w_mag) - region_left) / 2.0
    sub = (header_subtitle or "").strip()
    part = (participant_label or "").strip()
    t = (title or "CAVAB KARTI")[:72]

    c.saveState()
    _draw_block_header(c, x_in, y_bl, w_mag, h)

    lines: list[tuple[str, str, float]] = [(t, _FB, 11.0 if not sub and not part else 9.0)]
    if sub:
        lines.append((sub[:120], _FN, 6.4))
    if part:
        lines.append((part[:90], _FN, 5.8))
    avail_w = ((pw_mm - fold_mm - 18.0) * mm) if a3_fold else (w_mag - 10.0 * mm)
    fitted: list[tuple[str, str, float]] = []
    for text, font, size in lines:
        while size > 5.0 and c.stringWidth(text, font, size) > avail_w:
            size -= 0.25
        fitted.append((text, font, size))

    # ReportLab ölçüsü punktdur; sətirlər başlıq zolağının içində, aralıqlı düzülür.
    ascent, descent, gap, pad = 0.76, 0.22, 0.45 * mm, 0.65 * mm

    def _stack(items: list[tuple[str, str, float]]) -> float:
        body = sum((ascent + descent) * fs for _, _, fs in items)
        return body + gap * max(0, len(items) - 1)

    inner = float(h) - 2.0 * pad
    while _stack(fitted) > inner and all(fs > 4.8 for _, _, fs in fitted):
        fitted = [(text, font, fs - 0.2) for text, font, fs in fitted]

    cursor = y_bl + (float(h) + _stack(fitted)) / 2.0
    for text, font, fs in fitted:
        baseline = cursor - ascent * fs
        c.setFont(font, fs)
        c.drawCentredString(cx_txt, baseline, text)
        cursor = baseline - descent * fs - gap

    c.restoreState()


def _draw_bubble(
    c: canvas.Canvas,
    cx: float,
    cy: float,
    r: float,
    label: str,
    *,
    fs_scale: float = 1.4,
) -> None:
    c.saveState()
    c.setLineWidth(0.5)
    c.setStrokeColor(C_MAG_ST)
    c.setFillColorRGB(1, 1, 1)
    c.circle(cx, cy, r, fill=1, stroke=1)
    if label:
        c.setFillColor(C_MAG_ST)
        fs = max(2.8, r * fs_scale)
        c.setFont(_FB, fs)
        c.drawCentredString(cx, cy - r * 0.38, label)
    c.restoreState()


def _draw_qr(c: canvas.Canvas, pw: float, ph: float, data: str) -> float:
    """Aşağı sağ künc: şəxsiyyət / sual şəbəkəsinə toxunmur; kiçik modul ilə qənaət."""
    qr_obj = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=1)
    qr_obj.add_data(data)
    qr_obj.make(fit=True)
    img = qr_obj.make_image(fill_color="black", back_color="white")
    buf = BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)

    sz_mm = 13.0
    sz = sz_mm * mm
    m = L_BASE["margin"] * mm
    fy = L_BASE["footer_h"] * mm
    fi = float(L_BASE.get("fiducial_edge_inset_mm", 0.7)) * mm
    fro = float(L_BASE.get("fiducial_outer_r_mm", 3.0)) * mm
    gap = 2.2 * mm
    qr_right = pw - fi - fro - gap
    qx = max(m, qr_right - sz)
    # ReportLab: (0,0) aşağı soldur; QR-in aşağı kənarı footer zolağının üstündən bir qədər yuxarıda
    qy_bl = fy + 1.0 * mm
    c.drawImage(ImageReader(buf), qx, qy_bl, sz, sz)
    c.saveState()
    c.setFont(_FN, 4.0)
    c.setFillColorRGB(0.35, 0.35, 0.35)
    c.drawCentredString(qx + sz / 2, qy_bl - 2.8 * mm, data[:16] + ("…" if len(data) > 16 else ""))
    c.restoreState()
    return qx


def _draw_digit_int_column(
    c: canvas.Canvas,
    ph: float,
    cx_mm: float,
    top_mm: float,
    n_digits: int,
    *,
    dd: float = ID_DIGIT_D,
    dvg: float = ID_DIGIT_VGAP,
) -> float:
    """Şaquli 0–9 sütunu. qaytarır: sütunun hündürlüyü (mm)."""
    r = dd / 2.0 * mm
    for k in range(n_digits):
        cy_mm = top_mm + dd / 2.0 + k * dvg
        by = _rl(ph, cy_mm)
        _draw_bubble(c, cx_mm * mm, by, r, str(k), fs_scale=1.15)
    return (n_digits - 1) * dvg + dd


def _draw_digit_columns(
    c: canvas.Canvas,
    ph: float,
    col0_cx_mm: float,
    y_top_mm: float,
    n_cols: int,
    n_vals: int,
    *,
    dd: float = ID_DIGIT_D,
    dvg: float = ID_DIGIT_VGAP,
    dcol: float = ID_DIGIT_COL_GAP,
) -> None:
    pitch = dcol + dd
    for j in range(n_cols):
        _draw_digit_int_column(c, ph, col0_cx_mm + j * pitch, y_top_mm, n_vals, dd=dd, dvg=dvg)


def _draw_prefilled_letter(c: canvas.Canvas, ch: str | None, cx: float, cy: float, box: float) -> None:
    """Əl yazı xanasına bir hərf (yalnız çap; OMR şablonu dəyişmir). Ölçülər pt ilə."""
    if not ch:
        return
    fs = box * 0.66
    w = c.stringWidth(ch, _FB, fs)
    if w > box * 0.78:
        fs *= box * 0.78 / w
    c.setFillColorRGB(0, 0, 0)
    c.setFont(_FB, fs)
    c.drawCentredString(cx, cy - fs * 0.36, ch)


def _draw_identity_section(
    c: canvas.Canvas,
    pw: float,
    ph: float,
    pw_mm: float,
    cfg: dict[str, Any],
    sheet_code: str,
) -> float:
    """DIM şəxsiyyət zonası — resolve_identity_fields ilə; OMR ilə eyni mm kursor."""
    if not identity_enabled(cfg):
        top_mm = identity_zone_top_mm()
        h_mm = L_BASE.get("student_h", 14.0)
        lm, rm = content_left_mm() * mm, (pw - L_BASE["margin"] * mm)
        row_y = _rl(ph, top_mm)
        c.saveState()
        c.setFillColor(C_MAG_LT)
        c.setStrokeColor(C_LINE)
        c.rect(lm, row_y - h_mm * mm, rm - lm, h_mm * mm, fill=1, stroke=1)
        c.setFillColor(C_MAG_ST)
        c.setFont(_FB, 7)
        c.drawString(lm + 2 * mm, row_y - 5 * mm, "Şəxsiyyət bölməsi söndürülüb.")
        c.restoreState()
        return h_mm

    m_combined = dict(cfg)
    if sheet_code:
        m_combined["participant_code"] = sheet_code

    lm = content_left_mm() * mm
    zone_top = identity_zone_top_mm()
    y = zone_top + 3.0 + 7.0
    met = identity_draw_metrics(m_combined)
    ch = digit_col_height_mm_from_metrics(met)
    pitch = met["digit_col_gap"] + met["digit_d"]
    ld = met["letter_d"]
    lhg = met["letter_hgap"]
    lr = ld / 2.0 * mm
    dd, dvg, dcol = met["digit_d"], met["digit_vgap"], met["digit_col_gap"]
    lvg = met["letter_vgap"]
    lhg_centers = met["letter_hgap"]

    layout_ff = bool(cfg.get("layout_mode") == "freeform")
    rm_page_mm = pw_mm - float(L_BASE["margin"])
    prefill = cfg.get("_prefill_letters") or {}

    fields_resolved = resolve_identity_fields(m_combined)
    has_letter_grid = any(
        f.get("kind") in ("horizontal_letters", "vertical_letters") for f in fields_resolved
    )
    hint: str | None = None
    if m_combined.get("identity_show_notice", True) and fields_resolved:
        custom = str(m_combined.get("identity_notice_text") or "").strip()
        if custom:
            hint = custom[:220]
        else:
            # Standart «DİQQƏT» izahatı çəkilmir — kart oxuyanı yormasın (yalnız istifadəçi mətni)
            hint = None
    if hint and fields_resolved:
        c.saveState()
        c.setFillColor(C_MAG_ST)
        c.setFont(_FB, 6.8)
        c.drawString(lm + 2 * mm, _rl(ph, zone_top + 3.5), hint[:220])
        c.restoreState()

    for f in fields_resolved:
        kind = f.get("kind")
        field_left_mm = float(f.get("x_mm", content_left_mm()))
        field_lm = field_left_mm * mm
        if layout_ff:
            y = float(f.get("y_mm", zone_top + 3.0 + 7.0))

        if kind == "digit_groups":
            rows = digit_group_row_chunks(f)
            compact = bool(f.get("compact")) or bool(m_combined.get("identity_digit_compact"))
            group_tail = 3.5 if compact else 10.0
            row_gap0, row_gap1 = (4.0, 4.0) if compact else (5.0, 6.0)
            dg_hdr = DIGIT_GROUP_ROW_HEADER_MM
            top_gap = DIGIT_GROUP_TOP_GAP_AFTER_BAR_MM
            gap_hw = DIGIT_GROUP_HANDWRITE_TO_BUBBLE_GAP_MM
            show_hw = digit_group_show_handwrite_box(f, m_combined)
            sq_top = vertical_letters_handwrite_square_side_mm(dd, max(dd + 0.12, pitch), None) if show_hw else 0.0
            hw_block_mm = (sq_top + gap_hw) if show_hw else 0.0
            row_stack_mm = dg_hdr + top_gap + hw_block_mm + ch
            y_row = y
            c_alt = colors.Color(0.98, 0.995, 0.985)
            c_white = colors.Color(1.0, 1.0, 1.0)
            for row_i, row_groups in enumerate(rows):
                if not row_groups:
                    continue
                xc = field_left_mm + 2.0
                row_plan: list[tuple[str, str, int, float, float, float]] = []
                for g in row_groups:
                    glabel = str(g.get("label", ""))
                    gid = str(g.get("id", "d"))
                    cnt = int(g.get("count", 1))
                    group_w_mm = 2.0 + cnt * pitch + 1.0
                    col0_cx = xc + 2.0 + pitch / 2.0
                    row_plan.append((glabel, gid, cnt, xc, col0_cx, group_w_mm))
                    xc += group_w_mm + group_tail
                row_right_mm = xc - group_tail if row_groups else field_left_mm + 2.0
                if layout_ff:
                    lm_band_mm = max(identity_left_min_mm(), field_left_mm - 1.5)
                    rm_band_mm = min(rm_page_mm, row_right_mm + 4.0)
                else:
                    lm_band_mm = content_left_mm()
                    rm_band_mm = rm_page_mm
                c.saveState()
                c.setFillColor(C_MAG_LT if row_i % 2 == 0 else c_alt)
                y_top_pt = _rl(ph, y_row)
                y_bot_pt = _rl(ph, y_row + row_stack_mm)
                band_w_pt = max(6.0 * mm, (rm_band_mm - lm_band_mm) * mm)
                c.rect(lm_band_mm * mm, y_bot_pt, band_w_pt, y_top_pt - y_bot_pt, fill=1, stroke=0)
                c.restoreState()

                y_cols_top = y_row + dg_hdr + top_gap + hw_block_mm
                for glabel, _gid, cnt, g_left, _col0_first, group_w_mm in row_plan:
                    bar_top_pt = _rl(ph, y_row + dg_hdr)
                    c.saveState()
                    _draw_block_header(c, g_left * mm, bar_top_pt, group_w_mm * mm, dg_hdr * mm)
                    t_show = (glabel.rstrip(":").strip() or "Kod")[:44]
                    tfs = max(5.2, min(6.5, dg_hdr * 1.05))
                    while tfs >= 4.8 and c.stringWidth(t_show, _FB, tfs) > group_w_mm * mm - 2.5 * mm:
                        tfs -= 0.2
                    c.setFont(_FB, tfs)
                    cx_bar = (g_left + group_w_mm / 2.0) * mm
                    c.drawCentredString(cx_bar, bar_top_pt + dg_hdr * mm * 0.42, t_show)
                    c.restoreState()

                    y_body0 = y_row + dg_hdr + top_gap
                    body_bot = y_body0 + hw_block_mm + ch
                    for j in range(cnt):
                        cx_col = g_left + 2.0 + pitch / 2.0 + j * pitch
                        x_strip = (cx_col - pitch / 2.0 + 0.06) * mm
                        w_strip = max(0.15, pitch - 0.12) * mm
                        y_top_strip = _rl(ph, y_body0)
                        y_bot_strip = _rl(ph, body_bot)
                        h_strip = y_top_strip - y_bot_strip
                        c.saveState()
                        c.setFillColor(C_MAG_LT if j % 2 == 0 else c_white)
                        c.rect(x_strip, y_bot_strip, w_strip, h_strip, fill=1, stroke=0)
                        if j > 0:
                            c.setStrokeColor(C_LINE)
                            c.setLineWidth(0.25)
                            c.line(x_strip, y_bot_strip, x_strip, y_top_strip)
                        c.restoreState()

                    if show_hw:
                        for j in range(cnt):
                            cx_col = g_left + 2.0 + pitch / 2.0 + j * pitch
                            sq_left = (cx_col - sq_top / 2.0) * mm
                            y_hw_top = _rl(ph, y_body0 + sq_top)
                            c.saveState()
                            c.setFillColorRGB(1, 1, 1)
                            c.setStrokeColor(C_MAG_ST)
                            c.setLineWidth(0.35)
                            c.rect(sq_left, y_hw_top, sq_top * mm, sq_top * mm, fill=1, stroke=1)
                            c.restoreState()

                    col0_cx = g_left + 2.0 + pitch / 2.0
                    _draw_digit_columns(c, ph, col0_cx, y_cols_top, cnt, 10, dd=dd, dvg=dvg, dcol=dcol)
                y_row += row_stack_mm + (row_gap0 if row_i == 0 else row_gap1)
            if not layout_ff:
                y = y_row

        elif kind == "mcq_groups":
            layouts = iter_mcq_groups_bubble_layouts(f, field_left_mm, y, m_combined)
            grp_list = list(f.get("groups") or [])
            if layouts:
                row_y = _rl(ph, float(layouts[0]["cy_mm"]))
                row_right_mm = float(layouts[-1]["cx0_mm"]) + max(
                    6.5,
                    len(layouts[-1]["options"]) * float(layouts[-1]["gap_mm"]) + 2.0,
                )
            else:
                row_y = _rl(ph, y + 6.0)
                row_right_mm = field_left_mm + 2.0
            if layout_ff and grp_list and layouts:
                lm_meta_mm = max(identity_left_min_mm(), field_left_mm - 1.5)
                rm_meta_mm = min(rm_page_mm, row_right_mm + 3.0)
                bh_mm = 9.5
                c.saveState()
                c.setFillColor(colors.Color(0.98, 0.995, 0.985))
                y_top_b = _rl(ph, y + 5.2)
                y_bot_b = _rl(ph, y + 5.2 + bh_mm)
                c.rect(
                    lm_meta_mm * mm,
                    y_bot_b,
                    max(8.0 * mm, (rm_meta_mm - lm_meta_mm) * mm),
                    y_top_b - y_bot_b,
                    fill=1,
                    stroke=0,
                )
                c.restoreState()
            for lay in layouts:
                gap_mm = float(lay["gap_mm"])
                bx_mm = float(lay["cx0_mm"])
                c.setFont(_FB, 6.8)
                c.setFillColor(C_MAG_ST)
                c.drawString(float(lay["label_x_mm"]) * mm, row_y + 2 * mm, f"{lay['label']}:")
                for j, lab in enumerate(lay["options"]):
                    _draw_bubble(c, (bx_mm + j * gap_mm) * mm, row_y, lr, lab, fs_scale=1.05)
            if not layout_ff:
                y += 14.0

        elif kind == "horizontal_letters":
            title = str(f.get("label", ""))
            nrows = int(f.get("rows", 8))
            n_letters = int(f.get("letters_count", len(AZ_LATIN)) or len(AZ_LATIN))
            n_letters = max(1, min(len(AZ_LATIN), n_letters))
            letter_seq = AZ_LATIN[:n_letters]
            block_top = y
            body_top = horizontal_letters_body_top_mm()
            lx0_mm = letter_row_first_bubble_x_mm(field_left_mm, f, met, m_combined)
            right_edge_mm = lx0_mm + (n_letters - 1) * lhg_centers + ld / 2.0
            band_w_pt = right_edge_mm * mm - field_lm
            c_alt = colors.Color(0.98, 0.995, 0.985)
            hw_mode = f.get("row_layout") == "handwrite_coding"
            hw_w = float(f.get("handwrite_w_mm", m_combined.get("identity_handwrite_w_mm", 13.0)))
            hw_h = float(f.get("handwrite_h_mm", m_combined.get("identity_handwrite_h_mm", 5.0)))
            hw_gap = float(f.get("handwrite_gap_mm", m_combined.get("identity_handwrite_gap_mm", 1.4)))
            row_pitch = horizontal_letter_row_pitch_mm(f, met, m_combined)
            row0 = block_top + body_top
            bar_top_pt = _rl(ph, block_top + HORIZONTAL_LETTERS_HEADER_MM)
            bar_w_pt = max(band_w_pt, (right_edge_mm - field_left_mm) * mm)
            c.saveState()
            _draw_block_header(c, field_lm, bar_top_pt, bar_w_pt, HORIZONTAL_LETTERS_HEADER_MM * mm)
            t_show = title[:48]
            tfs = max(5.6, min(6.8, HORIZONTAL_LETTERS_HEADER_MM * 1.05))
            while tfs >= 5.0 and c.stringWidth(t_show, _FB, tfs) > bar_w_pt - 3.5 * mm:
                tfs -= 0.22
            c.setFont(_FB, tfs)
            c.drawString(field_lm + 2 * mm, bar_top_pt + HORIZONTAL_LETTERS_HEADER_MM * mm * 0.42, t_show)
            c.restoreState()
            for ri in range(nrows):
                if hw_mode:
                    band_bot_mm = row0 + ri * row_pitch
                    band_top_mm = row0 + (ri + 1) * row_pitch
                else:
                    cy_mm = letter_row_bubble_center_mm(block_top, ri, f, met, m_combined)
                    vg_row = met["letter_vgap"]
                    band_top_mm = cy_mm + vg_row / 2.0
                    band_bot_mm = cy_mm - vg_row / 2.0
                c.saveState()
                c.setFillColor(C_MAG_LT if ri % 2 == 0 else c_alt)
                h_band = (band_top_mm - band_bot_mm) * mm
                y_bl = _rl(ph, band_bot_mm)
                c.rect(field_lm, y_bl, band_w_pt, h_band, fill=1, stroke=0)
                c.restoreState()
            for ri in range(nrows):
                cy_mm = letter_row_bubble_center_mm(block_top, ri, f, met, m_combined)
                by = _rl(ph, cy_mm)
                c.setFillColorRGB(0.2, 0.2, 0.2)
                c.setFont(_FB, 6.0)
                if hw_mode:
                    y_row_top = row0 + ri * row_pitch
                    hb_top = _rl(ph, y_row_top + hw_h)
                    c.saveState()
                    c.setStrokeColor(C_MAG_ST)
                    c.setLineWidth(0.35)
                    c.rect(
                        (field_left_mm + HORIZONTAL_LETTERS_ROW_LABEL_LEFT_MM) * mm,
                        hb_top,
                        hw_w * mm,
                        hw_h * mm,
                        fill=0,
                        stroke=1,
                    )
                    _draw_prefilled_letter(
                        c,
                        prefill.get(f"id_{f.get('id', 'hl')}{ri + 1:02d}"),
                        (field_left_mm + HORIZONTAL_LETTERS_ROW_LABEL_LEFT_MM + hw_w / 2.0) * mm,
                        hb_top + hw_h / 2.0 * mm,
                        min(hw_w, hw_h) * mm,
                    )
                    c.restoreState()
                    lbl_y = _rl(ph, y_row_top + hw_h / 2.0)
                    c.drawString(field_lm + 2 * mm, lbl_y - 0.8 * mm, f"{ri + 1:02d}")
                else:
                    c.drawString(field_lm + 2 * mm, by - lr * 0.2, f"{ri + 1:02d}")
                lx0 = lx0_mm
                for li, chv in enumerate(letter_seq):
                    cx_mm = lx0 + li * lhg_centers
                    _draw_bubble(c, cx_mm * mm, by, lr, chv, fs_scale=1.05)
            if not layout_ff:
                y += horizontal_letter_block_height_mm(f, nrows, met, m_combined)

        elif kind == "vertical_letters":
            title = str(f.get("label", ""))
            ncol = int(f.get("columns", 12))
            col_pitch = float(f.get("col_pitch_mm", max(ld + 0.12, lhg_centers)))
            sq_top = vertical_letters_handwrite_square_side_mm(ld, lhg_centers, f)
            vl_step = vertical_letters_row_pitch_mm(ld, lvg, f)
            gap_hw = 0.5
            bar_h = 4.8
            top_gap = 0.8
            h_bubbles = (len(AZ_LATIN) - 1) * vl_step + ld
            body_h = sq_top + gap_hw + h_bubbles
            field_w_mm = 2.0 + ncol * col_pitch + 1.0
            bar_top_pt = _rl(ph, y + bar_h)
            bar_w_pt = field_w_mm * mm
            c.saveState()
            _draw_block_header(c, field_lm, bar_top_pt, bar_w_pt, bar_h * mm)
            t_show = title[:56]
            tfs = max(5.6, min(6.8, bar_h * 1.05))
            while tfs >= 5.0 and c.stringWidth(t_show, _FB, tfs) > bar_w_pt - 3.5 * mm:
                tfs -= 0.22
            c.setFont(_FB, tfs)
            c.drawCentredString(field_lm + bar_w_pt / 2.0, bar_top_pt + bar_h * mm * 0.42, t_show)
            c.restoreState()

            y_body0 = y + bar_h + top_gap
            c_white = colors.Color(1.0, 1.0, 1.0)
            for ci in range(ncol):
                cx_col = field_left_mm + 2.0 + col_pitch / 2.0 + ci * col_pitch
                x_strip = (cx_col - col_pitch / 2.0 + 0.06) * mm
                w_strip = max(0.15, col_pitch - 0.12) * mm
                y_top_strip = _rl(ph, y_body0)
                y_bot_strip = _rl(ph, y_body0 + body_h)
                h_strip = y_top_strip - y_bot_strip
                c.saveState()
                c.setFillColor(C_MAG_LT if ci % 2 == 0 else c_white)
                c.rect(x_strip, y_bot_strip, w_strip, h_strip, fill=1, stroke=0)
                if ci > 0:
                    c.setStrokeColor(C_LINE)
                    c.setLineWidth(0.25)
                    c.line(x_strip, y_bot_strip, x_strip, y_top_strip)
                c.restoreState()

            for ci in range(ncol):
                cx_col = field_left_mm + 2.0 + col_pitch / 2.0 + ci * col_pitch
                sq_left = (cx_col - sq_top / 2.0) * mm
                y_hw_top = _rl(ph, y_body0 + sq_top)
                c.saveState()
                c.setFillColorRGB(1, 1, 1)
                c.setStrokeColor(C_MAG_ST)
                c.setLineWidth(0.35)
                c.rect(sq_left, y_hw_top, sq_top * mm, sq_top * mm, fill=1, stroke=1)
                _draw_prefilled_letter(
                    c,
                    prefill.get(f"id_{f.get('id', 'vl')}{ci + 1:02d}"),
                    cx_col * mm,
                    y_hw_top + sq_top / 2.0 * mm,
                    sq_top * mm,
                )
                c.restoreState()

            y_first_cy = y_body0 + sq_top + gap_hw + ld / 2.0
            for ci in range(ncol):
                cx_mm = field_left_mm + 2.0 + col_pitch / 2.0 + ci * col_pitch
                for li, chv in enumerate(AZ_LATIN):
                    cy_mm = y_first_cy + li * vl_step
                    _draw_bubble(c, cx_mm * mm, _rl(ph, cy_mm), lr, chv, fs_scale=0.95)
            if not layout_ff:
                y += vertical_letters_block_height_mm(ld, lvg, m_combined, f)

        elif kind == "digits":
            cnt = int(f.get("count", 6))
            glabel = str(f.get("label", "Kod"))
            # Pink header bar for digits field
            dbar_h = 4.8
            dfield_w_mm = digits_field_outer_width_mm(cnt, met, glabel)
            dbar_top_pt = _rl(ph, y + dbar_h)
            c.saveState()
            _draw_block_header(c, field_lm, dbar_top_pt, dfield_w_mm * mm, dbar_h * mm)
            c.setFont(_FB, 6.5)
            c.drawString(field_lm + 2 * mm, dbar_top_pt + 1.2 * mm, f"{glabel}")
            c.restoreState()
            y_digits = y + dbar_h + 1.5
            col0_cx = field_left_mm + 2.0 + dd / 2.0
            _draw_digit_columns(c, ph, col0_cx, y_digits, cnt, 10, dd=dd, dvg=dvg, dcol=dcol)
            if not layout_ff:
                y += dbar_h + 1.5 + ch + 4.0

        elif kind == "mcq":
            glabel = str(f.get("label", ""))
            opts = [str(x) for x in (f.get("options") or ["A", "B", "C", "D"])]
            dbar_h = _IDENTITY_FIELD_HEADER_MM
            field_w_mm = mcq_single_block_width_mm(f, m_combined)
            dbar_top_pt = _rl(ph, y + dbar_h)
            c.saveState()
            _draw_block_header(c, field_lm, dbar_top_pt, field_w_mm * mm, dbar_h * mm)
            c.setFont(_FB, 6.5)
            c.drawCentredString(field_lm + (field_w_mm * mm) / 2.0, dbar_top_pt + 1.2 * mm, glabel[:40])
            c.restoreState()
            bx0_mm, cy_mm, gap_mcq, _d = identity_mcq_single_first_bubble_center_mm(
                field_left_mm, y, m_combined
            )
            row_y = _rl(ph, cy_mm)
            for j, lab in enumerate(opts):
                _draw_bubble(c, (bx0_mm + j * gap_mcq) * mm, row_y, lr, lab, fs_scale=1.05)
            if not layout_ff:
                y += dbar_h + MCQ_SINGLE_GAP_AFTER_HEADER_MM + ch + 4.0

        elif kind == "note":
            lines = int(f.get("lines", 1))
            box_h = 5.0 * max(1, lines)
            c.saveState()
            c.setStrokeColor(C_MAG_ST)
            c.setLineWidth(0.4)
            top = _rl(ph, y + box_h)
            rw = pw - field_lm - L_BASE["margin"] * mm
            c.rect(field_lm, top, rw, box_h * mm, fill=0, stroke=1)
            c.setFont(_FN, 6.5)
            c.setFillColorRGB(0.2, 0.2, 0.2)
            hint = str(f.get("label", "Qeyd"))
            c.drawString(field_lm + 2 * mm, top + box_h * mm - 4 * mm, hint[:80])
            c.restoreState()
            if not layout_ff:
                y += box_h

        elif kind == "declaration":
            body_h = float(f.get("box_h_mm", 28.0))
            dbar_h = _IDENTITY_FIELD_HEADER_MM
            total_h = dbar_h + body_h
            field_w_mm = float(f.get("box_w_mm", 175.0))
            if not layout_ff:
                field_w_mm = (pw - field_lm - L_BASE["margin"] * mm) / mm
            _draw_declaration(c, ph, field_lm, y, field_w_mm, body_h, f)
            if not layout_ff:
                y += total_h

        if not layout_ff:
            y += 2.0

    if sheet_code:
        c.setFont(_FN, 6.5)
        c.setFillColorRGB(0.2, 0.2, 0.2)
        c.drawString(lm + 2 * mm, _rl(ph, y + 2.0), f"İştirakçı kodu (istinad): {sheet_code}")

    return identity_height_mm(m_combined)


def _draw_grid_tower(
    c: canvas.Canvas,
    _pw: float,
    ph: float,
    blocks: list[dict],
    options: int,
    _gb_mm: float,
) -> None:
    """DIM tipli: hər sütunda nömrə qutusu, altında A–E şaquli; soldan sağa, sətir sətir."""
    opt_labels = list("ABCDE"[:options])
    for blk in blocks:
        if blk.get("layout") != "mcq_tower_row":
            continue
        row_y0 = float(blk["row_y0_mm"])
        row_left = float(blk["row_left_mm"])
        sp = float(blk["strip_pitch_mm"])
        nc = float(blk["num_cell_mm"])
        bd_use = float(blk["bd"])
        opt_vg = float(blk["opt_vgap"])
        pad_n = float(blk["pad_below_num"])
        qs = blk["qs"]
        r = bd_use / 2.0 * mm
        n_strips = len(qs)
        row_h = nc + pad_n + (options - 1) * opt_vg + bd_use
        band_w_pt = max(sp * n_strips, 4.0) * mm
        cx0 = row_left * mm
        c_top = _rl(ph, row_y0)
        c_h = row_h * mm
        c_alt = colors.Color(0.98, 0.995, 0.985)
        for j, qn in enumerate(qs):
            sx0 = (row_left + j * sp) * mm
            sw = sp * mm
            col_bg = C_MAG_LT if (int(qn) - 1) % 2 == 0 else c_alt
            c.saveState()
            c.setFillColor(col_bg)
            c.rect(sx0, c_top - c_h, sw, c_h, fill=1, stroke=0)
            c.restoreState()
        c.saveState()
        c.setStrokeColor(C_LINE)
        c.setLineWidth(0.3)
        c.rect(cx0, c_top - c_h, band_w_pt, c_h, fill=0, stroke=1)
        c.restoreState()

        for j, q_num in enumerate(qs):
            cx_mm = row_left + j * sp + sp / 2.0
            cx_pt = cx_mm * mm
            num_w_mm = float(blk.get("num_label_w_mm") or tower_num_label_box_width_mm(sp, nc))
            sq_l = (cx_mm - num_w_mm / 2.0) * mm
            y_sq_top = _rl(ph, row_y0)
            y_sq_bot = _rl(ph, row_y0 + nc)
            h_sq = y_sq_top - y_sq_bot
            c.saveState()
            c.setStrokeColor(C_LINE)
            c.setLineWidth(0.35)
            c.setFillColorRGB(1, 1, 1)
            c.rect(sq_l, y_sq_bot, num_w_mm * mm, h_sq, fill=1, stroke=1)
            c.setFillColorRGB(0.12, 0.12, 0.12)
            fs = max(5.0, min(nc * 1.35, num_w_mm * 0.88))
            num_txt = str(int(q_num))
            if len(num_txt) >= 3:
                fs = min(fs, 4.4)  # 100+ — 3 rəqəm zolağa sığsın
            c.setFont(_FB, fs)
            c.drawCentredString(cx_pt, y_sq_bot + h_sq / 2.0 - 2.0, num_txt)
            c.restoreState()

            for i, lbl in enumerate(opt_labels):
                cy_mm = row_y0 + nc + pad_n + bd_use / 2.0 + i * opt_vg
                by = _rl(ph, cy_mm)
                _draw_bubble(c, cx_pt, by, r, lbl, fs_scale=1.15)


def _draw_block_header(c: canvas.Canvas, left: float, bottom: float, w: float, h: float) -> None:
    """Blok başlığı: ağ fon, nazik yaşıl çərçivə; sonrakı mətn yaşıl yazılır."""
    c.setFillColor(colors.white)
    c.setStrokeColor(C_MAG_ST)
    c.setLineWidth(0.5)
    c.rect(left, bottom, w, h, fill=1, stroke=1)
    c.setFillColor(C_MAG)


def _draw_mcq_section_title_band(c: canvas.Canvas, ph: float, blk: dict) -> None:
    left = float(blk["left_mm"]) * mm
    w = float(blk["width_mm"]) * mm
    y_mm = float(blk["y_mm"])
    top = _rl(ph, y_mm)
    h = MCQ_SECTION_TITLE_H_MM * mm
    title = str(blk.get("title") or "").strip()[:72]
    if not title:
        return
    c.saveState()
    _draw_block_header(c, left, top - h, w, h)
    c.setFont(_FB, 7.0)
    c.drawString(left + 3 * mm, top - h + 2.0 * mm, title)
    c.restoreState()


def _draw_mcq_grid_title_band(
    c: canvas.Canvas,
    ph: float,
    left_mm: float,
    width_mm: float,
    y_top_mm: float,
    label: str,
) -> None:
    """Cavab şəbəkəsi üst başlığı (dizayner `mcq_grid_label`, default CAVABLAR)."""
    title = str(label or "CAVABLAR").strip() or "CAVABLAR"
    h = DIGIT_GROUP_ROW_HEADER_MM * mm
    top = _rl(ph, y_top_mm)
    left = float(left_mm) * mm
    w = float(width_mm) * mm
    c.saveState()
    _draw_block_header(c, left, top - h, w, h)
    c.setFont(_FB, 7.0)
    c.drawCentredString(left + w / 2, top - h + 2.0 * mm, title[:48])
    c.restoreState()


def _draw_mcq_grid_label(
    c: canvas.Canvas,
    ph: float,
    pw_mm: float,
    config: dict[str, Any],
    blocks: list[dict],
    gt_mm: float,
    left_mm: float,
) -> None:
    label = str(config.get("mcq_grid_label") or "CAVABLAR").strip() or "CAVABLAR"
    w = mcq_grid_handle_width_mm(label, blocks, left_mm, pw_mm)
    y_top = float(gt_mm) - DIGIT_GROUP_ROW_HEADER_MM
    _draw_mcq_grid_title_band(c, ph, left_mm, w, y_top, label)


def _draw_grid(
    c: canvas.Canvas,
    pw: float,
    ph: float,
    blocks: list[dict],
    options: int,
    gt_mm: float,
    gb_mm: float,
    *,
    bubble_d_mm: float | None = None,
    vgap_mm: float | None = None,
    hgap_mm: float | None = None,
) -> None:
    for blk in blocks:
        if blk.get("layout") == "mcq_section_title":
            _draw_mcq_section_title_band(c, ph, blk)

    data_blocks = [b for b in blocks if b.get("layout") != "mcq_section_title"]
    if not data_blocks:
        return

    if data_blocks[0].get("layout") == "mcq_tower_row":
        _draw_grid_tower(c, pw, ph, data_blocks, options, gb_mm)
        return

    # Çoxbölməli şəbəkə: hər blokun öz fby/qs hündürlüyü (boş başlıqlı bölmələr də)
    stacked = len(data_blocks) > 1 and (
        any(b.get("section_title") for b in data_blocks)
        or len({round(float(b.get("fby", 0)), 2) for b in data_blocks}) > 1
    )

    opt_labels = list("ABCDE"[:options])
    bd_fallback = float(bubble_d_mm if bubble_d_mm is not None else L_BASE["bubble_d"])
    vg_fallback = float(vgap_mm if vgap_mm is not None else L_BASE["vgap"])
    hg_fallback = float(hgap_mm if hgap_mm is not None else L_BASE["hgap"])

    for blk in data_blocks:
        bd_use = float(blk.get("_bd", bd_fallback))
        vg_use = float(blk.get("_vg", vg_fallback))
        hg_use = float(blk.get("_hg", hg_fallback))
        r = bd_use / 2.0 * mm
        cx = blk["col_x"] * mm
        cw = blk["col_w"] * mm
        n_q = len(blk.get("qs") or [])
        if n_q <= 0:
            continue
        if stacked:
            top_mm = float(blk["fby"]) - bd_use / 2.0 - L_BASE["grid_top_pad"]
            bot_mm = float(blk["fby"]) + (n_q - 1) * vg_use + bd_use / 2.0 + 1.0
            c_top = _rl(ph, top_mm)
            c_h = max(4.0, bot_mm - top_mm) * mm
        else:
            c_top = _rl(ph, gt_mm)
            c_h = (gb_mm - gt_mm) * mm

        c.saveState()
        c.setFillColor(C_MAG_LT)
        c.setStrokeColor(C_LINE)
        c.setLineWidth(0.3)
        c.rect(cx, c_top - c_h, cw, c_h, fill=1, stroke=1)
        c.restoreState()

        if not blk.get("section_title"):
            section_h = 5.5 * mm
            c.saveState()
            _draw_block_header(c, cx, c_top, cw, section_h)
            c.setFont(_FB, 5.8)
            c.drawCentredString(cx + cw / 2, c_top + 1.8 * mm, f"Sual {blk['qs'][0]}–{blk['qs'][-1]}")
            c.restoreState()

        hdr_y = _rl(
            ph,
            (float(blk["fby"]) - bd_use / 2.0 - L_BASE["grid_top_pad"] + 0.5)
            if stacked
            else (gt_mm + L_BASE["grid_top_pad"] - 0.5),
        )
        for j, lbl in enumerate(opt_labels):
            bx = (blk["fbx"] + j * hg_use) * mm
            c.saveState()
            c.setFillColor(C_MAG_ST)
            c.setFont(_FB, 5.5)
            c.drawCentredString(bx, hdr_y, lbl)
            c.restoreState()

        for i, q_num in enumerate(blk["qs"]):
            by = _rl(ph, blk["fby"] + i * vg_use)

            qx = blk["col_x"] * mm + 1.5 * mm
            c.saveState()
            c.setFillColorRGB(0.12, 0.12, 0.12)
            c.setFont(_FB, 6.0)
            c.drawString(qx, by - 2.1, f"{q_num}.")
            c.restoreState()

            for j, lbl in enumerate(opt_labels):
                bx = (blk["fbx"] + j * hg_use) * mm
                _draw_bubble(c, bx, by, r, lbl)

            if i < len(blk["qs"]) - 1:
                row_sep_y = by - r - 1.2
                c.saveState()
                c.setStrokeColor(colors.Color(0.90, 0.90, 0.90))
                c.setLineWidth(0.2)
                c.line(cx + 1 * mm, row_sep_y, cx + cw - 1 * mm, row_sep_y)
                c.restoreState()


def _draw_footer(c: canvas.Canvas, pw: float, ph: float, sheet_uuid: str, *, qr_left_x: float | None = None) -> None:
    # Şəxsiyyət və CAVABLAR ilə eyni sol hizaya (timing zolağından sonrakı məzmun)
    lm = content_left_mm() * mm
    rm = pw - L_BASE["margin"] * mm
    fy = L_BASE["footer_h"] * mm
    id_right = (qr_left_x - 2.0 * mm) if qr_left_x is not None else rm
    span = max(40 * mm, rm - lm)
    r_demo = 2.1 * mm
    # Nümunə dairələri: incə magenta xəttin (aşağı kənarı fy - 0.4mm) altında boşluqla
    mag_bar_bottom = fy - 0.4 * mm
    gap_below_bar = 0.5 * mm
    y_demo = mag_bar_bottom - gap_below_bar - r_demo
    # drawString y = mətn bazasısı; dairə mərkəzi ilə eyni optik hiza (vahid mm)
    fs_row = 5.5
    y_txt = y_demo - 0.38 * fs_row

    c.saveState()
    c.setFillColor(C_MAG)
    c.rect(lm, fy - 0.4 * mm, rm - lm, 0.5 * mm, fill=1, stroke=0)

    # Simmetrik: məzmun eninə görə düzgün / səhv blokları, ortada DİQQƏT, sağda kart
    x0 = lm + span * 0.02 + r_demo
    c.setFillColorRGB(0, 0, 0)
    c.circle(x0, y_demo, r_demo, fill=1, stroke=0)
    c.setFont(_FN, fs_row)
    c.setFillColorRGB(0, 0, 0)
    c.drawString(x0 + r_demo + 1.6 * mm, y_txt, "Düzgün qaralama")

    x1 = lm + span * 0.26 + r_demo
    c.setFillColorRGB(1, 1, 1)
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.45)
    c.circle(x1, y_demo, r_demo, fill=1, stroke=1)
    c.setFillColorRGB(0, 0, 0)
    c.setFont(_FN, 5.8)
    c.drawCentredString(x1, y_demo - 0.38 * 5.8, "✕")
    c.setFont(_FN, fs_row)
    c.drawString(x1 + r_demo + 1.6 * mm, y_txt, "Səhv qaralama")

    # Alt «DİQQƏT» xəbərdarlığı çəkilmir: qaralama nümunəsi kifayətdir


    c.setFont(_FN, 5.0)
    c.setFillColorRGB(0.45, 0.45, 0.45)
    c.drawRightString(min(rm - 1.5 * mm, id_right), y_txt, f"Kart: {sheet_uuid[:8].upper()}…")
    c.restoreState()


def _draw_declaration(
    c: canvas.Canvas, ph: float, x_pt: float, y_mm: float, w_mm: float, body_h: float, f: dict[str, Any]
) -> None:
    """Təsdiq bloku: başlıq zolağı, mətn və «İmza:» xətti (yalnız çap). Boş mətn/imza — sadə qeyd qutusu."""
    dbar_h = _IDENTITY_FIELD_HEADER_MM
    dbar_top_pt = _rl(ph, y_mm + dbar_h)
    body_top_pt = _rl(ph, y_mm + dbar_h + body_h)
    c.saveState()
    _draw_block_header(c, x_pt, dbar_top_pt, w_mm * mm, dbar_h * mm)
    c.setFont(_FB, 6.5)
    title = str(f.get("label", "Bəyannamə"))[:40]
    c.drawCentredString(x_pt + (w_mm * mm) / 2.0, dbar_top_pt + 1.2 * mm, title)
    c.setStrokeColor(C_MAG_ST)
    c.setLineWidth(0.5)
    c.setFillColorRGB(1, 1, 1)
    c.rect(x_pt, body_top_pt, w_mm * mm, body_h * mm, fill=1, stroke=1)
    c.setFillColorRGB(0.15, 0.15, 0.15)
    c.setFont(_FN, 7)
    text = str(f.get("text", "Mən bu cavab kartındakı məlumatların düzgünlüyünü təsdiq edirəm."))
    max_chars = max(20, int(w_mm / 1.7))
    lines_out: list[str] = []
    cur = ""
    for w in text.split():
        trial = f"{cur} {w}".strip()
        if len(trial) <= max_chars:
            cur = trial
        else:
            if cur:
                lines_out.append(cur)
            cur = w
    if cur:
        lines_out.append(cur)
    ty = body_top_pt + body_h * mm - 4.2 * mm
    for line in lines_out[:4]:
        c.drawString(x_pt + 2.5 * mm, ty, line[:90])
        ty -= 3.2 * mm
    sig = str(f.get("signature_label", "İmza"))
    if not sig:
        c.restoreState()
        return
    sig_y = body_top_pt + 3.5 * mm
    c.setFont(_FN, 7)
    c.drawRightString(x_pt + w_mm * mm - 48 * mm, sig_y, f"{sig}:")
    c.setStrokeColorRGB(0.2, 0.2, 0.2)
    c.setLineWidth(0.6)
    c.line(x_pt + w_mm * mm - 45 * mm, sig_y - 0.5 * mm, x_pt + w_mm * mm - 3 * mm, sig_y - 0.5 * mm)
    c.restoreState()


def _draw_info_boxes(c: canvas.Canvas, ph: float, config: dict[str, Any], *, page: int = 1) -> None:
    """Əlyazma məlumat qutusu (Ad, Soyad, ...) + qaralama nümunələri (Düzgün / Səhv).

    Yalnız çap üçündür — OMR sahəsi deyil. `info_boxes`: [{page, x_mm, y_mm, w_mm}] (hündürlük avtomatik).
    `kind: "declaration"` — təsdiq bloku, ölçü `w_mm` × `h_mm`.
    """
    for box in config.get("info_boxes") or []:
        if int(box.get("page") or 1) != page:
            continue
        if box.get("kind") == "declaration":
            _draw_declaration(
                c, ph, float(box["x_mm"]) * mm, float(box["y_mm"]), float(box["w_mm"]),
                float(box["h_mm"]) - _IDENTITY_FIELD_HEADER_MM, box,
            )
            continue
        x = float(box["x_mm"])
        y = float(box["y_mm"])
        w = float(box.get("w_mm", 80.0))
        row = float(box.get("row_mm", 6.0))
        rows = ["Ad:", "Soyad:", "İş nömrəsi:", "Məktəb:", "Sinif:", "Tel:"]
        h_form = row * len(rows) + 3.0
        h_leg = 15.0
        c.saveState()
        c.setStrokeColor(C_MAG_ST)
        c.setLineWidth(0.5)
        c.setFillColorRGB(1, 1, 1)
        c.rect(x * mm, _rl(ph, y + h_form), w * mm, h_form * mm, fill=1, stroke=1)
        c.setFillColorRGB(0.12, 0.12, 0.12)
        for i, lab in enumerate(rows):
            base = y + 2.0 + row * (i + 1) - 1.2
            c.setFont(_FN, 8.5)
            c.drawString((x + 2.5) * mm, _rl(ph, base), lab)
            lw = c.stringWidth(lab, _FN, 8.5) / mm
            ux0 = x + 2.5 + lw + 1.5
            c.setStrokeColorRGB(0.25, 0.25, 0.25)
            c.setLineWidth(0.35)
            if lab == "Sinif:":
                half = (w - 5.0 - lw - 1.5) * 0.42
                c.line(ux0 * mm, _rl(ph, base + 0.4), (ux0 + half) * mm, _rl(ph, base + 0.4))
                bl = "Bölmə:"
                bx = ux0 + half + 3.0
                c.drawString(bx * mm, _rl(ph, base), bl)
                bw = c.stringWidth(bl, _FN, 8.5) / mm
                c.line((bx + bw + 1.5) * mm, _rl(ph, base + 0.4), (x + w - 2.5) * mm, _rl(ph, base + 0.4))
            else:
                c.line(ux0 * mm, _rl(ph, base + 0.4), (x + w - 2.5) * mm, _rl(ph, base + 0.4))
        # Qaralama nümunələri
        yl = y + h_form + 2.0
        c.setStrokeColor(C_MAG_ST)
        c.setLineWidth(0.5)
        c.setFillColorRGB(1, 1, 1)
        c.rect(x * mm, _rl(ph, yl + h_leg), w * mm, h_leg * mm, fill=1, stroke=1)
        r = 1.9 * mm
        yr1 = yl + 4.6
        yr2 = yl + 10.6
        c.setFillColorRGB(0.12, 0.12, 0.12)
        c.setFont(_FN, 7.5)
        c.drawString((x + 2.5) * mm, _rl(ph, yr1 + 0.9), "Düzgün qaralama")
        c.drawString((x + 2.5) * mm, _rl(ph, yr2 + 0.9), "Səhv qaralama")
        cx0 = x + 2.5 + 31.0
        cy1 = _rl(ph, yr1)
        c.setFillColorRGB(0, 0, 0)
        c.circle(cx0 * mm, cy1, r, fill=1, stroke=0)
        # səhv nümunələr
        step = 5.4
        cy2 = _rl(ph, yr2)
        c.setLineWidth(0.5)
        c.setStrokeColorRGB(0, 0, 0)
        for k in range(6):
            cx = (cx0 + step * k) * mm
            c.setFillColorRGB(1, 1, 1)
            c.circle(cx, cy2, r, fill=1, stroke=1)
            c.setFillColorRGB(0, 0, 0)
            if k == 0:  # X
                d = r * 0.7
                c.line(cx - d, cy2 - d, cx + d, cy2 + d)
                c.line(cx - d, cy2 + d, cx + d, cy2 - d)
            elif k == 1:  # nöqtə
                c.circle(cx, cy2, r * 0.3, fill=1, stroke=0)
            elif k == 2:  # xətt
                c.line(cx - r, cy2, cx + r, cy2)
            elif k == 3:  # yarım
                c.setFillColorRGB(0.55, 0.55, 0.55)
                c.circle(cx, cy2, r * 0.8, fill=1, stroke=0)
            elif k == 4:  # şaquli
                c.line(cx, cy2 - r, cx, cy2 + r)
            else:  # tik
                c.line(cx - r * 0.6, cy2, cx - r * 0.1, cy2 - r * 0.6)
                c.line(cx - r * 0.1, cy2 - r * 0.6, cx + r * 0.7, cy2 + r * 0.7)
        c.restoreState()


def _draw_open_blocks(
    c: canvas.Canvas,
    ph: float,
    config: dict[str, Any],
    *,
    page: int = 1,
    panel: int | None = None,
) -> None:
    """Grid-in və essay açıq sual bloklarını çək."""
    for block in resolve_open_blocks(config):
        if int(block.get("page") or 1) != page:
            continue
        if panel is not None and int(block.get("panel") or 1) != panel:
            continue
        qn = int(block["question_number"])
        x = float(block["x_mm"])
        y = float(block["y_mm"])

        if block["kind"] == "grid_in":
            w, h = grid_in_block_size_mm(block)
            values = list(block.get("bubble_values") or list("0123456789"))
            n_cols = 1 if grid_in_stacked(block) else int(block["answer_length"])
            n_rows = grid_in_row_count(block) if grid_in_stacked(block) else 1
            line_h = grid_in_stack_line_mm(len(values))
            dd = GRID_IN_BUBBLE_D_MM
            pitch = dd + GRID_IN_COL_GAP_MM
            c.saveState()
            c.setStrokeColor(C_MAG_ST)
            c.setLineWidth(0.6)
            c.setFillColor(colors.Color(0.98, 1, 0.985))
            y_top = _rl(ph, y)
            y_bot = _rl(ph, y + h)
            c.rect(x * mm, y_bot, w * mm, y_top - y_bot, fill=1, stroke=1)
            _draw_block_header(c, x * mm, _rl(ph, y + GRID_IN_LABEL_H_MM), w * mm, GRID_IN_LABEL_H_MM * mm)
            c.setFont(_FB, 8)
            c.drawCentredString((x + w / 2) * mm, _rl(ph, y + GRID_IN_LABEL_H_MM - 1.2), str(qn))
            r = dd / 2.0 * mm
            for row_i in range(n_rows):
                hw_top = y + GRID_IN_LABEL_H_MM + row_i * line_h
                for j in range(n_cols):
                    cx = x + GRID_IN_PAD_MM + pitch / 2.0 + j * pitch
                    sq = GRID_IN_HANDWRITE_H_MM
                    c.setFillColorRGB(1, 1, 1)
                    c.setStrokeColor(C_MAG_ST)
                    c.setLineWidth(0.35)
                    c.rect((cx - sq / 2) * mm, _rl(ph, hw_top + sq), sq * mm, sq * mm, fill=1, stroke=1)
                y_bub = hw_top + GRID_IN_HANDWRITE_H_MM + 1.0
                for j in range(n_cols):
                    cx = x + GRID_IN_PAD_MM + pitch / 2.0 + j * pitch
                    for k, val in enumerate(values):
                        cy_mm = y_bub + dd / 2.0 + k * GRID_IN_VGAP_MM
                        _draw_bubble(c, cx * mm, _rl(ph, cy_mm), r, str(val), fs_scale=0.9)
            c.restoreState()

        elif block["kind"] == "choice_group":
            # DİM nümunəsi (vektor ölçməsi): hüceyrə kvadratları, balon hüceyrə mərkəzində.
            w, h = choice_group_block_size_mm(block)
            letters = list(block.get("bubble_values") or ["A", "B"])
            parts = int(block["answer_length"])
            u = float(block.get("cell_mm") or CHOICE_GROUP_CELL_MM)
            dd = float(block.get("bubble_d_mm") or CHOICE_GROUP_BUBBLE_D_MM)
            r = dd / 2.0 * mm
            lab_w = CHOICE_GROUP_LABEL_CELLS * u
            c.saveState()
            c.setStrokeColor(C_MAG_ST)
            c.setLineWidth(0.33)
            c.setFillColorRGB(1, 1, 1)
            # sual nömrəsi xanası (tam hündürlük)
            c.rect(x * mm, _rl(ph, y + h), lab_w * mm, h * mm, fill=1, stroke=1)
            # başlıq + balon hüceyrələri
            for j in range(parts):
                col_x = x + lab_w + j * u
                c.rect(col_x * mm, _rl(ph, y + u), u * mm, u * mm, fill=1, stroke=1)
                for k in range(len(letters)):
                    c.rect(col_x * mm, _rl(ph, y + (2 + k) * u), u * mm, u * mm, fill=1, stroke=1)
            c.setFillColor(C_MAG_ST)
            fs_lab = max(5.5, u * 1.65)
            c.setFont(_FN, fs_lab)
            c.drawCentredString((x + lab_w / 2.0) * mm, _rl(ph, y + h / 2.0) - fs_lab * 0.36, str(qn))
            fs_hdr = max(5.0, u * 1.4)
            c.setFont(_FN, fs_hdr)
            for j in range(parts):
                c.drawCentredString(
                    (x + lab_w + (j + 0.5) * u) * mm,
                    _rl(ph, y + u / 2.0) - fs_hdr * 0.36,
                    str(j + 1),
                )
            # Balonlar: nümunədəki kimi nazik kontur (0.33) və adi qalınlıqda hərf
            fs_b = max(4.0, r * 1.45)
            for j in range(parts):
                for k, val in enumerate(letters):
                    bcx, bcy = choice_group_bubble_center_mm(block, j, k)
                    c.setLineWidth(0.33)
                    c.setStrokeColor(C_MAG_ST)
                    c.setFillColorRGB(1, 1, 1)
                    c.circle(bcx * mm, _rl(ph, bcy), r, fill=1, stroke=1)
                    c.setFillColor(C_MAG_ST)
                    c.setFont(_FN, fs_b)
                    c.drawCentredString(bcx * mm, _rl(ph, bcy) - fs_b * 0.36, str(val))
            c.restoreState()
        elif block["kind"] == "essay":
            w, h = essay_block_size_mm(block)
            c.saveState()
            c.setStrokeColor(C_MAG_ST)
            c.setLineWidth(0.7)
            c.setFillColor(colors.white)
            y_top = _rl(ph, y)
            y_bot = _rl(ph, y + h)
            c.rect(x * mm, y_bot, w * mm, y_top - y_bot, fill=1, stroke=1)
            n_lines = int(block.get("max_lines") or 8)
            c.setStrokeColor(colors.Color(0.35, 0.58, 0.45))
            c.setLineWidth(0.4)
            line_gap = (h - 8.0) / max(1, n_lines)
            for i in range(1, n_lines):
                ly = y + 6.0 + i * line_gap
                c.line((x + 2) * mm, _rl(ph, ly), (x + w - 2) * mm, _rl(ph, ly))
            c.setFillColor(C_MAG)
            c.setFont(_FB, 8)
            c.drawString((x + 2.2) * mm, _rl(ph, y + 3.4), str(qn))
            max_words = int(block.get("max_words") or 0)
            hint_parts = [f"{int(block.get('hint_lines') or n_lines)} sətir"]
            if max_words > 0:
                hint_parts.append(f"≤{max_words} söz")
            c.setFillColor(colors.Color(0.2, 0.42, 0.3))
            c.setFont(_FB, 6)
            c.drawRightString((x + w - 2.2) * mm, _rl(ph, y + 3.4), " · ".join(hint_parts))
            c.restoreState()


def generate_answer_sheet_pdf(
    config: dict[str, Any],
    exam_id: int,
    sheet_uuid: str | None = None,
    *,
    stock_mode: bool = False,
) -> tuple[bytes, str]:
    if not sheet_uuid:
        sheet_uuid = str(uuid.uuid4())

    stock_mode = stock_mode or bool(config.get("stock_mode"))

    inset = float(config.get("print_inset_mm", PRINT_INSET_MM) or 0)
    if is_a3_duplex_fold(config):
        panel_pdfs: dict[int, bytes] = {}
        for panel in (1, 2, 3, 4):
            pcfg = panel_config(config, panel)
            raw, _ = _generate_answer_sheet_pdf_inner(
                pcfg, exam_id, f"{sheet_uuid}-p{panel}", stock_mode=stock_mode
            )
            panel_pdfs[panel] = raw
        return _shrink_to_center(compose_a3_fold_pdf_from_panel_pdfs(panel_pdfs), inset), sheet_uuid

    data, su = _generate_answer_sheet_pdf_inner(config, exam_id, sheet_uuid, stock_mode=stock_mode)
    return _shrink_to_center(data, inset), su


def _shrink_to_center(pdf: bytes, inset_mm: float) -> bytes:
    """Bütün səhifəni (fiducial-lar da daxil) mərkəzə doğru bərabər kiçildir — printer kənarı kəsməsin.
    OMR fiducial warp ilə oxuyur, ona görə şablon koordinatları dəyişmir."""
    if inset_mm <= 0:
        return pdf
    import fitz

    src = fitz.open(stream=pdf, filetype="pdf")
    out = fitz.open()
    for page in src:
        r = page.rect
        s = (r.width - 2 * inset_mm * mm) / r.width
        dw, dh = r.width * (1 - s) / 2, r.height * (1 - s) / 2
        dst = out.new_page(width=r.width, height=r.height)
        dst.show_pdf_page(fitz.Rect(dw, dh, r.width - dw, r.height - dh), src, page.number)
    return out.tobytes(deflate=True, garbage=3)


def _generate_answer_sheet_pdf_inner(
    config: dict[str, Any],
    exam_id: int,
    sheet_uuid: str,
    *,
    stock_mode: bool = False,
) -> tuple[bytes, str]:
    _ensure_pdf_fonts()

    logo_reader: ImageReader | None = None
    hb = config.get("header_logo_bytes")
    if hb:
        try:
            logo_reader = ImageReader(BytesIO(bytes(hb)))
        except Exception:
            logo_reader = None

    paper_key = str(config.get("paper_size", "A4"))
    if paper_key not in PAPERS:
        paper_key = "A4"

    pw, ph = PAPERS[paper_key]
    pw_mm  = pw / mm
    ph_mm  = ph / mm

    q_count = max(1, int(config.get("question_count", 50))) if int(config.get("question_count", 50) or 0) > 0 else 0
    # Keep at least 1 for legacy MCQ-only sheets that omit open blocks
    if q_count == 0 and not resolve_open_blocks(config):
        q_count = 1
    options = max(2, min(5, int(config.get("options_per_question", 5))))
    cols    = max(1, min(6, int(config.get("columns_count", 2))))
    title   = str(config.get("title", "") or "CAVAB KARTI")
    sub_hdr = str(config.get("header_subtitle") or "").strip()
    part_lab = str(config.get("participant_label", "") or "")
    sheet_code = str(config.get("participant_code", "") or config.get("sheet_code", "") or "")
    panel_int = int(config["fold_panel"]) if config.get("fold_panel") is not None else None

    cfg_h = dict(config)
    if sheet_code:
        cfg_h["participant_code"] = sheet_code
    id_h = identity_height_mm(cfg_h)
    layout_ff = config.get("layout_mode") == "freeform"

    duplex_a4 = is_a4_duplex(config)
    two_page = duplex_a4 or (answer_sheet_two_page_required(config, pw_mm, ph_mm) if q_count > 0 else False)

    stock_mode = stock_mode or bool(config.get("stock_mode"))
    buf = BytesIO()
    c   = canvas.Canvas(buf, pagesize=(pw, ph))

    if stock_mode:
        qr_data = f"omr:v2:{sheet_uuid}"
    else:
        qr_data = f"omr:v1:{sheet_uuid}:{exam_id}"
    if sheet_code:
        qr_data += f":{sheet_code[:40]}"
    if panel_int:
        qr_data += f":panel:{panel_int}"
    if config.get("qr_session_id"):
        qr_data += f":session:{int(config['qr_session_id'])}"
    if duplex_a4:
        qr_data += ":face:1"

    def _prepare_grid(
        gt_anchor: float, left_anchor: float, min_top_mm: float | None = None,
    ) -> tuple[list[dict], float, float, float, float, float, float]:
        if q_count < 1:
            return [], gt_anchor, gt_anchor, float(L_BASE["bubble_d"]), float(L_BASE["vgap"]), float(L_BASE["hgap"]), 0.0
        return prepare_mcq_grid_blocks(
            pw_mm, ph_mm, config, gt_anchor, left_anchor, min_top_mm=min_top_mm,
        )

    if two_page:
        gt_p2_pre = identity_zone_top_mm() + L_BASE["sep_v"]
        la_pre = content_left_mm()
        bd_id, _, _, nc_id = resolve_mcq_spacing(
            ph_mm, cols, max(1, q_count), gt_p2_pre, config, pw_mm=pw_mm, left_mm=la_pre,
        )
        cfg_identity = config_with_identity_matched_to_mcq(dict(config), bd_id, nc_id > 0.0)
        _draw_timing_strip(c, ph)
        _draw_header_dim(c, pw, ph, title, sub_hdr, part_lab, logo_reader)
        _draw_identity_section(c, pw, ph, pw_mm, cfg=cfg_identity, sheet_code=sheet_code)
        blocks_all, gt_mm, gb_mm, bd_f, vg_f, hg_f, _nc2 = _prepare_grid(
            identity_zone_top_mm() + L_BASE["sep_v"], content_left_mm(),
        )
        p1_blocks = [b for b in blocks_all if int(b.get("page") or 2) == 1]
        p2_blocks = [b for b in blocks_all if int(b.get("page") or 2) != 1]
        qx_p1 = _draw_qr(c, pw, ph, qr_data)
        if p1_blocks and q_count > 0:
            _draw_grid(c, pw, ph, p1_blocks, options, gt_mm, gb_mm, bubble_d_mm=bd_f, vgap_mm=vg_f, hgap_mm=hg_f)
        _draw_open_blocks(c, ph, config, page=1, panel=panel_int)
        _draw_info_boxes(c, ph, config, page=1)
        c.saveState()
        c.setFillColor(C_MAG_ST)
        c.setFont(_FB, 9)
        face_hint = (
            "Üz 1 (ön) — şəxsiyyət. Cavabları arxa üzdə (Üz 2) qeyd edin."
            if duplex_a4
            else "Sual cavablarını 2-ci səhifədə qeyd edin."
        )
        # «Cavabları 2-ci səhifədə qeyd edin» yalnız açıq şəkildə istənəndə (two_page_hide_hint=False)
        if config.get("two_page_hide_hint") is False:
            c.drawCentredString(
                pw / 2,
                _rl(ph, identity_zone_top_mm() + id_h + 12.0),
                face_hint,
            )
        c.restoreState()
        _draw_footer(c, pw, ph, sheet_uuid, qr_left_x=qx_p1)
        _draw_corners(c, pw, ph)

        c.showPage()
        if duplex_a4:
            qr_data = qr_data.replace(":face:1", ":face:2") if ":face:1" in qr_data else (qr_data + ":face:2")

        _draw_timing_strip(c, ph)
        _draw_header_dim(c, pw, ph, title, sub_hdr, part_lab, logo_reader)
        qx_p2 = _draw_qr(c, pw, ph, qr_data)
        if q_count > 0 and should_show_mcq_grid_label(config) and p2_blocks:
            _draw_mcq_grid_label(c, ph, pw_mm, config, p2_blocks, gt_mm, content_left_mm())
        if q_count > 0 and p2_blocks:
            _draw_grid(c, pw, ph, p2_blocks, options, gt_mm, gb_mm, bubble_d_mm=bd_f, vgap_mm=vg_f, hgap_mm=hg_f)
        _draw_open_blocks(c, ph, config, page=2, panel=panel_int)
        _draw_info_boxes(c, ph, config, page=2)
        _draw_footer(c, pw, ph, sheet_uuid, qr_left_x=qx_p2)
        _draw_corners(c, pw, ph)
    else:
        if layout_ff:
            mg = config.get("mcq_grid") or {}
            gt_anchor = freeform_mcq_grid_top_anchor_mm(mg, id_h, config)
            left_anchor = float(mg.get("left_mm", content_left_mm()))
        else:
            gt_anchor = identity_zone_top_mm() + id_h + L_BASE["sep_v"]
            left_anchor = content_left_mm()
        blocks, gt_mm, gb_mm, bd_f, vg_f, hg_f, nc_f = _prepare_grid(
            gt_anchor, left_anchor, first_page_mcq_min_top_mm(config, id_h),
        )
        cfg_identity = config_with_identity_matched_to_mcq(dict(config), bd_f if q_count else float(L_BASE["bubble_d"]), nc_f > 0.0)
        _draw_timing_strip(c, ph)
        _draw_header_dim(c, pw, ph, title, sub_hdr, part_lab, logo_reader)
        if identity_enabled(cfg_identity):
            _draw_identity_section(c, pw, ph, pw_mm, cfg=cfg_identity, sheet_code=sheet_code)
        qx_p1b = _draw_qr(c, pw, ph, qr_data)
        if q_count > 0 and should_show_mcq_grid_label(config):
            _draw_mcq_grid_label(c, ph, pw_mm, config, blocks, gt_mm, left_anchor)
        if q_count > 0:
            _draw_grid(c, pw, ph, blocks, options, gt_mm, gb_mm, bubble_d_mm=bd_f, vgap_mm=vg_f, hgap_mm=hg_f)
        _draw_open_blocks(c, ph, config, page=1, panel=panel_int)
        _draw_info_boxes(c, ph, config, page=1)
        _draw_footer(c, pw, ph, sheet_uuid, qr_left_x=qx_p1b)
        _draw_corners(c, pw, ph)

    c.save()
    return buf.getvalue(), sheet_uuid


def get_omr_template(config: dict[str, Any]) -> dict[str, Any]:
    if is_a3_duplex_fold(config):
        panels: dict[str, Any] = {}
        for p in (1, 2, 3, 4):
            panels[str(p)] = _get_omr_template_inner(panel_config(config, p))
        base = dict(panels["1"])
        base["a3_duplex_fold"] = True
        base["fold_panel_templates"] = panels
        base["pageDimensions"] = [mm_to_px(420.0), mm_to_px(297.0)]
        return base
    return _get_omr_template_inner(config)


def _get_omr_template_inner(config: dict[str, Any]) -> dict[str, Any]:
    paper_key = str(config.get("paper_size", "A4"))
    if paper_key not in PAPERS:
        paper_key = "A4"

    pw, ph = PAPERS[paper_key]
    pw_mm  = pw / mm
    ph_mm  = ph / mm

    q_count = max(1, int(config.get("question_count", 50) or 0))
    options = max(2, min(5, int(config.get("options_per_question", 5))))
    cols    = max(1, min(6, int(config.get("columns_count", 2))))

    cfg_h = dict(config)
    pc = config.get("participant_code") or config.get("sheet_code")
    if pc:
        cfg_h["participant_code"] = str(pc)

    id_h = identity_height_mm(cfg_h)
    layout_ff = config.get("layout_mode") == "freeform"

    # PDF _generate_answer_sheet_pdf_inner ilə eyni two_page düsturu
    duplex_a4 = is_a4_duplex(config)
    two_page = duplex_a4 or answer_sheet_two_page_required(config, pw_mm, ph_mm)

    field_blocks: dict[str, Any] = {}
    out_cols: list[str] = []
    id_cfg_omr: dict[str, Any] = cfg_h
    id_cfg_for_bubble_max: dict[str, Any] | None = None
    id_fields = config.get("identity_fields")
    has_identity = bool(id_fields) or bool(config.get("identity_section"))
    # Explicit False saxlanılır; yoxdursa identity + iki səhifə → stitch (page-1 OMR)
    stitch_flag = config.get("omr_two_page_stitched")
    if stitch_flag is None and two_page and has_identity:
        stitch_flag = True
    stitched_two_pages = bool(two_page and stitch_flag)
    mcq_y_shift_mm = ph_mm if stitched_two_pages else 0.0

    if two_page:
        gt_p2 = identity_zone_top_mm() + L_BASE["sep_v"]
        la2 = content_left_mm()
        blocks, _, _, bd_f, vg_f, hg_f, nc_f = prepare_mcq_grid_blocks(
            pw_mm, ph_mm, config, gt_p2, la2,
        )
        if stitched_two_pages:
            gt_p2_pre = identity_zone_top_mm() + L_BASE["sep_v"]
            la_pre = content_left_mm()
            bd_id, _, _, nc_id = resolve_mcq_spacing(
                ph_mm, cols, q_count, gt_p2_pre, config, pw_mm=pw_mm, left_mm=la_pre,
            )
            id_cfg_omr = config_with_identity_matched_to_mcq(dict(cfg_h), bd_id, nc_id > 0.0)
            id_fb, id_cols = build_identity_omr_field_blocks(id_cfg_omr)
            field_blocks = dict(id_fb)
            out_cols = list(id_cols)
            id_cfg_for_bubble_max = id_cfg_omr
    else:
        if layout_ff:
            mg = config.get("mcq_grid") or {}
            gt_a = freeform_mcq_grid_top_anchor_mm(mg, id_h, config)
            la = float(mg.get("left_mm", content_left_mm()))
        else:
            gt_a = identity_zone_top_mm() + id_h + L_BASE["sep_v"]
            la = content_left_mm()
        blocks, _, _, bd_f, vg_f, hg_f, nc_f = prepare_mcq_grid_blocks(
            pw_mm, ph_mm, config, gt_a, la,
            min_top_mm=first_page_mcq_min_top_mm(config, id_h),
        )
        id_cfg_omr = config_with_identity_matched_to_mcq(dict(cfg_h), bd_f, nc_f > 0.0)
        id_fb, id_cols = build_identity_omr_field_blocks(id_cfg_omr)
        field_blocks = dict(id_fb)
        out_cols = list(id_cols)
        id_cfg_for_bubble_max = id_cfg_omr

    bd_main = mm_to_px(bd_f)

    mcq_idx = 0
    for blk in blocks:
        if blk.get("layout") == "mcq_section_title":
            continue
        qs = blk.get("qs") or []
        if not qs:
            continue
        mcq_idx += 1
        labels = [f"q{q}" for q in qs]
        out_cols.extend(labels)
        bubble_vals = list("ABCDE"[:options])
        page_no = int(blk.get("page") or 2)
        y_shift = mcq_y_shift_mm if page_no != 1 else 0.0
        if blk.get("layout") == "mcq_tower_row":
            sp = float(blk["strip_pitch_mm"])
            opt_vg = float(blk.get("opt_vgap", vg_f))
            bd_blk = float(blk.get("bd", bd_f))
            ox_mm, oy_mm = _center_to_origin_tl(
                float(blk["first_bx_mm"]), float(blk["first_by_mm"]) + y_shift, bd_blk,
            )
            field_blocks[f"MCQ_{mcq_idx}"] = {
                "fieldType":   f"QTYPE_MCQ{options}",
                "direction":   "vertical",
                "fieldLabels": labels,
                "bubbleValues": bubble_vals,
                "origin":      [mm_to_px(ox_mm), mm_to_px(oy_mm)],
                "bubblesGap":  mm_to_px(opt_vg),
                "labelsGap":   mm_to_px(sp),
            }
        else:
            bd_blk = float(blk.get("_bd", bd_f))
            hg_blk = float(blk.get("_hg", hg_f))
            vg_blk = float(blk.get("_vg", vg_f))
            ox_mm, oy_mm = _center_to_origin_tl(
                blk["fbx"], float(blk["fby"]) + y_shift, bd_blk,
            )
            field_blocks[f"MCQ_{mcq_idx}"] = {
                "fieldType":   f"QTYPE_MCQ{options}",
                "fieldLabels": labels,
                "bubbleValues": bubble_vals,
                "origin":      [mm_to_px(ox_mm), mm_to_px(oy_mm)],
                "bubblesGap":  mm_to_px(hg_blk),
                "labelsGap":   mm_to_px(vg_blk),
            }

    bubble_d_px = bd_main
    if identity_enabled(cfg_h) and id_cfg_for_bubble_max is not None:
        im = identity_draw_metrics(id_cfg_for_bubble_max)
        bubble_d_px = max(bd_main, mm_to_px(im["digit_d"]), mm_to_px(im["letter_d"]))
    bubble_d_px = max(bubble_d_px, mm_to_px(GRID_IN_BUBBLE_D_MM))
    for _ob in resolve_open_blocks(config):
        if _ob["kind"] == "choice_group":
            bubble_d_px = max(bubble_d_px, mm_to_px(float(_ob.get("bubble_d_mm") or GRID_IN_BUBBLE_D_MM)))
    # OMR mərkəz = origin + bubbleDimensions/2 → bəndli sual origin-i ümumi ölçüyə görə hesablanır
    bubble_box_mm = bubble_d_px / PX_PER_MM
    open_panel = int(config["fold_panel"]) if config.get("fold_panel") is not None else None
    if stitched_two_pages:
        open_fb1, open_cols1 = build_open_omr_field_blocks(
            config,
            page_filter=1,
            y_shift_mm=0.0,
            panel_filter=open_panel,
            bubble_box_mm=bubble_box_mm,
        )
        open_fb2, open_cols2 = build_open_omr_field_blocks(
            config,
            page_filter=2,
            y_shift_mm=ph_mm,
            panel_filter=open_panel,
            bubble_box_mm=bubble_box_mm,
        )
        open_fb = {**open_fb1, **open_fb2}
        open_cols = list(open_cols1) + list(open_cols2)
    else:
        open_fb, open_cols = build_open_omr_field_blocks(
            config,
            panel_filter=open_panel,
            bubble_box_mm=bubble_box_mm,
        )
    field_blocks.update(open_fb)
    out_cols.extend(open_cols)


    ph_draw_mm = ph_mm * (2.0 if stitched_two_pages else 1.0)
    tpl: dict[str, Any] = {
        "pageDimensions": [mm_to_px(pw_mm), mm_to_px(ph_draw_mm)],
        "bubbleDimensions": [bubble_d_px, bubble_d_px],
        "emptyValue": "",
        "customLabels": {},
        "options": {"show_image_level": 0},
        "preProcessors": [{"name": "CropPage", "options": {"morphKernel": [10, 10]}}],
        "fieldBlocks": field_blocks,
        "outputColumns": out_cols,
        "bubbleValues": list("ABCDE"[:options]),
        "two_page_pdf": two_page,
        "omr_two_page_stitched": stitched_two_pages,
        "a4_duplex": is_a4_duplex(config),
        "open_blocks": resolve_open_blocks(config),
    }
    return tpl


def pdf_page_png(pdf_bytes: bytes, page_index: int = 0, max_side_px: int = 960) -> bytes:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        n = doc.page_count
        idx = min(max(0, page_index), max(0, n - 1))
        page = doc.load_page(idx)
        rect = page.rect
        scale = max_side_px / max(rect.width, rect.height)
        mat = fitz.Matrix(scale, scale)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        return pix.tobytes("png")
    finally:
        doc.close()


def pdf_first_page_png(pdf_bytes: bytes, max_side_px: int = 960) -> bytes:
    """Uyğunluq üçün — birinci səhifə."""
    return pdf_page_png(pdf_bytes, 0, max_side_px)
