from __future__ import annotations

import ast
import asyncio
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
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.error_handler import on_bot_error
from app.bot.handlers import giftcode as giftcode_handlers
from app.bot.handlers import shop as shop_handlers
from app.bot.handlers import start as start_handlers
from app.bot.handlers.giftcode import GiftCodeState
from app.bot.handlers.inline import build_inline_deep_link
from app.bot.i18n.pro import PRO_MESSAGES, tp
from app.bot.keyboards import welcome_quick_kb
from app.bot.loader import create_dispatcher
from app.bot.middlewares import DbAndAccessMiddleware, parse_start_payload
from app.config import get_settings
from app.database import configure_database
from app.main import BOT_COMMANDS, create_app, lifespan
from app.models import PointTransaction, User, utcnow
from app.services.catalog_service import create_category, create_product
from app.services.coupon_service import create_coupon
from app.services.order_service import checkout_items
from app.services.pricing_service import (
    create_gift_codes_batch,
    disable_gift_code,
    set_product_price_tiers,
)
from app.services.stock_service import bulk_import_stock
from app.services.user_service import adjust_wallet_balance, get_or_create_user

DEFAULT_SHOP_SETTINGS: dict[str, str] = {
    "shop_name": "Wave3 <Pro> Shop",
    "welcome_message": "",
    "announcement_banner": "",
    "payment_prefix": "NAP",
    "referral_signup_points": "3",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_fsm(user_id: int = 910001, chat_id: int = 910001) -> FSMContext:
    storage = MemoryStorage()
    key = StorageKey(bot_id=777111, chat_id=chat_id, user_id=user_id)
    return FSMContext(storage=storage, key=key)


def _make_bot() -> SimpleNamespace:
    return SimpleNamespace(
        id=777111,
        send_message=AsyncMock(),
        send_photo=AsyncMock(),
        get_me=AsyncMock(return_value=SimpleNamespace(username="wave3shopbot")),
    )


def _make_message(
    *,
    text: str | None = "/start",
    user_id: int = 910001,
    username: str | None = None,
    full_name: str | None = None,
    language_code: str | None = "vi",
    bot: SimpleNamespace | None = None,
) -> MagicMock:
    msg = MagicMock(spec=Message)
    msg.text = text
    msg.caption = None
    msg.photo = []
    msg.from_user = SimpleNamespace(
        id=user_id,
        username=username if username is not None else f"u{user_id}",
        full_name=full_name if full_name is not None else f"User {user_id}",
        language_code=language_code,
    )
    msg.bot = bot or _make_bot()
    msg.answer = AsyncMock()
    msg.answer_photo = AsyncMock()
    msg.answer_document = AsyncMock()
    msg.edit_text = AsyncMock()
    msg.edit_caption = AsyncMock()
    return msg


def _make_callback(
    data: str,
    *,
    user_id: int = 910001,
    language_code: str | None = "vi",
    bot: SimpleNamespace | None = None,
) -> MagicMock:
    bot_obj = bot or _make_bot()
    msg = _make_message(
        text="prev", user_id=user_id, language_code=language_code, bot=bot_obj
    )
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


def _all_buttons(markup) -> list:
    return [btn for row in markup.inline_keyboard for btn in row]


def _flatten_callbacks(markup) -> list[str]:
    return [
        btn.callback_data
        for btn in _all_buttons(markup)
        if btn.callback_data is not None
    ]


def _last_rendered(cb: MagicMock) -> tuple[str, object]:
    if cb.message.edit_text.await_count:
        kwargs = cb.message.edit_text.await_args.kwargs
        args = cb.message.edit_text.await_args.args
        return kwargs.get("text", args[0] if args else ""), kwargs.get("reply_markup")
    if cb.message.answer_photo.await_count:
        kwargs = cb.message.answer_photo.await_args.kwargs
        return kwargs.get("caption", ""), kwargs.get("reply_markup")
    kwargs = cb.message.answer.await_args.kwargs
    args = cb.message.answer.await_args.args
    return kwargs.get("text", args[0] if args else ""), kwargs.get("reply_markup")


# ---------------------------------------------------------------------------
# 1. FastAPI App Mounting (/app, /api/miniapp/*), Bot Commands & Ops Lifespan
# ---------------------------------------------------------------------------


def _collect_route_paths(routes) -> set[str]:
    paths: set[str] = set()
    for route in routes:
        path = getattr(route, "path", None)
        if isinstance(path, str) and path:
            paths.add(path)
        for attr in ("router", "original_router"):
            nested_router = getattr(route, attr, None)
            if nested_router is not None and hasattr(nested_router, "routes"):
                paths.update(_collect_route_paths(nested_router.routes))
        nested_routes = getattr(route, "routes", None)
        if nested_routes:
            paths.update(_collect_route_paths(nested_routes))
    return paths


def test_create_app_mounts_miniapp_routes_and_bot_commands(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_file = tmp_path / "wave3_app.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("SKIP_BOT_START", "1")
    monkeypatch.setenv("BOT_TOKEN", "123456:TEST_TOKEN_WAVE3")
    get_settings.cache_clear()
    configure_database(db_url)

    app = create_app()
    paths = _collect_route_paths(app.routes)
    assert "/app" in paths
    assert "/api/miniapp/bootstrap" in paths
    assert "/api/miniapp/checkout" in paths
    assert "/api/miniapp/orders" in paths

    with TestClient(app) as client:
        shell_res = client.get("/app")
        assert shell_res.status_code == 200
        assert "text/html" in shell_res.headers.get("content-type", "")

        # Unauthenticated Mini App API rejects cleanly with 401 (not 404!)
        api_res = client.get("/api/miniapp/bootstrap")
        assert api_res.status_code == 401
        orders_res = client.get("/api/miniapp/orders")
        assert orders_res.status_code == 401
        checkout_res = client.post("/api/miniapp/checkout", json={})
        assert checkout_res.status_code == 401
        assert app.state.ops_task is None

    # Verify BotCommand menu contains all 9 required commands
    cmd_names = [c.command for c in BOT_COMMANDS]
    assert cmd_names == [
        "start",
        "profile",
        "checkin",
        "redeem",
        "lang",
        "help",
        "admin",
        "backup",
        "cancel",
    ]
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_lifespan_starts_and_cancels_ops_scheduler_cleanly(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_file = tmp_path / "wave3_lifespan.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("BOT_TOKEN", "")
    monkeypatch.setenv("SKIP_BOT_START", "0")
    monkeypatch.setenv("SKIP_OPS_SCHEDULER", "0")
    get_settings.cache_clear()
    configure_database(db_url)

    started_args: list[tuple[object, float]] = []

    def _fake_ops_loop(bot=None, interval_seconds: float = 300) -> asyncio.Task[None]:
        started_args.append((bot, interval_seconds))

        async def _sleeper() -> None:
            await asyncio.sleep(60)

        return asyncio.create_task(_sleeper(), name="fake-ops-scheduler")

    monkeypatch.setattr("app.main.start_ops_scheduler_loop", _fake_ops_loop)

    app = create_app()
    async with lifespan(app):
        assert app.state.ops_task is not None
        assert not app.state.ops_task.done()
        assert started_args == [(None, 300)]
        task_ref = app.state.ops_task

    assert task_ref.done()

    # SKIP_OPS_SCHEDULER=1 prevents launching the ops scheduler
    started_args.clear()
    monkeypatch.setenv("SKIP_OPS_SCHEDULER", "1")
    app2 = create_app()
    async with lifespan(app2):
        assert app2.state.ops_task is None
        assert started_args == []

    monkeypatch.setenv("SKIP_BOT_START", "1")
    monkeypatch.delenv("SKIP_OPS_SCHEDULER", raising=False)
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# 2. Dispatcher Registers All 12 Routers + Global Error Handler + i18n AST
# ---------------------------------------------------------------------------


def test_create_dispatcher_registers_12_routers_and_error_handler() -> None:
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
        assert len(dp.errors.handlers) == 1
        assert dp.errors.handlers[0].callback is on_bot_error
    finally:
        for r, parent in prev_parents.items():
            r._parent_router = parent


def test_wave3_i18n_pro_ast_usage_integrity() -> None:
    formatter = string.Formatter()
    root = Path(__file__).resolve().parent.parent.parent
    checked = 0
    for rel in (
        "app/bot/handlers/giftcode.py",
        "app/bot/handlers/shop.py",
        "app/bot/handlers/start.py",
        "app/bot/keyboards/common.py",
    ):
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
                checked += 1
                k = node.args[0].value
                assert k in PRO_MESSAGES, f"Unknown tp key {k!r} in {rel}:{node.lineno}"
                expected = {
                    fld
                    for _, fld, _, _ in formatter.parse(PRO_MESSAGES[k]["vi"])
                    if fld is not None
                }
                given = {kw.arg for kw in node.keywords if kw.arg and kw.arg != "lang"}
                assert expected == given, f"Kwargs mismatch for {k} in {rel}:{node.lineno}"
    assert checked >= 12


# ---------------------------------------------------------------------------
# 3. Gift Code /redeem & gift:prompt FSM (Balance, Points, Errors, VI/EN)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_giftcode_redeem_command_and_fsm_flow_vi_and_en(
    db_session: AsyncSession,
) -> None:
    user, _ = await get_or_create_user(
        db_session, tg_id=920001, username="gift_tester", full_name="Gift Tester"
    )
    bal_codes = await create_gift_codes_batch(
        db_session,
        count=2,
        reward_type="balance",
        reward_value=75_000,
        prefix="BAL",
        note="Promo <VIP> & Bonus",
    )
    pts_codes = await create_gift_codes_batch(
        db_session,
        count=1,
        reward_type="points",
        reward_value=40,
        prefix="PTS",
        note="Loyalty Drop",
    )
    exp_codes = await create_gift_codes_batch(
        db_session,
        count=1,
        reward_type="balance",
        reward_value=10_000,
        prefix="EXP",
        expires_at=utcnow() - timedelta(hours=1),
    )
    await disable_gift_code(db_session, bal_codes[1].id)
    await db_session.flush()

    fsm = _make_fsm(user.tg_id)

    # 1) Instant `/redeem <CODE>` for balance gift code (lowercase + spaces, VI)
    msg_direct = _make_message(
        text=f"/redeem   {bal_codes[0].code.lower()}  ", user_id=user.tg_id
    )
    await giftcode_handlers.cmd_redeem(msg_direct, fsm, db_session, user, "vi")
    assert await fsm.get_state() is None
    ok_text = msg_direct.answer.await_args.args[0]
    assert bal_codes[0].code in ok_text
    assert "+75.000đ" in ok_text
    assert "75.000đ" in ok_text
    assert "Promo &lt;VIP&gt; &amp; Bonus" in ok_text
    await db_session.refresh(user)
    assert user.balance == 75_000

    # 2) Re-using same code via `/redeem <CODE>` in EN -> localized already-used error
    msg_dup = _make_message(text=f"/redeem {bal_codes[0].code}", user_id=user.tg_id)
    await giftcode_handlers.cmd_redeem(msg_dup, fsm, db_session, user, "en")
    dup_text = msg_dup.answer.await_args.args[0]
    assert "already been redeemed" in dup_text.lower()
    assert await fsm.get_state() is None

    # 3) Bare `/redeem` enters GiftCodeState.waiting_code with gift:cancel button
    msg_bare = _make_message(text="/redeem", user_id=user.tg_id)
    await giftcode_handlers.cmd_redeem(msg_bare, fsm, db_session, user, "vi")
    assert await fsm.get_state() == GiftCodeState.waiting_code.state
    bare_kb = msg_bare.answer.await_args.kwargs["reply_markup"]
    assert "gift:cancel" in _flatten_callbacks(bare_kb)

    # 4) `gift:cancel` clears FSM and answers strictly ONCE
    cb_cancel = _make_callback("gift:cancel", user_id=user.tg_id)
    await giftcode_handlers.cb_gift_cancel(cb_cancel, fsm, "en")
    cb_cancel.answer.assert_awaited_once()
    assert await fsm.get_state() is None
    cancel_text, _ = _last_rendered(cb_cancel)
    assert "cancelled" in cancel_text.lower()

    # 5) `gift:prompt` sets GiftCodeState.waiting_code and answers strictly ONCE
    cb_prompt = _make_callback("gift:prompt", user_id=user.tg_id)
    await giftcode_handlers.cb_gift_prompt(cb_prompt, fsm, "en")
    cb_prompt.answer.assert_awaited_once()
    assert await fsm.get_state() == GiftCodeState.waiting_code.state
    _, prompt_kb = _last_rendered(cb_prompt)
    assert "gift:cancel" in _flatten_callbacks(prompt_kb)

    # 6) Slash commands ignored cleanly while waiting; `/cancel` clears state
    msg_slash = _make_message(text="/help", user_id=user.tg_id)
    await giftcode_handlers.msg_gift_code_input(msg_slash, fsm, db_session, user, "en")
    msg_slash.answer.assert_not_awaited()
    assert await fsm.get_state() == GiftCodeState.waiting_code.state

    # Non-text message prompts gently and keeps state
    msg_nontext = _make_message(text=None, user_id=user.tg_id)
    await giftcode_handlers.msg_gift_code_input(msg_nontext, fsm, db_session, user, "en")
    assert "text message" in msg_nontext.answer.await_args.args[0].lower()
    assert await fsm.get_state() == GiftCodeState.waiting_code.state

    # Invalid / disabled / expired codes show localized VI & EN errors and keep waiting state
    for bad_code, lang, expected_substr in (
        ("NOPE-0000-0000", "en", "does not exist"),
        ("NOPE-0000-0000", "vi", "không tồn tại"),
        (bal_codes[1].code, "en", "disabled"),
        (exp_codes[0].code, "en", "expired"),
        (bal_codes[0].code, "vi", "đã được sử dụng"),
    ):
        m_err = _make_message(text=bad_code, user_id=user.tg_id)
        await giftcode_handlers.msg_gift_code_input(m_err, fsm, db_session, user, lang)
        assert expected_substr in m_err.answer.await_args.args[0].lower()
        assert await fsm.get_state() == GiftCodeState.waiting_code.state

    # Valid points code in EN clears state and displays points reward + total
    msg_pts = _make_message(text=f"  {pts_codes[0].code}  ", user_id=user.tg_id)
    await giftcode_handlers.msg_gift_code_input(msg_pts, fsm, db_session, user, "en")
    assert await fsm.get_state() is None
    pts_text = msg_pts.answer.await_args.args[0]
    assert pts_codes[0].code in pts_text
    assert "+40 pts" in pts_text
    assert "40 pts" in pts_text
    assert "Loyalty Drop" in pts_text
    await db_session.refresh(user)
    assert user.points == 40

    # `/cancel` inside waiting state clears FSM cleanly
    await fsm.set_state(GiftCodeState.waiting_code)
    msg_cancel_cmd = _make_message(text="/cancel", user_id=user.tg_id)
    await giftcode_handlers.msg_gift_code_input(
        msg_cancel_cmd, fsm, db_session, user, "en"
    )
    assert await fsm.get_state() is None
    assert "cancelled" in msg_cancel_cmd.answer.await_args.args[0].lower()


# ---------------------------------------------------------------------------
# 4. /start buy_<pid> & buy_<pid>_ref_<tg_id> Deep-Links + Referral Attribution
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_start_buy_deeplink_rendering_and_referral_attribution(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Verify payload parser matches build_inline_deep_link
    link_with_ref = build_inline_deep_link("myshopbot", 42, 930001)
    assert link_with_ref == "https://t.me/myshopbot?start=buy_42_ref_930001"
    assert parse_start_payload("/start buy_42_ref_930001") == (42, 930001)
    assert parse_start_payload("/start@myshopbot buy_42_ref_930001") == (42, 930001)
    assert parse_start_payload("/start buy_42") == (42, None)
    assert parse_start_payload("/start ref_930001") == (None, 930001)
    assert parse_start_payload("/start buy_0") == (None, None)
    assert parse_start_payload("/start invalid_payload") == (None, None)

    referrer, _ = await get_or_create_user(
        db_session, tg_id=930001, username="sharer", full_name="Sharer One"
    )
    cat = await create_category(db_session, name="DeepLink Cat", emoji="🚀")
    active_prod = await create_product(
        db_session,
        category_id=cat.id,
        name="Turbo <Pro> Key",
        price=120_000,
        description="Instant auto key",
    )
    inactive_prod = await create_product(
        db_session,
        category_id=cat.id,
        name="Archived Plan",
        price=50_000,
        is_active=False,
    )
    await bulk_import_stock(db_session, active_prod.id, "TKEY-1\nTKEY-2")
    await set_product_price_tiers(db_session, active_prod.id, [(5, 96_000)])
    await db_session.commit()

    # Run through real DbAndAccessMiddleware for new user clicking /start buy_<pid>_ref_<referrer>
    mw = DbAndAccessMiddleware()
    captured: dict[str, object] = {}

    async def _run_cmd_start(event: Message, data: dict) -> None:
        captured["db_user"] = data["db_user"]
        captured["lang"] = data["lang"]
        await start_handlers.cmd_start(
            event,
            _make_fsm(event.from_user.id),
            data["db_user"],
            data["is_admin"],
            data["shop_settings"],
            data["lang"],
            session=data["session"],
        )

    bot = _make_bot()
    msg_new = _make_message(
        text=f"/start buy_{active_prod.id}_ref_{referrer.tg_id}",
        user_id=930002,
        username="new_buyer",
        full_name="New Buyer",
        language_code="vi",
        bot=bot,
    )
    await mw(_run_cmd_start, msg_new, {"bot": bot})

    # Verify reply keyboard sent AND product detail card rendered directly (with bulk tier!)
    assert msg_new.answer.await_count == 2
    assert hasattr(msg_new.answer.await_args_list[0].kwargs["reply_markup"], "keyboard")
    prod_card_text = msg_new.answer.await_args_list[1].kwargs["text"]
    prod_card_kb = msg_new.answer.await_args_list[1].kwargs["reply_markup"]
    assert "Turbo &lt;Pro&gt; Key" in prod_card_text
    assert "96.000đ" in prod_card_text
    assert "-20%" in prod_card_text
    assert f"buy:{active_prod.id}" in _flatten_callbacks(prod_card_kb)

    # Verify referral attribution & single signup bonus credited to referrer
    await db_session.refresh(referrer)
    new_db_user = (
        await db_session.execute(select(User).where(User.tg_id == 930002))
    ).scalar_one()
    assert new_db_user.referrer_id == referrer.id
    first_pts = int(referrer.points)
    assert first_pts >= 1

    # Re-clicking the same deep-link must NOT award duplicate bonus
    msg_repeat = _make_message(
        text=f"/start buy_{active_prod.id}_ref_{referrer.tg_id}",
        user_id=930002,
        username="new_buyer",
        full_name="New Buyer",
        bot=bot,
    )
    await mw(_run_cmd_start, msg_repeat, {"bot": bot})
    await db_session.refresh(referrer)
    assert int(referrer.points) == first_pts
    ref_txs = (
        await db_session.execute(
            select(PointTransaction).where(
                PointTransaction.user_id == referrer.id,
                PointTransaction.reference_code == f"REFU{new_db_user.id}",
            )
        )
    ).scalars().all()
    assert len(ref_txs) == 1

    # Self-referral via buy_<pid>_ref_<own_tg_id> is safely ignored
    msg_self = _make_message(
        text=f"/start buy_{active_prod.id}_ref_930003",
        user_id=930003,
        username="self_ref",
        full_name="Self Ref",
        bot=bot,
    )
    await mw(_run_cmd_start, msg_self, {"bot": bot})
    self_user = (
        await db_session.execute(select(User).where(User.tg_id == 930003))
    ).scalar_one()
    assert self_user.referrer_id is None
    assert self_user.points == 0

    # Plain `/start buy_<pid>` (without ref) renders product directly
    msg_plain_buy = _make_message(
        text=f"/start buy_{active_prod.id}", user_id=930002, language_code="en"
    )
    await start_handlers.cmd_start(
        msg_plain_buy,
        _make_fsm(930002),
        new_db_user,
        False,
        DEFAULT_SHOP_SETTINGS,
        "en",
        session=db_session,
    )
    assert msg_plain_buy.answer.await_count == 2
    assert "Turbo &lt;Pro&gt; Key" in msg_plain_buy.answer.await_args_list[1].kwargs["text"]
    assert "Wholesale / Bulk Price Tiers" in msg_plain_buy.answer.await_args_list[1].kwargs["text"]

    # Missing or inactive product -> polite localized notice + welcome card + welcome_quick_kb
    for bad_pid in (inactive_prod.id, 999999):
        msg_miss = _make_message(text=f"/start buy_{bad_pid}", user_id=930002)
        await start_handlers.cmd_start(
            msg_miss,
            _make_fsm(930002),
            new_db_user,
            False,
            DEFAULT_SHOP_SETTINGS,
            "en",
            session=db_session,
        )
        assert msg_miss.answer.await_count == 2
        fallback_text = msg_miss.answer.await_args_list[1].args[0]
        fallback_kb = msg_miss.answer.await_args_list[1].kwargs["reply_markup"]
        assert "no longer available" in fallback_text.lower()
        assert "Account:" in fallback_text
        cbs = _flatten_callbacks(fallback_kb)
        assert "checkin:do" in cbs
        assert "profile:view" in cbs
        assert "gift:prompt" in cbs


# ---------------------------------------------------------------------------
# 5. Shop Bulk Price Tiers Card & Quick Buy Preview Matching checkout_items
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_shop_bulk_price_tiers_card_and_quick_buy_matches_checkout_exact_dong(
    db_session: AsyncSession,
) -> None:
    buyer, _ = await get_or_create_user(
        db_session, tg_id=940001, username="wholesale_buyer", full_name="Wholesale VIP"
    )
    # Gold VIP (-5%) + balance 100,000 initially to verify shortfall accuracy
    buyer.total_spent = 2_000_000
    buyer.balance = 100_000
    await db_session.flush()

    cat = await create_category(db_session, name="Bulk Licenses", emoji="📦")
    prod = await create_product(
        db_session,
        category_id=cat.id,
        name="Enterprise Key",
        price=100_000,
        max_qty=50,
    )
    plain = await create_product(
        db_session, category_id=cat.id, name="Single Key", price=50_000
    )
    await bulk_import_stock(
        db_session, prod.id, "\n".join(f"EK-{i}" for i in range(1, 25))
    )
    await bulk_import_stock(db_session, plain.id, "SK-1\nSK-2")

    await set_product_price_tiers(
        db_session, prod.id, [(5, 80_000), (10, 70_000)]
    )
    await create_coupon(
        db_session,
        code="BULK10",
        discount_type="percent",
        discount_value=10,
        min_order_amount=300_000,
    )
    await db_session.flush()

    fsm = _make_fsm(buyer.tg_id)

    # 1) Product detail card displays bilingual wholesale tiers in VI & EN
    cb_vi = _make_callback(f"prod:{prod.id}", user_id=buyer.tg_id)
    await shop_handlers.cb_product_detail(cb_vi, fsm, db_session, buyer, "vi")
    cb_vi.answer.assert_awaited_once()
    vi_card, _ = _last_rendered(cb_vi)
    assert "Bảng giá sỉ" in vi_card
    assert "5+" in vi_card and "80.000đ" in vi_card and "-20%" in vi_card
    assert "10+" in vi_card and "70.000đ" in vi_card and "-30%" in vi_card

    cb_en = _make_callback(f"prod:{prod.id}", user_id=buyer.tg_id)
    await shop_handlers.cb_product_detail(cb_en, fsm, db_session, buyer, "en")
    en_card, _ = _last_rendered(cb_en)
    assert "Wholesale / Bulk Price Tiers" in en_card
    assert "80,000 VND" in en_card and "-20%" in en_card
    assert "70,000 VND" in en_card and "-30%" in en_card

    # Product without tiers omits wholesale block
    cb_plain = _make_callback(f"prod:{plain.id}", user_id=buyer.tg_id)
    await shop_handlers.cb_product_detail(cb_plain, fsm, db_session, buyer, "en")
    plain_card, _ = _last_rendered(cb_plain)
    assert "Wholesale" not in plain_card

    # 2) Quick Buy preview at qty=5 + Gold VIP (5%) + BULK10 (10%)
    # Math:
    #   unit_price = 80,000 (tier 5+, base 100,000 -> saves 100,000)
    #   subtotal   = 5 * 80,000 = 400,000
    #   vip_disc   = (400,000 * 5) // 100 = 20,000
    #   coupon     = (400,000 * 10) // 100 = 40,000
    #   total      = 400,000 - 60,000 = 340,000
    #   shortfall  = 340,000 - 100,000 = 240,000 -> depexact:240000
    await fsm.update_data(qb_coupon="BULK10")
    cb_qty5 = _make_callback(f"buyqty:{prod.id}:5", user_id=buyer.tg_id)
    await shop_handlers.cb_quick_buy_qty(cb_qty5, fsm, db_session, buyer, "vi")
    cb_qty5.answer.assert_awaited_once()
    q5_text, q5_kb = _last_rendered(cb_qty5)
    assert "Giá sỉ (5+)" in q5_text
    assert "<s>100.000đ</s>" in q5_text
    assert "80.000đ" in q5_text
    assert "100.000đ" in q5_text  # saved 100,000đ
    assert "400.000đ" in q5_text  # subtotal
    assert "-20.000đ" in q5_text  # Gold VIP 5%
    assert "-40.000đ" in q5_text  # BULK10 10%
    assert "340.000đ" in q5_text  # payable total
    assert "depexact:240000" in _flatten_callbacks(q5_kb)

    # Top up to cover exact 340,000 and verify checkout_items matches preview to the exact dong
    await adjust_wallet_balance(
        db_session, buyer.id, 300_000, tx_type="deposit", description="cover order"
    )
    res = await checkout_items(
        db_session,
        user_id=buyer.id,
        items_spec=[(prod.id, 5)],
        coupon_code="BULK10",
    )
    assert res.items[0].unit_price == 80_000
    assert res.order.subtotal == 400_000
    assert res.vip_discount == 20_000
    assert res.order.discount_amount == 60_000
    assert res.order.total_amount == 340_000

    # 3) Below tier threshold (qty=2) -> no bulk tier badge, uses base price 100,000
    await fsm.update_data(qb_coupon=None)
    cb_qty2 = _make_callback(f"buyqty:{prod.id}:2", user_id=buyer.tg_id)
    await shop_handlers.cb_quick_buy_qty(cb_qty2, fsm, db_session, buyer, "en")
    q2_text, _ = _last_rendered(cb_qty2)
    assert "Bulk Tier" not in q2_text
    assert "100,000 VND" in q2_text
    assert "200,000 VND" in q2_text


# ---------------------------------------------------------------------------
# 6. welcome_quick_kb HTTPS WebAppInfo Guard & start.py Wiring
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_welcome_quick_kb_https_webapp_guard_and_start_wiring(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Backwards-compatible call with no miniapp_url
    kb_default = welcome_quick_kb("vi")
    assert all(b.web_app is None for b in _all_buttons(kb_default))
    assert _flatten_callbacks(kb_default) == [
        "checkin:do",
        "shop:best",
        "shop:favs",
        "profile:view",
        "gift:prompt",
    ]

    # Invalid / local / insecure URLs must NEVER produce a WebAppInfo button
    for bad_url in (
        None,
        "",
        "http://localhost:8080/app",
        "https://localhost/app",
        "http://shop.example.com/app",
        "https://127.0.0.1/app",
        "https://192.168.1.10/app",
        "https://10.0.0.5/app",
        "javascript:alert(1)",
    ):
        kb_bad = welcome_quick_kb("en", miniapp_url=bad_url)
        assert all(b.web_app is None for b in _all_buttons(kb_bad))

    # Valid public HTTPS URL places WebAppInfo on the top row
    kb_https_vi = welcome_quick_kb("vi", miniapp_url="https://shop.example.com/app")
    top_btn_vi = kb_https_vi.inline_keyboard[0][0]
    assert top_btn_vi.web_app is not None
    assert top_btn_vi.web_app.url == "https://shop.example.com/app"
    assert top_btn_vi.text == tp("kb_open_miniapp", "vi")

    kb_https_en = welcome_quick_kb("en", miniapp_url="https://shop.example.com/app")
    top_btn_en = kb_https_en.inline_keyboard[0][0]
    assert top_btn_en.web_app is not None
    assert top_btn_en.text == tp("kb_open_miniapp", "en")

    # End-to-end start.py wiring: HTTPS PUBLIC_BASE_URL injects /app WebApp button
    user, _ = await get_or_create_user(
        db_session, tg_id=950001, username="miniapp_start", full_name="MiniApp Start"
    )
    fsm = _make_fsm(user.tg_id)

    monkeypatch.setenv("PUBLIC_BASE_URL", "https://store.example.com/")
    get_settings.cache_clear()
    try:
        msg_https = _make_message(text="/start", user_id=user.tg_id)
        await start_handlers.cmd_start(
            msg_https, fsm, user, False, DEFAULT_SHOP_SETTINGS, "vi", session=db_session
        )
        start_kb = msg_https.answer.await_args_list[1].kwargs["reply_markup"]
        web_btns = [b for b in _all_buttons(start_kb) if b.web_app is not None]
        assert len(web_btns) == 1
        assert web_btns[0].web_app.url == "https://store.example.com/app"
        assert "profile:view" in _flatten_callbacks(start_kb)
        assert "gift:prompt" in _flatten_callbacks(start_kb)

        # HTTP localhost omits WebApp button on /start and home callback
        monkeypatch.setenv("PUBLIC_BASE_URL", "http://localhost:8080")
        get_settings.cache_clear()
        cb_home = _make_callback("home", user_id=user.tg_id)
        await start_handlers.cb_home(cb_home, fsm, user, DEFAULT_SHOP_SETTINGS, "en")
        _, home_kb = _last_rendered(cb_home)
        assert all(b.web_app is None for b in _all_buttons(home_kb))
        assert "profile:view" in _flatten_callbacks(home_kb)
        assert "gift:prompt" in _flatten_callbacks(home_kb)
    finally:
        monkeypatch.delenv("PUBLIC_BASE_URL", raising=False)
        get_settings.cache_clear()
