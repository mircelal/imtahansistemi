"""Ümumi beyin: «başlama vaxtını dəyiş» — indiki vaxt göstərilir, təsdiqdən sonra yazılır."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Course, Exam, User, UserRole
from app.services.brain_exam_command import _match_exams
from app.services.course_exam_listings import list_eligible_exams, set_course_exam_time
from app.services.datetime_utils import BAKU_TZ, format_baku
from app.services.voice_brain_tools import BrainActionResult, allowed_menu_keys, norm_az, scoped_course_ids

_PENDING = "examtime:"
_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_CONFIRM = {"beli", "beli deyis", "beli yaz", "deyis", "yaz", "tesdiq", "he", "ok"}


@dataclass
class TimeDraft:
    course_id: int | None = None
    exam_id: int | None = None
    starts_at: str | None = None
    stage: str = "course"


def looks_like_exam_time(text: str) -> bool:
    norm = norm_az(text)
    if re.search(r"\bqiymet", norm):
        return False
    return bool(re.search(r"\bvaxt", norm) and re.search(r"\bdeyis", norm))


def _ask(draft: TimeDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last(db: AsyncSession, user: User) -> TimeDraft | None:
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
                data = json.loads(to[len(_PENDING) :])
                return TimeDraft(
                    course_id=int(data["course_id"]) if data.get("course_id") else None,
                    exam_id=int(data["exam_id"]) if data.get("exam_id") else None,
                    starts_at=str(data["starts_at"]) if data.get("starts_at") else None,
                    stage=str(data.get("stage") or "course"),
                )
            except (TypeError, ValueError, KeyError, json.JSONDecodeError):
                return None
    return None


def _parse_baku(text: str) -> datetime | None:
    raw = (text or "").strip()
    hit = re.search(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4})\s*(?:saat\s*)?(\d{1,2})[:.](\d{2})\b", raw, re.I)
    if hit:
        day, month, year, hour, minute = (int(hit.group(i)) for i in range(1, 6))
    else:
        hit = re.search(r"\b(\d{4})-(\d{2})-(\d{2})[ T](\d{1,2}):(\d{2})\b", raw)
        if not hit:
            return None
        year, month, day, hour, minute = (int(hit.group(i)) for i in range(1, 6))
    try:
        return datetime(year, month, day, hour, minute, tzinfo=BAKU_TZ)
    except ValueError:
        return None


async def _courses(db: AsyncSession, user: User) -> list[Course]:
    cids = await scoped_course_ids(db, user)
    stmt = select(Course).where(Course.is_active.is_(True)).order_by(Course.id.desc())
    if cids is not None:
        if not cids:
            return []
        stmt = stmt.where(Course.id.in_(cids))
    return list((await db.scalars(stmt.limit(40))).all())


async def _eligible(db: AsyncSession, course_id: int) -> tuple[list[Exam], dict[int, datetime | None]]:
    rows = await list_eligible_exams(db, course_id)
    exams: list[Exam] = []
    starts: dict[int, datetime | None] = {}
    for row in rows:
        exam = await db.get(Exam, int(row["exam_id"]))
        if exam is None:
            continue
        exams.append(exam)
        starts[exam.id] = row.get("starts_at")
    return exams, starts


def _shown(starts_at: datetime | None) -> str:
    return format_baku(starts_at) or "təyin edilməyib"


async def _write(db: AsyncSession, user: User, draft: TimeDraft) -> BrainActionResult:
    if draft.course_id is None or draft.exam_id is None or not draft.starts_at:
        return BrainActionResult(answer="Dəyişəcək vaxt seçilməyib.", spoken_text="Vaxt seçilməyib.")
    from app.deps import ensure_course_write

    try:
        await ensure_course_write(int(draft.course_id), user, db)
        exam = await db.get(Exam, int(draft.exam_id))
        if exam is None:
            return BrainActionResult(answer="İmtahan tapılmadı.", spoken_text="İmtahan tapılmadı.")
        at = datetime.fromisoformat(draft.starts_at)
        saved = await set_course_exam_time(db, int(draft.course_id), exam.id, at)
        await db.commit()
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, str) else "Vaxt yazılmadı."
        return BrainActionResult(answer=str(detail), spoken_text=str(detail))
    shown = format_baku(saved)
    msg = f"{exam.title}: başlama vaxtı {shown} yazıldı."
    return BrainActionResult(
        answer=msg,
        spoken_text=msg,
        navigate_to="/sales-tools",
        navigate_label="Satış",
        cards=[{"kind": "exam", "title": exam.title, "subtitle": "Başlama vaxtı", "metric": shown, "to": "/sales-tools"}],
    )


async def try_exam_time_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last(db, user)
    if pending is None and not looks_like_exam_time(text):
        return None
    if user.role != UserRole.MANAGER:
        return BrainActionResult(answer="Vaxtı yalnız kursun meneceri təyin edir.", spoken_text="İcazə yoxdur.")
    menus = await allowed_menu_keys(db, user)
    if menus is not None and "sales" not in menus:
        return BrainActionResult(answer="Satış menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Vaxt dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and norm in _CONFIRM:
        return await _write(db, user, pending)

    draft = pending or TimeDraft()
    courses = await _courses(db, user)
    if not courses:
        return BrainActionResult(answer="Vaxt üçün kurs tapılmadı.", spoken_text="Kurs yoxdur.")
    if draft.course_id is None:
        hits = [c for c in courses if norm_az(c.name) and norm_az(c.name) in norm]
        if len(hits) == 1:
            draft.course_id = hits[0].id
        elif len(courses) == 1:
            draft.course_id = courses[0].id
        else:
            draft.stage = "course"
            names = [f"{c.name} №{c.id}" for c in (hits or courses)[:6]]
            return _ask(draft, "Hansı kursun imtahan vaxtını dəyişək?", "Hansı kurs?", names)

    exams, starts = await _eligible(db, int(draft.course_id))
    if not exams:
        return BrainActionResult(answer="Satışa yayımlanmış imtahan tapılmadı.", spoken_text="İmtahan yoxdur.")

    if draft.exam_id is None:
        picked = [ex for ex in exams if f"{ex.title} №{ex.id}" == text.strip()] or _match_exams(exams, text)
        if len(picked) == 1:
            draft.exam_id = picked[0].id
        elif len(exams) == 1 and not picked:
            draft.exam_id = exams[0].id
        else:
            draft.stage = "exam"
            names = [f"{ex.title} №{ex.id}" for ex in (picked or exams)[:6]]
            return _ask(draft, "Hansı imtahanın başlama vaxtını dəyişək?", "Hansı imtahan?", names)

    exam = await db.get(Exam, int(draft.exam_id))
    if exam is None:
        return BrainActionResult(answer="İmtahan tapılmadı.", spoken_text="İmtahan tapılmadı.")

    parsed = _parse_baku(text)
    if parsed is not None:
        draft.starts_at = parsed.isoformat()
    if not draft.starts_at:
        draft.stage = "time"
        return _ask(
            draft,
            f"{exam.title}: indiki başlama vaxtı {_shown(starts.get(exam.id))}. Yeni vaxt nə olsun? Məsələn: 15.01.2027 10:00",
            "Yeni başlama vaxtı nədir?",
            ["Ləğv et"],
        )

    new_at = datetime.fromisoformat(draft.starts_at)
    draft.stage = "confirm"
    return _ask(
        draft,
        f"{exam.title}: başlama vaxtı {_shown(starts.get(exam.id))} → {format_baku(new_at)}. Dəyişim?",
        "Başlama vaxtını dəyişim?",
        ["Bəli, dəyiş", "Ləğv et"],
    )
