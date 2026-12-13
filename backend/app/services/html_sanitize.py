"""Sual HTML sanitizasiyası + LaTeX düstur formatı (data-tex / data-tex-display)."""

from __future__ import annotations

import html as html_lib
import re
from typing import Any
from urllib.parse import urlparse

import nh3

# Allowed URL prefixes for <img src>
_ALLOWED_IMG_PREFIXES = (
    "/api/media/questions/",
    "/api/media/",
    "data:image/png;base64,",
    "data:image/jpeg;base64,",
    "data:image/gif;base64,",
    "data:image/svg+xml;base64,",
)

_DELIM_INLINE = re.compile(r"(?<!\\)\\\((.+?)(?<!\\)\\\)", re.DOTALL)
_DELIM_DISPLAY = re.compile(r"(?<!\\)\\\[(.+?)(?<!\\)\\\]", re.DOTALL)
_DOLLAR_DISPLAY = re.compile(r"(?<!\\)\$\$(.+?)(?<!\\)\$\$", re.DOTALL)
_DOLLAR_INLINE = re.compile(r"(?<!\\)\$(?!\$)(.+?)(?<!\\)\$(?!\$)", re.DOTALL)


def normalize_math_delimiters(html: str) -> str:
    """Convert \\(...\\), \\[...\\], $...$, $$...$$ into data-tex spans."""
    if not html:
        return ""

    def _inline(m: re.Match[str]) -> str:
        tex = m.group(1).strip()
        if not tex:
            return ""
        return f'<span data-tex="{html_lib.escape(tex, quote=True)}"></span>'

    def _display(m: re.Match[str]) -> str:
        tex = m.group(1).strip()
        if not tex:
            return ""
        return f'<span data-tex-display="{html_lib.escape(tex, quote=True)}"></span>'

    out = _DELIM_DISPLAY.sub(_display, html)
    out = _DOLLAR_DISPLAY.sub(_display, out)
    out = _DELIM_INLINE.sub(_inline, out)
    # Avoid converting currency-like leftovers inside attributes — only text dollars
    # after display/inline command forms are handled.
    out = _DOLLAR_INLINE.sub(_inline, out)
    return out


# Inline SVG diaqramlar (həndəsə / qrafik) — script/foreignObject yoxdur
_SVG_TAGS = {
    "svg",
    "g",
    "path",
    "line",
    "circle",
    "ellipse",
    "rect",
    "polygon",
    "polyline",
    "text",
    "tspan",
    "defs",
    "marker",
    "title",
    "desc",
}

_SVG_PRESENTATION = {
    "fill",
    "stroke",
    "stroke-width",
    "stroke-linecap",
    "stroke-linejoin",
    "stroke-dasharray",
    "opacity",
    "transform",
    "fill-opacity",
    "stroke-opacity",
    "marker-end",
    "marker-start",
    "marker-mid",
}

_ALLOWED_TAGS = {
    "p",
    "br",
    "b",
    "strong",
    "i",
    "em",
    "u",
    "s",
    "sup",
    "sub",
    "ul",
    "ol",
    "li",
    "table",
    "thead",
    "tbody",
    "tr",
    "td",
    "th",
    "span",
    "img",
    "a",
    "h2",
    "h3",
    "div",
    "blockquote",
    "code",
    "pre",
    *_SVG_TAGS,
}

