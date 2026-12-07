from __future__ import annotations

import asyncio
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import Base, create_engine_and_factory
from app.models import DailyCheckin, PointTransaction
from app.services.catalog_service import (
    create_category,
    create_product,
    list_bestseller_products,
    list_discounted_products,
    update_category,
    update_product,
)
from app.services.coupon_service import create_coupon
from app.services.engagement_service import (
    VIP_TIERS,
    get_product_rating_summary,
    get_products_rating_map,
    get_user_vip_tier,
    is_favorite,
    is_restock_subscribed,
    list_product_reviews,
    list_user_favorites,
    perform_daily_checkin,
    pop_restock_subscribers,
    submit_product_review,
    subscribe_restock,
    toggle_favorite,
)
from app.services.order_service import (
    checkout_items,
    count_user_orders,
    fulfill_manual_order,
    list_user_orders,
    mark_order_processing,
    refund_order,
)
from app.services.stock_service import bulk_import_stock
from app.services.user_service import adjust_wallet_balance, get_or_create_user


# ---------------------------------------------------------------------------
# 1. VIP Loyalty Tiers & Checkout Discount Stacking
# ---------------------------------------------------------------------------


def test_vip_tiers_boundaries_and_metadata() -> None:
    assert len(VIP_TIERS) == 4

    for spent in (-500, 0, 1, 499_999):
        t = get_user_vip_tier(spent)
        assert t.key == "member"
        assert t.emoji == "🥉"
        assert t.discount_percent == 0
        assert t.min_spent == 0
        assert t.next_tier_min_spent == 500_000
        assert t.name_vi and t.name_en

    for spent in (500_000, 1_999_999):
        t = get_user_vip_tier(spent)
        assert t.key == "silver"
        assert t.emoji == "🥈"
        assert t.discount_percent == 2
        assert t.min_spent == 500_000
        assert t.next_tier_min_spent == 2_000_000

    for spent in (2_000_000, 4_999_999):
        t = get_user_vip_tier(spent)
        assert t.key == "gold"
        assert t.emoji == "🥇"
        assert t.discount_percent == 5
        assert t.min_spent == 2_000_000
        assert t.next_tier_min_spent == 5_000_000

    for spent in (5_000_000, 99_000_000):
        t = get_user_vip_tier(spent)
        assert t.key == "diamond"
        assert t.emoji == "💎"
        assert t.discount_percent == 8
        assert t.min_spent == 5_000_000
        assert t.next_tier_min_spent is None


@pytest.mark.asyncio
async def test_checkout_vip_discount_before_debit_and_coupon_stacking(
    db_session: AsyncSession,
) -> None:
    buyer, _ = await get_or_create_user(
        db_session, tg_id=41001, username="vip_buyer", full_name="VIP Buyer"
    )
    await adjust_wallet_balance(
        db_session, user_id=buyer.id, delta=2_000_000, tx_type="deposit", description="Topup"
    )

    cat = await create_category(db_session, name="VIP Keys", emoji="🔑")
    prod = await create_product(
        db_session, category_id=cat.id, name="Pro Key", price=100_000, product_type="digital_auto"
    )
    await bulk_import_stock(
        db_session,
        prod.id,
        "\n".join(f"VIPKEY-{i}" for i in range(1, 10)),
    )

    # Set total_spent to 450,000 (Member, 0%) -> checkout crossing 500k still uses Member tier BEFORE debit
    buyer.total_spent = 450_000
    await db_session.flush()

    res1 = await checkout_items(db_session, user_id=buyer.id, items_spec=[(prod.id, 1)])
    assert res1.vip_tier_key == "member"
    assert res1.vip_discount == 0
    assert res1.order.subtotal == 100_000
    assert res1.order.discount_amount == 0
    assert res1.order.total_amount == 100_000
    assert res1.buyer.total_spent == 550_000  # Now Silver for subsequent orders

    # Next order automatically receives Silver 2% discount (2,000đ)
    res2 = await checkout_items(db_session, user_id=buyer.id, items_spec=[(prod.id, 1)])
    assert res2.vip_tier_key == "silver"
    assert res2.vip_discount == 2_000
    assert res2.order.discount_amount == 2_000
    assert res2.order.total_amount == 98_000

    # Gold tier (5% = 5,000đ) stacked with 10% coupon (10,000đ, min_order=100,000đ)
    buyer.total_spent = 2_000_000
    await db_session.flush()
    await create_coupon(
        db_session,
        code="GOLD10",
        discount_type="percent",
        discount_value=10,
        min_order_amount=100_000,
    )
    res3 = await checkout_items(
        db_session, user_id=buyer.id, items_spec=[(prod.id, 1)], coupon_code="GOLD10"
    )
    assert res3.vip_tier_key == "gold"
    assert res3.vip_discount == 5_000
    assert res3.order.discount_amount == 15_000
    assert res3.order.total_amount == 85_000
    assert res3.order.coupon_code == "GOLD10"

    # Diamond tier (8% = 8,000đ) + large fixed coupon (95,000đ) -> capped at subtotal (100,000đ), total=0
    buyer.total_spent = 5_000_000
    await db_session.flush()
    await create_coupon(
        db_session,
        code="HUGE95K",
        discount_type="fixed",
        discount_value=95_000,
    )
    bal_before = int(buyer.balance)
    res4 = await checkout_items(
        db_session, user_id=buyer.id, items_spec=[(prod.id, 1)], coupon_code="HUGE95K"
    )
    assert res4.vip_tier_key == "diamond"
    assert res4.vip_discount == 8_000
    assert res4.order.discount_amount == 100_000
    assert res4.order.total_amount == 0
    assert res4.buyer.balance == bal_before


