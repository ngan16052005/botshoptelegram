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
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers import admin as admin_handlers
from app.bot.handlers.admin import AdminFilter
from app.bot.i18n.admin import ADMIN_MESSAGES, ta
from app.bot.keyboards import (
    admin_coupons_kb,
    admin_deposit_action_kb,
    admin_deposits_list_kb,
    admin_home_kb,
    admin_manual_order_kb,
    admin_orders_list_kb,
    admin_product_manage_kb,
    admin_products_kb,
    admin_settings_kb,
    admin_stock_clear_confirm_kb,
    admin_user_manage_kb,
    admin_users_list_kb,
    cart_kb,
    categories_kb,
    deposit_amount_kb,
    deposit_invoice_kb,
    main_reply_keyboard,
    order_detail_kb,
    orders_list_kb,
    product_detail_kb,
    products_list_kb,
    quick_buy_confirm_kb,
    quick_buy_qty_kb,
    ticket_detail_kb,
    tickets_menu_kb,
    wallet_menu_kb,
)
from app.bot.loader import create_dispatcher
from app.bot.states import AdminStates
from app.models import Deposit, Ticket, TicketMessage, utcnow
from app.services.catalog_service import (
    create_category,
    create_product,
    get_product_with_stock,
)
from app.services.order_service import checkout_items
from app.services.payment_service import create_deposit
from app.services.stock_service import bulk_import_stock, count_available_stock
from app.services.user_service import adjust_wallet_balance, get_or_create_user, get_user_by_id


# --- Test Harness Helpers ---

def _make_fsm(user_id: int = 999001, chat_id: int = 999001) -> FSMContext:
    storage = MemoryStorage()
    key = StorageKey(bot_id=123456, chat_id=chat_id, user_id=user_id)
    return FSMContext(storage=storage, key=key)


def _make_bot() -> SimpleNamespace:
    return SimpleNamespace(
        id=123456,
        send_message=AsyncMock(),
        send_photo=AsyncMock(),
        download=AsyncMock(),
    )


def _make_message(
    *,
    text: str | None = None,
    user_id: int = 999001,
    bot: SimpleNamespace | None = None,
    photo: list[SimpleNamespace] | None = None,
    document: object | None = None,
) -> MagicMock:
    bot_obj = bot or _make_bot()
    msg = MagicMock(spec=Message)
    msg.text = text
    msg.caption = None
    msg.photo = photo or []
    msg.document = document
    msg.from_user = SimpleNamespace(id=user_id, username="admin", full_name="Admin")
    msg.bot = bot_obj
    msg.answer = AsyncMock()
    msg.answer_document = AsyncMock()
    msg.answer_photo = AsyncMock()
    msg.edit_text = AsyncMock()
    return msg


def _make_callback(
    data: str,
    *,
    user_id: int = 999001,
    bot: SimpleNamespace | None = None,
) -> MagicMock:
    bot_obj = bot or _make_bot()
    msg = _make_message(text="previous", user_id=user_id, bot=bot_obj)
    cb = MagicMock(spec=CallbackQuery)
    cb.data = data
    cb.from_user = SimpleNamespace(id=user_id, username="admin", full_name="Admin")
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


# --- 1. Dispatcher, Router & AdminFilter ---

@pytest.mark.asyncio
async def test_dispatcher_router_loading_and_admin_filter() -> None:
    dp = create_dispatcher()
    router_names = [r.name for r in dp.sub_routers]
    assert "admin" in router_names
    assert router_names[0] == "admin"

    # Both message and callback_query filters on admin router must contain AdminFilter
    msg_filters = [type(f.callback) for f in admin_handlers.router.message._handler.filters]
    cb_filters = [type(f.callback) for f in admin_handlers.router.callback_query._handler.filters]
    assert AdminFilter in msg_filters
    assert AdminFilter in cb_filters

    filt = AdminFilter()
    assert await filt(_make_message(user_id=999001)) is True
    assert await filt(_make_callback("adm:home", user_id=999001)) is True
    assert await filt(_make_message(user_id=12345)) is False
    assert await filt(_make_callback("adm:home", user_id=12345)) is False
    assert await filt(SimpleNamespace(from_user=None)) is False


# --- 2. Bilingual VI/EN Admin i18n Integrity ---

