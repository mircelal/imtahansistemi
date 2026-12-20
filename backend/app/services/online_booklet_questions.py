"""Sual kitabçası PDF → onlayn imtahan sualları.

Sualın tipi və variant sayı imtahan növünün formatından (grading_config) gəlir,
mətn kitabçadan çıxarılır, doğru cavab cavab açarından götürülür.
"""

from __future__ import annotations

import html as html_lib
import logging
from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import QuestionType
from app.services.ai_question_generate import _chat_completions, _extract_json_object
from app.services.booklet_ai_analyze import (
    MAX_PAGES,
    MAX_PDF_BYTES,
    MIN_TEXT_CHARS,
    _page_texts,
    _text_chunks,
    _vision_batches,
)

logger = logging.getLogger(__name__)

LETTERS = "ABCDE"
GRID_IN_LENGTH = 6

_SYSTEM = """Sən Azərbaycan imtahan sual kitabçasını oxuyursan.
Yalnız bir JSON obyekti qaytar: {"questions": [...]}. Başqa mətn yazma.
Bu hissədə görünən hər sual üçün bir element:
- n: kitabçadakı sual nömrəsi (tam ədəd)
- stem: sualın tam mətni, kitabçadakı kimi
- options: variantların mətnləri sıra ilə (A, B, C ...). Hərfi və mötərizəni yazma. Variant yoxdursa []
- answer: kitabçada çap olunmuş doğru cavab, yoxdursa ""
- figure: sualda şəkil, çertyoj, qrafik və ya cədvəl varsa true
Düsturları LaTeX ilə \\( ... \\) arasında yaz.
Bu hissədə olmayan sualı yazma. Nömrəni kitabçadakı kimi saxla.
"""


async def extract_booklet_questions(
    db: AsyncSession,
    pdf_bytes: bytes,
) -> tuple[dict[int, dict[str, Any]], list[str]]:
    """Kitabçadan sual mətnləri: {n: {stem, options, answer, figure}}."""
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail="PDF faylı lazımdır")
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise HTTPException(status_code=400, detail="PDF 40 MB-dan böyük ola bilməz")
    try:
        pages, page_count = _page_texts(pdf_bytes)
    except Exception as exc:  # noqa: BLE001
        logger.warning("online booklet pdf text failed: %s", exc)
        raise HTTPException(status_code=400, detail="PDF oxuna bilmədi") from exc

    warnings: list[str] = []
    if page_count > MAX_PAGES:
        warnings.append(f"Kitabça {page_count} səhifədir — ilk {MAX_PAGES} səhifə oxunur.")

    found: list[dict[str, Any]] = []
    if len("\n".join(pages).strip()) >= MIN_TEXT_CHARS:
        chunks = _text_chunks(pages)
        for index, chunk in enumerate(chunks, start=1):
            prompt = f"Hissə {index}/{len(chunks)}. Kitabça mətnindən sualları çıxart:\n{chunk}"
            found.extend(await _ask(db, prompt, images=None))
    else:
        batches, shown, _total = _vision_batches(pdf_bytes)
        if not batches:
            raise HTTPException(status_code=400, detail="PDF boşdur")
        warnings.append("Kitabça skan kimidir — səhifə şəkilləri oxunur.")
        for index, (start, images) in enumerate(batches, start=1):
            prompt = (
                f"Hissə {index}/{len(batches)}, səhifə {start + 1}–{start + len(images)} "
                f"(ümumi {shown}). Şəkillərdəki sualları çıxart."
            )
            found.extend(await _ask(db, prompt, images=images))

    out: dict[int, dict[str, Any]] = {}
    for raw in found:
        try:
            n = int(raw.get("n") or 0)
        except (TypeError, ValueError):
            continue
        if n < 1 or n > 200 or n in out:
            continue
        options = raw.get("options") if isinstance(raw.get("options"), list) else []
        out[n] = {
            "stem": str(raw.get("stem") or "").strip(),
            "options": [str(o).strip() for o in options if str(o).strip()],
            "answer": str(raw.get("answer") or "").strip(),
            "figure": bool(raw.get("figure")),
        }
    if not out:
        raise HTTPException(status_code=422, detail="Kitabçadan sual oxunmadı")
    return out, warnings


