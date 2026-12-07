from __future__ import annotations

import logging
import re
import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware, Bot
from aiogram.types import CallbackQuery, Message, TelegramObject

from app.bot.keyboards import force_sub_keyboard
from app.bot.notifications import notify_referral_signup_points
from app.bot.utils import is_admin_tg
from app.database import get_session_factory
from app.i18n import normalize_lang, t
from app.services.settings_service import get_all_settings
from app.services.user_service import adjust_user_points, get_or_create_user

logger = logging.getLogger(__name__)

_REF_ONLY_RE = re.compile(r"^ref_(\d+)$")
_BUY_DEEPLINK_RE = re.compile(r"^buy_(\d+)(?:_ref_(\d+))?$")


def parse_start_payload(text: str | None) -> tuple[int | None, int | None]:
    """Parse `/start` deep-link payload into `(buy_product_id, ref_tg_id)`."""
    if not text:
        return None, None
    stripped = text.strip()
    parts = stripped.split(maxsplit=1)
    if len(parts) != 2:
        return None, None
    cmd = parts[0].split("@", maxsplit=1)[0].lower()
    if cmd != "/start":
        return None, None

    payload = parts[1].strip()
    m_ref = _REF_ONLY_RE.match(payload)
    if m_ref:
        ref_id = int(m_ref.group(1))
        return None, (ref_id if ref_id > 0 else None)

    m_buy = _BUY_DEEPLINK_RE.match(payload)
    if m_buy:
        pid = int(m_buy.group(1))
        ref_raw = m_buy.group(2)
        ref_id = int(ref_raw) if ref_raw is not None else 0
        return (pid if pid > 0 else None), (ref_id if ref_id > 0 else None)

    return None, None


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
            lang = normalize_lang(getattr(tg_user, "language_code", None))
            if isinstance(event, CallbackQuery):
                await event.answer(t("rate_limit", lang), show_alert=False)
            elif isinstance(event, Message):
                await event.answer(t("rate_limit", lang))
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
                if isinstance(event, Message) and event.text:
                    _, ref_tg_id = parse_start_payload(event.text)

                db_user, is_new_user = await get_or_create_user(
                    session,
                    tg_id=tg_user.id,
                    username=tg_user.username,
                    full_name=tg_user.full_name or "",
                    referrer_tg_id=ref_tg_id,
                    language_code=getattr(tg_user, "language_code", None),
                )
                signup_award_info: tuple[int, int, int, str] | None = None
                if is_new_user and db_user.referrer_id:
                    try:
                        signup_pts = max(0, int(settings_map.get("referral_signup_points") or "1"))
                    except ValueError:
                        signup_pts = 1
                    if signup_pts > 0:
                        ref_user, _ = await adjust_user_points(
                            session,
                            user_id=db_user.referrer_id,
                            delta=signup_pts,
                            tx_type="ref_signup",
                            description=f"Thưởng +{signup_pts} điểm mời thành viên mới #{db_user.id}",
                            reference_code=f"REFU{db_user.id}",
                            allow_negative=True,
                        )
                        signup_award_info = (
                            int(ref_user.tg_id),
                            signup_pts,
                            int(ref_user.points),
                            ref_user.language,
                        )
                await session.commit()
                if signup_award_info is not None:
                    ref_tg, pts_e, tot_p, ref_l = signup_award_info
                    await notify_referral_signup_points(
                        data.get("bot"),
                        referrer_tg_id=ref_tg,
                        points_earned=pts_e,
                        total_points=tot_p,
                        friend_name=db_user.full_name,
                        user_lang=ref_l,
                    )
                data["db_user"] = db_user
                lang = normalize_lang(getattr(db_user, "language", "vi"))
                data["lang"] = lang

                admin_flag = is_admin_tg(tg_user.id)
                data["is_admin"] = admin_flag

                if not admin_flag:
                    # 1. Ban enforcement
                    if db_user.is_banned:
                        reason = db_user.ban_reason or t("ban_default_reason", lang)
                        msg_text = t("banned_msg", lang, reason=reason)
                        if isinstance(event, CallbackQuery):
                            await event.answer(msg_text, show_alert=True)
                        elif isinstance(event, Message):
                            await event.answer(msg_text)
                        return None

                    # 2. Maintenance mode
                    if settings_map.get("maintenance_mode", "0") == "1":
                        if isinstance(event, CallbackQuery):
                            await event.answer(t("maintenance_alert", lang), show_alert=True)
                        elif isinstance(event, Message):
                            await event.answer(t("maintenance_msg", lang))
                        return None

                    # 3. Optional Force-Subscribe channel check
                    channel = (settings_map.get("force_sub_channel") or "").strip()
                    skip_sub = isinstance(event, CallbackQuery) and (
                        event.data == "check_sub" or (event.data or "").startswith("lang:")
                    )
                    if channel and not skip_sub:
                        bot: Bot | None = data.get("bot")
                        if bot is not None and not await self._check_channel_membership(
                            bot, channel, tg_user.id
                        ):
                            prompt = t("force_sub_prompt", lang)
                            kb = force_sub_keyboard(channel, lang=lang)
                            if isinstance(event, CallbackQuery):
                                await event.answer(t("force_sub_alert", lang), show_alert=True)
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
