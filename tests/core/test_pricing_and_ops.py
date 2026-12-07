from __future__ import annotations

import asyncio
import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.utils import VN_TZ
from app.database import Base, create_engine_and_factory
from app.models import (
    GiftCode,
    PointTransaction,
    Ticket,
    WalletTransaction,
    utcnow,
)
from app.services.catalog_service import create_category, create_product
from app.services.coupon_service import create_coupon
from app.services.ops_scheduler import (
    build_daily_digest_text,
    expire_stale_pending_deposits,
    maybe_send_daily_digest,
    run_ops_cycle,
    run_sqlite_rolling_backup,
    start_ops_scheduler_loop,
)
from app.services.order_service import checkout_items, refund_order
from app.services.payment_service import (
    approve_deposit,
    attach_receipt_to_deposit,
    create_deposit,
    reject_deposit,
)
from app.services.pricing_service import (
    GiftCodeError,
    create_gift_codes_batch,
    disable_gift_code,
    get_products_tiers_map,
    list_gift_codes,
    list_product_price_tiers,
    redeem_gift_code,
    resolve_unit_price,
    set_product_price_tiers,
)
from app.services.settings_service import get_setting, set_setting
from app.services.stock_service import bulk_import_stock
from app.services.user_service import adjust_wallet_balance, get_or_create_user


# ---------------------------------------------------------------------------
# 1. Additive Schema Verification
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_pro_ops_tables_and_constraints_exist(db_session: AsyncSession) -> None:
    conn = await db_session.connection()

    def _inspect_schema(sync_conn):
        insp = inspect(sync_conn)
        tables = set(insp.get_table_names())
        tier_uqs = {
            uq["name"] for uq in insp.get_unique_constraints("product_price_tiers")
        }
        gift_cols = {c["name"] for c in insp.get_columns("gift_codes")}
        return tables, tier_uqs, gift_cols

    tables, tier_uqs, gift_cols = await conn.run_sync(_inspect_schema)
    assert {"product_price_tiers", "gift_codes"}.issubset(tables)
    assert "uq_price_tier_prod_qty" in tier_uqs
    assert {
        "id",
        "code",
        "reward_type",
        "reward_value",
        "note",
        "redeemed_by",
        "redeemed_at",
        "expires_at",
        "is_active",
        "created_at",
    }.issubset(gift_cols)


