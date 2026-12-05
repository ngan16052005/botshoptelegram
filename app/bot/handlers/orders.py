from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards import BTNS_ORDERS, order_detail_kb, orders_list_kb
from app.bot.utils import (
    build_text_document,
    esc,
    fmt_dt,
    fmt_vnd,
    safe_edit_or_send,
    status_badge,
)
from app.i18n import t
from app.models import User
from app.services.order_service import get_order_by_id, list_user_orders

router = Router(name="orders")


async def _show_user_orders(
    target: Message | CallbackQuery, session: AsyncSession, db_user: User, lang: str
) -> None:
    orders = await list_user_orders(session, db_user.id, limit=15)
    if not orders:
        await safe_edit_or_send(target, t("orders_empty", lang))
        return
    await safe_edit_or_send(
        target,
        t("orders_list_title", lang, count=len(orders)),
        reply_markup=orders_list_kb(orders, lang=lang),
    )


@router.message(F.text.in_(BTNS_ORDERS))
async def msg_orders(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    await state.clear()
    await _show_user_orders(message, session, db_user, lang)


@router.callback_query(F.data == "orders:list")
async def cb_orders_list(
    callback: CallbackQuery, session: AsyncSession, db_user: User, lang: str
) -> None:
    await callback.answer()
    await _show_user_orders(callback, session, db_user, lang)


@router.callback_query(F.data.startswith("ord:"))
async def cb_order_detail(
    callback: CallbackQuery, session: AsyncSession, db_user: User, lang: str
) -> None:
    order_id = int(callback.data.split(":")[1])  # type: ignore[union-attr]
    order = await get_order_by_id(session, order_id)
    if order is None or order.user_id != db_user.id:
        await callback.answer(t("order_not_found", lang), show_alert=True)
        return
    await callback.answer()

    item_lines = []
    digital_chunks = []
    for it in order.items:
        item_lines.append(
            f"• {esc(it.product_name)} ×{it.quantity} — <b>{fmt_vnd(it.line_total, lang)}</b>"
        )
        if it.delivered_payload:
            digital_chunks.append(f"[{it.product_name}]\n{it.delivered_payload}")

    text = t(
        "order_detail_header",
        lang,
        code=esc(order.order_code),
        status=status_badge(order.status, lang),
        created_at=fmt_dt(order.created_at),
        items="\n".join(item_lines),
        total=fmt_vnd(order.total_amount, lang),
    )
    if order.discount_amount > 0:
        text += t("order_disc_tag", lang, amt=fmt_vnd(order.discount_amount, lang))
    if order.customer_note:
        text += t("order_your_note", lang, note=esc(order.customer_note))
    if order.delivery_note:
        text += t("order_admin_result", lang, note=esc(order.delivery_note))

    has_payload = bool(digital_chunks)
    if has_payload:
        joined = "\n\n".join(digital_chunks)
        if len(joined) <= 1800:
            text += t("order_digital_inline", lang, payload=esc(joined))
        else:
            text += t("order_digital_long", lang)

    await safe_edit_or_send(
        callback, text, reply_markup=order_detail_kb(order, has_digital_payload=has_payload, lang=lang)
    )


@router.callback_query(F.data.startswith("ordtxt:"))
async def cb_order_download_txt(
    callback: CallbackQuery, session: AsyncSession, db_user: User, lang: str
) -> None:
    order_id = int(callback.data.split(":")[1])  # type: ignore[union-attr]
    order = await get_order_by_id(session, order_id)
    if order is None or order.user_id != db_user.id:
        await callback.answer(t("order_not_found", lang), show_alert=True)
        return
    chunks = [
        f"=== {it.product_name} (x{it.quantity}) ===\n{it.delivered_payload}"
        for it in order.items
        if it.delivered_payload
    ]
    if not chunks:
        await callback.answer(t("order_no_txt", lang), show_alert=True)
        return
    await callback.answer(t("order_sending_txt", lang))
    doc = build_text_document(f"{order.order_code}.txt", "\n\n".join(chunks))
    if callback.message:
        await callback.message.answer_document(
            doc, caption=t("order_txt_caption", lang, code=esc(order.order_code))
        )
