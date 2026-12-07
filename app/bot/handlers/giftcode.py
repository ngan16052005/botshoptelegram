from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.i18n.pro import tp
from app.bot.i18n.storefront import ts
from app.bot.utils import esc, fmt_vnd, safe_edit_or_send
from app.i18n import normalize_lang, t
from app.models import GiftCode, User
from app.services.pricing_service import GiftCodeError, redeem_gift_code

router = Router(name="giftcode")


class GiftCodeState(StatesGroup):
    waiting_code = State()


def gift_cancel_kb(lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=t("kb_cancel", lang), callback_data="gift:cancel"))
    return kb.as_markup()


def gift_after_kb(lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=tp("kb_profile", lang), callback_data="profile:view"),
        InlineKeyboardButton(text=t("kb_shop_cats", lang), callback_data="shop:cats"),
    )
    kb.row(InlineKeyboardButton(text=ts("kb_home", lang), callback_data="home"))
    return kb.as_markup()


def localize_gift_code_error(exc: GiftCodeError, lang: str) -> str:
    """Map pricing_service.GiftCodeError messages cleanly into VI or EN."""
    norm = normalize_lang(lang)
    raw = str(exc or "").strip()
    low = raw.lower()
    if "nhập mã" in low:
        return tp("gift_err_empty", norm)
    if "người dùng" in low:
        return tp("gift_err_user", norm)
    if "không tồn tại" in low:
        return tp("gift_err_not_found", norm)
    if "vô hiệu hóa" in low:
        return tp("gift_err_disabled", norm)
    if "đã được sử dụng" in low:
        return tp("gift_err_used", norm)
    if "hết hạn" in low:
        return tp("gift_err_expired", norm)
    return esc(raw) if raw else tp("gift_err_empty", norm)


def _format_redeem_success(gc: GiftCode, user: User, lang: str) -> str:
    norm = normalize_lang(lang)
    if gc.reward_type == "points":
        body = tp(
            "gift_redeem_points_ok",
            norm,
            code=esc(gc.code),
            points=f"{int(gc.reward_value):,}",
            total_points=f"{int(user.points):,}",
        )
    else:
        body = tp(
            "gift_redeem_ok",
            norm,
            code=esc(gc.code),
            amount=fmt_vnd(gc.reward_value, norm),
            balance=fmt_vnd(user.balance, norm),
        )
    if gc.note:
        body += tp("gift_redeem_note", norm, note=esc(gc.note))
    return body


async def _redeem_and_reply(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    raw_code: str,
    lang: str,
    *,
    keep_state_on_error: bool,
) -> None:
    try:
        gc, updated_user = await redeem_gift_code(
            session,
            user_id=db_user.id,
            code=raw_code,
        )
    except GiftCodeError as exc:
        err_text = localize_gift_code_error(exc, lang)
        kb = gift_cancel_kb(lang) if keep_state_on_error else None
        await message.answer(
            tp("gift_redeem_err", lang, err=err_text),
            reply_markup=kb,
        )
        return

    await state.clear()
    await message.answer(
        _format_redeem_success(gc, updated_user, lang),
        reply_markup=gift_after_kb(lang),
    )


@router.message(Command("redeem"))
async def cmd_redeem(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    raw = (message.text or "").strip()
    parts = raw.split(maxsplit=1)
    code_arg = parts[1].strip() if len(parts) > 1 else ""

    if code_arg:
        await state.clear()
        await _redeem_and_reply(
            message,
            state,
            session,
            db_user,
            code_arg,
            lang,
            keep_state_on_error=False,
        )
        return

    await state.set_state(GiftCodeState.waiting_code)
    await message.answer(
        tp("gift_prompt_detail", lang),
        reply_markup=gift_cancel_kb(lang),
    )


@router.callback_query(F.data == "gift:prompt")
async def cb_gift_prompt(
    callback: CallbackQuery,
    state: FSMContext,
    lang: str,
) -> None:
    await state.set_state(GiftCodeState.waiting_code)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        tp("gift_prompt_detail", lang),
        reply_markup=gift_cancel_kb(lang),
    )


@router.callback_query(F.data == "gift:cancel")
async def cb_gift_cancel(
    callback: CallbackQuery,
    state: FSMContext,
    lang: str,
) -> None:
    await state.clear()
    await callback.answer(tp("gift_cancelled_alert", lang))
    await safe_edit_or_send(
        callback,
        tp("gift_cancelled_msg", lang),
        reply_markup=gift_after_kb(lang),
    )


@router.message(GiftCodeState.waiting_code)
async def msg_gift_code_input(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    if message.text is None:
        await message.answer(
            tp("gift_need_text", lang),
            reply_markup=gift_cancel_kb(lang),
        )
        return

    raw = message.text.strip()
    if not raw:
        await message.answer(
            tp("gift_need_text", lang),
            reply_markup=gift_cancel_kb(lang),
        )
        return

    if raw.startswith("/"):
        cmd_token = raw.split(maxsplit=1)[0].split("@", maxsplit=1)[0].lower()
        if cmd_token == "/cancel":
            await state.clear()
            await message.answer(t("cancelled_msg", lang))
        return

    await _redeem_and_reply(
        message,
        state,
        session,
        db_user,
        raw,
        lang,
        keep_state_on_error=True,
    )