async def _ask(db: AsyncSession, text: str, *, images: list[bytes] | None) -> list[dict[str, Any]]:
    import base64

    messages: list[dict[str, Any]] = [{"role": "system", "content": _SYSTEM}]
    if images:
        content: list[dict[str, Any]] = [{"type": "text", "text": text}]
        for img in images:
            b64 = base64.b64encode(img).decode("ascii")
            content.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})
        messages.append({"role": "user", "content": content})
    else:
        messages.append({"role": "user", "content": text})
    reply = await _chat_completions(db, messages=messages, max_tokens=16000)
    data = _extract_json_object(reply)
    raw = data.get("questions")
    if not isinstance(raw, list):
        logger.info("online booklet chunk returned no questions: %s", reply[:240])
        return []
    return [row for row in raw if isinstance(row, dict)]


def _html(text: str) -> str:
    return f"<p>{html_lib.escape(text, quote=False)}</p>" if text else ""


def build_online_questions(
    *,
    extracted: dict[int, dict[str, Any]],
    question_count: int,
    kinds: dict[int, str],
    choice_meta: dict[int, tuple[int, int]],
    options_per_question: int,
    keys: dict[int, str],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Hər nömrə üçün sual sətri: tip növdən, mətn kitabçadan, cavab açardan."""
    opts_n = max(2, min(5, int(options_per_question or 4)))
    rows: list[dict[str, Any]] = []
    warnings: list[str] = []
    missing: list[int] = []
    figures: list[int] = []

    for n in range(1, question_count + 1):
        src = extracted.get(n)
        if src is None:
            missing.append(n)
            src = {"stem": "", "options": [], "answer": "", "figure": False}
        if src.get("figure"):
            figures.append(n)
        stem = _html(src["stem"]) or f"<p>Sual {n}</p>"
        key = (keys.get(n) or src.get("answer") or "").strip()
        kind = kinds.get(n, "mcq")

        if kind == "essay":
            options: dict[str, Any] = {"max_lines": 8, "max_words": 0, "rubric": "", "model_answer": key}
            rows.append({"n": n, "qtype": QuestionType.ESSAY, "stem": stem, "options": options})
            continue
        if kind in ("grid_in", "choice_group"):
            if kind == "choice_group":
                parts, choices = choice_meta.get(n, (4, 2))
                alphabet, length = f"choice_{max(2, min(5, choices))}", parts
            else:
                alphabet, length = "digits_dot", GRID_IN_LENGTH
            answer = key.upper().replace(",", ".").replace(" ", "")
            length = max(length, len(answer))
            options = {"answer_length": min(length, 12), "alphabet": alphabet}
            if answer:
                options["correct_key"] = answer[:12]
            rows.append({"n": n, "qtype": QuestionType.GRID_IN, "stem": stem, "options": options})
            continue

        texts = list(src.get("options") or [])[:opts_n]
        choices_out = [
            {"key": LETTERS[i], "html": _html(texts[i]) if i < len(texts) else f"<p>{LETTERS[i]}</p>"}
            for i in range(opts_n)
        ]
        letter = key.upper()[:1]
        correct = letter if letter and letter in LETTERS[:opts_n] else "A"
        rows.append(
            {
                "n": n,
                "qtype": QuestionType.MCQ,
                "stem": stem,
                "options": {"choices": choices_out, "correct_key": correct},
            }
        )

    if missing:
        sample = ", ".join(str(n) for n in missing[:10])
        warnings.append(f"Kitabçada tapılmadı: {sample}{' …' if len(missing) > 10 else ''}")
    if figures:
        sample = ", ".join(str(n) for n in figures[:10])
        warnings.append(f"Şəkilli suallar — yoxlayın: {sample}{' …' if len(figures) > 10 else ''}")
    return rows, warnings
