from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware, Bot
from aiogram.types import CallbackQuery, Message, TelegramObject

from app.bot.keyboards import force_sub_keyboard
from app.bot.utils import is_admin_tg
from app.database import get_session_factory
from app.services.settings_service import get_all_settings
from app.services.user_service import get_or_create_user

logger = logging.getLogger(__name__)


class RateLimitMiddleware(BaseMiddleware):
    """Lightweight sliding-window anti-spam throttle."""

    def __init__(self, max_events: int = 20, window_seconds: float = 10.0) -> None:
        self.max_events = max_events
        self.window_seconds = window_seconds
        self._hits: dict[int, deque[float]] = defaultdict(deque)

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user = getattr(event, "from_user", None)
        if tg_user is None or is_admin_tg(tg_user.id):
            return await handler(event, data)

        now = time.monotonic()
        q = self._hits[tg_user.id]
        cutoff = now - self.window_seconds
        while q and q[0] < cutoff:
            q.popleft()

        if len(q) >= self.max_events:
            if isinstance(event, CallbackQuery):
                await event.answer("⏳ Bạn thao tác quá nhanh, chờ vài giây nhé!", show_alert=False)
            elif isinstance(event, Message):
                await event.answer("⏳ Bạn thao tác quá nhanh, vui lòng chậm lại vài giây.")
            return None

        q.append(now)
        return await handler(event, data)


class DbAndAccessMiddleware(BaseMiddleware):
    """Injects AsyncSession, synced DB User, dynamic settings, and enforces ban/maintenance/force-sub."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        factory = get_session_factory()
        async with factory() as session:
            data["session"] = session
            tg_user = getattr(event, "from_user", None)
            settings_map = await get_all_settings(session)
            data["shop_settings"] = settings_map

            if tg_user is not None:
                ref_tg_id: int | None = None
                if isinstance(event, Message) and event.text and event.text.startswith("/start"):
                    parts = event.text.split(maxsplit=1)
                    if len(parts) == 2 and parts[1].startswith("ref_"):
                        raw_ref = parts[1][4:].strip()
                        if raw_ref.isdigit():
                            ref_tg_id = int(raw_ref)

                db_user, _ = await get_or_create_user(
                    session,
                    tg_id=tg_user.id,
                    username=tg_user.username,
                    full_name=tg_user.full_name or "",
                    referrer_tg_id=ref_tg_id,
                )
                await session.commit()
                data["db_user"] = db_user

                admin_flag = is_admin_tg(tg_user.id)
                data["is_admin"] = admin_flag

                if not admin_flag:
                    # 1. Ban enforcement
                    if db_user.is_banned:
                        reason = db_user.ban_reason or "Vi phạm quy định cửa hàng"
                        msg_text = f"🚫 Tài khoản của bạn đã bị khóa.\nLý do: {reason}"
                        if isinstance(event, CallbackQuery):
                            await event.answer(msg_text, show_alert=True)
                        elif isinstance(event, Message):
                            await event.answer(msg_text)
                        return None

                    # 2. Maintenance mode
                    if settings_map.get("maintenance_mode", "0") == "1":
                        maint_text = (
                            "🔧 <b>Hệ thống đang bảo trì nâng cấp.</b>\n"
                            "Vui lòng quay lại sau ít phút!"
                        )
                        if isinstance(event, CallbackQuery):
                            await event.answer("Hệ thống đang bảo trì!", show_alert=True)
                        elif isinstance(event, Message):
                            await event.answer(maint_text)
                        return None

                    # 3. Optional Force-Subscribe channel check
                    channel = (settings_map.get("force_sub_channel") or "").strip()
                    skip_sub = isinstance(event, CallbackQuery) and event.data == "check_sub"
                    if channel and not skip_sub:
                        bot: Bot | None = data.get("bot")
                        if bot is not None and not await self._check_channel_membership(
                            bot, channel, tg_user.id
                        ):
                            prompt = (
                                "📢 <b>Vui lòng tham gia kênh thông báo của Shop để tiếp tục mua hàng!</b>\n"
                                "Tham gia xong bấm nút bên dưới để xác nhận."
                            )
                            kb = force_sub_keyboard(channel)
                            if isinstance(event, CallbackQuery):
                                await event.answer("Bạn chưa tham gia kênh thông báo!", show_alert=True)
                                if event.message:
                                    await event.message.answer(prompt, reply_markup=kb)
                            elif isinstance(event, Message):
                                await event.answer(prompt, reply_markup=kb)
                            return None

            try:
                result = await handler(event, data)
                await session.commit()
                return result
            except Exception:
                await session.rollback()
                raise

    @staticmethod
    async def _check_channel_membership(bot: Bot, channel: str, user_id: int) -> bool:
        chat_id: int | str = channel
        if channel.lstrip("-").isdigit():
            chat_id = int(channel)
        elif not channel.startswith("@") and "t.me/" in channel:
            chat_id = "@" + channel.rstrip("/").split("/")[-1]
        elif not channel.startswith("@"):
            chat_id = f"@{channel}"
        try:
            member = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
            return member.status in ("member", "administrator", "creator")
        except Exception as exc:
            logger.warning("Force-sub check failed for %s: %s", channel, exc)
            # Fail open if bot isn't admin in configured channel so shop never locks out
            return True
