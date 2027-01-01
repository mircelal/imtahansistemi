"""Ümumi beyin: üçüncü növbə — imtahan sualı, kitabça satışı, menyu icazəsi."""

from __future__ import annotations

import re

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.config import get_settings
from app.models.entities import BookletCatalogItem, BookletCourseOffer, BookletOrder, Course, Question, QuestionType, User, UserRole
from app.services.brain_left_commands import _pick_exam
from app.services.brain_rest_commands import RestDraft, _admin_only, _ask, _done, _fail, _last, _need_course, _yes
from app.services.course_menu import MENU_KEYS, normalize_menu_permissions
from app.services.voice_brain_tools import BrainActionResult, norm_az

_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_SHORT = 180
_MENUS = (
    ("courses", "Kurslar"),
    ("students", "Şagirdlər"),
    ("ticket_sell", "Bilet sat"),
    ("answers", "Cavablar"),
    ("scan", "Skan"),
    ("reports", "Nəticələr"),
    ("ticket_check", "Bilet yoxla"),
    ("exam_structure", "Cavab kağızı quruluşu"),
    ("question_booklets", "Sual kitabçaları"),
    ("sales", "Satış"),
    ("answer_sheet", "Cavab vərəqi"),
    ("question_bank", "Sual bazası"),
    ("scoring", "Hesablama"),
    ("essay_grading", "Açıq sual yoxlaması"),
    ("certificates", "Sertifikatlar"),
)


def _stop(pending, norm: str) -> bool:
    return pending is not None and (norm in _CANCEL or norm.startswith("legv") or norm.startswith("dayandir"))


def _short(text: str) -> str | None:
    raw = " ".join(text.strip().split())
    if not raw or len(raw) > _SHORT or "<img" in raw.lower() or "data:image" in raw.lower():
        return None
    return raw


def _letter(text: str) -> str | None:
    hit = re.fullmatch(r"[A-Ea-e]", text.strip())
    return hit.group(0).upper() if hit else None


def _options(letter: str) -> dict:
    return {"choices": [{"key": key, "html": key} for key in "ABCDE"], "correct_key": letter}


def _req() -> Request:
    return Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/",
            "raw_path": b"/",
            "query_string": b"",
            "headers": [],
            "client": ("127.0.0.1", 0),
            "server": ("127.0.0.1", 80),
        }
    )


def _booklet_staff(user: User) -> BrainActionResult | None:
    if user.role in (UserRole.ADMIN, UserRole.MANAGER):
        return None
    return BrainActionResult(answer="Kitabça satışını menecer və ya administrator edə bilər.", spoken_text="İcazə yoxdur.")


def _flag() -> BrainActionResult | None:
    if get_settings().booklet_course_sales_enabled:
        return None
    return BrainActionResult(answer="Kitabça satışı bağlıdır.", spoken_text="Kitabça satışı bağlıdır.")


async def _question(db, exam_id: int, number: int) -> Question | None:
    return await db.scalar(select(Question).where(Question.exam_id == exam_id, Question.order_index == number))


