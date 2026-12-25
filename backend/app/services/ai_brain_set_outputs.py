"""AI Beyni sual dəstinin hazır materialları: şagird kitabçası, müəllim nüsxəsi (Word), Excel və bank formatı."""

from __future__ import annotations

import html
import re
from io import BytesIO

from app.models.entities import AiBrainSet, AiBrainSetItem, QuestionType
from app.services.ai_brain_tests import difficulty_level

KEYS = "ABCDE"
QTYPE_LABELS = {"mcq": "Qapalı", "multi": "Çoxseçimli", "tf": "Doğru/Yanlış", "grid_in": "Kodlu", "essay": "Yazılı", "choice_group": "Uyğunluq"}
ORIGIN_LABELS = {"bank": "Bankdan", "variant": "Köhnə sualın variantı", "ai": "Yeni (AI)"}
LEVEL_LABELS = {"easy": "asan", "medium": "orta", "hard": "çətin"}
XLSX_HEAD = ["id", "№", "Fənn", "Tip", "Mövzu", "Səhifə", "Hədəf", "Çətinlik", "Bloom", "Mənbə", "Status", "Sual", *KEYS, "Cavab", "İzah"]


def output_items(items: list[AiBrainSetItem], only_approved: bool = False) -> list[AiBrainSetItem]:
    ok = ("approved",) if only_approved else ("approved", "draft", "flagged")
    return sorted((it for it in items if it.stem and it.status in ok), key=lambda it: it.number)


def qkind(it: AiBrainSetItem) -> str:
    return "multi" if it.qtype == "mcq" and it.multi else it.qtype


def answer_of(it: AiBrainSetItem) -> str:
    opts = it.options or {}
    if it.qtype == "essay":
        return str(opts.get("model_answer") or "")
    key = str(opts.get("correct_key") or "")
    return {"T": "Doğru", "F": "Yanlış"}.get(key, key) if it.qtype == "tf" else key


def section_titles(s: AiBrainSet) -> dict[str, str]:
    return {str(x["code"]): str(x.get("title") or x["code"]) for x in (s.config or {}).get("subjects") or []}


def _p(text: str) -> str:
    return "<p>" + html.escape(text or "").replace("\n", "<br/>") + "</p>"


def bank_qtype(it: AiBrainSetItem) -> QuestionType:
    """Uyğunluq sualı cavab kartında hər bənd üçün hərf sütunu olan grid_in kimi saxlanır."""
    return QuestionType.GRID_IN if it.qtype == "choice_group" else QuestionType(it.qtype)


def item_stem_html(it: AiBrainSetItem) -> str:
    parts = []
    if it.passage:
        parts.append(f'<div class="passage">{_p(it.passage)}</div>')
    parts.append(_p(it.stem or ""))
    if it.qtype == "choice_group":
        parts.extend(_p(f"{c['key']}) {c.get('text', '')}") for c in (it.options or {}).get("choices") or [])
    if it.image_url:
        parts.append(f'<p><img src="{html.escape(it.image_url)}" alt=""/></p>')
    return "".join(parts)


def item_bank_options(it: AiBrainSetItem) -> dict | None:
    """Bank formatına; çoxseçimli sualda düzgün hərflər «AC» kimi saxlanır (cavab açarı belə oxuyur)."""
    from app.services.bank_question_options import normalize_bank_options

    opts = it.options or {}
    key = str(opts.get("correct_key") or "")
    if it.qtype == "mcq":
        choices = [{"key": c["key"], "html": _p(c.get("text", ""))} for c in opts.get("choices") or []]
        out = normalize_bank_options(QuestionType.MCQ, {"choices": choices, "correct_key": key[:1]})
        if it.multi:
            out["correct_key"] = key
        return out
    if it.qtype == "tf":
        return normalize_bank_options(QuestionType.TF, {"correct_key": key or "T"})
    if it.qtype == "choice_group":
        parts, letters = int(opts.get("parts") or len(key) or 4), int(opts.get("letters") or 2)
        return normalize_bank_options(QuestionType.GRID_IN, {"answer_length": parts, "alphabet": f"choice_{letters}", "correct_key": key})
    if it.qtype == "grid_in":
        return normalize_bank_options(QuestionType.GRID_IN, {"answer_length": max(1, len(key or "0")), "alphabet": "digits", "correct_key": key})
    return normalize_bank_options(QuestionType.ESSAY, {"max_lines": 8, "rubric": it.explanation or "", "model_answer": str(opts.get("model_answer") or "")})