# ---------------------------------------------------------------------------
# 2. Verified Product Reviews
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_verified_reviews_enforcement_update_and_aggregation(
    db_session: AsyncSession,
) -> None:
    buyer1, _ = await get_or_create_user(db_session, tg_id=42001, username="rev_u1", full_name="Reviewer 1")
    buyer2, _ = await get_or_create_user(db_session, tg_id=42002, username="rev_u2", full_name="Reviewer 2")
    stranger, _ = await get_or_create_user(db_session, tg_id=42003, username="stranger", full_name="Stranger")

    for u in (buyer1, buyer2):
        await adjust_wallet_balance(
            db_session, user_id=u.id, delta=500_000, tx_type="deposit", description="Fund"
        )

    cat = await create_category(db_session, name="Soft", emoji="💿")
    p1 = await create_product(db_session, category_id=cat.id, name="App A", price=50_000, product_type="digital_auto")
    p2 = await create_product(db_session, category_id=cat.id, name="App B", price=60_000, product_type="digital_auto")
    svc = await create_product(db_session, category_id=cat.id, name="Upgrade Svc", price=70_000, product_type="manual_service")

    await bulk_import_stock(db_session, p1.id, "K1\nK2\nK3")
    await bulk_import_stock(db_session, p2.id, "M1\nM2")

    ord_b1_p1 = (await checkout_items(db_session, user_id=buyer1.id, items_spec=[(p1.id, 1)])).order
    ord_b2_p1 = (await checkout_items(db_session, user_id=buyer2.id, items_spec=[(p1.id, 1)])).order
    ord_b1_p1_second = (await checkout_items(db_session, user_id=buyer1.id, items_spec=[(p1.id, 1)])).order
    ord_svc_pending = (
        await checkout_items(db_session, user_id=buyer1.id, items_spec=[(svc.id, 1)], customer_note="acc@test.io")
    ).order

    # Invalid rating values (including bools) must raise ValueError
    for bad_rating in (0, 6, -2, True, False):
        with pytest.raises(ValueError):
            await submit_product_review(
                db_session,
                user_id=buyer1.id,
                product_id=p1.id,
                order_id=ord_b1_p1.id,
                rating=bad_rating,  # type: ignore[arg-type]
                comment="bad",
            )

    # Non-owner cannot review another user's order
    with pytest.raises(ValueError):
        await submit_product_review(
            db_session,
            user_id=stranger.id,
            product_id=p1.id,
            order_id=ord_b1_p1.id,
            rating=5,
            comment="Spoofed",
        )

    # Cannot review a product not contained in that order
    with pytest.raises(ValueError):
        await submit_product_review(
            db_session,
            user_id=buyer1.id,
            product_id=p2.id,
            order_id=ord_b1_p1.id,
            rating=5,
            comment="Wrong product",
        )

    # Cannot review pending manual order until completed
    with pytest.raises(ValueError):
        await submit_product_review(
            db_session,
            user_id=buyer1.id,
            product_id=svc.id,
            order_id=ord_svc_pending.id,
            rating=5,
            comment="Too early",
        )

    await fulfill_manual_order(db_session, ord_svc_pending.id, "Done!", handled_by=999001)
    svc_rev = await submit_product_review(
        db_session,
        user_id=buyer1.id,
        product_id=svc.id,
        order_id=ord_svc_pending.id,
        rating=5,
        comment="  Fast delivery!  ",
    )
    assert svc_rev.rating == 5
    assert svc_rev.comment == "Fast delivery!"

    # Refunded order cannot be reviewed
    ord_refunded = (
        await checkout_items(db_session, user_id=buyer2.id, items_spec=[(p2.id, 1)])
    ).order
    await refund_order(db_session, ord_refunded.id, reason="Cancel")
    with pytest.raises(ValueError):
        await submit_product_review(
            db_session,
            user_id=buyer2.id,
            product_id=p2.id,
            order_id=ord_refunded.id,
            rating=1,
            comment="Refunded",
        )

    # Insert review -> update same (user, product, order) in-place
    r1 = await submit_product_review(
        db_session,
        user_id=buyer1.id,
        product_id=p1.id,
        order_id=ord_b1_p1.id,
        rating=3,
        comment="Okay",
    )
    r1_updated = await submit_product_review(
        db_session,
        user_id=buyer1.id,
        product_id=p1.id,
        order_id=ord_b1_p1.id,
        rating=5,
        comment="Actually awesome!",
    )
    assert r1_updated.id == r1.id
    assert r1_updated.rating == 5
    assert r1_updated.comment == "Actually awesome!"
    assert await get_product_rating_summary(db_session, p1.id) == (5.0, 1)

    # Second buyer + second order from buyer1 -> avg(5, 4, 5) = 14/3 = 4.7
    await submit_product_review(
        db_session,
        user_id=buyer2.id,
        product_id=p1.id,
        order_id=ord_b2_p1.id,
        rating=4,
        comment="Good value",
    )
    await submit_product_review(
        db_session,
        user_id=buyer1.id,
        product_id=p1.id,
        order_id=ord_b1_p1_second.id,
        rating=5,
        comment="Bought again!",
    )
    assert await get_product_rating_summary(db_session, p1.id) == (4.7, 3)
    assert await get_product_rating_summary(db_session, p2.id) == (0.0, 0)

    # Batch rating map
    assert await get_products_rating_map(db_session, []) == {}
    rmap = await get_products_rating_map(db_session, [p1.id, p2.id, svc.id])
    assert rmap[p1.id] == (4.7, 3)
    assert rmap[p2.id] == (0.0, 0)
    assert rmap[svc.id] == (5.0, 1)

    # list_product_reviews eager-loads user and respects limit
    reviews_top2 = await list_product_reviews(db_session, p1.id, limit=2)
    assert len(reviews_top2) == 2
    assert all(r.user is not None and r.user.tg_id in (42001, 42002) for r in reviews_top2)
    all_reviews = await list_product_reviews(db_session, p1.id, limit=10)
    assert len(all_reviews) == 3


