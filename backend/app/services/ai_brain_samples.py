"""AI Beyni — format nümunələri.

Nümunə imtahan PDF-i səhifə-səhifə şəkil kimi AI-yə göstərilir, suallar nömrələri ilə ayrılır.
Sual dəsti yaradılanda hər nömrə üçün nümunədəki eyni nömrənin mətni və səhifə şəkli generasiyaya əlavə olunur.
"""

from __future__ import annotations

import asyncio
import base64
import difflib
import logging
import re
import uuid
from datetime import datetime, timedelta

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.entities import AiBrainSample, AiBrainSampleQuestion
from app.services.ai_brain_books import LEASE_S, OcrUnavailable, claude_chat, open_document
from app.services.ai_question_generate import _extract_json_object
from app.services.storage import StorageService

logger = logging.getLogger(__name__)

MAX_SAMPLE_BYTES = 50 * 1024 * 1024
MAX_SAMPLE_PAGES = 60
PAGE_DPI = 110
BATCH_PAGES = 2
SIMILAR = 0.8
KINDS = ("mcq", "multi", "choice_group", "grid_in", "essay", "tf", "other")

SPLIT_PROMPT = """Sən imtahan redaktorusan. Şəkildə nümunə imtahanın bir səhifəsi var. Səhifədəki bütün sualları nömrələri ilə çıxar.
Yalnız JSON qaytar: {"questions":[{"n":sualın nömrəsi,"kind":"mcq|multi|choice_group|grid_in|essay|tf|other","text":"sualın tam mətni"}]}
Qaydalar:
- n — sualın imtahandakı nömrəsi (səhifədə yazılan). Nömrəsi görünməyən mətni (təlimat, başlıq) at.
- text — şərt, variantlar (A) ... E)), bəndlər (1. 2. 3. ...), cədvəl və ya şəklin qısa təsviri, cavab yeri və tələb (məsələn «cavabı xanaya yazın», «ən azı 120 söz») daxil olmaqla.
- Cavabı YAZMA. Mətni olduğu kimi saxla, yalnız aşkar OCR səhvlərini düzəlt.
- kind: mcq — bir düzgün variant; multi — bir neçə düzgün variant; choice_group — bəndlər üçün hərf seçimi (doğru/yanlış, uyğunluq);
  grid_in — cavab ədəd/kod kimi yazılır; essay — açıq yazılı cavab; tf — doğru/yanlış; other — digər.
- Sual əvvəlki səhifədən davam edirsə, eyni nömrə ilə yaz."""


def too_similar(a: str, b: str) -> bool:
    norm = lambda t: re.sub(r"[\W_]+", " ", (t or "").replace("İ", "i").lower()).strip()  # noqa: E731
    x, y = norm(a), norm(b)
    if len(x) < 40 or len(y) < 40:
        return False
    return difflib.SequenceMatcher(None, x, y).ratio() >= SIMILAR


def parse_page(raw: dict) -> list[dict]:
    out = []
    for q in raw.get("questions") or []:
        if not isinstance(q, dict):
            continue
        try:
            n = int(q.get("n"))
        except (TypeError, ValueError):
            continue
        text = str(q.get("text") or "").strip()
        if not 1 <= n <= 300 or len(text) < 3:
            continue
        kind = str(q.get("kind") or "other").lower()
        out.append({"n": n, "kind": kind if kind in KINDS else "other", "text": text})
    return out


def merge_pages(found: list[tuple[int, list[dict]]]) -> dict[int, dict]:
    """(səhifə, suallar) siyahısını nömrə üzrə birləşdirir; davam edən sualın mətni əlavə olunur."""
    out: dict[int, dict] = {}
    for page_no, items in found:
        for q in items:
            cur = out.get(q["n"])
            if cur is None:
                out[q["n"]] = {"kind": q["kind"], "text": q["text"], "pages": [page_no]}
                continue
            if page_no not in cur["pages"]:
                cur["pages"].append(page_no)
                cur["text"] = f"{cur['text']}\n{q['text']}"
            if cur["kind"] == "other":
                cur["kind"] = q["kind"]
    return out


def fold_az(text: str) -> str:
    return (text or "").replace("İ", "i").replace("I", "ı").replace("\u0307", "").casefold().strip()


def _head_codes() -> dict[str, str]:
    from app.services.ai_brain_books import SUBJECT_LABELS

    codes = {fold_az(label): code for code, label in SUBJECT_LABELS.items()}
    codes[fold_az("Oxuyub-anlama")] = "ana_dili"
    return codes


_Q_ANY = re.compile(r"(?m)^\s*(\d{1,3})\s*[\.\)]")


def _pick_run(nums: set[int], prev_end: int) -> list[int]:
    ordered = sorted(nums)
    runs: list[list[int]] = []
    for n in ordered:
        if runs and n == runs[-1][-1] + 1:
            runs[-1].append(n)
        else:
            runs.append([n])
    if not runs:
        return []
    want = prev_end + 1
    for run in runs:
        if run[0] == want:
            return run
    for run in runs:
        if run[0] == 1:
            return run
    return max(runs, key=len)


