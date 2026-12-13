"""İmtahan təqvimi və bitəndən sonra məzmun kilidi."""

from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException

from app.models.entities import Exam
from app.services.datetime_utils import format_baku, utc_now_naive


def effective_exam_end(exam: Exam) -> datetime | None:
    """Bitmə vaxtı: ends_at, yoxdursa planned günün sonu (legacy)."""
    if exam.ends_at is not None:
        return exam.ends_at
    if exam.scheduled_at is not None:
        return exam.scheduled_at.replace(hour=23, minute=59, second=59, microsecond=0)
    return None


def _is_anytime_online(exam: Exam) -> bool:
    mode = (exam.delivery_mode or "").strip().lower()
    tm = (getattr(exam, "timing_mode", None) or "sync").strip().lower()
    return mode in ("online", "hybrid") and tm == "flexible" and exam.scheduled_at is None


def exam_lifecycle_status(exam: Exam, *, now: datetime | None = None) -> str:
    """draft | scheduled | live | ended"""
    now = now or utc_now_naive()
    start = exam.scheduled_at
    end = effective_exam_end(exam)
    # Vaxtsız onlayn: aktivdirsə həmişə live (istəyəndə giriş)
    if start is None and end is None:
        if _is_anytime_online(exam) and exam.is_active:
            return "live"
        mode = (exam.delivery_mode or "").strip().lower()
        if mode not in ("online", "hybrid") and exam.is_active:
            return "live"
        return "draft"
    if start is None and end is not None:
        # Yalnız son tarix (vaxtsız + cutoff)
        if now >= end:
            return "ended"
        if _is_anytime_online(exam) and exam.is_active:
            return "live"
        return "draft"
    if start is not None and now < start:
        return "scheduled"
    if end is not None and now >= end:
        return "ended"
    return "live"


def is_exam_ended(exam: Exam, *, now: datetime | None = None) -> bool:
    return exam_lifecycle_status(exam, now=now) == "ended"


def assert_exam_content_editable(exam: Exam, *, now: datetime | None = None) -> None:
    """Bitmiş imtahanın parametrləri, sualları, cavab açarı dəyişdirilməsin."""
    if is_exam_ended(exam, now=now):
        end = effective_exam_end(exam)
        when = format_baku(end) if end else ""
        raise HTTPException(
            status_code=409,
            detail=(
                f"İmtahan bitib{f' ({when})' if when else ''} — "
                "parametrlər, suallar və cavab açarı redaktə edilə bilməz. "
                "Nəticələrə dashboarddan baxın; skan yoxlaması davam edə bilər."
            ),
        )


def lifecycle_payload(exam: Exam, *, now: datetime | None = None) -> dict:
    now = now or utc_now_naive()
    status = exam_lifecycle_status(exam, now=now)
    end = effective_exam_end(exam)
    return {
        "lifecycle_status": status,
        "is_locked": status == "ended",
        "ends_at": exam.ends_at,
        "effective_ends_at": end,
    }
