from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import Setting, utcnow


def get_default_settings_map() -> dict[str, str]:
    cfg = get_settings()
    return {
        "shop_name": cfg.shop_name,
        "welcome_message": (
            "Chào mừng bạn đến với <b>{shop_name}</b>!\n"
            "• Giao sản phẩm số tự động 24/7 trong 1 giây\n"
            "• Nhận xử lý dịch vụ / đơn đặt theo yêu cầu\n"
            "• Nạp ví VietQR tự động, hỗ trợ bảo hành nhanh"
        ),
        "support_username": cfg.support_username.lstrip("@"),
        "bank_id": cfg.bank_id.upper(),
        "bank_account_no": cfg.bank_account_no,
        "bank_account_name": cfg.bank_account_name,
        "payment_prefix": cfg.payment_prefix.upper(),
        "min_deposit_amount": str(cfg.min_deposit_amount),
        "referral_percent": str(cfg.referral_percent),
        "referral_signup_points": "1",
        "referral_order_vnd_per_point": "10000",
        "point_to_vnd_rate": "1000",
        "min_redeem_points": "10",
        "maintenance_mode": "0",
        "force_sub_channel": "",
        "announcement_banner": "",
    }


async def get_all_settings(session: AsyncSession) -> dict[str, str]:
    defaults = get_default_settings_map()
    rows = (await session.execute(select(Setting))).scalars().all()
    for row in rows:
        defaults[row.key] = row.value
    return defaults


async def get_setting(session: AsyncSession, key: str, default: str | None = None) -> str:
    row = await session.get(Setting, key)
    if row is not None:
        return row.value
    defaults = get_default_settings_map()
    if key in defaults:
        return defaults[key]
    return default or ""


async def set_setting(session: AsyncSession, key: str, value: str) -> None:
    row = await session.get(Setting, key)
    if row is None:
        session.add(Setting(key=key, value=str(value), updated_at=utcnow()))
    else:
        row.value = str(value)
        row.updated_at = utcnow()
    await session.flush()


async def update_settings_bulk(session: AsyncSession, updates: dict[str, str]) -> dict[str, str]:
    allowed_keys = set(get_default_settings_map().keys())
    for key, val in updates.items():
        if key in allowed_keys:
            cleaned = str(val).strip()
            if key in ("bank_id", "payment_prefix"):
                cleaned = cleaned.upper()
            elif key == "support_username":
                cleaned = cleaned.lstrip("@")
            await set_setting(session, key, cleaned)
    await session.commit()
    return await get_all_settings(session)


async def is_maintenance_enabled(session: AsyncSession) -> bool:
    val = await get_setting(session, "maintenance_mode", "0")
    return val.lower() in ("1", "true", "yes", "on")
