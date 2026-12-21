"""Universal (stok) cavab kartı — nəşr, uyğunluq və imtahana bağlama."""

from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import NAMESPACE_URL, uuid4, uuid5

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import ensure_course_access, ensure_course_write
from app.models.entities import (
    AnswerSheetLayoutPreset,
    AnswerSheetStock,
    AnswerSheetStockVariant,
    AnswerSheetTemplate,
    Exam,
    Question,
    QuestionType,
    User,
    UserRole,
)
from app.services.layout_audit import audit_answer_sheet_layout, layout_publishability_issues
from app.services.layout_normalize import apply_layout_publish_guards
from app.services.open_question_layout import resolve_open_blocks
from app.services.pdf_generator import generate_answer_sheet_pdf, get_omr_template
from app.services.a3_fold_imposition import is_a3_duplex_fold
from app.services.dim_sheet_layout import is_a4_duplex


def _sheet_format_from_config(cfg: dict[str, Any]) -> str:
    if is_a3_duplex_fold(cfg):
        return "a3_duplex_fold"
    if is_a4_duplex(cfg):
        return "a4_duplex"
    return str(cfg.get("sheet_format") or "standard").strip().lower() or "standard"


def apply_exam_header_branding(
    cfg: dict[str, Any],
    grading_config: dict[str, Any] | None,
    *,
    exam_title: str | None = None,
) -> dict[str, Any]:
    """İmtahanın seçdiyi üst başlığı (magenta zolaq) kartda göstər.

    `grading_config.answer_card_title` — əsas mətn (yazılıbsa üstünlük verir).
    `grading_config.answer_card_subtitle` — əlavə sətir (istəyə bağlı).
    Boşdursa mövcud `cfg["title"]` saxlanır; o da yoxdursa «CAVAB KARTI».
    """
    out = dict(cfg)
    gc = grading_config if isinstance(grading_config, dict) else {}
    raw_title = str(gc.get("answer_card_title") or "").strip()
    if raw_title:
        out["title"] = raw_title[:72]
    elif not str(out.get("title") or "").strip():
        fallback = str(exam_title or "").strip()
        out["title"] = (fallback or "CAVAB KARTI")[:72]
    if "answer_card_subtitle" in gc:
        out["header_subtitle"] = str(gc.get("answer_card_subtitle") or "").strip()[:120]
    return out


def prepare_stock_template_config(base_cfg: dict[str, Any], max_question_count: int) -> dict[str, Any]:
    """Stok nəşri üçün generic konfiqurasiya — imtahan xüsusi məlumatları silinir."""
    cfg = apply_layout_publish_guards(dict(base_cfg), preserve_identity_positions=base_cfg.get("layout_mode") == "freeform")
    cfg["question_count"] = int(max_question_count)
    title = str(base_cfg.get("title") or "").strip()
    cfg["title"] = title if title else "CAVAB KARTI"
    cfg["header_subtitle"] = ""
    cfg["participant_label"] = ""
    cfg["participant_code"] = ""
    cfg.pop("sheet_code", None)
    cfg["stock_mode"] = True
    raw_sections = cfg.get("mcq_sections")
    if isinstance(raw_sections, list):
        cleaned: list[dict[str, Any]] = []
        for s in raw_sections:
            if not isinstance(s, dict):
                continue
            block = dict(s)
            if not str(block.get("title") or "").strip():
                block["title"] = ""
            cleaned.append(block)
        cfg["mcq_sections"] = cleaned
    return cfg


def _kind_meta_maps(runs: Any) -> tuple[dict[int, int], dict[int, int], dict[int, tuple[int, int]]]:
    """Sual nömrəsi → yazılı sətir, rəqəm sətiri, uyğunluq (bənd, variant)."""
    from app.services.open_question_layout import DEFAULT_ESSAY_LINES
    from app.services.subject_order import normalize_kind_runs

    essay: dict[int, int] = {}
    grid: dict[int, int] = {}
    choice: dict[int, tuple[int, int]] = {}
    for run in normalize_kind_runs(runs):
        lo, hi = int(run["from_q"]), int(run["to_q"])
        kind = str(run["qtype"])
        for n in range(lo, hi + 1):
            if kind == "essay":
                lines = max(1, min(40, int(run.get("lines") or DEFAULT_ESSAY_LINES)))
                if lines != DEFAULT_ESSAY_LINES:
                    essay[n] = lines
            elif kind == "grid_in":
                grid[n] = max(1, min(8, int(run.get("rows") or 1)))
            elif kind == "choice_group":
                choice[n] = (
                    max(1, min(12, int(run.get("parts") or 4))),
                    max(2, min(5, int(run.get("choices") or 2))),
                )
    return essay, grid, choice


