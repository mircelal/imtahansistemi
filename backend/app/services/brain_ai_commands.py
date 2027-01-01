"""Ümumi beyin: AI sual və AI Beyni yazıları — təsdiqdən sonra."""

from __future__ import annotations

import json
import re

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    AiBrainAsset,
    AiBrainBook,
    AiBrainMaterial,
    AiBrainSample,
    AiBrainSet,
    AiBrainSetItem,
    AiBrainSource,
    AiBrainSourceItem,
    AiBrainTest,
    AiBrainTestQuestion,
    AiBrainTopic,
    User,
    UserRole,
)
from app.services.brain_more_commands import _pick_hits
from app.services.brain_remain_commands import _detail, _stop
from app.services.brain_rest_commands import RestDraft, _admin_only, _ask, _done, _last, _yes
from app.services.voice_brain_tools import BrainActionResult, norm_az

_KINDS = (
    ("buraxilis_9", "9-buraxılış"),
    ("buraxilis_10_11", "10–11 buraxılış"),
    ("blok", "BLOK"),
    ("monitorinq_4", "IV monitorinq"),
    ("monitorinq_6", "VI monitorinq"),
    ("serbest_1", "Sərbəst 1"),
)
_FORMATS = (
    ("buraxilis_9", "9-buraxılış"),
    ("buraxilis_10_11", "10–11 buraxılış"),
    ("blok", "BLOK"),
    ("monitorinq_iv", "IV monitorinq"),
    ("monitorinq_vi", "VI monitorinq"),
    ("serbest_1", "Sərbəst"),
)
_SUBJECTS = (("riyaziyyat", "Riyaziyyat"), ("ana_dili", "Azərbaycan dili"), ("ingilis", "İngilis dili"), ("tebiet", "Təbiət"))


def _kind_of(norm: str) -> str | None:
    for code, label in _KINDS:
        if code.replace("_", " ") in norm or norm_az(label) in norm:
            return code
    if "blok" in norm:
        return "blok"
    if re.search(r"\b9\b", norm) and "buraxilis" in norm:
        return "buraxilis_9"
    if re.search(r"\b4\b|iv", norm) and "monitor" in norm:
        return "monitorinq_4"
    if re.search(r"\b6\b|vi", norm) and "monitor" in norm:
        return "monitorinq_6"
    return None


def _format_of(norm: str) -> str | None:
    for code, label in _FORMATS:
        if code.replace("_", " ") in norm or norm_az(label) in norm:
            return code
    if "blok" in norm:
        return "blok"
    if re.search(r"\b4\b|iv", norm) and "monitor" in norm:
        return "monitorinq_iv"
    if re.search(r"\b6\b|vi", norm) and "monitor" in norm:
        return "monitorinq_vi"
    if re.search(r"\b9\b", norm) and "buraxilis" in norm:
        return "buraxilis_9"
    return None


