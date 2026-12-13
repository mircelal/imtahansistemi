"""Esse AI (Sonnet) smoke: mətn tutuşdurma + limitsiz/limitli söz."""
from __future__ import annotations

import asyncio
import sys

from app.database import AsyncSessionLocal
from app.services.essay_ai_grading import compare_answers


async def main() -> int:
    async with AsyncSessionLocal() as db:
        ok = await compare_answers(
            db,
            model_answer="Fotosintez yaşıl bitkilərdə günəş enerjisi ilə qlükoza əmələ gətirmə prosesidir.",
            student_text="Fotosintez bitkilərin günəş işığı ilə qida (qlükoza) hazırlamasıdır.",
            rubric="Əsas ideya 1xal; qlükoza/günəş qeydi 1xal",
            max_points=2.0,
            max_words=40,
        )
        print("STATUS", ok.status)
        print("MATCH", ok.match, "CONF", round(ok.confidence, 3), "SCORE", ok.score_hint)
        print("REASON", (ok.reason or "")[:400])
        if ok.status in ("error",):
            return 2
        if ok.status == "skipped":
            return 3
        return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
