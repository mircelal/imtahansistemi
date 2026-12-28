import asyncio

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.entities import AiBrainBook, AiBrainBookTopic, AiBrainSet, AiBrainSetItem, Base, SystemBrainMessage, User, UserRole
from app.services.brain_set_command import SetQuery, answer_pending, ordinal, parse_set_command, try_set_command
from app.services.system_brain import pack_message_content


def test_parse_set_command_asks_back_when_unclear():
    assert parse_set_command("4 sinif 5 sualın çətinlik dərəcəsi nədir").ambiguous
    assert parse_set_command("4 sinif 1 sual hansı kitabdandır").ambiguous
    assert not parse_set_command("4 sinif 5 ədəd sualın izahı").ambiguous
    assert parse_set_command("4 sinif 5-ci sualın izahı").numbers == [5]
    assert [ordinal(n) for n in (3, 6, 10, 40, 100)] == ["3-cü", "6-cı", "10-cu", "40-cı", "100-cü"]


def test_answer_pending():
    q = parse_set_command("4 sinif 3 sualin izahin ver")
    q = answer_pending(q, "sərbəst 1 imtahanı")
    assert q.fmt == "serbest_1" and q.ambiguous
    assert answer_pending(SetQuery(**{**q.__dict__}), "3-cü sual").numbers == [3]
    assert not answer_pending(SetQuery(**{**q.__dict__}), "3 ədəd sual").ambiguous
    assert answer_pending(SetQuery(**{**q.__dict__}), "maliyyəni aç") is None
    assert answer_pending(SetQuery(**{**q.__dict__}), "5 sinif 3 sual") is None


def test_parse_set_command():
    assert parse_set_command("4 sinif 1 sual göstər") == SetQuery(4, 1)
    assert parse_set_command("3-cü sinif riyaziyyat 15 sual") == SetQuery(3, 15, "riyaziyyat")
    assert parse_set_command("11 sinif Azərbaycan dili 5 ədəd sual") == SetQuery(11, 5, "ana_dili")
    assert parse_set_command("9-cu sinif şagirdləri göstər") is None
    assert parse_set_command("Sərbəst-1 4-cü sinif Azərbaycan bölməsi Azərbaycan dili 1-ci sual izahı") == SetQuery(
        4, 1, "ana_dili", "az", "serbest_1", [1]
    )
    assert parse_set_command("4 sinif rus bölməsi riyaziyyat 3–5 suallar").numbers == [3, 4, 5]
    assert parse_set_command("4 sinif rus bölməsi riyaziyyat 3–5 suallar").sector == "ru"
    assert parse_set_command("9 sinif buraxılış sual №7").numbers == [7]
    assert parse_set_command("9 sinif buraxılış sual №7").fmt == "buraxilis_9"
    assert parse_set_command("4 sinif 12 nömrəli sual").numbers == [12]


def _item(set_id: int, n: int, subject: str, status: str, **kw) -> AiBrainSetItem:
    return AiBrainSetItem(set_id=set_id, number=n, section="f1", subject=subject, qtype="mcq", target="easy", stem=f"Sual {n}", status=status, **kw)


