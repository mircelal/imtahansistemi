"""Ümumi beyin: sistem vəziyyəti, proses yaddaşı və istifadəçiyə özəl cavab."""

from __future__ import annotations

import json
import re
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.student_course import students_of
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
from app.services.ai_settings_store import resolve_ai_settings
from app.services.brain_exam_command import try_exam_create_command
from app.services.brain_set_command import try_set_command
from app.services.voice_brain_tools import (
    BrainActionResult,
    get_ai_quota,
    try_local_command,
)
import httpx

_SECRET = re.compile(r"(şifrə|sifre|password|token|\bfin\b)", re.I)
_NOTE_CAP = 40
_CARDS_MARKER = "\n<<<BRAIN_CARDS>>>"


def pack_message_content(text: str, cards: list[dict] | None) -> str:
    clean = (text or "").strip()[:12000]
    if not cards:
        return clean
    compact = [
        {
            "kind": str(c.get("kind") or "item"),
            "title": str(c.get("title") or "")[:140],
            "subtitle": str(c.get("subtitle") or "")[:180],
            "metric": str(c.get("metric") or "")[:60],
            "to": str(c.get("to") or "")[: (8000 if str(c.get("kind") or "") == "pending" else 400)],
        }
        for c in cards[:24]
    ]
    return f"{clean}{_CARDS_MARKER}{json.dumps(compact, ensure_ascii=False)}"


def unpack_message_content(raw: str) -> tuple[str, list[dict]]:
    if not raw:
        return "", []
    if _CARDS_MARKER not in raw:
        return raw, []
    text, payload = raw.split(_CARDS_MARKER, 1)
    try:
        parsed = json.loads(payload)
        if isinstance(parsed, list):
            return text.strip(), [c for c in parsed if isinstance(c, dict)]
    except json.JSONDecodeError:
        pass
    return text.strip(), []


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
        student_q = student_q.where(students_of(course_ids))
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


async def _call_configured_llm(db: AsyncSession, prompt: str) -> str:
    """Admin ayarlarında olan OpenAI / Gemini / Anthropic provayderi ilə cavab alır."""
    ai = await resolve_ai_settings(db)
    if ai.api_key and ai.provider in ("openai", "gemini"):
        url = f"{ai.base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {ai.api_key}",
            "Content-Type": "application/json",
        }
        body = {
            "model": ai.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 700,
            "temperature": 0.3,
        }
        async with httpx.AsyncClient(timeout=40.0) as client:
            resp = await client.post(url, headers=headers, content=json.dumps(body))
        if resp.status_code < 400:
            data = resp.json()
            return str(data["choices"][0]["message"]["content"] or "")
    text, _cost = await claude_chat(db, [{"role": "user", "content": prompt}], max_tokens=700)
    return text