def pdf_sections(page_texts: list[str]) -> list[dict]:
    """PDF mətnindən fənn bölmələri. Sualın içindəki 1. 2. bəndləri bölmə sayına düşmür."""
    heads = _head_codes()
    raw: list[dict] = []
    current: str | None = None
    for page_no, text in enumerate(page_texts, 1):
        chunks: list[tuple[str | None, str]] = []
        buf: list[str] = []
        subj = current
        for line in (text or "").splitlines():
            hit = heads.get(fold_az(line))
            if hit:
                if buf:
                    chunks.append((subj, "\n".join(buf)))
                    buf = []
                subj = hit
                current = hit
            else:
                buf.append(line)
        if buf:
            chunks.append((subj, "\n".join(buf)))
        for subj, body in chunks:
            if not subj:
                continue
            nums = {int(n) for n in _Q_ANY.findall(body) if 1 <= int(n) <= 300}
            if not raw or raw[-1]["subject"] != subj:
                raw.append({"subject": subj, "nums": set(), "pages": set()})
            raw[-1]["nums"].update(nums)
            raw[-1]["pages"].add(page_no)
    out: list[dict] = []
    prev = 0
    for sec in raw:
        picked = _pick_run(sec["nums"], prev)
        if not picked:
            continue
        out.append({"subject": sec["subject"], "numbers": picked, "pages": sorted(sec["pages"]), "count": len(picked)})
        prev = picked[-1]
    return out


_CYR = re.compile(r"[А-Яа-яЁёІі]")
_AZ_LETTER = re.compile(r"[əğıöüşçƏĞİÖÜŞÇ]")
_MATH_HINT = re.compile(
    r"ədəd|hesabla|tənlik|bərabər|cəm|fərq|hasil|nisbət|faiz|bucaq|üçbucaq|perimetr|sahə|kvadrat|yuvarlaq|mərtəbə|\d\s*[+\-−×x*:/=<>]",
    re.IGNORECASE,
)
_SUBJECT_HINTS = (
    ("riyaziyyat", _MATH_HINT),
    ("fizika", re.compile(r"qüvvə|sürət|cisim|enerji|volt|amper|işıq şüa", re.IGNORECASE)),
    ("kimya", re.compile(r"maddə|reaksiya|molekul|atom|turşu|məhlul|oksid", re.IGNORECASE)),
    ("biologiya", re.compile(r"hüceyrə|orqanizm|fotosintez|irsiyyət", re.IGNORECASE)),
    ("tebiet", re.compile(r"bitki|heyvan|təbiət|hava|su dövran", re.IGNORECASE)),
    ("cografiya", re.compile(r"xəritə|materik|iqlim|ölkənin paytaxt", re.IGNORECASE)),
    ("ingilis", re.compile(r"\b(the|which|choose|correct|answer|what|who|how|complete)\b", re.IGNORECASE)),
)


def infer_subject(text: str, sector: str = "az") -> str | None:
    """Oxunmuş sual mətnindən fənn. Başlıq olmayanda işlədilir."""
    raw = text or ""
    digits = len(re.findall(r"\d", raw))
    if digits >= 3 and _MATH_HINT.search(raw):
        return "riyaziyyat"
    for code, hint in _SUBJECT_HINTS:
        if code != "riyaziyyat" and code != "ingilis" and hint.search(raw):
            return code
    cyr = len(_CYR.findall(raw))
    latin = len(re.findall(r"[A-Za-z]", raw))
    if cyr >= 3 and cyr >= latin:
        return "ana_dili" if sector == "ru" else "rus_dili"
    if _SUBJECT_HINTS[-1][1].search(raw) and not _AZ_LETTER.search(raw):
        return "ingilis"
    if _AZ_LETTER.search(raw) or re.search(r"\b(hansı|cümlə|sözü|mətnə)\b", raw, re.IGNORECASE):
        return "dovlet_dili" if sector == "ru" else "ana_dili"
    if latin >= 12 and latin > cyr and not _AZ_LETTER.search(raw):
        return "ingilis"
    return None


def _smooth_subjects(labels: list[str | None]) -> list[str | None]:
    out = list(labels)
    for i, label in enumerate(out):
        if label is None:
            out[i] = next((x for x in out[i + 1 :] if x), None) or next((x for x in reversed(out[:i]) if x), None)
    for i in range(1, len(out) - 1):
        if out[i - 1] and out[i - 1] == out[i + 1] and out[i] != out[i - 1]:
            out[i] = out[i - 1]
    return out


