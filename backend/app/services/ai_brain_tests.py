"""AI Beyni köhnə testləri: sənədi oxumaq, suallara bölmək, AI ilə iki müstəqil həll, mövzu, Bloom, çətinlik, təkrar yoxlaması."""

from __future__ import annotations

import asyncio
import hashlib
import html
import io
import logging
import re
import uuid
from datetime import datetime, timedelta

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.entities import AiBrainBook, AiBrainBookTopic, AiBrainSample, AiBrainSampleQuestion, AiBrainTest, AiBrainTestQuestion
from app.services.ai_brain_books import LEASE_S, OcrUnavailable, claude_chat, open_document, read_document_page
from app.services.ai_question_generate import _extract_json_object
from app.services.storage import StorageService

logger = logging.getLogger(__name__)

TEST_EXT = (".pdf", ".docx")
MAX_TEST_BYTES = 50 * 1024 * 1024
CHUNK_CHARS = 9000
SOLVE_BATCH = 8
MAX_TOPICS = 150
QTYPES = ("mcq", "tf", "grid_in", "essay")
USABLE_STATUSES = ("draft", "approved", "flagged")
SUBJECT_NAMES = {"ana_dili": "ana dili", "riyaziyyat": "riyaziyyat", "ingilis": "ingilis dili", "tebiet": "təbiət"}
EXTRA_SUBJECTS = {
    "fizika": "fizika",
    "kimya": "kimya",
    "biologiya": "biologiya",
    "tarix": "tarix",
    "cografiya": "coğrafiya",
    "edebiyyat": "ədəbiyyat",
    "informatika": "informatika",
    "hayat_bilgisi": "həyat bilgisi",
    "rus_dili": "rus dili",
    "alman": "alman dili",
    "fransiz": "fransız dili",
    "ereb": "ərəb dili",
    "fars": "fars dili",
    "az_tarixi": "Azərbaycan tarixi",
    "umumi_tarix": "ümumi tarix",
    "turk_tarixi": "ortaq türk tarixi",
    "zefer_tarixi": "Zəfər tarixi",
    "musiqi": "musiqi",
    "tesviri": "təsviri incəsənət",
    "texnologiya": "texnologiya",
    "fiziki_terbiye": "fiziki tərbiyə",
    "cagiris": "çağırışaqədərki hazırlıq",
    "dovlet_dili": "dövlət dili",
}
ALL_SUBJECT_NAMES = {**SUBJECT_NAMES, **EXTRA_SUBJECTS}
MULTI_SUBJECT_RULE = (
    "\n- Test bir neçə fəndəndir: {names}. Hər sual üçün \"subject\" sahəsinə həmin fənnin kodunu yaz ({codes}). "
    "Fənn bölmə başlığından (məsələn «Riyaziyyat», «Ana dili») və sualın məzmunundan bilinir; başlıq görünmürsə əvvəlki sualın fənnini saxla."
)

