"""AI Beyni materialları: dərslik şəkilləri/sxemləri (PDF-dən kəsilir) və oxu mətnləri (AI ilə tapılır)."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.entities import AiBrainAsset, AiBrainBook, AiBrainBookPage, AiBrainBookTopic
from app.services.ai_brain_books import LEASE_S, OcrUnavailable, claude_chat, open_document
from app.services.ai_question_generate import _extract_json_object
from app.services.storage import StorageService

logger = logging.getLogger(__name__)

FIG_MIN_SIDE = 60.0
FIG_MIN_AREA = 0.025
FIG_MAX_AREA = 0.85
PART_MIN_AREA = 0.002
MERGE_GAP = 8.0
TEXTBOX_WORDS = 35
TEXT_COVERAGE = 0.18
CAPTION_GAP = 28.0


@dataclass
class Figure:
    rect: object
    caption: str


def _merge(rects: list) -> list:
    import fitz

    rects = [fitz.Rect(r) for r in rects]
    changed = True
    while changed:
        changed = False
        out: list = []
        for r in rects:
            grown = fitz.Rect(r.x0 - MERGE_GAP, r.y0 - MERGE_GAP, r.x1 + MERGE_GAP, r.y1 + MERGE_GAP)
            for o in out:
                if grown.intersects(o):
                    o |= r
                    changed = True
                    break
            else:
                out.append(fitz.Rect(r))
        rects = out
    return rects


def _caption(words: list, rect) -> str:
    """Fiqurun altındakı (yoxdursa üstündəki) yaxın sətir — «Şəkil 3. …» kimi."""
    below = [w for w in words if rect.y1 <= w[1] <= rect.y1 + CAPTION_GAP and w[2] > rect.x0 and w[0] < rect.x1]
    above = [w for w in words if rect.y0 - CAPTION_GAP <= w[3] <= rect.y0 and w[2] > rect.x0 and w[0] < rect.x1]
    picked = below or above
    if not picked:
        return ""
    block = min(w[5] for w in picked)
    return " ".join(w[4] for w in sorted(picked, key=lambda w: (w[5], w[6], w[7])) if w[5] == block)[:300]


def page_figures(page) -> list[Figure]:
    """Səhifədəki şəkil və vektor sxem bölgələri: xırda parçalar birləşdirilir, fon şəkilləri və mətn qutuları atılır."""
    area = page.rect.width * page.rect.height
    parts = []
    has_image: list = []
    for img in page.get_images(full=True):
        for r in page.get_image_rects(img[0]):
            a = r.width * r.height
            if PART_MIN_AREA * area <= a <= FIG_MAX_AREA * area:
                parts.append(r)
                has_image.append(r)
    try:
        for r in page.cluster_drawings():
            if r.width * r.height >= PART_MIN_AREA * area:
                parts.append(r)
    except Exception:  # noqa: BLE001
        pass
    words = page.get_text("words")
    out: list[Figure] = []
    for r in _merge(parts):
        r &= page.rect
        if r.width < FIG_MIN_SIDE or r.height < FIG_MIN_SIDE:
            continue
        if not FIG_MIN_AREA * area <= r.width * r.height <= FIG_MAX_AREA * area:
            continue
        inside = [w for w in words if r.x0 <= (w[0] + w[2]) / 2 <= r.x1 and r.y0 <= (w[1] + w[3]) / 2 <= r.y1]
        coverage = sum((w[2] - w[0]) * (w[3] - w[1]) for w in inside) / (r.width * r.height)
        if coverage > TEXT_COVERAGE or (len(inside) > TEXTBOX_WORDS and not any(r.intersects(h) for h in has_image)):
            continue
        out.append(Figure(r, _caption(words, r)))
    return sorted(out, key=lambda f: (f.rect.y0, f.rect.x0))


MAX_FIGURES = 400
SCAN_PAGES = 10
CROP_DPI = 150
CROP_MAX_PX = 1600
THUMB_MAX_PX = 512
REPEAT_PAGES = 3
CLASSIFY_BATCH = 6
CATEGORIES = ("photo", "illustration", "diagram", "chart", "map", "table", "text", "decoration", "other")
HIDDEN_CATEGORIES = {"table", "text", "decoration"}
PASSAGE_SUBJECTS = {"ana_dili", "ingilis"}
PASSAGE_MIN_WORDS = 60
PASSAGE_TEXT_CHARS = 20000
GENRES = ("hekayə", "nağıl", "şeir", "təmsil", "məqalə", "məktub", "dialoq", "digər")
SUBJECT_NAMES = {"ana_dili": "ana dili", "riyaziyyat": "riyaziyyat", "ingilis": "ingilis dili", "tebiet": "təbiət"}

CLASSIFY_PROMPT = """Sən {grade}-ci sinif {subject} dərsliyindən kəsilmiş şəkilləri təsnif edirsən. Şəkillər nömrə ilə verilir.
Hər şəkil üçün:
- category: photo (foto), illustration (rəsm), diagram (sxem, model, həndəsi fiqur, ədəd oxu), chart (qrafik, diaqram),
  map (xəritə), table (cədvəl), text (əsasən mətn: nümunə qutusu, qayda, tapşırıq), decoration (ikon, loqo, bəzək)
