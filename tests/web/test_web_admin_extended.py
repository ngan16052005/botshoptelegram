from __future__ import annotations

import asyncio
import csv
import io
import os
import re
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.config import get_settings
from app.database import configure_database, get_session_factory
from app.i18n import MESSAGES as BASE_MESSAGES
from app.main import create_app
from app.models import Category, Deposit, Product
from app.services.catalog_service import create_category, create_product
from app.services.order_service import checkout_items
from app.services.payment_service import attach_receipt_to_deposit, create_deposit
from app.services.stock_service import bulk_import_stock
from app.services.ticket_service import create_ticket
from app.services.user_service import (
    adjust_user_points,
    adjust_wallet_balance,
    get_or_create_user,
)
from app.web.i18n import WEB_MESSAGES, wt


def _extract_csrf(html_text: str) -> str:
    m = re.search(r'name="csrf_token"\s+value="([^"]+)"', html_text)
    assert m is not None, "CSRF token not found in rendered admin page"
    return m.group(1)


def _setup_app(tmp_path: Path, db_name: str):
    db_file = tmp_path / db_name
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    os.environ["DATABASE_URL"] = db_url
    os.environ["SKIP_BOT_START"] = "1"
    os.environ["ADMIN_IDS"] = "999001"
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


def test_i18n_web_catalog_completeness_and_template_keys() -> None:
    # Core compatibility keys expected by existing test suites
    assert wt("web_login_btn", "en") == "Sign In"
    assert wt("web_dash_title", "en") == "Store Overview"
    assert wt("web_dash_title", "vi") == "Tổng quan cửa hàng"
    assert wt("web_logout", "en") == "🚪 Sign Out"

    # Every key in WEB_MESSAGES must define non-empty VI and EN strings
    for key, entry in WEB_MESSAGES.items():
        assert "vi" in entry and entry["vi"].strip(), f"Missing VI for {key}"
        assert "en" in entry and entry["en"].strip(), f"Missing EN for {key}"

    # Every tr('...') key used across all 11 HTML templates must exist in WEB_MESSAGES or BASE_MESSAGES
    tpl_dir = Path(__file__).resolve().parent.parent.parent / "app" / "web" / "templates" / "admin"
    tpl_files = sorted(tpl_dir.glob("*.html"))
    assert len(tpl_files) == 11

    key_pattern = re.compile(r"tr\(\s*['\"]([a-zA-Z0-9_]+)['\"]")
    for tpl in tpl_files:
        text = tpl.read_text(encoding="utf-8")
        # Ensure zero '| safe' XSS vectors in templates
        assert re.search(r"\|\s*safe\b", text) is None, f"Found '| safe' in {tpl.name}"
        for match in key_pattern.finditer(text):
            k = match.group(1)
            assert k in WEB_MESSAGES or k in BASE_MESSAGES, (
                f"Template {tpl.name} uses undefined i18n key: {k}"
            )


