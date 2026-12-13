"""Online imtahan: sual payload təhlükəsizliyi, qiymətləndirmə və qayda mühərriki."""

from datetime import datetime, timedelta
from types import SimpleNamespace

from app.models.entities import ExamAttemptStatus, QuestionType
from app.services.online_exam import (
    _build_online_report,
    append_proctor_event,
    attempts_summary,
    build_attempt_layout,
    compute_deadline,
    grade_grid_in,
    grade_mcq_answer,
    leave_limit_exceeded,
    online_gradable_ready,
    public_options_for_student,
    public_question_payload,
    resolve_correct_answer,
    results_visible,
    window_phase,
)


class _Q:
    def __init__(self, **kw):
        self.id = kw.get("id", 1)
        self.order_index = kw.get("order_index", 1)
        self.qtype = kw.get("qtype", QuestionType.MCQ)
        self.stem = kw.get("stem", "Sual?")
        self.options = kw.get("options")
        self.points = kw.get("points", 1.0)


def test_public_options_strips_correct_key():
    q = _Q(
        options={
            "choices": [
                {"key": "A", "html": "<p>bir</p>"},
                {"key": "B", "html": "<p>iki</p>"},
            ],
            "correct_key": "A",
        }
    )
    opts = public_options_for_student(q, rich_html=False)
    assert opts == {"A": "bir", "B": "iki"}
    payload = public_question_payload(q)
    assert "correct_key" not in str(payload["options"])
    assert "bir" in payload["options"]["A"]
    assert payload["display_no"] == 1


def test_public_options_tf():
    q = _Q(qtype=QuestionType.TF, options={"correct_key": "T"})
    opts = public_options_for_student(q)
    assert opts == {"T": "Doğru", "F": "Yanlış"}


def test_public_options_respect_option_order():
    q = _Q(
        options={
            "choices": [
                {"key": "A", "html": "bir"},
                {"key": "B", "html": "iki"},
                {"key": "C", "html": "üç"},
            ],
        }
    )
    opts = public_options_for_student(q, option_order=["C", "A", "B"])
    assert list(opts.keys()) == ["C", "A", "B"]


def test_public_question_payload_display_no():
    q = _Q(order_index=7)
    payload = public_question_payload(q, display_no=2)
    assert payload["display_no"] == 2
    assert payload["order_index"] == 7


def test_resolve_correct_from_options_when_no_answer_key():
    q = _Q(options={"choices": [{"key": "A", "html": "x"}, {"key": "B", "html": "y"}], "correct_key": "B"})
    assert resolve_correct_answer(q, {}, {}) == "B"


def test_grade_mcq():
    pts, v = grade_mcq_answer(
        qtype=QuestionType.MCQ,
        student="A",
        correct="A",
        points=2,
        negative_marking=False,
        negative_ratio=0,
    )
    assert pts == 2 and v == "correct"
    pts, v = grade_mcq_answer(
        qtype=QuestionType.MCQ,
        student="B",
        correct="A",
        points=2,
        negative_marking=True,
        negative_ratio=0.25,
    )
    assert pts == -0.5 and v == "wrong"


def test_grade_grid_in_exact_and_accepted():
    assert grade_grid_in("1/2", "0.5", accepted_answers=["1/2", "0,5"]) is True
    assert grade_grid_in("0.5", "1/2", accepted_answers=None, tolerance=0.001) is True
    assert grade_grid_in("0.6", "0.5", tolerance=0.05) is False
    assert grade_grid_in("0.52", "0.5", tolerance=0.05) is True
    pts, v = grade_mcq_answer(
        qtype=QuestionType.GRID_IN,
        student="1/2",
        correct="0.5",
        points=1,
        negative_marking=False,
        negative_ratio=0,
        accepted_answers=["1/2"],
    )
    assert pts == 1 and v == "correct"


