from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.profile import resolve_miniapp_url
from app.bot.handlers.shop import render_product_detail
from app.bot.i18n_pro import tp
from app.bot.i18n_storefront import ts
from app.bot.keyboards import (
    BTNS_LANG,
    checkin_result_kb,
    language_picker_kb,
    main_reply_keyboard,
    welcome_quick_kb,
)
from app.bot.middlewares import parse_start_payload
from app.bot.utils import esc, fmt_vnd, safe_edit_or_send
from app.config import get_settings
from app.i18n import normalize_lang, t
from app.models import User
from app.services.catalog_service import get_product_with_stock
from app.services.engagement_service import (
    VIP_TIERS,
    CheckinResult,
    VipTier,
    get_user_vip_tier,
    perform_daily_checkin,
)
from app.services.settings_service import get_default_settings_map
from app.services.user_service import set_user_language

router = Router(name="start")


def _format_vip_badge(tier: VipTier, lang: str) -> str:
    norm = normalize_lang(lang)
    name = tier.name_en if norm == "en" else tier.name_vi
    if tier.discount_percent > 0:
        return ts(
            "vip_badge_discount",
            norm,
            emoji=tier.emoji,
            name=name,
            pct=tier.discount_percent,
        )
    return ts("vip_badge_base", norm, emoji=tier.emoji, name=name)


def _format_vip_progress(total_spent: int, tier: VipTier, lang: str) -> str:
    norm = normalize_lang(lang)
    if tier.next_tier_min_spent is None:
        return ts("vip_progress_max", norm)

    spent = max(0, int(total_spent))
    span = max(1, tier.next_tier_min_spent - tier.min_spent)
    ratio = min(1.0, max(0.0, (spent - tier.min_spent) / span))
    filled = int(round(ratio * 8))
    bar = "█" * filled + "░" * (8 - filled)
    pct = int(ratio * 100)
    remaining = max(0, tier.next_tier_min_spent - spent)

    next_tier = next((vt for vt in VIP_TIERS if vt.min_spent >= tier.next_tier_min_spent), None)
    next_badge = _format_vip_badge(next_tier, norm) if next_tier is not None else ""
    return ts(
        "vip_progress_next",
        norm,
        bar=bar,
        pct=pct,
        remaining=fmt_vnd(remaining, norm),
        next_badge=next_badge,
    )


def _build_welcome_text(db_user: User, shop_settings: dict[str, str], lang: str) -> str:
    norm = normalize_lang(lang)
    shop_name = shop_settings.get("shop_name") or "Shop Tự Động 24/7"
    raw_welcome = shop_settings.get("welcome_message") or ""
    default_vi = get_default_settings_map()["welcome_message"]
    if norm == "en" and (not raw_welcome or raw_welcome.strip() == default_vi.strip()):
        welcome = t("welcome_default_en", "en", shop_name=esc(shop_name))
    else:
        welcome = (raw_welcome or t("welcome_default_en", norm, shop_name=esc(shop_name))).replace(
            "{shop_name}", esc(shop_name)
        )
    banner = (shop_settings.get("announcement_banner") or "").strip()
    banner_block = f"\n\n📣 <i>{esc(banner)}</i>" if banner else ""

    spent = int(getattr(db_user, "total_spent", 0) or 0)
    points = int(getattr(db_user, "points", 0) or 0)
    tier = get_user_vip_tier(spent)

    footer = ts(
        "welcome_account_block",
        norm,
        full_name=esc(db_user.full_name),
        user_id=db_user.id,
        balance=fmt_vnd(db_user.balance, norm),
        points=f"{points:,}",
        vip_badge=_format_vip_badge(tier, norm),
        vip_progress=_format_vip_progress(spent, tier, norm),
    )
    return f"{welcome}{banner_block}\n\n{footer}"


def _format_checkin_result(res: CheckinResult, lang: str) -> str:
    norm = normalize_lang(lang)
    if res.already_checked_in:
        return ts(
            "checkin_already_card",
            norm,
            streak=res.streak,
            total_pts=f"{res.total_points:,}",
        )
    if res.points_awarded >= 3:
        streak_note = ts("checkin_bonus_note", norm)
    else:
        days_left = 7 - (res.streak % 7)
        streak_note = ts("checkin_next_bonus_note", norm, days_left=days_left)
    return ts(
        "checkin_success_card",
        norm,
        pts=res.points_awarded,
        streak=res.streak,
        total_pts=f"{res.total_points:,}",
        streak_note=streak_note,
    )


