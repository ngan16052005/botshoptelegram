from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from urllib.parse import parse_qsl, urlencode

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.database import configure_database, get_session_factory
from app.main import create_app
from app.models import User
from app.services.catalog_service import create_category, create_product
from app.services.coupon_service import create_coupon
from app.services.engagement_service import submit_product_review
from app.services.order_service import checkout_items
from app.services.settings_service import set_setting
from app.services.stock_service import bulk_import_stock
from app.services.user_service import (
    adjust_user_points,
    adjust_wallet_balance,
    get_or_create_user,
    set_user_ban,
)
from app.web.security.miniapp_auth import (
    MiniAppAuthError,
    build_signed_init_data,
    verify_telegram_init_data,
)
from app.web.routes.miniapp import router as miniapp_router

TEST_BOT_TOKEN = "123456789:AAH_test_bot_token_for_miniapp_hmac_verification"


# ---------------------------------------------------------------------------
# Unit tests: Telegram WebApp initData HMAC-SHA256 verification
# ---------------------------------------------------------------------------


def test_verify_init_data_valid_and_unicode() -> None:
    user_payload = {
        "id": 555001,
        "first_name": "Nguyễn",
        "last_name": "Văn A",
        "username": "nguyenvana",
        "language_code": "vi",
    }
    now_ts = int(time.time())
    signed = build_signed_init_data(
        user_payload,
        TEST_BOT_TOKEN,
        auth_date=now_ts,
        query_id="AAHdF6IQAAAAAN0XohDhrOrc",
        start_param="ref_999",
    )

    verified = verify_telegram_init_data(signed, TEST_BOT_TOKEN)
    assert verified["auth_date"] == now_ts
    assert verified["query_id"] == "AAHdF6IQAAAAAN0XohDhrOrc"
    assert verified["start_param"] == "ref_999"
    assert verified["user"] == user_payload


def test_verify_init_data_rejects_tampered_hash_and_payload() -> None:
    user_payload = {"id": 555002, "first_name": "Alice", "username": "alice"}
    signed = build_signed_init_data(user_payload, TEST_BOT_TOKEN)

    # Tamper last hex char of hash
    tampered_hash = signed[:-1] + ("0" if signed[-1] != "0" else "1")
    with pytest.raises(MiniAppAuthError, match="signature"):
        verify_telegram_init_data(tampered_hash, TEST_BOT_TOKEN)

    # Tamper user id in query string while keeping original hash
    pairs = dict(parse_qsl(signed, keep_blank_values=True))
    tampered_user = json.loads(pairs["user"])
    tampered_user["id"] = 999999
    pairs["user"] = json.dumps(tampered_user, separators=(",", ":"))
    with pytest.raises(MiniAppAuthError, match="signature"):
        verify_telegram_init_data(urlencode(pairs), TEST_BOT_TOKEN)

    # Wrong bot token
    with pytest.raises(MiniAppAuthError, match="signature"):
        verify_telegram_init_data(signed, "987654321:WRONG_TOKEN")


def test_verify_init_data_rejects_missing_hash_and_empty_inputs() -> None:
    signed = build_signed_init_data({"id": 555003, "first_name": "Bob"}, TEST_BOT_TOKEN)
    no_hash_pairs = [(k, v) for k, v in parse_qsl(signed, keep_blank_values=True) if k != "hash"]
    with pytest.raises(MiniAppAuthError, match="Missing hash"):
        verify_telegram_init_data(urlencode(no_hash_pairs), TEST_BOT_TOKEN)

    with pytest.raises(MiniAppAuthError):
        verify_telegram_init_data("", TEST_BOT_TOKEN)

    with pytest.raises(MiniAppAuthError):
        verify_telegram_init_data(signed, "")


