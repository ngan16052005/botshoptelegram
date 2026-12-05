from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards import (
    BTN_SEARCH,
    BTN_SHOP,
    cancel_inline_kb,
    categories_kb,
    product_detail_kb,
    products_list_kb,
    quick_buy_confirm_kb,
    quick_buy_qty_kb,
)
from app.bot.notifications import notify_new_order_to_admins, notify_referral_commission
from app.bot.states import ShopStates
from app.bot.utils import (
    build_text_document,
    esc,
    fmt_vnd,
    product_type_label,
    safe_edit_or_send,
)
from app.models import User
from app.services.catalog_service import (
    ProductWithStock,
    get_product_with_stock,
    list_categories,
    list_products,
)
from app.services.coupon_service import CouponError, validate_and_calculate_coupon
from app.services.order_service import CheckoutResult, OrderError, OutOfStockError, checkout_items
from app.services.user_service import InsufficientBalanceError

router = Router(name="shop")


async def send_checkout_success(
    target: Message | CallbackQuery,
    result: CheckoutResult,
) -> None:
    """Delivers order confirmation, inline digital items (or .txt file), and triggers notifications."""
    order = result.order
    msg_obj = target.message if isinstance(target, CallbackQuery) else target

    header = (
        f"🎉 <b>THANH TOÁN THÀNH CÔNG!</b>\n"
        f"• Mã đơn hàng: <code>{esc(order.order_code)}</code>\n"
        f"• Tổng thanh toán: <b>{fmt_vnd(order.total_amount)}</b>"
    )
    if order.discount_amount > 0:
        header += f" (đã giảm {fmt_vnd(order.discount_amount)} với mã <code>{esc(order.coupon_code)}</code>)"
    header += f"\n• Số dư ví còn lại: <b>{fmt_vnd(result.buyer.balance)}</b>\n"

    digital_blocks: list[str] = []
    total_digital_lines = 0
    has_manual = False

    for item in result.items:
        if item.product_type == "digital_auto" and item.delivered_payload:
            lines = item.delivered_payload.splitlines()
            total_digital_lines += len(lines)
            digital_blocks.append(f"=== {item.product_name} (x{item.quantity}) ===\n{item.delivered_payload}")
        elif item.product_type == "manual_service":
            has_manual = True

    if has_manual:
        header += (
            "\n⏳ <b>Đơn dịch vụ / xử lý thủ công</b> của bạn đã được chuyển tới Admin.\n"
            "Hệ thống sẽ tự động nhắn cho bạn ngay khi Admin bàn giao kết quả!"
        )

    if digital_blocks:
        combined = "\n\n".join(digital_blocks)
        if total_digital_lines <= 10 and len(combined) <= 2800:
            header += f"\n\n⚡ <b>HÀNG GIAO TỰ ĐỘNG:</b>\n<pre>{esc(combined)}</pre>"
            if msg_obj:
                await msg_obj.answer(header)
        else:
            header += f"\n\n⚡ Đã xuất <b>{total_digital_lines}</b> mục sản phẩm ra file đính kèm bên dưới 👇"
            if msg_obj:
                await msg_obj.answer(header)
                doc = build_text_document(f"{order.order_code}.txt", combined)
                await msg_obj.answer_document(doc, caption=f"📦 Hàng giao tự động đơn {order.order_code}")
    else:
        if msg_obj:
            await msg_obj.answer(header)

    bot = target.bot
    # Reload order with user & items for clean admin notification
    order.user = result.buyer
    order.items = result.items
    await notify_new_order_to_admins(bot, order)

    if result.referrer_tg_id and result.commission_amount > 0:
        await notify_referral_commission(
            bot,
            referrer_tg_id=result.referrer_tg_id,
            commission_amount=result.commission_amount,
            order_code=order.order_code,
        )


def _format_product_card(pws: ProductWithStock) -> str:
    p = pws.product
    price_line = f"<b>{fmt_vnd(p.price)}</b>"
    if p.original_price and p.original_price > p.price:
        price_line += f"  <s>{fmt_vnd(p.original_price)}</s>"
    stock_line = (
        f"<b>{pws.available_stock}</b> có sẵn" if pws.is_digital else "Nhận xử lý theo yêu cầu"
    )
    lines = [
        f"<b>{esc(pws.category_emoji)} {esc(p.name)}</b>",
        f"━━━━━━━━━━━━━━━━━━",
        f"🏷️ <b>Danh mục:</b> {esc(pws.category_name)}",
        f"⚡ <b>Hình thức:</b> {product_type_label(p.product_type)}",
        f"💵 <b>Giá bán:</b> {price_line}",
        f"📦 <b>Kho hàng:</b> {stock_line} | Đã bán: <b>{p.sold_count}</b>",
    ]
    if p.warranty_note:
        lines.append(f"🛡️ <b>Bảo hành:</b> {esc(p.warranty_note)}")
    if p.description:
        lines.append(f"\n📝 <b>Mô tả:</b>\n{esc(p.description)}")
    return "\n".join(lines)


