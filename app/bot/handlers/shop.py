from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards import (
    BTNS_SEARCH,
    BTNS_SHOP,
    cancel_inline_kb,
    categories_kb,
    product_detail_kb,
    products_list_kb,
    quick_buy_confirm_kb,
    quick_buy_qty_kb,
)
from app.bot.notifications import (
    notify_new_order_to_admins,
    notify_referral_commission,
    notify_referral_order_points,
)
from app.bot.states import ShopStates
from app.bot.utils import (
    build_text_document,
    esc,
    fmt_vnd,
    product_type_label,
    safe_edit_or_send,
)
from app.i18n import t
from app.models import User
from app.services.catalog_service import (
    ProductWithStock,
    get_product_with_stock,
    list_categories,
    list_products,
)
from app.services.coupon_service import CouponError, validate_and_calculate_coupon
from app.services.order_service import CheckoutResult, OrderError, OutOfStockError, checkout_items
from app.services.user_service import InsufficientBalanceError, get_user_by_id

router = Router(name="shop")


async def send_checkout_success(
    target: Message | CallbackQuery,
    result: CheckoutResult,
    lang: str = "vi",
    session: AsyncSession | None = None,
) -> None:
    """Delivers order confirmation, inline digital items (or .txt file), and triggers notifications."""
    order = result.order
    msg_obj = target.message if isinstance(target, CallbackQuery) else target

    disc = (
        t(
            "checkout_disc_suffix",
            lang,
            discount=fmt_vnd(order.discount_amount, lang),
            coupon=esc(order.coupon_code),
        )
        if order.discount_amount > 0
        else ""
    )
    header = t(
        "checkout_success_header",
        lang,
        code=esc(order.order_code),
        total=fmt_vnd(order.total_amount, lang),
        disc=disc,
        balance=fmt_vnd(result.buyer.balance, lang),
    )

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
        header += t("checkout_manual_notice", lang)

    if digital_blocks:
        combined = "\n\n".join(digital_blocks)
        if total_digital_lines <= 10 and len(combined) <= 2800:
            header += t("checkout_digital_inline", lang, content=esc(combined))
            if msg_obj:
                await msg_obj.answer(header)
        else:
            header += t("checkout_digital_file_notice", lang, count=total_digital_lines)
            if msg_obj:
                await msg_obj.answer(header)
                doc = build_text_document(f"{order.order_code}.txt", combined)
                await msg_obj.answer_document(
                    doc, caption=t("checkout_digital_file_caption", lang, code=order.order_code)
                )
    else:
        if msg_obj:
            await msg_obj.answer(header)

    bot = target.bot
    order.user = result.buyer
    order.items = result.items
    await notify_new_order_to_admins(bot, order)

    if result.referrer_tg_id and (result.commission_points > 0 or result.commission_amount > 0):
        ref_lang = "vi"
        ref_total_pts = 0
        if session is not None and result.buyer.referrer_id:
            ref_u = await get_user_by_id(session, result.buyer.referrer_id)
            if ref_u:
                ref_lang = ref_u.language
                ref_total_pts = int(ref_u.points)
        if result.commission_points > 0:
            await notify_referral_order_points(
                bot,
                referrer_tg_id=result.referrer_tg_id,
                points_earned=result.commission_points,
                total_points=ref_total_pts,
                order_code=order.order_code,
                user_lang=ref_lang,
            )
        elif result.commission_amount > 0:
            await notify_referral_commission(
                bot,
                referrer_tg_id=result.referrer_tg_id,
                commission_amount=result.commission_amount,
                order_code=order.order_code,
                user_lang=ref_lang,
            )