SPLIT_PROMPT = (
    "Sən test redaktorusan. Aşağıda köhnə test sənədinin bir hissəsinin mətni var (OCR ola bilər). Sualları ayır.\n"
    'Yalnız JSON qaytar: {"questions":[{"qtype":"mcq|tf|grid_in|essay","stem":"sualın mətni",'
    '"choices":[{"key":"A","text":"variant"}],"has_image":false}],"tail":"sonda yarımçıq qalan sualın mətni və ya boş"}\n'
    "Qaydalar:\n"
    "- Sualın və variantların mətnini olduğu kimi saxla, yalnız aşkar OCR səhvlərini düzəlt. Cavabı YAZMA.\n"
    "- Sual nömrəsini stem-dən sil. Variantı olan sual mcq; doğru/yanlış sualı tf; variantsız, cavabı ədəd olan grid_in; "
    "açıq yazılı cavab tələb edən essay.\n"
    "- Variant hərfləri A, B, C, D, E olsun.\n"
    "- Sual şəklə, cədvələ və ya sxemə istinad edirsə has_image=true.\n"
    "- Başlıq, təlimat, ad-soyad xanası kimi sual olmayan hissələri at.\n"
    "- Hissənin sonunda sual yarımçıq kəsilibsə, onu questions-a yazma, tail-ə yaz."
)
SOLVE_PROMPT = (
    "Sən {grade}-ci sinif {subject} müəllimisən. Hər sualı diqqətlə, addım-addım həll et.\n"
    "Mövzular siyahısı:\n{topics}\n"
    'Yalnız JSON qaytar: {{"answers":[{{"i":sualın nömrəsi,"answer":"mcq üçün hərf, tf üçün T və ya F, grid_in üçün ədəd, '
    'essay üçün qısa nümunə cavab","explanation":"şagird üçün qısa addım-addım həll","bloom":1-6,"steps":1-10,'
    '"topic":"T<nömrə> və ya null"}}]}}\n'
    "bloom: 1 xatırlama, 2 anlama, 3 tətbiq, 4 təhlil, 5 qiymətləndirmə, 6 yaratma. steps: cavaba çatmaq üçün ayrı addımların sayı."
)
CHECK_PROMPT = (
    "Sən {grade}-ci sinif {subject} üzrə ekspertsən. Hər sualı özün, müstəqil həll et.\n"
    'Yalnız JSON qaytar: {{"answers":[{{"i":sualın nömrəsi,"work":"qısa hesablama və ya əsaslandırma",'
    '"answer":"mcq üçün hərf, tf üçün T və ya F, grid_in üçün ədəd"}}]}}'
)


def _low(t: str) -> str:
    return (t or "").replace("İ", "i").lower()


def stem_hash(stem: str, choices: list[dict] | None) -> str:
    text = stem + " ".join(str(c.get("text") or "") for c in choices or [])
    return hashlib.sha1(re.sub(r"[\W_]+", "", _low(text)).encode()).hexdigest()


def norm_answer(qtype: str, raw) -> str | None:
    s = str(raw or "").strip().upper()
    if not s or s in ("NULL", "NONE"):
        return None
    if qtype == "mcq":
        m = re.match(r"^\(?([A-E])\b", s)
        return m.group(1) if m else None
    if qtype == "tf":
        s = s.replace("İ", "I")
        if s[:1] in ("T", "D") or s.startswith("TRUE") or s.startswith("DOĞRU"):
            return "T"
        if s[:1] in ("F", "Y") or s.startswith("FALSE") or s.startswith("YANLIŞ"):
            return "F"
        return None
    if qtype == "grid_in":
        m = re.search(r"-?\d+(?:[.,]\d+)?", s.replace(" ", ""))
        return m.group(0).replace(",", ".") if m else None
    return None


def question_difficulty(bloom: int | None, steps: int | None) -> float | None:
    if bloom is None and steps is None:
        return None
    b = min(1.0, max(0.0, ((bloom or 2) - 1) / 4))
    s = min(1.0, max(0.0, ((steps or 1) - 1) / 5))
    return round(100 * (0.6 * b + 0.4 * s), 1)


def difficulty_level(score: float | None) -> str:
    if score is None or score < 35:
        return "easy" if score is not None else "medium"
    return "medium" if score < 60 else "hard"


def test_subjects(test: AiBrainTest) -> list[str]:
    return [s for s in test.subjects or [] if s] or [test.subject]


def split_prompt(subjects: list[str]) -> str:
    if len(subjects) < 2:
        return SPLIT_PROMPT
    names = ", ".join(f"{s} — {ALL_SUBJECT_NAMES.get(s, s)}" for s in subjects)
    return SPLIT_PROMPT + MULTI_SUBJECT_RULE.format(names=names, codes="|".join(subjects))


def fill_subjects(items: list[dict], subjects: list[str], start: str | None = None) -> str | None:
    """Fənni tanınmayan suala əvvəlki sualın fənni verilir; ilk suallar üçün birinci fənn."""
    cur = start
    for it in items:
        s = it.get("subject")
        if s in subjects:
            cur = s
        it["subject"] = cur or subjects[0]
    return cur