# ---------------------------------------------------------------------------
# 2. Wholesale / Bulk Tier Pricing & Checkout Integration
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_price_tiers_crud_validation_boundaries_and_map(
    db_session: AsyncSession,
) -> None:
    cat = await create_category(db_session, name="Bulk Accounts", emoji="📦")
    p1 = await create_product(
        db_session,
        category_id=cat.id,
        name="Proxy IPv4",
        price=100_000,
        max_qty=100,
    )
    p2 = await create_product(
        db_session,
        category_id=cat.id,
        name="No-Tier Item",
        price=50_000,
    )

    # Validation errors
    with pytest.raises(ValueError):
        await set_product_price_tiers(db_session, 999999, [(5, 80_000)])
    with pytest.raises(ValueError):
        await set_product_price_tiers(db_session, p1.id, [(1, 90_000)])
    with pytest.raises(ValueError):
        await set_product_price_tiers(db_session, p1.id, [(5, -100)])
    with pytest.raises(ValueError):
        await set_product_price_tiers(db_session, p1.id, [(True, 50_000)])  # type: ignore[list-item]

    # Set unsorted & duplicate min_qty -> deduplicated and ordered ASC
    tiers = await set_product_price_tiers(
        db_session,
        p1.id,
        [(20, 70_000), (5, 92_000), (5, 85_000), (10, 80_000)],
    )
    assert [(t.min_qty, t.unit_price) for t in tiers] == [
        (5, 85_000),
        (10, 80_000),
        (20, 70_000),
    ]

    listed = await list_product_price_tiers(db_session, p1.id)
    assert [(t.min_qty, t.unit_price) for t in listed] == [
        (5, 85_000),
        (10, 80_000),
        (20, 70_000),
    ]

    # Boundary resolution: qty=1, 4, 5, 9, 10, 19, 20, 50
    price_1, tier_1 = await resolve_unit_price(db_session, p1, 1)
    assert price_1 == 100_000 and tier_1 is None

    price_4, tier_4 = await resolve_unit_price(db_session, p1, 4)
    assert price_4 == 100_000 and tier_4 is None

    price_5, tier_5 = await resolve_unit_price(db_session, p1, 5)
    assert price_5 == 85_000 and tier_5 is not None and tier_5.min_qty == 5

    price_9, tier_9 = await resolve_unit_price(db_session, p1, 9)
    assert price_9 == 85_000 and tier_9 is not None and tier_9.min_qty == 5

    price_10, tier_10 = await resolve_unit_price(db_session, p1, 10)
    assert price_10 == 80_000 and tier_10 is not None and tier_10.min_qty == 10

    price_20, tier_20 = await resolve_unit_price(db_session, p1, 20)
    assert price_20 == 70_000 and tier_20 is not None and tier_20.min_qty == 20

    price_50, tier_50 = await resolve_unit_price(db_session, p1, 50)
    assert price_50 == 70_000 and tier_50 is not None and tier_50.min_qty == 20

    # Product without tiers always resolves to base price
    assert await resolve_unit_price(db_session, p2, 10) == (50_000, None)

    # Batch map
    assert await get_products_tiers_map(db_session, []) == {}
    tmap = await get_products_tiers_map(db_session, [p1.id, p2.id])
    assert len(tmap[p1.id]) == 3
    assert tmap[p2.id] == []

    # Guard: if base price drops below tier unit_price, never overcharge buyer
    p1.price = 82_000
    await db_session.flush()
    eff_low, matched_low = await resolve_unit_price(db_session, p1, 5)
    assert eff_low == 82_000 and matched_low is None
    eff_cheaper, matched_cheaper = await resolve_unit_price(db_session, p1, 10)
    assert eff_cheaper == 80_000 and matched_cheaper is not None and matched_cheaper.min_qty == 10

    # Replace existing tiers & clear with empty list
    replaced = await set_product_price_tiers(db_session, p1.id, [(3, 60_000)])
    assert [(t.min_qty, t.unit_price) for t in replaced] == [(3, 60_000)]

    cleared = await set_product_price_tiers(db_session, p1.id, [])
    assert cleared == []
    assert await list_product_price_tiers(db_session, p1.id) == []


@pytest.mark.asyncio
async def test_checkout_applies_bulk_tier_with_vip_and_coupon_and_preserves_non_tiered(
    db_session: AsyncSession,
) -> None:
    buyer, _ = await get_or_create_user(
        db_session, tg_id=61001, username="bulk_buyer", full_name="Bulk Buyer"
    )
    await adjust_wallet_balance(
        db_session,
        user_id=buyer.id,
        delta=5_000_000,
        tx_type="deposit",
        description="Seed balance",
    )
    # Gold VIP tier (total_spent >= 2,000,000 -> 5% discount)
    buyer.total_spent = 2_000_000
    await db_session.flush()

    cat = await create_category(db_session, name="Wholesale Keys", emoji="🔑")
    tiered = await create_product(
        db_session,
        category_id=cat.id,
        name="Bulk Key",
        price=100_000,
        max_qty=50,
    )
    plain = await create_product(
        db_session,
        category_id=cat.id,
        name="Standard Key",
        price=40_000,
        max_qty=50,
    )
    await bulk_import_stock(
        db_session, tiered.id, "\n".join(f"BKEY-{i}" for i in range(1, 40))
    )
    await bulk_import_stock(
        db_session, plain.id, "\n".join(f"SKEY-{i}" for i in range(1, 20))
    )

    await set_product_price_tiers(db_session, tiered.id, [(5, 80_000), (20, 65_000)])
    await create_coupon(
        db_session,
        code="BULK10",
        discount_type="percent",
        discount_value=10,
        min_order_amount=300_000,
    )

    # Buy qty=5 of tiered (5 * 80,000 = 400,000) + qty=2 of plain (2 * 40,000 = 80,000)
    # Subtotal = 480,000; Gold VIP 5% = 24,000; Coupon 10% = 48,000; Total discount = 72,000; Final = 408,000
    res = await checkout_items(
        db_session,
        user_id=buyer.id,
        items_spec=[(tiered.id, 2), (tiered.id, 3), (plain.id, 2)],
        coupon_code="BULK10",
    )
    assert res.order.subtotal == 480_000
    assert res.vip_tier_key == "gold"
    assert res.vip_discount == 24_000
    assert res.order.discount_amount == 72_000
    assert res.order.total_amount == 408_000

    items_by_pid = {it.product_id: it for it in res.items}
    assert items_by_pid[tiered.id].unit_price == 80_000
    assert items_by_pid[tiered.id].quantity == 5
    assert items_by_pid[tiered.id].line_total == 400_000
    assert items_by_pid[plain.id].unit_price == 40_000
    assert items_by_pid[plain.id].quantity == 2
    assert items_by_pid[plain.id].line_total == 80_000

    # Buy qty=20 of tiered -> hits 65,000/unit tier (20 * 65,000 = 1,300,000; VIP 5% = 65,000; total = 1,235,000)
    res_20 = await checkout_items(
        db_session,
        user_id=buyer.id,
        items_spec=[(tiered.id, 20)],
    )
    assert res_20.order.subtotal == 1_300_000
    assert res_20.items[0].unit_price == 65_000
    assert res_20.items[0].line_total == 1_300_000
    assert res_20.vip_discount == 65_000
    assert res_20.order.total_amount == 1_235_000


