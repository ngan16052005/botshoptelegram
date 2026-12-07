from __future__ import annotations

import asyncio
import re
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.config import get_settings
from app.database import configure_database, get_session_factory
from app.main import create_app
from app.models import Deposit, GiftCode, utcnow
from app.services.catalog_service import create_category, create_product
from app.services.payment_service import attach_receipt_to_deposit, create_deposit
from app.services.pricing_service import (
    list_gift_codes,
    list_product_price_tiers,
    redeem_gift_code,
)
from app.services.user_service import get_or_create_user
from app.web.routes import admin as routes_admin


def _extract_csrf(html_text: str) -> str:
    m = re.search(r'name="csrf_token"\s+value="([^"]+)"', html_text)
    assert m is not None, "CSRF token not found in rendered admin page"
    return m.group(1)


def _setup_app(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    db_name: str,
    *,
    public_base_url: str = "http://localhost:8080",
    admin_ids: str = "999001",
):
    db_file = tmp_path / db_name
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("SKIP_BOT_START", "1")
    monkeypatch.setenv("PUBLIC_BASE_URL", public_base_url)
    monkeypatch.setenv("ADMIN_IDS", admin_ids)
    monkeypatch.setattr(routes_admin, "ROLLING_BACKUP_DIR", tmp_path / "backups")
    get_settings.cache_clear()
    configure_database(db_url)
    return create_app()


def _login(client: TestClient) -> str:
    r = client.post(
        "/admin/login",
        data={"username": "admin", "password": "TestAdminPass123!"},
        follow_redirects=True,
    )
    assert r.status_code == 200
    return _extract_csrf(r.text)