def parse_split(raw: dict) -> tuple[list[dict], str]:
    out = []
    for q in raw.get("questions") or []:
        if not isinstance(q, dict):
            continue
        stem = re.sub(r"[ \t]+", " ", str(q.get("stem") or "")).strip()
        if len(stem) < 3:
            continue
        qtype = str(q.get("qtype") or "mcq").lower()
        choices = [
            {"key": str(c.get("key") or chr(65 + i)).strip().upper()[:1], "text": str(c.get("text") or "").strip()}
            for i, c in enumerate(q.get("choices") or [])
            if isinstance(c, dict) and str(c.get("text") or "").strip()
        ][:5]
        if qtype not in QTYPES:
            qtype = "mcq" if choices else "essay"
        if qtype == "mcq" and len(choices) < 2:
            qtype = "essay"
        out.append({
            "qtype": qtype, "stem": stem, "choices": choices if qtype == "mcq" else [], "has_image": bool(q.get("has_image")),
            "subject": str(q.get("subject") or "").strip().lower() or None,
        })
    return out, str(raw.get("tail") or "").strip()


_SAMPLE_CHOICE = re.compile(r"(?:^|\n|(?<=\s))([A-Ea-e])\s*[\)\.]\s*")
_SAMPLE_IMAGE = re.compile(r"şəkil(?!çi)|şəkl(?!çi)|diaqram|qrafik|cədvəl|sxem", re.IGNORECASE)
_SAMPLE_KIND = {"tf": "tf", "grid_in": "grid_in", "essay": "essay", "choice_group": "essay"}


def as_sample_question(order_no: int, stem: str, options: dict | None, qtype: str | None) -> tuple[str, str]:
    """Köhnə test sualını format nümunəsi mətninə çevirir."""
    lines = [f"{order_no}. {(stem or '').strip()}"]
    for choice in (options or {}).get("choices") or []:
        key, text = str(choice.get("key") or "").strip(), str(choice.get("text") or "").strip()
        if key and text:
            lines.append(f"{key}) {text}")
    kind = qtype if qtype in ("mcq", "tf", "grid_in", "essay") else "other"
    return "\n".join(lines)[:20000], kind


def locate_question_pages(stem: str, pages: list[str]) -> list[int]:
    needle = re.sub(r"\s+", " ", (stem or "").strip())[:48]
    if len(needle) < 12:
        return []
    return [i for i, page in enumerate(pages, 1) if needle in re.sub(r"\s+", " ", page or "")]


def sample_question(text: str, kind: str | None) -> dict:
    """Nümunədə artıq ayrılmış sual mətni. Səhifə yenidən oxunmur."""
    raw = (text or "").strip()
    hits = list(_SAMPLE_CHOICE.finditer(raw))
    choices = []
    if len(hits) >= 2:
        for i, hit in enumerate(hits[:5]):
            end = hits[i + 1].start() if i + 1 < len(hits) else len(raw)
            body = raw[hit.end() : end].strip()
            if body:
                choices.append({"key": hit.group(1).upper(), "text": body})
    stem = raw[: hits[0].start()].strip() if choices else raw
    stem = re.sub(r"^\d{1,3}\s*[\.\)]\s*", "", stem).strip() or raw
    qtype = _SAMPLE_KIND.get(kind or "", "mcq" if len(choices) >= 2 else "essay")
    if qtype == "mcq" and len(choices) < 2:
        qtype = "essay"
    return {
        "qtype": qtype,
        "stem": stem[:20000],
        "choices": choices if qtype == "mcq" else [],
        "has_image": bool(_SAMPLE_IMAGE.search(raw)),
    }


def chunk_texts(pages: list[str]) -> list[str]:
    chunks, cur = [], ""
    for p in pages:
        if cur and len(cur) + len(p) > CHUNK_CHARS:
            chunks.append(cur)
            cur = ""
        cur += ("\n\n" if cur else "") + p
        while len(cur) > CHUNK_CHARS * 1.5:
            cut = cur.rfind("\n", 0, CHUNK_CHARS)
            cut = cut if cut > CHUNK_CHARS // 2 else CHUNK_CHARS
            chunks.append(cur[:cut])
            cur = cur[cut:]
    if cur.strip():
        chunks.append(cur)
    return chunks


