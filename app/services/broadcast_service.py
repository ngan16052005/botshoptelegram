from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User

logger = logging.getLogger(__name__)


@dataclass
class BroadcastReport:
    total: int
    sent: int
    blocked: int
    failed: int


async def send_broadcast(
    bot: Bot,
    session: AsyncSession,
    *,
    text: str,
    photo_file_id: str | None = None,
    delay_seconds: float = 0.05,
) -> BroadcastReport:
    tg_ids = list(
        (
            await session.execute(
                select(User.tg_id).where(User.is_banned.is_(False)).order_by(User.id)
            )
        ).scalars().all()
    )

    sent = 0
    blocked = 0
    failed = 0

    for tg_id in tg_ids:
        try:
            if photo_file_id:
                await bot.send_photo(chat_id=tg_id, photo=photo_file_id, caption=text)
            else:
                await bot.send_message(chat_id=tg_id, text=text)
            sent += 1
        except TelegramRetryAfter as exc:
            await asyncio.sleep(float(exc.retry_after) + 0.5)
            try:
                if photo_file_id:
                    await bot.send_photo(chat_id=tg_id, photo=photo_file_id, caption=text)
                else:
                    await bot.send_message(chat_id=tg_id, text=text)
                sent += 1
            except Exception:
                failed += 1
        except TelegramForbiddenError:
            blocked += 1
        except TelegramBadRequest:
            failed += 1
        except Exception as exc:
            logger.warning("Broadcast error for tg_id=%s: %s", tg_id, exc)
            failed += 1

        if delay_seconds > 0:
            await asyncio.sleep(delay_seconds)

    return BroadcastReport(total=len(tg_ids), sent=sent, blocked=blocked, failed=failed)
