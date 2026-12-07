from __future__ import annotations

import asyncio
import io
import os
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers import admin as admin_handlers
from app.bot.notifications import notify_restock_available
from app.bot.states import AdminStates
from app.config import get_settings
from app.database import configure_database, get_session_factory
from app.main import create_app
from app.services.catalog_service import create_category, create_product
from app.services.engagement_service import (
    is_restock_subscribed,
    submit_product_review,
    subscribe_restock,
)
from app.services.order_service import checkout_items
from app.services.stock_service import bulk_import_stock
from app.services.user_service import adjust_wallet_balance, get_or_create_user


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_fsm(user_id: int = 999001, chat_id: int = 999001) -> FSMContext:
    storage = MemoryStorage()
    key = StorageKey(bot_id=123456, chat_id=chat_id, user_id=user_id)
    return FSMContext(storage=storage, key=key)


def _make_bot(send_side_effect=None) -> SimpleNamespace:
    return SimpleNamespace(
        id=123456,
        send_message=AsyncMock(side_effect=send_side_effect),
        download=AsyncMock(),
    )


def _make_message(
    *,
    text: str | None = None,
    user_id: int = 999001,
    bot: SimpleNamespace | None = None,
    document: object | None = None,
) -> MagicMock:
    msg = MagicMock(spec=Message)
    msg.text = text
    msg.caption = None
    msg.photo = []
    msg.document = document
    msg.from_user = SimpleNamespace(id=user_id, username="admin", full_name="Admin")
    msg.bot = bot
    msg.answer = AsyncMock()
    msg.answer_document = AsyncMock()
    msg.edit_text = AsyncMock()
    return msg


def _extract_csrf(html_text: str) -> str:
    m = re.search(r'name="csrf_token"\s+value="([^"]+)"', html_text)
    assert m is not None, "CSRF token not found in rendered admin page"
    return m.group(1)


def _setup_web_app(tmp_path: Path, db_name: str):
    db_file = tmp_path / db_name
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    os.environ["DATABASE_URL"] = db_url
    os.environ["SKIP_BOT_START"] = "1"
    os.environ["ADMIN_IDS"] = "999001"
    get_settings.cache_clear()
    configure_database(db_url)
    return create_app()


def _login_web(client: TestClient) -> str:
    r = client.post(
        "/admin/login",
        data={"username": "admin", "password": "TestAdminPass123!"},
        follow_redirects=True,
    )
    assert r.status_code == 200
    return _extract_csrf(r.text)


# ---------------------------------------------------------------------------
# 1. Unit tests for notify_restock_available
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_notify_restock_available_bilingual_and_html_escape() -> None:
    bot = _make_bot()
    sent = await notify_restock_available(
        bot,  # type: ignore[arg-type]
        subscribers=[(10001, "vi"), (10002, "en-US")],
        product_id=42,
        product_name="Key <Pro> & Ultra",
        price=149000,
        added_count=5,
    )

    assert sent == 2
    assert bot.send_message.await_count == 2

    vi_call = bot.send_message.await_args_list[0].kwargs
    assert vi_call["chat_id"] == 10001
    assert "Key &lt;Pro&gt; &amp; Ultra" in vi_call["text"]
    assert "<Pro>" not in vi_call["text"]
    assert "149.000đ" in vi_call["text"]
    assert "+5" in vi_call["text"]
    vi_btn = vi_call["reply_markup"].inline_keyboard[0][0]
    assert vi_btn.text == "⚡ Xem & Mua ngay"
    assert vi_btn.callback_data == "prod:42"

    en_call = bot.send_message.await_args_list[1].kwargs
    assert en_call["chat_id"] == 10002
    assert "Key &lt;Pro&gt; &amp; Ultra" in en_call["text"]
    assert "149,000 VND" in en_call["text"]
    assert "+5" in en_call["text"]
    en_btn = en_call["reply_markup"].inline_keyboard[0][0]
    assert en_btn.text == "⚡ View & Buy Now"
    assert en_btn.callback_data == "prod:42"


