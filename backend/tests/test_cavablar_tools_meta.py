"""Cavablar alət meta: capacity_matrix PUT/GET dəyirmi səfəri."""

from datetime import UTC, datetime

from app.models.entities import ExamSession
from app.routers.exam_sessions import _session_out
from app.schemas.exam_sessions import ExamSessionUpdate


def _apply_put(session: ExamSession, payload: ExamSessionUpdate) -> None:
    """update_session sahə yazımı — DB olmadan eyni qayda."""
    data = payload.model_dump(exclude_unset=True)
    data.pop("propagate_schedule", False)
    for key, value in data.items():
        setattr(session, key, value)


def _session() -> ExamSession:
    return ExamSession(
        id=1,
        title="Cavablar sessiyası",
        description=None,
        course_id=None,
        scheduled_at=None,
        ends_at=None,
        venue=None,
        city=None,
        region_id=None,
        area_id=None,
        venue_id=None,
        exam_category="sinif",
        delivery_mode="in_person",
        list_price_amount=0,
        list_price_currency="AZN",
        resale_enabled=False,
        capacity_matrix={"9": {"az": 20}},
        created_by_id=1,
        is_active=True,
        created_at=datetime.now(UTC),
    )


def test_sales_fee_plan_and_visible_course_ids_persist_via_put_get():
    plan = {
        "mode": "pdf_and_scan",
        "per_ticket_amount": 1.25,
        "per_scan_amount": 0.5,
    }
    visible = [4, 9, 12]
    session = _session()
    _apply_put(
        session,
        ExamSessionUpdate(
            capacity_matrix={
                "9": {"az": 20},
                "_sales_fee_plan": plan,
                "_visible_course_ids": visible,
            }
        ),
    )

    got = _session_out(session).model_dump()
    matrix = got["capacity_matrix"]
    assert matrix["_sales_fee_plan"] == plan
    assert matrix["_visible_course_ids"] == visible
    assert matrix["9"]["az"] == 20

    _apply_put(session, ExamSessionUpdate(title="Yeni ad"))
    again = _session_out(session).model_dump()
    assert again["title"] == "Yeni ad"
    assert again["capacity_matrix"]["_sales_fee_plan"] == plan
    assert again["capacity_matrix"]["_visible_course_ids"] == visible