def sections_from_reading(items: list[dict], sector: str = "az") -> list[dict]:
    """Başlıqsız nümunədə fənn bölmələri sual mətnindən qurulur. items: page, n, text."""
    labels = _smooth_subjects([infer_subject(str(it.get("text") or ""), sector) for it in items])
    sections: list[dict] = []
    for it, subj in zip(items, labels):
        if not subj:
            continue
        page_no = int(it["page"])
        number = int(it["n"])
        if not sections or sections[-1]["subject"] != subj:
            sections.append({"subject": subj, "numbers": [], "pages": [], "count": 0})
        sec = sections[-1]
        if number not in sec["numbers"]:
            sec["numbers"].append(number)
        if page_no not in sec["pages"]:
            sec["pages"].append(page_no)
    for sec in sections:
        sec["count"] = len(sec["numbers"])
    return [sec for sec in sections if sec["count"]]


def _stitch_reading(found: list[tuple[int, list[dict]]], sector: str) -> list[dict]:
    items = [{"page": page_no, "n": q["n"], "text": q["text"], "kind": q["kind"]} for page_no, qs in found for q in qs]
    sections = sections_from_reading(items, sector)
    if not sections:
        return []
    merged: dict[tuple[int, int], dict] = {}
    cursor = 0
    for page_no, qs in found:
        for q in qs:
            while cursor < len(sections) - 1 and q["n"] not in sections[cursor]["numbers"]:
                cursor += 1
            si = cursor if q["n"] in sections[cursor]["numbers"] else None
            if si is None:
                si = next((i for i, sec in enumerate(sections) if page_no in sec["pages"] and q["n"] in sec["numbers"]), None)
            if si is None:
                continue
            key = (si, q["n"])
            cur = merged.get(key)
            if cur is None:
                merged[key] = {"kind": q["kind"], "text": q["text"], "pages": [page_no], "src": q["n"], "section": si}
            elif page_no not in cur["pages"]:
                cur["pages"].append(page_no)
                cur["text"] = f"{cur['text']}\n{q['text']}"
    seen: dict[int, int] = {}
    restart = any(seen.update({src: seen.get(src, 0) + 1}) or seen[src] > 1 for _si, src in merged)
    out, seq = [], 1
    for si, sec in enumerate(sections):
        for src in sec["numbers"]:
            item = merged.get((si, src))
            if not item:
                continue
            out.append({**item, "number": seq if restart else src})
            seq += 1
    return out


def stitch_questions(found: list[tuple[int, list[dict]]], page_texts: list[str], sector: str = "az") -> list[dict]:
    """Fənn nömrəsi yenidən başlayanda sualları ayrı saxlayır və ardıcıl nömrələyir."""
    sections = pdf_sections(page_texts)
    if not sections:
        return _stitch_reading(found, sector)
    heads = _head_codes()
    owner: dict[tuple[int, int], int] = {}
    current: str | None = None
    by_subject_page: dict[tuple[int, str], int] = {}
    for si, sec in enumerate(sections):
        for page_no in sec["pages"]:
            by_subject_page[(page_no, sec["subject"])] = si
    for page_no, text in enumerate(page_texts, 1):
        subj = current
        allowed = set()
        bucket: dict[str, set[int]] = {}
        for line in (text or "").splitlines():
            hit = heads.get(fold_az(line))
            if hit:
                subj = hit
                current = hit
                continue
            if not subj:
                continue
            for n in _Q_ANY.findall(line):
                bucket.setdefault(subj, set()).add(int(n))
        for subj, nums in bucket.items():
            si = by_subject_page.get((page_no, subj))
            if si is None:
                continue
            allowed = set(sections[si]["numbers"])
            for n in nums:
                if n in allowed:
                    owner[(page_no, n)] = si
    merged: dict[tuple[int, int], dict] = {}
    taken: dict[tuple[int, int], int] = {}
    for page_no, items in found:
        for q in items:
            choices = [
                si
                for si, sec in enumerate(sections)
                if page_no in sec["pages"] and q["n"] in sec["numbers"]
            ]
            si = owner.get((page_no, q["n"]))
            if len(choices) > 1:
                si = next((s for s in choices if taken.get((s, q["n"])) != page_no), choices[-1])
            if si is None:
                continue
            taken[(si, q["n"])] = page_no
            key = (si, q["n"])
            cur = merged.get(key)
            if cur is None:
                merged[key] = {"kind": q["kind"], "text": q["text"], "pages": [page_no], "src": q["n"], "section": si}
                continue
            if page_no not in cur["pages"]:
                cur["pages"].append(page_no)
                cur["text"] = f"{cur['text']}\n{q['text']}"
            if cur["kind"] == "other":
                cur["kind"] = q["kind"]
    seen: dict[int, int] = {}
    restart = False
    for (_si, src) in merged:
        seen[src] = seen.get(src, 0) + 1
        if seen[src] > 1:
            restart = True
    out = []
    seq = 1
    for si, sec in enumerate(sections):
        for src in sec["numbers"]:
            item = merged.get((si, src))
            if not item:
                continue
            number = seq if restart else src
            out.append({**item, "number": number})
            seq += 1
    return out


