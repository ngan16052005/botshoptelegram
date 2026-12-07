from __future__ import annotations

import logging

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot.keyboards import admin_deposit_action_kb, admin_manual_order_kb, ticket_detail_kb
from app.bot.utils import esc, fmt_vnd
from app.config import get_settings
from app.i18n import normalize_lang, t
from app.models import Deposit, Order, Ticket

logger = logging.getLogger(__name__)


async def notify_admins(
    bot: Bot | None,
    text: str,
    *,
    reply_markup: InlineKeyboardMarkup | None = None,
    photo_file_id: str | None = None,
) -> None:
    if bot is None:
        return
    cfg = get_settings()
    targets: list[int] = []
    if cfg.notify_chat_id_int is not None:
        targets = [cfg.notify_chat_id_int]
    else:
        targets = cfg.admin_id_list

    for chat_id in targets:
        try:
            if photo_file_id:
                await bot.send_photo(
                    chat_id=chat_id,
                    photo=photo_file_id,
                    caption=text,
                    reply_markup=reply_markup,
                )
            else:
                await bot.send_message(
                    chat_id=chat_id,
                    text=text,
                    reply_markup=reply_markup,
                )
        except Exception as exc:
            logger.warning("Failed sending admin notification to %s: %s", chat_id, exc)


async def notify_user(
    bot: Bot | None,
    user_tg_id: int,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    if bot is None:
        return
    try:
        await bot.send_message(chat_id=user_tg_id, text=text, reply_markup=reply_markup)
    except Exception as exc:
        logger.warning("Failed sending user notification to %s: %s", user_tg_id, exc)


async def notify_deposit_receipt_submitted(bot: Bot | None, dep: Deposit, user_label: str) -> None:
    text = (
        f"💳 <b>YÊU CẦU DUYỆT NẠP TIỀN THỦ CÔNG</b>\n"
        f"• Mã lệnh: <code>{esc(dep.deposit_code)}</code>\n"
        f"• Khách hàng: {esc(user_label)}\n"
        f"• Số tiền khai báo: <b>{fmt_vnd(dep.amount)}</b>\n"
        f"• Ghi chú: {esc(dep.note or 'Không có')}"
    )
    await notify_admins(
        bot,
        text,
        reply_markup=admin_deposit_action_kb(dep.id),
        photo_file_id=dep.receipt_file_id,
    )


async def notify_deposit_approved(
    bot: Bot | None,
    *,
    user_tg_id: int,
    user_label: str,
    deposit_code: str,
    credited_amount: int,
    new_balance: int,
    method: str,
    user_lang: str = "vi",
) -> None:
    await notify_user(
        bot,
        user_tg_id,
        t(
            "notif_dep_approved",
            user_lang,
            code=esc(deposit_code),
            amt=fmt_vnd(credited_amount, user_lang),
            method=esc(method.upper()),
            balance=fmt_vnd(new_balance, user_lang),
        ),
    )
    await notify_admins(
        bot,
        (
            f"💰 <b>ĐÃ CỘNG TIỀN NẠP</b>\n"
            f"• Mã: <code>{esc(deposit_code)}</code> ({esc(method.upper())})\n"
            f"• Khách: {esc(user_label)}\n"
            f"• Thực nhận: <b>+{fmt_vnd(credited_amount)}</b>\n"
            f"• Ví mới: <b>{fmt_vnd(new_balance)}</b>"
        ),
    )


async def notify_deposit_rejected(
    bot: Bot | None,
    *,
    user_tg_id: int,
    deposit_code: str,
    reason: str,
    user_lang: str = "vi",
) -> None:
    await notify_user(
        bot,
        user_tg_id,
        t("notif_dep_rejected", user_lang, code=esc(deposit_code), reason=esc(reason)),
    )


async def notify_new_order_to_admins(bot: Bot | None, order: Order) -> None:
    user = order.user
    user_label = f"{user.full_name} (@{user.username})" if user and user.username else (user.full_name if user else f"U#{order.user_id}")
    lines = "\n".join(
        f"  • {esc(i.product_name)} ×{i.quantity} ({fmt_vnd(i.line_total)})"
        for i in order.items
    )
    header = (
        "🛠️ <b>ĐƠN HÀNG DỊCH VỤ / THỦ CÔNG MỚI</b>"
        if order.status == "pending"
        else "⚡ <b>ĐƠN HÀNG TỰ ĐỘNG MỚI</b>"
    )
    text = (
        f"{header}\n"
        f"• Mã đơn: <code>{esc(order.order_code)}</code>\n"
        f"• Khách: {esc(user_label)} (TG: <code>{user.tg_id if user else ''}</code>)\n"
        f"• Sản phẩm:\n{lines}\n"
        f"• Tổng thanh toán: <b>{fmt_vnd(order.total_amount)}</b>"
    )
    if order.customer_note:
        text += f"\n• Ghi chú khách hàng:\n<blockquote>{esc(order.customer_note)}</blockquote>"

    markup = admin_manual_order_kb(order.id, order.status) if order.status in ("pending", "processing") else None
    await notify_admins(bot, text, reply_markup=markup)


async def notify_order_fulfilled(
    bot: Bot | None,
    *,
    user_tg_id: int,
    order_code: str,
    delivery_note: str,
    user_lang: str = "vi",
) -> None:
    await notify_user(
        bot,
        user_tg_id,
        t("notif_order_fulfilled", user_lang, code=esc(order_code), note=esc(delivery_note)),
    )


async def notify_order_refunded(
    bot: Bot | None,
    *,
    user_tg_id: int,
    order_code: str,
    amount: int,
    reason: str,
    new_balance: int,
    user_lang: str = "vi",
) -> None:
    await notify_user(
        bot,
        user_tg_id,
        t(
            "notif_order_refunded",
            user_lang,
            code=esc(order_code),
            amt=fmt_vnd(amount, user_lang),
            reason=esc(reason),
            balance=fmt_vnd(new_balance, user_lang),
        ),
    )


async def notify_referral_commission(
    bot: Bot | None,
    *,
    referrer_tg_id: int,
    commission_amount: int,
    order_code: str,
    user_lang: str = "vi",
) -> None:
    await notify_user(
        bot,
        referrer_tg_id,
        t(
            "notif_commission",
            user_lang,
            amt=fmt_vnd(commission_amount, user_lang),
            code=esc(order_code),
        ),
    )


async def notify_referral_signup_points(
    bot: Bot | None,
    *,
    referrer_tg_id: int,
    points_earned: int,
    total_points: int,
    friend_name: str,
    user_lang: str = "vi",
) -> None:
    await notify_user(
        bot,
        referrer_tg_id,
        t(
            "notif_ref_signup_points",
            user_lang,
            pts=f"{points_earned:,}",
            total_pts=f"{total_points:,}",
            friend=esc(friend_name),
        ),
    )


async def notify_referral_order_points(
    bot: Bot | None,
    *,
    referrer_tg_id: int,
    points_earned: int,
    total_points: int,
    order_code: str,
    user_lang: str = "vi",
) -> None:
    await notify_user(
        bot,
        referrer_tg_id,
        t(
            "notif_ref_order_points",
            user_lang,
            pts=f"{points_earned:,}",
            total_pts=f"{total_points:,}",
            code=esc(order_code),
        ),
    )


async def notify_ticket_created(bot: Bot | None, ticket: Ticket) -> None:
    user = ticket.user
    user_label = f"{user.full_name} (@{user.username})" if user and user.username else f"U#{ticket.user_id}"
    first_msg = ticket.messages[-1].message if ticket.messages else ""
    text = (
        f"🎫 <b>TICKET HỖ TRỢ MỚI: {esc(ticket.ticket_code)}</b>\n"
        f"• Khách: {esc(user_label)}\n"
        f"• Tiêu đề: <b>{esc(ticket.subject)}</b>\n"
        f"• Nội dung:\n<blockquote>{esc(first_msg[:800])}</blockquote>"
    )
    await notify_admins(bot, text, reply_markup=ticket_detail_kb(ticket, is_admin_view=True))


async def notify_ticket_reply_to_user(
    bot: Bot | None,
    *,
    user_tg_id: int,
    ticket_id: int,
    ticket_code: str,
    reply_text: str,
    user_lang: str = "vi",
) -> None:
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    from aiogram.types import InlineKeyboardButton

    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text=t("notif_ticket_view_btn", user_lang),
            callback_data=f"tkview:{ticket_id}",
        )
    )
    await notify_user(
        bot,
        user_tg_id,
        t("notif_ticket_reply", user_lang, code=esc(ticket_code), reply=esc(reply_text)),
        reply_markup=kb.as_markup(),
    )