def _format_product_card(pws: ProductWithStock, lang: str) -> str:
    p = pws.product
    price_line = f"<b>{fmt_vnd(p.price, lang)}</b>"
    if p.original_price and p.original_price > p.price:
        price_line += f"  <s>{fmt_vnd(p.original_price, lang)}</s>"
    stock_line = (
        t("stock_avail_text", lang, n=pws.available_stock)
        if pws.is_digital
        else t("stock_manual_text", lang)
    )
    lines = [
        f"<b>{esc(pws.category_emoji)} {esc(p.name)}</b>",
        "━━━━━━━━━━━━━━━━━━",
        t("prod_card_cat", lang, val=esc(pws.category_name)),
        t("prod_card_type", lang, val=product_type_label(p.product_type, lang)),
        t("prod_card_price", lang, val=price_line),
        t("prod_card_stock", lang, stock=stock_line, sold=p.sold_count),
    ]
    if p.warranty_note:
        lines.append(t("prod_card_warranty", lang, val=esc(p.warranty_note)))
    if p.description:
        lines.append(t("prod_card_desc", lang, val=esc(p.description)))
    return "\n".join(lines)


async def _show_categories(
    target: Message | CallbackQuery, session: AsyncSession, lang: str
) -> None:
    cats = await list_categories(session, active_only=True)
    if not cats:
        await safe_edit_or_send(target, t("shop_empty", lang))
        return
    await safe_edit_or_send(
        target,
        t("shop_cats_title", lang),
        reply_markup=categories_kb(cats, lang=lang),
    )


@router.message(F.text.in_(BTNS_SHOP))
async def msg_shop(
    message: Message, state: FSMContext, session: AsyncSession, lang: str
) -> None:
    await state.clear()
    await _show_categories(message, session, lang)


@router.callback_query(F.data == "shop:cats")
async def cb_shop_cats(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str
) -> None:
    await state.clear()
    await callback.answer()
    await _show_categories(callback, session, lang)


@router.message(F.text.in_(BTNS_SEARCH))
async def msg_search_start(message: Message, state: FSMContext, lang: str) -> None:
    await state.set_state(ShopStates.searching)
    await message.answer(
        t("search_prompt", lang),
        reply_markup=cancel_inline_kb("shop:cats", lang=lang),
    )


@router.callback_query(F.data == "shop:search")
async def cb_search_start(callback: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.set_state(ShopStates.searching)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        t("search_prompt", lang),
        reply_markup=cancel_inline_kb("shop:cats", lang=lang),
    )


@router.message(ShopStates.searching)
async def msg_search_exec(
    message: Message, state: FSMContext, session: AsyncSession, lang: str
) -> None:
    query = (message.text or "").strip()
    await state.clear()
    if not query:
        await message.answer(t("search_invalid", lang))
        return
    products = await list_products(session, active_only=True, search=query, limit=24)
    if not products:
        await message.answer(
            t("search_none", lang, query=esc(query)),
            reply_markup=cancel_inline_kb("shop:cats", lang=lang),
        )
        return
    await message.answer(
        t("search_results", lang, query=esc(query), count=len(products)),
        reply_markup=products_list_kb(products, category_id=0, page=0, lang=lang),
    )


@router.callback_query(F.data.startswith("cat:"))
async def cb_category_products(
    callback: CallbackQuery, session: AsyncSession, lang: str
) -> None:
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
            t("cat_empty", lang),
            reply_markup=cancel_inline_kb("shop:cats", lang=lang),
        )
        return

    title = (
        f"{items[0].category_emoji} <b>{esc(items[0].category_name)}</b>"
        if cat_id > 0
        else ("🛍️ <b>PRODUCTS</b>" if lang == "en" else "🛍️ <b>SẢN PHẨM</b>")
    )
    await safe_edit_or_send(
        callback,
        f"{title}\n{t('cat_choose_prod', lang)}",
        reply_markup=products_list_kb(items, category_id=cat_id, page=page, lang=lang),
    )