async def answer_rich(db: AsyncSession, user: User, question: str) -> dict:
    """Hibrid cavab (0 AZN lokal naviqasiya + canlı baza alətləri -> lazım olduqda AI)."""
    question = " ".join(question.split())

    # 1) 0 AZN lokal naviqasiya və canlı baza sorğuları (şagird nəticələri, top şagirdlər, satış/balans)
    local_res: BrainActionResult | None = await try_exam_create_command(db, user, question)
    if local_res is None:
        local_res = await try_set_command(db, user, question)
    if local_res is None:
        local_res = await try_local_command(db, user, question)
    if local_res is not None:
        now = datetime.utcnow()
        db.add(SystemBrainMessage(user_id=user.id, role="local_user", content=question[:2000], created_at=now))
        db.add(
            SystemBrainMessage(
                user_id=user.id,
                role="local_assistant",
                content=pack_message_content(local_res.answer, local_res.cards),
                created_at=now,
            )
        )
        await db.commit()
        quota = await get_ai_quota(db, user)
        return {
            "answer": local_res.answer,
            "spoken_text": local_res.spoken_text or local_res.answer,
            "navigate_to": local_res.navigate_to,
            "navigate_label": local_res.navigate_label,
            "cards": local_res.cards,
            "used_ai": False,
            "quota": quota,
        }

    # 2) Menecer/operator üçün gündəlik AI limiti (50/gün); Admin limitsiz
    quota = await get_ai_quota(db, user)
    if quota["limit"] is not None and (quota["remaining"] or 0) <= 0:
        limit_msg = (
            f"Bu gün üçün {quota['limit']} AI sualı limitiniz dolub. "
            "Səsli səhifə keçidləri, şagirdin son imtahan nəticələri və satış/balans sorğuları "
            "limitsiz və pulsuz işləməyə davam edir. AI limiti sabah yenilənəcək."
        )
        return {
            "answer": limit_msg,
            "spoken_text": limit_msg,
            "navigate_to": None,
            "navigate_label": None,
            "cards": [],
            "used_ai": False,
            "quota": quota,
        }

    # 3) AI cavabı
    state = await snapshot(db, user)
    processes = await process_lines(db, user)
    notes = await notes_for(db, user.id)
    past = await history(db, user.id)
    if processes:
        await remember(db, user.id, "process", "Son proses: " + processes[0])
    memory = "\n".join(f"- {n.content}" for n in notes) or "- hələ yaddaş yoxdur"
    process_text = "\n".join(f"- {line}" for line in processes) or "- son proses yoxdur"
    transcript = "\n".join(
        f"{'user' if 'user' in m.role else 'assistant'}: {unpack_message_content(m.content)[0][:600]}" for m in past[-8:]
    )
    prompt = (
        "Sən imtahan sisteminin səsli ümumi beynisən. Azərbaycan dilində, qısa, səlis və bu istifadəçiyə uyğun cavab ver.\n"
        "Yalnız aşağıdakı məlumatdan istifadə et. Şifrə, token və başqa kursun məlumatını yazma.\n"
        "Məlumatı dəyişdiyini demə. Lazım olsa paneldə hansı bölməyə keçəcəyini de.\n"
        "Cavabı yalnız JSON ver: {\"answer\":\"...\",\"remember\":[\"bu istifadəçi haqqında qısa qeyd\"]}\n"
        "remember yalnız davamlı vərdiş və ya ehtiyac olduqda dolsun.\n\n"
        f"{state}\n\nYaddaş:\n{memory}\n\nProseslər:\n{process_text}\n\nSöhbət:\n{transcript}\n\nSual: {question}"
    )
    used_ai = False
    try:
        text = await _call_configured_llm(db, prompt)
        reply, learned = parse_brain_reply(text)
        used_ai = True
    except OcrUnavailable:
        reply, learned = "AI hazırda bağlıdır. Sadə səsli əmrlər (səhifə açmaq, şagird nəticəsi, satış/balans) işləyir.\n" + state, []
    except Exception:
        reply, learned = "Beyin indi cavab verə bilmədi. Bir az sonra yenidən yoxlayın.", []

    now = datetime.utcnow()
    db.add(
        SystemBrainMessage(
            user_id=user.id,
            role="user" if used_ai else "local_user",
            content=question[:2000],
            created_at=now,
        )
    )
    db.add(
        SystemBrainMessage(
            user_id=user.id,
            role="assistant" if used_ai else "local_assistant",
            content=reply,
            created_at=now,
        )
    )
    for note in learned:
        await remember(db, user.id, "lesson", note)
    await db.commit()
    quota_after = await get_ai_quota(db, user)
    return {
        "answer": reply,
        "spoken_text": reply[:400],
        "navigate_to": None,
        "navigate_label": None,
        "cards": [],
        "used_ai": used_ai,
        "quota": quota_after,
    }


async def answer(db: AsyncSession, user: User, question: str) -> str:
    res = await answer_rich(db, user, question)
    return str(res["answer"])
