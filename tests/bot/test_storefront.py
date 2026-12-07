from __future__ import annotations

import ast
import string
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers import orders as orders_handlers
from app.bot.handlers import reviews as reviews_handlers
from app.bot.handlers import shop as shop_handlers
from app.bot.handlers import start as start_handlers
from app.bot.handlers import wallet as wallet_handlers
from app.bot.handlers.reviews import ReviewStates
from app.bot.i18n.storefront import STOREFRONT_MESSAGES, ts
from app.bot.keyboards import categories_kb, product_detail_kb, quick_buy_confirm_kb
from app.bot.loader import create_dispatcher
from app.models import DailyCheckin, utcnow
from app.services.catalog_service import (
    create_category,
    create_product,
    get_product_with_stock,
)
from app.services.coupon_service import create_coupon
from app.services.engagement_service import (
    get_product_rating_summary,
    is_favorite,
    is_restock_subscribed,
    submit_product_review,
    today_vn_date,
    toggle_favorite,
)
from app.services.order_service import checkout_items, refund_order
from app.services.stock_service import bulk_import_stock
from app.services.user_service import adjust_wallet_balance, get_or_create_user

DEFAULT_SHOP_SETTINGS: dict[str, str] = {
    "shop_name": "Cyber <Pro> Shop",
    "welcome_message": "",
    "announcement_banner": "Flash sale <24/7> & bonus!",
    "bank_id": "MB",
    "bank_account_no": "0123456789",
    "bank_account_name": "NGUYEN VAN A",
    "payment_prefix": "NAP",
    "min_deposit_amount": "10000",
}


# --- Test Harness Helpers ---

def _make_fsm(user_id: int = 700001, chat_id: int = 700001) -> FSMContext:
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
    user_id: int = 700001,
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
    user_id: int = 700001,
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
    if cb.message.edit_text.await_count:
        kwargs = cb.message.edit_text.await_args.kwargs
        args = cb.message.edit_text.await_args.args
        return kwargs.get("text", args[0] if args else ""), kwargs.get("reply_markup")
    if cb.message.edit_caption.await_count:
        kwargs = cb.message.edit_caption.await_args.kwargs
        return kwargs.get("caption", ""), kwargs.get("reply_markup")
    if cb.message.answer_photo.await_count:
        kwargs = cb.message.answer_photo.await_args.kwargs
        return kwargs.get("caption", ""), kwargs.get("reply_markup")
    kwargs = cb.message.answer.await_args.kwargs
    args = cb.message.answer.await_args.args
    return kwargs.get("text", args[0] if args else ""), kwargs.get("reply_markup")


# --- 1. Bilingual Storefront i18n Completeness & AST Audit ---