@pytest.mark.asyncio
async def test_notify_restock_available_resilience_and_guards() -> None:
    # bot=None returns 0 immediately
    assert (
        await notify_restock_available(
            None,
            subscribers=[(20001, "vi")],
            product_id=1,
            product_name="Demo",
            price=10000,
            added_count=1,
        )
        == 0
    )

    # empty subscribers returns 0 without calling send_message
    idle_bot = _make_bot()
    assert (
        await notify_restock_available(
            idle_bot,  # type: ignore[arg-type]
            subscribers=[],
            product_id=1,
            product_name="Demo",
            price=10000,
            added_count=3,
        )
        == 0
    )
    idle_bot.send_message.assert_not_awaited()

    # One blocked user raising must not halt delivery to other subscribers
    async def _flaky_send(chat_id: int, text: str, reply_markup=None):
        if chat_id == 30002:
            raise RuntimeError("Forbidden: bot was blocked by the user")
        return SimpleNamespace(message_id=chat_id)

    flaky_bot = _make_bot(send_side_effect=_flaky_send)
    sent = await notify_restock_available(
        flaky_bot,  # type: ignore[arg-type]
        subscribers=[(30001, "vi"), (30002, "en"), (30003, "en")],
        product_id=9,
        product_name="Steam Key",
        price=50000,
        added_count=2,
    )
    assert sent == 2
    assert flaky_bot.send_message.await_count == 3
    sent_chat_ids = [c.kwargs["chat_id"] for c in flaky_bot.send_message.await_args_list]
    assert sent_chat_ids == [30001, 30002, 30003]


# ---------------------------------------------------------------------------
# 2. Telegram Admin Stock Import Hook (msg_admin_stock_in)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_telegram_admin_stock_in_restock_pop_once_and_skip_duplicates(
    db_session: AsyncSession,
) -> None:
    cat = await create_category(db_session, name="Keys", emoji="🔑")
    prod = await create_product(
        db_session,
        category_id=cat.id,
        name="ChatGPT Plus <1M>",
        price=199000,
        product_type="digital_auto",
    )
    # Seed 1 initial key so we can test duplicate-only import
    await bulk_import_stock(db_session, prod.id, "EXISTING-KEY-1")

    u_vi, _ = await get_or_create_user(
        db_session, tg_id=51001, username="vi_sub", full_name="VI Sub", language_code="vi"
    )
    u_en, _ = await get_or_create_user(
        db_session, tg_id=51002, username="en_sub", full_name="EN Sub", language_code="en"
    )
    assert await subscribe_restock(db_session, u_vi.id, prod.id) is True
    assert await subscribe_restock(db_session, u_en.id, prod.id) is True
    await db_session.commit()

    bot = _make_bot()
    fsm = _make_fsm()

    # Step A: Duplicate-only import (res.added == 0) must NOT pop subscribers or notify
    await fsm.set_state(AdminStates.import_stock)
    await fsm.update_data(stock_prod_id=prod.id)
    msg_dup = _make_message(text="EXISTING-KEY-1", bot=bot)
    await admin_handlers.msg_admin_stock_in(msg_dup, fsm, db_session, lang="vi")

    bot.send_message.assert_not_awaited()
    assert await is_restock_subscribed(db_session, u_vi.id, prod.id) is True
    assert await is_restock_subscribed(db_session, u_en.id, prod.id) is True
    dup_reply = msg_dup.answer.await_args.args[0]
    assert "thông báo có hàng" not in dup_reply

    # Step B: Real import (res.added == 2) notifies both subscribers & pops them
    await fsm.set_state(AdminStates.import_stock)
    await fsm.update_data(stock_prod_id=prod.id)
    msg_add = _make_message(text="FRESH-KEY-1\nFRESH-KEY-2\nEXISTING-KEY-1", bot=bot)
    await admin_handlers.msg_admin_stock_in(msg_add, fsm, db_session, lang="vi")

    assert bot.send_message.await_count == 2
    by_chat = {c.kwargs["chat_id"]: c.kwargs for c in bot.send_message.await_args_list}
    assert set(by_chat.keys()) == {51001, 51002}
    assert "ChatGPT Plus &lt;1M&gt;" in by_chat[51001]["text"]
    assert "199.000đ" in by_chat[51001]["text"]
    assert by_chat[51001]["reply_markup"].inline_keyboard[0][0].callback_data == f"prod:{prod.id}"
    assert by_chat[51001]["reply_markup"].inline_keyboard[0][0].text == "⚡ Xem & Mua ngay"

    assert "199,000 VND" in by_chat[51002]["text"]
    assert by_chat[51002]["reply_markup"].inline_keyboard[0][0].callback_data == f"prod:{prod.id}"
    assert by_chat[51002]["reply_markup"].inline_keyboard[0][0].text == "⚡ View & Buy Now"

    add_reply = msg_add.answer.await_args.args[0]
    assert "🔔 Đã gửi thông báo có hàng tới 2 khách đăng ký!" in add_reply
    assert await is_restock_subscribed(db_session, u_vi.id, prod.id) is False
    assert await is_restock_subscribed(db_session, u_en.id, prod.id) is False

    # Step C: Second import sends 0 additional notifications
    bot.send_message.reset_mock()
    await fsm.set_state(AdminStates.import_stock)
    await fsm.update_data(stock_prod_id=prod.id)
    msg_second = _make_message(text="FRESH-KEY-3", bot=bot)
    await admin_handlers.msg_admin_stock_in(msg_second, fsm, db_session, lang="vi")

    bot.send_message.assert_not_awaited()
    second_reply = msg_second.answer.await_args.args[0]
    assert "thông báo có hàng" not in second_reply