def test_category_and_product_full_update_and_clear_nullable_fields(tmp_path: Path) -> None:
    app = _setup_app(tmp_path, "cat_prod_edit.db")
    with TestClient(app) as client:
        csrf = _login(client)

        # Create 2 categories
        r = client.post(
            "/admin/categories/create",
            data={"csrf_token": csrf, "name": "Cat One", "emoji": "📦", "description": "Initial", "sort_order": "1"},
            follow_redirects=True,
        )
        assert r.status_code == 200
        r = client.post(
            "/admin/categories/create",
            data={"csrf_token": csrf, "name": "Cat Two", "emoji": "🎮", "description": "Second", "sort_order": "2"},
            follow_redirects=True,
        )
        assert r.status_code == 200

        # Update Category #1
        r = client.post(
            "/admin/categories/1/update",
            data={
                "csrf_token": csrf,
                "name": "Cat One Edited",
                "emoji": "🔥",
                "description": "Updated desc",
                "sort_order": "9",
                "is_active": "0",
            },
            follow_redirects=True,
        )
        assert r.status_code == 200
        assert "Cat One Edited" in r.text

        async def _check_cat() -> Category | None:
            async with get_session_factory()() as s:
                return await s.get(Category, 1)

        cat = asyncio.run(_check_cat())
        assert cat is not None
        assert cat.name == "Cat One Edited"
        assert cat.emoji == "🔥"
        assert cat.description == "Updated desc"
        assert cat.sort_order == 9
        assert cat.is_active is False

        # Create product under Cat #1
        r = client.post(
            "/admin/products/create",
            data={
                "csrf_token": csrf,
                "category_id": "1",
                "name": "Alpha Key",
                "product_type": "digital_auto",
                "price": "50000",
                "original_price": "80000",
                "min_qty": "1",
                "max_qty": "10",
                "description": "Desc 1",
                "warranty_note": "30 days",
                "input_prompt": "Your email",
                "image_url": "https://example.com/a.png",
            },
            follow_redirects=True,
        )
        assert r.status_code == 200
        assert "Alpha Key" in r.text

        # Full update product moving to Cat #2 and modifying all fields
        r = client.post(
            "/admin/products/1/update",
            data={
                "csrf_token": csrf,
                "category_id": "2",
                "name": "Alpha Key Pro",
                "price": "65000",
                "original_price": "95000",
                "min_qty": "2",
                "max_qty": "25",
                "description": "Updated product description",
                "warranty_note": "90 days warranty",
                "input_prompt": "Provide Steam ID",
                "image_url": "https://example.com/pro.png",
                "sort_order": "5",
                "is_active": "1",
            },
            follow_redirects=True,
        )
        assert r.status_code == 200
        assert "Alpha Key Pro" in r.text
        assert 'id="prodSearch"' in r.text
        assert 'id="prodCatFilter"' in r.text
        assert 'id="prodTypeFilter"' in r.text
        assert 'id="editProductModal"' in r.text
        assert 'id="editCategoryModal"' in r.text

        async def _get_prod() -> Product | None:
            async with get_session_factory()() as s:
                return await s.get(Product, 1)

        prod = asyncio.run(_get_prod())
        assert prod is not None
        assert prod.category_id == 2
        assert prod.name == "Alpha Key Pro"
        assert prod.price == 65000
        assert prod.original_price == 95000
        assert prod.min_qty == 2
        assert prod.max_qty == 25
        assert prod.description == "Updated product description"
        assert prod.warranty_note == "90 days warranty"
        assert prod.input_prompt == "Provide Steam ID"
        assert prod.image_url == "https://example.com/pro.png"
        assert prod.sort_order == 5

        # Clearing nullable fields via empty strings resets them to None
        r = client.post(
            "/admin/products/1/update",
            data={
                "csrf_token": csrf,
                "category_id": "2",
                "name": "Alpha Key Pro",
                "price": "65000",
                "original_price": "",
                "description": "",
                "warranty_note": "",
                "input_prompt": "",
                "image_url": "",
                "min_qty": "1",
                "max_qty": "50",
            },
            follow_redirects=True,
        )
        assert r.status_code == 200
        prod2 = asyncio.run(_get_prod())
        assert prod2 is not None
        assert prod2.original_price is None
        assert prod2.warranty_note is None
        assert prod2.input_prompt is None
        assert prod2.image_url is None


