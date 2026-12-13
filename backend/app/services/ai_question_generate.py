"""AI ilə imtahan sualı hazırlama — prompt / mətn / PDF / şəkil → draft JSON."""

from __future__ import annotations

import base64
import html as html_lib
import json
import logging
import re
from typing import Any

import httpx
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import QuestionDifficulty, QuestionType
from app.schemas.ai_question_generate import AiGenerateResult, AiGeneratedDraft
from app.services.ai_settings_store import resolve_ai_settings
from app.services.bank_question_options import normalize_bank_options
from app.services.dim_exam_models import build_dim_system_addon
from app.services.html_sanitize import sanitize_question_html
from app.services.question_bank_norm import normalize_difficulty

logger = logging.getLogger(__name__)

MAX_COUNT = 20
MAX_PROMPT_CHARS = 4_000
MAX_TEXT_CHARS = 40_000
MAX_PDF_BYTES = 10 * 1024 * 1024
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_PDF_VISION_PAGES = 5
MIN_PDF_TEXT_CHARS = 80

_ALLOWED_QTYPES = {
    QuestionType.MCQ.value,
    QuestionType.TF.value,
    QuestionType.GRID_IN.value,
    QuestionType.ESSAY.value,
}


def _extract_json_object(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    if not raw:
        return {}
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        pass
    m = re.search(r"\{[\s\S]*\}", raw)
    if not m:
        return {}
    try:
        data = json.loads(m.group(0))
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _to_html(raw: str | None) -> str:
    """Plain text → <p>…</p>; artıq HTML-dirsə sanitize."""
    s = (raw or "").strip()
    if not s:
        return "<p></p>"
    if "<" in s and ">" in s:
        return sanitize_question_html(s) or "<p></p>"
    escaped = html_lib.escape(s).replace("\n", "<br/>")
    return sanitize_question_html(f"<p>{escaped}</p>") or "<p></p>"


def _parse_qtype(raw: Any, fallback: QuestionType) -> QuestionType:
    s = str(raw or "").strip().lower()
    aliases = {
        "mcq": QuestionType.MCQ,
        "multiple_choice": QuestionType.MCQ,
        "çoktan": QuestionType.MCQ,
        "tf": QuestionType.TF,
        "true_false": QuestionType.TF,
        "d/y": QuestionType.TF,
        "dy": QuestionType.TF,
        "grid_in": QuestionType.GRID_IN,
        "grid": QuestionType.GRID_IN,
        "open": QuestionType.GRID_IN,
        "essay": QuestionType.ESSAY,
        "yazılı": QuestionType.ESSAY,
    }
    if s in aliases:
        return aliases[s]
    try:
        return QuestionType(s)
    except ValueError:
        return fallback


def _mcq_type_hint(n_choices: int = 4) -> str:
    n = max(2, min(5, int(n_choices or 4)))
    keys = [chr(ord("A") + i) for i in range(n)]
    choices = ",".join(f'{{"key":"{k}","html":"<p>…</p>"}}' for k in keys)
    return f'qtype="mcq", options={{"choices":[{choices}],"correct_key":"{keys[0]}"}}'


def _build_system_prompt(
    *,
    count: int,
    qtype: QuestionType,
    difficulty: str,
    dim_addon: str = "",
    mcq_options: int = 4,
    default_points: float = 1.0,
) -> str:
    type_hint = {
        QuestionType.MCQ: _mcq_type_hint(mcq_options),
        QuestionType.TF: 'qtype="tf", options={"correct_key":"T"} və ya "F"',
        QuestionType.GRID_IN: (
            'qtype="grid_in", options={"answer_length":3,"alphabet":"digits","correct_key":"042"}'
        ),
        QuestionType.ESSAY: (
            'qtype="essay", options={"max_lines":8,"rubric":"…","model_answer":"nümunə həll"}'
        ),
    }[qtype]
    mcq_rule = (
        f"- MCQ: {max(2, min(5, int(mcq_options or 4)))} variant, yalnız bir doğru cavab; "
        "digər variantlar inandırıcı olsun.\n"
        if qtype == QuestionType.MCQ
        else ""
    )
    return (
        "Sən Azərbaycan dilində peşəkar imtahan sualı hazırlayan asistentsən.\n"
        f"Dəqiq {count} sual hazırla. Tip: {qtype.value}. Çətinlik: {difficulty}. "
        f"Default xal: {default_points}.\n"
        "Yalnız JSON obyekt qaytar — başqa mətn yox:\n"
        '{"questions":[{"qtype":"…","difficulty":"easy|medium|hard","stem":"<p>…</p>",'
        f'"options":{{…}},"points":{default_points},"explanation_text":"qısa izah"}}]}}\n'
        f"Hər sual üçün: {type_hint}.\n"
        "Qaydalar:\n"
        "- stem və variant mətnləri HTML: <p>, <br/>, <strong>; düsturlar LaTeX $...$ ilə.\n"
        "- Həndəsə / bucaq / üçbucaq / funksiya qrafiki lazımdırsa stem-ə sadə inline SVG əlavə et "
        "(viewBox, line/path/circle/polygon/text). «Şəkildə» yazırsansa SVG MÜTLƏQ olsun; "
        "SVG yoxdursa «Şəkildə» demə — mətni tam təsvir et.\n"
        "- SVG nümunə: "
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 160" width="220" height="160" '
        'aria-label="diaqram">'
        '<line x1="20" y1="140" x2="200" y2="140" stroke="#111" stroke-width="2"/>'
        '<polygon points="40,140 160,140 100,40" fill="none" stroke="#111" stroke-width="2"/>'
        '<text x="100" y="30" text-anchor="middle" font-size="14">A</text></svg>\n'
        "- SVG daxilində LaTeX/$ istifadə etmə — etiketlər sadə mətn (A, B, 50°). "
        "Skript, foreignObject, xarici URL yox.\n"
        f"{mcq_rule}"
        "- Mənbəyə əsaslan; uydurma fakt yazma.\n"
        "- İzahat qısa və dəqiq olsun.\n"
        "- Dil: Azərbaycan (latın)."
        f"{dim_addon}"
    )


async def _chat_completions(
    db: AsyncSession,
    *,
    messages: list[dict[str, Any]],
    temperature: float = 0.35,
    max_tokens: int = 12000,
) -> str:
    ai = await resolve_ai_settings(db)
    if not ai.enabled:
        raise HTTPException(
            status_code=503,
            detail="AI deaktivdir — Admin → Sistem ayarları → AI bölməsindən aktivləşdirin",
        )
    if not (ai.api_key or "").strip():
        raise HTTPException(
            status_code=503,
            detail="AI API açarı yoxdur — Admin → Sistem ayarları → AI",
        )
    url = f"{ai.base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {ai.api_key}",
        "Content-Type": "application/json",
    }
    body: dict[str, Any] = {
        "model": ai.model,
        "messages": messages,
        "max_tokens": max_tokens,
    }
    # Claude Sonnet 5.x: temperature deprecated (400). Digər provayderlərdə saxla.
    if ai.provider != "anthropic":
        body["temperature"] = temperature
        # Anthropic OpenAI-compat: json_object dəstəklənmir (400)
        body["response_format"] = {"type": "json_object"}
    try:
        async with httpx.AsyncClient(timeout=180.0) as client:
            resp = await client.post(url, headers=headers, content=json.dumps(body))
            if resp.status_code >= 400 and "response_format" in body:
                body.pop("response_format", None)
                resp = await client.post(url, headers=headers, content=json.dumps(body))
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"AI xidmətinə qoşulmaq mümkün olmadı: {exc}",
        ) from exc

    if resp.status_code >= 400:
        raise HTTPException(
            status_code=502,
            detail=f"AI xətası ({ai.provider}/{ai.model}, {resp.status_code}): {resp.text[:400]}",
        )
    data = resp.json()
    try:
        return str(data["choices"][0]["message"]["content"]).strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="AI cavabı oxuna bilmədi") from exc