async def try_ai_question_command(db, user, text):
    prefix = "aiq:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"\bai\b", norm) and re.search(r"sual", norm) and re.search(r"yarat", norm) and not re.search(r"dest|beyni", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if re.search(r"fayl|pdf|sekil", norm) and pending is None:
        return BrainActionResult(answer="PDF və şəkil ilə sual yaratmaq bu səsdən bağlanıb. Prompt və ya mətn yazın.", spoken_text="Fayl yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="AI sual yazılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yaz", "yaz"):
        return await _write_ai_questions(db, user, pending)
    draft = pending or RestDraft()
    if draft.body is None:
        raw = text.strip()
        if pending is not None and draft.stage == "prompt" and raw:
            draft.body = raw[:4000]
            draft.role = "text" if "metn" in norm or len(raw) > 180 else "prompt"
        else:
            draft.stage = "prompt"
            return _ask(prefix, draft, "Sual üçün prompt və ya mətni yazın.", "Prompt?", ["Ləğv et"])
    if draft.from_q is None:
        num = re.search(r"\b([1-9]|1[0-9]|20)\b", text)
        if num and pending is not None and draft.stage == "count":
            draft.from_q = int(num.group(1))
        elif pending is None or draft.stage != "prompt":
            draft.from_q = 5
        else:
            draft.stage = "count"
            return _ask(prefix, draft, "Neçə sual yaradılsın? 1–20.", "Say?", ["5", "10", "Ləğv et"])
    if draft.email is None:
        return await _run_ai_generate(db, user, draft, prefix)
    draft.stage = "confirm"
    n = len(json.loads(draft.email))
    return _ask(prefix, draft, f"{n} AI sual banka yazılsın?", "Yazım?", ["Bəli, yaz", "Ləğv et"])


async def _run_ai_generate(db, user, draft: RestDraft, prefix: str):
    from app.routers.question_bank import ai_generate_questions

    kind = draft.role or "prompt"
    try:
        result = await ai_generate_questions(
            db,
            user,
            source_type=kind,
            prompt=draft.body if kind == "prompt" else None,
            text=draft.body if kind == "text" else None,
            count=int(draft.from_q or 5),
            qtype="mcq",
            difficulty="medium",
            subject_id=None,
            dim_model=None,
            dim_subject=None,
            dim_block=None,
            file=None,
        )
    except HTTPException as exc:
        return _detail(exc, "AI sual yaranmadı.")
    except Exception:
        return BrainActionResult(answer="AI sual yaranmadı.", spoken_text="AI sual yaranmadı.")
    items = []
    for q in result.questions[:20]:
        items.append({
            "qtype": getattr(q.qtype, "value", q.qtype) or "mcq",
            "difficulty": q.difficulty or "medium",
            "stem": q.stem or "",
            "options": q.options,
            "points": q.points or 1,
            "explanation_text": q.explanation_text,
            "metadata": q.metadata,
        })
    if not items:
        return BrainActionResult(answer="AI sual qaytarmadı.", spoken_text="Sual yoxdur.")
    draft.email = json.dumps(items, ensure_ascii=False)
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{len(items)} AI sual hazırdır. Banka yazılsın?", "Yazım?", ["Bəli, yaz", "Ləğv et"])


async def _write_ai_questions(db, user, draft: RestDraft):
    from app.routers.question_bank import ai_commit_questions
    from app.schemas.ai_question_generate import AiCommitItem, AiCommitRequest

    try:
        raw = json.loads(draft.email or "[]")
        payload = AiCommitRequest(questions=[AiCommitItem(**row) for row in raw])
        result = await ai_commit_questions(payload, db, user)
    except HTTPException as exc:
        return _detail(exc, "AI suallar yazılmadı.")
    except Exception:
        return BrainActionResult(answer="AI suallar yazılmadı.", spoken_text="AI suallar yazılmadı.")
    return _done(f"{result.bank_created} AI sual banka yazıldı.", "/question-bank", "Sual bazası")


async def try_ai_brain_command(db, user, text):
    prefix = "aibrain:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = (
        re.search(r"ai\s*beyni|beyin", norm)
        and re.search(r"material|movzu|derslik|dest|test|numune|menbe|sual", norm)
        and re.search(r"yarat|elave|sil|emal|oxu|analiz|skan|banka|deyis|duzelt|yoxla|cevir|cixar|idxal|ise", norm)
    ) or _left_brain_start(norm)
    if pending is None and not start:
        if pending is None and re.search(r"ai\s*beyni", norm) and re.search(r"yukle|fayl|pdf|telegram|kod|sifre", norm):
            return BrainActionResult(answer="Fayl yükləmə və Telegram girişi bu səsdən bağlanıb.", spoken_text="Bağlıdır.")
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="AI Beyni yazısı olmadı.", spoken_text="Dayandırıldı.")
    draft = pending or RestDraft()
    if draft.role is None:
        draft.role = _brain_action(norm)
        if draft.role is None:
            return BrainActionResult(answer="Hansı AI Beyni yazısını edək?", spoken_text="Yazını deyin.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yaz", "beli sil", "beli yarat", "beli emal", "yaz", "sil", "yarat"):
        return await _write_ai_brain(db, user, draft)
    ask = await _fill_ai_brain(db, draft, text, prefix, pending)
    if ask:
        return ask
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name or draft.role} üçün AI Beyni yazısı edilsin?", "Edim?", ["Bəli, yaz", "Ləğv et"])


def _left_brain_start(norm: str) -> bool:
    return bool(
        (re.search(r"gozleyen", norm) and re.search(r"material", norm) and re.search(r"emal", norm))
        or (re.search(r"material|movzu|dersli|test|numune", norm) and re.search(r"deyis", norm))
        or (re.search(r"ai\s*beyni", norm) and re.search(r"sual", norm) and re.search(r"yarat", norm))
        or (re.search(r"dest", norm) and re.search(r"yeniden|ise\s*sal|duzelt", norm))
        or (re.search(r"test", norm) and re.search(r"yoxla|banka|numune", norm) and re.search(r"yeniden|yaz|cevir", norm))
        or (re.search(r"dersli", norm) and re.search(r"sehife|movzu|sekl", norm) and re.search(r"oxu|cixar|yaz|gizle|tesvir", norm))
        or (re.search(r"menbe", norm) and re.search(r"dersli", norm) and re.search(r"idxal", norm))
        or (re.search(r"numune", norm) and re.search(r"baza", norm))
        or (re.search(r"test", norm) and re.search(r"sual", norm) and re.search(r"duzelt", norm))
    )


