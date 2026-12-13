"""Sual üzrə AI izah chat — Gemini / OpenAI (admin panel ayarları)."""

from __future__ import annotations

import json
from typing import Any

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.entities import Question, QuestionAIMessage
from app.services.ai_settings_store import resolve_ai_settings


def _strip_html(html: str) -> str:
    import re

    text = re.sub(r"<[^>]+>", " ", html or "")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def build_system_prompt(question: Question) -> str:
    opts = question.options if isinstance(question.options, dict) else {}
    choices = opts.get("choices") if isinstance(opts, dict) else None
    choice_lines: list[str] = []
    if isinstance(choices, list):
        for c in choices:
            if isinstance(c, dict):
                key = str(c.get("key") or "")
                html = _strip_html(str(c.get("html") or ""))
                choice_lines.append(f"{key}) {html}")
    correct = opts.get("correct_key") if isinstance(opts, dict) else None
    explanation = _strip_html(question.explanation_text or "") or "(izah yoxdur)"
    stem = _strip_html(question.stem or "")
    parts = [
        "Sən Azərbaycan dilində danışan tədris köməkçisisən.",
        "Şagirdə sualı anlamağa kömək et. Cavabı birbaşa oğurlama; anlayış və addım-addım izah ver.",
        "Yalnız bu suala aid suallara cavab ver. Başqa mövzulara keçmə.",
        f"Sual: {stem}",
    ]
    if choice_lines:
        parts.append("Variantlar:\n" + "\n".join(choice_lines))
    if correct:
        parts.append(f"Doğru cavab (daxili): {correct}")
    parts.append(f"Hazır izah: {explanation}")
    return "\n\n".join(parts)


async def chat_about_question(
    db: AsyncSession,
    *,
    student_id: int,
    question: Question,
    user_message: str,
) -> tuple[str, list[QuestionAIMessage]]:
    ai = await resolve_ai_settings(db)
    if not ai.enabled:
        raise HTTPException(status_code=503, detail="AI chat hazırda deaktivdir")
    if not (ai.api_key or "").strip():
        raise HTTPException(
            status_code=503,
            detail="AI API açarı konfiqurasiya edilməyib — Admin → Sistem ayarları → AI",
        )

    cfg = get_settings()
    history = list(
        (
            await db.scalars(
                select(QuestionAIMessage)
                .where(
                    QuestionAIMessage.student_id == student_id,
                    QuestionAIMessage.question_id == question.id,
                )
                .order_by(QuestionAIMessage.created_at.asc())
                .limit(max(2, cfg.ai_chat_max_history))
            )
        ).all()
    )

    user_row = QuestionAIMessage(
        student_id=student_id,
        question_id=question.id,
        role="user",
        content=user_message.strip(),
    )
    db.add(user_row)
    await db.flush()

    messages: list[dict[str, Any]] = [{"role": "system", "content": build_system_prompt(question)}]
    for m in history:
        role = "assistant" if m.role == "assistant" else "user"
        messages.append({"role": role, "content": m.content})
    messages.append({"role": "user", "content": user_message.strip()})

    url = f"{ai.base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {ai.api_key}",
        "Content-Type": "application/json",
    }
    body: dict[str, Any] = {
        "model": ai.model,
        "messages": messages,
        "max_tokens": 800,
    }
    if ai.provider != "anthropic":
        body["temperature"] = 0.4
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(url, headers=headers, content=json.dumps(body))
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"AI xidmətinə qoşulmaq mümkün olmadı: {exc}") from exc

    if resp.status_code >= 400:
        detail = resp.text[:400]
        raise HTTPException(
            status_code=502,
            detail=f"AI xətası ({ai.provider}/{ai.model}, {resp.status_code}): {detail}",
        )

    data = resp.json()
    try:
        reply = str(data["choices"][0]["message"]["content"]).strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="AI cavabı oxuna bilmədi") from exc

    if not reply:
        reply = "Bağışlayın, cavab yaradıla bilmədi. Bir az sonra yenidən cəhd edin."

    assistant_row = QuestionAIMessage(
        student_id=student_id,
        question_id=question.id,
        role="assistant",
        content=reply,
    )
    db.add(assistant_row)
    await db.commit()

    all_msgs = list(
        (
            await db.scalars(
                select(QuestionAIMessage)
                .where(
                    QuestionAIMessage.student_id == student_id,
                    QuestionAIMessage.question_id == question.id,
                )
                .order_by(QuestionAIMessage.created_at.asc())
            )
        ).all()
    )
    return reply, all_msgs
