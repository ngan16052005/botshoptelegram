from __future__ import annotations

import ipaddress
from urllib.parse import urlparse

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.i18n_pro import tp
from app.bot.i18n_storefront import ts
from app.bot.keyboards import language_picker_kb
from app.bot.utils import esc, fmt_vnd, safe_edit_or_send
from app.config import get_settings
from app.i18n import normalize_lang, t
from app.models import User
from app.services.engagement_service import VIP_TIERS, VipTier, get_user_vip_tier
from app.services.order_service import count_user_orders
from app.services.payment_service import get_personal_topup_code
from app.services.user_service import get_referral_stats

router = Router(name="profile")


def is_valid_https_miniapp_url(url: str | None) -> bool:
    """Return True only for a public HTTPS URL suitable for Telegram WebAppInfo."""
    if not url or not isinstance(url, str):
        return False
    raw = url.strip()
    if not raw:
        return False
    parsed = urlparse(raw)
    if parsed.scheme.lower() != "https":
        return False
    if parsed.username or parsed.password:
        return False
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        return False
    if host in ("localhost", "localhost.localdomain") or host.endswith((".localhost", ".local")):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return "." in host
    return not (
        ip.is_loopback
        or ip.is_private
        or ip.is_link_local
        or ip.is_unspecified
        or ip.is_reserved
        or ip.is_multicast
    )


def resolve_miniapp_url(public_base_url: str | None) -> str | None:
    """Resolve the Telegram Mini App `/app` URL if `public_base_url` is a valid public HTTPS URL."""
    if not is_valid_https_miniapp_url(public_base_url):
        return None
    assert public_base_url is not None
    clean = public_base_url.strip().rstrip("/")
    parsed = urlparse(clean)
    if parsed.path.rstrip("/").endswith("/app"):
        return clean
    return f"{clean}/app"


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
    filled = max(0, min(8, int(round(ratio * 8))))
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


def profile_kb(lang: str = "vi", miniapp_url: str | None = None) -> InlineKeyboardMarkup:
    """Build the inline keyboard for the Customer VIP Membership Profile Card."""
    norm = normalize_lang(lang)
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=tp("kb_profile_checkin", norm), callback_data="checkin:do"),
        InlineKeyboardButton(text=tp("kb_profile_favs", norm), callback_data="shop:favs"),
    )
    kb.row(
        InlineKeyboardButton(text=tp("kb_profile_deposit", norm), callback_data="wallet:deposit"),
        InlineKeyboardButton(text=tp("kb_profile_orders", norm), callback_data="orders:list"),
    )
    kb.row(
        InlineKeyboardButton(text=tp("kb_profile_affiliate", norm), callback_data="aff:menu"),
        InlineKeyboardButton(text=tp("kb_profile_lang", norm), callback_data="profile:lang"),
    )
    valid_miniapp = resolve_miniapp_url(miniapp_url)
    if valid_miniapp:
        kb.row(
            InlineKeyboardButton(
                text=tp("kb_profile_miniapp", norm),
                web_app=WebAppInfo(url=valid_miniapp),
            )
        )
    return kb.as_markup()


def build_profile_card_text(
    db_user: User,
    *,
    shop_settings: dict[str, str],
    order_count: int,
    invited_count: int,
    lang: str,
) -> str:
    """Render the bilingual Customer VIP Membership Profile Card HTML text."""
    norm = normalize_lang(lang)
    full_name = esc(db_user.full_name or f"User {db_user.tg_id}")
    clean_username = (db_user.username or "").strip().lstrip("@")
    username_part = f" (@{esc(clean_username)})" if clean_username else ""

    spent = max(0, int(getattr(db_user, "total_spent", 0) or 0))
    balance = int(getattr(db_user, "balance", 0) or 0)
    points = int(getattr(db_user, "points", 0) or 0)
    total_points = int(getattr(db_user, "total_points_earned", 0) or 0)
    tier = get_user_vip_tier(spent)

    prefix = (shop_settings.get("payment_prefix") or "").strip() or "NAP"
    personal_code = get_personal_topup_code(prefix, db_user.id)
    lang_label = tp("profile_lang_en", norm) if norm == "en" else tp("profile_lang_vi", norm)

    return tp(
        "profile_card",
        norm,
        full_name=full_name,
        username_part=username_part,
        user_id=db_user.id,
        tg_id=db_user.tg_id,
        vip_badge=_format_vip_badge(tier, norm),
        vip_progress=_format_vip_progress(spent, tier, norm),
        balance=fmt_vnd(balance, norm),
        points=f"{points:,}",
        total_points=f"{total_points:,}",
        order_count=f"{max(0, int(order_count)):,}",
        total_spent=fmt_vnd(spent, norm),
        invited=f"{max(0, int(invited_count)):,}",
        personal_code=esc(personal_code),
        lang_label=lang_label,
    )


async def _render_profile(
    target: Message | CallbackQuery,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    order_count = await count_user_orders(session, db_user.id)
    ref_stats = await get_referral_stats(session, db_user.id)
    text = build_profile_card_text(
        db_user,
        shop_settings=shop_settings,
        order_count=order_count,
        invited_count=ref_stats["invited_count"],
        lang=lang,
    )
    base_url = (shop_settings.get("public_base_url") or get_settings().public_base_url or "").strip()
    kb = profile_kb(lang=lang, miniapp_url=resolve_miniapp_url(base_url))
    await safe_edit_or_send(target, text, reply_markup=kb)


@router.message(Command("profile"))
async def cmd_profile(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    await state.clear()
    await _render_profile(message, session, db_user, shop_settings, lang)


@router.callback_query(F.data == "profile:view")
async def cb_profile_view(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    await state.clear()
    await callback.answer()
    await _render_profile(callback, session, db_user, shop_settings, lang)


@router.callback_query(F.data == "profile:lang")
async def cb_profile_lang(
    callback: CallbackQuery,
    state: FSMContext,
    lang: str,
) -> None:
    await state.clear()
    await callback.answer()
    await safe_edit_or_send(
        callback,
        t("lang_picker_title", lang),
        reply_markup=language_picker_kb(current_lang=lang),
    )
