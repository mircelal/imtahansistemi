"""Açıq suallar modulu (M1) biznes məntiqi — markerlər, operatorlar, kurs-imtahan təyinatı və dashboard."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    Course,
    EssayGrade,
    EssayOperatorPermission,
    EssayTaskAssignment,
    Exam,
    ExamAttempt,
    ExamGradingAssignment,
    MarkerProfile,
    MarkerWalletTransaction,
    OnlineEssayGrade,
    Question,
    QuestionType,
    ScanResult,
    ScanSession,
    User,
    UserRole,
)
from app.schemas.open_questions import (
    ConfigureExamGradingIn,
    ConfigureExamGradingOut,
    EssayOperatorCreateIn,
    EssayOperatorOut,
    EssayOperatorUpdateIn,
    ExamAssignedMarkerBrief,
    MarkerProfileCreateIn,
    MarkerProfileOut,
    MarkerProfileUpdateIn,
    OpenQuestionAccessOut,
    OpenQuestionCourseExamOut,
    OpenQuestionCourseOut,
    OpenQuestionDashboardActivity,
    OpenQuestionDashboardOut,
)
from app.security import hash_password
from app.services.essay_ai_grading import (
    grade_online_attempt_essays,
    grade_paper_result_essays,
    refresh_scan_score_after_essay_ai,
)
from app.services.essay_grading import (
    exam_has_essay_questions,
    grading_progress,
    list_active_graders,
    list_grading_items,
    replace_graders,
)


def _clean_str_list(items: list[str] | None) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in items or []:
        s = str(raw or "").strip()
        if not s:
            continue
        k = s.lower()
        if k in seen:
            continue
        seen.add(k)
        out.append(s)
    return out


def _clean_grades(items: list[int] | None) -> list[int]:
    out = sorted({int(g) for g in (items or []) if 1 <= int(g) <= 11})
    return out


def _clean_subject_rates(rates: dict[str, float] | None) -> dict[str, float]:
    out: dict[str, float] = {}
    for k, v in (rates or {}).items():
        name = str(k or "").strip()
        if not name:
            continue
        val = max(0.0, round(float(v), 4))
        out[name] = val
    return out


async def resolve_open_question_access(db: AsyncSession, user: User) -> OpenQuestionAccessOut:
    if user.role == UserRole.ADMIN:
        return OpenQuestionAccessOut(
            is_admin=True,
            can_view_courses=True,
            can_assign_tasks=True,
            can_manage_markers=True,
            can_approve_results=True,
            can_view_finance=True,
            can_pay_markers=True,
        )

    if user.role == UserRole.MANAGER:
        c_rows = (
            await db.execute(select(Course.id).where(Course.owner_id == user.id))
        ).scalars().all()
        return OpenQuestionAccessOut(
            is_manager=True,
            can_view_courses=True,
            can_assign_tasks=True,
            can_manage_markers=False,
            can_approve_results=True,
            can_view_finance=False,
            can_pay_markers=False,
            allowed_course_ids=[int(cid) for cid in c_rows],
        )

    perm = (
        await db.execute(
            select(EssayOperatorPermission).where(
                EssayOperatorPermission.user_id == user.id,
                EssayOperatorPermission.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if perm is not None:
        return OpenQuestionAccessOut(
            is_operator=True,
            can_view_courses=bool(perm.can_view_courses),
            can_assign_tasks=bool(perm.can_assign_tasks),
            can_manage_markers=bool(perm.can_manage_markers),
            can_approve_results=bool(perm.can_approve_results),
            can_view_finance=bool(perm.can_view_finance),
            can_pay_markers=bool(perm.can_pay_markers),
            allowed_course_ids=[int(x) for x in (perm.course_ids_json or [])],
            allowed_subjects=[str(x) for x in (perm.subjects_json or [])],
        )

    marker = (
        await db.execute(select(MarkerProfile).where(MarkerProfile.user_id == user.id))
    ).scalar_one_or_none()
    if user.role == UserRole.TEACHER or marker is not None:
        return OpenQuestionAccessOut(is_marker=True)

    return OpenQuestionAccessOut()


async def _essay_exam_ids(db: AsyncSession) -> list[int]:
    """Açıq sualı olan bütün aktiv imtahan ID-ləri (həm sual cədvəlindən, həm grading_config-dən)."""
    q_ids = set(
        (
            await db.execute(
                select(Question.exam_id)
                .where(Question.qtype == QuestionType.ESSAY)
                .distinct()
            )
        ).scalars().all()
    )
    exams = (
        await db.execute(select(Exam).where(Exam.is_active.is_(True)).order_by(Exam.id.desc()).limit(300))
    ).scalars().all()
    matched: list[int] = []
    for ex in exams:
        if ex.id in q_ids:
            matched.append(ex.id)
            continue
        if await exam_has_essay_questions(db, ex.id):
            matched.append(ex.id)
    return matched


async def _open_question_count_for_exam(db: AsyncSession, exam: Exam) -> int:
    q_cnt = (
        await db.execute(
            select(func.count(Question.id)).where(
                Question.exam_id == exam.id,
                Question.qtype == QuestionType.ESSAY,
            )
        )
    ).scalar() or 0
    if int(q_cnt) > 0:
        return int(q_cnt)
    # AKO / grading_config üzərindən yazılı suallar
    cfg = exam.grading_config or {}
    blocks = cfg.get("blocks") if isinstance(cfg, dict) else None
    if isinstance(blocks, list):
        total = 0
        for b in blocks:
            if not isinstance(b, dict):
                continue
            kinds = b.get("kind_runs") or b.get("question_kinds") or []
            if isinstance(kinds, list):
                for kr in kinds:
                    if isinstance(kr, dict) and str(kr.get("kind") or "").lower() in ("essay", "written", "open"):
                        total += max(0, int(kr.get("to_q", 0)) - int(kr.get("from_q", 0)) + 1)
        if total > 0:
            return total
    return 0


async def _marker_wallet_summary_map(db: AsyncSession) -> dict[int, dict[str, float]]:
    rows = (
        await db.execute(
            select(
                MarkerWalletTransaction.marker_user_id,
                MarkerWalletTransaction.tx_type,
                func.coalesce(func.sum(MarkerWalletTransaction.amount_azn), 0.0),
            ).group_by(MarkerWalletTransaction.marker_user_id, MarkerWalletTransaction.tx_type)
        )
    ).all()
    out: dict[int, dict[str, float]] = {}
    for uid, tx_type, total in rows:
        bucket = out.setdefault(int(uid), {"pending": 0.0, "approved": 0.0, "paid": 0.0})
        amt = float(total or 0.0)
        if tx_type == "earning_pending":
            bucket["pending"] += amt
        elif tx_type == "earning_approved":
            bucket["approved"] += amt
        elif tx_type == "payout":
            bucket["paid"] += amt
        elif tx_type == "reversal":
            bucket["approved"] -= amt
    return out


async def _marker_task_counts_map(db: AsyncSession) -> dict[int, dict[str, int]]:
    rows = (
        await db.execute(
            select(
                EssayTaskAssignment.marker_user_id,
                EssayTaskAssignment.status,
                func.count(EssayTaskAssignment.id),
            )
            .where(EssayTaskAssignment.marker_user_id.is_not(None))
            .group_by(EssayTaskAssignment.marker_user_id, EssayTaskAssignment.status)
        )
    ).all()
    out: dict[int, dict[str, int]] = {}
    for uid, st, cnt in rows:
        bucket = out.setdefault(int(uid), {"graded": 0, "pending": 0})
        if st in ("graded", "approved", "published"):
            bucket["graded"] += int(cnt or 0)
        elif st in ("pending", "assigned", "in_progress", "revision_requested"):
            bucket["pending"] += int(cnt or 0)
    return out


async def build_dashboard(db: AsyncSession, access: OpenQuestionAccessOut) -> OpenQuestionDashboardOut:
    exam_ids = await _essay_exam_ids(db)
    exams_q = select(Exam).where(Exam.id.in_(exam_ids)).order_by(Exam.id.desc()) if exam_ids else None
    exams: list[Exam] = []
    if exams_q is not None:
        all_ex = (await db.execute(exams_q)).scalars().all()
        if access.allowed_course_ids:
            allowed = set(access.allowed_course_ids)
            exams = [e for e in all_ex if e.course_id in allowed]
        else:
            exams = list(all_ex)

    course_ids = {e.course_id for e in exams if e.course_id is not None}
    course_names: dict[int, str] = {}
    if course_ids:
        c_rows = (await db.execute(select(Course.id, Course.name).where(Course.id.in_(course_ids)))).all()
        course_names = {int(cid): str(cname) for cid, cname in c_rows}

    total_q = 0
    in_prog = 0
    awaiting_approval = 0
    completed = 0
    ai_cnt = 0
    marker_cnt = 0
    recent: list[OpenQuestionDashboardActivity] = []

    for ex in exams[:50]:
        items = await list_grading_items(db, ex)
        t = len(items)
        g = sum(1 for it in items if it.get("is_graded"))
        p = t - g
        total_q += t
        if ex.essay_grading_status == "submitted":
            completed += t
        else:
            in_prog += p
            awaiting_approval += g
        for it in items:
            if it.get("ai_status") in ("confirmed", "doubtful", "mismatch"):
                ai_cnt += 1
            if it.get("graded_by") is not None:
                marker_cnt += 1
        if len(recent) < 8:
            recent.append(
                OpenQuestionDashboardActivity(
                    exam_id=ex.id,
                    exam_title=ex.title,
                    course_name=course_names.get(ex.course_id, "Platforma") if ex.course_id else "Platforma",
                    total=t,
                    graded=g,
                    pending=p,
                    status=ex.essay_grading_status or "not_required",
                )
            )

    active_markers = (
        await db.execute(select(func.count(MarkerProfile.id)).where(MarkerProfile.is_active.is_(True)))
    ).scalar() or 0
    active_ops = (
        await db.execute(
            select(func.count(EssayOperatorPermission.id)).where(EssayOperatorPermission.is_active.is_(True))
        )
    ).scalar() or 0

    wallets = await _marker_wallet_summary_map(db)
    pending_wallet = round(sum(w["pending"] for w in wallets.values()), 2)
    approved_unpaid = round(sum(max(0.0, w["approved"] - w["paid"]) for w in wallets.values()), 2)
    paid_total = round(sum(w["paid"] for w in wallets.values()), 2)

    return OpenQuestionDashboardOut(
        total_questions=total_q,
        in_progress_questions=in_prog,
        awaiting_approval_questions=awaiting_approval,
        completed_questions=completed,
        ai_graded_count=ai_cnt,
        marker_graded_count=marker_cnt,
        active_markers_count=int(active_markers),
        active_operators_count=int(active_ops),
        exams_with_open_questions=len(exams),
        pending_wallet_azn=pending_wallet,
        approved_unpaid_azn=approved_unpaid,
        paid_total_azn=paid_total,
        recent_exams=recent,
    )


async def list_courses_with_open_exams(
    db: AsyncSession, access: OpenQuestionAccessOut
) -> list[OpenQuestionCourseOut]:
    courses_q = select(Course).order_by(Course.name.asc())
    if access.allowed_course_ids:
        courses_q = courses_q.where(Course.id.in_(access.allowed_course_ids))
    courses = (await db.execute(courses_q)).scalars().all()

    exam_ids = await _essay_exam_ids(db)
    exams: list[Exam] = []
    if exam_ids:
        exams = list(
            (await db.execute(select(Exam).where(Exam.id.in_(exam_ids)).order_by(Exam.id.desc()))).scalars().all()
        )

    by_course: dict[int, list[Exam]] = {}
    for ex in exams:
        cid = int(ex.course_id) if ex.course_id is not None else 0
        if access.allowed_course_ids and cid not in access.allowed_course_ids:
            continue
        by_course.setdefault(cid, []).append(ex)

    out: list[OpenQuestionCourseOut] = []

    # Platforma (kurssuz) imtahanlar varsa birinci göstər (yalnız bütün kurslara çıxışı olanlara)
    if not access.allowed_course_ids and 0 in by_course:
        p_exams = by_course[0]
        t_items = g_items = p_items = 0
        for ex in p_exams:
            c = await grading_progress(db, ex)
            t_items += c["total"]
            g_items += c["graded"]
            p_items += c["pending"]
        out.append(
            OpenQuestionCourseOut(
                course_id=0,
                course_name="Platforma imtahanları (Ümumi)",
                exams_count=len(p_exams),
                total_items=t_items,
                graded_items=g_items,
                pending_items=p_items,
            )
        )

    for course in courses:
        c_exams = by_course.get(course.id, [])
        t_items = g_items = p_items = 0
        for ex in c_exams:
            c = await grading_progress(db, ex)
            t_items += c["total"]
            g_items += c["graded"]
            p_items += c["pending"]
        out.append(
            OpenQuestionCourseOut(
                course_id=course.id,
                course_name=course.name,
                exams_count=len(c_exams),
                total_items=t_items,
                graded_items=g_items,
                pending_items=p_items,
            )
        )

    out.sort(key=lambda r: (0 if r.exams_count > 0 else 1, -r.pending_items, r.course_name.lower()))
    return out


async def list_course_open_exams(
    db: AsyncSession, course_id: int, access: OpenQuestionAccessOut
) -> list[OpenQuestionCourseExamOut]:
    if access.allowed_course_ids and course_id not in access.allowed_course_ids:
        raise HTTPException(status_code=403, detail="Bu kursa giriş icazəniz yoxdur")

    exam_ids = await _essay_exam_ids(db)
    if not exam_ids:
        return []

    stmt = select(Exam).where(Exam.id.in_(exam_ids)).order_by(Exam.id.desc())
    if course_id == 0:
        stmt = stmt.where(Exam.course_id.is_(None))
    else:
        stmt = stmt.where(Exam.course_id == course_id)
    exams = (await db.execute(stmt)).scalars().all()

    marker_subjects_map: dict[int, list[str]] = {}
    m_rows = (await db.execute(select(MarkerProfile.user_id, MarkerProfile.subjects_json))).all()
    for uid, subs in m_rows:
        marker_subjects_map[int(uid)] = [str(s) for s in (subs or [])]

    out: list[OpenQuestionCourseExamOut] = []
    for ex in exams:
        counts = await grading_progress(db, ex)
        graders = await list_active_graders(db, ex.id)
        gp = ex.grading_policy if isinstance(ex.grading_policy, dict) else {}
        mode = str(gp.get("open_question_mode") or ("marker" if graders else "unassigned"))
        q_cnt = await _open_question_count_for_exam(db, ex)
        out.append(
            OpenQuestionCourseExamOut(
                exam_id=ex.id,
                title=ex.title,
                grade_level=ex.grade_level,
                open_question_count=q_cnt,
                total_items=counts["total"],
                graded_items=counts["graded"],
                pending_items=counts["pending"],
                doubtful_items=counts.get("doubtful", 0),
                grading_mode=mode,
                essay_grading_status=ex.essay_grading_status or "not_required",
                assigned_markers=[
                    ExamAssignedMarkerBrief(
                        user_id=int(g["teacher_id"]),
                        full_name=str(g["full_name"]),
                        subjects=marker_subjects_map.get(int(g["teacher_id"]), []),
                    )
                    for g in graders
                ],
            )
        )
    return out


async def configure_exam_grading(
    db: AsyncSession,
    exam_id: int,
    payload: ConfigureExamGradingIn,
    actor: User,
    access: OpenQuestionAccessOut,
) -> ConfigureExamGradingOut:
    exam = (await db.execute(select(Exam).where(Exam.id == exam_id))).scalar_one_or_none()
    if exam is None:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")
    if access.allowed_course_ids and exam.course_id not in access.allowed_course_ids:
        raise HTTPException(status_code=403, detail="Bu imtahana giriş icazəniz yoxdur")

    marker_ids = list(dict.fromkeys(int(x) for x in payload.marker_user_ids if int(x) > 0))
    if payload.mode in ("marker", "mixed") and not marker_ids:
        raise HTTPException(status_code=400, detail="Müəllim və ya qarışıq yoxlama üçün ən azı bir marker seçin")

    # Save grading mode on exam.grading_policy
    gp = dict(exam.grading_policy) if isinstance(exam.grading_policy, dict) else {}
    gp["open_question_mode"] = payload.mode
    exam.grading_policy = gp

    assigned_count = 0
    if payload.mode in ("marker", "mixed"):
        graders = await replace_graders(db, exam, marker_ids, actor.id)
        assigned_count = len(graders)
    else:
        await replace_graders(db, exam, [], actor.id)

    # Sync EssayTaskAssignment rows for current open-question items
    items = await list_grading_items(db, exam)
    marker_rates: dict[int, float] = {}
    if marker_ids:
        m_rows = (
            await db.execute(
                select(MarkerProfile.user_id, MarkerProfile.default_rate_azn).where(
                    MarkerProfile.user_id.in_(marker_ids)
                )
            )
        ).all()
        marker_rates = {int(uid): float(rate or 0.03) for uid, rate in m_rows}

    existing_tasks = {
        t.item_id: t
        for t in (
            await db.execute(select(EssayTaskAssignment).where(EssayTaskAssignment.exam_id == exam.id))
        ).scalars().all()
    }
    now = datetime.utcnow()
    synced = 0
    for idx, it in enumerate(items):
        item_id = str(it["item_id"])
        chosen_marker = marker_ids[idx % len(marker_ids)] if marker_ids else None
        task = existing_tasks.get(item_id)
        if task is None:
            task = EssayTaskAssignment(
                exam_id=exam.id,
                course_id=exam.course_id,
                item_id=item_id,
                grade_level=exam.grade_level,
                question_number=int(it.get("question_number") or 1),
                grading_mode=payload.mode,
                distribution_mode="manual",
                marker_user_id=chosen_marker,
                status="graded" if it.get("is_graded") else ("assigned" if chosen_marker else "pending"),
                rate_azn=marker_rates.get(chosen_marker, 0.03) if chosen_marker else 0.0,
                assigned_by_id=actor.id,
                assigned_at=now if chosen_marker else None,
            )
            db.add(task)
        else:
            task.grading_mode = payload.mode
            if chosen_marker is not None and task.status in ("pending", "assigned"):
                task.marker_user_id = chosen_marker
                task.rate_azn = marker_rates.get(chosen_marker, task.rate_azn or 0.03)
                task.assigned_by_id = actor.id
                task.assigned_at = now
                task.status = "assigned"
            elif payload.mode == "ai" and task.status in ("pending", "assigned"):
                task.marker_user_id = None
        synced += 1

    await db.commit()

    ai_graded = 0
    if payload.mode in ("ai", "mixed") and payload.run_ai_now:
        try:
            attempts = (
                await db.execute(
                    select(ExamAttempt).where(
                        ExamAttempt.exam_id == exam.id,
                        ExamAttempt.submitted_at.is_not(None),
                    )
                )
            ).scalars().all()
            for att in attempts:
                ai_graded += int(await grade_online_attempt_essays(db, att) or 0)

            scan_results = (
                await db.execute(
                    select(ScanResult)
                    .join(ScanSession, ScanResult.session_id == ScanSession.id)
                    .where(ScanSession.exam_id == exam.id)
                )
            ).scalars().all()
            for sr in scan_results:
                n = int(await grade_paper_result_essays(db, sr, exam.id) or 0)
                if n > 0:
                    ai_graded += n
                    await refresh_scan_score_after_essay_ai(db, sr, exam.id)
            await db.commit()
        except Exception:
            await db.rollback()

    mode_az = {"ai": "Süni intellekt", "marker": "Marker müəllimlər", "mixed": "Qarışıq (AI + Müəllim)"}[payload.mode]
    return ConfigureExamGradingOut(
        exam_id=exam.id,
        mode=payload.mode,
        assigned_markers_count=assigned_count,
        tasks_synced=synced,
        ai_graded_count=ai_graded,
        message=f"Yoxlama üsulu yeniləndi: {mode_az}",
    )


async def _serialize_marker(
    profile: MarkerProfile,
    user: User,
    wallets: dict[int, dict[str, float]],
    tasks: dict[int, dict[str, int]],
) -> MarkerProfileOut:
    w = wallets.get(user.id, {"pending": 0.0, "approved": 0.0, "paid": 0.0})
    t = tasks.get(user.id, {"graded": 0, "pending": 0})
    return MarkerProfileOut(
        id=profile.id,
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        subjects=[str(s) for s in (profile.subjects_json or [])],
        grades=[int(g) for g in (profile.grades_json or [])],
        default_rate_azn=round(float(profile.default_rate_azn or 0.0), 4),
        subject_rates={str(k): round(float(v), 4) for k, v in (profile.subject_rates_json or {}).items()},
        daily_limit=int(profile.daily_limit or 200),
        is_active=bool(profile.is_active),
        notes=profile.notes,
        graded_count=t["graded"],
        pending_count=t["pending"],
        pending_balance_azn=round(w["pending"], 2),
        approved_balance_azn=round(max(0.0, w["approved"] - w["paid"]), 2),
        paid_total_azn=round(w["paid"], 2),
        created_at=profile.created_at,
    )


async def list_markers(db: AsyncSession) -> list[MarkerProfileOut]:
    rows = (
        await db.execute(
            select(MarkerProfile, User)
            .join(User, MarkerProfile.user_id == User.id)
            .where(User.deleted_at.is_(None))
            .order_by(MarkerProfile.is_active.desc(), User.full_name.asc())
        )
    ).all()
    wallets = await _marker_wallet_summary_map(db)
    tasks = await _marker_task_counts_map(db)

    # Mövcud teacher-lərdən hələ MarkerProfile olmayanları da avtomatik görmək üçün
    profiled_user_ids = {int(u.id) for _, u in rows}
    extra_teachers = (
        await db.execute(
            select(User)
            .where(User.role == UserRole.TEACHER, User.deleted_at.is_(None))
            .order_by(User.full_name.asc())
        )
    ).scalars().all()
    for t_user in extra_teachers:
        if t_user.id not in profiled_user_ids:
            mp = MarkerProfile(
                user_id=t_user.id,
                subjects_json=[],
                grades_json=[],
                default_rate_azn=0.03,
                subject_rates_json={},
                daily_limit=200,
                is_active=True,
            )
            db.add(mp)
            await db.flush()
            rows.append((mp, t_user))
    if extra_teachers:
        await db.commit()

    return [await _serialize_marker(mp, u, wallets, tasks) for mp, u in rows]


async def create_marker(
    db: AsyncSession, payload: MarkerProfileCreateIn, actor: User
) -> MarkerProfileOut:
    email = payload.email.strip().lower()
    existing = (await db.execute(select(User).where(func.lower(User.email) == email))).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Bu e-poçt/istifadəçi adı artıq sistemdə mövcuddur")

    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role=UserRole.TEACHER,
        phone=(payload.phone or "").strip() or None,
    )
    db.add(user)
    await db.flush()

    profile = MarkerProfile(
        user_id=user.id,
        subjects_json=_clean_str_list(payload.subjects),
        grades_json=_clean_grades(payload.grades),
        default_rate_azn=round(float(payload.default_rate_azn), 4),
        subject_rates_json=_clean_subject_rates(payload.subject_rates),
        daily_limit=int(payload.daily_limit),
        is_active=bool(payload.is_active),
        notes=(payload.notes or "").strip() or None,
        created_by_id=actor.id,
    )
    db.add(profile)
    await db.commit()
    await db.refresh(profile)
    await db.refresh(user)
    return await _serialize_marker(profile, user, {}, {})


async def update_marker(
    db: AsyncSession, marker_id: int, payload: MarkerProfileUpdateIn
) -> MarkerProfileOut:
    row = (
        await db.execute(
            select(MarkerProfile, User)
            .join(User, MarkerProfile.user_id == User.id)
            .where(MarkerProfile.id == marker_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Marker profili tapılmadı")
    profile, user = row

    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.phone is not None:
        user.phone = payload.phone.strip() or None
    if payload.password:
        user.password_hash = hash_password(payload.password)
    if payload.subjects is not None:
        profile.subjects_json = _clean_str_list(payload.subjects)
    if payload.grades is not None:
        profile.grades_json = _clean_grades(payload.grades)
    if payload.default_rate_azn is not None:
        profile.default_rate_azn = round(float(payload.default_rate_azn), 4)
    if payload.subject_rates is not None:
        profile.subject_rates_json = _clean_subject_rates(payload.subject_rates)
    if payload.daily_limit is not None:
        profile.daily_limit = int(payload.daily_limit)
    if payload.is_active is not None:
        profile.is_active = bool(payload.is_active)
    if payload.notes is not None:
        profile.notes = payload.notes.strip() or None

    await db.commit()
    await db.refresh(profile)
    await db.refresh(user)
    wallets = await _marker_wallet_summary_map(db)
    tasks = await _marker_task_counts_map(db)
    return await _serialize_marker(profile, user, wallets, tasks)


def _serialize_operator(perm: EssayOperatorPermission, user: User) -> EssayOperatorOut:
    return EssayOperatorOut(
        id=perm.id,
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        course_ids=[int(x) for x in (perm.course_ids_json or [])],
        subjects=[str(s) for s in (perm.subjects_json or [])],
        can_view_courses=bool(perm.can_view_courses),
        can_assign_tasks=bool(perm.can_assign_tasks),
        can_manage_markers=bool(perm.can_manage_markers),
        can_approve_results=bool(perm.can_approve_results),
        can_view_finance=bool(perm.can_view_finance),
        can_pay_markers=bool(perm.can_pay_markers),
        is_active=bool(perm.is_active),
        created_at=perm.created_at,
    )


async def list_essay_operators(db: AsyncSession) -> list[EssayOperatorOut]:
    rows = (
        await db.execute(
            select(EssayOperatorPermission, User)
            .join(User, EssayOperatorPermission.user_id == User.id)
            .where(User.deleted_at.is_(None))
            .order_by(EssayOperatorPermission.is_active.desc(), User.full_name.asc())
        )
    ).all()
    return [_serialize_operator(perm, user) for perm, user in rows]


async def create_essay_operator(
    db: AsyncSession, payload: EssayOperatorCreateIn, actor: User
) -> EssayOperatorOut:
    email = payload.email.strip().lower()
    existing = (await db.execute(select(User).where(func.lower(User.email) == email))).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Bu e-poçt/istifadəçi adı artıq sistemdə mövcuddur")

    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role=UserRole.OPERATOR,
        phone=(payload.phone or "").strip() or None,
    )
    db.add(user)
    await db.flush()

    perm = EssayOperatorPermission(
        user_id=user.id,
        course_ids_json=sorted({int(x) for x in payload.course_ids if int(x) > 0}),
        subjects_json=_clean_str_list(payload.subjects),
        can_view_courses=bool(payload.can_view_courses),
        can_assign_tasks=bool(payload.can_assign_tasks),
        can_manage_markers=bool(payload.can_manage_markers),
        can_approve_results=bool(payload.can_approve_results),
        can_view_finance=bool(payload.can_view_finance),
        can_pay_markers=bool(payload.can_pay_markers),
        is_active=bool(payload.is_active),
        created_by_id=actor.id,
    )
    db.add(perm)
    await db.commit()
    await db.refresh(perm)
    await db.refresh(user)
    return _serialize_operator(perm, user)


async def update_essay_operator(
    db: AsyncSession, operator_id: int, payload: EssayOperatorUpdateIn
) -> EssayOperatorOut:
    row = (
        await db.execute(
            select(EssayOperatorPermission, User)
            .join(User, EssayOperatorPermission.user_id == User.id)
            .where(EssayOperatorPermission.id == operator_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Operator profili tapılmadı")
    perm, user = row

    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.phone is not None:
        user.phone = payload.phone.strip() or None
    if payload.password:
        user.password_hash = hash_password(payload.password)
    if payload.course_ids is not None:
        perm.course_ids_json = sorted({int(x) for x in payload.course_ids if int(x) > 0})
    if payload.subjects is not None:
        perm.subjects_json = _clean_str_list(payload.subjects)
    for field in (
        "can_view_courses",
        "can_assign_tasks",
        "can_manage_markers",
        "can_approve_results",
        "can_view_finance",
        "can_pay_markers",
        "is_active",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(perm, field, bool(val))

    await db.commit()
    await db.refresh(perm)
    await db.refresh(user)
    return _serialize_operator(perm, user)