def question_block(i: int, q: AiBrainTestQuestion) -> str:
    lines = [f"#{i}. [{q.qtype}] {q.stem}"]
    for c in (q.options or {}).get("choices") or []:
        lines.append(f"{c['key']}) {c.get('text', '')}")
    return "\n".join(lines)


def docx_text(data: bytes) -> str:
    import docx

    d = docx.Document(io.BytesIO(data))
    parts = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            parts.append(" | ".join(c.text.strip() for c in row.cells))
    return "\n".join(parts)


def bank_options(q: AiBrainTestQuestion) -> dict | None:
    key = (q.options or {}).get("correct_key")
    if q.qtype == "mcq":
        choices = [{"key": c["key"], "html": f"<p>{html.escape(c.get('text', ''))}</p>"} for c in (q.options or {}).get("choices") or []]
        return {"choices": choices, "correct_key": key}
    if q.qtype == "tf":
        return {"correct_key": key or "T"}
    if q.qtype == "grid_in":
        return {"answer_length": max(1, len(key or "0")), "alphabet": "digits", "correct_key": key}
    return {"max_lines": 8, "max_words": 0, "rubric": "", "model_answer": q.answer_1 or ""}


def stem_html(stem: str) -> str:
    return "<p>" + html.escape(stem).replace("\n", "<br/>") + "</p>"


async def ensure_test_file(db: AsyncSession, test: AiBrainTest) -> None:
    """Linkdən gələn testin faylını növbədə endirir."""
    if test.object_key:
        return
    if not test.source_url:
        raise ValueError("Fayl yoxdur")
    from app.services.ai_brain_sources import download_book
    from app.services.ai_brain_telegram import download as tg_download
    from app.services.ai_brain_telegram import is_telegram

    test.status_message = "Endirilir…"
    await db.commit()
    if is_telegram(test.source_url):
        data, fname = await tg_download(db, test.source_url)
    else:
        data, fname = await download_book(test.source_url)
    if not fname.lower().endswith(TEST_EXT):
        raise ValueError("Yalnız Word (.docx) və ya PDF qəbul olunur")
    if len(data) > MAX_TEST_BYTES:
        raise ValueError("Fayl 50 MB-dan böyük ola bilməz")
    key = f"ai-brain/tests/{uuid.uuid4().hex}_{fname}"
    await asyncio.to_thread(StorageService().upload_bytes, get_settings().minio_bucket_uploads, key, data, "application/octet-stream")
    test.object_key, test.original_filename, test.byte_size = key, fname, len(data)
    await db.commit()


async def _read_pages(db: AsyncSession, test: AiBrainTest) -> tuple[list[str], float]:
    await ensure_test_file(db, test)
    data = await asyncio.to_thread(StorageService().get_bytes, get_settings().minio_bucket_uploads, test.object_key)
    if test.original_filename.lower().endswith(".docx"):
        return [await asyncio.to_thread(docx_text, data)], 0.0
    doc = await asyncio.to_thread(open_document, data, test.original_filename)
    pages, cost = [], 0.0
    try:
        for i in range(doc.page_count):
            r = await read_document_page(db, doc, i, test)
            pages.append(r.content)
            cost += r.cost_usd
            test.status_message = f"Oxunur {i + 1}/{doc.page_count}"
            test.lease_until = datetime.utcnow() + timedelta(seconds=LEASE_S)
            await db.commit()
    finally:
        doc.close()
    return pages, cost


async def _topics(db: AsyncSession, test: AiBrainTest, subject: str) -> dict[str, tuple[int, str]]:
    rows = (
        await db.execute(
            select(AiBrainBookTopic.id, AiBrainBookTopic.title, AiBrainBookTopic.section)
            .join(AiBrainBook, AiBrainBook.id == AiBrainBookTopic.book_id)
            .where(
                AiBrainBook.sector == test.sector,
                AiBrainBook.subject == subject,
                AiBrainBook.grade_level == test.grade_level,
            )
            .order_by(AiBrainBook.id, AiBrainBookTopic.order_no)
            .limit(MAX_TOPICS)
        )
    ).all()
    return {f"T{tid}": (tid, f"{section} — {title}" if section else title) for tid, title, section in rows}


