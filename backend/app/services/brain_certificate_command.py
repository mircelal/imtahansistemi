"""Ümumi beyin: «sertifikatları göstər» — imtahan seçilir, verilmiş sertifikatlar açılır."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Certificate, CertificateProgram, Course, Exam, User, UserRole
from app.services.brain_exam_command import _match_exams
from app.services.course_sale_access import staff_menus
from app.services.voice_brain_tools import BrainActionResult, allowed_menu_keys, norm_az

_PENDING = "certs:"
_CERT_RE = re.compile(r"\bsertifikat\w*\b")
_SHOW_RE = re.compile(r"\b(goster|ac)\b")
_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}


@dataclass
class CertDraft:
    course_id: int | None = None
    stage: str = "exam"


def looks_like_certificates(text: str) -> bool:
    norm = norm_az(text)
    return bool(_CERT_RE.search(norm) and _SHOW_RE.search(norm))


def _ask(draft: CertDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last(db: AsyncSession, user: User) -> CertDraft | None:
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
                cid = data.get("course_id")
                return CertDraft(course_id=int(cid) if cid else None, stage=str(data.get("stage") or "exam"))
            except (TypeError, ValueError, json.JSONDecodeError):
                return None
    return None


async def _courses(db: AsyncSession, user: User) -> list[Course]:
    if user.role == UserRole.ADMIN:
        return list((await db.scalars(select(Course).where(Course.is_active.is_(True)).order_by(Course.id).limit(20))).all())
    menus = await staff_menus(db, user)
    ids = [cid for cid, menu in menus.items() if "certificates" in menu]
    if not ids:
        return []
    return list((await db.scalars(select(Course).where(Course.id.in_(ids)).order_by(Course.id))).all())


async def _programs(db: AsyncSession, course_id: int) -> list[CertificateProgram]:
    return list(
        (
            await db.scalars(
                select(CertificateProgram).where(CertificateProgram.course_id == course_id).order_by(CertificateProgram.id)
            )
        ).all()
    )


async def _cert_exams(db: AsyncSession, user: User, course_id: int) -> list[Exam]:
    programs = await _programs(db, course_id)
    pids = [p.id for p in programs]
    ids: list[int] = []
    if pids:
        ids = [int(x) for x in (await db.scalars(select(Certificate.exam_id).where(Certificate.program_id.in_(pids)).distinct())).all()]
    if not ids:
        ids = [
            int(x)
            for x in (
                await db.scalars(
                    select(Exam.id).where(Exam.is_active.is_(True), Exam.course_id == course_id).order_by(Exam.id.desc()).limit(40)
                )
            ).all()
        ]
    if not ids and user.role != UserRole.ADMIN:
        from app.routers.course_exams import list_checkable

        ids = [int(row.exam_id) for row in await list_checkable(db, user)]
    if not ids and user.role == UserRole.ADMIN:
        ids = [int(x) for x in (await db.scalars(select(Exam.id).where(Exam.is_active.is_(True)).order_by(Exam.id.desc()).limit(40))).all()]
    if not ids:
        return []
    found = {ex.id: ex for ex in (await db.scalars(select(Exam).where(Exam.id.in_(ids)))).all()}
    return sorted((found[i] for i in ids if i in found), key=lambda ex: ex.id, reverse=True)


async def _program_for_exam(db: AsyncSession, course_id: int, exam_id: int) -> CertificateProgram | None:
    programs = await _programs(db, course_id)
    if not programs:
        return None
    hit = await db.scalar(
        select(Certificate.program_id).where(
            Certificate.exam_id == exam_id,
            Certificate.program_id.in_([p.id for p in programs]),
        ).limit(1)
    )
    if hit is not None:
        return next(p for p in programs if p.id == int(hit))
    return programs[0]


def _open(exam: Exam, course_id: int, program_id: int) -> BrainActionResult:
    path = f"/certificates?exam={exam.id}&program={program_id}&tab=issued&course={course_id}"
    msg = f"{exam.title} sertifikatları açılır."
    return BrainActionResult(
        answer=msg,
        spoken_text=msg,
        navigate_to=path,
        navigate_label="Sertifikatlar",
        cards=[{"kind": "exam", "title": exam.title, "subtitle": "Sertifikatlar", "to": path}],
    )


async def try_certificate_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last(db, user)
    if pending is None and not looks_like_certificates(text):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Sertifikatları kassa işçisi aça bilər.", spoken_text="İcazə yoxdur.")
    menus = await allowed_menu_keys(db, user)
    if menus is not None and "certificates" not in menus:
        return BrainActionResult(answer="Sertifikat menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Sertifikat açılmadı.", spoken_text="Dayandırıldı.")

    draft = pending or CertDraft()
    courses = await _courses(db, user)
    if draft.course_id is None:
        named = [c for c in courses if c.name == text.strip() or norm_az(c.name) in norm]
        if len(courses) == 1:
            draft.course_id = courses[0].id
        elif len(named) == 1:
            draft.course_id = named[0].id
        elif courses:
            draft.stage = "course"
            return _ask(draft, "Hansı kursun sertifikatlarını göstərək?", "Hansı kurs?", [c.name for c in courses[:6]])
        else:
            return BrainActionResult(answer="Sertifikat üçün kurs tapılmadı.", spoken_text="Kurs yoxdur.")
    elif draft.stage == "course":
        named = [c for c in courses if c.name == text.strip()]
        if len(named) == 1:
            draft.course_id = named[0].id
        else:
            return _ask(draft, "Hansı kursun sertifikatlarını göstərək?", "Hansı kurs?", [c.name for c in courses[:6]])

    if not await _programs(db, int(draft.course_id)):
        return BrainActionResult(answer="Bu kurs üçün sertifikat proqramı yoxdur.", spoken_text="Proqram yoxdur.")

    exams = await _cert_exams(db, user, int(draft.course_id))
    if not exams:
        return BrainActionResult(answer="Sertifikat üçün imtahan tapılmadı.", spoken_text="İmtahan yoxdur.")
    hits = [ex for ex in exams if f"{ex.title} №{ex.id}" == text.strip()] or _match_exams(exams, text)
    if len(hits) == 1:
        program = await _program_for_exam(db, int(draft.course_id), hits[0].id)
        if program is None:
            return BrainActionResult(answer="Bu kurs üçün sertifikat proqramı yoxdur.", spoken_text="Proqram yoxdur.")
        return _open(hits[0], int(draft.course_id), program.id)
    draft.stage = "exam"
    names = [f"{ex.title} №{ex.id}" for ex in (hits or exams)[:6]]
    return _ask(draft, "Hansı imtahanın sertifikatlarını göstərək?", "Hansı imtahan?", names)
