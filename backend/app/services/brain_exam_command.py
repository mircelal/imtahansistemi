"""Ümumi beyin: «imtahan yarat» — növ, sinif, variant və düzgün cavablar."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AnswerKey, Course, Exam, User, UserRole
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
    if pending is None:
        from app.services.brain_gap_commands import try_gap_commands

        gap_res = await try_gap_commands(db, user, text)
        if gap_res is not None:
            return gap_res
    if pending is None and not starting:
        key_res = await try_exam_key_command(db, user, text)
        if key_res is not None:
            return key_res
        from app.services.brain_ticket_command import try_ticket_sale_command

        sale_res = await try_ticket_sale_command(db, user, text)
        if sale_res is not None:
            return sale_res
        from app.services.brain_listing_state_command import try_listing_state_command

        state_res = await try_listing_state_command(db, user, text)
        if state_res is not None:
            return state_res
        from app.services.brain_listing_command import try_listing_command

        listing_res = await try_listing_command(db, user, text)
        if listing_res is not None:
            return listing_res
        from app.services.brain_grade_price_command import try_grade_price_command

        grade_res = await try_grade_price_command(db, user, text)
        if grade_res is not None:
            return grade_res
        from app.services.brain_batch_commands import try_batch_commands

        batch_res = await try_batch_commands(db, user, text)
        if batch_res is not None:
            return batch_res
        from app.services.brain_second_commands import try_second_commands

        second_res = await try_second_commands(db, user, text)
        if second_res is not None:
            return second_res
        from app.services.brain_third_commands import try_third_commands

        third_res = await try_third_commands(db, user, text)
        if third_res is not None:
            return third_res
        from app.services.brain_more_commands import try_more_commands

        more_res = await try_more_commands(db, user, text)
        if more_res is not None:
            return more_res
        from app.services.brain_edit_commands import try_edit_commands

        edit_res = await try_edit_commands(db, user, text)
        if edit_res is not None:
            return edit_res
        from app.services.brain_rest_commands import try_rest_commands

        rest_res = await try_rest_commands(db, user, text)
        if rest_res is not None:
            return rest_res
        from app.services.brain_price_command import try_price_command

        price_res = await try_price_command(db, user, text)
        if price_res is not None:
            return price_res
        from app.services.brain_exam_time_command import try_exam_time_command

        time_res = await try_exam_time_command(db, user, text)
        if time_res is not None:
            return time_res
        from app.services.brain_application_reject_command import try_application_reject_command

        reject_res = await try_application_reject_command(db, user, text)
        if reject_res is not None:
            return reject_res
        from app.services.brain_application_command import try_application_command

        app_res = await try_application_command(db, user, text)
        if app_res is not None:
            return app_res
        from app.services.brain_ticket_check_command import try_ticket_check_command

        check_res = await try_ticket_check_command(db, user, text)
        if check_res is not None:
            return check_res
        from app.services.brain_scan_command import try_scan_command

        scan_res = await try_scan_command(db, user, text)
        if scan_res is not None:
            return scan_res
        from app.services.brain_results_command import try_results_command

        results_res = await try_results_command(db, user, text)
        if results_res is not None:
            return results_res
        from app.services.brain_booklet_command import try_booklet_command

        booklet_res = await try_booklet_command(db, user, text)
        if booklet_res is not None:
            return booklet_res
        from app.services.brain_certificate_command import try_certificate_command

        cert_res = await try_certificate_command(db, user, text)
        if cert_res is not None:
            return cert_res
        from app.services.brain_sold_command import try_sold_command

        sold_res = await try_sold_command(db, user, text)
        if sold_res is not None:
            return sold_res
        from app.services.brain_answers_command import try_answers_command

        answers_res = await try_answers_command(db, user, text)
        if answers_res is not None:
            return answers_res
        from app.services.brain_essay_grade_command import try_essay_grade_command

        essay_grade = await try_essay_grade_command(db, user, text)
        if essay_grade is not None:
            return essay_grade
        from app.services.brain_essay_submit_command import try_essay_submit_command

        essay_sub = await try_essay_submit_command(db, user, text)
        if essay_sub is not None:
            return essay_sub
        from app.services.brain_essay_reopen_command import try_essay_reopen_command

        essay_re = await try_essay_reopen_command(db, user, text)
        if essay_re is not None:
            return essay_re
        from app.services.brain_essay_answer_command import try_essay_answer_command

        essay_ans = await try_essay_answer_command(db, user, text)
        if essay_ans is not None:
            return essay_ans
        from app.services.brain_essay_command import try_essay_command

        essay_res = await try_essay_command(db, user, text)
        if essay_res is not None:
            return essay_res
        from app.services.brain_scan_answer_command import try_scan_answer_command

        scan_fix = await try_scan_answer_command(db, user, text)
        if scan_fix is not None:
            return scan_fix
        from app.services.brain_student_answer_command import try_student_answer_command

        student_res = await try_student_answer_command(db, user, text)
        if student_res is not None:
            return student_res
        from app.services.brain_left_commands import try_left_commands

        left_res = await try_left_commands(db, user, text)
        if left_res is not None:
            return left_res
        from app.services.brain_first_commands import try_first_commands

        return await try_first_commands(db, user, text)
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


_KEY_PENDING = "examkey:"
_KEY_RE = re.compile(r"\b(cavab\s*acar\w*|acar\w*\s*(yaz|deyis|yenile)|duzgun\s+cavab)")
_KEY_CONFIRM = {"beli", "beli yaz", "yaz", "tesdiq", "tesdiqle", "he", "ok"}


@dataclass
class KeyDraft:
    exam_id: int | None = None
    title: str | None = None
    variant: str = "A"
    scope: str = ""
    patch: dict[str, str] = field(default_factory=dict)
    stage: str = "exam"


def looks_like_key(text: str) -> bool:
    return bool(_KEY_RE.search(norm_az(text))) and not looks_like_create(text)


def _key_ask(draft: KeyDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _KEY_PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last_key_draft(db: AsyncSession, user: User) -> KeyDraft | None:
    from app.models.entities import SystemBrainMessage
    from app.services.system_brain import unpack_message_content

    row = await db.scalar(
        select(SystemBrainMessage).where(SystemBrainMessage.user_id == user.id).order_by(SystemBrainMessage.id.desc()).limit(1)
    )
    if row is None or "assistant" not in row.role:
        return None
    for card in unpack_message_content(row.content)[1]:
        to = str(card.get("to") or "")
        if card.get("kind") == "pending" and to.startswith(_KEY_PENDING):
            try:
                return KeyDraft(**json.loads(to[len(_KEY_PENDING) :]))
            except (TypeError, ValueError):
                return None
    return None


async def _visible_exams(db: AsyncSession, user: User) -> list[Exam]:
    from app.services.voice_brain_tools import scoped_course_ids

    stmt = select(Exam).order_by(Exam.id.desc()).limit(40)
    cids = await scoped_course_ids(db, user)
    if cids is not None:
        if not cids:
            return []
        stmt = stmt.where(Exam.course_id.in_(cids))
    return list((await db.scalars(stmt)).all())


def _match_exams(exams: list[Exam], text: str) -> list[Exam]:
    norm = norm_az(text)
    if re.search(r"\bson\s+imtahan", norm):
        return exams[:1]
    id_hit = re.search(r"\b(?:imtahan\s*)?(?:nomre|no|№)?\s*(\d{1,6})\b", norm)
    if id_hit and ("imtahan" in norm or "nomre" in norm or "№" in text):
        found = [ex for ex in exams if ex.id == int(id_hit.group(1))]
        if found:
            return found
    hits = []
    for ex in exams:
        title = norm_az(ex.title)
        if title and title in norm:
            hits.append(ex)
    if hits:
        return hits
    words = [w for w in norm.split() if len(w) >= 4 and w not in {"cavab", "acari", "acarini", "variant", "imtahan", "deyis", "yaz"}]
    if not words:
        return []
    return [ex for ex in exams if all(w in norm_az(ex.title) for w in words[:3])]


def _scope_of(text: str) -> str:
    from app.services.blok_answer_scope import BLOK_ANSWER_SCOPES, normalize_block_scope

    raw = text.upper().replace(" ", "")
    for code, label in BLOK_ANSWER_SCOPES:
        if code.replace(" ", "") in raw or normalize_block_scope(text) == code:
            return code
        if norm_az(label) and norm_az(label) in norm_az(text):
            return code
    return ""


def _patch_answers(text: str, count: int) -> dict[int, str]:
    out: dict[int, str] = {}
    for m in re.finditer(
        r"(\d{1,3})\s*-?\s*(?:ci|cu|nci|ncu|uncu)?\s*sual\w*.{0,28}?([A-Ea-e]{1,5}|\d+(?:[.,]\d+)?|-)",
        text,
        re.I,
    ):
        n = int(m.group(1))
        if 1 <= n <= count:
            raw = m.group(2)
            out[n] = "-" if raw == "-" else raw.replace(",", ".").upper()
    if out:
        return out
    return _numbered(text, count)


async def _current_key(db: AsyncSession, exam: Exam, variant: str, scope: str) -> dict[int, str]:
    rows = (
        await db.scalars(
            select(AnswerKey).where(
                AnswerKey.exam_id == exam.id,
                AnswerKey.variant == variant,
                AnswerKey.block_scope == scope,
            )
        )
    ).all()
    return {int(r.question_number): str(r.correct_answer or "") for r in rows}


async def try_exam_key_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last_key_draft(db, user)
    starting = looks_like_key(text)
    if pending is None and not starting:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Cavab açarını administrator və ya menecer dəyişə bilər.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Cavab açarı dəyişmədi.", spoken_text="Dayandırıldı.")
    draft = pending or KeyDraft()
    if pending is not None and pending.stage == "confirm" and norm in _KEY_CONFIRM:
        return await _write_key(db, user, pending)

    exams = await _visible_exams(db, user)
    if draft.exam_id is None:
        hits = _match_exams(exams, text)
        if len(hits) == 1:
            draft.exam_id, draft.title = hits[0].id, hits[0].title
        elif len(hits) > 1:
            draft.stage = "exam"
            names = [f"{ex.title} №{ex.id}" for ex in hits[:6]]
            return _key_ask(draft, "Hansı imtahanın cavab açarı?", "Hansı imtahan?", names)
        else:
            draft.stage = "exam"
            if not exams:
                return BrainActionResult(answer="Dəyişmək üçün imtahan tapılmadı.", spoken_text="İmtahan yoxdur.")
            names = [f"{ex.title} №{ex.id}" for ex in exams[:6]]
            return _key_ask(draft, "Hansı imtahanın cavab açarını dəyişək?", "Hansı imtahan?", names)
    elif pending is not None and draft.stage == "exam":
        hits = [ex for ex in exams if f"{ex.title} №{ex.id}" == text.strip() or norm_az(ex.title) in norm]
        if len(hits) == 1:
            draft.exam_id, draft.title = hits[0].id, hits[0].title

    exam = await db.get(Exam, int(draft.exam_id))
    if exam is None:
        return BrainActionResult(answer="İmtahan tapılmadı.", spoken_text="İmtahan tapılmadı.")
    variants = parse_variants(text)
    if variants:
        draft.variant = variants[0]
    from app.services.blok_answer_scope import BLOK_ANSWER_SCOPES, exam_uses_blok_scopes

    if exam_uses_blok_scopes(exam) and not draft.scope:
        scope = _scope_of(text)
        if not scope:
            draft.stage = "scope"
            return _key_ask(draft, "BLOK üçün hansı qrup?", "Hansı qrup?", [code for code, _ in BLOK_ANSWER_SCOPES])
        draft.scope = scope
    patch = _patch_answers(text, int(exam.question_count or 0))
    if patch:
        draft.patch.update({str(k): v for k, v in patch.items()})
    if not draft.patch:
        draft.stage = "answers"
        return _key_ask(
            draft,
            f"{exam.title}, variant {draft.variant}: hansı sualın cavabı dəyişsin? Məsələn: 12-ci sual C. Bütün açarı da yaza bilərsiniz.",
            "Hansı cavab dəyişsin?",
            ["Ləğv et"],
        )
    draft.stage = "confirm"
    bits = ", ".join(f"{n} → {draft.patch[n] or '—'}" for n in sorted(draft.patch, key=int)[:8])
    extra = "" if len(draft.patch) <= 8 else f" və daha {len(draft.patch) - 8}"
    return _key_ask(
        draft,
        f"{exam.title}, variant {draft.variant}: {bits}{extra}. Yazım?",
        "Cavab açarını yazım?",
        ["Bəli, yaz", "Ləğv et"],
    )


async def _write_key(db: AsyncSession, user: User, draft: KeyDraft) -> BrainActionResult:
    from app.deps import ensure_exam_write
    from app.routers.exams import save_answer_key
    from app.schemas.exams import AnswerKeyItem
    from app.services.answer_key_validation import open_kind_map_for_exam
    from app.services.exam_lifecycle import assert_exam_content_editable

    if draft.exam_id is None:
        return BrainActionResult(answer="İmtahan seçilməyib.", spoken_text="İmtahan seçilməyib.")
    try:
        exam = await ensure_exam_write(int(draft.exam_id), user, db)
        assert_exam_content_editable(exam)
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, str) else "Cavab açarı yazılmadı."
        return BrainActionResult(answer=detail, spoken_text=detail)
    count = int(exam.question_count or 0)
    current = await _current_key(db, exam, draft.variant, draft.scope)
    merged = dict(current)
    for raw_n, raw_a in draft.patch.items():
        merged[int(raw_n)] = "" if raw_a == "-" else raw_a
    if len(merged) != count or any(n not in merged for n in range(1, count + 1)):
        return BrainActionResult(
            answer="Mövcud açar natamamdır. Bütün sualların cavabını birlikdə yazın.",
            spoken_text="Açar natamamdır.",
        )
    kinds = await open_kind_map_for_exam(db, exam)
    payload: list[AnswerKeyItem] = []
    for n in range(1, count + 1):
        answer = merged[n]
        try:
            validate_answer_key_item(
                question_number=n,
                correct_answer=answer,
                points=1.0,
                question=None,
                options_per_question=int(exam.options_per_question or 4),
                open_kind=kinds.get(n),
            )
        except HTTPException as exc:
            detail = exc.detail if isinstance(exc.detail, str) else f"Sual {n} uyğun deyil."
            return BrainActionResult(answer=str(detail), spoken_text=str(detail))
        payload.append(AnswerKeyItem(question_number=n, correct_answer=answer, points=1.0))
    try:
        await save_answer_key(exam.id, payload, draft.variant, draft.scope, db, user)
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, str) else "Cavab açarı yazılmadı."
        return BrainActionResult(answer=detail, spoken_text=detail)
    msg = f"{exam.title} üçün variant {draft.variant} cavab açarı yazıldı. {len(draft.patch)} sual dəyişdi."
    return BrainActionResult(
        answer=msg,
        spoken_text=msg,
        navigate_to=f"/exams/yarat?exam={exam.id}&wizardStep=2",
        navigate_label="Cavab açarı",
        cards=[{"kind": "exam", "title": exam.title, "subtitle": f"Variant {draft.variant}", "metric": "Açar →", "to": f"/exams/yarat?exam={exam.id}&wizardStep=2"}],
    )
