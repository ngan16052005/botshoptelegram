from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Coupon, CouponUsage, utcnow


class CouponError(ValueError):
    pass


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


async def create_coupon(
    session: AsyncSession,
    *,
    code: str,
    discount_type: str,
    discount_value: int,
    max_discount: int | None = None,
    min_order_amount: int = 0,
    max_uses: int | None = None,
    per_user_limit: int = 1,
    expires_at: datetime | None = None,
    is_active: bool = True,
) -> Coupon:
    clean_code = code.strip().upper().replace(" ", "")
    if not clean_code or len(clean_code) > 40:
        raise CouponError("Mã giảm giá không hợp lệ (1-40 ký tự)")
    if discount_type not in ("percent", "fixed"):
        raise CouponError("Loại giảm giá phải là 'percent' hoặc 'fixed'")
    if discount_value <= 0:
        raise CouponError("Giá trị giảm phải lớn hơn 0")
    if discount_type == "percent" and discount_value > 100:
        raise CouponError("Phần trăm giảm không được vượt quá 100%")

    exists = (
        await session.execute(select(Coupon.id).where(Coupon.code == clean_code))
    ).scalar_one_or_none()
    if exists is not None:
        raise CouponError(f"Mã giảm giá '{clean_code}' đã tồn tại")

    coupon = Coupon(
        code=clean_code,
        discount_type=discount_type,
        discount_value=int(discount_value),
        max_discount=int(max_discount) if max_discount else None,
        min_order_amount=max(0, int(min_order_amount)),
        max_uses=int(max_uses) if max_uses else None,
        per_user_limit=max(1, int(per_user_limit)),
        expires_at=_as_utc(expires_at),
        is_active=is_active,
        created_at=utcnow(),
    )
    session.add(coupon)
    await session.flush()
    return coupon


async def validate_and_calculate_coupon(
    session: AsyncSession,
    code: str,
    user_id: int,
    subtotal: int,
) -> tuple[Coupon, int]:
    clean_code = code.strip().upper()
    coupon = (
        await session.execute(select(Coupon).where(Coupon.code == clean_code))
    ).scalar_one_or_none()
    if coupon is None or not coupon.is_active:
        raise CouponError("Mã giảm giá không tồn tại hoặc đã bị tắt")

    now = utcnow()
    exp = _as_utc(coupon.expires_at)
    if exp is not None and exp < now:
        raise CouponError("Mã giảm giá đã hết hạn")

    if coupon.max_uses is not None and coupon.used_count >= coupon.max_uses:
        raise CouponError("Mã giảm giá đã hết lượt sử dụng")

    if subtotal < coupon.min_order_amount:
        raise CouponError(
            f"Đơn hàng tối thiểu {coupon.min_order_amount:,}đ mới áp dụng được mã này"
        )

    user_uses = int(
        (
            await session.execute(
                select(func.count(CouponUsage.id)).where(
                    CouponUsage.coupon_id == coupon.id,
                    CouponUsage.user_id == user_id,
                )
            )
        ).scalar()
        or 0
    )
    if user_uses >= coupon.per_user_limit:
        raise CouponError("Bạn đã dùng hết lượt cho mã giảm giá này")

    if coupon.discount_type == "percent":
        discount = (subtotal * int(coupon.discount_value)) // 100
        if coupon.max_discount is not None:
            discount = min(discount, int(coupon.max_discount))
    else:
        discount = int(coupon.discount_value)

    discount = max(0, min(discount, subtotal))
    return coupon, discount


async def list_coupons(session: AsyncSession) -> list[Coupon]:
    rows = (
        await session.execute(select(Coupon).order_by(desc(Coupon.id)))
    ).scalars().all()
    return list(rows)


async def toggle_coupon(session: AsyncSession, coupon_id: int) -> Coupon:
    coupon = await session.get(Coupon, coupon_id)
    if coupon is None:
        raise CouponError("Không tìm thấy mã giảm giá")
    coupon.is_active = not coupon.is_active
    await session.flush()
    return coupon


async def delete_coupon(session: AsyncSession, coupon_id: int) -> bool:
    coupon = await session.get(Coupon, coupon_id)
    if coupon is None:
        return False
    await session.delete(coupon)
    await session.flush()
    return True
