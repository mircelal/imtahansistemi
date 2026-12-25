"""Online imtahan: giriş hüququ, vaxt pəncərəsi, avtomatik qiymətləndirmə, proktorinq, qaydalar."""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.entities import (
    AnswerKey,
    BankQuestion,
    Exam,
    ExamAttempt,
    ExamAttemptStatus,
    ExamDeliveryMode,
    ExamTicket,
    OnlineEnrollmentStatus,
    OnlineEssayGrade,
    OnlineExamEnrollment,
    Question,
    QuestionType,
    TicketOrder,
    TicketOrderStatus,
    User,
)
from app.services.scan_scoring import (
    _question_subject,
    _subjects_meta,
    apply_weighted_linear,
    blok_pick_for_student,
    blok_subjects_meta,
    classify_question_bucket,
    exam_is_blok,
)
from app.services.exam_score_rules.common import (
    dy_partial_questions,
    multi_select_letters,
    multi_select_questions,
)


def is_online_exam(exam: Exam) -> bool:
    mode = (exam.delivery_mode or "").strip().lower()
    return mode in (ExamDeliveryMode.ONLINE.value, ExamDeliveryMode.HYBRID.value)


def exam_is_free(exam: Exam, ticket_min_price: float | None = None) -> bool:
    if float(exam.list_price_amount or 0) > 0:
        return False
    if ticket_min_price is not None and ticket_min_price > 0:
        return False
    return True


def exam_start_notify_phase(scheduled_at: datetime, now: datetime | None = None) -> str | None:
    """soon (~15 dəq əvvəl) | starting (başlama anı) | None."""
    now = now or datetime.utcnow()
    sched = scheduled_at
    if getattr(sched, "tzinfo", None) is not None:
        sched = sched.replace(tzinfo=None)
    soon_lo = now + timedelta(minutes=14)
    soon_hi = now + timedelta(minutes=16)
    start_lo = now - timedelta(seconds=90)
    start_hi = now + timedelta(seconds=30)
    if soon_lo <= sched <= soon_hi:
        return "soon"
    if start_lo <= sched <= start_hi:
        return "starting"
    return None


def _timing_mode(exam: Exam) -> str:
    mode = (getattr(exam, "timing_mode", None) or "sync").strip().lower()
    return mode if mode in ("sync", "flexible") else "sync"


def compute_deadline(exam: Exam, started_at: datetime | None = None) -> datetime:
    """sync: hamı scheduled_at-dan; flexible: şagirdin started_at-ından.
    deadline = min(anchor + duration, ends_at).
    """
    mode = _timing_mode(exam)
    if mode == "flexible":
        start = started_at or exam.scheduled_at or datetime.utcnow()
    else:
        start = exam.scheduled_at or started_at or datetime.utcnow()
    ends = exam.ends_at
    dur = exam.duration_minutes
    if dur is None or dur <= 0:
        if ends is None:
            return start + timedelta(hours=3)
        return ends
    by_duration = start + timedelta(minutes=int(dur))
    if ends is None:
        return by_duration
    return min(by_duration, ends)


def window_phase(exam: Exam, now: datetime | None = None) -> str:
    """before | open | after"""
    from app.services.datetime_utils import utc_now_naive

    now = now or utc_now_naive()
    if exam.scheduled_at and now < exam.scheduled_at:
        return "before"
    # Window close: for sync use sync deadline; for flexible use ends_at (or sync deadline if no ends)
    mode = _timing_mode(exam)
    if mode == "flexible":
        if exam.ends_at and now > exam.ends_at:
            return "after"
        # Vaxtsız / yalnız cutoff: scheduled_at yoxdursa açıqdır
        return "open"
    deadline = compute_deadline(exam)
    if now > deadline:
        return "after"
    return "open"

def results_policy(exam: Exam) -> str:
    pol = (getattr(exam, "results_policy", None) or "immediate").strip().lower()
    return pol if pol in ("immediate", "after_close", "manual") else "immediate"


def results_policy_allows(exam: Exam, attempt: ExamAttempt | None = None, now: datetime | None = None) -> bool:
    """results_policy qapısı (essay göndərməsi ayrıca yoxlanılır)."""
    now = now or datetime.utcnow()
    pol = results_policy(exam)
    if pol == "immediate":
        return True
    if pol == "after_close":
        if exam.ends_at and now > exam.ends_at:
            return True
        sync_deadline = compute_deadline(exam, started_at=exam.scheduled_at)
        return now > sync_deadline
    return getattr(exam, "results_published_at", None) is not None


def results_visible(exam: Exam, attempt: ExamAttempt | None = None, now: datetime | None = None) -> bool:
    """Şagird nəticəni görə bilərmi?"""
    from app.services.essay_grading import essay_results_released

    if not essay_results_released(exam):
        return False
    return results_policy_allows(exam, attempt, now)


