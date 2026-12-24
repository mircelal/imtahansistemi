"""AI Beyni dərslik idxalı — mənbə linkini skan etmək, kitabın fənn/sinifini təxmin etmək, PDF-i endirmək."""

from __future__ import annotations

import asyncio
import hashlib
import html as htmllib
import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import quote, unquote, urljoin, urlparse

import httpx

USER_AGENT = "Mozilla/5.0 (compatible; BilikBot/1.0)"
FETCH_TIMEOUT = 180
MAX_PAGE_BYTES = 10 * 1024 * 1024
MAX_BOOK_BYTES = 100 * 1024 * 1024
MAX_ITEMS = 2000
_SAFE = ":/?=&%#~+,;@!$'()*[]"


class SourceError(Exception):
    pass


@dataclass
class FoundBook:
    url: str
    title: str


def normalize_url(url: str) -> str:
    return quote(url.strip(), safe=_SAFE)


def item_ref(url: str) -> str:
    return hashlib.sha1(normalize_url(url).encode()).hexdigest()


def _clean(s: str) -> str:
    return " ".join(htmllib.unescape(re.sub(r"<[^>]+>", " ", s)).split())


def _filename(url: str) -> str:
    name = unquote(urlparse(url).path.rsplit("/", 1)[-1]) or "kitab.pdf"
    name = name.replace("\\", "_").replace("/", "_")[:180]
    return name if name.lower().endswith(".pdf") else name + ".pdf"


# ---------- fənn / sinif / bölmə təxmini ----------

_GRADE = (
    re.compile(r"(\d{1,2})\s*-\s*(?:ci|cü|cı|cu)\s+sinif", re.I),
    re.compile(r"(\d{1,2})\s*(?:-?\s*й\s*)?класс", re.I),
    re.compile(r"(?:sinif|класс|grade|class)\s*[:№]?\s*(\d{1,2})\b", re.I),
)
_PART = (
    re.compile(r"(\d)\s*-\s*(?:ci|cü|cı|cu)\s+hissə", re.I),
    re.compile(r"(?:hissə|часть|part)\s*(\d)\b", re.I),
    re.compile(r"(\d)\s*-?\s*я\s+часть", re.I),
)
# Uzun ad əvvəl yoxlanır: «azərbaycan tarixi» «azərbaycan dili»ndən ayrılsın.
_SUBJECT_KEYS = (
    ("dovlet_dili", ("dövlət dili", "dovlet dili")),
    ("az_tarixi", ("azərbaycan tarixi", "история азербайджана")),
    ("umumi_tarix", ("ümumi tarix", "всеобщая история")),
    ("turk_tarixi", ("ortaq türk tarixi",)),
    ("zefer_tarixi", ("zəfər tarixi",)),
    ("hayat_bilgisi", ("həyat bilgisi", "познание мира")),
    ("cagiris", ("çağirişaqədərki", "çağırışaqədərki", "cagirisaqederki")),
    ("fiziki_terbiye", ("fiziki tərbiyə", "физическое воспитание")),
    ("tesviri", ("təsviri", "изобразительное")),
    ("informatika", ("informatika", "информатик")),
    ("texnologiya", ("texnologiya", "технолог")),
    ("edebiyyat", ("ədəbiyyat", "литератур")),
    ("cografiya", ("coğrafiya", "географи")),
    ("biologiya", ("biologiya", "биологи")),
    ("riyaziyyat", ("riyaziyyat", "математик", "mathematic")),
    ("ingilis", ("ingilis dili", "english", "английск")),
    ("alman", ("alman dili", "deutsch")),
    ("fransiz", ("fransiz dili", "français", "francais")),
    ("ereb", ("ərəb dili", "ereb dili")),
    ("fars", ("fars dili",)),
    ("talis", ("taliş dili", "talis dili", "talış dili")),
    ("saxur", ("saxur dili",)),
    ("xinaliq", ("xinaliq dili", "xınalıq dili")),
    ("haput", ("haput dili",)),
    ("tat", ("tat dili",)),
    ("buduq", ("buduq dili",)),
    ("udi", ("udi dili",)),
    ("qriz", ("qriz dili", "qrız dili")),
    ("fizika", ("fizika", "физик")),
    ("kimya", ("kimya", "хими")),
    ("musiqi", ("musiqi", "музык")),
    ("tebiet", ("təbiət", "природ", "естествозн")),
)


def _sector(title: str) -> str | None:
    low = _fold(title)
    # Rus bölməsində dövlət dili; Azərbaycan bölməsində rus dili xarici dil kimi keçir.
    if "dövlət dili" in low or "dovlet dili" in low:
        return "ru"
    if "xarici dil" in low or "иностран" in low:
        return "az"
    quoted = re.search(r"[\"«“„]([^\"»”]+)[\"»”]", title)
    probe = quoted.group(1) if quoted else title
    if re.search(r"[\u10a0-\u10ff]", probe):
        return None
    cyr = len(re.findall(r"[а-яёА-ЯЁ]", probe))
    lat = len(re.findall(r"[a-zA-ZəƏıİöÖüÜğĞşŞçÇ]", probe))
    return "ru" if cyr > lat else "az"


def _fold(title: str) -> str:
    """Fənn axtarışı üçün I/İ/ı eyni sayılır: kataloqda «Ingilis dili» də yazılır."""
    return title.replace("İ", "i").replace("I", "i").replace("ı", "i").lower()


