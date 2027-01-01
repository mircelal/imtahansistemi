"""Ümumi beyin: satış, hesablama, kart, skan və saxlama yazıları — təsdiqdən sonra."""

from __future__ import annotations

import re

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    AnswerSheetLayoutPreset,
    AnswerSheetStock,
    AnswerSheetTemplate,
    BankQuestion,
    BonusAwardStatus,
    BonusReward,
    ContentPost,
    MarkerProfile,
    BonusRule,
    StudentBonusAward,
    BookletCatalogItem,
    BookletCourseOffer,
    Course,
    CourseOperator,
    CourseSheetAssignment,
    Exam,
    ExamScoringProfile,
    ExamTicket,
    ExamType,
    ScanSession,
    ScoringFormulaPreset,
    Student,
    TicketOrder,
    TicketOrderStatus,
    User,
    UserRole,
)
from app.services.brain_left_commands import _pick_exam
from app.services.brain_more_commands import _money, _pick_hits
from app.services.brain_rest_commands import RestDraft, _admin_only, _ask, _courses, _done, _fail, _last, _menu, _need_course, _yes
from app.services.brain_third_commands import _MENUS
from app.services.course_menu import normalize_menu_permissions
from app.services.student_course import students_of
from app.services.voice_brain_tools import BrainActionResult, norm_az

_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}


def _stop(pending, norm: str) -> bool:
    return pending is not None and (norm in _CANCEL or norm.startswith("legv") or norm.startswith("dayandir"))


async def _platform(db, user, draft, text, prefix, question):
    rows = list((await db.scalars(select(Exam).where(Exam.course_id.is_(None), Exam.is_active.is_(True)).order_by(Exam.id.desc()).limit(20))).all())
    if draft.exam_id is None:
        if pending_text := (text or ""):
            hits = _pick_hits(rows, pending_text, lambda r: r.title)
            if len(hits) == 1:
                draft.exam_id = hits[0].id
                draft.name = hits[0].title
        if draft.exam_id is None and len(rows) == 1:
            draft.exam_id = rows[0].id
            draft.name = rows[0].title
        if draft.exam_id is None:
            if not rows:
                return None, BrainActionResult(answer="Platform imtahanı yoxdur.", spoken_text="İmtahan yoxdur.")
            draft.stage = "exam"
            return None, _ask(prefix, draft, question, "Hansı imtahan?", [f"{r.title} №{r.id}" for r in rows[:6]])
    exam = await db.get(Exam, int(draft.exam_id))
    if exam is None or exam.course_id is not None:
        return None, BrainActionResult(answer="Platform imtahanı tapılmadı.", spoken_text="İmtahan tapılmadı.")
    draft.name = exam.title
    return exam, None


async def try_online_publish_command(db, user, text):
    prefix = "onsale:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"onlayn", norm) and re.search(r"satis", norm) and re.search(r"ac|bagla", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Onlayn satış dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli ac", "beli bagla", "ac", "bagla"):
        return await _write_online_publish(db, user, pending)
    draft = pending or RestDraft()
    if draft.role is None:
        draft.role = "off" if re.search(r"bagla", norm) else "on"
    exam, ask = await _platform(db, user, draft, text if pending is None or draft.stage == "exam" else "", prefix, "Hansı platform imtahanının onlayn satışını dəyişək?")
    if ask:
        return ask
    draft.stage = "confirm"
    verb = "bağlansın" if draft.role == "off" else "açılsın"
    yes = "Bəli, bağla" if draft.role == "off" else "Bəli, aç"
    return _ask(prefix, draft, f"{draft.name}: onlayn satış {verb}?", "Dəyişim?", [yes, "Ləğv et"])


async def _write_online_publish(db, user, draft: RestDraft):
    from app.routers.admin_course_exam_sales import admin_publish_exam
    from app.schemas.course_exam_sales import AdminSalePublishPatch

    try:
        await admin_publish_exam(int(draft.exam_id), AdminSalePublishPatch(published=draft.role != "off", all_courses=True), db, user)
    except HTTPException as exc:
        return _fail(exc, "Onlayn satış dəyişmədi.")
    return _done("Onlayn satış bağlandı." if draft.role == "off" else "Onlayn satış açıldı.", "/admin/ticket-sales", "Satış")


async def try_resale_command(db, user, text):
    prefix = "resale:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"bilet", norm) and re.search(r"satis", norm) and re.search(r"\bac", norm) and not re.search(r"onlayn", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Bilet satışı dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli ac", "ac"):
        return await _write_resale(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _platform(db, user, draft, text if pending is None or draft.stage == "exam" else "", prefix, "Hansı platform imtahanda bilet satışını açaq?")
    if ask:
        return ask
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: bilet satışı açılsın?", "Açım?", ["Bəli, aç", "Ləğv et"])


async def _write_resale(db, user, draft: RestDraft):
    from app.routers.exams import update_exam
    from app.schemas.exams import ExamUpdate

    try:
        await update_exam(int(draft.exam_id), ExamUpdate(resale_enabled=True), db, user)
    except HTTPException as exc:
        return _fail(exc, "Bilet satışı açılmadı.")
    return _done(f"{draft.name}: bilet satışı açıldı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")


async def try_course_price_command(db, user, text):
    prefix = "cprice:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"kurs", norm) and re.search(r"qiymet|tarif", norm) and re.search(r"bilet|skan", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Qiymət dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yaz", "yaz"):
        return await _write_course_price(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _platform(db, user, draft, text if pending is None or draft.stage == "exam" else "", prefix, "Hansı platform imtahanın qiymətini yazaq?")
    if ask:
        return ask
    need = await _need_course(db, user, draft, text if pending is not None and draft.stage == "course" else "", prefix, "Hansı kursun qiyməti?")
    if need:
        return need
    if draft.body is None:
        hit = _money(text) if pending is not None and draft.stage == "price" else None
        if hit:
            draft.body = hit
        else:
            draft.stage = "price"
            return _ask(prefix, draft, "Bilet qiymətini AZN ilə yazın.", "Qiymət?", ["Ləğv et"])
    if draft.capacity is None:
        hit = _money(text) if pending is not None and draft.stage == "scan" else None
        if hit:
            draft.capacity = int(round(float(hit) * 100))
        else:
            draft.stage = "scan"
            return _ask(prefix, draft, "Skan tarifini AZN ilə yazın.", "Tarif?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: bilet {draft.body} AZN, skan {draft.capacity / 100:g} AZN. Yazılsın?", "Yazım?", ["Bəli, yaz", "Ləğv et"])


async def _write_course_price(db, user, draft: RestDraft):
    from app.routers.tickets import set_exam_course_price
    from app.schemas.tickets import ExamCoursePriceSet

    try:
        await set_exam_course_price(
            int(draft.exam_id),
            ExamCoursePriceSet(course_id=int(draft.course_id), price_amount=float(draft.body or 0), grant_scan_price_cents=int(draft.capacity or 0), is_active=True),
            db,
            user,
        )
    except HTTPException as exc:
        return _fail(exc, "Qiymət yazılmadı.")
    return _done("Kurs qiyməti yazıldı.", "/admin/ticket-sales", "Satış")


async def try_order_confirm_command(db, user, text):
    prefix = "ordok:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"sifaris", norm) and re.search(r"tesdiq", norm) and re.search(r"bilet", norm) and not re.search(r"kitabca", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Sifarişi işçi təsdiqləyə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Sifariş təsdiqlənmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli tesdiqle", "tesdiqle"):
        return await _write_order_confirm(db, user, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(TicketOrder).where(TicketOrder.status == TicketOrderStatus.PENDING).order_by(TicketOrder.id.desc()).limit(12))).all())
    tickets = {t.id: t for t in (await db.scalars(select(ExamTicket).where(ExamTicket.id.in_([r.ticket_id for r in rows])))).all()} if rows else {}
    if user.role != UserRole.ADMIN:
        ids = {c.id for c in await _courses(db, user)}
        rows = [r for r in rows if tickets.get(r.ticket_id) and tickets[r.ticket_id].course_id in ids]
    rows = [r for r in rows if (r.payment_method or "") != "b2c"]
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = [r for r in rows if text.strip() == f"{r.buyer_name} №{r.id}" or norm_az(text) in norm_az(r.buyer_name)]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].buyer_name
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].buyer_name
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Gözləyən bilet sifarişi yoxdur.", spoken_text="Sifariş yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı sifarişi təsdiqləyək?", "Hansı sifariş?", [f"{r.buyer_name} №{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} sifarişi təsdiqlənsin?", "Təsdiqləyim?", ["Bəli, təsdiqlə", "Ləğv et"])


async def _write_order_confirm(db, user, draft: RestDraft):
    from app.routers.tickets import confirm_order

    try:
        await confirm_order(int(draft.order_id), db, user)
    except HTTPException as exc:
        return _fail(exc, "Sifariş təsdiqlənmədi.")
    return _done(f"{draft.name} sifarişi təsdiqləndi.", "/sales-tools", "Satış")


async def try_bulk_order_command(db, user, text):
    prefix = "bulkord:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"toplu", norm) and re.search(r"bilet", norm) and re.search(r"sifaris", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Toplu sifarişi işçi yarada bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Toplu sifariş yaranmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yarat", "yarat"):
        return await _write_bulk_order(db, user, pending)
    draft = pending or RestDraft()
    need = await _need_course(db, user, draft, text, prefix, "Hansı kurs üçün toplu sifariş?")
    if need:
        return need
    tickets = list((await db.scalars(select(ExamTicket).where(ExamTicket.course_id == int(draft.course_id), ExamTicket.is_active.is_(True)).order_by(ExamTicket.id.desc()).limit(8))).all())
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = _pick_hits(tickets, text, lambda r: r.title)
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].title
        elif len(tickets) == 1:
            draft.order_id = tickets[0].id
            draft.name = tickets[0].title
        if draft.order_id is None:
            if not tickets:
                return BrainActionResult(answer="Bilet yoxdur.", spoken_text="Bilet yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı bilet?", "Hansı bilet?", [f"{r.title} №{r.id}" for r in tickets[:6]])
    students = list((await db.scalars(select(Student).where(students_of(int(draft.course_id))).order_by(Student.id))).all())
    if draft.body is None:
        if pending is not None and draft.stage == "who2" and re.search(r"hamisi", norm):
            draft.body = ",".join(str(s.id) for s in students)
        elif pending is not None and draft.stage == "who2":
            hits = [s for s in students if norm_az(text) and norm_az(text) in norm_az(s.full_name)]
            if len(hits) == 1:
                draft.body = str(hits[0].id)
        elif len(students) == 1:
            draft.body = str(students[0].id)
        if draft.body is None:
            if not students:
                return BrainActionResult(answer="Kursda şagird yoxdur.", spoken_text="Şagird yoxdur.")
            draft.stage = "who2"
            return _ask(prefix, draft, "Hansı şagirdlər? Hamısı da olar.", "Kim?", ["Hamısı", "Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: {len(draft.body.split(','))} şagirdə toplu sifariş yaradılsın?", "Yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _write_bulk_order(db, user, draft: RestDraft):
    from app.routers.tickets import create_bulk_orders
    from app.schemas.tickets import TicketBulkOrderCreate

    ids = [int(x) for x in (draft.body or "").split(",") if x]
    try:
        out = await create_bulk_orders(int(draft.order_id), TicketBulkOrderCreate(student_ids=ids, auto_confirm=False), db, user)
    except HTTPException as exc:
        return _fail(exc, "Toplu sifariş yaranmadı.")
    return _done(f"Toplu sifariş yaradıldı: {out.created}.", "/sales-tools", "Satış")


async def try_dim_command(db, user, text):
    prefix = "dimstd:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"\bdim\b", norm) and re.search(r"standart|tetbiq", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="DİM standartı tətbiq olunmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli tetbiq et", "tetbiq et"):
        return await _write_dim(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text if pending is None or draft.stage == "exam" else "", prefix, "Hansı imtahana DİM standartı tətbiq edək?")
    if ask:
        return ask
    draft.name = exam.title
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: DİM standartı tətbiq olunsun?", "Tətbiq edim?", ["Bəli, tətbiq et", "Ləğv et"])


async def _write_dim(db, user, draft: RestDraft):
    from app.routers.exams import apply_dim_preset

    try:
        await apply_dim_preset(int(draft.exam_id), False, db, user)
    except HTTPException as exc:
        return _fail(exc, "DİM standartı tətbiq olunmadı.")
    return _done(f"{draft.name}: DİM standartı tətbiq olundu.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")


async def try_bank_bulk_command(db, user, text):
    prefix = "bankbulk:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"toplu", norm) and re.search(r"sual", norm) and re.search(r"baza|bank", norm) and not re.search(r"sil", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Suallar gətirilmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli getir", "getir"):
        return await _write_bank_bulk(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text if pending is None or draft.stage == "exam" else "", prefix, "Hansı imtahana toplu sual gətirək?")
    if ask:
        return ask
    draft.name = exam.title
    rows = list((await db.scalars(select(BankQuestion).order_by(BankQuestion.id).limit(500))).all())
    if user.role != UserRole.ADMIN:
        ids = {c.id for c in await _courses(db, user)}
        rows = [r for r in rows if r.course_id in ids or r.course_id is None]
    if not rows:
        return BrainActionResult(answer="Bazada sual yoxdur.", spoken_text="Sual yoxdur.")
    draft.body = ",".join(str(r.id) for r in rows)
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: bazadan {len(rows)} sual gətirilsin?", "Gətirim?", ["Bəli, gətir", "Ləğv et"])


async def _write_bank_bulk(db, user, draft: RestDraft):
    from app.routers.questions import create_questions_from_bank_bulk
    from app.schemas.question_bank import QuestionFromBankBulkCreate

    ids = [int(x) for x in (draft.body or "").split(",") if x]
    try:
        out = await create_questions_from_bank_bulk(int(draft.exam_id), QuestionFromBankBulkCreate(bank_question_ids=ids), db, user)
    except HTTPException as exc:
        return _fail(exc, "Suallar gətirilmədi.")
    return _done(f"{draft.name}: {out.imported} sual gətirildi.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")


async def _profiles(db, user):
    rows = list((await db.scalars(select(ExamScoringProfile).where(ExamScoringProfile.is_active.is_(True)).order_by(ExamScoringProfile.id.desc()))).all())
    if user.role != UserRole.ADMIN:
        ids = {c.id for c in await _courses(db, user)}
        rows = [r for r in rows if r.course_id in ids or r.course_id is None]
    return rows


async def try_profile_clone_command(db, user, text):
    prefix = "profclone:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"profil", norm) and re.search(r"klon|kopyala", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Profil klonlanmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli klonla", "klonla"):
        return await _write_profile_clone(db, user, pending)
    draft = pending or RestDraft()
    rows = await _profiles(db, user)
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = _pick_hits(rows, text, lambda r: r.name)
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].name
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].name
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Profil yoxdur.", spoken_text="Profil yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı profili klonlayaq?", "Hansı profil?", [f"{r.name} №{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} klonlansın?", "Klonlayım?", ["Bəli, klonla", "Ləğv et"])