def test_orders_payload_viewer_pagination_and_csv_export_formula_sanitization(
    tmp_path: Path,
) -> None:
    app = _setup_app(tmp_path, "orders_csv.db")
    with TestClient(app) as client:
        _login(client)

        async def _seed_orders() -> list[str]:
            async with get_session_factory()() as s:
                cat = await create_category(s, name="Digital", emoji="⚡")
                p = await create_product(
                    s,
                    category_id=cat.id,
                    name="Key Pack",
                    price=10000,
                    product_type="digital_auto",
                )
                lines = "\n".join(
                    [f"KEY-LINE-{i}-<script>alert({i})</script>" for i in range(1, 15)]
                )
                await bulk_import_stock(s, p.id, lines)

                # Create users with spreadsheet formula injection names (=, +, -, @)
                u_eq, _ = await get_or_create_user(
                    s, tg_id=50001, username="eq_user", full_name="=CMD|' /C calc'!A0"
                )
                u_plus, _ = await get_or_create_user(
                    s, tg_id=50002, username="plus_user", full_name="+1+2"
                )
                u_minus, _ = await get_or_create_user(
                    s, tg_id=50003, username="minus_user", full_name="-2+3"
                )
                u_at, _ = await get_or_create_user(
                    s, tg_id=50004, username="at_user", full_name="@SUM(1+1)"
                )

                for u in (u_eq, u_plus, u_minus, u_at):
                    await adjust_wallet_balance(
                        s, u.id, 500000, "deposit", "Seed", allow_negative=True
                    )

                codes: list[str] = []
                users_cycle = [u_eq, u_plus, u_minus, u_at]
                for i in range(12):
                    u = users_cycle[i % 4]
                    note = f"=HYPERLINK(\"http://evil/{i}\") <script>alert(1)</script>"
                    res = await checkout_items(
                        s, user_id=u.id, items_spec=[(p.id, 1)], customer_note=note
                    )
                    codes.append(res.order.order_code)
                await s.commit()
                return codes

        order_codes = asyncio.run(_seed_orders())
        assert len(order_codes) == 12

        # Pagination: page 1 & page 2 with per_page=5
        r1 = client.get("/admin/orders?page=1&per_page=5")
        assert r1.status_code == 200
        assert "payload-details" in r1.text
        assert "data-copy-target=" in r1.text
        # XSS script tags must be HTML-escaped, never raw!
        assert "<script>alert(" not in r1.text
        assert "&lt;script&gt;alert(" in r1.text
        # Newest order on page 1, oldest order NOT on page 1
        assert order_codes[-1] in r1.text
        assert order_codes[0] not in r1.text

        r2 = client.get("/admin/orders?page=3&per_page=5")
        assert r2.status_code == 200
        assert order_codes[0] in r2.text
        assert order_codes[-1] not in r2.text

        # Out-of-bounds pages clamp safely
        assert client.get("/admin/orders?page=0&per_page=5").status_code == 200
        assert client.get("/admin/orders?page=999&per_page=5").status_code == 200

        # Export orders.csv: UTF-8 BOM + formula injection neutralization
        r_ocsv = client.get("/admin/export/orders.csv")
        assert r_ocsv.status_code == 200
        assert r_ocsv.content.startswith(b"\xef\xbb\xbf")
        assert "text/csv" in r_ocsv.headers["content-type"]
        assert "orders.csv" in r_ocsv.headers["content-disposition"]

        decoded_orders = r_ocsv.content.decode("utf-8-sig")
        parsed_orders = list(csv.DictReader(io.StringIO(decoded_orders)))
        assert len(parsed_orders) == 12
        names_seen = {row["full_name"] for row in parsed_orders}
        assert "'=CMD|' /C calc'!A0" in names_seen
        assert "'+1+2" in names_seen
        assert "'-2+3" in names_seen
        assert "'@SUM(1+1)" in names_seen
        for row in parsed_orders:
            assert row["customer_note"].startswith("'=HYPERLINK(")

        # Export users.csv: UTF-8 BOM + formula injection neutralization
        r_ucsv = client.get("/admin/export/users.csv")
        assert r_ucsv.status_code == 200
        assert r_ucsv.content.startswith(b"\xef\xbb\xbf")
        assert "users.csv" in r_ucsv.headers["content-disposition"]

        decoded_users = r_ucsv.content.decode("utf-8-sig")
        parsed_users = list(csv.DictReader(io.StringIO(decoded_users)))
        assert len(parsed_users) == 4
        user_names = {row["full_name"] for row in parsed_users}
        assert "'=CMD|' /C calc'!A0" in user_names
        assert "'+1+2" in user_names
        assert "'-2+3" in user_names
        assert "'@SUM(1+1)" in user_names


