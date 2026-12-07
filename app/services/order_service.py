from __future__ import annotations

import secrets
from dataclasses import dataclass

from sqlalchemy import desc, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    Coupon,
    CouponUsage,
    Order,
    OrderItem,
    Product,
    StockItem,
    User,
    utcnow,
)
from app.services.cart_service import clear_cart
from app.services.coupon_service import CouponError, validate_and_calculate_coupon
from app.services.engagement_service import get_user_vip_tier
from app.services.pricing_service import resolve_unit_price
from app.services.settings_service import get_setting
from app.services.user_service import adjust_user_points, adjust_wallet_balance


class OutOfStockError(ValueError):
    pass


class OrderError(ValueError):
    pass


@dataclass
class CheckoutResult:
    order: Order
    items: list[OrderItem]
    buyer: User
    referrer_tg_id: int | None
    commission_amount: int
    commission_points: int = 0
    vip_discount: int = 0
    vip_tier_key: str = "member"


def _generate_order_code() -> str:
    now = utcnow()
    rand = secrets.token_hex(3).upper()
    return f"ORD{now.strftime('%y%m%d')}{rand}"


async def checkout_items(
    session: AsyncSession,
    *,
    user_id: int,
    items_spec: list[tuple[int, int]],
    coupon_code: str | None = None,
    customer_note: str | None = None,
    clear_user_cart: bool = False,
) -> CheckoutResult:
    """
    Atomically validates stock, debits wallet, pops digital inventory, creates order & items,
    applies coupon usage, and credits referral commission.
    """
    if not items_spec:
        raise OrderError("Không có sản phẩm nào để thanh toán")

    # Merge duplicate product_ids in items_spec
    merged: dict[int, int] = {}
    for pid, qty in items_spec:
        if qty <= 0:
            raise OrderError("Số lượng sản phẩm phải lớn hơn 0")
        merged[pid] = merged.get(pid, 0) + int(qty)

    products_map: dict[int, Product] = {}
    unit_prices_map: dict[int, int] = {}
    subtotal = 0
    has_digital = False
    has_manual = False

    for pid, qty in merged.items():
        product = await session.get(Product, pid)
        if product is None or not product.is_active:
            raise OrderError("Có sản phẩm không tồn tại hoặc đã ngừng bán")
        if qty < product.min_qty or qty > product.max_qty:
            raise OrderError(
                f"Sản phẩm '{product.name}' chỉ cho mua từ {product.min_qty} đến {product.max_qty}"
            )
        eff_unit_price, _ = await resolve_unit_price(session, product, qty)
        products_map[pid] = product
        unit_prices_map[pid] = eff_unit_price
        subtotal += eff_unit_price * qty
        if product.product_type == "digital_auto":
            has_digital = True
        else:
            has_manual = True

    buyer_pre = await session.get(User, user_id)
    if buyer_pre is None:
        raise OrderError("Không tìm thấy người dùng")

    vip_tier = get_user_vip_tier(int(buyer_pre.total_spent))
    vip_discount = (subtotal * vip_tier.discount_percent) // 100

    coupon: Coupon | None = None
    coupon_discount = 0
    if coupon_code and coupon_code.strip():
        coupon, coupon_discount = await validate_and_calculate_coupon(
            session, coupon_code.strip(), user_id, subtotal
        )

    discount_amount = min(subtotal, vip_discount + coupon_discount)
    total_amount = max(0, subtotal - discount_amount)
    if has_digital and has_manual:
        order_type = "mixed"
    elif has_manual:
        order_type = "manual_service"
    else:
        order_type = "digital_auto"

    now = utcnow()
    order_code = _generate_order_code()

    # Reserve stock & verify availability BEFORE committing wallet debit
    # Still inside single DB transaction so any error rolls back atomically.
    if total_amount > 0:
        buyer, _ = await adjust_wallet_balance(
            session,
            user_id=user_id,
            delta=-total_amount,
            tx_type="purchase",
            description=f"Thanh toán đơn hàng {order_code}",
            reference_code=order_code,
            allow_negative=False,
            track_spent=True,
        )
    else:
        buyer = buyer_pre

    order_status = "pending" if has_manual else "completed"
    order = Order(
        order_code=order_code,
        user_id=user_id,
        order_type=order_type,
        subtotal=subtotal,
        discount_amount=discount_amount,
        total_amount=total_amount,
        coupon_code=coupon.code if coupon else None,
        status=order_status,
        customer_note=(customer_note or "").strip() or None,
        created_at=now,
        completed_at=now if order_status == "completed" else None,
    )
    session.add(order)
    await session.flush()

    created_items: list[OrderItem] = []

    for pid, qty in merged.items():
        product = products_map[pid]
        delivered_payload: str | None = None

        if product.product_type == "digital_auto":
            # Select oldest available stock rows
            stmt = (
                select(StockItem)
                .where(StockItem.product_id == pid, StockItem.status == "available")
                .order_by(StockItem.id.asc())
                .limit(qty)
            )
            # Use FOR UPDATE SKIP LOCKED when running on PostgreSQL
            bind = session.get_bind()
            if bind is not None and bind.dialect.name == "postgresql":
                stmt = stmt.with_for_update(skip_locked=True)

            stock_rows = list((await session.execute(stmt)).scalars().all())
            if len(stock_rows) < qty:
                raise OutOfStockError(
                    f"Sản phẩm '{product.name}' chỉ còn {len(stock_rows)} trong kho (bạn đặt {qty})"
                )

            stock_ids = [s.id for s in stock_rows]
            upd = await session.execute(
                update(StockItem)
                .where(StockItem.id.in_(stock_ids), StockItem.status == "available")
                .values(status="sold", order_id=order.id, sold_at=now)
            )
            if upd.rowcount != qty:
                raise OutOfStockError(
                    f"Sản phẩm '{product.name}' vừa có người mua trước, vui lòng thử lại!"
                )
            delivered_payload = "\n".join(s.content for s in stock_rows)

        eff_unit_price = unit_prices_map[pid]
        oi = OrderItem(
            order_id=order.id,
            product_id=product.id,
            product_name=product.name,
            product_type=product.product_type,
            unit_price=eff_unit_price,
            quantity=qty,
            line_total=eff_unit_price * qty,
            delivered_payload=delivered_payload,
        )
        session.add(oi)
        created_items.append(oi)

        await session.execute(
            update(Product)
            .where(Product.id == product.id)
            .values(sold_count=Product.sold_count + qty)
        )

    # Record coupon usage atomically
    if coupon is not None:
        coupon_upd = update(Coupon).where(Coupon.id == coupon.id)
        if coupon.max_uses is not None:
            coupon_upd = coupon_upd.where(Coupon.used_count < coupon.max_uses)
        res = await session.execute(coupon_upd.values(used_count=Coupon.used_count + 1))
        if res.rowcount != 1:
            raise CouponError("Mã giảm giá vừa hết lượt sử dụng")
        session.add(
            CouponUsage(
                coupon_id=coupon.id,
                user_id=user_id,
                order_id=order.id,
                used_at=now,
            )
        )

    # Referral reward points on completed order
    referrer_tg_id: int | None = None
    commission_amount = 0
    commission_points = 0
    if buyer.referrer_id and total_amount > 0:
        vnd_per_pt_str = await get_setting(session, "referral_order_vnd_per_point", "10000")
        try:
            vnd_per_pt = max(0, int(vnd_per_pt_str))
        except ValueError:
            vnd_per_pt = 10000
        if vnd_per_pt > 0:
            commission_points = total_amount // vnd_per_pt
            if commission_points > 0:
                ref_user, _ = await adjust_user_points(
                    session,
                    user_id=buyer.referrer_id,
                    delta=commission_points,
                    tx_type="ref_order",
                    description=f"Thưởng +{commission_points} điểm đơn {order_code} từ user #{buyer.id}",
                    reference_code=order_code,
                    allow_negative=True,
                )
                referrer_tg_id = int(ref_user.tg_id)

    if clear_user_cart:
        await clear_cart(session, user_id)

    await session.flush()
    return CheckoutResult(
        order=order,
        items=created_items,
        buyer=buyer,
        referrer_tg_id=referrer_tg_id,
        commission_amount=commission_amount,
        commission_points=commission_points,
        vip_discount=vip_discount,
        vip_tier_key=vip_tier.key,
    )


