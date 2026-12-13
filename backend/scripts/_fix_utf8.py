# -*- coding: utf-8 -*-
from sqlalchemy import select
from app.database_sync import SyncSessionLocal
from app.models.entities import User, Exam

db = SyncSessionLocal()
u = db.scalar(select(User).where(User.fin_code == "569VNQT"))
u.bio = (
    "11-ci sinif — buraxılış və blok imtahanlarına hazırlaşıram. "
    "Məqsəd: riyaziyyat və fizika üzrə 80%+"
)
u.school_name = "Bakı şəhəri 145 nömrəli tam orta məktəb"
u.grade_label = "11-ci sinif"

# Fix demo exam titles/descriptions if mangled
fixes = {
    13: (
        "[DEMO-569VNQT] Buraxılış sınağı — Mart 2026",
        "11-ci sinif buraxılış imtahanı sınaq nəticəsi.",
    ),
    14: (
        "[DEMO-569VNQT] Blok (I qrup) — Aprel 2026",
        "Riyaziyyat–fizika–kimya blok sınağı.",
    ),
    15: (
        "[DEMO-569VNQT] Sinif yoxlaması — May 2026",
        "Kursdaxili riyaziyyat və fizika yoxlaması.",
    ),
    16: (
        "[DEMO-569VNQT] Yay buraxılış qeydiyyatı — açıq",
        "Canlı qeydiyyat. Bakı Nəsimi mərkəzi. Kontingent məhduddur.",
    ),
    17: (
        "[DEMO-569VNQT] Blok sınağı — Avqust 2026",
        "Qeydiyyat tezliklə açılacaq. Nərimanov mərkəzi.",
    ),
    18: (
        "[DEMO-569VNQT] Gəncə regional sınaq",
        "Regional buraxılış sınağı — Gəncə mərkəzi.",
    ),
}
for eid, (title, desc) in fixes.items():
    ex = db.get(Exam, eid)
    if ex:
        ex.title = title
        ex.description = desc
        if ex.city in (None, "Baki", "Baku"):
            ex.city = "Bakı" if eid != 18 else "Gəncə"
        if eid == 18:
            ex.city = "Gəncə"
            ex.venue = "Gəncə Təhsil Mərkəzi"

db.commit()
print("ok", u.school_name)
db.close()
