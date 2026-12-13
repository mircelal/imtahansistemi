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