# ---------------------------------------------------------------------------
# 3. Favorites (Wishlist)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_favorites_toggle_is_favorite_and_list(db_session: AsyncSession) -> None:
    user, _ = await get_or_create_user(db_session, tg_id=43001, username="fav_u", full_name="Fav User")
    cat = await create_category(db_session, name="Streaming", emoji="🎬")
    p1 = await create_product(db_session, category_id=cat.id, name="Netflix 1M", price=69_000, product_type="digital_auto")
    p2 = await create_product(db_session, category_id=cat.id, name="Spotify 1M", price=39_000, product_type="digital_auto")
    await bulk_import_stock(db_session, p1.id, "NF-1\nNF-2")

    assert await is_favorite(db_session, user.id, p1.id) is False
    assert await list_user_favorites(db_session, user.id) == []

    # Invalid product fails cleanly
    with pytest.raises(ValueError):
        await toggle_favorite(db_session, user.id, 999999)

    # Add p1, then p2 -> newest-favorited first
    assert await toggle_favorite(db_session, user.id, p1.id) is True
    assert await is_favorite(db_session, user.id, p1.id) is True
    assert await toggle_favorite(db_session, user.id, p2.id) is True

    favs = await list_user_favorites(db_session, user.id)
    assert [f.product.id for f in favs] == [p2.id, p1.id]
    assert favs[1].available_stock == 2
    assert favs[1].category_name == "Streaming"
    assert favs[1].category_emoji == "🎬"

    # Deactivating a product hides it from wishlist listing
    await update_product(db_session, p2.id, is_active=False)
    favs_active = await list_user_favorites(db_session, user.id)
    assert [f.product.id for f in favs_active] == [p1.id]

    # Toggle p1 off removes it
    assert await toggle_favorite(db_session, user.id, p1.id) is False
    assert await is_favorite(db_session, user.id, p1.id) is False
    assert await list_user_favorites(db_session, user.id) == []


