from __future__ import annotations

import ast
import string
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers import cart as cart_handlers
from app.bot.handlers import orders as orders_handlers
from app.bot.handlers import tickets as tickets_handlers
from app.bot.handlers import wallet as wallet_handlers
from app.bot.handlers.orders import BuyerOrderStates
from app.bot.i18n.buyer import BUYER_MESSAGES, tb
from app.bot.loader import create_dispatcher
from app.bot.states import WalletStates
from app.models import CartItem, Deposit, Order, StockItem, Ticket, utcnow
from app.services.cart_service import add_to_cart, get_cart_summary
from app.services.catalog_service import create_category, create_product
from app.services.order_service import checkout_items, refund_order
from app.services.payment_service import approve_deposit, create_deposit
from app.services.settings_service import set_setting
from app.services.stock_service import bulk_import_stock
from app.services.ticket_service import create_ticket, get_ticket_by_id
from app.services.user_service import adjust_wallet_balance, get_or_create_user


# --- Test Harness Helpers ---

DEFAULT_SHOP_SETTINGS: dict[str, str] = {
    "bank_id": "MB",
    "bank_account_no": "0123456789",
    "bank_account_name": "NGUYEN VAN A",
    "payment_prefix": "NAP",
    "min_deposit_amount": "10000",
    "support_username": "shop_support",
}


def _make_fsm(user_id: int = 500001, chat_id: int = 500001) -> FSMContext:
    storage = MemoryStorage()
    key = StorageKey(bot_id=123456, chat_id=chat_id, user_id=user_id)
    return FSMContext(storage=storage, key=key)


def _make_bot() -> SimpleNamespace:
    return SimpleNamespace(
        id=123456,
        send_message=AsyncMock(),
        send_photo=AsyncMock(),
    )


def _make_message(
    *,
    text: str | None = None,
    user_id: int = 500001,
    bot: SimpleNamespace | None = None,
    photo: list[SimpleNamespace] | None = None,
) -> MagicMock:
    bot_obj = bot or _make_bot()
    msg = MagicMock(spec=Message)
    msg.text = text
    msg.caption = None
    msg.photo = photo or []
    msg.from_user = SimpleNamespace(id=user_id, username=f"u{user_id}", full_name=f"User {user_id}")
    msg.bot = bot_obj
    msg.answer = AsyncMock()
    msg.answer_document = AsyncMock()
    msg.answer_photo = AsyncMock()
    msg.edit_text = AsyncMock()
    msg.edit_caption = AsyncMock()
    return msg


def _make_callback(
    data: str,
    *,
    user_id: int = 500001,
    bot: SimpleNamespace | None = None,
    with_photo: bool = False,
) -> MagicMock:
    bot_obj = bot or _make_bot()
    photo_list = [SimpleNamespace(file_id="ph_1")] if with_photo else []
    msg = _make_message(
        text=None if with_photo else "previous",
        user_id=user_id,
        bot=bot_obj,
        photo=photo_list,
    )
    cb = MagicMock(spec=CallbackQuery)
    cb.data = data
    cb.from_user = SimpleNamespace(id=user_id, username=f"u{user_id}", full_name=f"User {user_id}")
    cb.bot = bot_obj
    cb.message = msg
    cb.answer = AsyncMock()
    return cb


def _flatten_callbacks(markup) -> list[str]:
    return [
        btn.callback_data
        for row in markup.inline_keyboard
        for btn in row
        if btn.callback_data is not None
    ]


def _flatten_texts(markup) -> list[str]:
    return [btn.text for row in markup.inline_keyboard for btn in row]


def _last_rendered(cb: MagicMock) -> tuple[str, object]:
    """Extracts (text, reply_markup) from either edit_text or answer on callback.message."""
    if cb.message.edit_text.await_count:
        kwargs = cb.message.edit_text.await_args.kwargs
        args = cb.message.edit_text.await_args.args
        text = kwargs.get("text", args[0] if args else "")
        return text, kwargs.get("reply_markup")
    if cb.message.edit_caption.await_count:
        kwargs = cb.message.edit_caption.await_args.kwargs
        return kwargs.get("caption", ""), kwargs.get("reply_markup")
    if cb.message.answer_photo.await_count:
        kwargs = cb.message.answer_photo.await_args.kwargs
        return kwargs.get("caption", ""), kwargs.get("reply_markup")
    kwargs = cb.message.answer.await_args.kwargs
    args = cb.message.answer.await_args.args
    text = kwargs.get("text", args[0] if args else "")
    return text, kwargs.get("reply_markup")


# --- 1. Bilingual i18n Completeness & AST Audit ---

