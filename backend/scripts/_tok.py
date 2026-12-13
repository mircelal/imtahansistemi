import asyncio
from sqlalchemy import select
from app.database import AsyncSessionLocal
from app.models.entities import User
from app.security import create_access_token

async def main():
    async with AsyncSessionLocal() as db:
        u = (await db.execute(select(User).limit(1))).scalar_one()
        print(create_access_token(str(u.id)))

asyncio.run(main())