async def results_visible_db(
    db,
    exam: Exam,
    attempt: ExamAttempt | None = None,
    now: datetime | None = None,
) -> bool:
    from app.services.essay_grading import essay_results_released_db

    if not await essay_results_released_db(db, exam):
        return False
    return results_policy_allows(exam, attempt, now)


def attempts_summary(exam: Exam, attempts: list[ExamAttempt]) -> tuple[int, int, bool]:
    """(used, left, can_start_new). used = bütün cəhdlər sayı; in_progress da sayılır."""
    used = len(attempts)
    max_a = max(1, int(getattr(exam, "max_attempts", None) or 1))
    left = max(0, max_a - used)
    has_open = any(a.status == ExamAttemptStatus.IN_PROGRESS for a in attempts)
    can_start_new = left > 0 and not has_open
    return used, left, can_start_new


def navigation_mode(exam: Exam) -> str:
    mode = (getattr(exam, "navigation_mode", None) or "free").strip().lower()
    return mode if mode in ("free", "no_back") else "free"


async def _ticket_min_price(db: AsyncSession, exam_id: int) -> float | None:
    rows = (
        await db.scalars(
            select(ExamTicket).where(ExamTicket.exam_id == exam_id, ExamTicket.is_active.is_(True))
        )
    ).all()
    if not rows:
        return None
    return min(float(t.price_amount or 0) for t in rows)


async def has_confirmed_ticket(db: AsyncSession, exam: Exam, user: User) -> bool:
    ticket_ids = (
        await db.scalars(select(ExamTicket.id).where(ExamTicket.exam_id == exam.id))
    ).all()
    if not ticket_ids:
        return False
    q = select(TicketOrder.id).where(
        TicketOrder.ticket_id.in_(list(ticket_ids)),
        TicketOrder.status == TicketOrderStatus.CONFIRMED,
    )
    clauses = [TicketOrder.buyer_email == user.email]
    if user.linked_student_id is not None:
        clauses.append(TicketOrder.student_id == user.linked_student_id)
    from sqlalchemy import or_

    row = await db.scalar(q.where(or_(*clauses)).limit(1))
    return row is not None


async def has_confirmed_enrollment(db: AsyncSession, exam_id: int, user_id: int) -> bool:
    row = await db.scalar(
        select(OnlineExamEnrollment.id).where(
            OnlineExamEnrollment.exam_id == exam_id,
            OnlineExamEnrollment.user_id == user_id,
            OnlineExamEnrollment.status == OnlineEnrollmentStatus.CONFIRMED,
        )
    )
    return row is not None


async def ensure_entitled(db: AsyncSession, exam: Exam, user: User) -> None:
    if not is_online_exam(exam):
        raise PermissionError("Bu imtahan onlayn deyil")
    if not exam.is_active:
        raise PermissionError("İmtahan aktiv deyil")
    if user.linked_student_id is None:
        raise PermissionError("Şagird profili bağlı deyil")

    # Pulsuz da olsa qeydiyyat (enrollment) tələb olunur — geri sayım və bildiriş üçün
    if await has_confirmed_enrollment(db, exam.id, user.id):
        return
    if await has_confirmed_ticket(db, exam, user):
        return
    tmin = await _ticket_min_price(db, exam.id)
    if exam_is_free(exam, tmin):
        raise PermissionError("Əvvəlcə qeydiyyatdan keçin")
    raise PermissionError("Ödəniş və ya qeydiyyat tələb olunur")


async def ensure_free_enrollment(db: AsyncSession, exam: Exam, user: User) -> OnlineExamEnrollment | None:
    """Ödənişsiz online imtahan üçün avtomatik confirmed enrollment."""
    tmin = await _ticket_min_price(db, exam.id)
    if not exam_is_free(exam, tmin):
        return None
    existing = await db.scalar(
        select(OnlineExamEnrollment).where(
            OnlineExamEnrollment.exam_id == exam.id,
            OnlineExamEnrollment.user_id == user.id,
        )
    )
    now = datetime.utcnow()
    if existing:
        if existing.status != OnlineEnrollmentStatus.CONFIRMED:
            existing.status = OnlineEnrollmentStatus.CONFIRMED
            existing.confirmed_at = now
        return existing
    enr = OnlineExamEnrollment(
        exam_id=exam.id,
        user_id=user.id,
        student_id=user.linked_student_id,
        status=OnlineEnrollmentStatus.CONFIRMED,
        amount_cents=0,
        currency=exam.list_price_currency or "AZN",
        created_at=now,
        confirmed_at=now,
    )
    db.add(enr)
    await db.flush()
    return enr


def _normalize_answer(raw: Any) -> str:
    return str(raw or "").strip().upper()


def _parse_numeric(raw: str) -> float | None:
    s = (raw or "").strip().replace(",", ".").replace(" ", "")
    if not s:
        return None
    # simple fraction a/b
    if "/" in s and s.count("/") == 1:
        a, b = s.split("/")
        try:
            den = float(b)
            if den == 0:
                return None
            return float(a) / den
        except ValueError:
            return None
    try:
        return float(s)
    except ValueError:
        return None


