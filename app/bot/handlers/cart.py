from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.shop import send_checkout_success
from app.bot.keyboards import BTN_CART, cancel_inline_kb, cart_kb
from app.bot.states import CartStates
from app.bot.utils import esc, fmt_vnd, safe_edit_or_send
from app.models import User
from app.services.cart_service import (
    add_to_cart,
    clear_cart,
    get_cart_summary,
    remove_from_cart,
    update_cart_quantity,
)
from app.services.coupon_service import CouponError, validate_and_calculate_coupon
from app.services.order_service import OrderError, OutOfStockError, checkout_items
from app.services.user_service import InsufficientBalanceError

router = Router(name="cart")


async def _render_cart(
    target: Message | CallbackQuery,
    session: AsyncSession,
    db_user: User,
    coupon_code: str | None = None,
) -> None:
    summary = await get_cart_summary(session, db_user.id)
    if not summary.lines:
        await safe_edit_or_send(
            target,
            "🛒 <b>Giỏ hàng của bạn đang trống.</b>\nHãy ghé Cửa hàng chọn sản phẩm nhé!",
            reply_markup=cart_kb([]),
        )
        return

    discount = 0
    coupon_info = ""
    valid_coupon = None
    if coupon_code:
        try:
            c, discount = await validate_and_calculate_coupon(
                session, coupon_code, db_user.id, summary.subtotal
            )
            valid_coupon = c.code
            coupon_info = f"\n🎟️ Mã giảm giá (<code>{esc(c.code)}</code>): <b>-{fmt_vnd(discount)}</b>"
        except CouponError as exc:
            coupon_info = f"\n⚠️ <i>{esc(str(exc))}</i>"

    total = max(0, summary.subtotal - discount)
    item_lines = []
    kb_rows = []
    for idx, line in enumerate(summary.lines, start=1):
        icon = "⚡" if line.product.product_type == "digital_auto" else "🛠️"
        item_lines.append(
            f"{idx}. {icon} <b>{esc(line.product.name)}</b> — {line.quantity} × {fmt_vnd(line.product.price)} = <b>{fmt_vnd(line.line_total)}</b>"
        )
        kb_rows.append((line.product.id, line.product.name, line.quantity))

    text = (
        f"🛒 <b>GIỎ HÀNG CỦA BẠN ({summary.total_qty} sản phẩm)</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        + "\n".join(item_lines)
        + f"\n━━━━━━━━━━━━━━━━━━\n"
        f"• Tạm tính: {fmt_vnd(summary.subtotal)}"
        f"{coupon_info}\n"
        f"💵 <b>TỔNG CỘNG: {fmt_vnd(total)}</b>\n"
        f"💰 Ví hiện tại: <b>{fmt_vnd(db_user.balance)}</b>"
    )
    await safe_edit_or_send(
        target,
        text,
        reply_markup=cart_kb(kb_rows, has_coupon=bool(valid_coupon)),
    )


@router.message(F.text == BTN_CART)
async def msg_cart(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User
) -> None:
    data = await state.get_data()
    await _render_cart(message, session, db_user, coupon_code=data.get("cart_coupon"))


@router.callback_query(F.data == "cart:view")
async def cb_cart_view(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User
) -> None:
    await callback.answer()
    data = await state.get_data()
    await _render_cart(callback, session, db_user, coupon_code=data.get("cart_coupon"))


@router.callback_query(F.data.startswith("cart:add:"))
async def cb_cart_add(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    pid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    try:
        item = await add_to_cart(session, db_user.id, pid, quantity=1)
        await callback.answer(f"✅ Đã thêm vào giỏ (SL trong giỏ: {item.quantity})", show_alert=False)
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)


@router.callback_query(F.data.startswith("cart:inc:"))
async def cb_cart_inc(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User
) -> None:
    pid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    try:
        await update_cart_quantity(session, db_user.id, pid, delta=1)
        await callback.answer()
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    data = await state.get_data()
    await _render_cart(callback, session, db_user, coupon_code=data.get("cart_coupon"))


