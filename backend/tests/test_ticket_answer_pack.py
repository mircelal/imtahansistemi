from app.services.admit_card import AdmitCard
from app.services.ticket_answer_pack import _fallback_card_name, _fill_pdf, _marks_for_card


def _card() -> AdmitCard:
    return AdmitCard(
        order_id=1,
        course_name="Kurs",
        course_address=None,
        course_phone=None,
        logo=None,
        student_name="Turqut Aydın",
        fin_code="1AAAAAA",
        grade_label="6-cı sinif",
        section_label="Azərbaycan",
        foreign_language_label="İngilis",
        exam_type_label="Buraxılış",
        block_label=None,
        subblock_label=None,
        exam_title="Buraxılış",
        sitting=None,
        checked_in=False,
        status="confirmed",
        qr_url="https://example.test",
        course_id=1,
        buyer_phone=None,
        buyer_email=None,
        price_label=None,
        created_label=None,
        ticket_title=None,
        work_number="2460582",
    )


def test_marks_fill_name_code_and_choices():
    cfg = {
        "identity_fields": [
            {"kind": "vertical_letters", "id": "ad", "label": "Ad", "columns": 12},
            {"kind": "vertical_letters", "id": "sn", "label": "Soyad", "columns": 12},
            {"kind": "digits", "id": "code", "label": "İş nömrəsi", "count": 7},
            {"kind": "mcq", "id": "cl", "label": "Sinif", "options": ["5", "6", "7"]},
            {"kind": "mcq", "id": "sec", "label": "Bölmə", "options": ["Az", "RU"]},
            {"kind": "mcq", "id": "dil", "label": "Xarici dil", "options": ["En", "Ru"]},
            {"kind": "mcq", "id": "var", "label": "Variant", "options": ["A", "B"]},
            {"kind": "digits", "id": "sch", "label": "Məktəb №", "count": 3},
        ]
    }
    marks = _marks_for_card(cfg, _card())
    assert marks["id_ad01"] == "T"
    assert marks["id_sn01"] == "A"
    assert marks["id_code1"] == "2"
    assert marks["id_cl"] == "6"
    assert marks["id_sec"] == "Az"
    assert marks["id_dil"] == "En"
    assert "id_var" not in marks
    assert "id_sch1" not in marks


def test_filled_sheet_keeps_pdf():
    from app.services.pdf_generator import generate_answer_sheet_pdf

    cfg = {
        "paper_size": "A4",
        "question_count": 10,
        "options_per_question": 4,
        "columns_count": 2,
        "layout_mode": "freeform",
        "identity_fields": [
            {"kind": "digits", "id": "code", "label": "İş nömrəsi", "count": 7, "x_mm": 20, "y_mm": 40},
        ],
        "print_inset_mm": 0,
    }
    pdf, _ = generate_answer_sheet_pdf(cfg, exam_id=1, sheet_uuid="sheet-test")
    filled = _fill_pdf(pdf, cfg, {"id_code1": "2"})
    assert filled[:4] == b"%PDF"


def test_name_letters_printed_in_boxes():
    import fitz

    from app.services.pdf_generator import generate_answer_sheet_pdf

    cfg = {
        "paper_size": "A4",
        "question_count": 10,
        "options_per_question": 4,
        "columns_count": 2,
        "layout_mode": "freeform",
        "identity_fields": [
            {"kind": "vertical_letters", "id": "ad", "label": "Ad", "columns": 12, "x_mm": 20, "y_mm": 30},
        ],
    }

    def count_t(conf):
        pdf, _ = generate_answer_sheet_pdf(conf, exam_id=1, sheet_uuid="sheet-test")
        with fitz.open(stream=pdf, filetype="pdf") as doc:
            return doc[0].get_text().count("T")

    marks = _marks_for_card(cfg, _card())
    assert count_t({**cfg, "_prefill_letters": marks}) == count_t(cfg) + 2


def test_buraxilis_marks_match_stock_options():
    cfg = {
        "identity_fields": [
            {"kind": "vertical_letters", "id": "ad", "label": "ADINIZ", "columns": 12},
            {"kind": "vertical_letters", "id": "sn", "label": "SOYADINIZ", "columns": 13},
            {"kind": "mcq", "id": "sec", "label": "Bölmə", "options": ["A", "R"]},
            {"kind": "mcq", "id": "cl", "label": "Sinif", "options": ["8", "9"]},
            {"kind": "mcq", "id": "var", "label": "Variant", "options": ["A", "B"]},
            {"kind": "digits", "id": "student_code", "label": "İş nömrəsi", "count": 7},
            {"kind": "mcq", "id": "lang", "label": "Xarici dil", "options": ["En", "De", "Fr", "Ru"]},
        ]
    }
    card = _card()
    card.grade_label = "9-cu sinif"
    marks = _marks_for_card(cfg, card)
    assert marks["id_sec"] == "A"
    assert marks["id_cl"] == "9"
    assert marks["id_lang"] == "En"
    assert marks["id_student_code1"] == "2"
    assert "id_var" not in marks


def test_missing_exam_card_falls_back_to_monitorinq_six():
    name = _fallback_card_name(
        "monitorinq_6",
        6,
        0,
        "Payız imtahanı — 6-monitorinq · 6-cı sinif (Azərbaycan)",
    )
    assert name == "Universal · A4 · 75 sual · V–VI sinif monitorinq (ARTİ)"
