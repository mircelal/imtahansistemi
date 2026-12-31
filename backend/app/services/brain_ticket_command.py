"""Ümumi beyin: «bilet sat» — imtahan, şagird, təsdiq, sonra kassa satışı."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Course, Exam, Student, User, UserRole
from app.services.brain_exam_command import _match_exams, _visible_exams
from app.services.voice_brain_tools import BrainActionResult, norm_az

_PENDING = "ticketsale:"
_SALE_RE = re.compile(r"\bbilet\s+(sat|ver)\b")
_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_CONFIRM = {"beli", "beli sat", "sat", "tesdiq", "he", "ok"}
_FIN_RE = re.compile(r"\b([A-Za-z0-9]{7})\b")


@dataclass
class SaleDraft:
    exam_id: int | None = None
    exam_title: str | None = None
    course_id: int | None = None
    student_id: int | None = None
    student_name: str | None = None
    fin: str | None = None
    grade: int | None = None
    section: str | None = None
    foreign: str | None = None
    sale_type: str | None = None
    block: str | None = None
    subblock: str | None = None
    complimentary: bool = False
    stage: str = "exam"


def looks_like_sale(text: str) -> bool:
    return bool(_SALE_RE.search(norm_az(text)))


def _ask(draft: SaleDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last(db: AsyncSession, user: User) -> SaleDraft | None:
    from app.models.entities import SystemBrainMessage
    from app.services.system_brain import unpack_message_content

    row = await db.scalar(
        select(SystemBrainMessage).where(SystemBrainMessage.user_id == user.id).order_by(SystemBrainMessage.id.desc()).limit(1)
    )
    if row is None or "assistant" not in row.role:
        return None
    for card in unpack_message_content(row.content)[1]:
        to = str(card.get("to") or "")
        if card.get("kind") == "pending" and to.startswith(_PENDING):
            try:
                return SaleDraft(**json.loads(to[len(_PENDING) :]))
            except (TypeError, ValueError):
                return None
    return None


def _sale_type(exam: Exam) -> str:
    cat = str(getattr(exam.exam_category, "value", exam.exam_category) or "").lower()
    grade = int(exam.grade_level or 0)
    title = norm_az(exam.title)
    if cat == "blok":
        return "blok"
    if cat == "buraxilis":
        return "buraxilis"
    if "monitor" in title and grade == 4:
        return "monitorinq_4"
    if "monitor" in title and grade == 6:
        return "monitorinq_6"
    if grade >= 9:
        return "buraxilis"
    return "sinif_1_8"


async def _students(db: AsyncSession, user: User, course_id: int | None) -> list[Student]:
    stmt = select(Student).order_by(Student.id.desc()).limit(80)
    if course_id is not None:
        stmt = stmt.where(Student.course_id == course_id)
    elif user.role != UserRole.ADMIN:
        return []
    return list((await db.scalars(stmt)).all())


def _match_students(rows: list[Student], text: str) -> list[Student]:
    norm = norm_az(text)
    hits = [s for s in rows if norm_az(s.full_name) and norm_az(s.full_name) in norm]
    if hits:
        return hits
    words = [w for w in norm.split() if len(w) >= 3 and w not in {"bilet", "sat", "ver", "imtahan", "ucun", "sagird", "odenissiz"}]
    if not words:
        return []
    return [s for s in rows if all(w in norm_az(s.full_name) for w in words[:2])]


async def _fin_of(db: AsyncSession, student_id: int) -> str | None:
    user = await db.scalar(select(User).where(User.linked_student_id == student_id))
    fin = (user.fin_code or "").strip().upper() if user else ""
    return fin if len(fin) == 7 else None


async def _kassa_exams(db: AsyncSession, user: User, course_id: int | None) -> list[Exam]:
    if course_id is None:
        return await _visible_exams(db, user)
    from app.services.ticket_pos import list_kassa_exams

    rows = await list_kassa_exams(db, course_id)
    ids = [int(row.exam_id) for row in rows]
    if not ids:
        return []
    found = {ex.id: ex for ex in (await db.scalars(select(Exam).where(Exam.id.in_(ids)))).all()}
    return [found[i] for i in ids if i in found]


async def _course_for(db: AsyncSession, user: User, exam: Exam, text: str) -> int | BrainActionResult | None:
    if user.role == UserRole.MANAGER:
        course = await db.scalar(select(Course).where(Course.manager_id == user.id, Course.is_active.is_(True)).limit(1))
        return course.id if course else None
    if exam.course_id:
        return int(exam.course_id)
    courses = list((await db.scalars(select(Course).where(Course.is_active.is_(True)).order_by(Course.id).limit(8))).all())
    norm = norm_az(text)
    hits = [c for c in courses if norm_az(c.name) and norm_az(c.name) in norm]
    if len(hits) == 1:
        return hits[0].id
    if len(courses) == 1:
        return courses[0].id
    return None


async def try_ticket_sale_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last(db, user)
    if pending is None and not looks_like_sale(text):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Bileti kassa işçisi sata bilər.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Bilet satışı dayandırıldı.", spoken_text="Dayandırıldı.")
    draft = pending or SaleDraft()
    if pending is not None and pending.stage == "confirm" and norm in _CONFIRM:
        return await _sell(db, user, pending)
    if re.search(r"\bodenissiz|\bpulsuz", norm):
        if user.role == UserRole.OPERATOR:
            return BrainActionResult(answer="Ödənişsiz bileti administrator və ya menecer verə bilər.", spoken_text="İcazə yoxdur.")
        draft.complimentary = True

    if draft.course_id is None and user.role == UserRole.MANAGER:
        own = await db.scalar(select(Course).where(Course.manager_id == user.id, Course.is_active.is_(True)).limit(1))
        if own is not None:
            draft.course_id = own.id
    exams = await _kassa_exams(db, user, draft.course_id)
    if draft.exam_id is None:
        hits = _match_exams(exams, text)
        if len(hits) == 1:
            draft.exam_id, draft.exam_title = hits[0].id, hits[0].title
        elif exams:
            draft.stage = "exam"
            return _ask(draft, "Hansı imtahana bilet satılsın?", "Hansı imtahan?", [f"{ex.title} №{ex.id}" for ex in (hits or exams)[:6]])
        else:
            return BrainActionResult(answer="Satış üçün imtahan tapılmadı.", spoken_text="İmtahan yoxdur.")
    elif draft.stage == "exam":
        hits = [ex for ex in exams if f"{ex.title} №{ex.id}" == text.strip()]
        if len(hits) == 1:
            draft.exam_id, draft.exam_title = hits[0].id, hits[0].title

    exam = await db.get(Exam, int(draft.exam_id))
    if exam is None:
        return BrainActionResult(answer="İmtahan tapılmadı.", spoken_text="İmtahan tapılmadı.")
    draft.sale_type = draft.sale_type or _sale_type(exam)
    if draft.course_id is None:
        course = await _course_for(db, user, exam, text)
        if isinstance(course, BrainActionResult):
            return course
        if course is None:
            draft.stage = "course"
            courses = list((await db.scalars(select(Course).where(Course.is_active.is_(True)).limit(6))).all())
            return _ask(draft, "Hansı kurs satsın?", "Hansı kurs?", [c.name for c in courses])
        draft.course_id = course
    elif draft.stage == "course":
        course = await db.scalar(select(Course).where(Course.name == text.strip()))
        if course:
            draft.course_id = course.id

    rows = await _students(db, user, draft.course_id)
    if draft.student_id is None and draft.stage == "student":
        hits = [s for s in rows if s.full_name == text.strip() or norm_az(s.full_name) in norm] or _match_students(rows, text)
        if len(hits) == 1:
            draft.student_id, draft.student_name = hits[0].id, hits[0].full_name
            draft.grade = hits[0].grade_level or exam.grade_level
            draft.section = hits[0].language_section or draft.section or "az"
            draft.foreign = hits[0].foreign_language or draft.foreign
        elif not _FIN_RE.fullmatch(text.replace(" ", "").upper()):
            name = re.sub(r"(?i)f[iıİ]n|[A-Za-z0-9]{7}", " ", text)
            name = " ".join(name.replace(",", " ").split())
            if len(name.split()) >= 2:
                draft.student_name = name[:255]
    elif draft.student_id is None and not draft.student_name:
        hits = _match_students(rows, text)
        if len(hits) == 1:
            draft.student_id, draft.student_name = hits[0].id, hits[0].full_name
            draft.grade = hits[0].grade_level or exam.grade_level
            draft.section = hits[0].language_section or "az"
            draft.foreign = hits[0].foreign_language
        else:
            draft.stage = "student"
            names = [s.full_name for s in (hits or rows)[:6]]
            if not names:
                return _ask(draft, "Şagirdin adını və FİN kodunu deyin. Məsələn: Əli Vəliyev, FİN 1A2B3C4.", "Şagirdin adını deyin.", ["Ləğv et"])
            return _ask(draft, "Hansı şagirdə bilet satılsın?", "Hansı şagird?", names)

    fin_hit = _FIN_RE.search(text.upper())
    if fin_hit is None and draft.stage == "fin":
        fin_hit = _FIN_RE.fullmatch(text.replace(" ", "").upper())
    if fin_hit and (draft.stage in {"fin", "student"} or re.search(r"[A-Z]", fin_hit.group(1) if fin_hit.lastindex else fin_hit.group(0))):
        draft.fin = (fin_hit.group(1) if fin_hit.lastindex else fin_hit.group(0)).upper()
    if draft.student_id and not draft.fin:
        draft.fin = await _fin_of(db, draft.student_id)
    if draft.student_id is None and not draft.student_name:
        draft.stage = "student"
        return _ask(draft, "Şagirdin adını və FİN kodunu deyin. Məsələn: Əli Vəliyev, FİN 1A2B3C4.", "Şagirdin adını deyin.", ["Ləğv et"])
    if not draft.fin:
        draft.stage = "fin"
        return _ask(draft, "Şagirdin 7 simvolluq FİN kodunu deyin.", "FİN kodunu deyin.", ["Ləğv et"])
    if draft.grade is None:
        g = re.search(r"\b(1[01]|[1-9])\b", norm)
        draft.grade = int(g.group(1)) if g else exam.grade_level
    if draft.grade is None:
        draft.stage = "grade"
        return _ask(draft, "Şagirdin sinfini deyin.", "Hansı sinif?", ["4-cü sinif", "6-cı sinif", "9-cu sinif"])
    if not draft.section:
        if "rus" in norm:
            draft.section = "rus"
        elif re.search(r"\baz\b|azerbaycan", norm):
            draft.section = "az"
        else:
            draft.stage = "section"
            return _ask(draft, "Bölmə hansıdır?", "Hansı bölmə?", ["Azərbaycan", "Rus"])
    if draft.stage == "section":
        draft.section = "rus" if "rus" in norm else "az"
    if draft.sale_type == "buraxilis" and not draft.foreign:
        for lang in ("ingilis", "alman", "fransiz", "rus"):
            if lang in norm:
                draft.foreign = lang
        if not draft.foreign:
            draft.stage = "foreign"
            return _ask(draft, "Buraxılış üçün xarici dil?", "Hansı dil?", ["İngilis", "Alman", "Fransız", "Rus"])
    if draft.stage == "foreign":
        draft.foreign = {"ingilis": "ingilis", "alman": "alman", "fransiz": "fransiz", "rus": "rus"}.get(norm, draft.foreign)
    if draft.sale_type == "blok" and not draft.block:
        m = re.search(r"\b([1-4])\b", norm)
        if m:
            draft.block = m.group(1)
        else:
            draft.stage = "block"
            return _ask(draft, "Hansı blok?", "Hansı blok?", ["1", "2", "3", "4"])
    draft.stage = "confirm"
    pay = "ödənişsiz" if draft.complimentary else "kassa qiyməti"
    who = draft.student_name or "şagird"
    return _ask(draft, f"{who} üçün {exam.title} bileti, {pay}. Satım?", "Bileti satım?", ["Bəli, sat", "Ləğv et"])


async def _sell(db: AsyncSession, user: User, draft: SaleDraft) -> BrainActionResult:
    from app.routers.tickets import sell_course_kassa_ticket
    from app.schemas.tickets import KassaSaleCreate

    if not draft.course_id or not draft.exam_id or not draft.fin or not draft.grade or not draft.section or not draft.sale_type:
        return BrainActionResult(answer="Satış məlumatı natamamdır.", spoken_text="Natamamdır.")
    try:
        payload = KassaSaleCreate(
            exam_id=draft.exam_id,
            fin_code=draft.fin,
            full_name=draft.student_name,
            grade_level=draft.grade,
            language_section=draft.section,
            foreign_language=draft.foreign,
            sale_exam_type=draft.sale_type,
            sale_block=draft.block,
            sale_subblock=draft.subblock,
            complimentary=draft.complimentary,
        )
        order = await sell_course_kassa_ticket(draft.course_id, payload, db, user)
    except (HTTPException, ValidationError, ValueError) as exc:
        detail = getattr(exc, "detail", None) or str(exc)
        if not isinstance(detail, str):
            detail = "Bilet satılmadı."
        return BrainActionResult(answer=detail, spoken_text=detail)
    msg = f"Bilet satıldı: {draft.student_name or 'şagird'}, {draft.exam_title}."
    return BrainActionResult(
        answer=msg,
        spoken_text=msg,
        navigate_to="/?tab=satish",
        navigate_label="Bilet",
        cards=[{"kind": "exam", "title": draft.exam_title or "Bilet", "subtitle": draft.student_name or "", "metric": f"№{order.id}", "to": "/?tab=satish"}],
    )
