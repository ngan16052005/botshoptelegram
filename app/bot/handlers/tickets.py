from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards import (
    BTN_SUPPORT,
    cancel_inline_kb,
    ticket_detail_kb,
    tickets_menu_kb,
)
from app.bot.notifications import notify_admins, notify_ticket_created
from app.bot.states import TicketStates
from app.bot.utils import esc, fmt_dt, safe_edit_or_send, status_badge
from app.models import Ticket, User
from app.services.ticket_service import (
    add_ticket_message,
    create_ticket,
    get_ticket_by_id,
    list_user_tickets,
)

router = Router(name="tickets")


async def _show_tickets_list(
    target: Message | CallbackQuery,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
) -> None:
    tks = await list_user_tickets(session, db_user.id, limit=10)
    sup = shop_settings.get("support_username") or ""
    await safe_edit_or_send(
        target,
        "🎫 <b>TRUNG TÂM HỖ TRỢ & BẢO HÀNH</b>\n"
        "Tạo ticket mới hoặc xem phản hồi từ Admin bên dưới:",
        reply_markup=tickets_menu_kb(tks, support_username=sup),
    )


def format_ticket_thread(ticket: Ticket) -> str:
    lines = [
        f"🎫 <b>TICKET {esc(ticket.ticket_code)}</b>",
        f"• Tiêu đề: <b>{esc(ticket.subject)}</b>",
        f"• Trạng thái: {status_badge(ticket.status)}",
        "━━━━━━━━━━━━━━━━━━",
    ]
    for m in ticket.messages[-12:]:
        who = "👤 Bạn" if m.sender_role == "user" else "🛡️ Admin"
        lines.append(f"<b>{who}</b> <i>({fmt_dt(m.created_at)})</i>:\n{esc(m.message)}")
    return "\n\n".join(lines)


@router.message(F.text == BTN_SUPPORT)
async def msg_support(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
) -> None:
    await state.clear()
    await _show_tickets_list(message, session, db_user, shop_settings)


@router.callback_query(F.data == "tickets:list")
async def cb_tickets_list(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
) -> None:
    await state.clear()
    await callback.answer()
    await _show_tickets_list(callback, session, db_user, shop_settings)


@router.callback_query(F.data.startswith("tknew:"))
async def cb_ticket_new(callback: CallbackQuery, state: FSMContext) -> None:
    order_id = int(callback.data.split(":")[1])  # type: ignore[union-attr]
    await state.set_state(TicketStates.entering_subject)
    await state.update_data(tk_order_id=order_id if order_id > 0 else None)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        "🎫 <b>TẠO TICKET HỖ TRỢ / BẢO HÀNH</b>\n"
        "Bước 1/2: Nhập ngắn gọn <b>tiêu đề vấn đề</b> (VD: <i>Bảo hành tài khoản lỗi login</i>):",
        reply_markup=cancel_inline_kb("tickets:list"),
    )


@router.message(TicketStates.entering_subject)
async def msg_ticket_subject(message: Message, state: FSMContext) -> None:
    subj = (message.text or "").strip()
    if not subj:
        await message.answer("❌ Tiêu đề không được để trống.")
        return
    await state.update_data(tk_subject=subj[:160])
    await state.set_state(TicketStates.entering_message)
    await message.answer(
        "Bước 2/2: Nhập <b>chi tiết vấn đề</b> cần hỗ trợ (mã đơn, mô tả lỗi...):",
        reply_markup=cancel_inline_kb("tickets:list"),
    )


@router.message(TicketStates.entering_message)
async def msg_ticket_create(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User
) -> None:
    body = (message.text or "").strip()
    if not body:
        await message.answer("❌ Nội dung không được để trống.")
        return
    data = await state.get_data()
    ticket = await create_ticket(
        session,
        user_id=db_user.id,
        subject=data.get("tk_subject") or "Hỗ trợ",
        message=body,
        order_id=data.get("tk_order_id"),
    )
    await state.clear()
    await notify_ticket_created(message.bot, ticket)
    await message.answer(
        f"✅ <b>Đã mở Ticket <code>{esc(ticket.ticket_code)}</code>!</b>\n"
        f"Admin sẽ phản hồi ngay cho bạn trong tin nhắn này.",
        reply_markup=ticket_detail_kb(ticket, is_admin_view=False),
    )


@router.callback_query(F.data.startswith("tkview:"))
async def cb_ticket_view(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    tid = int(callback.data.split(":")[1])  # type: ignore[union-attr]
    ticket = await get_ticket_by_id(session, tid)
    if ticket is None or ticket.user_id != db_user.id:
        await callback.answer("Không tìm thấy ticket!", show_alert=True)
        return
    await callback.answer()
    await safe_edit_or_send(
        callback,
        format_ticket_thread(ticket),
        reply_markup=ticket_detail_kb(ticket, is_admin_view=False),
    )


@router.callback_query(F.data.startswith("tkreply:"))
async def cb_ticket_reply_start(callback: CallbackQuery, state: FSMContext) -> None:
    tid = int(callback.data.split(":")[1])  # type: ignore[union-attr]
    await state.set_state(TicketStates.replying_ticket)
    await state.update_data(reply_ticket_id=tid)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        "💬 Nhập nội dung phản hồi gửi tới Admin:",
        reply_markup=cancel_inline_kb(f"tkview:{tid}"),
    )


@router.message(TicketStates.replying_ticket)
async def msg_ticket_reply_send(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User
) -> None:
    body = (message.text or "").strip()
    if not body:
        await message.answer("❌ Nội dung không được để trống.")
        return
    data = await state.get_data()
    tid = int(data.get("reply_ticket_id", 0))
    ticket = await get_ticket_by_id(session, tid)
    if ticket is None or ticket.user_id != db_user.id:
        await state.clear()
        await message.answer("❌ Ticket không hợp lệ.")
        return
    ticket = await add_ticket_message(
        session, ticket_id=tid, sender_role="user", message=body, sender_id=db_user.id
    )
    await state.clear()
    await notify_admins(
        message.bot,
        f"💬 <b>KHÁCH TRẢ LỜI TICKET {esc(ticket.ticket_code)}</b>\n"
        f"• Khách: {esc(db_user.full_name)}\n"
        f"<blockquote>{esc(body[:800])}</blockquote>",
        reply_markup=ticket_detail_kb(ticket, is_admin_view=True),
    )
    await message.answer(
        "✅ Đã gửi phản hồi tới Admin.",
        reply_markup=ticket_detail_kb(ticket, is_admin_view=False),
    )
