"""Universal stok kart: PDF → raster → sintetik qaralama → omr-service → gözlənilən vs oxunan.

İstifadə: python scripts/universal_stock_smoke.py <stock_id> [stress]
"""
import json
import random
import sys

import fitz
from PIL import Image, ImageFilter

sys.path.insert(0, "/app/scripts")
from parity_smoke_ck import call_omr, mark_mcq, raster_page  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.database_sync import SyncSessionLocal  # noqa: E402
from app.models.entities import AnswerSheetStock  # noqa: E402
from app.services.pdf_generator import get_omr_template  # noqa: E402
from app.services.storage import StorageService  # noqa: E402


def main() -> None:
    sid = int(sys.argv[1])
    settings = get_settings()
    with SyncSessionLocal() as db:
        st = db.get(AnswerSheetStock, sid)
        cfg = dict(st.template_config or {})
        path, mx, name = st.pdf_path, st.max_question_count, st.name
    tmpl = cfg.get("omr_template") or get_omr_template(cfg)
    pdf = StorageService().get_bytes(settings.minio_bucket_sheets, path)
    doc = fitz.open(stream=pdf, filetype="pdf")
    print(name, "pages", len(doc), "cap", mx)

    base = raster_page(pdf, 0)
    out = call_omr(base, tmpl, settings)
    print("blank:", out.get("status"), out.get("review_codes"))

    img = raster_page(pdf, 0)
    exp = mark_mcq(img, tmpl, list(range(1, mx + 1)))
    out = call_omr(img, tmpl, settings)
    ans = out.get("answers") or {}
    ok = sum(1 for k, v in exp.items() if str(ans.get(k, "")).upper() == v)
    print(f"clean: {ok}/{len(exp)} status={out.get('status')} codes={out.get('review_codes')} engine={out.get('engine')}")

    if len(sys.argv) > 2:
        rnd = random.Random(7)
        res = []
        for t in range(4):
            im = raster_page(pdf, 0)
            e = mark_mcq(im, tmpl, list(range(1, mx + 1)))
            im = im.rotate(rnd.uniform(-1.5, 1.5), expand=True, fillcolor=(255, 255, 255))
            im = im.filter(ImageFilter.GaussianBlur(rnd.uniform(0.6, 1.4)))
            o = call_omr(im, tmpl, settings)
            a = o.get("answers") or {}
            wrong = [k for k, v in e.items() if a.get(k) and str(a.get(k)).upper() != v]
            res.append((o.get("status"), sum(1 for k, v in e.items() if str(a.get(k, "")).upper() == v), len(e), len(wrong)))
        print("stress:", json.dumps(res))


if __name__ == "__main__":
    main()
