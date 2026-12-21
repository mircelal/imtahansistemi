from types import SimpleNamespace

from app.services import pdf_generator
from app.services.scan_reading_payload import parse_omr_qr_payload
from app.worker.scan_tasks import _card_session_mismatch_notice


def test_parse_session_from_stock_qr():
    r = parse_omr_qr_payload("omr:v2:stock-1:session:12:face:2")
    assert r["stock_uuid"] == "stock-1"
    assert r["session_id"] == 12
    assert parse_omr_qr_payload("omr:v2:stock-1")["session_id"] is None


def test_pdf_qr_carries_session(monkeypatch):
    seen: list[str] = []
    real = pdf_generator._draw_qr

    def spy(c, pw, ph, data):
        seen.append(data)
        return real(c, pw, ph, data)

    monkeypatch.setattr(pdf_generator, "_draw_qr", spy)
    cfg = {"question_count": 20, "options_per_question": 5, "qr_session_id": 7, "header_subtitle": "Payız"}
    pdf_generator.generate_answer_sheet_pdf(cfg, 0, "stock-uuid", stock_mode=True)
    assert seen and all(d.startswith("omr:v2:stock-uuid") and ":session:7" in d for d in seen)


class _Db:
    def __init__(self, sessions):
        self.sessions = sessions

    def get(self, _model, pk):
        return self.sessions.get(pk)


def test_session_mismatch_notice():
    db = _Db({3: SimpleNamespace(title="Payız")})
    assert _card_session_mismatch_notice(db, SimpleNamespace(session_id=3), None) is None
    assert _card_session_mismatch_notice(db, SimpleNamespace(session_id=3), 3) is None
    msg = _card_session_mismatch_notice(db, SimpleNamespace(session_id=5), 3)
    assert msg and "«Payız»" in msg
    assert _card_session_mismatch_notice(db, SimpleNamespace(session_id=None), 3)