async def notify_restock_available(
    bot: Bot | None,
    *,
    subscribers: list[tuple[int, str]],
    product_id: int,
    product_name: str,
    price: int,
    added_count: int,
) -> int:
    if bot is None or not subscribers:
        return 0

    safe_name = esc(product_name)
    qty = int(added_count)
    sent = 0

    for tg_id, raw_lang in subscribers:
        lang = normalize_lang(raw_lang, default="vi")
        price_str = fmt_vnd(price, lang)
        if lang == "en":
            text = (
                f"🔔 <b>BACK IN STOCK!</b>\n"
                f"• Product: <b>{safe_name}</b>\n"
                f"• Price: <b>{price_str}</b>\n"
                f"• Newly restocked: <b>+{qty}</b>\n\n"
                f"Tap below to view and buy now before it sells out!"
            )
            btn_text = "⚡ View & Buy Now"
        else:
            text = (
                f"🔔 <b>SẢN PHẨM ĐÃ CÓ HÀNG TRỞ LẠI!</b>\n"
                f"• Sản phẩm: <b>{safe_name}</b>\n"
                f"• Giá bán: <b>{price_str}</b>\n"
                f"• Vừa nhập thêm: <b>+{qty}</b>\n\n"
                f"Bấm nút bên dưới để xem và mua ngay kẻo hết hàng!"
            )
            btn_text = "⚡ Xem & Mua ngay"

        markup = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=btn_text,
                        callback_data=f"prod:{product_id}",
                    )
                ]
            ]
        )
        try:
            await bot.send_message(
                chat_id=int(tg_id),
                text=text,
                reply_markup=markup,
            )
            sent += 1
        except Exception as exc:
            logger.warning(
                "Failed sending restock notification to %s for product #%s: %s",
                tg_id,
                product_id,
                exc,
            )

    return sent
