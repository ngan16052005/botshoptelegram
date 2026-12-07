from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.shop import send_checkout_success
from app.bot.i18n.buyer import tb
from app.bot.keyboards import BTNS_CART, cancel_inline_kb
from app.bot.keyboards.buyer import buyer_cart_kb
from app.bot.states import CartStates
from app.bot.utils import esc, fmt_vnd, safe_edit_or_send
from app.i18n import t
from app.models import CartItem, User, utcnow
from app.services.cart_service import (
    add_to_cart,
    clear_cart,
    get_cart_summary,
    remove_from_cart,
    update_cart_quantity,
)
from app.services.catalog_service import get_product_with_stock
from app.services.coupon_service import CouponError, validate_and_calculate_coupon
from app.services.order_service import OrderError, OutOfStockError, checkout_items
from app.services.settings_service import get_setting
from app.services.user_service import InsufficientBalanceError

router = Router(name="cart")


def _parse_positive_int(raw: str) -> int | None:
    try:
        val = int(raw.strip())
        return val if val > 0 else None
    except (AttributeError, ValueError):
        return None


async def _resolve_min_deposit(
    session: AsyncSession, shop_settings: dict[str, str] | None
) -> int:
    raw = (shop_settings or {}).get("min_deposit_amount")
    if not raw:
        raw = await get_setting(session, "min_deposit_amount", "10000")
    try:
        val = int(str(raw or "10000").strip())
        return val if val > 0 else 10000
    except (TypeError, ValueError):
        return 10000


