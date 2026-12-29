import asyncio

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from starlette.requests import Request

from app.database import Base
from app.models.entities import User
from app.routers import auth
from app.schemas.auth import StudentRegisterRequest
from app.security import verify_password


def test_register_without_password_uses_work_number():
    pytest.importorskip("aiosqlite")
    req = Request({"type": "http", "headers": [], "client": ("127.0.0.1", 1), "method": "POST", "path": "/"})

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            async with async_sessionmaker(engine, expire_on_commit=False, autoflush=False)() as db:
                register = auth.register_student.__wrapped__
                out = await register(req, StudentRegisterRequest(fin_code="AB12CDE", full_name="A B"), db=db)
                user = await db.scalar(select(User).where(User.fin_code == "AB12CDE"))
                assert len(out.student_number) == 7 and out.access_token
                assert verify_password(out.student_number, user.password_hash)

                await register(req, StudentRegisterRequest(fin_code="AB12CDF", full_name="C D", password="secret1"), db=db)
                old = await db.scalar(select(User).where(User.fin_code == "AB12CDF"))
                assert verify_password("secret1", old.password_hash)

                from app.routers.student_portal import my_student_profile

                assert (await my_student_profile(user=user, db=db)).account.password_is_work_number
                assert not (await my_student_profile(user=old, db=db)).account.password_is_work_number
        finally:
            await engine.dispose()

    asyncio.run(run())