def test_try_set_command_picks_ready_items():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            await check(engine)
        finally:
            await engine.dispose()

    async def check(engine):
        tables = [AiBrainBook, AiBrainBookTopic, AiBrainSet, AiBrainSetItem, SystemBrainMessage]
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all, tables=[t.__table__ for t in tables])
        async with async_sessionmaker(engine)() as db:
            db.add(AiBrainBook(id=1, title="Riyaziyyat 4", sector="ru", subject="riyaziyyat", grade_level=4, source="upload", byte_size=0, page_count=1, pages_done=1, status="ready",
                status_message="1 səhifə: 1 mətn · xərc 0.08 $", topics_status="ready", topics_message="25 mövzu · mündəricatdan",
                analysis_message="Çətinlik 44/100", difficulty=44.0))
            await db.flush()
            db.add_all([
                AiBrainBookTopic(id=1, book_id=1, order_no=2, section="Fərd və toplum", title="Özünə inan", start_page=15, end_page=20, difficulty=43.0),
                AiBrainBookTopic(id=2, book_id=1, order_no=1, section="Fərd və toplum", title="Giriş", start_page=7, end_page=8, difficulty=56.0),
                AiBrainBookTopic(id=3, book_id=1, order_no=3, section="Qarabağ", title="Ümumiləşdirici təkrar", start_page=58, difficulty=67.0),
            ])
            await db.flush()
            db.add_all([
                AiBrainSet(id=1, title="Köhnə", format="serbest_1", sector="az", grade_level=4),
                AiBrainSet(id=2, title="Yeni", format="serbest_1", sector="az", grade_level=4),
                AiBrainSet(id=3, title="Rus", format="serbest_1", sector="ru", grade_level=4),
                AiBrainSet(id=4, title="İkinci", format="serbest_2", sector="az", grade_level=4),
            ])
            db.add_all([
                _item(1, 1, "riyaziyyat", "approved"), _item(1, 2, "riyaziyyat", "error"),
                _item(1, 3, "tebiet", "draft", explanation="Düzgün yazılışı «hökm»dir.", origin="bank", difficulty=8.0, bloom=1, steps=2, options={"correct_key": "B"}),
                _item(2, 1, "ana_dili", "draft"), _item(2, 2, "ana_dili", "flagged"),
                _item(3, 1, "riyaziyyat", "draft", topic_id=1, topic_title="Özünə inan", source_page=20, explanation="İzah mətni"),
                _item(4, 1, "tebiet", "draft"),
            ])
            await db.commit()
            admin = User(id=1, role=UserRole.ADMIN)
            manager = User(id=2, role=UserRole.MANAGER)
            ids = lambda r: next(c for c in r.cards if c["kind"] == "ai_items")["to"].split("=")[-1].split(",")  # noqa: E731

            async def say(user: User, text: str):
                res = await try_set_command(db, user, text)
                if res is not None:
                    db.add(SystemBrainMessage(user_id=user.id, role="local_user", content=text))
                    db.add(SystemBrainMessage(user_id=user.id, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                return res

            res = await say(admin, "4 sinif riyaziyyat az bölməsi 3 sual")
            assert ids(res) == ["1"]
            res = await say(admin, "Sərbəst-1 4 sinif az bölməsi 1-2 suallar")
            assert ids(res) == ["4", "5"] and "Yeni" in res.answer
            res = await say(admin, "Sərbəst-1 4 sinif Azərbaycan bölməsi 2-ci sual")
            assert ids(res) == ["5"] and "Yeni" in res.answer
            res = await say(admin, "7 sinif 1 sual")
            assert res.cards[0]["kind"] == "menu"

            # Dialoq: imtahan növü → sayı/nömrə → cavab.
            res = await say(manager, "4 sinif 3 sualin izahin ver")
            assert res.answer.startswith("Hansı imtahan növündə?")
            assert [c["title"] for c in res.cards if c["kind"] == "reply"] == ["Sərbəst-1", "Sərbəst-2"]
            res = await say(manager, "sərbəst 1 imtahanı")
            assert "3-cü (nömrəli)" in res.answer
            res = await say(manager, "3-cü sual")
            assert ids(res) == ["3"]
            text = res.answer
            assert text.index("İzah: Düzgün yazılışı «hökm»dir.") < text.index("Sual haqqında: cavab B · Qapalı · Bankdan · hədəf: asan · 8 · asan · Bloom 1 · 2 addım")

            res = await say(manager, "4 sinif riyaziyyat rus bölməsi 1-ci sual")
            text = res.answer
            assert ids(res) == ["6"] and "xərc" not in text
            order = ["İzah: İzah mətni", "Mövzu: Özünə inan — «Riyaziyyat 4» kitabı, səhifə 20", "Kitabın analizi:", "«Riyaziyyat 4»\nRus bölməsi", "Mövzunun çətinliyi: 43 · orta · s. 15–20 (6 səhifə)"]
            assert [text.index(x) for x in order] == sorted(text.index(x) for x in order)

            res = await say(admin, "4 sinif riyaziyyat mövzuları")
            assert "FƏRD VƏ TOPLUM\n  Giriş — s. 7–8 (2 səhifə) · çətinlik 56 · orta\n  Özünə inan" in res.answer
            assert "QARABAĞ\n  Ümumiləşdirici təkrar — s. 58 (1 səhifə) · çətinlik 67 · çətin" in res.answer
            res = await say(admin, "4 sinif riyaziyyat Özünə inan mövzusu")
            assert "Özünə inan — s. 15–20" in res.answer and "Giriş" not in res.answer
            res = await say(manager, "4 sinif rus bölməsi riyaziyyat dərsliyi")
            assert "«Riyaziyyat 4»" in res.answer and "Rus bölməsi · Riyaziyyat · 4-cü sinif · 1 səhifə" in res.answer
            assert "Mövzular: 25 mövzu" in res.answer and "xərc" not in res.answer
            res = await say(admin, "4 sinif kitablar")
            assert "xərc 0.08 $" in res.answer and "Çətinlik: Çətinlik 44/100 · orta" in res.answer
            assert await try_set_command(db, User(id=3, role=UserRole.TEACHER), "4 sinif 1 sual") is None

    asyncio.run(run())
