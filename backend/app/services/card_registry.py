"""Endirilən hər cavab kartının QR-ı skanda tanınsın: şablon qeydiyyatı və uyğunluq yoxlaması."""

from __future__ import annotations

import asyncio
import json
import uuid
from functools import lru_cache
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models.entities import (
    AnswerSheetLayoutPreset,
    AnswerSheetStock,
    AnswerSheetStockVariant,
    AnswerSheetTemplate,
    Exam,
    ExamTicket,
    Student,
    TicketOrder,
)

_VOLATILE = ("omr_template", "header_logo_bytes", "sheet_answer_key", "_omr_template_stale", "_prefill_letters")
_PRINT_ONLY = ("title", "header_subtitle", "qr_session_id")
_HIDDEN_FORMAT = "registered"


def clean_cfg(cfg: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in (cfg or {}).items() if k not in _VOLATILE}


def _geometry(cfg: dict[str, Any]) -> str:
    return json.dumps({k: v for k, v in clean_cfg(cfg).items() if k not in _PRINT_ONLY}, sort_keys=True, default=str)


async def _ensure_parent(
    db, *, key: str, name: str, cfg: dict[str, Any], course_id: int | None, max_q: int, store_pdf: bool
) -> AnswerSheetStock:
    from app.services.answer_sheet_stock import _sheet_format_from_config
    from app.services.pdf_generator import generate_answer_sheet_pdf, get_omr_template

    sid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"card-registry:{key}"))
    q = select(AnswerSheetStock).where(AnswerSheetStock.stock_uuid == sid)
    row = await db.scalar(q)
    if row is not None:
        return row
    body = clean_cfg(cfg)
    pdf_path = None
    if store_pdf:
        from app.config import get_settings
        from app.services.storage import StorageService

        pdf, _ = generate_answer_sheet_pdf(body, exam_id=0, sheet_uuid=sid, stock_mode=True)
        pdf_path = f"stocks/{sid}.pdf"
        StorageService().upload_bytes(get_settings().minio_bucket_sheets, pdf_path, pdf, "application/pdf")
    row = AnswerSheetStock(
        stock_uuid=sid,
        name=name[:255],
        course_id=course_id,
        template_config={**body, "omr_template": get_omr_template(body)},
        pdf_path=pdf_path,
        max_question_count=max(1, int(max_q or 1)),
        options_per_question=int(body.get("options_per_question") or 5),
        columns_count=int(body.get("columns_count") or 2),
        paper_size=str(body.get("paper_size") or "A4")[:16],
        sheet_format=_sheet_format_from_config(body) if store_pdf else _HIDDEN_FORMAT,
        is_active=True,
    )
    try:
        async with db.begin_nested():
            db.add(row)
        await db.commit()
    except IntegrityError:
        pass
    return await db.scalar(q)


async def catalog_parent(db, card_name: str) -> AnswerSheetStock | None:
    """Hazır kartın aktiv qeydi; yoxdursa avtomatik yaradılır."""
    name = (card_name or "").strip()
    row = await db.scalar(
        select(AnswerSheetStock)
        .where(
            AnswerSheetStock.name == name,
            AnswerSheetStock.course_id.is_(None),
            AnswerSheetStock.is_active.is_(True),
        )
        .order_by(AnswerSheetStock.id.desc())
        .limit(1)
    )
    if row is not None:
        return row
    built = _catalog(name)
    if built is None:
        return None
    cfg, max_q = built
    row = await _ensure_parent(db, key=f"catalog:{name}", name=name, cfg=cfg, course_id=None, max_q=max_q, store_pdf=True)
    if not row.is_active:
        row.is_active = True
        await db.commit()
    return row


@lru_cache(maxsize=32)
def _catalog_cached(name: str):
    from app.services.universal_stock_catalog import catalog_template_config_by_name

    return catalog_template_config_by_name(name)


def _catalog(name: str):
    import copy

    return copy.deepcopy(_catalog_cached(name)) if name else None


async def register_card(
    db, cfg: dict[str, Any], *, parent: AnswerSheetStock | None = None, course_id: int | None = None, name: str = "Dizayn kartı"
) -> str:
    """Çap olunan formanın şablonunu saxlayır və QR üçün uuid qaytarır."""
    from app.services.answer_sheet_stock import ensure_stock_variant

    body = {k: v for k, v in clean_cfg(cfg).items() if k not in _PRINT_ONLY}
    if parent is None:
        parent = await _ensure_parent(
            db, key=f"design:{course_id}", name=name, cfg=body, course_id=course_id,
            max_q=int(body.get("question_count") or 1), store_pdf=False,
        )
    elif _geometry(parent.template_config or {}) == _geometry(body):
        return str(parent.stock_uuid)
    vid, _ = await ensure_stock_variant(db, parent, body)
    return vid


