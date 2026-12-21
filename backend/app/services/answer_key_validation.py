"""Cavab açarı validasiyası — MCQ / grid_in / essay."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from app.models.entities import Question, QuestionType

# AsyncSession tip yoxlaması üçün gec import open_kind_map_for_exam-də
from app.services.bank_question_options import (
    GRID_IN_ALPHABET_DIGITS,
    grid_in_bubble_values,
)


def _qtype_of(q: Question | None) -> QuestionType:
    if q is None:
        return QuestionType.MCQ
    qt = q.qtype
    if isinstance(qt, QuestionType):
        return qt
    raw = str(qt).strip().lower()
    for member in QuestionType:
        if member.value == raw or member.name.lower() == raw:
            return member
    return QuestionType.MCQ


def open_kind_map_from_template_config(tpl_cfg: dict[str, Any] | None) -> dict[int, str]:
    """AKO: kart/preset open_blocks + format profilindən sual → essay|grid_in."""
    if not isinstance(tpl_cfg, dict):
        return {}
    out: dict[int, str] = {}
    from app.services.open_question_layout import resolve_open_blocks
    from app.services.sheet_format_profiles import essay_open_question_numbers, get_sheet_format_profile

    for b in resolve_open_blocks(tpl_cfg):
        try:
            kind = str(b.get("kind") or "")
            if kind == "choice_group":
                # Bəndli sual: bənd sayı və variant sayı kodlanır (validate_answer_key_item açır)
                kind = f"choice_group@{int(b.get('answer_length') or 4)}x{int(b.get('choices') or 2)}"
            elif kind == "grid_in":
                kind = f"grid_in@{int(b.get('answer_length') or 6)}"
            out[int(b["question_number"])] = kind
        except (KeyError, TypeError, ValueError):
            continue
    for qn in essay_open_question_numbers(tpl_cfg):
        out.setdefault(int(qn), "essay")
    pid = tpl_cfg.get("sheet_format_profile") or tpl_cfg.get("format_profile_id")
    prof = get_sheet_format_profile(str(pid) if pid else None)
    if prof:
        for n in prof.get("grid_in_questions") or []:
            try:
                out.setdefault(int(n), "grid_in")
            except (TypeError, ValueError):
                pass
    return out


async def open_kind_map_for_exam(db: Any, exam: Any) -> dict[int, str]:
    """İmtahanın stok/preset konfiqindən açıq zona tipləri."""
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.models.entities import AnswerSheetLayoutPreset, AnswerSheetStock

    if not isinstance(db, AsyncSession):
        return {}
    tpl_cfg: dict[str, Any] | None = None
    stock_id = getattr(exam, "stock_sheet_id", None)
    if stock_id:
        st = await db.get(AnswerSheetStock, int(stock_id))
        if st and isinstance(st.template_config, dict):
            tpl_cfg = dict(st.template_config)
    if tpl_cfg is None and getattr(exam, "answer_sheet_preset_id", None):
        pr = await db.get(AnswerSheetLayoutPreset, int(exam.answer_sheet_preset_id))
        if pr and isinstance(pr.template_config, dict):
            tpl_cfg = dict(pr.template_config)
    out = open_kind_map_from_template_config(tpl_cfg)
    gc = getattr(exam, "grading_config", None)
    if isinstance(gc, dict):
        from app.services.scan_scoring import question_types_from_grading_config

        meta: dict[int, tuple[int, int]] = {}
        for run in gc.get("kind_runs") or []:
            if not isinstance(run, dict) or str(run.get("qtype") or "") != "choice_group":
                continue
            try:
                lo, hi = int(run["from_q"]), int(run["to_q"])
                parts = int(run.get("parts") or 4)
                choices = int(run.get("choices") or 2)
            except (KeyError, TypeError, ValueError):
                continue
            for n in range(lo, hi + 1):
                meta[n] = (parts, choices)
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
                meta.setdefault(n, (parts, choices))
        for n, kind in question_types_from_grading_config(gc).items():
            if kind == "choice_group":
                parts, choices = meta.get(n, (4, 2))
                out[n] = f"choice_group@{parts}x{choices}"
            elif kind == "essay":
                out[n] = "essay"
            elif kind == "grid_in":
                if not str(out.get(n, "")).startswith("grid_in"):
                    out[n] = "grid_in@6"
            elif kind in ("mcq", "tf"):
                out.pop(n, None)
        from app.services.exam_score_rules.common import multi_select_questions

        for n in multi_select_questions(gc):
            if n not in out:
                out[n] = "mcq_multi"
    return out


def _validate_choice_group_key(question_number: int, raw: str, kind: str) -> str:
    """Uyğunluq: hər bəndə bir hərf (4×A/B → «ABAA»; 3×A–D → «CAD»)."""
    parts, choices = 4, 2
    spec = kind.split("@", 1)[1] if "@" in kind else ""
    if "x" in spec:
        try:
            p_s, c_s = spec.split("x", 1)
            parts, choices = int(p_s), int(c_s)
        except ValueError:
            pass
    ca = "".join(raw.split()).upper()
    allowed = {chr(ord("A") + i) for i in range(max(2, min(choices, 5)))}
    if len(ca) != parts:
        raise HTTPException(
            status_code=400,
            detail=f"Sual {question_number}: uyğunluq üçün {parts} hərf lazımdır (məs. {('AB' * parts)[:parts]})",
        )
    for ch in ca:
        if ch not in allowed:
            raise HTTPException(
                status_code=400,
                detail=f"Sual {question_number}: «{ch}» uyğunluq variantı deyil ({', '.join(sorted(allowed))})",
            )
    return ca


def validate_answer_key_item(
    *,
    question_number: int,
    correct_answer: str,
    points: float,
    question: Question | None,
    options_per_question: int,
    open_kind: str | None = None,
) -> str:
    """
    Doğru cavabı normallaşdırıb qaytarır.
    Essay üçün boş sətir qəbul edilir (əl ilə qiymətləndirilir).
    `open_kind`: AKO kart `open_blocks` / profil — «essay» | «grid_in» (Question olmadan).
    """
    if float(points) < 0:
        raise HTTPException(status_code=400, detail=f"Sual {question_number}: bal mənfi ola bilməz")

    qtype = _qtype_of(question)
    kind = (open_kind or "").strip().lower()
    if kind.startswith("choice_group"):
        return _validate_choice_group_key(question_number, str(correct_answer or ""), kind)
    if kind == "essay":
        qtype = QuestionType.ESSAY
    elif kind.startswith("grid_in"):
        qtype = QuestionType.GRID_IN

    # Essay: boş / tire — əl və ya AI; qısa nümunə mətn saxlana bilər (AKO model_answer)
    raw_ca = str(correct_answer or "").strip()
    ca = raw_ca.upper()

    if qtype == QuestionType.ESSAY:
        if not raw_ca or raw_ca in ("-", "—", "–"):
            return ""
        # Nümunə həll (Sonnet) — 64 simvol limitinə qədər
        return raw_ca[:64]

    if qtype == QuestionType.GRID_IN:
        opts: dict[str, Any] = {}
        if question is not None and isinstance(question.options, dict):
            opts = question.options
        card_len = 6
        if kind.startswith("grid_in@"):
            try:
                card_len = int(kind.split("@", 1)[1])
            except ValueError:
                card_len = 6
        length = int(opts.get("answer_length") or card_len)
        alphabet = str(opts.get("alphabet") or GRID_IN_ALPHABET_DIGITS).strip().lower()
        allowed = set(grid_in_bubble_values(alphabet)) | {"."}
        if not ca:
            raise HTTPException(
                status_code=400,
                detail=f"Sual {question_number}: grid_in üçün doğru cavab (məs. 042) lazımdır",
            )
        if len(ca) > length:
            raise HTTPException(
                status_code=400,
                detail=f"Sual {question_number}: cavab uzunluğu ({len(ca)}) icazə verilən {length}-dən böyükdür",
            )
        for ch in ca:
            if ch not in allowed:
                raise HTTPException(
                    status_code=400,
                    detail=f"Sual {question_number}: simvol «{ch}» grid_in əlifbasında yoxdur",
                )
        return ca

    if qtype == QuestionType.TF:
        if ca not in ("T", "F", "D", "Y"):
            raise HTTPException(
                status_code=400,
                detail=f"Sual {question_number}: D/Y üçün cavab T/F və ya D/Y olmalıdır",
            )
        return ca

    # MCQ
    opts_n = int(options_per_question or 4)
    valid_letters = {chr(ord("A") + i) for i in range(max(2, min(opts_n, 5)))}
    if kind == "mcq_multi":
        letters = sorted({ch for ch in ca if ch.isalpha()})
        if not letters or any(ch not in valid_letters for ch in letters):
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Sual {question_number}: bir və ya bir neçə variant yazın (məs. A və ya AC), "
                    f"yalnız {', '.join(sorted(valid_letters))}"
                ),
            )
        return "".join(letters)
    if ca not in valid_letters:
        raise HTTPException(
            status_code=400,
            detail=f"Sual {question_number}: düzgün cavab «{ca}» etibarlı variant deyil ({', '.join(sorted(valid_letters))})",
        )
    return ca
