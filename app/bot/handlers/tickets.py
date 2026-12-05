from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards import (
    BTNS_SUPPORT,
    cancel_inline_kb,
    ticket_detail_kb,
    tickets_menu_kb,
)
from app.bot.notifications import notify_admins, notify_ticket_created
from app.bot.states import TicketStates
from app.bot.utils import esc, fmt_dt, safe_edit_or_send, status_badge
from app.i18n import t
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
    lang: str,
) -> None:
    tks = await list_user_tickets(session, db_user.id, limit=10)
    sup = shop_settings.get("support_username") or ""
    await safe_edit_or_send(
        target,
        t("tickets_hub_title", lang),
        reply_markup=tickets_menu_kb(tks, support_username=sup, lang=lang),
    )


def format_ticket_thread(ticket: Ticket, lang: str = "vi") -> str:
    lines = [
        t(
            "ticket_thread_header",
            lang,
            code=esc(ticket.ticket_code),
            subject=esc(ticket.subject),
            status=status_badge(ticket.status, lang),
        )
    ]
    for m in ticket.messages[-12:]:
        who = t("ticket_who_user", lang) if m.sender_role == "user" else t("ticket_who_admin", lang)
        lines.append(f"<b>{who}</b> <i>({fmt_dt(m.created_at)})</i>:\n{esc(m.message)}")
    return "\n\n".join(lines)


@router.message(F.text.in_(BTNS_SUPPORT))
async def msg_support(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    await state.clear()
    await _show_tickets_list(message, session, db_user, shop_settings, lang)


@router.callback_query(F.data == "tickets:list")
async def cb_tickets_list(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    await state.clear()
    await callback.answer()
    await _show_tickets_list(callback, session, db_user, shop_settings, lang)


@router.callback_query(F.data.startswith("tknew:"))
async def cb_ticket_new(callback: CallbackQuery, state: FSMContext, lang: str) -> None:
    order_id = int(callback.data.split(":")[1])  # type: ignore[union-attr]
    await state.set_state(TicketStates.entering_subject)
    await state.update_data(tk_order_id=order_id if order_id > 0 else None)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        t("ticket_new_step1", lang),
        reply_markup=cancel_inline_kb("tickets:list", lang=lang),
    )


@router.message(TicketStates.entering_subject)
async def msg_ticket_subject(message: Message, state: FSMContext, lang: str) -> None:
    subj = (message.text or "").strip()
    if not subj:
        await message.answer(t("ticket_empty_err", lang))
        return
    await state.update_data(tk_subject=subj[:160])
    await state.set_state(TicketStates.entering_message)
    await message.answer(
        t("ticket_new_step2", lang),
        reply_markup=cancel_inline_kb("tickets:list", lang=lang),
    )


@router.message(TicketStates.entering_message)
async def msg_ticket_create(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    body = (message.text or "").strip()
    if not body:
        await message.answer(t("ticket_empty_err", lang))
        return
    data = await state.get_data()
    ticket = await create_ticket(
        session,
        user_id=db_user.id,
        subject=data.get("tk_subject") or "Support",
        message=body,
        order_id=data.get("tk_order_id"),
    )
    await state.clear()
    await notify_ticket_created(message.bot, ticket)
    await message.answer(
        t("ticket_created", lang, code=esc(ticket.ticket_code)),
        reply_markup=ticket_detail_kb(ticket, is_admin_view=False, lang=lang),
    )


@router.callback_query(F.data.startswith("tkview:"))
async def cb_ticket_view(
    callback: CallbackQuery, session: AsyncSession, db_user: User, lang: str
) -> None:
    tid = int(callback.data.split(":")[1])  # type: ignore[union-attr]
    ticket = await get_ticket_by_id(session, tid)
    if ticket is None or ticket.user_id != db_user.id:
        await callback.answer("Ticket not found!" if lang == "en" else "Không tìm thấy ticket!", show_alert=True)
        return
    await callback.answer()
    await safe_edit_or_send(
        callback,
        format_ticket_thread(ticket, lang=lang),
        reply_markup=ticket_detail_kb(ticket, is_admin_view=False, lang=lang),
    )


@router.callback_query(F.data.startswith("tkreply:"))
async def cb_ticket_reply_start(callback: CallbackQuery, state: FSMContext, lang: str) -> None:
    tid = int(callback.data.split(":")[1])  # type: ignore[union-attr]
    await state.set_state(TicketStates.replying_ticket)
    await state.update_data(reply_ticket_id=tid)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        t("ticket_reply_prompt", lang),
        reply_markup=cancel_inline_kb(f"tkview:{tid}", lang=lang),
    )


@router.message(TicketStates.replying_ticket)
async def msg_ticket_reply_send(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    body = (message.text or "").strip()
    if not body:
        await message.answer(t("ticket_empty_err", lang))
        return
    data = await state.get_data()
    tid = int(data.get("reply_ticket_id", 0))
    ticket = await get_ticket_by_id(session, tid)
    if ticket is None or ticket.user_id != db_user.id:
        await state.clear()
        await message.answer("❌ Invalid ticket." if lang == "en" else "❌ Ticket không hợp lệ.")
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
        t("ticket_reply_sent", lang),
        reply_markup=ticket_detail_kb(ticket, is_admin_view=False, lang=lang),
    )
