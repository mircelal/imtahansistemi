import asyncio

from app.services.exam_delete import delete_block_reason


class _Db:
    def __init__(self, *counts):
        self._counts = list(counts)

    async def scalar(self, _stmt):
        return self._counts.pop(0)


def test_reason_lists_sale_records():
    msg = asyncio.run(delete_block_reason(_Db(3, 2), [1], "x"))
    assert msg == "Silinmədi: 3 şagird müraciəti/alışı var, 2 kursda satışa çıxarılıb. Satış qeydləri qorunur."


def test_reason_falls_back_without_sale_records():
    assert asyncio.run(delete_block_reason(_Db(0, 0), [1], "x")) == "x"