async def _solve(db: AsyncSession, test: AiBrainTest, qs: list[AiBrainTestQuestion], topics: dict, subject_code: str) -> float:
    grade, subject = test.grade_level or "?", ALL_SUBJECT_NAMES.get(subject_code, subject_code)
    topic_lines = "\n".join(f"{k}: {v[1]}" for k, v in topics.items()) or "(siyahı yoxdur — topic=null yaz)"
    cost = 0.0
    for start in range(0, len(qs), SOLVE_BATCH):
        batch = qs[start : start + SOLVE_BATCH]
        body = "\n\n".join(question_block(i + 1, q) for i, q in enumerate(batch))
        r1, c1 = await claude_chat(
            db,
            [{"role": "system", "content": SOLVE_PROMPT.format(grade=grade, subject=subject, topics=topic_lines)},
             {"role": "user", "content": body}],
            max_tokens=6000,
        )
        r2, c2 = await claude_chat(
            db,
            [{"role": "system", "content": CHECK_PROMPT.format(grade=grade, subject=subject)}, {"role": "user", "content": body}],
            max_tokens=4000,
        )
        cost += c1 + c2
        first = {int(a.get("i", 0)): a for a in _extract_json_object(r1).get("answers") or [] if isinstance(a, dict) and str(a.get("i", "")).isdigit()}
        second = {int(a.get("i", 0)): a for a in _extract_json_object(r2).get("answers") or [] if isinstance(a, dict) and str(a.get("i", "")).isdigit()}
        for i, q in enumerate(batch, 1):
            a1, a2 = first.get(i, {}), second.get(i, {})
            apply_solutions(q, a1, a2, topics)
        test.status_message = f"Həll olunur {min(start + SOLVE_BATCH, len(qs))}/{len(qs)}"
        test.lease_until = datetime.utcnow() + timedelta(seconds=LEASE_S)
        await db.commit()
    return cost


def answered(q: AiBrainTestQuestion) -> bool:
    if q.qtype == "essay":
        return bool(q.answer_1)
    return bool((q.options or {}).get("correct_key"))


async def ensure_answered(db: AsyncSession, q: AiBrainTestQuestion) -> float:
    """Cavabı olmayan sual yalnız istifadə olunanda həll olunur."""
    if answered(q):
        return 0.0
    test = await db.get(AiBrainTest, q.test_id)
    if test is None:
        return 0.0
    subject = q.subject or test.subject
    return await _solve(db, test, [q], await _topics(db, test, subject), subject)


def apply_solutions(q: AiBrainTestQuestion, a1: dict, a2: dict, topics: dict) -> None:
    def _int(v, lo, hi):
        try:
            return min(hi, max(lo, int(v)))
        except (TypeError, ValueError):
            return None

    q.explanation = str(a1.get("explanation") or "").strip() or None
    q.bloom, q.steps = _int(a1.get("bloom"), 1, 6), _int(a1.get("steps"), 1, 10)
    q.difficulty = question_difficulty(q.bloom, q.steps)
    topic = topics.get(str(a1.get("topic") or "").strip().upper())
    q.topic_id, q.topic_title = (topic[0], topic[1][:512]) if topic else (None, None)
    opts = dict(q.options or {})
    if q.qtype == "essay":
        q.answer_1 = str(a1.get("answer") or "")[:64] or None
        q.answer_2 = None
        q.status, q.flag_reason = "flagged", "Yazılı sual — nümunə cavabı yoxlayın"
        q.options = opts
        return
    q.answer_1, q.answer_2 = norm_answer(q.qtype, a1.get("answer")), norm_answer(q.qtype, a2.get("answer"))
    keys = {c["key"] for c in opts.get("choices") or []}
    if q.answer_1 and q.answer_1 == q.answer_2 and (q.qtype != "mcq" or q.answer_1 in keys):
        opts["correct_key"] = q.answer_1
        q.status, q.flag_reason = "draft", None
    else:
        opts.pop("correct_key", None)
        q.status = "flagged"
        q.flag_reason = (
            f"İki həll fərqlidir: {q.answer_1 or '—'} / {q.answer_2 or '—'}" if q.answer_1 or q.answer_2 else "AI cavab tapmadı"
        )
    if q.qtype == "grid_in" and opts.get("correct_key") and not re.fullmatch(r"\d{1,12}", opts["correct_key"]):
        q.status, q.flag_reason = "flagged", "Cavab tam ədəd deyil — cavab vərəqinə uyğunlaşdırın"
    if q.has_image and q.status == "draft":
        q.status, q.flag_reason = "flagged", "Sualda şəkil var — şəkli əlavə edin"
    q.options = opts