# ---------------------------------------------------------------------------
# 3. Prepaid Gift Codes (Batch Gen, Atomic Redeem, Race & Edge Guards)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_gift_codes_batch_redemption_ledger_and_guards(
    db_session: AsyncSession,
) -> None:
    u1, _ = await get_or_create_user(
        db_session, tg_id=62001, username="gift_u1", full_name="Gift U1"
    )
    u2, _ = await get_or_create_user(
        db_session, tg_id=62002, username="gift_u2", full_name="Gift U2"
    )

    # Validation checks
    with pytest.raises(GiftCodeError):
        await create_gift_codes_batch(
            db_session, count=0, reward_type="balance", reward_value=50_000
        )
    with pytest.raises(GiftCodeError):
        await create_gift_codes_batch(
            db_session, count=101, reward_type="balance", reward_value=50_000
        )
    with pytest.raises(GiftCodeError):
        await create_gift_codes_batch(
            db_session, count=1, reward_type="gold", reward_value=50_000
        )
    with pytest.raises(GiftCodeError):
        await create_gift_codes_batch(
            db_session, count=1, reward_type="balance", reward_value=0
        )

    # Batch generate balance & points gift codes
    bal_codes = await create_gift_codes_batch(
        db_session,
        count=5,
        reward_type="balance",
        reward_value=50_000,
        prefix="vip!",
        note="Event May",
    )
    pts_codes = await create_gift_codes_batch(
        db_session,
        count=3,
        reward_type="points",
        reward_value=25,
        prefix="PTS",
        note="Loyalty bonus",
    )

    assert len(bal_codes) == 5
    assert len({c.code for c in bal_codes}) == 5
    for c in bal_codes:
        assert re.match(r"^VIP-[A-Z0-9]{4}-[A-Z0-9]{4}$", c.code)
        assert c.reward_type == "balance"
        assert c.reward_value == 50_000
        assert c.is_active is True
        assert c.redeemed_by is None

    for c in pts_codes:
        assert re.match(r"^PTS-[A-Z0-9]{4}-[A-Z0-9]{4}$", c.code)
        assert c.reward_type == "points"
        assert c.reward_value == 25

    # Redeem balance gift code with lowercase & surrounding spaces
    target_bal = bal_codes[0]
    gc_out, u1_after = await redeem_gift_code(
        db_session, user_id=u1.id, code=f"  {target_bal.code.lower()}  "
    )
    assert gc_out.redeemed_by == u1.id
    assert gc_out.redeemed_at is not None
    assert u1_after.balance == 50_000
    assert u1_after.total_deposited == 0  # promotional credit, not bank deposit

    wtx = (
        await db_session.execute(
            select(WalletTransaction).where(
                WalletTransaction.user_id == u1.id,
                WalletTransaction.tx_type == "gift_code",
            )
        )
    ).scalar_one()
    assert wtx.amount == 50_000
    assert wtx.reference_code == target_bal.code

    # Double-redeem rejection (same user and another user)
    with pytest.raises(GiftCodeError):
        await redeem_gift_code(db_session, user_id=u1.id, code=target_bal.code)
    with pytest.raises(GiftCodeError):
        await redeem_gift_code(db_session, user_id=u2.id, code=target_bal.code)

    # Redeem points gift code
    target_pts = pts_codes[0]
    gc_pts, u2_after = await redeem_gift_code(
        db_session, user_id=u2.id, code=target_pts.code
    )
    assert gc_pts.redeemed_by == u2.id
    assert u2_after.points == 25
    assert u2_after.total_points_earned == 25

    ptx = (
        await db_session.execute(
            select(PointTransaction).where(
                PointTransaction.user_id == u2.id,
                PointTransaction.tx_type == "gift_code",
            )
        )
    ).scalar_one()
    assert ptx.points == 25
    assert ptx.reference_code == target_pts.code

    # Disabled code rejected
    disabled_gc = bal_codes[1]
    assert await disable_gift_code(db_session, disabled_gc.id) is True
    assert await disable_gift_code(db_session, 999999) is False
    with pytest.raises(GiftCodeError):
        await redeem_gift_code(db_session, user_id=u1.id, code=disabled_gc.code)

    # Expired code rejected (including naive SQLite UTC datetime)
    expired_codes = await create_gift_codes_batch(
        db_session,
        count=1,
        reward_type="balance",
        reward_value=10_000,
        expires_at=utcnow() - timedelta(minutes=5),
    )
    # Simulate naive datetime returned from SQLite
    expired_codes[0].expires_at = datetime(2020, 1, 1, 0, 0, 0)
    await db_session.flush()
    with pytest.raises(GiftCodeError):
        await redeem_gift_code(db_session, user_id=u1.id, code=expired_codes[0].code)

    # Non-existent code rejected
    with pytest.raises(GiftCodeError):
        await redeem_gift_code(db_session, user_id=u1.id, code="NOPE-0000-0000")

    # Listing filter check: total = 5 + 3 + 1 = 9; redeemed = 2; disabled = 1; active unused = 6
    all_list = await list_gift_codes(db_session, status="all", limit=50)
    unused_list = await list_gift_codes(db_session, status="unused", limit=50)
    redeemed_list = await list_gift_codes(db_session, status="redeemed", limit=50)
    assert len(all_list) == 9
    assert len(redeemed_list) == 2
    assert len(unused_list) == 6
    assert all(gc.redeemed_user is not None for gc in redeemed_list)


