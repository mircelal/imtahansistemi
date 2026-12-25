"""Ümumi beyin: sistem vəziyyəti, proses yaddaşı və istifadəçiyə özəl cavab."""

from __future__ import annotations

import json
import re
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    AuditLog,
    Course,
    CourseOperator,
    Exam,
    ExamAttempt,
    Student,
    SystemBrainMessage,
    SystemBrainNote,
    User,
    UserRole,
)
from app.services.ai_brain_books import OcrUnavailable, claude_chat

_SECRET = re.compile(r"(şifrə|sifre|password|token|\bfin\b)", re.I)
_NOTE_CAP = 40


def clean_note(value: object) -> str:
    text = " ".join(str(value or "").split())
    if len(text) < 8 or len(text) > 240 or _SECRET.search(text):
        return ""
    return text


def parse_brain_reply(text: str) -> tuple[str, list[str]]:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?", "", raw).strip()
        raw = re.sub(r"```$", "", raw).strip()
    start, end = raw.find("{"), raw.rfind("}")
    data = None
    if start >= 0 and end > start:
        try:
            data = json.loads(raw[start : end + 1])
        except json.JSONDecodeError:
            data = None
    if not isinstance(data, dict):
        return raw[:4000], []
    answer = str(data.get("answer") or "").strip() or raw[:4000]
    notes = [clean_note(item) for item in (data.get("remember") or [])]
    return answer[:4000], [note for note in notes if note][:3]


async def _course_ids(db: AsyncSession, user: User) -> list[int] | None:
    if user.role == UserRole.ADMIN:
        return None
    if user.role == UserRole.MANAGER:
        rows = await db.scalars(select(Course.id).where(Course.manager_id == user.id))
        return list(rows)
    if user.role == UserRole.OPERATOR:
        rows = await db.scalars(select(CourseOperator.course_id).where(CourseOperator.operator_user_id == user.id))
        return list(rows)
    return []


async def snapshot(db: AsyncSession, user: User) -> str:
    lines = [f"İstifadəçi: {user.full_name}. Rol: {user.role.value}."]
    if user.role == UserRole.STUDENT:
        student = await db.get(Student, user.linked_student_id) if user.linked_student_id else None
        if student:
            lines.append(f"Şagird: {student.full_name}, sinif {student.grade_level or '—'}.")
        attempts = (
            await db.execute(
                select(Exam.title, ExamAttempt.status, ExamAttempt.submitted_at)
                .join(Exam, Exam.id == ExamAttempt.exam_id)
                .where(ExamAttempt.user_id == user.id)
                .order_by(ExamAttempt.id.desc())
                .limit(5)
            )
        ).all()
        if attempts:
            lines.append("Son cəhdlər:")
            for title, status, submitted in attempts:
                lines.append(f"- {title}: {getattr(status, 'value', status)}" + (f", {submitted:%Y-%m-%d}" if submitted else ""))
        else:
            lines.append("Hələ imtahan cəhdi yoxdur.")
        return "\n".join(lines)

    if user.role == UserRole.TEACHER:
        lines.append("Müəllim yalnız öz yoxlama işini və öz yaddaşını görür.")
        return "\n".join(lines)

    course_ids = await _course_ids(db, user)
    exam_q = select(func.count()).select_from(Exam)
    student_q = select(func.count()).select_from(Student)
    course_q = select(func.count()).select_from(Course)
    recent_q = select(Exam.title, Exam.scheduled_at).order_by(Exam.id.desc()).limit(5)
    if course_ids is not None:
        if not course_ids:
            lines.append("Bu hesaba kurs bağlı deyil.")
            return "\n".join(lines)
        exam_q = exam_q.where(Exam.course_id.in_(course_ids))
        student_q = student_q.where(Student.course_id.in_(course_ids))
        course_q = course_q.where(Course.id.in_(course_ids))
        recent_q = recent_q.where(Exam.course_id.in_(course_ids))
    lines.append(
        f"Kurs: {await db.scalar(course_q) or 0}. İmtahan: {await db.scalar(exam_q) or 0}. Şagird: {await db.scalar(student_q) or 0}."
    )
    recent = (await db.execute(recent_q)).all()
    if recent:
        lines.append("Son imtahanlar:")
        for title, when in recent:
            lines.append(f"- {title}" + (f" ({when:%Y-%m-%d})" if when else ""))
    return "\n".join(lines)


