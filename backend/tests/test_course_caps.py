"""Kurs icazə və tarif sxeması / sırası."""

from app.schemas.courses import CourseSetupRequest, CourseSheetAssignmentCreate, CourseUpdate
from app.services.course_wallet import cents_to_amount


def test_setup_defaults_include_new_caps():
    payload = CourseSetupRequest(
        name="Demo",
        manager_mode="new",
        manager={
            "full_name": "Test",
            "email": "t@kurs.az",
            "password": "secret12",
        },
    )
    assert payload.can_create_own_exams is True
    assert payload.can_check_answers is True
    assert payload.can_design_sheets is True
    assert payload.scan_price_cents is None


def test_course_update_caps_fields():
    u = CourseUpdate(can_check_answers=False, can_design_sheets=False, scan_price_cents=15)
    data = u.model_dump(exclude_unset=True)
    assert data["can_check_answers"] is False
    assert data["can_design_sheets"] is False
    assert data["scan_price_cents"] == 15


def test_sheet_assignment_requires_sheet():
    try:
        CourseSheetAssignmentCreate(note="x")
        raise AssertionError("expected validation error")
    except Exception:
        pass
    ok = CourseSheetAssignmentCreate(preset_id=1, note="hazır")
    assert ok.preset_id == 1


def test_cents_to_amount_roundtrip():
    assert cents_to_amount(15) == 0.15
    assert cents_to_amount(100) == 1.0


def test_course_update_keeps_false_permission_flags():
    from app.schemas.courses import CourseUpdate

    data = CourseUpdate(
        is_active=False,
        can_create_own_exams=False,
        can_check_answers=False,
        can_design_sheets=False,
    ).model_dump(exclude_unset=True)
    assert data["is_active"] is False
    assert data["can_create_own_exams"] is False
    assert data["can_check_answers"] is False
    assert data["can_design_sheets"] is False


def test_student_create_allocates_when_code_blank():
    from app.schemas.courses import StudentCreate

    blank = StudentCreate(full_name="  Aysel Məmmədova  ", student_number="  ")
    assert blank.full_name == "Aysel Məmmədova"
    assert blank.student_number is None
    coded = StudentCreate(full_name="Aysel", student_number="123456")
    assert coded.student_number == "123456"


def test_course_staff_blocked_from_online_and_ai():
    from types import SimpleNamespace

    from fastapi import HTTPException

    from app.models.entities import UserRole
    from app.routers.exams import assert_admin_ai_exam, assert_staff_exam_mode

    manager = SimpleNamespace(role=UserRole.MANAGER)
    admin = SimpleNamespace(role=UserRole.ADMIN)
    assert_staff_exam_mode(manager, "in_person")
    assert_staff_exam_mode(admin, "online")
    assert_admin_ai_exam(admin)
    try:
        assert_staff_exam_mode(manager, "online")
        raise AssertionError("online should be rejected")
    except HTTPException as exc:
        assert exc.status_code == 403
    try:
        assert_staff_exam_mode(manager, "hybrid")
        raise AssertionError("hybrid should be rejected")
    except HTTPException as exc:
        assert exc.status_code == 403
    try:
        assert_admin_ai_exam(manager)
        raise AssertionError("ai should be rejected")
    except HTTPException as exc:
        assert exc.status_code == 403