async def mark_duplicates(db: AsyncSession, test: AiBrainTest, qs: list[AiBrainTestQuestion]) -> None:
    hashes = [q.stem_hash for q in qs]
    earlier = {
        h: (title, order_no)
        for h, title, order_no in (
            await db.execute(
                select(AiBrainTestQuestion.stem_hash, AiBrainTest.title, AiBrainTestQuestion.order_no)
                .join(AiBrainTest, AiBrainTest.id == AiBrainTestQuestion.test_id)
                .where(
                    AiBrainTestQuestion.stem_hash.in_(hashes or [""]),
                    AiBrainTestQuestion.test_id != test.id,
                    AiBrainTestQuestion.status.not_in(("rejected", "duplicate")),
                )
            )
        ).all()
    }
    seen: dict[str, int] = {}
    for q in qs:
        if q.stem_hash in earlier:
            title, n = earlier[q.stem_hash]
            q.status, q.flag_reason = "duplicate", f"Təkrar: «{title[:120]}» #{n}"
        elif q.stem_hash in seen:
            q.status, q.flag_reason = "duplicate", f"Bu testdə təkrar: #{seen[q.stem_hash]}"
        else:
            seen[q.stem_hash] = q.order_no


async def claim_next_test(db: AsyncSession) -> int | None:
    now = datetime.utcnow()
    stmt = (
        select(AiBrainTest)
        .where(
            or_(
                AiBrainTest.status.in_(("queued", "recheck", "solve")),
                and_(AiBrainTest.status.in_(("processing", "rechecking", "solving")), or_(AiBrainTest.lease_until.is_(None), AiBrainTest.lease_until < now)),
            )
        )
        .order_by(AiBrainTest.id)
        .limit(1)
    )
    if db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)
    test = await db.scalar(stmt)
    if test is None:
        await db.rollback()
        return None
    if test.status in ("recheck", "rechecking"):
        test.status, test.status_message = "rechecking", "Yoxlanmalı suallar yenidən həll olunur…"
    elif test.status in ("solve", "solving"):
        test.status, test.status_message = "solving", "Hazır suallar həll olunur…"
    else:
        test.status, test.status_message = "processing", "Oxunur…"
    test.lease_until = now + timedelta(seconds=LEASE_S)
    await db.commit()
    return test.id


async def recheck_test(db: AsyncSession, test_id: int) -> None:
    """Yalnız «yoxlanmalı» suallar yenidən həll olunur; səhifələr oxunmur, digər suallara toxunulmur."""
    test = await db.get(AiBrainTest, test_id)
    if test is None:
        return
    try:
        sample = await matching_sample(db, test)
        if sample is not None:
            await refresh_flagged_from_sample(db, test, sample)
        flagged = (
            await db.scalars(
                select(AiBrainTestQuestion)
                .where(
                    AiBrainTestQuestion.test_id == test_id,
                    AiBrainTestQuestion.status == "flagged",
                    AiBrainTestQuestion.bank_question_id.is_(None),
                )
                .order_by(AiBrainTestQuestion.order_no)
            )
        ).all()
        cost = 0.0
        for subject in test_subjects(test):
            part = [q for q in flagged if (q.subject or test.subject) == subject]
            if part:
                cost += await _solve(db, test, part, await _topics(db, test, subject), subject)
        test.cost_usd = (test.cost_usd or 0) + cost
        await recount_test(db, test)
        test.status = "ready"
        test.status_message = f"{test.n_questions} sual · {test.n_flagged} yoxlanmalı · xərc {test.cost_usd:.2f} $"
    except OcrUnavailable:
        test.status, test.status_message = "ready", "AI deaktivdir — yoxlanmalı suallar həll olunmadı"
    except Exception as exc:  # noqa: BLE001
        logger.exception("test %s yoxlanmalı sualları həll olunmadı", test_id)
        test.status, test.status_message = "ready", f"Yenidən həll alınmadı: {exc}"[:500]
    test.lease_until = None
    await db.commit()


