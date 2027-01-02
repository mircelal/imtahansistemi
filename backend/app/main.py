from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.config import get_settings
from app.limiter import limiter
from app.middleware.request_logger import RequestLoggerMiddleware
from app.routers import (
    admin_course_exam_sales,
    admin_notifications,
    admin_storage,
    admin_ticket_orders,
    ai_brain,
    ai_brain_books,
    ai_brain_samples,
    ai_brain_sources,
    ai_brain_telegram,
    ai_brain_sets,
    ai_brain_tests,
    booklet_sales,
    certificates,
    course_booklets,
    course_exams,
    course_exam_sales,
    course_rooms,
    answer_sheet_presets,
    answer_sheet_stocks,
    answer_edits,
    answer_sheets,
    auth,
    bonuses,
    content,
    courses,
    dashboard,
    exam_scoring_profiles,
    exam_sessions,
    exam_topics,
    exam_types,
    exams,
    essay_grading,
    finance,
    online_booklet,
    online_exams,
    open_questions,
    operator_tickets,
    payments,
    public_info,
    public_results,
    question_bank,
    question_media,
    questions,
    regions,
    reports,
    scans,
    scoring_formula_presets,
    settings as settings_router,
    student_marketplace,
    student_portal,
    student_self_check,
    students_admin,
    system_brain,
    tickets,
    users,
)

cfg = get_settings()

app = FastAPI(title=cfg.project_name)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)
app.add_middleware(RequestLoggerMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cfg.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(student_portal.router)
app.include_router(student_marketplace.router)
app.include_router(regions.router)
app.include_router(operator_tickets.router)
app.include_router(settings_router.router)
app.include_router(settings_router.admin_settings_router)
app.include_router(users.router)
app.include_router(courses.router)
app.include_router(dashboard.router)
app.include_router(questions.router)
app.include_router(online_booklet.router)
app.include_router(course_booklets.router)
app.include_router(course_exams.router)
app.include_router(student_self_check.router)
app.include_router(question_media.router)
app.include_router(question_bank.router)
app.include_router(ai_brain.router)
app.include_router(ai_brain_books.router)
app.include_router(ai_brain_sources.router)
app.include_router(ai_brain_samples.router)
app.include_router(ai_brain_telegram.router)
app.include_router(ai_brain_tests.router)
app.include_router(ai_brain_sets.router)
app.include_router(system_brain.router)
app.include_router(booklet_sales.router)
app.include_router(course_exam_sales.router)
app.include_router(course_rooms.router)
app.include_router(admin_course_exam_sales.router)
app.include_router(exams.router)
app.include_router(essay_grading.admin_router)
app.include_router(essay_grading.teacher_router)
app.include_router(open_questions.router)
app.include_router(exam_sessions.router)
app.include_router(exam_topics.router)
app.include_router(online_exams.router)
app.include_router(online_exams.admin_router)
app.include_router(exam_scoring_profiles.router)
app.include_router(exam_types.router)
app.include_router(scoring_formula_presets.router)
app.include_router(answer_sheet_presets.router)
app.include_router(answer_sheet_stocks.router)
app.include_router(answer_sheets.router)
app.include_router(scans.router)
app.include_router(answer_edits.router)
app.include_router(reports.router)
app.include_router(tickets.router)
app.include_router(tickets.public_router)
app.include_router(public_results.router)
app.include_router(public_info.router)
app.include_router(admin_ticket_orders.router)
app.include_router(admin_ticket_orders.catalog_router)
app.include_router(admin_storage.router)
app.include_router(finance.router)
app.include_router(payments.router)
app.include_router(students_admin.router)
app.include_router(content.router)
app.include_router(admin_notifications.router)
app.include_router(bonuses.admin_router)
app.include_router(bonuses.student_router)
app.include_router(certificates.student_router)
app.include_router(certificates.router)
app.include_router(certificates.public_router)


@app.on_event("startup")
async def _sync_exams_to_score_rules() -> None:
    import asyncio

    from app.services.exam_rule_sync import run_startup_sync

    app.state.rule_sync_task = asyncio.create_task(run_startup_sync())


@app.on_event("startup")
async def _start_certificate_sync() -> None:
    import asyncio

    from app.services.certificates import run_certificate_loop

    app.state.certificate_task = asyncio.create_task(run_certificate_loop())


@app.on_event("startup")
async def _start_book_reader() -> None:
    import asyncio

    from app.services.ai_brain_books import run_book_loop

    app.state.book_task = asyncio.create_task(run_book_loop())


@app.get("/health")
@limiter.limit("120/minute")
async def health(request: Request):
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}