@pytest.mark.asyncio
async def test_gift_code_atomic_concurrent_redemption_race(tmp_path: Path) -> None:
    """Two concurrent sessions racing to redeem one gift code: strictly one wins."""
    db_file = tmp_path / "gift_race.db"
    engine, factory = create_engine_and_factory(
        f"sqlite+aiosqlite:///{db_file.as_posix()}"
    )
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with factory() as s0:
            u1, _ = await get_or_create_user(
                s0, tg_id=63001, username="race_g1", full_name="Race G1"
            )
            u2, _ = await get_or_create_user(
                s0, tg_id=63002, username="race_g2", full_name="Race G2"
            )
            codes = await create_gift_codes_batch(
                s0,
                count=1,
                reward_type="balance",
                reward_value=100_000,
                prefix="RACE",
                expires_at=utcnow() + timedelta(days=1),
            )
            await s0.commit()
            u1_id, u2_id, code_str = u1.id, u2.id, codes[0].code

        async def _attempt(uid: int) -> str:
            async with factory() as sx:
                try:
                    await redeem_gift_code(sx, user_id=uid, code=code_str)
                    await sx.commit()
                    return "ok"
                except GiftCodeError:
                    await sx.rollback()
                    return "err"

        outcomes = await asyncio.gather(_attempt(u1_id), _attempt(u2_id))
        assert sorted(outcomes) == ["err", "ok"]

        async with factory() as check_s:
            gc = (
                await check_s.execute(select(GiftCode).where(GiftCode.code == code_str))
            ).scalar_one()
            assert gc.redeemed_by in (u1_id, u2_id)
            u1_row = await check_s.get(type(u1), u1_id)
            u2_row = await check_s.get(type(u2), u2_id)
            assert u1_row is not None and u2_row is not None
            assert int(u1_row.balance) + int(u2_row.balance) == 100_000
    finally:
        await engine.dispose()