async def get_order_by_id(session: AsyncSession, order_id: int) -> Order | None:
    stmt = (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.user))
        .where(Order.id == order_id)
        .execution_options(populate_existing=True)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def get_order_by_code(session: AsyncSession, order_code: str) -> Order | None:
    stmt = (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.user))
        .where(func.upper(Order.order_code) == order_code.strip().upper())
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def list_user_orders(
    session: AsyncSession,
    user_id: int,
    limit: int = 15,
    offset: int = 0,
    status: str | None = None,
) -> list[Order]:
    stmt = (
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.user_id == user_id)
    )
    if status and status != "all":
        stmt = stmt.where(Order.status == status)
    stmt = (
        stmt.order_by(desc(Order.id))
        .limit(max(1, int(limit)))
        .offset(max(0, int(offset)))
    )
    return list((await session.execute(stmt)).scalars().all())


async def count_user_orders(
    session: AsyncSession,
    user_id: int,
    status: str | None = None,
) -> int:
    stmt = select(func.count(Order.id)).where(Order.user_id == user_id)
    if status and status != "all":
        stmt = stmt.where(Order.status == status)
    return int((await session.execute(stmt)).scalar() or 0)


async def list_orders(
    session: AsyncSession,
    *,
    status: str | None = None,
    order_type: str | None = None,
    search: str = "",
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Order], int]:
    stmt = select(Order).options(selectinload(Order.items), selectinload(Order.user))
    count_stmt = select(func.count(Order.id))

    if status:
        stmt = stmt.where(Order.status == status)
        count_stmt = count_stmt.where(Order.status == status)
    if order_type:
        stmt = stmt.where(Order.order_type == order_type)
        count_stmt = count_stmt.where(Order.order_type == order_type)
    if search.strip():
        q = search.strip().lower()
        stmt = stmt.join(User, User.id == Order.user_id).where(
            or_(
                func.lower(Order.order_code).contains(q),
                func.lower(User.username).contains(q.lstrip("@")),
                func.lower(User.full_name).contains(q),
            )
        )
        count_stmt = count_stmt.join(User, User.id == Order.user_id).where(
            or_(
                func.lower(Order.order_code).contains(q),
                func.lower(User.username).contains(q.lstrip("@")),
                func.lower(User.full_name).contains(q),
            )
        )

    total = int((await session.execute(count_stmt)).scalar() or 0)
    rows = (
        await session.execute(stmt.order_by(desc(Order.id)).limit(limit).offset(offset))
    ).scalars().all()
    return list(rows), total