def test_verify_init_data_auth_date_expiry_and_skew() -> None:
    user_payload = {"id": 555004, "first_name": "Carol"}
    now_ts = int(time.time())

    # Expired (> 86400s old)
    expired = build_signed_init_data(user_payload, TEST_BOT_TOKEN, auth_date=now_ts - 90000)
    with pytest.raises(MiniAppAuthError, match="expired"):
        verify_telegram_init_data(expired, TEST_BOT_TOKEN, max_age_seconds=86400)

    # Too far in the future (> 60s skew)
    far_future = build_signed_init_data(user_payload, TEST_BOT_TOKEN, auth_date=now_ts + 120)
    with pytest.raises(MiniAppAuthError, match="future"):
        verify_telegram_init_data(far_future, TEST_BOT_TOKEN)

    # Small future skew (<= 60s) is accepted
    slight_future = build_signed_init_data(user_payload, TEST_BOT_TOKEN, auth_date=now_ts + 30)
    verified = verify_telegram_init_data(slight_future, TEST_BOT_TOKEN)
    assert verified["user"]["id"] == 555004


# ---------------------------------------------------------------------------
# Integration tests: Full Mini App HTTP + DB + Auth + Security lifecycle
# ---------------------------------------------------------------------------


def _build_test_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_miniapp.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("SKIP_BOT_START", "1")
    monkeypatch.setenv("BOT_TOKEN", TEST_BOT_TOKEN)
    monkeypatch.setenv("ADMIN_IDS", "999001")
    monkeypatch.setenv("BANK_ID", "MB")
    monkeypatch.setenv("BANK_ACCOUNT_NO", "0123456789")
    monkeypatch.setenv("BANK_ACCOUNT_NAME", "NGUYEN VAN TEST")
    monkeypatch.setenv("PAYMENT_PREFIX", "NAP")
    monkeypatch.setenv("MIN_DEPOSIT_AMOUNT", "10000")
    monkeypatch.setenv("SHOP_NAME", "Flagship MiniShop")

    get_settings.cache_clear()
    configure_database(db_url)

    app = create_app()
    app.include_router(miniapp_router)
    return app


def _auth_headers(user_dict: dict, **kwargs) -> dict[str, str]:
    token = build_signed_init_data(user_dict, TEST_BOT_TOKEN, **kwargs)
    return {"X-Telegram-Init-Data": token}