def open_meta_differs(cfg: dict[str, Any], runs: Any) -> bool:
    """Sual tipi eyni qalsa belə sətir / bənd ölçüsü stok blokdan fərqlidirsə True."""
    from app.services.open_question_layout import essay_box_height_mm, resolve_open_blocks

    essay, grid, choice = _kind_meta_maps(runs)
    by_q = {int(b["question_number"]): b for b in resolve_open_blocks(cfg)}
    for n, lines in essay.items():
        block = by_q.get(n)
        if not block or block.get("kind") != "essay":
            continue
        if int(block.get("max_lines") or 0) != lines:
            return True
        if abs(float(block.get("box_h_mm") or 0) - essay_box_height_mm(lines)) > 0.6:
            return True
    for n, rows in grid.items():
        block = by_q.get(n)
        if not block or block.get("kind") != "grid_in":
            continue
        if int(block.get("rows") or 1) != rows:
            return True
    for n, (parts, choices_n) in choice.items():
        block = by_q.get(n)
        if not block or block.get("kind") != "choice_group":
            continue
        if int(block.get("answer_length") or 0) != parts or int(block.get("choices") or 0) != choices_n:
            return True
    return False


def _block_size_mm(block: dict[str, Any]) -> tuple[float, float]:
    from app.services.bank_question_options import grid_in_bubble_values
    from app.services.open_question_layout import choice_group_block_size_mm, grid_in_block_size_mm

    kind = str(block.get("kind") or "")
    if kind == "essay":
        return float(block.get("box_w_mm") or 55.0), float(block.get("box_h_mm") or 45.0)
    if kind == "choice_group":
        return choice_group_block_size_mm(
            {
                "answer_length": int(block.get("answer_length") or 4),
                "choices": int(block.get("choices") or 2),
                "cell_mm": block.get("cell_mm"),
            }
        )
    alphabet = str(block.get("alphabet") or "digits")
    return grid_in_block_size_mm(
        {
            "answer_length": int(block.get("answer_length") or 1),
            "rows": int(block.get("rows") or 1),
            "bubble_values": grid_in_bubble_values(alphabet if alphabet in ("digits", "digits_dot", "digits_letters_az") else "digits"),
        }
    )


def repack_open_blocks(cfg: dict[str, Any]) -> None:
    """Açıq bloklar böyüyəndə eyni səhifədə üst-üstə düşməsin — aşağı itələ, sığmasa növbəti üzə keçir."""
    blocks = [b for b in (cfg.get("open_blocks") or []) if isinstance(b, dict)]
    placed: list[tuple[int, float, float, float, float]] = []
    bottom = 272.0

    def hit_bottom(page: int, x: float, y: float, w: float, h: float) -> float | None:
        for p, px, py, pw, ph in placed:
            if p != page:
                continue
            if x < px + pw - 0.3 and x + w > px + 0.3 and y < py + ph - 0.3 and y + h > py + 0.3:
                return py + ph
        return None

    order = sorted(
        blocks,
        key=lambda b: (int(b.get("page") or 1), float(b.get("y_mm") or 0), float(b.get("x_mm") or 0)),
    )
    for block in order:
        w, h = _block_size_mm(block)
        page = max(1, int(block.get("page") or 1))
        x = float(block.get("x_mm") or 14.0)
        y = float(block.get("y_mm") or 16.0)
        if x < 210.0 and x + w > 205.0:
            x = 14.0
        elif x >= 210.0 and x + w > 408.0:
            x = 216.0
        for _ in range(40):
            nxt = hit_bottom(page, x, y, w, h)
            if nxt is None:
                break
            y = nxt + 2.0
        if y + h > bottom and page < 2:
            page = 2
            y = 16.0
            for _ in range(40):
                nxt = hit_bottom(page, x, y, w, h)
                if nxt is None:
                    break
                y = nxt + 2.0
        block["page"] = page
        block["x_mm"] = round(x, 2)
        block["y_mm"] = round(max(8.0, y), 2)
        placed.append((page, float(block["x_mm"]), float(block["y_mm"]), w, h))


