from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards import BTNS_LANG, language_picker_kb, main_reply_keyboard
from app.bot.utils import esc, fmt_vnd, safe_edit_or_send
from app.i18n import t
from app.models import User
from app.services.settings_service import get_default_settings_map
from app.services.user_service import set_user_language

router = Router(name="start")


def _build_welcome_text(db_user: User, shop_settings: dict[str, str], lang: str) -> str:
    shop_name = shop_settings.get("shop_name") or "Shop Tự Động 24/7"
    raw_welcome = shop_settings.get("welcome_message") or ""
    default_vi = get_default_settings_map()["welcome_message"]
    if lang == "en" and (not raw_welcome or raw_welcome.strip() == default_vi.strip()):
        welcome = t("welcome_default_en", "en", shop_name=esc(shop_name))
    else:
        welcome = (raw_welcome or t("welcome_default_en", lang, shop_name=esc(shop_name))).replace(
            "{shop_name}", esc(shop_name)
        )
    banner = (shop_settings.get("announcement_banner") or "").strip()
    banner_block = f"\n\n📣 <i>{esc(banner)}</i>" if banner else ""
    footer = t(
        "welcome_footer",
        lang,
        full_name=esc(db_user.full_name),
        user_id=db_user.id,
        balance=fmt_vnd(db_user.balance, lang),
    )
    return f"{welcome}{banner_block}\n\n{footer}"


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    state: FSMContext,
    db_user: User,
    is_admin: bool,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    await state.clear()
    await message.answer(
        _build_welcome_text(db_user, shop_settings, lang),
        reply_markup=main_reply_keyboard(is_admin=is_admin, lang=lang),
    )


@router.message(Command("lang"))
@router.message(F.text.in_(BTNS_LANG))
async def cmd_language(message: Message, state: FSMContext, lang: str) -> None:
    await state.clear()
    await message.answer(
        t("lang_picker_title", lang),
        reply_markup=language_picker_kb(current_lang=lang),
    )


@router.callback_query(F.data.startswith("lang:"))
async def cb_set_language(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    is_admin: bool,
    shop_settings: dict[str, str],
) -> None:
    new_lang = callback.data.split(":")[1]  # type: ignore[union-attr]
    await set_user_language(session, db_user.id, new_lang)
    await state.clear()
    await callback.answer(t("lang_switched", new_lang).replace("<b>", "").replace("</b>", ""))
    if callback.message:
        await callback.message.answer(
            t("lang_switched", new_lang) + "\n\n" + _build_welcome_text(db_user, shop_settings, new_lang),
            reply_markup=main_reply_keyboard(is_admin=is_admin, lang=new_lang),
        )


@router.message(Command("help"))
async def cmd_help(message: Message, shop_settings: dict[str, str], lang: str) -> None:
    sup = (shop_settings.get("support_username") or "").lstrip("@")
    sup_line = t("help_support_line", lang, username=esc(sup)) if sup else ""
    await message.answer(t("help_text", lang, support_line=sup_line))


@router.message(Command("cancel"))
async def cmd_cancel(
    message: Message, state: FSMContext, is_admin: bool, lang: str
) -> None:
    await state.clear()
    await message.answer(
        t("cancelled_msg", lang),
        reply_markup=main_reply_keyboard(is_admin=is_admin, lang=lang),
    )


@router.callback_query(F.data == "home")
async def cb_home(
    callback: CallbackQuery,
    state: FSMContext,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    await state.clear()
    await callback.answer()
    await safe_edit_or_send(callback, _build_welcome_text(db_user, shop_settings, lang))


@router.callback_query(F.data == "check_sub")
async def cb_check_sub(
    callback: CallbackQuery,
    db_user: User,
    is_admin: bool,
    shop_settings: dict[str, str],
    session: AsyncSession,
    lang: str,
) -> None:
    from app.bot.middlewares import DbAndAccessMiddleware

    channel = (shop_settings.get("force_sub_channel") or "").strip()
    if channel and callback.bot is not None:
        ok = await DbAndAccessMiddleware._check_channel_membership(
            callback.bot, channel, callback.from_user.id
        )
        if not ok:
            await callback.answer(t("force_sub_alert", lang), show_alert=True)
            return
    await callback.answer(t("force_sub_ok", lang), show_alert=False)
    if callback.message:
        await callback.message.answer(
            _build_welcome_text(db_user, shop_settings, lang),
            reply_markup=main_reply_keyboard(is_admin=is_admin, lang=lang),
        )


@router.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery, lang: str) -> None:
    await callback.answer(t("noop_oos", lang), show_alert=True)
