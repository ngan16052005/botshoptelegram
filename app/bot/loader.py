from __future__ import annotations

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from app.bot.error_handler import register_error_handler
from app.bot.middlewares import DbAndAccessMiddleware, RateLimitMiddleware
from app.config import get_settings


def create_bot(token: str | None = None) -> Bot:
    bot_token = token or get_settings().bot_token
    return Bot(
        token=bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


def create_dispatcher() -> Dispatcher:
    from app.bot.handlers import register_all_routers

    dp = Dispatcher(storage=MemoryStorage())
    dp.message.middleware(RateLimitMiddleware())
    dp.callback_query.middleware(RateLimitMiddleware())
    dp.message.middleware(DbAndAccessMiddleware())
    dp.callback_query.middleware(DbAndAccessMiddleware())

    register_error_handler(dp)
    register_all_routers(dp)
    return dp