async def _show_categories(target: Message | CallbackQuery, session: AsyncSession) -> None:
    cats = await list_categories(session, active_only=True)
    if not cats:
        await safe_edit_or_send(
            target,
            "🛍️ <b>Cửa hàng hiện chưa có danh mục nào.</b>\nAdmin hãy dùng /admin hoặc Web Dashboard để thêm sản phẩm!",
        )
        return
    await safe_edit_or_send(
        target,
        "🛍️ <b>DANH MỤC SẢN PHẨM</b>\nChọn danh mục bạn muốn xem:",
        reply_markup=categories_kb(cats),
    )


@router.message(F.text == BTN_SHOP)
async def msg_shop(message: Message, state: FSMContext, session: AsyncSession) -> None:
    await state.clear()
    await _show_categories(message, session)


@router.callback_query(F.data == "shop:cats")
async def cb_shop_cats(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    await state.clear()
    await callback.answer()
    await _show_categories(callback, session)


@router.message(F.text == BTN_SEARCH)
async def msg_search_start(message: Message, state: FSMContext) -> None:
    await state.set_state(ShopStates.searching)
    await message.answer(
        "🔎 <b>TÌM KIẾM SẢN PHẨM</b>\nNhập tên hoặc từ khóa sản phẩm cần tìm:",
        reply_markup=cancel_inline_kb("shop:cats"),
    )


@router.callback_query(F.data == "shop:search")
async def cb_search_start(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ShopStates.searching)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        "🔎 <b>TÌM KIẾM SẢN PHẨM</b>\nNhập tên hoặc từ khóa sản phẩm cần tìm:",
        reply_markup=cancel_inline_kb("shop:cats"),
    )


@router.message(ShopStates.searching)
async def msg_search_exec(message: Message, state: FSMContext, session: AsyncSession) -> None:
    query = (message.text or "").strip()
    await state.clear()
    if not query:
        await message.answer("❌ Từ khóa không hợp lệ.")
        return
    products = await list_products(session, active_only=True, search=query, limit=24)
    if not products:
        await message.answer(
            f"🔎 Không tìm thấy sản phẩm nào khớp với <b>{esc(query)}</b>.",
            reply_markup=cancel_inline_kb("shop:cats"),
        )
        return
    await message.answer(
        f"🔎 Kết quả tìm kiếm cho <b>{esc(query)}</b> ({len(products)} sản phẩm):",
        reply_markup=products_list_kb(products, category_id=0, page=0),
    )


@router.callback_query(F.data.startswith("cat:"))
async def cb_category_products(callback: CallbackQuery, session: AsyncSession) -> None:
    parts = callback.data.split(":")  # type: ignore[union-attr]
    cat_id = int(parts[1])
    page = int(parts[2]) if len(parts) > 2 else 0
    await callback.answer()

    items = await list_products(
        session,
        category_id=cat_id if cat_id > 0 else None,
        active_only=True,
    )
    if not items:
        await safe_edit_or_send(
            callback,
            "📦 Danh mục này hiện chưa có sản phẩm nào.",
            reply_markup=cancel_inline_kb("shop:cats"),
        )
        return

    title = f"{items[0].category_emoji} <b>{esc(items[0].category_name)}</b>" if cat_id > 0 else "🛍️ <b>SẢN PHẨM</b>"
    await safe_edit_or_send(
        callback,
        f"{title}\nChọn sản phẩm để xem chi tiết & mua hàng:",
        reply_markup=products_list_kb(items, category_id=cat_id, page=page),
    )


