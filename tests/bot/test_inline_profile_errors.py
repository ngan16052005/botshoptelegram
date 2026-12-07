from __future__ import annotations

import ast
import string
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram import Dispatcher
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery, ErrorEvent, InlineQuery, Message, Update
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.error_handler import on_bot_error, register_error_handler
from app.bot.handlers import inline as inline_handlers
from app.bot.handlers import profile as profile_handlers
from app.bot.handlers.profile import (
    is_valid_https_miniapp_url,
    profile_kb,
    resolve_miniapp_url,
)
from app.bot.i18n.pro import PRO_MESSAGES, tp
from app.config import get_settings
from app.services.catalog_service import create_category, create_product
from app.services.engagement_service import submit_product_review
from app.services.order_service import checkout_items
from app.services.settings_service import set_setting
from app.services.stock_service import bulk_import_stock
from app.services.user_service import adjust_wallet_balance, get_or_create_user, set_user_ban

DEFAULT_SHOP_SETTINGS: dict[str, str] = {
    "shop_name": "Cyber <Pro> Shop",
    "payment_prefix": "NAP",
    "maintenance_mode": "0",
}


# --- Helpers ---

def _make_fsm(user_id: int = 810001, chat_id: int = 810001) -> FSMContext:
    storage = MemoryStorage()
    key = StorageKey(bot_id=987654, chat_id=chat_id, user_id=user_id)
    return FSMContext(storage=storage, key=key)


def _make_bot(username: str = "testbot") -> SimpleNamespace:
    return SimpleNamespace(
        id=987654,
        get_me=AsyncMock(return_value=SimpleNamespace(username=username)),
        send_message=AsyncMock(),
    )


def _make_message(
    *,
    text: str = "/profile",
    user_id: int = 810001,
    language_code: str | None = "vi",
    bot: SimpleNamespace | None = None,
) -> MagicMock:
    msg = MagicMock(spec=Message)
    msg.text = text
    msg.from_user = SimpleNamespace(
        id=user_id,
        username=f"u{user_id}",
        full_name=f"User {user_id}",
        language_code=language_code,
    )
    msg.bot = bot or _make_bot()
    msg.answer = AsyncMock()
    msg.edit_text = AsyncMock()
    return msg


def _make_callback(
    data: str,
    *,
    user_id: int = 810001,
    language_code: str | None = "vi",
    bot: SimpleNamespace | None = None,
) -> MagicMock:
    bot_obj = bot or _make_bot()
    msg = _make_message(text="previous", user_id=user_id, language_code=language_code, bot=bot_obj)
    cb = MagicMock(spec=CallbackQuery)
    cb.data = data
    cb.from_user = SimpleNamespace(
        id=user_id,
        username=f"u{user_id}",
        full_name=f"User {user_id}",
        language_code=language_code,
    )
    cb.bot = bot_obj
    cb.message = msg
    cb.answer = AsyncMock()
    return cb


def _make_inline_query(
    query: str,
    *,
    user_id: int = 810001,
    language_code: str | None = "vi",
    bot_username: str = "testbot",
) -> MagicMock:
    iq = MagicMock(spec=InlineQuery)
    iq.id = "iq_1"
    iq.query = query
    iq.from_user = SimpleNamespace(
        id=user_id,
        username=f"u{user_id}",
        full_name=f"User {user_id}",
        language_code=language_code,
    )
    iq.bot = _make_bot(username=bot_username)
    iq.answer = AsyncMock()
    return iq


def _all_buttons(markup) -> list:
    return [btn for row in markup.inline_keyboard for btn in row]


# --- 1. Bilingual i18n_pro Completeness & AST Audit ---

