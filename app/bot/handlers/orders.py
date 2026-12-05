from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards import BTN_ORDERS, order_detail_kb, orders_list_kb
from app.bot.utils import (
    build_text_document,
    esc,
    fmt_dt,
    fmt_vnd,
    safe_edit_or_send,
    status_badge,
)
from app.models import User
from app.services.order_service import get_order_by_id, list_user_orders

router = Router(name="orders")


async def _show_user_orders(
    target: Message | CallbackQuery, session: AsyncSession, db_user: User
) -> None:
    orders = await list_user_orders(session, db_user.id, limit=15)
    if not orders:
        await safe_edit_or_send(
            target,
            "📦 <b>Bạn chưa có đơn hàng nào.</b>\nHãy ghé Cửa hàng để trải nghiệm mua sắm tự động nhé!",
        )
        return
    await safe_edit_or_send(
        target,
        f"📦 <b>ĐƠN HÀNG CỦA BẠN ({len(orders)} gần nhất)</b>\nBấm vào mã đơn để xem chi tiết & lấy lại sản phẩm:",
        reply_markup=orders_list_kb(orders),
    )


@router.message(F.text == BTN_ORDERS)
async def msg_orders(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User
) -> None:
    await state.clear()
    await _show_user_orders(message, session, db_user)


@router.callback_query(F.data == "orders:list")
async def cb_orders_list(
    callback: CallbackQuery, session: AsyncSession, db_user: User
) -> None:
    await callback.answer()
    await _show_user_orders(callback, session, db_user)


@router.callback_query(F.data.startswith("ord:"))
async def cb_order_detail(
    callback: CallbackQuery, session: AsyncSession, db_user: User
) -> None:
    order_id = int(callback.data.split(":")[1])  # type: ignore[union-attr]
    order = await get_order_by_id(session, order_id)
    if order is None or order.user_id != db_user.id:
        await callback.answer("Không tìm thấy đơn hàng!", show_alert=True)
        return
    await callback.answer()

    item_lines = []
    digital_chunks = []
    for it in order.items:
        item_lines.append(
            f"• {esc(it.product_name)} ×{it.quantity} — <b>{fmt_vnd(it.line_total)}</b>"
        )
        if it.delivered_payload:
            digital_chunks.append(f"[{it.product_name}]\n{it.delivered_payload}")

    text = (
        f"🧾 <b>CHI TIẾT ĐƠN HÀNG {esc(order.order_code)}</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"• Trạng thái: <b>{status_badge(order.status)}</b>\n"
        f"• Thời gian: {fmt_dt(order.created_at)}\n"
        f"• Sản phẩm:\n" + "\n".join(item_lines) + "\n"
        f"• Tổng thanh toán: <b>{fmt_vnd(order.total_amount)}</b>"
    )
    if order.discount_amount > 0:
        text += f" (Giảm {fmt_vnd(order.discount_amount)})"
    if order.customer_note:
        text += f"\n• Ghi chú của bạn: <i>{esc(order.customer_note)}</i>"
    if order.delivery_note:
        text += f"\n\n📦 <b>Kết quả từ Admin:</b>\n<pre>{esc(order.delivery_note)}</pre>"

    has_payload = bool(digital_chunks)
    if has_payload:
        joined = "\n\n".join(digital_chunks)
        if len(joined) <= 1800:
            text += f"\n\n⚡ <b>Sản phẩm số đã giao:</b>\n<pre>{esc(joined)}</pre>"
        else:
            text += "\n\n⚡ <i>Nội dung hàng số khá dài — bấm nút Tải file .txt bên dưới để nhận đầy đủ.</i>"

    await safe_edit_or_send(
        callback, text, reply_markup=order_detail_kb(order, has_digital_payload=has_payload)
    )


@router.callback_query(F.data.startswith("ordtxt:"))
async def cb_order_download_txt(
    callback: CallbackQuery, session: AsyncSession, db_user: User
) -> None:
    order_id = int(callback.data.split(":")[1])  # type: ignore[union-attr]
    order = await get_order_by_id(session, order_id)
    if order is None or order.user_id != db_user.id:
        await callback.answer("Không tìm thấy đơn hàng!", show_alert=True)
        return
    chunks = [
        f"=== {it.product_name} (x{it.quantity}) ===\n{it.delivered_payload}"
        for it in order.items
        if it.delivered_payload
    ]
    if not chunks:
        await callback.answer("Đơn hàng này không có nội dung file số.", show_alert=True)
        return
    await callback.answer("Đang gửi file...")
    doc = build_text_document(f"{order.order_code}.txt", "\n\n".join(chunks))
    if callback.message:
        await callback.message.answer_document(
            doc, caption=f"📥 Nội dung đơn hàng <code>{esc(order.order_code)}</code>"
        )