def card_name_for_exam(exam: Exam) -> str:
    from app.services.exam_score_rules import get_rule, resolve_score_rule
    from app.services.ticket_answer_pack import _fallback_card_name

    gc = exam.grading_config if isinstance(exam.grading_config, dict) else {}
    gp = exam.grading_policy if isinstance(exam.grading_policy, dict) else {}
    qc = int(exam.question_count or 0)
    rule = get_rule(gc.get("score_rule")) or resolve_score_rule(
        exam_category=exam.exam_category,
        grade_level=exam.grade_level,
        scoring_mode=str(gp.get("session_scoring_mode") or "manual"),
    )
    for name in (str(gc.get("answer_card") or "").strip(), rule.answer_card if rule else ""):
        built = _catalog(name) if name else None
        if built is not None and built[1] >= qc:
            return name
    return _fallback_card_name(exam.exam_category or "", exam.grade_level, qc, exam.title or "")


async def exam_card(db, exam: Exam, *, title: str = "", subtitle: str = "") -> bytes:
    """İmtahana uyğun boş cavab kartı (QR qeydiyyatlı)."""
    from app.services.answer_sheet_preset_merge import merge_answer_sheet_with_exam
    from app.services.answer_sheet_stock import adapt_stock_config_to_exam, apply_exam_header_branding
    from app.services.pdf_generator import generate_answer_sheet_pdf

    gc = exam.grading_config if isinstance(exam.grading_config, dict) else {}
    cfg: dict[str, Any] | None = None
    parent = None
    tpl = await db.scalar(
        select(AnswerSheetTemplate)
        .where(AnswerSheetTemplate.exam_id == exam.id, AnswerSheetTemplate.is_draft.is_(False))
        .order_by(AnswerSheetTemplate.id.desc())
    )
    if tpl is not None and tpl.template_config:
        cfg = dict(tpl.template_config)
    elif exam.answer_sheet_preset_id:
        pr = await db.get(AnswerSheetLayoutPreset, int(exam.answer_sheet_preset_id))
        if pr is not None and pr.template_config:
            cfg = merge_answer_sheet_with_exam(dict(pr.template_config), exam)
    elif exam.stock_sheet_id:
        st = await db.get(AnswerSheetStock, int(exam.stock_sheet_id))
        if st is not None and st.is_active and st.template_config:
            parent, cfg = st, dict(st.template_config)
    if cfg is None:
        name = card_name_for_exam(exam)
        parent = await catalog_parent(db, name)
        built = _catalog(name)
        cfg = built[0] if built else dict(parent.template_config)
        if card_mismatch(exam, cfg):
            cfg = adapt_stock_config_to_exam(cfg, grading_config=gc, question_count=int(exam.question_count or 0))
    cfg = clean_cfg(cfg)
    cfg.pop("qr_session_id", None)
    qr = await register_card(db, cfg, parent=parent, course_id=exam.course_id)
    cfg = apply_exam_header_branding(cfg, gc, exam_title=exam.title)
    if title.strip():
        cfg["title"] = title.strip()[:72]
    if subtitle.strip():
        cfg["header_subtitle"] = subtitle.strip()[:120]
    pdf, _ = generate_answer_sheet_pdf(cfg, exam_id=0, sheet_uuid=qr, stock_mode=True)
    return pdf


def card_mismatch(exam: Exam, cfg: dict[str, Any]) -> str | None:
    """Kart imtahanın suallarını əhatə etmirsə səbəb."""
    from app.services.open_question_layout import resolve_open_blocks
    from app.services.scan_scoring import question_types_from_grading_config

    qc = int(exam.question_count or 0)
    cap = int(cfg.get("question_count") or 0)
    opens = {int(b["question_number"]): str(b["kind"]) for b in resolve_open_blocks(cfg)}
    cap = max([cap, *opens])
    if qc and cap and qc > cap:
        return f"İmtahan {qc} suallıdır, kartda isə {cap} sual yeri var"
    gc = exam.grading_config if isinstance(exam.grading_config, dict) else {}
    norm = lambda k: "grid_in" if k == "choice_group" else k  # noqa: E731
    runs = {"kind_runs": gc.get("kind_runs")} if gc.get("kind_runs") else {}
    for n, kind in sorted(question_types_from_grading_config(runs).items()):
        if qc and n > qc:
            continue
        want = norm(kind) if kind in ("essay", "grid_in", "choice_group") else None
        if want != (norm(opens[n]) if n in opens else None):
            return f"{n}-ci sualın növü kartdakı ilə uyğun gəlmir"
    return None


