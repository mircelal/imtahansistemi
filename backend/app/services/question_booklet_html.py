"""Enterprise sual kitabçası — tam HTML (KaTeX + şəkillər + sütunlar)."""

from __future__ import annotations

import html as html_lib
from datetime import datetime
from pathlib import Path
from typing import Any

from app.services.booklet_layout_spec import resolve_booklet_config
from app.services.booklet_variants import apply_variant_to_questions
from app.services.dim_booklet_layout import dim_instructions_bullets

_ASSETS = Path(__file__).resolve().parent.parent / "assets" / "katex"


def katex_asset_paths() -> dict[str, Path]:
    return {
        "css": _ASSETS / "katex.min.css",
        "js": _ASSETS / "katex.min.js",
        "auto": _ASSETS / "auto-render.min.js",
        "fonts_dir": _ASSETS / "fonts",
    }


def _read_asset(name: str) -> str:
    path = katex_asset_paths().get(name)
    if path is None or not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def _esc(s: Any) -> str:
    return html_lib.escape("" if s is None else str(s), quote=True)


def _format_exam_date(dt: datetime | None) -> str:
    if dt is None:
        return ""
    try:
        return dt.strftime("%d.%m.%Y %H:%M")
    except Exception:
        return str(dt)[:32]


def _subject_sections(grading_config: dict[str, Any] | None) -> list[tuple[int, int, str]]:
    """Return list of (from_q, to_q, title) for original order indices."""
    gc = grading_config or {}
    names: dict[str, str] = {}
    for s in gc.get("subjects") or []:
        if isinstance(s, dict):
            code = str(s.get("code", "")).strip()
            if code:
                names[code] = str(s.get("name") or code).strip() or code
    out: list[tuple[int, int, str]] = []
    for b in gc.get("question_blocks") or []:
        if not isinstance(b, dict):
            continue
        try:
            fq, tq = int(b["from_q"]), int(b["to_q"])
        except (KeyError, TypeError, ValueError):
            continue
        sc = str(b.get("subject_code", "")).strip()
        title = names.get(sc, sc) or "Fənn"
        out.append((fq, tq, f"{title} — sual {fq}–{tq}"))
    return out


def _section_title_for_source(source_order: int, sections: list[tuple[int, int, str]]) -> str | None:
    for fq, tq, title in sections:
        if fq <= source_order <= tq:
            return title
    return None


def _choice_html(item: dict[str, Any], options_per_question: int) -> list[tuple[str, str]]:
    labels = list("ABCDEF")[: max(2, min(6, options_per_question))]
    opts = item.get("options")
    if isinstance(opts, dict):
        choices = opts.get("choices")
        if isinstance(choices, list) and choices:
            out: list[tuple[str, str]] = []
            for ch in choices:
                if not isinstance(ch, dict):
                    continue
                key = str(ch.get("key", "")).strip().upper()[:8]
                html = str(ch.get("html") or ch.get("text") or "").strip()
                if key:
                    out.append((key, html or "<p>&nbsp;</p>"))
            if out:
                return out
    return [(lb, "<p>&nbsp;</p>") for lb in labels]