def test_i18n_pro_completeness_and_ast_usage() -> None:
    formatter = string.Formatter()
    assert len(PRO_MESSAGES) >= 20

    for key, entry in PRO_MESSAGES.items():
        assert "vi" in entry and "en" in entry, f"Missing locale for {key}"
        assert entry["vi"].strip() and entry["en"].strip(), f"Empty string for {key}"
        vi_fields = {fld for _, fld, _, _ in formatter.parse(entry["vi"]) if fld is not None}
        en_fields = {fld for _, fld, _, _ in formatter.parse(entry["en"]) if fld is not None}
        assert vi_fields == en_fields, f"Placeholder mismatch in {key}: {vi_fields} vs {en_fields}"

    assert tp("inline_buy_btn", "en-US") == "⚡ View & Buy Now"
    assert tp("inline_buy_btn", "vi") == "⚡ Xem & Mua ngay"
    assert tp("inline_buy_btn", "de") == "⚡ Xem & Mua ngay"
    assert tp("missing_pro_key_xyz", "en") == "missing_pro_key_xyz"

    root = Path(__file__).resolve().parent.parent.parent
    target_files = (
        "app/bot/handlers/inline.py",
        "app/bot/handlers/profile.py",
        "app/bot/error_handler.py",
    )
    checked_calls = 0
    for rel in target_files:
        tree = ast.parse((root / rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "tp"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
            ):
                checked_calls += 1
                k = node.args[0].value
                assert k in PRO_MESSAGES, f"Unknown tp key {k!r} in {rel}:{node.lineno}"
                assert "vi" in PRO_MESSAGES[k] and "en" in PRO_MESSAGES[k]
                expected = {
                    fld for _, fld, _, _ in formatter.parse(PRO_MESSAGES[k]["vi"]) if fld is not None
                }
                given = {kw.arg for kw in node.keywords if kw.arg and kw.arg != "lang"}
                assert expected == given, f"Kwargs mismatch for {k} in {rel}:{node.lineno}"
    assert checked_calls >= 15


# --- 2. Inline Mode: Search, Empty Bestsellers, Affiliate Deep-Link & Ratings ---

@pytest.mark.asyncio
async def test_inline_search_bestsellers_ratings_and_affiliate_deeplink(
    db_session: AsyncSession,
) -> None:
    buyer, _ = await get_or_create_user(
        db_session, tg_id=820001, username="buyer_vi", full_name="Buyer VI", language_code="vi"
    )
    await adjust_wallet_balance(
        db_session, buyer.id, 1_000_000, tx_type="deposit", description="seed"
    )

    cat_ai = await create_category(db_session, name="AI Tools", emoji="🤖")
    cat_svc = await create_category(db_session, name="Services", emoji="🛠️")

    p_gpt = await create_product(
        db_session,
        category_id=cat_ai.id,
        name="ChatGPT Plus 1M",
        price=120_000,
        original_price=199_000,
        product_type="digital_auto",
        description="Tài khoản chính chủ tốc độ cao giao tự động trong 1 giây.",
        warranty_note="Bảo hành 30 ngày 1 đổi 1",
    )
    await bulk_import_stock(db_session, p_gpt.id, "gpt-key-1\ngpt-key-2\ngpt-key-3\ngpt-key-4")

    p_oos = await create_product(
        db_session,
        category_id=cat_ai.id,
        name="Claude Pro Key",
        price=150_000,
        product_type="digital_auto",
        description="Hết hàng tạm thời",
    )
    p_svc = await create_product(
        db_session,
        category_id=cat_svc.id,
        name="Boost Telegram Premium",
        price=95_000,
        product_type="manual_service",
        description="Xử lý thủ công uy tín 5 phút",
    )
    p_hidden = await create_product(
        db_session,
        category_id=cat_ai.id,
        name="ChatGPT Hidden Draft",
        price=50_000,
        is_active=False,
    )

    # Buy p_gpt once so sold_count=1 and we can submit a verified 5-star review
    res = await checkout_items(db_session, user_id=buyer.id, items_spec=[(p_gpt.id, 1)])
    await submit_product_review(
        db_session,
        user_id=buyer.id,
        product_id=p_gpt.id,
        order_id=res.order.id,
        rating=5,
        comment="Rất nhanh và ổn định!",
    )
    await db_session.commit()

    # 1) Keyword search: "ChatGPT" -> returns only active p_gpt (not hidden)
    iq_search = _make_inline_query("ChatGPT", user_id=buyer.tg_id, language_code="vi", bot_username="testbot")
    await inline_handlers.on_inline_query(iq_search)

    iq_search.answer.assert_awaited_once()
    results = iq_search.answer.await_args.args[0]
    kwargs = iq_search.answer.await_args.kwargs
    assert kwargs["cache_time"] == 15
    assert kwargs["is_personal"] is True
    assert len(results) == 1

    art = results[0]
    assert art.id == f"prod_{p_gpt.id}"
    assert "🤖" in art.title
    assert "ChatGPT Plus 1M" in art.title
    assert "120.000đ" in art.title
    assert "Còn 3" in art.description
    assert "⭐ 5.0 (1)" in art.description
    assert "Tài khoản chính chủ" in art.description

    msg_content = art.input_message_content
    assert msg_content.parse_mode == "HTML"
    html_text = msg_content.message_text
    assert "120.000đ" in html_text
    assert "<s>199.000đ</s>" in html_text
    assert "Bảo hành 30 ngày 1 đổi 1" in html_text
    assert "Tài khoản chính chủ" in html_text
    assert "5.0/5" in html_text

    btn = art.reply_markup.inline_keyboard[0][0]
    assert btn.text == "⚡ Xem & Mua ngay"
    assert btn.url == f"https://t.me/testbot?start=buy_{p_gpt.id}_ref_{buyer.tg_id}"

    # 2) Empty query -> bestsellers fallback (p_gpt first because sold_count=1, excludes hidden)
    iq_empty = _make_inline_query("", user_id=buyer.tg_id, language_code="vi", bot_username="testbot")
    await inline_handlers.on_inline_query(iq_empty)

    empty_results = iq_empty.answer.await_args.args[0]
    ids = [r.id for r in empty_results]
    assert ids[0] == f"prod_{p_gpt.id}"
    assert f"prod_{p_hidden.id}" not in ids
    assert f"prod_{p_oos.id}" in ids
    assert f"prod_{p_svc.id}" in ids

    by_id = {r.id: r for r in empty_results}
    assert "Hết hàng" in by_id[f"prod_{p_oos.id}"].description
    assert "Dịch vụ" in by_id[f"prod_{p_svc.id}"].description


# --- 3. Inline Mode: HTML Escaping, Bilingual EN & Missing User Fallback ---

@pytest.mark.asyncio
async def test_inline_html_escaping_bilingual_en_and_missing_user(
    db_session: AsyncSession,
) -> None:
    cat = await create_category(db_session, name="Streaming & <VIP>", emoji="🎬")
    prod = await create_product(
        db_session,
        category_id=cat.id,
        name="Netflix <4K> & UHD",
        price=75_000,
        original_price=120_000,
        product_type="digital_auto",
        description="Ultra <script>alert('xss')</script> & fast delivery",
        warranty_note="30 <days> & full support",
    )
    await bulk_import_stock(db_session, prod.id, "nf-1\nnf-2")
    await set_setting(db_session, "shop_name", "Shop <Pro> & Co")
    await db_session.commit()

    # Sender NOT in DB, Telegram client language_code="en-US"
    stranger_tg_id = 830999
    iq_en = _make_inline_query("Netflix", user_id=stranger_tg_id, language_code="en-US", bot_username="testbot")
    await inline_handlers.on_inline_query(iq_en)

    results = iq_en.answer.await_args.args[0]
    assert len(results) == 1
    art = results[0]
    assert "75,000 VND" in art.title
    assert "2 left" in art.description

    html_text = art.input_message_content.message_text
    assert "<script>" not in html_text
    assert "&lt;script&gt;alert('xss')&lt;/script&gt;" in html_text
    assert "Netflix &lt;4K&gt; &amp; UHD" in html_text
    assert "30 &lt;days&gt; &amp; full support" in html_text
    assert "Streaming &amp; &lt;VIP&gt;" in html_text
    assert "Shop &lt;Pro&gt; &amp; Co" in html_text
    assert "<s>120,000 VND</s>" in html_text

    btn = art.reply_markup.inline_keyboard[0][0]
    assert btn.text == "⚡ View & Buy Now"
    assert btn.url == f"https://t.me/testbot?start=buy_{prod.id}_ref_{stranger_tg_id}"

    # Existing DB user with language="en" overrides Telegram language_code="vi"
    en_user, _ = await get_or_create_user(
        db_session, tg_id=830111, username="en_pref", full_name="EN Pref", language_code="en"
    )
    await db_session.commit()
    iq_pref = _make_inline_query("Netflix", user_id=en_user.tg_id, language_code="vi", bot_username="testbot")
    await inline_handlers.on_inline_query(iq_pref)
    pref_art = iq_pref.answer.await_args.args[0][0]
    assert pref_art.reply_markup.inline_keyboard[0][0].text == "⚡ View & Buy Now"
    assert "75,000 VND" in pref_art.title


# --- 4. Inline Mode: Maintenance Mode & Banned User Suppression ---

@pytest.mark.asyncio
async def test_inline_maintenance_mode_and_banned_user(db_session: AsyncSession) -> None:
    cat = await create_category(db_session, name="Keys", emoji="🔑")
    await create_product(db_session, category_id=cat.id, name="Windows Pro Key", price=99_000)
    regular_user, _ = await get_or_create_user(
        db_session, tg_id=840001, username="normal", full_name="Normal User"
    )
    await set_setting(db_session, "maintenance_mode", "1")
    await db_session.commit()

    # Non-admin suppressed during maintenance mode
    iq_user = _make_inline_query("Windows", user_id=regular_user.tg_id, bot_username="testbot")
    await inline_handlers.on_inline_query(iq_user)
    assert iq_user.answer.await_args.args[0] == []
    assert iq_user.answer.await_args.kwargs["is_personal"] is True

    # Admin (999001 from conftest ADMIN_IDS) allowed during maintenance mode
    iq_admin = _make_inline_query("Windows", user_id=999001, bot_username="testbot")
    await inline_handlers.on_inline_query(iq_admin)
    admin_results = iq_admin.answer.await_args.args[0]
    assert len(admin_results) == 1
    assert "Windows Pro Key" in admin_results[0].title

    # Disable maintenance, ban regular user -> suppressed
    await set_setting(db_session, "maintenance_mode", "0")
    await set_user_ban(db_session, regular_user.id, True, "spam")
    await db_session.commit()

    iq_banned = _make_inline_query("Windows", user_id=regular_user.tg_id, bot_username="testbot")
    await inline_handlers.on_inline_query(iq_banned)
    assert iq_banned.answer.await_args.args[0] == []


# --- 5. Profile Card: /profile, profile:view, VIP Progress, Stats & Bilingual ---

@pytest.mark.asyncio
async def test_profile_command_and_callback_bilingual_card_contents(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PUBLIC_BASE_URL", "http://localhost:8080")
    get_settings.cache_clear()

    user, _ = await get_or_create_user(
        db_session,
        tg_id=850001,
        username="gold_star",
        full_name="Alice <Gold> & Co",
        language_code="vi",
    )
    # Two referrals invited by user
    await get_or_create_user(db_session, tg_id=850002, full_name="Ref One", referrer_tg_id=user.tg_id)
    await get_or_create_user(db_session, tg_id=850003, full_name="Ref Two", referrer_tg_id=user.tg_id)

    # Seed balance + 2 completed orders + VIP Gold spend
    await adjust_wallet_balance(
        db_session, user.id, 3_000_000, tx_type="deposit", description="topup"
    )
    cat = await create_category(db_session, name="VIP Goods", emoji="💎")
    prod = await create_product(db_session, category_id=cat.id, name="Pro License", price=100_000)
    await bulk_import_stock(db_session, prod.id, "lic-1\nlic-2")
    await checkout_items(db_session, user_id=user.id, items_spec=[(prod.id, 1)])
    await checkout_items(db_session, user_id=user.id, items_spec=[(prod.id, 1)])

    user.balance = 350_000
    user.total_spent = 2_500_000  # Gold tier (2M..5M), 5% discount
    user.points = 45
    user.total_points_earned = 120
    await db_session.flush()

    # 1) /profile command in VI
    msg = _make_message(text="/profile", user_id=user.tg_id)
    fsm = _make_fsm(user_id=user.tg_id)
    await profile_handlers.cmd_profile(
        msg, fsm, db_session, user, DEFAULT_SHOP_SETTINGS, "vi"
    )

    msg.answer.assert_awaited_once()
    vi_text = msg.answer.await_args.kwargs["text"]
    vi_kb = msg.answer.await_args.kwargs["reply_markup"]

    assert "THẺ THÀNH VIÊN VIP" in vi_text
    assert "Alice &lt;Gold&gt; &amp; Co" in vi_text
    assert "@gold_star" in vi_text
    assert f"#{user.id}" in vi_text
    assert str(user.tg_id) in vi_text
    assert "🥇" in vi_text and "Vàng" in vi_text and "-5%" in vi_text
    assert "█" in vi_text and "░" in vi_text
    assert "350.000đ" in vi_text
    assert "45 điểm" in vi_text
    assert "120 điểm" in vi_text
    assert "Tổng đơn hàng:</b> <b>2</b>" in vi_text
    assert "2.500.000đ" in vi_text
    assert "Bạn bè đã mời:</b> <b>2</b>" in vi_text
    assert f"NAPU{user.id}" in vi_text
    assert "🇻🇳 Tiếng Việt" in vi_text

    vi_cbs = [b.callback_data for b in _all_buttons(vi_kb) if b.callback_data]
    assert vi_cbs == [
        "checkin:do",
        "shop:favs",
        "wallet:deposit",
        "orders:list",
        "aff:menu",
        "profile:lang",
    ]
    assert all(b.web_app is None for b in _all_buttons(vi_kb))

    # 2) profile:view callback in EN
    cb = _make_callback("profile:view", user_id=user.tg_id, language_code="en")
    await profile_handlers.cb_profile_view(
        cb, fsm, db_session, user, DEFAULT_SHOP_SETTINGS, "en"
    )
    cb.answer.assert_awaited_once()
    en_text = cb.message.edit_text.await_args.kwargs["text"]
    en_kb = cb.message.edit_text.await_args.kwargs["reply_markup"]

    assert "VIP MEMBERSHIP CARD" in en_text
    assert "Gold" in en_text and "-5%" in en_text
    assert "350,000 VND" in en_text
    assert "45 pts" in en_text and "120 pts" in en_text
    assert "Total Orders:</b> <b>2</b>" in en_text
    assert "2,500,000 VND" in en_text
    assert "Invited Referrals:</b> <b>2</b>" in en_text
    assert f"NAPU{user.id}" in en_text
    assert "🇺🇸 English" in en_text

    en_texts = [b.text for b in _all_buttons(en_kb)]
    assert "📅 Check-in" in en_texts
    assert "❤️ Favorites" in en_texts
    assert "💰 Top-up" in en_texts
    assert "📦 Orders" in en_texts
    assert "🎁 Affiliate & Points" in en_texts
    assert "🌐 Language" in en_texts

    # 3) Diamond max tier progress bar
    user.total_spent = 6_000_000
    msg_max = _make_message(text="/profile", user_id=user.tg_id)
    await profile_handlers.cmd_profile(
        msg_max, fsm, db_session, user, DEFAULT_SHOP_SETTINGS, "en"
    )
    max_text = msg_max.answer.await_args.kwargs["text"]
    assert "💎" in max_text and "Diamond" in max_text
    assert "<code>[████████]</code> 100%" in max_text
    assert inline_handlers.router.name == "inline"
    assert profile_handlers.router.name == "profile"
    get_settings.cache_clear()


# --- 6. Profile Mini App HTTPS Guard & profile:lang Callback ---

@pytest.mark.asyncio
async def test_profile_miniapp_https_guard_and_lang_callback(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # URL validation unit matrix
    assert is_valid_https_miniapp_url("https://shop.example.com") is True
    assert is_valid_https_miniapp_url("https://sub.shop.example.com/app") is True
    assert resolve_miniapp_url("https://shop.example.com/") == "https://shop.example.com/app"
    assert resolve_miniapp_url("https://shop.example.com/app") == "https://shop.example.com/app"

    for bad_url in (
        "",
        None,
        "http://localhost:8080",
        "https://localhost:8443",
        "http://shop.example.com",
        "https://127.0.0.1",
        "https://192.168.1.50",
        "https://10.0.0.1",
        "https://internal",
        "javascript:alert(1)",
        "https://user:pass@shop.example.com",
    ):
        assert is_valid_https_miniapp_url(bad_url) is False, f"Should reject {bad_url!r}"
        kb_bad = profile_kb("vi", miniapp_url=bad_url)
        assert all(b.web_app is None for b in _all_buttons(kb_bad))

    user, _ = await get_or_create_user(db_session, tg_id=860001, full_name="MiniApp Tester")
    fsm = _make_fsm(user_id=user.tg_id)

    # HTTPS public URL -> WebApp button present with /app
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://shop.example.com")
    get_settings.cache_clear()
    try:
        msg_https = _make_message(text="/profile", user_id=user.tg_id)
        await profile_handlers.cmd_profile(
            msg_https, fsm, db_session, user, DEFAULT_SHOP_SETTINGS, "vi"
        )
        kb_https = msg_https.answer.await_args.kwargs["reply_markup"]
        web_btns = [b for b in _all_buttons(kb_https) if b.web_app is not None]
        assert len(web_btns) == 1
        assert web_btns[0].text == "📱 Mở Shop Mini App"
        assert web_btns[0].web_app.url == "https://shop.example.com/app"

        # EN label check
        msg_https_en = _make_message(text="/profile", user_id=user.tg_id)
        await profile_handlers.cmd_profile(
            msg_https_en, fsm, db_session, user, DEFAULT_SHOP_SETTINGS, "en"
        )
        kb_https_en = msg_https_en.answer.await_args.kwargs["reply_markup"]
        web_btns_en = [b for b in _all_buttons(kb_https_en) if b.web_app is not None]
        assert len(web_btns_en) == 1
        assert web_btns_en[0].text == "📱 Open Shop Mini App"
        assert web_btns_en[0].web_app.url == "https://shop.example.com/app"

        # Localhost HTTP URL -> WebApp button omitted
        monkeypatch.setenv("PUBLIC_BASE_URL", "http://localhost:8080")
        get_settings.cache_clear()
        msg_local = _make_message(text="/profile", user_id=user.tg_id)
        await profile_handlers.cmd_profile(
            msg_local, fsm, db_session, user, DEFAULT_SHOP_SETTINGS, "vi"
        )
        kb_local = msg_local.answer.await_args.kwargs["reply_markup"]
        assert all(b.web_app is None for b in _all_buttons(kb_local))
    finally:
        monkeypatch.delenv("PUBLIC_BASE_URL", raising=False)
        get_settings.cache_clear()

    # profile:lang callback shows language_picker_kb
    cb_lang = _make_callback("profile:lang", user_id=user.tg_id)
    await profile_handlers.cb_profile_lang(cb_lang, fsm, "en")
    cb_lang.answer.assert_awaited_once()
    lang_kb = cb_lang.message.edit_text.await_args.kwargs["reply_markup"]
    lang_cbs = [b.callback_data for b in _all_buttons(lang_kb)]
    lang_texts = [b.text for b in _all_buttons(lang_kb)]
    assert lang_cbs == ["lang:vi", "lang:en"]
    assert any("✅" in txt and "English" in txt for txt in lang_texts)


# --- 7. Global Resilient Error Handler ---

@pytest.mark.asyncio
async def test_error_handler_callback_message_resilience_and_registration(
    db_session: AsyncSession,
) -> None:
    # 1) Registration attaches on_bot_error to dp.errors
    dp = Dispatcher()
    assert len(dp.errors.handlers) == 0
    register_error_handler(dp)
    assert len(dp.errors.handlers) == 1
    assert dp.errors.handlers[0].callback is on_bot_error

    # 2) CallbackQuery error in VI -> answers callback with alert so spinner never hangs
    cq_vi = _make_callback("shop:broken", user_id=870001, language_code="vi")
    upd_cq_vi = SimpleNamespace(update_id=101, callback_query=cq_vi, message=None, inline_query=None)
    ev_cq_vi = SimpleNamespace(update=upd_cq_vi, exception=RuntimeError("boom vi"))
    assert await on_bot_error(ev_cq_vi) is True  # type: ignore[arg-type]
    cq_vi.answer.assert_awaited_once_with(tp("err_generic", "vi"), show_alert=True)

    # 3) CallbackQuery error in EN (via language_code)
    cq_en = _make_callback("shop:broken", user_id=870002, language_code="en-GB")
    upd_cq_en = SimpleNamespace(update_id=102, callback_query=cq_en, message=None, inline_query=None)
    ev_cq_en = SimpleNamespace(update=upd_cq_en, exception=ValueError("boom en"))
    assert await on_bot_error(ev_cq_en) is True  # type: ignore[arg-type]
    cq_en.answer.assert_awaited_once_with(tp("err_generic", "en"), show_alert=True)

    # 4) DB-stored language preference resolves even when language_code is None
    en_db_user, _ = await get_or_create_user(
        db_session, tg_id=870003, full_name="DB EN User", language_code="en"
    )
    await db_session.commit()
    msg_db_en = _make_message(text="/broken", user_id=en_db_user.tg_id, language_code=None)
    upd_msg_db = SimpleNamespace(update_id=103, callback_query=None, message=msg_db_en, inline_query=None)
    ev_msg_db = SimpleNamespace(update=upd_msg_db, exception=RuntimeError("db en err"))
    assert await on_bot_error(ev_msg_db) is True  # type: ignore[arg-type]
    msg_db_en.answer.assert_awaited_once_with(tp("err_generic", "en"))

    # 5) Message error in VI
    msg_vi = _make_message(text="/oops", user_id=870004, language_code="vi")
    upd_msg_vi = SimpleNamespace(update_id=104, callback_query=None, message=msg_vi, inline_query=None)
    ev_msg_vi = SimpleNamespace(update=upd_msg_vi, exception=KeyError("missing"))
    assert await on_bot_error(ev_msg_vi) is True  # type: ignore[arg-type]
    msg_vi.answer.assert_awaited_once_with(tp("err_generic", "vi"))

    # 6) Nested Telegram send failures NEVER re-raise (callback, message, inline)
    cq_fail = _make_callback("broken", user_id=870005, language_code="vi")
    cq_fail.answer = AsyncMock(side_effect=RuntimeError("query is too old"))
    ev_cq_fail = SimpleNamespace(
        update=SimpleNamespace(update_id=105, callback_query=cq_fail, message=None, inline_query=None),
        exception=RuntimeError("handler crash"),
    )
    assert await on_bot_error(ev_cq_fail) is True  # type: ignore[arg-type]
    cq_fail.answer.assert_awaited_once()

    msg_fail = _make_message(text="hi", user_id=870006, language_code="en")
    msg_fail.answer = AsyncMock(side_effect=RuntimeError("Forbidden: bot was blocked"))
    ev_msg_fail = SimpleNamespace(
        update=SimpleNamespace(update_id=106, callback_query=None, message=msg_fail, inline_query=None),
        exception=RuntimeError("handler crash"),
    )
    assert await on_bot_error(ev_msg_fail) is True  # type: ignore[arg-type]
    msg_fail.answer.assert_awaited_once()

    iq_fail = _make_inline_query("abc", user_id=870007, language_code="vi")
    iq_fail.answer = AsyncMock(side_effect=RuntimeError("inline expired"))
    ev_iq_fail = SimpleNamespace(
        update=SimpleNamespace(update_id=107, callback_query=None, message=None, inline_query=iq_fail),
        exception=RuntimeError("inline crash"),
    )
    assert await on_bot_error(ev_iq_fail) is True  # type: ignore[arg-type]
    iq_fail.answer.assert_awaited_once()

    # 7) Update is None -> returns True cleanly without crashing
    ev_none = SimpleNamespace(update=None, exception=RuntimeError("orphan error"))
    assert await on_bot_error(ev_none) is True  # type: ignore[arg-type]

    # 8) Real aiogram ErrorEvent model validation works seamlessly
    real_err_event = ErrorEvent(update=Update(update_id=999), exception=RuntimeError("real update"))
    assert await on_bot_error(real_err_event) is True