@pytest.mark.asyncio
async def test_telegram_admin_stock_in_english_partial_failure_and_document(
    db_session: AsyncSession,
) -> None:
    cat = await create_category(db_session, name="Soft", emoji="💿")
    prod = await create_product(
        db_session, category_id=cat.id, name="IDE License", price=250000, product_type="digital_auto"
    )
    u1, _ = await get_or_create_user(
        db_session, tg_id=52001, username="ok_u", full_name="OK User", language_code="en"
    )
    u2, _ = await get_or_create_user(
        db_session, tg_id=52002, username="blocked_u", full_name="Blocked User", language_code="vi"
    )
    await subscribe_restock(db_session, u1.id, prod.id)
    await subscribe_restock(db_session, u2.id, prod.id)
    await db_session.commit()

    async def _send_effect(chat_id: int, text: str, reply_markup=None):
        if chat_id == 52002:
            raise RuntimeError("bot blocked")
        return SimpleNamespace(message_id=1)

    async def _download_effect(doc, destination: io.BytesIO):
        destination.write(b"DOC-KEY-1\nDOC-KEY-2\n")

    bot = _make_bot(send_side_effect=_send_effect)
    bot.download = AsyncMock(side_effect=_download_effect)

    fsm = _make_fsm()
    await fsm.set_state(AdminStates.import_stock)
    await fsm.update_data(stock_prod_id=prod.id)
    msg_doc = _make_message(document=SimpleNamespace(file_id="f1"), bot=bot)

    await admin_handlers.msg_admin_stock_in(msg_doc, fsm, db_session, lang="en")

    assert bot.send_message.await_count == 2
    reply = msg_doc.answer.await_args.args[0]
    assert "🔔 Sent back-in-stock alerts to 1 subscriber(s)! (1/2)" in reply


# ---------------------------------------------------------------------------
# 3. Web Admin Stock Import Hook & Product Ratings Display
# ---------------------------------------------------------------------------


def test_web_admin_stock_import_restock_notifications_and_pop_once(tmp_path: Path) -> None:
    app = _setup_web_app(tmp_path, "web_restock.db")
    mock_bot = _make_bot()

    with TestClient(app) as client:
        app.state.bot = mock_bot
        csrf = _login_web(client)

        async def _seed() -> tuple[int, int, int]:
            async with get_session_factory()() as s:
                cat = await create_category(s, name="VPNs", emoji="🛡️")
                prod = await create_product(
                    s,
                    category_id=cat.id,
                    name="Nord <Pro> 1Y",
                    price=120000,
                    product_type="digital_auto",
                )
                await bulk_import_stock(s, prod.id, "SEED-DUP-1")
                u_vi, _ = await get_or_create_user(
                    s, tg_id=61001, username="w_vi", full_name="Web VI", language_code="vi"
                )
                u_en, _ = await get_or_create_user(
                    s, tg_id=61002, username="w_en", full_name="Web EN", language_code="en"
                )
                await subscribe_restock(s, u_vi.id, prod.id)
                await subscribe_restock(s, u_en.id, prod.id)
                await s.commit()
                return prod.id, u_vi.id, u_en.id

        prod_id, u_vi_id, u_en_id = asyncio.run(_seed())

        # 1. Duplicate-only import -> 0 added, no alerts sent, subscribers stay intact
        r_dup = client.post(
            "/admin/stock/import",
            data={"csrf_token": csrf, "product_id": str(prod_id), "raw_lines": "SEED-DUP-1"},
            follow_redirects=True,
        )
        assert r_dup.status_code == 200
        mock_bot.send_message.assert_not_awaited()

        async def _check_sub(uid: int) -> bool:
            async with get_session_factory()() as s:
                return await is_restock_subscribed(s, uid, prod_id)

        assert asyncio.run(_check_sub(u_vi_id)) is True
        assert asyncio.run(_check_sub(u_en_id)) is True

        # 2. Import fresh stock -> notifies both VI & EN via app.state.bot and pops subscribers
        r_add = client.post(
            "/admin/stock/import",
            data={
                "csrf_token": csrf,
                "product_id": str(prod_id),
                "raw_lines": "WEB-KEY-1\nWEB-KEY-2",
            },
            follow_redirects=True,
        )
        assert r_add.status_code == 200
        assert "2/2" in r_add.text
        assert "Đã báo có hàng tới 2/2 khách đăng ký" in r_add.text
        assert mock_bot.send_message.await_count == 2

        by_chat = {c.kwargs["chat_id"]: c.kwargs for c in mock_bot.send_message.await_args_list}
        assert set(by_chat.keys()) == {61001, 61002}
        assert "Nord &lt;Pro&gt; 1Y" in by_chat[61001]["text"]
        assert "120.000đ" in by_chat[61001]["text"]
        assert by_chat[61001]["reply_markup"].inline_keyboard[0][0].callback_data == f"prod:{prod_id}"
        assert "120,000 VND" in by_chat[61002]["text"]
        assert by_chat[61002]["reply_markup"].inline_keyboard[0][0].text == "⚡ View & Buy Now"

        assert asyncio.run(_check_sub(u_vi_id)) is False
        assert asyncio.run(_check_sub(u_en_id)) is False

        # 3. Second import -> 0 new notifications
        mock_bot.send_message.reset_mock()
        r_second = client.post(
            "/admin/stock/import",
            data={"csrf_token": csrf, "product_id": str(prod_id), "raw_lines": "WEB-KEY-3"},
            follow_redirects=True,
        )
        assert r_second.status_code == 200
        mock_bot.send_message.assert_not_awaited()
        assert "Đã báo có hàng" not in r_second.text

        # 4. English Web Admin flash + bot=None graceful handling
        client.get("/admin/lang/en")

        async def _resub() -> None:
            async with get_session_factory()() as s:
                await subscribe_restock(s, u_en_id, prod_id)
                await s.commit()

        asyncio.run(_resub())
        app.state.bot = None
        r_en = client.post(
            "/admin/stock/import",
            data={"csrf_token": csrf, "product_id": str(prod_id), "raw_lines": "WEB-KEY-4"},
            follow_redirects=True,
        )
        assert r_en.status_code == 200
        assert "Notified 0/1 restock subscriber(s)" in r_en.text