def grade_grid_in(
    student: str,
    correct: str,
    *,
    accepted_answers: list | None = None,
    tolerance: float | None = None,
) -> bool:
    """grid_in: dəqiq uyğunluq, accepted_answers siyahısı və ya ədədi tolerans."""
    st = _normalize_answer(student).replace(" ", "")
    candidates = [_normalize_answer(correct).replace(" ", "")]
    if accepted_answers:
        for a in accepted_answers:
            if a is not None and str(a).strip() != "":
                candidates.append(_normalize_answer(a).replace(" ", ""))
    if not st:
        return False
    if st in candidates:
        return True
    if tolerance is not None:
        st_n = _parse_numeric(st)
        if st_n is None:
            return False
        tol = abs(float(tolerance))
        for c in candidates:
            cn = _parse_numeric(c)
            if cn is not None and abs(st_n - cn) <= tol:
                return True
    return False


def grade_mcq_answer(
    *,
    qtype: QuestionType | str,
    student: str,
    correct: str,
    points: float,
    negative_marking: bool,
    negative_ratio: float,
    accepted_answers: list | None = None,
    tolerance: float | None = None,
) -> tuple[float, str]:
    """Return (awarded, verdict) where verdict in correct|wrong|blank|pending."""
    st = _normalize_answer(student)
    cr = _normalize_answer(correct)
    qt = qtype.value if isinstance(qtype, QuestionType) else str(qtype)
    if qt == QuestionType.ESSAY.value:
        return 0.0, "pending"
    if not st:
        return 0.0, "blank"
    if qt == QuestionType.GRID_IN.value:
        ok = grade_grid_in(
            student,
            correct,
            accepted_answers=accepted_answers,
            tolerance=tolerance,
        )
    else:
        ok = st == cr
    if ok:
        return float(points), "correct"
    if negative_marking and negative_ratio > 0:
        return -float(points) * float(negative_ratio), "wrong"
    return 0.0, "wrong"


def _mcq_option_keys(q: Question) -> list[str]:
    opts = q.options
    if isinstance(opts, dict):
        choices = opts.get("choices")
        if isinstance(choices, list) and choices:
            keys: list[str] = []
            for ch in choices:
                if not isinstance(ch, dict):
                    continue
                key = str(ch.get("key") or "").strip().upper()
                if key:
                    keys.append(key)
            return keys
        letters: list[str] = []
        for k in opts.keys():
            ks = str(k)
            if ks.lower() in _SECRET_OPTION_KEYS or ks == "choices":
                continue
            if len(ks) <= 2:
                letters.append(ks.upper())
        return letters
    if isinstance(opts, list):
        return list("ABCDE"[: len(opts)])
    return []


def build_attempt_layout(
    exam: Exam,
    questions: list[Question],
    seed: int | str,
) -> tuple[list[int], dict[str, list[str]]]:
    """Determinist hovuz + qarışdırma. Returns (question_order ids, option_order)."""
    rng = random.Random(str(seed))
    pool = sorted(list(questions), key=lambda q: int(q.order_index))
    pool_size = getattr(exam, "question_pool_size", None)
    if pool_size is not None and int(pool_size) > 0 and int(pool_size) < len(pool):
        pool = rng.sample(pool, int(pool_size))
    elif getattr(exam, "shuffle_questions", False):
        rng.shuffle(pool)

    question_order = [int(q.id) for q in pool]
    option_order: dict[str, list[str]] = {}
    if getattr(exam, "shuffle_options", False):
        for q in pool:
            qt = q.qtype.value if hasattr(q.qtype, "value") else str(q.qtype)
            if qt != QuestionType.MCQ.value:
                continue
            keys = _mcq_option_keys(q)
            if len(keys) < 2:
                continue
            shuffled = list(keys)
            rng.shuffle(shuffled)
            option_order[str(q.id)] = shuffled
    return question_order, option_order


def _performance_band(percent: float | None) -> str | None:
    if percent is None:
        return None
    if percent >= 85:
        return "excellent"
    if percent >= 70:
        return "good"
    if percent >= 50:
        return "developing"
    return "needs_support"


def _subject_for_question(q: Question, exam: Exam) -> tuple[str, str]:
    """(code, name) — DİM blokları → metadata → bank fənn → Ümumi."""
    gc = exam.grading_config if isinstance(exam.grading_config, dict) else {}
    code = _question_subject(int(q.order_index or 0), gc)
    meta_names = _subjects_meta(gc)
    if code != "__default__":
        title = str((meta_names.get(code) or {}).get("title") or code)
        # subjects siyahısında title / name qarışıq ola bilər
        for s in gc.get("subjects") or []:
            if isinstance(s, dict) and str(s.get("code", "")).strip() == code:
                title = str(s.get("title") or s.get("name") or title).strip() or title
                break
        return code, title

    meta = getattr(q, "metadata_json", None)
    if isinstance(meta, dict):
        sc = str(meta.get("subject_short_code") or meta.get("subject_code") or "").strip()
        sn = str(meta.get("subject_name") or "").strip()
        if sc or sn:
            return sc or "fenn", sn or sc or "Fənn"

    bank = getattr(q, "bank_question", None)
    sub = getattr(bank, "subject_ref", None) if bank is not None else None
    if sub is not None:
        code2 = str(getattr(sub, "short_code", None) or f"subj_{sub.id}").strip()
        name2 = str(getattr(sub, "name", None) or code2).strip()
        return code2, name2
    return "__default__", "Ümumi"


