"""Dump marked base sheet (PNG), expected answers, OMR template → /tmp (for omr-service stress)."""
import json
import sys

sys.path.insert(0, "/app/scripts")
import fitz
from sqlalchemy import select

import parity_smoke_ck as p
from app.config import get_settings
from app.database_sync import SyncSessionLocal
from app.models.entities import AnswerSheetTemplate
from app.services.pdf_generator import get_omr_template
from app.services.storage import StorageService

exam_id = int(sys.argv[1])
nq = int(sys.argv[2]) if len(sys.argv) > 2 else 40
s = get_settings()
with SyncSessionLocal() as db:
    sh = db.scalar(
        select(AnswerSheetTemplate)
        .where(AnswerSheetTemplate.exam_id == exam_id, AnswerSheetTemplate.pdf_path.is_not(None))
        .order_by(AnswerSheetTemplate.id.desc())
    )
cfg = dict(sh.template_config or {})
tmpl = cfg.get("omr_template") or get_omr_template(cfg)
pdf = StorageService().get_bytes(s.minio_bucket_sheets, sh.pdf_path)
doc = fitz.open(stream=pdf, filetype="pdf")
pd = tmpl["pageDimensions"]
r0 = doc[0].rect
p._STACK = len(doc) >= 2 and (pd[1] / pd[0]) > 1.4 * (r0.height / r0.width)
img = p.raster_page(pdf, 0)
img.save('/tmp/blank.png')
exp = p.mark_mcq(img, tmpl, list(range(1, nq + 1)))
img.save("/tmp/base.png")
json.dump(tmpl, open("/tmp/tmpl.json", "w"))
json.dump(exp, open("/tmp/exp.json", "w"))
print(img.size, len(exp))
