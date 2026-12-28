"""AI Beyni sual dəstləri — format seçimi, plan, yaradılma, baxış və düzəliş."""

from __future__ import annotations

import asyncio
import base64
import re
import time
import uuid
from urllib.parse import quote


from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import AsyncSessionLocal, get_db
from app.deps import ensure_exam_content_write, require_admin, require_roles
from app.models.entities import (
    AiBrainAsset,
    AiBrainBookTopic,
    AiBrainSample,
    AiBrainSampleQuestion,
    AiBrainSet,
    AiBrainSetItem,
    AiBrainTest,
    AiBrainTestQuestion,
    BankQuestion,
    BankSubject,
    Course,
    Question,
    User,
)
from app.schemas.ai_brain import (
    AiBrainSetCommit,
    AiBrainSetCreate,
    AiBrainSetDetail,
    AiBrainSetItemOut,
    AiBrainSetItemUpdate,
    AiBrainSetOut,
)
from app.services.ai_brain_books import SECTORS, SUBJECTS
from app.services.ai_brain_sample_design import pack_columns, sample_pdf_design, stamp_sample_pdf
from app.services.ai_brain_samples import load_layout
from app.services.ai_brain_set_outputs import (
    bank_qtype,
    build_docx,
    build_set_html,
    sample_blocks,
    sample_measure_html,
    sample_key_html,
    sample_pages_html,
    build_xlsx,
    item_bank_options,
    item_stem_html,
    output_items,
    parse_xlsx,
    plain_key,
)
from app.services.ai_brain_sets import (
    DEFAULT_SHARES,
    EXTRA_SUBJECTS,
    FORMATS,
    IMAGE_CATEGORIES,
    PICK_SUBJECT_FORMATS,
    RULE_SUBJECTS,
    ai_bank_questions,
    book_questions,
    build_plan,
    choice_spec,
    exam_questions,
    test_assets,
    format_catalog,
    format_sections,
    is_free,
    norm_item_answer,
    recount_set,
    topics_for,
)
from app.services.ai_brain_tests import difficulty_level
from app.services.brain_set_command import BRAIN_ROLES, book_titles
from app.services.answer_key_from_question import ensure_answer_key_from_question
from app.services.course_menu import owner_clause
from app.services.html_sanitize import sanitize_question_html
from app.services.question_booklet_render import BookletRenderError, html_pages_to_pdf_bytes, html_to_pdf_bytes, measure_block_heights
from app.services.storage import StorageService

router = APIRouter(prefix="/api/ai-brain/sets", tags=["ai-brain"])


def _runs_from(by_num: dict[int, dict]) -> list[dict]:
    """Nömrə → tip xəritəsini ardıcıl aralıqlara yığır."""
    out: list[dict] = []
    for n in sorted(by_num):
        spec = {k: v for k, v in by_num[n].items() if k not in ("from_q", "to_q")}
        if out and out[-1]["to_q"] == n - 1 and {k: v for k, v in out[-1].items() if k not in ("from_q", "to_q")} == spec:
            out[-1]["to_q"] = n
        else:
            out.append({"from_q": n, "to_q": n, **spec})
    return out


async def _set(db: AsyncSession, set_id: int) -> AiBrainSet:
    s = await db.get(AiBrainSet, set_id)
    if s is None:
        raise HTTPException(status_code=404, detail="Dəst tapılmadı")
    return s


async def _item(db: AsyncSession, item_id: int) -> AiBrainSetItem:
    it = await db.get(AiBrainSetItem, item_id)
    if it is None:
        raise HTTPException(status_code=404, detail="Sual tapılmadı")
    return it


@router.get("/formats")
async def list_formats(_user: User = Depends(require_admin)):
    return format_catalog()


