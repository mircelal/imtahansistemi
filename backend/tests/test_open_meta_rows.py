"""Sətir və rəqəm sətiri dəyişəndə stok kartı yenidən qurulur, üst-üstə düşmür."""

from app.services.answer_sheet_stock import apply_open_meta, open_meta_differs
from app.services.exam_score_rules.blok import RULE
from app.services.exam_score_rules.common import normalize_kind_run_row
from app.services.open_question_layout import build_open_omr_field_blocks, grid_in_block_size_mm
from app.services.subject_order import normalize_kind_runs
from app.services.universal_stock_catalog import TWO_FACE_CARDS, two_face_card_config


def _blok_stock() -> dict:
    params = next(c[2] for c in TWO_FACE_CARDS if "Blok" in c[0])
    return two_face_card_config(**params)


def _runs(**overrides: dict) -> list[dict]:
    rows = [normalize_kind_run_row(row) for row in RULE.kind_runs]
    if not overrides:
        return rows
    out = []
    for row in rows:
        row = dict(row)
        for key, spec in overrides.items():
            if row["qtype"] == key:
                row.update(spec)
        out.append(row)
    return normalize_kind_runs(out)


def _overlaps(blocks: list[dict]) -> bool:
    rects = []
    for block in blocks:
        if block["kind"] == "essay":
            w, h = float(block["box_w_mm"]), float(block["box_h_mm"])
        else:
            w, h = grid_in_block_size_mm(
                {
                    "answer_length": block.get("answer_length") or 1,
                    "rows": block.get("rows") or 1,
                    "bubble_values": list("0123456789"),
                    "choices": block.get("choices"),
                    "kind": block["kind"],
                }
            )
            if block["kind"] == "choice_group":
                from app.services.open_question_layout import choice_group_block_size_mm

                w, h = choice_group_block_size_mm(block)
        rects.append((int(block.get("page") or 1), float(block["x_mm"]), float(block["y_mm"]), w, h))
    for i, (p, x, y, w, h) in enumerate(rects):
        for q, x2, y2, w2, h2 in rects[i + 1 :]:
            if p != q:
                continue
            if x < x2 + w2 - 0.4 and x + w > x2 + 0.4 and y < y2 + h2 - 0.4 and y + h > y2 + 0.4:
                return True
    return False


def test_essay_lines_and_grid_rows_rebuild_blok_without_overlap():
    stock = _blok_stock()
    runs = _runs(essay={"lines": 20}, grid_in={"rows": 4})
    assert open_meta_differs(stock, runs)
    out = apply_open_meta(stock, runs)
    essays = [b for b in out["open_blocks"] if b["kind"] == "essay"]
    assert essays and all(b["max_lines"] == 20 for b in essays)
    assert all(abs(b["box_h_mm"] - 118.0) < 0.2 for b in essays)
    grids = [b for b in out["open_blocks"] if b["kind"] == "grid_in" and b["question_number"] in (83, 84, 85, 86)]
    assert len(grids) == 4
    assert all(b["rows"] == 4 and b["answer_length"] == 4 for b in grids)
    tall = grid_in_block_size_mm({"rows": 4, "answer_length": 4, "bubble_values": list("0123456789")})
    short = grid_in_block_size_mm({"rows": 1, "answer_length": 1, "bubble_values": list("0123456789")})
    assert tall[1] > short[1] * 3
    assert not _overlaps(out["open_blocks"])
    fields, cols = build_open_omr_field_blocks({"open_blocks": grids[:1]})
    assert [c for c in cols if c.startswith("q83_d")] == ["q83_d1", "q83_d2", "q83_d3", "q83_d4"]
    assert fields


def test_matching_meta_keeps_stock_pdf_path():
    stock = _blok_stock()
    runs = []
    for block in stock["open_blocks"]:
        if block["kind"] != "essay":
            continue
        runs.append(
            {
                "from_q": block["question_number"],
                "to_q": block["question_number"],
                "qtype": "essay",
                "lines": block["max_lines"],
            }
        )
    # Yalnız hündürlük düsturu ilə üst-üstə düşən yazılı sətir fərq sayılmasın deyə
    # stok hündürlüyünü düstura çəkib müqayisə edirik.
    from app.services.open_question_layout import essay_box_height_mm

    tuned = dict(stock)
    tuned["open_blocks"] = []
    for block in stock["open_blocks"]:
        row = dict(block)
        if row["kind"] == "essay":
            row["box_h_mm"] = essay_box_height_mm(int(row["max_lines"]))
        tuned["open_blocks"].append(row)
    # Qalan növlər də kind_runs-da olmalıdır ki, fərq yalnız ölçü olsun.
    for block in stock["open_blocks"]:
        if block["kind"] == "grid_in":
            runs.append({"from_q": block["question_number"], "to_q": block["question_number"], "qtype": "grid_in", "rows": 1})
        elif block["kind"] == "choice_group":
            runs.append(
                {
                    "from_q": block["question_number"],
                    "to_q": block["question_number"],
                    "qtype": "choice_group",
                    "parts": block["answer_length"],
                    "choices": block["choices"],
                }
            )
    assert not open_meta_differs(tuned, runs)
