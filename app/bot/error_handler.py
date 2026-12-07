from __future__ import annotations

import contextlib
import logging
from typing import Any

from aiogram import Dispatcher
from aiogram.types import ErrorEvent

import app.database as db_module
from app.bot.i18n.pro import tp
from app.i18n import normalize_lang
from app.services.user_service import get_user_by_tg_id

logger = logging.getLogger(__name__)


def _extract_event_user(update: Any) -> Any:
    if update is None:
        return None
    for attr in ("callback_query", "message", "inline_query", "edited_message"):
        sub = getattr(update, attr, None)
        if sub is not None:
            user = getattr(sub, "from_user", None)
            if user is not None:
                return user
    return None


async def _resolve_error_lang(update: Any) -> str:
    tg_user = _extract_event_user(update)
    fallback = normalize_lang(getattr(tg_user, "language_code", None))
    tg_id = getattr(tg_user, "id", None)
    if tg_id is None:
        return fallback

    factory = getattr(db_module, "_session_factory", None)
    if factory is None:
        return fallback

    with contextlib.suppress(Exception):
        async with factory() as session:
            db_user = await get_user_by_tg_id(session, int(tg_id))
            if db_user is not None and getattr(db_user, "language", None):
                return normalize_lang(db_user.language)

    return fallback


async def on_bot_error(event: ErrorEvent) -> bool:
    """Global resilient aiogram error shield so handlers never crash silently or leave spinners hanging."""
    update = getattr(event, "update", None)
    update_id = getattr(update, "update_id", None)
    exc = getattr(event, "exception", None)

    logger.exception(
        "Unhandled bot error update_id=%s: %s",
        update_id,
        exc,
        exc_info=exc if isinstance(exc, BaseException) else True,
    )

    if update is None:
        return True

    lang = await _resolve_error_lang(update)
    err_text = tp("err_generic", lang)

    cq = getattr(update, "callback_query", None)
    if cq is not None:
        with contextlib.suppress(Exception):
            await cq.answer(err_text, show_alert=True)
        return True

    msg = getattr(update, "message", None)
    if msg is not None:
        with contextlib.suppress(Exception):
            await msg.answer(err_text)
        return True

    iq = getattr(update, "inline_query", None)
    if iq is not None:
        with contextlib.suppress(Exception):
            await iq.answer([], cache_time=1, is_personal=True)
        return True

    return True


def register_error_handler(dp: Dispatcher) -> None:
    """Attach the global resilient error handler to the aiogram Dispatcher."""
    dp.errors.register(on_bot_error)