def test_bilingual_admin_i18n_completeness_and_usage() -> None:
    formatter = string.Formatter()
    assert len(ADMIN_MESSAGES) > 100

    for key, entry in ADMIN_MESSAGES.items():
        assert "vi" in entry and "en" in entry, f"Missing locale for {key}"
        assert entry["vi"].strip() and entry["en"].strip(), f"Empty string for {key}"
        vi_fields = {fld for _, fld, _, _ in formatter.parse(entry["vi"]) if fld is not None}
        en_fields = {fld for _, fld, _, _ in formatter.parse(entry["en"]) if fld is not None}
        assert vi_fields == en_fields, f"Placeholder mismatch in {key}: {vi_fields} vs {en_fields}"

    # Verify helper normalization and fallback
    assert "ADMIN CONTROL PANEL" in ta(
        "home_text",
        "en-US",
        rev_today="0 VND",
        orders_today=0,
        rev_30d="0 VND",
        dep_today="0 VND",
        total_users=1,
        new_users_today=1,
        pending_orders=0,
        pending_deposits=0,
        open_tickets=0,
    )
    assert "BẢNG ĐIỀU KHIỂN" in ta(
        "home_text",
        "fr",
        rev_today="0đ",
        orders_today=0,
        rev_30d="0đ",
        dep_today="0đ",
        total_users=1,
        new_users_today=1,
        pending_orders=0,
        pending_deposits=0,
        open_tickets=0,
    )
    assert ta("nonexistent_key_xyz", "en") == "nonexistent_key_xyz"

    # Verify every literal ta(...) call in admin.py and keyboards.py uses a real key & exact kwargs
    root = Path(__file__).resolve().parent.parent.parent
    for rel in ("app/bot/handlers/admin.py", "app/bot/keyboards/common.py"):
        tree = ast.parse((root / rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "ta"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
            ):
                k = node.args[0].value
                assert k in ADMIN_MESSAGES, f"Unknown ta key {k!r} in {rel}:{node.lineno}"
                expected = {
                    fld for _, fld, _, _ in formatter.parse(ADMIN_MESSAGES[k]["vi"]) if fld is not None
                }
                given = {kw.arg for kw in node.keywords if kw.arg and kw.arg != "lang"}
                assert expected == given, f"Kwargs mismatch for {k} in {rel}:{node.lineno}"


# --- 3. Admin & Customer Keyboards Backwards Compatibility ---

@pytest.mark.asyncio
async def test_keyboards_backwards_compat_and_admin_keyboards(db_session: AsyncSession) -> None:
    # Existing customer keyboards keep exact signatures
    assert main_reply_keyboard(is_admin=True, lang="vi").keyboard
    assert main_reply_keyboard(is_admin=False, lang="en").keyboard
    assert wallet_menu_kb("en").inline_keyboard
    assert deposit_amount_kb("vi").inline_keyboard
    assert deposit_invoice_kb(1, "en").inline_keyboard
    assert quick_buy_qty_kb(1, 10, "vi").inline_keyboard
    assert quick_buy_confirm_kb(1, 2, has_coupon=True, lang="en").inline_keyboard
    assert cart_kb([(1, "Prod", 2)], has_coupon=False, lang="vi").inline_keyboard

    cat = await create_category(db_session, "Keys", emoji="🔑")
    p_dig = await create_product(db_session, category_id=cat.id, name="Key Auto", price=20000)
    p_man = await create_product(
        db_session,
        category_id=cat.id,
        name="Upgrade Service",
        price=99000,
        product_type="manual_service",
        input_prompt="Send email",
    )
    await bulk_import_stock(db_session, p_dig.id, "K1\nK2")
    pws_dig = await get_product_with_stock(db_session, p_dig.id)
    pws_man = await get_product_with_stock(db_session, p_man.id)
    assert pws_dig is not None and pws_man is not None

    assert categories_kb([(cat, 2)], "en").inline_keyboard
    assert products_list_kb([pws_dig], cat.id, 0, lang="en").inline_keyboard
    assert product_detail_kb(pws_dig, "vi").inline_keyboard
    assert orders_list_kb([], "vi").inline_keyboard
    tk = Ticket(
        id=1,
        ticket_code="TK1",
        user_id=1,
        subject="Test",
        status="open",
        created_at=utcnow(),
        updated_at=utcnow(),
        messages=[TicketMessage(id=1, ticket_id=1, sender_role="user", message="hi", created_at=utcnow())],
    )
    assert tickets_menu_kb([tk], support_username="sup", lang="en").inline_keyboard
    assert ticket_detail_kb(tk, is_admin_view=True, lang="en").inline_keyboard

    # Admin Home keyboard (VI & EN + URL filtering)
    home_vi = admin_home_kb(pending_orders=3, pending_deposits=2, open_tickets=1, web_url="http://localhost:8000", lang="vi")
    cbs_vi = _flatten_callbacks(home_vi)
    assert "adm:orders:all:0" in cbs_vi
    assert "adm:pending_orders" in cbs_vi
    assert "adm:deps:pending:0" in cbs_vi
    assert "adm:prods:0" in cbs_vi
    assert all(btn.url is None for row in home_vi.inline_keyboard for btn in row)

    home_en = admin_home_kb(web_url="https://shop.example.com", lang="en")
    texts_en = _flatten_texts(home_en)
    assert any("All Orders" in x for x in texts_en)
    assert any(btn.url == "https://shop.example.com/admin" for row in home_en.inline_keyboard for btn in row)

    # Backwards-compatible 1-arg / 2-arg calls (used by notifications.py)
    dep_kb = admin_deposit_action_kb(77)
    dep_cbs = _flatten_callbacks(dep_kb)
    assert "adm:dep_ok:77" in dep_cbs
    assert "adm:dep_custom:77" in dep_cbs
    assert "adm:dep_no:77" in dep_cbs

    ord_pend_cbs = _flatten_callbacks(admin_manual_order_kb(10, "pending"))
    assert "adm:ord_proc:10" in ord_pend_cbs
    assert "adm:ord_done:10" in ord_pend_cbs
    assert "adm:ord_refund:10" in ord_pend_cbs

    ord_comp_cbs = _flatten_callbacks(admin_manual_order_kb(10, "completed", has_digital_payload=True, user_id=5))
    assert "adm:ord_proc:10" not in ord_comp_cbs
    assert "adm:ord_done:10" not in ord_comp_cbs
    assert "adm:ord_refund:10" in ord_comp_cbs
    assert "adm:ord_txt:10" in ord_comp_cbs
    assert "adm:u_view:5" in ord_comp_cbs

    ord_ref_cbs = _flatten_callbacks(admin_manual_order_kb(10, "refunded"))
    assert "adm:ord_refund:10" not in ord_ref_cbs

    # Product management keyboards: digital vs manual
    dig_cbs = _flatten_callbacks(admin_product_manage_kb(pws_dig, lang="en"))
    assert f"adm:stock_in:{p_dig.id}" in dig_cbs
    assert f"adm:stock_out:{p_dig.id}" in dig_cbs
    assert f"adm:stock_clear:{p_dig.id}" in dig_cbs
    assert f"adm:prod_name:{p_dig.id}" in dig_cbs
    assert f"adm:prod_desc:{p_dig.id}" in dig_cbs
    assert f"adm:prod_img:{p_dig.id}" in dig_cbs
    assert f"adm:prod_warranty:{p_dig.id}" in dig_cbs
    assert f"adm:prod_prompt:{p_dig.id}" not in dig_cbs

    man_cbs = _flatten_callbacks(admin_product_manage_kb(pws_man, lang="vi"))
    assert f"adm:stock_clear:{p_man.id}" not in man_cbs
    assert f"adm:prod_prompt:{p_man.id}" in man_cbs
    assert f"adm:prod_warranty:{p_man.id}" in man_cbs

    # 2-step clear stock confirm keyboard
    clear_cbs = _flatten_callbacks(admin_stock_clear_confirm_kb(p_dig.id, lang="en"))
    assert f"adm:stock_clear_ok:{p_dig.id}" in clear_cbs
    assert f"adm:prod:{p_dig.id}" in clear_cbs

    # Settings & Coupons EN rendering
    st_kb_en = admin_settings_kb({"maintenance_mode": "1"}, lang="en")
    assert any("Maintenance: ON" in x for x in _flatten_texts(st_kb_en))
    assert admin_coupons_kb([], lang="en").inline_keyboard


# --- 4. Orders Hub, Pagination, Lookup, .txt Export & Completed Refund ---

@pytest.mark.asyncio
async def test_admin_orders_hub_lookup_export_and_refund(db_session: AsyncSession) -> None:
    user, _ = await get_or_create_user(
        db_session, tg_id=50001, username="alice", full_name="Alice <Test>", language_code="en"
    )
    await adjust_wallet_balance(
        db_session, user_id=user.id, delta=2_000_000, tx_type="deposit", description="seed", allow_negative=True
    )
    cat = await create_category(db_session, "Digital", emoji="⚡")
    p_dig = await create_product(db_session, category_id=cat.id, name="Key <Pro>", price=10000)
    p_man = await create_product(
        db_session, category_id=cat.id, name="Service <VIP>", price=25000, product_type="manual_service"
    )
    await bulk_import_stock(db_session, p_dig.id, "\n".join(f"SECRET-KEY-{i}" for i in range(20)))

    created_orders = []
    for i in range(10):
        res = await checkout_items(db_session, user_id=user.id, items_spec=[(p_dig.id, 1)])
        created_orders.append(res.order)
    res_man = await checkout_items(
        db_session,
        user_id=user.id,
        items_spec=[(p_man.id, 1)],
        customer_note="Upgrade <alice@example.com>",
    )
    await db_session.commit()

    fsm = _make_fsm()

    # Orders hub pagination page 0 (page size 8) -> has Next button
    cb0 = _make_callback("adm:orders:all:0")
    await admin_handlers.cb_admin_orders_hub(cb0, fsm, db_session, lang="vi")
    cb0.answer.assert_awaited_once()
    kb0 = cb0.message.edit_text.call_args.kwargs["reply_markup"]
    cbs0 = _flatten_callbacks(kb0)
    assert "adm:orders:all:1" in cbs0
    assert "adm:orders:pending:0" in cbs0
    assert "adm:ord_search" in cbs0

    # Out-of-bounds page clamps cleanly to last page (page 1)
    cb_oob = _make_callback("adm:orders:all:99")
    await admin_handlers.cb_admin_orders_hub(cb_oob, fsm, db_session, lang="en")
    cb_oob.answer.assert_awaited_once()
    txt_oob = cb_oob.message.edit_text.call_args.kwargs["text"]
    assert "Page 2/2" in txt_oob

    # Filter pending -> shows only the 1 manual order
    cb_pend = _make_callback("adm:orders:pending:0")
    await admin_handlers.cb_admin_orders_hub(cb_pend, fsm, db_session, lang="vi")
    kb_pend = cb_pend.message.edit_text.call_args.kwargs["reply_markup"]
    ord_btns = [c for c in _flatten_callbacks(kb_pend) if c.startswith("adm:ord:")]
    assert ord_btns == [f"adm:ord:{res_man.order.id}"]

    # Search by order code via FSM
    cb_s = _make_callback("adm:ord_search")
    await admin_handlers.cb_admin_order_search_start(cb_s, fsm, lang="en")
    cb_s.answer.assert_awaited_once()
    assert await fsm.get_state() == AdminStates.search_order.state

    # Invalid code keeps state
    msg_bad = _make_message(text="ORD_NOT_REAL")
    await admin_handlers.msg_admin_order_search_exec(msg_bad, fsm, db_session, lang="en")
    assert await fsm.get_state() == AdminStates.search_order.state
    assert "ORD_NOT_REAL" in msg_bad.answer.call_args.args[0]

    # Valid digital order code -> clears state, shows escaped HTML & .txt button
    target_dig_ord = created_orders[0]
    msg_ok = _make_message(text=target_dig_ord.order_code)
    await admin_handlers.msg_admin_order_search_exec(msg_ok, fsm, db_session, lang="en")
    assert await fsm.get_state() is None
    detail_txt = msg_ok.answer.call_args.args[0]
    assert "Key &lt;Pro&gt;" in detail_txt
    assert "Alice &lt;Test&gt;" in detail_txt
    assert "SECRET-KEY-" in detail_txt
    detail_cbs = _flatten_callbacks(msg_ok.answer.call_args.kwargs["reply_markup"])
    assert f"adm:ord_txt:{target_dig_ord.id}" in detail_cbs
    assert f"adm:ord_refund:{target_dig_ord.id}" in detail_cbs

    # Export delivered digital payload as .txt
    cb_txt = _make_callback(f"adm:ord_txt:{target_dig_ord.id}")
    await admin_handlers.cb_admin_order_export_txt(cb_txt, db_session, lang="en")
    cb_txt.answer.assert_awaited_once()
    cb_txt.message.answer_document.assert_awaited_once()
    doc_file = cb_txt.message.answer_document.call_args.args[0]
    assert doc_file.filename == f"{target_dig_ord.order_code}.txt"
    assert b"SECRET-KEY-" in doc_file.data

    # Mark manual order processing -> notifies English user in EN
    bot = _make_bot()
    cb_proc = _make_callback(f"adm:ord_proc:{res_man.order.id}", bot=bot)
    await admin_handlers.cb_admin_order_proc(cb_proc, db_session, lang="vi")
    cb_proc.answer.assert_awaited_once()
    assert bot.send_message.await_count == 1
    assert "being processed" in bot.send_message.call_args.kwargs["text"]

    # Refund a COMPLETED order -> credits wallet & notifies user in EN
    bal_before = (await get_user_by_id(db_session, user.id)).balance
    cb_ref = _make_callback(f"adm:ord_refund:{target_dig_ord.id}", bot=bot)
    await admin_handlers.cb_admin_order_refund_start(cb_ref, fsm, db_session, lang="vi")
    cb_ref.answer.assert_awaited_once()
    assert await fsm.get_state() == AdminStates.refund_order.state

    msg_ref = _make_message(text="Customer requested refund", bot=bot)
    await admin_handlers.msg_admin_order_refund_exec(msg_ref, fsm, db_session, lang="vi")
    assert await fsm.get_state() is None
    user_after = await get_user_by_id(db_session, user.id)
    assert user_after is not None
    assert user_after.balance == bal_before + target_dig_ord.total_amount
    assert "REFUNDED" in bot.send_message.call_args.kwargs["text"]


# --- 5. Product Pagination (10/page), Full Editing, Category Edit & 2-Step Stock Clear ---

@pytest.mark.asyncio
async def test_admin_products_pagination_editing_category_edit_and_stock_clear(
    db_session: AsyncSession,
) -> None:
    cat = await create_category(db_session, "Old Cat", emoji="📦")
    products = []
    for i in range(15):
        p = await create_product(
            db_session,
            category_id=cat.id,
            name=f"Prod {i:02d}",
            price=10000 + i * 1000,
            product_type="digital_auto" if i < 14 else "manual_service",
        )
        products.append(p)
    await db_session.commit()

    fsm = _make_fsm()

    # Page 0: exactly 10 products + Next button (adm:prods:1)
    cb_p0 = _make_callback("adm:prods:0")
    await admin_handlers.cb_admin_prods_page(cb_p0, fsm, db_session, lang="vi")
    cb_p0.answer.assert_awaited_once()
    kb_p0 = cb_p0.message.edit_text.call_args.kwargs["reply_markup"]
    cbs_p0 = _flatten_callbacks(kb_p0)
    prod_btns_p0 = [c for c in cbs_p0 if c.startswith("adm:prod:")]
    assert len(prod_btns_p0) == 10
    assert "adm:prods:1" in cbs_p0
    assert "adm:prods:-1" not in cbs_p0

    # Page 1: remaining 5 products + Prev button (adm:prods:0)
    cb_p1 = _make_callback("adm:prods:1")
    await admin_handlers.cb_admin_prods_page(cb_p1, fsm, db_session, lang="en")
    cb_p1.answer.assert_awaited_once()
    kb_p1 = cb_p1.message.edit_text.call_args.kwargs["reply_markup"]
    cbs_p1 = _flatten_callbacks(kb_p1)
    assert len([c for c in cbs_p1 if c.startswith("adm:prod:")]) == 5
    assert "adm:prods:0" in cbs_p1
    assert "adm:prods:2" not in cbs_p1

    # Edit product fields: name, desc, image (URL, photo, CLEAR), warranty, manual prompt
    dig = products[0]
    man = products[-1]

    # Name
    await admin_handlers.cb_admin_prod_name(_make_callback(f"adm:prod_name:{dig.id}"), fsm, db_session, lang="en")
    assert await fsm.get_state() == AdminStates.edit_product_name.state
    await admin_handlers.msg_admin_prod_name(_make_message(text="Renamed <Key>"), fsm, db_session, lang="en")
    assert await fsm.get_state() is None

    # Description
    await admin_handlers.cb_admin_prod_desc(_make_callback(f"adm:prod_desc:{dig.id}"), fsm, db_session, lang="en")
    await admin_handlers.msg_admin_prod_desc(_make_message(text="Fresh desc"), fsm, db_session, lang="en")

    # Image via URL -> then photo file_id -> then CLEAR
    await admin_handlers.cb_admin_prod_img(_make_callback(f"adm:prod_img:{dig.id}"), fsm, db_session, lang="en")
    await admin_handlers.msg_admin_prod_img(_make_message(text="https://cdn.example.com/a.png"), fsm, db_session, lang="en")
    pws = await get_product_with_stock(db_session, dig.id)
    assert pws is not None and pws.product.image_url == "https://cdn.example.com/a.png"

    await admin_handlers.cb_admin_prod_img(_make_callback(f"adm:prod_img:{dig.id}"), fsm, db_session, lang="vi")
    await admin_handlers.msg_admin_prod_img(
        _make_message(photo=[SimpleNamespace(file_id="AgACAgUAAxkBAAI_small"), SimpleNamespace(file_id="AgACAgUAAxkBAAI_big")]),
        fsm,
        db_session,
        lang="vi",
    )
    pws = await get_product_with_stock(db_session, dig.id)
    assert pws is not None and pws.product.image_url == "AgACAgUAAxkBAAI_big"

    await admin_handlers.cb_admin_prod_img(_make_callback(f"adm:prod_img:{dig.id}"), fsm, db_session, lang="vi")
    await admin_handlers.msg_admin_prod_img(_make_message(text="CLEAR"), fsm, db_session, lang="vi")
    pws = await get_product_with_stock(db_session, dig.id)
    assert pws is not None and pws.product.image_url is None

    # Warranty
    await admin_handlers.cb_admin_prod_warranty(_make_callback(f"adm:prod_warranty:{dig.id}"), fsm, db_session, lang="vi")
    await admin_handlers.msg_admin_prod_warranty(_make_message(text="30-day warranty"), fsm, db_session, lang="vi")

    # Manual prompt
    await admin_handlers.cb_admin_prod_prompt(_make_callback(f"adm:prod_prompt:{man.id}"), fsm, db_session, lang="en")
    await admin_handlers.msg_admin_prod_prompt(_make_message(text="Provide account email"), fsm, db_session, lang="en")

    pws_dig = await get_product_with_stock(db_session, dig.id)
    pws_man = await get_product_with_stock(db_session, man.id)
    assert pws_dig is not None and pws_man is not None
    assert pws_dig.product.name == "Renamed <Key>"
    assert pws_dig.product.description == "Fresh desc"
    assert pws_dig.product.warranty_note == "30-day warranty"
    assert pws_man.product.input_prompt == "Provide account email"

    # Regression: non-text / empty messages MUST NOT silently wipe desc, warranty, or prompt
    await admin_handlers.cb_admin_prod_desc(_make_callback(f"adm:prod_desc:{dig.id}"), fsm, db_session, lang="en")
    await admin_handlers.msg_admin_prod_desc(_make_message(text=None), fsm, db_session, lang="en")
    assert await fsm.get_state() == AdminStates.edit_product_desc.state
    pws_check = await get_product_with_stock(db_session, dig.id)
    assert pws_check is not None and pws_check.product.description == "Fresh desc"

    await admin_handlers.cb_admin_prod_warranty(_make_callback(f"adm:prod_warranty:{dig.id}"), fsm, db_session, lang="vi")
    await admin_handlers.msg_admin_prod_warranty(_make_message(text=None), fsm, db_session, lang="vi")
    assert await fsm.get_state() == AdminStates.edit_product_warranty.state
    pws_check = await get_product_with_stock(db_session, dig.id)
    assert pws_check is not None and pws_check.product.warranty_note == "30-day warranty"

    await admin_handlers.cb_admin_prod_prompt(_make_callback(f"adm:prod_prompt:{man.id}"), fsm, db_session, lang="en")
    await admin_handlers.msg_admin_prod_prompt(_make_message(text="   "), fsm, db_session, lang="en")
    assert await fsm.get_state() == AdminStates.edit_product_prompt.state
    pws_check_m = await get_product_with_stock(db_session, man.id)
    assert pws_check_m is not None and pws_check_m.product.input_prompt == "Provide account email"

    # Explicit CLEAR clears nullable prompt to None
    await admin_handlers.msg_admin_prod_prompt(_make_message(text="CLEAR"), fsm, db_session, lang="en")
    assert await fsm.get_state() is None
    pws_check_m = await get_product_with_stock(db_session, man.id)
    assert pws_check_m is not None and pws_check_m.product.input_prompt is None

    # 2-Step Clear Unsold Stock
    await bulk_import_stock(db_session, dig.id, "A1\nA2\nA3\nA4")
    assert await count_available_stock(db_session, dig.id) == 4

    # Step 1: confirmation screen, stock NOT deleted yet
    cb_ask = _make_callback(f"adm:stock_clear:{dig.id}")
    await admin_handlers.cb_admin_stock_clear_ask(cb_ask, fsm, db_session, lang="vi")
    cb_ask.answer.assert_awaited_once()
    assert await count_available_stock(db_session, dig.id) == 4
    ask_cbs = _flatten_callbacks(cb_ask.message.edit_text.call_args.kwargs["reply_markup"])
    assert f"adm:stock_clear_ok:{dig.id}" in ask_cbs

    # Step 2: confirm deletion
    cb_exec = _make_callback(f"adm:stock_clear_ok:{dig.id}")
    await admin_handlers.cb_admin_stock_clear_exec(cb_exec, fsm, db_session, lang="vi")
    cb_exec.answer.assert_awaited_once()
    assert await count_available_stock(db_session, dig.id) == 0

    # Category edit (emoji | name | description)
    cb_ce = _make_callback(f"adm:cat_edit:{cat.id}")
    await admin_handlers.cb_admin_cat_edit_start(cb_ce, fsm, db_session, lang="en")
    cb_ce.answer.assert_awaited_once()
    assert await fsm.get_state() == AdminStates.edit_category.state

    msg_ce = _make_message(text="🎮 | Gaming Keys | Instant delivery")
    await admin_handlers.msg_admin_cat_edit_exec(msg_ce, fsm, db_session, lang="en")
    assert await fsm.get_state() is None
    await db_session.refresh(cat)
    assert cat.emoji == "🎮"
    assert cat.name == "Gaming Keys"
    assert cat.description == "Instant delivery"


# --- 6. Customer Management: Paginated List, Profile Card, Points Adjust & History ---

@pytest.mark.asyncio
async def test_admin_customer_list_points_adjust_and_history(db_session: AsyncSession) -> None:
    users = []
    for i in range(12):
        u, _ = await get_or_create_user(
            db_session,
            tg_id=60000 + i,
            username=f"cust{i}",
            full_name=f"Customer {i}",
            language_code="en" if i == 0 else "vi",
        )
        users.append(u)
    target = users[0]
    await adjust_wallet_balance(
        db_session,
        user_id=target.id,
        delta=150000,
        tx_type="deposit",
        description="Initial <topup>",
        allow_negative=True,
    )
    await db_session.commit()

    fsm = _make_fsm()

    # Customer search by #id, empty guard, and @username
    cb_u_hub = _make_callback("adm:users")
    await admin_handlers.cb_admin_users(cb_u_hub, fsm, lang="en")
    cb_u_hub.answer.assert_awaited_once()
    assert await fsm.get_state() == AdminStates.find_user.state

    # Empty / non-text stays in find_user state
    msg_empty_q = _make_message(text=None)
    await admin_handlers.msg_admin_find_user(msg_empty_q, fsm, db_session, lang="en")
    assert await fsm.get_state() == AdminStates.find_user.state

    # Lookup by #<user.id> succeeds and clears state
    msg_hash_q = _make_message(text=f"#{target.id}")
    await admin_handlers.msg_admin_find_user(msg_hash_q, fsm, db_session, lang="en")
    assert await fsm.get_state() is None
    assert f"CUSTOMER PROFILE #{target.id}" in msg_hash_q.answer.call_args.args[0]

    # Paginated users list
    cb_u0 = _make_callback("adm:users_list:0")
    await admin_handlers.cb_admin_users_list(cb_u0, fsm, db_session, lang="vi")
    cb_u0.answer.assert_awaited_once()
    cbs_u0 = _flatten_callbacks(cb_u0.message.edit_text.call_args.kwargs["reply_markup"])
    assert len([c for c in cbs_u0 if c.startswith("adm:u_view:")]) == 10
    assert "adm:users_list:1" in cbs_u0

    cb_u1 = _make_callback("adm:users_list:1")
    await admin_handlers.cb_admin_users_list(cb_u1, fsm, db_session, lang="vi")
    cbs_u1 = _flatten_callbacks(cb_u1.message.edit_text.call_args.kwargs["reply_markup"])
    assert len([c for c in cbs_u1 if c.startswith("adm:u_view:")]) == 2
    assert "adm:users_list:0" in cbs_u1

    # Profile card shows points & action buttons
    cb_view = _make_callback(f"adm:u_view:{target.id}")
    await admin_handlers.cb_admin_user_view(cb_view, fsm, db_session, lang="en")
    cb_view.answer.assert_awaited_once()
    card_txt = cb_view.message.edit_text.call_args.kwargs["text"]
    card_cbs = _flatten_callbacks(cb_view.message.edit_text.call_args.kwargs["reply_markup"])
    assert "Reward Points:" in card_txt
    assert f"adm:u_pts:{target.id}" in card_cbs
    assert f"adm:u_orders:{target.id}" in card_cbs
    assert f"adm:u_wallet:{target.id}" in card_cbs

    # Adjust points (+80) -> notifies English user in EN, updates points & total_points_earned
    bot = _make_bot()
    cb_pts = _make_callback(f"adm:u_pts:{target.id}", bot=bot)
    await admin_handlers.cb_admin_user_pts(cb_pts, fsm, db_session, lang="vi")
    cb_pts.answer.assert_awaited_once()
    assert await fsm.get_state() == AdminStates.adjust_user_points.state

    msg_pts = _make_message(text="+80 VIP event reward", bot=bot)
    await admin_handlers.msg_admin_user_pts_exec(msg_pts, fsm, db_session, lang="vi")
    assert await fsm.get_state() is None

    refreshed = await get_user_by_id(db_session, target.id)
    assert refreshed is not None
    assert refreshed.points == 80
    assert refreshed.total_points_earned == 80
    bot.send_message.assert_awaited_once()
    notif_text = bot.send_message.call_args.kwargs["text"]
    assert "ADMIN REWARD POINTS ADJUSTMENT" in notif_text
    assert "+80 pts" in notif_text

    # Wallet history & customer orders views
    cb_w = _make_callback(f"adm:u_wallet:{target.id}")
    await admin_handlers.cb_admin_user_wallet(cb_w, fsm, db_session, lang="en")
    cb_w.answer.assert_awaited_once()
    assert "Initial &lt;topup&gt;" in cb_w.message.edit_text.call_args.kwargs["text"]

    cb_o = _make_callback(f"adm:u_orders:{target.id}")
    await admin_handlers.cb_admin_user_orders(cb_o, fsm, db_session, lang="en")
    cb_o.answer.assert_awaited_once()


# --- 7. Deposits Pagination, Custom Actual Amount & Reject Reason ---

@pytest.mark.asyncio
async def test_admin_deposits_pagination_custom_amount_and_reject_reason(
    db_session: AsyncSession,
) -> None:
    user, _ = await get_or_create_user(
        db_session, tg_id=70001, username="bob", full_name="Bob", language_code="en"
    )
    deps: list[Deposit] = []
    for i in range(10):
        d = await create_deposit(db_session, user_id=user.id, amount=100000 + i * 10000)
        deps.append(d)
    await db_session.commit()

    fsm = _make_fsm()
    bot = _make_bot()

    # Paginate pending deposits (page size 8)
    cb_d0 = _make_callback("adm:deps:pending:0")
    await admin_handlers.cb_admin_deps_list(cb_d0, fsm, db_session, lang="vi")
    cb_d0.answer.assert_awaited_once()
    cbs_d0 = _flatten_callbacks(cb_d0.message.edit_text.call_args.kwargs["reply_markup"])
    assert len([c for c in cbs_d0 if c.startswith("adm:dep_view:")]) == 8
    assert "adm:deps:pending:1" in cbs_d0

    cb_d1 = _make_callback("adm:deps:pending:1")
    await admin_handlers.cb_admin_deps_list(cb_d1, fsm, db_session, lang="en")
    cbs_d1 = _flatten_callbacks(cb_d1.message.edit_text.call_args.kwargs["reply_markup"])
    assert len([c for c in cbs_d1 if c.startswith("adm:dep_view:")]) == 2

    # Custom actual amount approval: declared 100,000, actual received 85,000
    dep_custom = deps[0]
    cb_c = _make_callback(f"adm:dep_custom:{dep_custom.id}", bot=bot)
    await admin_handlers.cb_admin_dep_custom_start(cb_c, fsm, db_session, lang="vi")
    cb_c.answer.assert_awaited_once()
    assert await fsm.get_state() == AdminStates.approve_deposit_custom_amount.state

    # Invalid input stays in state
    msg_bad = _make_message(text="not_a_number", bot=bot)
    await admin_handlers.msg_admin_dep_custom_exec(msg_bad, fsm, db_session, lang="vi")
    assert await fsm.get_state() == AdminStates.approve_deposit_custom_amount.state

    # Valid custom amount credits 85,000 (not 100,000) and notifies user in EN
    msg_ok = _make_message(text="85000 Sent 85k only", bot=bot)
    await admin_handlers.msg_admin_dep_custom_exec(msg_ok, fsm, db_session, lang="vi")
    assert await fsm.get_state() is None

    await db_session.refresh(dep_custom)
    user_ref = await get_user_by_id(db_session, user.id)
    assert dep_custom.status == "approved"
    assert dep_custom.actual_amount == 85000
    assert user_ref is not None and user_ref.balance == 85000
    sent_texts = [call.kwargs["text"] for call in bot.send_message.call_args_list]
    assert any("TOP-UP SUCCESSFUL" in s and "85,000 VND" in s for s in sent_texts)

    # Reject deposit with custom reason via FSM
    dep_rej = deps[1]
    bot.send_message.reset_mock()
    cb_r = _make_callback(f"adm:dep_no:{dep_rej.id}", bot=bot)
    await admin_handlers.cb_admin_dep_reject_start(cb_r, fsm, db_session, lang="en")
    cb_r.answer.assert_awaited_once()
    assert await fsm.get_state() == AdminStates.reject_deposit_reason.state

    msg_r = _make_message(text="Invalid receipt screenshot", bot=bot)
    await admin_handlers.msg_admin_dep_reject_exec(msg_r, fsm, db_session, lang="en")
    assert await fsm.get_state() is None
    await db_session.refresh(dep_rej)
    assert dep_rej.status == "rejected"
    assert dep_rej.note == "Invalid receipt screenshot"
    assert "TOP-UP REQUEST REJECTED" in bot.send_message.call_args.kwargs["text"]


# --- 8. Static Invariant: Zero Double callback.answer() Calls & FSM Navigation Cleanup ---

@pytest.mark.asyncio
async def test_no_double_callback_answer_and_fsm_cleanup(db_session: AsyncSession) -> None:
    root = Path(__file__).resolve().parent.parent.parent
    tree = ast.parse((root / "app/bot/handlers/admin.py").read_text(encoding="utf-8"))

    def _is_cb_answer(stmt: ast.stmt) -> bool:
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Await):
            call = stmt.value.value
            return (
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Attribute)
                and call.func.attr == "answer"
                and isinstance(call.func.value, ast.Name)
                and call.func.value.id == "callback"
            )
        return False

    def _max_answers(stmts: list[ast.stmt]) -> tuple[int | None, int]:
        cur: int | None = 0
        peak = 0
        for s in stmts:
            if cur is None:
                break
            if _is_cb_answer(s):
                cur += 1
                peak = max(peak, cur)
            elif isinstance(s, ast.Return):
                peak = max(peak, cur)
                cur = None
            elif isinstance(s, ast.If):
                bf, bo = _max_answers(s.body)
                ef, eo = _max_answers(s.orelse) if s.orelse else (0, 0)
                peak = max(peak, cur + bo, cur + eo)
                if bf is None and ef is None:
                    cur = None
                elif bf is None:
                    cur = cur + ef  # type: ignore[operator]
                elif ef is None:
                    cur = cur + bf
                else:
                    cur = cur + max(bf, ef)
            elif isinstance(s, ast.Try):
                bf, bo = _max_answers(s.body)
                peak = max(peak, cur + bo)
                falls = [] if bf is None else [cur + bf]
                for h in s.handlers:
                    hf, ho = _max_answers(h.body)
                    peak = max(peak, cur + ho)
                    if hf is not None:
                        falls.append(cur + hf)
                cur = max(falls) if falls else None
        return cur, peak

    cb_count = 0
    for node in tree.body:
        if isinstance(node, ast.AsyncFunctionDef):
            is_cb = any(
                isinstance(d, ast.Call)
                and isinstance(d.func, ast.Attribute)
                and d.func.attr == "callback_query"
                for d in node.decorator_list
            )
            if is_cb:
                cb_count += 1
                _, peak = _max_answers(node.body)
                assert peak == 1, f"{node.name} has max callback.answer() count = {peak}"
            else:
                for sub in ast.walk(node):
                    if (
                        isinstance(sub, ast.Call)
                        and isinstance(sub.func, ast.Attribute)
                        and sub.func.attr == "answer"
                        and isinstance(sub.func.value, ast.Name)
                        and sub.func.value.id == "callback"
                    ):
                        pytest.fail(f"Helper {node.name} must not call callback.answer()")
    assert cb_count >= 50

    # FSM state cleanup on Cancel/Back navigation
    fsm = _make_fsm()
    await fsm.set_state(AdminStates.edit_product_name)
    await admin_handlers.cb_admin_prods_page(_make_callback("adm:prods:0"), fsm, db_session, lang="en")
    assert await fsm.get_state() is None

    await fsm.set_state(AdminStates.search_order)
    await admin_handlers.cb_admin_orders_hub(_make_callback("adm:orders:all:0"), fsm, db_session, lang="en")
    assert await fsm.get_state() is None