def extract_pdf_text(pdf_bytes: bytes) -> tuple[str, int]:
    """PDF-dən mətn çıxar. Qaytarır: (text, page_count)."""
    import fitz

    parts: list[str] = []
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        page_count = doc.page_count
        for i, page in enumerate(doc):
            if i >= 40:
                break
            t = (page.get_text("text") or "").strip()
            if t:
                parts.append(t)
    text = "\n\n".join(parts).strip()
    if len(text) > MAX_TEXT_CHARS:
        text = text[:MAX_TEXT_CHARS]
    return text, page_count


def render_pdf_page_images(pdf_bytes: bytes, *, max_pages: int = MAX_PDF_VISION_PAGES) -> list[tuple[bytes, str]]:
    """Skan PDF üçün səhifə şəkilləri (png)."""
    import fitz

    out: list[tuple[bytes, str]] = []
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        n = min(doc.page_count, max_pages)
        for i in range(n):
            page = doc.load_page(i)
            pix = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False)
            out.append((pix.tobytes("png"), "image/png"))
    return out


def _normalize_draft_item(
    raw: dict[str, Any],
    *,
    fallback_qtype: QuestionType,
    fallback_difficulty: str,
    default_points: float = 1.0,
    metadata: dict[str, Any] | None = None,
) -> tuple[AiGeneratedDraft | None, str | None]:
    qtype = _parse_qtype(raw.get("qtype"), fallback_qtype)
    difficulty = normalize_difficulty(raw.get("difficulty") or fallback_difficulty)
    stem = _to_html(str(raw.get("stem") or ""))
    if not sanitize_question_html(stem).replace("<p></p>", "").strip():
        return None, "Boş stem atıldı"
    points_raw = raw.get("points", default_points)
    try:
        points = float(points_raw)
    except (TypeError, ValueError):
        points = float(default_points)
    points = max(0.0, min(100.0, points))
    explanation = str(raw.get("explanation_text") or "").strip() or None
    if explanation and len(explanation) > 20_000:
        explanation = explanation[:20_000]

    options_raw = raw.get("options")
    # MCQ: plain string choices → html
    if qtype == QuestionType.MCQ and isinstance(options_raw, dict):
        choices = options_raw.get("choices")
        if isinstance(choices, list):
            fixed: list[dict[str, Any]] = []
            for i, c in enumerate(choices):
                if isinstance(c, str):
                    key = chr(ord("A") + i)
                    fixed.append({"key": key, "html": _to_html(c)})
                elif isinstance(c, dict):
                    key = str(c.get("key") or chr(ord("A") + i)).strip().upper()[:8] or chr(ord("A") + i)
                    html = _to_html(str(c.get("html") or c.get("text") or ""))
                    fixed.append({"key": key, "html": html})
            options_raw = {
                "choices": fixed,
                "correct_key": str(options_raw.get("correct_key") or "A").strip().upper()[:8],
            }

    try:
        options = normalize_bank_options(qtype, options_raw)
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, str) else "options xətası"
        return None, detail

    return (
        AiGeneratedDraft(
            qtype=qtype,
            difficulty=difficulty,
            stem=stem,
            options=options,
            points=points,
            explanation_text=explanation,
            metadata=dict(metadata) if metadata else None,
        ),
        None,
    )


