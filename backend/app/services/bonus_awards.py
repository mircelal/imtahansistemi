"""Hibrid bonus — manual və avtomatik mükafat vermə."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.entities import (
    BonusAwardSource,
    BonusAwardStatus,
    BonusReward,
    BonusRule,
    BonusTriggerType,
    Exam,
    ResultStatus,
    ScanResult,
    ScanSession,
    StudentBonusAward,
    StudentNotification,
    User,
)
from app.services.student_helpers import percent_for_result


async def count_active_awards(db: AsyncSession, reward_id: int) -> int:
    n = await db.scalar(
        select(func.count())
        .select_from(StudentBonusAward)
        .where(
            StudentBonusAward.reward_id == reward_id,
            StudentBonusAward.status != BonusAwardStatus.REVOKED.value,
        )
    )
    return int(n or 0)


async def _stock_available(db: AsyncSession, reward: BonusReward) -> bool:
    if reward.stock_limit is None:
        return True
    return await count_active_awards(db, reward.id) < int(reward.stock_limit)


async def _already_awarded(
    db: AsyncSession,
    *,
    student_id: int,
    reward_id: int,
    rule_id: int | None,
    exam_id: int | None,
) -> bool:
    stmt = select(StudentBonusAward.id).where(
        StudentBonusAward.student_id == student_id,
        StudentBonusAward.reward_id == reward_id,
        StudentBonusAward.status != BonusAwardStatus.REVOKED.value,
    )
    if rule_id is not None:
        stmt = stmt.where(StudentBonusAward.rule_id == rule_id)
    if exam_id is not None:
        stmt = stmt.where(StudentBonusAward.exam_id == exam_id)
    return (await db.scalar(stmt.limit(1))) is not None


async def _notify_award(db: AsyncSession, student_id: int, reward: BonusReward, award_id: int) -> None:
    user_id = await db.scalar(select(User.id).where(User.linked_student_id == student_id))
    if user_id is None:
        return
    db.add(
        StudentNotification(
            user_id=int(user_id),
            kind="bonus",
            title="Yeni mükafat",
            body=f"«{reward.title}» mükafatı sizə verildi.",
            data={"award_id": award_id, "reward_id": reward.id, "reward_type": reward.reward_type},
            dedupe_key=f"bonus:{award_id}",
        )
    )


async def award_bonus(
    db: AsyncSession,
    *,
    student_id: int,
    reward: BonusReward,
    source: str,
    awarded_by_id: int | None = None,
    rule_id: int | None = None,
    note: str | None = None,
    exam_id: int | None = None,
    fulfillment: dict | None = None,
) -> StudentBonusAward | None:
    if not reward.is_active:
        return None
    if not await _stock_available(db, reward):
        return None
    if await _already_awarded(
        db,
        student_id=student_id,
        reward_id=reward.id,
        rule_id=rule_id,
        exam_id=exam_id if source == BonusAwardSource.AUTOMATIC.value else None,
    ):
        return None

    award = StudentBonusAward(
        student_id=student_id,
        reward_id=reward.id,
        rule_id=rule_id,
        source=source,
        status=BonusAwardStatus.AWARDED.value,
        awarded_by_id=awarded_by_id,
        note=note,
        fulfillment_json=fulfillment or dict(reward.payload_json or {}),
        exam_id=exam_id,
    )
    db.add(award)
    await db.flush()
    await _notify_award(db, student_id, reward, award.id)
    return award


def _match_exam_score(conditions: dict, *, percent: float | None, exam_id: int | None) -> bool:
    if percent is None:
        return False
    min_percent = conditions.get("min_percent")
    if min_percent is not None and percent < float(min_percent):
        return False
    max_percent = conditions.get("max_percent")
    if max_percent is not None and percent > float(max_percent):
        return False
    req_exam = conditions.get("exam_id")
    if req_exam is not None and exam_id is not None and int(req_exam) != int(exam_id):
        return False
    return True


def _match_subject_score(conditions: dict, *, breakdown: dict | None) -> bool:
    code = str(conditions.get("subject_code") or "").strip()
    if not code or not isinstance(breakdown, dict):
        return False
    raw = breakdown.get("by_subject_raw") or {}
    if not isinstance(raw, dict):
        return False
    row = raw.get(code)
    if not isinstance(row, dict):
        return False
    earned = float(row.get("earned") or 0)
    mx = float(row.get("max") or 0)
    if mx <= 0:
        return False
    percent = 100.0 * earned / mx
    min_percent = conditions.get("min_percent")
    if min_percent is not None and percent < float(min_percent):
        return False
    return True


def _match_performance_band(conditions: dict, *, average_percent: float | None) -> bool:
    band = conditions.get("band")
    if not band or average_percent is None:
        return False
    if average_percent >= 85:
        current = "excellent"
    elif average_percent >= 70:
        current = "good"
    elif average_percent >= 50:
        current = "developing"
    else:
        current = "needs_support"
    return str(band) == current


async def evaluate_automatic_bonuses(
    db: AsyncSession,
    *,
    student_id: int,
    exam: Exam,
    percent: float | None,
    breakdown: dict | None = None,
) -> list[StudentBonusAward]:
    """Nəticədən sonra aktiv qaydaları yoxla (skan və ya onlayn)."""
    breakdown = breakdown if isinstance(breakdown, dict) else {}

    rules = (
        await db.scalars(
            select(BonusRule)
            .options(selectinload(BonusRule.reward))
            .where(BonusRule.is_active.is_(True))
        )
    ).all()

    attempt_count = await db.scalar(
        select(func.count())
        .select_from(ScanResult)
        .join(ScanSession, ScanResult.session_id == ScanSession.id)
        .where(ScanResult.student_id == student_id)
        .where(ScanResult.status != ResultStatus.ERROR)
    )
    attempt_count = int(attempt_count or 0)

    score_rows = (
        await db.scalars(
            select(ScanResult)
            .where(ScanResult.student_id == student_id)
            .where(ScanResult.status != ResultStatus.ERROR)
            .where(ScanResult.score.isnot(None))
            .where(ScanResult.max_score.isnot(None))
        )
    ).all()
    percents = [p for r in score_rows if (p := percent_for_result(r)) is not None]
    if percent is not None:
        percents = [*percents, percent]
    avg = (sum(percents) / len(percents)) if percents else None

    awarded: list[StudentBonusAward] = []
    for rule in rules:
        reward = rule.reward
        if reward is None or not reward.is_active:
            continue
        if rule.course_id is not None and exam.course_id is not None and rule.course_id != exam.course_id:
            continue
        if rule.course_id is not None and exam.course_id is None:
            continue

        cond = dict(rule.conditions_json or {})
        trigger = rule.trigger_type
        matched = False
        if trigger == BonusTriggerType.EXAM_SCORE.value:
            matched = _match_exam_score(cond, percent=percent, exam_id=exam.id)
        elif trigger == BonusTriggerType.SUBJECT_SCORE.value:
            matched = _match_subject_score(cond, breakdown=breakdown)
        elif trigger == BonusTriggerType.ATTEMPT_COUNT.value:
            min_attempts = int(cond.get("min_attempts") or 0)
            matched = attempt_count >= min_attempts
        elif trigger == BonusTriggerType.PERFORMANCE_BAND.value:
            matched = _match_performance_band(cond, average_percent=avg)

        if not matched:
            continue
        row = await award_bonus(
            db,
            student_id=student_id,
            reward=reward,
            source=BonusAwardSource.AUTOMATIC.value,
            rule_id=rule.id,
            exam_id=exam.id,
            note=f"Avtomatik: {rule.name}",
        )
        if row is not None:
            awarded.append(row)
    return awarded


async def evaluate_automatic_bonuses_for_scan(
    db: AsyncSession,
    *,
    student_id: int,
    exam: Exam,
    scan_result: ScanResult,
) -> list[StudentBonusAward]:
    if scan_result.status == ResultStatus.ERROR:
        return []
    return await evaluate_automatic_bonuses(
        db,
        student_id=student_id,
        exam=exam,
        percent=percent_for_result(scan_result),
        breakdown=scan_result.score_breakdown if isinstance(scan_result.score_breakdown, dict) else {},
    )


async def list_student_awards(db: AsyncSession, student_id: int) -> list[StudentBonusAward]:
    return list(
        (
            await db.scalars(
                select(StudentBonusAward)
                .options(selectinload(StudentBonusAward.reward))
                .where(StudentBonusAward.student_id == student_id)
                .where(StudentBonusAward.status != BonusAwardStatus.REVOKED.value)
                .order_by(StudentBonusAward.created_at.desc())
            )
        ).all()
    )
