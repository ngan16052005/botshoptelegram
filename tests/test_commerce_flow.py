from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.cart_service import add_to_cart, get_cart_summary
from app.services.catalog_service import create_category, create_product, get_product_with_stock
from app.services.coupon_service import CouponError, create_coupon
from app.services.order_service import (
    OutOfStockError,
    checkout_items,
    fulfill_manual_order,
    refund_order,
)
from app.services.stats_service import get_dashboard_stats
from app.services.stock_service import bulk_import_stock, count_available_stock
from app.services.ticket_service import add_ticket_message, close_ticket, create_ticket
from app.services.user_service import (
    InsufficientBalanceError,
    InsufficientPointsError,
    adjust_user_points,
    adjust_wallet_balance,
    get_or_create_user,
    get_point_history,
    get_wallet_history,
    redeem_points_to_wallet,
)


@pytest.mark.asyncio
async def test_full_digital_checkout_coupon_and_referral(db_session: AsyncSession) -> None:
    # 1. Create referrer & buyer
    referrer, created_ref = await get_or_create_user(
        db_session, tg_id=10001, username="referrer", full_name="Ref Master"
    )
    assert created_ref is True
    buyer, created_buyer = await get_or_create_user(
        db_session,
        tg_id=10002,
        username="buyer1",
        full_name="Buyer One",
        referrer_tg_id=10001,
    )
    assert created_buyer is True
    assert buyer.referrer_id == referrer.id

    # 2. Create category, digital product, import stock (with duplicate)
    cat = await create_category(db_session, name="Keys", emoji="🔑")
    prod = await create_product(
        db_session,
        category_id=cat.id,
        name="License Key Pro",
        price=50000,
        product_type="digital_auto",
    )
    imp = await bulk_import_stock(
        db_session,
        prod.id,
        "KEY-AAA-111\nKEY-BBB-222\nKEY-AAA-111\n\nKEY-CCC-333",
        deduplicate=True,
    )
    assert imp.added == 3
    assert imp.duplicates == 1
    assert imp.total_available == 3

    # 3. Create 20% coupon capped at 15,000đ
    await create_coupon(
        db_session,
        code="SALE20",
        discount_type="percent",
        discount_value=20,
        max_discount=15000,
        min_order_amount=50000,
        max_uses=5,
        per_user_limit=1,
    )

    # 4. Checkout without balance must fail
    with pytest.raises(InsufficientBalanceError):
        await checkout_items(db_session, user_id=buyer.id, items_spec=[(prod.id, 2)], coupon_code="SALE20")

    # 5. Credit buyer wallet & buy 2 items (subtotal 100k - 15k cap = 85k)
    await adjust_wallet_balance(
        db_session,
        user_id=buyer.id,
        delta=200000,
        tx_type="deposit",
        description="Test deposit",
        track_deposit=True,
    )
    result = await checkout_items(
        db_session,
        user_id=buyer.id,
        items_spec=[(prod.id, 2)],
        coupon_code="SALE20",
    )
    await db_session.commit()

    assert result.order.status == "completed"
    assert result.order.subtotal == 100000
    assert result.order.discount_amount == 15000
    assert result.order.total_amount == 85000
    assert result.buyer.balance == 115000
    assert len(result.items) == 1
    delivered = result.items[0].delivered_payload.splitlines()  # type: ignore[union-attr]
    assert delivered == ["KEY-AAA-111", "KEY-BBB-222"]
    assert await count_available_stock(db_session, prod.id) == 1

    # 6. Referrer got order reward points (85,000đ // 10,000đ = 8 points)
    assert result.referrer_tg_id == 10001
    assert result.commission_points == 8
    await db_session.refresh(referrer)
    assert referrer.points == 8
    assert referrer.total_points_earned == 8

    # 6b. Trying to redeem 8 points (< min 10) must fail
    with pytest.raises(ValueError):
        await redeem_points_to_wallet(db_session, referrer.id)

    # 6c. Add +4 signup/bonus points -> 12 points total, redeem 10 points -> +10,000đ wallet, 2 points left
    await adjust_user_points(
        db_session,
        user_id=referrer.id,
        delta=4,
        tx_type="ref_signup",
        description="Signup bonus",
    )
    ref_after, redeemed_pts, vnd_got = await redeem_points_to_wallet(
        db_session, referrer.id, points_to_redeem=10
    )
    assert redeemed_pts == 10
    assert vnd_got == 10000
    assert ref_after.points == 2
    assert ref_after.balance == 10000
    assert len(await get_point_history(db_session, referrer.id)) == 3
    with pytest.raises(InsufficientPointsError):
        await adjust_user_points(
            db_session, user_id=referrer.id, delta=-5, tx_type="redeem", description="Over-redeem"
        )

    # 7. Reusing per_user_limit=1 coupon must fail
    with pytest.raises(CouponError):
        await checkout_items(
            db_session,
            user_id=buyer.id,
            items_spec=[(prod.id, 1)],
            coupon_code="SALE20",
        )

    # 8. Buying more than remaining stock (1) must roll back cleanly without debiting wallet
    bal_before = result.buyer.balance
    with pytest.raises(OutOfStockError):
        async with db_session.begin_nested():
            await checkout_items(db_session, user_id=buyer.id, items_spec=[(prod.id, 2)])
    await db_session.refresh(buyer)
    assert buyer.balance == bal_before

    # 9. Verify ledger rows
    history = await get_wallet_history(db_session, buyer.id)
    assert len(history) == 2
    assert history[0].tx_type == "purchase"
    assert history[0].amount == -85000