def _parse_ai_questions(
    reply: str,
    *,
    fallback_qtype: QuestionType,
    fallback_difficulty: str,
    count: int,
    default_points: float = 1.0,
    metadata: dict[str, Any] | None = None,
) -> tuple[list[AiGeneratedDraft], list[str]]:
    parsed = _extract_json_object(reply)
    items = parsed.get("questions")
    if not isinstance(items, list):
        # bəzən birbaşa array
        if isinstance(parsed.get("question"), dict):
            items = [parsed["question"]]
        else:
            items = []
    drafts: list[AiGeneratedDraft] = []
    warnings: list[str] = []
    for i, item in enumerate(items):
        if len(drafts) >= count:
            break
        if not isinstance(item, dict):
            warnings.append(f"Sual {i + 1}: obyekt deyil")
            continue
        draft, err = _normalize_draft_item(
            item,
            fallback_qtype=fallback_qtype,
            fallback_difficulty=fallback_difficulty,
            default_points=default_points,
            metadata=metadata,
        )
        if draft is None:
            warnings.append(f"Sual {i + 1}: {err or 'keçildi'}")
            continue
        drafts.append(draft)
    if not drafts:
        warnings.append("AI etibarlı sual qaytarmadı — parametri dəyişib yenidən cəhd edin")
    return drafts, warnings