def test_bilingual_buyer_i18n_completeness_and_ast_usage() -> None:
    formatter = string.Formatter()
    assert len(BUYER_MESSAGES) >= 35

    for key, entry in BUYER_MESSAGES.items():
        assert "vi" in entry and "en" in entry, f"Missing locale for {key}"
        assert entry["vi"].strip() and entry["en"].strip(), f"Empty string for {key}"
        vi_fields = {fld for _, fld, _, _ in formatter.parse(entry["vi"]) if fld is not None}
        en_fields = {fld for _, fld, _, _ in formatter.parse(entry["en"]) if fld is not None}
        assert vi_fields == en_fields, f"Placeholder mismatch in {key}: {vi_fields} vs {en_fields}"

    assert "Lookup Order Code" in tb("kb_order_search", "en-US")
    assert "Tra cứu mã đơn" in tb("kb_order_search", "fr")
    assert tb("nonexistent_buyer_key_xyz", "en") == "nonexistent_buyer_key_xyz"

    root = Path(__file__).resolve().parent.parent.parent
    files = (
        "app/bot/keyboards/buyer.py",
        "app/bot/handlers/orders.py",
        "app/bot/handlers/cart.py",
        "app/bot/handlers/wallet.py",
        "app/bot/handlers/tickets.py",
    )
    for rel in files:
        tree = ast.parse((root / rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "tb"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
            ):
                k = node.args[0].value
                assert k in BUYER_MESSAGES, f"Unknown tb key {k!r} in {rel}:{node.lineno}"
                expected = {
                    fld for _, fld, _, _ in formatter.parse(BUYER_MESSAGES[k]["vi"]) if fld is not None
                }
                given = {kw.arg for kw in node.keywords if kw.arg and kw.arg != "lang"}
                assert expected == given, f"Kwargs mismatch for {k} in {rel}:{node.lineno}"


# --- 2. Dispatcher Router Loading & Callback Ordering ---

@pytest.mark.asyncio
async def test_dispatcher_loads_buyer_routers_and_order_handler_precedence() -> None:
    dp = orders_handlers.router.parent_router
    created_here = False
    if dp is None:
        dp = create_dispatcher()
        created_here = True
    try:
        router_names = [r.name for r in dp.sub_routers]
        for name in ("cart", "wallet", "orders", "tickets"):
            assert name in router_names
    finally:
        if created_here:
            for r in list(dp.sub_routers):
                r._parent_router = None

    # Ensure ord:reorder: handler is registered before ord:<id> detail handler
    cb_handlers = [h.callback.__name__ for h in orders_handlers.router.callback_query.handlers]
    assert cb_handlers.index("cb_order_reorder") < cb_handlers.index("cb_order_detail")

    # buyer:noop silences loading spinner cleanly without alert
    cb = _make_callback("buyer:noop")
    await orders_handlers.cb_buyer_noop(cb)
    cb.answer.assert_awaited_once_with()


# --- 3. Orders: Pagination, Status Filtering & Bounds Clamping ---

@pytest.mark.asyncio
async def test_orders_pagination_filtering_and_bounds_clamping(db_session: AsyncSession) -> None:
    buyer_a, _ = await get_or_create_user(db_session, tg_id=61001, username="buyera", full_name="Buyer A")
    buyer_b, _ = await get_or_create_user(db_session, tg_id=61002, username="buyerb", full_name="Buyer B")
    await adjust_wallet_balance(db_session, buyer_a.id, 1_000_000, "deposit", "seed")
    await adjust_wallet_balance(db_session, buyer_b.id, 500_000, "deposit", "seed")

    cat = await create_category(db_session, "Accounts")
    p_dig = await create_product(db_session, category_id=cat.id, name="VPN Key", price=10000)
    p_man = await create_product(
        db_session,
        category_id=cat.id,
        name="Upgrade Service",
        price=20000,
        product_type="manual_service",
    )
    await bulk_import_stock(db_session, p_dig.id, "\n".join(f"KEY-{i}" for i in range(15)))

    # Buyer A: 5 completed, 2 pending (1 marked processing), 2 refunded -> total 9 orders
    completed_ids = []
    for _ in range(7):
        res = await checkout_items(db_session, user_id=buyer_a.id, items_spec=[(p_dig.id, 1)])
        completed_ids.append(res.order.id)
    # Refund 2 of them
    await refund_order(db_session, completed_ids[0], reason="test refund 1")
    await refund_order(db_session, completed_ids[1], reason="test refund 2")
    # 2 manual orders (1 pending, 1 processing)
    m1 = await checkout_items(db_session, user_id=buyer_a.id, items_spec=[(p_man.id, 1)], customer_note="n1")
    m2 = await checkout_items(db_session, user_id=buyer_a.id, items_spec=[(p_man.id, 1)], customer_note="n2")
    m2.order.status = "processing"
    await db_session.flush()

    # Buyer B: 2 orders (must never appear in Buyer A's list)
    await checkout_items(db_session, user_id=buyer_b.id, items_spec=[(p_dig.id, 1)])
    await checkout_items(db_session, user_id=buyer_b.id, items_spec=[(p_dig.id, 1)])

    fsm = _make_fsm(buyer_a.tg_id)

    # 1) Backwards-compatible orders:list -> page 0, 6 items, total 9, 2 pages
    cb_list = _make_callback("orders:list", user_id=buyer_a.tg_id)
    await orders_handlers.cb_orders_list(cb_list, fsm, db_session, buyer_a, "vi")
    cb_list.answer.assert_awaited_once()
    text, kb = _last_rendered(cb_list)
    cbs = _flatten_callbacks(kb)
    ord_cbs = [c for c in cbs if c.startswith("ord:") and not c.startswith("ord:reorder:")]
    assert len(ord_cbs) == 6
    assert "(9)" in text and "1/2" in text
    assert "orders:p:all:1" in cbs
    assert "orders:search" in cbs

    # 2) Page 1 -> remaining 3 items
    cb_p1 = _make_callback("orders:p:all:1", user_id=buyer_a.tg_id)
    await orders_handlers.cb_orders_paginated(cb_p1, fsm, db_session, buyer_a, "vi")
    cb_p1.answer.assert_awaited_once()
    text1, kb1 = _last_rendered(cb_p1)
    cbs1 = _flatten_callbacks(kb1)
    ord_cbs1 = [c for c in cbs1 if c.startswith("ord:") and not c.startswith("ord:reorder:")]
    assert len(ord_cbs1) == 3
    assert "2/2" in text1
    assert "orders:p:all:0" in cbs1

    # 3) Bounds clamping: page 999 -> page 1, page -5 -> page 0
    cb_hi = _make_callback("orders:p:all:999", user_id=buyer_a.tg_id)
    await orders_handlers.cb_orders_paginated(cb_hi, fsm, db_session, buyer_a, "vi")
    text_hi, _ = _last_rendered(cb_hi)
    assert "2/2" in text_hi

    cb_lo = _make_callback("orders:p:all:-5", user_id=buyer_a.tg_id)
    await orders_handlers.cb_orders_paginated(cb_lo, fsm, db_session, buyer_a, "vi")
    text_lo, _ = _last_rendered(cb_lo)
    assert "1/2" in text_lo

    # 4) Malformed page rejected cleanly with 1 alert
    cb_bad = _make_callback("orders:p:all:notanint", user_id=buyer_a.tg_id)
    await orders_handlers.cb_orders_paginated(cb_bad, fsm, db_session, buyer_a, "en")
    cb_bad.answer.assert_awaited_once()
    assert cb_bad.answer.await_args.kwargs.get("show_alert") is True

    # 5) Filter tabs: completed (5), pending (2: pending+processing), refunded (2)
    cb_comp = _make_callback("orders:p:completed:0", user_id=buyer_a.tg_id)
    await orders_handlers.cb_orders_paginated(cb_comp, fsm, db_session, buyer_a, "en")
    text_c, kb_c = _last_rendered(cb_comp)
    assert "(5)" in text_c
    assert len([c for c in _flatten_callbacks(kb_c) if c.startswith("ord:")]) == 5

    cb_pend = _make_callback("orders:p:pending:0", user_id=buyer_a.tg_id)
    await orders_handlers.cb_orders_paginated(cb_pend, fsm, db_session, buyer_a, "en")
    text_p, kb_p = _last_rendered(cb_pend)
    assert "(2)" in text_p
    pend_ids = {int(c.split(":")[1]) for c in _flatten_callbacks(kb_p) if c.startswith("ord:")}
    assert pend_ids == {m1.order.id, m2.order.id}

    cb_ref = _make_callback("orders:p:refunded:0", user_id=buyer_a.tg_id)
    await orders_handlers.cb_orders_paginated(cb_ref, fsm, db_session, buyer_a, "vi")
    text_r, kb_r = _last_rendered(cb_ref)
    assert "(2)" in text_r
    assert len([c for c in _flatten_callbacks(kb_r) if c.startswith("ord:")]) == 2

    # 6) Empty state for user with zero orders
    buyer_c, _ = await get_or_create_user(db_session, tg_id=61003, username="buyerc", full_name="Buyer C")
    cb_empty = _make_callback("orders:list", user_id=buyer_c.tg_id)
    await orders_handlers.cb_orders_list(cb_empty, _make_fsm(buyer_c.tg_id), db_session, buyer_c, "en")
    text_e, _ = _last_rendered(cb_empty)
    assert "no orders" in text_e.lower()


# --- 4. Orders: Lookup Ownership Isolation, Detail & 1-Tap Reorder ---

@pytest.mark.asyncio
async def test_orders_lookup_ownership_isolation_and_reorder(db_session: AsyncSession) -> None:
    buyer_a, _ = await get_or_create_user(db_session, tg_id=62001, username="owner", full_name="Owner <A>")
    buyer_b, _ = await get_or_create_user(db_session, tg_id=62002, username="other", full_name="Other B")
    await adjust_wallet_balance(db_session, buyer_a.id, 500_000, "deposit", "seed")
    await adjust_wallet_balance(db_session, buyer_b.id, 500_000, "deposit", "seed")

    cat = await create_category(db_session, "Keys")
    p_active = await create_product(db_session, category_id=cat.id, name="Key <Pro> & Plus", price=25000)
    p_oos = await create_product(db_session, category_id=cat.id, name="Rare Key", price=30000)
    p_inactive = await create_product(db_session, category_id=cat.id, name="Legacy Plan", price=15000)
    p_manual = await create_product(
        db_session,
        category_id=cat.id,
        name="Manual Boost",
        price=40000,
        product_type="manual_service",
    )
    await bulk_import_stock(db_session, p_active.id, "A1\nA2\nA3\nA4\nA5")
    await bulk_import_stock(db_session, p_oos.id, "R1")
    await bulk_import_stock(db_session, p_inactive.id, "L1")

    res_a = await checkout_items(
        db_session,
        user_id=buyer_a.id,
        items_spec=[(p_active.id, 3), (p_oos.id, 1), (p_inactive.id, 1), (p_manual.id, 1)],
        customer_note="Note <tag>",
    )
    res_b = await checkout_items(
        db_session,
        user_id=buyer_b.id,
        items_spec=[(p_active.id, 1)],
    )
    # Now p_active has only 1 stock left (5 - 3 - 1 = 1), p_oos has 0, mark p_inactive inactive
    p_inactive.is_active = False
    await db_session.flush()

    fsm_a = _make_fsm(buyer_a.tg_id)

    # Start search -> sets BuyerOrderStates.searching_code
    cb_start = _make_callback("orders:search", user_id=buyer_a.tg_id)
    await orders_handlers.cb_orders_search_start(cb_start, fsm_a, "vi")
    cb_start.answer.assert_awaited_once()
    assert await fsm_a.get_state() == BuyerOrderStates.searching_code.state

    # Lookup Buyer B's order code as Buyer A -> strictly blocked (same not-found msg)
    msg_other = _make_message(text=res_b.order.order_code, user_id=buyer_a.tg_id)
    await orders_handlers.msg_orders_search_exec(msg_other, fsm_a, db_session, buyer_a, "vi")
    sent_other = msg_other.answer.await_args.args[0]
    assert "Không tìm thấy" in sent_other
    assert res_b.order.order_code in sent_other
    # Stay in state so user can retry or cancel
    assert await fsm_a.get_state() == BuyerOrderStates.searching_code.state

    # HTML-unsafe query is escaped
    msg_xss = _make_message(text="<script>alert(1)</script>", user_id=buyer_a.tg_id)
    await orders_handlers.msg_orders_search_exec(msg_xss, fsm_a, db_session, buyer_a, "en")
    sent_xss = msg_xss.answer.await_args.args[0]
    assert "<script>" not in sent_xss
    assert "&lt;script&gt;" in sent_xss

    # Lookup own order (case-insensitive) -> clears FSM & renders detail card with reorder button
    msg_own = _make_message(text=res_a.order.order_code.lower(), user_id=buyer_a.tg_id)
    await orders_handlers.msg_orders_search_exec(msg_own, fsm_a, db_session, buyer_a, "vi")
    assert await fsm_a.get_state() is None
    detail_text = msg_own.answer.await_args.args[0]
    detail_kb = msg_own.answer.await_args.kwargs["reply_markup"]
    assert res_a.order.order_code in detail_text
    assert "&lt;Pro&gt; &amp; Plus" in detail_text
    assert "&lt;tag&gt;" in detail_text
    detail_cbs = _flatten_callbacks(detail_kb)
    assert f"ord:reorder:{res_a.order.id}" in detail_cbs
    assert f"ordtxt:{res_a.order.id}" in detail_cbs

    # Ownership guard on ord:<id> and ord:reorder:<id> and ordtxt:<id>
    cb_b_detail = _make_callback(f"ord:{res_a.order.id}", user_id=buyer_b.tg_id)
    await orders_handlers.cb_order_detail(cb_b_detail, _make_fsm(buyer_b.tg_id), db_session, buyer_b, "en")
    cb_b_detail.answer.assert_awaited_once()
    assert cb_b_detail.answer.await_args.kwargs.get("show_alert") is True

    cb_b_reorder = _make_callback(f"ord:reorder:{res_a.order.id}", user_id=buyer_b.tg_id)
    await orders_handlers.cb_order_reorder(cb_b_reorder, db_session, buyer_b, "en")
    cb_b_reorder.answer.assert_awaited_once()
    assert cb_b_reorder.answer.await_args.kwargs.get("show_alert") is True
    assert len((await get_cart_summary(db_session, buyer_b.id)).lines) == 0

    cb_b_txt = _make_callback(f"ordtxt:{res_a.order.id}", user_id=buyer_b.tg_id)
    await orders_handlers.cb_order_download_txt(cb_b_txt, db_session, buyer_b, "en")
    cb_b_txt.answer.assert_awaited_once()
    assert cb_b_txt.answer.await_args.kwargs.get("show_alert") is True

    # Valid 1-tap reorder by Buyer A:
    # - p_active clamped to 1 (available stock), p_manual added (qty 1)
    # - p_oos & p_inactive skipped
    cb_reorder = _make_callback(f"ord:reorder:{res_a.order.id}", user_id=buyer_a.tg_id)
    await orders_handlers.cb_order_reorder(cb_reorder, db_session, buyer_a, "vi")
    cb_reorder.answer.assert_awaited_once()
    reorder_text, reorder_kb = _last_rendered(cb_reorder)
    assert "cart:view" in _flatten_callbacks(reorder_kb)
    assert "&lt;Pro&gt;" in reorder_text
    assert "Manual Boost" in reorder_text
    assert "Rare Key" in reorder_text
    assert "Legacy Plan" in reorder_text

    cart_sum = await get_cart_summary(db_session, buyer_a.id)
    cart_map = {line.product.id: line.quantity for line in cart_sum.lines}
    assert cart_map == {p_active.id: 1, p_manual.id: 1}

    # Reorder when ALL items are unavailable -> alert once with show_alert=True
    p_active.is_active = False
    p_manual.is_active = False
    await db_session.flush()
    cb_none = _make_callback(f"ord:reorder:{res_a.order.id}", user_id=buyer_a.tg_id)
    await orders_handlers.cb_order_reorder(cb_none, db_session, buyer_a, "en")
    cb_none.answer.assert_awaited_once()
    assert cb_none.answer.await_args.kwargs.get("show_alert") is True


# --- 5. Cart: Stock Warning, Auto-Fix & Exact Shortfall Top-Up ---

@pytest.mark.asyncio
async def test_cart_stock_warning_autofix_and_exact_shortfall(db_session: AsyncSession) -> None:
    buyer, _ = await get_or_create_user(db_session, tg_id=63001, username="cartu", full_name="Cart Buyer")
    await adjust_wallet_balance(db_session, buyer.id, 100_000, "deposit", "seed")

    cat = await create_category(db_session, "Digital")
    p_low = await create_product(db_session, category_id=cat.id, name="Key <Alpha>", price=20000)
    p_zero = await create_product(db_session, category_id=cat.id, name="Key Zero", price=15000)
    p_srv = await create_product(
        db_session,
        category_id=cat.id,
        name="VIP <Service>",
        price=50000,
        product_type="manual_service",
        input_prompt="Send <account> & email",
    )
    await bulk_import_stock(db_session, p_low.id, "K1\nK2\nK3\nK4\nK5")
    await bulk_import_stock(db_session, p_zero.id, "Z1\nZ2")

    await add_to_cart(db_session, buyer.id, p_low.id, quantity=5)
    await add_to_cart(db_session, buyer.id, p_zero.id, quantity=2)
    await add_to_cart(db_session, buyer.id, p_srv.id, quantity=1)

    # Simulate stock depletion while items sit in cart:
    # p_low drops from 5 -> 2 available; p_zero drops from 2 -> 0 available
    low_stocks = list(
        (
            await db_session.execute(
                select(StockItem).where(StockItem.product_id == p_low.id).order_by(StockItem.id)
            )
        )
        .scalars()
        .all()
    )
    for st in low_stocks[:3]:
        st.status = "sold"
    zero_stocks = list(
        (
            await db_session.execute(
                select(StockItem).where(StockItem.product_id == p_zero.id)
            )
        )
        .scalars()
        .all()
    )
    for st in zero_stocks:
        st.status = "sold"
    await db_session.flush()

    fsm = _make_fsm(buyer.tg_id)
    # Total currently in cart = 5*20000 + 2*15000 + 50000 = 180,000; balance = 100,000 -> shortfall = 80,000
    cb_view = _make_callback("cart:view", user_id=buyer.tg_id)
    await cart_handlers.cb_cart_view(cb_view, fsm, db_session, buyer, DEFAULT_SHOP_SETTINGS, "vi")
    cb_view.answer.assert_awaited_once()
    text, kb = _last_rendered(cb_view)
    cbs = _flatten_callbacks(kb)
    assert "Kho chỉ còn 2" in text
    assert "Hết hàng trong kho" in text
    assert "&lt;Alpha&gt;" in text
    assert "cart:autofix" in cbs
    assert "depexact:80000" in cbs

    # Auto-fix clamps p_low -> 2, removes p_zero, keeps p_srv -> 1
    cb_fix = _make_callback("cart:autofix", user_id=buyer.tg_id)
    await cart_handlers.cb_cart_autofix(cb_fix, fsm, db_session, buyer, DEFAULT_SHOP_SETTINGS, "vi")
    cb_fix.answer.assert_awaited_once()
    fixed_text, fixed_kb = _last_rendered(cb_fix)
    fixed_cbs = _flatten_callbacks(fixed_kb)
    assert "cart:autofix" not in fixed_cbs
    # New total = 2*20000 + 50000 = 90,000 <= balance 100,000 -> no shortfall button!
    assert not any(c.startswith("depexact:") for c in fixed_cbs)
    assert "Đủ số dư" in fixed_text

    summary_after = await get_cart_summary(db_session, buyer.id)
    assert {line.product.id: line.quantity for line in summary_after.lines} == {
        p_low.id: 2,
        p_srv.id: 1,
    }

    # Test min_deposit_amount floor when shortfall < min_deposit_amount (e.g. balance=85,000, total=90,000 -> missing=5,000 -> depexact:10000)
    await adjust_wallet_balance(db_session, buyer.id, -15_000, "admin_debit", "reduce")
    assert buyer.balance == 85_000
    cb_min = _make_callback("cart:view", user_id=buyer.tg_id)
    await cart_handlers.cb_cart_view(cb_min, fsm, db_session, buyer, DEFAULT_SHOP_SETTINGS, "en")
    cb_min.answer.assert_awaited_once()
    min_text, min_kb = _last_rendered(cb_min)
    min_cbs = _flatten_callbacks(min_kb)
    assert "depexact:10000" in min_cbs
    assert "5,000 VND" in min_text and "10,000 VND" in min_text

    # Calling autofix when already aligned answers once cleanly
    cb_fix2 = _make_callback("cart:autofix", user_id=buyer.tg_id)
    await cart_handlers.cb_cart_autofix(cb_fix2, fsm, db_session, buyer, DEFAULT_SHOP_SETTINGS, "en")
    cb_fix2.answer.assert_awaited_once()
    assert "already matches" in cb_fix2.answer.await_args.args[0].lower()

    # Manual checkout prompt escapes HTML tags in product name and input_prompt
    cb_co = _make_callback("cart:checkout", user_id=buyer.tg_id)
    await cart_handlers.cb_cart_checkout(cb_co, fsm, db_session, buyer, "en")
    cb_co.answer.assert_awaited_once()
    co_text, _ = _last_rendered(cb_co)
    assert "&lt;Service&gt;" in co_text
    assert "&lt;account&gt; &amp; email" in co_text

    # Tapping cart:view clears CartStates.entering_note without wiping cart_coupon
    await fsm.update_data(cart_coupon="SAVE10")
    cb_cancel_note = _make_callback("cart:view", user_id=buyer.tg_id)
    await cart_handlers.cb_cart_view(cb_cancel_note, fsm, db_session, buyer, DEFAULT_SHOP_SETTINGS, "en")
    cb_cancel_note.answer.assert_awaited_once()
    assert await fsm.get_state() is None
    assert (await fsm.get_data()).get("cart_coupon") == "SAVE10"


# --- 6. Wallet: depexact, personal_qr, depcancel Ownership & Paginated History ---

@pytest.mark.asyncio
async def test_wallet_depexact_personal_qr_depcancel_and_pagination(db_session: AsyncSession) -> None:
    buyer_a, _ = await get_or_create_user(db_session, tg_id=64001, username="walleta", full_name="Wallet A")
    buyer_b, _ = await get_or_create_user(db_session, tg_id=64002, username="walletb", full_name="Wallet B")
    await set_setting(db_session, "min_deposit_amount", "15000")
    shop_cfg = {**DEFAULT_SHOP_SETTINGS, "min_deposit_amount": "15000"}

    fsm_a = _make_fsm(buyer_a.tg_id)
    await fsm_a.update_data(cart_coupon="KEEPME")

    # 1) depexact below minimum (4000 < 15000) -> enforces 15000, sends VietQR photo with depcancel button
    cb_exact_min = _make_callback("depexact:4000", user_id=buyer_a.tg_id)
    await wallet_handlers.cb_deposit_exact(cb_exact_min, fsm_a, db_session, buyer_a, shop_cfg, "vi")
    cb_exact_min.answer.assert_awaited_once()
    assert (await fsm_a.get_data()).get("cart_coupon") == "KEEPME"
    assert cb_exact_min.message.answer_photo.await_count == 1
    photo_kwargs = cb_exact_min.message.answer_photo.await_args.kwargs
    assert "amount=15000" in photo_kwargs["photo"]
    inv_cbs = _flatten_callbacks(photo_kwargs["reply_markup"])
    cancel_cb = next(c for c in inv_cbs if c.startswith("depcancel:"))
    dep_id = int(cancel_cb.split(":")[1])
    dep_row = await db_session.get(Deposit, dep_id)
    assert dep_row is not None and dep_row.amount == 15000 and dep_row.status == "pending"

    # 2) depexact above minimum (42500)
    cb_exact_hi = _make_callback("depexact:42500", user_id=buyer_a.tg_id)
    await wallet_handlers.cb_deposit_exact(cb_exact_hi, fsm_a, db_session, buyer_a, shop_cfg, "en")
    cb_exact_hi.answer.assert_awaited_once()
    assert "amount=42500" in cb_exact_hi.message.answer_photo.await_args.kwargs["photo"]

    # 3) Personal static fast-topup QR (NAPU<user.id>, amount=0 -> no &amount= param)
    cb_pqr = _make_callback("wallet:personal_qr", user_id=buyer_a.tg_id)
    await wallet_handlers.cb_wallet_personal_qr(cb_pqr, fsm_a, buyer_a, shop_cfg, "vi")
    cb_pqr.answer.assert_awaited_once()
    pqr_kwargs = cb_pqr.message.answer_photo.await_args.kwargs
    expected_code = f"NAPU{buyer_a.id}"
    assert f"addInfo={expected_code}" in pqr_kwargs["photo"]
    assert "amount=" not in pqr_kwargs["photo"]
    assert expected_code in pqr_kwargs["caption"]

    # Personal QR when bank not configured -> alerts once
    cb_pqr_nobank = _make_callback("wallet:personal_qr", user_id=buyer_a.tg_id)
    await wallet_handlers.cb_wallet_personal_qr(cb_pqr_nobank, fsm_a, buyer_a, {"bank_account_no": ""}, "en")
    cb_pqr_nobank.answer.assert_awaited_once()
    assert cb_pqr_nobank.answer.await_args.kwargs.get("show_alert") is True

    # 4) Cancel pending deposit ownership isolation & atomic transition
    cb_b_cancel = _make_callback(f"depcancel:{dep_id}", user_id=buyer_b.tg_id)
    await wallet_handlers.cb_deposit_cancel(cb_b_cancel, _make_fsm(buyer_b.tg_id), db_session, buyer_b, "en")
    cb_b_cancel.answer.assert_awaited_once()
    assert cb_b_cancel.answer.await_args.kwargs.get("show_alert") is True
    await db_session.refresh(dep_row)
    assert dep_row.status == "pending"

    # Buyer A cancels own pending deposit (simulate photo invoice message!)
    cb_a_cancel = _make_callback(f"depcancel:{dep_id}", user_id=buyer_a.tg_id, with_photo=True)
    await wallet_handlers.cb_deposit_cancel(cb_a_cancel, fsm_a, db_session, buyer_a, "vi")
    cb_a_cancel.answer.assert_awaited_once()
    await db_session.refresh(dep_row)
    assert dep_row.status == "cancelled"
    assert dep_row.processed_at is not None
    assert cb_a_cancel.message.edit_caption.await_count == 1

    # Re-cancelling cancelled deposit is blocked cleanly
    cb_a_cancel2 = _make_callback(f"depcancel:{dep_id}", user_id=buyer_a.tg_id)
    await wallet_handlers.cb_deposit_cancel(cb_a_cancel2, fsm_a, db_session, buyer_a, "en")
    cb_a_cancel2.answer.assert_awaited_once()
    assert cb_a_cancel2.answer.await_args.kwargs.get("show_alert") is True

    # depcheck on cancelled deposit reports cancelled (not pending)
    cb_chk = _make_callback(f"depcheck:{dep_id}", user_id=buyer_a.tg_id)
    await wallet_handlers.cb_deposit_check(cb_chk, db_session, buyer_a, "en")
    cb_chk.answer.assert_awaited_once()
    assert "cancelled" in cb_chk.answer.await_args.args[0].lower()

    # depreceipt on cancelled deposit or another user's deposit is rejected
    cb_rcpt_cancelled = _make_callback(f"depreceipt:{dep_id}", user_id=buyer_a.tg_id)
    await wallet_handlers.cb_deposit_receipt(cb_rcpt_cancelled, fsm_a, db_session, buyer_a, "en")
    cb_rcpt_cancelled.answer.assert_awaited_once()
    assert cb_rcpt_cancelled.answer.await_args.kwargs.get("show_alert") is True

    # Cannot cancel an already-approved deposit
    dep_app = await create_deposit(db_session, user_id=buyer_a.id, amount=20000)
    await approve_deposit(db_session, dep_app.id, approved_by=999001)
    cb_cancel_app = _make_callback(f"depcancel:{dep_app.id}", user_id=buyer_a.tg_id)
    await wallet_handlers.cb_deposit_cancel(cb_cancel_app, fsm_a, db_session, buyer_a, "vi")
    cb_cancel_app.answer.assert_awaited_once()
    assert cb_cancel_app.answer.await_args.kwargs.get("show_alert") is True
    await db_session.refresh(dep_app)
    assert dep_app.status == "approved"

    # 5) Paginated wallet:history & wallet:deposits (10/page, backwards-compatible + clamping)
    for i in range(13):
        await adjust_wallet_balance(db_session, buyer_a.id, 1000, "admin_credit", f"Tx <{i}>")
    # Total wallet tx = 1 (approve_deposit) + 13 = 14 -> 2 pages (10 + 4)
    cb_hist_legacy = _make_callback("wallet:history", user_id=buyer_a.tg_id)
    await wallet_handlers.cb_wallet_history(cb_hist_legacy, fsm_a, db_session, buyer_a, "vi")
    cb_hist_legacy.answer.assert_awaited_once()
    h0_text, h0_kb = _last_rendered(cb_hist_legacy)
    assert "(14)" in h0_text and "1/2" in h0_text
    assert "&lt;12&gt;" in h0_text
    assert "wallet:history:1" in _flatten_callbacks(h0_kb)

    cb_hist_p1 = _make_callback("wallet:history:1", user_id=buyer_a.tg_id)
    await wallet_handlers.cb_wallet_history(cb_hist_p1, fsm_a, db_session, buyer_a, "en")
    cb_hist_p1.answer.assert_awaited_once()
    h1_text, h1_kb = _last_rendered(cb_hist_p1)
    assert "2/2" in h1_text
    assert "wallet:history:0" in _flatten_callbacks(h1_kb)

    # Out-of-bounds clamping on wallet:history:99 and wallet:history:-3
    cb_hist_hi = _make_callback("wallet:history:99", user_id=buyer_a.tg_id)
    await wallet_handlers.cb_wallet_history(cb_hist_hi, fsm_a, db_session, buyer_a, "en")
    assert "2/2" in _last_rendered(cb_hist_hi)[0]

    cb_hist_lo = _make_callback("wallet:history:-3", user_id=buyer_a.tg_id)
    await wallet_handlers.cb_wallet_history(cb_hist_lo, fsm_a, db_session, buyer_a, "en")
    assert "1/2" in _last_rendered(cb_hist_lo)[0]

    # Deposits pagination: already have 3 deposits, add 10 more -> 13 total (10 + 3)
    for _ in range(10):
        await create_deposit(db_session, user_id=buyer_a.id, amount=20000)

    cb_dep_legacy = _make_callback("wallet:deposits", user_id=buyer_a.tg_id)
    await wallet_handlers.cb_wallet_deposits(cb_dep_legacy, fsm_a, db_session, buyer_a, "vi")
    cb_dep_legacy.answer.assert_awaited_once()
    d0_text, d0_kb = _last_rendered(cb_dep_legacy)
    assert "(13)" in d0_text and "1/2" in d0_text
    assert "wallet:deposits:1" in _flatten_callbacks(d0_kb)

    cb_dep_p1 = _make_callback("wallet:deposits:1", user_id=buyer_a.tg_id)
    await wallet_handlers.cb_wallet_deposits(cb_dep_p1, fsm_a, db_session, buyer_a, "en")
    cb_dep_p1.answer.assert_awaited_once()
    d1_text, d1_kb = _last_rendered(cb_dep_p1)
    assert "2/2" in d1_text
    assert "wallet:deposits:0" in _flatten_callbacks(d1_kb)


# --- 7. Tickets: Pagination, Buyer Self-Close Ownership & Order Reference Link ---

@pytest.mark.asyncio
async def test_tickets_pagination_self_close_ownership_and_order_link(db_session: AsyncSession) -> None:
    buyer_a, _ = await get_or_create_user(db_session, tg_id=65001, username="tka", full_name="Ticket A")
    buyer_b, _ = await get_or_create_user(db_session, tg_id=65002, username="tkb", full_name="Ticket B")
    await adjust_wallet_balance(db_session, buyer_a.id, 100_000, "deposit", "seed")

    cat = await create_category(db_session, "Subs")
    prod = await create_product(db_session, category_id=cat.id, name="Netflix", price=30000)
    await bulk_import_stock(db_session, prod.id, "ACC1")
    res = await checkout_items(db_session, user_id=buyer_a.id, items_spec=[(prod.id, 1)])

    # Create 10 tickets for Buyer A (first linked to order, others general) + 2 for Buyer B
    tk_with_order = await create_ticket(
        db_session,
        user_id=buyer_a.id,
        subject="Warranty <login> issue",
        message="Got <b>error</b> on login",
        order_id=res.order.id,
    )
    tk_no_order = await create_ticket(
        db_session,
        user_id=buyer_a.id,
        subject="General question",
        message="How to top up?",
    )
    for i in range(8):
        await create_ticket(
            db_session,
            user_id=buyer_a.id,
            subject=f"Extra ticket #{i}",
            message=f"Body {i}",
        )
    for i in range(2):
        await create_ticket(
            db_session,
            user_id=buyer_b.id,
            subject=f"Buyer B ticket #{i}",
            message="Private",
        )

    fsm_a = _make_fsm(buyer_a.tg_id)

    # 1) Paginated list: backwards-compatible tickets:list -> 8 items, 2 pages (10 total)
    cb_l0 = _make_callback("tickets:list", user_id=buyer_a.tg_id)
    await tickets_handlers.cb_tickets_list(cb_l0, fsm_a, db_session, buyer_a, DEFAULT_SHOP_SETTINGS, "vi")
    cb_l0.answer.assert_awaited_once()
    t0_text, t0_kb = _last_rendered(cb_l0)
    t0_cbs = _flatten_callbacks(t0_kb)
    assert "(10" in t0_text and "1/2" in t0_text
    assert len([c for c in t0_cbs if c.startswith("tkview:")]) == 8
    assert "tickets:list:1" in t0_cbs

    # Page 1 -> remaining 2 items
    cb_l1 = _make_callback("tickets:list:1", user_id=buyer_a.tg_id)
    await tickets_handlers.cb_tickets_list(cb_l1, fsm_a, db_session, buyer_a, DEFAULT_SHOP_SETTINGS, "en")
    cb_l1.answer.assert_awaited_once()
    t1_text, t1_kb = _last_rendered(cb_l1)
    t1_cbs = _flatten_callbacks(t1_kb)
    assert "2/2" in t1_text
    assert len([c for c in t1_cbs if c.startswith("tkview:")]) == 2
    assert "tickets:list:0" in t1_cbs

    # Out-of-bounds clamping
    cb_l_hi = _make_callback("tickets:list:42", user_id=buyer_a.tg_id)
    await tickets_handlers.cb_tickets_list(cb_l_hi, fsm_a, db_session, buyer_a, DEFAULT_SHOP_SETTINGS, "en")
    assert "2/2" in _last_rendered(cb_l_hi)[0]

    # 2) Ticket view WITH order_id shows ord:<order_id>, tkreply, and tkclose + HTML escaping
    cb_view_ord = _make_callback(f"tkview:{tk_with_order.id}", user_id=buyer_a.tg_id)
    await tickets_handlers.cb_ticket_view(cb_view_ord, fsm_a, db_session, buyer_a, "vi")
    cb_view_ord.answer.assert_awaited_once()
    v_text, v_kb = _last_rendered(cb_view_ord)
    v_cbs = _flatten_callbacks(v_kb)
    assert "&lt;login&gt;" in v_text
    assert "&lt;b&gt;error&lt;/b&gt;" in v_text
    assert f"ord:{res.order.id}" in v_cbs
    assert f"tkreply:{tk_with_order.id}" in v_cbs
    assert f"tkclose:{tk_with_order.id}" in v_cbs

    # Ticket view WITHOUT order_id omits ord: button
    cb_view_no = _make_callback(f"tkview:{tk_no_order.id}", user_id=buyer_a.tg_id)
    await tickets_handlers.cb_ticket_view(cb_view_no, fsm_a, db_session, buyer_a, "en")
    _, vno_kb = _last_rendered(cb_view_no)
    assert not any(c.startswith("ord:") for c in _flatten_callbacks(vno_kb))

    # 3) Strict ownership guard: Buyer B cannot view, reply, or self-close Buyer A's ticket
    fsm_b = _make_fsm(buyer_b.tg_id)
    for fn, prefix in (
        (tickets_handlers.cb_ticket_view, "tkview"),
        (tickets_handlers.cb_ticket_reply_start, "tkreply"),
        (tickets_handlers.cb_ticket_self_close, "tkclose"),
    ):
        cb_attack = _make_callback(f"{prefix}:{tk_with_order.id}", user_id=buyer_b.tg_id)
        await fn(cb_attack, fsm_b, db_session, buyer_b, "en")
        cb_attack.answer.assert_awaited_once()
        assert cb_attack.answer.await_args.kwargs.get("show_alert") is True

    still_open = await get_ticket_by_id(db_session, tk_with_order.id)
    assert still_open is not None and still_open.status == "open"

    # 4) Buyer A self-closes own ticket -> status="closed", hides reply/close, keeps ord link
    cb_close = _make_callback(f"tkclose:{tk_with_order.id}", user_id=buyer_a.tg_id)
    await tickets_handlers.cb_ticket_self_close(cb_close, fsm_a, db_session, buyer_a, "vi")
    cb_close.answer.assert_awaited_once()
    closed_text, closed_kb = _last_rendered(cb_close)
    closed_cbs = _flatten_callbacks(closed_kb)
    assert f"tkclose:{tk_with_order.id}" not in closed_cbs
    assert f"tkreply:{tk_with_order.id}" not in closed_cbs
    assert f"ord:{res.order.id}" in closed_cbs
    assert "Đã đóng" in closed_text

    db_tk = await get_ticket_by_id(db_session, tk_with_order.id)
    assert db_tk is not None and db_tk.status == "closed"

    # Re-closing or replying to closed ticket rejected cleanly
    cb_reclose = _make_callback(f"tkclose:{tk_with_order.id}", user_id=buyer_a.tg_id)
    await tickets_handlers.cb_ticket_self_close(cb_reclose, fsm_a, db_session, buyer_a, "en")
    cb_reclose.answer.assert_awaited_once()
    assert cb_reclose.answer.await_args.kwargs.get("show_alert") is True

    cb_reply_closed = _make_callback(f"tkreply:{tk_with_order.id}", user_id=buyer_a.tg_id)
    await tickets_handlers.cb_ticket_reply_start(cb_reply_closed, fsm_a, db_session, buyer_a, "en")
    cb_reply_closed.answer.assert_awaited_once()
    assert cb_reply_closed.answer.await_args.kwargs.get("show_alert") is True

    # Backwards-compat: format_ticket_thread usable by admin.py
    rendered_thread = tickets_handlers.format_ticket_thread(db_tk, lang="en")
    assert db_tk.ticket_code in rendered_thread


# --- 8. Bilingual VI & EN End-to-End Smoke ---

@pytest.mark.asyncio
async def test_bilingual_vi_and_en_wallet_and_screens(db_session: AsyncSession) -> None:
    user, _ = await get_or_create_user(db_session, tg_id=66001, username="bilingual", full_name="Bi User")
    fsm = _make_fsm(user.tg_id)

    for lang, expected_qr_btn in (
        ("vi", "⚡ QR Nạp nhanh cá nhân"),
        ("en", "⚡ Personal Fast-Topup QR"),
    ):
        cb = _make_callback("wallet:menu", user_id=user.tg_id)
        await wallet_handlers.cb_wallet_menu(cb, fsm, user, DEFAULT_SHOP_SETTINGS, lang)
        cb.answer.assert_awaited_once()
        _, kb = _last_rendered(cb)
        assert expected_qr_btn in _flatten_texts(kb)
        assert "wallet:personal_qr" in _flatten_callbacks(kb)


# --- 9. Zero Double callback.answer() Across All Cart & Invalid-Payload Actions ---

@pytest.mark.asyncio
async def test_zero_double_callback_answer_across_cart_and_malformed_callbacks(
    db_session: AsyncSession,
) -> None:
    buyer, _ = await get_or_create_user(db_session, tg_id=67001, username="once", full_name="Once User")
    cat = await create_category(db_session, "Tools")
    prod = await create_product(db_session, category_id=cat.id, name="Tool Key", price=25000)
    await bulk_import_stock(db_session, prod.id, "T1\nT2")
    fsm = _make_fsm(buyer.tg_id)

    # Every cart callback action answers strictly once
    cb_add = _make_callback(f"cart:add:{prod.id}", user_id=buyer.tg_id)
    await cart_handlers.cb_cart_add(cb_add, db_session, buyer, "vi")
    assert cb_add.answer.await_count == 1

    cb_inc = _make_callback(f"cart:inc:{prod.id}", user_id=buyer.tg_id)
    await cart_handlers.cb_cart_inc(cb_inc, fsm, db_session, buyer, DEFAULT_SHOP_SETTINGS, "vi")
    assert cb_inc.answer.await_count == 1

    # Over-stock increment triggers ValueError branch -> still 1 answer
    cb_inc_err = _make_callback(f"cart:inc:{prod.id}", user_id=buyer.tg_id)
    await cart_handlers.cb_cart_inc(cb_inc_err, fsm, db_session, buyer, DEFAULT_SHOP_SETTINGS, "vi")
    assert cb_inc_err.answer.await_count == 1

    cb_dec = _make_callback(f"cart:dec:{prod.id}", user_id=buyer.tg_id)
    await cart_handlers.cb_cart_dec(cb_dec, fsm, db_session, buyer, DEFAULT_SHOP_SETTINGS, "vi")
    assert cb_dec.answer.await_count == 1

    cb_coupon = _make_callback("cart:coupon", user_id=buyer.tg_id)
    await cart_handlers.cb_cart_coupon(cb_coupon, fsm, "en")
    assert cb_coupon.answer.await_count == 1

    # Insufficient balance checkout -> 1 answer
    cb_co_fail = _make_callback("cart:checkout", user_id=buyer.tg_id)
    await cart_handlers.cb_cart_checkout(cb_co_fail, fsm, db_session, buyer, "en")
    assert cb_co_fail.answer.await_count == 1

    cb_del = _make_callback(f"cart:del:{prod.id}", user_id=buyer.tg_id)
    await cart_handlers.cb_cart_del(cb_del, fsm, db_session, buyer, DEFAULT_SHOP_SETTINGS, "vi")
    assert cb_del.answer.await_count == 1

    cb_clear = _make_callback("cart:clear", user_id=buyer.tg_id)
    await cart_handlers.cb_cart_clear(cb_clear, fsm, db_session, buyer, DEFAULT_SHOP_SETTINGS, "vi")
    assert cb_clear.answer.await_count == 1

    # Empty cart checkout -> 1 answer
    cb_co_empty = _make_callback("cart:checkout", user_id=buyer.tg_id)
    await cart_handlers.cb_cart_checkout(cb_co_empty, fsm, db_session, buyer, "en")
    assert cb_co_empty.answer.await_count == 1

    # Malformed callback payloads across all 4 modules answer strictly once with alert
    malformed_calls = [
        (cart_handlers.cb_cart_add, (_make_callback("cart:add:abc"), db_session, buyer, "en")),
        (orders_handlers.cb_order_reorder, (_make_callback("ord:reorder:bad"), db_session, buyer, "en")),
        (orders_handlers.cb_order_download_txt, (_make_callback("ordtxt:bad"), db_session, buyer, "en")),
        (wallet_handlers.cb_deposit_exact, (_make_callback("depexact:0"), fsm, db_session, buyer, DEFAULT_SHOP_SETTINGS, "en")),
        (wallet_handlers.cb_deposit_cancel, (_make_callback("depcancel:bad"), fsm, db_session, buyer, "en")),
        (wallet_handlers.cb_wallet_history, (_make_callback("wallet:history:bad"), fsm, db_session, buyer, "en")),
        (wallet_handlers.cb_wallet_deposits, (_make_callback("wallet:deposits:bad"), fsm, db_session, buyer, "en")),
        (tickets_handlers.cb_tickets_list, (_make_callback("tickets:list:bad"), fsm, db_session, buyer, DEFAULT_SHOP_SETTINGS, "en")),
        (tickets_handlers.cb_ticket_self_close, (_make_callback("tkclose:bad"), fsm, db_session, buyer, "en")),
    ]
    for fn, args in malformed_calls:
        cb = args[0]
        await fn(*args)
        assert cb.answer.await_count == 1
        assert cb.answer.await_args.kwargs.get("show_alert") is True


# --- 10. Regressions: cb_cart_dec Over-Stock Handling & cb_deposit_preset FSM Cleanup ---

@pytest.mark.asyncio
async def test_cart_dec_overstock_and_deposit_preset_fsm_cleanup(db_session: AsyncSession) -> None:
    buyer, _ = await get_or_create_user(db_session, tg_id=68001, username="regu", full_name="Reg Buyer")
    cat = await create_category(db_session, "Keys")
    p_low = await create_product(db_session, category_id=cat.id, name="Key Low", price=10000)
    p_zero = await create_product(db_session, category_id=cat.id, name="Key Gone", price=10000)
    await bulk_import_stock(db_session, p_low.id, "L1\nL2\nL3\nL4\nL5")
    await bulk_import_stock(db_session, p_zero.id, "G1\nG2")

    await add_to_cart(db_session, buyer.id, p_low.id, quantity=5)
    await add_to_cart(db_session, buyer.id, p_zero.id, quantity=2)

    # Deplete p_low stock 5 -> 2 and p_zero stock 2 -> 0
    low_rows = list(
        (await db_session.execute(select(StockItem).where(StockItem.product_id == p_low.id).order_by(StockItem.id)))
        .scalars()
        .all()
    )
    for st in low_rows[:3]:
        st.status = "sold"
    zero_rows = list(
        (await db_session.execute(select(StockItem).where(StockItem.product_id == p_zero.id)))
        .scalars()
        .all()
    )
    for st in zero_rows:
        st.status = "sold"
    await db_session.flush()

    fsm = _make_fsm(buyer.tg_id)

    # Tapping '-' on over-stock item (qty=5, stock=2) does not crash; clamps cleanly to 2 & answers once
    cb_dec_low = _make_callback(f"cart:dec:{p_low.id}", user_id=buyer.tg_id)
    await cart_handlers.cb_cart_dec(cb_dec_low, fsm, db_session, buyer, DEFAULT_SHOP_SETTINGS, "vi")
    cb_dec_low.answer.assert_awaited_once()
    summary1 = await get_cart_summary(db_session, buyer.id)
    assert {line.product.id: line.quantity for line in summary1.lines}[p_low.id] == 2

    # Tapping '-' on 0-stock item (qty=2, stock=0) removes item cleanly & answers once
    cb_dec_zero = _make_callback(f"cart:dec:{p_zero.id}", user_id=buyer.tg_id)
    await cart_handlers.cb_cart_dec(cb_dec_zero, fsm, db_session, buyer, DEFAULT_SHOP_SETTINGS, "vi")
    cb_dec_zero.answer.assert_awaited_once()
    summary2 = await get_cart_summary(db_session, buyer.id)
    assert {line.product.id: line.quantity for line in summary2.lines} == {p_low.id: 2}

    # cb_deposit_preset clears active WalletStates.entering_custom_amount while preserving cart_coupon
    await fsm.set_state(WalletStates.entering_custom_amount)
    await fsm.update_data(cart_coupon="KEEP_PRESET")
    cb_preset = _make_callback("depamt:50000", user_id=buyer.tg_id)
    await wallet_handlers.cb_deposit_preset(cb_preset, fsm, db_session, buyer, DEFAULT_SHOP_SETTINGS, "vi")
    cb_preset.answer.assert_awaited_once()
    assert await fsm.get_state() is None
    assert (await fsm.get_data()).get("cart_coupon") == "KEEP_PRESET"
    assert cb_preset.message.answer_photo.await_count == 1