def _build_online_report(
    *,
    exam: Exam,
    questions: list[Question],
    by_question: dict[str, Any],
    auto_score: float,
    essay_score: float,
    essay_pending: int,
    blok_pick: dict[str, Any] | None = None,
) -> tuple[float, float, dict[str, Any]]:
    """Şagird hesabatı: doğru/səhv/boş, fənn bölgüsü, DİM nisbi bal (varsa)."""
    gc = exam.grading_config if isinstance(exam.grading_config, dict) else {}
    subjects_meta = blok_subjects_meta(exam, _subjects_meta(gc), blok_pick)

    correct = wrong = blank = pending = graded_essay = 0
    raw_earned = 0.0
    raw_max = 0.0

    subject_acc: dict[str, dict[str, Any]] = {}

    for display_no, q in enumerate(questions, start=1):
        row = by_question.get(str(q.id)) or {}
        verdict = str(row.get("verdict") or "blank")
        awarded = float(row.get("awarded") or 0)
        pts = float(row.get("max") or q.points or 1.0)
        qtype = str(row.get("qtype") or (q.qtype.value if hasattr(q.qtype, "value") else q.qtype))
        bucket = classify_question_bucket(qtype)
        code, name = _subject_for_question(q, exam)

        raw_earned += awarded
        raw_max += pts

        if verdict == "correct":
            correct += 1
        elif verdict == "wrong":
            wrong += 1
        elif verdict == "blank":
            blank += 1
        elif verdict == "pending":
            pending += 1
        elif verdict == "graded":
            graded_essay += 1

        if code not in subject_acc:
            subject_acc[code] = {
                "code": code,
                "name": name,
                "correct": 0,
                "wrong": 0,
                "blank": 0,
                "pending": 0,
                "question_count": 0,
                "score": 0.0,
                "max_score": 0.0,
                "closed_earned": 0.0,
                "open_coded_earned": 0.0,
                "open_written_earned": 0.0,
                "closed_max": 0.0,
                "open_coded_max": 0.0,
                "open_written_max": 0.0,
                "wrong_closed_count": 0.0,
            }
        acc = subject_acc[code]
        acc["name"] = str((subjects_meta.get(code) or {}).get("title") or name) if exam_is_blok(exam) else name
        acc["question_count"] += 1
        acc["score"] += awarded
        acc["max_score"] += pts
        acc[f"{bucket}_earned"] = float(acc.get(f"{bucket}_earned") or 0) + awarded
        acc[f"{bucket}_max"] = float(acc.get(f"{bucket}_max") or 0) + pts
        if verdict == "correct":
            acc["correct"] += 1
        elif verdict == "wrong":
            acc["wrong"] += 1
            if bucket == "closed":
                acc["wrong_closed_count"] += 1.0
        elif verdict == "blank":
            acc["blank"] += 1
        elif verdict == "pending":
            acc["pending"] += 1

        row.update(
            {
                "display_no": display_no,
                "order_index": int(q.order_index or display_no),
                "subject_code": code,
                "subject_name": name,
                "bucket": bucket,
            }
        )
        by_question[str(q.id)] = row

    use_dim = any(
        str((subjects_meta.get(c) or {}).get("formula") or "") == "weighted_linear"
        for c in subject_acc
        if c != "__default__"
    ) or any(
        str(s.get("formula") or "") == "weighted_linear"
        for s in (gc.get("subjects") or [])
        if isinstance(s, dict)
    )

    subjects_out: list[dict[str, Any]] = []
    weighted_earned = 0.0
    weighted_max = 0.0
    priority_order: list[str] = []

    ordered_codes = sorted(
        subject_acc.keys(),
        key=lambda c: (
            int((subjects_meta.get(c) or {}).get("priority", 9999) or 9999) if c != "__default__" else 9999,
            c,
        ),
    )

    by_subject_raw: dict[str, dict[str, float]] = {}
    by_subject_relative: dict[str, dict[str, Any]] = {}
    by_subject_weighted: dict[str, dict[str, float]] = {}

    for code in ordered_codes:
        acc = subject_acc[code]
        meta = subjects_meta.get(code, {})
        formula = str(meta.get("formula") or "raw_sum")
        params = meta.get("formula_params") if isinstance(meta.get("formula_params"), dict) else {}
        weight = float(meta["weight"]) if meta.get("weight") is not None else 1.0
        raw_e = float(acc["score"])
        raw_m = float(acc["max_score"])
        by_subject_raw[code] = {"earned": round(raw_e, 4), "max": round(raw_m, 4)}

        if formula == "weighted_linear":
            rel_e = apply_weighted_linear(
                closed_earned=float(acc["closed_earned"]),
                open_coded_earned=float(acc["open_coded_earned"]),
                open_written_earned=float(acc["open_written_earned"]),
                wrong_closed_count=float(acc["wrong_closed_count"]),
                params=params,
            )
            rel_m = apply_weighted_linear(
                closed_earned=float(acc["closed_max"]),
                open_coded_earned=float(acc["open_coded_max"]),
                open_written_earned=float(acc["open_written_max"]),
                wrong_closed_count=0.0,
                params={**params, "guess_correction": False},
            )
            try:
                rel_cap = float(params.get("relative_max", 100.0))
            except (TypeError, ValueError):
                rel_cap = 100.0
            if rel_cap > 0:
                rel_m = min(max(rel_m, 0.0), rel_cap)
                if rel_m <= 0 and raw_m > 0:
                    rel_m = rel_cap
        else:
            rel_e, rel_m = raw_e, raw_m

        we = rel_e * weight
        wm = rel_m * weight
        weighted_earned += we
        weighted_max += wm
        if code != "__default__":
            priority_order.append(code)

        by_subject_relative[code] = {
            "earned": round(rel_e, 4),
            "max": round(rel_m, 4),
            "formula": formula,
            "priority": int(meta.get("priority", 0) or 0),
            "weight": weight,
        }
        by_subject_weighted[code] = {"earned": round(we, 4), "max": round(wm, 4), "weight": weight}

        pct_raw = round(100.0 * raw_e / raw_m, 2) if raw_m > 0 else None
        pct_rel = round(100.0 * rel_e / rel_m, 2) if rel_m > 0 else pct_raw
        subjects_out.append(
            {
                "code": code,
                "name": acc["name"],
                "correct": int(acc["correct"]),
                "wrong": int(acc["wrong"]),
                "blank": int(acc["blank"]),
                "pending": int(acc["pending"]),
                "question_count": int(acc["question_count"]),
                "score": round(raw_e, 4),
                "max_score": round(raw_m, 4),
                "percent": pct_raw,
                "relative_score": round(rel_e, 4),
                "relative_max": round(rel_m, 4),
                "relative_percent": pct_rel,
                "weighted_score": round(we, 4),
                "weighted_max": round(wm, 4),
                "weight": weight,
                "formula": formula,
            }
        )

    total_questions = len(questions)
    answered = correct + wrong + graded_essay
    if use_dim and weighted_max > 0:
        final_score = max(0.0, weighted_earned)
        final_max = max(0.0, weighted_max)
    else:
        final_score = float(auto_score + essay_score)
        final_max = float(raw_max)

    percent = round(100.0 * final_score / final_max, 2) if final_max > 0 else None
    # DİM praktikası: boşlar nəzərə alınmadan düzgünlük (cavablanmışlar üzrə)
    graded_closed = correct + wrong
    accuracy = round(100.0 * correct / graded_closed, 2) if graded_closed > 0 else None

    summary = {
        "correct": correct,
        "wrong": wrong,
        "blank": blank,
        "pending": pending + essay_pending,
        "answered": answered,
        "total": total_questions,
        "score": round(final_score, 4),
        "max_score": round(final_max, 4),
        "percent": percent,
        "accuracy_percent": accuracy,
        "band": _performance_band(percent),
        "negative_marking": bool(exam.negative_marking),
        "scoring_mode": "dim_weighted" if use_dim else "raw_sum",
    }

    breakdown: dict[str, Any] = {
        "auto_score": round(float(auto_score), 4),
        "essay_score": round(float(essay_score), 4),
        "essay_pending": int(essay_pending),
        "by_question": by_question,
        "summary": summary,
        "subjects": subjects_out,
        "by_subject_raw": by_subject_raw,
        "by_subject_relative": by_subject_relative,
        "by_subject_weighted": by_subject_weighted,
        "priority_order": priority_order,
        "totals_raw": {"earned": round(raw_earned, 4), "max": round(raw_max, 4)},
        "totals_weighted": {"earned": round(weighted_earned, 4), "max": round(weighted_max, 4)},
        "negative_marking": bool(exam.negative_marking),
    }
    return final_score, final_max, breakdown


