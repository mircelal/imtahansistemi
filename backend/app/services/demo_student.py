"""Platform demo şagird hesabı — Play Store / veb demo giriş."""

from __future__ import annotations

from dataclasses import dataclass


DEMO_FIN_CODE = "DEM0001"
DEMO_PASSWORD = "BilikDemo2026!"
DEMO_FULL_NAME = "Demo Şagird"


@dataclass(frozen=True)
class DemoLoginInfo:
    fin_code: str
    password: str
    full_name: str
    note: str


def get_demo_login_info() -> DemoLoginInfo:
    return DemoLoginInfo(
        fin_code=DEMO_FIN_CODE,
        password=DEMO_PASSWORD,
        full_name=DEMO_FULL_NAME,
        note=(
            "Yalnız sınaq üçündür. Mobil tətbiqdə və ya veb kabinetdə FIN ilə daxil ola bilərsiniz. "
            "Real şagird məlumatı saxlamayın."
        ),
    )