async def try_exam_question_add_command(db, user, text):
    prefix = "qadd:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\bimtahan", norm) and re.search(r"\bsual", norm) and re.search(r"\b(elave|yarat)", norm)):
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Sual əlavə olunmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli elave et", "elave et"):
        return await _write_question_add(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text, prefix, "Hansı imtahana sual əlavə edək?")
    if ask:
        return ask
    draft.name = exam.title
    if draft.body is None:
        stem = _short(text) if pending is not None and draft.stage == "stem" else None
        if stem and not re.search(r"\bimtahan", norm):
            draft.body = stem
        else:
            retry = pending is not None and draft.stage == "stem"
            draft.stage = "stem"
            hint = "Qısa sual yazın. Uzun mətn və şəkil səhifədə qalır." if retry else "Qısa sual mətnini yazın."
            return _ask(prefix, draft, hint, "Sual mətni?", ["Ləğv et"])
    if draft.role is None:
        letter = _letter(text) if pending is not None and draft.stage == "answer" else None
        if letter:
            draft.role = letter
        else:
            draft.stage = "answer"
            return _ask(prefix, draft, "Düzgün cavab A, B, C, D və ya E?", "Düzgün cavab?", ["A", "B", "C", "D", "E", "Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: «{draft.body}». Düzgün cavab {draft.role}. Əlavə edim?", "Sualı əlavə edim?", ["Bəli, əlavə et", "Ləğv et"])


async def _write_question_add(db, user, draft: RestDraft):
    from app.routers.questions import create_question
    from app.schemas.questions import QuestionCreate

    nxt = int(await db.scalar(select(func.max(Question.order_index)).where(Question.exam_id == int(draft.exam_id))) or 0) + 1
    try:
        await create_question(
            int(draft.exam_id),
            QuestionCreate(order_index=nxt, qtype=QuestionType.MCQ, stem=draft.body or "", options=_options(draft.role or "A")),
            db,
            user,
        )
    except HTTPException as exc:
        return _fail(exc, "Sual yazılmadı.")
    return _done(f"{draft.name} imtahanına {nxt}-ci sual əlavə olundu.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")


async def try_exam_question_edit_command(db, user, text):
    prefix = "qedit:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\bimtahan", norm) and re.search(r"\bsual", norm) and re.search(r"\b(deyis|duzelt)", norm) and not re.search(r"sual say", norm)):
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Sual dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_question_edit(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text, prefix, "Hansı imtahanın sualını dəyişək?")
    if ask:
        return ask
    draft.name = exam.title
    if draft.from_q is None:
        num = re.search(r"\b(\d{1,3})\b", text)
        if pending is not None and draft.stage == "num" and num:
            draft.from_q = int(num.group(1))
        if draft.from_q is None:
            draft.stage = "num"
            return _ask(prefix, draft, "Neçənci sualın mətnini dəyişək?", "Sual nömrəsi?", ["Ləğv et"])
        row = await _question(db, exam.id, int(draft.from_q))
        if row is None:
            draft.from_q = None
            draft.stage = "num"
            return _ask(prefix, draft, "Bu nömrədə sual yoxdur. Neçənci sual?", "Sual nömrəsi?", ["Ləğv et"])
        draft.order_id = row.id
    if draft.body is None:
        stem = _short(text) if pending is not None and draft.stage == "stem" else None
        if stem and not re.fullmatch(r"\d{1,3}", text.strip()):
            draft.body = stem
        else:
            retry = pending is not None and draft.stage == "stem"
            draft.stage = "stem"
            hint = "Qısa sual yazın. Uzun mətn və şəkil səhifədə qalır." if retry else "Yeni qısa mətni yazın."
            return _ask(prefix, draft, hint, "Yeni mətn?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}, {draft.from_q}-ci sual «{draft.body}» olsun?", "Sualı dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_question_edit(db, user, draft: RestDraft):
    from app.routers.questions import update_question
    from app.schemas.questions import QuestionUpdate

    try:
        await update_question(int(draft.exam_id), int(draft.order_id), QuestionUpdate(stem=draft.body or ""), db, user)
    except HTTPException as exc:
        return _fail(exc, "Sual dəyişmədi.")
    return _done(f"{draft.from_q}-ci sual dəyişdi.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")


async def try_exam_question_delete_command(db, user, text):
    prefix = "qdel:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\bimtahan", norm) and re.search(r"\bsual", norm) and re.search(r"\bsil", norm)):
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Sual silinmedi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sil", "sil"):
        return await _write_question_del(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text, prefix, "Hansı imtahanın sualını silək?")
    if ask:
        return ask
    draft.name = exam.title
    if draft.from_q is None:
        num = re.search(r"\b(\d{1,3})\b", text)
        if pending is not None and draft.stage == "num" and num:
            draft.from_q = int(num.group(1))
        if draft.from_q is None:
            draft.stage = "num"
            return _ask(prefix, draft, "Neçənci sual silinsin?", "Sual nömrəsi?", ["Ləğv et"])
        row = await _question(db, exam.id, int(draft.from_q))
        if row is None:
            draft.from_q = None
            draft.stage = "num"
            return _ask(prefix, draft, "Bu nömrədə sual yoxdur. Neçənci sual?", "Sual nömrəsi?", ["Ləğv et"])
        draft.order_id = row.id
        draft.body = row.stem
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}, {draft.from_q}-ci sual silinsin?", "Sualı silim?", ["Bəli, sil", "Ləğv et"])


