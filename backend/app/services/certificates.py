"""Sertifikat proqramları: nəticələrə görə avtomatik vermə / yeniləmə / ləğv.

Proqram sistem (course_id NULL — bütün iştirakçılar) və ya kurs üzrədir (kursun imtahanları
və kursun öz şagirdləri). Mövqe eyni imtahanı yazan proqram əhatəsindəki iştirakçılar arasında
hesablanır (bərabər faizə eyni yer). Mövqeyə əsaslanan qaydalar imtahanın son nəticəsindən
SETTLE_HOURS keçəndən sonra tətbiq olunur ki, skan davam edərkən sertifikat gəlib-getməsin.
Admin / kurs heyəti əl ilə ləğv etdiyi sertifikat avtomatik bərpa olunmur.
"""

from __future__ import annotations

import asyncio
import logging
import math
import secrets
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.student_course import ticket_links
from app.models.entities import (
    Certificate,
    CertificateProgram,
    Exam,
    ExamAttempt,
    ExamAttemptStatus,
    ResultStatus,
    ScanResult,
    ScanSession,
    Student,
    StudentNotification,
    SystemSetting,
    User,
)

logger = logging.getLogger(__name__)

KEY_AUTO_SINCE = "certificate_auto_since"
CODE_PREFIX = "BIM"
STATUS_ACTIVE = "active"
STATUS_REVOKED = "revoked"
AUTO_REVOKE_REASON = "Tələb artıq ödənmir"
SYNC_INTERVAL_S = 300
SETTLE_HOURS = 24
_LOCK_KEY = 66_120_261
RULE_TYPES = ("percent", "top_percent", "top_n", "medals", "participation", "manual")
RANK_RULES = frozenset({"top_percent", "top_n", "medals"})
FIELD_KEYS = ("student_name", "grade", "exam", "score", "percent", "rank", "date", "code", "qr")
TIERS = {1: "gold", 2: "silver", 3: "bronze"}

_sync_lock = asyncio.Lock()


@dataclass
class _Best:
    student_id: int
    exam: Exam
    score: float
    max_score: float
    percent: float
    source: str
    at: datetime


@dataclass
class Placed:
    best: _Best
    rank: int
    participants: int


def normalize_fields(raw: object) -> list[str]:
    seen = {str(k) for k in raw} if isinstance(raw, (list, tuple, set)) else set()
    return [k for k in FIELD_KEYS if k in seen]


def qualifies(rule_type: str, rule_value: float | None, p: Placed) -> tuple[bool, str | None]:
    v = float(rule_value or 0)
    if rule_type == "percent":
        return p.best.percent >= v, None
    if rule_type == "top_percent":
        return p.rank <= max(1, math.ceil(p.participants * v / 100.0)), None
    if rule_type == "top_n":
        return p.rank <= max(1, int(v)), None
    if rule_type == "medals":
        return p.rank <= 3, TIERS.get(p.rank)
    if rule_type == "participation":
        return True, None
    return False, None


def place(results: list[_Best]) -> list[Placed]:
    """Bərabər faizə eyni yer (1, 2, 2, 4 …)."""
    ordered = sorted(results, key=lambda b: -b.percent)
    n = len(ordered)
    out: list[Placed] = []
    for i, b in enumerate(ordered):
        rank = out[-1].rank if i and b.percent == ordered[i - 1].percent else i + 1
        out.append(Placed(b, rank, n))
    return out


def plan_action(cert: Certificate | None, ok: bool) -> str | None:
    """create | update | reactivate | revoke | None. Əl ilə verilən/ləğv edilən toxunulmaz qalır."""
    if cert is None:
        return "create" if ok else None
    if not cert.is_auto:
        return None
    if ok:
        if cert.status == STATUS_ACTIVE:
            return "update"
        return "reactivate" if cert.revoked_by_id is None else None
    return "revoke" if cert.status == STATUS_ACTIVE else None


async def set_setting(db: AsyncSession, key: str, value: str | None) -> None:
    row = await db.get(SystemSetting, key)
    if value is None:
        if row is not None:
            await db.delete(row)
    elif row is None:
        db.add(SystemSetting(key=key, value=value))
    else:
        row.value = value


async def get_auto_since(db: AsyncSession) -> datetime:
    """Avtomatik vermə yalnız bu andan sonra yoxlanan nəticələrə aiddir (köhnələrə əl ilə)."""
    row = await db.get(SystemSetting, KEY_AUTO_SINCE)
    if row is not None:
        try:
            return datetime.fromisoformat(row.value)
        except ValueError:
            pass
    now = datetime.utcnow()
    await set_setting(db, KEY_AUTO_SINCE, now.isoformat())
    return now


def _keep_best(best: dict[tuple[int, int], _Best], cand: _Best) -> None:
    key = (cand.student_id, cand.exam.id)
    cur = best.get(key)
    if cur is None or cand.percent > cur.percent:
        best[key] = cand