async def _write_profile_clone(db, user, draft: RestDraft):
    from app.routers.exam_scoring_profiles import clone_scoring_profile

    try:
        row = await clone_scoring_profile(int(draft.order_id), None, db, user)
    except HTTPException as exc:
        return _fail(exc, "Profil klonlanmadı.")
    return _done(f"{row.name} yaradıldı.", "/scoring-profiles", "Hesablama")


async def try_profile_body_command(db, user, text):
    prefix = "profbody:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"profil", norm) and re.search(r"fenn|mezmun", norm) and re.search(r"deyis|yaz", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Profil məzmunu dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yaz", "yaz"):
        return await _write_profile_body(db, user, pending)
    draft = pending or RestDraft()
    rows = [r for r in await _profiles(db, user) if not r.is_builtin]
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = _pick_hits(rows, text, lambda r: r.name)
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].name
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].name
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Dəyişiləcək profil yoxdur. Sistem profilini əvvəl klonlayın.", spoken_text="Profil yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı profilin məzmununu dəyişək?", "Hansı profil?", [f"{r.name} №{r.id}" for r in rows[:6]])
    if draft.body is None:
        if pending is not None and draft.stage == "value" and text.strip():
            draft.body = text.strip()[:80]
        else:
            draft.stage = "value"
            return _ask(prefix, draft, "Fənn adını yazın.", "Fənn?", ["Ləğv et"])
    if draft.from_q is None or draft.to_q is None:
        hit = re.search(r"\b(\d{1,3})\s*[-–]\s*(\d{1,3})\b", text) if pending is not None and draft.stage == "range" else None
        if hit:
            draft.from_q, draft.to_q = int(hit.group(1)), int(hit.group(2))
        else:
            draft.stage = "range"
            return _ask(prefix, draft, "Sual aralığını yazın. Məsələn: 1-75.", "Aralıq?", ["Ləğv et"])
    if draft.role is None:
        if re.search(r"weighted|xetti", norm):
            draft.role = "weighted_linear"
        elif re.search(r"raw|sade|cem", norm):
            draft.role = "raw_sum"
        else:
            draft.stage = "formula"
            return _ask(prefix, draft, "Formula: sadə cəm, yoxsa xətti?", "Formula?", ["Sadə cəm", "Xətti", "Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: {draft.body} {draft.from_q}-{draft.to_q}, {draft.role}. Yazılsın?", "Yazım?", ["Bəli, yaz", "Ləğv et"])


async def _write_profile_body(db, user, draft: RestDraft):
    from app.routers.exam_scoring_profiles import update_scoring_profile
    from app.schemas.exam_scoring_profiles import ExamScoringProfileUpdate

    code = re.sub(r"[^a-z0-9]+", "", norm_az(draft.body or "fenn"))[:16] or "fenn"
    cfg = {"subjects": [{"code": code, "title": draft.body, "weight": 1, "from_q": int(draft.from_q), "to_q": int(draft.to_q), "formula": draft.role or "raw_sum"}]}
    try:
        await update_scoring_profile(int(draft.order_id), ExamScoringProfileUpdate(formula_config=cfg), None, db, user)
    except HTTPException as exc:
        return _fail(exc, "Profil məzmunu yazılmadı.")
    return _done(f"{draft.name} məzmunu yazıldı.", "/scoring-profiles", "Hesablama")


async def try_formula_body_command(db, user, text):
    prefix = "formbody:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"formul", norm) and re.search(r"muherrik|emsal", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Formula dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yaz", "yaz"):
        return await _write_formula_body(db, user, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(ScoringFormulaPreset).where(ScoringFormulaPreset.is_active.is_(True), ScoringFormulaPreset.is_builtin.is_(False)).order_by(ScoringFormulaPreset.id.desc()).limit(8))).all())
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = _pick_hits(rows, text, lambda r: r.label)
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].label
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].label
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Dəyişiləcək formula yoxdur.", spoken_text="Formula yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı formulanı dəyişək?", "Hansı formula?", [f"{r.label} №{r.id}" for r in rows[:6]])
    if draft.role is None:
        if re.search(r"weighted|xetti", norm):
            draft.role = "weighted_linear"
        elif re.search(r"raw|sade|cem", norm):
            draft.role = "raw_sum"
        else:
            draft.stage = "engine"
            return _ask(prefix, draft, "Mühərrik: sadə cəm, yoxsa xətti?", "Mühərrik?", ["Sadə cəm", "Xətti", "Ləğv et"])
    if draft.role == "weighted_linear" and draft.body is None:
        hit = _money(text) if pending is not None and draft.stage == "value" else None
        if hit:
            draft.body = hit
        else:
            draft.stage = "value"
            return _ask(prefix, draft, "Qapalı sual əmsalını yazın.", "Əmsal?", ["Ləğv et"])
    draft.stage = "confirm"
    extra = f", əmsal {draft.body}" if draft.body else ""
    return _ask(prefix, draft, f"{draft.name}: {draft.role}{extra}. Yazılsın?", "Yazım?", ["Bəli, yaz", "Ləğv et"])


async def _write_formula_body(db, user, draft: RestDraft):
    from app.routers.scoring_formula_presets import update_formula_preset
    from app.schemas.scoring_formula_presets import ScoringFormulaPresetUpdate

    params = {}
    if draft.role == "weighted_linear":
        coeff = float(draft.body or 1)
        params = {"closed_coeff": coeff, "open_coded_coeff": coeff, "open_written_coeff": coeff, "relative_max": 100, "round_step": 0.1, "guess_correction": False, "options_k": 4}
    try:
        await update_formula_preset(int(draft.order_id), ScoringFormulaPresetUpdate(engine=draft.role, default_params=params), db, user)
    except HTTPException as exc:
        return _fail(exc, "Formula yazılmadı.")
    return _done(f"{draft.name} yeniləndi.", "/scoring-profiles", "Formulalar")


async def try_type_profile_command(db, user, text):
    prefix = "typeprof:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"imtahan\s*nov", norm) and re.search(r"profil", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Növə profili menecer bağlaya bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Profil bağlanmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli bagla", "bagla"):
        return await _write_type_profile(db, user, pending)
    draft = pending or RestDraft()
    types = list((await db.scalars(select(ExamType).where(ExamType.is_active.is_(True)).order_by(ExamType.id.desc()).limit(12))).all())
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = _pick_hits(types, text, lambda r: r.label)
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].label
        elif len(types) == 1:
            draft.order_id = types[0].id
            draft.name = types[0].label
        if draft.order_id is None:
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı imtahan növü?", "Hansı növ?", [f"{r.label} №{r.id}" for r in types[:6]])
    rows = await _profiles(db, user)
    if draft.program_id is None:
        if pending is not None and draft.stage == "prof":
            hits = _pick_hits(rows, text, lambda r: r.name)
            if len(hits) == 1:
                draft.program_id = hits[0].id
                draft.body = hits[0].name
        elif len(rows) == 1:
            draft.program_id = rows[0].id
            draft.body = rows[0].name
        if draft.program_id is None:
            draft.stage = "prof"
            return _ask(prefix, draft, "Hansı profil bağlansın?", "Hansı profil?", [f"{r.name} №{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: {draft.body} bağlansın?", "Bağlayım?", ["Bəli, bağla", "Ləğv et"])


async def _write_type_profile(db, user, draft: RestDraft):
    from app.routers.exam_types import update_exam_type
    from app.schemas.exam_types import ExamTypeUpdate

    try:
        await update_exam_type(int(draft.order_id), ExamTypeUpdate(default_scoring_profile_id=int(draft.program_id)), db, user)
    except HTTPException as exc:
        return _fail(exc, "Profil bağlanmadı.")
    return _done(f"{draft.name}: profil bağlandı.", "/scoring-profiles", "İmtahan növləri")


async def try_preset_copy_command(db, user, text):
    prefix = "presetcp:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"sablon", norm) and re.search(r"kopyala|suret", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Şablon kopyalanmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli kopyala", "kopyala"):
        return await _write_preset_copy(db, user, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(AnswerSheetLayoutPreset).order_by(AnswerSheetLayoutPreset.id.desc()).limit(12))).all())
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = _pick_hits(rows, text, lambda r: r.name)
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].name
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].name
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Şablon yoxdur.", spoken_text="Şablon yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı şablonu kopyalayaq?", "Hansı şablon?", [f"{r.name} №{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} kopyalansın?", "Kopyalayım?", ["Bəli, kopyala", "Ləğv et"])


async def _write_preset_copy(db, user, draft: RestDraft):
    from app.routers.answer_sheet_presets import duplicate_answer_sheet_preset

    try:
        row = await duplicate_answer_sheet_preset(int(draft.order_id), db, user, "surəti")
    except HTTPException as exc:
        return _fail(exc, "Şablon kopyalanmadı.")
    name = getattr(row, "name", None) or draft.name
    return _done(f"{name} yaradıldı.", "/designer", "Şablon")