async def online_cohort_for_attempt(
    db: AsyncSession,
    exam: Exam,
    attempt: ExamAttempt,
) -> dict[str, Any]:
    """Eyni imtahanda təhvil verilmiş cəhdlər üzrə reytinq / orta (ən yaxşı cəhd / istifadəçi)."""
    rows = (
        await db.scalars(
            select(ExamAttempt).where(
                ExamAttempt.exam_id == exam.id,
                ExamAttempt.status.in_(
                    (ExamAttemptStatus.SUBMITTED, ExamAttemptStatus.AUTO_SUBMITTED)
                ),
                ExamAttempt.score.is_not(None),
                ExamAttempt.max_score.is_not(None),
            )
        )
    ).all()
    best_by_user: dict[int, float] = {}
    for r in rows:
        mx = float(r.max_score or 0)
        if mx <= 0 or r.score is None:
            continue
        pct = 100.0 * float(r.score) / mx
        prev = best_by_user.get(r.user_id)
        if prev is None or pct > prev:
            best_by_user[r.user_id] = pct

    population = list(best_by_user.values())
    mine_max = float(attempt.max_score or 0)
    mine = (100.0 * float(attempt.score) / mine_max) if mine_max > 0 and attempt.score is not None else None
    if mine is None:
        return {}

    rank = 1 + sum(1 for p in population if p > mine + 1e-9)

    below = sum(1 for v in population if v < mine)
    equal = sum(1 for v in population if abs(v - mine) < 1e-9)
    percentile = round(100.0 * (below + 0.5 * equal) / len(population), 1) if population else None
    avg = round(sum(population) / len(population), 2) if population else None
    med = None
    if population:
        s = sorted(population)
        mid = len(s) // 2
        med = round(s[mid], 2) if len(s) % 2 == 1 else round((s[mid - 1] + s[mid]) / 2, 2)

    return {
        "rank": rank,
        "total_participants": len(population),
        "percentile": percentile,
        "average_percent": avg,
        "median_percent": med,
        "mine_percent": round(mine, 2),
    }