# ---------------------------------------------------------------------------
# 4. Automated Production Ops Scheduler
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_expire_stale_pending_deposits_preserves_recent_and_receipted(
    db_session: AsyncSession,
) -> None:
    user, _ = await get_or_create_user(
        db_session, tg_id=64001, username="dep_ops", full_name="Dep Ops"
    )
    now = utcnow()

    dep_stale_no_receipt = await create_deposit(db_session, user_id=user.id, amount=50_000)
    dep_stale_empty_receipt = await create_deposit(db_session, user_id=user.id, amount=60_000)
    dep_stale_with_receipt = await create_deposit(db_session, user_id=user.id, amount=70_000)
    dep_recent_no_receipt = await create_deposit(db_session, user_id=user.id, amount=80_000)
    dep_old_approved = await create_deposit(db_session, user_id=user.id, amount=90_000)
    dep_old_rejected = await create_deposit(db_session, user_id=user.id, amount=100_000)

    await attach_receipt_to_deposit(
        db_session, dep_stale_with_receipt.id, receipt_file_id="PHOTO_FILE_123"
    )
    await approve_deposit(db_session, dep_old_approved.id, actual_amount=90_000)
    await reject_deposit(db_session, dep_old_rejected.id, note="Bad proof")

    old_ts = now - timedelta(minutes=45)
    dep_stale_no_receipt.created_at = old_ts
    dep_stale_empty_receipt.created_at = old_ts
    dep_stale_empty_receipt.receipt_file_id = ""
    dep_stale_with_receipt.created_at = old_ts
    dep_recent_no_receipt.created_at = now - timedelta(minutes=10)
    dep_old_approved.created_at = old_ts
    dep_old_rejected.created_at = old_ts
    await db_session.flush()

    expired_count = await expire_stale_pending_deposits(db_session, older_than_minutes=30)
    assert expired_count == 2

    for dep in (
        dep_stale_no_receipt,
        dep_stale_empty_receipt,
        dep_stale_with_receipt,
        dep_recent_no_receipt,
        dep_old_approved,
        dep_old_rejected,
    ):
        await db_session.refresh(dep)

    assert dep_stale_no_receipt.status == "expired"
    assert dep_stale_no_receipt.processed_at is not None
    assert dep_stale_empty_receipt.status == "expired"
    assert dep_stale_empty_receipt.processed_at is not None
    assert dep_stale_with_receipt.status == "pending"  # receipt photo preserved!
    assert dep_recent_no_receipt.status == "pending"  # < 30 mins preserved!
    assert dep_old_approved.status == "approved"
    assert dep_old_rejected.status == "rejected"

    # Running a second time is a no-op
    assert await expire_stale_pending_deposits(db_session, older_than_minutes=30) == 0