async def try_stock_preset_command(db, user, text):
    prefix = "stockpr:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"stok", norm) and re.search(r"sablon", norm) and re.search(r"cevir|kopyala", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Stok çevrilmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli cevir", "cevir"):
        return await _write_stock_preset(db, user, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(AnswerSheetStock).order_by(AnswerSheetStock.id.desc()).limit(12))).all())
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = _pick_hits(rows, text, lambda r: r.name)
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].name
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].name
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Stok yoxdur.", spoken_text="Stok yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı stoku şablona çevirək?", "Hansı stok?", [f"{r.name} №{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} şablona çevrilsin?", "Çevirim?", ["Bəli, çevir", "Ləğv et"])


async def _write_stock_preset(db, user, draft: RestDraft):
    from app.routers.answer_sheet_stocks import clone_answer_sheet_stock_to_preset

    try:
        out = await clone_answer_sheet_stock_to_preset(int(draft.order_id), db, user)
    except HTTPException as exc:
        return _fail(exc, "Stok çevrilmədi.")
    return _done(f"{out.get('name') or draft.name} şablonu yaradıldı.", "/designer", "Şablon")


async def try_sheet_unassign_command(db, user, text):
    prefix = "sheetoff:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"kurs", norm) and re.search(r"kart", norm) and re.search(r"sil", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Kart silinmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sil", "sil"):
        return await _write_sheet_unassign(db, user, pending)
    draft = pending or RestDraft()
    need = await _need_course(db, user, draft, text, prefix, "Hansı kursun kartını silək?")
    if need:
        return need
    rows = list((await db.scalars(select(CourseSheetAssignment).where(CourseSheetAssignment.course_id == int(draft.course_id)).order_by(CourseSheetAssignment.id.desc()))).all())
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = [r for r in rows if text.strip() == f"№{r.id}" or text.strip().endswith(f"№{r.id}")]
            if len(hits) == 1:
                draft.order_id = hits[0].id
        elif len(rows) == 1:
            draft.order_id = rows[0].id
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Təyinat yoxdur.", spoken_text="Təyinat yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı təyinat silinsin?", "Hansı?", [f"№{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"Təyinat №{draft.order_id} silinsin?", "Silim?", ["Bəli, sil", "Ləğv et"])


async def _write_sheet_unassign(db, user, draft: RestDraft):
    from app.routers.courses import delete_course_sheet_assignment

    try:
        await delete_course_sheet_assignment(int(draft.course_id), int(draft.order_id), db, user)
    except HTTPException as exc:
        return _fail(exc, "Kart silinmədi.")
    return _done("Kart təyinatı silindi.", f"/courses/{draft.course_id}", "Kurs")


async def try_operator_menu_command(db, user, text):
    prefix = "opmenu:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"operator", norm) and re.search(r"menyu", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Operator menyusunu menecer dəyişə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Menyu dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_operator_menu(db, user, pending)
    draft = pending or RestDraft()
    need = await _need_course(db, user, draft, text, prefix, "Hansı kursun operator menyusu?")
    if need:
        return need
    links = list((await db.scalars(select(CourseOperator).where(CourseOperator.course_id == int(draft.course_id)))).all())
    users = {u.id: u for u in (await db.scalars(select(User).where(User.id.in_([r.operator_user_id for r in links])))).all()} if links else {}
    if draft.user_id is None:
        if pending is not None and draft.stage == "who":
            hits = [r for r in links if users.get(r.operator_user_id) and norm_az(text) in norm_az(users[r.operator_user_id].full_name)]
            if len(hits) == 1:
                draft.user_id = hits[0].operator_user_id
                draft.name = users[hits[0].operator_user_id].full_name
        elif len(links) == 1 and users.get(links[0].operator_user_id):
            draft.user_id = links[0].operator_user_id
            draft.name = users[links[0].operator_user_id].full_name
        if draft.user_id is None:
            if not links:
                return BrainActionResult(answer="Operator yoxdur.", spoken_text="Operator yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı operator?", "Hansı operator?", [users[r.operator_user_id].full_name for r in links[:6] if r.operator_user_id in users])
    if draft.role is None:
        hit = next((key for key, label in _MENUS if norm_az(label) in norm or key in norm), None)
        if pending is not None and draft.stage == "menu":
            hit = next((key for key, label in _MENUS if norm_az(text) == norm_az(label) or key == norm), hit)
        if hit:
            draft.role = hit
        else:
            draft.stage = "menu"
            return _ask(prefix, draft, "Hansı menyu?", "Hansı menyu?", [label for _, label in _MENUS[:8]])
    if draft.body is None:
        if re.search(r"bagla", norm):
            draft.body = "close"
        elif re.search(r"\bac", norm):
            draft.body = "open"
        else:
            draft.stage = "action"
            return _ask(prefix, draft, "Menyu açılsın, yoxsa bağlansın?", "Açılsın?", ["Açılsın", "Bağlansın", "Ləğv et"])
    draft.stage = "confirm"
    verb = "bağlansın" if draft.body == "close" else "açılsın"
    return _ask(prefix, draft, f"{draft.name}: menyu {verb}?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_operator_menu(db, user, draft: RestDraft):
    from app.routers.courses import update_course_staff
    from app.schemas.courses import CourseStaffUpdate

    link = await db.scalar(select(CourseOperator).where(CourseOperator.course_id == int(draft.course_id), CourseOperator.operator_user_id == int(draft.user_id)))
    course = await db.get(Course, int(draft.course_id))
    course_menus = normalize_menu_permissions(course.menu_permissions if course else [])
    current = normalize_menu_permissions(link.menu_permissions if link and link.menu_permissions is not None else course_menus)
    nxt = [key for key in course_menus if key in set(current) | ({draft.role} if draft.body == "open" else set()) and not (draft.body == "close" and key == draft.role)]
    try:
        await update_course_staff(int(draft.course_id), int(draft.user_id), CourseStaffUpdate(menu_permissions=nxt), db, user)
    except HTTPException as exc:
        return _fail(exc, "Menyu dəyişmədi.")
    return _done(f"{draft.name} menyusu dəyişdi.", f"/courses/{draft.course_id}?tab=operators", "Operatorlar")


async def try_scan_course_command(db, user, text):
    prefix = "scancrs:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"skan", norm) and re.search(r"kurs", norm) and re.search(r"sec|netic", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Kurs seçilmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sec", "sec"):
        return await _write_scan_course(db, user, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(ScanSession).order_by(ScanSession.id.desc()).limit(8))).all())
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = [r for r in rows if text.strip() in {f"Skan №{r.id}", f"№{r.id}", str(r.id)}]
            if len(hits) == 1:
                draft.order_id = hits[0].id
        elif len(rows) == 1:
            draft.order_id = rows[0].id
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Skan partiyası yoxdur.", spoken_text="Partiya yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı skan partiyası?", "Hansı partiya?", [f"Skan №{r.id}" for r in rows[:6]])
    need = await _need_course(db, user, draft, text if pending is not None and draft.stage == "course" else "", prefix, "Nəticə hansı kursa getsin?")
    if need:
        return need
    draft.stage = "confirm"
    return _ask(prefix, draft, f"Skan №{draft.order_id} nəticəsi seçilmiş kursa getsin?", "Seçim?", ["Bəli, seç", "Ləğv et"])


async def _write_scan_course(db, user, draft: RestDraft):
    from app.routers.scans import set_session_courses
    from app.schemas.scans import ScanSessionCoursesUpdate

    try:
        await set_session_courses(int(draft.order_id), ScanSessionCoursesUpdate(course_ids=[int(draft.course_id)]), db, user)
    except HTTPException as exc:
        return _fail(exc, "Kurs seçilmədi.")
    return _done("Skan partiyasının kursu seçildi.", "/scan", "Skan")


async def try_scan_process_command(db, user, text):
    prefix = "scanrun:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"skan", norm) and re.search(r"emal", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Emal başlamadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli gonder", "gonder"):
        return await _write_scan_process(db, user, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(ScanSession).order_by(ScanSession.id.desc()).limit(8))).all())
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = [r for r in rows if text.strip() in {f"Skan №{r.id}", f"№{r.id}", str(r.id)}]
            if len(hits) == 1:
                draft.order_id = hits[0].id
        elif len(rows) == 1:
            draft.order_id = rows[0].id
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Skan partiyası yoxdur.", spoken_text="Partiya yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı skanı emala göndərək?", "Hansı partiya?", [f"Skan №{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"Skan №{draft.order_id} emala göndərilsin?", "Göndərim?", ["Bəli, göndər", "Ləğv et"])


async def _write_scan_process(db, user, draft: RestDraft):
    from app.routers.scans import queue_process_session

    try:
        await queue_process_session(int(draft.order_id), db, user)
    except HTTPException as exc:
        return _fail(exc, "Emal başlamadı.")
    except Exception:
        return BrainActionResult(answer="Emal başlamadı.", spoken_text="Emal başlamadı.")
    return _done(f"Skan №{draft.order_id} emala göndərildi.", "/scan", "Skan")


async def try_purge_command(db, user, text):
    prefix = "purge:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"saxlama|skan", norm) and re.search(r"sekil", norm) and re.search(r"sil|temizle", norm) and not re.search(r"\bay|partiya", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Şəkillər silinmedi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sil", "sil"):
        return await _write_purge(db, user, pending)
    draft = pending or RestDraft(stage="confirm")
    draft.stage = "confirm"
    return _ask(prefix, draft, "Müddəti bitmiş skan şəkilləri indi silinsin? Ballar qalır.", "Silim?", ["Bəli, sil", "Ləğv et"])


async def _write_purge(db, user, draft: RestDraft):
    from app.routers.admin_storage import purge_now

    try:
        out = await purge_now(False, user, db)
    except HTTPException as exc:
        return _fail(exc, "Şəkillər silinmedi.")
    return _done(f"Skan şəkilləri silindi: {out.objects_deleted}.", "/admin/settings", "Ayarlar")


_MONTHS = {
    "yanvar": 1,
    "fevral": 2,
    "mart": 3,
    "aprel": 4,
    "may": 5,
    "iyun": 6,
    "iyul": 7,
    "avqust": 8,
    "sentyabr": 9,
    "oktyabr": 10,
    "noyabr": 11,
    "dekabr": 12,
}
_TRIGGERS = (
    ("imtahan", "exam_score", "İmtahan faizi"),
    ("fenn", "subject_score", "Fənn faizi"),
    ("cehd", "attempt_count", "Cəhd sayı"),
    ("seviyye", "performance_band", "Ümumi səviyyə"),
)


def _detail(exc: HTTPException, fallback: str) -> BrainActionResult:
    detail = exc.detail
    if isinstance(detail, dict):
        detail = detail.get("message") or fallback
    elif not isinstance(detail, str):
        detail = fallback
    return BrainActionResult(answer=str(detail), spoken_text=str(detail))


def _month_of(norm: str) -> int | None:
    for name, num in _MONTHS.items():
        if re.search(rf"\b{name}", norm):
            return num
    hit = re.search(r"\b(1[0-2]|[1-9])\b", norm)
    return int(hit.group(1)) if hit else None


def _year_of(norm: str) -> int | None:
    hit = re.search(r"\b(20\d{2})\b", norm)
    return int(hit.group(1)) if hit else None


async def try_order_cancel_command(db, user, text):
    prefix = "ordoff:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"sifaris", norm) and re.search(r"legv", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR) or not await _menu(db, user, "sales"):
        return BrainActionResult(answer="Bilet sifarişini satış işçisi ləğv edə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Sifariş ləğv olunmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli legv et", "legv et"):
        return await _write_order_cancel(db, user, pending)
    draft = pending or RestDraft()
    need = await _need_course(db, user, draft, text, prefix, "Hansı kursun satılmış biletini ləğv edək?")
    if need:
        return need
    rows = list(
        (
            await db.scalars(
                select(TicketOrder)
                .join(ExamTicket, ExamTicket.id == TicketOrder.ticket_id)
                .where(
                    ExamTicket.course_id == int(draft.course_id),
                    TicketOrder.status.in_((TicketOrderStatus.PENDING, TicketOrderStatus.CONFIRMED)),
                    TicketOrder.payment_method != "course_exam_b2c",
                )
                .order_by(TicketOrder.id.desc())
                .limit(20)
            )
        ).all()
    )
    if draft.order_id is None:
        hits = [r for r in rows if norm_az(r.buyer_name) and norm_az(r.buyer_name) in norm]
        if len(hits) == 1:
            draft.order_id = hits[0].id
            draft.name = hits[0].buyer_name
        elif pending is not None and draft.stage == "who":
            hits = [r for r in rows if text.strip() == f"{r.buyer_name} №{r.id}" or (norm_az(text) and norm_az(text) in norm_az(r.buyer_name))]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].buyer_name
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Ləğv ediləcək bilet sifarişi yoxdur.", spoken_text="Sifariş yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı bilet sifarişini ləğv edək?", "Hansı sifariş?", [f"{r.buyer_name} №{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} bilet sifarişi ləğv olunsun?", "Ləğv edim?", ["Bəli, ləğv et", "Dayandır"])


