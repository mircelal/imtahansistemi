"""Açıq suallar modulu (M1) biznes məntiqi — markerlər, operatorlar, kurs-imtahan təyinatı və dashboard."""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    Course,
    EssayGrade,
    EssayOperatorPermission,
    EssayTaskAssignment,
    Exam,
    ExamAttempt,
    ExamGradingAssignment,
    MarkerNotification,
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
    AiExamSummaryRow,
    AiOverviewOut,
    AiReviewAlertRow,
    ApprovalQueueItemOut,
    BulkApproveTasksIn,
    BulkApproveTasksOut,
    ConfigureExamGradingIn,
    ConfigureExamGradingOut,
    CreateMarkerPayoutIn,
    CreateMarkerPayoutOut,
    DistributeTasksIn,
    DistributeTasksOut,
    EssayOperatorCreateIn,
    EssayOperatorOut,
    EssayOperatorUpdateIn,
    EssayTaskItemOut,
    ExamAssignedMarkerBrief,
    ExamPublishReadinessOut,
    FinanceCourseSummaryOut,
    FinanceOverviewOut,
    MarkNotificationsReadIn,
    MarkerAllocationRow,
    MarkerCabinetSummaryOut,
    MarkerFinanceRowOut,
    MarkerGradeTaskIn,
    MarkerGradeTaskOut,
    MarkerNotificationOut,
    MarkerProfileCreateIn,
    MarkerProfileOut,
    MarkerProfileUpdateIn,
    MarkerTaskDetailOut,
    MarkerTaskListItemOut,
    MarkerWalletTxOut,
    OpenQuestionAccessOut,
    OpenQuestionCourseExamOut,
    OpenQuestionCourseOut,
    OpenQuestionDashboardActivity,
    OpenQuestionDashboardOut,
    PublishExamResultsOut,
    ReassignTaskIn,
    ReviewTaskActionIn,
    RunAiGradingIn,
    RunAiGradingOut,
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
    parse_item_id,
    replace_graders,
    save_item_grade,
    submit_essay_results,
)
from app.services.storage import StorageService
from app.config import get_settings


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


def _subject_for_question(exam: Exam, question_number: int) -> str | None:
    cfg = exam.grading_config if isinstance(exam.grading_config, dict) else {}
    blocks = cfg.get("blocks") or cfg.get("sections") or []
    if isinstance(blocks, list):
        for b in blocks:
            if not isinstance(b, dict):
                continue
            try:
                lo = int(b.get("from_q") or b.get("start_q") or 0)
                hi = int(b.get("to_q") or b.get("end_q") or 0)
            except (TypeError, ValueError):
                continue
            if lo <= question_number <= hi:
                name = str(b.get("subject") or b.get("name") or b.get("label") or "").strip()
                if name:
                    return name
    return None


def _rate_for_marker(profile: MarkerProfile, subject_name: str | None) -> float:
    rates = profile.subject_rates_json if isinstance(profile.subject_rates_json, dict) else {}
    if subject_name:
        key_low = subject_name.strip().lower()
        for k, v in rates.items():
            if str(k).strip().lower() == key_low:
                return round(float(v), 4)
    return round(float(profile.default_rate_azn or 0.03), 4)


