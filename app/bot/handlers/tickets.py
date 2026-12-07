from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import desc, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.bot.i18n_buyer import tb
from app.bot.keyboards import BTNS_SUPPORT, cancel_inline_kb, ticket_detail_kb
from app.bot.keyboards_buyer import buyer_ticket_detail_kb, buyer_tickets_menu_kb
from app.bot.notifications import notify_admins, notify_ticket_created
from app.bot.states import TicketStates
from app.bot.utils import esc, fmt_dt, safe_edit_or_send, status_badge
from app.i18n import t
from app.models import Ticket, User, utcnow
from app.services.ticket_service import (
    add_ticket_message,
    create_ticket,
    get_ticket_by_id,
)

router = Router(name="tickets")

TICKETS_PAGE_SIZE = 8


def _parse_int(raw: str) -> int | None:
    try:
        return int(raw.strip())
    except (AttributeError, ValueError):
        return None


def _parse_positive_int(raw: str) -> int | None:
    val = _parse_int(raw)
    if val is None or val <= 0:
        return None
    return val


async def _show_tickets_list(
    target: Message | CallbackQuery,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
    *,
    page: int = 0,
) -> None:
    total = int(
        (
            await session.execute(
                select(func.count(Ticket.id)).where(Ticket.user_id == db_user.id)
            )
        ).scalar()
        or 0
    )
    total_pages = max(1, (total + TICKETS_PAGE_SIZE - 1) // TICKETS_PAGE_SIZE)
    clamped_page = max(0, min(page, total_pages - 1))
    offset = clamped_page * TICKETS_PAGE_SIZE

    tks = list(
        (
            await session.execute(
                select(Ticket)
                .options(selectinload(Ticket.messages))
                .where(Ticket.user_id == db_user.id)
                .order_by(desc(Ticket.updated_at), desc(Ticket.id))
                .limit(TICKETS_PAGE_SIZE)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    sup = shop_settings.get("support_username") or ""
    if total == 0:
        title = t("tickets_hub_title", lang) + tb("tickets_empty_hint", lang)
    else:
        title = tb(
            "tickets_hub_paginated",
            lang,
            total=total,
            page=clamped_page + 1,
            total_pages=total_pages,
        )
    await safe_edit_or_send(
        target,
        title,
        reply_markup=buyer_tickets_menu_kb(
            tks,
            page=clamped_page,
            total_pages=total_pages,
            support_username=sup,
            lang=lang,
        ),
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
    await _show_tickets_list(message, session, db_user, shop_settings, lang, page=0)


@router.callback_query((F.data == "tickets:list") | F.data.startswith("tickets:list:"))
async def cb_tickets_list(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    data = callback.data or "tickets:list"
    page = 0
    if data != "tickets:list":
        parts = data.split(":")
        parsed = _parse_int(parts[2]) if len(parts) == 3 else None
        if parsed is None:
            await callback.answer(tb("invalid_action", lang), show_alert=True)
            return
        page = parsed

    await state.clear()
    await callback.answer()
    await _show_tickets_list(callback, session, db_user, shop_settings, lang, page=page)


@router.callback_query(F.data.startswith("tknew:"))
async def cb_ticket_new(callback: CallbackQuery, state: FSMContext, lang: str) -> None:
    parts = (callback.data or "").split(":")
    order_id = _parse_int(parts[1]) if len(parts) == 2 else None
    if order_id is None or order_id < 0:
        await callback.answer(tb("invalid_action", lang), show_alert=True)
        return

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
        reply_markup=buyer_ticket_detail_kb(ticket, lang=lang),
    )


@router.callback_query(F.data.startswith("tkview:"))
async def cb_ticket_view(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    parts = (callback.data or "").split(":")
    tid = _parse_positive_int(parts[1]) if len(parts) == 2 else None
    if tid is None:
        await callback.answer(tb("invalid_action", lang), show_alert=True)
        return

    ticket = await get_ticket_by_id(session, tid)
    if ticket is None or ticket.user_id != db_user.id:
        await callback.answer(tb("ticket_not_found", lang), show_alert=True)
        return

    await state.clear()
    await callback.answer()
    await safe_edit_or_send(
        callback,
        format_ticket_thread(ticket, lang=lang),
        reply_markup=buyer_ticket_detail_kb(ticket, lang=lang),
    )


@router.callback_query(F.data.startswith("tkclose:"))
async def cb_ticket_self_close(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    parts = (callback.data or "").split(":")
    tid = _parse_positive_int(parts[1]) if len(parts) == 2 else None
    if tid is None:
        await callback.answer(tb("invalid_action", lang), show_alert=True)
        return

    ticket = await get_ticket_by_id(session, tid)
    if ticket is None or ticket.user_id != db_user.id:
        await callback.answer(tb("ticket_not_found", lang), show_alert=True)
        return

    if ticket.status == "closed":
        await callback.answer(tb("ticket_already_closed", lang), show_alert=True)
        return

    res = await session.execute(
        update(Ticket)
        .where(
            Ticket.id == tid,
            Ticket.user_id == db_user.id,
            Ticket.status != "closed",
        )
        .values(status="closed", updated_at=utcnow())
    )
    if res.rowcount != 1:
        await callback.answer(tb("ticket_already_closed", lang), show_alert=True)
        return

    await session.flush()
    ticket = await get_ticket_by_id(session, tid)
    assert ticket is not None

    await state.clear()
    await callback.answer(tb("ticket_closed_alert", lang))
    await safe_edit_or_send(
        callback,
        format_ticket_thread(ticket, lang=lang),
        reply_markup=buyer_ticket_detail_kb(ticket, lang=lang),
    )


@router.callback_query(F.data.startswith("tkreply:"))
async def cb_ticket_reply_start(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    parts = (callback.data or "").split(":")
    tid = _parse_positive_int(parts[1]) if len(parts) == 2 else None
    if tid is None:
        await callback.answer(tb("invalid_action", lang), show_alert=True)
        return

    ticket = await get_ticket_by_id(session, tid)
    if ticket is None or ticket.user_id != db_user.id:
        await callback.answer(tb("ticket_not_found", lang), show_alert=True)
        return
    if ticket.status == "closed":
        await callback.answer(tb("ticket_already_closed", lang), show_alert=True)
        return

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
        await message.answer(f"❌ {esc(tb('ticket_not_found', lang))}")
        return
    if ticket.status == "closed":
        await state.clear()
        await message.answer(tb("ticket_reply_closed_err", lang))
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
        reply_markup=buyer_ticket_detail_kb(ticket, lang=lang),
    )