async def _write_order_cancel(db, user, draft: RestDraft):
    from app.routers.tickets import cancel_order

    try:
        await cancel_order(int(draft.order_id), db, user)
    except HTTPException as exc:
        return _detail(exc, "Sifariş ləğv olunmadı.")
    return _done(f"{draft.name} bilet sifarişi ləğv olundu.", "/students", "Biletlər")


async def try_operator_attach_command(db, user, text):
    prefix = "opatt:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"movcud", norm) and re.search(r"operator", norm) and re.search(r"bagla|teyin", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Operatoru menecer və ya administrator bağlaya bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Operator bağlanmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli bagla", "bagla"):
        return await _write_operator_attach(db, user, pending)
    draft = pending or RestDraft()
    need = await _need_course(db, user, draft, text, prefix, "Hansı kursa mövcud operator bağlayaq?")
    if need:
        return need
    taken = set((await db.scalars(select(CourseOperator.operator_user_id).where(CourseOperator.course_id == int(draft.course_id)))).all())
    rows = [
        r
        for r in (await db.scalars(select(User).where(User.role == UserRole.OPERATOR, User.deleted_at.is_(None)).order_by(User.id.desc()).limit(20))).all()
        if r.id not in taken
    ]
    if draft.user_id is None:
        hits = _pick_hits(rows, text if pending is None or draft.stage == "who" else "", lambda r: r.full_name)
        if len(hits) == 1:
            draft.user_id = hits[0].id
            draft.name = hits[0].full_name
        elif len(rows) == 1:
            draft.user_id = rows[0].id
            draft.name = rows[0].full_name
        if draft.user_id is None:
            if not rows:
                return BrainActionResult(answer="Bağlanacaq operator yoxdur.", spoken_text="Operator yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı operatoru bağlayaq?", "Hansı operator?", [f"{r.full_name} №{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} bu kursa bağlansın?", "Bağlayım?", ["Bəli, bağla", "Ləğv et"])


async def _write_operator_attach(db, user, draft: RestDraft):
    from app.routers.courses import attach_course_operator
    from app.schemas.courses import CourseOperatorAttachRequest

    try:
        await attach_course_operator(int(draft.course_id), CourseOperatorAttachRequest(operator_user_id=int(draft.user_id)), db, user)
    except HTTPException as exc:
        return _detail(exc, "Operator bağlanmadı.")
    return _done(f"{draft.name} kursa bağlandı.", f"/courses/{draft.course_id}?tab=operators", "Operatorlar")


async def try_course_existing_command(db, user, text):
    prefix = "courseexist:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"movcud", norm) and re.search(r"menecer", norm) and re.search(r"kurs", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Kurs yaradılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yarat", "yarat"):
        return await _write_course_existing(db, user, pending)
    draft = pending or RestDraft()
    raw = text.strip()
    if draft.name is None:
        if pending is not None and draft.stage == "name" and raw:
            draft.name = raw[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Yeni kursun adını yazın.", "Kurs adı?", ["Ləğv et"])
    rows = list((await db.scalars(select(User).where(User.role == UserRole.MANAGER, User.deleted_at.is_(None)).order_by(User.id.desc()).limit(20))).all())
    if draft.user_id is None:
        hits = _pick_hits(rows, raw if pending is None or draft.stage == "who" else "", lambda r: r.full_name)
        if len(hits) == 1:
            draft.user_id = hits[0].id
            draft.body = hits[0].full_name
        elif len(rows) == 1:
            draft.user_id = rows[0].id
            draft.body = rows[0].full_name
        if draft.user_id is None:
            if not rows:
                return BrainActionResult(answer="Mövcud menecer yoxdur.", spoken_text="Menecer yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı menecerə bağlayaq?", "Hansı menecer?", [f"{r.full_name} №{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} kursu, menecer {draft.body} olsun?", "Kursu yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _write_course_existing(db, user, draft: RestDraft):
    from app.routers.courses import setup_course
    from app.schemas.courses import CourseSetupRequest
    from app.services.course_menu import MENU_KEYS

    try:
        created = await setup_course(
            CourseSetupRequest(name=(draft.name or "").strip(), manager_mode="existing", manager_user_id=int(draft.user_id), menu_permissions=list(MENU_KEYS)),
            db,
            user,
        )
    except HTTPException as exc:
        return _detail(exc, "Kurs yazılmadı.")
    return _done(f"{created.name} kursu yaradıldı.", f"/courses/{created.id}", "Kurs")


async def try_scan_open_command(db, user, text):
    prefix = "scannew:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"skan", norm) and re.search(r"partiya", norm) and re.search(r"ac|yeni", norm) and not re.search(r"operator", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Skan partiyasını işçi aça bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Partiya açılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli ac", "ac"):
        return await _write_scan_open(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text if pending is None or draft.stage == "exam" else "", prefix, "Hansı imtahan üçün yeni skan partiyası açaq?")
    if ask:
        return ask
    draft.name = exam.title
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} üçün yeni skan partiyası açılsın?", "Açım?", ["Bəli, aç", "Ləğv et"])


async def _write_scan_open(db, user, draft: RestDraft):
    from app.routers.scans import ensure_session
    from app.schemas.scans import ScanSessionEnsure

    try:
        row = await ensure_session(ScanSessionEnsure(exam_id=int(draft.exam_id), force_new=True), db, user)
    except HTTPException as exc:
        return _detail(exc, "Partiya açılmadı.")
    return _done(f"Skan №{row.id} açıldı.", "/scan", "Skan")


async def try_sheet_finalize_command(db, user, text):
    prefix = "sheetok:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"kart", norm) and re.search(r"tesdiq", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Kart təsdiqlənmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli tesdiqle", "tesdiqle"):
        return await _write_sheet_finalize(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text if pending is None or draft.stage == "exam" else "", prefix, "Hansı imtahanın cavab kartını təsdiqləyək?")
    if ask:
        return ask
    draft.name = exam.title
    rows = list((await db.scalars(select(AnswerSheetTemplate).where(AnswerSheetTemplate.exam_id == exam.id, AnswerSheetTemplate.is_draft.is_(True)).order_by(AnswerSheetTemplate.id.desc()).limit(8))).all())
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = [r for r in rows if text.strip() in {f"Kart №{r.id}", f"№{r.id}", str(r.id)}]
            if len(hits) == 1:
                draft.order_id = hits[0].id
        elif len(rows) == 1:
            draft.order_id = rows[0].id
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Təsdiqlənəcək kart qaralaması yoxdur.", spoken_text="Qaralama yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı kart qaralamasını təsdiqləyək?", "Hansı kart?", [f"Kart №{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} kartı təsdiqlənib PDF olsun?", "Təsdiqləyim?", ["Bəli, təsdiqlə", "Ləğv et"])


async def _write_sheet_finalize(db, user, draft: RestDraft):
    from app.routers.answer_sheets import finalize_answer_sheet_draft

    try:
        await finalize_answer_sheet_draft(int(draft.exam_id), int(draft.order_id), db, user)
    except HTTPException as exc:
        return _detail(exc, "Kart təsdiqlənmədi.")
    except Exception:
        return BrainActionResult(answer="Kart təsdiqlənmədi.", spoken_text="Kart təsdiqlənmədi.")
    return _done("Cavab kartı təsdiqləndi.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")


async def try_universal_stock_command(db, user, text):
    prefix = "univstok:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"universal", norm) and re.search(r"stok", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Universal stok nəşr olunmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli nesr et", "nesr et"):
        return await _write_universal_stock(db, user, pending)
    draft = pending or RestDraft(stage="confirm")
    draft.stage = "confirm"
    return _ask(prefix, draft, "Universal stok kartları nəşr olunsun?", "Nəşr edim?", ["Bəli, nəşr et", "Ləğv et"])


async def _write_universal_stock(db, user, draft: RestDraft):
    from app.routers.answer_sheet_stocks import ensure_universal_answer_sheet_stocks

    try:
        rows = await ensure_universal_answer_sheet_stocks(db, user)
    except HTTPException as exc:
        return _detail(exc, "Universal stok nəşr olunmadı.")
    except Exception:
        return BrainActionResult(answer="Universal stok nəşr olunmadı.", spoken_text="Universal stok nəşr olunmadı.")
    return _done(f"Universal stok kartları hazırdır: {len(rows)}.", "/exam-structure", "Stok")


async def try_month_purge_command(db, user, text):
    prefix = "monthsil:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"\bay", norm) and re.search(r"skan", norm) and re.search(r"sekil", norm) and re.search(r"sil", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Şəkillər silinmedi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sil", "sil"):
        return await _write_month_purge(db, user, pending)
    draft = pending or RestDraft()
    if draft.from_q is None:
        month = _month_of(norm) if pending is None or draft.stage == "month" else None
        if month:
            draft.from_q = month
        else:
            draft.stage = "month"
            return _ask(prefix, draft, "Hansı ayın skan şəkilləri silinsin?", "Hansı ay?", ["Yanvar", "Fevral", "Mart", "Aprel", "May", "İyun", "İyul", "Avqust", "Sentyabr", "Oktyabr", "Noyabr", "Dekabr"])
    if draft.to_q is None:
        year = _year_of(norm) if pending is None or draft.stage in {"month", "year"} else None
        if year:
            draft.to_q = year
        elif pending is not None and draft.stage == "year":
            draft.stage = "year"
            return _ask(prefix, draft, "İli yazın, məsələn 2026.", "İl?", ["Ləğv et"])
        else:
            from datetime import UTC, datetime

            draft.to_q = datetime.now(UTC).year
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.to_q}-{draft.from_q:02d} ayının skan şəkilləri silinsin? Ballar qalır.", "Silim?", ["Bəli, sil", "Ləğv et"])


async def _write_month_purge(db, user, draft: RestDraft):
    from app.routers.admin_storage import delete_month_storage

    try:
        out = await delete_month_storage(int(draft.to_q), int(draft.from_q), True, user, db)
    except HTTPException as exc:
        return _detail(exc, "Şəkillər silinmedi.")
    except Exception:
        return BrainActionResult(answer="Şəkillər silinmedi.", spoken_text="Şəkillər silinmedi.")
    return _done(f"Skan şəkilləri silindi: {out.objects_deleted}.", "/admin/settings", "Ayarlar")


async def try_bank_bulk_delete_command(db, user, text):
    prefix = "bankdel:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"toplu", norm) and re.search(r"sil", norm) and re.search(r"sual", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR) or not await _menu(db, user, "question_bank"):
        return BrainActionResult(answer="Sualı sual bazası icazəsi olan işçi silə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Suallar silinmedi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sil", "sil"):
        return await _write_bank_bulk_delete(db, user, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(BankQuestion).order_by(BankQuestion.id).limit(500))).all())
    if user.role != UserRole.ADMIN:
        ids = {c.id for c in await _courses(db, user)}
        rows = [r for r in rows if r.course_id in ids]
    if not rows:
        return BrainActionResult(answer="Bazada sual yoxdur.", spoken_text="Sual yoxdur.")
    draft.body = str(len(rows))
    draft.stage = "confirm"
    return _ask(prefix, draft, f"Sual bazasından {len(rows)} sual silinsin?", "Silim?", ["Bəli, sil", "Ləğv et"])


async def _write_bank_bulk_delete(db, user, draft: RestDraft):
    from app.routers.question_bank import BankBulkDeleteIn, bulk_delete_bank_questions

    try:
        out = await bulk_delete_bank_questions(BankBulkDeleteIn(delete_all_matching=True), db, user, None)
    except HTTPException as exc:
        return _detail(exc, "Suallar silinmedi.")
    return _done(f"Sual bazasından silindi: {out.deleted}.", "/question-bank", "Sual bazası")