@router.get("/available")
async def available(
    sector: str,
    kind: str = Query("questions", pattern="^(questions|image|passage)$"),
    format: str | None = None,
    grade: int | None = Query(None, ge=1, le=11),
    source: str = Query("all", pattern="^(all|book|exam|ai)$"),
    sources: str | None = None,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
) -> dict[str, int]:
    """Kartlardakı «Mövcud» sütunu: fənn kodu → hazır sual (və ya imtahan şəkli/mətni) sayı."""
    picked = {s for s in (sources or "").split(",") if s in ("book", "exam", "ai")}
    if not picked:
        picked = {"book", "exam", "ai"} if source == "all" else {source}
    counts: dict[str, int] = {}
    if kind != "questions":
        if "exam" in picked:
            stmt = test_assets(sector, grade, None, kind)
            if kind == "image":
                stmt = stmt.where(AiBrainAsset.category.in_(IMAGE_CATEGORIES))
            rows = await db.execute(stmt.with_only_columns(AiBrainAsset.subject, func.count()).group_by(AiBrainAsset.subject))
            counts = {str(s): int(n) for s, n in rows.all() if s}
        return counts
    fmt = format or None
    if "exam" in picked:
        subj = func.coalesce(AiBrainTestQuestion.subject, AiBrainTest.subject)
        rows = await db.execute(exam_questions(sector, fmt, grade).with_only_columns(subj, func.count()).group_by(subj))
        for s, n in rows.all():
            if s:
                counts[str(s)] = counts.get(str(s), 0) + int(n)
    if "book" in picked:
        stmt = book_questions(sector, fmt, grade).with_only_columns(AiBrainSetItem.subject, func.count()).group_by(AiBrainSetItem.subject)
        for s, n in (await db.execute(stmt)).all():
            if s:
                counts[str(s)] = counts.get(str(s), 0) + int(n)
    if "ai" in picked:
        for q in await ai_bank_questions(db, sector, grade, fmt=fmt):
            counts[q.subject] = counts.get(q.subject, 0) + 1
    return counts


@router.get("", response_model=list[AiBrainSetOut])
async def list_sets(db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    return list((await db.scalars(select(AiBrainSet).order_by(AiBrainSet.id.desc()))).all())


@router.post("", response_model=AiBrainSetOut)
async def create_set(body: AiBrainSetCreate, db: AsyncSession = Depends(get_db), user: User = Depends(require_admin)):
    if body.format not in FORMATS:
        raise HTTPException(status_code=400, detail="Naməlum format")
    if body.sector not in SECTORS:
        raise HTTPException(status_code=400, detail="Bölmə az və ya ru olmalıdır")
    subjects = []
    for s in body.subjects:
        if is_free(body.format) or body.format in PICK_SUBJECT_FORMATS:
            subject = s.subject if s.subject in SUBJECTS or s.subject in EXTRA_SUBJECTS else None
        else:
            subject = RULE_SUBJECTS.get(s.code)
        subjects.append({**s.model_dump(), "subject": subject})
    runs = [r.model_dump(exclude_none=True) for r in body.runs]
    layout = None
    sample_rows: list[AiBrainSampleQuestion] = []
    if body.sample_id is not None:
        sample = await db.get(AiBrainSample, body.sample_id)
        if sample is None or sample.status != "ready" or sample.sector != body.sector:
            raise HTTPException(status_code=400, detail="Format nümunəsi hazır deyil və ya bu bölməyə aid deyil")
        sample_rows = list((await db.scalars(select(AiBrainSampleQuestion).where(AiBrainSampleQuestion.sample_id == sample.id))).all())
        layout = await load_layout(
            db,
            sample,
            {q.number: q.text for q in sample_rows},
            {q.number: q.kind for q in sample_rows},
            {q.number: q.analysis for q in sample_rows},
        )
        # Sual tipi nümunədəki eyni nömrədən götürülür; nümunədə olmayan nömrə formadakı tipi saxlayır.
        by_num = {n: r for r in runs for n in range(int(r["from_q"]), int(r["to_q"]) + 1)}
        for n, spec in (layout.get("types") or {}).items():
            by_num[int(n)] = {**spec}
        if by_num:
            runs = _runs_from(by_num)
    try:
        sections = format_sections(body.format, subjects, runs)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not sections:
        raise HTTPException(status_code=400, detail="Heç bir fənn seçilməyib")
    shares = {k: max(0, min(100, int(body.shares.get(k, v)))) for k, v in DEFAULT_SHARES.items()}
    if shares["bank"] + shares["variant"] > 100:
        raise HTTPException(status_code=400, detail="Bank və variant payının cəmi 100%-dən çox ola bilməz")
    plan_cfg = {}
    from app.services.ai_brain_sample_analysis import mix_for

    for s in subjects:
        nums = [n for sec in sections if sec.code == s["code"] for n in sec.numbers]
        mix = mix_for(sample_rows, nums) if sample_rows else None
        plan_cfg[s["code"]] = {
            "mix": mix or s["mix"], "images": s.get("images"), "topics": await topics_for(db, s["book_ids"], s["topic_ids"]),
        }
        if mix:
            s["mix"] = mix
    cards = body.cards.model_dump() if body.cards is not None else None
    config = {"subjects": subjects, "shares": shares, "order": body.order, "runs": runs, "sample_id": body.sample_id}
    if cards is not None:
        config["cards"] = cards
    if layout is not None:
        config["layout"] = layout
    row = AiBrainSet(
        title=body.title.strip(),
        format=body.format,
        sector=body.sector,
        grade_level=body.grade_level,
        config=config,
        status="queued",
        status_message="Növbədə",
        created_by_id=user.id,
    )
    db.add(row)
    await db.flush()
    plan = build_plan(sections, plan_cfg, shares, seed=row.id, order=body.order, cards=cards, layout=layout)
    for p in plan:
        db.add(AiBrainSetItem(set_id=row.id, status="pending", **p))
    row.n_items = len(plan)
    await db.commit()
    await db.refresh(row)
    return row


@router.get("/items/by-ids", response_model=list[AiBrainSetItemOut])
async def items_by_ids(
    ids: str = Query(..., max_length=500),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_roles(*BRAIN_ROLES)),
):
    """Ümumi beyin kartı: kurs işçiləri də hazır sualı, cavabı, izahı və dərsliyi görür."""
    wanted = [int(x) for x in ids.split(",") if x.strip().isdigit()][:50]
    rows = (await db.scalars(select(AiBrainSetItem).where(AiBrainSetItem.id.in_(wanted or [-1])))).all()
    tids = {r.topic_id for r in rows if r.topic_id}
    books = await book_titles(db, tids)
    topics = {t.id: t for t in (await db.scalars(select(AiBrainBookTopic).where(AiBrainBookTopic.id.in_(tids or {-1})))).all()}

    def extra(r: AiBrainSetItem) -> dict:
        t = topics.get(r.topic_id or 0)
        if t is None:
            return {"book_title": None}
        return {"book_title": books.get(t.id), "book_id": t.book_id, "topic_start_page": t.start_page, "topic_end_page": t.end_page}

    by_id = {r.id: AiBrainSetItemOut.model_validate(r).model_copy(update=extra(r)) for r in rows}
    return [by_id[i] for i in wanted if i in by_id]


