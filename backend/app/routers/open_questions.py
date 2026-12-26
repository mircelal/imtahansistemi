"""Açıq suallar modulu (M1) API router-i."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user, require_roles
from app.models.entities import User, UserRole
from app.schemas.open_questions import (
    AiOverviewOut,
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
    ExamPublishReadinessOut,
    FinanceOverviewOut,
    MarkNotificationsReadIn,
    MarkerCabinetSummaryOut,
    MarkerGradeTaskIn,
    MarkerGradeTaskOut,
    MarkerProfileCreateIn,
    MarkerProfileOut,
    MarkerProfileUpdateIn,
    MarkerTaskDetailOut,
    MarkerTaskListItemOut,
    OpenQuestionAccessOut,
    OpenQuestionCourseExamOut,
    OpenQuestionCourseOut,
    OpenQuestionDashboardOut,
    PublishExamResultsOut,
    ReassignTaskIn,
    ReviewTaskActionIn,
    RunAiGradingIn,
    RunAiGradingOut,
)
from app.services.open_questions import (
    build_ai_overview,
    build_dashboard,
    build_finance_overview,
    bulk_approve_tasks,
    configure_exam_grading,
    create_essay_operator,
    create_marker,
    create_marker_payout,
    distribute_tasks,
    export_finance_csv,
    get_marker_cabinet,
    get_my_marker_task_crop,
    get_my_marker_task_detail,
    get_review_task_crop,
    grade_my_marker_task,
    list_approval_queue,
    list_course_open_exams,
    list_courses_with_open_exams,
    list_essay_operators,
    list_exam_publish_readiness,
    list_markers,
    list_my_marker_tasks,
    list_tasks,
    mark_marker_notifications_read,
    publish_exam_open_results,
    reassign_task,
    resolve_open_question_access,
    review_task_decision,
    run_exam_ai_grading,
    update_essay_operator,
    update_marker,
)

router = APIRouter(prefix="/api/open-questions", tags=["open-questions"])


async def _require_hub_access(db: AsyncSession, user: User) -> OpenQuestionAccessOut:
    access = await resolve_open_question_access(db, user)
    if not (access.is_admin or access.is_manager or access.is_operator):
        raise HTTPException(status_code=403, detail="Açıq suallar idarəetmə panelinə giriş icazəniz yoxdur")
    return access


@router.get("/me/access", response_model=OpenQuestionAccessOut)
async def get_my_open_question_access(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return await resolve_open_question_access(db, user)


@router.get("/dashboard", response_model=OpenQuestionDashboardOut)
async def get_open_question_dashboard(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    return await build_dashboard(db, access)


@router.get("/courses", response_model=list[OpenQuestionCourseOut])
async def get_open_question_courses(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    if not access.can_view_courses:
        raise HTTPException(status_code=403, detail="Kurslara baxış icazəniz yoxdur")
    return await list_courses_with_open_exams(db, access)


@router.get("/courses/{course_id}/exams", response_model=list[OpenQuestionCourseExamOut])
async def get_open_question_course_exams(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    if not access.can_view_courses:
        raise HTTPException(status_code=403, detail="Kurs imtahanlarına baxış icazəniz yoxdur")
    return await list_course_open_exams(db, course_id, access)


@router.post("/exams/{exam_id}/configure-grading", response_model=ConfigureExamGradingOut)
async def post_configure_exam_grading(
    exam_id: int,
    payload: ConfigureExamGradingIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    if not access.can_assign_tasks:
        raise HTTPException(status_code=403, detail="Yoxlama təyin etmək icazəniz yoxdur")
    return await configure_exam_grading(db, exam_id, payload, user, access)


@router.get("/markers", response_model=list[MarkerProfileOut])
async def get_markers(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    if not (access.is_admin or access.is_manager or access.can_manage_markers or access.can_assign_tasks):
        raise HTTPException(status_code=403, detail="Marker siyahısına baxış icazəniz yoxdur")
    return await list_markers(db)


@router.post("/markers", response_model=MarkerProfileOut)
async def post_create_marker(
    payload: MarkerProfileCreateIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    if not (access.is_admin or access.can_manage_markers):
        raise HTTPException(status_code=403, detail="Marker profili yaratmaq icazəniz yoxdur")
    return await create_marker(db, payload, user)


@router.patch("/markers/{marker_id}", response_model=MarkerProfileOut)
async def patch_update_marker(
    marker_id: int,
    payload: MarkerProfileUpdateIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    if not (access.is_admin or access.can_manage_markers):
        raise HTTPException(status_code=403, detail="Marker profilini yeniləmək icazəniz yoxdur")
    return await update_marker(db, marker_id, payload)


@router.get("/operators", response_model=list[EssayOperatorOut])
async def get_essay_operators(
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_roles(UserRole.ADMIN)),
):
    return await list_essay_operators(db)


@router.post("/operators", response_model=EssayOperatorOut)
async def post_create_essay_operator(
    payload: EssayOperatorCreateIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN)),
):
    return await create_essay_operator(db, payload, user)


@router.patch("/operators/{operator_id}", response_model=EssayOperatorOut)
async def patch_update_essay_operator(
    operator_id: int,
    payload: EssayOperatorUpdateIn,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_roles(UserRole.ADMIN)),
):
    return await update_essay_operator(db, operator_id, payload)


@router.get("/tasks", response_model=list[EssayTaskItemOut])
async def get_open_question_tasks(
    exam_id: int | None = None,
    course_id: int | None = None,
    subject_name: str | None = None,
    marker_user_id: int | None = None,
    status: str | None = None,
    limit: int = 200,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    return await list_tasks(
        db,
        access,
        exam_id=exam_id,
        course_id=course_id,
        subject_name=subject_name,
        marker_user_id=marker_user_id,
        status=status,
        limit=limit,
    )


@router.post("/tasks/distribute", response_model=DistributeTasksOut)
async def post_distribute_tasks(
    payload: DistributeTasksIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    if not access.can_assign_tasks:
        raise HTTPException(status_code=403, detail="İş bölgüsü aparmaq icazəniz yoxdur")
    return await distribute_tasks(db, payload, user, access)


@router.patch("/tasks/{task_id}/reassign", response_model=EssayTaskItemOut)
async def patch_reassign_task(
    task_id: int,
    payload: ReassignTaskIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    if not access.can_assign_tasks:
        raise HTTPException(status_code=403, detail="Tapşırığı dəyişmək icazəniz yoxdur")
    return await reassign_task(db, task_id, payload, user, access)


@router.get("/ai/overview", response_model=AiOverviewOut)
async def get_ai_overview(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    return await build_ai_overview(db, access)


@router.post("/ai/run/{exam_id}", response_model=RunAiGradingOut)
async def post_run_ai_grading(
    exam_id: int,
    payload: RunAiGradingIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    if not access.can_assign_tasks:
        raise HTTPException(status_code=403, detail="AI yoxlamasını başlatmaq icazəniz yoxdur")
    return await run_exam_ai_grading(db, exam_id, payload, access)


# ─────────────────────────────────────────────────────────────────────────────
# M3: Marker şəxsi kabineti və anonim yoxlama endpoint-ləri
# ─────────────────────────────────────────────────────────────────────────────


async def _require_marker_access(db: AsyncSession, user: User) -> OpenQuestionAccessOut:
    access = await resolve_open_question_access(db, user)
    if not (
        access.is_marker
        or access.is_admin
        or access.is_manager
        or user.role == UserRole.TEACHER
    ):
        raise HTTPException(status_code=403, detail="Marker kabinetinə giriş icazəniz yoxdur")
    return access


@router.get("/marker/cabinet", response_model=MarkerCabinetSummaryOut)
async def get_my_marker_cabinet(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_marker_access(db, user)
    return await get_marker_cabinet(db, user)


@router.get("/marker/tasks", response_model=list[MarkerTaskListItemOut])
async def get_my_marker_tasks_endpoint(
    status: str | None = None,
    subject_name: str | None = None,
    exam_id: int | None = None,
    limit: int = 300,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_marker_access(db, user)
    return await list_my_marker_tasks(
        db,
        user,
        status=status,
        subject_name=subject_name,
        exam_id=exam_id,
        limit=limit,
    )


@router.get("/marker/tasks/{task_id}", response_model=MarkerTaskDetailOut)
async def get_my_marker_task_detail_endpoint(
    task_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_marker_access(db, user)
    return await get_my_marker_task_detail(db, user, task_id)


@router.get("/marker/tasks/{task_id}/crop")
async def get_my_marker_task_crop_endpoint(
    task_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_marker_access(db, user)
    data = await get_my_marker_task_crop(db, user, task_id)
    return Response(content=data, media_type="image/jpeg")


@router.post("/marker/tasks/{task_id}/grade", response_model=MarkerGradeTaskOut)
async def post_grade_my_marker_task(
    task_id: int,
    payload: MarkerGradeTaskIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_marker_access(db, user)
    return await grade_my_marker_task(db, user, task_id, payload)


# ─────────────────────────────────────────────────────────────────────────────
# M4: Mərkəzi təsdiq, ödənişlər və maliyyə hesabatları endpoint-ləri
# ─────────────────────────────────────────────────────────────────────────────


@router.get("/approvals", response_model=list[ApprovalQueueItemOut])
async def get_approval_queue_endpoint(
    exam_id: int | None = None,
    course_id: int | None = None,
    marker_user_id: int | None = None,
    status: str | None = "graded",
    discrepancy_only: bool = False,
    limit: int = 300,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    if not access.can_approve_results:
        raise HTTPException(status_code=403, detail="Mərkəzi təsdiq icazəniz yoxdur")
    return await list_approval_queue(
        db,
        access,
        exam_id=exam_id,
        course_id=course_id,
        marker_user_id=marker_user_id,
        status=status,
        discrepancy_only=discrepancy_only,
        limit=limit,
    )


@router.get("/approvals/{task_id}/crop")
async def get_approval_task_crop_endpoint(
    task_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    if not access.can_approve_results:
        raise HTTPException(status_code=403, detail="Mərkəzi təsdiq icazəniz yoxdur")
    data = await get_review_task_crop(db, access, task_id)
    return Response(content=data, media_type="image/jpeg")


@router.post("/approvals/{task_id}/decision", response_model=ApprovalQueueItemOut)
async def post_approval_task_decision(
    task_id: int,
    payload: ReviewTaskActionIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    if not access.can_approve_results:
        raise HTTPException(status_code=403, detail="Mərkəzi təsdiq icazəniz yoxdur")
    return await review_task_decision(db, task_id, payload, user, access)


@router.post("/approvals/bulk-approve", response_model=BulkApproveTasksOut)
async def post_bulk_approve_tasks(
    payload: BulkApproveTasksIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    if not access.can_approve_results:
        raise HTTPException(status_code=403, detail="Mərkəzi təsdiq icazəniz yoxdur")
    return await bulk_approve_tasks(db, payload, user, access)


@router.get("/finance/overview", response_model=FinanceOverviewOut)
async def get_finance_overview_endpoint(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    if not (access.can_view_finance or access.can_pay_markers):
        raise HTTPException(status_code=403, detail="Maliyyə hesabatlarına giriş icazəniz yoxdur")
    return await build_finance_overview(db, access)


@router.post("/finance/payouts", response_model=CreateMarkerPayoutOut)
async def post_create_marker_payout(
    payload: CreateMarkerPayoutIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    if not access.can_pay_markers:
        raise HTTPException(status_code=403, detail="Markerlərə ödəniş etmək icazəniz yoxdur")
    return await create_marker_payout(db, payload, user)


@router.get("/finance/export.csv")
async def get_finance_export_csv(
    kind: str = "markers",
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    if not (access.can_view_finance or access.can_pay_markers):
        raise HTTPException(status_code=403, detail="Maliyyə ixracına icazəniz yoxdur")
    filename, content = await export_finance_csv(db, access, kind=kind)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/marker/notifications/read")
async def post_mark_marker_notifications_read(
    payload: MarkNotificationsReadIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_marker_access(db, user)
    return await mark_marker_notifications_read(db, user, payload)


@router.get("/approvals/exams-readiness", response_model=list[ExamPublishReadinessOut])
async def get_approval_exams_readiness(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    if not access.can_approve_results:
        raise HTTPException(status_code=403, detail="Mərkəzi təsdiq icazəniz yoxdur")
    return await list_exam_publish_readiness(db, access)


@router.post("/exams/{exam_id}/publish-results", response_model=PublishExamResultsOut)
async def post_publish_exam_open_results(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = await _require_hub_access(db, user)
    if not access.can_approve_results:
        raise HTTPException(status_code=403, detail="Nəticələri yayımlamaq icazəniz yoxdur")
    return await publish_exam_open_results(db, exam_id, user, access)
