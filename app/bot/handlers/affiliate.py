from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards import BTNS_AFFILIATE
from app.bot.utils import esc, fmt_vnd
from app.i18n import t
from app.models import User
from app.services.user_service import get_referral_stats, get_top_referrers

router = Router(name="affiliate")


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
    bot_me = await message.bot.get_me()  # type: ignore[union-attr]
    ref_link = f"https://t.me/{bot_me.username}?start=ref_{db_user.tg_id}"
    pct = shop_settings.get("referral_percent") or "5"
    stats = await get_referral_stats(session, db_user.id)
    leaders = await get_top_referrers(session, limit=5)

    lb_lines = []
    medals = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣"]
    for idx, (u, cnt) in enumerate(leaders):
        name = f"@{u.username}" if u.username else u.full_name
        lb_lines.append(
            f"{medals[idx]} {esc(name)} — <b>{fmt_vnd(u.total_commission, lang)}</b> ({cnt} ref)"
        )
    lb_block = "\n".join(lb_lines) if lb_lines else t("affiliate_no_lb", lang)

    await message.answer(
        t(
            "affiliate_page",
            lang,
            pct=esc(pct),
            link=esc(ref_link),
            invited=stats["invited_count"],
            commission=fmt_vnd(stats["total_commission"], lang),
            leaderboard=lb_block,
        )
    )
