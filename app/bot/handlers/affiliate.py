from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards import BTN_AFFILIATE
from app.bot.utils import esc, fmt_vnd
from app.models import User
from app.services.user_service import get_referral_stats, get_top_referrers

router = Router(name="affiliate")


@router.message(F.text == BTN_AFFILIATE)
async def msg_affiliate(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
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
            f"{medals[idx]} {esc(name)} — <b>{fmt_vnd(u.total_commission)}</b> ({cnt} ref)"
        )
    lb_block = "\n".join(lb_lines) if lb_lines else "<i>Chưa có dữ liệu bảng xếp hạng.</i>"

    await message.answer(
        f"🎁 <b>CHƯƠNG TRÌNH CỘNG TÁC VIÊN (AFFILIATE)</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"Chia sẻ link bên dưới cho bạn bè. Mỗi khi người bạn giới thiệu mua hàng thành công, bạn tự động nhận ngay <b>{esc(pct)}%</b> giá trị đơn hàng cộng thẳng vào Ví!\n\n"
        f"🔗 <b>Link giới thiệu của bạn:</b>\n<code>{esc(ref_link)}</code>\n\n"
        f"📊 <b>Thống kê của bạn:</b>\n"
        f"• Số người đã mời: <b>{stats['invited_count']}</b>\n"
        f"• Tổng hoa hồng đã nhận: <b>{fmt_vnd(stats['total_commission'])}</b>\n\n"
        f"🏆 <b>TOP CỘNG TÁC VIÊN:</b>\n{lb_block}"
    )
