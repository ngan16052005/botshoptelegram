from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards import BTNS_AFFILIATE, affiliate_kb, cancel_inline_kb
from app.bot.states import AffiliateStates
from app.bot.utils import esc, fmt_dt, fmt_vnd, safe_edit_or_send
from app.i18n import t
from app.models import User
from app.services.user_service import (
    InsufficientPointsError,
    get_point_history,
    get_referral_stats,
    get_top_referrers,
    redeem_points_to_wallet,
)

router = Router(name="affiliate")


async def _render_affiliate_hub(
    target: Message | CallbackQuery,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    bot = target.bot
    assert bot is not None
    bot_me = await bot.get_me()
    ref_link = f"https://t.me/{bot_me.username}?start=ref_{db_user.tg_id}"

    signup_pts = int(shop_settings.get("referral_signup_points") or "1")
    vnd_per_pt = int(shop_settings.get("referral_order_vnd_per_point") or "10000")
    rate = int(shop_settings.get("point_to_vnd_rate") or "1000")
    min_pts = int(shop_settings.get("min_redeem_points") or "10")

    stats = await get_referral_stats(session, db_user.id)
    leaders = await get_top_referrers(session, limit=5)

    lb_lines = []
    medals = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣"]
    pts_unit = "pts" if lang == "en" else "điểm"
    for idx, (u, cnt) in enumerate(leaders):
        name = f"@{u.username}" if u.username else u.full_name
        lb_lines.append(
            f"{medals[idx]} {esc(name)} — <b>{u.total_points_earned:,} {pts_unit}</b> ({cnt} ref)"
        )
    lb_block = "\n".join(lb_lines) if lb_lines else t("affiliate_no_lb", lang)

    pts_now = stats["points"]
    text = t(
        "affiliate_page",
        lang,
        signup_pts=f"{signup_pts:,}",
        vnd_per_pt=fmt_vnd(vnd_per_pt, lang),
        rate=fmt_vnd(rate, lang),
        min_pts=f"{min_pts:,}",
        link=esc(ref_link),
        invited=stats["invited_count"],
        points=f"{pts_now:,}",
        redeem_val=fmt_vnd(pts_now * rate, lang),
        total_points=f"{stats['total_points_earned']:,}",
        leaderboard=lb_block,
    )
    kb = affiliate_kb(points=pts_now, min_redeem=min_pts, point_rate=rate, lang=lang)
    await safe_edit_or_send(target, text, reply_markup=kb)


@router.message(F.text.in_(BTNS_AFFILIATE))
async def msg_affiliate(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    await state.clear()
    await _render_affiliate_hub(message, session, db_user, shop_settings, lang)


@router.callback_query(F.data == "aff:menu")
async def cb_affiliate_menu(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    await state.clear()
    await callback.answer()
    await _render_affiliate_hub(callback, session, db_user, shop_settings, lang)


@router.callback_query(F.data == "aff:redeem_all")
async def cb_affiliate_redeem_all(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    try:
        user, pts, vnd_amt = await redeem_points_to_wallet(session, db_user.id, points_to_redeem=None)
    except (ValueError, InsufficientPointsError) as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    await callback.answer("✅ OK!")
    text = t(
        "redeem_success",
        lang,
        pts=f"{pts:,}",
        vnd=fmt_vnd(vnd_amt, lang),
        rem_pts=f"{user.points:,}",
        balance=fmt_vnd(user.balance, lang),
    )
    await safe_edit_or_send(
        callback,
        text,
        reply_markup=cancel_inline_kb("aff:menu", lang=lang),
    )


@router.callback_query(F.data == "aff:redeem_custom")
async def cb_affiliate_redeem_custom(
    callback: CallbackQuery,
    state: FSMContext,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    rate = int(shop_settings.get("point_to_vnd_rate") or "1000")
    min_pts = int(shop_settings.get("min_redeem_points") or "10")
    await state.set_state(AffiliateStates.entering_redeem_points)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        t(
            "redeem_custom_prompt",
            lang,
            points=f"{db_user.points:,}",
            rate=fmt_vnd(rate, lang),
            min_pts=f"{min_pts:,}",
        ),
        reply_markup=cancel_inline_kb("aff:menu", lang=lang),
    )


@router.message(AffiliateStates.entering_redeem_points)
async def msg_affiliate_redeem_custom_exec(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    raw = (message.text or "").replace(".", "").replace(",", "").strip()
    if not raw.isdigit() or int(raw) <= 0:
        await message.answer(t("invalid_qty", lang))
        return
    try:
        user, pts, vnd_amt = await redeem_points_to_wallet(session, db_user.id, points_to_redeem=int(raw))
    except (ValueError, InsufficientPointsError) as exc:
        await message.answer(f"❌ {esc(str(exc))}")
        return

    await state.clear()
    await message.answer(
        t(
            "redeem_success",
            lang,
            pts=f"{pts:,}",
            vnd=fmt_vnd(vnd_amt, lang),
            rem_pts=f"{user.points:,}",
            balance=fmt_vnd(user.balance, lang),
        )
    )


@router.callback_query(F.data == "aff:history")
async def cb_affiliate_history(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    from aiogram.types import InlineKeyboardButton
    from aiogram.utils.keyboard import InlineKeyboardBuilder

    await callback.answer()
    rows = await get_point_history(session, db_user.id, limit=15)
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=t("kb_back_affiliate", lang), callback_data="aff:menu"))
    if not rows:
        await safe_edit_or_send(callback, t("point_history_empty", lang), reply_markup=kb.as_markup())
        return
    unit = "pts" if lang == "en" else "điểm"
    lines = [t("point_history_title", lang)]
    for ptx in rows:
        sign = "+" if ptx.points > 0 else ""
        icon = "🌟" if ptx.points > 0 else "💸"
        lines.append(
            f"{icon} <b>{sign}{ptx.points:,} {unit}</b> → {ptx.points_after:,} {unit}\n"
            f"   <i>{esc(ptx.description)}</i> • {fmt_dt(ptx.created_at)}"
        )
    await safe_edit_or_send(callback, "\n".join(lines), reply_markup=kb.as_markup())