def apply_open_meta(cfg: dict[str, Any], runs: Any) -> dict[str, Any]:
    """Stok mövqelərini saxla, sətir/bənd ölçüsünü kind_runs-a yaz və lazım olsa yerləşdir."""
    import copy

    from app.services.open_question_layout import essay_box_height_mm

    out = copy.deepcopy(cfg)
    essay, grid, choice = _kind_meta_maps(runs)
    changed = False
    for block in out.get("open_blocks") or []:
        if not isinstance(block, dict):
            continue
        try:
            qn = int(block.get("question_number") or 0)
        except (TypeError, ValueError):
            continue
        kind = str(block.get("kind") or "")
        if kind == "essay" and qn in essay:
            lines = essay[qn]
            height = essay_box_height_mm(lines)
            if int(block.get("max_lines") or 0) != lines or abs(float(block.get("box_h_mm") or 0) - height) > 0.6:
                block["max_lines"] = lines
                block["box_h_mm"] = height
                changed = True
        elif kind == "grid_in" and qn in grid:
            rows = grid[qn]
            if rows <= 1:
                if int(block.get("rows") or 1) != 1:
                    block.pop("rows", None)
                    changed = True
            elif int(block.get("rows") or 1) != rows or int(block.get("answer_length") or 1) != rows:
                block["rows"] = rows
                block["answer_length"] = rows
                changed = True
        elif kind == "choice_group" and qn in choice:
            parts, choices_n = choice[qn]
            if int(block.get("answer_length") or 0) != parts or int(block.get("choices") or 0) != choices_n:
                block["answer_length"] = parts
                block["choices"] = choices_n
                changed = True
    if changed:
        repack_open_blocks(out)
    return out


def stock_kinds_match_exam(stock_cfg: dict[str, Any], grading_config: dict[str, Any] | None) -> bool:
    """Stok kartın açıq/qapalı nömrələri imtahan kind_runs / booklet_sections ilə eynidirsə True."""
    from app.services.scan_scoring import question_types_from_grading_config

    types = question_types_from_grading_config(grading_config if isinstance(grading_config, dict) else {})
    if not types:
        return True
    opens_raw = {int(b["question_number"]): str(b["kind"]) for b in resolve_open_blocks(stock_cfg)}
    for n, kind in types.items():
        if kind in ("essay", "grid_in", "choice_group"):
            if opens_raw.get(n) != kind:
                return False
        elif n in opens_raw:
            return False
    return True