@pytest.mark.asyncio
async def test_bilingual_admin_screens_end_to_end(db_session: AsyncSession) -> None:
    fsm = _make_fsm()

    # /admin in EN vs VI
    m_en = _make_message(text="/admin")
    await admin_handlers.cmd_admin(m_en, fsm, db_session, lang="en")
    assert "ADMIN CONTROL PANEL" in m_en.answer.call_args.kwargs["text"]

    m_vi = _make_message(text="/admin")
    await admin_handlers.cmd_admin(m_vi, fsm, db_session, lang="vi")
    assert "BẢNG ĐIỀU KHIỂN QUẢN TRỊ" in m_vi.answer.call_args.kwargs["text"]

    # Stats in EN
    cb_st = _make_callback("adm:stats")
    await admin_handlers.cb_admin_stats(cb_st, fsm, db_session, lang="en")
    cb_st.answer.assert_awaited_once()
    assert "DETAILED BUSINESS REPORT" in cb_st.message.edit_text.call_args.kwargs["text"]

    # Settings in EN
    cb_set = _make_callback("adm:settings")
    await admin_handlers.cb_admin_settings(cb_set, fsm, db_session, lang="en")
    cb_set.answer.assert_awaited_once()
    assert "SHOP &amp; BANK SETTINGS" in cb_set.message.edit_text.call_args.kwargs["text"]