@router.callback_query(F.data.startswith("prod:"))
async def cb_product_detail(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    await state.clear()
    prod_id = int(callback.data.split(":")[1])  # type: ignore[union-attr]
    pws = await get_product_with_stock(session, prod_id)
    if pws is None or not pws.product.is_active:
        await callback.answer("Sản phẩm không tồn tại hoặc đã ẩn!", show_alert=True)
        return
    await callback.answer()

    card = _format_product_card(pws)
    kb = product_detail_kb(pws)
    if pws.product.image_url and callback.message:
        try:
            await callback.message.answer_photo(
                photo=pws.product.image_url,
                caption=card,
                reply_markup=kb,
            )
            return
        except Exception:
            pass
    await safe_edit_or_send(callback, card, reply_markup=kb)


@router.callback_query(F.data.startswith("buy:"))
async def cb_quick_buy_start(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    prod_id = int(callback.data.split(":")[1])  # type: ignore[union-attr]
    pws = await get_product_with_stock(session, prod_id)
    if pws is None or not pws.product.is_active:
        await callback.answer("Sản phẩm không còn khả dụng!", show_alert=True)
        return
    if not pws.in_stock:
        await callback.answer("Sản phẩm tạm hết hàng!", show_alert=True)
        return

    await state.update_data(qb_product_id=prod_id, qb_coupon=None, qb_note=None)
    await callback.answer()

    max_allowed = min(pws.product.max_qty, pws.available_stock) if pws.is_digital else pws.product.max_qty
    await safe_edit_or_send(
        callback,
        f"⚡ <b>MUA NHANH: {esc(pws.product.name)}</b>\n"
        f"• Đơn giá: <b>{fmt_vnd(pws.product.price)}</b>\n"
        f"• Tối đa có thể mua: <b>{max_allowed}</b>\n\n"
        f"👇 Chọn số lượng muốn mua:",
        reply_markup=quick_buy_qty_kb(prod_id, max_allowed),
    )


async def _render_quick_buy_confirm(
    target: Message | CallbackQuery,
    session: AsyncSession,
    db_user: User,
    product_id: int,
    qty: int,
    coupon_code: str | None = None,
) -> None:
    pws = await get_product_with_stock(session, product_id)
    if pws is None or not pws.product.is_active:
        await safe_edit_or_send(target, "❌ Sản phẩm không tồn tại.")
        return

    subtotal = int(pws.product.price) * qty
    discount = 0
    coupon_line = ""
    if coupon_code:
        try:
            c, discount = await validate_and_calculate_coupon(session, coupon_code, db_user.id, subtotal)
            coupon_line = f"🎟️ <b>Mã giảm giá ({esc(c.code)}):</b> -{fmt_vnd(discount)}\n"
        except CouponError as exc:
            coupon_line = f"⚠️ <i>Mã giảm giá không hợp lệ: {esc(str(exc))}</i>\n"
            coupon_code = None

    total = max(0, subtotal - discount)
    status_balance = (
        "✅ Đủ số dư thanh toán"
        if db_user.balance >= total
        else f"❌ Thiếu <b>{fmt_vnd(total - db_user.balance)}</b> — hãy bấm Nạp thêm ví"
    )
    text = (
        f"🧾 <b>XÁC NHẬN ĐƠN HÀNG</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"• Sản phẩm: <b>{esc(pws.product.name)}</b>\n"
        f"• Hình thức: {product_type_label(pws.product.product_type)}\n"
        f"• Số lượng: <b>{qty}</b> × {fmt_vnd(pws.product.price)}\n"
        f"• Tạm tính: {fmt_vnd(subtotal)}\n"
        f"{coupon_line}"
        f"💵 <b>TỔNG THANH TOÁN: {fmt_vnd(total)}</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"💰 Ví hiện tại: <b>{fmt_vnd(db_user.balance)}</b>\n"
        f"{status_balance}"
    )
    await safe_edit_or_send(
        target,
        text,
        reply_markup=quick_buy_confirm_kb(product_id, qty, has_coupon=bool(coupon_code)),
    )


@router.callback_query(F.data.startswith("buyqty:"))
async def cb_quick_buy_qty(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
) -> None:
    _, pid_s, qty_s = callback.data.split(":")  # type: ignore[union-attr]
    pid, qty = int(pid_s), int(qty_s)
    await state.update_data(qb_product_id=pid, qb_qty=qty)
    data = await state.get_data()
    await callback.answer()
    await _render_quick_buy_confirm(
        callback, session, db_user, pid, qty, coupon_code=data.get("qb_coupon")
    )


@router.callback_query(F.data.startswith("buyqty_custom:"))
async def cb_quick_buy_custom_qty(callback: CallbackQuery, state: FSMContext) -> None:
    pid = int(callback.data.split(":")[1])  # type: ignore[union-attr]
    await state.set_state(ShopStates.quick_buy_custom_qty)
    await state.update_data(qb_product_id=pid)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        "✏️ Nhập số lượng bạn muốn mua (ví dụ: <code>15</code>):",
        reply_markup=cancel_inline_kb(f"prod:{pid}"),
    )


@router.message(ShopStates.quick_buy_custom_qty)
async def msg_quick_buy_custom_qty(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User
) -> None:
    data = await state.get_data()
    pid = int(data.get("qb_product_id", 0))
    raw = (message.text or "").strip()
    if not raw.isdigit() or int(raw) <= 0:
        await message.answer("❌ Vui lòng nhập một số nguyên dương hợp lệ.")
        return
    qty = int(raw)
    pws = await get_product_with_stock(session, pid)
    if pws is None:
        await state.clear()
        await message.answer("❌ Sản phẩm không tồn tại.")
        return
    max_allowed = min(pws.product.max_qty, pws.available_stock) if pws.is_digital else pws.product.max_qty
    if qty < pws.product.min_qty or qty > max_allowed:
        await message.answer(f"❌ Số lượng hợp lệ từ <b>{pws.product.min_qty}</b> đến <b>{max_allowed}</b>.")
        return

    await state.set_state(None)
    await state.update_data(qb_qty=qty)
    await _render_quick_buy_confirm(
        message, session, db_user, pid, qty, coupon_code=data.get("qb_coupon")
    )


@router.callback_query(F.data.startswith("buycoupon:"))
async def cb_quick_buy_coupon(callback: CallbackQuery, state: FSMContext) -> None:
    _, pid_s, qty_s = callback.data.split(":")  # type: ignore[union-attr]
    await state.set_state(ShopStates.quick_buy_coupon)
    await state.update_data(qb_product_id=int(pid_s), qb_qty=int(qty_s))
    await callback.answer()
    await safe_edit_or_send(
        callback,
        "🎟️ Nhập <b>mã giảm giá</b> của bạn (gửi <code>0</code> để bỏ mã):",
        reply_markup=cancel_inline_kb(f"buyqty:{pid_s}:{qty_s}"),
    )


@router.message(ShopStates.quick_buy_coupon)
async def msg_quick_buy_coupon(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User
) -> None:
    data = await state.get_data()
    pid = int(data.get("qb_product_id", 0))
    qty = int(data.get("qb_qty", 1))
    code = (message.text or "").strip()
    if code == "0":
        code = ""
    await state.set_state(None)
    await state.update_data(qb_coupon=code or None)
    await _render_quick_buy_confirm(message, session, db_user, pid, qty, coupon_code=code or None)


@router.callback_query(F.data.startswith("buyconfirm:"))
async def cb_quick_buy_confirm(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
) -> None:
    _, pid_s, qty_s = callback.data.split(":")  # type: ignore[union-attr]
    pid, qty = int(pid_s), int(qty_s)
    pws = await get_product_with_stock(session, pid)
    if pws is None or not pws.product.is_active:
        await callback.answer("Sản phẩm không còn khả dụng!", show_alert=True)
        return

    # If manual/service product -> ask for customer info/note before charging!
    if not pws.is_digital:
        await state.set_state(ShopStates.quick_buy_note)
        await state.update_data(qb_product_id=pid, qb_qty=qty)
        await callback.answer()
        prompt = pws.product.input_prompt or "Nhập thông tin đơn hàng (link, tài khoản cần làm, hoặc SĐT & địa chỉ giao hàng):"
        await safe_edit_or_send(
            callback,
            f"📝 <b>THÔNG TIN XỬ LÝ ĐƠN HÀNG</b>\n"
            f"Sản phẩm: <b>{esc(pws.product.name)}</b> (×{qty})\n\n"
            f"👉 {esc(prompt)}",
            reply_markup=cancel_inline_kb(f"prod:{pid}"),
        )
        return

    data = await state.get_data()
    coupon_code = data.get("qb_coupon")
    try:
        result = await checkout_items(
            session,
            user_id=db_user.id,
            items_spec=[(pid, qty)],
            coupon_code=coupon_code,
        )
        await state.clear()
        await callback.answer("✅ Mua hàng thành công!")
        await send_checkout_success(callback, result)
    except (InsufficientBalanceError, OutOfStockError, CouponError, OrderError) as exc:
        await callback.answer(str(exc), show_alert=True)


@router.message(ShopStates.quick_buy_note)
async def msg_quick_buy_note_and_checkout(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User
) -> None:
    note = (message.text or "").strip()
    if not note:
        await message.answer("❌ Vui lòng gửi đầy đủ thông tin bằng tin nhắn văn bản.")
        return
    data = await state.get_data()
    pid = int(data.get("qb_product_id", 0))
    qty = int(data.get("qb_qty", 1))
    coupon_code = data.get("qb_coupon")
    try:
        result = await checkout_items(
            session,
            user_id=db_user.id,
            items_spec=[(pid, qty)],
            coupon_code=coupon_code,
            customer_note=note,
        )
        await state.clear()
        await send_checkout_success(message, result)
    except (InsufficientBalanceError, OutOfStockError, CouponError, OrderError) as exc:
        await state.clear()
        await message.answer(f"❌ Thanh toán thất bại: {esc(str(exc))}")