async def try_bonus_delete_command(db, user, text):
    prefix = "bonusdel:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"bonus", norm) and re.search(r"sil", norm) and not re.search(r"qayda", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Bonusu administrator və ya menecer silə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Bonus silinmedi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sil", "sil"):
        return await _write_bonus_delete(db, user, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(BonusReward).order_by(BonusReward.id.desc()).limit(12))).all())
    if draft.order_id is None:
        hits = _pick_hits(rows, text if pending is None or draft.stage == "who" else "", lambda r: r.title)
        if len(hits) == 1:
            draft.order_id = hits[0].id
            draft.name = hits[0].title
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].title
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Silinəcək bonus yoxdur.", spoken_text="Bonus yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı bonusu silək?", "Hansı bonus?", [r.title for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.name}» bonusu silinsin?", "Silim?", ["Bəli, sil", "Ləğv et"])


async def _write_bonus_delete(db, user, draft: RestDraft):
    from app.routers.bonuses import delete_reward

    try:
        await delete_reward(int(draft.order_id), db, user)
    except HTTPException as exc:
        return _detail(exc, "Bonus silinmedi.")
    return _done(f"{draft.name} bonusu silindi.", "/admin/bonuses", "Bonuslar")


async def try_bonus_rule_add_command(db, user, text):
    prefix = "ruleadd:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"qayda", norm) and re.search(r"bonus", norm) and re.search(r"yarat|elave", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Bonus qaydasını administrator və ya menecer yarada bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Qayda yaradılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yarat", "yarat"):
        return await _write_bonus_rule_add(db, user, pending)
    draft = pending or RestDraft()
    rewards = list((await db.scalars(select(BonusReward).where(BonusReward.is_active.is_(True)).order_by(BonusReward.id.desc()).limit(12))).all())
    if draft.order_id is None:
        hits = _pick_hits(rewards, text if pending is None or draft.stage == "who" else "", lambda r: r.title)
        if len(hits) == 1:
            draft.order_id = hits[0].id
            draft.name = hits[0].title
        elif len(rewards) == 1:
            draft.order_id = rewards[0].id
            draft.name = rewards[0].title
        if draft.order_id is None:
            if not rewards:
                return BrainActionResult(answer="Açıq bonus yoxdur.", spoken_text="Bonus yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Qayda hansı bonusa bağlansın?", "Hansı bonus?", [r.title for r in rewards[:6]])
    raw = text.strip()
    if draft.body is None:
        if pending is not None and draft.stage == "name" and raw:
            draft.body = raw[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Qaydanın adını yazın.", "Qayda adı?", ["Ləğv et"])
    if draft.role is None:
        hit = next((key for word, key, _label in _TRIGGERS if re.search(word, norm)), None)
        if hit and pending is not None and draft.stage == "trigger":
            draft.role = hit
        elif pending is None and hit:
            draft.role = hit
        else:
            draft.stage = "trigger"
            return _ask(prefix, draft, "Qaydanın şərtini seçin.", "Şərt?", [label for _w, _k, label in _TRIGGERS])
    if draft.role in {"exam_score", "subject_score"} and draft.from_q is None:
        num = re.search(r"\b(\d{1,3})\b", norm)
        if num and pending is not None and draft.stage == "pct":
            draft.from_q = int(num.group(1))
        else:
            draft.stage = "pct"
            return _ask(prefix, draft, "Minimum faizi yazın.", "Faiz?", ["Ləğv et"])
    if draft.role == "attempt_count" and draft.from_q is None:
        num = re.search(r"\b(\d{1,3})\b", norm)
        if num and pending is not None and draft.stage == "pct":
            draft.from_q = int(num.group(1))
        else:
            draft.stage = "pct"
            return _ask(prefix, draft, "Minimum cəhd sayını yazın.", "Cəhd?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.body}» qaydası yaradılsın?", "Yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _write_bonus_rule_add(db, user, draft: RestDraft):
    from app.models.entities import BonusTriggerType
    from app.routers.bonuses import create_rule
    from app.schemas.bonuses import BonusRuleCreate

    conditions = {}
    if draft.role in {"exam_score", "subject_score"}:
        conditions["min_percent"] = int(draft.from_q or 0)
    elif draft.role == "attempt_count":
        conditions["min_attempts"] = int(draft.from_q or 0)
    try:
        await create_rule(
            BonusRuleCreate(reward_id=int(draft.order_id), name=(draft.body or "").strip(), trigger_type=BonusTriggerType(draft.role or "exam_score"), conditions=conditions),
            db,
            user,
        )
    except HTTPException as exc:
        return _detail(exc, "Qayda yaradılmadı.")
    return _done(f"{draft.body} yaradıldı.", "/admin/bonuses", "Bonuslar")


async def try_bonus_rule_delete_command(db, user, text):
    prefix = "ruledel:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"qayda", norm) and re.search(r"bonus", norm) and re.search(r"sil", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Bonus qaydasını administrator və ya menecer silə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Qayda silinmedi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sil", "sil"):
        return await _write_bonus_rule_delete(db, user, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(BonusRule).order_by(BonusRule.id.desc()).limit(12))).all())
    if draft.order_id is None:
        hits = _pick_hits(rows, text if pending is None or draft.stage == "who" else "", lambda r: r.name)
        if len(hits) == 1:
            draft.order_id = hits[0].id
            draft.name = hits[0].name
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].name
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Silinəcək bonus qaydası yoxdur.", spoken_text="Qayda yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı bonus qaydasını silək?", "Hansı qayda?", [r.name for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.name}» qaydası silinsin?", "Silim?", ["Bəli, sil", "Ləğv et"])


async def _write_bonus_rule_delete(db, user, draft: RestDraft):
    from app.routers.bonuses import delete_rule

    try:
        await delete_rule(int(draft.order_id), db, user)
    except HTTPException as exc:
        return _detail(exc, "Qayda silinmedi.")
    return _done(f"{draft.name} silindi.", "/admin/bonuses", "Bonuslar")


async def try_offer_off_command(db, user, text):
    prefix = "offeroff:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"teklif", norm) and re.search(r"kitabca|bagla", norm) and re.search(r"bagla", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Təklif açıq qaldı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli bagla", "bagla"):
        return await _write_offer_off(db, user, pending)
    draft = pending or RestDraft()
    offers = list((await db.scalars(select(BookletCourseOffer).where(BookletCourseOffer.is_active.is_(True)).order_by(BookletCourseOffer.id.desc()).limit(12))).all())
    rows = []
    for offer in offers:
        course = await db.get(Course, offer.course_id)
        item = await db.get(BookletCatalogItem, offer.catalog_item_id)
        label = f"{(item.title if item else 'Kitabça')} / {(course.name if course else 'Kurs')}"
        rows.append((offer, label))
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = [pair for pair in rows if norm_az(text) and norm_az(text) in norm_az(pair[1])]
            if len(hits) == 1:
                draft.order_id = hits[0][0].id
                draft.name = hits[0][1]
        elif len(rows) == 1:
            draft.order_id = rows[0][0].id
            draft.name = rows[0][1]
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Açıq kitabça təklifi yoxdur.", spoken_text="Təklif yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı kitabça təklifini bağlayaq?", "Hansı təklif?", [label for _o, label in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} təklifi bağlansın?", "Bağlayım?", ["Bəli, bağla", "Ləğv et"])


async def _write_offer_off(db, user, draft: RestDraft):
    from app.routers.booklet_sales import patch_offer
    from app.schemas.booklet_sales import BookletCourseOfferPatch

    try:
        await patch_offer(int(draft.order_id), BookletCourseOfferPatch(is_active=False), db, user)
    except HTTPException as exc:
        return _detail(exc, "Təklif bağlanmadı.")
    return _done("Kitabça təklifi bağlandı.", "/admin/booklet-sales", "Kitabça")


async def try_external_booklet_delete_command(db, user, text):
    prefix = "extbook:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"xarici", norm) and re.search(r"kitabca", norm) and re.search(r"sil", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Kitabça silinmedi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sil", "sil"):
        return await _write_external_booklet_delete(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text if pending is None or draft.stage == "exam" else "", prefix, "Hansı imtahanın xarici kitabçasını silək?")
    if ask:
        return ask
    if not exam.external_booklet_object_key:
        return BrainActionResult(answer="Bu imtahanda yüklənmiş xarici kitabça yoxdur.", spoken_text="Kitabça yoxdur.")
    draft.name = exam.title
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} xarici kitabçası silinsin?", "Silim?", ["Bəli, sil", "Ləğv et"])


async def _write_external_booklet_delete(db, user, draft: RestDraft):
    from app.routers.exams import delete_external_booklet

    try:
        await delete_external_booklet(int(draft.exam_id), db, user)
    except HTTPException as exc:
        return _detail(exc, "Kitabça silinmedi.")
    return _done("Xarici kitabça silindi.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")


async def try_sheet_draft_command(db, user, text):
    prefix = "sheetdraft:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"qaralama", norm) and re.search(r"kart", norm) and re.search(r"saxla", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Qaralama saxlanılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli saxla", "saxla"):
        return await _write_sheet_draft(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text if pending is None or draft.stage == "exam" else "", prefix, "Hansı imtahanın kart qaralamasını saxlayaq?")
    if ask:
        return ask
    draft.name = exam.title
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} kart qaralaması saxlanılsın?", "Saxlayım?", ["Bəli, saxla", "Ləğv et"])


async def _sheet_layout_id(db, exam_id):
    exam = await db.get(Exam, int(exam_id))
    if exam is None:
        return None
    if exam.answer_sheet_preset_id:
        return exam.answer_sheet_preset_id
    tpl = await db.scalar(
        select(AnswerSheetTemplate).where(AnswerSheetTemplate.exam_id == exam.id).order_by(AnswerSheetTemplate.id.desc()).limit(1)
    )
    if tpl is not None and tpl.layout_preset_id:
        return tpl.layout_preset_id
    rows = list((await db.scalars(select(AnswerSheetLayoutPreset).where(AnswerSheetLayoutPreset.is_active.is_(True)).order_by(AnswerSheetLayoutPreset.id.desc()).limit(20))).all())
    for row in rows:
        if row.course_id is None or row.course_id == exam.course_id:
            return row.id
    return None


async def _write_sheet_draft(db, user, draft: RestDraft):
    from app.routers.answer_sheets import save_answer_sheet_draft
    from app.schemas.answer_sheets import AnswerSheetDraftRequest

    try:
        await save_answer_sheet_draft(
            AnswerSheetDraftRequest(exam_id=int(draft.exam_id), layout_preset_id=await _sheet_layout_id(db, draft.exam_id)),
            db,
            user,
        )
    except HTTPException as exc:
        return _detail(exc, "Qaralama saxlanılmadı.")
    return _done("Kart qaralaması saxlanıldı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")


async def try_sheet_pdf_command(db, user, text):
    prefix = "sheetpdf:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"kart", norm) and re.search(r"pdf", norm) and re.search(r"yarat", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="PDF yaradılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yarat", "yarat"):
        return await _write_sheet_pdf(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text if pending is None or draft.stage == "exam" else "", prefix, "Hansı imtahanın cavab kartı PDF-i yaradılsın?")
    if ask:
        return ask
    draft.name = exam.title
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} cavab kartı PDF yaradılsın?", "Yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _write_sheet_pdf(db, user, draft: RestDraft):
    from app.routers.answer_sheets import generate_answer_sheet
    from app.schemas.answer_sheets import AnswerSheetGenerateRequest

    try:
        await generate_answer_sheet(
            AnswerSheetGenerateRequest(exam_id=int(draft.exam_id), layout_preset_id=await _sheet_layout_id(db, draft.exam_id)),
            db,
            user,
        )
    except HTTPException as exc:
        return _detail(exc, "PDF yaradılmadı.")
    except Exception:
        return BrainActionResult(answer="PDF yaradılmadı.", spoken_text="PDF yaradılmadı.")
    return _done("Cavab kartı PDF yaradıldı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")