async def best_results(
    db: AsyncSession, *, exam_id: int | None = None, since: datetime | None = None
) -> dict[tuple[int, int], _Best]:
    """(şagird, imtahan) → ən yaxşı dərc olunmuş nəticə (kağız skan + online)."""
    from app.services.essay_grading import essay_results_released_db
    from app.services.online_exam import results_policy_allows

    best: dict[tuple[int, int], _Best] = {}
    released: dict[int, bool] = {}

    async def _released(ex: Exam) -> bool:
        if ex.id not in released:
            released[ex.id] = await essay_results_released_db(db, ex)
        return released[ex.id]

    stmt = (
        select(ScanResult, Exam)
        .join(ScanSession, ScanResult.session_id == ScanSession.id)
        .join(Exam, ScanSession.exam_id == Exam.id)
        .where(
            ScanResult.student_id.isnot(None),
            ScanResult.status != ResultStatus.ERROR,
            ScanResult.score.isnot(None),
            ScanResult.max_score > 0,
        )
    )
    if exam_id is not None:
        stmt = stmt.where(Exam.id == exam_id)
    if since is not None:
        stmt = stmt.where(ScanResult.processed_at >= since)
    for r, ex in (await db.execute(stmt)).all():
        if not await _released(ex):
            continue
        pct = round(100.0 * float(r.score) / float(r.max_score), 2)
        _keep_best(best, _Best(int(r.student_id), ex, float(r.score), float(r.max_score), pct, "scan", r.processed_at))

    stmt_o = (
        select(ExamAttempt, Exam, User.linked_student_id)
        .join(Exam, ExamAttempt.exam_id == Exam.id)
        .join(User, ExamAttempt.user_id == User.id)
        .where(
            ExamAttempt.status.in_([ExamAttemptStatus.SUBMITTED, ExamAttemptStatus.AUTO_SUBMITTED]),
            ExamAttempt.score.isnot(None),
            ExamAttempt.max_score > 0,
        )
    )
    if exam_id is not None:
        stmt_o = stmt_o.where(Exam.id == exam_id)
    if since is not None:
        stmt_o = stmt_o.where(ExamAttempt.submitted_at >= since)
    now = datetime.utcnow()
    for a, ex, linked in (await db.execute(stmt_o)).all():
        sid = a.student_id or linked
        if sid is None or not await _released(ex) or not results_policy_allows(ex, a, now):
            continue
        pct = round(100.0 * float(a.score) / float(a.max_score), 2)
        at = a.submitted_at or a.started_at
        _keep_best(best, _Best(int(sid), ex, float(a.score), float(a.max_score), pct, "online", at))
    return best


async def _student_courses(db: AsyncSession, ids: set[int]) -> set[tuple[int, int, int]]:
    """(şagird, imtahan, kurs) — təsdiqlənmiş biletlər üzrə."""
    from app.models.entities import ExamTicket, TicketOrder

    if not ids:
        return set()
    rows = await db.execute(
        ticket_links(TicketOrder.student_id, ExamTicket.exam_id, ExamTicket.course_id).where(
            TicketOrder.student_id.in_(ids), ExamTicket.exam_id.is_not(None)
        )
    )
    return {(int(s), int(e), int(c)) for s, e, c in rows.all()}


def in_scope(program: CertificateProgram, b: _Best, student_course: set[tuple[int, int, int]]) -> bool:
    if program.course_id is None:
        return True
    return b.exam.course_id == program.course_id or (b.student_id, b.exam.id, program.course_id) in student_course


def placed_by_exam(
    program: CertificateProgram, best: dict[tuple[int, int], _Best], student_course: set[tuple[int, int, int]]
) -> dict[int, list[Placed]]:
    groups: dict[int, list[_Best]] = defaultdict(list)
    for b in best.values():
        if in_scope(program, b, student_course):
            groups[b.exam.id].append(b)
    return {eid: place(rows) for eid, rows in groups.items()}


async def _notify(db: AsyncSession, cert: Certificate, program_name: str) -> None:
    user_ids = (await db.scalars(select(User.id).where(User.linked_student_id == cert.student_id))).all()
    for uid in user_ids:
        db.add(
            StudentNotification(
                user_id=int(uid),
                kind="certificate",
                title="Yeni sertifikat",
                body=f"«{cert.exam_title}» imtahanı üzrə «{program_name}» sizə verildi.",
                data={"certificate_id": cert.id},
                dedupe_key=f"certificate:{cert.id}",
            )
        )