# ---------------------------------------------------------------------------
# 4. Back-in-Stock Alerts (Atomic Pop-Once)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_restock_subscribe_validation_and_atomic_pop_once(
    db_session: AsyncSession,
) -> None:
    u_vi, _ = await get_or_create_user(db_session, tg_id=44001, username="r_vi", full_name="User VI", language_code="vi")
    u_en, _ = await get_or_create_user(db_session, tg_id=44002, username="r_en", full_name="User EN", language_code="en")

    cat = await create_category(db_session, name="Accounts", emoji="🔐")
    dig1 = await create_product(db_session, category_id=cat.id, name="ChatGPT Plus", price=120_000, product_type="digital_auto")
    dig2 = await create_product(db_session, category_id=cat.id, name="Claude Pro", price=150_000, product_type="digital_auto")
    man = await create_product(db_session, category_id=cat.id, name="Manual Setup", price=90_000, product_type="manual_service")

    # Must reject manual_service and nonexistent product
    with pytest.raises(ValueError):
        await subscribe_restock(db_session, u_vi.id, man.id)
    with pytest.raises(ValueError):
        await subscribe_restock(db_session, u_vi.id, 999999)

    assert await is_restock_subscribed(db_session, u_vi.id, dig1.id) is False
    assert await subscribe_restock(db_session, u_vi.id, dig1.id) is True
    assert await subscribe_restock(db_session, u_vi.id, dig1.id) is False  # idempotent
    assert await subscribe_restock(db_session, u_en.id, dig1.id) is True
    assert await subscribe_restock(db_session, u_vi.id, dig2.id) is True

    assert await is_restock_subscribed(db_session, u_vi.id, dig1.id) is True
    assert await is_restock_subscribed(db_session, u_en.id, dig1.id) is True

    # Atomic pop returns both users and clears dig1 subscriptions only
    popped = await pop_restock_subscribers(db_session, dig1.id)
    assert popped == [(44001, "vi"), (44002, "en")]
    assert await is_restock_subscribed(db_session, u_vi.id, dig1.id) is False
    assert await is_restock_subscribed(db_session, u_en.id, dig1.id) is False

    # Second pop returns empty (notify-once guarantee)
    assert await pop_restock_subscribers(db_session, dig1.id) == []

    # dig2 subscription untouched
    assert await is_restock_subscribed(db_session, u_vi.id, dig2.id) is True

    # Re-subscribe after pop works cleanly
    assert await subscribe_restock(db_session, u_vi.id, dig1.id) is True