@pytest.mark.asyncio
async def test_manual_service_cart_fulfill_refund_and_tickets(db_session: AsyncSession) -> None:
    buyer, _ = await get_or_create_user(db_session, tg_id=20001, username="svc_user", full_name="Svc Buyer")
    await adjust_wallet_balance(
        db_session, user_id=buyer.id, delta=500000, tx_type="deposit", description="Topup"
    )
    cat = await create_category(db_session, name="Services", emoji="🛠️")
    svc = await create_product(
        db_session,
        category_id=cat.id,
        name="YouTube Premium Upgrade",
        price=150000,
        product_type="manual_service",
        input_prompt="Nhập Gmail cần nâng cấp",
    )

    # Add to cart & verify manual note flag
    await add_to_cart(db_session, buyer.id, svc.id, quantity=1)
    summary = await get_cart_summary(db_session, buyer.id)
    assert summary.subtotal == 150000
    assert summary.needs_customer_note is True

    # Checkout cart
    res = await checkout_items(
        db_session,
        user_id=buyer.id,
        items_spec=[(svc.id, 1)],
        customer_note="myemail@gmail.com",
        clear_user_cart=True,
    )
    assert res.order.status == "pending"
    assert res.order.order_type == "manual_service"
    assert (await get_cart_summary(db_session, buyer.id)).total_qty == 0

    # Fulfill order
    done = await fulfill_manual_order(db_session, res.order.id, "Đã gửi lời mời Family qua Gmail!", handled_by=999001)
    assert done.status == "completed"
    assert "Family" in (done.delivery_note or "")

    # Create second order & refund it
    res2 = await checkout_items(
        db_session, user_id=buyer.id, items_spec=[(svc.id, 1)], customer_note="err@gmail.com"
    )
    bal_after_buy = res2.buyer.balance
    refunded_order, updated_buyer = await refund_order(
        db_session, res2.order.id, reason="Gmail đã từng vào Family", handled_by=999001
    )
    assert refunded_order.status == "refunded"
    assert updated_buyer.balance == bal_after_buy + 150000

    # Support ticket lifecycle
    tk = await create_ticket(
        db_session,
        user_id=buyer.id,
        subject="Cần hỗ trợ đơn #1",
        message="Shop kiểm tra giúp mình",
        order_id=res.order.id,
    )
    assert tk.status == "open"
    tk = await add_ticket_message(
        db_session, ticket_id=tk.id, sender_role="admin", message="Đã xử lý xong nhé!", sender_id=999001
    )
    assert tk.status == "answered"
    assert len(tk.messages) == 2
    tk = await close_ticket(db_session, tk.id)
    assert tk.status == "closed"

    # Dashboard stats sanity check
    pws = await get_product_with_stock(db_session, svc.id)
    assert pws is not None and pws.in_stock is True
    stats = await get_dashboard_stats(db_session)
    assert stats["revenue_total"] == 150000  # refunded order excluded from revenue
    assert stats["total_users"] == 1