@router.callback_query(F.data.startswith("prod:"))
async def cb_product_detail(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str
) -> None:
    await state.clear()
    prod_id = int(callback.data.split(":")[1])  # type: ignore[union-attr]
    pws = await get_product_with_stock(session, prod_id)
    if pws is None or not pws.product.is_active:
        await callback.answer(t("prod_not_found", lang), show_alert=True)
        return
    await callback.answer()

    card = _format_product_card(pws, lang)
    kb = product_detail_kb(pws, lang=lang)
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
async def cb_quick_buy_start(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str
) -> None:
    prod_id = int(callback.data.split(":")[1])  # type: ignore[union-attr]
    pws = await get_product_with_stock(session, prod_id)
    if pws is None or not pws.product.is_active:
        await callback.answer(t("prod_not_found", lang), show_alert=True)
        return
    if not pws.in_stock:
        await callback.answer(t("noop_oos", lang), show_alert=True)
        return

    await state.update_data(qb_product_id=prod_id, qb_coupon=None, qb_note=None)
    await callback.answer()

    max_allowed = min(pws.product.max_qty, pws.available_stock) if pws.is_digital else pws.product.max_qty
    await safe_edit_or_send(
        callback,
        t(
            "quick_buy_title",
            lang,
            name=esc(pws.product.name),
            price=fmt_vnd(pws.product.price, lang),
            max_qty=max_allowed,
        ),
        reply_markup=quick_buy_qty_kb(prod_id, max_allowed, lang=lang),
    )


async def _render_quick_buy_confirm(
    target: Message | CallbackQuery,
    session: AsyncSession,
    db_user: User,
    product_id: int,
    qty: int,
    lang: str,
    coupon_code: str | None = None,
) -> None:
    pws = await get_product_with_stock(session, product_id)
    if pws is None or not pws.product.is_active:
        await safe_edit_or_send(target, t("prod_not_found", lang))
        return

    subtotal = int(pws.product.price) * qty
    discount = 0
    coupon_line = ""
    if coupon_code:
        try:
            c, discount = await validate_and_calculate_coupon(session, coupon_code, db_user.id, subtotal)
            coupon_line = t("coupon_applied_line", lang, code=esc(c.code), discount=fmt_vnd(discount, lang))
        except CouponError as exc:
            coupon_line = t("coupon_invalid_line", lang, err=esc(str(exc)))
            coupon_code = None

    total = max(0, subtotal - discount)
    status_balance = (
        t("balance_ok", lang)
        if db_user.balance >= total
        else t("balance_short", lang, missing=fmt_vnd(total - db_user.balance, lang))
    )
    text = t(
        "confirm_order_card",
        lang,
        name=esc(pws.product.name),
        ptype=product_type_label(pws.product.product_type, lang),
        qty=qty,
        price=fmt_vnd(pws.product.price, lang),
        subtotal=fmt_vnd(subtotal, lang),
        coupon_line=coupon_line,
        total=fmt_vnd(total, lang),
        balance=fmt_vnd(db_user.balance, lang),
        balance_status=status_balance,
    )
    await safe_edit_or_send(
        target,
        text,
        reply_markup=quick_buy_confirm_kb(product_id, qty, has_coupon=bool(coupon_code), lang=lang),
    )


@router.callback_query(F.data.startswith("buyqty:"))
async def cb_quick_buy_qty(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    _, pid_s, qty_s = callback.data.split(":")  # type: ignore[union-attr]
    pid, qty = int(pid_s), int(qty_s)
    await state.update_data(qb_product_id=pid, qb_qty=qty)
    data = await state.get_data()
    await callback.answer()
    await _render_quick_buy_confirm(
        callback, session, db_user, pid, qty, lang, coupon_code=data.get("qb_coupon")
    )


@router.callback_query(F.data.startswith("buyqty_custom:"))
async def cb_quick_buy_custom_qty(
    callback: CallbackQuery, state: FSMContext, lang: str
) -> None:
    pid = int(callback.data.split(":")[1])  # type: ignore[union-attr]
    await state.set_state(ShopStates.quick_buy_custom_qty)
    await state.update_data(qb_product_id=pid)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        t("enter_custom_qty", lang),
        reply_markup=cancel_inline_kb(f"prod:{pid}", lang=lang),
    )


