"""HTML sanitizasiya + math delimiter normallaşdırma testləri."""

from __future__ import annotations

from app.services.html_sanitize import (
    normalize_math_delimiters,
    sanitize_options_html,
    sanitize_question_html,
)


def test_strips_script_and_event_handlers():
    raw = '<p onclick="alert(1)">OK</p><script>evil()</script><img src=x onerror=alert(1)>'
    out = sanitize_question_html(raw)
    assert "<script" not in out.lower()
    assert "onclick" not in out.lower()
    assert "onerror" not in out.lower()
    assert "OK" in out


def test_keeps_data_tex_spans():
    raw = '<p>Enerji: <span data-tex="E=mc^2"></span></p>'
    out = sanitize_question_html(raw)
    assert 'data-tex="E=mc^2"' in out
    assert "<span" in out


def test_keeps_data_tex_display():
    raw = '<span data-tex-display="\\int_0^1 x dx"></span>'
    out = sanitize_question_html(raw)
    assert "data-tex-display=" in out
    assert "int_0^1" in out


def test_allows_question_media_img():
    raw = '<p><img src="/api/media/questions/abc.png" alt="fig"></p>'
    out = sanitize_question_html(raw)
    assert 'src="/api/media/questions/abc.png"' in out


def test_blocks_external_img():
    raw = '<img src="https://evil.example/x.png">'
    out = sanitize_question_html(raw)
    assert "evil.example" not in out


def test_normalize_math_delimiters_inline_and_display():
    out = normalize_math_delimiters(r"Hesabla \(\sqrt{2}\) və \[\frac{a}{b}\]")
    assert 'data-tex=' in out
    assert 'data-tex-display=' in out
    assert r"\sqrt{2}" in out or "sqrt{2}" in out


def test_sanitize_options_html_choices():
    opts = {
        "choices": [
            {"key": "A", "html": "<p>A <script>x</script></p>"},
            {"key": "B", "html": r"<p>\(x^2\)</p>"},
        ],
        "correct_key": "A",
    }
    cleaned = sanitize_options_html(opts)
    assert "<script" not in cleaned["choices"][0]["html"].lower()
    assert "data-tex=" in cleaned["choices"][1]["html"]
    assert cleaned["correct_key"] == "A"


def test_keeps_inline_svg_diagram():
    raw = (
        '<p>Şəkildə</p>'
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 120" width="200" height="120" aria-label="diaqram">'
        '<line x1="10" y1="110" x2="190" y2="110" stroke="#111" stroke-width="2"/>'
        '<circle cx="100" cy="40" r="8" fill="none" stroke="#111"/>'
        '<text x="100" y="30" text-anchor="middle" font-size="12">A</text>'
        "</svg>"
    )
    out = sanitize_question_html(raw)
    assert "<svg" in out.lower()
    assert 'viewBox="0 0 200 120"' in out or "viewBox" in out
    assert "<line" in out.lower()
    assert "<circle" in out.lower()
    assert ">A</text>" in out


def test_strips_svg_script_and_onload():
    raw = (
        '<svg onload="alert(1)" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
        "<script>evil()</script>"
        '<rect width="10" height="10" fill="#000"/>'
        "</svg>"
    )
    out = sanitize_question_html(raw)
    assert "<script" not in out.lower()
    assert "onload" not in out.lower()
    assert "<rect" in out.lower()
