from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete, desc, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    Category,
    DailyCheckin,
    FavoriteProduct,
    Order,
    Product,
    ProductReview,
    RestockSubscription,
    User,
    utcnow,
)
from app.services.catalog_service import ProductWithStock, _stock_count_subquery
from app.services.user_service import adjust_user_points

VN_TZ = timezone(timedelta(hours=7))


def today_vn_date() -> date:
    """Return the current calendar date in Asia/Ho_Chi_Minh (UTC+7)."""
    return datetime.now(VN_TZ).date()


# ---------------------------------------------------------------------------
# VIP Loyalty Tiers (pure calculation from User.total_spent)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class VipTier:
    key: str  # "member" | "silver" | "gold" | "diamond"
    name_vi: str
    name_en: str
    emoji: str
    min_spent: int
    discount_percent: int
    next_tier_min_spent: int | None


VIP_TIERS: tuple[VipTier, ...] = (
    VipTier(
        key="member",
        name_vi="Thành viên",
        name_en="Member",
        emoji="🥉",
        min_spent=0,
        discount_percent=0,
        next_tier_min_spent=500_000,
    ),
    VipTier(
        key="silver",
        name_vi="Bạc",
        name_en="Silver",
        emoji="🥈",
        min_spent=500_000,
        discount_percent=2,
        next_tier_min_spent=2_000_000,
    ),
    VipTier(
        key="gold",
        name_vi="Vàng",
        name_en="Gold",
        emoji="🥇",
        min_spent=2_000_000,
        discount_percent=5,
        next_tier_min_spent=5_000_000,
    ),
    VipTier(
        key="diamond",
        name_vi="Kim cương",
        name_en="Diamond",
        emoji="💎",
        min_spent=5_000_000,
        discount_percent=8,
        next_tier_min_spent=None,
    ),
)


def get_user_vip_tier(total_spent: int) -> VipTier:
    spent = max(0, int(total_spent))
    for tier in reversed(VIP_TIERS):
        if spent >= tier.min_spent:
            return tier
    return VIP_TIERS[0]


# ---------------------------------------------------------------------------
# Verified Product Reviews
# ---------------------------------------------------------------------------