async def score_attempt(db: AsyncSession, attempt: ExamAttempt, exam: Exam) -> dict:
    all_questions = (
        await db.scalars(
            select(Question)
            .where(Question.exam_id == exam.id)
            .options(selectinload(Question.bank_question).selectinload(BankQuestion.subject_ref))
            .order_by(Question.order_index.asc())
        )
    ).all()
    by_id = {q.id: q for q in all_questions}
    order = list(attempt.question_order or [])
    if order:
        questions = [by_id[qid] for qid in order if qid in by_id]
    else:
        questions = list(all_questions)

    keys = (
        await db.scalars(select(AnswerKey).where(AnswerKey.exam_id == exam.id, AnswerKey.variant == "A"))
    ).all()
    if not keys:
        keys = (await db.scalars(select(AnswerKey).where(AnswerKey.exam_id == exam.id))).all()
    from app.services.blok_answer_scope import filter_keys_for_blok

    keys = filter_keys_for_blok(
        list(keys),
        exam,
        blok_pick=await blok_pick_for_student(db, exam.id, attempt.student_id),
    )
    key_by_qid = {k.question_id: k for k in keys if k.question_id}
    key_by_num = {k.question_number: k for k in keys}
    essay_grades = (
        await db.scalars(select(OnlineEssayGrade).where(OnlineEssayGrade.attempt_id == attempt.id))
    ).all()
    essay_by_qid = {g.question_id: g for g in essay_grades}

    answers = dict(attempt.answers or {})
    by_question: dict[str, Any] = {}
    dy_q = dy_partial_questions(exam.grading_config)
    multi_q = multi_select_questions(exam.grading_config)
    auto_score = 0.0
    essay_score = 0.0
    essay_pending = 0

    for display_no, q in enumerate(questions, start=1):
        pts = float(q.points or 1.0)
        key = key_by_qid.get(q.id) or key_by_num.get(int(q.order_index))
        correct = resolve_correct_answer(q, key_by_qid, key_by_num)
        if key and key.points is not None:
            pts = float(key.points)
        ans_entry = answers.get(str(q.id)) or answers.get(q.id) or {}
        if isinstance(ans_entry, dict):
            raw_val = ans_entry.get("value", "")
        else:
            raw_val = ans_entry
        student_ans = "" if raw_val is None else str(raw_val).strip()

        if q.qtype == QuestionType.ESSAY:
            from app.services.essay_ai_grading import grade_is_final

            eg = essay_by_qid.get(q.id)
            if eg is None or not grade_is_final(eg):
                essay_pending += 1
                by_question[str(q.id)] = {
                    "verdict": "pending",
                    "awarded": 0,
                    "max": pts,
                    "qtype": "essay",
                    "student_answer": student_ans,
                    "correct_answer": None,
                    "display_no": display_no,
                    "ai_status": getattr(eg, "ai_status", None) if eg else None,
                }
            else:
                essay_score += float(eg.awarded_points)
                by_question[str(q.id)] = {
                    "verdict": "graded",
                    "awarded": float(eg.awarded_points),
                    "max": float(eg.max_points or pts),
                    "qtype": "essay",
                    "student_answer": student_ans,
                    "correct_answer": None,
                    "display_no": display_no,
                    "ai_status": getattr(eg, "ai_status", None),
                }
            continue

        accepted = getattr(key, "accepted_answers", None) if key else None
        tol = getattr(key, "tolerance", None) if key else None
        awarded, verdict = grade_mcq_answer(
            qtype=q.qtype,
            student=student_ans,
            correct=correct,
            points=pts,
            negative_marking=bool(exam.negative_marking),
            negative_ratio=float(exam.negative_ratio or 0),
            accepted_answers=accepted if isinstance(accepted, list) else None,
            tolerance=float(tol) if tol is not None else None,
        )
        ca = str(correct or "").strip().upper()
        sa = student_ans.upper()
        if verdict == "wrong" and int(q.order_index) in dy_q and len(ca) > 1 and len(sa) == len(ca):
            if sum(1 for a, b in zip(sa, ca) if a == b) == len(ca) - 1:
                awarded, verdict = 0.5 * pts, "correct"
        if int(q.order_index) in multi_q and sa:
            hit = bool(multi_select_letters(sa)) and multi_select_letters(sa) == multi_select_letters(ca)
            awarded, verdict = (pts, "correct") if hit else (0.0, "wrong")
        auto_score += awarded
        by_question[str(q.id)] = {
            "verdict": verdict,
            "awarded": awarded,
            "max": pts,
            "qtype": q.qtype.value if hasattr(q.qtype, "value") else str(q.qtype),
            "student_answer": student_ans,
            "correct_answer": (correct or "").strip() or None,
            "display_no": display_no,
        }

    final_score, final_max, breakdown = _build_online_report(
        exam=exam,
        questions=questions,
        by_question=by_question,
        auto_score=auto_score,
        essay_score=essay_score,
        essay_pending=essay_pending,
        blok_pick=await blok_pick_for_student(db, exam.id, attempt.student_id),
    )
    attempt.score = final_score
    attempt.max_score = final_max
    attempt.score_breakdown = breakdown
    return breakdown