def _brain_action(norm: str) -> str | None:
    if re.search(r"gozleyen", norm) and re.search(r"material", norm) and re.search(r"emal", norm):
        return "material_pending"
    if re.search(r"sual", norm) and re.search(r"yarat", norm) and re.search(r"beyni|ai\s*beyni", norm) and not re.search(r"dest", norm):
        return "brain_gen"
    if re.search(r"menbe", norm) and re.search(r"dersli", norm) and re.search(r"idxal", norm):
        return "source_import"
    if re.search(r"dersli", norm) and re.search(r"sehife", norm) and re.search(r"oxu", norm):
        return "book_page"
    if re.search(r"dersli", norm) and re.search(r"movzu", norm) and re.search(r"sekil", norm) and re.search(r"cixar", norm):
        return "book_both"
    if re.search(r"dersli", norm) and re.search(r"movzu", norm) and re.search(r"cixar", norm):
        return "book_topics"
    if re.search(r"dersli", norm) and re.search(r"sekil", norm) and re.search(r"cixar", norm):
        return "book_assets"
    if re.search(r"dest", norm) and re.search(r"sual", norm) and re.search(r"yeniden\s*yarat", norm):
        return "set_item_regen"
    if re.search(r"dest", norm) and re.search(r"sual", norm) and re.search(r"duzelt", norm):
        return "set_item_edit"
    if re.search(r"dest", norm) and re.search(r"yeniden|ise\s*sal", norm):
        return "set_retry"
    if re.search(r"test", norm) and re.search(r"yoxla", norm):
        return "test_recheck"
    if re.search(r"test", norm) and re.search(r"banka", norm):
        return "test_commit"
    if re.search(r"test", norm) and re.search(r"numune", norm) and re.search(r"cevir", norm):
        return "test_sample"
    if re.search(r"numune", norm) and re.search(r"baza", norm):
        return "sample_base"
    if re.search(r"test", norm) and re.search(r"sual", norm) and re.search(r"duzelt", norm):
        return "test_q_edit"
    if re.search(r"dersli", norm) and re.search(r"movzu", norm) and re.search(r"yaz|el", norm) and not re.search(r"cixar", norm):
        return "book_topics_manual"
    if re.search(r"dersli", norm) and re.search(r"sekl", norm) and re.search(r"gizle", norm):
        return "asset_hide"
    if re.search(r"dersli", norm) and re.search(r"sekl", norm) and re.search(r"tesvir", norm):
        return "asset_desc"
    if re.search(r"material", norm) and re.search(r"deyis", norm):
        return "material_edit"
    if re.search(r"movzu", norm) and re.search(r"deyis", norm) and not re.search(r"dersli", norm):
        return "topic_edit"
    if re.search(r"dersli", norm) and re.search(r"deyis", norm):
        return "book_edit"
    if re.search(r"test", norm) and re.search(r"deyis", norm):
        return "test_edit"
    if re.search(r"numune", norm) and re.search(r"deyis", norm):
        return "sample_edit"
    if re.search(r"menbe", norm) and re.search(r"elave|yarat", norm):
        return "source_add"
    if re.search(r"menbe", norm) and re.search(r"skan", norm):
        return "source_scan"
    if re.search(r"menbe", norm) and re.search(r"sil", norm):
        return "source_del"
    if re.search(r"movzu", norm) and re.search(r"yarat|elave", norm):
        return "topic_add"
    if re.search(r"movzu", norm) and re.search(r"sil", norm):
        return "topic_del"
    if re.search(r"material", norm) and re.search(r"emal", norm):
        return "material_proc"
    if re.search(r"material", norm) and re.search(r"sil", norm):
        return "material_del"
    if re.search(r"derslik", norm) and re.search(r"analiz", norm):
        return "book_an"
    if re.search(r"derslik", norm) and re.search(r"oxu|emal", norm):
        return "book_retry"
    if re.search(r"derslik", norm) and re.search(r"sil", norm):
        return "book_del"
    if re.search(r"dest", norm) and re.search(r"banka", norm):
        return "set_commit"
    if re.search(r"dest", norm) and re.search(r"yarat", norm):
        return "set_add"
    if re.search(r"dest", norm) and re.search(r"sil", norm):
        return "set_del"
    if re.search(r"test", norm) and re.search(r"emal|oxu", norm):
        return "test_retry"
    if re.search(r"test", norm) and re.search(r"sil", norm):
        return "test_del"
    if re.search(r"numune", norm) and re.search(r"emal|oxu", norm):
        return "sample_retry"
    if re.search(r"numune", norm) and re.search(r"sil", norm):
        return "sample_del"
    return None