def page_key(sample: AiBrainSample, page_no: int) -> str:
    return f"ai-brain/samples/{sample.id}/p{page_no}.jpg"


def store_sample_pages(sample: AiBrainSample, raw: bytes) -> tuple[int, list[str]]:
    """Səhifə şəkillərini saxlayır. AI çağırılmır."""
    doc = open_document(raw, sample.original_filename)
    storage, bucket = StorageService(), get_settings().minio_bucket_uploads
    texts: list[str] = []
    try:
        count = min(doc.page_count, MAX_SAMPLE_PAGES)
        for i in range(count):
            page = doc[i]
            texts.append(page.get_text() or "")
            jpeg = page.get_pixmap(dpi=PAGE_DPI).tobytes("jpeg", jpg_quality=80)
            storage.upload_bytes(bucket, page_key(sample, i + 1), jpeg, "image/jpeg")
        return count, texts
    finally:
        doc.close()


async def page_image(sample: AiBrainSample, page_no: int) -> bytes | None:
    try:
        return await asyncio.to_thread(StorageService().get_bytes, get_settings().minio_bucket_uploads, page_key(sample, page_no))
    except Exception:  # noqa: BLE001
        return None


async def claim_next_sample(db: AsyncSession) -> int | None:
    now = datetime.utcnow()
    stmt = (
        select(AiBrainSample)
        .where(
            or_(
                AiBrainSample.status == "queued",
                and_(AiBrainSample.status == "processing", or_(AiBrainSample.lease_until.is_(None), AiBrainSample.lease_until < now)),
            )
        )
        .order_by(AiBrainSample.id)
        .limit(1)
    )
    if db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)
    sample = await db.scalar(stmt)
    if sample is None:
        await db.rollback()
        return None
    sample.status, sample.status_message = "processing", "Oxunur…"
    sample.lease_until = now + timedelta(seconds=LEASE_S)
    await db.commit()
    return sample.id


async def process_sample(db: AsyncSession, sample_id: int) -> None:
    sample = await db.get(AiBrainSample, sample_id)
    if sample is None:
        return
    storage, bucket = StorageService(), get_settings().minio_bucket_uploads
    try:
        if not sample.object_key:
            if not sample.source_url:
                raise ValueError("Fayl yoxdur")
            from app.services.ai_brain_sources import download_book
            from app.services.ai_brain_telegram import download as tg_download
            from app.services.ai_brain_telegram import is_telegram

            sample.status_message = "Endirilir…"
            await db.commit()
            if is_telegram(sample.source_url):
                data, fname = await tg_download(db, sample.source_url)
            else:
                data, fname = await download_book(sample.source_url)
            if not fname.lower().endswith(".pdf"):
                raise ValueError("Format nümunəsi üçün PDF lazımdır")
            if len(data) > MAX_SAMPLE_BYTES:
                raise ValueError("Fayl 50 MB-dan böyük ola bilməz")
            key = f"ai-brain/samples/src/{uuid.uuid4().hex}_{fname}"
            await asyncio.to_thread(storage.upload_bytes, bucket, key, data, "application/pdf")
            sample.object_key, sample.original_filename, sample.byte_size = key, fname, len(data)
            await db.commit()
        await db.execute(delete(AiBrainSampleQuestion).where(AiBrainSampleQuestion.sample_id == sample.id))
        data = await asyncio.to_thread(storage.get_bytes, bucket, sample.object_key)
        doc = await asyncio.to_thread(open_document, data, sample.original_filename)
        found: list[tuple[int, list[dict]]] = []
        page_texts: list[str] = []
        cost = 0.0
        try:
            sample.page_count = min(doc.page_count, MAX_SAMPLE_PAGES)
            for i in range(sample.page_count):
                page = doc[i]
                page_texts.append(page.get_text() or "")
                jpeg = await asyncio.to_thread(lambda p=page: p.get_pixmap(dpi=PAGE_DPI).tobytes("jpeg", jpg_quality=80))
                await asyncio.to_thread(storage.upload_bytes, bucket, page_key(sample, i + 1), jpeg, "image/jpeg")
                b64 = base64.b64encode(jpeg).decode("ascii")
                reply, c = await claude_chat(
                    db,
                    [
                        {"role": "system", "content": SPLIT_PROMPT},
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": f"Səhifə {i + 1}."},
                                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                            ],
                        },
                    ],
                    max_tokens=8000,
                )
                cost += c
                found.append((i + 1, parse_page(_extract_json_object(reply))))
                sample.status_message = f"Oxunur {i + 1}/{sample.page_count}"
                sample.lease_until = datetime.utcnow() + timedelta(seconds=LEASE_S)
                await db.commit()
        finally:
            doc.close()
        stitched = stitch_questions(found, page_texts, sample.sector or "az")
        if not stitched:
            stitched = [
                {"number": n, "src": n, "section": 0, "kind": q["kind"], "text": q["text"], "pages": q["pages"]}
                for n, q in sorted(merge_pages(found).items())
            ]
        marks = {q["number"]: {"src": q["src"], "section": q["section"]} for q in stitched}
        for q in stitched:
            db.add(AiBrainSampleQuestion(sample_id=sample.id, number=q["number"], kind=q["kind"], text=q["text"][:20000], pages=q["pages"]))
        sample.n_questions = len(stitched)
        await db.commit()
        sample.status_message = "Analiz olunur…"
        await db.commit()
        from app.services.ai_brain_sample_analysis import analyze_sample

        cost += await analyze_sample(db, sample)
        rows = list((await db.scalars(select(AiBrainSampleQuestion).where(AiBrainSampleQuestion.sample_id == sample.id))).all())
        for row in rows:
            mark = marks.get(row.number)
            if mark:
                row.analysis = {**(row.analysis or {}), **mark}
        sample.cost_usd = (sample.cost_usd or 0) + cost
        nums = sorted(marks)
        gaps = [n for n in range(1, (nums[-1] if nums else 0) + 1) if n not in marks]
        sample.status = "ready" if stitched else "error"
        sample.status_message = (
            f"{len(stitched)} sual · xərc {sample.cost_usd:.2f} $" + (f" · tapılmayan nömrələr: {', '.join(map(str, gaps[:10]))}" if gaps else "")
            if stitched
            else "Nömrəli sual tapılmadı"
        )
    except OcrUnavailable:
        sample.status, sample.status_message = "error", "AI deaktivdir — Admin → Sistem ayarları → AI"
    except Exception as exc:  # noqa: BLE001
        logger.exception("nümunə %s emal olunmadı", sample_id)
        sample.status, sample.status_message = "error", f"Emal alınmadı: {exc}"[:500]
    sample.lease_until = None
    await db.commit()


