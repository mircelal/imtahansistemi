from types import SimpleNamespace

from app.services.ai_brain_telegram import _file_name, file_name_of, is_telegram, parse_link


def test_parse_links():
    assert parse_link("https://t.me/derslikler") == ("derslikler", None)
    assert parse_link("t.me/s/derslikler/123") == ("derslikler", 123)
    assert parse_link("https://t.me/+abcdef") is None
    assert parse_link("https://t.me/joinchat/xyz") is None
    assert parse_link("https://trims.edu.az/x") is None
    assert is_telegram("https://t.me/abc") and not is_telegram("https://example.com/t.me/abc")


def _msg(name=None, mime=None, photo=False, mid=7):
    return SimpleNamespace(id=mid, photo=photo or None, file=SimpleNamespace(name=name, mime_type=mime, size=10))


def test_file_names():
    assert _file_name(_msg("Riyaziyyat 5.pdf")) == "Riyaziyyat 5.pdf"
    assert _file_name(_msg("Test.DOCX")) == "Test.DOCX"
    assert _file_name(_msg(None, "image/jpeg", photo=True)) == "sekil_7.jpg"
    assert _file_name(_msg("arxiv.zip")) is None
    assert _file_name(_msg("kohne.doc")) is None
    assert _file_name(SimpleNamespace(id=1, photo=None, file=None)) is None
    assert file_name_of("5-ci sinif riyaziyyat [Riyaziyyat 5.pdf]") == "Riyaziyyat 5.pdf"