def build_booklet_html(
    *,
    exam_title: str,
    question_count: int,
    options_per_question: int,
    grading_config: dict[str, Any] | None,
    db_questions_by_order: dict[int, dict],
    exam_id: int = 0,
    variant: str = "A",
    cover_subtitle: str = "",
    cover_line1: str = "",
    cover_line2: str = "",
    cover_institution: str = "",
    exam_code: str = "",
    scheduled_at: datetime | None = None,
    venue: str = "",
    city: str = "",
    duration_minutes: int | None = None,
    organiser: str = "Dövlət İmtahan Mərkəzi",
    sector: str = "",
    exam_series: str = "",
    columns: int = 1,
    shuffle_questions: bool = True,
    shuffle_choices: bool = True,
    include_cover: bool = True,
    include_instructions: bool = True,
    base_url: str = "",
    katex_css_href: str = "",
    katex_js_href: str = "",
    katex_auto_href: str = "",
    **_extra: Any,
) -> str:
    """Build a complete printable HTML document for Chromium PDF."""
    cols = 2 if int(columns or 1) >= 2 else 1
    variant_u = str(variant or "A").upper()[:8]
    questions, _answer_key = apply_variant_to_questions(
        db_questions_by_order,
        exam_id=exam_id,
        variant=variant_u,
        shuffle_questions=shuffle_questions,
        shuffle_choices=shuffle_choices,
    )
    sections = _subject_sections(grading_config)
    bc = resolve_booklet_config(dict(grading_config or {}))
    org = organiser or str(bc.get("organiser") or "Dövlət İmtahan Mərkəzi")
    scheduled_label = _format_exam_date(scheduled_at)

    # Prefer file:// for local assets when rendering via Playwright
    assets = katex_asset_paths()
    css_href = katex_css_href or assets["css"].as_uri()
    js_href = katex_js_href or assets["js"].as_uri()
    auto_href = katex_auto_href or assets["auto"].as_uri()

    custom_rules: list[str] | None = None
    if duration_minutes:
        custom_rules = None  # keep defaults; duration shown on cover
    bullets = dim_instructions_bullets(options_per_question, custom=custom_rules)
    if duration_minutes:
        bullets = list(bullets) + [f"İmtahan müddəti: {int(duration_minutes)} dəqiqə."]
    if question_count:
        bullets = [f"Kitabçada ümumilikdə {int(question_count)} sual var."] + list(bullets)

    body_parts: list[str] = []

    if include_cover:
        meta_rows = [
            ("Kod", exam_code or f"IMT-{exam_id}"),
            ("Tarix", scheduled_label or "—"),
            ("Müddət", f"{duration_minutes} dəq" if duration_minutes else "—"),
            ("Sual sayı", str(question_count)),
            ("Məkan", " · ".join(x for x in [city, venue] if x) or "—"),
            ("Müəssisə", cover_institution or "—"),
        ]
        if sector:
            meta_rows.append(("Sektor", sector))
        if exam_series:
            meta_rows.append(("Seriya", exam_series))
        meta_html = "".join(
            f'<div class="meta-row"><span>{_esc(lab)}</span><strong>{_esc(val)}</strong></div>'
            for lab, val in meta_rows
        )
        body_parts.append(
            f"""
<section class="cover page-break">
  <header class="dim-header">
    <div class="org">{_esc(org)}</div>
    <div class="doc-type">SUALLAR KİTABÇASI</div>
  </header>
  <div class="cover-hero">
    <div class="cover-title-block">
      <h1 class="exam-title">{_esc(exam_title)}</h1>
      {f'<p class="subtitle">{_esc(cover_subtitle)}</p>' if cover_subtitle else ''}
      {f'<p class="line">{_esc(cover_line1)}</p>' if cover_line1 else ''}
      {f'<p class="line">{_esc(cover_line2)}</p>' if cover_line2 else ''}
    </div>
    <div class="variant-badge" aria-label="Variant {_esc(variant_u)}">
      <span class="vb-label">VARIANT</span>
      <span class="vb-letter">{_esc(variant_u[:1])}</span>
    </div>
  </div>
  <div class="meta-box">{meta_html}</div>
  <p class="cover-note">Şagird bu kitabçada yalnız öz variantına uyğun cavab kartını doldurmalıdır.</p>
</section>
"""
        )

    if include_instructions:
        lis = "".join(f"<li>{_esc(b)}</li>" for b in bullets)
        body_parts.append(
            f"""
<section class="instructions page-break">
  <h2>İmtahan təlimatları</h2>
  <ol class="rules">{lis}</ol>
</section>
"""
        )

    q_html_parts: list[str] = ['<section class="questions">']
    last_section: str | None = None
    for item in questions:
        src = int(item.get("source_order_index") or item.get("order_index") or 0)
        display = int(item.get("display_number") or item.get("order_index") or 0)
        sec = _section_title_for_source(src, sections)
        if sec and sec != last_section:
            q_html_parts.append(f'<h2 class="section-title">{_esc(sec)}</h2>')
            last_section = sec
        stem = str(item.get("stem") or "").strip() or "<p>—</p>"
        qtype = str(item.get("qtype") or "mcq").lower()
        choices_block = ""
        if qtype == "tf":
            choices_block = """
            <ol class="choices" type="A">
              <li><span class="ck">D)</span> Doğru</li>
              <li><span class="ck">Y)</span> Yanlış</li>
            </ol>"""
        elif qtype == "mcq":
            lis = []
            for key, ch_html in _choice_html(item, options_per_question):
                lis.append(f'<li><span class="ck">{_esc(key)})</span> <div class="choice-body">{ch_html}</div></li>')
            choices_block = f'<ol class="choices">{"".join(lis)}</ol>'
        elif qtype == "grid_in":
            choices_block = '<p class="grid-hint">Cavabı cavab kartına yazın.</p>'
        else:
            choices_block = '<p class="essay-hint">Açıq cavab — cavab kartında / blankda yazın.</p>'

        q_html_parts.append(
            f"""
<article class="question" data-q="{display}">
  <div class="q-head"><span class="qnum">{display}.</span></div>
  <div class="stem">{stem}</div>
  {choices_block}
</article>
"""
        )
    q_html_parts.append("</section>")
    body_parts.append("".join(q_html_parts))

    base_tag = f'<base href="{_esc(base_url)}">' if base_url else ""

    return f"""<!DOCTYPE html>
<html lang="az">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
{base_tag}
<title>{_esc(exam_title)} — Variant {_esc(variant_u)}</title>
<link rel="stylesheet" href="{_esc(css_href)}"/>
<style>
  @page {{
    size: A4;
    margin: 14mm 12mm 16mm 12mm;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: "Noto Sans", "DejaVu Sans", "Segoe UI", Arial, sans-serif;
    font-size: 11pt;
    line-height: 1.45;
    color: #111;
    margin: 0;
  }}
  .page-break {{ break-after: page; page-break-after: always; }}
  .dim-header {{
    display: flex; justify-content: space-between; align-items: center;
    background: #bf0073; color: #fff; padding: 11px 16px;
    margin: 0 0 18px; border-radius: 0;
  }}
  .dim-header .org {{ font-weight: 600; font-size: 10pt; letter-spacing: 0.02em; opacity: 0.95; }}
  .dim-header .doc-type {{ font-weight: 800; font-size: 11pt; letter-spacing: 0.04em; }}
  .cover-hero {{
    display: flex; gap: 18px; align-items: flex-start; justify-content: space-between;
    margin-bottom: 16px; padding-bottom: 14px;
    border-bottom: 1.2px solid #bf0073;
  }}
  .cover-title-block {{ flex: 1; min-width: 0; padding-right: 8px; }}
  .exam-title {{
    font-size: 16pt; margin: 0 0 8px; line-height: 1.25; letter-spacing: -0.01em;
    color: #0f172a;
  }}
  .subtitle, .line {{ color: #475569; margin: 4px 0; font-size: 10pt; }}
  .variant-badge {{
    flex: 0 0 78px; width: 78px; height: 78px;
    border: 1.6px solid #bf0073; border-radius: 6px;
    background: #fef7fa; color: #bf0073;
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    box-sizing: border-box;
  }}
  .vb-label {{
    font-size: 7.5pt; font-weight: 600; letter-spacing: 0.06em;
    border-bottom: 0.5px solid #bf0073; padding-bottom: 3px; margin-bottom: 4px;
    width: 70%; text-align: center;
  }}
  .vb-letter {{ font-size: 26pt; font-weight: 800; line-height: 1; }}
  .meta-box {{
    border: 1px solid #bf0073; border-radius: 5px; margin-top: 4px;
    background: #fffcfd; overflow: hidden;
    border-left: 3.5px solid #bf0073;
  }}
  .meta-row {{
    display: grid; grid-template-columns: 44mm 1fr; gap: 10px;
    padding: 9px 14px 9px 16px;
    border-bottom: 0.5px solid #e8c4d4;
    align-items: baseline;
  }}
  .meta-row:last-child {{ border-bottom: none; }}
  .meta-row span {{
    font-size: 8.2pt; font-weight: 700; color: #731f52; letter-spacing: 0.01em;
  }}
  .meta-row strong {{ font-size: 10.5pt; font-weight: 500; color: #0f172a; }}
  .cover-note {{ margin-top: 18px; font-size: 9pt; color: #475569; line-height: 1.4; }}
  .instructions h2 {{ color: #9b1b30; }}
  .rules {{ padding-left: 1.2em; }}
  .rules li {{ margin: 6px 0; }}
  .questions {{
    column-count: {cols};
    column-gap: 18px;
    column-fill: auto;
  }}
  .section-title {{
    column-span: all;
    color: #9b1b30;
    font-size: 13pt;
    border-bottom: 2px solid #9b1b30;
    padding-bottom: 4px;
    margin: 14px 0 10px;
  }}
  .question {{
    break-inside: avoid;
    page-break-inside: avoid;
    margin: 0 0 14px;
    padding-bottom: 8px;
  }}
  .q-head {{ font-weight: 800; margin-bottom: 4px; }}
  .qnum {{ color: #9b1b30; font-size: 12pt; }}
  .stem {{ margin-bottom: 6px; }}
  .stem p {{ margin: 0.25em 0; }}
  .stem img, .choice-body img,
  .stem svg, .choice-body svg {{
    max-width: 100%;
    height: auto;
    display: block;
    margin: 6px 0;
  }}
  .choices {{ list-style: none; padding: 0; margin: 4px 0 0; }}
  .choices li {{
    display: flex; gap: 6px; align-items: flex-start;
    margin: 3px 0; padding-left: 2mm;
  }}
  .ck {{ font-weight: 700; min-width: 1.6em; }}
  .choice-body {{ flex: 1; }}
  .choice-body p {{ margin: 0; }}
  .grid-hint, .essay-hint {{ font-style: italic; color: #555; font-size: 10pt; }}
  .katex-display {{ margin: 0.4em 0; }}
</style>
</head>
<body>
{''.join(body_parts)}
<script src="{_esc(js_href)}"></script>
<script src="{_esc(auto_href)}"></script>
<script>
  (function() {{
    function renderMath() {{
      if (!window.katex) return;
      document.querySelectorAll('[data-tex]').forEach(function(el) {{
        var tex = el.getAttribute('data-tex') || '';
        try {{
          katex.render(tex, el, {{ throwOnError: false, displayMode: false }});
        }} catch (e) {{ el.textContent = tex; }}
      }});
      document.querySelectorAll('[data-tex-display]').forEach(function(el) {{
        var tex = el.getAttribute('data-tex-display') || '';
        try {{
          katex.render(tex, el, {{ throwOnError: false, displayMode: true }});
        }} catch (e) {{ el.textContent = tex; }}
      }});
    }}
    if (document.readyState === 'loading') {{
      document.addEventListener('DOMContentLoaded', renderMath);
    }} else {{
      renderMath();
    }}
    window.__bookletMathReady = true;
  }})();
</script>
</body>
</html>
"""
