from __future__ import annotations

import asyncio
import contextlib
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from aiogram.types import BotCommand
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.bot.loader import create_bot, create_dispatcher
from app.config import get_settings
from app.database import dispose_db, init_db
from app.services.ops_scheduler import start_ops_scheduler_loop
from app.web.routes_admin import router as admin_router
from app.web.routes_miniapp import router as miniapp_router
from app.web.routes_webhook import router as webhook_router

cfg = get_settings()
logging.basicConfig(
    level=getattr(logging, cfg.log_level.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger("botbanhang")

BOT_COMMANDS: list[BotCommand] = [
    BotCommand(command="start", description="Open Shop & Main Menu / Mở cửa hàng"),
    BotCommand(command="profile", description="VIP Profile & Membership / Hồ sơ VIP"),
    BotCommand(command="checkin", description="Daily Check-in (+pts) / Điểm danh ngày"),
    BotCommand(command="redeem", description="Redeem Gift Code / Nhập mã quà tặng"),
    BotCommand(command="lang", description="Switch Language (VN / EN)"),
    BotCommand(command="help", description="Help & Guide / Hướng dẫn"),
    BotCommand(command="admin", description="Admin Panel / Quản trị"),
    BotCommand(command="backup", description="Backup Database (Admin)"),
    BotCommand(command="cancel", description="Cancel action / Hủy thao tác"),
]


def _has_real_bot_token(token: str) -> bool:
    clean = token.strip()
    if not clean or "REPLACE_WITH" in clean or ":" not in clean:
        return False
    return True


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    await init_db()
    logger.info("Database initialized (%s)", "SQLite" if settings.is_sqlite else "PostgreSQL")

    app.state.bot = None
    app.state.dp = None
    app.state.ops_task = None
    polling_task: asyncio.Task | None = None
    ops_task: asyncio.Task | None = None

    skip_bot = os.environ.get("SKIP_BOT_START", "0") == "1"
    if not skip_bot and _has_real_bot_token(settings.bot_token):
        bot = create_bot(settings.bot_token)
        dp = create_dispatcher()
        app.state.bot = bot
        app.state.dp = dp

        try:
            await bot.set_my_commands(BOT_COMMANDS)
        except Exception as exc:
            logger.warning("Could not set bot commands: %s", exc)

        if settings.bot_mode == "webhook":
            webhook_url = f"{settings.normalized_base_url}/webhooks/telegram"
            await bot.set_webhook(
                url=webhook_url,
                secret_token=settings.telegram_webhook_secret,
                drop_pending_updates=True,
            )
            logger.info("Telegram Bot running in WEBHOOK mode -> %s", webhook_url)
        else:
            await bot.delete_webhook(drop_pending_updates=True)
            polling_task = asyncio.create_task(
                dp.start_polling(bot, handle_signals=False),
                name="aiogram-polling",
            )
            logger.info("Telegram Bot running in POLLING mode")
    else:
        logger.warning(
            "Telegram Bot startup skipped (BOT_TOKEN not configured or SKIP_BOT_START=1). "
            "Web Admin Dashboard & Payment Webhooks remain active."
        )

    skip_ops = os.environ.get("SKIP_OPS_SCHEDULER", "0") == "1"
    if not skip_bot and not skip_ops:
        ops_task = start_ops_scheduler_loop(bot=app.state.bot, interval_seconds=300)
        app.state.ops_task = ops_task
        logger.info("Automated ops scheduler started (interval=300s)")

    try:
        yield
    finally:
        if ops_task is not None:
            ops_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await ops_task
        if polling_task is not None:
            polling_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await polling_task
        if app.state.bot is not None:
            with contextlib.suppress(Exception):
                await app.state.bot.session.close()
        await dispose_db()
        logger.info("Shutdown complete.")


def create_app() -> FastAPI:
    app = FastAPI(
        title="Telegram Sales Bot & Admin Dashboard",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    static_dir = Path(__file__).resolve().parent / "web" / "static"
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
    app.include_router(webhook_router)
    app.include_router(admin_router)
    app.include_router(miniapp_router)
    return app


app = create_app()


if __name__ == "__main__":
    s = get_settings()
    uvicorn.run(
        "app.main:app",
        host=s.app_host,
        port=s.app_port,
        reload=False,
        proxy_headers=True,
        forwarded_allow_ips="*",
    )