async def create_certificate(
    db: AsyncSession,
    *,
    program: CertificateProgram,
    student: Student,
    exam: Exam,
    placed: Placed | None,
    tier: str | None,
    is_auto: bool,
    issued_by_id: int | None = None,
) -> Certificate:
    token = secrets.token_urlsafe(24)
    b = placed.best if placed else None
    cert = Certificate(
        code=f"TMP-{token[:24]}",
        verify_token=token,
        program_id=program.id,
        course_id=program.course_id,
        student_id=student.id,
        exam_id=exam.id,
        rank=placed.rank if placed else None,
        participants=placed.participants if placed else None,
        tier=tier,
        source=b.source if b else "manual",
        student_name=student.full_name,
        grade_level=exam.grade_level if exam.grade_level is not None else student.grade_level,
        exam_title=exam.title,
        score=b.score if b else None,
        max_score=b.max_score if b else None,
        percent=b.percent if b else None,
        is_auto=is_auto,
        status=STATUS_ACTIVE,
        issued_by_id=issued_by_id,
        issued_at=datetime.utcnow(),
    )
    db.add(cert)
    await db.flush()
    cert.code = f"{CODE_PREFIX}-{cert.issued_at.year}-{cert.id:05d}"
    await _notify(db, cert, program.name)
    return cert


def _apply_numbers(cert: Certificate, p: Placed, tier: str | None) -> bool:
    new = (p.best.score, p.best.max_score, p.best.percent, p.rank, p.participants, tier)
    old = (cert.score, cert.max_score, cert.percent, cert.rank, cert.participants, cert.tier)
    if new == old:
        return False
    cert.score, cert.max_score, cert.percent, cert.rank, cert.participants, cert.tier = new
    cert.source = p.best.source
    return True


async def _sync_program(
    db: AsyncSession,
    program: CertificateProgram,
    best: dict[tuple[int, int], _Best],
    student_course: set[tuple[int, int, int]],
    stats: dict[str, int],
) -> None:
    existing = {
        (c.student_id, c.exam_id): c
        for c in (await db.scalars(select(Certificate).where(Certificate.program_id == program.id))).all()
    }
    settle_before = datetime.utcnow() - timedelta(hours=SETTLE_HOURS)
    for exam_id, rows in placed_by_exam(program, best, student_course).items():
        if program.rule_type in RANK_RULES and max(p.best.at for p in rows) > settle_before:
            continue
        for p in rows:
            ok, tier = qualifies(program.rule_type, program.rule_value, p)
            cert = existing.get((p.best.student_id, exam_id))
            action = plan_action(cert, ok)
            if action == "create":
                student = await db.get(Student, p.best.student_id)
                if student is None:
                    continue
                await create_certificate(
                    db, program=program, student=student, exam=p.best.exam, placed=p, tier=tier, is_auto=True
                )
                stats["created"] += 1
            elif action == "update":
                stats["updated"] += int(_apply_numbers(cert, p, tier))
            elif action == "reactivate":
                _apply_numbers(cert, p, tier)
                cert.status, cert.revoked_at, cert.revoked_reason = STATUS_ACTIVE, None, None
                stats["updated"] += 1
            elif action == "revoke":
                cert.status = STATUS_REVOKED
                cert.revoked_at = datetime.utcnow()
                cert.revoked_reason = AUTO_REVOKE_REASON
                cert.revoked_by_id = None
                stats["revoked"] += 1


async def sync_certificates(db: AsyncSession, *, program_id: int | None = None) -> dict[str, int]:
    """Aktiv avtomatik proqramlar üzrə sertifikatları verir / yeniləyir / ləğv edir və commit edir."""
    async with _sync_lock:
        if db.bind.dialect.name == "postgresql":
            if not await db.scalar(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": _LOCK_KEY}):
                return {"created": 0, "updated": 0, "revoked": 0}
        stmt = select(CertificateProgram).where(
            CertificateProgram.is_active.is_(True), CertificateProgram.rule_type != "manual"
        )
        if program_id is not None:
            stmt = stmt.where(CertificateProgram.id == program_id)
        programs = list((await db.scalars(stmt)).all())
        stats = {"created": 0, "updated": 0, "revoked": 0}
        if not programs:
            await db.commit()
            return stats
        best = await best_results(db, since=await get_auto_since(db))
        student_course = await _student_courses(db, {k[0] for k in best})
        try:
            for program in programs:
                await _sync_program(db, program, best, student_course, stats)
            await db.commit()
        except IntegrityError:
            await db.rollback()
            logger.info("certificate sync: paralel proseslə toqquşma, növbəti dövrə saxlanıldı")
            return {"created": 0, "updated": 0, "revoked": 0}
        return stats


async def run_certificate_loop() -> None:
    from app.database import AsyncSessionLocal

    while True:
        try:
            async with AsyncSessionLocal() as db:
                stats = await sync_certificates(db)
                if any(stats.values()):
                    logger.info("certificate sync: %s", stats)
        except Exception:  # noqa: BLE001
            logger.exception("certificate sync alınmadı")
        await asyncio.sleep(SYNC_INTERVAL_S)