async def process_lines(db: AsyncSession, user: User) -> list[str]:
    query = select(AuditLog.action, AuditLog.resource_type, AuditLog.created_at).order_by(AuditLog.id.desc()).limit(12)
    if user.role != UserRole.ADMIN:
        query = query.where(AuditLog.actor_user_id == user.id)
    rows = (await db.execute(query)).all()
    return [f"{when:%Y-%m-%d %H:%M} {action}" + (f" / {kind}" if kind else "") for action, kind, when in rows]


async def notes_for(db: AsyncSession, user_id: int) -> list[SystemBrainNote]:
    rows = await db.scalars(
        select(SystemBrainNote).where(SystemBrainNote.user_id == user_id).order_by(SystemBrainNote.id.desc()).limit(20)
    )
    return list(rows)


async def remember(db: AsyncSession, user_id: int, kind: str, content: str) -> None:
    note = clean_note(content)
    if not note:
        return
    exists = await db.scalar(
        select(SystemBrainNote.id).where(SystemBrainNote.user_id == user_id, SystemBrainNote.content == note)
    )
    if exists:
        return
    db.add(SystemBrainNote(user_id=user_id, kind=kind, content=note, created_at=datetime.utcnow()))
    await db.flush()
    ids = list(
        await db.scalars(
            select(SystemBrainNote.id).where(SystemBrainNote.user_id == user_id).order_by(SystemBrainNote.id.desc())
        )
    )
    for old_id in ids[_NOTE_CAP:]:
        row = await db.get(SystemBrainNote, old_id)
        if row:
            await db.delete(row)


async def history(db: AsyncSession, user_id: int) -> list[SystemBrainMessage]:
    rows = await db.scalars(
        select(SystemBrainMessage)
        .where(SystemBrainMessage.user_id == user_id)
        .order_by(SystemBrainMessage.id.desc())
        .limit(30)
    )
    return list(reversed(list(rows)))


async def answer(db: AsyncSession, user: User, question: str) -> str:
    question = " ".join(question.split())
    state = await snapshot(db, user)
    processes = await process_lines(db, user)
    notes = await notes_for(db, user.id)
    past = await history(db, user.id)
    if processes:
        await remember(db, user.id, "process", "Son proses: " + processes[0])
    memory = "\n".join(f"- {n.content}" for n in notes) or "- hələ yaddaş yoxdur"
    process_text = "\n".join(f"- {line}" for line in processes) or "- son proses yoxdur"
    transcript = "\n".join(f"{m.role}: {m.content}" for m in past[-8:])
    prompt = (
        "Sən imtahan sisteminin ümumi beynisən. Azərbaycan dilində, qısa və bu istifadəçiyə uyğun cavab ver.\n"
        "Yalnız aşağıdakı məlumatdan istifadə et. Şifrə, token və başqa şəxsin şəxsi məlumatını yazma.\n"
        "Məlumatı dəyişdiyini demə. Lazım olsa paneldə hansı bölməyə keçəcəyini de.\n"
        "Cavabı yalnız JSON ver: {\"answer\":\"...\",\"remember\":[\"bu istifadəçi haqqında qısa qeyd\"]}\n"
        "remember yalnız davamlı vərdiş və ya ehtiyac olduqda dolsun.\n\n"
        f"{state}\n\nYaddaş:\n{memory}\n\nProseslər:\n{process_text}\n\nSöhbət:\n{transcript}\n\nSual: {question}"
    )
    try:
        text, _cost = await claude_chat(db, [{"role": "user", "content": prompt}], max_tokens=700)
        reply, learned = parse_brain_reply(text)
    except OcrUnavailable:
        reply, learned = "AI hazırda bağlıdır.\n" + state, []
    except Exception:
        reply, learned = "Beyin indi cavab verə bilmədi. Bir az sonra yenidən yaz.", []
    db.add(SystemBrainMessage(user_id=user.id, role="user", content=question[:2000], created_at=datetime.utcnow()))
    db.add(SystemBrainMessage(user_id=user.id, role="assistant", content=reply, created_at=datetime.utcnow()))
    for note in learned:
        await remember(db, user.id, "lesson", note)
    await db.commit()
    return reply