async def try_preset_design_command(db, user, text):
    prefix = "presetdsn:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"sablon", norm) and re.search(r"dizayn", norm) and re.search(r"deyis", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Şablon dizaynı dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_preset_design(db, user, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(AnswerSheetLayoutPreset).order_by(AnswerSheetLayoutPreset.id.desc()).limit(20))).all())
    if user.role != UserRole.ADMIN:
        ids = {c.id for c in await _courses(db, user)}
        rows = [r for r in rows if r.course_id in ids or r.course_id is None]
    if draft.order_id is None:
        hits = _pick_hits(rows, text if pending is None or draft.stage == "who" else "", lambda r: r.name)
        if len(hits) == 1:
            draft.order_id = hits[0].id
            draft.name = hits[0].name
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].name
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Şablon yoxdur.", spoken_text="Şablon yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı şablonun dizaynını dəyişək?", "Hansı şablon?", [f"{r.name} №{r.id}" for r in rows[:6]])
    sources = [r for r in rows if r.id != draft.order_id]
    if draft.room_id is None:
        hits = _pick_hits(sources, text if pending is not None and draft.stage == "src" else "", lambda r: r.name)
        if len(hits) == 1:
            draft.room_id = hits[0].id
            draft.body = hits[0].name
        elif len(sources) == 1:
            draft.room_id = sources[0].id
            draft.body = sources[0].name
        if draft.room_id is None:
            if not sources:
                return BrainActionResult(answer="Dizaynı götürüləcək başqa şablon yoxdur.", spoken_text="Mənbə yoxdur.")
            draft.stage = "src"
            return _ask(prefix, draft, "Dizayn hansı şablondan götürülsün?", "Hansı mənbə?", [f"{r.name} №{r.id}" for r in sources[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} dizaynı {draft.body} şablonundan götürülsün?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_preset_design(db, user, draft: RestDraft):
    from app.routers.answer_sheet_presets import update_answer_sheet_preset
    from app.schemas.sheet_presets import AnswerSheetPresetUpdate

    src = await db.get(AnswerSheetLayoutPreset, int(draft.room_id))
    if src is None:
        return BrainActionResult(answer="Mənbə şablon tapılmadı.", spoken_text="Şablon yoxdur.")
    try:
        await update_answer_sheet_preset(int(draft.order_id), AnswerSheetPresetUpdate(template_config=dict(src.template_config or {})), db, user)
    except HTTPException as exc:
        return _detail(exc, "Şablon dizaynı dəyişmədi.")
    return _done(f"{draft.name} dizaynı dəyişdi.", "/designer", "Dizayner")


async def try_scan_operator_command(db, user, text):
    prefix = "scanop:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"skan", norm) and re.search(r"partiya", norm) and re.search(r"operator", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Operator üçün partiyanı menecer və ya administrator aça bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Partiya açılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli ac", "ac"):
        return await _write_scan_operator(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text if pending is None or draft.stage == "exam" else "", prefix, "Hansı imtahan üçün partiya açaq?")
    if ask:
        return ask
    draft.name = exam.title
    rows = list((await db.scalars(select(User).where(User.role.in_((UserRole.OPERATOR, UserRole.MANAGER, UserRole.ADMIN)), User.deleted_at.is_(None)).order_by(User.id.desc()).limit(20))).all())
    if draft.user_id is None:
        hits = _pick_hits(rows, text if pending is None or draft.stage == "who" else "", lambda r: r.full_name)
        if len(hits) == 1:
            draft.user_id = hits[0].id
            draft.body = hits[0].full_name
        if draft.user_id is None:
            if not rows:
                return BrainActionResult(answer="Operator tapılmadı.", spoken_text="Operator yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Partiya hansı operator üçün açılsın?", "Hansı operator?", [f"{r.full_name} №{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: {draft.body} üçün skan partiyası açılsın?", "Açım?", ["Bəli, aç", "Ləğv et"])


async def _write_scan_operator(db, user, draft: RestDraft):
    from app.routers.scans import create_session
    from app.schemas.scans import ScanSessionCreate

    try:
        row = await create_session(ScanSessionCreate(exam_id=int(draft.exam_id), operator_id=int(draft.user_id)), db, user)
    except HTTPException as exc:
        return _detail(exc, "Partiya açılmadı.")
    return _done(f"Skan №{row.id} açıldı.", "/scan", "Skan")


async def try_bonus_on_command(db, user, text):
    prefix = "bonuson:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"bonus", norm) and re.search(r"yeniden\s*ac|aciq\s*et|aktiv", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Bonusu administrator və ya menecer aça bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Bonus bağlı qaldı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli ac", "ac"):
        return await _write_bonus_on(db, user, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(BonusReward).where(BonusReward.is_active.is_(False)).order_by(BonusReward.id.desc()).limit(12))).all())
    if draft.order_id is None:
        hits = _pick_hits(rows, text if pending is None or draft.stage == "who" else "", lambda r: r.title)
        if len(hits) == 1:
            draft.order_id = hits[0].id
            draft.name = hits[0].title
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].title
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Bağlı bonus yoxdur.", spoken_text="Bonus yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı bağlı bonusu açaq?", "Hansı bonus?", [r.title for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.name}» yenidən açılsın?", "Açım?", ["Bəli, aç", "Ləğv et"])


async def _write_bonus_on(db, user, draft: RestDraft):
    from app.routers.bonuses import update_reward
    from app.schemas.bonuses import BonusRewardUpdate

    try:
        await update_reward(int(draft.order_id), BonusRewardUpdate(is_active=True), db, user)
    except HTTPException as exc:
        return _detail(exc, "Bonus açılmadı.")
    return _done(f"{draft.name} açıldı.", "/admin/bonuses", "Bonuslar")


async def try_offer_on_command(db, user, text):
    prefix = "offeron:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"teklif", norm) and re.search(r"yeniden\s*ac|aciq\s*et|aktiv", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Təklif bağlı qaldı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli ac", "ac"):
        return await _write_offer_on(db, user, pending)
    draft = pending or RestDraft()
    offers = list((await db.scalars(select(BookletCourseOffer).where(BookletCourseOffer.is_active.is_(False)).order_by(BookletCourseOffer.id.desc()).limit(12))).all())
    rows = []
    for offer in offers:
        course = await db.get(Course, offer.course_id)
        item = await db.get(BookletCatalogItem, offer.catalog_item_id)
        rows.append((offer, f"{(item.title if item else 'Kitabça')} / {(course.name if course else 'Kurs')}"))
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = [pair for pair in rows if norm_az(text) and norm_az(text) in norm_az(pair[1])]
            if len(hits) == 1:
                draft.order_id = hits[0][0].id
                draft.name = hits[0][1]
        elif len(rows) == 1:
            draft.order_id = rows[0][0].id
            draft.name = rows[0][1]
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Bağlı kitabça təklifi yoxdur.", spoken_text="Təklif yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı bağlı təklifi açaq?", "Hansı təklif?", [label for _o, label in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} təklifi yenidən açılsın?", "Açım?", ["Bəli, aç", "Ləğv et"])


async def _write_offer_on(db, user, draft: RestDraft):
    from app.routers.booklet_sales import patch_offer
    from app.schemas.booklet_sales import BookletCourseOfferPatch

    try:
        await patch_offer(int(draft.order_id), BookletCourseOfferPatch(is_active=True), db, user)
    except HTTPException as exc:
        return _detail(exc, "Təklif açılmadı.")
    return _done("Kitabça təklifi açıldı.", "/admin/booklet-sales", "Kitabça")


async def try_course_self_command(db, user, text):
    prefix = "courseself:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"kurs", norm) and re.search(r"ozum|ozunu|menecer", norm) and re.search(r"ozum|ozunu", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Kurs yaradılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yarat", "yarat"):
        return await _write_course_self(db, user, pending)
    draft = pending or RestDraft()
    raw = text.strip()
    if draft.name is None:
        if pending is not None and draft.stage == "name" and raw:
            draft.name = raw[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Yeni kursun adını yazın.", "Kurs adı?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} kursu sizin menecerliyinizlə yaradılsın?", "Kursu yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _write_course_self(db, user, draft: RestDraft):
    from app.routers.courses import setup_course
    from app.schemas.courses import CourseSetupRequest
    from app.services.course_menu import MENU_KEYS

    try:
        created = await setup_course(
            CourseSetupRequest(name=(draft.name or "").strip(), manager_mode="self", menu_permissions=list(MENU_KEYS)),
            db,
            user,
        )
    except HTTPException as exc:
        return _detail(exc, "Kurs yazılmadı.")
    return _done(f"{created.name} kursu yaradıldı.", f"/courses/{created.id}", "Kurs")


async def try_marker_grade_command(db, user, text):
    prefix = "markerbal:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"marker", norm) and re.search(r"bal", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Bal yazılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yaz", "yaz"):
        return await _write_marker_grade(db, user, pending)
    from app.services.open_questions import list_my_marker_tasks

    draft = pending or RestDraft()
    try:
        tasks = await list_my_marker_tasks(db, user, status="pending", limit=12)
    except HTTPException as exc:
        return _detail(exc, "Tapşırıq oxunmadı.")
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = [t for t in tasks if text.strip() in {f"Tapşırıq №{t.task_id}", str(t.task_id), t.anonymous_code}]
            if len(hits) == 1:
                draft.order_id = hits[0].task_id
                draft.name = hits[0].anonymous_code
        elif len(tasks) == 1:
            draft.order_id = tasks[0].task_id
            draft.name = tasks[0].anonymous_code
        if draft.order_id is None:
            if not tasks:
                return BrainActionResult(answer="Gözləyən marker tapşırığı yoxdur.", spoken_text="Tapşırıq yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı marker tapşırığına bal yazaq?", "Hansı tapşırıq?", [f"Tapşırıq №{t.task_id}" for t in tasks[:6]])
    if draft.from_q is None and draft.body is None:
        num = re.search(r"\b(\d+(?:[.,]\d+)?)\b", text.replace(",", "."))
        if num and pending is not None and draft.stage == "pts":
            draft.body = num.group(1)
        else:
            draft.stage = "pts"
            return _ask(prefix, draft, "Balı yazın.", "Bal?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} tapşırığına {draft.body} bal yazılsın?", "Yazım?", ["Bəli, yaz", "Ləğv et"])


async def _write_marker_grade(db, user, draft: RestDraft):
    from app.routers.open_questions import post_grade_my_marker_task
    from app.schemas.open_questions import MarkerGradeTaskIn

    try:
        await post_grade_my_marker_task(int(draft.order_id), MarkerGradeTaskIn(awarded_points=float(draft.body or 0)), db, user)
    except HTTPException as exc:
        return _detail(exc, "Bal yazılmadı.")
    return _done("Marker tapşırığına bal yazıldı.", "/open-questions", "Açıq sual")