# ---------------------------------------------------------------------------
# 5. Daily Check-in Streak (UTC+7, Idempotency & 7-Day Bonus)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_daily_checkin_streak_idempotency_and_7day_bonus(
    db_session: AsyncSession,
) -> None:
    user, _ = await get_or_create_user(db_session, tg_id=45001, username="chk_u", full_name="Checkin User")
    start_day = date(2026, 5, 1)

    # Day 1: +1 point
    c1 = await perform_daily_checkin(db_session, user.id, today_vn=start_day)
    assert c1.already_checked_in is False
    assert c1.streak == 1
    assert c1.points_awarded == 1
    assert c1.total_points == 1

    # Duplicate Day 1: idempotent, no extra points
    c1_dup = await perform_daily_checkin(db_session, user.id, today_vn=start_day)
    assert c1_dup.already_checked_in is True
    assert c1_dup.streak == 1
    assert c1_dup.points_awarded == 0
    assert c1_dup.total_points == 1

    # Days 2..6: +1 point each
    for offset in range(1, 6):
        res = await perform_daily_checkin(
            db_session, user.id, today_vn=start_day + timedelta(days=offset)
        )
        assert res.already_checked_in is False
        assert res.streak == offset + 1
        assert res.points_awarded == 1
        assert res.total_points == offset + 1

    # Day 7: 7-day streak bonus -> +3 points!
    day7 = start_day + timedelta(days=6)
    c7 = await perform_daily_checkin(db_session, user.id, today_vn=day7)
    assert c7.already_checked_in is False
    assert c7.streak == 7
    assert c7.points_awarded == 3
    assert c7.total_points == 9

    # Same Day 7 retry does not re-award bonus
    c7_dup = await perform_daily_checkin(db_session, user.id, today_vn=day7)
    assert c7_dup.already_checked_in is True
    assert c7_dup.streak == 7
    assert c7_dup.points_awarded == 0
    assert c7_dup.total_points == 9

    # Day 8 continues streak with +1
    c8 = await perform_daily_checkin(db_session, user.id, today_vn=start_day + timedelta(days=7))
    assert c8.streak == 8
    assert c8.points_awarded == 1
    assert c8.total_points == 10

    # Missed Day 9 -> Day 10 resets streak back to 1
    c10 = await perform_daily_checkin(db_session, user.id, today_vn=start_day + timedelta(days=9))
    assert c10.already_checked_in is False
    assert c10.streak == 1
    assert c10.points_awarded == 1
    assert c10.total_points == 11

    # Verify PointTransaction ledger & DailyCheckin row counts
    ptxs = (
        await db_session.execute(
            select(PointTransaction).where(
                PointTransaction.user_id == user.id,
                PointTransaction.tx_type == "daily_checkin",
            )
        )
    ).scalars().all()
    assert len(ptxs) == 9
    assert sum(int(tx.points) for tx in ptxs) == 11

    checkins = (
        await db_session.execute(select(DailyCheckin).where(DailyCheckin.user_id == user.id))
    ).scalars().all()
    assert len(checkins) == 9

    # Default UTC+7 date parameter works without raising
    user2, _ = await get_or_create_user(db_session, tg_id=45002, username="chk_u2", full_name="Checkin User 2")
    default_res = await perform_daily_checkin(db_session, user2.id)
    assert default_res.already_checked_in is False
    assert default_res.streak == 1
    assert default_res.points_awarded == 1


