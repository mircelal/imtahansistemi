"""Ümumi beyin: «imtahan yarat» — növ, sinif, variant və düzgün cavablar."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AnswerKey, Course, User, UserRole
from app.schemas.exams import BookletAnswerSeed, ExamCreate
from app.services.answer_key_validation import validate_answer_key_item
from app.services.exam_score_rules import get_rule
from app.services.brain_set_command import ordinal
from app.services.voice_brain_tools import BrainActionResult, norm_az

_PENDING = "examcreate:"
_CREATE_RE = re.compile(r"\b(imtahan\w*\s+yarat|yeni\s+imtahan|imtahan\s+yarad)")
_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_CONFIRM = {"beli", "beli yarat", "yarat", "tesdiq", "tesdiqle", "hə", "he", "ok"}
_SKIP_KEYS = re.compile(r"cavablar\w*\s+sonra|sonra\s+yaz")
_GRADE_WORDS = {
    "bir": 1, "iki": 2, "uc": 3, "dord": 4, "bes": 5, "alti": 6,
    "yeddi": 7, "sekkiz": 8, "doqquz": 9, "on": 10, "on bir": 11,
}
_TYPE_CHIPS = [
    "VI sinif monitorinq",
    "IV sinif monitorinq",
    "6 fənn sınağı",
    "4 fənn sınağı",
    "9-cu sinif buraxılış",
    "10-cu sinif buraxılış",
    "11-ci sinif buraxılış",
    "Blok",
]
_LETTER_WORDS = {"a": "A", "be": "B", "b": "B", "ce": "C", "c": "C", "de": "D", "d": "D", "e": "E"}


@dataclass
class ExamDraft:
    slug: str | None = None
    grade: int | None = None
    variants: list[str] = field(default_factory=list)
    keys: dict[str, dict[str, str]] = field(default_factory=dict)
    title: str | None = None
    course_id: int | None = None
    skip_keys: bool = False
    stage: str = "type"


def looks_like_create(text: str) -> bool:
    return bool(_CREATE_RE.search(norm_az(text)))


def _grade_of(norm: str) -> int | None:
    m = re.search(r"\b(1[01]|[1-9])\s*(?:ci|cu|nci|ncu|uncu)?\s*sinif", norm)
    if m:
        return int(m.group(1))
    for word, num in sorted(_GRADE_WORDS.items(), key=lambda x: -len(x[0])):
        if re.search(rf"\b{word}\s+sinif", norm):
            return num
    return None


def parse_type(text: str, grade: int | None = None) -> tuple[str | None, int | None, bool]:
    """Slug, sinif, və «6 monitorinq» kimi iki mənalı seçim."""
    norm = norm_az(text)
    g = grade or _grade_of(norm)
    if re.search(r"\b6\s*fenn|\bfenn\s*6|\bmonitorinq\s*6\b", norm) and "vi" not in norm and "alti" not in norm:
        if re.search(r"\b6\s*fenn|\bfenn", norm):
            return "monitorinq_6", g or 6, False
    if re.search(r"\b4\s*fenn|\bfenn\s*4", norm):
        return "monitorinq_4", g or 4, False
    if re.search(r"\bblok\b", norm):
        return "blok", g, False
    if re.search(r"\bburaxil", norm):
        if g in (9, 10, 11):
            return {9: "buraxilis_9", 10: "buraxilis_10", 11: "buraxilis_11_format"}[g], g, False
        return None, g, False
    if re.search(r"\bserbest\s*([1-4])\b", norm):
        n = re.search(r"\bserbest\s*([1-4])\b", norm).group(1)
        return f"serbest_{n}", g, False
    arti_vi = re.search(r"\b(monitorinq\s*vi|vi\s*sinif|alti\s+sinif\s+monitorinq)\b", norm)
    arti_iv = re.search(r"\b(monitorinq\s*iv|iv\s*sinif|dord\s+sinif\s+monitorinq)\b", norm)
    if arti_vi or (g == 6 and "monitorinq" in norm and "fenn" not in norm):
        return "monitorinq_vi", 6, False
    if arti_iv or (g == 4 and "monitorinq" in norm and "fenn" not in norm):
        return "monitorinq_iv", 4, False
    if "monitorinq" in norm and g == 6:
        return None, 6, True
    if "6 monitorinq" in norm or "monitorinq 6" in norm:
        return None, 6, True
    if "monitorinq" in norm and g is None:
        return None, None, True
    return None, g, False


def parse_variants(text: str) -> list[str]:
    norm = norm_az(text)
    found: list[str] = []
    for m in re.finditer(r"\bvariant\w*\s*([a-d])\b|\b([a-d])\s+variant", norm):
        token = (m.group(1) or m.group(2) or "").upper()
        if token and token not in found:
            found.append(token)
    if re.search(r"\bvariant", norm):
        for ch in re.findall(r"\b([a-d])\b", norm):
            up = ch.upper()
            if up not in found:
                found.append(up)
    return found


def _kinds(slug: str) -> dict[int, str]:
    rule = get_rule(slug)
    out: dict[int, str] = {}
    if rule is None:
        return out
    for run in rule.kind_runs:
        qtype = str(run.get("qtype") or "mcq")
        for n in range(int(run["from_q"]), int(run["to_q"]) + 1):
            if qtype == "mcq" and run.get("multi"):
                out[n] = "mcq_multi"
            elif qtype == "choice_group":
                out[n] = f"choice_group@{int(run.get('parts') or 4)}x{int(run.get('choices') or 2)}"
            elif qtype == "essay":
                out[n] = "essay"
            elif qtype == "grid_in":
                out[n] = "grid_in@6"
            else:
                out[n] = "mcq"
    return out


def _special_hint(slug: str) -> str:
    kinds = _kinds(slug)
    essay = [str(n) for n, k in kinds.items() if k == "essay"]
    grid = [str(n) for n, k in kinds.items() if k.startswith("grid_in")]
    group = [str(n) for n, k in kinds.items() if k.startswith("choice_group")]
    bits = []
    if essay:
        bits.append("yazılı " + ", ".join(essay) + " üçün tire")
    if grid:
        bits.append("rəqəm " + ", ".join(grid))
    if group:
        bits.append("uyğunluq " + ", ".join(group) + " üçün bir neçə hərf")
    return ("; ".join(bits) + ". ") if bits else ""


def parse_answers(text: str, slug: str, variants: list[str]) -> dict[str, dict[int, str]]:
    rule = get_rule(slug)
    if rule is None or not variants:
        return {}
    count = rule.question_count
    kinds = _kinds(slug)
    raw = text or ""
    chunks: dict[str, str] = {}
    parts = re.split(r"(?i)\b(?:variant\s*)?([A-D])\s*(?:variant[ıi]?)?\s*[:\-]", raw)
    if len(parts) >= 3:
        for i in range(1, len(parts) - 1, 2):
            chunks[parts[i].upper()] = parts[i + 1]
    elif len(variants) == 1:
        chunks[variants[0]] = raw
    out: dict[str, dict[int, str]] = {}
    for variant, chunk in chunks.items():
        if variant not in variants:
            continue
        numbered = _numbered(chunk, count)
        if len(numbered) == count:
            out[variant] = numbered
            continue
        letters = _compact_letters(chunk)
        if len(letters) == count and all(not k.startswith(("grid_in", "choice_group")) and k != "essay" for k in kinds.values()):
            out[variant] = {i + 1: letters[i] for i in range(count)}
    return out


def _numbered(chunk: str, count: int) -> dict[int, str]:
    found: dict[int, str] = {}
    for m in re.finditer(
        r"(?<!\d)(\d{1,3})\s*[:.)]?\s*(-|[A-Ea-e]{1,5}|\d+(?:[.,]\d+)?)",
        chunk,
    ):
        n = int(m.group(1))
        raw = m.group(2)
        if 1 <= n <= count and raw:
            found[n] = "-" if raw in "-—–" else raw.replace(",", ".").upper()
    if len(found) < count:
        tokens = [t for t in re.split(r"\s+", chunk.strip()) if t]
        letters: list[str] = []
        for tok in tokens:
            key = norm_az(tok)
            if key in _LETTER_WORDS:
                letters.append(_LETTER_WORDS[key])
            elif re.fullmatch(r"[A-Ea-e]", tok):
                letters.append(tok.upper())
        if len(letters) == count:
            return {i + 1: letters[i] for i in range(count)}
    return found


def _compact_letters(chunk: str) -> str:
    letters = re.sub(r"[^A-Ea-e]", "", chunk)
    return letters.upper()


def key_errors(slug: str, answers: dict[int, str]) -> str | None:
    rule = get_rule(slug)
    if rule is None:
        return "İmtahan növü tanınmadı."
    kinds = _kinds(slug)
    missing = [str(n) for n in range(1, rule.question_count + 1) if n not in answers]
    if missing:
        shown = ", ".join(missing[:8])
        extra = "…" if len(missing) > 8 else ""
        return f"Cavab çatışmır: {shown}{extra}."
    for n, raw in answers.items():
        try:
            validate_answer_key_item(
                question_number=n,
                correct_answer="" if raw == "-" else raw,
                points=1.0,
                question=None,
                options_per_question=rule.options_per_question,
                open_kind=None if kinds.get(n) == "mcq" else kinds.get(n),
            )
        except HTTPException as exc:
            return str(exc.detail)
    return None


def apply_text(draft: ExamDraft, text: str) -> ExamDraft:
    slug, grade, ambiguous = parse_type(text, draft.grade)
    if slug:
        draft.slug = slug
    if grade:
        draft.grade = grade
    if ambiguous and draft.slug is None:
        draft.stage = "type_choice"
    variants = parse_variants(text)
    if variants:
        draft.variants = variants
    title = re.search(r"(?i)(?:adı|adi|başlıq|basliq)\s*[:\-]?\s*(.+)$", text.strip())
    if title and len(title.group(1).strip()) >= 3 and not looks_like_create(title.group(1)):
        draft.title = title.group(1).strip()[:120]
    if _SKIP_KEYS.search(norm_az(text)):
        draft.skip_keys = True
    if draft.slug and draft.variants:
        parsed = parse_answers(text, draft.slug, draft.variants)
        for variant, answers in parsed.items():
            draft.keys[variant] = {str(k): v for k, v in answers.items()}
    rule = get_rule(draft.slug) if draft.slug else None
    if rule and draft.grade is None and len(rule.grades) == 1:
        draft.grade = rule.grades[0]
    return draft


def _ask(draft: ExamDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


def next_prompt(draft: ExamDraft) -> BrainActionResult | None:
    if draft.slug is None and (draft.stage == "type_choice" or draft.grade == 6):
        draft.stage = "type_choice"
        return _ask(
            draft,
            "6-cı sinif üçün hansı növ? VI sinif monitorinq, yoxsa 6 fənn sınağı?",
            "Hansı imtahan növü?",
            ["VI sinif monitorinq", "6 fənn sınağı"],
        )
    if not draft.slug:
        draft.stage = "type"
        if draft.grade in (9, 10, 11):
            label = {9: "9-cu sinif buraxılış", 10: "10-cu sinif buraxılış", 11: "11-ci sinif buraxılış"}[draft.grade]
            return _ask(draft, f"{draft.grade}-ci sinif üçün buraxılış, yoxsa blok?", "Hansı növ?", [label, "Blok"])
        return _ask(draft, "Hansı imtahan növü? Məsələn: VI sinif monitorinq.", "Hansı imtahan növü?", _TYPE_CHIPS)
    rule = get_rule(draft.slug)
    if rule is None:
        draft.slug = None
        return next_prompt(draft)
    if draft.grade is None:
        draft.stage = "grade"
        opts = [f"{g}-ci sinif" for g in rule.grades]
        return _ask(draft, f"{rule.name} üçün sinif deyin.", "Hansı sinif?", opts or ["6-cı sinif"])
    if draft.grade not in rule.grades:
        draft.grade = None
        return _ask(draft, f"Bu növ {', '.join(str(g) for g in rule.grades)} sinif üçündür.", "Sinif uyğun deyil.", [f"{g}-ci sinif" for g in rule.grades])
    if not draft.variants:
        draft.stage = "variants"
        return _ask(draft, "Kitabça variantı hansıdır? A, yoxsa A və B?", "Hansı variant?", ["Variant A", "Variant A və B"])
    if not draft.skip_keys:
        for variant in draft.variants:
            answers = {int(k): v for k, v in (draft.keys.get(variant) or {}).items()}
            err = key_errors(draft.slug, answers) if answers else f"{variant} variantının cavabları yoxdur."
            if err:
                draft.stage = "answers"
                hint = _special_hint(draft.slug)
                msg = (
                    f"{variant} variantı: {rule.question_count} sualın düzgün cavabını deyin. {hint}"
                    f"Nümunə: 1A 2B 3C. {err} Uzun açarı yazıb da göndərə bilərsiniz."
                )
                return _ask(draft, msg, f"{variant} variantının cavablarını deyin.", ["Cavabları sonra yazaram", "Ləğv et"])
    draft.stage = "confirm"
    key_note = "Cavab açarı sonra yazılacaq." if draft.skip_keys else "Cavab açarları tamdır."
    title = draft.title or rule.name
    msg = (
        f"{title}. {rule.name}, {ordinal(draft.grade)} sinif, {rule.question_count} sual, "
        f"variant {', '.join(draft.variants)}. {key_note} Yaradım?"
    )
    return _ask(draft, msg, "Yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _last_draft(db: AsyncSession, user: User) -> ExamDraft | None:
    from app.services.system_brain import unpack_message_content
    from app.models.entities import SystemBrainMessage

    row = await db.scalar(
        select(SystemBrainMessage).where(SystemBrainMessage.user_id == user.id).order_by(SystemBrainMessage.id.desc()).limit(1)
    )
    if row is None or "assistant" not in row.role:
        return None
    for card in unpack_message_content(row.content)[1]:
        to = str(card.get("to") or "")
        if card.get("kind") == "pending" and to.startswith(_PENDING):
            try:
                data = json.loads(to[len(_PENDING) :])
                return ExamDraft(**data)
            except (TypeError, ValueError):
                return None
    return None


async def _manager_course(db: AsyncSession, user: User) -> Course | BrainActionResult:
    rows = list((await db.scalars(select(Course).where(Course.manager_id == user.id, Course.is_active.is_(True)))).all())
    if not rows:
        return BrainActionResult(answer="Sizin aktiv kursunuz yoxdur, imtahan yaradıla bilməz.", spoken_text="Kurs tapılmadı.")
    if len(rows) > 1:
        names = ", ".join(c.name for c in rows[:6])
        return BrainActionResult(
            answer=f"Bir neçə kursunuz var: {names}. İmtahanı kurs panelindən yaradın.",
            spoken_text="Bir neçə kurs var.",
        )
    if not bool(rows[0].can_create_own_exams):
        return BrainActionResult(
            answer="Bu kursun öz imtahan yaratmaq icazəsi yoxdur.",
            spoken_text="İcazə yoxdur.",
        )
    return rows[0]


async def _create(db: AsyncSession, user: User, draft: ExamDraft) -> BrainActionResult:
    from app.routers.exams import create_exam

    rule = get_rule(draft.slug)
    if rule is None or draft.grade is None:
        return BrainActionResult(answer="İmtahan məlumatı natamamdır.", spoken_text="Natamamdır.")
    course_id = None
    if user.role == UserRole.MANAGER:
        course = await _manager_course(db, user)
        if isinstance(course, BrainActionResult):
            return course
        course_id = course.id
    elif user.role != UserRole.ADMIN:
        return BrainActionResult(answer="İmtahanı administrator və ya menecer yarada bilər.", spoken_text="İcazə yoxdur.")
    seeds: list[BookletAnswerSeed] = []
    if not draft.skip_keys:
        for variant in draft.variants:
            answers = {int(k): v for k, v in draft.keys[variant].items()}
            err = key_errors(rule.slug, answers)
            if err:
                return BrainActionResult(answer=err, spoken_text=err)
            for n, raw in sorted(answers.items()):
                seeds.append(BookletAnswerSeed(variant=variant, question_number=n, correct_answer="" if raw == "-" else raw))
    payload = ExamCreate(
        course_id=course_id,
        title=(draft.title or rule.name)[:255],
        question_count=rule.question_count,
        options_per_question=rule.options_per_question,
        columns_count=1,
        grade_level=draft.grade,
        score_rule_slug=rule.slug,
        exam_category=rule.category,
        content_mode="answer_key_only",
        delivery_mode="in_person",
        booklet_variants=list(draft.variants),
        initial_answer_keys=seeds or None,
    )
    try:
        created = await create_exam(payload, db, user)
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, str) else "İmtahan yaradılmadı."
        return BrainActionResult(answer=detail, spoken_text=detail)
    exam_id = int(created.id)
    saved = 0
    if seeds:
        saved = int(await db.scalar(select(func.count()).select_from(AnswerKey).where(AnswerKey.exam_id == exam_id)) or 0)
        expected = rule.question_count * len(draft.variants)
        if saved < expected:
            msg = f"İmtahan yaradıldı, amma cavab açarı tam yazılmadı ({saved}/{expected}). Açarı imtahan səhifəsindən yoxlayın."
            return BrainActionResult(
                answer=msg,
                spoken_text=msg,
                navigate_to=f"/exams/yarat?exam={exam_id}&wizardStep=2",
                navigate_label="Cavab açarı",
                cards=[{"kind": "exam", "title": payload.title, "subtitle": rule.name, "metric": "Açar natamam", "to": f"/exams/yarat?exam={exam_id}&wizardStep=2"}],
            )
    msg = f"İmtahan yaradıldı: {payload.title}. {rule.question_count} sual, variant {', '.join(draft.variants)}."
    if seeds:
        msg += f" {saved} cavab yazıldı."
    return BrainActionResult(
        answer=msg,
        spoken_text=msg,
        navigate_to=f"/exams/{exam_id}/dashboard",
        navigate_label="İmtahan",
            cards=[{"kind": "exam", "title": payload.title, "subtitle": f"{rule.name} · {ordinal(draft.grade)} sinif", "metric": "Aç →", "to": f"/exams/{exam_id}/dashboard"}],
    )


async def try_exam_create_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last_draft(db, user)
    starting = looks_like_create(text)
    if pending is None and not starting:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        if starting:
            return BrainActionResult(answer="İmtahanı administrator və ya menecer yarada bilər.", spoken_text="İcazə yoxdur.")
        return None
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="İmtahan yaradılması dayandırıldı.", spoken_text="Dayandırıldı.")
    draft = pending or ExamDraft()
    if pending is not None and pending.stage == "confirm" and (norm in _CONFIRM or norm.replace(" ", "") in {"beliyarat"}):
        return await _create(db, user, pending)
    draft = apply_text(draft, text)
    if draft.stage == "type_choice" and draft.slug is None:
        slug, grade, ambiguous = parse_type(text, draft.grade)
        if slug:
            draft.slug, draft.grade, draft.stage = slug, grade or draft.grade, "type"
        elif ambiguous:
            return next_prompt(draft)
    prompt = next_prompt(draft)
    if prompt is not None and draft.stage == "confirm" and pending is not None and pending.stage == "confirm" and norm in _CONFIRM:
        return await _create(db, user, draft)
    return prompt
