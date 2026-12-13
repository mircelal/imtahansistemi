"""Bonus / mükafat — admin CRUD, qaydalar, manual vermə, şagird inventarı."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.deps import get_current_user, require_roles
from app.models.entities import (
    BonusAwardSource,
    BonusAwardStatus,
    BonusReward,
    BonusRule,
    Student,
    StudentBonusAward,
    User,
    UserRole,
)
from app.schemas.bonuses import (
    AwardStatusUpdate,
    BonusRewardCreate,
    BonusRewardOut,
    BonusRewardUpdate,
    BonusRuleCreate,
    BonusRuleOut,
    BonusRuleUpdate,
    ManualAwardCreate,
    StudentBonusAwardOut,
)
from app.services.bonus_awards import award_bonus, count_active_awards, list_student_awards

admin_router = APIRouter(prefix="/api/admin/bonuses", tags=["bonuses-admin"])
student_router = APIRouter(prefix="/api/me/student/bonuses", tags=["bonuses-student"])




def _reward_out(row: BonusReward, awarded_count: int = 0) -> BonusRewardOut:
    return BonusRewardOut(
        id=row.id,
        course_id=row.course_id,
        title=row.title,
        description=row.description,
        reward_type=row.reward_type,
        payload=dict(row.payload_json or {}),
        image_url=row.image_url,
        is_active=row.is_active,
        stock_limit=row.stock_limit,
        created_by_id=row.created_by_id,
        created_at=row.created_at,
        awarded_count=awarded_count,
    )


def _rule_out(row: BonusRule) -> BonusRuleOut:
    return BonusRuleOut(
        id=row.id,
        reward_id=row.reward_id,
        course_id=row.course_id,
        name=row.name,
        is_active=row.is_active,
        trigger_type=row.trigger_type,
        conditions=dict(row.conditions_json or {}),
        created_at=row.created_at,
        reward_title=row.reward.title if row.reward else None,
    )


def _award_out(row: StudentBonusAward) -> StudentBonusAwardOut:
    reward = row.reward
    return StudentBonusAwardOut(
        id=row.id,
        student_id=row.student_id,
        reward_id=row.reward_id,
        rule_id=row.rule_id,
        source=row.source,
        status=row.status,
        awarded_by_id=row.awarded_by_id,
        note=row.note,
        fulfillment=dict(row.fulfillment_json or {}),
        exam_id=row.exam_id,
        created_at=row.created_at,
        claimed_at=row.claimed_at,
        reward_title=reward.title if reward else None,
        reward_type=reward.reward_type if reward else None,
        reward_description=reward.description if reward else None,
        reward_payload=dict(reward.payload_json or {}) if reward else {},
        reward_image_url=reward.image_url if reward else None,
    )


@admin_router.get("/rewards", response_model=list[BonusRewardOut])
async def list_rewards(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
    course_id: int | None = None,
    active_only: bool = False,
):
    del user
    stmt = select(BonusReward).order_by(BonusReward.id.desc())
    if course_id is not None:
        stmt = stmt.where(BonusReward.course_id == course_id)
    if active_only:
        stmt = stmt.where(BonusReward.is_active.is_(True))
    rows = (await db.scalars(stmt)).all()
    out: list[BonusRewardOut] = []
    for r in rows:
        out.append(_reward_out(r, await count_active_awards(db, r.id)))
    return out


@admin_router.post("/rewards", response_model=BonusRewardOut)
async def create_reward(
    payload: BonusRewardCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
):
    row = BonusReward(
        course_id=payload.course_id,
        title=payload.title.strip(),
        description=payload.description,
        reward_type=payload.reward_type.value,
        payload_json=payload.payload or {},
        image_url=payload.image_url,
        is_active=payload.is_active,
        stock_limit=payload.stock_limit,
        created_by_id=user.id,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _reward_out(row, 0)


@admin_router.put("/rewards/{reward_id}", response_model=BonusRewardOut)
async def update_reward(
    reward_id: int,
    payload: BonusRewardUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
):
    del user
    row = await db.get(BonusReward, reward_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Mükafat tapılmadı")
    data = payload.model_dump(exclude_unset=True)
    if "payload" in data:
        data["payload_json"] = data.pop("payload") or {}
    if "reward_type" in data and data["reward_type"] is not None:
        rt = data["reward_type"]
        data["reward_type"] = rt.value if hasattr(rt, "value") else str(rt)
    if "title" in data and data["title"] is not None:
        data["title"] = str(data["title"]).strip()
    for k, v in data.items():
        setattr(row, k, v)
    await db.commit()
    await db.refresh(row)
    return _reward_out(row, await count_active_awards(db, row.id))


@admin_router.delete("/rewards/{reward_id}")
async def delete_reward(
    reward_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
):
    del user
    row = await db.get(BonusReward, reward_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Mükafat tapılmadı")
    await db.delete(row)
    await db.commit()
    return {"ok": True}


@admin_router.get("/rules", response_model=list[BonusRuleOut])
async def list_rules(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
    reward_id: int | None = None,
):
    del user
    stmt = select(BonusRule).options(selectinload(BonusRule.reward)).order_by(BonusRule.id.desc())
    if reward_id is not None:
        stmt = stmt.where(BonusRule.reward_id == reward_id)
    rows = (await db.scalars(stmt)).all()
    return [_rule_out(r) for r in rows]


@admin_router.post("/rules", response_model=BonusRuleOut)
async def create_rule(
    payload: BonusRuleCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
):
    del user
    reward = await db.get(BonusReward, payload.reward_id)
    if reward is None:
        raise HTTPException(status_code=404, detail="Mükafat tapılmadı")
    row = BonusRule(
        reward_id=payload.reward_id,
        course_id=payload.course_id,
        name=payload.name.strip(),
        is_active=payload.is_active,
        trigger_type=payload.trigger_type.value,
        conditions_json=payload.conditions or {},
    )
    db.add(row)
    await db.commit()
    loaded = await db.scalar(
        select(BonusRule).options(selectinload(BonusRule.reward)).where(BonusRule.id == row.id)
    )
    assert loaded is not None
    return _rule_out(loaded)


@admin_router.put("/rules/{rule_id}", response_model=BonusRuleOut)
async def update_rule(
    rule_id: int,
    payload: BonusRuleUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
):
    del user
    row = await db.scalar(
        select(BonusRule).options(selectinload(BonusRule.reward)).where(BonusRule.id == rule_id)
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Qayda tapılmadı")
    data = payload.model_dump(exclude_unset=True)
    if "conditions" in data:
        data["conditions_json"] = data.pop("conditions") or {}
    if "trigger_type" in data and data["trigger_type"] is not None:
        tt = data["trigger_type"]
        data["trigger_type"] = tt.value if hasattr(tt, "value") else str(tt)
    if "reward_id" in data and data["reward_id"] is not None:
        reward = await db.get(BonusReward, int(data["reward_id"]))
        if reward is None:
            raise HTTPException(status_code=404, detail="Mükafat tapılmadı")
    if "name" in data and data["name"] is not None:
        data["name"] = str(data["name"]).strip()
    for k, v in data.items():
        setattr(row, k, v)
    await db.commit()
    loaded = await db.scalar(
        select(BonusRule).options(selectinload(BonusRule.reward)).where(BonusRule.id == rule_id)
    )
    assert loaded is not None
    return _rule_out(loaded)


@admin_router.delete("/rules/{rule_id}")
async def delete_rule(
    rule_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
):
    del user
    row = await db.get(BonusRule, rule_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Qayda tapılmadı")
    await db.delete(row)
    await db.commit()
    return {"ok": True}


@admin_router.get("/awards", response_model=list[StudentBonusAwardOut])
async def list_awards_admin(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
    student_id: int | None = None,
    limit: int = Query(default=100, ge=1, le=500),
):
    del user
    stmt = (
        select(StudentBonusAward)
        .options(selectinload(StudentBonusAward.reward))
        .order_by(StudentBonusAward.created_at.desc())
        .limit(limit)
    )
    if student_id is not None:
        stmt = stmt.where(StudentBonusAward.student_id == student_id)
    rows = (await db.scalars(stmt)).all()
    return [_award_out(r) for r in rows]


@admin_router.post("/awards", response_model=StudentBonusAwardOut)
async def manual_award(
    payload: ManualAwardCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
):
    student = await db.get(Student, payload.student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Şagird tapılmadı")
    reward = await db.get(BonusReward, payload.reward_id)
    if reward is None:
        raise HTTPException(status_code=404, detail="Mükafat tapılmadı")
    award = await award_bonus(
        db,
        student_id=student.id,
        reward=reward,
        source=BonusAwardSource.MANUAL.value,
        awarded_by_id=user.id,
        note=payload.note,
        exam_id=payload.exam_id,
    )
    if award is None:
        raise HTTPException(status_code=400, detail="Mükafat verilə bilmədi (stok və ya təkrar)")
    await db.commit()
    loaded = await db.scalar(
        select(StudentBonusAward)
        .options(selectinload(StudentBonusAward.reward))
        .where(StudentBonusAward.id == award.id)
    )
    assert loaded is not None
    return _award_out(loaded)


@admin_router.patch("/awards/{award_id}", response_model=StudentBonusAwardOut)
async def update_award_status(
    award_id: int,
    payload: AwardStatusUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
):
    del user
    row = await db.scalar(
        select(StudentBonusAward)
        .options(selectinload(StudentBonusAward.reward))
        .where(StudentBonusAward.id == award_id)
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Mükafat tapılmadı")
    row.status = payload.status.value
    if payload.status in (BonusAwardStatus.CLAIMED, BonusAwardStatus.DELIVERED) and row.claimed_at is None:
        row.claimed_at = datetime.utcnow()
    await db.commit()
    await db.refresh(row)
    return _award_out(row)


@student_router.get("", response_model=list[StudentBonusAwardOut])
async def my_bonuses(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.role != UserRole.STUDENT or not user.linked_student_id:
        raise HTTPException(status_code=403, detail="Yalnız şagird")
    rows = await list_student_awards(db, int(user.linked_student_id))
    return [_award_out(r) for r in rows]


@student_router.post("/{award_id}/claim", response_model=StudentBonusAwardOut)
async def claim_bonus(
    award_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.role != UserRole.STUDENT or not user.linked_student_id:
        raise HTTPException(status_code=403, detail="Yalnız şagird")
    row = await db.scalar(
        select(StudentBonusAward)
        .options(selectinload(StudentBonusAward.reward))
        .where(
            StudentBonusAward.id == award_id,
            StudentBonusAward.student_id == int(user.linked_student_id),
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Mükafat tapılmadı")
    if row.status == BonusAwardStatus.REVOKED.value:
        raise HTTPException(status_code=400, detail="Mükafat ləğv edilib")
    if row.status == BonusAwardStatus.AWARDED.value:
        row.status = BonusAwardStatus.CLAIMED.value
        row.claimed_at = datetime.utcnow()
        await db.commit()
        await db.refresh(row)
    return _award_out(row)