- description: dərsliyin dilində 1–2 cümlə — nə təsvir olunub; sxem və qrafikdə hansı anlayışı göstərdiyini,
  üzərindəki ədədləri və işarələri yaz.
Yalnız JSON: {{"items":[{{"n":1,"category":"diagram","description":"..."}}]}}"""

PASSAGE_PROMPT = """Bu, {grade}-ci sinif {subject} dərsliyinin «{title}» mövzusunun mətnidir.
İçindəki oxu mətnlərini tap: hekayə, nağıl, şeir, təmsil, məqalə, məktub, dialoq — ən az 60 sözlük bütöv mətnlər.
Tapşırıqlar, qaydalar, sual siyahıları və lüğət oxu mətni deyil.
Hər mətn üçün: title (başlıq; yoxdursa qısa ad), genre ({genres}),
first (mətnin ilk 8 sözü, dəqiq yazıldığı kimi), last (mətnin son 8 sözü, dəqiq yazıldığı kimi).
Mətn yoxdursa boş siyahı qaytar. Yalnız JSON: {{"passages":[{{"title":"...","genre":"hekayə","first":"...","last":"..."}}]}}"""


@dataclass
class Crop:
    page_no: int
    caption: str
    jpeg: bytes
    thumb: bytes
    width: int
    height: int
    repeated: bool = False


def _render_clip(page, rect) -> tuple[bytes, bytes, int, int]:
    """(tam jpeg, AI üçün kiçik jpeg, en, hündürlük) — bir dəfə render edilir."""
    dpi = min(CROP_DPI, int(CROP_MAX_PX * 72 / max(rect.width, rect.height)))
    pix = page.get_pixmap(clip=rect, dpi=max(dpi, 36))
    jpeg, w, h = pix.tobytes("jpeg", jpg_quality=80), pix.width, pix.height
    shrink = 0
    while max(w, h) >> shrink > THUMB_MAX_PX:
        shrink += 1
    if shrink:
        pix.shrink(shrink)
    return jpeg, pix.tobytes("jpeg", jpg_quality=70), w, h


class FigureScan:
    """Səhifələri hissə-hissə gəzir; 3+ dəfə təkrarlanan eyni şəkil (loqo, ikon) işarələnir."""

    def __init__(self) -> None:
        self.crops: list[Crop] = []
        self.first: dict[str, Crop] = {}
        self.count: dict[str, int] = {}

    @property
    def full(self) -> bool:
        return len(self.crops) >= MAX_FIGURES

    def scan(self, doc, start: int, stop: int) -> None:
        for i in range(start, stop):
            if self.full:
                return
            page = doc.load_page(i)
            for fig in page_figures(page):
                jpeg, thumb, w, h = _render_clip(page, fig.rect)
                digest = hashlib.md5(jpeg).hexdigest()
                self.count[digest] = self.count.get(digest, 0) + 1
                if digest not in self.first:
                    self.first[digest] = Crop(i + 1, fig.caption, jpeg, thumb, w, h)
                    self.crops.append(self.first[digest])

    def result(self) -> list[Crop]:
        for digest, n in self.count.items():
            if n >= REPEAT_PAGES:
                self.first[digest].repeated = True
        return self.crops[:MAX_FIGURES]


def extract_figures(data: bytes, filename: str) -> list[Crop]:
    doc = open_document(data, filename)
    scan = FigureScan()
    scan.scan(doc, 0, doc.page_count)
    return scan.result()


def parse_classes(raw: dict, n: int) -> list[tuple[str | None, str]]:
    out: list[tuple[str | None, str]] = [(None, "")] * n
    for item in raw.get("items") or []:
        if not isinstance(item, dict):
            continue
        try:
            k = int(item.get("n")) - 1
        except (TypeError, ValueError):
            continue
        if 0 <= k < n:
            cat = str(item.get("category") or "").strip().lower()
            out[k] = (cat if cat in CATEGORIES else "other", str(item.get("description") or "").strip()[:1000])
    return out


def topic_for_page(topics: list[tuple[int, int | None, int | None]], page_no: int) -> int | None:
    """(id, start, end) siyahısından səhifəni əhatə edən ən dar mövzu."""
    best = None
    for tid, start, end in topics:
        if start and start <= page_no <= (end or start):
            span = (end or start) - start
            if best is None or span < best[0]:
                best = (span, tid)
    return best[1] if best else None


_TOKEN = re.compile(r"[^\W_]+")


def _tokens(text: str) -> list[re.Match]:
    return list(_TOKEN.finditer(text))


def _find_seq(tokens: list[re.Match], words: list[str], start: int = 0) -> int | None:
    n = len(words)
    for i in range(start, len(tokens) - n + 1):
        if all(tokens[i + k].group().lower() == words[k] for k in range(n)):
            return i
    return None


def locate_passage(text: str, first: str, last: str) -> tuple[int, int] | None:
    """AI-ın verdiyi ilk/son sözlərə görə mətnin dəqiq sərhədləri (simvol mövqeyi); tapılmasa None."""
    tokens = _tokens(text)
    fw = [m.group().lower() for m in _TOKEN.finditer(first)]
    lw = [m.group().lower() for m in _TOKEN.finditer(last)]
    if not fw or not lw:
        return None
    a = None
    for k in (len(fw), 5, 3):
        if k <= len(fw) and (a := _find_seq(tokens, fw[:k])) is not None:
            break
    if a is None:
        return None
    for k in (len(lw), 5, 3):
        if k > len(lw):
            continue
        tail = lw[-k:]
        b = _find_seq(tokens, tail, a + 1)
        if b is not None:
            return tokens[a].start(), tokens[b + k - 1].end()
    return None


def parse_passages(raw: dict) -> list[dict]:
    out = []
    for p in raw.get("passages") or []:
        if not isinstance(p, dict) or not p.get("first") or not p.get("last"):
            continue
        genre = str(p.get("genre") or "").strip().lower()
        out.append(
            {
                "title": str(p.get("title") or "").strip()[:255] or None,
                "genre": genre if genre in GENRES else "digər",
                "first": str(p["first"]),
                "last": str(p["last"]),
            }
        )
    return out


def joined_pages(pages: dict[int, str], start: int, end: int | None) -> tuple[str, list[tuple[int, int]]]:
    """Mövzu səhifələrini birləşdirir; (mətn, [(başlanğıc mövqe, səhifə)])."""
    parts, marks, pos = [], [], 0
    for p in range(start, (end or start) + 1):
        body = pages.get(p, "")
        marks.append((pos, p))
        parts.append(body)
        pos += len(body) + 1
    return "\n".join(parts)[:PASSAGE_TEXT_CHARS], marks


def page_at(marks: list[tuple[int, int]], pos: int) -> int:
    page = marks[0][1]
    for start, p in marks:
        if start <= pos:
            page = p
    return page


def word_count(text: str) -> int:
    return len(re.findall(r"[^\W\d_]+", text))


async def _classify(db: AsyncSession, book: AiBrainBook, crops: list[Crop]) -> tuple[list[tuple[str | None, str]], float]:
    content: list[dict] = [{"type": "text", "text": f"{len(crops)} şəkil:"}]
    for n, c in enumerate(crops, 1):
        text = f"Şəkil {n}" + (f" (altındakı yazı: {c.caption[:120]})" if c.caption else "")
        content.append({"type": "text", "text": text})
        b64 = base64.b64encode(c.thumb).decode("ascii")
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    prompt = CLASSIFY_PROMPT.format(grade=book.grade_level or "?", subject=SUBJECT_NAMES.get(book.subject, book.subject))
    reply, cost = await claude_chat(
        db, [{"role": "system", "content": prompt}, {"role": "user", "content": content}], max_tokens=1500
    )
    return parse_classes(_extract_json_object(reply), len(crops)), cost


async def _find_passages(db: AsyncSession, book: AiBrainBook, title: str, text: str) -> tuple[list[dict], float]:
    prompt = PASSAGE_PROMPT.format(
        grade=book.grade_level or "?",
        subject=SUBJECT_NAMES.get(book.subject, book.subject),
        title=title,
        genres="|".join(GENRES),
    )
    reply, cost = await claude_chat(
        db, [{"role": "system", "content": prompt}, {"role": "user", "content": text}], max_tokens=1500
    )
    return parse_passages(_extract_json_object(reply)), cost


def asset_prefix(book_id: int) -> str:
    return f"ai-brain/assets/{book_id}/"


async def claim_assets_book(db: AsyncSession) -> int | None:
    now = datetime.utcnow()
    stmt = (
        select(AiBrainBook)
        .where(
            AiBrainBook.status.in_(("ready", "partial")),
            AiBrainBook.topics_status == "ready",
            or_(
                AiBrainBook.assets_status == "pending",
                and_(
                    AiBrainBook.assets_status == "processing",
                    or_(AiBrainBook.lease_until.is_(None), AiBrainBook.lease_until < now),
                ),
            ),
        )
        .order_by(AiBrainBook.id)
        .limit(1)
    )
    if db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)
    book = await db.scalar(stmt)
    if book is None:
        await db.rollback()
        return None
    book.assets_status = "processing"
    book.assets_message = "Şəkillər kəsilir…"
    book.lease_until = now + timedelta(seconds=LEASE_S)
    await db.commit()
    return book.id


async def _touch(db: AsyncSession, book: AiBrainBook, message: str) -> None:
    book.assets_message = message
    book.lease_until = datetime.utcnow() + timedelta(seconds=LEASE_S)
    await db.commit()


async def process_assets(db: AsyncSession, book_id: int) -> None:
    book = await db.get(AiBrainBook, book_id)
    if book is None:
        return
    storage = StorageService()
    bucket = get_settings().minio_bucket_uploads
    await db.execute(delete(AiBrainAsset).where(AiBrainAsset.book_id == book_id))
    await asyncio.to_thread(storage.delete_prefix, bucket, asset_prefix(book_id))
    await db.commit()

    topics = [
        (t.id, t.start_page, t.end_page, t.title)
        for t in (
            await db.scalars(select(AiBrainBookTopic).where(AiBrainBookTopic.book_id == book_id).order_by(AiBrainBookTopic.order_no))
        ).all()
    ]
    ranges = [(tid, s, e) for tid, s, e, _ in topics]

    crops: list[Crop] = []
    if book.object_key:
        try:
            data = await asyncio.to_thread(storage.get_bytes, bucket, book.object_key)
            doc = await asyncio.to_thread(open_document, data, book.original_filename or "")
            scan = FigureScan()
            for start in range(0, doc.page_count, SCAN_PAGES):
                stop = min(start + SCAN_PAGES, doc.page_count)
                await asyncio.to_thread(scan.scan, doc, start, stop)
                await _touch(db, book, f"Şəkillər kəsilir: {stop}/{doc.page_count} səhifə")
                if scan.full:
                    break
            crops = scan.result()
        except Exception as exc:  # noqa: BLE001
            logger.warning("kitab %s şəkilləri kəsilmədi: %s", book_id, exc)
            book.assets_status, book.assets_message, book.lease_until = "error", f"Şəkillər kəsilmədi: {exc}"[:500], None
            await db.commit()
            return

    ai_off = False
    n_img = n_hidden = 0
    for k in range(0, len(crops), CLASSIFY_BATCH):
        batch = crops[k : k + CLASSIFY_BATCH]
        todo = [c for c in batch if not c.repeated]
        classes: dict[int, tuple[str | None, str]] = {}
        if todo and not ai_off:
            try:
                got, cost = await _classify(db, book, todo)
                classes = {id(c): g for c, g in zip(todo, got)}
                book.cost_usd = (book.cost_usd or 0) + cost
            except OcrUnavailable:
                ai_off = True
            except Exception as exc:  # noqa: BLE001
                logger.warning("kitab %s şəkil təsnifatı alınmadı: %s", book_id, exc)
        for j, c in enumerate(batch):
            category, description = ("decoration", "") if c.repeated else classes.get(id(c), (None, ""))
            key = f"{asset_prefix(book_id)}p{c.page_no}_{k + j}.jpg"
            await asyncio.to_thread(storage.upload_bytes, bucket, key, c.jpeg, "image/jpeg")
            hidden = category in HIDDEN_CATEGORIES
            db.add(
                AiBrainAsset(
                    book_id=book_id,
                    topic_id=topic_for_page(ranges, c.page_no),
                    kind="image",
                    page_no=c.page_no,
                    object_key=key,
                    width=c.width,
                    height=c.height,
                    category=category,
                    caption=c.caption or None,
                    description=description or None,
                    hidden=hidden,
                )
            )
            n_img += 1
            n_hidden += hidden
        await _touch(db, book, f"Şəkillər: {min(k + CLASSIFY_BATCH, len(crops))}/{len(crops)}")

    n_pass = 0
    if book.subject in PASSAGE_SUBJECTS and not ai_off:
        rows = (
            await db.execute(select(AiBrainBookPage.page_no, AiBrainBookPage.content).where(AiBrainBookPage.book_id == book_id))
        ).all()
        pages = {p: c or "" for p, c in rows}
        todo_topics = [t for t in topics if t[1]]
        for i, (tid, start, end, title) in enumerate(todo_topics, 1):
            text, marks = joined_pages(pages, start, end)
            if word_count(text) < PASSAGE_MIN_WORDS:
                continue
            try:
                found, cost = await _find_passages(db, book, title, text)
            except OcrUnavailable:
                ai_off = True
                break
            except Exception as exc:  # noqa: BLE001
                logger.warning("kitab %s mövzu %s mətnləri tapılmadı: %s", book_id, tid, exc)
                continue
            book.cost_usd = (book.cost_usd or 0) + cost
            for p in found:
                span = locate_passage(text, p["first"], p["last"])
                if span is None:
                    continue
                body = text[span[0] : span[1]].strip()
                if word_count(body) < PASSAGE_MIN_WORDS:
                    continue
                db.add(
                    AiBrainAsset(
                        book_id=book_id,
                        topic_id=tid,
                        kind="passage",
                        page_no=page_at(marks, span[0]),
                        category=p["genre"],
                        title=p["title"],
                        text=body,
                        word_count=word_count(body),
                    )
                )
                n_pass += 1
            await _touch(db, book, f"Oxu mətnləri: {i}/{len(todo_topics)} mövzu")

    msg = f"{n_img - n_hidden} şəkil/sxem"
    if n_hidden:
        msg += f" (+{n_hidden} gizli)"
    if book.subject in PASSAGE_SUBJECTS:
        msg += f" · {n_pass} oxu mətni"
    if ai_off:
        msg += " · AI deaktiv — təsnif olunmadı"
    book.assets_status, book.assets_message, book.lease_until = "ready", msg, None
    await db.commit()