_ALLOWED_ATTRIBUTES = {
    "span": {"data-tex", "data-tex-display", "class"},
    "img": {"src", "alt", "width", "height", "class"},
    "a": {"href", "title", "target", "class"},
    "td": {"colspan", "rowspan", "class"},
    "th": {"colspan", "rowspan", "class"},
    "p": {"class"},
    "div": {"class"},
    "table": {"class"},
    "svg": {
        "xmlns",
        "viewBox",
        "width",
        "height",
        "role",
        "aria-label",
        "class",
        *_SVG_PRESENTATION,
    },
    "g": {"class", *_SVG_PRESENTATION},
    "path": {"d", "class", "fill-rule", *_SVG_PRESENTATION},
    "line": {"x1", "y1", "x2", "y2", "class", *_SVG_PRESENTATION},
    "circle": {"cx", "cy", "r", "class", *_SVG_PRESENTATION},
    "ellipse": {"cx", "cy", "rx", "ry", "class", *_SVG_PRESENTATION},
    "rect": {"x", "y", "width", "height", "rx", "ry", "class", *_SVG_PRESENTATION},
    "polygon": {"points", "class", *_SVG_PRESENTATION},
    "polyline": {"points", "class", *_SVG_PRESENTATION},
    "text": {
        "x",
        "y",
        "dx",
        "dy",
        "font-size",
        "font-family",
        "font-weight",
        "text-anchor",
        "dominant-baseline",
        "class",
        *_SVG_PRESENTATION,
    },
    "tspan": {
        "x",
        "y",
        "dx",
        "dy",
        "font-size",
        "font-family",
        "font-weight",
        "text-anchor",
        "dominant-baseline",
        "class",
        *_SVG_PRESENTATION,
    },
    "defs": {"class"},
    "marker": {
        "id",
        "markerWidth",
        "markerHeight",
        "refX",
        "refY",
        "orient",
        "viewBox",
        "markerUnits",
        "class",
    },
    "title": set(),
    "desc": set(),
}


def _attr_filter(tag: str, attr: str, value: str) -> str | None:
    # Event / JS vektorlarını həmişə kəs
    al = (attr or "").lower()
    if al.startswith("on"):
        return None
    if tag in _SVG_TAGS and al in {"href", "xlink:href", "srcdoc"}:
        return None
    if tag == "img" and attr == "src":
        v = (value or "").strip()
        if any(v.startswith(p) for p in _ALLOWED_IMG_PREFIXES):
            return v
        # Allow relative media paths without leading slash variants
        if v.startswith("media/questions/") or v.startswith("api/media/"):
            return "/" + v.lstrip("/")
        parsed = urlparse(v)
        if parsed.scheme in ("http", "https") and parsed.netloc:
            # Block external by default for XSS — only same-origin style relative allowed
            return None
        return None
    if tag == "span" and attr in ("data-tex", "data-tex-display", "class"):
        return value
    if tag == "img" and attr in ("alt", "width", "height", "class"):
        return value
    if attr == "class":
        return value
    if tag in ("td", "th") and attr in ("colspan", "rowspan"):
        return value
    if tag == "a" and attr in ("href", "title", "target"):
        if attr == "href":
            v = (value or "").strip()
            if v.startswith(("http://", "https://", "mailto:", "/")):
                return v
            return None
        return value
    if tag in _SVG_TAGS:
        # marker url(#id) — yalnız eyni sənəd fraqmenti
        if al in {"marker-end", "marker-start", "marker-mid"}:
            v = (value or "").strip()
            if v.startswith("url(#") and v.endswith(")") and " " not in v:
                return v
            return None
        return value
    return value


def sanitize_question_html(raw: str | None, *, max_len: int = 200_000) -> str:
    """Sanitize HTML for question stem / choice content; preserve math spans."""
    if raw is None:
        return ""
    text = str(raw)
    if len(text) > max_len:
        text = text[:max_len]
    text = normalize_math_delimiters(text)
    cleaned = nh3.clean(
        text,
        tags=_ALLOWED_TAGS,
        attributes=_ALLOWED_ATTRIBUTES,
        attribute_filter=_attr_filter,
        link_rel="noopener noreferrer",
        url_schemes={"http", "https", "mailto", "data"},
    )
    return cleaned or ""


def sanitize_options_html(options: Any) -> Any:
    """Sanitize HTML inside MCQ choices (and essay rubric if present)."""
    if not isinstance(options, dict):
        return options
    out = dict(options)
    choices = out.get("choices")
    if isinstance(choices, list):
        new_choices = []
        for ch in choices:
            if not isinstance(ch, dict):
                new_choices.append(ch)
                continue
            c = dict(ch)
            if "html" in c:
                c["html"] = sanitize_question_html(str(c.get("html") or ""))
            new_choices.append(c)
        out["choices"] = new_choices
    if "rubric" in out and isinstance(out["rubric"], str):
        out["rubric"] = sanitize_question_html(out["rubric"], max_len=20_000)
    return out
