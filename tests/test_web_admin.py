from __future__ import annotations

import re

from fastapi.testclient import TestClient

from app.config import get_settings
from app.database import configure_database, get_session_factory
from app.main import create_app
from app.services.payment_service import compute_payos_signature, create_deposit
from app.services.user_service import get_or_create_user


def _extract_csrf(html_text: str) -> str:
    m = re.search(r'name="csrf_token"\s+value="([^"]+)"', html_text)
    assert m is not None, "CSRF token not found in rendered admin page"
    return m.group(1)


def test_web_health_admin_auth_crud_and_webhooks(tmp_path) -> None:
    db_file = tmp_path / "test_web.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"

    import os
    os.environ["DATABASE_URL"] = db_url
    os.environ["SKIP_BOT_START"] = "1"
    get_settings.cache_clear()
    configure_database(db_url)

    app = create_app()
    with TestClient(app) as client:
        # 1. Health check
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        # 2. Unauthenticated /admin redirects to login
        r = client.get("/admin", follow_redirects=False)
        assert r.status_code == 302
        assert r.headers["location"] == "/admin/login"

        # 3. Wrong password rejected
        r = client.post(
            "/admin/login",
            data={"username": "admin", "password": "wrong"},
            follow_redirects=False,
        )
        assert r.status_code == 303
        assert "/admin/login?error=" in r.headers["location"]

        # 4. Valid login sets cookie and loads dashboard
        r = client.post(
            "/admin/login",
            data={"username": "admin", "password": "TestAdminPass123!"},
            follow_redirects=True,
        )
        assert r.status_code == 200
        assert "Tổng quan cửa hàng" in r.text
        csrf = _extract_csrf(r.text)

        # 5. Create Category & Product via Web Admin + import stock
        r = client.post(
            "/admin/categories/create",
            data={"csrf_token": csrf, "name": "Test Cat", "emoji": "🔥", "description": "Demo", "sort_order": "1"},
            follow_redirects=True,
        )
        assert r.status_code == 200
        assert "Test Cat" in r.text

        r = client.post(
            "/admin/products/create",
            data={
                "csrf_token": csrf,
                "category_id": "1",
                "name": "VPN 1 Year",
                "product_type": "digital_auto",
                "price": "99000",
                "description": "Fast VPN",
            },
            follow_redirects=True,
        )
        assert r.status_code == 200
        assert "VPN 1 Year" in r.text

        r = client.post(
            "/admin/stock/import",
            data={"csrf_token": csrf, "product_id": "1", "raw_lines": "vpn1:pass1\nvpn2:pass2"},
            follow_redirects=True,
        )
        assert r.status_code == 200
        assert "vpn1:pass1" in r.text

        # 6. Missing CSRF must return 403
        r = client.post(
            "/admin/coupons/create",
            data={"csrf_token": "invalid", "code": "BAD", "discount_type": "fixed", "discount_value": "5000"},
        )
        assert r.status_code == 403

        # 7. Stats JSON API works for logged-in admin
        r = client.get("/admin/api/stats")
        assert r.status_code == 200
        assert r.json()["total_products"] == 1

        # 8. Test SePay & PayOS HTTP webhooks end-to-end
        import asyncio

        async def _prep_deposit() -> str:
            async with get_session_factory()() as s:
                u, _ = await get_or_create_user(s, tg_id=777001, username="webbuyer", full_name="Web Buyer")
                d = await create_deposit(s, user_id=u.id, amount=100000)
                await s.commit()
                return d.deposit_code

        dep_code = asyncio.run(_prep_deposit())

        # Unauthorized SePay rejected
        r = client.post("/webhooks/sepay", json={"id": 1, "transferType": "in", "transferAmount": 100000, "content": dep_code})
        assert r.status_code == 401

        # Authorized SePay approves deposit
        r = client.post(
            "/webhooks/sepay",
            headers={"Authorization": "Apikey sepay_test_key_999"},
            json={"id": 5001, "transferType": "in", "transferAmount": 100000, "content": f"CK {dep_code}"},
        )
        assert r.status_code == 200
        assert r.json()["matched"] == 1

        # PayOS signed personal topup webhook (NAPU1)
        payos_data = {
            "orderCode": 8888,
            "amount": 50000,
            "description": "NAPU1 TOPUP",
            "reference": "PAYOS_REF_8888",
        }
        sig = compute_payos_signature(payos_data, "payos_checksum_secret_xyz")
        r = client.post(
            "/webhooks/payos",
            json={"code": "00", "data": payos_data, "signature": sig},
        )
        assert r.status_code == 200
        assert r.json()["matched"] == 1

        # All other admin pages render 200 cleanly
        for path in ("/admin/orders", "/admin/deposits", "/admin/users", "/admin/coupons", "/admin/tickets", "/admin/settings"):
            res_page = client.get(path)
            assert res_page.status_code == 200, f"Page {path} failed with {res_page.status_code}"
