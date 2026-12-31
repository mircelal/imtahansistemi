"""Ümumi beyin: «müraciəti təsdiqlə» — gözləyən müraciət göstərilir, təsdiqdən sonra bilet verilir."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Exam, ExamSaleApplication, ExamSaleApplicationStatus, User, UserRole
from app.services.exam_sale_applications import confirm_application, list_course_applications
from app.services.voice_brain_tools import BrainActionResult, allowed_menu_keys, norm_az, scoped_course_ids

_PENDING = "saleapp:"
_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_CONFIRM = {"beli", "beli tesdiqle", "tesdiqle", "tesdiq", "he", "ok"}
_STOP = {
    "muraciet", "muracieti", "muracietini", "tesdiq", "tesdiqle", "tesdiqleyek", "sagird", "sagirdin",
    "bilet", "ucun", "ve", "ile", "aciq",
}


@dataclass
class AppDraft:
    application_id: int | None = None
    stage: str = "pick"


def looks_like_application(text: str) -> bool:
    norm = norm_az(text)
    return bool(re.search(r"\bmuraciet", norm) and re.search(r"\btesdiq", norm))


def _ask(draft: AppDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last(db: AsyncSession, user: User) -> AppDraft | None:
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
                return AppDraft(
                    application_id=int(data["application_id"]) if data.get("application_id") else None,
                    stage=str(data.get("stage") or "pick"),
                )
            except (TypeError, ValueError, KeyError, json.JSONDecodeError):
                return None
    return None


def _label(app: ExamSaleApplication, exam: Exam | None) -> str:
    title = exam.title if exam is not None else f"İmtahan №{app.exam_id}"
    return f"{app.student_full_name} — {title} №{app.id}"


async def _pending_apps(db: AsyncSession, user: User) -> list[ExamSaleApplication]:
    cids = await scoped_course_ids(db, user)
    if cids is None:
        from app.models.entities import Course

        cids = [int(i) for i in (await db.scalars(select(Course.id))).all()]
    rows: list[ExamSaleApplication] = []
    for cid in cids:
        rows.extend(await list_course_applications(db, cid, status=ExamSaleApplicationStatus.PENDING.value))
    return rows


def _match(apps: list[ExamSaleApplication], text: str) -> list[ExamSaleApplication]:
    raw = text.strip()
    exact = [app for app in apps if raw.endswith(f"№{app.id}") or raw == str(app.id)]
    if exact:
        return exact
    norm = norm_az(text)
    digits = re.findall(r"\d{4,}", norm)
    tokens = [w for w in norm.split() if w not in _STOP and not w.isdigit() and len(w) >= 2]
    hits = []
    for app in apps:
        hay = norm_az(app.student_full_name)
        if digits and app.fin_code and any(d in (app.fin_code or "") for d in digits):
            hits.append(app)
            continue
        if tokens and all(tok in hay or tok in norm_az(app.student_full_name) for tok in tokens):
            hits.append(app)
    return hits


async def _prompt(db: AsyncSession, app: ExamSaleApplication) -> BrainActionResult:
    exam = await db.get(Exam, int(app.exam_id))
    title = exam.title if exam is not None else f"İmtahan №{app.exam_id}"
    draft = AppDraft(application_id=app.id, stage="confirm")
    price = float(app.price_amount or 0)
    return _ask(
        draft,
        f"{app.student_full_name}, {title}: gözləyən müraciət, {price:g} AZN. Təsdiqləyəndən sonra bilet verilir. Təsdiqləyim?",
        "Müraciəti təsdiqləyim?",
        ["Bəli, təsdiqlə", "Ləğv et"],
    )


async def _write(db: AsyncSession, user: User, draft: AppDraft) -> BrainActionResult:
    if draft.application_id is None:
        return BrainActionResult(answer="Təsdiqlənəcək müraciət seçilməyib.", spoken_text="Müraciət seçilməyib.")
    app = await db.get(ExamSaleApplication, int(draft.application_id))
    if app is None:
        return BrainActionResult(answer="Müraciət tapılmadı.", spoken_text="Müraciət tapılmadı.")
    from app.deps import ensure_course_write
    from app.services import seating

    try:
        await ensure_course_write(int(app.course_id), user, db)
        app = await confirm_application(db, application_id=int(app.id), actor=user)
        if app.ticket_order_id:
            await seating.auto_assign(db, int(app.course_id), order_id=int(app.ticket_order_id))
        await db.commit()
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, str) else "Müraciət təsdiqlənmədi."
        return BrainActionResult(answer=str(detail), spoken_text=str(detail))
    exam = await db.get(Exam, int(app.exam_id))
    title = exam.title if exam is not None else f"İmtahan №{app.exam_id}"
    msg = f"{app.student_full_name}, {title}: müraciət təsdiqləndi, bilet verildi."
    path = "/sales-tools?tab=applications"
    return BrainActionResult(
        answer=msg,
        spoken_text=msg,
        navigate_to=path,
        navigate_label="Müraciətlər",
        cards=[{"kind": "exam", "title": app.student_full_name, "subtitle": title, "metric": "Təsdiqləndi", "to": path}],
    )


async def try_application_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last(db, user)
    if pending is None and not looks_like_application(text):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Müraciəti satış işçisi təsdiqləyə bilər.", spoken_text="İcazə yoxdur.")
    menus = await allowed_menu_keys(db, user)
    if menus is not None and "sales" not in menus:
        return BrainActionResult(answer="Satış menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Müraciət təsdiqlənmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and norm in _CONFIRM:
        return await _write(db, user, pending)

    apps = await _pending_apps(db, user)
    if not apps:
        return BrainActionResult(answer="Gözləyən müraciət yoxdur.", spoken_text="Müraciət yoxdur.")
    chosen = None
    if pending is not None and pending.application_id:
        chosen = next((app for app in apps if app.id == pending.application_id), None)
    if chosen is None:
        hits = _match(apps, text)
        if len(hits) == 1:
            chosen = hits[0]
        elif len(apps) == 1 and pending is None and not hits and not _match_name_attempt(text):
            chosen = apps[0]
        else:
            pool = hits or apps
            if len(pool) == 1:
                chosen = pool[0]
            else:
                draft = AppDraft(stage="pick")
                options = []
                for app in pool[:6]:
                    exam = await db.get(Exam, int(app.exam_id))
                    options.append(_label(app, exam))
                return _ask(draft, "Hansı müraciəti təsdiqləyək?", "Hansı müraciət?", options)
    return await _prompt(db, chosen)


def _match_name_attempt(text: str) -> bool:
    tokens = [w for w in norm_az(text).split() if w not in _STOP and not w.isdigit() and len(w) >= 2]
    return bool(tokens or re.search(r"\d{4,}", norm_az(text)))