@router.callback_query(F.data.startswith("cart:dec:"))
async def cb_cart_dec(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User
) -> None:
    pid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    await update_cart_quantity(session, db_user.id, pid, delta=-1)
    await callback.answer()
    data = await state.get_data()
    await _render_cart(callback, session, db_user, coupon_code=data.get("cart_coupon"))


@router.callback_query(F.data.startswith("cart:del:"))
async def cb_cart_del(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User
) -> None:
    pid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    await remove_from_cart(session, db_user.id, pid)
    await callback.answer("🗑️ Đã xóa khỏi giỏ")
    data = await state.get_data()
    await _render_cart(callback, session, db_user, coupon_code=data.get("cart_coupon"))


@router.callback_query(F.data == "cart:clear")
async def cb_cart_clear(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User
) -> None:
    await clear_cart(session, db_user.id)
    await state.update_data(cart_coupon=None)
    await callback.answer("🧹 Đã dọn sạch giỏ hàng")
    await _render_cart(callback, session, db_user)


@router.callback_query(F.data == "cart:coupon")
async def cb_cart_coupon(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(CartStates.entering_coupon)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        "🎟️ Nhập <b>mã giảm giá</b> cho giỏ hàng (gửi <code>0</code> để gỡ mã):",
        reply_markup=cancel_inline_kb("cart:view"),
    )


@router.message(CartStates.entering_coupon)
async def msg_cart_coupon(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User
) -> None:
    code = (message.text or "").strip()
    if code == "0":
        code = ""
    await state.set_state(None)
    await state.update_data(cart_coupon=code or None)
    await _render_cart(message, session, db_user, coupon_code=code or None)


@router.callback_query(F.data == "cart:checkout")
async def cb_cart_checkout(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User
) -> None:
    summary = await get_cart_summary(session, db_user.id)
    if not summary.lines:
        await callback.answer("Giỏ hàng đang trống!", show_alert=True)
        return

    if summary.needs_customer_note:
        await state.set_state(CartStates.entering_note)
        await callback.answer()
        prompts = "\n".join(summary.input_prompts)
        await safe_edit_or_send(
            callback,
            f"📝 <b>GIỎ HÀNG CÓ SẢN PHẨM DỊCH VỤ / THỦ CÔNG</b>\n"
            f"Vui lòng gửi thông tin cần thiết trong 1 tin nhắn:\n\n{prompts}",
            reply_markup=cancel_inline_kb("cart:view"),
        )
        return

    data = await state.get_data()
    items_spec = [(line.product.id, line.quantity) for line in summary.lines]
    try:
        result = await checkout_items(
            session,
            user_id=db_user.id,
            items_spec=items_spec,
            coupon_code=data.get("cart_coupon"),
            clear_user_cart=True,
        )
        await state.clear()
        await callback.answer("✅ Thanh toán giỏ hàng thành công!")
        await send_checkout_success(callback, result)
    except (InsufficientBalanceError, OutOfStockError, CouponError, OrderError) as exc:
        await callback.answer(str(exc), show_alert=True)


@router.message(CartStates.entering_note)
async def msg_cart_note_checkout(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User
) -> None:
    note = (message.text or "").strip()
    if not note:
        await message.answer("❌ Vui lòng nhập thông tin xử lý đơn hàng.")
        return
    summary = await get_cart_summary(session, db_user.id)
    if not summary.lines:
        await state.clear()
        await message.answer("❌ Giỏ hàng của bạn đang trống.")
        return
    data = await state.get_data()
    items_spec = [(line.product.id, line.quantity) for line in summary.lines]
    try:
        result = await checkout_items(
            session,
            user_id=db_user.id,
            items_spec=items_spec,
            coupon_code=data.get("cart_coupon"),
            customer_note=note,
            clear_user_cart=True,
        )
        await state.clear()
        await send_checkout_success(message, result)
    except (InsufficientBalanceError, OutOfStockError, CouponError, OrderError) as exc:
        await state.clear()
        await message.answer(f"❌ Thanh toán thất bại: {esc(str(exc))}")
