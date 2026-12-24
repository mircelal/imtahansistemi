import asyncio

import pytest

from app.services.ai_brain_sources import (
    SourceError,
    _check_public,
    find_pdf_link,
    guess_meta,
    item_ref,
    parse_pdf_links,
    parse_trims_listing,
)


@pytest.mark.parametrize(
    "title,expected",
    [
        ('"Riyaziyyat" fənni üzrə 5-ci sinif üçün dərslik. (1-ci hissə)', ("az", "riyaziyyat", 5, 1)),
        ('"Azərbaycan dili" - tədris dili fənni üzrə 7-ci sinif üçün (2-ci hissə) dərslik', ("az", "ana_dili", 7, 2)),
        ('"İngilis dili" (Happy Campers) - əsas xarici dil fənni üzrə 2-ci sinif üçün dərslik', ("az", "ingilis", 2, None)),
        ('"Ingilis dili" (Happy Campers) - əsas xarici dil fənni üzrə 4-cü sinif üçün dərslik', ("az", "ingilis", 4, None)),
        ('"English" (İngilis dili - əsas xarici dil) fənni üzrə 8-ci sinif üçün dərslik', ("az", "ingilis", 8, None)),
        ('"Математика" - Riyaziyyat fənni üzrə 6-cı sinif üçün dərslik', ("ru", "riyaziyyat", 6, None)),
        ('"Русский язык" fənni üzrə 3-cü sinif üçün dərslik', ("ru", "ana_dili", 3, None)),
        ("Математика 5 класс, часть 2", ("ru", "riyaziyyat", 5, 2)),
        ('"Təbiət" fənni üzrə 6-cı sinif üçün dərslik', ("az", "tebiet", 6, None)),
        ('"Fizika" fənni üzrə 9-cu sinif üçün dərslik (1-ci hissə)', ("az", "fizika", 9, 1)),
        ('"Математика" - fənni üzrə 1-ci sinif üçün dərslik (intellekt məhdudiyyəti olanlar üçün). 1-ci hissə', ("ru", "riyaziyyat", 1, 1)),
        ('"ინფორმატიკა" - İnformatika fənni üzrə 4-cü sinif üçün dərslik', (None, "informatika", 4, None)),
        ('"Həyat bilgisi" fənni üzrə 4-cü sinif üçün dərslik', ("az", "hayat_bilgisi", 4, None)),
        ('"İnformatika" fənni üzrə 4-cü sinif üçün dərslik', ("az", "informatika", 4, None)),
        ('"Русский язык" (Rus dili - əsas xarici dil) fənni üzrə 4-cü sinif üçün dərslik', ("az", "rus_dili", 4, None)),
        ('"Русский язык" (Rus dili - tədris dili) fənni üzrə 4-cü sinif üçün dərslik', ("ru", "ana_dili", 4, None)),
        ('Dövlət dili "Azərbaycan dili" fənni üzrə 4-cü sinif üçün dərslik', ("ru", "dovlet_dili", 4, None)),
        ('"Alman dili" - əsas xarici dil fənni üzrə 4-cü sinif üçün dərslik', ("az", "alman", 4, None)),
        ('"Talış dili" fənni üzrə 4-cü sinif üçün dərslik', ("az", "talis", 4, None)),
        ('"Çağırışaqədərki hazırlıq" fənni üzrə 10-cu sinif üçün dərslik', ("az", "cagiris", 10, None)),
    ],
)
def test_guess_meta(title, expected):
    m = guess_meta(title)
    assert (m["sector"], m["subject"], m["grade_level"], m["part"]) == expected


def test_parse_trims_listing():
    page = """
    <ul><li><a href="resource.php?id=1638"><img></a><h1>&quot;Riyaziyyat&quot; fənni üzrə 5-ci sinif</h1></li>
    <li><a href="/about">Haqqında</a></li></ul>"""
    books = parse_trims_listing(page, "https://trims.edu.az/site/search.php?search=ok")
    assert len(books) == 1
    assert books[0].url == "https://trims.edu.az/site/resource.php?id=1638"
    assert books[0].title == '"Riyaziyyat" fənni üzrə 5-ci sinif'


def test_parse_pdf_links_and_find():
    page = """<a href="files/Riyaziyyat 5.pdf">Riyaziyyat <b>5</b></a>
    <a href="files/Riyaziyyat 5.pdf">dublikat</a><a href="/x.html">yox</a><a href="https://cdn.az/a/b.PDF"></a>"""
    books = parse_pdf_links(page, "https://site.az/kitablar/")
    assert [b.url for b in books] == ["https://site.az/kitablar/files/Riyaziyyat%205.pdf", "https://cdn.az/a/b.PDF"]
    assert books[0].title == "Riyaziyyat 5" and books[1].title == "b.PDF"[:-4]
    res = """<a href='/rules.pdf'>Qaydalar</a> <iframe src="../noduploads/book/Dərslik.pdf"></iframe>"""
    assert find_pdf_link(res, "https://trims.edu.az/site/resource.php?id=1") == (
        "https://trims.edu.az/noduploads/book/D%C9%99rslik.pdf"
    )
    assert find_pdf_link("<p>yoxdur</p>", "https://a.az/") is None


def test_item_ref_stable():
    assert item_ref("https://a.az/Dərslik 1.pdf") == item_ref("https://a.az/D%C9%99rslik%201.pdf")
    assert len(item_ref("https://a.az/x.pdf")) == 40


@pytest.mark.parametrize("url", ["http://127.0.0.1/x.pdf", "http://localhost/a", "ftp://a.az/x.pdf", "http://10.0.0.5/"])
def test_private_hosts_blocked(url):
    with pytest.raises(SourceError):
        asyncio.run(_check_public(url))