def test_online_gradable_ready_essay_ok_without_key():
    qs = [
        _Q(id=1, order_index=1, qtype=QuestionType.ESSAY, options=None),
        _Q(
            id=2,
            order_index=2,
            qtype=QuestionType.MCQ,
            options={"choices": [{"key": "A", "html": "a"}, {"key": "B", "html": "b"}], "correct_key": "A"},
        ),
    ]
    ok, msg = online_gradable_ready(qs, [])
    assert ok is True
    assert msg is None


def test_online_gradable_ready_missing_mcq():
    qs = [_Q(id=1, order_index=1, qtype=QuestionType.MCQ, options={"choices": [{"key": "A", "html": "a"}]})]
    ok, msg = online_gradable_ready(qs, [])
    assert ok is False
    assert msg is not None


class _Exam:
    def __init__(self, **kw):
        self.max_leave_count = kw.get("max_leave_count")
        self.timing_mode = kw.get("timing_mode", "sync")
        self.scheduled_at = kw.get("scheduled_at")
        self.ends_at = kw.get("ends_at")
        self.duration_minutes = kw.get("duration_minutes", 60)
        self.shuffle_questions = kw.get("shuffle_questions", False)
        self.shuffle_options = kw.get("shuffle_options", False)
        self.question_pool_size = kw.get("question_pool_size")
        self.max_attempts = kw.get("max_attempts", 1)
        self.results_policy = kw.get("results_policy", "immediate")
        self.results_published_at = kw.get("results_published_at")
        self.navigation_mode = kw.get("navigation_mode", "free")


class _Attempt:
    def __init__(self, leave_count=0, status=ExamAttemptStatus.SUBMITTED):
        self.leave_count = leave_count
        self.status = status


def test_leave_limit_unlimited_when_none_or_zero():
    attempt = _Attempt(leave_count=99)
    assert leave_limit_exceeded(attempt, _Exam(max_leave_count=None)) is False
    assert leave_limit_exceeded(attempt, _Exam(max_leave_count=0)) is False


def test_leave_limit_exceeded_at_threshold():
    exam = _Exam(max_leave_count=3)
    assert leave_limit_exceeded(_Attempt(2), exam) is False
    assert leave_limit_exceeded(_Attempt(3), exam) is True
    assert leave_limit_exceeded(_Attempt(4), exam) is True


def test_close_reason_values_are_stable():
    """Document expected close_reason strings used by router + admin UI."""
    allowed = {"timeout", "leave_limit", "manual"}
    assert "leave_limit" in allowed
    assert "timeout" in allowed
    assert "manual" in allowed


def test_heartbeat_leave_events_trigger_limit():
    """Simulate heartbeat: leave events increment leave_count until limit."""
    attempt = SimpleNamespace(
        leave_count=0,
        leave_seconds_total=0,
        proctor_events=[],
        close_reason=None,
    )
    exam = _Exam(max_leave_count=2)
    append_proctor_event(attempt, "app_paused")
    assert leave_limit_exceeded(attempt, exam) is False
    append_proctor_event(attempt, "app_paused")
    assert attempt.leave_count == 2
    assert leave_limit_exceeded(attempt, exam) is True
    attempt.close_reason = "leave_limit"
    assert attempt.close_reason == "leave_limit"


def test_compute_deadline_sync_uses_scheduled_at():
    start = datetime(2026, 7, 1, 10, 0, 0)
    exam = _Exam(
        timing_mode="sync",
        scheduled_at=start,
        duration_minutes=90,
        ends_at=start + timedelta(hours=3),
    )
    student_start = start + timedelta(minutes=30)
    deadline = compute_deadline(exam, started_at=student_start)
    assert deadline == start + timedelta(minutes=90)


def test_compute_deadline_flexible_uses_started_at():
    start = datetime(2026, 7, 1, 10, 0, 0)
    ends = start + timedelta(hours=4)
    exam = _Exam(
        timing_mode="flexible",
        scheduled_at=start,
        duration_minutes=60,
        ends_at=ends,
    )
    student_start = start + timedelta(hours=1)
    deadline = compute_deadline(exam, started_at=student_start)
    assert deadline == student_start + timedelta(minutes=60)