def leave_limit_exceeded(attempt: ExamAttempt, exam: Exam) -> bool:
    """True if exam has a positive max_leave_count and attempt has reached it."""
    limit = exam.max_leave_count
    if limit is None or int(limit) <= 0:
        return False
    return int(attempt.leave_count or 0) >= int(limit)


def append_proctor_event(
    attempt: ExamAttempt,
    event: str,
    *,
    leave_seconds: int | None = None,
    meta: dict | None = None,
) -> None:
    log = list(attempt.proctor_events or [])
    entry: dict[str, Any] = {"event": event, "at": datetime.utcnow().isoformat() + "Z"}
    if meta:
        entry["meta"] = meta
    if leave_seconds is not None:
        entry["leave_seconds"] = int(leave_seconds)
        attempt.leave_seconds_total = int(attempt.leave_seconds_total or 0) + int(leave_seconds)
    if event in ("app_paused", "focus_lost", "left_app"):
        attempt.leave_count = int(attempt.leave_count or 0) + 1
    log.append(entry)
    # keep last 200
    attempt.proctor_events = log[-200:]


async def get_attempt_for_user(
    db: AsyncSession, exam_id: int, user_id: int
) -> ExamAttempt | None:
    """Ən son cəhd (in_progress üstünlük, sonra ən yüksək attempt_no)."""
    rows = (
        await db.scalars(
            select(ExamAttempt)
            .where(ExamAttempt.exam_id == exam_id, ExamAttempt.user_id == user_id)
            .order_by(ExamAttempt.attempt_no.desc())
        )
    ).all()
    if not rows:
        return None
    for a in rows:
        if a.status == ExamAttemptStatus.IN_PROGRESS:
            return a
    return rows[0]


async def list_attempts_for_user(
    db: AsyncSession, exam_id: int, user_id: int
) -> list[ExamAttempt]:
    return list(
        (
            await db.scalars(
                select(ExamAttempt)
                .where(ExamAttempt.exam_id == exam_id, ExamAttempt.user_id == user_id)
                .order_by(ExamAttempt.attempt_no.asc())
            )
        ).all()
    )


_SECRET_OPTION_KEYS = frozenset(
    {
        "correct",
        "answer",
        "correct_answer",
        "correct_key",
        "correctKey",
        "answer_key",
    }
)


def resolve_correct_answer(
    q: Question,
    key_by_qid: dict[int, AnswerKey],
    key_by_num: dict[int, AnswerKey],
) -> str:
    """Server-side only — AnswerKey, sonra sual options.correct_key."""
    key = key_by_qid.get(q.id) or key_by_num.get(int(q.order_index))
    if key and str(key.correct_answer or "").strip() != "":
        return str(key.correct_answer).strip()
    opts = q.options if isinstance(q.options, dict) else {}
    for field in ("correct_key", "correct", "correct_answer", "answer"):
        raw = opts.get(field)
        if raw is not None and str(raw).strip() != "":
            return str(raw).strip()
    return ""