class SampleRef:
    """Bir dəstin generasiyası üçün nümunə keşi."""

    def __init__(self, sample: AiBrainSample, questions: dict[int, AiBrainSampleQuestion]) -> None:
        self.sample = sample
        self.questions = questions
        self.images: dict[int, bytes | None] = {}

    async def image(self, page_no: int) -> bytes | None:
        if page_no not in self.images:
            self.images[page_no] = await page_image(self.sample, page_no)
        return self.images[page_no]


async def load_sample(db: AsyncSession, sample_id: int | None) -> SampleRef | None:
    if not sample_id:
        return None
    sample = await db.get(AiBrainSample, int(sample_id))
    if sample is None or sample.status != "ready":
        return None
    rows = (await db.scalars(select(AiBrainSampleQuestion).where(AiBrainSampleQuestion.sample_id == sample.id))).all()
    return SampleRef(sample, {q.number: q for q in rows})


_PASSAGE_RANGE = re.compile(
    r"(\d{1,3})\s*[-–—]\s*(\d{1,3})\s*[- ]?\s*(?:c[ıiuü]|cu|cı|ci|cü)?\s*sual", re.IGNORECASE
)
_CHOICE = re.compile(r"(?:^|\s|\n)([A-E])\s*[\)\.]", re.MULTILINE)
_IMAGE_WORDS = re.compile(r"şəkil(?!çi)|şəkl(?!çi)|diaqram|qrafik|cədvəl|sxem|model [ab]\b", re.IGNORECASE)
_SCHEME_WORDS = re.compile(r"diaqram|qrafik|cədvəl|sxem|model [ab]\b", re.IGNORECASE)
_READ_WORDS = re.compile(r"mətn|oxuyun|cümlə", re.IGNORECASE)
_Q_LINE = re.compile(r"^\s*(\d{1,3})\s*[\.\)]")
_CHOICE_LINE = re.compile(r"^\s*[A-E]\s*[\)\.]", re.IGNORECASE)
_FEATURE_IMAGE = {"figure", "scheme", "table"}


_FURNITURE = re.compile(
    r"^(?:\d{1,2}|\d+\s*-\s*c[ıiuü]\s*sinif|sınaq\b.*|oxu,\s*öyrən.*|dünyanı dəyiş.*)$",
    re.IGNORECASE,
)


def count_sentences(text: str) -> int:
    lines = [ln for ln in (text or "").splitlines() if ln.strip() and not _FURNITURE.match(ln.strip())]
    joined = re.sub(r"-\s*\n\s*", "", "\n".join(lines))
    joined = re.sub(r"\s+", " ", joined).strip()
    parts = [p for p in re.split(r"(?<=[.!?])\s+", joined) if len(re.findall(r"\w+", p)) >= 3]
    return len(parts)


def _subject_heads() -> set[str]:
    from app.services.ai_brain_books import SUBJECT_LABELS

    heads = {v.casefold() for v in SUBJECT_LABELS.values()}
    heads.add("oxuyub-anlama")
    return heads


