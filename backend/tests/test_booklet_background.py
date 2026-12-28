import io

import fitz
from PIL import Image

from app.services.admit_card import AdmitCard
from app.services.exam_booklet_face import render_cover_jpeg


def _card(course_id: int) -> AdmitCard:
    return AdmitCard(
        order_id=1, course_name="ARZUM", course_address=None, course_phone=None, logo=None, student_name="T A",
        fin_code="1AAAAAA", grade_label="6", section_label="Az", foreign_language_label=None, exam_type_label="6",
        block_label=None, subblock_label=None, exam_title="İmtahan", sitting=None, checked_in=False, status="confirmed",
        qr_url="x", course_id=course_id, buyer_phone=None, buyer_email=None, price_label=None, created_label=None,
        ticket_title=None,
    )


def _corner(jpeg: bytes) -> tuple[int, int, int]:
    pix = fitz.Pixmap(jpeg)
    return pix.pixel(10, 10)


def test_course_background_replaces_default_only_for_that_course():
    buf = io.BytesIO()
    Image.new("RGB", (1400, 990), (255, 0, 0)).save(buf, "JPEG")
    mine = _corner(render_cover_jpeg(_card(7), {7: buf.getvalue()}))
    other = _corner(render_cover_jpeg(_card(8), {7: buf.getvalue()}))
    assert mine[0] > 200 and mine[1] < 60 and mine[2] < 60
    assert other != mine
