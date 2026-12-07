from __future__ import annotations

import re
import secrets
from datetime import datetime, timezone

from sqlalchemy import asc, delete, desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import GiftCode, Product, ProductPriceTier, User, utcnow
from app.services.user_service import adjust_user_points, adjust_wallet_balance

# Unambiguous uppercase alphanumeric alphabet (omits O/0 and I/1 for clean human entry)
_GIFT_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class GiftCodeError(ValueError):
    pass


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


# ---------------------------------------------------------------------------
# Wholesale / Bulk Tier Pricing
# ---------------------------------------------------------------------------


async def set_product_price_tiers(
    session: AsyncSession,
    product_id: int,
    tiers: list[tuple[int, int]],
) -> list[ProductPriceTier]:
    """
    Replace all bulk price tiers for `product_id`.
    Validates `min_qty >= 2` and `unit_price >= 0`, deduplicates by `min_qty`
    (last entry wins), and persists tiers ordered by `min_qty ASC`.
    Passing an empty list clears all tiers for the product.
    """
    product = await session.get(Product, product_id)
    if product is None:
        raise ValueError("Không tìm thấy sản phẩm")

    dedup: dict[int, int] = {}
    for raw_qty, raw_price in tiers:
        if isinstance(raw_qty, bool) or isinstance(raw_price, bool):
            raise ValueError("Dữ liệu bậc giá sỉ không hợp lệ")
        mq = int(raw_qty)
        up = int(raw_price)
        if mq < 2:
            raise ValueError("Số lượng tối thiểu của bậc giá sỉ phải từ 2 trở lên")
        if up < 0:
            raise ValueError("Đơn giá sỉ phải lớn hơn hoặc bằng 0")
        dedup[mq] = up

    await session.execute(
        delete(ProductPriceTier).where(ProductPriceTier.product_id == product_id)
    )
    await session.flush()

    now = utcnow()
    created: list[ProductPriceTier] = []
    for mq in sorted(dedup.keys()):
        tier = ProductPriceTier(
            product_id=product_id,
            min_qty=mq,
            unit_price=dedup[mq],
            created_at=now,
        )
        session.add(tier)
        created.append(tier)

    await session.flush()
    return created


async def list_product_price_tiers(
    session: AsyncSession,
    product_id: int,
) -> list[ProductPriceTier]:
    rows = (
        await session.execute(
            select(ProductPriceTier)
            .where(ProductPriceTier.product_id == product_id)
            .order_by(asc(ProductPriceTier.min_qty))
        )
    ).scalars().all()
    return list(rows)


async def resolve_unit_price(
    session: AsyncSession,
    product: Product,
    quantity: int,
) -> tuple[int, ProductPriceTier | None]:
    """
    Resolve effective unit price for `product` at `quantity`.
    Selects the highest `min_qty <= quantity` tier; if a tier matches and is cheaper
    than `product.price`, applies it and returns `(tier.unit_price, tier)`.
    Otherwise returns `(product.price, None)`.
    """
    base_price = int(product.price)
    qty = int(quantity)
    if qty < 2:
        return base_price, None

    matched_tier = (
        await session.execute(
            select(ProductPriceTier)
            .where(
                ProductPriceTier.product_id == product.id,
                ProductPriceTier.min_qty <= qty,
            )
            .order_by(desc(ProductPriceTier.min_qty))
            .limit(1)
        )
    ).scalar_one_or_none()

    if matched_tier is not None and int(matched_tier.unit_price) < base_price:
        return int(matched_tier.unit_price), matched_tier
    return base_price, None


async def get_products_tiers_map(
    session: AsyncSession,
    product_ids: list[int],
) -> dict[int, list[ProductPriceTier]]:
    if not product_ids:
        return {}
    unique_ids = list({int(pid) for pid in product_ids})
    result: dict[int, list[ProductPriceTier]] = {pid: [] for pid in unique_ids}

    rows = (
        await session.execute(
            select(ProductPriceTier)
            .where(ProductPriceTier.product_id.in_(unique_ids))
            .order_by(asc(ProductPriceTier.product_id), asc(ProductPriceTier.min_qty))
        )
    ).scalars().all()

    for tier in rows:
        result[int(tier.product_id)].append(tier)
    return result


# ---------------------------------------------------------------------------
# Prepaid Gift Codes
# ---------------------------------------------------------------------------


def _normalize_gift_prefix(prefix: str) -> str:
    cleaned = re.sub(r"[^A-Z0-9]", "", (prefix or "").strip().upper())
    if not cleaned:
        return "GIFT"
    return cleaned[:20]


def _generate_random_gift_code(prefix: str) -> str:
    part1 = "".join(secrets.choice(_GIFT_ALPHABET) for _ in range(4))
    part2 = "".join(secrets.choice(_GIFT_ALPHABET) for _ in range(4))
    return f"{prefix}-{part1}-{part2}"