async def _write_question_del(db, user, draft: RestDraft):
    from app.routers.questions import delete_question

    try:
        await delete_question(int(draft.exam_id), int(draft.order_id), db, user)
    except HTTPException as exc:
        return _fail(exc, "Sual silinmedi.")
    return _done(f"{draft.from_q}-ci sual silindi.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")


async def _offers(db, course_id: int) -> list[tuple[BookletCourseOffer, str]]:
    rows = list(
        (
            await db.scalars(
                select(BookletCourseOffer).where(BookletCourseOffer.course_id == course_id, BookletCourseOffer.is_active.is_(True)).order_by(BookletCourseOffer.id.desc())
            )
        ).all()
    )
    out = []
    for offer in rows:
        item = await db.get(BookletCatalogItem, offer.catalog_item_id)
        if item is None or not item.is_published:
            continue
        out.append((offer, item.title))
    return out


async def try_booklet_order_command(db, user, text):
    prefix = "booksale:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"kitabca", norm) and re.search(r"sifaris", norm) and re.search(r"\b(ver|et|yarat)", norm) and not re.search(r"tesdiq|legv", norm)):
        return None
    denied = _booklet_staff(user) or _flag()
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Kitabça sifarişi verilmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sifaris et", "sifaris et"):
        return await _write_booklet_order(db, user, pending)
    draft = pending or RestDraft()
    need = await _need_course(db, user, draft, text, prefix, "Hansı kurs üçün kitabça sifarişi verək?")
    if need:
        return need
    offers = await _offers(db, int(draft.course_id))
    if draft.order_id is None:
        if len(offers) == 1:
            draft.order_id = offers[0][0].id
            draft.body = offers[0][1]
            draft.capacity = int(round(float(offers[0][0].price_amount or 0) * 100))
        elif pending is not None and draft.stage == "offer":
            hits = [row for row in offers if norm_az(text) and norm_az(text) in norm_az(row[1])]
            if len(hits) == 1:
                draft.order_id = hits[0][0].id
                draft.body = hits[0][1]
                draft.capacity = int(round(float(hits[0][0].price_amount or 0) * 100))
        if draft.order_id is None:
            if not offers:
                return BrainActionResult(answer="Bu kurs üçün kitabça təklifi yoxdur.", spoken_text="Təklif yoxdur.")
            draft.stage = "offer"
            return _ask(prefix, draft, "Hansı kitabçanı sifariş edək?", "Hansı kitabça?", [title for _, title in offers[:6]])
    price = (draft.capacity or 0) / 100
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.body}» sifariş olunsun? Qiymət {price:g} AZN.", "Sifariş verim?", ["Bəli, sifariş et", "Ləğv et"])


async def _write_booklet_order(db, user, draft: RestDraft):
    from app.routers.booklet_sales import create_order
    from app.schemas.booklet_sales import BookletOrderCreate

    try:
        order = await create_order(BookletOrderCreate(course_id=int(draft.course_id), offer_id=int(draft.order_id)), _req(), db, user)
    except HTTPException as exc:
        return _fail(exc, "Sifariş yazılmadı.")
    return _done(f"Kitabça sifarişi verildi: {draft.body}. Sifariş №{order.id}.", "/sales-tools", "Satış")


