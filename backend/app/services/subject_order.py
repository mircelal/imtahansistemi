"""Fənn bloklarının sırası — sual nömrələri, kitabça bölmələri və kart eyni xəritə ilə gedir.

Sıra dəyişəndə hər fənnin öz sual sayı və daxili növü (qapalı / kod / yazılı) qalır,
nömrələr 1-dən yenidən yığılır. Cavab açarı, sual, skan və kart şablonu həmin xəritəni izləyir.
"""

from __future__ import annotations

import copy
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    AnswerKey,
    AnswerSheetTemplate,
    EssayGrade,
    ManualCorrection,
    Question,
    QuestionType,
    ScanResult,
    ScanSession,
)

_Q_KEY = re.compile(r"^([Qq])(\d+)$")


def _blocks(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    for row in raw:
        if not isinstance(row, dict):
            continue
        code = str(row.get("subject_code") or "").strip()
        try:
            fq = int(row["from_q"])
            tq = int(row["to_q"])
        except (KeyError, TypeError, ValueError):
            continue
        if not code or fq < 1 or tq < fq:
            continue
        item = {
            "subject_code": code,
            "from_q": fq,
            "to_q": tq,
        }
        if row.get("columns_count") is not None:
            item["columns_count"] = row["columns_count"]
        out.append(item)
    out.sort(key=lambda b: (int(b["from_q"]), int(b["to_q"]), b["subject_code"]))
    return out


def questions_by_subject(blocks: list[dict[str, Any]]) -> dict[str, list[int]]:
    grouped: dict[str, list[int]] = {}
    for block in _blocks(blocks):
        grouped.setdefault(block["subject_code"], []).extend(
            range(int(block["from_q"]), int(block["to_q"]) + 1)
        )
    return grouped


def subject_codes_in_order(blocks: list[dict[str, Any]]) -> list[str]:
    seen: list[str] = []
    for block in _blocks(blocks):
        code = block["subject_code"]
        if code not in seen:
            seen.append(code)
    return seen


def question_remap(old_blocks: list[dict[str, Any]], new_blocks: list[dict[str, Any]]) -> dict[int, int]:
    """Hər fənnin suallarını köhnə nömrə sırası ilə yeni aralığa bağlayır."""
    old_q = questions_by_subject(old_blocks)
    new_q = questions_by_subject(new_blocks)
    mapping: dict[int, int] = {}
    for code, old_nums in old_q.items():
        new_nums = new_q.get(code) or []
        if len(old_nums) != len(new_nums):
            return {}
        for src, dst in zip(old_nums, new_nums, strict=True):
            mapping[int(src)] = int(dst)
    if not mapping or all(src == dst for src, dst in mapping.items()):
        return {}
    if len(set(mapping.values())) != len(mapping):
        return {}
    return mapping


def pack_blocks_for_codes(blocks: list[dict[str, Any]], codes: list[str]) -> list[dict[str, Any]]:
    """Fənn qruplarını verilən sırada saxlayıb 1-dən boşluqsuz nömrələyir."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for block in _blocks(blocks):
        grouped.setdefault(block["subject_code"], []).append(dict(block))
    ordered: list[str] = []
    for code in codes:
        text = str(code or "").strip()
        if text and text in grouped and text not in ordered:
            ordered.append(text)
    for code in grouped:
        if code not in ordered:
            ordered.append(code)
    cursor = 1
    packed: list[dict[str, Any]] = []
    for code in ordered:
        for block in grouped[code]:
            length = int(block["to_q"]) - int(block["from_q"]) + 1
            row = {
                "subject_code": code,
                "from_q": cursor,
                "to_q": cursor + length - 1,
            }
            if block.get("columns_count") is not None:
                row["columns_count"] = block["columns_count"]
            packed.append(row)
            cursor += length
    return packed


def _remap_ranges(rows: list[dict[str, Any]], mapping: dict[int, int]) -> list[dict[str, Any]]:
    remapped: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        try:
            lo = int(row["from_q"])
            hi = int(row["to_q"])
        except (KeyError, TypeError, ValueError):
            remapped.append(dict(row))
            continue
        nums = sorted({mapping.get(n, n) for n in range(lo, hi + 1)})
        if not nums:
            continue
        start = prev = nums[0]
        spans: list[tuple[int, int]] = []
        for n in nums[1:]:
            if n == prev + 1:
                prev = n
                continue
            spans.append((start, prev))
            start = prev = n
        spans.append((start, prev))
        for a, b in spans:
            item = dict(row)
            item["from_q"] = a
            item["to_q"] = b
            item.pop("top_mm", None)
            item.pop("left_mm", None)
            remapped.append(item)
    remapped.sort(key=lambda r: (int(r.get("from_q", 0)), int(r.get("to_q", 0))))
    return remapped


def _sync_subject_priority(gc: dict[str, Any], blocks: list[dict[str, Any]]) -> None:
    order = subject_codes_in_order(blocks)
    rank = {code: i + 1 for i, code in enumerate(order)}
    subjects = gc.get("subjects")
    if not isinstance(subjects, list):
        return
    for row in subjects:
        if not isinstance(row, dict):
            continue
        code = str(row.get("code") or "").strip()
        if code in rank:
            row["priority"] = rank[code]
    subjects.sort(key=lambda row: rank.get(str((row or {}).get("code") or "").strip(), 10_000))


def realign_grading_blocks(
    old: dict[str, Any] | None,
    merged: dict[str, Any],
) -> tuple[dict[str, Any], dict[int, int]]:
    """Yeni sual bloklarını köhnə fənn tərkibi ilə nömrə xəritəsinə çevirir."""
    out = copy.deepcopy(merged)
    old_blocks = _blocks((old or {}).get("question_blocks"))
    new_blocks = _blocks(out.get("question_blocks"))
    if not old_blocks or not new_blocks:
        return out, {}
    mapping = question_remap(old_blocks, new_blocks)
    if not mapping:
        return out, {}

    origin = out.get("subject_order_origin_blocks")
    if not isinstance(origin, list) or not _blocks(origin):
        out["subject_order_origin_blocks"] = copy.deepcopy(old_blocks)
        origin_blocks = old_blocks
    else:
        origin_blocks = _blocks(origin)

    sections = out.get("booklet_sections")
    if isinstance(sections, list) and sections:
        out["booklet_sections"] = _remap_ranges(sections, mapping)
    runs = out.get("kind_runs")
    if isinstance(runs, list) and runs:
        out["kind_runs"] = _remap_kind_runs(runs, mapping)

    out["question_blocks"] = new_blocks
    _sync_subject_priority(out, new_blocks)
    out["subject_order_custom"] = subject_codes_in_order(new_blocks) != subject_codes_in_order(origin_blocks)
    if not out["subject_order_custom"]:
        out.pop("subject_order_origin_blocks", None)
    return out, mapping


def apply_subject_order(grading_config: dict[str, Any] | None, codes: list[str]) -> dict[str, Any]:
    """Yaratma zamanı fənn kodlarının sırasını sual aralıqlarına tətbiq edir."""
    gc = copy.deepcopy(grading_config) if isinstance(grading_config, dict) else {}
    wanted = [str(c).strip() for c in codes if str(c).strip()]
    current = _blocks(gc.get("question_blocks"))
    if not wanted or not current:
        return gc
    if wanted == subject_codes_in_order(current):
        return gc
    packed = pack_blocks_for_codes(current, wanted)
    aligned, _mapping = realign_grading_blocks(gc, {**gc, "question_blocks": packed})
    return aligned


def apply_create_subjects(
    grading_config: dict[str, Any] | None,
    subjects_in: list[dict[str, Any]],
    question_count: int,
) -> dict[str, Any]:
    """Yaratma axınında fənn əlavə/ad/sıra dəyişikliyini grading_config-ə yazır."""
    gc = copy.deepcopy(grading_config) if isinstance(grading_config, dict) else {}
    qc = max(1, int(question_count or 0))
    prev_by_code: dict[str, dict[str, Any]] = {}
    for raw in gc.get("subjects") or []:
        if isinstance(raw, dict):
            code = str(raw.get("code") or "").strip()
            if code:
                prev_by_code[code] = dict(raw)

    cleaned: list[dict[str, Any]] = []
    for i, raw in enumerate(subjects_in):
        if not isinstance(raw, dict):
            continue
        code = str(raw.get("code") or "").strip()
        title = str(raw.get("title") or code).strip() or code
        if not code:
            continue
        try:
            fq = int(raw["from_q"]) if raw.get("from_q") is not None else 0
            tq = int(raw["to_q"]) if raw.get("to_q") is not None else 0
        except (TypeError, ValueError):
            fq, tq = 0, 0
        if fq < 1 or tq < fq:
            # aralıq verilməyibsə sonradan bərabər bölünəcək
            fq, tq = 0, 0
        cleaned.append(
            {
                "code": code,
                "title": title,
                "from_q": fq,
                "to_q": tq,
                "weight": float(raw.get("weight") or prev_by_code.get(code, {}).get("weight") or 1),
                "priority": int(raw.get("priority") if raw.get("priority") is not None else i + 1),
                "is_extra": bool(raw.get("is_extra")),
            }
        )

    if not cleaned:
        return gc

    # Aralıqlar boşdursa sual sayını bərabər böl
    if any(row["from_q"] < 1 for row in cleaned):
        n = len(cleaned)
        base, rem = divmod(qc, n)
        cursor = 1
        for i, row in enumerate(cleaned):
            size = base + (1 if i < rem else 0)
            size = max(1, size)
            row["from_q"] = cursor
            row["to_q"] = cursor + size - 1
            cursor = row["to_q"] + 1
        # artıq/qalıq varsa son fənnə yapışdır
        if cleaned[-1]["to_q"] != qc:
            cleaned[-1]["to_q"] = qc

    subjects_out: list[dict[str, Any]] = []
    blocks_out: list[dict[str, Any]] = []
    extras: list[str] = []
    for i, row in enumerate(cleaned):
        code = row["code"]
        prev = prev_by_code.get(code) or {}
        item: dict[str, Any] = {
            "code": code,
            "title": row["title"],
            "weight": row["weight"],
            "priority": int(row["priority"] or i + 1),
            "formula": str(prev.get("formula") or "weighted_linear"),
            "from_q": int(row["from_q"]),
            "to_q": int(row["to_q"]),
        }
        if isinstance(prev.get("formula_params"), dict):
            item["formula_params"] = dict(prev["formula_params"])
        if row["is_extra"] or prev.get("is_extra"):
            item["is_extra"] = True
            extras.append(code)
        subjects_out.append(item)
        blocks_out.append(
            {
                "subject_code": code,
                "from_q": int(row["from_q"]),
                "to_q": int(row["to_q"]),
            }
        )

    gc["subjects"] = subjects_out
    gc["question_blocks"] = blocks_out
    if extras:
        gc["extra_subject_codes"] = extras
    elif "extra_subject_codes" in gc:
        gc["extra_subject_codes"] = [
            c for c in (gc.get("extra_subject_codes") or []) if c in {s["code"] for s in subjects_out}
        ]
    gc["subject_order_custom"] = True
    return gc


_KIND_OK = {"mcq", "tf", "grid_in", "essay", "choice_group"}
_KIND_LABEL_AZ = {
    "mcq": "qapalı",
    "tf": "doğru/yanlış",
    "choice_group": "uyğunluq",
    "grid_in": "rəqəm",
    "essay": "yazılı",
}


def normalize_kind_runs(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    for row in raw:
        if not isinstance(row, dict):
            continue
        kind = str(row.get("qtype") or "mcq").strip().lower().replace("-", "_")
        if kind not in _KIND_OK:
            raise ValueError(f"Naməlum sual tipi: {kind}")
        try:
            lo = int(row["from_q"])
            hi = int(row["to_q"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Sual tipi aralığında from_q və to_q olmalıdır") from exc
        if lo < 1 or hi < lo:
            raise ValueError(f"Sual tipi aralığı yanlışdır: {lo}–{hi}")
        item: dict[str, Any] = {"from_q": lo, "to_q": hi, "qtype": kind}
        if kind == "choice_group":
            try:
                parts = int(row.get("parts") or 4)
            except (TypeError, ValueError):
                parts = 4
            try:
                choices = int(row.get("choices") or 2)
            except (TypeError, ValueError):
                choices = 2
            item["parts"] = max(1, min(12, parts))
            item["choices"] = max(2, min(5, choices))
        if kind == "essay":
            try:
                lines = int(row.get("lines") or row.get("max_lines") or 9)
            except (TypeError, ValueError):
                lines = 9
            item["lines"] = max(1, min(40, lines))
        if kind == "grid_in":
            try:
                rows = int(row.get("rows") or 1)
            except (TypeError, ValueError):
                rows = 1
            item["rows"] = max(1, min(8, rows))
        _copy_scoring_flags(row, item)
        out.append(item)
    out.sort(key=lambda r: (int(r["from_q"]), int(r["to_q"])))
    return out


def _copy_scoring_flags(src: dict[str, Any], dst: dict[str, Any]) -> None:
    """Esse şkalası (scale) və d/y qismən balı (partial) sual nömrəsi ilə birlikdə daşınır."""
    kind = str(dst.get("qtype") or "")
    if kind == "mcq" and src.get("multi"):
        dst["multi"] = True
    if kind == "choice_group" and str(src.get("partial") or "") == "dy":
        dst["partial"] = "dy"
    if kind == "essay":
        try:
            scale = int(src.get("scale") or 0)
        except (TypeError, ValueError):
            scale = 0
        if 1 <= scale <= 10:
            dst["scale"] = scale


def _remap_kind_runs(runs: list[Any], mapping: dict[int, int]) -> list[dict[str, Any]]:
    by_q: dict[int, dict[str, Any]] = {}
    for row in runs:
        if not isinstance(row, dict):
            continue
        kind = str(row.get("qtype") or "mcq").strip().lower()
        try:
            lo = int(row["from_q"])
            hi = int(row["to_q"])
        except (KeyError, TypeError, ValueError):
            continue
        cell: dict[str, Any] = {"qtype": kind}
        if kind == "choice_group":
            cell["parts"] = int(row.get("parts") or 4)
            cell["choices"] = int(row.get("choices") or 2)
        if kind == "essay":
            try:
                cell["lines"] = max(1, min(40, int(row.get("lines") or row.get("max_lines") or 9)))
            except (TypeError, ValueError):
                cell["lines"] = 9
        if kind == "grid_in":
            try:
                cell["rows"] = max(1, min(8, int(row.get("rows") or 1)))
            except (TypeError, ValueError):
                cell["rows"] = 1
        _copy_scoring_flags(row, cell)
        for n in range(lo, hi + 1):
            by_q[int(mapping.get(n, n))] = cell
    return _collapse_kind_map(by_q)


def _collapse_kind_map(by_q: dict[int, Any]) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    for n in sorted(by_q):
        cell = by_q[n]
        if isinstance(cell, str):
            cell = {"qtype": cell}
        kind = str(cell.get("qtype") or "mcq")
        last = runs[-1] if runs else None
        same = (
            last
            and last["qtype"] == kind
            and int(last["to_q"]) + 1 == n
            and (
                kind != "choice_group"
                or (
                    int(last.get("parts") or 4) == int(cell.get("parts") or 4)
                    and int(last.get("choices") or 2) == int(cell.get("choices") or 2)
                )
            )
            and (
                kind != "essay"
                or int(last.get("lines") or 9) == int(cell.get("lines") or 9)
            )
            and (
                kind != "grid_in"
                or int(last.get("rows") or 1) == int(cell.get("rows") or 1)
            )
            and last.get("partial") == cell.get("partial")
            and last.get("scale") == cell.get("scale")
            and last.get("multi") == cell.get("multi")
        )
        if same and last:
            last["to_q"] = n
            continue
        item: dict[str, Any] = {"from_q": n, "to_q": n, "qtype": kind}
        if kind == "choice_group":
            item["parts"] = int(cell.get("parts") or 4)
            item["choices"] = int(cell.get("choices") or 2)
        if kind == "essay":
            item["lines"] = int(cell.get("lines") or 9)
        if kind == "grid_in":
            item["rows"] = int(cell.get("rows") or 1)
        _copy_scoring_flags(cell, item)
        runs.append(item)
    return runs


def rebuild_booklet_sections(
    blocks: list[dict[str, Any]],
    subjects: Any,
    runs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    titles: dict[str, str] = {}
    if isinstance(subjects, list):
        for row in subjects:
            if not isinstance(row, dict):
                continue
            code = str(row.get("code") or "").strip()
            if code:
                titles[code] = str(row.get("title") or row.get("name") or code).strip() or code
    out: list[dict[str, Any]] = []
    for run in runs:
        kind = str(run["qtype"])
        label = _KIND_LABEL_AZ.get(kind, kind)
        lo = int(run["from_q"])
        hi = int(run["to_q"])
        for block in blocks:
            a = max(lo, int(block["from_q"]))
            b = min(hi, int(block["to_q"]))
            if a > b:
                continue
            code = str(block["subject_code"])
            title = titles.get(code, code)
            sec: dict[str, Any] = {
                "subject_code": code,
                "title": f"{title} — {label}",
                "from_q": a,
                "to_q": b,
                "qtype": kind,
            }
            if kind == "choice_group":
                sec["parts"] = int(run.get("parts") or 4)
                sec["choices"] = int(run.get("choices") or 2)
            if kind == "essay":
                try:
                    sec["lines"] = max(1, min(40, int(run.get("lines") or 9)))
                except (TypeError, ValueError):
                    sec["lines"] = 9
            _copy_scoring_flags(run, sec)
            out.append(sec)
    out.sort(key=lambda row: (int(row["from_q"]), int(row["to_q"])))
    return out


def apply_kind_runs(grading_config: dict[str, Any] | None, runs: Any) -> dict[str, Any]:
    """UI-dan gələn tip aralıqlarını kitabça bölmələrinə yazır.

    Hər sual bir dəfə əhatə olunmalıdır. Qapalı / kod / yazılı dəyişəndə
    yoxlama və cavab kartı həmin bölmələrə baxır.
    """
    gc = copy.deepcopy(grading_config) if isinstance(grading_config, dict) else {}
    try:
        prev = _kind_cells(normalize_kind_runs(gc.get("kind_runs") or gc.get("booklet_sections")))
    except ValueError:
        prev = {}
    cells = _kind_cells(normalize_kind_runs(runs))
    for n, cell in cells.items():
        old = prev.get(n)
        if old and old["qtype"] == cell["qtype"] and not (_SCORING_FLAGS & cell.keys()):
            _copy_scoring_flags(old, cell)
    normalized = _collapse_kind_map(cells)
    layout_changed = _strip_flags(cells) != _strip_flags(prev)
    blocks = _blocks(gc.get("question_blocks"))
    if not normalized or not blocks:
        return gc
    covered: set[int] = set()
    for run in normalized:
        for n in range(int(run["from_q"]), int(run["to_q"]) + 1):
            if n in covered:
                raise ValueError(f"Sual {n} tipi təkrarlanır")
            covered.add(n)
    needed: set[int] = set()
    for block in blocks:
        needed.update(range(int(block["from_q"]), int(block["to_q"]) + 1))
    missing = sorted(needed - covered)
    extra = sorted(covered - needed)
    if missing or extra:
        detail = "Sual tipləri bütün sualları bir dəfə əhatə etməlidir"
        if missing:
            detail += f". Çatışmayan: {missing[:8]}"
        if extra:
            detail += f". Artıq: {extra[:8]}"
        raise ValueError(detail)
    gc["kind_runs"] = normalized
    gc["booklet_sections"] = rebuild_booklet_sections(blocks, gc.get("subjects"), normalized)
    if layout_changed:
        gc["question_kinds_custom"] = True
    return gc


_SCORING_FLAGS = frozenset({"multi", "partial", "scale"})


def _kind_cells(runs: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    out: dict[int, dict[str, Any]] = {}
    for run in runs:
        cell = {k: v for k, v in run.items() if k not in ("from_q", "to_q")}
        for n in range(int(run["from_q"]), int(run["to_q"]) + 1):
            out[n] = dict(cell)
    return out


def _strip_flags(cells: dict[int, dict[str, Any]]) -> dict[int, dict[str, Any]]:
    return {n: {k: v for k, v in c.items() if k not in _SCORING_FLAGS} for n, c in cells.items()}


def same_kind_layout(a: Any, b: Any) -> bool:
    """Sual tipləri eynidirsə (bal işarələri — multi/partial/scale — nəzərə alınmır)."""
    try:
        return _strip_flags(_kind_cells(normalize_kind_runs(a))) == _strip_flags(_kind_cells(normalize_kind_runs(b)))
    except ValueError:
        return False


def align_open_blocks_to_kinds(cfg: dict[str, Any], grading_config: dict[str, Any] | None) -> dict[str, Any]:
    """Açıq zona nömrələrini və növünü kitabça tiplərinə çəkir. Qapalıya keçən zona çıxır."""
    from app.services.open_question_layout import DEFAULT_ESSAY_LINES
    from app.services.scan_scoring import question_types_from_grading_config

    gc = grading_config if isinstance(grading_config, dict) else {}
    types = question_types_from_grading_config(gc)
    if not types:
        return cfg
    wanted = {n: kind for n, kind in types.items() if kind in ("essay", "grid_in", "choice_group")}
    choice_meta: dict[int, tuple[int, int]] = {}
    essay_lines: dict[int, int] = {}
    grid_rows: dict[int, int] = {}
    for run in normalize_kind_runs(gc.get("kind_runs")):
        if run["qtype"] == "choice_group":
            meta = (int(run.get("parts") or 4), int(run.get("choices") or 2))
            for n in range(int(run["from_q"]), int(run["to_q"]) + 1):
                choice_meta[n] = meta
        elif run["qtype"] == "essay":
            try:
                lines = max(1, min(40, int(run.get("lines") or 9)))
            except (TypeError, ValueError):
                lines = 9
            for n in range(int(run["from_q"]), int(run["to_q"]) + 1):
                essay_lines[n] = lines
        elif run["qtype"] == "grid_in":
            try:
                rows = max(1, min(8, int(run.get("rows") or 1)))
            except (TypeError, ValueError):
                rows = 1
            for n in range(int(run["from_q"]), int(run["to_q"]) + 1):
                grid_rows[n] = rows
    for sec in gc.get("booklet_sections") or []:
        if not isinstance(sec, dict) or str(sec.get("qtype") or "") != "choice_group":
            continue
        try:
            lo, hi = int(sec["from_q"]), int(sec["to_q"])
            parts = int(sec.get("parts") or 4)
            choices = int(sec.get("choices") or 2)
        except (KeyError, TypeError, ValueError):
            continue
        for n in range(lo, hi + 1):
            choice_meta.setdefault(n, (parts, choices))
    out = copy.deepcopy(cfg)
    raw = out.get("open_blocks")
    kept: list[dict[str, Any]] = []
    seen: set[int] = set()
    resized = False
    if isinstance(raw, list):
        for block in raw:
            if not isinstance(block, dict):
                continue
            row = dict(block)
            try:
                qn = int(row.get("question_number") or row.get("q") or 0)
            except (TypeError, ValueError):
                qn = 0
            if qn < 1 or qn not in wanted:
                continue
            row["kind"] = wanted[qn]
            row["question_number"] = qn
            if wanted[qn] == "choice_group":
                parts, choices = choice_meta.get(qn, (4, 2))
                row["answer_length"] = parts
                row["choices"] = choices
            elif wanted[qn] == "grid_in":
                rows = grid_rows.get(qn, 1)
                if rows > 1:
                    resized = resized or int(row.get("rows") or 1) != rows
                    row["rows"] = rows
                    row["answer_length"] = rows
                else:
                    row.pop("rows", None)
            elif wanted[qn] == "essay" and essay_lines.get(qn, DEFAULT_ESSAY_LINES) != DEFAULT_ESSAY_LINES:
                lines = essay_lines[qn]
                bh = round(max(28.0, min(130.0, 8.0 + lines * 5.5)), 2)
                resized = resized or float(row.get("box_h_mm") or 0) != bh
                row["max_lines"] = lines
                row["box_h_mm"] = bh
            kept.append(row)
            seen.add(qn)
    missing = [n for n in sorted(wanted) if n not in seen]
    if missing:
        y = 40.0
        bottoms: list[float] = []
        for block in kept:
            try:
                top = float(block.get("y_mm") or 0)
                height = float(block.get("box_h_mm") or block.get("h_mm") or 18)
            except (TypeError, ValueError):
                continue
            bottoms.append(top + height)
        if bottoms:
            y = max(bottoms) + 6.0
        # Stok açıq zonaları boş qalsa belə yeni tip zonaları əlavə et (sərbəst kind_runs).
        page = 2 if int(out.get("question_count") or 0) > 40 and bool(out.get("two_page_layout")) else 1
        x = 15.0
        for n in missing:
            kind = wanted[n]
            if kind == "grid_in":
                rows = grid_rows.get(n, 1)
                kept.append(
                    {
                        "kind": "grid_in",
                        "question_number": n,
                        "x_mm": x,
                        "y_mm": y,
                        "answer_length": rows if rows > 1 else 6,
                        "rows": rows,
                        "alphabet": "digits",
                        "page": page,
                        "panel": 1,
                    }
                )
                x += 42.0
            elif kind == "choice_group":
                parts, choices = choice_meta.get(n, (4, 2))
                kept.append(
                    {
                        "kind": "choice_group",
                        "question_number": n,
                        "x_mm": x,
                        "y_mm": y,
                        "answer_length": parts,
                        "choices": choices,
                        "page": page,
                        "panel": 1,
                    }
                )
                x += 32.0
            else:
                lines = essay_lines.get(n, 9)
                bh = round(max(28.0, min(130.0, 8.0 + lines * 5.5)), 2)
                kept.append(
                    {
                        "kind": "essay",
                        "question_number": n,
                        "x_mm": x,
                        "y_mm": y,
                        "box_w_mm": 60.0,
                        "box_h_mm": bh,
                        "max_lines": lines,
                        "page": page,
                        "panel": 1,
                    }
                )
                x += 66.0
            if x > 180:
                x = 15.0
                y += 34.0
    out["open_blocks"] = kept
    if resized or missing:
        from app.services.answer_sheet_stock import repack_open_blocks

        repack_open_blocks(out)
    return out


def grading_open_question_numbers(grading_config: dict[str, Any] | None) -> set[int]:
    from app.services.scan_scoring import question_types_from_grading_config

    types = question_types_from_grading_config(grading_config if isinstance(grading_config, dict) else {})
    return {n for n, kind in types.items() if kind in ("essay", "grid_in", "choice_group")}


def remap_answer_dict(data: Any, mapping: dict[int, int]) -> Any:
    if not isinstance(data, dict) or not mapping:
        return data
    out: dict[Any, Any] = {}
    for key, value in data.items():
        match = _Q_KEY.match(str(key))
        if not match:
            out[key] = value
            continue
        number = int(match.group(2))
        out[f"{match.group(1)}{mapping.get(number, number)}"] = value
    return out


def remap_num_key_dict(data: Any, mapping: dict[int, int]) -> Any:
    if not isinstance(data, dict) or not mapping:
        return data
    out: dict[str, Any] = {}
    for key, value in data.items():
        try:
            number = int(key)
        except (TypeError, ValueError):
            out[str(key)] = value
            continue
        out[str(mapping.get(number, number))] = value
    return out


def remap_score_breakdown(data: Any, mapping: dict[int, int]) -> Any:
    if not isinstance(data, dict) or not mapping:
        return data
    out = dict(data)
    by_q = out.get("by_question")
    if isinstance(by_q, dict):
        moved: dict[str, Any] = {}
        for key, value in by_q.items():
            try:
                number = int(key)
            except (TypeError, ValueError):
                moved[str(key)] = value
                continue
            moved[str(mapping.get(number, number))] = value
        out["by_question"] = moved
    return out


def apply_order_to_sheet_config(cfg: dict[str, Any], grading_config: dict[str, Any] | None) -> dict[str, Any]:
    """Kart şablonundakı açıq blok nömrələrini və MCQ bölmələrini cari fənn sırasına çəkir."""
    from app.services.mcq_sections import enrich_mcq_sections_from_grading

    out = copy.deepcopy(cfg)
    gc = grading_config if isinstance(grading_config, dict) else {}
    if not gc.get("subject_order_custom"):
        return out
    current = _blocks(gc.get("question_blocks"))
    origin = _blocks(gc.get("subject_order_origin_blocks"))
    if not current or not origin:
        return out
    from_origin = question_remap(origin, current)
    raw_open = out.get("open_blocks")
    if isinstance(raw_open, list):
        moved_open: list[Any] = []
        for block in raw_open:
            if not isinstance(block, dict):
                moved_open.append(block)
                continue
            row = dict(block)
            try:
                qn = int(row.get("question_number") or row.get("q") or 0)
            except (TypeError, ValueError):
                qn = 0
            try:
                src = int(row.get("origin_question_number") or 0)
            except (TypeError, ValueError):
                src = 0
            if src < 1:
                src = qn
            if src >= 1:
                row["origin_question_number"] = src
                mapped = from_origin.get(src, src)
                row["question_number"] = mapped
                if "q" in row:
                    row["q"] = mapped
            moved_open.append(row)
        out["open_blocks"] = moved_open
    out.pop("mcq_sections", None)
    out["_subject_order_applied_blocks"] = copy.deepcopy(current)
    return enrich_mcq_sections_from_grading(out, gc)


async def remap_exam_questions(db: AsyncSession, exam_id: int, mapping: dict[int, int]) -> None:
    """Açar, sual, skan və esse balını yeni sual nömrələrinə keçirir."""
    if not mapping:
        return

    keys = list((await db.scalars(select(AnswerKey).where(AnswerKey.exam_id == exam_id))).all())
    for row in keys:
        if row.question_number in mapping:
            row.question_number = -int(row.question_number)
    questions = list((await db.scalars(select(Question).where(Question.exam_id == exam_id))).all())
    for row in questions:
        if row.order_index in mapping:
            row.order_index = -int(row.order_index)
    scans = list(
        (
            await db.scalars(
                select(ScanResult)
                .join(ScanSession, ScanResult.session_id == ScanSession.id)
                .where(ScanSession.exam_id == exam_id)
            )
        ).all()
    )
    scan_ids = [row.id for row in scans]
    grades = []
    if scan_ids:
        grades = list(
            (await db.scalars(select(EssayGrade).where(EssayGrade.scan_result_id.in_(scan_ids)))).all()
        )
        for row in grades:
            if row.question_number in mapping:
                row.question_number = -int(row.question_number)
    await db.flush()

    for row in keys:
        if row.question_number < 0:
            row.question_number = mapping.get(-row.question_number, -row.question_number)
    for row in questions:
        if row.order_index < 0:
            row.order_index = mapping.get(-row.order_index, -row.order_index)
    for row in grades:
        if row.question_number < 0:
            row.question_number = mapping.get(-row.question_number, -row.question_number)

    for scan in scans:
        scan.detected_answers = remap_answer_dict(scan.detected_answers, mapping)
        if isinstance(scan.essay_crops, dict):
            scan.essay_crops = remap_num_key_dict(scan.essay_crops, mapping)
        if isinstance(scan.score_breakdown, dict):
            scan.score_breakdown = remap_score_breakdown(scan.score_breakdown, mapping)
    if scan_ids:
        corrections = list(
            (
                await db.scalars(
                    select(ManualCorrection).where(ManualCorrection.scan_result_id.in_(scan_ids))
                )
            ).all()
        )
        for row in corrections:
            row.corrected_answers = remap_answer_dict(row.corrected_answers, mapping)


async def sync_exam_sheet_templates(db: AsyncSession, exam_id: int, grading_config: dict[str, Any]) -> None:
    rows = list(
        (await db.scalars(select(AnswerSheetTemplate).where(AnswerSheetTemplate.exam_id == exam_id))).all()
    )
    for row in rows:
        cfg = row.template_config if isinstance(row.template_config, dict) else {}
        row.template_config = align_open_blocks_to_kinds(
            apply_order_to_sheet_config(dict(cfg), grading_config),
            grading_config,
        )


async def sync_question_types(db: AsyncSession, exam_id: int, grading_config: dict[str, Any]) -> None:
    """Kitabça bölməsindəki tipi sual sətirlərinə yazır."""
    from app.services.scan_scoring import question_types_from_grading_config

    types = question_types_from_grading_config(grading_config)
    if not types:
        return
    essay_lines: dict[int, int] = {}
    for run in normalize_kind_runs(grading_config.get("kind_runs")):
        if run["qtype"] != "essay":
            continue
        try:
            lines = max(1, min(40, int(run.get("lines") or 9)))
        except (TypeError, ValueError):
            lines = 9
        for n in range(int(run["from_q"]), int(run["to_q"]) + 1):
            essay_lines[n] = lines
    questions = list((await db.scalars(select(Question).where(Question.exam_id == exam_id))).all())
    for row in questions:
        qn = int(row.order_index or 0)
        kind = types.get(qn)
        if not kind:
            continue
        # Uyğunluq kartda choice_group, sual sətirində grid_in kimi saxlanır (cavab: ABAA).
        store_kind = "grid_in" if kind == "choice_group" else kind
        try:
            qtype = QuestionType(store_kind)
        except ValueError:
            continue
        if row.qtype != qtype:
            row.qtype = qtype
        if kind == "essay" and qn in essay_lines:
            opts = dict(row.options) if isinstance(row.options, dict) else {}
            opts["max_lines"] = essay_lines[qn]
            row.options = opts
