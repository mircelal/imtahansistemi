"""Ümumi beyin: birinci növbə — şagird, proqram, xəbər, bonus, haqqında mətn, açıq sual."""

from __future__ import annotations

import re

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import BonusReward, CertificateProgram, ContentPost, Student, User, UserRole
from app.services.brain_left_commands import _pick_exam
from app.services.brain_rest_commands import RestDraft, _admin_only, _ask, _courses, _done, _fail, _last, _menu, _yes
from app.services.voice_brain_tools import BrainActionResult, norm_az

_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_STAFF = (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)


def _stop(pending, norm: str) -> bool:
    return pending is not None and (norm in _CANCEL or norm.startswith("legv") or norm.startswith("dayandir"))


async def _student_by_name(db, text: str) -> Student | None:
    rows = list((await db.scalars(select(Student).where(Student.full_name.ilike(f"%{text.strip()}%")).limit(6))).all())
    return rows[0] if len(rows) == 1 else None


async def try_student_create_command(db, user, text):
    prefix = "stuadd:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\bsagird", norm) and re.search(r"\byarat", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Şagird yaradılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yarat", "yarat"):
        return await _write_student_create(db, user, pending)
    draft = pending or RestDraft()
    if draft.name is None:
        if pending is not None and draft.stage == "name" and text.strip():
            draft.name = text.strip()[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Şagirdin adını yazın. Kursa bağlanmayacaq.", "Ad?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} kurssuz şagird kimi yaradılsın?", "Şagirdi yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _write_student_create(db, user, draft: RestDraft):
    from app.routers.students_admin import admin_create_student
    from app.schemas.courses import AdminStudentCreate

    try:
        row = await admin_create_student(AdminStudentCreate(full_name=draft.name or "", course_id=None), db, user)
    except HTTPException as exc:
        return _fail(exc, "Şagird yaradılmadı.")
    return _done(f"{row.full_name} yaradıldı. Kursa bağlanmadı.", "/students", "Şagirdlər")


async def try_student_edit_command(db, user, text):
    prefix = "stued:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\bsagird", norm) and re.search(r"\b(melumat|ad)", norm) and re.search(r"\bdeyis", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Şagird məlumatı dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_student_edit(db, user, pending)
    draft = pending or RestDraft()
    if draft.student_id is None:
        if pending is not None and draft.stage == "who":
            hit = await _student_by_name(db, text)
            if hit is not None:
                draft.student_id = hit.id
                draft.body = hit.full_name
        if draft.student_id is None:
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı şagirdin adını dəyişək? Adını yazın.", "Şagird adı?", ["Ləğv et"])
    if draft.name is None:
        if pending is not None and draft.stage == "name" and text.strip():
            draft.name = text.strip()[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, f"{draft.body}: yeni adı yazın.", "Yeni ad?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.body} adı {draft.name} olsun?", "Adı dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_student_edit(db, user, draft: RestDraft):
    from app.routers.students_admin import admin_update_student
    from app.schemas.courses import AdminStudentUpdate

    try:
        await admin_update_student(int(draft.student_id), AdminStudentUpdate(full_name=draft.name), db, user)
    except HTTPException as exc:
        return _fail(exc, "Şagird yenilənmədi.")
    return _done(f"Şagird adı {draft.name} oldu.", "/students", "Şagirdlər")


async def try_cert_program_edit_command(db, user, text):
    prefix = "certed:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"sertifikat", norm) and re.search(r"proqram", norm) and re.search(r"deyis", norm)):
        return None
    if user.role not in _STAFF or not await _menu(db, user, "certificates"):
        return BrainActionResult(answer="Sertifikat proqramını icazəsi olan işçi dəyişə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Proqram dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_cert_edit(db, user, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(CertificateProgram).order_by(CertificateProgram.id.desc()).limit(20))).all())
    if user.role != UserRole.ADMIN:
        ids = {c.id for c in await _courses(db, user)}
        rows = [r for r in rows if r.course_id in ids]
    if draft.program_id is None:
        if len(rows) == 1:
            draft.program_id = rows[0].id
            draft.body = rows[0].name
        elif pending is not None and draft.stage == "who":
            hits = [r for r in rows if norm_az(text) and norm_az(text) in norm_az(r.name)]
            if len(hits) == 1:
                draft.program_id = hits[0].id
                draft.body = hits[0].name
        if draft.program_id is None:
            if not rows:
                return BrainActionResult(answer="Dəyişəcək proqram yoxdur.", spoken_text="Proqram yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı proqramın adını dəyişək?", "Hansı proqram?", [r.name for r in rows[:6]])
    if draft.name is None:
        if pending is not None and draft.stage == "name" and text.strip():
            draft.name = text.strip()[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, f"{draft.body}: yeni adı yazın.", "Yeni ad?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.body}» adı {draft.name} olsun?", "Proqramı dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_cert_edit(db, user, draft: RestDraft):
    from app.routers.certificates import ProgramIn, update_program
    from app.services.certificates import FIELD_KEYS, normalize_fields

    row = await db.get(CertificateProgram, int(draft.program_id))
    if row is None:
        return BrainActionResult(answer="Proqram tapılmadı.", spoken_text="Proqram yoxdur.")
    fields = normalize_fields(row.fields) or list(FIELD_KEYS)
    try:
        await update_program(
            row.id,
            ProgramIn(
                course_id=row.course_id,
                name=draft.name or row.name,
                is_active=row.is_active,
                rule_type=row.rule_type,
                rule_value=row.rule_value,
                title=row.title,
                subtitle=row.subtitle,
                body_text=row.body_text,
                signer_name=row.signer_name,
                signer_title=row.signer_title,
                fields=fields,
            ),
            user,
            db,
        )
    except HTTPException as exc:
        return _fail(exc, "Proqram yenilənmədi.")
    return _done(f"Proqram adı {draft.name} oldu.", "/certificates", "Sertifikatlar")


async def try_news_edit_command(db, user, text):
    prefix = "newsed:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"xeber|elan", norm) and re.search(r"deyis|redakte", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Xəbər dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_news_edit(db, user, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(ContentPost).order_by(ContentPost.id.desc()).limit(8))).all())
    if draft.order_id is None:
        if len(rows) == 1:
            draft.order_id = rows[0].id
            draft.body = rows[0].title
        elif pending is not None and draft.stage == "who":
            hits = [r for r in rows if norm_az(text) and norm_az(text) in norm_az(r.title)]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.body = hits[0].title
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Dəyişəcək xəbər yoxdur.", spoken_text="Xəbər yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı xəbərin başlığını dəyişək?", "Hansı xəbər?", [r.title for r in rows[:6]])
    if draft.name is None:
        if pending is not None and draft.stage == "name" and text.strip():
            draft.name = text.strip()[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, f"«{draft.body}»: yeni başlığı yazın.", "Yeni başlıq?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.body}» başlığı {draft.name} olsun?", "Xəbəri dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_news_edit(db, user, draft: RestDraft):
    from app.routers.content import admin_update_content
    from app.schemas.content import ContentPostUpdate

    try:
        await admin_update_content(int(draft.order_id), ContentPostUpdate(title=draft.name), user, db)
    except HTTPException as exc:
        return _fail(exc, "Xəbər yenilənmədi.")
    return _done(f"Xəbər başlığı {draft.name} oldu.", "/admin/content", "Xəbərlər")


async def try_bonus_give_command(db, user, text):
    prefix = "bonusgive:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\bbonus", norm) and re.search(r"\bver", norm)):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Bonusu administrator və ya menecer verə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Bonus verilmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli ver", "ver"):
        return await _write_bonus_give(db, user, pending)
    draft = pending or RestDraft()
    rewards = list((await db.scalars(select(BonusReward).where(BonusReward.is_active.is_(True)).order_by(BonusReward.id.desc()).limit(8))).all())
    if draft.order_id is None:
        if len(rewards) == 1:
            draft.order_id = rewards[0].id
            draft.body = rewards[0].title
        elif pending is not None and draft.stage == "reward":
            hits = [r for r in rewards if norm_az(text) and norm_az(text) in norm_az(r.title)]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.body = hits[0].title
        if draft.order_id is None:
            if not rewards:
                return BrainActionResult(answer="Açıq bonus yoxdur.", spoken_text="Bonus yoxdur.")
            draft.stage = "reward"
            return _ask(prefix, draft, "Hansı bonusu verək?", "Hansı bonus?", [r.title for r in rewards[:6]])
    if draft.student_id is None:
        if pending is not None and draft.stage == "who":
            hit = await _student_by_name(db, text)
            if hit is not None:
                draft.student_id = hit.id
                draft.name = hit.full_name
        if draft.student_id is None:
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı şagirdə verək? Adını yazın.", "Şagird adı?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.body}» {draft.name} şagirdinə verilsin?", "Bonusu verim?", ["Bəli, ver", "Ləğv et"])


async def _write_bonus_give(db, user, draft: RestDraft):
    from app.routers.bonuses import manual_award
    from app.schemas.bonuses import ManualAwardCreate

    try:
        await manual_award(ManualAwardCreate(student_id=int(draft.student_id), reward_id=int(draft.order_id), note="Beyin"), db, user)
    except HTTPException as exc:
        return _fail(exc, "Bonus verilmədi.")
    return _done(f"{draft.name} şagirdinə bonus verildi.", "/admin/bonuses", "Bonuslar")


async def try_about_command(db, user, text):
    prefix = "about:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"haqqinda", norm) and re.search(r"metn|deyis|yaz", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Haqqında mətn dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_about(db, user, pending)
    draft = pending or RestDraft()
    if draft.body is None:
        if pending is not None and draft.stage == "text" and text.strip():
            draft.body = text.strip()[:4000]
        else:
            draft.stage = "text"
            return _ask(prefix, draft, "Yeni haqqında mətnini yazın.", "Mətn?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, "Haqqında mətn dəyişsin?", "Mətni dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_about(db, user, draft: RestDraft):
    from app.routers.settings import DEFAULT_SYSTEM_NAME, KEY_SCAN_PRICE_PER_SHEET_CENTS, KEY_SYSTEM_NAME, _get_setting, admin_update_settings
    from app.schemas.settings import SettingsUpdate
    from app.services.course_wallet import cents_to_amount

    name = await _get_setting(db, KEY_SYSTEM_NAME) or DEFAULT_SYSTEM_NAME
    raw = await _get_setting(db, KEY_SCAN_PRICE_PER_SHEET_CENTS)
    price = cents_to_amount(int(raw)) if raw and str(raw).isdigit() else 0
    try:
        await admin_update_settings(
            SettingsUpdate(system_name=name, about_text=draft.body, scan_price_per_sheet=price),
            user,
            db,
        )
    except HTTPException as exc:
        return _fail(exc, "Mətn yazılmadı.")
    return _done("Haqqında mətn yazıldı.", "/admin/settings", "Ayarlar")


async def try_open_distribute_command(db, user, text):
    prefix = "opendist:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"aciq sual|yoxlama", norm) and re.search(r"payla", norm)):
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Yoxlama paylanmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli payla", "payla"):
        return await _write_open_dist(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text, prefix, "Hansı imtahanın açıq suallarını paylayaq?")
    if ask:
        return ask
    draft.stage = "confirm"
    draft.name = exam.title
    return _ask(prefix, draft, f"{exam.title} açıq sualları paylansın?", "Paylayım?", ["Bəli, payla", "Ləğv et"])


async def _write_open_dist(db, user, draft: RestDraft):
    from app.routers.open_questions import post_distribute_tasks
    from app.schemas.open_questions import DistributeTasksIn

    try:
        await post_distribute_tasks(DistributeTasksIn(exam_id=int(draft.exam_id), distribution_mode="auto"), db, user)
    except HTTPException as exc:
        return _fail(exc, "Yoxlama paylanmadı.")
    return _done(f"{draft.name} açıq sualları paylandı.", "/yoxlama", "Yoxlama")


async def try_open_publish_command(db, user, text):
    prefix = "openpub:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"aciq sual|yoxlama", norm) and re.search(r"yayimla", norm)):
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Nəticə yayımlanmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yayimla", "yayimla"):
        return await _write_open_pub(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text, prefix, "Hansı imtahanın açıq sual nəticəsini yayımlayaq?")
    if ask:
        return ask
    draft.stage = "confirm"
    draft.name = exam.title
    return _ask(prefix, draft, f"{exam.title} açıq sual nəticəsi yayımlansın?", "Yayımlayım?", ["Bəli, yayımla", "Ləğv et"])


async def _write_open_pub(db, user, draft: RestDraft):
    from app.routers.open_questions import post_publish_exam_open_results

    try:
        await post_publish_exam_open_results(int(draft.exam_id), db, user)
    except HTTPException as exc:
        return _fail(exc, "Nəticə yayımlanmadı.")
    return _done(f"{draft.name} açıq sual nəticəsi yayımlandı.", "/yoxlama", "Yoxlama")


async def try_first_commands(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    for fn in (
        try_student_create_command,
        try_student_edit_command,
        try_cert_program_edit_command,
        try_news_edit_command,
        try_bonus_give_command,
        try_about_command,
        try_open_distribute_command,
        try_open_publish_command,
    ):
        res = await fn(db, user, text)
        if res is not None:
            return res
    return None