async def _pending_orders(db, user) -> list[BookletOrder]:
    stmt = select(BookletOrder).where(BookletOrder.status == "pending").order_by(BookletOrder.id.desc()).limit(8)
    if user.role != UserRole.ADMIN:
        from app.services.voice_brain_tools import scoped_course_ids

        ids = await scoped_course_ids(db, user)
        if not ids:
            return []
        stmt = stmt.where(BookletOrder.course_id.in_(ids))
    return list((await db.scalars(stmt)).all())


async def _order_title(db, order: BookletOrder) -> str:
    item = await db.get(BookletCatalogItem, order.catalog_item_id)
    return item.title if item is not None else f"Sifariş №{order.id}"


async def try_booklet_confirm_command(db, user, text):
    prefix = "bookok:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"kitabca", norm) and re.search(r"sifaris", norm) and re.search(r"tesdiq", norm)):
        return None
    denied = _booklet_staff(user) or _flag()
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Kitabça sifarişi təsdiqlənmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli tesdiqle", "tesdiqle"):
        return await _write_booklet_confirm(db, user, pending)
    draft = pending or RestDraft()
    rows = await _pending_orders(db, user)
    if draft.order_id is None:
        if len(rows) == 1:
            draft.order_id = rows[0].id
            draft.body = await _order_title(db, rows[0])
        elif pending is not None and draft.stage == "who":
            hits = [row for row in rows if str(row.id) == text.strip() or (norm_az(text) and norm_az(text) in norm_az(await _order_title(db, row)))]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.body = await _order_title(db, hits[0])
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Təsdiqlənəcək kitabça sifarişi yoxdur.", spoken_text="Sifariş yoxdur.")
            draft.stage = "who"
            labels = [f"{await _order_title(db, row)} №{row.id}" for row in rows[:6]]
            return _ask(prefix, draft, "Hansı kitabça sifarişini təsdiqləyək?", "Hansı sifariş?", labels)
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.body}» sifarişi təsdiqlənsin?", "Təsdiqləyim?", ["Bəli, təsdiqlə", "Ləğv et"])


async def _write_booklet_confirm(db, user, draft: RestDraft):
    from app.routers.booklet_sales import confirm_order

    try:
        await confirm_order(int(draft.order_id), _req(), None, db, user)
    except HTTPException as exc:
        return _fail(exc, "Sifariş təsdiqlənmədi.")
    return _done(f"{draft.body} sifarişi təsdiqləndi.", "/sales-tools", "Satış")


async def try_booklet_cancel_command(db, user, text):
    prefix = "bookno:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"kitabca", norm) and re.search(r"sifaris", norm) and re.search(r"legv", norm)):
        return None
    denied = _booklet_staff(user) or _flag()
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Kitabça sifarişi ləğv olunmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli legv et"):
        return await _write_booklet_cancel(db, user, pending)
    draft = pending or RestDraft()
    rows = await _pending_orders(db, user)
    if draft.order_id is None:
        if len(rows) == 1:
            draft.order_id = rows[0].id
            draft.body = await _order_title(db, rows[0])
        elif pending is not None and draft.stage == "who":
            hits = [row for row in rows if str(row.id) == text.strip()]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.body = await _order_title(db, hits[0])
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Ləğv olunacaq kitabça sifarişi yoxdur.", spoken_text="Sifariş yoxdur.")
            draft.stage = "who"
            labels = [f"{await _order_title(db, row)} №{row.id}" for row in rows[:6]]
            return _ask(prefix, draft, "Hansı kitabça sifarişini ləğv edək?", "Hansı sifariş?", labels)
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.body}» sifarişi ləğv olunsun?", "Ləğv edim?", ["Bəli, ləğv et", "Ləğv et"])


async def _write_booklet_cancel(db, user, draft: RestDraft):
    from app.routers.booklet_sales import cancel_order

    try:
        await cancel_order(int(draft.order_id), _req(), db, user)
    except HTTPException as exc:
        return _fail(exc, "Sifariş ləğv olunmadı.")
    return _done(f"{draft.body} sifarişi ləğv olundu.", "/sales-tools", "Satış")