@router.get("/{set_id}", response_model=AiBrainSetDetail)
async def get_set(set_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    s = await _set(db, set_id)
    items = (await db.scalars(select(AiBrainSetItem).where(AiBrainSetItem.set_id == set_id).order_by(AiBrainSetItem.number))).all()
    return AiBrainSetDetail(set=AiBrainSetOut.model_validate(s), items=[AiBrainSetItemOut.model_validate(i) for i in items])


@router.delete("/{set_id}")
async def delete_set(set_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    await db.delete(await _set(db, set_id))
    await db.commit()
    return {"ok": True}


def _requeue(s: AiBrainSet) -> None:
    if s.status != "processing":
        s.status, s.status_message = "queued", "Növbədə"


@router.post("/{set_id}/retry", response_model=AiBrainSetOut)
async def retry_set(set_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    s = await _set(db, set_id)
    items = (await db.scalars(select(AiBrainSetItem).where(AiBrainSetItem.set_id == set_id, AiBrainSetItem.status.in_(("error", "pending", "checking"))))).all()
    for it in items:
        it.status, it.flag_reason = "pending", None
    _requeue(s)
    await db.commit()
    await db.refresh(s)
    return s


@router.patch("/items/{item_id}", response_model=AiBrainSetItemOut)
async def update_item(item_id: int, body: AiBrainSetItemUpdate, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    it = await _item(db, item_id)
    if it.status in ("pending", "checking"):
        raise HTTPException(status_code=409, detail="Sual hələ yaradılır")
    opts = dict(it.options or {})
    if body.stem is not None:
        it.stem = body.stem.strip()
    if body.choices is not None and it.qtype in ("mcq", "choice_group"):
        opts["choices"] = [
            {"key": str(c.get("key") or chr(65 + i)).strip().upper()[:2], "text": str(c.get("text") or "").strip()}
            for i, c in enumerate(body.choices[:12])
            if isinstance(c, dict)
        ]
    if body.correct_key is not None:
        key = norm_item_answer(it.qtype, it.multi, body.correct_key)
        if key is None and it.qtype != "essay":
            raise HTTPException(status_code=400, detail="Cavab bu tipə uyğun deyil")
        opts["correct_key"] = key
    if body.explanation is not None:
        it.explanation = body.explanation.strip() or None
    if body.passage is not None and it.group_no is not None:
        group = (
            await db.scalars(select(AiBrainSetItem).where(AiBrainSetItem.set_id == it.set_id, AiBrainSetItem.group_no == it.group_no))
        ).all()
        for g in group:
            g.passage = body.passage.strip() or None
    if body.status is not None:
        it.status = body.status
    it.options = opts
    s = await _set(db, it.set_id)
    from app.services.ai_brain_sets import forget_item, remember_item

    if it.status == "rejected":
        await forget_item(db, it.id)
    else:
        await remember_item(db, s, it)
    await recount_set(db, s)
    await db.commit()
    await db.refresh(it)
    return it


async def _set_items(db: AsyncSession, set_id: int) -> list[AiBrainSetItem]:
    return list((await db.scalars(select(AiBrainSetItem).where(AiBrainSetItem.set_id == set_id).order_by(AiBrainSetItem.number))).all())


def _download(data: bytes, name: str, media: str) -> Response:
    return Response(
        content=data,
        media_type=media,
        headers={"Content-Disposition": f"attachment; filename=\"set.{name.rsplit('.', 1)[-1]}\"; filename*=UTF-8''{quote(name)}"},
    )


@router.get("/{set_id}/export/docx")
async def export_docx(
    set_id: int,
    teacher: bool = False,
    only_approved: bool = False,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    s = await _set(db, set_id)
    items = await _booklet_items(db, set_id, only_approved)
    data = await asyncio.to_thread(build_docx, s, items, await _load_images(items), teacher=teacher)
    suffix = "muellim" if teacher else "kitabca"
    return _download(data, f"{s.title} - {suffix}.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")


async def _build_set_pdf(db: AsyncSession, set_id: int, kind: str, only_approved: bool) -> tuple[bytes, str]:
    s = await _set(db, set_id)
    items = await _booklet_items(db, set_id, only_approved)
    images = {} if kind == "key" else {u: "data:image/jpeg;base64," + base64.b64encode(b).decode() for u, b in (await _load_images(items)).items()}
    design = await _sample_design(db, s) if kind != "key" else None
    if design:
        data = await _sample_pdf(s, items, images, kind, design)
    else:
        data = await html_to_pdf_bytes(build_set_html(s, items, images, kind=kind))
    suffix = {"student": "kitabca", "teacher": "muellim", "key": "cavab acari"}[kind]
    return data, f"{s.title} - {suffix}.pdf"


_PDF_JOBS: dict[str, dict] = {}
_PDF_TASKS: set[asyncio.Task] = set()
_PDF_LOCK = asyncio.Lock()


def _pdf_job(set_id: int, job_id: str) -> dict:
    job = _PDF_JOBS.get(job_id)
    if job is None or job["set_id"] != set_id:
        raise HTTPException(status_code=404, detail="PDF işi tapılmadı")
    return job


async def _run_pdf_job(job_id: str, set_id: int, kind: str, only_approved: bool) -> None:
    job = _PDF_JOBS[job_id]
    try:
        async with _PDF_LOCK:
            async with AsyncSessionLocal() as db:
                data, name = await _build_set_pdf(db, set_id, kind, only_approved)
        job.update(status="ready", data=data, name=name, error=None)
    except Exception as exc:  # noqa: BLE001
        job.update(status="error", error=f"PDF yaradılmadı: {exc}"[:300])


@router.post("/{set_id}/export/pdf")
async def start_pdf(
    set_id: int,
    kind: str = Query("student", pattern="^(student|teacher|key)$"),
    only_approved: bool = False,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    await _set(db, set_id)
    now = time.time()
    for old_id, old in list(_PDF_JOBS.items()):
        if now - old["at"] > 1200:
            _PDF_JOBS.pop(old_id, None)
    job_id = uuid.uuid4().hex
    _PDF_JOBS[job_id] = {"set_id": set_id, "status": "queued", "at": now, "data": None, "name": "", "error": None}
    task = asyncio.create_task(_run_pdf_job(job_id, set_id, kind, only_approved))
    _PDF_TASKS.add(task)
    task.add_done_callback(_PDF_TASKS.discard)
    return {"id": job_id, "status": "queued"}


@router.get("/{set_id}/export/pdf/{job_id}")
async def pdf_job_status(set_id: int, job_id: str, _user: User = Depends(require_admin)):
    job = _pdf_job(set_id, job_id)
    return {"id": job_id, "status": job["status"], "error": job["error"]}


@router.get("/{set_id}/export/pdf/{job_id}/file")
async def pdf_job_file(set_id: int, job_id: str, _user: User = Depends(require_admin)):
    job = _pdf_job(set_id, job_id)
    if job["status"] != "ready" or not job["data"]:
        raise HTTPException(status_code=409, detail=job["error"] or "PDF hələ hazır deyil")
    return _download(job["data"], job["name"], "application/pdf")


@router.get("/{set_id}/export/pdf")
async def export_pdf(
    set_id: int,
    kind: str = Query("student", pattern="^(student|teacher|key)$"),
    only_approved: bool = False,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    try:
        data, name = await _build_set_pdf(db, set_id, kind, only_approved)
    except BookletRenderError as exc:
        raise HTTPException(status_code=503, detail=f"PDF yaradılmadı: {exc}") from exc
    return _download(data, name, "application/pdf")


_DESIGN_CACHE: dict[tuple[int, str], dict] = {}


async def _sample_design(db: AsyncSession, s: AiBrainSet) -> dict | None:
    sid = (s.config or {}).get("sample_id")
    sample = await db.get(AiBrainSample, sid) if sid else None
    if sample is None or not sample.object_key:
        return None
    key = (sample.id, sample.object_key)
    if key in _DESIGN_CACHE:
        return _DESIGN_CACHE[key]
    try:
        raw = await asyncio.to_thread(StorageService().get_bytes, get_settings().minio_bucket_uploads, sample.object_key)
        design = await asyncio.to_thread(sample_pdf_design, raw) if raw else None
    except Exception:  # noqa: BLE001
        return None
    if design:
        _DESIGN_CACHE[key] = design
    return design


async def _sample_pdf(s: AiBrainSet, items: list[AiBrainSetItem], images: dict[str, str], kind: str, design: dict) -> bytes:
    blocks = sample_blocks(s, items, images, teacher=kind == "teacher")
    src_w, src_h = design["page"]
    box = design["content"]
    columns = 2 if design.get("columns") == 2 else 1
    width_pt = box["right"] - box["left"]
    col_pt = (width_pt - box["gap"]) / 2 if columns == 2 else width_pt
    heights = await measure_block_heights(sample_measure_html(blocks, col_pt * 210 / src_w))
    if len(heights) != len(blocks):
        raise BookletRenderError("Kitabça blokları ölçülmədi")
    col_h = (box["bottom"] - box["top"]) * (297 / src_h) * (96 / 25.4)
    pages = []
    start = 0
    while start < len(blocks):
        subject = blocks[start]["subject"]
        end = start + 1
        while end < len(blocks) and blocks[end]["subject"] == subject:
            end += 1
        chunk = blocks[start:end]
        for packed in pack_columns(heights[start:end], col_h, 0, columns):
            pages.append({"subject": subject, "cols": packed, "html": [b["html"] for b in chunk]})
        start = end
    if kind == "teacher":
        pages.append({"subject": pages[-1]["subject"] if pages else s.title, "cols": [[0], []], "html": [sample_key_html(items)]})
    html = sample_pages_html(pages, design)
    pdf = (
        await html_pages_to_pdf_bytes(
            [{"html": html, "margin": {"top": "0", "bottom": "0", "left": "0", "right": "0"}, "header_footer": False}]
        )
    )[0]
    return await asyncio.to_thread(stamp_sample_pdf, pdf, design, [p["subject"] for p in pages])


async def _booklet_items(db: AsyncSession, set_id: int, only_approved: bool) -> list[AiBrainSetItem]:
    items = output_items(await _set_items(db, set_id), only_approved)
    if not items:
        raise HTTPException(status_code=400, detail="Kitabçaya düşəcək sual yoxdur")
    return items


async def _load_images(items: list[AiBrainSetItem]) -> dict[str, bytes]:
    storage, bucket = StorageService(), get_settings().minio_bucket_uploads
    images: dict[str, bytes] = {}
    for it in items:
        if it.image_url and it.image_url not in images:
            name = it.image_url.rsplit("/", 1)[-1]
            try:
                images[it.image_url] = await asyncio.to_thread(storage.get_bytes, bucket, f"questions/{name}")
            except Exception:  # noqa: BLE001
                pass
    return images


@router.get("/{set_id}/export/xlsx")
async def export_xlsx(set_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    s = await _set(db, set_id)
    items = output_items(await _set_items(db, set_id))
    data = await asyncio.to_thread(build_xlsx, s, items)
    return _download(data, f"{s.title}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.post("/{set_id}/import/xlsx")
async def import_xlsx(set_id: int, file: UploadFile = File(...), db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    await _set(db, set_id)
    data = await file.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Fayl ən çox 10 MB ola bilər")
    try:
        rows = await asyncio.to_thread(parse_xlsx, data)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Excel oxunmadı: {exc}") from exc
    items = {it.id: it for it in await _set_items(db, set_id)}
    changed, errors = 0, []
    for r in rows:
        it = items.get(r["id"])
        if it is None or it.status in ("pending", "checking"):
            continue
        before = (it.stem, it.explanation, dict(it.options or {}))
        opts = dict(it.options or {})
        if r["stem"]:
            it.stem = r["stem"]
        if r["explanation"] is not None:
            it.explanation = r["explanation"] or None
        if it.qtype == "mcq":
            opts["choices"] = [{"key": k, "text": t} for k, t in r["choices"].items() if t]
        if r["answer"]:
            if it.qtype == "essay":
                opts["model_answer"] = r["answer"]
            else:
                key = norm_item_answer(it.qtype, it.multi, r["answer"])
                if key is None:
                    errors.append(f"№{it.number}: cavab «{r['answer']}» bu tipə uyğun deyil")
                else:
                    opts["correct_key"] = key
        it.options = opts
        if (it.stem, it.explanation, opts) != before:
            changed += 1
    s = await _set(db, set_id)
    await recount_set(db, s)
    await db.commit()
    return {"changed": changed, "errors": errors}


@router.post("/{set_id}/commit")
async def commit_set(set_id: int, body: AiBrainSetCommit, db: AsyncSession = Depends(get_db), user: User = Depends(require_admin)):
    s = await _set(db, set_id)
    if body.course_id is not None and await db.get(Course, body.course_id) is None:
        raise HTTPException(status_code=404, detail="Kurs tapılmadı")
    if body.subject_id is not None:
        sub = await db.get(BankSubject, body.subject_id)
        if sub is None or sub.course_id != body.course_id:
            raise HTTPException(status_code=400, detail="Bank fənni seçilmiş banka aid deyil")
    if body.exam_id is not None:
        await ensure_exam_content_write(body.exam_id, user, db)
    items = output_items(await _set_items(db, set_id), body.only_approved)
    if not items:
        raise HTTPException(status_code=400, detail="Yazılacaq sual yoxdur" + (" — əvvəlcə sualları təsdiqləyin" if body.only_approved else ""))
    cfg = s.config or {}
    subject_of = {str(x["code"]): x.get("subject") for x in cfg.get("subjects") or []}
    created, linked, imported, errors = 0, 0, 0, []
    for it in items:
        bank = await db.get(BankQuestion, it.bank_question_id) if it.bank_question_id else None
        if bank is not None and bank.course_id != body.course_id:
            bank = None
        if bank is None:
            bank = await _bank_duplicate(db, it, body.course_id)
            if bank is not None:
                it.bank_question_id = bank.id
                linked += 1
        if bank is None:
            try:
                opts = item_bank_options(it)
            except HTTPException as exc:
                errors.append(f"№{it.number}: {exc.detail}")
                continue
            bank = BankQuestion(
                course_id=body.course_id,
                subject_id=body.subject_id,
                difficulty=difficulty_level(it.difficulty) if it.difficulty is not None else it.target,
                qtype=bank_qtype(it),
                stem=sanitize_question_html(item_stem_html(it)),
                options=opts,
                points=1.0,
                explanation_text=it.explanation,
                metadata_json={
                    "source": "ai_brain_set",
                    "status": "approved" if it.status == "approved" else "draft",
                    "ai_brain_set_id": s.id,
                    "number": it.number,
                    "origin": it.origin,
                    "sector": s.sector,
                    "subject": it.subject or subject_of.get(it.section),
                    "grade_level": s.grade_level,
                    "topic_id": it.topic_id,
                    "topic_title": it.topic_title,
                    "source_page": it.source_page,
                    "bloom": it.bloom,
                    "steps": it.steps,
                    "difficulty_score": it.difficulty,
                    "multi": it.multi or None,
                },
            )
            db.add(bank)
            await db.flush()
            it.bank_question_id = bank.id
            created += 1
        if body.exam_id is None:
            continue
        clash = await db.scalar(select(Question.id).where(Question.exam_id == body.exam_id, Question.order_index == it.number))
        if clash is not None:
            errors.append(f"№{it.number}: imtahanda bu nömrə doludur")
            continue
        q = Question(
            exam_id=body.exam_id,
            bank_question_id=bank.id,
            order_index=it.number,
            qtype=bank.qtype,
            stem=bank.stem,
            options=bank.options,
            points=bank.points,
            explanation_text=bank.explanation_text,
            metadata_json=dict(bank.metadata_json or {}),
        )
        db.add(q)
        await db.flush()
        await ensure_answer_key_from_question(db, q, overwrite=True)
        imported += 1
    await db.commit()
    return {"bank_created": created, "bank_linked": linked, "exam_imported": imported, "errors": errors}


async def _bank_duplicate(db: AsyncSession, it: AiBrainSetItem, course_id: int | None) -> BankQuestion | None:
    """Bankda mətni eyni olan sual (yalnız seçilmiş bankda)."""
    want = plain_key(it.stem or "")
    if len(want) < 12:
        return None
    probe = max(re.split(r"[&<>\"'\n]", it.stem or ""), key=len).strip()[:50]
    probe = probe.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    rows = await db.scalars(
        select(BankQuestion)
        .where(owner_clause(BankQuestion.course_id, course_id), BankQuestion.stem.ilike(f"%{probe}%", escape="\\"))
        .limit(20)
    )
    for row in rows:
        stem_only = re.sub(r'<div class="passage">.*?</div>', "", row.stem or "", flags=re.S)
        if plain_key(stem_only) == want:
            return row
    return None


@router.get("/bank-targets/subjects")
async def bank_target_subjects(course_id: int | None = None, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    rows = await db.scalars(
        select(BankSubject).where(owner_clause(BankSubject.course_id, course_id), BankSubject.is_active.is_(True)).order_by(BankSubject.sort_order, BankSubject.name)
    )
    return [{"id": r.id, "name": r.name, "short_code": r.short_code} for r in rows]


@router.post("/items/{item_id}/regenerate", response_model=AiBrainSetItemOut)
async def regenerate_item(item_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    it = await _item(db, item_id)
    if it.status in ("pending", "checking"):
        raise HTTPException(status_code=409, detail="Sual hələ yaradılır")
    it.origin, it.source_question_id = "ai", None
    it.asset_id, it.image_url = None, None
    spec = choice_spec(it)
    it.stem = it.answer_1 = it.answer_2 = it.explanation = None
    it.options = {"parts": spec[0], "letters": spec[1]} if spec else None
    it.bloom = it.steps = it.difficulty = it.source_page = None
    it.status, it.flag_reason = "pending", None
    s = await _set(db, it.set_id)
    _requeue(s)
    await recount_set(db, s)
    await db.commit()
    await db.refresh(it)
    return it