def _prose_blocks(full_text: str) -> list[tuple[int, str]]:
    """Sual və variant sətri olmayan, ən azı 4 cümləlik mətn blokları. (başlanğıc sətri, mətn)."""
    lines = (full_text or "").splitlines()
    heads = _subject_heads()
    blocks: list[tuple[int, str]] = []
    buf: list[str] = []
    start = 0

    def flush() -> None:
        nonlocal buf
        body = "\n".join(buf).strip()
        words = re.findall(r"\w+", body, flags=re.UNICODE)
        if len(words) >= 40 and count_sentences(body) >= 4:
            blocks.append((start, body))
        buf = []

    for i, line in enumerate(lines):
        raw = line.strip()
        if not raw:
            if buf:
                buf.append(line)
            continue
        stop = _Q_LINE.match(line) or _CHOICE_LINE.match(line) or raw.casefold() in heads
        if stop:
            flush()
            start = i + 1
            continue
        if not buf:
            start = i
        buf.append(line)
    flush()
    return blocks


def reading_passages(full_text: str) -> list[dict]:
    """PDF mətnindən oxu mətnləri: sual aralığı və cümlə sayı. AI çağırılmır."""
    text = full_text or ""
    lines = text.splitlines()
    heads = _subject_heads()
    found: list[dict] = []

    def add(a: int, b: int, sentences: int) -> None:
        if a < b and b - a <= 30 and not any(p["from_q"] == a and p["to_q"] == b for p in found):
            found.append({"from_q": a, "to_q": b, "questions": b - a + 1, "sentences": sentences})

    for m in _PASSAGE_RANGE.finditer(text):
        a, b = int(m.group(1)), int(m.group(2))
        ctx = text[max(0, m.start() - 80) : m.end() + 20]
        if not (a < b and b - a <= 30 and _READ_WORDS.search(ctx)):
            continue
        tail = text[m.end() :]
        nl = tail.find("\n")
        tail = tail[nl + 1 :] if nl >= 0 else ""
        body_lines = []
        for line in tail.splitlines():
            if _Q_LINE.match(line):
                break
            body_lines.append(line)
        add(a, b, count_sentences("\n".join(body_lines)))

    covered = {n for p in found for n in range(p["from_q"], p["to_q"] + 1)}
    for start, body in _prose_blocks(text):
        prev = lines[start - 1].strip() if start else ""
        if _PASSAGE_RANGE.search(prev):
            continue
        owner = ""
        for line in reversed(lines[:start]):
            if line.strip().casefold() in heads:
                owner = line.strip().casefold()
                break
        allowed = {owner, "azərbaycan dili"} if owner in {"", "oxuyub-anlama", "azərbaycan dili"} else {owner}
        nums: list[int] = []
        for line in lines[start:]:
            raw = line.strip()
            if raw.casefold() in heads and raw.casefold() not in allowed:
                break
            hit = _Q_LINE.match(line)
            if hit:
                nums.append(int(hit.group(1)))
        uniq = sorted(set(nums))
        if len(uniq) < 2 or uniq[-1] - uniq[0] + 1 != len(uniq) or any(n in covered for n in uniq):
            continue
        add(uniq[0], uniq[-1], count_sentences(body))
        covered.update(uniq)
    found.sort(key=lambda p: p["from_q"])
    return found


def sample_layout(texts: dict[int, str], full_text: str = "", kinds: dict[int, str | None] | None = None) -> dict:
    """Nümunənin quruluşu: oxu mətni aralıqları, şəkilli nömrələr, hər nömrənin variant sayı.

    texts — nömrə → nümunə sualının mətni; full_text — PDF-in bütün mətni («Mətni oxuyun. 4-16-cı sualları…» təlimatları üçün).
    """
    found = reading_passages(full_text)
    if not found:
        blob = "\n".join(texts.values())
        for m in _PASSAGE_RANGE.finditer(blob):
            a, b = int(m.group(1)), int(m.group(2))
            ctx = blob[max(0, m.start() - 80) : m.end() + 20]
            if a < b and b - a <= 30 and _READ_WORDS.search(ctx):
                found.append({"from_q": a, "to_q": b, "questions": b - a + 1, "sentences": 0})
    passages = [[p["from_q"], p["to_q"]] for p in found]
    passage_sentences = {str(p["from_q"]): p["sentences"] for p in found if p["sentences"]}
    choices: dict[str, int] = {}
    images: list[int] = []
    for n, t in texts.items():
        letters = {c.upper() for c in _CHOICE.findall(t or "")}
        if len(letters) >= 3:
            choices[str(n)] = max(ord(c) for c in letters) - 64
        if _IMAGE_WORDS.search(t or ""):
            images.append(n)
    types: dict[str, dict] = {}
    for n in sorted(set(texts) | set(kinds or {})):
        t = texts.get(n, "")
        k = (kinds or {}).get(n) or ""
        if k == "multi":
            types[str(n)] = {"qtype": "mcq", "multi": True}
        elif k in ("mcq", "choice_group", "grid_in", "essay", "tf"):
            spec: dict = {"qtype": k}
            if k == "choice_group":
                parts = len(set(re.findall(r"(?:^|\n)\s*(\d{1,2})\s*[\.\)]", t or "")))
                spec["parts"] = min(12, max(2, parts or 4))
                spec["choices"] = min(5, max(2, choices.get(str(n), 2)))
            types[str(n)] = spec
    return {
        "passages": passages,
        "passage_sentences": passage_sentences,
        "images": sorted(images),
        "choices": choices,
        "types": types,
    }