def _menu_key(text: str) -> str | None:
    norm = norm_az(text)
    hits = [key for key, label in _MENUS if norm_az(label) and norm_az(label) in norm]
    if len(hits) == 1:
        return hits[0]
    return None


def _menu_action(norm: str) -> str | None:
    close = re.search(r"\bbagl", norm)
    open_ = re.search(r"\bac", norm)
    if close and not open_:
        return "close"
    if open_ and not close:
        return "open"
    return None


def _menu_label(key: str) -> str:
    return next(label for item, label in _MENUS if item == key)


async def try_menu_command(db, user, text):
    prefix = "menuperm:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\bmenyu", norm) and re.search(r"icaze|bagla|ac", norm) and not re.search(r"operator", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Menyu icazəsi dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_menu(db, user, pending)
    draft = pending or RestDraft()
    need = await _need_course(db, user, draft, text, prefix, "Hansı kursun menyu icazəsini dəyişək?")
    if need:
        return need
    course = await db.get(Course, int(draft.course_id))
    if course is None:
        return BrainActionResult(answer="Kurs tapılmadı.", spoken_text="Kurs tapılmadı.")
    draft.name = course.name
    if draft.role is None:
        key = _menu_key(text)
        if key:
            draft.role = key
        else:
            draft.stage = "menu"
            return _ask(prefix, draft, "Hansı menyu?", "Hansı menyu?", [label for _, label in _MENUS[:8]])
    if draft.body is None:
        action = _menu_action(norm)
        if action:
            draft.body = action
        else:
            draft.stage = "action"
            return _ask(prefix, draft, f"{_menu_label(draft.role)} menyusu açılsın, yoxsa bağlansın?", "Açılsın, yoxsa bağlansın?", ["Açılsın", "Bağlansın", "Ləğv et"])
    current = normalize_menu_permissions(course.menu_permissions)
    nxt = [key for key in MENU_KEYS if key in set(current) | ({draft.role} if draft.body == "open" else set()) and not (draft.body == "close" and key == draft.role)]
    if nxt == current:
        state = "açıqdır" if draft.role in current else "bağlıdır"
        return BrainActionResult(answer=f"{draft.name}: {_menu_label(draft.role)} artıq {state}.", spoken_text="Dəyişiklik yoxdur.")
    draft.seat = 1
    shown = ", ".join(_menu_label(key) for key in nxt) or "heç biri"
    verb = "açılsın" if draft.body == "open" else "bağlansın"
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: {_menu_label(draft.role)} {verb}? Açıq qalacaq menyular: {shown}.", "Menyunu dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_menu(db, user, draft: RestDraft):
    from app.routers.courses import update_course
    from app.schemas.courses import CourseUpdate

    course = await db.get(Course, int(draft.course_id))
    if course is None:
        return BrainActionResult(answer="Kurs tapılmadı.", spoken_text="Kurs tapılmadı.")
    current = set(normalize_menu_permissions(course.menu_permissions))
    if draft.body == "open":
        current.add(draft.role or "")
    else:
        current.discard(draft.role or "")
    nxt = [key for key in MENU_KEYS if key in current]
    try:
        await update_course(int(draft.course_id), CourseUpdate(menu_permissions=nxt), db, user)
    except HTTPException as exc:
        return _fail(exc, "Menyu icazəsi yazılmadı.")
    return _done(f"{draft.name}: {_menu_label(draft.role or 'scan')} menyusu dəyişdi.", f"/courses/{draft.course_id}", "Kurs")


async def try_third_commands(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    for fn in (
        try_exam_question_add_command,
        try_exam_question_edit_command,
        try_exam_question_delete_command,
        try_booklet_order_command,
        try_booklet_confirm_command,
        try_booklet_cancel_command,
        try_menu_command,
    ):
        res = await fn(db, user, text)
        if res is not None:
            return res
    return None