def test_bilingual_storefront_i18n_completeness_and_ast_usage() -> None:
    formatter = string.Formatter()
    assert len(STOREFRONT_MESSAGES) >= 45

    for key, entry in STOREFRONT_MESSAGES.items():
        assert "vi" in entry and "en" in entry, f"Missing locale for {key}"
        assert entry["vi"].strip() and entry["en"].strip(), f"Empty string for {key}"
        vi_fields = {fld for _, fld, _, _ in formatter.parse(entry["vi"]) if fld is not None}
        en_fields = {fld for _, fld, _, _ in formatter.parse(entry["en"]) if fld is not None}
        assert vi_fields == en_fields, f"Placeholder mismatch in {key}: {vi_fields} vs {en_fields}"

    assert "Bestsellers" in ts("kb_bestsellers", "en-US")
    assert "Bán chạy" in ts("kb_bestsellers", "fr")
    assert ts("nonexistent_storefront_key_xyz", "en") == "nonexistent_storefront_key_xyz"

    root = Path(__file__).resolve().parent.parent.parent
    files = (
        "app/bot/keyboards/common.py",
        "app/bot/handlers/start.py",
        "app/bot/handlers/shop.py",
        "app/bot/handlers/orders.py",
        "app/bot/handlers/reviews.py",
    )
    for rel in files:
        tree = ast.parse((root / rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "ts"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
            ):
                k = node.args[0].value
                assert k in STOREFRONT_MESSAGES, f"Unknown ts key {k!r} in {rel}:{node.lineno}"
                expected = {
                    fld for _, fld, _, _ in formatter.parse(STOREFRONT_MESSAGES[k]["vi"]) if fld is not None
                }
                given = {kw.arg for kw in node.keywords if kw.arg and kw.arg != "lang"}
                assert expected == given, f"Kwargs mismatch for {k} in {rel}:{node.lineno}"


# --- 2. Dispatcher Registers All 12 Routers ---

def test_create_dispatcher_registers_all_9_routers() -> None:
    from app.bot.handlers import (
        admin,
        affiliate,
        cart,
        giftcode,
        inline,
        orders,
        profile,
        reviews,
        shop,
        start,
        tickets,
        wallet,
    )

    all_routers = [
        admin.router,
        start.router,
        shop.router,
        cart.router,
        wallet.router,
        orders.router,
        reviews.router,
        affiliate.router,
        tickets.router,
        inline.router,
        profile.router,
        giftcode.router,
    ]
    prev_parents = {r: r._parent_router for r in all_routers}
    try:
        for r in all_routers:
            r._parent_router = None
        dp = create_dispatcher()
        router_names = [r.name for r in dp.sub_routers]
        assert len(router_names) == 12
        assert router_names == [
            "admin",
            "start",
            "shop",
            "cart",
            "wallet",
            "orders",
            "reviews",
            "affiliate",
            "tickets",
            "inline",
            "profile",
            "giftcode",
        ]
    finally:
        for r, parent in prev_parents.items():
            r._parent_router = parent


# --- 3. VIP Loyalty Badge on /start & home + Daily Check-in Streak ---

@pytest.mark.asyncio
async def test_welcome_vip_tiers_points_and_daily_checkin(db_session: AsyncSession) -> None:
    user, _ = await get_or_create_user(
        db_session, tg_id=71001, username="vip_star", full_name="Alice <VIP> & Co"
    )
    user.balance = 250_000
    user.points = 14
    user.total_spent = 1_000_000  # Silver tier (-2%), progress toward Gold (2,000,000)
    await db_session.flush()

    fsm = _make_fsm(user.tg_id)

    # /start in VI: reply keyboard + welcome card with VIP badge, progress bar, points & inline quick kb
    msg_start = _make_message(text="/start", user_id=user.tg_id)
    await start_handlers.cmd_start(msg_start, fsm, user, False, DEFAULT_SHOP_SETTINGS, "vi")
    assert msg_start.answer.await_count == 2
    first_kb = msg_start.answer.await_args_list[0].kwargs["reply_markup"]
    assert hasattr(first_kb, "keyboard")  # ReplyKeyboardMarkup preserved

    card_text = msg_start.answer.await_args_list[1].args[0]
    card_kb = msg_start.answer.await_args_list[1].kwargs["reply_markup"]
    assert "Alice &lt;VIP&gt; &amp; Co" in card_text
    assert "Cyber &lt;Pro&gt; Shop" in card_text
    assert "🥈 Hạng Bạc (-2%)" in card_text
    assert "14 điểm" in card_text
    assert "1.000.000đ" in card_text  # remaining to Gold
    assert "[" in card_text and "]" in card_text
    cbs = _flatten_callbacks(card_kb)
    assert "checkin:do" in cbs
    assert "shop:best" in cbs
    assert "shop:favs" in cbs

    # home callback in EN for Diamond tier (max tier)
    user.total_spent = 5_500_000
    await db_session.flush()
    cb_home = _make_callback("home", user_id=user.tg_id)
    await start_handlers.cb_home(cb_home, fsm, user, DEFAULT_SHOP_SETTINGS, "en")
    cb_home.answer.assert_awaited_once()
    home_text, home_kb = _last_rendered(cb_home)
    assert "💎 Diamond (-8%)" in home_text
    assert "14 pts" in home_text
    assert "Maximum VIP tier reached" in home_text
    assert "checkin:do" in _flatten_callbacks(home_kb)

    # First checkin:do callback -> +1 point, streak 1, single callback.answer()
    cb_chk1 = _make_callback("checkin:do", user_id=user.tg_id)
    await start_handlers.cb_checkin_do(cb_chk1, db_session, user, "vi")
    cb_chk1.answer.assert_awaited_once()
    assert cb_chk1.answer.await_args.kwargs.get("show_alert") is False
    chk1_text, chk1_kb = _last_rendered(cb_chk1)
    assert "+1 điểm" in chk1_text
    assert "1 ngày" in chk1_text
    assert "15 điểm" in chk1_text
    assert "home" in _flatten_callbacks(chk1_kb)

    # Idempotent repeat checkin:do -> friendly already-checked-in alert & no extra points
    cb_chk2 = _make_callback("checkin:do", user_id=user.tg_id)
    await start_handlers.cb_checkin_do(cb_chk2, db_session, user, "en")
    cb_chk2.answer.assert_awaited_once()
    assert cb_chk2.answer.await_args.kwargs.get("show_alert") is True
    chk2_text, _ = _last_rendered(cb_chk2)
    assert "ALREADY CHECKED IN" in chk2_text
    assert "15 pts" in chk2_text
    await db_session.refresh(user)
    assert user.points == 15

    # 7-day streak bonus via /checkin command (seed yesterday as streak=6)
    streak_user, _ = await get_or_create_user(
        db_session, tg_id=71002, username="streak7", full_name="Streak Hero"
    )
    yesterday = (today_vn_date() - timedelta(days=1)).isoformat()
    db_session.add(
        DailyCheckin(
            user_id=streak_user.id,
            checkin_date=yesterday,
            streak=6,
            points_awarded=1,
            created_at=utcnow(),
        )
    )
    await db_session.flush()

    msg_chk = _make_message(text="/checkin", user_id=streak_user.tg_id)
    await start_handlers.cmd_checkin(msg_chk, _make_fsm(streak_user.tg_id), db_session, streak_user, "vi")
    msg_chk.answer.assert_awaited_once()
    s7_text = msg_chk.answer.await_args.args[0]
    assert "+3 điểm" in s7_text
    assert "7 ngày" in s7_text
    assert "THƯỞNG CHUỖI 7 NGÀY" in s7_text
    await db_session.refresh(streak_user)
    assert streak_user.points == 3


# --- 4. Storefront Discovery Tabs: shop:best, shop:deals, shop:favs ---

@pytest.mark.asyncio
async def test_storefront_discovery_tabs_best_deals_favs(db_session: AsyncSession) -> None:
    u1, _ = await get_or_create_user(db_session, tg_id=72001, username="disc_u1", full_name="Disc 1")
    u2, _ = await get_or_create_user(db_session, tg_id=72002, username="disc_u2", full_name="Disc 2")

    cat = await create_category(db_session, name="Software", emoji="💿")
    p_best = await create_product(
        db_session, category_id=cat.id, name="Best Key", price=50_000, original_price=None
    )
    p_deal = await create_product(
        db_session, category_id=cat.id, name="Hot Deal", price=60_000, original_price=120_000
    )
    p_best.sold_count = 40
    p_deal.sold_count = 5
    await db_session.flush()
    await bulk_import_stock(db_session, p_best.id, "B1\nB2")
    await bulk_import_stock(db_session, p_deal.id, "D1")

    # categories_kb has discovery row in VI & EN
    for lang, expected_best, expected_deals, expected_favs in (
        ("vi", "🔥 Bán chạy", "🏷️ Đang giảm giá", "❤️ Yêu thích"),
        ("en", "🔥 Bestsellers", "🏷️ On Sale", "❤️ Favorites"),
    ):
        ckb = categories_kb([(cat, 2)], lang=lang)
        assert {"shop:best", "shop:deals", "shop:favs"}.issubset(set(_flatten_callbacks(ckb)))
        texts = _flatten_texts(ckb)
        assert expected_best in texts
        assert expected_deals in texts
        assert expected_favs in texts

    fsm = _make_fsm(u1.tg_id)

    # shop:best -> p_best comes first
    cb_best = _make_callback("shop:best", user_id=u1.tg_id)
    await shop_handlers.cb_shop_bestsellers(cb_best, fsm, db_session, "vi")
    cb_best.answer.assert_awaited_once()
    best_text, best_kb = _last_rendered(cb_best)
    assert "BÁN CHẠY" in best_text
    prod_cbs = [c for c in _flatten_callbacks(best_kb) if c.startswith("prod:")]
    assert prod_cbs == [f"prod:{p_best.id}", f"prod:{p_deal.id}"]

    # shop:deals -> only p_deal appears with (-50%) tag
    cb_deals = _make_callback("shop:deals", user_id=u1.tg_id)
    await shop_handlers.cb_shop_deals(cb_deals, fsm, db_session, "en")
    cb_deals.answer.assert_awaited_once()
    deals_text, deals_kb = _last_rendered(cb_deals)
    assert "HOT DEALS" in deals_text
    assert [c for c in _flatten_callbacks(deals_kb) if c.startswith("prod:")] == [f"prod:{p_deal.id}"]
    assert any("(-50%)" in txt for txt in _flatten_texts(deals_kb))

    # shop:favs empty for u1
    cb_fav_empty = _make_callback("shop:favs", user_id=u1.tg_id)
    await shop_handlers.cb_shop_favorites(cb_fav_empty, fsm, db_session, u1, "vi")
    cb_fav_empty.answer.assert_awaited_once()
    fav_empty_text, _ = _last_rendered(cb_fav_empty)
    assert "trống" in fav_empty_text.lower()

    # u1 favorites p_deal; u2 still has empty favorites
    await toggle_favorite(db_session, u1.id, p_deal.id)
    cb_fav_u1 = _make_callback("shop:favs", user_id=u1.tg_id)
    await shop_handlers.cb_shop_favorites(cb_fav_u1, fsm, db_session, u1, "en")
    cb_fav_u1.answer.assert_awaited_once()
    fav_text, fav_kb = _last_rendered(cb_fav_u1)
    assert "YOUR FAVORITES (1)" in fav_text
    assert [c for c in _flatten_callbacks(fav_kb) if c.startswith("prod:")] == [f"prod:{p_deal.id}"]

    cb_fav_u2 = _make_callback("shop:favs", user_id=u2.tg_id)
    await shop_handlers.cb_shop_favorites(cb_fav_u2, _make_fsm(u2.tg_id), db_session, u2, "en")
    cb_fav_u2.answer.assert_awaited_once()
    assert "empty" in _last_rendered(cb_fav_u2)[0].lower()


# --- 5. Product Detail Rating, fav:toggle & restock:sub (Single callback.answer) ---

@pytest.mark.asyncio
async def test_product_detail_rating_fav_toggle_and_restock_sub(db_session: AsyncSession) -> None:
    buyer, _ = await get_or_create_user(db_session, tg_id=73001, username="eng_buyer", full_name="Eng Buyer")
    await adjust_wallet_balance(db_session, buyer.id, 300_000, "deposit", "seed")

    cat = await create_category(db_session, name="Keys", emoji="🔑")
    p_dig = await create_product(db_session, category_id=cat.id, name="Auto Key", price=40_000)
    p_oos = await create_product(db_session, category_id=cat.id, name="Sold Out Key", price=55_000)
    p_man = await create_product(
        db_session, category_id=cat.id, name="Manual Upgrade", price=90_000, product_type="manual_service"
    )
    await bulk_import_stock(db_session, p_dig.id, "K1\nK2")

    # Purchase & review p_dig so rating summary is 4.0 (1 review)
    res = await checkout_items(db_session, user_id=buyer.id, items_spec=[(p_dig.id, 1)])
    await submit_product_review(
        db_session, user_id=buyer.id, product_id=p_dig.id, order_id=res.order.id, rating=4, comment="Good!"
    )

    fsm = _make_fsm(buyer.tg_id)

    # prod:<id> shows rating summary, fav button & review count button; NO restock button while in stock
    cb_prod = _make_callback(f"prod:{p_dig.id}", user_id=buyer.tg_id)
    await shop_handlers.cb_product_detail(cb_prod, fsm, db_session, buyer, "vi")
    cb_prod.answer.assert_awaited_once()
    p_text, p_kb = _last_rendered(cb_prod)
    assert "4.0/5" in p_text and "1 đánh giá" in p_text
    p_cbs = _flatten_callbacks(p_kb)
    p_texts = _flatten_texts(p_kb)
    assert f"fav:toggle:{p_dig.id}" in p_cbs
    assert f"rev:list:{p_dig.id}" in p_cbs
    assert f"restock:sub:{p_dig.id}" not in p_cbs
    assert "🤍 Yêu thích" in p_texts
    assert "⭐ Đánh giá (1)" in p_texts

    # fav:toggle adds favorite -> single callback.answer() & re-renders with ❤️ Bỏ yêu thích
    cb_fav1 = _make_callback(f"fav:toggle:{p_dig.id}", user_id=buyer.tg_id)
    await shop_handlers.cb_toggle_favorite(cb_fav1, db_session, buyer, "vi")
    assert cb_fav1.answer.await_count == 1
    assert await is_favorite(db_session, buyer.id, p_dig.id) is True
    _, fav1_kb = _last_rendered(cb_fav1)
    assert "❤️ Bỏ yêu thích" in _flatten_texts(fav1_kb)

    # fav:toggle on photo message removes favorite via edit_caption -> single callback.answer()
    cb_fav2 = _make_callback(f"fav:toggle:{p_dig.id}", user_id=buyer.tg_id, with_photo=True)
    await shop_handlers.cb_toggle_favorite(cb_fav2, db_session, buyer, "en")
    assert cb_fav2.answer.await_count == 1
    assert await is_favorite(db_session, buyer.id, p_dig.id) is False
    assert cb_fav2.message.edit_caption.await_count == 1
    assert "🤍 Favorite" in _flatten_texts(cb_fav2.message.edit_caption.await_args.kwargs["reply_markup"])

    # Out-of-stock digital product shows restock:sub button
    cb_oos = _make_callback(f"prod:{p_oos.id}", user_id=buyer.tg_id)
    await shop_handlers.cb_product_detail(cb_oos, fsm, db_session, buyer, "vi")
    cb_oos.answer.assert_awaited_once()
    _, oos_kb = _last_rendered(cb_oos)
    assert f"restock:sub:{p_oos.id}" in _flatten_callbacks(oos_kb)
    assert "🔔 Báo tôi khi có hàng" in _flatten_texts(oos_kb)

    # Subscribe to restock -> single callback.answer(), button flips to 🔕 Đã đăng ký báo hàng
    cb_sub1 = _make_callback(f"restock:sub:{p_oos.id}", user_id=buyer.tg_id)
    await shop_handlers.cb_subscribe_restock(cb_sub1, db_session, buyer, "vi")
    assert cb_sub1.answer.await_count == 1
    assert await is_restock_subscribed(db_session, buyer.id, p_oos.id) is True
    _, sub1_kb = _last_rendered(cb_sub1)
    assert "🔕 Đã đăng ký báo hàng" in _flatten_texts(sub1_kb)

    # Idempotent repeat restock:sub -> single callback.answer()
    cb_sub2 = _make_callback(f"restock:sub:{p_oos.id}", user_id=buyer.tg_id)
    await shop_handlers.cb_subscribe_restock(cb_sub2, db_session, buyer, "en")
    assert cb_sub2.answer.await_count == 1
    assert "already subscribed" in cb_sub2.answer.await_args.args[0].lower()

    # Manual service rejects restock:sub with single alert
    cb_sub_man = _make_callback(f"restock:sub:{p_man.id}", user_id=buyer.tg_id)
    await shop_handlers.cb_subscribe_restock(cb_sub_man, db_session, buyer, "en")
    assert cb_sub_man.answer.await_count == 1
    assert cb_sub_man.answer.await_args.kwargs.get("show_alert") is True

    # In-stock digital product rejects restock:sub with single alert & re-renders
    cb_sub_instock = _make_callback(f"restock:sub:{p_dig.id}", user_id=buyer.tg_id)
    await shop_handlers.cb_subscribe_restock(cb_sub_instock, db_session, buyer, "en")
    assert cb_sub_instock.answer.await_count == 1
    assert cb_sub_instock.answer.await_args.kwargs.get("show_alert") is True

    # Backwards-compat check: product_detail_kb works with default args
    pws_dig = await get_product_with_stock(db_session, p_dig.id)
    assert pws_dig is not None
    assert product_detail_kb(pws_dig).inline_keyboard


# --- 6. Quick Buy VIP Discount, depexact Shortfall & Checkout Success ---

@pytest.mark.asyncio
async def test_quick_buy_vip_discount_shortfall_and_checkout_success(db_session: AsyncSession) -> None:
    buyer, _ = await get_or_create_user(db_session, tg_id=74001, username="qb_vip", full_name="VIP QuickBuyer")
    buyer.total_spent = 2_000_000  # Gold tier: -5%
    buyer.balance = 50_000
    await db_session.flush()

    cat = await create_category(db_session, name="VIP", emoji="👑")
    prod = await create_product(db_session, category_id=cat.id, name="Premium Key", price=100_000)
    man = await create_product(
        db_session, category_id=cat.id, name="Manual Setup", price=30_000, product_type="manual_service"
    )
    await bulk_import_stock(db_session, prod.id, "PK-1\nPK-2\nPK-3")

    await create_coupon(
        db_session,
        code="SAVE10K",
        discount_type="fixed",
        discount_value=10_000,
    )

    fsm = _make_fsm(buyer.tg_id)

    # Gold 5% on 100k = 5k off -> total 95k; balance 50k -> shortfall = 45,000 -> depexact:45000!
    cb_qty = _make_callback(f"buyqty:{prod.id}:1", user_id=buyer.tg_id)
    await shop_handlers.cb_quick_buy_qty(cb_qty, fsm, db_session, buyer, "vi")
    cb_qty.answer.assert_awaited_once()
    q_text, q_kb = _last_rendered(cb_qty)
    assert "Vàng" in q_text and "-5%" in q_text and "-5.000đ" in q_text
    assert "95.000đ" in q_text
    q_cbs = _flatten_callbacks(q_kb)
    assert "depexact:45000" in q_cbs
    assert any("45.000đ" in txt for txt in _flatten_texts(q_kb))

    # Tapping depexact:45000 integrates cleanly with Stage 1 wallet handler!
    cb_dep = _make_callback("depexact:45000", user_id=buyer.tg_id)
    await wallet_handlers.cb_deposit_exact(cb_dep, fsm, db_session, buyer, DEFAULT_SHOP_SETTINGS, "vi")
    cb_dep.answer.assert_awaited_once()
    assert cb_dep.message.answer_photo.await_count == 1
    assert "amount=45000" in cb_dep.message.answer_photo.await_args.kwargs["photo"]

    # Stack Gold 5% (5k) + SAVE10K (10k) = 15k off -> total 85k; top up balance to 300k -> no depexact!
    await adjust_wallet_balance(db_session, buyer.id, 250_000, "deposit", "topup")
    await fsm.update_data(qb_coupon="SAVE10K")
    cb_qty2 = _make_callback(f"buyqty:{prod.id}:1", user_id=buyer.tg_id)
    await shop_handlers.cb_quick_buy_qty(cb_qty2, fsm, db_session, buyer, "en")
    cb_qty2.answer.assert_awaited_once()
    q2_text, q2_kb = _last_rendered(cb_qty2)
    assert "Gold -5%" in q2_text and "5,000 VND" in q2_text
    assert "SAVE10K" in q2_text and "85,000 VND" in q2_text
    assert not any(c.startswith("depexact:") for c in _flatten_callbacks(q2_kb))

    # Quick buy confirm executes checkout & send_checkout_success notes VIP discount + attaches review btn
    cb_confirm = _make_callback(f"buyconfirm:{prod.id}:1", user_id=buyer.tg_id)
    await shop_handlers.cb_quick_buy_confirm(cb_confirm, fsm, db_session, buyer, "vi")
    cb_confirm.answer.assert_awaited_once()
    assert cb_confirm.message.answer.await_count == 1
    co_text = cb_confirm.message.answer.await_args.args[0]
    co_kb = cb_confirm.message.answer.await_args.kwargs["reply_markup"]
    assert "VIP" in co_text and "5.000đ" in co_text and "SAVE10K" in co_text
    assert co_kb is not None
    co_cbs = _flatten_callbacks(co_kb)
    assert any(c.startswith("rev:start:") and c.endswith(f":{prod.id}") for c in co_cbs)

    # VIP-only checkout (no coupon) shows clean VIP savings without empty coupon tag
    res_vip_only = await checkout_items(db_session, user_id=buyer.id, items_spec=[(prod.id, 1)])
    msg_vip = _make_message(text="ok", user_id=buyer.tg_id)
    await shop_handlers.send_checkout_success(msg_vip, res_vip_only, lang="en", session=db_session)
    vip_text = msg_vip.answer.await_args.args[0]
    vip_kb = msg_vip.answer.await_args.kwargs["reply_markup"]
    assert "VIP -5,000 VND" in vip_text
    assert "<code></code>" not in vip_text
    assert f"rev:start:{res_vip_only.order.id}:{prod.id}" in _flatten_callbacks(vip_kb)

    # Pending manual service order does NOT attach review button
    res_man = await checkout_items(
        db_session, user_id=buyer.id, items_spec=[(man.id, 1)], customer_note="my@email.com"
    )
    msg_man = _make_message(text="ok", user_id=buyer.tg_id)
    await shop_handlers.send_checkout_success(msg_man, res_man, lang="vi", session=db_session)
    assert msg_man.answer.await_args.kwargs["reply_markup"] is None

    # Diamond 8% + huge fixed coupon caps total at 0 (no negative total or shortfall button)
    buyer.total_spent = 5_000_000
    buyer.balance = 0
    await db_session.flush()
    await create_coupon(db_session, code="HUGE95K", discount_type="fixed", discount_value=95_000)
    await fsm.update_data(qb_coupon="HUGE95K")
    cb_cap = _make_callback(f"buyqty:{prod.id}:1", user_id=buyer.tg_id)
    await shop_handlers.cb_quick_buy_qty(cb_cap, fsm, db_session, buyer, "vi")
    cb_cap.answer.assert_awaited_once()
    cap_text, cap_kb = _last_rendered(cb_cap)
    assert "Kim cương -8%" in cap_text and "0đ" in cap_text
    assert not any(c.startswith("depexact:") for c in _flatten_callbacks(cap_kb))

    # Backwards-compat check: quick_buy_confirm_kb without shortfall_amount
    assert quick_buy_confirm_kb(prod.id, 1, has_coupon=False, lang="en").inline_keyboard


# --- 7. Verified Buyer Reviews Flow, Orders Review Button & Ownership Security ---

@pytest.mark.asyncio
async def test_reviews_flow_orders_button_and_security(db_session: AsyncSession) -> None:
    owner, _ = await get_or_create_user(
        db_session, tg_id=75001, username="rev_owner", full_name="Owner <One>"
    )
    stranger, _ = await get_or_create_user(
        db_session, tg_id=75002, username="rev_stranger", full_name="Stranger"
    )
    await adjust_wallet_balance(db_session, owner.id, 500_000, "deposit", "seed")

    cat = await create_category(db_session, name="Subs", emoji="🎬")
    p1 = await create_product(db_session, category_id=cat.id, name="Netflix <4K>", price=50_000)
    p2 = await create_product(db_session, category_id=cat.id, name="Spotify Duo", price=30_000)
    p_man = await create_product(
        db_session, category_id=cat.id, name="Manual Pro", price=40_000, product_type="manual_service"
    )
    await bulk_import_stock(db_session, p1.id, "N1\nN2\nN3")
    await bulk_import_stock(db_session, p2.id, "S1\nS2")

    # Single-product completed order, multi-product completed order, pending manual order, refunded order
    ord_single = (await checkout_items(db_session, user_id=owner.id, items_spec=[(p1.id, 1)])).order
    ord_multi = (
        await checkout_items(db_session, user_id=owner.id, items_spec=[(p1.id, 1), (p2.id, 1)])
    ).order
    ord_pending = (
        await checkout_items(db_session, user_id=owner.id, items_spec=[(p_man.id, 1)], customer_note="note")
    ).order
    ord_refunded = (await checkout_items(db_session, user_id=owner.id, items_spec=[(p1.id, 1)])).order
    await refund_order(db_session, ord_refunded.id, reason="test")

    fsm_owner = _make_fsm(owner.tg_id)
    fsm_stranger = _make_fsm(stranger.tg_id)

    # 1) orders.py detail card shows ⭐ Đánh giá on completed orders ONLY, preserving Stage 1 buttons
    cb_ord1 = _make_callback(f"ord:{ord_single.id}", user_id=owner.tg_id)
    await orders_handlers.cb_order_detail(cb_ord1, fsm_owner, db_session, owner, "vi")
    cb_ord1.answer.assert_awaited_once()
    _, ord1_kb = _last_rendered(cb_ord1)
    ord1_cbs = _flatten_callbacks(ord1_kb)
    assert f"rev:start:{ord_single.id}:{p1.id}" in ord1_cbs
    assert f"ord:reorder:{ord_single.id}" in ord1_cbs
    assert f"ordtxt:{ord_single.id}" in ord1_cbs
    assert f"tknew:{ord_single.id}" in ord1_cbs
    assert "orders:list" in ord1_cbs

    cb_ord_multi = _make_callback(f"ord:{ord_multi.id}", user_id=owner.tg_id)
    await orders_handlers.cb_order_detail(cb_ord_multi, fsm_owner, db_session, owner, "en")
    _, multi_kb = _last_rendered(cb_ord_multi)
    multi_cbs = _flatten_callbacks(multi_kb)
    assert f"rev:start:{ord_multi.id}:{p1.id}" in multi_cbs
    assert f"rev:start:{ord_multi.id}:{p2.id}" in multi_cbs

    for non_comp in (ord_pending, ord_refunded):
        cb_nc = _make_callback(f"ord:{non_comp.id}", user_id=owner.tg_id)
        await orders_handlers.cb_order_detail(cb_nc, fsm_owner, db_session, owner, "vi")
        _, nc_kb = _last_rendered(cb_nc)
        assert not any(c.startswith("rev:start:") for c in _flatten_callbacks(nc_kb))

    # 2) Security: non-owner / pending / refunded / wrong-product blocked cleanly
    for bad_cb_data, actor, actor_fsm in (
        (f"rev:start:{ord_single.id}:{p1.id}", stranger, fsm_stranger),
        (f"rev:rate:{ord_single.id}:{p1.id}:5", stranger, fsm_stranger),
        (f"rev:skip:{ord_single.id}:{p1.id}:5", stranger, fsm_stranger),
        (f"rev:start:{ord_pending.id}:{p_man.id}", owner, fsm_owner),
        (f"rev:start:{ord_refunded.id}:{p1.id}", owner, fsm_owner),
        (f"rev:start:{ord_single.id}:{p2.id}", owner, fsm_owner),
    ):
        cb_bad = _make_callback(bad_cb_data, user_id=actor.tg_id)
        if bad_cb_data.startswith("rev:start:"):
            await reviews_handlers.cb_review_start(cb_bad, actor_fsm, db_session, actor, "en")
        elif bad_cb_data.startswith("rev:rate:"):
            await reviews_handlers.cb_review_rate(cb_bad, actor_fsm, db_session, actor, "en")
        else:
            await reviews_handlers.cb_review_skip(cb_bad, actor_fsm, db_session, actor, "en")
        assert cb_bad.answer.await_count == 1
        assert cb_bad.answer.await_args.kwargs.get("show_alert") is True
    assert await get_product_rating_summary(db_session, p1.id) == (0.0, 0)

    # 3) Full flow with comment: rev:start -> rev:rate:5 -> text comment (HTML-escaped)
    cb_start = _make_callback(f"rev:start:{ord_single.id}:{p1.id}", user_id=owner.tg_id)
    await reviews_handlers.cb_review_start(cb_start, fsm_owner, db_session, owner, "vi")
    cb_start.answer.assert_awaited_once()
    start_text, start_kb = _last_rendered(cb_start)
    assert "Netflix &lt;4K&gt;" in start_text
    start_cbs = _flatten_callbacks(start_kb)
    for star in range(1, 6):
        assert f"rev:rate:{ord_single.id}:{p1.id}:{star}" in start_cbs

    cb_rate = _make_callback(f"rev:rate:{ord_single.id}:{p1.id}:5", user_id=owner.tg_id)
    await reviews_handlers.cb_review_rate(cb_rate, fsm_owner, db_session, owner, "vi")
    cb_rate.answer.assert_awaited_once()
    assert await fsm_owner.get_state() == ReviewStates.entering_comment.state
    _, rate_kb = _last_rendered(cb_rate)
    assert f"rev:skip:{ord_single.id}:{p1.id}:5" in _flatten_callbacks(rate_kb)

    # Non-text message stays in state
    msg_nontext = _make_message(text=None, user_id=owner.tg_id)
    await reviews_handlers.msg_review_comment(msg_nontext, fsm_owner, db_session, owner, "vi")
    assert await fsm_owner.get_state() == ReviewStates.entering_comment.state

    # Text comment saves review, clears FSM, escapes HTML
    msg_comment = _make_message(text="Fast <delivery> & super stable!", user_id=owner.tg_id)
    await reviews_handlers.msg_review_comment(msg_comment, fsm_owner, db_session, owner, "vi")
    assert await fsm_owner.get_state() is None
    sub_text = msg_comment.answer.await_args.args[0]
    assert "⭐⭐⭐⭐⭐" in sub_text
    assert "Fast &lt;delivery&gt; &amp; super stable!" in sub_text
    assert "5.0/5" in sub_text

    # 4) Full flow with Skip button (no comment) on ord_multi for p1 (4 stars)
    cb_rate2 = _make_callback(f"rev:rate:{ord_multi.id}:{p1.id}:4", user_id=owner.tg_id)
    await reviews_handlers.cb_review_rate(cb_rate2, fsm_owner, db_session, owner, "en")
    assert await fsm_owner.get_state() == ReviewStates.entering_comment.state

    cb_skip = _make_callback(f"rev:skip:{ord_multi.id}:{p1.id}:4", user_id=owner.tg_id)
    await reviews_handlers.cb_review_skip(cb_skip, fsm_owner, db_session, owner, "en")
    assert cb_skip.answer.await_count == 1
    assert await fsm_owner.get_state() is None
    skip_text, skip_kb = _last_rendered(cb_skip)
    assert "⭐⭐⭐⭐" in skip_text
    assert "4.5/5" in skip_text
    assert f"rev:list:{p1.id}" in _flatten_callbacks(skip_kb)

    # 5) rev:cancel clears FSM state cleanly
    cb_rate3 = _make_callback(f"rev:rate:{ord_multi.id}:{p2.id}:3", user_id=owner.tg_id)
    await reviews_handlers.cb_review_rate(cb_rate3, fsm_owner, db_session, owner, "en")
    assert await fsm_owner.get_state() == ReviewStates.entering_comment.state
    cb_cancel = _make_callback(f"rev:cancel:{ord_multi.id}", user_id=owner.tg_id)
    await reviews_handlers.cb_review_cancel(cb_cancel, fsm_owner, "en")
    assert cb_cancel.answer.await_count == 1
    assert await fsm_owner.get_state() is None

    # 6) rev:list displays summary + reviews (escaped) + back to prod:<pid>
    cb_list = _make_callback(f"rev:list:{p1.id}", user_id=owner.tg_id)
    await reviews_handlers.cb_review_list(cb_list, db_session, "vi")
    cb_list.answer.assert_awaited_once()
    list_text, list_kb = _last_rendered(cb_list)
    assert "4.5/5" in list_text and "2 đánh giá" in list_text
    assert "Owner &lt;One&gt;" in list_text
    assert "Fast &lt;delivery&gt; &amp; super stable!" in list_text
    assert "⭐⭐⭐⭐⭐" in list_text
    assert "⭐⭐⭐⭐" in list_text
    assert f"prod:{p1.id}" in _flatten_callbacks(list_kb)

    # rev:list on product with 0 reviews renders empty message
    cb_list_empty = _make_callback(f"rev:list:{p2.id}", user_id=owner.tg_id)
    await reviews_handlers.cb_review_list(cb_list_empty, db_session, "en")
    cb_list_empty.answer.assert_awaited_once()
    assert "No reviews" in _last_rendered(cb_list_empty)[0]


# --- 8. Malformed Callbacks Answer Strictly Once Across All New Handlers ---

@pytest.mark.asyncio
async def test_malformed_storefront_and_review_callbacks_single_answer(
    db_session: AsyncSession,
) -> None:
    user, _ = await get_or_create_user(db_session, tg_id=76001, username="mal", full_name="Mal User")
    fsm = _make_fsm(user.tg_id)

    calls = [
        (shop_handlers.cb_shop_bestsellers, (_make_callback("shop:best:bad"), fsm, db_session, "en")),
        (shop_handlers.cb_shop_deals, (_make_callback("shop:deals:bad"), fsm, db_session, "en")),
        (shop_handlers.cb_shop_favorites, (_make_callback("shop:favs:bad"), fsm, db_session, user, "en")),
        (shop_handlers.cb_product_detail, (_make_callback("prod:abc"), fsm, db_session, user, "en")),
        (shop_handlers.cb_toggle_favorite, (_make_callback("fav:toggle:0"), db_session, user, "en")),
        (shop_handlers.cb_subscribe_restock, (_make_callback("restock:sub:abc"), db_session, user, "en")),
        (reviews_handlers.cb_review_list, (_make_callback("rev:list:bad"), db_session, "en")),
        (reviews_handlers.cb_review_start, (_make_callback("rev:start:1:bad"), fsm, db_session, user, "en")),
        (reviews_handlers.cb_review_rate, (_make_callback("rev:rate:1:1:6"), fsm, db_session, user, "en")),
        (reviews_handlers.cb_review_skip, (_make_callback("rev:skip:1:1:0"), fsm, db_session, user, "en")),
    ]
    for fn, args in calls:
        cb = args[0]
        await fn(*args)
        assert cb.answer.await_count == 1
        assert cb.answer.await_args.kwargs.get("show_alert") is True