def picture_hits(doc, sections: list[dict]) -> list[tuple[int, int]]:
    """Sualın yanındakı şəkil. Oxu mətninin illüstrasiyası sual sayılmır."""
    hits: list[tuple[int, int]] = []
    q_re = re.compile(r"^(\d{1,3})\s*[\.\)]")
    page_section: dict[int, list[int]] = {}
    for si, sec in enumerate(sections):
        for page_no in sec["pages"]:
            page_section.setdefault(page_no, []).append(si)
    for i in range(min(doc.page_count, MAX_SAMPLE_PAGES)):
        page = doc[i]
        page_no = i + 1
        questions: list[tuple[int, float, float]] = []
        data = page.get_text("dict")
        for block in data.get("blocks") or []:
            if block.get("type") != 0:
                continue
            for line in block.get("lines") or []:
                text = "".join(span.get("text") or "" for span in line.get("spans") or []).strip()
                box = line.get("bbox") or (0, 0, 0, 0)
                if box[2] < 0 or box[0] > page.rect.width or box[3] < 0 or box[1] > page.rect.height:
                    continue
                match = q_re.match(text)
                if match:
                    questions.append((int(match.group(1)), float(box[1]), float(box[0])))
        if not questions:
            continue
        mid = page.rect.width / 2
        for info in page.get_image_info():
            x0, y0, x1, y1 = info.get("bbox") or (0, 0, 0, 0)
            if x1 < 0 or x0 > page.rect.width or y1 < 0 or y0 > page.rect.height:
                continue
            if (x1 - x0) < 45 or (y1 - y0) < 45 or y0 < 100:
                continue
            col = x0 >= mid
            above = [q for q in questions if (q[2] >= mid) == col and q[1] <= y0 + 8]
            if not above:
                continue
            number = max(above, key=lambda q: q[1])[0]
            owners = [s for s in page_section.get(page_no) or [] if number in sections[s]["numbers"]]
            if len(owners) == 1:
                hits.append((owners[0], number))
            elif len(owners) > 1:
                hits.append((owners[-1] if col else owners[0], number))
    return hits


def card_sections(
    sections: list[dict],
    passages: list[dict],
    stored_images: set[int],
    analyses: dict[int, dict | None] | None,
    pictures: list[tuple[int, int]],
    schemes: set[int] | None = None,
) -> list[dict]:
    owners: dict[int, list[int]] = {}
    for si, sec in enumerate(sections):
        for n in sec["numbers"]:
            owners.setdefault(n, []).append(si)
    marked = [set() for _ in sections]
    for si, number in pictures:
        if 0 <= si < len(marked):
            marked[si].add(number)
    renumbered = any(isinstance((a or {}).get("src"), int) and (a or {}).get("src") != n for n, a in (analyses or {}).items())
    for n, analysis in (analyses or {}).items():
        if n not in stored_images:
            continue
        sec = (analysis or {}).get("section")
        src = (analysis or {}).get("src")
        if renumbered and isinstance(sec, int) and 0 <= sec < len(sections):
            marked[sec].add(int(src or n))
    if not renumbered:
        for n in stored_images:
            seats = owners.get(n) or []
            if len(seats) == 1:
                marked[seats[0]].add(n)
    out = []
    cursor = 1
    for si, sec in enumerate(sections):
        own = []
        nums = set(sec["numbers"])
        for p in passages:
            if p["from_q"] in nums or p["to_q"] in nums:
                own.append({"sentences": p["sentences"], "questions": p["questions"]})
        count = sec["count"]
        out.append(
            {
                "subject": sec["subject"],
                "count": count,
                "from_q": cursor,
                "to_q": cursor + count - 1,
                "images": len(marked[si]),
                "pictures": len(marked[si] - (schemes or set())),
                "schemes": len(marked[si] & (schemes or set())),
                "passages": own,
            }
        )
        cursor += count
    return out