def test_pagination_across_deposits_users_and_stock(tmp_path: Path) -> None:
    app = _setup_app(tmp_path, "pagination_all.db")
    with TestClient(app) as client:
        _login(client)

        async def _seed_bulk() -> tuple[list[str], list[str]]:
            async with get_session_factory()() as s:
                cat = await create_category(s, name="BulkCat")
                p = await create_product(s, category_id=cat.id, name="BulkKey", price=10000)
                await bulk_import_stock(
                    s, p.id, "\n".join(f"BULK-ITEM-{i:02d}" for i in range(1, 14))
                )
                dep_codes: list[str] = []
                user_names: list[str] = []
                for i in range(1, 13):
                    uname = f"PagedUser{i:02d}"
                    u, _ = await get_or_create_user(
                        s, tg_id=60000 + i, username=f"pu{i}", full_name=uname
                    )
                    user_names.append(uname)
                    d = await create_deposit(s, user_id=u.id, amount=20000 + i * 1000)
                    dep_codes.append(d.deposit_code)
                await s.commit()
                return dep_codes, user_names

        dep_codes, user_names = asyncio.run(_seed_bulk())

        # Deposits pagination
        rd1 = client.get("/admin/deposits?page=1&per_page=5")
        rd3 = client.get("/admin/deposits?page=3&per_page=5")
        assert rd1.status_code == 200 and rd3.status_code == 200
        assert dep_codes[-1] in rd1.text and dep_codes[0] not in rd1.text
        assert dep_codes[0] in rd3.text and dep_codes[-1] not in rd3.text

        # Users pagination
        ru1 = client.get("/admin/users?page=1&per_page=5")
        ru3 = client.get("/admin/users?page=3&per_page=5")
        assert ru1.status_code == 200 and ru3.status_code == 200
        assert "page=2" in ru1.text
        # Page 1 and page 3 should contain distinct user subsets
        p1_users = [n for n in user_names if n in ru1.text]
        p3_users = [n for n in user_names if n in ru3.text]
        assert len(p1_users) == 5
        assert len(p3_users) == 2
        assert set(p1_users).isdisjoint(set(p3_users))

        # Stock pagination
        rs1 = client.get("/admin/stock?page=1&per_page=5")
        rs3 = client.get("/admin/stock?page=3&per_page=5")
        assert rs1.status_code == 200 and rs3.status_code == 200
        assert "BULK-ITEM-13" in rs1.text and "BULK-ITEM-01" not in rs1.text
        assert "BULK-ITEM-01" in rs3.text and "BULK-ITEM-13" not in rs3.text

        # Regression: empty/invalid product_id in GET filter form must NOT return 422
        assert client.get("/admin/stock?product_id=&status=sold").status_code == 200
        rs_avail_empty = client.get("/admin/stock?product_id=&status=available")
        assert rs_avail_empty.status_code == 200
        assert "BULK-ITEM-13" in rs_avail_empty.text
        assert client.get("/admin/stock?product_id=&status=all").status_code == 200
        assert client.get("/admin/stock?product_id=invalid&status=available").status_code == 200
        assert client.get("/admin/stock?product_id=1&status=available").status_code == 200