async def recount_test(db: AsyncSession, test: AiBrainTest) -> None:
    rows = dict(
        (
            await db.execute(
                select(AiBrainTestQuestion.status, func.count()).where(AiBrainTestQuestion.test_id == test.id).group_by(AiBrainTestQuestion.status)
            )
        ).all()
    )
    test.n_questions = sum(rows.values())
    test.n_flagged = rows.get("flagged", 0)


async def matching_sample(db: AsyncSession, test: AiBrainTest) -> AiBrainSample | None:
    rows = list(
        (
            await db.scalars(
                select(AiBrainSample)
                .where(
                    AiBrainSample.status == "ready",
                    AiBrainSample.title == test.title,
                    AiBrainSample.sector == test.sector,
                    AiBrainSample.grade_level == test.grade_level,
                )
                .order_by(AiBrainSample.id.desc())
            )
        ).all()
    )
    named = [s for s in rows if s.original_filename == test.original_filename]
    if named:
        return named[0]
    return rows[0] if len(rows) == 1 else None


async def fill_test_from_sample(db: AsyncSession, test: AiBrainTest, sample: AiBrainSample) -> int:
    """Nümunədəki hazır sualları testə yazır. Səhifə oxunmur."""
    from app.services.ai_brain_samples import infer_subject

    rows = list(
        (
            await db.scalars(
                select(AiBrainSampleQuestion).where(AiBrainSampleQuestion.sample_id == sample.id).order_by(AiBrainSampleQuestion.number)
            )
        ).all()
    )
    if not rows:
        return 0
    await db.execute(delete(AiBrainTestQuestion).where(AiBrainTestQuestion.test_id == test.id))
    subjects = test_subjects(test)
    cur = subjects[0]
    for i, row in enumerate(rows, 1):
        parsed = sample_question(row.text, row.kind)
        guess = infer_subject(row.text, sample.sector)
        if guess in subjects:
            cur = guess
        db.add(
            AiBrainTestQuestion(
                test_id=test.id,
                order_no=i,
                subject=cur,
                qtype=parsed["qtype"],
                stem=parsed["stem"],
                options={"choices": parsed["choices"]} if parsed["choices"] else {},
                has_image=False,
                stem_hash=stem_hash(parsed["stem"], parsed["choices"]),
            )
        )
    if not any((p or "").strip() for p in (test.page_texts or [])):
        test.page_texts = ["\n\n".join(row.text for row in rows)]
    test.n_questions, test.n_flagged = len(rows), 0
    test.status, test.status_message = "solve", "Hazır suallar həll növbəsində"
    test.assets_status, test.assets_message = "hold", "Həll bitəndən sonra"
    return len(rows)


async def refresh_flagged_from_sample(db: AsyncSession, test: AiBrainTest, sample: AiBrainSample) -> None:
    """Yoxlanmalı sualların tipini və variantını nümunə mətnindən yeniləyir."""
    rows = list(
        (
            await db.scalars(
                select(AiBrainSampleQuestion).where(AiBrainSampleQuestion.sample_id == sample.id).order_by(AiBrainSampleQuestion.number)
            )
        ).all()
    )
    flagged = list(
        (
            await db.scalars(
                select(AiBrainTestQuestion).where(AiBrainTestQuestion.test_id == test.id, AiBrainTestQuestion.status == "flagged")
            )
        ).all()
    )
    by_order = {i: row for i, row in enumerate(rows, 1)}
    for q in flagged:
        row = by_order.get(q.order_no)
        if row is None:
            continue
        parsed = sample_question(row.text, row.kind)
        q.qtype = parsed["qtype"]
        q.stem = parsed["stem"]
        q.options = {"choices": parsed["choices"]} if parsed["choices"] else {}
        q.has_image = False
        q.stem_hash = stem_hash(parsed["stem"], parsed["choices"])
    await db.flush()