def build_docx(s: AiBrainSet, items: list[AiBrainSetItem], images: dict[str, bytes], *, teacher: bool) -> bytes:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Mm, Pt, RGBColor

    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.top_margin = sec.bottom_margin = Mm(16)
    sec.left_margin = sec.right_margin = Mm(16)
    doc.styles["Normal"].font.size = Pt(11)
    grey = RGBColor(0x55, 0x55, 0x55)

    head = doc.add_paragraph()
    head.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = head.add_run(s.title)
    r.bold, r.font.size = True, Pt(15)
    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub.add_run(f"{s.grade_level}-ci sinif · {len(items)} sual" + (" · MÜƏLLİM NÜSXƏSİ" if teacher else "")).font.size = Pt(10)

    titles = section_titles(s)
    last_head = last_group = None
    for it in items:
        h = f"{titles.get(it.section, it.section)} — {QTYPE_LABELS[qkind(it)]}"
        if h != last_head:
            doc.add_heading(h, level=2)
            last_head = h
        if it.group_no is not None and it.group_no != last_group and it.passage:
            box = doc.add_paragraph()
            box.paragraph_format.left_indent = Mm(4)
            box.add_run("Mətni oxuyun və suallara cavab verin.\n").italic = True
            box.add_run(it.passage)
        last_group = it.group_no
        qp = doc.add_paragraph()
        qp.add_run(f"{it.number}. ").bold = True
        qp.add_run(it.stem or "")
        if it.image_url and images.get(it.image_url):
            doc.add_picture(BytesIO(images[it.image_url]), width=Mm(80))
        if it.qtype in ("mcq", "choice_group"):
            for c in (it.options or {}).get("choices") or []:
                cp = doc.add_paragraph()
                cp.paragraph_format.left_indent = Mm(6)
                cp.paragraph_format.space_after = Pt(0)
                cp.add_run(f"{c['key']}) ").bold = True
                cp.add_run(c.get("text", ""))
        elif it.qtype == "tf":
            doc.add_paragraph("D) Doğru    Y) Yanlış")
        elif it.qtype == "grid_in":
            doc.add_paragraph("Cavab: ☐☐☐")
        elif not teacher:
            for _ in range(5):
                doc.add_paragraph("_" * 80)
        if teacher:
            lvl = difficulty_level(it.difficulty) if it.difficulty is not None else it.target
            meta = doc.add_paragraph()
            meta.add_run(f"Cavab: {answer_of(it) or '—'}").bold = True
            info = f"  ·  çətinlik: {LEVEL_LABELS.get(lvl, lvl)}"
            if it.difficulty is not None:
                info += f" ({it.difficulty:.0f})"
            if it.bloom:
                info += f"  ·  Bloom {it.bloom}"
            info += f"  ·  {ORIGIN_LABELS.get(it.origin, it.origin)}"
            if it.topic_title:
                info += f"  ·  {it.topic_title}" + (f", s. {it.source_page}" if it.source_page else "")
            run = meta.add_run(info)
            run.font.size, run.font.color.rgb = Pt(9), grey
            if it.explanation:
                ep = doc.add_paragraph()
                ep.paragraph_format.left_indent = Mm(4)
                lab = ep.add_run("Qiymətləndirmə: " if it.qtype == "essay" else "İzah: ")
                lab.bold = True
                ep.add_run(it.explanation).font.size = Pt(10)

    if teacher:
        doc.add_page_break()
        doc.add_heading("Cavab açarı", level=1)
        keyed = [it for it in items if it.qtype != "essay"]
        cols = 5
        rows = (len(keyed) + cols - 1) // cols
        if rows:
            table = doc.add_table(rows=rows, cols=cols)
            table.style = "Table Grid"
            for i, it in enumerate(keyed):
                table.cell(i % rows, i // rows).text = f"{it.number}. {answer_of(it)}"
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def plain_key(text: str) -> str:
    """Təkrar yoxlaması üçün: teqsiz, kiçik hərf, boşluqlar sıxılmış mətn."""
    import re

    return " ".join(re.sub(r"<[^>]+>", " ", html.unescape(text or "")).lower().split())


def _teacher_meta(it: AiBrainSetItem) -> str:
    lvl = difficulty_level(it.difficulty) if it.difficulty is not None else it.target
    info = [f"<b>Cavab: {html.escape(answer_of(it) or '—')}</b>", f"çətinlik: {LEVEL_LABELS.get(lvl, lvl)}" + (f" ({it.difficulty:.0f})" if it.difficulty is not None else "")]
    if it.bloom:
        info.append(f"Bloom {html.escape(str(it.bloom))}")
    info.append(ORIGIN_LABELS.get(it.origin, it.origin))
    if it.topic_title:
        info.append(html.escape(it.topic_title) + (f", s. {it.source_page}" if it.source_page else ""))
    out = f'<p class="meta">{" · ".join(info)}</p>'
    if it.explanation:
        lab = "Qiymətləndirmə" if it.qtype == "essay" else "İzah"
        out += f'<div class="expl"><b>{lab}:</b> {_p(it.explanation)}</div>'
    return out


def _key_table(items: list[AiBrainSetItem]) -> str:
    tds = [f"<td><b>{it.number}.</b> {html.escape(answer_of(it))}</td>" for it in items if it.qtype != "essay"]
    rows = ["".join(tds[i : i + 5]) for i in range(0, len(tds), 5)]
    return '<table class="key">' + "".join(f"<tr>{r}</tr>" for r in rows) + "</table>"


SET_PDF_CSS = """
@page { size: A4; margin: 14mm 13mm 16mm 13mm; }
body { font-family: "Noto Sans", "DejaVu Sans", Arial, sans-serif; font-size: 11pt; line-height: 1.45; color: #111; }
h1 { text-align: center; font-size: 16pt; margin: 0 0 2px; }
.sub { text-align: center; color: #555; font-size: 10pt; margin: 0 0 14px; }
h2 { font-size: 12.5pt; color: #0b5d3b; border-bottom: 1.5px solid #0b5d3b; padding-bottom: 3px; margin: 16px 0 8px; break-after: avoid; }
.passage { border: 1px solid #bbb; border-radius: 4px; padding: 6px 10px; margin: 8px 0; background: #fafafa; }
.passage .lead { font-style: italic; color: #444; margin: 0 0 4px; }
.q { break-inside: avoid; margin: 0 0 12px; }
.q p { margin: 0.2em 0; }
.num { font-weight: 700; }
.q img { max-width: 80mm; height: auto; display: block; margin: 6px 0; }
.choices { margin: 3px 0 0 6mm; }
.choices p { margin: 1px 0; }
.lines div { border-bottom: 1px solid #999; height: 8mm; }
.grid span { display: inline-block; width: 7mm; height: 8mm; border: 1px solid #555; margin-right: 2px; }
.meta { color: #444; font-size: 9.5pt; margin-top: 4px; }
.expl { font-size: 10pt; margin-left: 4mm; }
.expl p { display: inline; }
.key { border-collapse: collapse; width: 100%; margin-top: 6px; }
.key td { border: 1px solid #999; padding: 4px 6px; width: 20%; font-size: 10.5pt; }
.break { break-before: page; }
"""


SAMPLE_PDF_CSS = """
@page { size: A4; margin: 0; }
body { font-family: "Segoe UI", "Noto Sans", Arial, sans-serif; font-size: 11.5pt; line-height: 1.35; color: #1a1a1a; margin: 0; }
.note { text-align: center; font-size: 10pt; margin: 0 0 6px; color: #b42318; font-weight: 700; }
.sheet { column-gap: 8mm; }
.sheet.cols2 { column-count: 2; column-rule: 1.3px dashed #e31c23; }
.passage { margin: 0 0 8px; text-align: justify; break-inside: avoid; }
.passage .lead { font-weight: 700; text-align: center; margin: 0 0 4px; }
.q { break-inside: avoid; margin: 0 0 10px; }
.q p { margin: 0.15em 0; }
.num, .choices b { color: #e31c23; font-weight: 700; }
.q img { max-width: 100%; max-height: 38mm; height: auto; display: block; margin: 4px 0; }
.choices { margin: 2px 0 0 2mm; }
.choices p { margin: 1px 0; }
.lines div { border-bottom: 1px solid #999; height: 7mm; }
.grid span { display: inline-block; width: 7mm; height: 8mm; border: 1px solid #555; margin-right: 2px; }
.meta { color: #444; font-size: 9pt; margin-top: 3px; }
.expl { font-size: 9.5pt; }
h2 { font-size: 12pt; margin: 12px 0 6px; }
.key { border-collapse: collapse; width: 100%; }
.key td { border: 1px solid #999; padding: 4px 6px; width: 20%; font-size: 10.5pt; }
.break { break-before: page; }
"""


def build_set_html(s: AiBrainSet, items: list[AiBrainSetItem], images: dict[str, str], *, kind: str, design: dict | None = None) -> str:
    """kind: student | teacher | key. images: image_url → data URI. design: format nümunəsinin dizaynı."""
    teacher = kind == "teacher"
    label = {"teacher": " · MÜƏLLİM NÜSXƏSİ", "key": " · CAVAB AÇARI"}.get(kind, "")
    if design and kind != "key":
        body = [f'<p class="note">{html.escape(s.title)}{label}</p>' if teacher else ""]
        body.append(f'<div class="sheet{" cols2" if design.get("columns") == 2 else ""}">')
    else:
        body = [f"<h1>{html.escape(s.title)}</h1>", f'<p class="sub">{s.grade_level}-ci sinif · {len(items)} sual{label}</p>']
    if kind == "key":
        body.append(_key_table(items))
        essays = [it for it in items if it.qtype == "essay"]
        for it in essays:
            body.append(f'<div class="q"><p class="num">{it.number}. (yazılı)</p>{_p(answer_of(it))}' + (f'<div class="expl"><b>Qiymətləndirmə:</b> {_p(it.explanation)}</div>' if it.explanation else "") + "</div>")
    else:
        titles = section_titles(s)
        last_head = last_group = None
        for it in items:
            h = f"{titles.get(it.section, it.section)} — {QTYPE_LABELS[qkind(it)]}"
            if h != last_head and not design:
                body.append(f"<h2>{html.escape(h)}</h2>")
                last_head = h
            if it.group_no is not None and it.group_no != last_group and it.passage:
                lead = "Mətni oxuyun." if design else "Mətni oxuyun və suallara cavab verin."
                body.append(f'<div class="passage"><p class="lead">{lead}</p>{_p(it.passage)}</div>')
            last_group = it.group_no
            q = [f'<div class="q"><p><span class="num">{it.number}.</span> {html.escape(it.stem or "").replace(chr(10), "<br/>")}</p>']
            if it.image_url and images.get(it.image_url):
                q.append(f'<img src="{images[it.image_url]}" alt=""/>')
            if it.qtype in ("mcq", "choice_group"):
                q.append('<div class="choices">' + "".join(f"<p><b>{c['key']})</b> {html.escape(c.get('text', ''))}</p>" for c in (it.options or {}).get("choices") or []) + "</div>")
            elif it.qtype == "tf":
                q.append('<div class="choices"><p><b>D)</b> Doğru &nbsp;&nbsp; <b>Y)</b> Yanlış</p></div>')
            elif it.qtype == "grid_in":
                q.append('<p class="grid">Cavab: <span></span><span></span><span></span></p>')
            elif not teacher:
                q.append('<div class="lines">' + "<div></div>" * 5 + "</div>")
            if teacher:
                q.append(_teacher_meta(it))
            q.append("</div>")
            body.append("".join(q))
        if design and kind != "key":
            body.append("</div>")
        if teacher:
            body.append('<h2 class="break">Cavab açarı</h2>' + _key_table(items))
    css = SAMPLE_PDF_CSS if design and kind != "key" else SET_PDF_CSS
    return f'<!DOCTYPE html><html lang="az"><head><meta charset="utf-8"/><title>{html.escape(s.title)}</title><style>{css}</style></head><body>{"".join(body)}</body></html>'


SAMPLE_BOOK_CSS = """
body { font-family: "Segoe UI", "Noto Sans", Arial, sans-serif; font-size: 10.6pt; line-height: 1.32; color: #1c1c1c; margin: 0; }
.blk { break-inside: avoid; margin: 0 0 8px; }
.blk .q, .blk .passage { margin-bottom: 0; }
.subjwrap { text-align: center; margin: 0 0 7px; }
.subj { display: inline-block; background: #e31c23; color: #fff; border-radius: 12px; padding: 2px 16px 3px; font-weight: 700; font-size: 11pt; }
.passage { border: 1.4px solid #7eb6d9; border-radius: 8px; padding: 6px 8px; margin: 0 0 8px; background: #f4faff; }
.passage p { margin: 0; text-align: justify; }
.passage .lead { color: #d0121a; font-weight: 700; text-align: center; margin: 0 0 4px; }
.q { margin: 0 0 8px; }
.q p { margin: 0.12em 0; }
.num, .choices b { color: #e31c23; font-weight: 700; }
.q img { max-width: 100%; max-height: 32mm; object-fit: contain; display: block; margin: 4px 0; }
.choices { display: flex; flex-direction: column; gap: 3px; margin-top: 3px; }
.choices.pair { display: grid; grid-template-columns: 1fr 1fr; gap: 4px 6px; }
.choices p { margin: 0; display: flex; align-items: flex-start; gap: 4px; }
.choices span { flex: 1; border-radius: 9px; padding: 1px 7px 2px; border: 1px solid #f0c2c6; background: #fdecee; }
.choices p:nth-child(2) span { background: #eaf7ee; border-color: #b7dfc0; }
.choices p:nth-child(3) span { background: #fff6d8; border-color: #ead48a; }
.choices p:nth-child(4) span { background: #eaf2fb; border-color: #b7cceb; }
.choices p:nth-child(5) span { background: #f4eefb; border-color: #d2c2ea; }
.meta { color: #444; font-size: 8.5pt; margin-top: 2px; }
.expl { font-size: 9pt; }
.note { text-align: center; color: #b42318; font-weight: 700; margin: 0 0 6px; }
"""


_AZ = "A-Za-zƏəĞğİıIÖöŞşÜüÇç"


def _split_glued(word: str) -> str:
    """bir-birindənfərqlənir kimi bitişik yazılmış sözləri ayırır."""
    core = word.strip(".,;:!?")
    tail_punct = word[len(core):] if word.startswith(core) else ""
    m = re.fullmatch(rf"([{_AZ}]+)-([{_AZ}]{{4,}})([{_AZ}]{{5,}})", core)
    if not m:
        return word
    word = core
    head, mid, tail = m.group(1), m.group(2), m.group(3)
    for cut in range(4, len(mid) + 1):
        left, right = mid[:cut], mid[cut:] + tail
        if left.endswith(("dən", "dan", "dən", "lər", "lar", "lik", "lıq")) and len(right) >= 5:
            return f"{head}-{left} {right}{tail_punct}"
    return word + tail_punct


def clean_passage(passage: str | None) -> str:
    """Sətir tirelərini birləşdirir, mətnə düşmüş işarə qalıqlarını silir."""
    text = passage or ""
    text = re.sub(rf"([{_AZ}])-\s+([{_AZ}])", r"\1\2", text)
    text = " ".join(_split_glued(word) for word in text.split(" "))
    text = re.sub(r"\*\*\s*ж", " ", text)
    text = re.sub(r"\bRAK\b", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _fold(text: str) -> str:
    return re.sub(r"\s+", "", text or "").lower()


def _clean_stem(stem: str, passage: str | None) -> str:
    text = (stem or "").strip()
    text = re.sub(r"\(\s*Şəkil\s*:.*\)", " ", text, flags=re.I)
    text = re.sub(r"\([^)]*mətnə əsasən[^)]*\)", " ", text, flags=re.I)
    body = clean_passage(passage)
    if len(body) >= 40 and _fold(body)[:40] in _fold(text):
        text = re.sub(r"«[^»]*»", " ", text)
        text = re.sub(r"\bMətn\s*:\s*", " ", text)
        # Mətn stemə köçürülübsə, sual cümləsi mötərizədən sonra qalır.
        folded = _fold(text)
        needle = _fold(body)[:48]
        at = folded.find(needle)
        if at >= 0:
            # Boşluqsuz müqayisədən sonra sualın özünü saxla: son sual cümləsi.
            parts = re.split(r"(?<=[.?])\s+", text)
            kept = [p for p in parts if _fold(body)[:24] not in _fold(p) and "mətnə əsasən" not in p.lower()]
            text = " ".join(kept) if kept else text
    return re.sub(r"\s+", " ", text).strip(" .;:") or (stem or "").strip()


def choice_limit(s: AiBrainSet, it: AiBrainSetItem) -> int:
    layout = (s.config or {}).get("layout") or {}
    raw = layout.get("choices") or {}
    n = int((it.options or {}).get("n_choices") or raw.get(str(it.number)) or raw.get(it.number) or 0)
    if not n and raw:
        vals = [int(v) for v in raw.values()]
        n = max(set(vals), key=vals.count)
    return n


def visible_choices(s: AiBrainSet, it: AiBrainSetItem, fallback: int = 0) -> list[dict]:
    choices = list((it.options or {}).get("choices") or [])
    limit = choice_limit(s, it) or fallback
    key = str((it.options or {}).get("correct_key") or "")
    if it.qtype == "mcq" and limit and len(choices) > limit and key[:1] in "ABCDE"[:limit]:
        choices = choices[:limit]
    out = []
    for c in choices:
        text = str(c.get("text") or "")
        if re.fullmatch(r"\d[\d\s]*\s*[–-]\s*\d[\d\s]*", text):
            text = re.sub(r"\s*[–-]\s*", "; ", text.strip())
        out.append({**c, "text": text})
    return out


def _choice_html(choices: list[dict]) -> str:
    texts = [str(c.get("text") or "") for c in choices]
    pair = bool(texts) and all(len(t) <= 22 for t in texts)
    rows = "".join(
        f"<p><b>{html.escape(str(c.get('key') or ''))})</b> <span>{html.escape(str(c.get('text') or ''))}</span></p>"
        for c in choices
    )
    return f'<div class="choices{" pair" if pair else ""}">{rows}</div>'


def _passage_chunks(passage: str) -> list[str]:
    text = re.sub(r"\s+", " ", passage or "").strip()
    if len(text) <= 520:
        return [text] if text else []
    parts, buf = [], ""
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if buf and len(buf) + len(sentence) > 480:
            parts.append(buf)
            buf = sentence
        else:
            buf = f"{buf} {sentence}".strip()
    if buf:
        parts.append(buf)
    return parts


def sample_blocks(s: AiBrainSet, items: list[AiBrainSetItem], images: dict[str, str], *, teacher: bool) -> list[dict]:
    """Nümunə kitabçası üçün ölçüləcək bloklar. Hər blok bir sütuna bütöv düşür."""
    titles = section_titles(s)
    order = {code: i for i, code in enumerate(titles)}
    rows = sorted(items, key=lambda it: (order.get(it.section, 99), it.number, it.id or 0))
    blocks: list[dict] = []
    if teacher:
        blocks.append({"subject": titles.get(rows[0].section, rows[0].section) if rows else s.title, "html": f'<p class="note">{html.escape(s.title)} · MÜƏLLİM NÜSXƏSİ</p>'})
    counts = [len((it.options or {}).get("choices") or []) for it in rows if it.qtype == "mcq" and (it.options or {}).get("choices")]
    typical = max(set(counts), key=counts.count) if counts else 0
    last_section = last_group = None
    group_nums: dict[object, list[int]] = {}
    for it in rows:
        key = it.group_no if it.group_no is not None else (it.passage or None)
        if it.passage and key is not None:
            group_nums.setdefault(key, []).append(it.number)
    for it in rows:
        subject = titles.get(it.section, it.section)
        if it.section != last_section:
            blocks.append({"subject": subject, "html": f'<div class="subjwrap"><div class="subj">{html.escape(subject)}</div></div>'})
            last_section = it.section
            last_group = None
        key = it.group_no if it.group_no is not None else (it.passage or None)
        if it.passage and key != last_group:
            nums = group_nums.get(key) or [it.number]
            lead = f"{nums[0]}-{nums[-1]}-ci sualları mətnə əsasən cavablandırın." if len(nums) > 1 else "Mətni oxuyun."
            blocks.append({"subject": subject, "html": f'<div class="passage"><p class="lead">{html.escape(lead)}</p><p>{html.escape(clean_passage(it.passage))}</p></div>'})
            last_group = key
        stem = _clean_stem(it.stem or "", it.passage)
        q = [f'<div class="q"><p><span class="num">{it.number}.</span> {html.escape(stem).replace(chr(10), "<br/>")}</p>']
        if it.image_url and images.get(it.image_url):
            q.append(f'<img src="{images[it.image_url]}" alt=""/>')
        if it.qtype in ("mcq", "choice_group"):
            q.append(_choice_html(visible_choices(s, it, typical) if it.qtype == "mcq" else ((it.options or {}).get("choices") or [])))
        elif it.qtype == "tf":
            q.append(_choice_html([{"key": "D", "text": "Doğru"}, {"key": "Y", "text": "Yanlış"}]))
        elif it.qtype == "grid_in":
            q.append('<p>Cavab: ______</p>')
        if teacher:
            q.append(_teacher_meta(it))
        q.append("</div>")
        blocks.append({"subject": subject, "html": "".join(q)})
    return blocks


def sample_key_html(items: list[AiBrainSetItem]) -> str:
    return '<div class="q"><p class="num">Cavab açarı</p>' + _key_table(items) + "</div>"


def sample_measure_html(blocks: list[dict], col_mm: float) -> str:
    body = "".join(f'<div class="blk">{b["html"]}</div>' for b in blocks)
    return (
        f'<!DOCTYPE html><html lang="az"><head><meta charset="utf-8"/><style>{SAMPLE_BOOK_CSS}'
        f".wrap{{width:{col_mm:.2f}mm}}</style></head><body><div class=\"wrap\">{body}</div></body></html>"
    )


def sample_pages_html(pages: list[dict], design: dict) -> str:
    src_w, src_h = design["page"]
    box = design["content"]
    mm = lambda pt, axis: pt * (210 / src_w if axis == "x" else 297 / src_h)
    top, height = mm(box["top"], "y"), mm(box["bottom"] - box["top"], "y")
    left, right = mm(box["left"], "x"), mm(src_w - box["right"], "x")
    gap = mm(box["gap"], "x")
    width = 210 - left - right
    cols = 2 if design.get("columns") == 2 else 1
    col_w = (width - gap) / 2 if cols == 2 else width
    sheets = []
    for page in pages:
        columns = []
        for idx, blocks in enumerate(page["cols"]):
            x = left + idx * (col_w + gap)
            inner = "".join(f'<div class="blk">{page["html"][i]}</div>' for i in blocks)
            columns.append(f'<div class="col" style="left:{x:.2f}mm;top:{top:.2f}mm;width:{col_w:.2f}mm;height:{height:.2f}mm">{inner}</div>')
        rule = ""
        if cols == 2:
            rx = left + col_w + gap / 2
            rule = f'<div class="rule" style="left:{rx:.2f}mm;top:{top:.2f}mm;height:{height:.2f}mm"></div>'
        sheets.append(f'<section class="page">{rule}{"".join(columns)}</section>')
    css = (
        SAMPLE_BOOK_CSS
        + "@page{size:A4;margin:0} html,body{margin:0;padding:0}"
        + ".page{width:210mm;height:297mm;position:relative;overflow:hidden;page-break-after:always}"
        + ".col{position:absolute;overflow:hidden}"
        + ".rule{position:absolute;border-left:1.5px dashed #e31c23}"
    )
    return f'<!DOCTYPE html><html lang="az"><head><meta charset="utf-8"/><style>{css}</style></head><body>{"".join(sheets)}</body></html>'


def build_xlsx(s: AiBrainSet, items: list[AiBrainSetItem]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    wb = Workbook()
    ws = wb.active
    ws.title = "Suallar"
    ws.append(XLSX_HEAD)
    titles = section_titles(s)
    for it in items:
        choices = {c["key"]: c.get("text", "") for c in (it.options or {}).get("choices") or []}
        ws.append(
            [
                it.id, it.number, titles.get(it.section, it.section), QTYPE_LABELS[qkind(it)], it.topic_title or "", it.source_page,
                LEVEL_LABELS.get(it.target, it.target), round(it.difficulty) if it.difficulty is not None else None, it.bloom,
                ORIGIN_LABELS.get(it.origin, it.origin), it.status, it.stem or "", *(choices.get(k, "") for k in KEYS),
                answer_of(it) if it.qtype != "tf" else (it.options or {}).get("correct_key", ""), it.explanation or "",
            ]
        )
    for cell in ws[1]:
        cell.font = Font(bold=True)
    widths = {"A": 6, "B": 5, "C": 16, "D": 11, "E": 28, "L": 60, "R": 10, "S": 50}
    for col, w in widths.items():
        ws.column_dimensions[col].width = w
    for col in "MNOPQ":
        ws.column_dimensions[col].width = 22
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "C2"

    key = wb.create_sheet("Cavab açarı")
    key.append(["№", "Cavab"])
    for it in items:
        if it.qtype != "essay":
            key.append([it.number, (it.options or {}).get("correct_key", "")])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def parse_xlsx(data: bytes) -> list[dict]:
    """«Suallar» vərəqindən id üzrə düzəlişlər: sual, variantlar, cavab, izah."""
    from openpyxl import load_workbook

    wb = load_workbook(BytesIO(data), read_only=True, data_only=True)
    ws = wb["Suallar"] if "Suallar" in wb.sheetnames else wb.worksheets[0]
    rows = ws.iter_rows(values_only=True)
    head = [str(h or "").strip() for h in next(rows, [])]
    idx = {h: i for i, h in enumerate(head)}
    if "id" not in idx or "Sual" not in idx:
        raise ValueError("Bu fayl dəstin Excel ixracı deyil: «id» və «Sual» sütunları tapılmadı")
    out = []
    for row in rows:
        try:
            item_id = int(row[idx["id"]])
        except (TypeError, ValueError, IndexError):
            continue

        def cell(name: str) -> str | None:
            i = idx.get(name)
            if i is None or i >= len(row):
                return None
            v = row[i]
            return None if v is None else str(v).strip()

        out.append(
            {
                "id": item_id,
                "stem": cell("Sual"),
                "choices": {k: cell(k) for k in KEYS},
                "answer": cell("Cavab"),
                "explanation": cell("İzah"),
            }
        )
    return out