async def _render_cart(
    target: Message | CallbackQuery,
    session: AsyncSession,
    db_user: User,
    lang: str,
    coupon_code: str | None = None,
    shop_settings: dict[str, str] | None = None,
) -> None:
    summary = await get_cart_summary(session, db_user.id)
    if not summary.lines:
        await safe_edit_or_send(
            target,
            t("cart_empty", lang),
            reply_markup=buyer_cart_kb([], lang=lang),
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
            coupon_info = "\n" + t(
                "coupon_applied_line", lang, code=esc(c.code), discount=fmt_vnd(discount, lang)
            ).rstrip("\n")
        except CouponError as exc:
            coupon_info = "\n" + t("coupon_invalid_line", lang, err=esc(str(exc))).rstrip("\n")

    total = max(0, summary.subtotal - discount)
    item_lines: list[str] = []
    kb_rows: list[tuple[int, str, int]] = []
    has_stock_issue = False

    for idx, line in enumerate(summary.lines, start=1):
        is_digital = line.product.product_type == "digital_auto"
        icon = "⚡" if is_digital else "🛠️"
        stock_warn = ""
        if is_digital and line.quantity > line.available_stock:
            has_stock_issue = True
            if line.available_stock <= 0:
                stock_warn = tb("cart_line_oos_warn", lang)
            else:
                stock_warn = tb("cart_line_stock_warn", lang, stock=line.available_stock)

        item_lines.append(
            f"{idx}. {icon} <b>{esc(line.product.name)}</b> — {line.quantity} × "
            f"{fmt_vnd(line.product.price, lang)} = <b>{fmt_vnd(line.line_total, lang)}</b>"
            f"{stock_warn}"
        )
        kb_rows.append((line.product.id, line.product.name, line.quantity))

    min_dep = await _resolve_min_deposit(session, shop_settings)
    missing = max(0, total - int(db_user.balance))
    shortfall_topup = max(missing, min_dep) if missing > 0 else 0

    footer = t(
        "cart_summary_footer",
        lang,
        subtotal=fmt_vnd(summary.subtotal, lang),
        coupon_info=coupon_info,
        total=fmt_vnd(total, lang),
        balance=fmt_vnd(db_user.balance, lang),
    )
    if missing > 0:
        if missing < min_dep:
            footer += tb(
                "cart_shortfall_min_line",
                lang,
                missing=fmt_vnd(missing, lang),
                min_dep=fmt_vnd(min_dep, lang),
            )
        else:
            footer += tb("cart_shortfall_line", lang, missing=fmt_vnd(missing, lang))
    else:
        footer += tb("cart_balance_ready_line", lang)

    if has_stock_issue:
        footer += tb("cart_stock_warning_banner", lang)

    text = (
        f"{t('cart_title', lang, qty=summary.total_qty)}\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        + "\n".join(item_lines)
        + f"\n━━━━━━━━━━━━━━━━━━\n{footer}"
    )
    await safe_edit_or_send(
        target,
        text,
        reply_markup=buyer_cart_kb(
            kb_rows,
            has_coupon=bool(valid_coupon),
            has_stock_issue=has_stock_issue,
            shortfall_topup=shortfall_topup,
            lang=lang,
        ),
    )


@router.message(F.text.in_(BTNS_CART))
async def msg_cart(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    await state.set_state(None)
    data = await state.get_data()
    await _render_cart(
        message,
        session,
        db_user,
        lang,
        coupon_code=data.get("cart_coupon"),
        shop_settings=shop_settings,
    )


@router.callback_query(F.data == "cart:view")
async def cb_cart_view(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    await state.set_state(None)
    await callback.answer()
    data = await state.get_data()
    await _render_cart(
        callback,
        session,
        db_user,
        lang,
        coupon_code=data.get("cart_coupon"),
        shop_settings=shop_settings,
    )


@router.callback_query(F.data == "cart:autofix")
async def cb_cart_autofix(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    rows = list(
        (
            await session.execute(
                select(CartItem).where(CartItem.user_id == db_user.id).order_by(CartItem.id)
            )
        )
        .scalars()
        .all()
    )
    adjusted = 0
    removed = 0

    for ci in rows:
        pws = await get_product_with_stock(session, ci.product_id)
        if pws is None or not pws.product.is_active:
            await session.delete(ci)
            removed += 1
            continue
        if pws.is_digital:
            if pws.available_stock <= 0:
                await session.delete(ci)
                removed += 1
            else:
                target_qty = min(int(pws.available_stock), int(pws.product.max_qty))
                if ci.quantity > target_qty:
                    ci.quantity = target_qty
                    ci.updated_at = utcnow()
                    adjusted += 1

    await session.flush()
    await state.set_state(None)

    if adjusted == 0 and removed == 0:
        await callback.answer(tb("cart_autofix_none", lang))
    else:
        await callback.answer(
            tb("cart_autofix_done", lang, adjusted=adjusted, removed=removed)
        )

    data = await state.get_data()
    await _render_cart(
        callback,
        session,
        db_user,
        lang,
        coupon_code=data.get("cart_coupon"),
        shop_settings=shop_settings,
    )


@router.callback_query(F.data.startswith("cart:add:"))
async def cb_cart_add(
    callback: CallbackQuery, session: AsyncSession, db_user: User, lang: str
) -> None:
    parts = (callback.data or "").split(":")
    pid = _parse_positive_int(parts[2]) if len(parts) == 3 else None
    if pid is None:
        await callback.answer(tb("invalid_action", lang), show_alert=True)
        return
    try:
        item = await add_to_cart(session, db_user.id, pid, quantity=1)
        await callback.answer(t("cart_added", lang, qty=item.quantity), show_alert=False)
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)


@router.callback_query(F.data.startswith("cart:inc:"))
async def cb_cart_inc(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    parts = (callback.data or "").split(":")
    pid = _parse_positive_int(parts[2]) if len(parts) == 3 else None
    if pid is None:
        await callback.answer(tb("invalid_action", lang), show_alert=True)
        return
    try:
        await update_cart_quantity(session, db_user.id, pid, delta=1)
        await callback.answer()
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    data = await state.get_data()
    await _render_cart(
        callback,
        session,
        db_user,
        lang,
        coupon_code=data.get("cart_coupon"),
        shop_settings=shop_settings,
    )


@router.callback_query(F.data.startswith("cart:dec:"))
async def cb_cart_dec(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    parts = (callback.data or "").split(":")
    pid = _parse_positive_int(parts[2]) if len(parts) == 3 else None
    if pid is None:
        await callback.answer(tb("invalid_action", lang), show_alert=True)
        return
    try:
        await update_cart_quantity(session, db_user.id, pid, delta=-1)
        await callback.answer()
    except ValueError as exc:
        existing = (
            await session.execute(
                select(CartItem).where(
                    CartItem.user_id == db_user.id,
                    CartItem.product_id == pid,
                )
            )
        ).scalar_one_or_none()
        pws = await get_product_with_stock(session, pid) if existing is not None else None
        if existing is not None and pws is not None and pws.is_digital:
            if pws.available_stock <= 0:
                await session.delete(existing)
            else:
                existing.quantity = min(int(pws.available_stock), int(pws.product.max_qty))
                existing.updated_at = utcnow()
            await session.flush()
            await callback.answer(str(exc), show_alert=False)
        else:
            await callback.answer(str(exc), show_alert=True)
            return
    data = await state.get_data()
    await _render_cart(
        callback,
        session,
        db_user,
        lang,
        coupon_code=data.get("cart_coupon"),
        shop_settings=shop_settings,
    )


@router.callback_query(F.data.startswith("cart:del:"))
async def cb_cart_del(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    parts = (callback.data or "").split(":")
    pid = _parse_positive_int(parts[2]) if len(parts) == 3 else None
    if pid is None:
        await callback.answer(tb("invalid_action", lang), show_alert=True)
        return
    await remove_from_cart(session, db_user.id, pid)
    await callback.answer(t("cart_removed", lang))
    data = await state.get_data()
    await _render_cart(
        callback,
        session,
        db_user,
        lang,
        coupon_code=data.get("cart_coupon"),
        shop_settings=shop_settings,
    )


@router.callback_query(F.data == "cart:clear")
async def cb_cart_clear(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    await clear_cart(session, db_user.id)
    await state.set_state(None)
    await state.update_data(cart_coupon=None)
    await callback.answer(t("cart_cleared", lang))
    await _render_cart(callback, session, db_user, lang, shop_settings=shop_settings)


@router.callback_query(F.data == "cart:coupon")
async def cb_cart_coupon(callback: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.set_state(CartStates.entering_coupon)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        t("enter_coupon_prompt", lang),
        reply_markup=cancel_inline_kb("cart:view", lang=lang),
    )


@router.message(CartStates.entering_coupon)
async def msg_cart_coupon(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    code = (message.text or "").strip()
    if code == "0":
        code = ""
    await state.set_state(None)
    await state.update_data(cart_coupon=code or None)
    await _render_cart(
        message,
        session,
        db_user,
        lang,
        coupon_code=code or None,
        shop_settings=shop_settings,
    )


@router.callback_query(F.data == "cart:checkout")
async def cb_cart_checkout(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    summary = await get_cart_summary(session, db_user.id)
    if not summary.lines:
        await callback.answer(
            t("cart_empty", lang).replace("<b>", "").replace("</b>", ""),
            show_alert=True,
        )
        return

    if summary.needs_customer_note:
        await state.set_state(CartStates.entering_note)
        await callback.answer()
        escaped_prompts = [
            f"• <b>{esc(line.product.name)}</b>: "
            f"{esc(line.product.input_prompt or t('manual_note_default', lang))}"
            for line in summary.lines
            if line.product.product_type != "digital_auto"
        ]
        prompts = "\n".join(escaped_prompts)
        await safe_edit_or_send(
            callback,
            t("cart_manual_prompt", lang, prompts=prompts),
            reply_markup=cancel_inline_kb("cart:view", lang=lang),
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
        await callback.answer(t("checkout_ok_alert", lang))
        await send_checkout_success(callback, result, lang=lang, session=session)
    except (InsufficientBalanceError, OutOfStockError, CouponError, OrderError) as exc:
        await callback.answer(str(exc), show_alert=True)


@router.message(CartStates.entering_note)
async def msg_cart_note_checkout(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    note = (message.text or "").strip()
    if not note:
        await message.answer(t("manual_note_empty", lang))
        return
    summary = await get_cart_summary(session, db_user.id)
    if not summary.lines:
        await state.clear()
        await message.answer(t("cart_empty", lang))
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
        await send_checkout_success(message, result, lang=lang, session=session)
    except (InsufficientBalanceError, OutOfStockError, CouponError, OrderError) as exc:
        await state.clear()
        await message.answer(t("checkout_failed", lang, err=esc(str(exc))))