def public_options_for_student(
    q: Question,
    *,
    rich_html: bool = True,
    option_order: list[str] | None = None,
) -> dict | list | None:
    """Şagirdə göndərilən variantlar — heç bir doğru cavab sızdırılmır.

    rich_html=True: MCQ variantları sanitizasiya edilmiş HTML kimi (riyazi/şəkil).
    option_order: verilərsə MCQ açarları bu sırada qaytarılır.
    """
    from app.services.html_sanitize import sanitize_question_html
    from app.services.html_to_text import html_to_plain_text

    qt = q.qtype.value if hasattr(q.qtype, "value") else str(q.qtype)
    opts = q.options

    if qt == QuestionType.TF.value:
        return {"T": "Doğru", "F": "Yanlış"}

    if qt == QuestionType.ESSAY.value:
        return None

    if qt == QuestionType.GRID_IN.value:
        if isinstance(opts, dict):
            return {
                "answer_length": opts.get("answer_length"),
                "alphabet": opts.get("alphabet"),
            }
        return None

    # MCQ
    base: dict[str, str] = {}
    if isinstance(opts, dict):
        choices = opts.get("choices")
        if isinstance(choices, list) and choices:
            for ch in choices:
                if not isinstance(ch, dict):
                    continue
                key = str(ch.get("key") or "").strip().upper()
                if not key:
                    continue
                html = str(ch.get("html") or ch.get("text") or ch.get("label") or key)
                if rich_html:
                    base[key] = sanitize_question_html(html) or key
                else:
                    base[key] = html_to_plain_text(html).strip() or key
        else:
            for k, v in opts.items():
                ks = str(k)
                if ks.lower() in _SECRET_OPTION_KEYS or ks == "choices":
                    continue
                if isinstance(v, (dict, list)):
                    continue
                raw = str(v)
                out_key = ks.upper() if len(ks) <= 2 else ks
                if rich_html:
                    base[out_key] = sanitize_question_html(raw) or raw
                else:
                    base[out_key] = html_to_plain_text(raw).strip() or raw
    elif isinstance(opts, list):
        letters = "ABCDE"
        for i, item in enumerate(opts):
            if i >= len(letters):
                break
            raw = str(item)
            if rich_html:
                base[letters[i]] = sanitize_question_html(raw) or letters[i]
            else:
                base[letters[i]] = html_to_plain_text(raw).strip() or letters[i]

    if not base:
        return None
    if option_order:
        ordered: dict[str, str] = {}
        for k in option_order:
            ku = str(k).strip().upper()
            if ku in base:
                ordered[ku] = base[ku]
        for k, v in base.items():
            if k not in ordered:
                ordered[k] = v
        return ordered
    return base


def public_question_payload(
    q: Question,
    *,
    option_order: list[str] | None = None,
    display_no: int | None = None,
    multi_q: set[int] | None = None,
) -> dict:
    from app.services.html_sanitize import sanitize_question_html

    return {
        "multi": int(q.order_index) in (multi_q or set()),
        "id": q.id,
        "order_index": q.order_index,
        "display_no": int(display_no) if display_no is not None else int(q.order_index),
        "qtype": q.qtype.value if hasattr(q.qtype, "value") else str(q.qtype),
        "stem": sanitize_question_html(q.stem or "") or (q.stem or ""),
        "options": public_options_for_student(q, rich_html=True, option_order=option_order),
        "points": float(q.points or 1.0),
    }


def attempt_is_open(attempt: ExamAttempt, now: datetime | None = None) -> bool:
    now = now or datetime.utcnow()
    if attempt.status != ExamAttemptStatus.IN_PROGRESS:
        return False
    return now <= attempt.deadline_at


def online_gradable_ready(questions: list[Question], keys: list[AnswerKey]) -> tuple[bool, str | None]:
    """Onlayn start üçün: qapalı sualların düzgün cavabı məlum olmalıdır."""
    named = {str(getattr(k, "block_scope", None) or "") for k in keys if str(getattr(k, "block_scope", None) or "")}
    one_scope = len(named) == 1 and all(str(getattr(k, "block_scope", None) or "") in named for k in keys)
    if named and not one_scope:
        from app.services.blok_answer_scope import BLOK_ANSWER_SCOPES

        for scope, label in BLOK_ANSWER_SCOPES:
            subset = [k for k in keys if str(getattr(k, "block_scope", None) or "") == scope]
            ok, msg = online_gradable_ready(questions, subset)
            if not ok:
                return False, f"{label}: {msg}"
        return True, None
    key_by_qid = {k.question_id: k for k in keys if k.question_id}
    key_by_num = {k.question_number: k for k in keys}
    missing: list[int] = []
    for q in questions:
        qt = q.qtype.value if hasattr(q.qtype, "value") else str(q.qtype)
        if qt == QuestionType.ESSAY.value:
            continue
        if not resolve_correct_answer(q, key_by_qid, key_by_num):
            missing.append(int(q.order_index))
    if missing:
        sample = ", ".join(str(n) for n in missing[:8])
        more = f" (+{len(missing) - 8})" if len(missing) > 8 else ""
        return False, f"Cavab açarı natamam (suallar: {sample}{more})"
    if not questions:
        return False, "İmtahanda sual yoxdur"
    return True, None