def adapt_stock_config_to_exam(
    stock_cfg: dict[str, Any],
    *,
    grading_config: dict[str, Any] | None,
    question_count: int,
) -> dict[str, Any]:
    """İmtahan sual tiplərinə görə kartı yenidən yerləşdirir (PanelFlow — üst-üstə düşmədən).

    Köhnə «1..N seed + exclude» yolu bütün MCQ bloklarını eyni left/top-a salırdı;
    simmetriya pozulurdu. İki üzlü kartlarda kataloq generatorundan istifadə olunur.
    """
    from app.services.scan_scoring import question_types_from_grading_config
    from app.services.subject_order import normalize_kind_runs
    from app.services.universal_stock_catalog import two_face_card_config

    qc = max(1, int(question_count or stock_cfg.get("question_count") or 1))
    gc = grading_config if isinstance(grading_config, dict) else {}
    types = question_types_from_grading_config(gc)
    if not types:
        cfg = {k: v for k, v in stock_cfg.items() if k not in ("omr_template", "header_logo_bytes", "_omr_template_stale")}
        cfg["question_count"] = qc
        return cfg

    paper = str(stock_cfg.get("paper_size") or "A4").strip()
    if paper in ("A3", "a3"):
        paper = "A3L"
    if paper not in ("A4", "A3L"):
        paper = "A3L" if bool(stock_cfg.get("two_page_layout")) else "A4"

    mcq = sorted(n for n, kind in types.items() if kind == "mcq")
    grids = sorted(n for n, kind in types.items() if kind == "grid_in")
    essays = sorted(n for n, kind in types.items() if kind == "essay")

    choice_specs: list[dict[str, int]] = []
    seen_cg: set[int] = set()
    for run in normalize_kind_runs(gc.get("kind_runs")):
        if str(run.get("qtype")) != "choice_group":
            continue
        parts = int(run.get("parts") or 4)
        choices = int(run.get("choices") or 2)
        for n in range(int(run["from_q"]), int(run["to_q"]) + 1):
            if types.get(n) != "choice_group":
                continue
            choice_specs.append({"q": n, "parts": parts, "choices": choices})
            seen_cg.add(n)
    for n, kind in types.items():
        if kind == "choice_group" and n not in seen_cg:
            choice_specs.append({"q": n, "parts": 4, "choices": 2})
    choice_specs.sort(key=lambda row: row["q"])

    # Esse: erkən nömrələr 1-ci üz, qalanlar 2-ci üz (kataloq 10–11 / 9-cu kimi).
    mid = max(30, qc // 2)
    essay_p1 = [n for n in essays if n <= mid]
    essay_p2 = [n for n in essays if n > mid]
    if not essay_p1 and essays:
        cut = max(1, (len(essays) + 2) // 3)
        essay_p1, essay_p2 = essays[:cut], essays[cut:]
    if not essay_p2 and len(essay_p1) > 6:
        cut = max(1, len(essay_p1) // 2)
        essay_p1, essay_p2 = essay_p1[:cut], essay_p1[cut:]

    alphabet = "digits"
    grid_len = 5
    for block in resolve_open_blocks(stock_cfg):
        if block.get("kind") != "grid_in":
            continue
        if block.get("alphabet"):
            alphabet = str(block["alphabet"])
        try:
            grid_len = max(1, min(12, int(block.get("answer_length") or grid_len)))
        except (TypeError, ValueError):
            pass
        break

    # Blok kartında kodlar 1-ci üzdə olur — stokda page=1 grid varsa eyni qayda.
    grid_p1: list[int] = []
    grid_p2 = list(grids)
    stock_grid_p1 = {
        int(b["question_number"])
        for b in resolve_open_blocks(stock_cfg)
        if b.get("kind") == "grid_in" and int(b.get("page") or 1) == 1
    }
    if stock_grid_p1 and grids:
        grid_p1 = [n for n in grids if n <= max(stock_grid_p1)]
        grid_p2 = [n for n in grids if n not in grid_p1]

    essay_lines: dict[int, int] = {}
    for run in normalize_kind_runs(gc.get("kind_runs")):
        if str(run.get("qtype")) != "essay":
            continue
        try:
            lines = max(1, min(40, int(run.get("lines") or 9)))
        except (TypeError, ValueError):
            lines = 9
        for n in range(int(run["from_q"]), int(run["to_q"]) + 1):
            essay_lines[n] = lines

    rebuilt = two_face_card_config(
        paper=paper,
        question_count=qc,
        mcq=mcq,
        grid_in=grid_p2,
        grid_p1=grid_p1,
        essay_p1=essay_p1,
        essay_p2=essay_p2,
        choice_group=choice_specs,
        cols_p1=3 if len(essay_p1) >= 5 else (2 if len(essay_p1) >= 2 else 1),
        cols_p2=4 if len(essay_p2) >= 6 else (3 if len(essay_p2) >= 3 else 2),
        grid_len=grid_len,
        grid_alphabet=alphabet,
        essay_lines=essay_lines or None,
    )
    # Stokdan bubble ölçülərini qoru (profil eyni qalsın).
    for key in (
        "mcq_bubble_d_mm",
        "mcq_vgap_mm",
        "mcq_hgap_mm",
        "mcq_tower_opt_min_clear_mm",
        "identity_letter_d_mm",
        "identity_letter_hgap_mm",
        "identity_letter_vgap_mm",
        "identity_digit_d_mm",
        "identity_digit_vgap_mm",
    ):
        if key in stock_cfg:
            rebuilt[key] = stock_cfg[key]
    rebuilt.pop("omr_template", None)
    for key in ("identity_fields", "info_boxes", "title"):
        if stock_cfg.get(key):
            rebuilt[key] = stock_cfg[key]
    _, grid_rows, _ = _kind_meta_maps(gc.get("kind_runs"))
    grew = False
    for block in rebuilt.get("open_blocks") or []:
        if not isinstance(block, dict) or str(block.get("kind")) != "grid_in":
            continue
        try:
            qn = int(block.get("question_number") or 0)
        except (TypeError, ValueError):
            continue
        rows = grid_rows.get(qn, 1)
        if rows > 1:
            block["rows"] = rows
            block["answer_length"] = rows
            grew = True
    if grew:
        repack_open_blocks(rebuilt)
    return rebuilt


def trim_stock_config_for_exam(stock_cfg: dict[str, Any], slots: dict[int, str]) -> dict[str, Any] | None:
    """Stok kartın çapını imtahana uyğunlaşdırır: yalnız imtahandakı sual nömrələri çəkilir.

    Mövqelər toxunulmaz qalır (skan şablonu eyni) — istifadə olunmayan balon zolaqları və açıq zonalar
    çapda göstərilmir. Kart strukturlu deyilsə (mcq_sections yoxdur) və ya imtahanda qapalı sual yoxdursa None.
    """
    secs = stock_cfg.get("mcq_sections")
    if not isinstance(secs, list) or not secs or not slots:
        return None
    mcq_nums = {q for q, k in slots.items() if k == "mcq"}
    if not mcq_nums:
        return None

    from app.services.dim_sheet_layout import page_dimensions_mm, resolve_mcq_spacing

    cfg = {k: v for k, v in stock_cfg.items() if k not in ("omr_template", "header_logo_bytes")}
    pw, ph = page_dimensions_mm(cfg)
    bd, _vg, hg, nc = resolve_mcq_spacing(ph, 1, 20, 40.0, cfg, pw_mm=pw, left_mm=14.0)
    strip = max(nc, bd) + hg

    trimmed: list[dict[str, Any]] = []
    for s in secs:
        try:
            a, b = int(s["from_q"]), int(s["to_q"])
            left = float(s["left_mm"])
        except (KeyError, TypeError, ValueError):
            return None

        def _emit(x: int, y: int) -> None:
            sec = dict(s)
            sec["from_q"], sec["to_q"] = x, y
            sec["left_mm"] = round(left + (x - a) * strip, 2)
            trimmed.append(sec)

        run: int | None = None
        for q in range(a, b + 1):
            if q in mcq_nums:
                if run is None:
                    run = q
            elif run is not None:
                _emit(run, q - 1)
                run = None
        if run is not None:
            _emit(run, b)
    if not trimmed:
        return None
    cfg["mcq_sections"] = trimmed
    cfg["open_blocks"] = [
        b for b in (stock_cfg.get("open_blocks") or [])
        if isinstance(b, dict)
        and slots.get(int(b.get("question_number", 0)))
        == ("grid_in" if b.get("kind") == "choice_group" else b.get("kind"))
    ]
    return cfg


async def exam_needs_open_zones(db: AsyncSession, exam_id: int) -> bool:
    """Essay və ya grid-in sualları stokda açıq zona tələb edir."""
    row = await db.scalar(
        select(Question.id).where(
            Question.exam_id == exam_id,
            Question.qtype.in_((QuestionType.ESSAY, QuestionType.GRID_IN)),
        ).limit(1)
    )
    return row is not None


def stock_has_open_zones(stock_cfg: dict[str, Any]) -> bool:
    return bool(resolve_open_blocks(stock_cfg))


def _slot_kind(qtype: Any) -> str:
    if qtype == QuestionType.ESSAY:
        return "essay"
    if qtype == QuestionType.GRID_IN:
        return "grid_in"
    return "mcq"


async def exam_question_slots(db: AsyncSession, exam_id: int) -> dict[int, str]:
    """İmtahan sualları: nömrə (order_index) → 'mcq' | 'essay' | 'grid_in'."""
    rows = (await db.execute(select(Question.order_index, Question.qtype).where(Question.exam_id == exam_id))).all()
    return {int(oi): _slot_kind(qt) for oi, qt in rows}


def exam_question_slots_sync(db: Any, exam_id: int) -> dict[int, str]:
    rows = db.execute(select(Question.order_index, Question.qtype).where(Question.exam_id == exam_id)).all()
    return {int(oi): _slot_kind(qt) for oi, qt in rows}


def stock_slot_mismatch(stock_cfg: dict[str, Any], slots: dict[int, str]) -> str | None:
    """Kartın struktur nömrələri (MCQ bölmələri + açıq zonalar) imtahanın sual növləri ilə üst-üstə düşməlidir.

    Strukturlu kartlarda (buraxılış, monitorinq, test+esse) açıq sualın nömrəsi kartdakı zonanın nömrəsi ilə,
    qapalı sualın nömrəsi isə kartdakı balon sütunu ilə eyni olmalıdır.
    """
    if not slots:
        return None
    # Bəndli sual (choice_group) imtahanda grid_in sual kimi qeyd olunur (cavab: «ABBA»)
    opens = {
        int(b["question_number"]): ("grid_in" if b["kind"] == "choice_group" else b["kind"])
        for b in resolve_open_blocks(stock_cfg)
    }
    secs = stock_cfg.get("mcq_sections")
    mcq_nums: set[int] | None = None
    if isinstance(secs, list) and secs:
        mcq_nums = set()
        for s in secs:
            try:
                mcq_nums.update(range(int(s["from_q"]), int(s["to_q"]) + 1))
            except (KeyError, TypeError, ValueError):
                continue
    label = {"essay": "esse", "grid_in": "rəqəm-cavab (açıq)"}
    for qn in sorted(slots):
        kind = slots[qn]
        if kind in ("essay", "grid_in"):
            if opens.get(qn) != kind:
                where = ", ".join(str(n) for n in sorted(opens)) or "yoxdur"
                return (
                    f"Sual {qn} {label[kind]} tipindədir, kartda {qn}-ci sual üçün belə zona yoxdur "
                    f"(kartın açıq sualları: {where})"
                )
        elif mcq_nums is not None and qn not in mcq_nums:
            return f"Sual {qn} qapalıdır, kartda {qn}-ci sual üçün variant balonları yoxdur (bu nömrə açıq zonaya ayrılıb)"
    return None


def stock_incompat_reason(
    exam: Exam,
    stock: AnswerSheetStock,
    *,
    needs_open_zones: bool,
    slots: dict[int, str] | None = None,
    cfg: dict[str, Any] | None = None,
) -> str | None:
    """Sinxron uyğunluq yoxlaması (kurs istisna). Uyğundursa None.

    Universal kart qaydası: kartın tutumu imtahandan böyük/bərabər, variant sayı isə
    imtahandan çox/bərabər olmalıdır — A–E kart A–D imtahana yarayır (E xanası işlənmir).
    """
    if not stock.is_active:
        return "Seçilmiş stok kart qeyri-aktivdir"
    if not stock.pdf_path:
        return "Stok kart PDF-i nəşr olunmayıb"
    qc = int(exam.question_count or 0)
    if qc < 1:
        return "İmtahan üçün sual sayı təyin edilməyib"
    if qc > int(stock.max_question_count):
        return (
            f"İmtahan {qc} suallıdır; kart maksimum {stock.max_question_count} sual dəstəkləyir. "
            "Daha tutumlu kart seçin."
        )
    eo, so = int(exam.options_per_question), int(stock.options_per_question)
    if eo > so:
        return (
            f"İmtahan {eo} variantlıdır (A–{chr(64 + eo)}), kartda yalnız {so} variant var (A–{chr(64 + so)}). "
            "Daha çox variantlı kart seçin."
        )
    stock_cfg = dict(cfg if cfg is not None else stock.template_config or {})
    if needs_open_zones and not stock_has_open_zones(stock_cfg):
        return "İmtahanda açıq sual (essay/grid-in) var; kartda açıq cavab sahəsi yoxdur"
    if slots:
        return stock_slot_mismatch(stock_cfg, slots)
    return None


async def validate_exam_stock_compatibility(
    db: AsyncSession,
    *,
    exam: Exam,
    stock: AnswerSheetStock,
) -> None:
    """İmtahanın stok kartla uyğunluğunu yoxlayır."""
    needs_open = await exam_needs_open_zones(db, exam.id) if stock.is_active and stock.pdf_path else False
    slots = await exam_question_slots(db, exam.id) if stock.is_active and stock.pdf_path else None
    reason = stock_incompat_reason(exam, stock, needs_open_zones=needs_open, slots=slots)
    if reason:
        raise HTTPException(status_code=400, detail=reason)

    if exam.course_id is None:
        if stock.course_id is not None:
            raise HTTPException(
                status_code=400,
                detail="Ümumi imtahan üçün yalnız ümumi (qlobal) stok kart seçilə bilər",
            )
    else:
        if stock.course_id is not None and stock.course_id != exam.course_id:
            raise HTTPException(status_code=400, detail="Stok kart bu imtahanın kursuna uyğun deyil")


async def ensure_stock_readable(stock: AnswerSheetStock, user: User, db: AsyncSession) -> None:
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        raise HTTPException(status_code=403, detail="Bu əməliyyat üçün menecer və ya administrator lazımdır")
    if stock.course_id is None:
        return
    await ensure_course_access(stock.course_id, user, db)


async def ensure_stock_writable(
    *,
    course_id: int | None,
    user: User,
    db: AsyncSession,
) -> None:
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        raise HTTPException(status_code=403, detail="Bu əməliyyat üçün menecer və ya administrator lazımdır")
    if course_id is None:
        if user.role != UserRole.ADMIN:
            raise HTTPException(status_code=403, detail="Ümumi stok kart yalnız administrator yarada bilər")
        return
    await ensure_course_write(course_id, user, db)
    from app.services.course_caps import assert_course_can_design

    await assert_course_can_design(db, course_id, user)


async def count_exams_using_stock(db: AsyncSession, stock_id: int) -> int:
    return int(
        await db.scalar(select(func.count()).select_from(Exam).where(Exam.stock_sheet_id == stock_id)) or 0
    )


async def exam_has_confirmed_custom_sheet(db: AsyncSession, exam_id: int) -> bool:
    n = await db.scalar(
        select(func.count())
        .select_from(AnswerSheetTemplate)
        .where(
            AnswerSheetTemplate.exam_id == exam_id,
            AnswerSheetTemplate.is_draft.is_(False),
            AnswerSheetTemplate.pdf_path.is_not(None),
        )
    )
    return int(n or 0) > 0


async def validate_exam_stock_assignment(
    db: AsyncSession,
    *,
    exam: Exam,
    stock_id: int | None,
) -> None:
    """İmtahana stok bağlanarkən uyğunluq və qarışıqlıq yoxlaması."""
    if stock_id is None:
        return
    stock = await db.get(AnswerSheetStock, stock_id)
    if stock is None:
        raise HTTPException(status_code=400, detail="Stok cavab kartı tapılmadı")
    await validate_exam_stock_compatibility(db, exam=exam, stock=stock)
    if await exam_has_confirmed_custom_sheet(db, exam.id):
        raise HTTPException(
            status_code=400,
            detail=(
                "Bu imtahanda artıq xüsusi (imtahana aid) cavab kartı PDF-i var. "
                "Stok kart istifadə etmək üçün əvvəlcə xüsusi kartı silin və ya stok rejiminə keçin."
            ),
        )


async def publish_answer_sheet_stock(
    *,
    db: AsyncSession,
    user: User,
    name: str,
    description: str | None,
    course_id: int | None,
    layout_preset_id: int | None,
    template_config: dict[str, Any] | None,
    max_question_count: int,
) -> AnswerSheetStock:
    """Preset və ya inline konfiqdən stok kart nəşr edir."""
    await ensure_stock_writable(course_id=course_id, user=user, db=db)

    base: dict[str, Any] = {}
    if layout_preset_id is not None:
        preset = await db.get(AnswerSheetLayoutPreset, layout_preset_id)
        if preset is None:
            raise HTTPException(status_code=404, detail="Cavab kartı şablonu tapılmadı")
        if not preset.is_active:
            raise HTTPException(status_code=400, detail="Şablon qeyri-aktivdir")
        if course_id is None and preset.course_id is not None:
            raise HTTPException(status_code=400, detail="Ümumi stok üçün yalnız ümumi şablon istifadə edin")
        if course_id is not None and preset.course_id is not None and preset.course_id != course_id:
            raise HTTPException(status_code=400, detail="Şablon seçilmiş kursa uyğun deyil")
        base = dict(preset.template_config or {})
    if template_config:
        base.update(dict(template_config))

    if max_question_count < 1 or max_question_count > 200:
        raise HTTPException(status_code=400, detail="max_question_count 1–200 aralığında olmalıdır")

    cfg = prepare_stock_template_config(base, max_question_count)
    options = int(cfg.get("options_per_question") or 5)
    cols = int(cfg.get("columns_count") or 2)
    paper = str(cfg.get("paper_size") or "A4")
    sheet_fmt = _sheet_format_from_config(cfg)

    audit = audit_answer_sheet_layout(cfg)
    issues = layout_publishability_issues(audit)
    if issues:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "LAYOUT_NOT_PUBLISHABLE",
                "message": "Layout yoxlamasından keçmədiyi üçün stok kart nəşr olunmadı",
                "layout_warnings": issues,
            },
        )

    stock_uuid = str(uuid4())
    cfg_with_omr = dict(cfg)
    cfg_with_omr["omr_template"] = get_omr_template(cfg)

    pdf_bytes, _ = generate_answer_sheet_pdf(cfg, exam_id=0, sheet_uuid=stock_uuid, stock_mode=True)

    from app.config import get_settings
    from app.services.storage import StorageService

    settings = get_settings()
    storage = StorageService()
    pdf_path = f"stocks/{stock_uuid}.pdf"
    storage.upload_bytes(settings.minio_bucket_sheets, pdf_path, pdf_bytes, "application/pdf")

    row = AnswerSheetStock(
        stock_uuid=stock_uuid,
        name=name.strip(),
        description=description,
        course_id=course_id,
        layout_preset_id=layout_preset_id,
        template_config=cfg_with_omr,
        pdf_path=pdf_path,
        max_question_count=max_question_count,
        options_per_question=options,
        columns_count=cols,
        paper_size=paper,
        sheet_format=sheet_fmt,
        is_active=True,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def get_active_stock_for_exam(db: AsyncSession, exam: Exam) -> AnswerSheetStock | None:
    sid = getattr(exam, "stock_sheet_id", None)
    if not sid:
        return None
    stock = await db.get(AnswerSheetStock, sid)
    if stock is None or not stock.is_active or not stock.pdf_path:
        return None
    return stock


async def ensure_stock_variant(
    db: AsyncSession, stock: AnswerSheetStock, cfg: dict[str, Any]
) -> tuple[str, dict[str, Any]]:
    """Uyğunlaşdırılmış kartın şablonunu saxlayır; eyni forma həmişə eyni variant_uuid alır.

    Qaytarır: (QR-a yazılacaq uuid, omr_template-i yenilənmiş konfiq).
    """
    body = {k: v for k, v in cfg.items() if k != "omr_template"}
    body["omr_template"] = get_omr_template(body)
    digest = hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()
    vid = str(uuid5(NAMESPACE_URL, f"stock-variant:{stock.stock_uuid}:{digest}"))
    hit = await db.scalar(select(AnswerSheetStockVariant.id).where(AnswerSheetStockVariant.variant_uuid == vid))
    if hit is None:
        try:
            async with db.begin_nested():
                db.add(AnswerSheetStockVariant(stock_id=stock.id, variant_uuid=vid, template_config=body))
            await db.commit()
        except IntegrityError:
            pass
    return vid, body