def test_wave3_auth_and_csrf_protection_on_all_six_post_endpoints(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _setup_app(monkeypatch, tmp_path, "wave3_auth_csrf.db")
    endpoints: list[tuple[str, dict[str, str]]] = [
        ("/admin/products/1/tiers", {"csrf_token": "bad", "tiers_text": "3:45000"}),
        (
            "/admin/giftcodes/batch",
            {
                "csrf_token": "bad",
                "count": "2",
                "reward_type": "balance",
                "reward_value": "10000",
            },
        ),
        ("/admin/giftcodes/1/disable", {"csrf_token": "bad"}),
        ("/admin/ops/expire-deposits", {"csrf_token": "bad"}),
        ("/admin/ops/run-backup", {"csrf_token": "bad"}),
        ("/admin/ops/send-digest", {"csrf_token": "bad"}),
    ]

    with TestClient(app) as client:
        # 1. Unauthenticated POSTs must redirect (302) to /admin/login
        for path, payload in endpoints:
            r = client.post(path, data=payload, follow_redirects=False)
            assert r.status_code == 302, f"Expected 302 for unauth POST {path}"
            assert r.headers["location"] == "/admin/login"

        # 2. Authenticated POSTs with invalid CSRF must return 403
        _login(client)
        for path, payload in endpoints:
            r = client.post(path, data=payload, follow_redirects=False)
            assert r.status_code == 403, f"Expected 403 for bad CSRF on {path}"


def test_wholesale_price_tiers_crud_validation_and_rendering(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _setup_app(monkeypatch, tmp_path, "wave3_tiers.db")
    with TestClient(app) as client:
        csrf = _login(client)

        async def _seed_product() -> int:
            async with get_session_factory()() as s:
                cat = await create_category(s, name="Bulk Keys", emoji="🔑")
                prod = await create_product(
                    s,
                    category_id=cat.id,
                    name="Cloud Pro Key",
                    price=50000,
                    product_type="digital_auto",
                )
                await s.commit()
                return prod.id

        pid = asyncio.run(_seed_product())

        # 1. Create tiers mixing ':' and '=' syntax
        r = client.post(
            f"/admin/products/{pid}/tiers",
            data={"csrf_token": csrf, "tiers_text": "3:45000\n10 = 40000\n\n25: 35000"},
            follow_redirects=True,
        )
        assert r.status_code == 200
        assert "alert-ok" in r.text
        assert "≥3:" in r.text
        assert "≥10:" in r.text
        assert "≥25:" in r.text
        assert "45.000đ" in r.text
        assert "40.000đ" in r.text
        assert 'id="editTiersModal"' in r.text
        assert f'data-action="/admin/products/{pid}/tiers"' in r.text

        async def _fetch_tiers() -> list[tuple[int, int]]:
            async with get_session_factory()() as s:
                rows = await list_product_price_tiers(s, pid)
                return [(t.min_qty, int(t.unit_price)) for t in rows]

        assert asyncio.run(_fetch_tiers()) == [(3, 45000), (10, 40000), (25, 35000)]

        # English rendering check
        client.get("/admin/lang/en")
        r_en = client.get("/admin/products")
        assert r_en.status_code == 200
        assert "Wholesale Price Tiers" in r_en.text
        assert "45,000 VND" in r_en.text
        assert "3:45000\n10:40000\n25:35000" in r_en.text
        client.get("/admin/lang/vi")

        # 2. Malformed inputs must flash error and leave existing tiers untouched
        bad_inputs = [
            "not_a_tier",
            "1:45000",  # min_qty < 2
            "5:0",  # unit_price <= 0
            "5:-1000",  # negative unit_price
            "3:45000\n3=42000",  # duplicate min_qty
            "abc:45000",
            "3:45000:99",
        ]
        for bad_text in bad_inputs:
            r_err = client.post(
                f"/admin/products/{pid}/tiers",
                data={"csrf_token": csrf, "tiers_text": bad_text},
                follow_redirects=True,
            )
            assert r_err.status_code == 200
            assert "alert-err" in r_err.text, f"Expected alert-err for tiers_text={bad_text!r}"

        # Existing tiers remain intact after rejected attempts
        assert asyncio.run(_fetch_tiers()) == [(3, 45000), (10, 40000), (25, 35000)]

        # Non-existent product returns clean error flash
        r_missing = client.post(
            "/admin/products/99999/tiers",
            data={"csrf_token": csrf, "tiers_text": "3:45000"},
            follow_redirects=True,
        )
        assert r_missing.status_code == 200
        assert "alert-err" in r_missing.text

        # 3. Update tiers (replace with single tier)
        r_upd = client.post(
            f"/admin/products/{pid}/tiers",
            data={"csrf_token": csrf, "tiers_text": "5:42000"},
            follow_redirects=True,
        )
        assert r_upd.status_code == 200
        assert "alert-ok" in r_upd.text
        assert asyncio.run(_fetch_tiers()) == [(5, 42000)]

        # 4. Empty tiers_text clears all tiers
        r_clr = client.post(
            f"/admin/products/{pid}/tiers",
            data={"csrf_token": csrf, "tiers_text": "   \n  "},
            follow_redirects=True,
        )
        assert r_clr.status_code == 200
        assert "alert-ok" in r_clr.text
        assert asyncio.run(_fetch_tiers()) == []
        assert "≥5:" not in r_clr.text


def test_gift_codes_batch_filter_disable_and_bilingual_rendering(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _setup_app(monkeypatch, tmp_path, "wave3_giftcodes.db")
    with TestClient(app) as client:
        csrf = _login(client)

        # 1. Batch generate 3 balance gift codes with expiry & XSS-probe note
        r_bal = client.post(
            "/admin/giftcodes/batch",
            data={
                "csrf_token": csrf,
                "count": "3",
                "reward_type": "balance",
                "reward_value": "50000",
                "prefix": "VIP",
                "expires_days": "15",
                "note": "Promo <script>alert(1)</script>",
            },
            follow_redirects=False,
        )
        assert r_bal.status_code == 303
        loc = r_bal.headers["location"]
        # Query params MUST appear before the #giftcodes anchor so flash renders
        assert "/admin/coupons?flash=" in loc
        assert loc.endswith("#giftcodes")

        r_after = client.get(loc.split("#", 1)[0])
        assert r_after.status_code == 200
        assert "alert-ok" in r_after.text
        assert "<script>alert(1)</script>" not in r_after.text
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in r_after.text

        # 2. Batch generate 2 points gift codes
        r_pts = client.post(
            "/admin/giftcodes/batch",
            data={
                "csrf_token": csrf,
                "count": "2",
                "reward_type": "points",
                "reward_value": "25",
                "prefix": "PTS",
                "expires_days": "",
                "note": "Points Drop",
            },
            follow_redirects=True,
        )
        assert r_pts.status_code == 200
        assert "alert-ok" in r_pts.text
        assert "+25" in r_pts.text
        assert "Points Drop" in r_pts.text

        # 3. Validation failures flash cleanly without crashing
        for bad_payload in (
            {"csrf_token": csrf, "count": "0", "reward_type": "balance", "reward_value": "1000"},
            {"csrf_token": csrf, "count": "101", "reward_type": "balance", "reward_value": "1000"},
            {"csrf_token": csrf, "count": "1", "reward_type": "balance", "reward_value": "0"},
            {
                "csrf_token": csrf,
                "count": "1",
                "reward_type": "balance",
                "reward_value": "1000",
                "expires_days": "0",
            },
            {
                "csrf_token": csrf,
                "count": "1",
                "reward_type": "balance",
                "reward_value": "1000",
                "expires_days": "abc",
            },
        ):
            r_bad = client.post("/admin/giftcodes/batch", data=bad_payload, follow_redirects=True)
            assert r_bad.status_code == 200
            assert "alert-err" in r_bad.text

        # 4. Redeem one balance code and disable one points code
        async def _redeem_and_pick() -> tuple[str, int, str, str]:
            async with get_session_factory()() as s:
                all_codes = await list_gift_codes(s, status="all", limit=50)
                assert len(all_codes) == 5
                bal_codes = [c for c in all_codes if c.reward_type == "balance"]
                pts_codes = [c for c in all_codes if c.reward_type == "points"]
                u, _ = await get_or_create_user(
                    s, tg_id=88001, username="redeemer", full_name="Alice Redeemer"
                )
                await redeem_gift_code(s, user_id=u.id, code=bal_codes[0].code)
                await s.commit()
                return (
                    bal_codes[0].code,
                    pts_codes[0].id,
                    pts_codes[0].code,
                    bal_codes[1].code,
                )

        redeemed_code, to_disable_id, disabled_code, active_code = asyncio.run(_redeem_and_pick())

        r_dis = client.post(
            f"/admin/giftcodes/{to_disable_id}/disable",
            data={"csrf_token": csrf},
            follow_redirects=True,
        )
        assert r_dis.status_code == 200
        assert "alert-ok" in r_dis.text

        # Disabling missing ID flashes error cleanly
        r_dis_404 = client.post(
            "/admin/giftcodes/999999/disable",
            data={"csrf_token": csrf},
            follow_redirects=True,
        )
        assert r_dis_404.status_code == 200
        assert "alert-err" in r_dis_404.text

        # Verify DB state of disabled code
        async def _check_disabled() -> GiftCode | None:
            async with get_session_factory()() as s:
                return await s.get(GiftCode, to_disable_id)

        gc_disabled = asyncio.run(_check_disabled())
        assert gc_disabled is not None and gc_disabled.is_active is False

        # 5. Filter tabs: active vs redeemed vs all
        r_active = client.get("/admin/coupons?gc_status=active")
        assert r_active.status_code == 200
        assert active_code in r_active.text
        assert redeemed_code not in r_active.text
        assert disabled_code not in r_active.text

        r_redeemed = client.get("/admin/coupons?gc_status=redeemed")
        assert r_redeemed.status_code == 200
        assert redeemed_code in r_redeemed.text
        assert "Alice Redeemer" in r_redeemed.text
        assert "@redeemer" in r_redeemed.text
        assert active_code not in r_redeemed.text
        assert disabled_code not in r_redeemed.text

        r_all = client.get("/admin/coupons?gc_status=all")
        assert r_all.status_code == 200
        assert active_code in r_all.text
        assert redeemed_code in r_all.text
        assert disabled_code in r_all.text
        assert f'data-copy="{active_code}"' in r_all.text

        # 6. Bilingual VI & EN rendering on /admin/coupons
        client.get("/admin/lang/en")
        r_en = client.get("/admin/coupons")
        assert r_en.status_code == 200
        assert "Prepaid Gift Codes" in r_en.text
        assert "Generate Gift Codes" in r_en.text
        assert "Redeemed" in r_en.text
        assert "Disabled" in r_en.text

        client.get("/admin/lang/vi")
        r_vi = client.get("/admin/coupons")
        assert r_vi.status_code == 200
        assert "Mã quà tặng trả trước" in r_vi.text
        assert "Tạo Gift Codes" in r_vi.text


def test_settings_miniapp_card_and_ops_hub_end_to_end(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _setup_app(
        monkeypatch,
        tmp_path,
        "wave3_ops.db",
        public_base_url="http://localhost:8080",
        admin_ids="999001,999002",
    )
    with TestClient(app) as client:
        csrf = _login(client)

        # 1. Localhost URL shows HTTPS warning badge + BotFather hints
        r_local = client.get("/admin/settings")
        assert r_local.status_code == 200
        assert "http://localhost:8080/app" in r_local.text
        assert "/newapp" in r_local.text
        assert "/setmenubutton" in r_local.text
        assert "Cần domain HTTPS công khai" in r_local.text
        assert "/admin/ops/expire-deposits" in r_local.text
        assert "/admin/ops/run-backup" in r_local.text
        assert "/admin/ops/send-digest" in r_local.text

        # Switch PUBLIC_BASE_URL to public HTTPS domain -> HTTPS Ready badge
        monkeypatch.setenv("PUBLIC_BASE_URL", "https://shop.example.com")
        get_settings.cache_clear()
        r_https = client.get("/admin/settings")
        assert r_https.status_code == 200
        assert "https://shop.example.com/app" in r_https.text
        assert "HTTPS Sẵn sàng" in r_https.text

        client.get("/admin/lang/en")
        r_https_en = client.get("/admin/settings")
        assert r_https_en.status_code == 200
        assert "HTTPS Ready" in r_https_en.text
        assert "Operations &amp; Rolling Backups" in r_https_en.text
        client.get("/admin/lang/vi")

        # 2. Expire stale pending deposits (>30 min without receipt only)
        async def _seed_deposits() -> tuple[int, int, int]:
            async with get_session_factory()() as s:
                u, _ = await get_or_create_user(
                    s, tg_id=77001, username="opsuser", full_name="Ops Tester"
                )
                stale_no_rcpt = await create_deposit(s, user_id=u.id, amount=50000)
                stale_with_rcpt = await create_deposit(s, user_id=u.id, amount=60000)
                await attach_receipt_to_deposit(s, stale_with_rcpt.id, "FILE_RECEIPT_1", "Paid")
                recent_no_rcpt = await create_deposit(s, user_id=u.id, amount=70000)

                old_ts = utcnow() - timedelta(minutes=45)
                await s.execute(
                    update(Deposit)
                    .where(Deposit.id.in_([stale_no_rcpt.id, stale_with_rcpt.id]))
                    .values(created_at=old_ts)
                )
                await s.commit()
                return stale_no_rcpt.id, stale_with_rcpt.id, recent_no_rcpt.id

        d_stale_id, d_rcpt_id, d_recent_id = asyncio.run(_seed_deposits())

        r_exp = client.post(
            "/admin/ops/expire-deposits",
            data={"csrf_token": csrf},
            follow_redirects=True,
        )
        assert r_exp.status_code == 200
        assert "alert-ok" in r_exp.text
        assert "1" in r_exp.text

        async def _get_dep_statuses() -> tuple[str, str, str]:
            async with get_session_factory()() as s:
                d1 = await s.get(Deposit, d_stale_id)
                d2 = await s.get(Deposit, d_rcpt_id)
                d3 = await s.get(Deposit, d_recent_id)
                assert d1 and d2 and d3
                return d1.status, d2.status, d3.status

        assert asyncio.run(_get_dep_statuses()) == ("expired", "pending", "pending")

        # 3. Run SQLite rolling backup into isolated tmp_path/backups
        r_bk = client.post(
            "/admin/ops/run-backup",
            data={"csrf_token": csrf},
            follow_redirects=True,
        )
        assert r_bk.status_code == 200
        assert "alert-ok" in r_bk.text

        created_files = list((tmp_path / "backups").glob("shop_*.db"))
        assert len(created_files) == 1
        assert created_files[0].name in r_bk.text
        assert "KB" in r_bk.text

        # Non-SQLite URL skips backup gracefully with localized error flash
        orig_db_url = get_settings().database_url
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        get_settings.cache_clear()
        r_bk_pg = client.post(
            "/admin/ops/run-backup",
            data={"csrf_token": csrf},
            follow_redirects=True,
        )
        assert r_bk_pg.status_code == 200
        assert "alert-err" in r_bk_pg.text
        monkeypatch.setenv("DATABASE_URL", orig_db_url)
        get_settings.cache_clear()

        # 4. Send daily digest: offline bot -> error flash
        app.state.bot = None
        r_dig_off = client.post(
            "/admin/ops/send-digest",
            data={"csrf_token": csrf},
            follow_redirects=True,
        )
        assert r_dig_off.status_code == 200
        assert "alert-err" in r_dig_off.text

        # 5. Send daily digest: fake bot with 1 failing admin + 1 succeeding admin
        sent_calls: list[dict[str, Any]] = []

        class _FakeBot:
            async def send_message(
                self, chat_id: int, text: str, parse_mode: str | None = None
            ) -> None:
                if chat_id == 999002:
                    raise RuntimeError("Forbidden: bot blocked")
                sent_calls.append({"chat_id": chat_id, "text": text, "parse_mode": parse_mode})

        app.state.bot = _FakeBot()
        try:
            r_dig_ok = client.post(
                "/admin/ops/send-digest",
                data={"csrf_token": csrf},
                follow_redirects=True,
            )
            assert r_dig_ok.status_code == 200
            assert "alert-ok" in r_dig_ok.text
            assert "1/2" in r_dig_ok.text
            assert len(sent_calls) == 1
            assert sent_calls[0]["chat_id"] == 999001
            assert sent_calls[0]["parse_mode"] == "HTML"
            assert "BÁO CÁO NGÀY" in sent_calls[0]["text"]
        finally:
            app.state.bot = None
