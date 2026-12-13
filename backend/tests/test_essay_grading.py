"""Müəllim açıq sual yoxlaması — status, kilid, item id, nəticə qapısı."""

from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.models.entities import ExamAttemptStatus, QuestionType
from app.schemas.users_admin import AdminUserCreate
from app.services.essay_grading import (
    ESSAY_STATUS_AWAITING,
    ESSAY_STATUS_IN_REVIEW,
    ESSAY_STATUS_NOT_REQUIRED,
    ESSAY_STATUS_SUBMITTED,
    assert_grading_unlocked,
    encode_item_id,
    essay_results_released,
    parse_item_id,
)
from app.services.online_exam import results_visible


def test_encode_parse_item_id_roundtrip():
    oid = encode_item_id("online", 12, 34)
    assert oid == "o-12-34"
    assert parse_item_id(oid) == ("online", 12, 34)
    pid = encode_item_id("paper", 9, 31)
    assert parse_item_id(pid) == ("paper", 9, 31)


def test_parse_item_id_rejects_bad():
    with pytest.raises(HTTPException) as ei:
        parse_item_id("nope")
    assert ei.value.status_code == 400


def test_essay_results_released_by_status():
    assert (
        essay_results_released(
            SimpleNamespace(essay_grading_status="not_required", essay_results_submitted_at=None)
        )
        is True
    )
    assert (
        essay_results_released(
            SimpleNamespace(essay_grading_status=ESSAY_STATUS_AWAITING, essay_results_submitted_at=None)
        )
        is False
    )
    assert (
        essay_results_released(
            SimpleNamespace(essay_grading_status=ESSAY_STATUS_IN_REVIEW, essay_results_submitted_at=None)
        )
        is False
    )
    assert (
        essay_results_released(
            SimpleNamespace(essay_grading_status=ESSAY_STATUS_SUBMITTED, essay_results_submitted_at=None)
        )
        is True
    )
    now = datetime(2026, 8, 16, 12, 0, 0)
    assert (
        essay_results_released(
            SimpleNamespace(essay_grading_status=ESSAY_STATUS_IN_REVIEW, essay_results_submitted_at=now)
        )
        is True
    )


def test_assert_grading_unlocked():
    assert_grading_unlocked(
        SimpleNamespace(essay_grading_status=ESSAY_STATUS_IN_REVIEW, essay_results_submitted_at=None)
    )
    with pytest.raises(HTTPException) as ei:
        assert_grading_unlocked(
            SimpleNamespace(essay_grading_status=ESSAY_STATUS_SUBMITTED, essay_results_submitted_at=None)
        )
    assert ei.value.status_code == 409


def test_results_visible_waits_for_essay_submit():
    now = datetime(2026, 7, 1, 12, 0, 0)
    attempt = SimpleNamespace(status=ExamAttemptStatus.SUBMITTED)
    exam = SimpleNamespace(
        results_policy="immediate",
        results_published_at=None,
        essay_grading_status=ESSAY_STATUS_IN_REVIEW,
        essay_results_submitted_at=None,
        ends_at=None,
        scheduled_at=None,
        duration_minutes=60,
        timing_mode="sync",
    )
    assert results_visible(exam, attempt, now) is False
    exam.essay_grading_status = ESSAY_STATUS_SUBMITTED
    exam.essay_results_submitted_at = now
    assert results_visible(exam, attempt, now) is True


def test_results_visible_essay_not_required_unchanged():
    now = datetime(2026, 7, 1, 12, 0, 0)
    attempt = SimpleNamespace(status=ExamAttemptStatus.SUBMITTED)
    exam = SimpleNamespace(
        results_policy="immediate",
        results_published_at=None,
        essay_grading_status=ESSAY_STATUS_NOT_REQUIRED,
        essay_results_submitted_at=None,
        ends_at=None,
        scheduled_at=None,
        duration_minutes=60,
        timing_mode="sync",
    )
    assert results_visible(exam, attempt, now) is True


def test_admin_user_create_allows_teacher():
    p = AdminUserCreate(
        email="teacher@example.com",
        full_name="Müəllim Ad",
        password="secret1",
        role="teacher",
    )
    assert p.role == "teacher"


def test_admin_user_create_rejects_unknown_role():
    with pytest.raises(ValidationError):
        AdminUserCreate(
            email="x@example.com",
            full_name="X",
            password="secret1",
            role="grader",  # type: ignore[arg-type]
        )


def test_question_type_essay_still_exists():
    assert QuestionType.ESSAY.value == "essay"