def test_deposits_receipt_badge_custom_reject_and_points_ledger(tmp_path: Path) -> None:
    app = _setup_app(tmp_path, "deposits_points.db")
    with TestClient(app) as client:
        csrf = _login(client)

        async def _seed_dep_and_user() -> tuple[int, int, int]:
            async with get_session_factory()() as s:
                u, _ = await get_or_create_user(
                    s, tg_id=71001, username="depuser", full_name="Deposit Tester"
                )
                d1 = await create_deposit(s, user_id=u.id, amount=100000)
                await attach_receipt_to_deposit(s, d1.id, "AgACAgUAAxk_TEST_FILE_ID", "Paid via MB")
                d2 = await create_deposit(s, user_id=u.id, amount=50000)
                await s.commit()
                return u.id, d1.id, d2.id

        uid, d1_id, d2_id = asyncio.run(_seed_dep_and_user())

        # Adjust points via Web Admin POST route
        r = client.post(
            f"/admin/users/{uid}/points",
            data={"csrf_token": csrf, "delta": "75", "reason": "VIP Bonus Points"},
            follow_redirects=True,
        )
        assert r.status_code == 200

        # Invalid actual_amount on approve must fail cleanly without approving d2
        r_bad = client.post(
            f"/admin/deposits/{d2_id}/approve",
            data={"csrf_token": csrf, "actual_amount": "-500"},
            follow_redirects=True,
        )
        assert r_bad.status_code == 200
        assert "alert-err" in r_bad.text

        # Approve d1 with custom actual_amount
        r_ok = client.post(
            f"/admin/deposits/{d1_id}/approve",
            data={"csrf_token": csrf, "actual_amount": "125000"},
            follow_redirects=True,
        )
        assert r_ok.status_code == 200
        assert "alert-ok" in r_ok.text

        # Reject d2 with custom reason
        r_rej = client.post(
            f"/admin/deposits/{d2_id}/reject",
            data={"csrf_token": csrf, "reason": "Transfer screenshot blurry"},
            follow_redirects=True,
        )
        assert r_rej.status_code == 200

        async def _verify_deps() -> tuple[Deposit | None, Deposit | None]:
            async with get_session_factory()() as s:
                return await s.get(Deposit, d1_id), await s.get(Deposit, d2_id)

        dep1, dep2 = asyncio.run(_verify_deps())
        assert dep1 is not None and dep1.status == "approved" and dep1.actual_amount == 125000
        assert dep2 is not None and dep2.status == "rejected" and dep2.note == "Transfer screenshot blurry"

        # Deposits page renders receipt badge, wallet ledger, AND points ledger!
        r_page = client.get("/admin/deposits")
        assert r_page.status_code == 200
        assert "AgACAgUAAxk_TEST_FILE_ID" in r_page.text
        assert 'data-tab-panel="wallet"' in r_page.text
        assert 'data-tab-panel="points"' in r_page.text
        assert "VIP Bonus Points" in r_page.text
        assert "+75" in r_page.text


def test_user_detail_json_api_and_ssr_page(tmp_path: Path) -> None:
    app = _setup_app(tmp_path, "user_detail.db")
    with TestClient(app) as client:
        _login(client)

        async def _seed_rich_user() -> tuple[int, str]:
            async with get_session_factory()() as s:
                ref_u, _ = await get_or_create_user(
                    s, tg_id=81001, username="leader", full_name="Leader User"
                )
                await get_or_create_user(
                    s, tg_id=81002, username="f1a", full_name="Friend A", referrer_tg_id=81001
                )
                await get_or_create_user(
                    s, tg_id=81003, username="f1b", full_name="Friend B", referrer_tg_id=81001
                )
                await adjust_wallet_balance(
                    s, ref_u.id, 300000, "deposit", "Seed top-up", allow_negative=True, track_deposit=True
                )
                await adjust_user_points(
                    s, ref_u.id, 40, "ref_signup", "Referral bonus", allow_negative=True
                )
                cat = await create_category(s, name="Services")
                prod = await create_product(
                    s, category_id=cat.id, name="Boost Pack", price=45000, product_type="manual_service"
                )
                checkout = await checkout_items(
                    s, user_id=ref_u.id, items_spec=[(prod.id, 1)], customer_note="Target link"
                )
                await s.commit()
                return ref_u.id, checkout.order.order_code

        uid, ocode = asyncio.run(_seed_rich_user())

        # JSON detail API
        r_api = client.get(f"/admin/api/users/{uid}")
        assert r_api.status_code == 200
        data = r_api.json()
        assert data["user"]["id"] == uid
        assert data["user"]["username"] == "leader"
        assert data["user"]["points"] == 40
        assert data["referral_count"] == 2
        assert data["orders_count"] == 1
        assert len(data["recent_orders"]) == 1
        assert data["recent_orders"][0]["order_code"] == ocode
        assert len(data["wallet_transactions"]) >= 2
        assert len(data["point_transactions"]) == 1
        assert data["point_transactions"][0]["points"] == 40

        # Missing user returns 404
        assert client.get("/admin/api/users/999999").status_code == 404
        assert client.get("/admin/users/999999").status_code == 404

        # SSR user detail page
        r_ssr = client.get(f"/admin/users/{uid}")
        assert r_ssr.status_code == 200
        assert "Leader User" in r_ssr.text
        assert ocode in r_ssr.text
        assert "Referral bonus" in r_ssr.text