def test_miniapp_full_api_lifecycle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app = _build_test_app(tmp_path, monkeypatch)

    buyer_tg = {
        "id": 700101,
        "first_name": "Minh",
        "last_name": "Buyer",
        "username": "minhbuyer",
        "language_code": "vi",
    }
    other_tg = {
        "id": 700102,
        "first_name": "Other",
        "username": "otheruser",
        "language_code": "en",
    }
    admin_tg = {
        "id": 999001,
        "first_name": "Shop",
        "last_name": "Admin",
        "username": "shopadmin",
        "language_code": "vi",
    }
    banned_tg = {
        "id": 700199,
        "first_name": "Banned",
        "username": "badactor",
    }

    try:
        with TestClient(app) as client:
            # 1. Public shell GET /app -> 200 HTML
            r = client.get("/app")
            assert r.status_code == 200
            assert "Flagship MiniShop" in r.text
            assert "telegram-web-app.js" in r.text
            assert "/static/css/miniapp.css" in r.text
            assert "/static/js/miniapp.js" in r.text

            # 2. Unauthenticated & tampered requests rejected with 401
            assert client.get("/api/miniapp/bootstrap").status_code == 401
            assert (
                client.get(
                    "/api/miniapp/bootstrap",
                    headers={"X-Telegram-Init-Data": "auth_date=1&hash=deadbeef"},
                ).status_code
                == 401
            )

            # Seed catalog, stock, coupon, referrer, review, and users in DB
            async def _seed() -> dict[str, int]:
                async with get_session_factory()() as s:
                    ref_u, _ = await get_or_create_user(
                        s, tg_id=700001, username="referrer", full_name="Ref User"
                    )
                    buyer_u, _ = await get_or_create_user(
                        s,
                        tg_id=buyer_tg["id"],
                        username=buyer_tg["username"],
                        full_name="Minh Buyer",
                        referrer_tg_id=ref_u.tg_id,
                    )
                    banned_u, _ = await get_or_create_user(
                        s,
                        tg_id=banned_tg["id"],
                        username=banned_tg["username"],
                        full_name="Banned User",
                    )
                    await set_user_ban(s, banned_u.id, True, reason="Abuse detected")

                    cat = await create_category(s, name="AI Accounts", emoji="🤖", sort_order=1)
                    prod_digital = await create_product(
                        s,
                        category_id=cat.id,
                        name="ChatGPT Plus 1M",
                        price=100_000,
                        original_price=150_000,
                        product_type="digital_auto",
                        description="Instant auto key",
                        warranty_note="30 days warranty",
                    )
                    prod_oos = await create_product(
                        s,
                        category_id=cat.id,
                        name="Rare Key OOS",
                        price=50_000,
                        product_type="digital_auto",
                    )
                    prod_manual = await create_product(
                        s,
                        category_id=cat.id,
                        name="Custom Upgrade Service",
                        price=40_000,
                        product_type="manual_service",
                        input_prompt="Enter account email",
                    )
                    await bulk_import_stock(s, prod_digital.id, "KEY-001\nKEY-002\nKEY-003")

                    await create_coupon(
                        s,
                        code="SAVE10",
                        discount_type="percent",
                        discount_value=10,
                        min_order_amount=50_000,
                    )

                    # Give buyer an initial completed order via service so we can seed a verified review
                    await adjust_wallet_balance(
                        s,
                        user_id=buyer_u.id,
                        delta=100_000,
                        tx_type="admin_credit",
                        description="Seed initial review purchase",
                        allow_negative=True,
                    )
                    seed_order_res = await checkout_items(
                        s,
                        user_id=buyer_u.id,
                        items_spec=[(prod_digital.id, 1)],
                    )
                    await submit_product_review(
                        s,
                        user_id=buyer_u.id,
                        product_id=prod_digital.id,
                        order_id=seed_order_res.order.id,
                        rating=5,
                        comment="Super fast!",
                    )

                    # Reset buyer balance to 50_000 (insufficient for 100k order initially)
                    # and set total_spent to 2_500_000 so buyer is VIP Gold (5% discount)
                    db_buyer = await s.get(User, buyer_u.id)
                    assert db_buyer is not None
                    db_buyer.balance = 50_000
                    db_buyer.total_spent = 2_500_000
                    await s.commit()
                    return {
                        "buyer_id": buyer_u.id,
                        "ref_id": ref_u.id,
                        "prod_digital": prod_digital.id,
                        "prod_oos": prod_oos.id,
                        "prod_manual": prod_manual.id,
                    }

            ids = asyncio.run(_seed())
            buyer_hdr = _auth_headers(buyer_tg)
            other_hdr = _auth_headers(other_tg)
            admin_hdr = _auth_headers(admin_tg)
            banned_hdr = _auth_headers(banned_tg)

            # 3. Banned user receives 403
            r = client.get("/api/miniapp/bootstrap", headers=banned_hdr)
            assert r.status_code == 403
            assert "Abuse detected" in r.json()["detail"]

            # 4. Bootstrap payload verification
            r = client.get("/api/miniapp/bootstrap", headers=buyer_hdr)
            assert r.status_code == 200
            boot = r.json()
            assert boot["shop_name"] == "Flagship MiniShop"
            assert boot["bank_configured"] is True
            assert boot["min_deposit_amount"] == 10000
            assert boot["user"]["tg_id"] == buyer_tg["id"]
            assert boot["user"]["balance"] == 50_000
            assert boot["user"]["vip_tier"]["key"] == "gold"
            assert boot["user"]["vip_tier"]["discount_percent"] == 5
            assert len(boot["categories"]) == 1
            prod_by_id = {p["id"]: p for p in boot["products"]}
            assert prod_by_id[ids["prod_digital"]]["available_stock"] == 2
            assert prod_by_id[ids["prod_digital"]]["discount_percent"] == 33
            assert prod_by_id[ids["prod_digital"]]["rating_avg"] == 5.0
            assert prod_by_id[ids["prod_digital"]]["rating_count"] == 1
            assert prod_by_id[ids["prod_digital"]]["is_favorite"] is False
            assert prod_by_id[ids["prod_oos"]]["in_stock"] is False

            # 5. Language switch + invalid lang rejection
            r = client.post("/api/miniapp/language", headers=buyer_hdr, json={"lang": "en"})
            assert r.status_code == 200
            assert r.json() == {"ok": True, "language": "en"}
            r = client.post("/api/miniapp/language", headers=buyer_hdr, json={"lang": "jp"})
            assert r.status_code == 400
            r = client.post("/api/miniapp/language", headers=buyer_hdr, json={"lang": "vi"})
            assert r.status_code == 200
            assert r.json()["language"] == "vi"

            # 6. Daily check-in + idempotency
            r1 = client.post("/api/miniapp/checkin", headers=buyer_hdr)
            assert r1.status_code == 200
            c1 = r1.json()
            assert c1["already_checked_in"] is False
            assert c1["streak"] == 1
            assert c1["points_awarded"] == 1
            assert c1["total_points"] == 1

            r2 = client.post("/api/miniapp/checkin", headers=buyer_hdr)
            assert r2.status_code == 200
            c2 = r2.json()
            assert c2["already_checked_in"] is True
            assert c2["streak"] == 1
            assert c2["points_awarded"] == 0
            assert c2["total_points"] == 1

            # 7. Favorites toggle
            r = client.post(
                f"/api/miniapp/favorites/{ids['prod_digital']}/toggle",
                headers=buyer_hdr,
            )
            assert r.status_code == 200
            assert r.json()["favorited"] is True
            r_boot2 = client.get("/api/miniapp/bootstrap", headers=buyer_hdr)
            p_map2 = {p["id"]: p for p in r_boot2.json()["products"]}
            assert p_map2[ids["prod_digital"]]["is_favorite"] is True

            r = client.post(
                f"/api/miniapp/favorites/{ids['prod_digital']}/toggle",
                headers=buyer_hdr,
            )
            assert r.status_code == 200
            assert r.json()["favorited"] is False
            assert (
                client.post("/api/miniapp/favorites/999999/toggle", headers=buyer_hdr).status_code
                == 404
            )

            # 8. Restock subscribe
            r = client.post(f"/api/miniapp/restock/{ids['prod_oos']}", headers=buyer_hdr)
            assert r.status_code == 200
            assert r.json()["subscribed"] is True
            r_dup = client.post(f"/api/miniapp/restock/{ids['prod_oos']}", headers=buyer_hdr)
            assert r_dup.status_code == 200
            assert r_dup.json()["subscribed"] is False
            assert (
                client.post(f"/api/miniapp/restock/{ids['prod_manual']}", headers=buyer_hdr).status_code
                == 400
            )

            # 9. Cart add / update / clear
            r = client.post(
                "/api/miniapp/cart/add",
                headers=buyer_hdr,
                json={"product_id": ids["prod_digital"], "quantity": 1},
            )
            assert r.status_code == 200
            cart = r.json()
            assert cart["total_qty"] == 1
            assert cart["subtotal"] == 100_000
            assert cart["vip_discount_preview"] == 5_000
            assert cart["estimated_total"] == 95_000

            r = client.post(
                "/api/miniapp/cart/update",
                headers=buyer_hdr,
                json={"product_id": ids["prod_digital"], "delta": 1},
            )
            assert r.status_code == 200
            assert r.json()["total_qty"] == 2

            # Exceeding stock fails with 400
            r = client.post(
                "/api/miniapp/cart/update",
                headers=buyer_hdr,
                json={"product_id": ids["prod_digital"], "delta": 5},
            )
            assert r.status_code == 400

            r = client.post("/api/miniapp/cart/clear", headers=buyer_hdr)
            assert r.status_code == 200
            assert r.json()["total_qty"] == 0
            assert r.json()["items"] == []

            # 10. Checkout: insufficient balance -> 400
            client.post(
                "/api/miniapp/cart/add",
                headers=buyer_hdr,
                json={"product_id": ids["prod_digital"], "quantity": 1},
            )
            r = client.post(
                "/api/miniapp/checkout",
                headers=buyer_hdr,
                json={"coupon_code": "SAVE10"},
            )
            assert r.status_code == 400

            # Top up buyer wallet to 300_000 and attach mock bot to test notifications
            async def _credit_buyer() -> None:
                async with get_session_factory()() as s:
                    await adjust_wallet_balance(
                        s,
                        user_id=ids["buyer_id"],
                        delta=250_000,
                        tx_type="admin_credit",
                        description="Test wallet funding",
                        allow_negative=True,
                    )
                    await adjust_user_points(
                        s,
                        user_id=ids["buyer_id"],
                        delta=24,
                        tx_type="admin_adjust",
                        description="Test points funding",
                        allow_negative=True,
                    )
                    await s.commit()

            asyncio.run(_credit_buyer())

            mock_bot = MagicMock()
            mock_bot.send_message = AsyncMock(return_value=None)
            app.state.bot = mock_bot

            # Preview coupon + VIP stacking first
            r_prev = client.post(
                "/api/miniapp/coupon/preview",
                headers=buyer_hdr,
                json={"coupon_code": "SAVE10"},
            )
            assert r_prev.status_code == 200
            prev = r_prev.json()
            assert prev["vip_discount"] == 5_000
            assert prev["coupon_discount"] == 10_000
            assert prev["total_discount"] == 15_000
            assert prev["total_amount"] == 85_000

            # Execute cart checkout with coupon + VIP Gold (5%) -> pays 85_000 from 300_000 = 215_000
            r_co = client.post(
                "/api/miniapp/checkout",
                headers=buyer_hdr,
                json={"coupon_code": "SAVE10"},
            )
            assert r_co.status_code == 200
            co = r_co.json()
            assert co["order_code"].startswith("ORD")
            assert co["status"] == "completed"
            assert co["subtotal"] == 100_000
            assert co["vip_discount"] == 5_000
            assert co["discount_amount"] == 15_000
            assert co["total_amount"] == 85_000
            assert co["remaining_balance"] == 215_000
            assert len(co["items"]) == 1
            assert co["items"][0]["delivered_payload"] == "KEY-002"

            # Verify bot notified admin + referrer (85_000 // 10_000 = 8 pts)
            assert mock_bot.send_message.await_count >= 2

            # Cart must be cleared after cart checkout
            boot_after = client.get("/api/miniapp/bootstrap", headers=buyer_hdr).json()
            assert boot_after["cart"]["total_qty"] == 0

            # Quick-item checkout for manual_service with customer_note
            r_quick = client.post(
                "/api/miniapp/checkout",
                headers=buyer_hdr,
                json={
                    "quick_item": {"product_id": ids["prod_manual"], "quantity": 1},
                    "customer_note": "upgrade-me@example.com",
                },
            )
            assert r_quick.status_code == 200
            q_order = r_quick.json()
            assert q_order["status"] == "pending"
            assert q_order["customer_note"] == "upgrade-me@example.com"
            # 40_000 - 5% VIP (2_000) = 38_000; 215_000 - 38_000 = 177_000
            assert q_order["total_amount"] == 38_000
            assert q_order["remaining_balance"] == 177_000

            # 11. Orders list + cross-user isolation
            r_orders = client.get("/api/miniapp/orders", headers=buyer_hdr)
            assert r_orders.status_code == 200
            orders = r_orders.json()["orders"]
            assert len(orders) == 3  # seed order + digital checkout + manual quick buy
            codes = {o["order_code"] for o in orders}
            assert co["order_code"] in codes
            assert q_order["order_code"] in codes
            digital_ord = next(o for o in orders if o["order_code"] == co["order_code"])
            assert digital_ord["items"][0]["delivered_payload"] == "KEY-002"

            # Other user sees ZERO of buyer's orders
            r_other_orders = client.get("/api/miniapp/orders", headers=other_hdr)
            assert r_other_orders.status_code == 200
            assert r_other_orders.json()["orders"] == []

            # 12. VietQR deposit generation
            r_dep_low = client.post(
                "/api/miniapp/deposit", headers=buyer_hdr, json={"amount": 5000}
            )
            assert r_dep_low.status_code == 400

            r_dep = client.post(
                "/api/miniapp/deposit", headers=buyer_hdr, json={"amount": 50000}
            )
            assert r_dep.status_code == 200
            dep = r_dep.json()
            assert dep["deposit_code"].startswith("NAP")
            assert dep["amount"] == 50000
            assert dep["bank_id"] == "MB"
            assert dep["account_no"] == "0123456789"
            assert dep["account_name"] == "NGUYEN VAN TEST"
            assert dep["qr_url"].startswith("https://img.vietqr.io/image/MB-0123456789-")
            assert f"addInfo={dep['deposit_code']}" in dep["qr_url"]
            assert "amount=50000" in dep["qr_url"]

            # 13. Points redeem (buyer currently has 1 from checkin + 24 seeded = 25 pts)
            r_red1 = client.post(
                "/api/miniapp/points/redeem", headers=buyer_hdr, json={"points": 15}
            )
            assert r_red1.status_code == 200
            red1 = r_red1.json()
            assert red1["redeemed_pts"] == 15
            assert red1["vnd_credited"] == 15_000
            assert red1["remaining_points"] == 10
            assert red1["new_balance"] == 177_000 + 15_000

            # Redeem all remaining points (points=None)
            r_red2 = client.post("/api/miniapp/points/redeem", headers=buyer_hdr, json={})
            assert r_red2.status_code == 200
            red2 = r_red2.json()
            assert red2["redeemed_pts"] == 10
            assert red2["vnd_credited"] == 10_000
            assert red2["remaining_points"] == 0
            assert red2["new_balance"] == 177_000 + 25_000

            # Insufficient points -> 400
            r_red_err = client.post("/api/miniapp/points/redeem", headers=buyer_hdr, json={})
            assert r_red_err.status_code == 400

            # 14. Maintenance mode enforcement: 503 for non-admin, 200 for admin
            async def _enable_maintenance() -> None:
                async with get_session_factory()() as s:
                    await set_setting(s, "maintenance_mode", "1")
                    await s.commit()

            asyncio.run(_enable_maintenance())

            assert client.get("/api/miniapp/bootstrap", headers=buyer_hdr).status_code == 503
            assert client.post("/api/miniapp/checkin", headers=buyer_hdr).status_code == 503
            assert client.get("/api/miniapp/bootstrap", headers=admin_hdr).status_code == 200
    finally:
        get_settings.cache_clear()


def test_miniapp_js_has_zero_unsafe_dom_sinks() -> None:
    root = Path(__file__).resolve().parent.parent.parent
    js_path = root / "app" / "web" / "static" / "js" / "miniapp.js"
    src = js_path.read_text(encoding="utf-8")
    for forbidden in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert forbidden not in src, f"Unsafe DOM/JS sink found in miniapp.js: {forbidden}"

    tpl_path = root / "app" / "web" / "templates" / "miniapp" / "index.html"
    assert tpl_path.is_file()
    tpl_src = tpl_path.read_text(encoding="utf-8")
    assert "| safe" not in tpl_src and "|safe" not in tpl_src