async def load_layout(
    db: AsyncSession,
    sample: AiBrainSample,
    texts: dict[int, str],
    kinds: dict[int, str | None] | None = None,
    analyses: dict[int, dict | None] | None = None,
) -> dict:
    """PDF-dən mətn qatı oxunur (AI çağırılmır); mətn yoxdursa yalnız sual mətnləri işlənir."""
    full = ""
    doc = None
    if sample.original_filename.lower().endswith(".pdf"):
        try:
            from app.services.ai_brain_books import open_document

            data = await asyncio.to_thread(StorageService().get_bytes, get_settings().minio_bucket_uploads, sample.object_key)
            doc = await asyncio.to_thread(open_document, data, sample.original_filename)
            full = "\n".join(doc[i].get_text() for i in range(min(doc.page_count, MAX_SAMPLE_PAGES)))
        except Exception:  # noqa: BLE001
            logger.warning("nümunə %s PDF mətni oxunmadı", sample.id)
            doc = None
    try:
        layout = sample_layout(texts, full, kinds)
        images = set(layout.get("images") or [])
        for n, analysis in (analyses or {}).items():
            feats = set((analysis or {}).get("features") or [])
            if feats & _FEATURE_IMAGE:
                images.add(int(n))
        layout["images"] = sorted(images)
        schemes = set()
        for n in images:
            feats = set(((analyses or {}).get(n) or {}).get("features") or [])
            src = ((analyses or {}).get(n) or {}).get("src")
            num = int(src) if isinstance(src, int) else int(n)
            if _SCHEME_WORDS.search(texts.get(n) or "") or feats & {"scheme", "table"}:
                schemes.add(num)
        layout["schemes"] = sorted(schemes)
        if doc is not None:
            page_texts = [doc[i].get_text() or "" for i in range(min(doc.page_count, MAX_SAMPLE_PAGES))]
            sections = pdf_sections(page_texts)
            if not sections:
                qrows = list((await db.scalars(select(AiBrainSampleQuestion).where(AiBrainSampleQuestion.sample_id == sample.id))).all())
                reading = []
                for q in sorted(qrows, key=lambda row: row.number):
                    src = (q.analysis or {}).get("src") or q.number
                    reading.append({"page": min(q.pages or [1]), "n": int(src), "text": q.text})
                sections = sections_from_reading(reading, sample.sector or "az")
            passages = [
                {"from_q": a, "to_q": b, "questions": b - a + 1, "sentences": int((layout.get("passage_sentences") or {}).get(str(a)) or 0)}
                for a, b in layout.get("passages") or []
            ]
            layout["sections"] = card_sections(sections, passages, images, analyses, picture_hits(doc, sections) if sections else [], schemes)
            # Nömrə yenidən başlayıbsa generasiya ardıcıl nömrə gözləyir.
            if any((a or {}).get("src") not in (None, n) for n, a in (analyses or {}).items()):
                mapped = []
                sentences = {}
                for sec, raw in zip(layout["sections"], sections):
                    shift = sec["from_q"] - raw["numbers"][0]
                    for p in passages:
                        if p["from_q"] in raw["numbers"]:
                            a, b = p["from_q"] + shift, p["to_q"] + shift
                            mapped.append([a, b])
                            if p["sentences"]:
                                sentences[str(a)] = p["sentences"]
                if mapped:
                    layout["passages"] = mapped
                    layout["passage_sentences"] = sentences
        return layout
    finally:
        if doc is not None:
            doc.close()


def sample_match(ref: SampleRef | None, number: int, subject: str | None, layout: dict | None) -> AiBrainSampleQuestion | None:
    """Eyni nömrə bir neçə fəndə olanda nümunə sualını fənnə görə seçir."""
    if ref is None:
        return None
    hits = []
    for q in ref.questions.values():
        src = (q.analysis or {}).get("src")
        if (src if isinstance(src, int) else q.number) == number:
            hits.append(q)
    if len(hits) == 1:
        return hits[0]
    sections = (layout or {}).get("sections") or []
    if subject:
        for q in hits:
            si = (q.analysis or {}).get("section")
            if isinstance(si, int) and 0 <= si < len(sections) and sections[si].get("subject") == subject:
                return q
    return hits[0] if hits else ref.questions.get(number)


async def sample_parts(ref: SampleRef | None, numbers: list[int], rows: list[AiBrainSampleQuestion] | None = None) -> tuple[str, list[bytes]]:
    """Generasiya üçün: nömrələrin nümunə mətni və ən çox BATCH_PAGES səhifə şəkli."""
    if ref is None:
        return "", []
    qs = rows if rows else [ref.questions[n] for n in numbers if n in ref.questions]
    if not qs:
        return "", []
    lines = [
        "Format nümunəsi — bu nömrələr rəsmi nümunədə belə qurulub. Quruluşu, tapşırıq tipini, bənd və variant sayını, "
        "həcmi və cavab formasını eyni saxla; məzmunu (mətn, rəqəm, ad, kontekst) tamamilə yeni yaz, nümunəni köçürmə."
    ]
    pages: list[int] = []
    for q in qs:
        lines.append(f"Nümunə #{q.number} (səh {', '.join(map(str, q.pages or []))}):\n{q.text}")
        for p in q.pages or []:
            if p not in pages:
                pages.append(p)
    images = [img for p in pages[:BATCH_PAGES] if (img := await ref.image(p))]
    if images:
        lines.append("Nümunə səhifələrinin şəkli əlavə olunub (yalnız forma üçün).")
    return "\n\n".join(lines), images