@pytest.mark.asyncio
async def test_sqlite_rolling_backup_wal_safe_and_retention_pruning(
    tmp_path: Path,
) -> None:
    # Skips non-SQLite and :memory: URLs safely
    assert run_sqlite_rolling_backup("postgresql+asyncpg://u:p@localhost/db", tmp_path) is None
    assert run_sqlite_rolling_backup("sqlite+aiosqlite:///:memory:", tmp_path) is None
    assert (
        run_sqlite_rolling_backup(
            f"sqlite+aiosqlite:///{(tmp_path / 'does_not_exist.db').as_posix()}",
            tmp_path,
        )
        is None
    )

    # Create a real WAL-mode SQLite DB with committed data
    db_file = tmp_path / "live_shop.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    engine, factory = create_engine_and_factory(db_url)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with factory() as s:
            await get_or_create_user(
                s, tg_id=65001, username="backup_user", full_name="Backup User"
            )
            await s.commit()

        backup_dir = tmp_path / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)

        today_vn = datetime.now(VN_TZ).date()
        recent_old = backup_dir / f"shop_{(today_vn - timedelta(days=2)).isoformat()}.db"
        expired_old_1 = backup_dir / f"shop_{(today_vn - timedelta(days=7)).isoformat()}.db"
        expired_old_2 = backup_dir / f"shop_{(today_vn - timedelta(days=15)).isoformat()}.db"
        unrelated = backup_dir / "keep_me.txt"
        for p in (recent_old, expired_old_1, expired_old_2, unrelated):
            p.write_text("placeholder", encoding="utf-8")

        # Also test mtime-based pruning on a nominally recent file backdated 20 days
        backdated = backup_dir / f"shop_{(today_vn - timedelta(days=1)).isoformat()}.db"
        backdated.write_text("old mtime", encoding="utf-8")
        old_epoch = (datetime.now(VN_TZ) - timedelta(days=20)).timestamp()
        os.utime(backdated, (old_epoch, old_epoch))

        snapshot_path = run_sqlite_rolling_backup(
            db_url, backup_dir=backup_dir, retain_days=7
        )
        assert snapshot_path is not None
        assert snapshot_path.exists()
        assert snapshot_path.name == f"shop_{today_vn.isoformat()}.db"

        # Verify snapshot is a real readable SQLite database containing our user row
        conn = sqlite3.connect(str(snapshot_path))
        try:
            row = conn.execute(
                "SELECT tg_id, username FROM users WHERE tg_id = 65001"
            ).fetchone()
            assert row == (65001, "backup_user")
        finally:
            conn.close()

        # Verify retention pruning
        assert recent_old.exists()
        assert unrelated.exists()
        assert not expired_old_1.exists()
        assert not expired_old_2.exists()
        assert not backdated.exists()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_daily_digest_formatting_schedule_and_idempotency(
    db_session: AsyncSession,
) -> None:
    await set_setting(db_session, "shop_name", "Shop <Pro> & Co")

    # Anchor test day in VN timezone (2026-06-15)
    report_day = "2026-06-15"
    day_mid_utc = datetime(2026, 6, 15, 14, 0, 0, tzinfo=VN_TZ).astimezone(timezone.utc)
    prev_day_utc = datetime(2026, 6, 14, 14, 0, 0, tzinfo=VN_TZ).astimezone(timezone.utc)

    u_today, _ = await get_or_create_user(
        db_session, tg_id=66001, username="dig_u1", full_name="Digest U1"
    )
    u_today.created_at = day_mid_utc
    await adjust_wallet_balance(
        db_session, user_id=u_today.id, delta=1_000_000, tx_type="deposit", description="Init"
    )

    cat = await create_category(db_session, name="Ops Cat", emoji="📦")
    dig_low = await create_product(
        db_session, category_id=cat.id, name="Key <Low>", price=100_000, product_type="digital_auto"
    )
    svc = await create_product(
        db_session, category_id=cat.id, name="Manual Pro", price=150_000, product_type="manual_service"
    )
    await bulk_import_stock(db_session, dig_low.id, "L1\nL2\nL3")

    # 1 completed digital order today (100k) + 1 pending manual order today (150k) + 1 refunded order (excluded)
    o_auto = (await checkout_items(db_session, user_id=u_today.id, items_spec=[(dig_low.id, 1)])).order
    o_auto.created_at = day_mid_utc
    o_man = (
        await checkout_items(
            db_session, user_id=u_today.id, items_spec=[(svc.id, 1)], customer_note="note"
        )
    ).order
    o_man.created_at = day_mid_utc
    o_ref = (await checkout_items(db_session, user_id=u_today.id, items_spec=[(dig_low.id, 1)])).order
    o_ref.created_at = day_mid_utc
    await refund_order(db_session, o_ref.id, reason="Refunded")

    # Yesterday's order should not count toward today's revenue
    o_prev = (await checkout_items(db_session, user_id=u_today.id, items_spec=[(dig_low.id, 1)])).order
    o_prev.created_at = prev_day_utc

    # Approved deposit today (250k) + pending deposit
    d_ok = await create_deposit(db_session, user_id=u_today.id, amount=250_000)
    await approve_deposit(db_session, d_ok.id, actual_amount=250_000)
    d_ok.processed_at = day_mid_utc
    await create_deposit(db_session, user_id=u_today.id, amount=50_000)

    # Open ticket
    db_session.add(
        Ticket(
            ticket_code="TK-DIG-1",
            user_id=u_today.id,
            subject="Need help",
            status="open",
            created_at=day_mid_utc,
            updated_at=day_mid_utc,
        )
    )
    await db_session.flush()

    text = await build_daily_digest_text(db_session, report_day)
    assert "15/06/2026" in text
    assert "Shop &lt;Pro&gt; &amp; Co" in text
    assert "250.000đ" in text  # revenue (100k + 150k) and approved deposits (250k)
    assert "Key &lt;Low&gt;" in text  # low-stock product escaped & listed
    assert "<b>2</b>" in text  # orders today = 2
    assert "<b>1</b>" in text  # pending orders / pending deposits / open tickets / low stock

    # Mock bot and verify schedule & idempotency
    fake_bot = AsyncMock()
    fake_bot.send_message = AsyncMock()

    # Before digest hour (21:59 VN) -> skip
    sent_early = await maybe_send_daily_digest(
        db_session,
        fake_bot,
        now_vn=datetime(2026, 6, 15, 21, 59, tzinfo=VN_TZ),
        digest_hour=22,
    )
    assert sent_early is False
    fake_bot.send_message.assert_not_awaited()

    # Bot is None at >= 22:00 VN -> skip cleanly without marking sent
    sent_no_bot = await maybe_send_daily_digest(
        db_session,
        None,
        now_vn=datetime(2026, 6, 15, 22, 0, tzinfo=VN_TZ),
        digest_hour=22,
    )
    assert sent_no_bot is False
    assert await get_setting(db_session, "last_daily_digest_date", "") == ""

    # At 22:00 VN with bot -> fires once
    sent_first = await maybe_send_daily_digest(
        db_session,
        fake_bot,
        now_vn=datetime(2026, 6, 15, 22, 0, tzinfo=VN_TZ),
        digest_hour=22,
    )
    assert sent_first is True
    assert fake_bot.send_message.await_count == 1
    assert await get_setting(db_session, "last_daily_digest_date", "") == "2026-06-15"

    # Second call same day (23:15 VN) -> idempotent, does NOT send again
    sent_second = await maybe_send_daily_digest(
        db_session,
        fake_bot,
        now_vn=datetime(2026, 6, 15, 23, 15, tzinfo=VN_TZ),
        digest_hour=22,
    )
    assert sent_second is False
    assert fake_bot.send_message.await_count == 1

    # Next day at 22:05 VN -> sends again
    sent_next_day = await maybe_send_daily_digest(
        db_session,
        fake_bot,
        now_vn=datetime(2026, 6, 16, 22, 5, tzinfo=VN_TZ),
        digest_hour=22,
    )
    assert sent_next_day is True
    assert fake_bot.send_message.await_count == 2
    assert await get_setting(db_session, "last_daily_digest_date", "") == "2026-06-16"


@pytest.mark.asyncio
async def test_run_ops_cycle_and_scheduler_loop_resilience(
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.config import get_settings

    # Ensure isolated in-memory DATABASE_URL (immune to prior tests mutating env)
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
    get_settings.cache_clear()

    # Single cycle against active in-memory DB runs cleanly
    summary = await run_ops_cycle(bot=None, backup_dir=tmp_path / "backups")
    assert summary["expired_deposits"] == 0
    assert summary["digest_sent"] is False
    assert summary["backup_path"] is None

    # Scheduler loop survives exceptions and cancels cleanly
    call_count = 0

    async def _flaky_cycle(_bot=None):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise RuntimeError("transient db error")
        return {"expired_deposits": 0, "digest_sent": False, "backup_path": None}

    monkeypatch.setattr("app.services.ops_scheduler.run_ops_cycle", _flaky_cycle)

    task = start_ops_scheduler_loop(bot=None, interval_seconds=0.02)
    await asyncio.sleep(0.08)
    assert not task.done()
    assert call_count >= 2  # kept running after RuntimeError!

    task.cancel()
    await task  # exits cleanly on CancelledError
    assert task.done()
    get_settings.cache_clear()
