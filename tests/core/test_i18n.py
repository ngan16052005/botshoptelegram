from __future__ import annotations

import os
import sqlite3

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards import BTNS_SHOP, main_reply_keyboard
from app.bot.utils import fmt_vnd, product_type_label, status_badge
from app.config import get_settings
from app.database import configure_database, dispose_db, init_db
from app.i18n import normalize_lang, t
from app.main import create_app
from app.services.user_service import get_or_create_user, set_user_language


@pytest.mark.asyncio
async def test_user_language_autodetect_and_switch(db_session: AsyncSession) -> None:
    u_en, created = await get_or_create_user(
        db_session, tg_id=88001, username="john", full_name="John Doe", language_code="en-US"
    )
    assert created is True
    assert u_en.language == "en"

    u_vi, _ = await get_or_create_user(
        db_session, tg_id=88002, username="minh", full_name="Minh", language_code="vi"
    )
    assert u_vi.language == "vi"

    updated = await set_user_language(db_session, u_vi.id, "en")
    assert updated.language == "en"
    assert normalize_lang("en-GB") == "en"
    assert normalize_lang("fr") == "vi"

    # Keyboards & formatting
    kb_en = main_reply_keyboard(is_admin=True, lang="en")
    flat_en = [btn.text for row in kb_en.keyboard for btn in row]
    assert "🛍️ Shop" in flat_en
    assert "🛍️ Shop" in BTNS_SHOP
    assert "🌐 Language / VI" in flat_en
    assert "⚙️ Admin Panel" in flat_en
    assert status_badge("completed", "en") == "✅ Completed"
    assert product_type_label("digital_auto", "en") == "⚡ Instant Auto-Delivery"
    assert fmt_vnd(50000, "en") == "50,000 VND"
    assert "ORDER CONFIRMATION" in t(
        "confirm_order_card",
        "en",
        name="Key",
        ptype="Auto",
        qty=1,
        price="10,000 VND",
        subtotal="10,000 VND",
        coupon_line="",
        total="10,000 VND",
        balance="50,000 VND",
        balance_status="OK",
    )


@pytest.mark.asyncio
async def test_zero_downtime_sqlite_migration_adds_language_column(tmp_path) -> None:
    db_file = tmp_path / "legacy_shop.db"
    # Simulate existing VPS database created before `language` column existed
    conn = sqlite3.connect(str(db_file))
    conn.execute(
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tg_id BIGINT NOT NULL UNIQUE,
            username VARCHAR(64),
            full_name VARCHAR(160) NOT NULL DEFAULT '',
            balance BIGINT NOT NULL DEFAULT 0,
            total_deposited BIGINT NOT NULL DEFAULT 0,
            total_spent BIGINT NOT NULL DEFAULT 0,
            total_commission BIGINT NOT NULL DEFAULT 0,
            referrer_id INTEGER,
            is_banned BOOLEAN NOT NULL DEFAULT 0,
            ban_reason VARCHAR(255),
            created_at DATETIME NOT NULL,
            last_active_at DATETIME NOT NULL
        )
        """
    )
    conn.execute(
        "INSERT INTO users (tg_id, full_name, balance, created_at, last_active_at) "
        "VALUES (6379589065, 'Legacy Admin', 50000, '2026-12-05 00:00:00', '2026-12-05 00:00:00')"
    )
    conn.commit()
    conn.close()

    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    configure_database(db_url)
    await init_db()
    await dispose_db()

    # Verify language & points columns were added without losing existing row
    conn2 = sqlite3.connect(str(db_file))
    row = conn2.execute(
        "SELECT full_name, balance, language, points, total_points_earned FROM users WHERE tg_id = 6379589065"
    ).fetchone()
    tables = {r[0] for r in conn2.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    conn2.close()
    assert row == ("Legacy Admin", 50000, "vi", 0, 0)
    assert "point_transactions" in tables


def test_web_admin_language_switcher(tmp_path) -> None:
    db_file = tmp_path / "web_i18n.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    os.environ["DATABASE_URL"] = db_url
    os.environ["SKIP_BOT_START"] = "1"
    get_settings.cache_clear()
    configure_database(db_url)

    app = create_app()
    with TestClient(app) as client:
        # Switch login page to English
        r = client.get("/admin/lang/en", headers={"referer": "http://testserver/admin/login"}, follow_redirects=True)
        assert r.status_code == 200
        assert "Sign In" in r.text

        # Login & verify English dashboard
        r = client.post(
            "/admin/login",
            data={"username": "admin", "password": "TestAdminPass123!"},
            follow_redirects=True,
        )
        assert r.status_code == 200
        assert "Store Overview" in r.text
        assert "Sign Out" in r.text

        # Switch back to Vietnamese
        r = client.get("/admin/lang/vi", headers={"referer": "http://testserver/admin"}, follow_redirects=True)
        assert r.status_code == 200
        assert "Tổng quan cửa hàng" in r.text