def test_web_admin_products_page_displays_product_star_ratings(tmp_path: Path) -> None:
    app = _setup_web_app(tmp_path, "web_ratings.db")

    with TestClient(app) as client:
        _login_web(client)

        async def _seed_reviews() -> tuple[int, int]:
            async with get_session_factory()() as s:
                cat = await create_category(s, name="AI Tools", emoji="🤖")
                p_rated = await create_product(
                    s,
                    category_id=cat.id,
                    name="Claude <Pro> Key",
                    price=150000,
                    product_type="digital_auto",
                )
                p_unrated = await create_product(
                    s,
                    category_id=cat.id,
                    name="Unrated Tool",
                    price=80000,
                    product_type="digital_auto",
                )
                await bulk_import_stock(s, p_rated.id, "CLAUDE-1\nCLAUDE-2\nCLAUDE-3")

                u1, _ = await get_or_create_user(
                    s, tg_id=71001, username="rev1", full_name="Reviewer One"
                )
                u2, _ = await get_or_create_user(
                    s, tg_id=71002, username="rev2", full_name="Reviewer Two"
                )
                for u in (u1, u2):
                    await adjust_wallet_balance(
                        s, user_id=u.id, delta=500000, tx_type="deposit", description="Seed"
                    )

                o1 = (await checkout_items(s, user_id=u1.id, items_spec=[(p_rated.id, 1)])).order
                o2 = (await checkout_items(s, user_id=u2.id, items_spec=[(p_rated.id, 1)])).order

                await submit_product_review(
                    s,
                    user_id=u1.id,
                    product_id=p_rated.id,
                    order_id=o1.id,
                    rating=5,
                    comment="Excellent!",
                )
                await submit_product_review(
                    s,
                    user_id=u2.id,
                    product_id=p_rated.id,
                    order_id=o2.id,
                    rating=4,
                    comment="Fast delivery",
                )
                await s.commit()
                return p_rated.id, p_unrated.id

        p_rated_id, p_unrated_id = asyncio.run(_seed_reviews())

        # Check VI products page
        r_vi = client.get("/admin/products")
        assert r_vi.status_code == 200
        assert "Claude &lt;Pro&gt; Key" in r_vi.text
        assert "⭐ 4.5 (2)" in r_vi.text
        # Ensure rating badge appears ONLY once (not for unrated product)
        assert r_vi.text.count("⭐ 4.5 (2)") == 1
        assert f"#{p_rated_id}" in r_vi.text
        assert f"#{p_unrated_id}" in r_vi.text

        # Check EN products page
        client.get("/admin/lang/en")
        r_en = client.get("/admin/products")
        assert r_en.status_code == 200
        assert "⭐ 4.5 (2)" in r_en.text
        assert "Unrated Tool" in r_en.text
