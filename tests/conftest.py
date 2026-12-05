from __future__ import annotations

import os
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

# Ensure test-safe env before settings cache is read
os.environ["SKIP_BOT_START"] = "1"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["ADMIN_WEB_USER"] = "admin"
os.environ["ADMIN_WEB_PASSWORD"] = "TestAdminPass123!"
os.environ["WEB_SECRET_KEY"] = "test-secret-key-0123456789abcdef0123456789abcdef"
os.environ["SEPAY_API_KEY"] = "sepay_test_key_999"
os.environ["PAYOS_CHECKSUM_KEY"] = "payos_checksum_secret_xyz"
os.environ["CASSO_SECURE_TOKEN"] = "casso_secret_token_abc"
os.environ["ADMIN_IDS"] = "999001"
os.environ["REFERRAL_PERCENT"] = "10"

from app.config import get_settings
from app.database import Base, configure_database, dispose_db


@pytest_asyncio.fixture()
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    get_settings.cache_clear()
    engine, factory = configure_database("sqlite+aiosqlite:///:memory:")
    import app.models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with factory() as session:
        yield session

    await dispose_db()
