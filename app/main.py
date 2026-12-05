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
from app.web.routes_admin import router as admin_router
from app.web.routes_webhook import router as webhook_router

cfg = get_settings()
logging.basicConfig(
    level=getattr(logging, cfg.log_level.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger("botbanhang")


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
    polling_task: asyncio.Task | None = None

    skip_bot = os.environ.get("SKIP_BOT_START", "0") == "1"
    if not skip_bot and _has_real_bot_token(settings.bot_token):
        bot = create_bot(settings.bot_token)
        dp = create_dispatcher()
        app.state.bot = bot
        app.state.dp = dp

        try:
            await bot.set_my_commands(
                [
                    BotCommand(command="start", description="Open Shop & Main Menu / Mở cửa hàng"),
                    BotCommand(command="lang", description="Switch Language (VN / EN)"),
                    BotCommand(command="help", description="Help & Guide / Hướng dẫn"),
                    BotCommand(command="admin", description="Admin Panel / Quản trị"),
                    BotCommand(command="backup", description="Backup Database (Admin)"),
                    BotCommand(command="cancel", description="Cancel action / Hủy thao tác"),
                ]
            )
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

    try:
        yield
    finally:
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
