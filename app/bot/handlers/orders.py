from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.bot.i18n.buyer import tb
from app.bot.i18n.storefront import ts
from app.bot.keyboards import BTNS_ORDERS, cancel_inline_kb
from app.bot.keyboards.buyer import (
    buyer_order_detail_kb,
    buyer_orders_empty_kb,
    buyer_orders_list_kb,
    buyer_reorder_result_kb,
)
from app.bot.utils import (
    build_text_document,
    esc,
    fmt_dt,
    fmt_vnd,
    safe_edit_or_send,
    status_badge,
)
from app.i18n import t
from app.models import Order, User
from app.services.cart_service import add_to_cart
from app.services.catalog_service import get_product_with_stock
from app.services.order_service import get_order_by_code, get_order_by_id

router = Router(name="orders")

ORDERS_PAGE_SIZE = 6
VALID_ORDER_FILTERS = ("all", "completed", "pending", "refunded")


class BuyerOrderStates(StatesGroup):
    searching_code = State()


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


async def _query_user_orders_page(
    session: AsyncSession,
    user_id: int,
    *,
    status: str = "all",
    page: int = 0,
    page_size: int = ORDERS_PAGE_SIZE,
) -> tuple[list[Order], int, int, int, str]:
    norm_status = status if status in VALID_ORDER_FILTERS else "all"
    conditions = [Order.user_id == user_id]
    if norm_status == "pending":
        conditions.append(Order.status.in_(["pending", "processing"]))
    elif norm_status in ("completed", "refunded"):
        conditions.append(Order.status == norm_status)

    total = int(
        (await session.execute(select(func.count(Order.id)).where(*conditions))).scalar() or 0
    )
    total_pages = max(1, (total + page_size - 1) // page_size)
    clamped_page = max(0, min(page, total_pages - 1))
    offset = clamped_page * page_size

    rows = list(
        (
            await session.execute(
                select(Order)
                .options(selectinload(Order.items))
                .where(*conditions)
                .order_by(desc(Order.id))
                .limit(page_size)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    return rows, total, clamped_page, total_pages, norm_status


def _format_order_detail(order: Order, lang: str) -> tuple[str, bool]:
    item_lines: list[str] = []
    digital_chunks: list[str] = []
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
    return text, has_payload


def _build_order_detail_kb(
    order: Order, has_digital_payload: bool, lang: str
) -> InlineKeyboardMarkup:
    base_kb = buyer_order_detail_kb(order, has_digital_payload=has_digital_payload, lang=lang)
    if order.status != "completed":
        return base_kb
    seen_pids: set[int] = set()
    unique_items = []
    for it in order.items:
        if it.product_id is not None and it.product_id not in seen_pids:
            seen_pids.add(it.product_id)
            unique_items.append(it)
    if not unique_items:
        return base_kb
    review_rows: list[list[InlineKeyboardButton]] = []
    for it in unique_items:
        assert it.product_id is not None
        if len(unique_items) == 1:
            btn_text = ts("kb_order_review_single", lang)
        else:
            short = it.product_name[:22] + ("…" if len(it.product_name) > 22 else "")
            btn_text = ts("kb_order_review_item", lang, name=short)
        review_rows.append(
            [
                InlineKeyboardButton(
                    text=btn_text,
                    callback_data=f"rev:start:{order.id}:{it.product_id}",
                )
            ]
        )
    rows = list(base_kb.inline_keyboard)
    new_rows = (rows[:-1] + review_rows + [rows[-1]]) if rows else review_rows
    return InlineKeyboardMarkup(inline_keyboard=new_rows)


async def _show_user_orders(
    target: Message | CallbackQuery,
    session: AsyncSession,
    db_user: User,
    lang: str,
    *,
    status: str = "all",
    page: int = 0,
) -> None:
    orders, total, clamped_page, total_pages, norm_status = await _query_user_orders_page(
        session,
        db_user.id,
        status=status,
        page=page,
        page_size=ORDERS_PAGE_SIZE,
    )
    if total == 0 and norm_status == "all":
        await safe_edit_or_send(
            target,
            t("orders_empty", lang),
            reply_markup=buyer_orders_empty_kb(lang=lang),
        )
        return

    filter_label = tb(f"ord_filter_{norm_status}", lang)
    if total == 0:
        text = tb("orders_filter_empty", lang, filter_label=filter_label)
    else:
        text = tb(
            "orders_paginated_title",
            lang,
            total=total,
            filter_label=filter_label,
            page=clamped_page + 1,
            total_pages=total_pages,
        )
    await safe_edit_or_send(
        target,
        text,
        reply_markup=buyer_orders_list_kb(
            orders,
            status=norm_status,
            page=clamped_page,
            total_pages=total_pages,
            lang=lang,
        ),
    )


@router.callback_query(F.data == "buyer:noop")
async def cb_buyer_noop(callback: CallbackQuery) -> None:
    await callback.answer()


@router.message(F.text.in_(BTNS_ORDERS))
async def msg_orders(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    await state.clear()
    await _show_user_orders(message, session, db_user, lang, status="all", page=0)


@router.callback_query(F.data == "orders:list")
async def cb_orders_list(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    await state.clear()
    await callback.answer()
    await _show_user_orders(callback, session, db_user, lang, status="all", page=0)


@router.callback_query(F.data.startswith("orders:p:"))
async def cb_orders_paginated(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 4:
        await callback.answer(tb("invalid_action", lang), show_alert=True)
        return
    raw_status = parts[2].strip().lower()
    page = _parse_int(parts[3])
    if page is None:
        await callback.answer(tb("invalid_action", lang), show_alert=True)
        return

    await state.clear()
    await callback.answer()
    await _show_user_orders(
        callback,
        session,
        db_user,
        lang,
        status=raw_status,
        page=page,
    )


@router.callback_query(F.data == "orders:search")
async def cb_orders_search_start(callback: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.set_state(BuyerOrderStates.searching_code)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        tb("order_search_prompt", lang),
        reply_markup=cancel_inline_kb("orders:list", lang=lang),
    )


@router.message(BuyerOrderStates.searching_code)
async def msg_orders_search_exec(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    raw_code = (message.text or "").strip()
    if not raw_code:
        await message.answer(
            tb("order_search_empty", lang),
            reply_markup=cancel_inline_kb("orders:list", lang=lang),
        )
        return

    order = await get_order_by_code(session, raw_code)
    if order is None or order.user_id != db_user.id:
        await message.answer(
            tb("order_search_not_found", lang, code=esc(raw_code)),
            reply_markup=cancel_inline_kb("orders:list", lang=lang),
        )
        return

    await state.clear()
    text, has_payload = _format_order_detail(order, lang)
    await message.answer(
        text,
        reply_markup=_build_order_detail_kb(order, has_digital_payload=has_payload, lang=lang),
    )


@router.callback_query(F.data.startswith("ord:reorder:"))
async def cb_order_reorder(
    callback: CallbackQuery, session: AsyncSession, db_user: User, lang: str
) -> None:
    parts = (callback.data or "").split(":")
    order_id = _parse_positive_int(parts[2]) if len(parts) == 3 else None
    if order_id is None:
        await callback.answer(tb("invalid_action", lang), show_alert=True)
        return

    order = await get_order_by_id(session, order_id)
    if order is None or order.user_id != db_user.id:
        await callback.answer(t("order_not_found", lang), show_alert=True)
        return

    added_lines: list[str] = []
    skipped_lines: list[str] = []

    for it in order.items:
        if it.product_id is None:
            skipped_lines.append(
                f"• {esc(it.product_name)} ({tb('reorder_reason_unavailable', lang)})"
            )
            continue

        pws = await get_product_with_stock(session, it.product_id)
        if pws is None or not pws.product.is_active:
            skipped_lines.append(
                f"• {esc(it.product_name)} ({tb('reorder_reason_unavailable', lang)})"
            )
            continue

        if pws.is_digital and pws.available_stock <= 0:
            skipped_lines.append(
                f"• {esc(pws.product.name)} ({tb('reorder_reason_oos', lang)})"
            )
            continue

        try:
            cart_item = await add_to_cart(
                session, db_user.id, it.product_id, quantity=max(1, int(it.quantity))
            )
        except ValueError:
            skipped_lines.append(
                f"• {esc(pws.product.name)} ({tb('reorder_reason_oos', lang)})"
            )
            continue

        if pws.is_digital and cart_item.quantity < it.quantity:
            added_lines.append(
                f"• <b>{esc(pws.product.name)}</b> "
                f"(<i>{tb('reorder_qty_clamped', lang, qty=cart_item.quantity)}</i>)"
            )
        else:
            added_lines.append(
                f"• <b>{esc(pws.product.name)}</b> ×{cart_item.quantity}"
            )

    if not added_lines:
        await callback.answer(tb("reorder_none_available_alert", lang), show_alert=True)
        return

    await callback.answer(tb("reorder_added_alert", lang, count=len(added_lines)))
    skipped_block = (
        tb("reorder_skipped_block", lang, skipped_lines="\n".join(skipped_lines))
        if skipped_lines
        else ""
    )
    summary_text = tb(
        "reorder_summary_title",
        lang,
        code=esc(order.order_code),
        added_lines="\n".join(added_lines),
        skipped_block=skipped_block,
    )
    await safe_edit_or_send(
        callback,
        summary_text,
        reply_markup=buyer_reorder_result_kb(order.id, lang=lang),
    )


@router.callback_query(F.data.regexp(r"^ord:\d+$"))
async def cb_order_detail(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    order_id = _parse_positive_int((callback.data or "").split(":")[1])
    if order_id is None:
        await callback.answer(tb("invalid_action", lang), show_alert=True)
        return

    order = await get_order_by_id(session, order_id)
    if order is None or order.user_id != db_user.id:
        await callback.answer(t("order_not_found", lang), show_alert=True)
        return

    if await state.get_state() == BuyerOrderStates.searching_code.state:
        await state.clear()

    await callback.answer()
    text, has_payload = _format_order_detail(order, lang)
    await safe_edit_or_send(
        callback,
        text,
        reply_markup=_build_order_detail_kb(order, has_digital_payload=has_payload, lang=lang),
    )


@router.callback_query(F.data.startswith("ordtxt:"))
async def cb_order_download_txt(
    callback: CallbackQuery, session: AsyncSession, db_user: User, lang: str
) -> None:
    parts = (callback.data or "").split(":")
    order_id = _parse_positive_int(parts[1]) if len(parts) == 2 else None
    if order_id is None:
        await callback.answer(tb("invalid_action", lang), show_alert=True)
        return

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