@router.message(ShopStates.quick_buy_custom_qty)
async def msg_quick_buy_custom_qty(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    data = await state.get_data()
    pid = int(data.get("qb_product_id", 0))
    raw = (message.text or "").strip()
    if not raw.isdigit() or int(raw) <= 0:
        await message.answer(t("invalid_qty", lang))
        return
    qty = int(raw)
    pws = await get_product_with_stock(session, pid)
    if pws is None:
        await state.clear()
        await message.answer(t("prod_not_found", lang))
        return
    max_allowed = min(pws.product.max_qty, pws.available_stock) if pws.is_digital else pws.product.max_qty
    if qty < pws.product.min_qty or qty > max_allowed:
        await message.answer(t("qty_range_err", lang, min_q=pws.product.min_qty, max_q=max_allowed))
        return

    await state.set_state(None)
    await state.update_data(qb_qty=qty)
    await _render_quick_buy_confirm(
        message, session, db_user, pid, qty, lang, coupon_code=data.get("qb_coupon")
    )


@router.callback_query(F.data.startswith("buycoupon:"))
async def cb_quick_buy_coupon(
    callback: CallbackQuery, state: FSMContext, lang: str
) -> None:
    _, pid_s, qty_s = callback.data.split(":")  # type: ignore[union-attr]
    await state.set_state(ShopStates.quick_buy_coupon)
    await state.update_data(qb_product_id=int(pid_s), qb_qty=int(qty_s))
    await callback.answer()
    await safe_edit_or_send(
        callback,
        t("enter_coupon_prompt", lang),
        reply_markup=cancel_inline_kb(f"buyqty:{pid_s}:{qty_s}", lang=lang),
    )


@router.message(ShopStates.quick_buy_coupon)
async def msg_quick_buy_coupon(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    data = await state.get_data()
    pid = int(data.get("qb_product_id", 0))
    qty = int(data.get("qb_qty", 1))
    code = (message.text or "").strip()
    if code == "0":
        code = ""
    await state.set_state(None)
    await state.update_data(qb_coupon=code or None)
    await _render_quick_buy_confirm(message, session, db_user, pid, qty, lang, coupon_code=code or None)


@router.callback_query(F.data.startswith("buyconfirm:"))
async def cb_quick_buy_confirm(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    _, pid_s, qty_s = callback.data.split(":")  # type: ignore[union-attr]
    pid, qty = int(pid_s), int(qty_s)
    pws = await get_product_with_stock(session, pid)
    if pws is None or not pws.product.is_active:
        await callback.answer(t("prod_not_found", lang), show_alert=True)
        return

    if not pws.is_digital:
        await state.set_state(ShopStates.quick_buy_note)
        await state.update_data(qb_product_id=pid, qb_qty=qty)
        await callback.answer()
        prompt = pws.product.input_prompt or t("manual_note_default", lang)
        await safe_edit_or_send(
            callback,
            t("manual_note_prompt", lang, name=esc(pws.product.name), qty=qty, prompt=esc(prompt)),
            reply_markup=cancel_inline_kb(f"prod:{pid}", lang=lang),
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
        await callback.answer(t("checkout_ok_alert", lang))
        await send_checkout_success(callback, result, lang=lang, session=session)
    except (InsufficientBalanceError, OutOfStockError, CouponError, OrderError) as exc:
        await callback.answer(str(exc), show_alert=True)


@router.message(ShopStates.quick_buy_note)
async def msg_quick_buy_note_and_checkout(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    note = (message.text or "").strip()
    if not note:
        await message.answer(t("manual_note_empty", lang))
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
        await send_checkout_success(message, result, lang=lang, session=session)
    except (InsufficientBalanceError, OutOfStockError, CouponError, OrderError) as exc:
        await state.clear()
        await message.answer(t("checkout_failed", lang, err=esc(str(exc))))