async def _ensure_exam_grader_link(db: AsyncSession, exam_id: int, teacher_id: int, assigned_by: int) -> None:
    existing = (
        await db.execute(
            select(ExamGradingAssignment).where(
                ExamGradingAssignment.exam_id == exam_id,
                ExamGradingAssignment.teacher_id == teacher_id,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        db.add(
            ExamGradingAssignment(
                exam_id=exam_id,
                teacher_id=teacher_id,
                assigned_by=assigned_by,
                assigned_at=datetime.utcnow(),
                unassigned_at=None,
            )
        )
    elif existing.unassigned_at is not None:
        existing.unassigned_at = None
        existing.assigned_by = assigned_by
        existing.assigned_at = datetime.utcnow()


async def sync_exam_tasks(
    db: AsyncSession, exam: Exam, *, grading_mode: str | None = None
) -> list[EssayTaskAssignment]:
    items = await list_grading_items(db, exam)
    existing = {
        t.item_id: t
        for t in (
            await db.execute(select(EssayTaskAssignment).where(EssayTaskAssignment.exam_id == exam.id))
        ).scalars().all()
    }
    gp = exam.grading_policy if isinstance(exam.grading_policy, dict) else {}
    default_mode = grading_mode or str(gp.get("open_question_mode") or "marker")

    result: list[EssayTaskAssignment] = []
    for it in items:
        item_id = str(it["item_id"])
        qnum = int(it.get("question_number") or 1)
        subj = _subject_for_question(exam, qnum)
        ai_pts = it.get("ai_suggested_points")
        awarded = it.get("awarded_points")
        is_graded = bool(it.get("is_graded"))
        task = existing.get(item_id)
        if task is None:
            task = EssayTaskAssignment(
                exam_id=exam.id,
                course_id=exam.course_id,
                item_id=item_id,
                subject_name=subj,
                grade_level=exam.grade_level,
                question_number=qnum,
                grading_mode=default_mode,
                distribution_mode="manual",
                marker_user_id=it.get("graded_by"),
                status="published"
                if exam.essay_grading_status == "submitted"
                else ("graded" if is_graded else "pending"),
                rate_azn=0.03,
                marker_points=float(awarded) if awarded is not None else None,
                ai_points=float(ai_pts) if ai_pts is not None else None,
            )
            db.add(task)
            existing[item_id] = task
        else:
            if not task.subject_name and subj:
                task.subject_name = subj
            if ai_pts is not None:
                task.ai_points = float(ai_pts)
            if awarded is not None and task.marker_points is None:
                task.marker_points = float(awarded)
        result.append(task)
    await db.flush()
    return result


async def list_tasks(
    db: AsyncSession,
    access: OpenQuestionAccessOut,
    *,
    exam_id: int | None = None,
    course_id: int | None = None,
    subject_name: str | None = None,
    marker_user_id: int | None = None,
    status: str | None = None,
    limit: int = 200,
) -> list[EssayTaskItemOut]:
    if exam_id is not None:
        ex = (await db.execute(select(Exam).where(Exam.id == exam_id))).scalar_one_or_none()
        if ex is not None:
            if access.allowed_course_ids and ex.course_id not in access.allowed_course_ids:
                raise HTTPException(status_code=403, detail="Bu imtahana giriş icazəniz yoxdur")
            await sync_exam_tasks(db, ex)
            await db.commit()

    stmt = select(EssayTaskAssignment).order_by(EssayTaskAssignment.id.desc()).limit(min(max(limit, 1), 500))
    if exam_id is not None:
        stmt = stmt.where(EssayTaskAssignment.exam_id == exam_id)
    if course_id is not None:
        stmt = stmt.where(
            EssayTaskAssignment.course_id.is_(None)
            if course_id == 0
            else EssayTaskAssignment.course_id == course_id
        )
    if access.allowed_course_ids:
        stmt = stmt.where(EssayTaskAssignment.course_id.in_(access.allowed_course_ids))
    if subject_name:
        stmt = stmt.where(func.lower(EssayTaskAssignment.subject_name) == subject_name.strip().lower())
    if marker_user_id is not None:
        stmt = stmt.where(EssayTaskAssignment.marker_user_id == marker_user_id)
    if status:
        stmt = stmt.where(EssayTaskAssignment.status == status)

    rows = (await db.execute(stmt)).scalars().all()
    if not rows:
        return []

    ex_ids = {r.exam_id for r in rows}
    c_ids = {r.course_id for r in rows if r.course_id is not None}
    u_ids = {r.marker_user_id for r in rows if r.marker_user_id is not None}

    exams_map = {
        int(eid): str(t)
        for eid, t in (await db.execute(select(Exam.id, Exam.title).where(Exam.id.in_(ex_ids)))).all()
    }
    courses_map = (
        {
            int(cid): str(n)
            for cid, n in (await db.execute(select(Course.id, Course.name).where(Course.id.in_(c_ids)))).all()
        }
        if c_ids
        else {}
    )
    users_map = (
        {
            int(uid): str(n)
            for uid, n in (await db.execute(select(User.id, User.full_name).where(User.id.in_(u_ids)))).all()
        }
        if u_ids
        else {}
    )

    return [
        EssayTaskItemOut(
            id=r.id,
            exam_id=r.exam_id,
            exam_title=exams_map.get(r.exam_id, f"İmtahan #{r.exam_id}"),
            course_id=r.course_id,
            course_name=courses_map.get(r.course_id, "Platforma") if r.course_id else "Platforma",
            item_id=r.item_id,
            subject_name=r.subject_name,
            grade_level=r.grade_level,
            question_number=r.question_number,
            grading_mode=r.grading_mode,
            distribution_mode=r.distribution_mode,
            marker_user_id=r.marker_user_id,
            marker_name=users_map.get(r.marker_user_id) if r.marker_user_id else None,
            status=r.status,
            rate_azn=round(float(r.rate_azn or 0.0), 4),
            marker_points=r.marker_points,
            ai_points=r.ai_points,
            approved_points=r.approved_points,
            assigned_at=r.assigned_at,
            graded_at=r.graded_at,
        )
        for r in rows
    ]


async def distribute_tasks(
    db: AsyncSession,
    payload: DistributeTasksIn,
    actor: User,
    access: OpenQuestionAccessOut,
) -> DistributeTasksOut:
    exam = (await db.execute(select(Exam).where(Exam.id == payload.exam_id))).scalar_one_or_none()
    if exam is None:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")
    if access.allowed_course_ids and exam.course_id not in access.allowed_course_ids:
        raise HTTPException(status_code=403, detail="Bu imtahana giriş icazəniz yoxdur")

    all_tasks = await sync_exam_tasks(db, exam, grading_mode=payload.grading_mode)

    pool = [t for t in all_tasks if t.status == "pending" and t.marker_user_id is None]
    subj_filter = (payload.subject_name or "").strip().lower()
    if subj_filter:
        pool = [t for t in pool if (t.subject_name or "").strip().lower() == subj_filter]

    if payload.quantity is not None:
        pool = pool[: int(payload.quantity)]

    if not pool:
        await db.commit()
        return DistributeTasksOut(
            exam_id=exam.id,
            total_synced=len(all_tasks),
            assigned_count=0,
            remaining_unassigned=0,
            allocations=[],
            message="Bölüşdürülməli gözləyən sual tapılmadı.",
        )

    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    today_rows = (
        await db.execute(
            select(EssayTaskAssignment.marker_user_id, func.count(EssayTaskAssignment.id))
            .where(
                EssayTaskAssignment.marker_user_id.is_not(None),
                EssayTaskAssignment.assigned_at >= today_start,
            )
            .group_by(EssayTaskAssignment.marker_user_id)
        )
    ).all()
    assigned_today = {int(uid): int(cnt or 0) for uid, cnt in today_rows}

    active_open_rows = (
        await db.execute(
            select(EssayTaskAssignment.marker_user_id, func.count(EssayTaskAssignment.id))
            .where(
                EssayTaskAssignment.marker_user_id.is_not(None),
                EssayTaskAssignment.status.in_(("assigned", "in_progress", "revision_requested")),
            )
            .group_by(EssayTaskAssignment.marker_user_id)
        )
    ).all()
    active_load = {int(uid): int(cnt or 0) for uid, cnt in active_open_rows}

    marker_rows = (
        await db.execute(
            select(MarkerProfile, User)
            .join(User, MarkerProfile.user_id == User.id)
            .where(MarkerProfile.is_active.is_(True), User.deleted_at.is_(None))
        )
    ).all()

    picked_ids = {int(x) for x in payload.marker_user_ids if int(x) > 0}
    candidates: list[tuple[MarkerProfile, User]] = []

    if payload.distribution_mode == "manual":
        if not picked_ids:
            raise HTTPException(status_code=400, detail="Əl ilə bölgü üçün ən azı bir marker seçin")
        candidates = [(mp, u) for mp, u in marker_rows if u.id in picked_ids]
    else:
        for mp, u in marker_rows:
            if payload.distribution_mode == "mixed" and picked_ids and u.id in picked_ids:
                candidates.append((mp, u))
                continue
            subs = [str(s).strip().lower() for s in (mp.subjects_json or [])]
            grades = [int(g) for g in (mp.grades_json or [])]
            if subj_filter and subs and subj_filter not in subs:
                continue
            if exam.grade_level is not None and grades and int(exam.grade_level) not in grades:
                continue
            candidates.append((mp, u))
        if not candidates:
            candidates = [(mp, u) for mp, u in marker_rows if (not picked_ids or u.id in picked_ids)]

    if not candidates:
        raise HTTPException(status_code=400, detail="Uyğun aktiv marker tapılmadı")

    cap_left: dict[int, int] = {}
    for mp, u in candidates:
        limit_val = max(1, int(mp.daily_limit or 200))
        left = max(0, limit_val - assigned_today.get(u.id, 0))
        cap_left[u.id] = max(left, len(pool)) if payload.distribution_mode == "manual" else left

    eligible = [(mp, u) for mp, u in candidates if cap_left.get(u.id, 0) > 0]
    if not eligible:
        raise HTTPException(
            status_code=400,
            detail="Uyğun markerlərin gündəlik limiti dolub. Limiti artırın və ya əl ilə bölgü seçin.",
        )

    now = datetime.utcnow()
    alloc_counts: dict[int, int] = {}
    alloc_rates: dict[int, float] = {}
    user_names = {u.id: u.full_name for _, u in eligible}
    assigned_now = 0

    for task in pool:
        avail = [(mp, u) for mp, u in eligible if cap_left.get(u.id, 0) > 0]
        if not avail:
            break
        avail.sort(key=lambda pair: (active_load.get(pair[1].id, 0), -cap_left.get(pair[1].id, 0), pair[1].id))
        mp, u = avail[0]
        rate = _rate_for_marker(mp, task.subject_name or payload.subject_name)
        task.marker_user_id = u.id
        task.grading_mode = payload.grading_mode
        task.distribution_mode = payload.distribution_mode
        task.rate_azn = rate
        task.status = "assigned"
        task.assigned_by_id = actor.id
        task.assigned_at = now
        if payload.subject_name and not task.subject_name:
            task.subject_name = payload.subject_name.strip()

        cap_left[u.id] = cap_left.get(u.id, 0) - 1
        active_load[u.id] = active_load.get(u.id, 0) + 1
        alloc_counts[u.id] = alloc_counts.get(u.id, 0) + 1
        alloc_rates[u.id] = rate
        assigned_now += 1

    for uid in alloc_counts:
        await _ensure_exam_grader_link(db, exam.id, uid, actor.id)

    gp = dict(exam.grading_policy) if isinstance(exam.grading_policy, dict) else {}
    gp["open_question_mode"] = payload.grading_mode
    exam.grading_policy = gp

    for uid, cnt in alloc_counts.items():
        if cnt > 0:
            db.add(
                MarkerNotification(
                    marker_user_id=uid,
                    kind="tasks_assigned",
                    title="Yeni tapşırıqlar təyin olundu",
                    body=f"«{exam.title}» imtahanından sizə {cnt} açıq sual təyin edildi.",
                    exam_id=exam.id,
                )
            )

    await db.commit()

    remaining = sum(1 for t in all_tasks if t.status == "pending" and t.marker_user_id is None)
    allocations = [
        MarkerAllocationRow(
            marker_user_id=uid,
            marker_name=user_names.get(uid, f"Marker #{uid}"),
            assigned_count=cnt,
            rate_azn=alloc_rates.get(uid, 0.03),
        )
        for uid, cnt in alloc_counts.items()
    ]
    return DistributeTasksOut(
        exam_id=exam.id,
        total_synced=len(all_tasks),
        assigned_count=assigned_now,
        remaining_unassigned=remaining,
        allocations=allocations,
        message=f"{assigned_now} sual {len(allocations)} markerə bölüşdürüldü.",
    )


async def reassign_task(
    db: AsyncSession,
    task_id: int,
    payload: ReassignTaskIn,
    actor: User,
    access: OpenQuestionAccessOut,
) -> EssayTaskItemOut:
    task = (await db.execute(select(EssayTaskAssignment).where(EssayTaskAssignment.id == task_id))).scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=404, detail="Tapşırıq tapılmadı")
    if access.allowed_course_ids and task.course_id not in access.allowed_course_ids:
        raise HTTPException(status_code=403, detail="Bu tapşırığa giriş icazəniz yoxdur")
    if task.status in ("approved", "published"):
        raise HTTPException(status_code=400, detail="Təsdiqlənmiş tapşırıq yenidən bölüşdürülə bilməz")

    if payload.marker_user_id is None:
        task.marker_user_id = None
        task.status = payload.status or "pending"
    else:
        mp = (
            await db.execute(select(MarkerProfile).where(MarkerProfile.user_id == payload.marker_user_id))
        ).scalar_one_or_none()
        if mp is None:
            raise HTTPException(status_code=404, detail="Seçilən marker profili tapılmadı")
        task.marker_user_id = payload.marker_user_id
        task.rate_azn = _rate_for_marker(mp, task.subject_name)
        task.assigned_by_id = actor.id
        task.assigned_at = datetime.utcnow()
        task.status = payload.status or "assigned"
        await _ensure_exam_grader_link(db, task.exam_id, payload.marker_user_id, actor.id)
        db.add(
            MarkerNotification(
                marker_user_id=payload.marker_user_id,
                kind="tasks_assigned",
                title="Yeni tapşırıq təyin olundu",
                body=f"{_anon_code(task.id)} · Sual #{task.question_number} sizə yönləndirildi.",
                exam_id=task.exam_id,
                task_id=task.id,
            )
        )

    await db.commit()
    rows = await list_tasks(db, access, exam_id=task.exam_id, limit=500)
    for r in rows:
        if r.id == task.id:
            return r
    raise HTTPException(status_code=404, detail="Tapşırıq yenilənmədi")


async def build_ai_overview(db: AsyncSession, access: OpenQuestionAccessOut) -> AiOverviewOut:
    exam_ids = await _essay_exam_ids(db)
    if not exam_ids:
        return AiOverviewOut()

    all_ex = (await db.execute(select(Exam).where(Exam.id.in_(exam_ids)).order_by(Exam.id.desc()))).scalars().all()
    if access.allowed_course_ids:
        allowed = set(access.allowed_course_ids)
        exams = [e for e in all_ex if e.course_id in allowed]
    else:
        exams = list(all_ex)

    c_ids = {e.course_id for e in exams if e.course_id is not None}
    c_names = (
        {
            int(cid): str(n)
            for cid, n in (await db.execute(select(Course.id, Course.name).where(Course.id.in_(c_ids)))).all()
        }
        if c_ids
        else {}
    )

    out = AiOverviewOut()
    for ex in exams[:40]:
        items = await list_grading_items(db, ex)
        if not items:
            continue
        row = AiExamSummaryRow(
            exam_id=ex.id,
            exam_title=ex.title,
            course_name=c_names.get(ex.course_id, "Platforma") if ex.course_id else "Platforma",
            total=len(items),
        )
        for it in items:
            st = str(it.get("ai_status") or "pending").lower()
            if st == "confirmed":
                row.confirmed += 1
                out.confirmed += 1
            elif st == "doubtful":
                row.doubtful += 1
                out.doubtful += 1
            elif st == "mismatch":
                row.mismatch += 1
                out.mismatch += 1
            elif st == "error":
                row.error += 1
                out.error += 1
            elif st == "skipped":
                row.skipped += 1
                out.skipped += 1
            else:
                row.pending += 1
                out.pending += 1
            out.total_items += 1

            if st in ("doubtful", "mismatch", "error") and len(out.alerts) < 40:
                out.alerts.append(
                    AiReviewAlertRow(
                        exam_id=ex.id,
                        exam_title=ex.title,
                        item_id=str(it["item_id"]),
                        question_number=int(it.get("question_number") or 1),
                        student_name=str(it.get("student_name") or ""),
                        ai_status=st,
                        ai_confidence=it.get("ai_confidence"),
                        ai_suggested_points=it.get("ai_suggested_points"),
                        max_points=float(it.get("max_points") or 0.0),
                        ai_reason=it.get("ai_reason"),
                    )
                )
        out.exams.append(row)
    return out


async def run_exam_ai_grading(
    db: AsyncSession,
    exam_id: int,
    payload: RunAiGradingIn,
    access: OpenQuestionAccessOut,
) -> RunAiGradingOut:
    exam = (await db.execute(select(Exam).where(Exam.id == exam_id))).scalar_one_or_none()
    if exam is None:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")
    if access.allowed_course_ids and exam.course_id not in access.allowed_course_ids:
        raise HTTPException(status_code=403, detail="Bu imtahana giriş icazəniz yoxdur")

    if payload.retry_errors:
        err_online = (
            await db.execute(
                select(OnlineEssayGrade)
                .join(ExamAttempt, OnlineEssayGrade.attempt_id == ExamAttempt.id)
                .where(ExamAttempt.exam_id == exam.id, OnlineEssayGrade.ai_status == "error")
            )
        ).scalars().all()
        for g in err_online:
            g.ai_status = None

        err_paper = (
            await db.execute(
                select(EssayGrade)
                .join(ScanResult, EssayGrade.scan_result_id == ScanResult.id)
                .join(ScanSession, ScanResult.session_id == ScanSession.id)
                .where(ScanSession.exam_id == exam.id, EssayGrade.ai_status == "error")
            )
        ).scalars().all()
        for g in err_paper:
            g.ai_status = None
        await db.flush()

    graded = 0
    attempts = (
        await db.execute(
            select(ExamAttempt).where(
                ExamAttempt.exam_id == exam.id,
                ExamAttempt.submitted_at.is_not(None),
            )
        )
    ).scalars().all()
    for att in attempts:
        graded += int(await grade_online_attempt_essays(db, att) or 0)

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
            graded += n
            await refresh_scan_score_after_essay_ai(db, sr, exam.id)

    await sync_exam_tasks(db, exam)
    await db.commit()
    return RunAiGradingOut(
        exam_id=exam.id,
        graded_count=graded,
        message=f"AI yoxlaması tamamlandı: {graded} cavab işləndi.",
    )


# ─────────────────────────────────────────────────────────────────────────────
# M3: Marker şəxsi kabineti və anonim sürətli yoxlama
# ─────────────────────────────────────────────────────────────────────────────


def _anon_code(task_id: int) -> str:
    return f"KOD-{task_id:05d}"


async def get_marker_cabinet(db: AsyncSession, user: User) -> MarkerCabinetSummaryOut:
    profile = (
        await db.execute(select(MarkerProfile).where(MarkerProfile.user_id == user.id))
    ).scalar_one_or_none()

    task_rows = (
        await db.execute(
            select(EssayTaskAssignment).where(EssayTaskAssignment.marker_user_id == user.id)
        )
    ).scalars().all()

    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    assigned_count = len(task_rows)
    pending_count = 0
    revision_count = 0
    graded_count = 0
    approved_count = 0
    today_graded_count = 0

    for t in task_rows:
        st = t.status or "assigned"
        if st in ("pending", "assigned", "in_progress"):
            pending_count += 1
        elif st == "revision_requested":
            revision_count += 1
        elif st == "graded":
            graded_count += 1
        elif st in ("approved", "published"):
            approved_count += 1
        if t.graded_at and t.graded_at >= today_start:
            today_graded_count += 1

    wallet_map = await _marker_wallet_summary_map(db)
    w = wallet_map.get(user.id, {"pending": 0.0, "approved": 0.0, "paid": 0.0})
    pending_bal = round(max(0.0, float(w.get("pending", 0.0))), 2)
    approved_total = float(w.get("approved", 0.0))
    paid_out = round(max(0.0, float(w.get("paid", 0.0))), 2)
    approved_bal = round(max(0.0, approved_total - paid_out), 2)

    tx_rows = (
        await db.execute(
            select(MarkerWalletTransaction)
            .where(MarkerWalletTransaction.marker_user_id == user.id)
            .order_by(MarkerWalletTransaction.created_at.desc(), MarkerWalletTransaction.id.desc())
            .limit(80)
        )
    ).scalars().all()

    exam_ids = {t.exam_id for t in tx_rows if t.exam_id}
    exam_titles: dict[int, str] = {}
    if exam_ids:
        for eid, title in (
            await db.execute(select(Exam.id, Exam.title).where(Exam.id.in_(exam_ids)))
        ).all():
            exam_titles[int(eid)] = str(title or "")

    recent_tx = [
        MarkerWalletTxOut(
            id=tx.id,
            tx_type=tx.tx_type,
            amount_azn=round(float(tx.amount_azn or 0.0), 4),
            exam_id=tx.exam_id,
            exam_title=exam_titles.get(tx.exam_id) if tx.exam_id else None,
            subject_name=tx.subject_name,
            question_count=int(tx.question_count or 1),
            rate_azn=round(float(tx.rate_azn or 0.0), 4),
            note=tx.note,
            created_at=tx.created_at,
        )
        for tx in tx_rows
    ]

    notif_rows = list(
        (
            await db.execute(
                select(MarkerNotification)
                .where(MarkerNotification.marker_user_id == user.id)
                .order_by(MarkerNotification.created_at.desc(), MarkerNotification.id.desc())
                .limit(30)
            )
        )
        .scalars()
        .all()
    )
    unread_cnt = sum(1 for n in notif_rows if not n.is_read)

    return MarkerCabinetSummaryOut(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        is_active=bool(profile.is_active) if profile else True,
        has_profile=profile is not None,
        subjects=list(profile.subjects_json or []) if profile else [],
        grades=[int(g) for g in (profile.grades_json or [])] if profile else [],
        default_rate_azn=float(profile.default_rate_azn or 0.03) if profile else 0.03,
        subject_rates=dict(profile.subject_rates_json or {}) if profile else {},
        daily_limit=int(profile.daily_limit or 200) if profile else 200,
        assigned_count=assigned_count,
        pending_count=pending_count,
        revision_count=revision_count,
        graded_count=graded_count,
        approved_count=approved_count,
        today_graded_count=today_graded_count,
        pending_balance_azn=pending_bal,
        approved_balance_azn=approved_bal,
        paid_out_azn=paid_out,
        unread_notifications_count=unread_cnt,
        notifications=[
            MarkerNotificationOut(
                id=n.id,
                kind=n.kind,
                title=n.title,
                body=n.body,
                exam_id=n.exam_id,
                task_id=n.task_id,
                is_read=bool(n.is_read),
                created_at=n.created_at,
            )
            for n in notif_rows
        ],
        recent_transactions=recent_tx,
    )


def _marker_task_sort_key(t: EssayTaskAssignment) -> tuple[int, int, int, int]:
    st = t.status or "assigned"
    if st == "revision_requested":
        prio = 0
    elif st in ("assigned", "pending", "in_progress"):
        prio = 1
    elif st == "graded":
        prio = 2
    else:
        prio = 3
    return (prio, int(t.exam_id), int(t.question_number), int(t.id))


async def list_my_marker_tasks(
    db: AsyncSession,
    user: User,
    *,
    status: str | None = None,
    subject_name: str | None = None,
    exam_id: int | None = None,
    limit: int = 300,
) -> list[MarkerTaskListItemOut]:
    q = select(EssayTaskAssignment).where(EssayTaskAssignment.marker_user_id == user.id)
    if exam_id:
        q = q.where(EssayTaskAssignment.exam_id == exam_id)
    if subject_name:
        q = q.where(func.lower(EssayTaskAssignment.subject_name) == subject_name.strip().lower())
    if status and status != "all":
        if status == "pending":
            q = q.where(EssayTaskAssignment.status.in_(("pending", "assigned", "in_progress")))
        elif status == "approved":
            q = q.where(EssayTaskAssignment.status.in_(("approved", "published")))
        else:
            q = q.where(EssayTaskAssignment.status == status)

    tasks = list((await db.execute(q)).scalars().all())
    tasks.sort(key=_marker_task_sort_key)
    tasks = tasks[: max(1, min(limit, 500))]
    if not tasks:
        return []

    exam_ids = {t.exam_id for t in tasks}
    exams = {
        e.id: e
        for e in (await db.execute(select(Exam).where(Exam.id.in_(exam_ids)))).scalars().all()
    }
    course_ids = {e.course_id for e in exams.values() if e.course_id}
    courses = {}
    if course_ids:
        courses = {
            cid: name
            for cid, name in (
                await db.execute(select(Course.id, Course.name).where(Course.id.in_(course_ids)))
            ).all()
        }

    # Build item metadata per exam (max_points, scale, has_crop, source)
    item_meta_by_exam: dict[int, dict[str, dict[str, Any]]] = {}
    for eid, ex in exams.items():
        raw_items = await list_grading_items(db, ex)
        item_meta_by_exam[eid] = {str(it["item_id"]): it for it in raw_items}

    out: list[MarkerTaskListItemOut] = []
    for t in tasks:
        ex = exams.get(t.exam_id)
        raw = item_meta_by_exam.get(t.exam_id, {}).get(t.item_id, {})
        source = str(raw.get("source") or ("online" if t.item_id.startswith("online:") else "paper"))
        out.append(
            MarkerTaskListItemOut(
                task_id=t.id,
                anonymous_code=_anon_code(t.id),
                exam_id=t.exam_id,
                exam_title=ex.title if ex else f"İmtahan #{t.exam_id}",
                course_name=courses.get(ex.course_id) if ex and ex.course_id else None,
                item_id=t.item_id,
                source=source,
                question_number=int(t.question_number),
                subject_name=t.subject_name,
                grade_level=t.grade_level,
                status=t.status or "assigned",
                rate_azn=round(float(t.rate_azn or 0.0), 4),
                max_points=float(raw.get("max_points") or 1.0),
                scale=raw.get("scale"),
                marker_points=t.marker_points if t.marker_points is not None else raw.get("awarded_points"),
                approved_points=t.approved_points,
                has_crop=bool(raw.get("has_crop")),
                assigned_at=t.assigned_at,
                graded_at=t.graded_at,
                review_notes=t.review_notes,
            )
        )
    return out


async def get_my_marker_task_detail(
    db: AsyncSession,
    user: User,
    task_id: int,
) -> MarkerTaskDetailOut:
    task = await db.get(EssayTaskAssignment, task_id)
    if task is None or task.marker_user_id != user.id:
        raise HTTPException(status_code=404, detail="Sizə təyin olunmuş tapşırıq tapılmadı")

    exam = await db.get(Exam, task.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")

    course_name = None
    if exam.course_id:
        course = await db.get(Course, exam.course_id)
        if course:
            course_name = course.name

    raw_items = await list_grading_items(db, exam)
    raw = next((it for it in raw_items if str(it["item_id"]) == task.item_id), None)
    if raw is None:
        raise HTTPException(status_code=404, detail="Cavab məlumatı tapılmadı")

    # Neighbor navigation strictly within marker's own tasks
    my_tasks = list(
        (
            await db.execute(
                select(EssayTaskAssignment).where(EssayTaskAssignment.marker_user_id == user.id)
            )
        )
        .scalars()
        .all()
    )
    my_tasks.sort(key=_marker_task_sort_key)
    ids = [t.id for t in my_tasks]
    try:
        idx = ids.index(task.id)
    except ValueError:
        idx = -1
    prev_id = ids[idx - 1] if idx > 0 else None
    next_id = ids[idx + 1] if idx >= 0 and idx + 1 < len(ids) else None

    pending_statuses = ("revision_requested", "assigned", "pending", "in_progress")
    next_pending = None
    if idx >= 0:
        for cand in my_tasks[idx + 1 :] + my_tasks[:idx]:
            if (cand.status or "assigned") in pending_statuses and cand.id != task.id:
                next_pending = cand.id
                break

    has_crop = bool(raw.get("has_crop"))
    return MarkerTaskDetailOut(
        task_id=task.id,
        anonymous_code=_anon_code(task.id),
        exam_id=task.exam_id,
        exam_title=exam.title,
        course_name=course_name,
        item_id=task.item_id,
        source=str(raw.get("source") or "paper"),
        question_number=int(task.question_number),
        subject_name=task.subject_name,
        grade_level=task.grade_level,
        status=task.status or "assigned",
        rate_azn=round(float(task.rate_azn or 0.0), 4),
        max_points=float(raw.get("max_points") or 1.0),
        scale=raw.get("scale"),
        marker_points=task.marker_points if task.marker_points is not None else raw.get("awarded_points"),
        approved_points=task.approved_points,
        has_crop=has_crop,
        assigned_at=task.assigned_at,
        graded_at=task.graded_at,
        review_notes=task.review_notes,
        stem=str(raw.get("stem") or ""),
        rubric=raw.get("rubric"),
        model_answer=raw.get("model_answer"),
        student_answer=raw.get("student_answer"),
        notes=raw.get("notes"),
        crop_url=f"/api/open-questions/marker/tasks/{task.id}/crop" if has_crop else None,
        prev_task_id=prev_id,
        next_task_id=next_id,
        next_pending_task_id=next_pending,
    )


async def get_my_marker_task_crop(
    db: AsyncSession,
    user: User,
    task_id: int,
) -> bytes:
    task = await db.get(EssayTaskAssignment, task_id)
    if task is None or task.marker_user_id != user.id:
        raise HTTPException(status_code=404, detail="Tapşırıq tapılmadı")

    source, source_pk, question_ref = parse_item_id(task.item_id)
    if source != "paper":
        raise HTTPException(status_code=404, detail="Bu cavab üçün şəkil yoxdur")
    row = await db.get(ScanResult, source_pk)
    if row is None:
        raise HTTPException(status_code=404, detail="Skan nəticəsi tapılmadı")
    session = await db.get(ScanSession, row.session_id)
    if session is None or session.exam_id != task.exam_id:
        raise HTTPException(status_code=404, detail="Skan nəticəsi tapılmadı")
    crops = row.essay_crops if isinstance(row.essay_crops, dict) else {}
    path = crops.get(str(question_ref))
    if not path:
        raise HTTPException(status_code=404, detail="Əlyazma şəkli tapılmadı")
    settings = get_settings()
    storage = StorageService()
    data = storage.get_bytes(settings.minio_bucket_uploads, path)
    if not data:
        raise HTTPException(status_code=404, detail="Əlyazma faylı tapılmadı")
    return data


async def grade_my_marker_task(
    db: AsyncSession,
    user: User,
    task_id: int,
    payload: MarkerGradeTaskIn,
) -> MarkerGradeTaskOut:
    task = await db.get(EssayTaskAssignment, task_id)
    if task is None or task.marker_user_id != user.id:
        raise HTTPException(status_code=404, detail="Sizə təyin olunmuş tapşırıq tapılmadı")
    if (task.status or "") in ("approved", "published"):
        raise HTTPException(status_code=409, detail="Bu tapşırıq artıq mərkəzi olaraq təsdiqlənib və dəyişdirilə bilməz")

    exam = await db.get(Exam, task.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")

    saved = await save_item_grade(
        db,
        exam,
        task.item_id,
        awarded_points=float(payload.awarded_points),
        notes=(payload.notes or "").strip() or None,
        graded_by=user.id,
    )
    snapped_pts = float(saved.get("awarded_points") or 0.0)
    now = datetime.utcnow()
    task.marker_points = snapped_pts
    task.status = "graded"
    task.graded_at = now

    # Idempotent pending wallet credit (converted to approved in M4 central approval)
    pending_key = f"pending:{task.id}"
    approved_key = f"approved:{task.id}"
    existing_tx = (
        await db.execute(
            select(MarkerWalletTransaction.id).where(
                MarkerWalletTransaction.idempotency_key.in_((pending_key, approved_key))
            )
        )
    ).scalar_one_or_none()
    rate_val = round(max(0.0, float(task.rate_azn or 0.0)), 4)
    if existing_tx is None and rate_val > 0:
        db.add(
            MarkerWalletTransaction(
                marker_user_id=user.id,
                tx_type="earning_pending",
                amount_azn=rate_val,
                task_assignment_id=task.id,
                exam_id=task.exam_id,
                subject_name=task.subject_name,
                question_count=1,
                rate_azn=rate_val,
                idempotency_key=pending_key,
                note=f"{_anon_code(task.id)} · Sual #{task.question_number} yoxlandı (təsdiq gözləyir)",
                created_by_id=user.id,
            )
        )

    await db.commit()

    # Recompute pending balance & find next pending task
    wallet_map = await _marker_wallet_summary_map(db)
    pending_bal = round(max(0.0, float(wallet_map.get(user.id, {}).get("pending", 0.0))), 2)

    my_tasks = list(
        (
            await db.execute(
                select(EssayTaskAssignment).where(
                    EssayTaskAssignment.marker_user_id == user.id,
                    EssayTaskAssignment.status.in_(("revision_requested", "assigned", "pending", "in_progress")),
                )
            )
        )
        .scalars()
        .all()
    )
    my_tasks.sort(key=_marker_task_sort_key)
    next_pending = next((t.id for t in my_tasks if t.id != task.id), None)

    return MarkerGradeTaskOut(
        task_id=task.id,
        status=task.status,
        awarded_points=snapped_pts,
        rate_azn=rate_val,
        pending_balance_azn=pending_bal,
        next_pending_task_id=next_pending,
    )


# ─────────────────────────────────────────────────────────────────────────────
# M4: Mərkəzi təsdiq, ödənişlər və maliyyə hesabatları
# ─────────────────────────────────────────────────────────────────────────────


async def _build_approval_row(
    task: EssayTaskAssignment,
    *,
    exam: Exam | None,
    course_name: str | None,
    raw: dict[str, Any],
    user_names: dict[int, str],
) -> ApprovalQueueItemOut:
    m_pts = task.marker_points if task.marker_points is not None else raw.get("awarded_points")
    a_pts = task.ai_points if task.ai_points is not None else raw.get("ai_suggested_points")
    diff = None
    if m_pts is not None and a_pts is not None:
        diff = round(abs(float(m_pts) - float(a_pts)), 3)
    return ApprovalQueueItemOut(
        task_id=task.id,
        anonymous_code=_anon_code(task.id),
        exam_id=task.exam_id,
        exam_title=exam.title if exam else f"İmtahan #{task.exam_id}",
        course_id=task.course_id or (exam.course_id if exam else None),
        course_name=course_name,
        item_id=task.item_id,
        source=str(raw.get("source") or ("online" if task.item_id.startswith("online:") else "paper")),
        question_number=int(task.question_number),
        subject_name=task.subject_name,
        grade_level=task.grade_level,
        student_name=str(raw.get("student_name") or ""),
        marker_user_id=task.marker_user_id,
        marker_name=user_names.get(task.marker_user_id) if task.marker_user_id else None,
        grading_mode=task.grading_mode or "marker",
        status=task.status or "graded",
        max_points=float(raw.get("max_points") or 1.0),
        scale=raw.get("scale"),
        marker_points=float(m_pts) if m_pts is not None else None,
        ai_points=float(a_pts) if a_pts is not None else None,
        approved_points=float(task.approved_points) if task.approved_points is not None else None,
        points_diff=diff,
        ai_status=raw.get("ai_status"),
        ai_confidence=raw.get("ai_confidence"),
        ai_reason=raw.get("ai_reason"),
        student_answer=raw.get("student_answer"),
        marker_notes=raw.get("notes"),
        review_notes=task.review_notes,
        rate_azn=round(float(task.rate_azn or 0.0), 4),
        has_crop=bool(raw.get("has_crop")),
        graded_at=task.graded_at,
        reviewed_at=task.reviewed_at,
        reviewed_by_name=user_names.get(task.reviewed_by_id) if task.reviewed_by_id else None,
    )


async def list_approval_queue(
    db: AsyncSession,
    access: OpenQuestionAccessOut,
    *,
    exam_id: int | None = None,
    course_id: int | None = None,
    marker_user_id: int | None = None,
    status: str | None = "graded",
    discrepancy_only: bool = False,
    limit: int = 300,
) -> list[ApprovalQueueItemOut]:
    q = select(EssayTaskAssignment)
    if access.allowed_course_ids:
        q = q.where(EssayTaskAssignment.course_id.in_(access.allowed_course_ids))
    if access.allowed_subjects:
        low_subs = [s.lower() for s in access.allowed_subjects]
        q = q.where(func.lower(EssayTaskAssignment.subject_name).in_(low_subs))
    if exam_id:
        q = q.where(EssayTaskAssignment.exam_id == exam_id)
    if course_id:
        q = q.where(EssayTaskAssignment.course_id == course_id)
    if marker_user_id:
        q = q.where(EssayTaskAssignment.marker_user_id == marker_user_id)
    if status and status != "all":
        if status == "approved":
            q = q.where(EssayTaskAssignment.status.in_(("approved", "published")))
        else:
            q = q.where(EssayTaskAssignment.status == status)

    q = q.order_by(
        EssayTaskAssignment.graded_at.desc().nullslast(),
        EssayTaskAssignment.id.desc(),
    ).limit(max(1, min(limit, 500)))

    tasks = list((await db.execute(q)).scalars().all())
    if not tasks:
        return []

    exam_ids = {t.exam_id for t in tasks}
    exams = {
        e.id: e
        for e in (await db.execute(select(Exam).where(Exam.id.in_(exam_ids)))).scalars().all()
    }
    course_ids = {e.course_id for e in exams.values() if e.course_id} | {t.course_id for t in tasks if t.course_id}
    courses: dict[int, str] = {}
    if course_ids:
        courses = {
            int(cid): str(name)
            for cid, name in (
                await db.execute(select(Course.id, Course.name).where(Course.id.in_(course_ids)))
            ).all()
        }

    uid_set = {t.marker_user_id for t in tasks if t.marker_user_id} | {
        t.reviewed_by_id for t in tasks if t.reviewed_by_id
    }
    user_names: dict[int, str] = {}
    if uid_set:
        user_names = {
            int(uid): str(fn or "")
            for uid, fn in (
                await db.execute(select(User.id, User.full_name).where(User.id.in_(uid_set)))
            ).all()
        }

    raw_by_exam: dict[int, dict[str, dict[str, Any]]] = {}
    for eid, ex in exams.items():
        items = await list_grading_items(db, ex)
        raw_by_exam[eid] = {str(it["item_id"]): it for it in items}

    out: list[ApprovalQueueItemOut] = []
    for t in tasks:
        ex = exams.get(t.exam_id)
        cid = t.course_id or (ex.course_id if ex else None)
        raw = raw_by_exam.get(t.exam_id, {}).get(t.item_id, {})
        row = await _build_approval_row(
            t,
            exam=ex,
            course_name=courses.get(cid) if cid else None,
            raw=raw,
            user_names=user_names,
        )
        if discrepancy_only:
            has_diff = row.points_diff is not None and row.points_diff > 0.01
            is_ai_flag = str(row.ai_status or "").lower() in ("doubtful", "mismatch", "error")
            if not (has_diff or is_ai_flag):
                continue
        out.append(row)
    return out


async def get_review_task_crop(
    db: AsyncSession,
    access: OpenQuestionAccessOut,
    task_id: int,
) -> bytes:
    task = await db.get(EssayTaskAssignment, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Tapşırıq tapılmadı")
    if access.allowed_course_ids and task.course_id not in access.allowed_course_ids:
        raise HTTPException(status_code=403, detail="Bu kursun tapşırığına giriş icazəniz yoxdur")

    source, source_pk, question_ref = parse_item_id(task.item_id)
    if source != "paper":
        raise HTTPException(status_code=404, detail="Bu cavab üçün şəkil yoxdur")
    row = await db.get(ScanResult, source_pk)
    if row is None:
        raise HTTPException(status_code=404, detail="Skan nəticəsi tapılmadı")
    session = await db.get(ScanSession, row.session_id)
    if session is None or session.exam_id != task.exam_id:
        raise HTTPException(status_code=404, detail="Skan nəticəsi tapılmadı")
    crops = row.essay_crops if isinstance(row.essay_crops, dict) else {}
    path = crops.get(str(question_ref))
    if not path:
        raise HTTPException(status_code=404, detail="Əlyazma şəkli tapılmadı")
    settings = get_settings()
    storage = StorageService()
    data = storage.get_bytes(settings.minio_bucket_uploads, path)
    if not data:
        raise HTTPException(status_code=404, detail="Əlyazma faylı tapılmadı")
    return data


async def _settle_approved_wallet_for_task(
    db: AsyncSession,
    task: EssayTaskAssignment,
    reviewer: User,
) -> float:
    """Tapşırıq təsdiqlənəndə pending qazancı silib idempotent təsdiqlənmiş qazanca köçürür."""
    if not task.marker_user_id:
        return 0.0
    rate_val = round(max(0.0, float(task.rate_azn or 0.0)), 4)
    if rate_val <= 0:
        return 0.0

    pending_key = f"pending:{task.id}"
    approved_key = f"approved:{task.id}"

    await db.execute(
        delete(MarkerWalletTransaction).where(MarkerWalletTransaction.idempotency_key == pending_key)
    )
    exists = (
        await db.execute(
            select(MarkerWalletTransaction.id).where(
                MarkerWalletTransaction.idempotency_key == approved_key
            )
        )
    ).scalar_one_or_none()
    if exists is not None:
        return 0.0

    db.add(
        MarkerWalletTransaction(
            marker_user_id=task.marker_user_id,
            tx_type="earning_approved",
            amount_azn=rate_val,
            task_assignment_id=task.id,
            exam_id=task.exam_id,
            subject_name=task.subject_name,
            question_count=1,
            rate_azn=rate_val,
            idempotency_key=approved_key,
            note=f"{_anon_code(task.id)} · Sual #{task.question_number} mərkəzi təsdiqləndi",
            created_by_id=reviewer.id,
        )
    )
    return rate_val


async def review_task_decision(
    db: AsyncSession,
    task_id: int,
    payload: ReviewTaskActionIn,
    reviewer: User,
    access: OpenQuestionAccessOut,
) -> ApprovalQueueItemOut:
    task = await db.get(EssayTaskAssignment, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Tapşırıq tapılmadı")
    if access.allowed_course_ids and task.course_id not in access.allowed_course_ids:
        raise HTTPException(status_code=403, detail="Bu kursun tapşırığını təsdiqləmək icazəniz yoxdur")

    exam = await db.get(Exam, task.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")

    now = datetime.utcnow()
    note_clean = (payload.review_notes or "").strip() or None

    if payload.action in ("approve", "edit_approve"):
        if payload.action == "edit_approve":
            if payload.approved_points is None:
                raise HTTPException(status_code=400, detail="Düzəliş üçün yekun bal daxil edilməlidir")
            target_pts = float(payload.approved_points)
        else:
            if payload.approved_points is not None:
                target_pts = float(payload.approved_points)
            elif task.marker_points is not None:
                target_pts = float(task.marker_points)
            elif task.ai_points is not None:
                target_pts = float(task.ai_points)
            else:
                raise HTTPException(status_code=400, detail="Təsdiqləmək üçün bal mövcud deyil")

        saved = await save_item_grade(
            db,
            exam,
            task.item_id,
            awarded_points=target_pts,
            notes=note_clean,
            graded_by=reviewer.id,
        )
        snapped = float(saved.get("awarded_points") or 0.0)
        task.approved_points = snapped
        task.status = "approved"
        task.reviewed_by_id = reviewer.id
        task.reviewed_at = now
        if note_clean:
            task.review_notes = note_clean

        await _settle_approved_wallet_for_task(db, task, reviewer)

    elif payload.action == "return_revision":
        task.status = "revision_requested"
        task.reviewed_by_id = reviewer.id
        task.reviewed_at = now
        task.review_notes = note_clean or "Yenidən yoxlama tələb olunur"
        if task.marker_user_id:
            db.add(
                MarkerNotification(
                    marker_user_id=task.marker_user_id,
                    kind="revision_requested",
                    title="Tapşırıq düzəlişə qaytarıldı",
                    body=f"{_anon_code(task.id)} · Sual #{task.question_number}: {task.review_notes}",
                    exam_id=task.exam_id,
                    task_id=task.id,
                )
            )

    elif payload.action == "reject":
        task.status = "rejected"
        task.reviewed_by_id = reviewer.id
        task.reviewed_at = now
        task.review_notes = note_clean or "Qiymətləndirmə rədd edildi"
        if task.marker_user_id:
            db.add(
                MarkerNotification(
                    marker_user_id=task.marker_user_id,
                    kind="task_rejected",
                    title="Tapşırıq rədd edildi",
                    body=f"{_anon_code(task.id)} · Sual #{task.question_number}: {task.review_notes}",
                    exam_id=task.exam_id,
                    task_id=task.id,
                )
            )

        # Pending qazancı sil; əgər artıq təsdiqlənmişdirsə audit üçün reversal yaz
        await db.execute(
            delete(MarkerWalletTransaction).where(
                MarkerWalletTransaction.idempotency_key == f"pending:{task.id}"
            )
        )
        if task.marker_user_id:
            approved_tx = (
                await db.execute(
                    select(MarkerWalletTransaction).where(
                        MarkerWalletTransaction.idempotency_key == f"approved:{task.id}"
                    )
                )
            ).scalar_one_or_none()
            rev_key = f"reversal:{task.id}"
            rev_exists = (
                await db.execute(
                    select(MarkerWalletTransaction.id).where(
                        MarkerWalletTransaction.idempotency_key == rev_key
                    )
                )
            ).scalar_one_or_none()
            if approved_tx is not None and rev_exists is None and float(approved_tx.amount_azn or 0) > 0:
                db.add(
                    MarkerWalletTransaction(
                        marker_user_id=task.marker_user_id,
                        tx_type="reversal",
                        amount_azn=float(approved_tx.amount_azn),
                        task_assignment_id=task.id,
                        exam_id=task.exam_id,
                        subject_name=task.subject_name,
                        question_count=1,
                        rate_azn=float(approved_tx.rate_azn or 0.0),
                        idempotency_key=rev_key,
                        note=f"{_anon_code(task.id)} rədd edildi — qazanc geri alındı",
                        created_by_id=reviewer.id,
                    )
                )

    await db.commit()
    await db.refresh(task)

    course_name = None
    cid = task.course_id or exam.course_id
    if cid:
        c = await db.get(Course, cid)
        if c:
            course_name = c.name
    raw_items = await list_grading_items(db, exam)
    raw = next((it for it in raw_items if str(it["item_id"]) == task.item_id), {})
    uids = {u for u in (task.marker_user_id, task.reviewed_by_id) if u}
    user_names = (
        {
            int(uid): str(fn or "")
            for uid, fn in (
                await db.execute(select(User.id, User.full_name).where(User.id.in_(uids)))
            ).all()
        }
        if uids
        else {}
    )
    return await _build_approval_row(
        task,
        exam=exam,
        course_name=course_name,
        raw=raw,
        user_names=user_names,
    )


async def bulk_approve_tasks(
    db: AsyncSession,
    payload: BulkApproveTasksIn,
    reviewer: User,
    access: OpenQuestionAccessOut,
) -> BulkApproveTasksOut:
    tasks = list(
        (
            await db.execute(
                select(EssayTaskAssignment).where(EssayTaskAssignment.id.in_(payload.task_ids))
            )
        )
        .scalars()
        .all()
    )
    exam_ids = {t.exam_id for t in tasks}
    exams = {
        e.id: e
        for e in (await db.execute(select(Exam).where(Exam.id.in_(exam_ids)))).scalars().all()
    }
    now = datetime.utcnow()
    note_clean = (payload.review_notes or "").strip() or None

    approved_cnt = 0
    skipped_cnt = 0
    credited = 0.0

    for t in tasks:
        if access.allowed_course_ids and t.course_id not in access.allowed_course_ids:
            skipped_cnt += 1
            continue
        if (t.status or "") in ("approved", "published"):
            skipped_cnt += 1
            continue
        pts = t.marker_points if t.marker_points is not None else t.ai_points
        ex = exams.get(t.exam_id)
        if pts is None or ex is None:
            skipped_cnt += 1
            continue
        saved = await save_item_grade(
            db,
            ex,
            t.item_id,
            awarded_points=float(pts),
            notes=note_clean,
            graded_by=reviewer.id,
        )
        t.approved_points = float(saved.get("awarded_points") or 0.0)
        t.status = "approved"
        t.reviewed_by_id = reviewer.id
        t.reviewed_at = now
        if note_clean:
            t.review_notes = note_clean
        credited += await _settle_approved_wallet_for_task(db, t, reviewer)
        approved_cnt += 1

    await db.commit()
    return BulkApproveTasksOut(
        approved_count=approved_cnt,
        skipped_count=skipped_cnt,
        total_credited_azn=round(credited, 2),
        message=f"{approved_cnt} tapşırıq təsdiqləndi ({round(credited, 2):.2f} ₼ marker balansına keçirildi).",
    )


async def build_finance_overview(
    db: AsyncSession,
    access: OpenQuestionAccessOut,
) -> FinanceOverviewOut:
    profiles = list((await db.execute(select(MarkerProfile))).scalars().all())
    wallet_map = await _marker_wallet_summary_map(db)

    # All users who have either a MarkerProfile or wallet transactions or tasks
    task_q = select(EssayTaskAssignment)
    if access.allowed_course_ids:
        task_q = task_q.where(EssayTaskAssignment.course_id.in_(access.allowed_course_ids))
    all_tasks = list((await db.execute(task_q)).scalars().all())

    marker_task_stats: dict[int, dict[str, int]] = {}
    course_stats: dict[int | None, dict[str, Any]] = {}
    for t in all_tasks:
        st = t.status or "pending"
        if t.marker_user_id:
            b = marker_task_stats.setdefault(
                int(t.marker_user_id), {"graded": 0, "approved": 0, "pending_approval": 0}
            )
            if st == "graded":
                b["graded"] += 1
                b["pending_approval"] += 1
            elif st in ("approved", "published"):
                b["graded"] += 1
                b["approved"] += 1
        cb = course_stats.setdefault(
            t.course_id,
            {"total": 0, "approved": 0, "pending": 0, "cost": 0.0},
        )
        cb["total"] += 1
        if st in ("approved", "published"):
            cb["approved"] += 1
            cb["cost"] += float(t.rate_azn or 0.0)
        elif st in ("pending", "assigned", "in_progress", "graded", "revision_requested"):
            cb["pending"] += 1

    profile_by_uid = {p.user_id: p for p in profiles}
    all_marker_uids = set(profile_by_uid.keys()) | set(wallet_map.keys()) | set(marker_task_stats.keys())
    users_by_id: dict[int, User] = {}
    if all_marker_uids:
        users_by_id = {
            u.id: u
            for u in (
                await db.execute(select(User).where(User.id.in_(all_marker_uids)))
            )
            .scalars()
            .all()
        }

    marker_rows: list[MarkerFinanceRowOut] = []
    tot_pending = 0.0
    tot_approved = 0.0
    tot_paid = 0.0
    tot_payable = 0.0

    for uid in sorted(all_marker_uids):
        u = users_by_id.get(uid)
        if u is None:
            continue
        p = profile_by_uid.get(uid)
        w = wallet_map.get(uid, {"pending": 0.0, "approved": 0.0, "paid": 0.0})
        st_b = marker_task_stats.get(uid, {"graded": 0, "approved": 0, "pending_approval": 0})
        pend = round(max(0.0, float(w.get("pending", 0.0))), 2)
        appr = round(max(0.0, float(w.get("approved", 0.0))), 2)
        paid = round(max(0.0, float(w.get("paid", 0.0))), 2)
        payable = round(max(0.0, appr - paid), 2)

        tot_pending += pend
        tot_approved += appr
        tot_paid += paid
        tot_payable += payable

        marker_rows.append(
            MarkerFinanceRowOut(
                marker_user_id=uid,
                full_name=u.full_name,
                email=u.email,
                subjects=list(p.subjects_json or []) if p else [],
                default_rate_azn=float(p.default_rate_azn or 0.03) if p else 0.03,
                graded_count=st_b["graded"],
                approved_count=st_b["approved"],
                pending_approval_count=st_b["pending_approval"],
                pending_balance_azn=pend,
                approved_total_azn=appr,
                paid_out_azn=paid,
                payable_balance_azn=payable,
            )
        )
    marker_rows.sort(key=lambda r: (-r.payable_balance_azn, -r.approved_total_azn, r.full_name.lower()))

    cids = {cid for cid in course_stats.keys() if cid is not None}
    course_names: dict[int, str] = {}
    if cids:
        course_names = {
            int(cid): str(name)
            for cid, name in (
                await db.execute(select(Course.id, Course.name).where(Course.id.in_(cids)))
            ).all()
        }
    by_course = [
        FinanceCourseSummaryOut(
            course_id=cid,
            course_name=course_names.get(cid, "Ümumi / kurssuz") if cid else "Ümumi / kurssuz",
            total_tasks=b["total"],
            approved_tasks=b["approved"],
            pending_tasks=b["pending"],
            total_cost_azn=round(float(b["cost"]), 2),
        )
        for cid, b in course_stats.items()
    ]
    by_course.sort(key=lambda c: (-c.total_cost_azn, -c.total_tasks))

    tx_rows = list(
        (
            await db.execute(
                select(MarkerWalletTransaction)
                .order_by(MarkerWalletTransaction.created_at.desc(), MarkerWalletTransaction.id.desc())
                .limit(100)
            )
        )
        .scalars()
        .all()
    )
    tx_eids = {tx.exam_id for tx in tx_rows if tx.exam_id}
    exam_titles: dict[int, str] = {}
    if tx_eids:
        exam_titles = {
            int(eid): str(title or "")
            for eid, title in (
                await db.execute(select(Exam.id, Exam.title).where(Exam.id.in_(tx_eids)))
            ).all()
        }
    tx_uids = {tx.marker_user_id for tx in tx_rows if tx.marker_user_id not in users_by_id}
    if tx_uids:
        for u in (await db.execute(select(User).where(User.id.in_(tx_uids)))).scalars().all():
            users_by_id[u.id] = u

    recent_tx = [
        MarkerWalletTxOut(
            id=tx.id,
            marker_user_id=tx.marker_user_id,
            marker_name=users_by_id[tx.marker_user_id].full_name if tx.marker_user_id in users_by_id else None,
            tx_type=tx.tx_type,
            amount_azn=round(float(tx.amount_azn or 0.0), 4),
            exam_id=tx.exam_id,
            exam_title=exam_titles.get(tx.exam_id) if tx.exam_id else None,
            subject_name=tx.subject_name,
            question_count=int(tx.question_count or 1),
            rate_azn=round(float(tx.rate_azn or 0.0), 4),
            note=tx.note,
            created_at=tx.created_at,
        )
        for tx in tx_rows
    ]

    return FinanceOverviewOut(
        total_pending_azn=round(tot_pending, 2),
        total_approved_azn=round(tot_approved, 2),
        total_paid_azn=round(tot_paid, 2),
        total_payable_azn=round(tot_payable, 2),
        markers=marker_rows,
        by_course=by_course,
        recent_transactions=recent_tx,
    )


async def create_marker_payout(
    db: AsyncSession,
    payload: CreateMarkerPayoutIn,
    actor: User,
) -> CreateMarkerPayoutOut:
    marker_user = await db.get(User, payload.marker_user_id)
    if marker_user is None:
        raise HTTPException(status_code=404, detail="Marker istifadəçisi tapılmadı")

    wallet_map = await _marker_wallet_summary_map(db)
    w = wallet_map.get(payload.marker_user_id, {"pending": 0.0, "approved": 0.0, "paid": 0.0})
    payable = round(max(0.0, float(w.get("approved", 0.0)) - float(w.get("paid", 0.0))), 2)
    amt = round(float(payload.amount_azn), 2)
    if amt <= 0:
        raise HTTPException(status_code=400, detail="Ödəniş məbləği müsbət olmalıdır")
    if amt > payable + 0.005:
        raise HTTPException(
            status_code=400,
            detail=f"Ödəniş məbləği təsdiqlənmiş qalıqdan ({payable:.2f} ₼) çox ola bilməz",
        )

    tx = MarkerWalletTransaction(
        marker_user_id=payload.marker_user_id,
        tx_type="payout",
        amount_azn=amt,
        question_count=0,
        rate_azn=0.0,
        note=(payload.note or "").strip() or f"{marker_user.full_name} üçün balans ödənişi",
        created_by_id=actor.id,
    )
    db.add(tx)
    db.add(
        MarkerNotification(
            marker_user_id=payload.marker_user_id,
            kind="payout_completed",
            title="Balans ödənişi edildi",
            body=f"Hesabınızdan {amt:.2f} ₼ ödəniş qeydə alındı. Qeyd: {tx.note}",
        )
    )
    await db.commit()
    await db.refresh(tx)

    remaining = round(max(0.0, payable - amt), 2)
    return CreateMarkerPayoutOut(
        tx_id=tx.id,
        marker_user_id=payload.marker_user_id,
        amount_azn=amt,
        remaining_payable_azn=remaining,
        message=f"{marker_user.full_name} üçün {amt:.2f} ₼ ödəniş qeydə alındı.",
    )


async def mark_marker_notifications_read(
    db: AsyncSession,
    user: User,
    payload: MarkNotificationsReadIn,
) -> dict[str, int]:
    q = select(MarkerNotification).where(
        MarkerNotification.marker_user_id == user.id,
        MarkerNotification.is_read.is_(False),
    )
    if payload.notification_id is not None:
        q = q.where(MarkerNotification.id == payload.notification_id)
    rows = list((await db.execute(q)).scalars().all())
    for n in rows:
        n.is_read = True
    await db.commit()
    return {"marked_read": len(rows)}


async def list_exam_publish_readiness(
    db: AsyncSession,
    access: OpenQuestionAccessOut,
) -> list[ExamPublishReadinessOut]:
    q = select(EssayTaskAssignment)
    if access.allowed_course_ids:
        q = q.where(EssayTaskAssignment.course_id.in_(access.allowed_course_ids))
    tasks = list((await db.execute(q)).scalars().all())
    if not tasks:
        return []

    by_exam: dict[int, dict[str, int]] = {}
    for t in tasks:
        b = by_exam.setdefault(t.exam_id, {"total": 0, "approved": 0, "published": 0, "pending": 0})
        b["total"] += 1
        st = t.status or "pending"
        if st == "published":
            b["published"] += 1
            b["approved"] += 1
        elif st == "approved":
            b["approved"] += 1
        else:
            b["pending"] += 1

    exams = {
        e.id: e
        for e in (
            await db.execute(select(Exam).where(Exam.id.in_(by_exam.keys())).order_by(Exam.id.desc()))
        )
        .scalars()
        .all()
    }
    cids = {e.course_id for e in exams.values() if e.course_id}
    courses: dict[int, str] = {}
    if cids:
        courses = {
            int(cid): str(name)
            for cid, name in (
                await db.execute(select(Course.id, Course.name).where(Course.id.in_(cids)))
            ).all()
        }

    out: list[ExamPublishReadinessOut] = []
    for eid, ex in exams.items():
        b = by_exam[eid]
        st = ex.essay_grading_status or "in_review"
        can_pub = b["total"] > 0 and b["pending"] == 0 and st != "submitted"
        out.append(
            ExamPublishReadinessOut(
                exam_id=eid,
                exam_title=ex.title,
                course_name=courses.get(ex.course_id) if ex.course_id else None,
                total_tasks=b["total"],
                approved_tasks=b["approved"],
                published_tasks=b["published"],
                pending_tasks=b["pending"],
                essay_grading_status=st,
                essay_results_submitted_at=ex.essay_results_submitted_at,
                can_publish=can_pub,
            )
        )
    out.sort(key=lambda r: (0 if r.can_publish else (1 if r.essay_grading_status != "submitted" else 2), -r.exam_id))
    return out


async def publish_exam_open_results(
    db: AsyncSession,
    exam_id: int,
    actor: User,
    access: OpenQuestionAccessOut,
) -> PublishExamResultsOut:
    exam = await db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")
    if access.allowed_course_ids and exam.course_id not in access.allowed_course_ids:
        raise HTTPException(status_code=403, detail="Bu imtahanın nəticələrini yayımlamaq icazəniz yoxdur")

    tasks = list(
        (await db.execute(select(EssayTaskAssignment).where(EssayTaskAssignment.exam_id == exam_id)))
        .scalars()
        .all()
    )
    unapproved = [t for t in tasks if (t.status or "pending") not in ("approved", "published")]
    if unapproved:
        raise HTTPException(
            status_code=400,
            detail=f"Yayımlamaq üçün bütün tapşırıqlar təsdiqlənməlidir ({len(unapproved)} təsdiqlənməmiş cavab qalıb)",
        )

    res = await submit_essay_results(db, exam, actor.id)
    pub_cnt = 0
    for t in tasks:
        if t.status != "published":
            t.status = "published"
            pub_cnt += 1
    await db.commit()
    return PublishExamResultsOut(
        exam_id=exam.id,
        published_tasks=pub_cnt,
        essay_grading_status=str(res.get("essay_grading_status") or "submitted"),
        message=f"«{exam.title}» imtahanının açıq sual nəticələri yayımlandı ({pub_cnt} tapşırıq).",
    )


async def export_finance_csv(
    db: AsyncSession,
    access: OpenQuestionAccessOut,
    *,
    kind: str = "markers",
) -> tuple[str, bytes]:
    overview = await build_finance_overview(db, access)
    buf = io.StringIO()
    writer = csv.writer(buf)

    if kind == "courses":
        filename = "aciq-suallar-kurs-xercleri.csv"
        writer.writerow(["Kurs", "Cemi tapsiriq", "Tesdiqlenib", "Davam edir", "Tesdiqlenmis xerc (AZN)"])
        for c in overview.by_course:
            writer.writerow([c.course_name, c.total_tasks, c.approved_tasks, c.pending_tasks, f"{c.total_cost_azn:.2f}"])
    elif kind == "transactions":
        filename = "aciq-suallar-emeliyyatlar.csv"
        writer.writerow(["Tarix", "Marker", "Nov", "Imtahan", "Fenn", "Mebleg (AZN)", "Qeyd"])
        for tx in overview.recent_transactions:
            writer.writerow([
                tx.created_at.strftime("%Y-%m-%d %H:%M"),
                tx.marker_name or f"#{tx.marker_user_id or ''}",
                tx.tx_type,
                tx.exam_title or "",
                tx.subject_name or "",
                f"{tx.amount_azn:.2f}",
                tx.note or "",
            ])
    else:
        filename = "aciq-suallar-marker-balanslari.csv"
        writer.writerow([
            "Marker",
            "Email",
            "Fennler",
            "Yoxlanan",
            "Tesdiqlenen",
            "Gozleyen balans (AZN)",
            "Tesdiqlenmis cemi (AZN)",
            "Odenilmis (AZN)",
            "Odenilecek qaliq (AZN)",
        ])
        for m in overview.markers:
            writer.writerow([
                m.full_name,
                m.email,
                ", ".join(m.subjects),
                m.graded_count,
                m.approved_count,
                f"{m.pending_balance_azn:.2f}",
                f"{m.approved_total_azn:.2f}",
                f"{m.paid_out_azn:.2f}",
                f"{m.payable_balance_azn:.2f}",
            ])

    # UTF-8 BOM ensures Excel renders Azerbaijani letters cleanly
    return filename, ("\ufeff" + buf.getvalue()).encode("utf-8")