async def solve_imported_test(db: AsyncSession, test_id: int) -> None:
    """Nümunədən gələn hazır suallar. Səhifə oxunmur, suallar yenidən ayrılmır, yalnız həll olunur."""
    test = await db.get(AiBrainTest, test_id)
    if test is None:
        return
    try:
        qs = list((await db.scalars(select(AiBrainTestQuestion).where(AiBrainTestQuestion.test_id == test.id).order_by(AiBrainTestQuestion.order_no))).all())
        await mark_duplicates(db, test, qs)
        await recount_test(db, test)
        test.status = "ready" if qs else "error"
        test.assets_status = "queued" if qs else None
        test.status_message = (
            f"{test.n_questions} sual · cavab istifadə olunanda həll olunur" if qs else "Sual tapılmadı"
        )
    except OcrUnavailable:
        test.status, test.status_message = "error", "AI deaktivdir — Admin → Sistem ayarları → AI"
    except Exception as exc:  # noqa: BLE001
        logger.exception("nümunə testi %s həll olunmadı", test_id)
        test.status, test.status_message = "error", f"Həll alınmadı: {exc}"[:500]
    test.lease_until = None
    await db.commit()


async def process_test(db: AsyncSession, test_id: int) -> None:
    test = await db.get(AiBrainTest, test_id)
    if test is None:
        return
    try:
        await db.execute(delete(AiBrainTestQuestion).where(AiBrainTestQuestion.test_id == test.id))
        pages, cost = await _read_pages(db, test)
        test.page_texts = pages
        found: list[dict] = []
        tail = ""
        chunks = chunk_texts([p for p in pages if p.strip()])
        subjects = test_subjects(test)
        prompt, cur = split_prompt(subjects), None
        for n, chunk in enumerate(chunks, 1):
            reply, c = await claude_chat(
                db, [{"role": "system", "content": prompt}, {"role": "user", "content": (tail + "\n" + chunk).strip()}], max_tokens=8000
            )
            cost += c
            items, tail = parse_split(_extract_json_object(reply))
            cur = fill_subjects(items, subjects, cur)
            found.extend(items)
            test.status_message = f"Suallar ayrılır {n}/{len(chunks)} · {len(found)} sual"
            test.lease_until = datetime.utcnow() + timedelta(seconds=LEASE_S)
            await db.commit()
        qs = []
        for i, it in enumerate(found, 1):
            q = AiBrainTestQuestion(
                test_id=test.id, order_no=i, subject=it["subject"], qtype=it["qtype"], stem=it["stem"],
                options={"choices": it["choices"]} if it["choices"] else {}, has_image=it["has_image"],
                stem_hash=stem_hash(it["stem"], it["choices"]),
            )
            db.add(q)
            qs.append(q)
        await db.flush()
        await mark_duplicates(db, test, qs)
        test.cost_usd = (test.cost_usd or 0) + cost
        await recount_test(db, test)
        test.status = "ready" if qs else "error"
        test.assets_status = "queued" if qs else None
        test.status_message = (
            f"{test.n_questions} sual · cavab istifadə olunanda həll olunur · xərc {test.cost_usd:.2f} $" if qs else "Sual tapılmadı"
        )
    except OcrUnavailable:
        test.status, test.status_message = "error", "AI deaktivdir — Admin → Sistem ayarları → AI"
    except Exception as exc:  # noqa: BLE001
        logger.exception("test %s emal olunmadı", test_id)
        test.status, test.status_message = "error", f"Emal alınmadı: {exc}"[:500]
    test.lease_until = None
    await db.commit()