def guess_meta(title: str) -> dict:
    sector = _sector(title)
    low = _fold(title)
    grade = next((int(m.group(1)) for p in _GRADE if (m := p.search(low))), None)
    part = next((int(m.group(1)) for p in _PART if (m := p.search(low))), None)
    subject = next((s for s, keys in _SUBJECT_KEYS if any(k in low for k in keys)), None)
    foreign = "xarici dil" in low or "иностран" in low
    russian = "rus dili" in low or "русский язык" in low
    if subject is None and russian:
        subject = "rus_dili" if foreign else "ana_dili"
    elif subject is None and "azərbaycan dili" in low:
        subject = "ana_dili"
    if grade is not None and not 1 <= grade <= 11:
        grade = None
    return {"sector": sector, "subject": subject, "grade_level": grade, "part": part}


# ---------- HTML təhlili ----------

def parse_trims_listing(page: str, base: str) -> list[FoundBook]:
    out: list[FoundBook] = []
    for li in re.findall(r"<li\b[^>]*>(.*?)</li>", page, re.S | re.I):
        m = re.search(r"""href=["']([^"']*resource\.php\?id=\d+)""", li)
        t = re.search(r"<h1\b[^>]*>(.*?)</h1>", li, re.S | re.I)
        if m and t:
            out.append(FoundBook(normalize_url(urljoin(base, htmllib.unescape(m.group(1)))), _clean(t.group(1))))
    return out


def parse_pdf_links(page: str, base: str) -> list[FoundBook]:
    out: dict[str, FoundBook] = {}
    for href, text in re.findall(r"""<a\b[^>]*?href=["']([^"']+)["'][^>]*>(.*?)</a>""", page, re.S | re.I):
        url = normalize_url(urljoin(base, htmllib.unescape(href)))
        if not urlparse(url).path.lower().endswith(".pdf") or url in out:
            continue
        out[url] = FoundBook(url, _clean(text) or _filename(url)[:-4])
    return list(out.values())


def find_pdf_link(page: str, base: str) -> str | None:
    found = re.findall(r"""["']([^"'<>]+?\.pdf)(?:\?[^"'<>]*)?["']""", page, re.I)
    if not found:
        return None
    best = next((f for f in found if re.search(r"book|kitab|dersl|dərsl|upload", f, re.I)), found[0])
    return normalize_url(urljoin(base, htmllib.unescape(best)))


def page_title(page: str) -> str:
    for tag in ("h1", "title"):
        m = re.search(rf"<{tag}\b[^>]*>(.*?)</{tag}>", page, re.S | re.I)
        if m and _clean(m.group(1)):
            return _clean(m.group(1))[:500]
    return ""


# ---------- şəbəkə ----------

async def _check_public(url: str) -> None:
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise SourceError("Link http:// və ya https:// ilə başlamalıdır")
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80))
    except OSError as exc:
        raise SourceError("Sayt tapılmadı") from exc
    if any(not ipaddress.ip_address(i[4][0]).is_global for i in infos):
        raise SourceError("Daxili ünvanlara icazə verilmir")


async def fetch(url: str, max_bytes: int) -> tuple[bytes, str]:
    """GET; hər yönləndirmədə ünvan yoxlanır. (məzmun, son URL) qaytarır."""
    url = normalize_url(url)
    async with httpx.AsyncClient(timeout=FETCH_TIMEOUT, headers={"User-Agent": USER_AGENT}) as client:
        for _ in range(6):
            await _check_public(url)
            async with client.stream("GET", url) as r:
                if r.is_redirect and r.headers.get("location"):
                    url = normalize_url(urljoin(url, r.headers["location"]))
                    continue
                if r.status_code >= 400:
                    raise SourceError(f"Sayt {r.status_code} cavabı qaytardı")
                if int(r.headers.get("content-length") or 0) > max_bytes:
                    raise SourceError(f"Fayl {max_bytes // 1048576} MB-dan böyükdür")
                buf = bytearray()
                async for chunk in r.aiter_bytes():
                    buf += chunk
                    if len(buf) > max_bytes:
                        raise SourceError(f"Fayl {max_bytes // 1048576} MB-dan böyükdür")
                return bytes(buf), url
    raise SourceError("Çox sayda yönləndirmə")


async def scan_source(url: str) -> tuple[str, str, list[FoundBook]]:
    """(növ, ad təklifi, tapılan kitablar)."""
    url = normalize_url(url)
    host = urlparse(url).hostname or ""
    if urlparse(url).path.lower().endswith(".pdf"):
        await _check_public(url)
        return "pdf", host, [FoundBook(url, _filename(url)[:-4])]
    raw, final = await fetch(url, MAX_PAGE_BYTES)
    if raw[:5] == b"%PDF-":
        return "pdf", host, [FoundBook(final, _filename(final)[:-4])]
    page = raw.decode("utf-8", "ignore")
    books = parse_trims_listing(page, final) if host.endswith("trims.edu.az") else []
    kind = "trims" if books else "page"
    if not books:
        books = parse_pdf_links(page, final)
    if not books and find_pdf_link(page, final):
        books = [FoundBook(final, page_title(page) or host)]
    if not books:
        raise SourceError("Bu səhifədə PDF kitab tapılmadı")
    return kind, page_title(page) or host, books[:MAX_ITEMS]


async def download_book(url: str) -> tuple[bytes, str]:
    """Kitab linki birbaşa PDF və ya PDF linki olan səhifə ola bilər."""
    data, final = await fetch(url, MAX_BOOK_BYTES)
    if data[:5] != b"%PDF-":
        link = find_pdf_link(data[:MAX_PAGE_BYTES].decode("utf-8", "ignore"), final)
        if not link:
            raise SourceError("Səhifədə PDF linki tapılmadı")
        data, final = await fetch(link, MAX_BOOK_BYTES)
        if data[:5] != b"%PDF-":
            raise SourceError("Link PDF fayl qaytarmadı")
    return data, _filename(final)