async def mark_order_processing(
    session: AsyncSession, order_id: int, handled_by: int | None = None
) -> Order:
    res = await session.execute(
        update(Order)
        .where(Order.id == order_id, Order.status == "pending")
        .values(status="processing", handled_by=handled_by)
    )
    if res.rowcount != 1:
        raise OrderError("Đơn hàng không ở trạng thái chờ xử lý")
    await session.flush()
    order = await get_order_by_id(session, order_id)
    assert order is not None
    return order


async def fulfill_manual_order(
    session: AsyncSession,
    order_id: int,
    delivery_note: str,
    handled_by: int | None = None,
) -> Order:
    clean_note = delivery_note.strip()
    if not clean_note:
        raise OrderError("Vui lòng nhập nội dung giao hàng cho khách")
    now = utcnow()
    res = await session.execute(
        update(Order)
        .where(Order.id == order_id, Order.status.in_(["pending", "processing"]))
        .values(
            status="completed",
            delivery_note=clean_note,
            handled_by=handled_by,
            completed_at=now,
        )
    )
    if res.rowcount != 1:
        raise OrderError("Đơn hàng đã hoàn thành hoặc đã hoàn tiền trước đó")
    await session.flush()
    order = await get_order_by_id(session, order_id)
    assert order is not None
    return order


async def refund_order(
    session: AsyncSession,
    order_id: int,
    reason: str = "Admin hoàn tiền đơn hàng",
    handled_by: int | None = None,
) -> tuple[Order, User]:
    order = await get_order_by_id(session, order_id)
    if order is None:
        raise OrderError("Không tìm thấy đơn hàng")

    now = utcnow()
    res = await session.execute(
        update(Order)
        .where(Order.id == order_id, Order.status.in_(["pending", "processing", "completed"]))
        .values(
            status="refunded",
            delivery_note=f"[HOÀN TIỀN] {reason.strip()}",
            handled_by=handled_by,
            completed_at=now,
        )
    )
    if res.rowcount != 1:
        raise OrderError("Đơn hàng đã được hoàn tiền hoặc hủy trước đó")

    if order.total_amount > 0:
        user, _ = await adjust_wallet_balance(
            session,
            user_id=order.user_id,
            delta=int(order.total_amount),
            tx_type="refund",
            description=f"Hoàn tiền đơn {order.order_code}: {reason.strip()[:180]}",
            reference_code=order.order_code,
            allow_negative=True,
        )
    else:
        user = order.user

    await session.flush()
    order = await get_order_by_id(session, order_id)
    assert order is not None
    return order, user
