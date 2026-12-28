"""Ümumi beyin: «4 sinif riyaziyyat 1 sual» əmri → hazır AI Beyni dəstlərinin müəllim nüsxəsindən suallar.

Süzgəclər: sinif, bölmə (az/ru), format (Sərbəst-1, buraxılış, BLOK, monitorinq), fənn, sual sayı və ya nömrəsi.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AiBrainBook, AiBrainBookTopic, AiBrainSet, AiBrainSetItem, SystemBrainMessage, User, UserRole
from app.services.ai_brain_books import SUBJECT_LABELS
from app.services.ai_brain_set_outputs import LEVEL_LABELS, ORIGIN_LABELS
from app.services.ai_brain_tests import difficulty_level
from app.services.voice_brain_tools import _AZ_MAP, BrainActionResult, norm_az

CHAT_MAX = 20
_ORD = r"(?:ci|cu|nci|ncu|uncu)"
_GRADE_RE = re.compile(rf"\b([1-9]|1[01])\s*-?\s*{_ORD}?\s*sinif")
_COUNT_RE = re.compile(r"(?<![\d-])\b(\d{1,3})\s*(eded\s*|dene\s*)?sual(\w*)")
_ABOUT_RE = re.compile(r"\b(cetin\w*|izah\w*|kitab\w*|movzu\w*|cavab\w*|esaslan\w*|menbe\w*|sehife\w*)")
_RANGE_RE = re.compile(rf"\b(\d{{1,3}})\s*-\s*(\d{{1,3}})\s*(?:-?\s*{_ORD})?\s*(?:sual|nomre)")
_NUMBER_RES = (
    re.compile(rf"\b(\d{{1,3}})\s*-?\s*{_ORD}\s*sual"),
    re.compile(r"\b(\d{1,3})\s*nomreli"),
    re.compile(r"\b(?:sual|nomre)\s*(?:nomresi\s*)?(\d{1,3})\b"),
)
_ALIASES = {
    "az dili": "ana_dili",
    "azerbaycan dili": "ana_dili",
    "ana dili": "ana_dili",
    "riyaz": "riyaziyyat",
    "riyaziyat": "riyaziyyat",
    "ingilis": "ingilis",
    "rus dili": "rus_dili",
    "heyat bilgisi": "hayat_bilgisi",
}
SECTOR_NAMES = {"az": "Azərbaycan bölməsi", "ru": "Rus bölməsi"}
BRAIN_ROLES = (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)
FORMAT_LABELS = {
    "serbest_1": "Sərbəst-1",
    "serbest_2": "Sərbəst-2",
    "serbest_3": "Sərbəst-3",
    "serbest_4": "Sərbəst-4",
    "buraxilis_9": "9-buraxılış",
    "buraxilis_10_11": "10–11 buraxılış",
    "blok": "BLOK",
    "monitorinq_iv": "Monitorinq IV",
    "monitorinq_vi": "Monitorinq VI",
}
QTYPE_NAMES = {"mcq": "Qapalı", "tf": "D/Y", "grid_in": "Kodlu", "essay": "Yazılı", "choice_group": "Uyğunluq"}
_PENDING = "pending:"


async def books_by_topic(db: AsyncSession, topic_ids: set[int]) -> dict[int, AiBrainBook]:
    if not topic_ids:
        return {}
    rows = await db.execute(
        select(AiBrainBookTopic.id, AiBrainBook)
        .join(AiBrainBook, AiBrainBook.id == AiBrainBookTopic.book_id)
        .where(AiBrainBookTopic.id.in_(topic_ids))
    )
    return {tid: book for tid, book in rows.all()}


async def book_titles(db: AsyncSession, topic_ids: set[int]) -> dict[int, str]:
    """Mövzu id → dərsliyin adı."""
    return {tid: b.title for tid, b in (await books_by_topic(db, topic_ids)).items()}


_COST_RE = re.compile(r"\s*·?\s*(ümumi\s+)?xərc\s+[\d.,]+\s*\$")


def book_info(b: AiBrainBook, *, show_cost: bool) -> str:
    """Dərsliklər siyahısındakı kartın mətni."""

    def clean(msg: str | None) -> str:
        return (msg or "") if show_cost else _COST_RE.sub("", msg or "")

    head = [SECTOR_NAMES.get(b.sector, b.sector), SUBJECT_LABELS.get(b.subject, b.subject)]
    if b.grade_level:
        head.append(_grade_label(b.grade_level))
    head += [f"{b.page_count} səhifə", f"{b.byte_size / 1024 / 1024:.1f} MB"]
    lines = [f"«{b.title}»", " · ".join(head)]
    if b.status_message:
        lines.append(clean(b.status_message))
    if b.topics_message:
        lines.append(f"Mövzular: {clean(b.topics_message)}")
    if b.analysis_message and b.topics_status == "ready":
        level = f" · {LEVEL_LABELS[difficulty_level(b.difficulty)]}" if b.difficulty is not None else ""
        lines.append(f"Çətinlik: {clean(b.analysis_message)}{level}")
    if b.assets_message and b.topics_status == "ready":
        lines.append(f"Materiallar: {clean(b.assets_message)}")
    return "\n".join(line for line in lines if line.strip())


@dataclass
class SetQuery:
    grade: int
    count: int
    subject: str | None = None
    sector: str | None = None
    fmt: str | None = None
    numbers: list[int] | None = None
    ambiguous: bool = False


def _norm(text: str) -> str:
    s = re.sub(r"[–—]", "-", (text or "").replace("№", " nomre ")).translate(_AZ_MAP).lower()
    s = re.sub(r"[^a-z0-9\s-]+", " ", s)
    return " ".join(s.split())


def _subject_keys() -> list[tuple[str, str]]:
    keys = {norm_az(label): code for code, label in SUBJECT_LABELS.items()}
    keys.update(_ALIASES)
    return sorted(keys.items(), key=lambda kv: -len(kv[0]))


def _format_of(s: str, grade: int) -> str | None:
    if m := re.search(r"\bserbest\s*-?\s*([1-4])\b", s):
        return f"serbest_{m.group(1)}"
    if "buraxilis" in s:
        return "buraxilis_9" if grade == 9 else "buraxilis_10_11" if grade in (10, 11) else None
    if re.search(r"\bblok\b", s):
        return "blok"
    if "monitorinq" in s:
        return {4: "monitorinq_iv", 6: "monitorinq_vi"}.get(grade)
    return None


def _numbers_of(s: str) -> list[int] | None:
    if m := _RANGE_RE.search(s):
        a, b = sorted((int(m.group(1)), int(m.group(2))))
        return list(range(max(1, a), b + 1))[:CHAT_MAX]
    for rx in _NUMBER_RES:
        if m := rx.search(s):
            return [int(m.group(1))]
    return None


def _scope(s: str) -> tuple[str | None, str | None]:
    """Normallaşmış mətndən (fənn, bölmə)."""
    padded = f" {s.replace('-', ' ')} "
    subject = next((code for key, code in _subject_keys() if f" {key} " in padded), None)
    sector = "ru" if re.search(r"\bru\w*\s+bolme", s) else "az" if re.search(r"\baz\w*\s+bolme", s) else None
    return subject, sector


def parse_book_command(text: str) -> tuple[int, str | None, str | None] | None:
    """«4 sinif Azərbaycan dili dərsliyi / mövzuları» → (sinif, fənn, bölmə)."""
    s = _norm(text)
    g = _GRADE_RE.search(s)
    if not g or not re.search(r"\b(kitab\w*|dersli\w*|movzu\w*)", s) or re.search(r"\bsual", s):
        return None
    return (int(g.group(1)), *_scope(s))


def _score(value: float) -> str:
    return f"{round(value)} · {LEVEL_LABELS[difficulty_level(value)]}"


def topic_pages(t: AiBrainBookTopic) -> str:
    if not t.start_page:
        return ""
    end = t.end_page or t.start_page
    return f"s. {t.start_page}" + (f"–{end}" if end != t.start_page else "") + f" ({end - t.start_page + 1} səhifə)"


def topic_line(t: AiBrainBookTopic) -> str:
    line = t.title
    if t.start_page:
        line += f" — {topic_pages(t)}"
    if t.difficulty is not None:
        line += f" · çətinlik {_score(t.difficulty)}"
    return line


def item_meta(it: AiBrainSetItem) -> str:
    """Müəllim nüsxəsindəki sətir: tip · mənbə · hədəf · çətinlik · Bloom · addım."""
    parts = [
        "Çoxseçimli" if it.multi else QTYPE_NAMES.get(it.qtype, it.qtype),
        ORIGIN_LABELS.get(it.origin, it.origin),
        f"hədəf: {LEVEL_LABELS.get(it.target, it.target)}",
    ]
    if it.difficulty is not None:
        parts.append(_score(it.difficulty))
    if it.bloom:
        parts.append(f"Bloom {it.bloom} · {it.steps or '?'} addım")
    return " · ".join(parts)


def _plain(html: str | None) -> str:
    return re.sub(r"[ \t]+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()


async def single_item_text(db: AsyncSession, it: AiBrainSetItem, *, show_cost: bool) -> str:
    """İzah → sual haqqında → kitab və səhifə → kitabın analizi → mövzunun çətinliyi və səhifə sayı."""
    answer = (it.options or {}).get("correct_key") or it.answer_1
    lines = [f"İzah: {_plain(it.explanation) or '—'}", "", "Sual haqqında: " + (f"cavab {answer} · " if answer else "") + item_meta(it)]
    topic = await db.get(AiBrainBookTopic, it.topic_id) if it.topic_id else None
    book = await db.get(AiBrainBook, topic.book_id) if topic else None
    if it.topic_title:
        where = it.topic_title + (f" — «{book.title}» kitabı" if book else "") + (f", səhifə {it.source_page}" if it.source_page else "")
        lines.append(f"Mövzu: {where}")
    if book:
        lines += ["", "Kitabın analizi:", book_info(book, show_cost=show_cost)]
    if topic and (topic.difficulty is not None or topic.start_page):
        tail = [x for x in (_score(topic.difficulty) if topic.difficulty is not None else "", topic_pages(topic)) if x]
        lines += ["", f"Mövzunun çətinliyi: {' · '.join(tail)}"]
    return "\n".join(lines)


async def topics_text(db: AsyncSession, book: AiBrainBook, message: str) -> str:
    """Mövzular bölmə-bölmə; mesajda mövzu adı varsa, yalnız o mövzu."""
    topics = list((await db.scalars(select(AiBrainBookTopic).where(AiBrainBookTopic.book_id == book.id).order_by(AiBrainBookTopic.order_no))).all())
    padded = f" {norm_az(message)} "
    named = [t for t in topics if len(norm_az(t.title)) >= 4 and f" {norm_az(t.title)} " in padded]
    lines: list[str] = []
    section: str | None = None
    for t in named or topics:
        if t.section and t.section != section:
            section = t.section
            lines.append(f"{section.upper()}")
        lines.append(f"  {topic_line(t)}")
    return "\n".join(lines) or "Mövzu çıxarılmayıb."


def parse_set_command(text: str) -> SetQuery | None:
    s = _norm(text)
    g = _GRADE_RE.search(s)
    if not g:
        return None
    grade = int(g.group(1))
    rest = s[: g.start()] + " " + s[g.end() :]
    numbers = _numbers_of(rest)
    ambiguous = False
    if numbers:
        count = len(numbers)
    elif c := _COUNT_RE.search(rest):
        count = int(c.group(1))
        # «5 sualın izahı» həm «5 ədəd sual», həm də «5-ci sual» ola bilər.
        ambiguous = not c.group(2) and (c.group(3).startswith("i") or bool(_ABOUT_RE.search(rest)))
    else:
        return None
    if count < 1:
        return None
    subject, sector = _scope(s)
    return SetQuery(grade=grade, count=min(count, CHAT_MAX), subject=subject, sector=sector, fmt=_format_of(s, grade), numbers=numbers, ambiguous=ambiguous)


_ORD_UNITS = {1: "ci", 2: "ci", 3: "cü", 4: "cü", 5: "ci", 6: "cı", 7: "ci", 8: "ci", 9: "cu"}
_ORD_TENS = {1: "cu", 2: "ci", 3: "cu", 4: "cı", 5: "ci", 6: "cı", 7: "ci", 8: "ci", 9: "cı"}


def ordinal(n: int) -> str:
    if n % 10:
        suffix = _ORD_UNITS[n % 10]
    elif n % 100:
        suffix = _ORD_TENS[(n // 10) % 10]
    else:
        suffix = "cü"
    return f"{n}-{suffix}"


def _grade_label(n: int) -> str:
    return f"{ordinal(n)} sinif"


def _ask(q: SetQuery, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    """Dəqiqləşdirici sual; yarımçıq sorğu növbəti cavab üçün «pending» kartında saxlanır."""
    cards: list[dict] = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(q), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last_pending(db: AsyncSession, user: User) -> SetQuery | None:
    from app.services.system_brain import unpack_message_content

    row = await db.scalar(
        select(SystemBrainMessage).where(SystemBrainMessage.user_id == user.id).order_by(SystemBrainMessage.id.desc()).limit(1)
    )
    if row is None or "assistant" not in row.role:
        return None
    for c in unpack_message_content(row.content)[1]:
        to = str(c.get("to") or "")
        if c.get("kind") == "pending" and to.startswith(_PENDING):
            try:
                return SetQuery(**json.loads(to[len(_PENDING) :]))
            except (ValueError, TypeError):
                return None
    return None


def answer_pending(q: SetQuery, text: str) -> SetQuery | None:
    """«Sərbəst-1», «5-ci sual» kimi qısa cavabı yarımçıq sorğuya əlavə edir."""
    s = _norm(text)
    if len(s.split()) > 8 or _GRADE_RE.search(s):
        return None
    changed = False
    if fmt := _format_of(s, q.grade):
        q.fmt, changed = fmt, True
    subject, sector = _scope(s)
    if subject:
        q.subject, changed = subject, True
    if sector:
        q.sector, changed = sector, True
    if q.ambiguous:
        if re.search(r"\b(eded|dene|hamisi)", s):
            q.ambiguous, changed = False, True
        elif re.search(rf"\d\s*-?\s*{_ORD}\b|\bnomre", s):
            q.numbers, q.count, q.ambiguous, changed = [q.count], 1, False, True
    return q if changed else None


async def _formats(db: AsyncSession, q: SetQuery) -> list[str]:
    rows = await db.scalars(
        select(AiBrainSet.format)
        .join(AiBrainSetItem, AiBrainSetItem.set_id == AiBrainSet.id)
        .where(*_filters(q), AiBrainSetItem.status != "rejected")
        .distinct()
    )
    order = list(FORMAT_LABELS)
    return sorted(set(rows), key=lambda f: order.index(f) if f in order else len(order))


def _filters(q: SetQuery) -> list:
    out = [AiBrainSet.grade_level == q.grade, AiBrainSetItem.stem.is_not(None)]
    if q.sector:
        out.append(AiBrainSet.sector == q.sector)
    if q.fmt:
        out.append(AiBrainSet.format == q.fmt)
    if q.subject:
        out.append(AiBrainSetItem.subject == q.subject)
    return out


async def _pick(db: AsyncSession, q: SetQuery) -> tuple[list[int], AiBrainSet | None]:
    base = select(AiBrainSetItem.id).join(AiBrainSet, AiBrainSet.id == AiBrainSetItem.set_id).where(*_filters(q))
    if q.numbers:
        # Nömrə bir dəstə aiddir: süzgəcə uyğun və bu nömrəsi olan ən son dəst.
        set_id = await db.scalar(
            select(AiBrainSet.id)
            .join(AiBrainSetItem, AiBrainSetItem.set_id == AiBrainSet.id)
            .where(*_filters(q), AiBrainSetItem.number.in_(q.numbers))
            .order_by(AiBrainSet.id.desc())
            .limit(1)
        )
        if set_id is None:
            return [], None
        stmt = base.where(
            AiBrainSetItem.set_id == set_id, AiBrainSetItem.number.in_(q.numbers), AiBrainSetItem.status != "rejected"
        ).order_by(AiBrainSetItem.number)
        return list(await db.scalars(stmt)), await db.get(AiBrainSet, set_id)
    stmt = (
        base.where(AiBrainSetItem.status.in_(("approved", "draft")))
        .order_by(case((AiBrainSetItem.status == "approved", 0), else_=1), func.random())
        .limit(q.count)
    )
    return list(await db.scalars(stmt)), None


def _label(q: SetQuery, s: AiBrainSet | None) -> str:
    parts = [s.title] if s else []
    parts.append(_grade_label(q.grade))
    sector = q.sector or (s.sector if s else None)
    if sector:
        parts.append(SECTOR_NAMES.get(sector, sector))
    if q.subject:
        parts.append(SUBJECT_LABELS.get(q.subject, q.subject))
    if q.numbers:
        a, b = q.numbers[0], q.numbers[-1]
        parts.append(f"sual {a}" if a == b else f"suallar {a}–{b}")
    return " · ".join(dict.fromkeys(parts))


async def _book_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    parsed = parse_book_command(text)
    if parsed is None:
        return None
    grade, subject, sector = parsed
    stmt = select(AiBrainBook).where(AiBrainBook.grade_level == grade).order_by(AiBrainBook.sector, AiBrainBook.subject, AiBrainBook.id)
    if subject:
        stmt = stmt.where(AiBrainBook.subject == subject)
    if sector:
        stmt = stmt.where(AiBrainBook.sector == sector)
    books = list((await db.scalars(stmt.limit(8))).all())
    label = " · ".join(
        x for x in (_grade_label(grade), SECTOR_NAMES.get(sector or ""), SUBJECT_LABELS.get(subject or "")) if x
    )
    if not books:
        msg = f"{label} üzrə dərslik yüklənməyib."
        return BrainActionResult(answer=msg, spoken_text=msg)
    show_cost = user.role == UserRole.ADMIN
    blocks = []
    for b in books:
        block = book_info(b, show_cost=show_cost)
        if re.search(r"\bmovzu", norm_az(text)):
            block += "\n\nMövzular:\n" + await topics_text(db, b, text)
        blocks.append(block)
    body = "\n\n".join(blocks)
    return BrainActionResult(
        answer=f"{label} — {len(books)} dərslik:\n\n{body}",
        spoken_text=f"{label} üzrə {len(books)} dərslik ekrandadır.",
    )


async def try_set_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    if user.role not in BRAIN_ROLES:
        return None
    q = parse_set_command(text)
    if q is None:
        pending = await _last_pending(db, user)
        q = answer_pending(pending, text) if pending else None
        if q is None:
            return await _book_command(db, user, text)
    if q.fmt is None:
        fmts = await _formats(db, q)
        if len(fmts) > 1:
            names = [FORMAT_LABELS.get(f, f) for f in fmts]
            return _ask(q, f"Hansı imtahan növündə? {_grade_label(q.grade)} üçün hazır olanlar: {', '.join(names)}.", "Hansı imtahan növündə?", names)
        if fmts:
            q.fmt = fmts[0]
    if q.ambiguous:
        n = q.count
        return _ask(
            q,
            f"«{n} sual» deyəndə {n} ədəd sualı, yoxsa {ordinal(n)} (nömrəli) sualı nəzərdə tutursunuz?",
            f"{n} ədəd sual, yoxsa {ordinal(n)} sual?",
            [f"{n} ədəd sual", f"{ordinal(n)} sual"],
        )
    ids, s = await _pick(db, q)
    label = _label(q, s)
    if not ids:
        msg = f"{label}: hazır müəllim nüsxəsində uyğun sual tapılmadı."
        return BrainActionResult(
            answer=msg,
            spoken_text=msg,
            cards=[{"kind": "menu", "title": "AI ilə sual yarat", "subtitle": "Yeni sual dəsti", "metric": "Aç →", "to": "/exams/yarat?intent=questions"}],
        )
    short = f" (istənilən {q.count}, tapılan {len(ids)})" if len(ids) < q.count else ""
    answer = f"{label} — müəllim nüsxəsindən {len(ids)} sual{short}: sual, cavab, kitab, mövzu, səhifə və izah aşağıdadır."
    spoken = f"{len(ids)} hazır sual ekrandadır."
    if len(ids) == 1:
        it = await db.get(AiBrainSetItem, ids[0])
        answer = f"{label}\n\n" + await single_item_text(db, it, show_cost=user.role == UserRole.ADMIN)
        spoken = _plain(it.explanation)[:400] or spoken
    return BrainActionResult(
        answer=answer,
        spoken_text=spoken,
        cards=[
            {
                "kind": "ai_items",
                "title": label,
                "subtitle": "Müəllim nüsxəsindən",
                "to": f"/exams/yarat?intent=questions&aiItems={','.join(map(str, ids))}",
            }
        ],
    )
