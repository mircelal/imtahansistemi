"""Universal (stok) cavab kartı API."""

from __future__ import annotations

from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user
from app.models.entities import AnswerSheetStock, Course, CourseOperator, User, UserRole
from app.schemas.answer_sheet_stocks import (
    AnswerSheetStockCreate,
    AnswerSheetStockOut,
    AnswerSheetStockUpdate,
    CatalogCardPdfBody,
    StockKindsBody,
)
from app.services.answer_sheet_stock import (
    count_exams_using_stock,
    ensure_stock_readable,
    ensure_stock_writable,
    publish_answer_sheet_stock,
)
from app.services.storage import StorageService

router = APIRouter(prefix="/api/answer-sheet-stocks", tags=["answer-sheet-stocks"])
settings = get_settings()


def _require_staff(user: User) -> None:
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        raise HTTPException(status_code=403, detail="Bu əməliyyat üçün menecer və ya administrator lazımdır")


async def _allowed_course_ids(user: User, db: AsyncSession) -> list[int] | None:
    if user.role == UserRole.ADMIN:
        return None
    if user.role == UserRole.MANAGER:
        rows = (await db.scalars(select(Course.id).where(Course.manager_id == user.id))).all()
        return list(rows)
    if user.role == UserRole.OPERATOR:
        rows = (
            await db.scalars(
                select(CourseOperator.course_id).where(CourseOperator.operator_user_id == user.id)
            )
        ).all()
        return list(rows)
    return []


def _strip_volatile(cfg: dict) -> dict:
    out = dict(cfg or {})
    for k in ("omr_template", "header_logo_bytes", "sheet_answer_key"):
        out.pop(k, None)
    return out


def _stock_out(row: AnswerSheetStock, exams_linked: int = 0) -> AnswerSheetStockOut:
    return AnswerSheetStockOut(
        id=row.id,
        stock_uuid=row.stock_uuid,
        name=row.name,
        description=row.description,
        course_id=row.course_id,
        layout_preset_id=row.layout_preset_id,
        template_config=_strip_volatile(dict(row.template_config or {})),
        pdf_path=row.pdf_path,
        max_question_count=row.max_question_count,
        options_per_question=row.options_per_question,
        columns_count=row.columns_count,
        paper_size=row.paper_size,
        sheet_format=row.sheet_format,
        is_active=row.is_active,
        published_at=row.published_at,
        created_at=row.created_at,
        exams_linked_count=exams_linked,
    )


@router.get("/", response_model=list[AnswerSheetStockOut])
async def list_answer_sheet_stocks(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    course_id: int | None = Query(None),
    scope: str | None = Query(None, description="'global_only' — yalnız ümumi stoklar"),
    active_only: bool = Query(True),
    compatible_exam_id: int | None = Query(
        None,
        description="Yalnız bu imtahan üçün uyğun stokları qaytar",
    ),
):
    _require_staff(user)
    allowed = await _allowed_course_ids(user, db)
    if allowed is not None and len(allowed) == 0:
        return []

    scope_global = AnswerSheetStock.course_id.is_(None)
    stmt = select(AnswerSheetStock)
    if active_only:
        stmt = stmt.where(AnswerSheetStock.is_active.is_(True))

    if scope == "global_only":
        stmt = stmt.where(scope_global)
    elif course_id is not None:
        from app.deps import ensure_course_access

        await ensure_course_access(course_id, user, db)
        stmt = stmt.where(or_(AnswerSheetStock.course_id == course_id, scope_global))
    elif allowed is None:
        pass
    else:
        stmt = stmt.where(or_(AnswerSheetStock.course_id.in_(allowed), scope_global))

    stmt = stmt.order_by(AnswerSheetStock.course_id.is_(None).asc(), AnswerSheetStock.name.asc())
    rows = (await db.scalars(stmt)).all()

    if compatible_exam_id is not None:
        from app.deps import ensure_exam_access
        from app.services.answer_sheet_stock import validate_exam_stock_compatibility

        exam = await ensure_exam_access(compatible_exam_id, user, db)
        filtered: list[AnswerSheetStock] = []
        for r in rows:
            try:
                await validate_exam_stock_compatibility(db, exam=exam, stock=r)
                filtered.append(r)
            except HTTPException:
                continue
        rows = filtered

    out: list[AnswerSheetStockOut] = []
    for r in rows:
        n = await count_exams_using_stock(db, r.id)
        out.append(_stock_out(r, n))
    return out


