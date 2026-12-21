import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace

from app.models.entities import AnswerSheetStock, AnswerSheetStockVariant
from app.services.answer_sheet_stock import ensure_stock_variant
from app.worker.scan_tasks import _stock_row_for_uuid, _stock_template_config_for_uuid


class _AsyncDb:
    def __init__(self):
        self.rows: list[AnswerSheetStockVariant] = []

    async def scalar(self, stmt):
        vid = stmt.whereclause.right.value
        return next((r.id for r in self.rows if r.variant_uuid == vid), None)

    def add(self, row):
        row.id = len(self.rows) + 1
        self.rows.append(row)

    @asynccontextmanager
    async def begin_nested(self):
        yield

    async def commit(self):
        pass


def test_variant_uuid_is_stable_and_saved():
    db = _AsyncDb()
    stock = SimpleNamespace(id=4, stock_uuid="base-uuid")
    cfg = {"question_count": 20, "options_per_question": 5, "omr_template": {"stale": True}}
    vid, body = asyncio.run(ensure_stock_variant(db, stock, cfg))
    vid2, _ = asyncio.run(ensure_stock_variant(db, stock, dict(cfg)))
    assert vid == vid2 and vid != "base-uuid"
    assert len(db.rows) == 1 and db.rows[0].stock_id == 4
    assert body["omr_template"] != {"stale": True}
    assert db.rows[0].template_config == body
    other, _ = asyncio.run(ensure_stock_variant(db, stock, {**cfg, "question_count": 21}))
    assert other != vid and len(db.rows) == 2


class _SyncDb:
    def __init__(self, stocks, variants):
        self.stocks = stocks
        self.variants = variants

    def scalar(self, stmt):
        model = stmt.column_descriptions[0]["entity"]
        value = stmt.whereclause.clauses[0].right.value if model is AnswerSheetStock else stmt.whereclause.right.value
        if model is AnswerSheetStock:
            return next((s for s in self.stocks.values() if s.stock_uuid == value and s.is_active), None)
        return next((v for v in self.variants if v.variant_uuid == value), None)

    def get(self, _model, pk):
        return self.stocks.get(pk)


def test_scan_resolves_variant_to_parent_stock():
    parent = SimpleNamespace(id=4, stock_uuid="base", is_active=True, template_config={"question_count": 81})
    variant = SimpleNamespace(stock_id=4, variant_uuid="var-1", template_config={"question_count": 81, "v": 1})
    db = _SyncDb({4: parent}, [variant])

    row, cfg = _stock_row_for_uuid(db, "base")
    assert row is parent and cfg is None
    row, cfg = _stock_row_for_uuid(db, "var-1")
    assert row is parent and cfg == {"question_count": 81, "v": 1}
    assert _stock_template_config_for_uuid(db, "var-1")["v"] == 1
    assert _stock_row_for_uuid(db, "nope") == (None, None)

    parent.is_active = False
    assert _stock_row_for_uuid(db, "var-1") == (None, None)