async def generate_questions(
    db: AsyncSession,
    *,
    source_type: str,
    prompt: str | None = None,
    text: str | None = None,
    file_bytes: bytes | None = None,
    file_content_type: str | None = None,
    count: int = 5,
    qtype: QuestionType = QuestionType.MCQ,
    difficulty: str = QuestionDifficulty.MEDIUM.value,
    subject_name: str | None = None,
    dim_ctx: dict[str, Any] | None = None,
) -> AiGenerateResult:
    count = max(1, min(MAX_COUNT, int(count or 5)))
    difficulty = normalize_difficulty(difficulty)
    if qtype.value not in _ALLOWED_QTYPES:
        qtype = QuestionType.MCQ

    source_type = (source_type or "prompt").strip().lower()
    if source_type not in ("prompt", "text", "pdf", "image"):
        raise HTTPException(status_code=400, detail="source_type: prompt, text, pdf və ya image")

    dim_addon = ""
    mcq_options = 4
    default_points = 1.0
    dim_meta: dict[str, Any] | None = None
    if dim_ctx:
        dim_addon = build_dim_system_addon(dim_ctx)
        mcq_options = int(dim_ctx.get("closed_options") or 4)
        default_points = float(dim_ctx.get("default_points") or 1.0)
        dim_meta = dict(dim_ctx.get("metadata") or {})
        # Blok seçilibsə tip məcburi DİM tipindən gəlir
        if dim_ctx.get("block") is not None and dim_ctx.get("qtype") is not None:
            qtype = dim_ctx["qtype"]

    system = _build_system_prompt(
        count=count,
        qtype=qtype,
        difficulty=difficulty,
        dim_addon=dim_addon,
        mcq_options=mcq_options,
        default_points=default_points,
    )
    user_parts: list[str] = []
    if subject_name:
        user_parts.append(f"Fənn / mövzu konteksti: {subject_name.strip()}")
    if dim_ctx and dim_ctx.get("model"):
        user_parts.append(
            f"DİM modeli: {dim_ctx['model'].get('title')} — yalnız seçilmiş blok tipində suallar yaz."
        )
    user_parts.append(f"Hazırlanacaq sual sayı: {count}")

    messages: list[dict[str, Any]] = [{"role": "system", "content": system}]
    source_excerpt: str | None = None
    vision_parts: list[dict[str, Any]] = []

    if source_type == "prompt":
        p = (prompt or text or "").strip()
        if not p:
            raise HTTPException(status_code=400, detail="Prompt boş ola bilməz")
        if len(p) > MAX_PROMPT_CHARS:
            p = p[:MAX_PROMPT_CHARS]
        user_parts.append(f"Tapşırıq / mövzu:\n{p}")
        source_excerpt = p[:500]

    elif source_type == "text":
        t = (text or prompt or "").strip()
        if not t:
            raise HTTPException(status_code=400, detail="Mətn boş ola bilməz")
        if len(t) > MAX_TEXT_CHARS:
            t = t[:MAX_TEXT_CHARS]
        user_parts.append("Aşağıdakı mətndən suallar hazırla:\n" + t)
        source_excerpt = t[:500]

    elif source_type == "pdf":
        if not file_bytes:
            raise HTTPException(status_code=400, detail="PDF faylı lazımdır")
        if len(file_bytes) > MAX_PDF_BYTES:
            raise HTTPException(status_code=400, detail="PDF ən çox 10 MB ola bilər")
        try:
            pdf_text, page_count = extract_pdf_text(file_bytes)
        except Exception as exc:  # noqa: BLE001
            logger.warning("PDF extract failed: %s", exc)
            raise HTTPException(status_code=400, detail="PDF oxuna bilmədi") from exc

        if len(pdf_text) >= MIN_PDF_TEXT_CHARS:
            user_parts.append(f"PDF ({page_count} səhifə) mətnindən suallar hazırla:\n{pdf_text}")
            source_excerpt = pdf_text[:500]
        else:
            # skan / şəkil əsaslı PDF → vision
            try:
                pages = render_pdf_page_images(file_bytes)
            except Exception as exc:  # noqa: BLE001
                raise HTTPException(
                    status_code=400,
                    detail="PDF-də oxunaqlı mətn yoxdur və səhifə şəkli çıxarıla bilmədi",
                ) from exc
            if not pages:
                raise HTTPException(status_code=400, detail="PDF boşdur")
            user_parts.append(
                f"Bu PDF skan/şəkildir ({len(pages)} səhifə göstərilir). Şəkillərdəki məzmundan suallar hazırla."
            )
            for img_bytes, mime in pages:
                b64 = base64.b64encode(img_bytes).decode("ascii")
                vision_parts.append(
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}}
                )
            source_excerpt = f"[PDF vision: {len(pages)} səhifə]"

    elif source_type == "image":
        if not file_bytes:
            raise HTTPException(status_code=400, detail="Şəkil lazımdır")
        if len(file_bytes) > MAX_IMAGE_BYTES:
            raise HTTPException(status_code=400, detail="Şəkil ən çox 8 MB ola bilər")
        mime = (file_content_type or "image/jpeg").split(";")[0].strip().lower()
        if mime not in ("image/jpeg", "image/jpg", "image/png", "image/webp", "image/gif"):
            # fayl adından təxmin
            mime = "image/jpeg"
        if mime == "image/jpg":
            mime = "image/jpeg"
        extra = (prompt or text or "").strip()
        instr = "Şəkildəki məzmundan (dərs / lövhə / kitab səhifəsi) imtahan sualları hazırla."
        if extra:
            instr += f"\nƏlavə təlimat: {extra[:MAX_PROMPT_CHARS]}"
        user_parts.append(instr)
        b64 = base64.b64encode(file_bytes).decode("ascii")
        vision_parts.append(
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}}
        )
        source_excerpt = "[şəkil]"

    user_text = "\n\n".join(user_parts)
    if vision_parts:
        content: Any = [{"type": "text", "text": user_text}, *vision_parts]
        messages.append({"role": "user", "content": content})
    else:
        messages.append({"role": "user", "content": user_text})

    reply = await _chat_completions(db, messages=messages)
    drafts, warnings = _parse_ai_questions(
        reply,
        fallback_qtype=qtype,
        fallback_difficulty=difficulty,
        count=count,
        default_points=default_points,
        metadata=dim_meta,
    )
    return AiGenerateResult(
        questions=drafts,
        warnings=warnings,
        source_excerpt=source_excerpt,
        dim_model=(dim_meta or {}).get("dim_model"),
        dim_subject=(dim_meta or {}).get("dim_subject"),
        dim_block=(dim_meta or {}).get("dim_block"),
    )