def test_settings_operational_health_and_test_notify(tmp_path: Path) -> None:
    app = _setup_app(tmp_path, "settings_health.db")
    with TestClient(app) as client:
        csrf = _login(client)

        # Bot offline / skipped state
        r_set = client.get("/admin/settings")
        assert r_set.status_code == 200
        assert "SQLite" in r_set.text
        assert "POLLING" in r_set.text
        assert "/admin/settings/test-notify" in r_set.text

        # Test ping when bot is None returns error flash
        r_off = client.post(
            "/admin/settings/test-notify",
            data={"csrf_token": csrf},
            follow_redirects=True,
        )
        assert r_off.status_code == 200
        assert "alert-err" in r_off.text

        # Attach dummy live bot and verify test notification ping dispatches
        sent_messages: list[dict[str, Any]] = []

        class _DummyBot:
            async def send_message(self, chat_id: int, text: str, reply_markup=None) -> None:
                sent_messages.append({"chat_id": chat_id, "text": text})

        app.state.bot = _DummyBot()
        try:
            r_on = client.post(
                "/admin/settings/test-notify",
                data={"csrf_token": csrf},
                follow_redirects=True,
            )
            assert r_on.status_code == 200
            assert "alert-ok" in r_on.text
            assert len(sent_messages) == 1
            assert sent_messages[0]["chat_id"] == 999001
            assert "TEST NOTIFICATION PING" in sent_messages[0]["text"]
        finally:
            app.state.bot = None