async def _fill_ai_brain(db, draft: RestDraft, text: str, prefix: str, pending):
    raw = text.strip()
    norm = norm_az(text)
    if draft.role == "source_add":
        if draft.body is None:
            url = re.search(r"https?://\S+", text)
            if url:
                draft.body = url.group(0)[:1024]
            elif pending is not None and draft.stage == "url" and raw:
                draft.body = raw[:1024]
            else:
                draft.stage = "url"
                return _ask(prefix, draft, "Mənbə linkini yazın.", "Link?", ["Ləğv et"])
        draft.name = draft.body
        return None
    if draft.role == "topic_add":
        if draft.body is None:
            draft.body = _kind_of(norm) or (norm if pending is not None and draft.stage == "kind" else None)
            if draft.body not in {c for c, _l in _KINDS}:
                draft.stage = "kind"
                return _ask(prefix, draft, "Mövzu hansı imtahan növünə aiddir?", "Növ?", [lab for _c, lab in _KINDS])
        if draft.email is None:
            if pending is not None and draft.stage == "subject" and raw:
                draft.email = raw[:128]
            else:
                draft.stage = "subject"
                return _ask(prefix, draft, "Fənn adını yazın.", "Fənn?", ["Ləğv et"])
        if draft.name is None:
            if pending is not None and draft.stage == "title" and raw:
                draft.name = raw[:512]
            else:
                draft.stage = "title"
                return _ask(prefix, draft, "Mövzu adını yazın.", "Mövzu?", ["Ləğv et"])
        num = re.search(r"\b([1-9]|1[01])\b", text)
        if draft.from_q is None and num:
            draft.from_q = int(num.group(1))
        return None
    if draft.role == "set_add":
        if draft.name is None:
            if pending is not None and draft.stage == "title" and raw:
                draft.name = raw[:255]
            else:
                draft.stage = "title"
                return _ask(prefix, draft, "Dəstin adını yazın.", "Ad?", ["Ləğv et"])
        if draft.body is None:
            draft.body = _format_of(norm) or ("buraxilis_9" if pending is not None and draft.stage == "fmt" and "buraxilis" in norm else None)
            if draft.body not in {c for c, _l in _FORMATS}:
                draft.stage = "fmt"
                return _ask(prefix, draft, "Hansı format?", "Format?", [lab for _c, lab in _FORMATS])
        if draft.email is None:
            draft.email = "ru" if re.search(r"\bru\b|rus", norm) else "az"
        if draft.from_q is None:
            num = re.search(r"\b([1-9]|1[01])\b", text)
            if num:
                draft.from_q = int(num.group(1))
            elif draft.body == "buraxilis_9":
                draft.from_q = 9
            elif draft.body == "monitorinq_iv":
                draft.from_q = 4
            elif draft.body == "monitorinq_vi":
                draft.from_q = 6
            else:
                draft.stage = "grade"
                return _ask(prefix, draft, "Sinifi yazın.", "Sinif?", ["9", "10", "11", "Ləğv et"])
        if draft.body in ("serbest", "serbest_1", "blok") and draft.password is None:
            hit = next((code for code, lab in _SUBJECTS if code in norm or norm_az(lab) in norm), None)
            if hit:
                draft.password = hit
            else:
                draft.stage = "subject"
                return _ask(prefix, draft, "Hansı fənn?", "Fənn?", [lab for _c, lab in _SUBJECTS])
        return None
    if draft.role == "material_pending":
        draft.name = "Gözləyən materiallar"
        return None
    if draft.role == "brain_gen":
        if draft.body is None:
            draft.body = _kind_of(norm) or (norm if pending is not None and draft.stage == "kind" else None)
            if draft.body not in {c for c, _l in _KINDS}:
                draft.stage = "kind"
                return _ask(prefix, draft, "Sual hansı imtahan növünə aiddir?", "Növ?", [lab for _c, lab in _KINDS])
        if draft.email is None:
            if pending is not None and draft.stage == "subject" and raw:
                draft.email = raw[:128]
            else:
                draft.stage = "subject"
                return _ask(prefix, draft, "Fənn adını yazın.", "Fənn?", ["Ləğv et"])
        if draft.from_q is None:
            num = re.search(r"\b([1-9]|1[0-9]|20)\b", text)
            if num and pending is not None and draft.stage == "count":
                draft.from_q = int(num.group(1))
            else:
                draft.from_q = 5
        draft.name = f"{draft.email} · {draft.from_q} sual"
        return None
    model, label = _brain_rows(draft.role)
    rows = list((await db.scalars(select(model).order_by(model.id.desc()).limit(20))).all())
    if draft.order_id is None:
        hits = _pick_hits(rows, text if pending is None or draft.stage == "who" else "", label)
        if len(hits) == 1:
            draft.order_id = hits[0].id
            draft.name = label(hits[0])
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = label(rows[0])
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Siyahı boşdur.", spoken_text="Siyahı boşdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansını seçək?", "Hansı?", [f"{label(r)} №{r.id}" for r in rows[:6]])
    if draft.role in ("set_item_edit", "set_item_regen") and draft.student_id is None:
        items = list((await db.scalars(select(AiBrainSetItem).where(AiBrainSetItem.set_id == int(draft.order_id)).order_by(AiBrainSetItem.number))).all())
        num = re.search(r"\b(\d{1,3})\b", text)
        if pending is not None and draft.stage == "item" and num:
            hit = next((r for r in items if r.number == int(num.group(1)) or r.id == int(num.group(1))), None)
            if hit:
                draft.student_id = hit.id
        elif len(items) == 1:
            draft.student_id = items[0].id
        if draft.student_id is None:
            if not items:
                return BrainActionResult(answer="Dəstdə sual yoxdur.", spoken_text="Sual yoxdur.")
            draft.stage = "item"
            return _ask(prefix, draft, "Hansı dəst sualını seçək?", "Sual?", [f"Sual №{r.number}" for r in items[:6]])
    if draft.role == "source_import" and draft.student_id is None:
        items = list((await db.scalars(select(AiBrainSourceItem).where(AiBrainSourceItem.source_id == int(draft.order_id)).order_by(AiBrainSourceItem.id))).all())
        hits = _pick_hits(items, text if pending is not None and draft.stage == "item" else "", lambda r: r.title)
        if len(hits) == 1:
            draft.student_id = hits[0].id
            draft.name = hits[0].title
            draft.password = hits[0].sector or "az"
            draft.email = hits[0].subject
            draft.from_q = hits[0].grade_level
        elif len(items) == 1:
            draft.student_id = items[0].id
            draft.name = items[0].title
            draft.password = items[0].sector or "az"
            draft.email = items[0].subject
            draft.from_q = items[0].grade_level
        if draft.student_id is None:
            if not items:
                return BrainActionResult(answer="Mənbədə dərslik yoxdur.", spoken_text="Dərslik yoxdur.")
            draft.stage = "item"
            return _ask(prefix, draft, "Hansı dərslik idxal olunsun?", "Dərslik?", [r.title for r in items[:6]])
    if draft.role == "book_page" and draft.from_q is None:
        num = re.search(r"\b([1-9]\d{0,3})\b", text)
        if pending is not None and draft.stage == "page" and num:
            draft.from_q = int(num.group(1))
        else:
            draft.stage = "page"
            return _ask(prefix, draft, "Hansı səhifə yenidən oxunsun?", "Səhifə?", ["1", "Ləğv et"])
    if draft.role in ("material_edit", "topic_edit", "book_edit", "sample_edit", "set_item_edit") and draft.body is None:
        if pending is not None and draft.stage == "name" and raw:
            draft.body = raw[:512]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Yeni adı və ya mətni yazın.", "Yeni mətn?", ["Ləğv et"])
    if draft.role == "test_edit" and draft.from_q is None:
        num = re.search(r"\b([1-9]|1[01])\b", text)
        if pending is not None and draft.stage == "grade" and num:
            draft.from_q = int(num.group(1))
        else:
            draft.stage = "grade"
            return _ask(prefix, draft, "Testin yeni sinfini yazın.", "Sinif?", ["9", "10", "11", "Ləğv et"])
    if draft.role == "test_q_edit" and draft.student_id is None:
        items = list((await db.scalars(select(AiBrainTestQuestion).where(AiBrainTestQuestion.test_id == int(draft.order_id)).order_by(AiBrainTestQuestion.order_no))).all())
        num = re.search(r"\b(\d{1,3})\b", text)
        if pending is not None and draft.stage == "item" and num:
            hit = next((r for r in items if r.order_no == int(num.group(1)) or r.id == int(num.group(1))), None)
            if hit:
                draft.student_id = hit.id
        elif len(items) == 1:
            draft.student_id = items[0].id
        if draft.student_id is None:
            if not items:
                return BrainActionResult(answer="Testdə sual yoxdur.", spoken_text="Sual yoxdur.")
            draft.stage = "item"
            return _ask(prefix, draft, "Hansı test sualını düzəldək?", "Sual?", [f"Sual №{r.order_no}" for r in items[:6]])
    if draft.role in ("asset_hide", "asset_desc") and draft.student_id is None:
        items = list((await db.scalars(select(AiBrainAsset).where(AiBrainAsset.book_id == int(draft.order_id)).order_by(AiBrainAsset.id.desc()).limit(12))).all())
        hits = _pick_hits(items, text if pending is not None and draft.stage == "item" else "", lambda r: r.title or f"Şəkil {r.id}")
        if len(hits) == 1:
            draft.student_id = hits[0].id
            draft.name = hits[0].title or f"Şəkil {hits[0].id}"
        elif len(items) == 1:
            draft.student_id = items[0].id
            draft.name = items[0].title or f"Şəkil {items[0].id}"
        if draft.student_id is None:
            if not items:
                return BrainActionResult(answer="Dərslik şəkli yoxdur.", spoken_text="Şəkil yoxdur.")
            draft.stage = "item"
            return _ask(prefix, draft, "Hansı şəkli seçək?", "Şəkil?", [(r.title or f"Şəkil {r.id}") for r in items[:6]])
    if draft.role in ("test_q_edit", "book_topics_manual", "asset_desc") and draft.body is None:
        if pending is not None and draft.stage == "name" and raw:
            draft.body = raw[:2000]
        else:
            draft.stage = "name"
            ask = "Yeni sual mətnini yazın." if draft.role == "test_q_edit" else "Mövzu adlarını vergüllə yazın." if draft.role == "book_topics_manual" else "Şəklin təsvirini yazın."
            return _ask(prefix, draft, ask, "Mətn?", ["Ləğv et"])
    if draft.role == "source_import":
        if not draft.email:
            hit = next((code for code, lab in _SUBJECTS if code in norm or norm_az(lab) in norm), None)
            if pending is not None and draft.stage == "subject" and hit:
                draft.email = hit
            elif pending is not None and draft.stage == "subject" and raw:
                draft.email = "riyaziyyat" if "riyaz" in norm else raw[:32]
            else:
                draft.stage = "subject"
                return _ask(prefix, draft, "Dərsliyin fənnini yazın.", "Fənn?", [lab for _c, lab in _SUBJECTS])
        if draft.from_q is None:
            num = re.search(r"\b([1-9]|1[01])\b", text)
            if pending is not None and draft.stage == "grade" and num:
                draft.from_q = int(num.group(1))
            else:
                draft.stage = "grade"
                return _ask(prefix, draft, "Dərsliyin sinfini yazın.", "Sinif?", ["9", "10", "11", "Ləğv et"])
        draft.password = draft.password or "az"
    return None