async def submit_product_review(
    session: AsyncSession,
    *,
    user_id: int,
    product_id: int,
    order_id: int,
    rating: int,
    comment: str = "",
) -> ProductReview:
    if isinstance(rating, bool) or not isinstance(rating, int) or rating < 1 or rating > 5:
        raise ValueError("Điểm đánh giá phải là số nguyên từ 1 đến 5 sao")

    order = (
        await session.execute(
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.id == order_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if order is None or order.user_id != user_id:
        raise ValueError("Không tìm thấy đơn hàng hợp lệ thuộc về bạn")
    if order.status != "completed":
        raise ValueError("Chỉ có thể đánh giá sản phẩm từ đơn hàng đã hoàn thành")
    if not any(item.product_id == product_id for item in order.items):
        raise ValueError("Sản phẩm không có trong đơn hàng này")

    product = await session.get(Product, product_id)
    if product is None:
        raise ValueError("Sản phẩm không còn tồn tại")

    clean_comment = (comment or "").strip()[:1000]
    now = utcnow()

    existing = (
        await session.execute(
            select(ProductReview).where(
                ProductReview.user_id == user_id,
                ProductReview.product_id == product_id,
                ProductReview.order_id == order_id,
            )
        )
    ).scalar_one_or_none()

    if existing is not None:
        existing.rating = rating
        existing.comment = clean_comment
        existing.updated_at = now
        await session.flush()
        return existing

    review = ProductReview(
        user_id=user_id,
        product_id=product_id,
        order_id=order_id,
        rating=rating,
        comment=clean_comment,
        created_at=now,
        updated_at=now,
    )
    try:
        async with session.begin_nested():
            session.add(review)
            await session.flush()
        return review
    except IntegrityError:
        existing = (
            await session.execute(
                select(ProductReview).where(
                    ProductReview.user_id == user_id,
                    ProductReview.product_id == product_id,
                    ProductReview.order_id == order_id,
                )
            )
        ).scalar_one()
        existing.rating = rating
        existing.comment = clean_comment
        existing.updated_at = utcnow()
        await session.flush()
        return existing


async def get_product_rating_summary(
    session: AsyncSession, product_id: int
) -> tuple[float, int]:
    row = (
        await session.execute(
            select(func.avg(ProductReview.rating), func.count(ProductReview.id)).where(
                ProductReview.product_id == product_id
            )
        )
    ).first()
    if row is None or not row[1] or row[0] is None:
        return (0.0, 0)
    return (round(float(row[0]), 1), int(row[1]))


async def get_products_rating_map(
    session: AsyncSession, product_ids: list[int]
) -> dict[int, tuple[float, int]]:
    if not product_ids:
        return {}
    unique_ids = list({int(pid) for pid in product_ids})
    result: dict[int, tuple[float, int]] = {pid: (0.0, 0) for pid in unique_ids}

    rows = (
        await session.execute(
            select(
                ProductReview.product_id,
                func.avg(ProductReview.rating),
                func.count(ProductReview.id),
            )
            .where(ProductReview.product_id.in_(unique_ids))
            .group_by(ProductReview.product_id)
        )
    ).all()
    for pid, avg_val, cnt in rows:
        if cnt and avg_val is not None:
            result[int(pid)] = (round(float(avg_val), 1), int(cnt))
    return result


async def list_product_reviews(
    session: AsyncSession, product_id: int, limit: int = 5
) -> list[ProductReview]:
    safe_limit = max(1, int(limit))
    rows = (
        await session.execute(
            select(ProductReview)
            .options(selectinload(ProductReview.user))
            .where(ProductReview.product_id == product_id)
            .order_by(desc(ProductReview.updated_at), desc(ProductReview.id))
            .limit(safe_limit)
        )
    ).scalars().all()
    return list(rows)


# ---------------------------------------------------------------------------
# Favorites (Wishlist)
# ---------------------------------------------------------------------------


async def toggle_favorite(
    session: AsyncSession, user_id: int, product_id: int
) -> bool:
    """Toggle a product in a user's favorites. Returns True if added, False if removed."""
    del_res = await session.execute(
        delete(FavoriteProduct).where(
            FavoriteProduct.user_id == user_id,
            FavoriteProduct.product_id == product_id,
        )
    )
    if del_res.rowcount and del_res.rowcount > 0:
        await session.flush()
        return False

    user = await session.get(User, user_id)
    if user is None:
        raise ValueError("Không tìm thấy người dùng")
    product = await session.get(Product, product_id)
    if product is None:
        raise ValueError("Không tìm thấy sản phẩm")

    fav = FavoriteProduct(
        user_id=user_id,
        product_id=product_id,
        created_at=utcnow(),
    )
    try:
        async with session.begin_nested():
            session.add(fav)
            await session.flush()
    except IntegrityError:
        pass
    return True


async def is_favorite(
    session: AsyncSession, user_id: int, product_id: int
) -> bool:
    row = (
        await session.execute(
            select(FavoriteProduct.id).where(
                FavoriteProduct.user_id == user_id,
                FavoriteProduct.product_id == product_id,
            )
        )
    ).scalar_one_or_none()
    return row is not None


async def list_user_favorites(
    session: AsyncSession, user_id: int
) -> list[ProductWithStock]:
    subq = _stock_count_subquery()
    stmt = (
        select(Product, func.coalesce(subq.c.avail, 0), Category.name, Category.emoji)
        .join(FavoriteProduct, FavoriteProduct.product_id == Product.id)
        .join(Category, Category.id == Product.category_id)
        .outerjoin(subq, Product.id == subq.c.product_id)
        .where(
            FavoriteProduct.user_id == user_id,
            Product.is_active.is_(True),
            Category.is_active.is_(True),
        )
        .order_by(desc(FavoriteProduct.id))
    )
    rows = (await session.execute(stmt)).all()
    return [
        ProductWithStock(
            product=r[0],
            available_stock=int(r[1]),
            category_name=r[2],
            category_emoji=r[3],
        )
        for r in rows
    ]


# ---------------------------------------------------------------------------
# Back-in-Stock Alerts
# ---------------------------------------------------------------------------


async def subscribe_restock(
    session: AsyncSession, user_id: int, product_id: int
) -> bool:
    """
    Subscribe a user to back-in-stock alerts for a digital_auto product.
    Returns True if newly subscribed, False if already subscribed.
    """
    user = await session.get(User, user_id)
    if user is None:
        raise ValueError("Không tìm thấy người dùng")
    product = await session.get(Product, product_id)
    if product is None:
        raise ValueError("Không tìm thấy sản phẩm")
    if product.product_type != "digital_auto":
        raise ValueError("Chỉ hỗ trợ thông báo có hàng lại cho sản phẩm số tự động")

    exists = (
        await session.execute(
            select(RestockSubscription.id).where(
                RestockSubscription.user_id == user_id,
                RestockSubscription.product_id == product_id,
            )
        )
    ).scalar_one_or_none()
    if exists is not None:
        return False

    sub = RestockSubscription(
        user_id=user_id,
        product_id=product_id,
        created_at=utcnow(),
    )
    try:
        async with session.begin_nested():
            session.add(sub)
            await session.flush()
        return True
    except IntegrityError:
        return False


async def is_restock_subscribed(
    session: AsyncSession, user_id: int, product_id: int
) -> bool:
    row = (
        await session.execute(
            select(RestockSubscription.id).where(
                RestockSubscription.user_id == user_id,
                RestockSubscription.product_id == product_id,
            )
        )
    ).scalar_one_or_none()
    return row is not None


async def pop_restock_subscribers(
    session: AsyncSession, product_id: int
) -> list[tuple[int, str]]:
    """
    Atomically delete all restock subscriptions for `product_id` and return
    all subscribed users' `(tg_id, language)` pairs so each restock notifies once.
    """
    deleted_user_ids = list(
        (
            await session.execute(
                delete(RestockSubscription)
                .where(RestockSubscription.product_id == product_id)
                .returning(RestockSubscription.user_id)
                .execution_options(synchronize_session=False)
            )
        )
        .scalars()
        .all()
    )
    await session.flush()
    if not deleted_user_ids:
        return []

    rows = (
        await session.execute(
            select(User.tg_id, User.language)
            .where(User.id.in_(deleted_user_ids))
            .order_by(User.id.asc())
        )
    ).all()
    return [(int(tg_id), str(lang or "vi")) for tg_id, lang in rows]


# ---------------------------------------------------------------------------
# Daily Check-in Streak (Asia/Ho_Chi_Minh UTC+7)
# ---------------------------------------------------------------------------


@dataclass
class CheckinResult:
    already_checked_in: bool
    streak: int
    points_awarded: int
    total_points: int


async def perform_daily_checkin(
    session: AsyncSession,
    user_id: int,
    today_vn: date | None = None,
) -> CheckinResult:
    """
    Perform daily check-in for `user_id` on `today_vn` (default UTC+7 today).
    Race-safe via UniqueConstraint("user_id", "checkin_date") inserted before awarding points.
    Awards +3 points on every 7th consecutive streak day, else +1 point.
    """
    user = await session.get(User, user_id)
    if user is None:
        raise ValueError("Không tìm thấy người dùng")

    target_date = today_vn if today_vn is not None else today_vn_date()
    date_str = target_date.isoformat()
    yesterday_str = (target_date - timedelta(days=1)).isoformat()

    existing = (
        await session.execute(
            select(DailyCheckin).where(
                DailyCheckin.user_id == user_id,
                DailyCheckin.checkin_date == date_str,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return CheckinResult(
            already_checked_in=True,
            streak=int(existing.streak),
            points_awarded=0,
            total_points=int(user.points),
        )

    prev = (
        await session.execute(
            select(DailyCheckin).where(
                DailyCheckin.user_id == user_id,
                DailyCheckin.checkin_date == yesterday_str,
            )
        )
    ).scalar_one_or_none()
    streak = (int(prev.streak) + 1) if prev is not None else 1
    points_awarded = 3 if (streak % 7 == 0) else 1

    checkin = DailyCheckin(
        user_id=user_id,
        checkin_date=date_str,
        streak=streak,
        points_awarded=points_awarded,
        created_at=utcnow(),
    )
    try:
        async with session.begin_nested():
            session.add(checkin)
            await session.flush()
    except IntegrityError:
        existing_after = (
            await session.execute(
                select(DailyCheckin).where(
                    DailyCheckin.user_id == user_id,
                    DailyCheckin.checkin_date == date_str,
                )
            )
        ).scalar_one_or_none()
        await session.refresh(user)
        return CheckinResult(
            already_checked_in=True,
            streak=int(existing_after.streak) if existing_after is not None else streak,
            points_awarded=0,
            total_points=int(user.points),
        )

    user, _ = await adjust_user_points(
        session,
        user_id=user_id,
        delta=points_awarded,
        tx_type="daily_checkin",
        description=f"Điểm danh ngày {date_str} (chuỗi {streak} ngày)",
        reference_code=f"CHK{target_date.strftime('%Y%m%d')}-{user_id}",
        allow_negative=True,
    )
    return CheckinResult(
        already_checked_in=False,
        streak=streak,
        points_awarded=points_awarded,
        total_points=int(user.points),
    )