# ——— Biletlə çıxan fərdi kartlar ———

def ticket_sheet_uuid(order_id: int, v2: bool = False) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{'ticket-sheet2' if v2 else 'ticket-sheet'}:{order_id}"))


class _SyncAsAsync:
    def __init__(self, db):
        self._db = db

    async def get(self, *a):
        return self._db.get(*a)

    async def scalar(self, q):
        return self._db.scalar(q)

    async def scalars(self, q):
        return self._db.scalars(q)

    async def execute(self, q):
        return self._db.execute(q)


def _orders_q(exam_id: int):
    return (
        select(TicketOrder, ExamTicket.course_id)
        .join(ExamTicket, ExamTicket.id == TicketOrder.ticket_id)
        .where(ExamTicket.exam_id == int(exam_id))
    )


def _find(rows, sheet_uuid: str):
    for order, cid in rows:
        for v2 in (True, False):
            if ticket_sheet_uuid(order.id, v2) == sheet_uuid:
                return order, int(cid), v2
    return None


def _format_cfg(exam: Exam) -> dict[str, Any]:
    from app.services.answer_sheet_stock import adapt_stock_config_to_exam

    cfg = _catalog(card_name_for_exam(exam))[0]
    if card_mismatch(exam, cfg):
        gc = exam.grading_config if isinstance(exam.grading_config, dict) else {}
        cfg = adapt_stock_config_to_exam(cfg, grading_config=gc, question_count=int(exam.question_count or 0))
    return clean_cfg(cfg)


async def ticket_card_for_print(db, exam: Exam, order: TicketOrder, grade_label: str | None):
    """(şablon, uuid). Köhnə seçim imtahan formatına uyğun deyilsə formatın kartı verilir."""
    from app.services.ticket_answer_pack import _sheet_config

    cfg = await _sheet_config(db, exam, order.sale_exam_type, grade_label)
    gc = exam.grading_config if isinstance(exam.grading_config, dict) else {}
    if (gc.get("score_rule") or gc.get("answer_card")) and card_mismatch(exam, cfg):
        return _format_cfg(exam), ticket_sheet_uuid(order.id, True)
    return cfg, ticket_sheet_uuid(order.id)


async def _ticket_cfg(db, exam: Exam, order: TicketOrder, v2: bool = False) -> dict[str, Any]:
    from app.services.admit_card import _grade_label
    from app.services.ticket_answer_pack import _sheet_config
    from app.services.ticket_helpers import sale_grade_level

    if v2:
        return _format_cfg(exam)
    student = await db.get(Student, order.student_id) if order.student_id else None
    cfg = await _sheet_config(db, exam, order.sale_exam_type, _grade_label(sale_grade_level(student, exam)))
    return clean_cfg(cfg)


def ticket_card_sync(db, exam_id: int, sheet_uuid: str):
    """(şablon, TicketOrder, course_id) və ya None."""
    try:
        if uuid.UUID(str(sheet_uuid)).version != 5:
            return None
    except ValueError:
        return None
    hit = _find(db.execute(_orders_q(exam_id)).all(), str(sheet_uuid))
    exam = db.get(Exam, exam_id) if hit else None
    if exam is None:
        return None
    try:
        cfg = asyncio.run(_ticket_cfg(_SyncAsAsync(db), exam, hit[0], hit[2]))
    except ValueError:
        return None
    return cfg, hit[0], hit[1]


async def card_cfg_for_uuid(db, exam_id: int, sheet_uuid: str) -> dict[str, Any] | None:
    """Skan nəticəsinin şablonu: universal kart, variantı və ya bilet kartı."""
    su = str(sheet_uuid)
    cfg = await db.scalar(select(AnswerSheetStock.template_config).where(AnswerSheetStock.stock_uuid == su))
    if not cfg:
        cfg = await db.scalar(
            select(AnswerSheetStockVariant.template_config).where(AnswerSheetStockVariant.variant_uuid == su)
        )
    if cfg:
        return dict(cfg)
    try:
        if uuid.UUID(su).version != 5:
            return None
    except ValueError:
        return None
    hit = _find((await db.execute(_orders_q(exam_id))).all(), su)
    exam = await db.get(Exam, exam_id) if hit else None
    if exam is None:
        return None
    try:
        return await _ticket_cfg(db, exam, hit[0], hit[2])
    except ValueError:
        return None