def _brain_rows(action: str):
    if action.startswith("material"):
        return AiBrainMaterial, lambda r: r.title
    if action.startswith("topic"):
        return AiBrainTopic, lambda r: r.topic_title
    if action.startswith("book") or action.startswith("asset"):
        return AiBrainBook, lambda r: r.title
    if action.startswith("set"):
        return AiBrainSet, lambda r: r.title
    if action.startswith("test"):
        return AiBrainTest, lambda r: r.title
    if action.startswith("sample"):
        return AiBrainSample, lambda r: r.title
    return AiBrainSource, lambda r: r.name


async def _write_ai_brain(db, user, draft: RestDraft):
    try:
        if draft.role == "source_add":
            from app.routers.ai_brain_sources import add_source
            from app.schemas.ai_brain import AiBrainSourceCreate

            await add_source(AiBrainSourceCreate(url=draft.body or ""), db, user)
            return _done("Mənbə əlavə olundu.", "/ai-brain", "AI Beyni")
        if draft.role == "source_scan":
            from app.routers.ai_brain_sources import rescan_source

            await rescan_source(int(draft.order_id), db, user)
            return _done("Mənbə skan olundu.", "/ai-brain", "AI Beyni")
        if draft.role == "source_del":
            from app.routers.ai_brain_sources import delete_source

            await delete_source(int(draft.order_id), db, user)
            return _done("Mənbə silindi.", "/ai-brain", "AI Beyni")
        if draft.role == "topic_add":
            from app.routers.ai_brain import create_topic
            from app.schemas.ai_brain import AiBrainTopicCreate

            await create_topic(
                AiBrainTopicCreate(exam_kind=draft.body or "buraxilis_9", grade_level=draft.from_q, subject_name=draft.email or "Fənn", topic_title=draft.name or "Mövzu"),
                db,
                user,
            )
            return _done("Mövzu yaradıldı.", "/ai-brain", "AI Beyni")
        if draft.role == "topic_del":
            from app.routers.ai_brain import delete_topic

            await delete_topic(int(draft.order_id), db, user)
            return _done("Mövzu silindi.", "/ai-brain", "AI Beyni")
        if draft.role == "material_proc":
            from app.routers.ai_brain import process_material_endpoint

            await process_material_endpoint(int(draft.order_id), db, user)
            return _done("Material emal olundu.", "/ai-brain", "AI Beyni")
        if draft.role == "material_del":
            from app.routers.ai_brain import delete_material

            await delete_material(int(draft.order_id), db, user)
            return _done("Material silindi.", "/ai-brain", "AI Beyni")
        if draft.role == "book_an":
            from app.routers.ai_brain_books import reanalyze_book

            await reanalyze_book(int(draft.order_id), db, user)
            return _done("Dərslik analizi başladı.", "/ai-brain", "AI Beyni")
        if draft.role == "book_retry":
            from app.routers.ai_brain_books import retry_book

            await retry_book(int(draft.order_id), db, user)
            return _done("Dərslik yenidən oxunur.", "/ai-brain", "AI Beyni")
        if draft.role == "book_del":
            from app.routers.ai_brain_books import delete_book

            await delete_book(int(draft.order_id), db, user)
            return _done("Dərslik silindi.", "/ai-brain", "AI Beyni")
        if draft.role == "set_add":
            from app.routers.ai_brain_sets import create_set
            from app.schemas.ai_brain import AiBrainSetCreate, AiBrainSetSubjectIn

            subjects = []
            if draft.password:
                subjects = [AiBrainSetSubjectIn(code="fenn_1", title=draft.password, subject=draft.password, count=10)]
            await create_set(
                AiBrainSetCreate(title=draft.name or "Dəst", format=draft.body or "buraxilis_9", sector=draft.email or "az", grade_level=int(draft.from_q or 9), subjects=subjects),
                db,
                user,
            )
            return _done("Sual dəsti yaradıldı.", "/ai-brain", "AI Beyni")
        if draft.role == "set_commit":
            from app.routers.ai_brain_sets import commit_set
            from app.schemas.ai_brain import AiBrainSetCommit

            await commit_set(int(draft.order_id), AiBrainSetCommit(only_approved=False), db, user)
            return _done("Dəst banka yazıldı.", "/ai-brain", "AI Beyni")
        if draft.role == "set_del":
            from app.routers.ai_brain_sets import delete_set

            await delete_set(int(draft.order_id), db, user)
            return _done("Dəst silindi.", "/ai-brain", "AI Beyni")
        if draft.role == "test_retry":
            from app.routers.ai_brain_tests import retry_test

            await retry_test(int(draft.order_id), db, user)
            return _done("Test yenidən emal olunur.", "/ai-brain", "AI Beyni")
        if draft.role == "test_del":
            from app.routers.ai_brain_tests import delete_test

            await delete_test(int(draft.order_id), db, user)
            return _done("Test silindi.", "/ai-brain", "AI Beyni")
        if draft.role == "sample_retry":
            from app.routers.ai_brain_samples import retry_sample

            await retry_sample(int(draft.order_id), db, user)
            return _done("Nümunə yenidən emal olunur.", "/ai-brain", "AI Beyni")
        if draft.role == "sample_del":
            from app.routers.ai_brain_samples import delete_sample

            await delete_sample(int(draft.order_id), db, user)
            return _done("Nümunə silindi.", "/ai-brain", "AI Beyni")
        if draft.role == "material_pending":
            from app.routers.ai_brain import process_pending_materials

            rows = await process_pending_materials(None, db, user)
            return _done(f"{len(rows)} gözləyən material emal olundu.", "/ai-brain", "AI Beyni")
        if draft.role == "brain_gen":
            from app.routers.ai_brain import generate_brain_questions
            from app.schemas.ai_brain import BrainGenerateRequest, BrainGenerateSubjectSpec

            out = await generate_brain_questions(
                BrainGenerateRequest(
                    exam_kind=draft.body or "buraxilis_9",
                    subjects=[BrainGenerateSubjectSpec(subject_name=draft.email or "Riyaziyyat", count=int(draft.from_q or 5))],
                ),
                db,
                user,
            )
            return BrainActionResult(answer=f"{len(out.questions)} AI Beyni sualı hazırdır. Banka yazılmadı.", spoken_text="Suallar hazırdır.")
        if draft.role == "material_edit":
            from app.routers.ai_brain import update_material
            from app.schemas.ai_brain import AiBrainMaterialUpdate

            await update_material(int(draft.order_id), AiBrainMaterialUpdate(title=(draft.body or "").strip()), db, user)
            return _done("Material dəyişdi.", "/ai-brain", "AI Beyni")
        if draft.role == "topic_edit":
            from app.routers.ai_brain import update_topic
            from app.schemas.ai_brain import AiBrainTopicUpdate

            await update_topic(int(draft.order_id), AiBrainTopicUpdate(topic_title=(draft.body or "").strip()), db, user)
            return _done("Mövzu dəyişdi.", "/ai-brain", "AI Beyni")
        if draft.role == "book_edit":
            from app.routers.ai_brain_books import update_book
            from app.schemas.ai_brain import AiBrainBookUpdate

            await update_book(int(draft.order_id), AiBrainBookUpdate(title=(draft.body or "").strip()), db, user)
            return _done("Dərslik dəyişdi.", "/ai-brain", "AI Beyni")
        if draft.role == "test_edit":
            from app.routers.ai_brain_tests import update_test
            from app.schemas.ai_brain import AiBrainTestUpdate

            await update_test(int(draft.order_id), AiBrainTestUpdate(grade_level=int(draft.from_q or 9)), db, user)
            return _done("Test dəyişdi.", "/ai-brain", "AI Beyni")
        if draft.role == "sample_edit":
            from app.routers.ai_brain_samples import update_sample
            from app.schemas.ai_brain import AiBrainSampleUpdate

            await update_sample(int(draft.order_id), AiBrainSampleUpdate(title=(draft.body or "").strip()), db, user)
            return _done("Nümunə dəyişdi.", "/ai-brain", "AI Beyni")
        if draft.role == "set_retry":
            from app.routers.ai_brain_sets import retry_set

            await retry_set(int(draft.order_id), db, user)
            return _done("Dəst yenidən işə salındı.", "/ai-brain", "AI Beyni")
        if draft.role == "set_item_edit":
            from app.routers.ai_brain_sets import update_item
            from app.schemas.ai_brain import AiBrainSetItemUpdate

            await update_item(int(draft.student_id), AiBrainSetItemUpdate(stem=(draft.body or "").strip()), db, user)
            return _done("Dəst sualı düzəldi.", "/ai-brain", "AI Beyni")
        if draft.role == "set_item_regen":
            from app.routers.ai_brain_sets import regenerate_item

            await regenerate_item(int(draft.student_id), db, user)
            return _done("Dəst sualı yenidən yaradılır.", "/ai-brain", "AI Beyni")
        if draft.role == "test_recheck":
            from app.routers.ai_brain_tests import recheck_flagged

            await recheck_flagged(int(draft.order_id), db, user)
            return _done("Test yenidən yoxlanır.", "/ai-brain", "AI Beyni")
        if draft.role == "test_commit":
            from app.routers.ai_brain_tests import commit_questions
            from app.schemas.ai_brain import AiBrainTestCommit

            ids = list((await db.scalars(select(AiBrainTestQuestion.id).where(AiBrainTestQuestion.test_id == int(draft.order_id)))).all())
            if not ids:
                return BrainActionResult(answer="Testdə banka yazılacaq sual yoxdur.", spoken_text="Sual yoxdur.")
            out = await commit_questions(int(draft.order_id), AiBrainTestCommit(question_ids=ids), db, user)
            created = int((out or {}).get("created") or 0)
            return _done(f"{created} test sualı banka yazıldı.", "/ai-brain", "AI Beyni")
        if draft.role == "test_sample":
            from app.routers.ai_brain_tests import test_to_sample

            await test_to_sample(int(draft.order_id), db, user)
            return _done("Test nümunəyə çevrildi.", "/ai-brain", "AI Beyni")
        if draft.role == "book_page":
            from app.routers.ai_brain_books import reread_page

            await reread_page(int(draft.order_id), int(draft.from_q or 1), False, db, user)
            return _done("Dərslik səhifəsi yenidən oxundu.", "/ai-brain", "AI Beyni")
        if draft.role in ("book_topics", "book_both"):
            from app.routers.ai_brain_books import reextract_topics

            await reextract_topics(int(draft.order_id), db, user)
            if draft.role == "book_both":
                return _done("Dərslik mövzuları yenidən çıxarılır. Şəkillər mövzular hazır olandan sonra çıxarıla bilər.", "/ai-brain", "AI Beyni")
            return _done("Dərslik mövzuları yenidən çıxarılır.", "/ai-brain", "AI Beyni")
        if draft.role == "book_assets":
            from app.routers.ai_brain_books import reextract_assets

            await reextract_assets(int(draft.order_id), db, user)
            return _done("Dərslik şəkilləri yenidən çıxarılır.", "/ai-brain", "AI Beyni")
        if draft.role == "source_import":
            from app.routers.ai_brain_sources import import_items
            from app.schemas.ai_brain import AiBrainImportItem, AiBrainImportRequest

            out = await import_items(
                int(draft.order_id),
                AiBrainImportRequest(
                    items=[AiBrainImportItem(id=int(draft.student_id), sector=draft.password or "az", subject=draft.email or "riyaziyyat", grade_level=int(draft.from_q or 9), title=draft.name)],
                    target="book",
                ),
                db,
                user,
            )
            return _done(f"{out.created} dərslik idxal olundu.", "/ai-brain", "AI Beyni")
        if draft.role == "sample_base":
            from app.routers.ai_brain_samples import sample_to_base

            await sample_to_base(int(draft.order_id), db, user)
            return _done("Nümunə ümumi bazaya qoyuldu.", "/ai-brain", "AI Beyni")
        if draft.role == "test_q_edit":
            from app.routers.ai_brain_tests import update_question
            from app.schemas.ai_brain import AiBrainTestQuestionUpdate

            await update_question(int(draft.student_id), AiBrainTestQuestionUpdate(stem=(draft.body or "").strip()), db, user)
            return _done("Test sualı düzəldi.", "/ai-brain", "AI Beyni")
        if draft.role == "book_topics_manual":
            from app.routers.ai_brain_books import replace_topics
            from app.schemas.ai_brain import AiBrainBookTopicIn, AiBrainBookTopicsUpdate

            titles = [part.strip() for part in (draft.body or "").split(",") if part.strip()]
            await replace_topics(int(draft.order_id), AiBrainBookTopicsUpdate(items=[AiBrainBookTopicIn(title=title, start_page=1) for title in titles]), db, user)
            return _done(f"{len(titles)} dərslik mövzusu yazıldı.", "/ai-brain", "AI Beyni")
        if draft.role == "asset_hide":
            from app.routers.ai_brain_books import update_asset
            from app.schemas.ai_brain import AiBrainAssetUpdate

            await update_asset(int(draft.student_id), AiBrainAssetUpdate(hidden=True), db, user)
            return _done("Dərslik şəkli gizlədildi.", "/ai-brain", "AI Beyni")
        if draft.role == "asset_desc":
            from app.routers.ai_brain_books import update_asset
            from app.schemas.ai_brain import AiBrainAssetUpdate

            await update_asset(int(draft.student_id), AiBrainAssetUpdate(description=(draft.body or "").strip()), db, user)
            return _done("Dərslik şəklinin təsviri dəyişdi.", "/ai-brain", "AI Beyni")
    except HTTPException as exc:
        return _detail(exc, "AI Beyni yazısı olmadı.")
    except Exception:
        return BrainActionResult(answer="AI Beyni yazısı olmadı.", spoken_text="Yazılmadı.")
    return BrainActionResult(answer="Bu AI Beyni yazısı tanınmadı.", spoken_text="Tanınmadı.")


async def try_ai_commands(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    for fn in (try_ai_question_command, try_ai_brain_command):
        res = await fn(db, user, text)
        if res is not None:
            return res
    return None