# ---------------------------------------------------------------------------
# 6. Catalog Bestsellers & Discounted Products
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_catalog_bestsellers_and_discounted_products(
    db_session: AsyncSession,
) -> None:
    cat_active = await create_category(db_session, name="Hot Deals", emoji="🔥")
    cat_hidden = await create_category(db_session, name="Hidden Cat", emoji="🚫", is_active=False)

    p_top = await create_product(
        db_session,
        category_id=cat_active.id,
        name="Top Seller",
        price=80_000,
        original_price=100_000,  # 20k off
    )
    p_big_deal = await create_product(
        db_session,
        category_id=cat_active.id,
        name="Big Deal",
        price=100_000,
        original_price=200_000,  # 100k off
    )
    p_no_disc = await create_product(
        db_session,
        category_id=cat_active.id,
        name="Regular Price",
        price=50_000,
        original_price=None,
    )
    p_equal_orig = await create_product(
        db_session,
        category_id=cat_active.id,
        name="Same Orig",
        price=50_000,
        original_price=50_000,
    )
    p_inactive = await create_product(
        db_session,
        category_id=cat_active.id,
        name="Inactive High Sold",
        price=10_000,
        original_price=99_000,
        is_active=False,
    )
    p_hidden_cat = await create_product(
        db_session,
        category_id=cat_hidden.id,
        name="Hidden Cat Prod",
        price=20_000,
        original_price=90_000,
    )

    p_top.sold_count = 50
    p_no_disc.sold_count = 20
    p_big_deal.sold_count = 10
    p_equal_orig.sold_count = 5
    p_inactive.sold_count = 999
    p_hidden_cat.sold_count = 888
    await db_session.flush()

    await bulk_import_stock(db_session, p_top.id, "T1\nT2\nT3")

    bestsellers = await list_bestseller_products(db_session, limit=3)
    assert [b.product.id for b in bestsellers] == [p_top.id, p_no_disc.id, p_big_deal.id]
    assert bestsellers[0].available_stock == 3
    assert bestsellers[0].category_name == "Hot Deals"

    discounted = await list_discounted_products(db_session, limit=10)
    assert [d.product.id for d in discounted] == [p_big_deal.id, p_top.id]

    # Toggling active category off excludes its products too
    await update_category(db_session, cat_active.id, is_active=False)
    assert await list_bestseller_products(db_session, limit=10) == []
    assert await list_discounted_products(db_session, limit=10) == []


# ---------------------------------------------------------------------------
# 7. User Order Pagination & Status Filtering
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_user_orders_pagination_and_status_filtering(
    db_session: AsyncSession,
) -> None:
    u1, _ = await get_or_create_user(db_session, tg_id=46001, username="ord_u1", full_name="Order U1")
    u2, _ = await get_or_create_user(db_session, tg_id=46002, username="ord_u2", full_name="Order U2")
    for u in (u1, u2):
        await adjust_wallet_balance(
            db_session, user_id=u.id, delta=1_000_000, tx_type="deposit", description="Topup"
        )

    cat = await create_category(db_session, name="Mix", emoji="📦")
    dig = await create_product(db_session, category_id=cat.id, name="Auto Item", price=20_000, product_type="digital_auto")
    svc = await create_product(db_session, category_id=cat.id, name="Manual Item", price=30_000, product_type="manual_service")
    await bulk_import_stock(db_session, dig.id, "D1\nD2\nD3\nD4")

    # Create 5 orders for u1: 2 completed, 1 pending, 1 processing, 1 refunded
    o1 = (await checkout_items(db_session, user_id=u1.id, items_spec=[(dig.id, 1)])).order  # completed
    o2 = (await checkout_items(db_session, user_id=u1.id, items_spec=[(svc.id, 1)], customer_note="n1")).order  # pending
    o3 = (await checkout_items(db_session, user_id=u1.id, items_spec=[(svc.id, 1)], customer_note="n2")).order  # -> processing
    await mark_order_processing(db_session, o3.id, handled_by=999001)
    o4 = (await checkout_items(db_session, user_id=u1.id, items_spec=[(dig.id, 1)])).order  # -> refunded
    await refund_order(db_session, o4.id, reason="Test refund")
    o5 = (await checkout_items(db_session, user_id=u1.id, items_spec=[(dig.id, 1)])).order  # completed

    # Create 1 order for u2 (must never appear in u1 queries)
    await checkout_items(db_session, user_id=u2.id, items_spec=[(dig.id, 1)])

    assert await count_user_orders(db_session, u1.id) == 5
    assert await count_user_orders(db_session, u1.id, status="all") == 5
    assert await count_user_orders(db_session, u1.id, status="completed") == 2
    assert await count_user_orders(db_session, u1.id, status="pending") == 1
    assert await count_user_orders(db_session, u1.id, status="processing") == 1
    assert await count_user_orders(db_session, u1.id, status="refunded") == 1
    assert await count_user_orders(db_session, u2.id) == 1

    # Pagination (newest first: o5, o4, o3, o2, o1)
    page1 = await list_user_orders(db_session, u1.id, limit=2, offset=0)
    page2 = await list_user_orders(db_session, u1.id, limit=2, offset=2)
    page3 = await list_user_orders(db_session, u1.id, limit=2, offset=4)
    assert [o.id for o in page1] == [o5.id, o4.id]
    assert [o.id for o in page2] == [o3.id, o2.id]
    assert [o.id for o in page3] == [o1.id]
    assert all(len(o.items) == 1 for o in page1)

    # Status filtering
    completed = await list_user_orders(db_session, u1.id, status="completed")
    assert [o.id for o in completed] == [o5.id, o1.id]
    pending = await list_user_orders(db_session, u1.id, status="pending")
    assert [o.id for o in pending] == [o2.id]
    refunded = await list_user_orders(db_session, u1.id, status="refunded")
    assert [o.id for o in refunded] == [o4.id]


