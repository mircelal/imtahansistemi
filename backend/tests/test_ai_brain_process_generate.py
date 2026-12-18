"""AI Beyni — chunk emalı və generate_from_brain (AI mock)."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

from app.models.entities import QuestionType
from app.schemas.ai_brain import BrainGenerateRequest, BrainGenerateSubjectSpec
from app.schemas.ai_question_generate import AiGeneratedDraft, AiGenerateResult
from app.services.ai_brain_process import chunk_text, extract_text_from_bytes
from app.services import ai_brain_generate as gen_mod


def test_chunk_text_empty():
    assert chunk_text("") == []
    assert chunk_text("   \n\n  ") == []


def test_chunk_text_single_piece():
    text = "Qısa mətn."
    assert chunk_text(text) == [text]


def test_chunk_text_splits_with_overlap():
    # paraqraflar — sərhəd kəsimi üçün
    parts = [f"Para {i}. " + ("söz " * 40) for i in range(8)]
    text = "\n\n".join(parts)
    chunks = chunk_text(text, size=200, overlap=40)
    assert len(chunks) >= 2
    assert all(c.strip() for c in chunks)
    # overlap: sonrakı chunk əvvəlkinin quyruğunu təkrarlamalıdır (və ya yaxın)
    joined = " ".join(chunks)
    assert "Para 0" in joined
    assert "Para 7" in joined


def test_extract_image_returns_empty():
    assert extract_text_from_bytes("scan.png", b"\x89PNG") == ""
    assert extract_text_from_bytes("photo.JPEG", b"xxxx") == ""


def test_extract_unknown_extension_empty():
    assert extract_text_from_bytes("notes.txt", b"hello") == ""


def test_generate_from_brain_uses_per_subject_qtype(monkeypatch):
    calls: list[dict] = []

    async def fake_search(db, *, exam_kind, query, limit=10):
        return []

    async def fake_generate_questions(db, **kwargs):
        calls.append(kwargs)
        qt = kwargs["qtype"]
        return AiGenerateResult(
            questions=[
                AiGeneratedDraft(
                    qtype=qt,
                    difficulty=kwargs.get("difficulty") or "medium",
                    stem=f"<p>{kwargs.get('subject_name')}</p>",
                    options=None,
                    points=1.0,
                    explanation_text=None,
                    metadata={},
                )
            ],
            warnings=[],
        )

    monkeypatch.setattr(gen_mod, "search_chunks", fake_search)
    monkeypatch.setattr(gen_mod, "generate_questions", fake_generate_questions)

    body = BrainGenerateRequest(
        exam_kind="buraxilis_9",
        grades=[9],
        subjects=[
            BrainGenerateSubjectSpec(subject_name="Riyaziyyat", count=1, qtype="mcq"),
            BrainGenerateSubjectSpec(subject_name="Riyaziyyat", count=1, qtype="essay"),
        ],
    )
    result = asyncio.run(gen_mod.generate_from_brain(MagicMock(), body))

    assert len(calls) == 2
    assert calls[0]["qtype"] == QuestionType.MCQ
    assert calls[1]["qtype"] == QuestionType.ESSAY
    assert len(result.questions) == 2
    assert result.questions[0].qtype == "mcq"
    assert result.questions[1].qtype == "essay"
    assert result.context_chunks_used == 0
    assert any("bilik bazasında" in w for w in result.warnings)


def test_generate_from_brain_falls_back_to_request_qtype(monkeypatch):
    seen: list = []

    async def fake_search(*_a, **_k):
        return []

    async def fake_generate_questions(db, **kwargs):
        seen.append(kwargs["qtype"])
        return AiGenerateResult(
            questions=[
                AiGeneratedDraft(
                    qtype=kwargs["qtype"],
                    difficulty="medium",
                    stem="<p>x</p>",
                    options=None,
                    points=1.0,
                    explanation_text=None,
                    metadata={},
                )
            ],
            warnings=[],
        )

    monkeypatch.setattr(gen_mod, "search_chunks", fake_search)
    monkeypatch.setattr(gen_mod, "generate_questions", fake_generate_questions)

    body = BrainGenerateRequest(
        exam_kind="serbest_1",
        qtype="grid_in",
        subjects=[BrainGenerateSubjectSpec(subject_name="Ümumi", count=1)],
    )
    asyncio.run(gen_mod.generate_from_brain(AsyncMock(), body))
    assert seen == [QuestionType.GRID_IN]