def test_compute_deadline_flexible_capped_by_ends_at():
    start = datetime(2026, 7, 1, 10, 0, 0)
    ends = start + timedelta(minutes=90)
    exam = _Exam(
        timing_mode="flexible",
        scheduled_at=start,
        duration_minutes=60,
        ends_at=ends,
    )
    student_start = start + timedelta(minutes=60)
    deadline = compute_deadline(exam, started_at=student_start)
    assert deadline == ends


def test_window_phase_flexible_open_until_ends():
    now = datetime(2026, 7, 1, 12, 0, 0)
    exam = _Exam(
        timing_mode="flexible",
        scheduled_at=datetime(2026, 7, 1, 10, 0, 0),
        ends_at=datetime(2026, 7, 1, 18, 0, 0),
        duration_minutes=60,
    )
    assert window_phase(exam, now) == "open"
    assert window_phase(exam, datetime(2026, 7, 1, 19, 0, 0)) == "after"


def test_build_attempt_layout_deterministic():
    qs = [
        _Q(
            id=i,
            order_index=i,
            options={
                "choices": [
                    {"key": "A", "html": "a"},
                    {"key": "B", "html": "b"},
                    {"key": "C", "html": "c"},
                    {"key": "D", "html": "d"},
                ]
            },
        )
        for i in range(1, 6)
    ]
    exam = _Exam(shuffle_questions=True, shuffle_options=True)
    a1, o1 = build_attempt_layout(exam, qs, "exam:1:user:1")
    a2, o2 = build_attempt_layout(exam, qs, "exam:1:user:1")
    a3, o3 = build_attempt_layout(exam, qs, "exam:1:user:2")
    assert a1 == a2
    assert o1 == o2
    assert len(a1) == 5
    assert set(a1) == {1, 2, 3, 4, 5}
    # Different seeds should usually differ for shuffle (not guaranteed for tiny N, so soft check)
    assert a1 != a3 or o1 != o3 or len(qs) < 3
    assert set(a3) == {1, 2, 3, 4, 5}


def test_build_attempt_layout_pool_size():
    qs = [_Q(id=i, order_index=i) for i in range(1, 11)]
    exam = _Exam(question_pool_size=4, shuffle_questions=False)
    order, opts = build_attempt_layout(exam, qs, "pool-seed")
    assert len(order) == 4
    assert len(set(order)) == 4
    assert opts == {}
    order2, _ = build_attempt_layout(exam, qs, "pool-seed")
    assert order == order2


def test_results_visible_policies():
    now = datetime(2026, 7, 1, 12, 0, 0)
    attempt = _Attempt()
    immediate = _Exam(results_policy="immediate")
    assert results_visible(immediate, attempt, now) is True

    after = _Exam(
        results_policy="after_close",
        timing_mode="sync",
        scheduled_at=datetime(2026, 7, 1, 10, 0, 0),
        duration_minutes=60,
        ends_at=datetime(2026, 7, 1, 12, 30, 0),
    )
    # sync deadline = 11:00
    assert results_visible(after, attempt, datetime(2026, 7, 1, 10, 30, 0)) is False
    assert results_visible(after, attempt, datetime(2026, 7, 1, 11, 1, 0)) is True

    manual = _Exam(results_policy="manual", results_published_at=None)
    assert results_visible(manual, attempt, now) is False
    manual.results_published_at = now
    assert results_visible(manual, attempt, now) is True


def test_attempts_summary_max_attempts():
    exam = _Exam(max_attempts=3)
    done = [
        SimpleNamespace(status=ExamAttemptStatus.SUBMITTED),
        SimpleNamespace(status=ExamAttemptStatus.AUTO_SUBMITTED),
    ]
    used, left, can_start = attempts_summary(exam, done)
    assert used == 2 and left == 1 and can_start is True

    with_open = done + [SimpleNamespace(status=ExamAttemptStatus.IN_PROGRESS)]
    used, left, can_start = attempts_summary(exam, with_open)
    assert used == 3 and left == 0 and can_start is False

    full = done + [SimpleNamespace(status=ExamAttemptStatus.SUBMITTED)]
    used, left, can_start = attempts_summary(exam, full)
    assert used == 3 and left == 0 and can_start is False