@router.post("/", response_model=AnswerSheetStockOut)
async def create_answer_sheet_stock(
    payload: AnswerSheetStockCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_staff(user)
    row = await publish_answer_sheet_stock(
        db=db,
        user=user,
        name=payload.name,
        description=payload.description,
        course_id=payload.course_id,
        layout_preset_id=payload.layout_preset_id,
        template_config=payload.template_config,
        max_question_count=payload.max_question_count,
    )
    return _stock_out(row, 0)


@router.post("/ensure-universal", response_model=list[AnswerSheetStockOut])
async def ensure_universal_answer_sheet_stocks(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Hazır universal kartları (nümunələrə uyğun) yoxdursa nəşr edir. Yalnız administrator."""
    if user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Yalnız administrator")
    from app.services.universal_stock_catalog import ensure_universal_stocks

    rows = await ensure_universal_stocks(db, user)
    return [_stock_out(r, 0) for r in rows]


@router.get("/{stock_id}", response_model=AnswerSheetStockOut)
async def get_answer_sheet_stock(
    stock_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await db.get(AnswerSheetStock, stock_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Stok kart tapılmadı")
    await ensure_stock_readable(row, user, db)
    n = await count_exams_using_stock(db, row.id)
    return _stock_out(row, n)


@router.post("/{stock_id}/clone-to-preset")
async def clone_answer_sheet_stock_to_preset(
    stock_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """
    Stok kartı dizayn şablonu kimi kopyalayır — redaktorda dəyişib YENİ stok kimi nəşr etmək üçün.
    Orijinal stok (və çap olunmuş blank) dəyişmir.
    """
    _require_staff(user)
    row = await db.get(AnswerSheetStock, stock_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Stok kart tapılmadı")
    await ensure_stock_readable(row, user, db)
    if row.course_id is None:
        if user.role != UserRole.ADMIN:
            raise HTTPException(
                status_code=403, detail="Ümumi stokun surətini yalnız administrator yarada bilər"
            )
    else:
        from app.deps import ensure_course_write

        await ensure_course_write(row.course_id, user, db)

    from app.models.entities import AnswerSheetLayoutPreset

    cfg = _strip_volatile(dict(row.template_config or {}))
    preset = AnswerSheetLayoutPreset(
        course_id=row.course_id,
        name=f"{row.name.strip()} (redaktə)"[:255],
        description=row.description,
        template_config=cfg,
        is_active=True,
    )
    db.add(preset)
    await db.commit()
    await db.refresh(preset)
    return {
        "preset_id": preset.id,
        "name": preset.name,
        "course_id": preset.course_id,
        "max_question_count": row.max_question_count,
    }


@router.put("/{stock_id}", response_model=AnswerSheetStockOut)
async def update_answer_sheet_stock(
    stock_id: int,
    payload: AnswerSheetStockUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await db.get(AnswerSheetStock, stock_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Stok kart tapılmadı")
    await ensure_stock_writable(course_id=row.course_id, user=user, db=db)
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(row, k, v)
    await db.commit()
    await db.refresh(row)
    n = await count_exams_using_stock(db, row.id)
    return _stock_out(row, n)


def _config_for_kinds(row: AnswerSheetStock, body: StockKindsBody) -> dict:
    from app.services.answer_sheet_stock import (
        adapt_stock_config_to_exam,
        apply_open_meta,
        open_meta_differs,
        stock_kinds_match_exam,
    )

    cfg = dict(row.template_config or {})
    qc = int(body.question_count or cfg.get("question_count") or row.max_question_count or 0)
    gc = {"kind_runs": body.kind_runs, "question_count": qc}
    if not body.kind_runs or (stock_kinds_match_exam(cfg, gc) and not open_meta_differs(cfg, body.kind_runs)):
        return cfg
    if stock_kinds_match_exam(cfg, gc):
        return apply_open_meta(cfg, body.kind_runs)
    return adapt_stock_config_to_exam(cfg, grading_config=gc, question_count=qc)


@router.post("/catalog-pdf")
async def catalog_card_pdf(
    body: CatalogCardPdfBody,
    output: str = Query("pdf", description="pdf və ya config"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Katalogdakı universal kartın PDF önizləməsini və ya konfiqini (silinmiş stokları bərpa etmədən) qaytarır."""
    from uuid import uuid4
    from app.services.answer_sheet_stock import (
        adapt_stock_config_to_exam,
        apply_open_meta,
        open_meta_differs,
        stock_kinds_match_exam,
    )
    from app.services.pdf_generator import generate_answer_sheet_pdf
    from app.services.universal_stock_catalog import catalog_template_config_by_name

    # QR sabit qalsın deyə mövcud stok varsa onun UUID-sini saxla, amma geometriya həmişə təzə kataloqdan gəlsin.
    stock_row = await db.scalar(
        select(AnswerSheetStock)
        .where(AnswerSheetStock.name == body.card_name.strip(), AnswerSheetStock.course_id.is_(None))
        .order_by(AnswerSheetStock.is_active.desc(), AnswerSheetStock.id.desc())
        .limit(1)
    )
    built = catalog_template_config_by_name(body.card_name)
    if built is not None:
        cfg, max_q = built
        sheet_uuid = str(stock_row.stock_uuid) if stock_row is not None else str(uuid4())
    elif stock_row is not None:
        cfg = dict(stock_row.template_config or {})
        max_q = int(stock_row.max_question_count or 0)
        sheet_uuid = str(stock_row.stock_uuid)
    else:
        raise HTTPException(status_code=404, detail="Hazır kart tapılmadı")

    qc = int(body.question_count or cfg.get("question_count") or max_q or 0)
    gc = {"kind_runs": body.kind_runs, "question_count": qc}
    if body.kind_runs and not (stock_kinds_match_exam(cfg, gc) and not open_meta_differs(cfg, body.kind_runs)):
        if stock_kinds_match_exam(cfg, gc):
            cfg = apply_open_meta(cfg, body.kind_runs)
        else:
            cfg = adapt_stock_config_to_exam(cfg, grading_config=gc, question_count=qc)

    if body.header_title is not None and body.header_title.strip():
        cfg = {**cfg, "title": body.header_title.strip()[:120]}
    if body.header_subtitle is not None and body.header_subtitle.strip():
        cfg = {**cfg, "header_subtitle": body.header_subtitle.strip()[:120]}

    if body.session_id is not None:
        from app.models.entities import ExamSession
        from app.routers.exam_sessions import _ensure_session_access

        sess = await db.get(ExamSession, body.session_id)
        if sess is None:
            raise HTTPException(status_code=404, detail="Sessiya tapılmadı")
        await _ensure_session_access(sess, user, db)
        cfg = {**cfg, "header_subtitle": sess.title[:120], "qr_session_id": sess.id}

    if output == "config":
        return _strip_volatile(cfg)

    data, _ = generate_answer_sheet_pdf(cfg, exam_id=0, sheet_uuid=sheet_uuid, stock_mode=True)
    return StreamingResponse(BytesIO(data), media_type="application/pdf")


@router.post("/{stock_id}/for-kinds")
async def answer_sheet_stock_for_kinds(
    stock_id: int,
    body: StockKindsBody,
    output: str = Query("pdf", description="pdf və ya config"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Hazır kartı sual tiplərinə görə qaytarır. İmtahana bağlanmır."""
    row = await db.get(AnswerSheetStock, stock_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Stok kart tapılmadı")
    await ensure_stock_readable(row, user, db)
    original = dict(row.template_config or {})
    cfg = _config_for_kinds(row, body)
    if output == "config":
        return _strip_volatile(cfg)
    if row.pdf_path and cfg == original and body.session_id is None:
        storage = StorageService()
        data = storage.get_bytes(settings.minio_bucket_sheets, row.pdf_path)
        return StreamingResponse(BytesIO(data), media_type="application/pdf")
    from app.services.answer_sheet_stock import ensure_stock_variant
    from app.services.pdf_generator import generate_answer_sheet_pdf

    if cfg == original:
        sheet_uuid = row.stock_uuid
    else:
        sheet_uuid, cfg = await ensure_stock_variant(db, row, cfg)
    if body.session_id is not None:
        from app.models.entities import ExamSession
        from app.routers.exam_sessions import _ensure_session_access

        sess = await db.get(ExamSession, body.session_id)
        if sess is None:
            raise HTTPException(status_code=404, detail="Sessiya tapılmadı")
        await _ensure_session_access(sess, user, db)
        cfg = {**cfg, "header_subtitle": sess.title[:120], "qr_session_id": sess.id}
    data, _ = generate_answer_sheet_pdf(cfg, exam_id=0, sheet_uuid=sheet_uuid, stock_mode=True)
    return StreamingResponse(BytesIO(data), media_type="application/pdf")


@router.get("/{stock_id}/pdf")
async def download_answer_sheet_stock_pdf(
    stock_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    exam_id: int | None = Query(
        None,
        description="İmtahana görə çap: yalnız bu imtahandakı sual nömrələri göstərilir (mövqelər dəyişmir)",
    ),
):
    row = await db.get(AnswerSheetStock, stock_id)
    if row is None or not row.pdf_path:
        raise HTTPException(status_code=404, detail="Stok kart PDF-i tapılmadı")
    await ensure_stock_readable(row, user, db)
    if exam_id is not None:
        from app.deps import ensure_exam_access
        from app.services.answer_sheet_stock import (
            adapt_stock_config_to_exam,
            apply_exam_header_branding,
            ensure_stock_variant,
            exam_question_slots,
            stock_kinds_match_exam,
            trim_stock_config_for_exam,
        )
        from app.services.pdf_generator import generate_answer_sheet_pdf

        exam = await ensure_exam_access(exam_id, user, db)
        stock_cfg = dict(row.template_config or {})
        gc = exam.grading_config if isinstance(exam.grading_config, dict) else {}
        exam_title = str(getattr(exam, "title", "") or "")
        # İmtahanın seçilmiş sual tipləri (kind_runs) stokdan fərqlidirsə — kartı tiplərə görə yenidən qur.
        if not stock_kinds_match_exam(stock_cfg, gc):
            adapted = adapt_stock_config_to_exam(
                stock_cfg,
                grading_config=gc,
                question_count=int(exam.question_count or row.max_question_count or 0),
            )
            adapted = apply_exam_header_branding(adapted, gc, exam_title=exam_title)
            fn = f"kart-imtahan-{exam.id}-tipler.pdf"
            variant_uuid, adapted = await ensure_stock_variant(db, row, adapted)
            data, _ = generate_answer_sheet_pdf(adapted, exam.id, variant_uuid, stock_mode=True)
            return StreamingResponse(
                BytesIO(data),
                media_type="application/pdf",
                headers={"Content-Disposition": f'attachment; filename="{fn}"'},
            )
        slots = await exam_question_slots(db, exam.id)
        trimmed = trim_stock_config_for_exam(stock_cfg, slots)
        if trimmed is not None:
            branded = apply_exam_header_branding(trimmed, gc, exam_title=exam_title)
            fn = f"kart-imtahan-{exam.id}-{row.stock_uuid[:8]}.pdf"
            variant_uuid, branded = await ensure_stock_variant(db, row, branded)
            data, _ = generate_answer_sheet_pdf(branded, exam.id, variant_uuid, stock_mode=True)
            return StreamingResponse(
                BytesIO(data),
                media_type="application/pdf",
                headers={"Content-Disposition": f'attachment; filename="{fn}"'},
            )
    storage = StorageService()
    data = storage.get_bytes(settings.minio_bucket_sheets, row.pdf_path)
    fn = f"stok-kart-{row.stock_uuid[:8]}.pdf"
    return StreamingResponse(
        BytesIO(data),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fn}"'},
    )