async def try_ticket_add_command(db, user, text):
    prefix = "tixadd:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"bilet", norm) and re.search(r"yarat|elave", norm) and not re.search(r"sat|sifaris|pulsuz", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Bileti işçi yarada bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Bilet yaradılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yarat", "yarat"):
        return await _write_ticket_add(db, user, pending)
    draft = pending or RestDraft()
    need = await _need_course(db, user, draft, text if pending is None or draft.stage == "course" else "", prefix, "Hansı kursa bilet yaradaq?")
    if need:
        return need
    exam, ask = await _pick_exam(db, user, draft, text if pending is None or draft.stage == "exam" else "", prefix, "Bilet hansı imtahana bağlansın?")
    if ask:
        return ask
    raw = text.strip()
    if draft.name is None:
        if pending is not None and draft.stage == "name" and raw:
            draft.name = raw[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Biletin adını yazın.", "Bilet adı?", ["Ləğv et"])
    if draft.body is None:
        price = _money(text) if pending is not None and draft.stage == "price" else None
        if price:
            draft.body = price
        else:
            draft.stage = "price"
            return _ask(prefix, draft, "Bilet qiymətini yazın.", "Qiymət?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} bileti {draft.body} AZN ilə yaradılsın?", "Yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _write_ticket_add(db, user, draft: RestDraft):
    from app.routers.tickets import create_ticket
    from app.schemas.tickets import ExamTicketCreate

    try:
        row = await create_ticket(int(draft.course_id), ExamTicketCreate(title=(draft.name or "").strip(), price_amount=float(draft.body or 0), exam_id=int(draft.exam_id) if draft.exam_id else None), db, user)
    except HTTPException as exc:
        return _detail(exc, "Bilet yaradılmadı.")
    title = getattr(row, "title", None) or draft.name
    return _done(f"{title} bileti yaradıldı.", "/students", "Biletlər")


async def try_bonus_rule_edit_command(db, user, text):
    prefix = "ruleedit:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"qayda", norm) and re.search(r"bonus", norm) and re.search(r"deyis", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Bonus qaydasını administrator və ya menecer dəyişə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Qayda dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_bonus_rule_edit(db, user, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(BonusRule).order_by(BonusRule.id.desc()).limit(12))).all())
    if draft.order_id is None:
        hits = _pick_hits(rows, text if pending is None or draft.stage == "who" else "", lambda r: r.name)
        if len(hits) == 1:
            draft.order_id = hits[0].id
            draft.name = hits[0].name
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].name
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Bonus qaydası yoxdur.", spoken_text="Qayda yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı bonus qaydasını dəyişək?", "Hansı qayda?", [r.name for r in rows[:6]])
    raw = text.strip()
    if draft.body is None:
        if pending is not None and draft.stage == "name" and raw:
            draft.body = raw[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Qaydanın yeni adını yazın.", "Yeni ad?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.name}» qaydasının adı «{draft.body}» olsun?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_bonus_rule_edit(db, user, draft: RestDraft):
    from app.routers.bonuses import update_rule
    from app.schemas.bonuses import BonusRuleUpdate

    try:
        await update_rule(int(draft.order_id), BonusRuleUpdate(name=(draft.body or "").strip()), db, user)
    except HTTPException as exc:
        return _detail(exc, "Qayda dəyişmədi.")
    return _done(f"{draft.body} qaydası dəyişdi.", "/admin/bonuses", "Bonuslar")


async def try_award_status_command(db, user, text):
    prefix = "awardst:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"bonus", norm) and re.search(r"status|tehvil|alindi|legv", norm) and re.search(r"deyis|et|ver", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Bonus statusunu administrator və ya menecer dəyişə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm) and not (pending is not None and pending.stage == "status" and norm in {"legv", "legv et"}):
        return BrainActionResult(answer="Status dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_award_status(db, user, pending)
    draft = pending or RestDraft()
    awards = list((await db.scalars(select(StudentBonusAward).order_by(StudentBonusAward.id.desc()).limit(12))).all())
    rows = []
    for award in awards:
        student = await db.get(Student, award.student_id)
        reward = await db.get(BonusReward, award.reward_id)
        rows.append((award, f"{(student.full_name if student else 'Şagird')} / {(reward.title if reward else 'Bonus')}"))
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = [pair for pair in rows if norm_az(text) and norm_az(text) in norm_az(pair[1])]
            if len(hits) == 1:
                draft.order_id = hits[0][0].id
                draft.name = hits[0][1]
        elif len(rows) == 1:
            draft.order_id = rows[0][0].id
            draft.name = rows[0][1]
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Verilmiş bonus yoxdur.", spoken_text="Bonus yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı verilmiş bonusun statusunu dəyişək?", "Hansı bonus?", [label for _a, label in rows[:6]])
    if draft.role is None:
        if re.search(r"tehvil", norm):
            draft.role = BonusAwardStatus.DELIVERED.value
        elif re.search(r"alindi|gotur", norm):
            draft.role = BonusAwardStatus.CLAIMED.value
        elif re.search(r"legv", norm) and pending is not None and draft.stage == "status":
            draft.role = BonusAwardStatus.REVOKED.value
        else:
            draft.stage = "status"
            return _ask(prefix, draft, "Yeni status hansıdır?", "Status?", ["Təhvil verildi", "Alındı", "Ləğv"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} statusu {draft.role} olsun?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_award_status(db, user, draft: RestDraft):
    from app.routers.bonuses import update_award_status
    from app.schemas.bonuses import AwardStatusUpdate

    try:
        await update_award_status(int(draft.order_id), AwardStatusUpdate(status=BonusAwardStatus(draft.role)), db, user)
    except HTTPException as exc:
        return _detail(exc, "Status dəyişmədi.")
    return _done("Bonus statusu dəyişdi.", "/admin/bonuses", "Bonuslar")


async def try_session_purge_command(db, user, text):
    prefix = "sesspurge:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"skan", norm) and re.search(r"partiya", norm) and re.search(r"sekil", norm) and re.search(r"sil", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Şəkillər silinmedi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sil", "sil"):
        return await _write_session_purge(db, user, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(ScanSession).order_by(ScanSession.id.desc()).limit(12))).all())
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = [r for r in rows if text.strip() in {f"Skan №{r.id}", f"№{r.id}", str(r.id)}]
            if len(hits) == 1:
                draft.order_id = hits[0].id
        elif len(rows) == 1:
            draft.order_id = rows[0].id
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Skan partiyası yoxdur.", spoken_text="Partiya yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı partiyanın şəkilləri silinsin?", "Hansı partiya?", [f"Skan №{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"Skan №{draft.order_id} şəkilləri silinsin? Ballar qalır.", "Silim?", ["Bəli, sil", "Ləğv et"])


async def _write_session_purge(db, user, draft: RestDraft):
    from app.routers.admin_storage import delete_session_storage_api

    try:
        out = await delete_session_storage_api(int(draft.order_id), True, user, db)
    except HTTPException as exc:
        return _detail(exc, "Şəkillər silinmedi.")
    except Exception:
        return BrainActionResult(answer="Şəkillər silinmedi.", spoken_text="Şəkillər silinmedi.")
    return _done(f"Skan şəkilləri silindi: {out.objects_deleted}.", "/admin/storage", "Saxlama")


async def try_buraxilis_preset_command(db, user, text):
    prefix = "burref:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"buraxilis", norm) and re.search(r"istinad|sablon", norm) and re.search(r"hazirla|yarat", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Şablon hazırlanmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli hazirla", "hazirla"):
        return await _write_buraxilis_preset(db, user, pending)
    draft = pending or RestDraft(stage="confirm")
    draft.stage = "confirm"
    return _ask(prefix, draft, "Buraxılış istinad kart şablonu hazırlansın?", "Hazırlayım?", ["Bəli, hazırla", "Ləğv et"])


async def _write_buraxilis_preset(db, user, draft: RestDraft):
    from app.routers.answer_sheet_presets import ensure_buraxilis_ref_preset

    try:
        row = await ensure_buraxilis_ref_preset(db, user)
    except HTTPException as exc:
        return _detail(exc, "Şablon hazırlanmadı.")
    name = row.get("name") if isinstance(row, dict) else "Buraxılış istinad"
    return _done(f"{name} hazırdır.", "/designer", "Dizayner")


async def try_ai_sheet_design_command(db, user, text):
    prefix = "aicard:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"\bai\b", norm) and re.search(r"kart", norm) and re.search(r"dizayn", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.TEACHER):
        return BrainActionResult(answer="Kart dizaynını işçi edə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Dizayn alınmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli et", "et"):
        return await _write_ai_sheet_design(db, user, pending)
    draft = pending or RestDraft()
    raw = text.strip()
    if draft.body is None:
        if pending is not None and draft.stage == "prompt" and raw:
            draft.body = raw[:4000]
        else:
            draft.stage = "prompt"
            return _ask(prefix, draft, "Kart dizaynı üçün istəyi yazın.", "İstək?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, "AI ilə cavab kartı dizaynı edilsin?", "Edim?", ["Bəli, et", "Ləğv et"])


async def _write_ai_sheet_design(db, user, draft: RestDraft):
    from app.routers.answer_sheets import AnswerSheetAiDesignIn, ai_design_answer_sheet

    try:
        out = await ai_design_answer_sheet(AnswerSheetAiDesignIn(prompt=draft.body or ""), db, user)
    except HTTPException as exc:
        return _detail(exc, "Dizayn alınmadı.")
    except Exception:
        return BrainActionResult(answer="Dizayn alınmadı.", spoken_text="Dizayn alınmadı.")
    summary = (out or {}).get("summary") or "Kart dizaynı hazırdır."
    return BrainActionResult(answer=str(summary), spoken_text=str(summary))


async def try_exam_compose_command(db, user, text):
    prefix = "compose:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"imtahan", norm) and re.search(r"sual", norm) and re.search(r"yig|prompt|metn", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if re.search(r"fayl|pdf|sekil", norm) and pending is None:
        return BrainActionResult(answer="PDF və şəkil ilə sual yığmaq bu səsdən bağlanıb. Prompt və ya mətn yazın.", spoken_text="Fayl yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Suallar yığılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yig", "yig"):
        return await _write_exam_compose(db, user, pending)
    draft = pending or RestDraft()
    raw = text.strip()
    if draft.body is None:
        if pending is not None and draft.stage == "prompt" and raw:
            draft.body = raw[:4000]
            draft.role = "text" if len(raw) > 180 else "prompt"
        else:
            draft.stage = "prompt"
            return _ask(prefix, draft, "Suallar üçün prompt və ya mətni yazın.", "Prompt?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, "Prompt və ya mətndən imtahan sualları yığılsın?", "Yığım?", ["Bəli, yığ", "Ləğv et"])


async def _write_exam_compose(db, user, draft: RestDraft):
    from app.routers.exams import compose_from_materials

    kind = draft.role or "prompt"
    try:
        out = await compose_from_materials(
            prompt=draft.body if kind == "prompt" else "",
            text=draft.body if kind == "text" else "",
            count=10,
            qtype="mcq",
            difficulty="medium",
            source_type=kind,
            profile_subjects="",
            file=None,
            db=db,
            user=user,
        )
    except HTTPException as exc:
        return _detail(exc, "Suallar yığılmadı.")
    except Exception:
        return BrainActionResult(answer="Suallar yığılmadı.", spoken_text="Suallar yığılmadı.")
    n = int((out or {}).get("question_count") or 0)
    return BrainActionResult(answer=f"{n} imtahan sualı yığıldı. İmtahan sətri yaradılmadı.", spoken_text=f"{n} sual yığıldı.")


async def try_topic_structure_command(db, user, text):
    prefix = "topicstr:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"movzu", norm) and re.search(r"struktur|ai", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Mövzu strukturu alınmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli et", "et"):
        return await _write_topic_structure(db, user, pending)
    draft = pending or RestDraft()
    raw = text.strip()
    if draft.body is None:
        if pending is not None and draft.stage == "text" and raw:
            draft.body = raw[:20000]
        else:
            draft.stage = "text"
            return _ask(prefix, draft, "Struktur üçün mövzu mətnini yazın.", "Mətn?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, "Mövzu mətni AI ilə struktura çevrilsin?", "Edim?", ["Bəli, et", "Ləğv et"])


async def _write_topic_structure(db, user, draft: RestDraft):
    from app.routers.exam_topics import AiStructureIn, ai_structure_topics

    try:
        out = await ai_structure_topics(AiStructureIn(raw_text=draft.body or ""), db, user)
    except HTTPException as exc:
        return _detail(exc, "Mövzu strukturu alınmadı.")
    except Exception:
        return BrainActionResult(answer="Mövzu strukturu alınmadı.", spoken_text="Struktur alınmadı.")
    used = "AI ilə" if out.used_ai else "AI olmadan"
    return BrainActionResult(answer=f"Mövzu mətni {used} struktura çevrildi.", spoken_text="Struktur hazırdır.")


async def try_bonus_rename_command(db, user, text):
    prefix = "bonusren:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"bonus", norm) and re.search(r"ad", norm) and re.search(r"deyis", norm) and not re.search(r"qayda|status", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Bonus adını administrator və ya menecer dəyişə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Bonus adı dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_bonus_rename(db, user, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(BonusReward).order_by(BonusReward.id.desc()).limit(12))).all())
    if draft.order_id is None:
        hits = _pick_hits(rows, text if pending is None or draft.stage == "who" else "", lambda r: r.title)
        if len(hits) == 1:
            draft.order_id = hits[0].id
            draft.name = hits[0].title
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].title
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Bonus yoxdur.", spoken_text="Bonus yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı bonusun adını dəyişək?", "Hansı bonus?", [r.title for r in rows[:6]])
    if draft.body is None:
        if pending is not None and draft.stage == "name" and text.strip():
            draft.body = text.strip()[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Bonusun yeni adını yazın.", "Yeni ad?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.name}» adı «{draft.body}» olsun?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_bonus_rename(db, user, draft: RestDraft):
    from app.routers.bonuses import update_reward
    from app.schemas.bonuses import BonusRewardUpdate

    try:
        await update_reward(int(draft.order_id), BonusRewardUpdate(title=draft.body or ""), db, user)
    except HTTPException as exc:
        return _detail(exc, "Bonus adı dəyişmədi.")
    return _done(f"Bonus adı {draft.body} oldu.", "/admin/bonuses", "Bonuslar")


async def try_open_grade_setup_command(db, user, text):
    prefix = "ograde:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"aciq\s*sual", norm) and re.search(r"yoxlama", norm) and re.search(r"qur", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Yoxlama qurulmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli qur", "qur"):
        return await _write_open_grade_setup(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text if pending is None or draft.stage == "exam" else "", prefix, "Hansı imtahanın açıq sual yoxlamasını quraq?")
    if ask:
        return ask
    draft.name = exam.title
    if draft.role is None:
        if pending is not None and draft.stage == "mode":
            if re.search(r"\bai\b", norm):
                draft.role = "ai"
            elif re.search(r"qarisiq|mixed", norm):
                draft.role = "mixed"
            elif re.search(r"marker|muellim", norm):
                draft.role = "marker"
        if draft.role is None:
            draft.stage = "mode"
            return _ask(prefix, draft, "Yoxlama üsulu: AI, marker, yoxsa qarışıq?", "Üsul?", ["AI", "Marker", "Qarışıq", "Ləğv et"])
    if draft.role in {"marker", "mixed"} and draft.user_id is None:
        markers = list((await db.scalars(select(MarkerProfile).where(MarkerProfile.is_active.is_(True)).order_by(MarkerProfile.id.desc()).limit(8))).all())
        users = {u.id: u for u in (await db.scalars(select(User).where(User.id.in_([m.user_id for m in markers])))).all()} if markers else {}
        if pending is not None and draft.stage == "who":
            hits = [m for m in markers if text.strip() == f"{users[m.user_id].full_name} №{m.user_id}" or (users.get(m.user_id) and norm_az(text) in norm_az(users[m.user_id].full_name))]
            if len(hits) == 1:
                draft.user_id = hits[0].user_id
                draft.body = users[hits[0].user_id].full_name
        elif len(markers) == 1 and markers[0].user_id in users:
            draft.user_id = markers[0].user_id
            draft.body = users[markers[0].user_id].full_name
        if draft.user_id is None:
            if not markers:
                return BrainActionResult(answer="Marker yoxdur.", spoken_text="Marker yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı markerə təyin edək?", "Hansı marker?", [f"{users[m.user_id].full_name} №{m.user_id}" for m in markers[:6] if m.user_id in users])
    draft.stage = "confirm"
    who = f" · {draft.body}" if draft.body else ""
    return _ask(prefix, draft, f"{draft.name}: {draft.role} açıq sual yoxlaması{who} qurulsun?", "Qurum?", ["Bəli, qur", "Ləğv et"])


