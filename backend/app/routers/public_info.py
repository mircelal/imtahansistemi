"""İctimai demo giriş məlumatları (Play Store / veb sınaq)."""

from __future__ import annotations

from fastapi import APIRouter

from app.schemas.demo_student import DemoLoginOut
from app.services.demo_student import get_demo_login_info

router = APIRouter(prefix="/api/public", tags=["public"])


@router.get("/demo-login", response_model=DemoLoginOut)
async def public_demo_login():
    info = get_demo_login_info()
    return DemoLoginOut(
        fin_code=info.fin_code,
        password=info.password,
        full_name=info.full_name,
        note=info.note,
    )