# ---------------------------------------------------------------------------
# 8. Schema Compatibility Check (New Tables Auto-Created, Existing Intact)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_new_engagement_tables_and_constraints_exist(
    db_session: AsyncSession,
) -> None:
    conn = await db_session.connection()

    def _inspect_tables(sync_conn):
        insp = inspect(sync_conn)
        tables = set(insp.get_table_names())
        uqs = {
            tbl: {uq["name"] for uq in insp.get_unique_constraints(tbl)}
            for tbl in (
                "product_reviews",
                "favorite_products",
                "restock_subscriptions",
                "daily_checkins",
            )
            if tbl in tables
        }
        return tables, uqs

    tables, uqs = await conn.run_sync(_inspect_tables)
    assert {
        "product_reviews",
        "favorite_products",
        "restock_subscriptions",
        "daily_checkins",
    }.issubset(tables)
    assert "uq_review_user_prod_order" in uqs["product_reviews"]
    assert "uq_fav_user_prod" in uqs["favorite_products"]
    assert "uq_restock_user_prod" in uqs["restock_subscriptions"]
    assert "uq_checkin_user_date" in uqs["daily_checkins"]


@pytest.mark.asyncio
async def test_checkin_integrity_race_and_cross_session_restock_pop(
    tmp_path: Path,
) -> None:
    """Verify IntegrityError fallback on daily check-in and atomic restock pop across separate sessions."""
    db_file = tmp_path / "race_test.db"
    engine, factory = create_engine_and_factory(f"sqlite+aiosqlite:///{db_file.as_posix()}")
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with factory() as s0:
            u, _ = await get_or_create_user(s0, tg_id=47001, username="race_u", full_name="Race User")
            cat = await create_category(s0, name="Race Cat", emoji="⚡")
            prod = await create_product(s0, category_id=cat.id, name="Race Key", price=10_000)
            await subscribe_restock(s0, u.id, prod.id)
            await s0.commit()
            user_id, prod_id = u.id, prod.id

        # Cross-session daily check-in idempotency
        day = date(2026, 6, 1)
        async with factory() as s1:
            r1 = await perform_daily_checkin(s1, user_id, today_vn=day)
            await s1.commit()
        async with factory() as s2:
            r2 = await perform_daily_checkin(s2, user_id, today_vn=day)
            await s2.commit()
        assert r1.already_checked_in is False and r1.points_awarded == 1 and r1.total_points == 1
        assert r2.already_checked_in is True and r2.points_awarded == 0 and r2.total_points == 1

        # Concurrent check-in race on next day: exactly one awards +1 point, other is idempotent
        day2 = day + timedelta(days=1)

        async def _try_checkin() -> tuple[bool, int]:
            async with factory() as sx:
                res = await perform_daily_checkin(sx, user_id, today_vn=day2)
                await sx.commit()
                return res.already_checked_in, res.points_awarded

        race_results = await asyncio.gather(_try_checkin(), _try_checkin())
        assert sorted(race_results) == [(False, 1), (True, 0)]

        # Cross-session atomic restock pop: first session pops, second session gets empty list
        async with factory() as s3:
            popped_first = await pop_restock_subscribers(s3, prod_id)
            await s3.commit()
        async with factory() as s4:
            popped_second = await pop_restock_subscribers(s4, prod_id)
            await s4.commit()
        assert popped_first == [(47001, "vi")]
        assert popped_second == []
    finally:
        await engine.dispose()