async def _write_open_grade_setup(db, user, draft: RestDraft):
    from app.routers.open_questions import post_configure_exam_grading
    from app.schemas.open_questions import ConfigureExamGradingIn

    markers = [int(draft.user_id)] if draft.user_id else []
    try:
        out = await post_configure_exam_grading(
            int(draft.exam_id),
            ConfigureExamGradingIn(mode=draft.role or "ai", marker_user_ids=markers, run_ai_now=False),
            db,
            user,
        )
    except HTTPException as exc:
        return _detail(exc, "Yoxlama qurulmadı.")
    return _done(out.message or f"{draft.name}: açıq sual yoxlaması quruldu.", "/yoxlama", "Yoxlama")


async def try_essay_grader_command(db, user, text):
    prefix = "essegr:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"esse", norm) and re.search(r"yoxlayan|muellim", norm) and re.search(r"teyin", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Esse yoxlayanı administrator və ya menecer təyin edə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Esse yoxlayanı təyin olunmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli teyin et", "teyin et"):
        return await _write_essay_grader(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text if pending is None or draft.stage == "exam" else "", prefix, "Hansı imtahana esse yoxlayanı təyin edək?")
    if ask:
        return ask
    draft.name = exam.title
    rows = list((await db.scalars(select(User).where(User.role == UserRole.TEACHER, User.deleted_at.is_(None)).order_by(User.full_name).limit(20))).all())
    if draft.user_id is None:
        hits = _pick_hits(rows, text if pending is None or draft.stage == "who" else "", lambda r: r.full_name)
        if len(hits) == 1:
            draft.user_id = hits[0].id
            draft.body = hits[0].full_name
        elif len(rows) == 1:
            draft.user_id = rows[0].id
            draft.body = rows[0].full_name
        if draft.user_id is None:
            if not rows:
                return BrainActionResult(answer="Esse yoxlayan müəllim yoxdur.", spoken_text="Müəllim yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı müəllimi təyin edək?", "Hansı müəllim?", [f"{r.full_name} №{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} üçün {draft.body} esse yoxlayanı olsun?", "Təyin edim?", ["Bəli, təyin et", "Ləğv et"])


async def _write_essay_grader(db, user, draft: RestDraft):
    from app.routers.essay_grading import put_exam_graders
    from app.schemas.essay_grading import ExamGradersPutIn

    try:
        await put_exam_graders(int(draft.exam_id), ExamGradersPutIn(teacher_ids=[int(draft.user_id)]), db, user)
    except HTTPException as exc:
        return _detail(exc, "Esse yoxlayanı təyin olunmadı.")
    return _done(f"{draft.body} esse yoxlayanı təyin olundu.", "/yoxlama", "Yoxlama")


async def try_student_cabinet_command(db, user, text):
    prefix = "sagkab:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"sagird", norm) and re.search(r"kabinet", norm) and re.search(r"\bgir", norm) and not re.search(r"bagla|sil", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Şagird kabinetinə girilmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli gir", "gir"):
        return await _write_student_cabinet(db, user, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(Student).order_by(Student.id.desc()).limit(20))).all())
    if draft.student_id is None:
        hits = _pick_hits(rows, text if pending is None or draft.stage == "who" else "", lambda r: r.full_name)
        if len(hits) == 1:
            draft.student_id = hits[0].id
            draft.name = hits[0].full_name
        elif len(rows) == 1:
            draft.student_id = rows[0].id
            draft.name = rows[0].full_name
        if draft.student_id is None:
            if not rows:
                return BrainActionResult(answer="Şagird yoxdur.", spoken_text="Şagird yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı şagirdin kabinetinə girək?", "Hansı şagird?", [f"{r.full_name} №{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.name}» kabinetinə giriş açılsın?", "Girim?", ["Bəli, gir", "Ləğv et"])


async def _write_student_cabinet(db, user, draft: RestDraft):
    from app.routers.students_admin import impersonate_student

    login = await db.scalar(select(User).where(User.linked_student_id == int(draft.student_id), User.role == UserRole.STUDENT))
    if login is None:
        return BrainActionResult(answer="Bu şagirdin kabinet hesabı yoxdur.", spoken_text="Kabinet yoxdur.")
    try:
        await impersonate_student(int(login.id), user, db)
    except HTTPException as exc:
        return _detail(exc, "Şagird kabinetinə girilmədi.")
    return _done(f"{draft.name} kabinetinə giriş hazırlandı. Şagirdlər səhifəsindən kabinetə keçin.", "/students", "Şagirdlər")


async def try_demo_news_command(db, user, text):
    prefix = "demoxeber:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"demo", norm) and re.search(r"xeber|elan", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Demo xəbər yaradılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yarat", "yarat"):
        return await _write_demo_news(db, user)
    draft = pending or RestDraft()
    draft.stage = "confirm"
    return _ask(prefix, draft, "Demo xəbərlər yaradılsın?", "Yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _write_demo_news(db, user):
    from app.routers.content import admin_seed_demo_content

    try:
        rows = await admin_seed_demo_content(user, db)
    except HTTPException as exc:
        return _detail(exc, "Demo xəbər yaradılmadı.")
    count = len(rows) if isinstance(rows, list) else await db.scalar(select(ContentPost.id).limit(1))
    if not count:
        return BrainActionResult(answer="Demo xəbər yaradılmadı.", spoken_text="Yazılmadı.")
    return _done("Demo xəbərlər hazırdır.", "/admin/content", "Xəbərlər")


async def try_own_password_command(db, user, text):
    prefix = "ozsifre:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"\boz\b", norm) and re.search(r"sifre", norm) and re.search(r"deyis", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Şifrə dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_own_password(db, user, pending)
    draft = pending or RestDraft()
    raw = text.strip()
    if draft.password is None:
        if pending is not None and draft.stage == "old" and raw:
            draft.password = raw[:128]
        else:
            draft.stage = "old"
            return _ask(prefix, draft, "İndiki şifrəni yazın.", "İndiki şifrə?", ["Ləğv et"])
    if draft.body is None:
        if pending is not None and draft.stage == "new" and len(raw) >= 8:
            draft.body = raw[:128]
        else:
            retry = pending is not None and draft.stage == "new"
            draft.stage = "new"
            hint = "Yeni şifrə ən azı 8 simvol olmalıdır." if retry else "Yeni şifrəni yazın. Ən azı 8 simvol."
            return _ask(prefix, draft, hint, "Yeni şifrə?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, "Öz şifrəniz dəyişsin?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_own_password(db, user, draft: RestDraft):
    from starlette.requests import Request

    from app.routers.auth import change_password
    from app.schemas.auth import ChangePasswordRequest

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    request = Request(
        {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "http", "path": "/", "raw_path": b"/", "query_string": b"", "headers": [], "client": ("127.0.0.1", 0), "server": ("127.0.0.1", 80)},
        receive,
    )
    try:
        await change_password(request, ChangePasswordRequest(current_password=draft.password or "", new_password=draft.body or ""), user, db)
    except HTTPException as exc:
        return _detail(exc, "Şifrə dəyişmədi.")
    return _done("Şifrəniz dəyişdi.", "/", "Kabinet")


async def try_remain_commands(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    from app.services.brain_ai_commands import try_ai_commands

    ai = await try_ai_commands(db, user, text)
    if ai is not None:
        return ai
    for fn in (
        try_own_password_command,
        try_bonus_rename_command,
        try_open_grade_setup_command,
        try_essay_grader_command,
        try_student_cabinet_command,
        try_demo_news_command,
        try_sheet_draft_command,
        try_sheet_pdf_command,
        try_preset_design_command,
        try_scan_operator_command,
        try_bonus_on_command,
        try_offer_on_command,
        try_course_self_command,
        try_marker_grade_command,
        try_ticket_add_command,
        try_bonus_rule_edit_command,
        try_award_status_command,
        try_session_purge_command,
        try_buraxilis_preset_command,
        try_ai_sheet_design_command,
        try_exam_compose_command,
        try_topic_structure_command,
        try_month_purge_command,
        try_bank_bulk_delete_command,
        try_order_cancel_command,
        try_operator_attach_command,
        try_course_existing_command,
        try_scan_open_command,
        try_sheet_finalize_command,
        try_universal_stock_command,
        try_bonus_rule_delete_command,
        try_bonus_rule_add_command,
        try_bonus_delete_command,
        try_offer_off_command,
        try_external_booklet_delete_command,
        try_purge_command,
        try_scan_process_command,
        try_scan_course_command,
        try_operator_menu_command,
        try_sheet_unassign_command,
        try_stock_preset_command,
        try_preset_copy_command,
        try_type_profile_command,
        try_formula_body_command,
        try_profile_body_command,
        try_profile_clone_command,
        try_bank_bulk_command,
        try_dim_command,
        try_bulk_order_command,
        try_order_confirm_command,
        try_course_price_command,
        try_resale_command,
        try_online_publish_command,
    ):
        res = await fn(db, user, text)
        if res is not None:
            return res
    return None