async def create_gift_codes_batch(
    session: AsyncSession,
    *,
    count: int,
    reward_type: str,
    reward_value: int,
    prefix: str = "GIFT",
    note: str = "",
    expires_at: datetime | None = None,
) -> list[GiftCode]:
    """
    Generate `1..100` cryptographically random uppercase gift codes (`PREFIX-XXXX-XXXX`).
    `reward_type` must be `"balance"` (VND) or `"points"`; `reward_value > 0`.
    """
    if isinstance(count, bool) or not isinstance(count, int) or count < 1 or count > 100:
        raise GiftCodeError("Số lượng mã quà tặng phải từ 1 đến 100")

    clean_type = (reward_type or "").strip().lower()
    if clean_type not in ("balance", "points"):
        raise GiftCodeError("Loại phần thưởng phải là 'balance' hoặc 'points'")

    if isinstance(reward_value, bool) or not isinstance(reward_value, int) or reward_value <= 0:
        raise GiftCodeError("Giá trị phần thưởng phải lớn hơn 0")

    clean_prefix = _normalize_gift_prefix(prefix)
    clean_note = (note or "").strip()[:200]
    exp_utc = _as_utc(expires_at)
    now = utcnow()

    codes: list[str] = []
    seen: set[str] = set()
    attempts = 0
    max_attempts = count * 20

    while len(codes) < count and attempts < max_attempts:
        need = count - len(codes)
        candidates: list[str] = []
        while len(candidates) < need and attempts < max_attempts:
            attempts += 1
            cand = _generate_random_gift_code(clean_prefix)
            if cand not in seen:
                seen.add(cand)
                candidates.append(cand)

        if not candidates:
            break

        existing = set(
            (
                await session.execute(
                    select(GiftCode.code).where(GiftCode.code.in_(candidates))
                )
            )
            .scalars()
            .all()
        )
        for cand in candidates:
            if cand not in existing:
                codes.append(cand)

    if len(codes) < count:
        raise GiftCodeError("Không thể tạo đủ mã quà tặng duy nhất, vui lòng thử lại")

    created: list[GiftCode] = [
        GiftCode(
            code=code_str,
            reward_type=clean_type,
            reward_value=int(reward_value),
            note=clean_note,
            redeemed_by=None,
            redeemed_at=None,
            expires_at=exp_utc,
            is_active=True,
            created_at=now,
        )
        for code_str in codes
    ]
    session.add_all(created)
    await session.flush()
    return created


async def redeem_gift_code(
    session: AsyncSession,
    *,
    user_id: int,
    code: str,
) -> tuple[GiftCode, User]:
    """
    Atomically redeem a prepaid gift code once and credit the user's wallet or reward points.
    Guards against double-redemption via conditional `UPDATE ... WHERE redeemed_by IS NULL AND is_active = 1`.
    """
    clean_code = (code or "").strip().upper()
    if not clean_code:
        raise GiftCodeError("Vui lòng nhập mã quà tặng hợp lệ")

    user = await session.get(User, user_id)
    if user is None:
        raise GiftCodeError("Không tìm thấy người dùng")

    gc = (
        await session.execute(select(GiftCode).where(GiftCode.code == clean_code))
    ).scalar_one_or_none()
    if gc is None:
        raise GiftCodeError("Mã quà tặng không tồn tại")

    if not gc.is_active:
        raise GiftCodeError("Mã quà tặng đã bị vô hiệu hóa")

    if gc.redeemed_by is not None:
        raise GiftCodeError("Mã quà tặng này đã được sử dụng")

    now = utcnow()
    exp = _as_utc(gc.expires_at)
    if exp is not None and exp < now:
        raise GiftCodeError("Mã quà tặng đã hết hạn")

    # Atomic single-redeem claim
    res = await session.execute(
        update(GiftCode)
        .where(
            GiftCode.id == gc.id,
            GiftCode.redeemed_by.is_(None),
            GiftCode.is_active.is_(True),
        )
        .values(redeemed_by=user_id, redeemed_at=now)
    )
    if res.rowcount != 1:
        raise GiftCodeError("Mã quà tặng đã được sử dụng hoặc không còn hiệu lực")

    note_suffix = f" ({gc.note})" if gc.note else ""
    if gc.reward_type == "balance":
        user, _ = await adjust_wallet_balance(
            session,
            user_id=user_id,
            delta=int(gc.reward_value),
            tx_type="gift_code",
            description=f"Đổi mã quà tặng {gc.code}{note_suffix}",
            reference_code=gc.code,
            allow_negative=True,
        )
    elif gc.reward_type == "points":
        user, _ = await adjust_user_points(
            session,
            user_id=user_id,
            delta=int(gc.reward_value),
            tx_type="gift_code",
            description=f"Đổi mã quà tặng {gc.code} (+{int(gc.reward_value):,} điểm){note_suffix}",
            reference_code=gc.code,
            allow_negative=True,
        )
    else:
        raise GiftCodeError(f"Loại phần thưởng không hợp lệ: {gc.reward_type}")

    await session.refresh(gc)
    return gc, user


async def list_gift_codes(
    session: AsyncSession,
    *,
    status: str = "all",
    limit: int = 80,
) -> list[GiftCode]:
    safe_limit = max(1, int(limit))
    clean_status = (status or "all").strip().lower()

    stmt = select(GiftCode).options(selectinload(GiftCode.redeemed_user))
    if clean_status == "unused":
        stmt = stmt.where(GiftCode.redeemed_by.is_(None), GiftCode.is_active.is_(True))
    elif clean_status == "redeemed":
        stmt = stmt.where(GiftCode.redeemed_by.is_not(None))
    elif clean_status == "disabled":
        stmt = stmt.where(GiftCode.redeemed_by.is_(None), GiftCode.is_active.is_(False))

    rows = (
        await session.execute(stmt.order_by(desc(GiftCode.id)).limit(safe_limit))
    ).scalars().all()
    return list(rows)


async def disable_gift_code(session: AsyncSession, gift_code_id: int) -> bool:
    gc = await session.get(GiftCode, gift_code_id)
    if gc is None:
        return False
    gc.is_active = False
    await session.flush()
    return True
