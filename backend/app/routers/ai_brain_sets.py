"""AI Beyni sual dəstləri — format seçimi, plan, yaradılma, baxış və düzəliş."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import require_admin
from app.models.entities import AiBrainSet, AiBrainSetItem, User
from app.schemas.ai_brain import (
    AiBrainSetCreate,
    AiBrainSetDetail,
    AiBrainSetItemOut,
    AiBrainSetItemUpdate,
    AiBrainSetOut,
)
from app.services.ai_brain_books import SECTORS, SUBJECTS
from app.services.ai_brain_sets import (
    DEFAULT_SHARES,
    FORMATS,
    RULE_SUBJECTS,
    build_plan,
    format_catalog,
    format_sections,
    norm_item_answer,
    recount_set,
    topics_for,
)

router = APIRouter(prefix="/api/ai-brain/sets", tags=["ai-brain"])


async def _set(db: AsyncSession, set_id: int) -> AiBrainSet:
    s = await db.get(AiBrainSet, set_id)
    if s is None:
        raise HTTPException(status_code=404, detail="Dəst tapılmadı")
    return s


async def _item(db: AsyncSession, item_id: int) -> AiBrainSetItem:
    it = await db.get(AiBrainSetItem, item_id)
    if it is None:
        raise HTTPException(status_code=404, detail="Sual tapılmadı")
    return it


@router.get("/formats")
async def list_formats(_user: User = Depends(require_admin)):
    return format_catalog()


@router.get("", response_model=list[AiBrainSetOut])
async def list_sets(db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    return list((await db.scalars(select(AiBrainSet).order_by(AiBrainSet.id.desc()))).all())


@router.post("", response_model=AiBrainSetOut)
async def create_set(body: AiBrainSetCreate, db: AsyncSession = Depends(get_db), user: User = Depends(require_admin)):
    if body.format not in FORMATS:
        raise HTTPException(status_code=400, detail="Naməlum format")
    if body.sector not in SECTORS:
        raise HTTPException(status_code=400, detail="Bölmə az və ya ru olmalıdır")
    subjects = []
    for s in body.subjects:
        subject = RULE_SUBJECTS.get(s.code) if body.format != "serbest" else (s.subject if s.subject in SUBJECTS else None)
        subjects.append({**s.model_dump(), "subject": subject})
    try:
        sections = format_sections(body.format, subjects)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not sections:
        raise HTTPException(status_code=400, detail="Heç bir fənn seçilməyib")
    shares = {k: max(0, min(100, int(body.shares.get(k, v)))) for k, v in DEFAULT_SHARES.items()}
    if shares["bank"] + shares["variant"] > 100:
        raise HTTPException(status_code=400, detail="Bank və variant payının cəmi 100%-dən çox ola bilməz")
    plan_cfg = {}
    for s in subjects:
        plan_cfg[s["code"]] = {"mix": s["mix"], "topics": await topics_for(db, s["book_ids"], s["topic_ids"])}
    row = AiBrainSet(
        title=body.title.strip(),
        format=body.format,
        sector=body.sector,
        grade_level=body.grade_level,
        config={"subjects": subjects, "shares": shares},
        status="queued",
        status_message="Növbədə",
        created_by_id=user.id,
    )
    db.add(row)
    await db.flush()
    plan = build_plan(sections, plan_cfg, shares, seed=row.id)
    for p in plan:
        db.add(AiBrainSetItem(set_id=row.id, status="pending", **p))
    row.n_items = len(plan)
    await db.commit()
    await db.refresh(row)
    return row


@router.get("/{set_id}", response_model=AiBrainSetDetail)
async def get_set(set_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    s = await _set(db, set_id)
    items = (await db.scalars(select(AiBrainSetItem).where(AiBrainSetItem.set_id == set_id).order_by(AiBrainSetItem.number))).all()
    return AiBrainSetDetail(set=AiBrainSetOut.model_validate(s), items=[AiBrainSetItemOut.model_validate(i) for i in items])


@router.delete("/{set_id}")
async def delete_set(set_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    await db.delete(await _set(db, set_id))
    await db.commit()
    return {"ok": True}


def _requeue(s: AiBrainSet) -> None:
    if s.status != "processing":
        s.status, s.status_message = "queued", "Növbədə"


@router.post("/{set_id}/retry", response_model=AiBrainSetOut)
async def retry_set(set_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    s = await _set(db, set_id)
    items = (await db.scalars(select(AiBrainSetItem).where(AiBrainSetItem.set_id == set_id, AiBrainSetItem.status == "error"))).all()
    for it in items:
        it.status, it.flag_reason = "pending", None
    _requeue(s)
    await db.commit()
    await db.refresh(s)
    return s


@router.patch("/items/{item_id}", response_model=AiBrainSetItemOut)
async def update_item(item_id: int, body: AiBrainSetItemUpdate, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    it = await _item(db, item_id)
    if it.status in ("pending", "checking"):
        raise HTTPException(status_code=409, detail="Sual hələ yaradılır")
    opts = dict(it.options or {})
    if body.stem is not None:
        it.stem = body.stem.strip()
    if body.choices is not None and it.qtype == "mcq":
        opts["choices"] = [
            {"key": str(c.get("key") or chr(65 + i)).strip().upper()[:1], "text": str(c.get("text") or "").strip()}
            for i, c in enumerate(body.choices[:5])
            if isinstance(c, dict)
        ]
    if body.correct_key is not None:
        key = norm_item_answer(it.qtype, it.multi, body.correct_key)
        if key is None and it.qtype != "essay":
            raise HTTPException(status_code=400, detail="Cavab bu tipə uyğun deyil")
        opts["correct_key"] = key
    if body.explanation is not None:
        it.explanation = body.explanation.strip() or None
    if body.passage is not None and it.group_no is not None:
        group = (
            await db.scalars(select(AiBrainSetItem).where(AiBrainSetItem.set_id == it.set_id, AiBrainSetItem.group_no == it.group_no))
        ).all()
        for g in group:
            g.passage = body.passage.strip() or None
    if body.status is not None:
        it.status = body.status
    it.options = opts
    s = await _set(db, it.set_id)
    await recount_set(db, s)
    await db.commit()
    await db.refresh(it)
    return it


@router.post("/items/{item_id}/regenerate", response_model=AiBrainSetItemOut)
async def regenerate_item(item_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    it = await _item(db, item_id)
    if it.status in ("pending", "checking"):
        raise HTTPException(status_code=409, detail="Sual hələ yaradılır")
    it.origin, it.source_question_id = "ai", None
    it.asset_id, it.image_url = None, None
    it.stem = it.options = it.answer_1 = it.answer_2 = it.explanation = None
    it.bloom = it.steps = it.difficulty = it.source_page = None
    it.status, it.flag_reason = "pending", None
    s = await _set(db, it.set_id)
    _requeue(s)
    await recount_set(db, s)
    await db.commit()
    await db.refresh(it)
    return it