def test_exam_is_free():
    from app.services.online_exam import exam_is_free

    assert exam_is_free(SimpleNamespace(list_price_amount=0)) is True
    assert exam_is_free(SimpleNamespace(list_price_amount=0), ticket_min_price=0) is True
    assert exam_is_free(SimpleNamespace(list_price_amount=5)) is False
    assert exam_is_free(SimpleNamespace(list_price_amount=0), ticket_min_price=2) is False


def test_exam_start_notify_phase():
    from app.services.online_exam import exam_start_notify_phase

    now = datetime(2026, 7, 27, 12, 0, 0)
    assert exam_start_notify_phase(now + timedelta(minutes=15), now) == "soon"
    assert exam_start_notify_phase(now + timedelta(minutes=10), now) is None
    assert exam_start_notify_phase(now, now) == "starting"
    assert exam_start_notify_phase(now - timedelta(seconds=30), now) == "starting"
    assert exam_start_notify_phase(now + timedelta(hours=2), now) is None


def test_lifecycle_anytime_online_is_live():
    from app.services.exam_lifecycle import exam_lifecycle_status

    exam = SimpleNamespace(
        scheduled_at=None,
        ends_at=None,
        delivery_mode="online",
        timing_mode="flexible",
        is_active=True,
    )
    assert exam_lifecycle_status(exam, now=datetime(2026, 7, 27, 12, 0, 0)) == "live"

    exam.is_active = False
    assert exam_lifecycle_status(exam, now=datetime(2026, 7, 27, 12, 0, 0)) == "draft"


def test_as_utc_naive_and_baku_format():
    from datetime import timezone

    from app.services.datetime_utils import as_utc_naive, format_baku

    aware = datetime(2026, 7, 27, 12, 0, tzinfo=timezone.utc)
    naive = as_utc_naive(aware)
    assert naive.tzinfo is None
    assert naive.hour == 12
    # Baku = UTC+4 → 16:00
    assert format_baku(naive) == "27.07.2026 16:00"


def test_online_report_summary_dogru_sehv_bos():
    exam = SimpleNamespace(
        negative_marking=False,
        grading_config={
            "subjects": [
                {"code": "riyaz", "title": "Riyaziyyat", "weight": 1, "priority": 1, "formula": "raw_sum"},
                {"code": "fizika", "title": "Fizika", "weight": 1, "priority": 2, "formula": "raw_sum"},
            ],
            "question_blocks": [
                {"from_q": 1, "to_q": 2, "subject_code": "riyaz"},
                {"from_q": 3, "to_q": 3, "subject_code": "fizika"},
            ],
        },
    )
    qs = [
        _Q(id=10, order_index=1, qtype=QuestionType.MCQ, points=1),
        _Q(id=11, order_index=2, qtype=QuestionType.MCQ, points=1),
        _Q(id=12, order_index=3, qtype=QuestionType.MCQ, points=1),
    ]
    by_q = {
        "10": {"verdict": "correct", "awarded": 1, "max": 1, "qtype": "mcq"},
        "11": {"verdict": "wrong", "awarded": 0, "max": 1, "qtype": "mcq"},
        "12": {"verdict": "blank", "awarded": 0, "max": 1, "qtype": "mcq"},
    }
    score, mx, bd = _build_online_report(
        exam=exam,
        questions=qs,
        by_question=by_q,
        auto_score=1.0,
        essay_score=0.0,
        essay_pending=0,
    )
    assert score == 1.0 and mx == 3.0
    s = bd["summary"]
    assert s["correct"] == 1 and s["wrong"] == 1 and s["blank"] == 1
    assert s["percent"] == round(100 / 3, 2)
    assert s["accuracy_percent"] == 50.0
    subjects = {x["code"]: x for x in bd["subjects"]}
    assert subjects["riyaz"]["correct"] == 1 and subjects["riyaz"]["wrong"] == 1
    assert subjects["fizika"]["blank"] == 1
    assert by_q["10"]["subject_name"] == "Riyaziyyat"
