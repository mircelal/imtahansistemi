"""Universal kartları nəşr et (idempotent). İstifadə: python scripts/seed_universal_stocks.py"""
import asyncio

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models.entities import User, UserRole
from app.services.universal_stock_catalog import ensure_universal_stocks


async def main() -> None:
    async with AsyncSessionLocal() as db:
        admin = await db.scalar(select(User).where(User.role == UserRole.ADMIN).order_by(User.id))
        rows = await ensure_universal_stocks(db, admin)
        print("created:", [(r.id, r.name, r.max_question_count) for r in rows])


if __name__ == "__main__":
    asyncio.run(main())