def _resolve_shop_miniapp_url(shop_settings: dict[str, str]) -> str | None:
    base_url = (
        shop_settings.get("public_base_url")
        or get_settings().public_base_url
        or ""
    ).strip()
    return resolve_miniapp_url(base_url)


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    state: FSMContext,
    db_user: User,
    is_admin: bool,
    shop_settings: dict[str, str],
    lang: str,
    session: AsyncSession | None = None,
) -> None:
    await state.clear()
    shop_name = shop_settings.get("shop_name") or "Shop Tự Động 24/7"
    await message.answer(
        ts("welcome_menu_ready", lang, shop_name=esc(shop_name)),
        reply_markup=main_reply_keyboard(is_admin=is_admin, lang=lang),
    )

    buy_pid, _ = parse_start_payload(message.text)
    if buy_pid is not None and session is not None:
        pws = await get_product_with_stock(session, buy_pid)
        if pws is not None and pws.product.is_active:
            await render_product_detail(
                message,
                session,
                db_user,
                pws,
                lang,
                allow_send_photo=True,
            )
            return
        await message.answer(
            f"{tp('deeplink_prod_unavailable', lang)}\n\n{_build_welcome_text(db_user, shop_settings, lang)}",
            reply_markup=welcome_quick_kb(
                lang=lang,
                miniapp_url=_resolve_shop_miniapp_url(shop_settings),
            ),
        )
        return

    await message.answer(
        _build_welcome_text(db_user, shop_settings, lang),
        reply_markup=welcome_quick_kb(
            lang=lang,
            miniapp_url=_resolve_shop_miniapp_url(shop_settings),
        ),
    )


@router.message(Command("checkin"))
async def cmd_checkin(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    await state.clear()
    try:
        res = await perform_daily_checkin(session, db_user.id)
    except ValueError as exc:
        await message.answer(f"❌ {esc(str(exc))}")
        return
    await message.answer(
        _format_checkin_result(res, lang),
        reply_markup=checkin_result_kb(lang=lang),
    )


@router.callback_query(F.data == "checkin:do")
async def cb_checkin_do(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    try:
        res = await perform_daily_checkin(session, db_user.id)
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    if res.already_checked_in:
        await callback.answer(
            ts("checkin_already_alert", lang, streak=res.streak),
            show_alert=True,
        )
    else:
        alert_key = "checkin_bonus_alert" if res.points_awarded >= 3 else "checkin_ok_alert"
        await callback.answer(
            ts(alert_key, lang, pts=res.points_awarded, streak=res.streak),
            show_alert=False,
        )

    await safe_edit_or_send(
        callback,
        _format_checkin_result(res, lang),
        reply_markup=checkin_result_kb(lang=lang),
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
            t("lang_switched", new_lang),
            reply_markup=main_reply_keyboard(is_admin=is_admin, lang=new_lang),
        )
        await callback.message.answer(
            _build_welcome_text(db_user, shop_settings, new_lang),
            reply_markup=welcome_quick_kb(
                lang=new_lang,
                miniapp_url=_resolve_shop_miniapp_url(shop_settings),
            ),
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
    await safe_edit_or_send(
        callback,
        _build_welcome_text(db_user, shop_settings, lang),
        reply_markup=welcome_quick_kb(
            lang=lang,
            miniapp_url=_resolve_shop_miniapp_url(shop_settings),
        ),
    )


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
        shop_name = shop_settings.get("shop_name") or "Shop Tự Động 24/7"
        await callback.message.answer(
            ts("welcome_menu_ready", lang, shop_name=esc(shop_name)),
            reply_markup=main_reply_keyboard(is_admin=is_admin, lang=lang),
        )
        await callback.message.answer(
            _build_welcome_text(db_user, shop_settings, lang),
            reply_markup=welcome_quick_kb(
                lang=lang,
                miniapp_url=_resolve_shop_miniapp_url(shop_settings),
            ),
        )


@router.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery, lang: str) -> None:
    await callback.answer(t("noop_oos", lang), show_alert=True)
