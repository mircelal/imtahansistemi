from datetime import datetime

from app.models.entities import Certificate, CertificateProgram, Exam
from app.services.certificate_pdf import CertificateView, render_certificate_pdf
from app.services.certificates import (
    STATUS_ACTIVE,
    STATUS_REVOKED,
    _Best,
    in_scope,
    normalize_fields,
    place,
    plan_action,
    qualifies,
)


def _best(sid: int, pct: float, exam: Exam | None = None) -> _Best:
    return _Best(sid, exam or Exam(id=1, course_id=None, title="X"), pct, 100.0, pct, "scan", datetime.utcnow())


def _cert(*, is_auto=True, status=STATUS_ACTIVE, revoked_by_id=None) -> Certificate:
    return Certificate(is_auto=is_auto, status=status, revoked_by_id=revoked_by_id)


def test_place_gives_ties_the_same_rank():
    ranks = {p.best.student_id: p.rank for p in place([_best(1, 90), _best(2, 80), _best(3, 80), _best(4, 70)])}
    assert ranks == {1: 1, 2: 2, 3: 2, 4: 4}


def test_rules():
    placed = {p.best.student_id: p for p in place([_best(i, 100 - i * 10) for i in range(1, 11)])}
    assert qualifies("percent", 50, placed[5]) == (True, None)
    assert qualifies("percent", 50, placed[6])[0] is False
    assert qualifies("top_percent", 20, placed[2])[0] is True
    assert qualifies("top_percent", 20, placed[3])[0] is False
    assert qualifies("top_n", 3, placed[3])[0] is True
    assert qualifies("top_n", 3, placed[4])[0] is False
    assert qualifies("medals", None, placed[2]) == (True, "silver")
    assert qualifies("medals", None, placed[4]) == (False, None)
    assert qualifies("participation", None, placed[10])[0] is True
    assert qualifies("manual", None, placed[1])[0] is False


def test_course_scope_covers_course_exams_and_own_students():
    prog = CertificateProgram(course_id=7)
    own_exam, other_exam = Exam(id=1, course_id=7, title="A"), Exam(id=2, course_id=None, title="B")
    assert in_scope(prog, _best(1, 50, own_exam), set())
    assert in_scope(prog, _best(2, 50, other_exam), {(2, other_exam.id, 7)})
    assert not in_scope(prog, _best(3, 50, other_exam), {(3, other_exam.id, 9)})
    assert in_scope(CertificateProgram(course_id=None), _best(3, 50, other_exam), {(3, other_exam.id, 9)})


def test_plan_action_respects_manual_decisions():
    assert plan_action(None, True) == "create"
    assert plan_action(None, False) is None
    assert plan_action(_cert(), True) == "update"
    assert plan_action(_cert(), False) == "revoke"
    assert plan_action(_cert(status=STATUS_REVOKED), True) == "reactivate"
    assert plan_action(_cert(status=STATUS_REVOKED, revoked_by_id=1), True) is None
    assert plan_action(_cert(is_auto=False), False) is None


def test_normalize_fields_keeps_known_in_order():
    assert normalize_fields(["qr", "bogus", "student_name"]) == ["student_name", "qr"]


def test_certificate_pdf_renders():
    view = CertificateView(
        code="BIM-2026-00001", student_name="Əliyeva Şəbnəm", grade_level=6, exam_title="Monitorinq",
        score=68.5, max_score=100, percent=68.5, issued_on="22.12.2026", verify_url="https://example.com/verify/x",
        rank=2, participants=40, tier="silver", revoked=True, signer_name="Direktor", issuer_name="Bilik",
        fields=list(("student_name", "grade", "exam", "score", "percent", "rank", "date", "code", "qr")),
    )
    pdf = render_certificate_pdf(view)
    assert pdf.startswith(b"%PDF") and len(pdf) > 2000