def test_bilingual_vi_and_en_rendering_across_all_pages(tmp_path: Path) -> None:
    app = _setup_app(tmp_path, "bilingual_all.db")
    with TestClient(app) as client:
        # Login page in EN and VI
        client.get("/admin/lang/en", headers={"referer": "http://testserver/admin/login"})
        r_login_en = client.get("/admin/login")
        assert r_login_en.status_code == 200
        assert "Sign In" in r_login_en.text
        assert "Username" in r_login_en.text

        client.get("/admin/lang/vi", headers={"referer": "http://testserver/admin/login"})
        r_login_vi = client.get("/admin/login")
        assert r_login_vi.status_code == 200
        assert "Đăng nhập" in r_login_vi.text

        _login(client)

        # Seed at least 1 ticket, user, category, product so every template renders non-empty branches
        async def _seed_sample() -> int:
            async with get_session_factory()() as s:
                u, _ = await get_or_create_user(s, tg_id=91001, username="biuser", full_name="Bi User")
                cat = await create_category(s, name="BiCat")
                await create_product(s, category_id=cat.id, name="BiProd", price=25000)
                await create_ticket(s, user_id=u.id, subject="Help me", message="Issue detail")
                await s.commit()
                return u.id

        uid = asyncio.run(_seed_sample())

        en_checks = {
            "/admin": "Store Overview",
            "/admin/products": "Products &amp; Categories",
            "/admin/stock": "Digital Inventory",
            "/admin/orders": "Order Management",
            "/admin/deposits": "VietQR Top-ups &amp; Audit Ledgers",
            "/admin/users": "Customer Management",
            f"/admin/users/{uid}": "Customer Detail Profile",
            "/admin/coupons": "Discount Coupons",
            "/admin/tickets": "Support &amp; Warranty Tickets",
            "/admin/settings": "System Status &amp; Operational Health",
        }
        client.get("/admin/lang/en")
        for path, expected in en_checks.items():
            r = client.get(path)
            assert r.status_code == 200, f"EN {path} failed"
            assert expected in r.text, f"EN {path} missing {expected!r}"

        vi_checks = {
            "/admin": "Tổng quan cửa hàng",
            "/admin/products": "Sản phẩm &amp; Danh mục",
            "/admin/stock": "Kho hàng số",
            "/admin/orders": "Quản lý Đơn hàng",
            "/admin/deposits": "Nạp tiền VietQR &amp; Sổ cái Kiểm toán",
            "/admin/users": "Quản lý Khách hàng",
            f"/admin/users/{uid}": "Hồ sơ chi tiết khách hàng",
            "/admin/coupons": "Mã giảm giá (Coupons)",
            "/admin/tickets": "Ticket Hỗ trợ &amp; Bảo hành",
            "/admin/settings": "Trạng thái Hệ thống &amp; Kết nối Bot",
        }
        client.get("/admin/lang/vi")
        for path, expected in vi_checks.items():
            r = client.get(path)
            assert r.status_code == 200, f"VI {path} failed"
            assert expected in r.text, f"VI {path} missing {expected!r}"


def test_auth_and_csrf_protection_on_all_new_endpoints(tmp_path: Path) -> None:
    app = _setup_app(tmp_path, "auth_csrf.db")
    with TestClient(app) as client:
        # 1. Unauthenticated JSON APIs must return 401
        assert client.get("/admin/api/stats").status_code == 401
        assert client.get("/admin/api/users/1").status_code == 401

        # 2. Unauthenticated CSV exports and user detail page must redirect to /admin/login
        for path in ("/admin/export/orders.csv", "/admin/export/users.csv", "/admin/users/1"):
            r = client.get(path, follow_redirects=False)
            assert r.status_code == 302, f"Expected 302 for unauth {path}"
            assert r.headers["location"] == "/admin/login"

        # 3. Unauthenticated POSTs must redirect to /admin/login
        for path, payload in (
            ("/admin/categories/1/update", {"csrf_token": "x", "name": "Hacked"}),
            ("/admin/products/1/update", {"csrf_token": "x", "name": "Hacked", "price": "1"}),
            ("/admin/settings/test-notify", {"csrf_token": "x"}),
        ):
            r = client.post(path, data=payload, follow_redirects=False)
            assert r.status_code == 302, f"Expected 302 for unauth POST {path}"
            assert r.headers["location"] == "/admin/login"

        # 4. Authenticated POSTs with invalid CSRF must return 403
        _login(client)
        for path, payload in (
            ("/admin/categories/1/update", {"csrf_token": "bad", "name": "X"}),
            ("/admin/products/1/update", {"csrf_token": "bad", "name": "X", "price": "100"}),
            ("/admin/settings/test-notify", {"csrf_token": "bad"}),
            ("/admin/users/1/points", {"csrf_token": "bad", "delta": "10"}),
            ("/admin/deposits/1/reject", {"csrf_token": "bad", "reason": "Nope"}),
        ):
            r = client.post(path, data=payload, follow_redirects=False)
            assert r.status_code == 403, f"Expected 403 for bad CSRF on {path}"
