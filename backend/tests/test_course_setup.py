"""Kurs + menecer setup sxeması."""

from pydantic import ValidationError

from app.schemas.courses import CourseSetupRequest


def test_setup_new_requires_manager():
    try:
        CourseSetupRequest(name="Demo kurs", manager_mode="new")
        raise AssertionError("expected ValidationError")
    except ValidationError:
        pass


def test_setup_existing_requires_user_id():
    try:
        CourseSetupRequest(name="Demo kurs", manager_mode="existing")
        raise AssertionError("expected ValidationError")
    except ValidationError:
        pass


def test_setup_new_ok():
    payload = CourseSetupRequest(
        name="Nəsimi",
        description="Hazırlıq",
        manager_mode="new",
        manager={
            "full_name": "Aysel Məmmədova",
            "email": "aysel@kurs.az",
            "password": "secret12",
            "phone": "0501112233",
        },
    )
    assert payload.manager is not None
    assert payload.manager.email == "aysel@kurs.az"
    assert payload.can_create_own_exams is True
    assert payload.is_active is True
    assert payload.initial_wallet_amount is None


def test_setup_with_contacts_and_wallet():
    payload = CourseSetupRequest(
        name="Nəsimi",
        manager_mode="self",
        address="Bakı",
        phone="050",
        email="info@kurs.az",
        map_url="https://maps.example",
        can_check_answers=False,
        initial_wallet_amount=25.5,
        scan_price_cents=10,
    )
    assert payload.address == "Bakı"
    assert payload.can_check_answers is False
    assert payload.initial_wallet_amount == 25.5
    assert payload.scan_price_cents == 10


def test_setup_self_ok():
    payload = CourseSetupRequest(name="Öz kursum", manager_mode="self")
    assert payload.manager is None
    assert payload.manager_user_id is None


def test_setup_existing_ok():
    payload = CourseSetupRequest(name="Paylaşılan", manager_mode="existing", manager_user_id=7)
    assert payload.manager_user_id == 7
