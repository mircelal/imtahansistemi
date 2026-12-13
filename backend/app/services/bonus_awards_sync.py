"""Sync session variant — Celery/scan worker üçün avtomatik bonus."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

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


def _stock_ok(db: Session, reward: BonusReward) -> bool:
    if reward.stock_limit is None:
        return True
    n = db.scalar(
        select(func.count())
        .select_from(StudentBonusAward)
        .where(
            StudentBonusAward.reward_id == reward.id,
            StudentBonusAward.status != BonusAwardStatus.REVOKED.value,
        )
    )
    return int(n or 0) < int(reward.stock_limit)


def _already(db: Session, *, student_id: int, reward_id: int, rule_id: int, exam_id: int) -> bool:
    return (
        db.scalar(
            select(StudentBonusAward.id)
            .where(
                StudentBonusAward.student_id == student_id,
                StudentBonusAward.reward_id == reward_id,
                StudentBonusAward.rule_id == rule_id,
                StudentBonusAward.exam_id == exam_id,
                StudentBonusAward.status != BonusAwardStatus.REVOKED.value,
            )
            .limit(1)
        )
        is not None
    )


def evaluate_automatic_bonuses_sync(db: Session, *, student_id: int, exam: Exam, scan_result: ScanResult) -> int:
    if scan_result.status == ResultStatus.ERROR:
        return 0
    percent = percent_for_result(scan_result)
    breakdown = scan_result.score_breakdown if isinstance(scan_result.score_breakdown, dict) else {}

    rules = (
        db.scalars(
            select(BonusRule).options(selectinload(BonusRule.reward)).where(BonusRule.is_active.is_(True))
        )
    ).all()

    attempt_count = int(
        db.scalar(
            select(func.count())
            .select_from(ScanResult)
            .join(ScanSession, ScanResult.session_id == ScanSession.id)
            .where(ScanResult.student_id == student_id)
            .where(ScanResult.status != ResultStatus.ERROR)
        )
        or 0
    )
    score_rows = (
        db.scalars(
            select(ScanResult)
            .where(ScanResult.student_id == student_id)
            .where(ScanResult.status != ResultStatus.ERROR)
            .where(ScanResult.score.isnot(None))
        )
    ).all()
    percents = [p for r in score_rows if (p := percent_for_result(r)) is not None]
    avg = (sum(percents) / len(percents)) if percents else None

    awarded = 0
    for rule in rules:
        reward = rule.reward
        if reward is None or not reward.is_active:
            continue
        if rule.course_id is not None and (exam.course_id is None or rule.course_id != exam.course_id):
            continue
        cond = dict(rule.conditions_json or {})
        matched = False
        if rule.trigger_type == BonusTriggerType.EXAM_SCORE.value:
            if percent is not None:
                min_p = cond.get("min_percent")
                matched = min_p is None or percent >= float(min_p)
                req_exam = cond.get("exam_id")
                if matched and req_exam is not None and int(req_exam) != exam.id:
                    matched = False
        elif rule.trigger_type == BonusTriggerType.SUBJECT_SCORE.value:
            code = str(cond.get("subject_code") or "").strip()
            raw = (breakdown.get("by_subject_raw") or {}) if isinstance(breakdown, dict) else {}
            row = raw.get(code) if isinstance(raw, dict) else None
            if isinstance(row, dict):
                mx = float(row.get("max") or 0)
                if mx > 0:
                    pct = 100.0 * float(row.get("earned") or 0) / mx
                    min_p = cond.get("min_percent")
                    matched = min_p is None or pct >= float(min_p)
        elif rule.trigger_type == BonusTriggerType.ATTEMPT_COUNT.value:
            matched = attempt_count >= int(cond.get("min_attempts") or 0)
        elif rule.trigger_type == BonusTriggerType.PERFORMANCE_BAND.value:
            if avg is not None:
                band = "excellent" if avg >= 85 else "good" if avg >= 70 else "developing" if avg >= 50 else "needs_support"
                matched = str(cond.get("band") or "") == band

        if not matched or not _stock_ok(db, reward):
            continue
        if _already(db, student_id=student_id, reward_id=reward.id, rule_id=rule.id, exam_id=exam.id):
            continue
        award = StudentBonusAward(
            student_id=student_id,
            reward_id=reward.id,
            rule_id=rule.id,
            source=BonusAwardSource.AUTOMATIC.value,
            status=BonusAwardStatus.AWARDED.value,
            note=f"Avtomatik: {rule.name}",
            fulfillment_json=dict(reward.payload_json or {}),
            exam_id=exam.id,
        )
        db.add(award)
        db.flush()
        user_id = db.scalar(select(User.id).where(User.linked_student_id == student_id))
        if user_id is not None:
            db.add(
                StudentNotification(
                    user_id=int(user_id),
                    kind="bonus",
                    title="Yeni mükafat",
                    body=f"«{reward.title}» mükafatı sizə verildi.",
                    data={"award_id": award.id, "reward_id": reward.id},
                    dedupe_key=f"bonus:{award.id}",
                )
            )
        awarded += 1
    return awarded
