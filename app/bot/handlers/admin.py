from __future__ import annotations

import io
import sqlite3
import tempfile
from pathlib import Path

from aiogram import F, Router
from aiogram.filters import BaseFilter, Command
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.tickets import format_ticket_thread
from app.bot.i18n.admin import ta
from app.bot.keyboards import (
    BTNS_ADMIN,
    admin_coupons_kb,
    admin_deposit_action_kb,
    admin_deposits_list_kb,
    admin_home_kb,
    admin_manual_order_kb,
    admin_orders_list_kb,
    admin_product_manage_kb,
    admin_products_kb,
    admin_settings_kb,
    admin_stock_clear_confirm_kb,
    admin_user_manage_kb,
    admin_users_hub_kb,
    admin_users_list_kb,
    cancel_inline_kb,
    ticket_detail_kb,
)
from app.bot.notifications import (
    notify_deposit_approved,
    notify_deposit_rejected,
    notify_order_fulfilled,
    notify_order_refunded,
    notify_restock_available,
    notify_ticket_reply_to_user,
    notify_user,
)
from app.bot.states import AdminStates
from app.bot.utils import (
    build_text_document,
    esc,
    fmt_dt,
    fmt_vnd,
    is_admin_tg,
    product_type_label,
    safe_edit_or_send,
    status_badge,
)
from app.config import get_settings
from app.i18n import normalize_lang, t
from app.models import Category, Deposit, Order, Product, User
from app.services.broadcast_service import send_broadcast
from app.services.catalog_service import (
    create_category,
    create_product,
    delete_category,
    delete_product,
    get_product_with_stock,
    list_categories,
    list_products,
    update_category,
    update_product,
)
from app.services.coupon_service import (
    CouponError,
    create_coupon,
    delete_coupon,
    list_coupons,
    toggle_coupon,
)
from app.services.engagement_service import pop_restock_subscribers
from app.services.order_service import (
    OrderError,
    fulfill_manual_order,
    get_order_by_code,
    get_order_by_id,
    list_orders,
    list_user_orders,
    mark_order_processing,
    refund_order,
)
from app.services.payment_service import (
    approve_deposit,
    list_deposits,
    reject_deposit,
)
from app.services.settings_service import get_all_settings, set_setting
from app.services.stats_service import get_dashboard_stats
from app.services.stock_service import (
    bulk_import_stock,
    clear_available_stock,
    export_available_stock,
)
from app.services.ticket_service import (
    add_ticket_message,
    close_ticket,
    get_ticket_by_id,
    list_tickets,
)
from app.services.user_service import (
    adjust_user_points,
    adjust_wallet_balance,
    find_user_by_query,
    get_user_by_id,
    get_wallet_history,
    list_users,
    set_user_ban,
)

ORDERS_PAGE_SIZE = 8
PRODS_PAGE_SIZE = 10
USERS_PAGE_SIZE = 10
DEPS_PAGE_SIZE = 8

ALLOWED_ORDER_FILTERS = ("all", "pending", "processing", "completed", "refunded")
ALLOWED_DEPOSIT_FILTERS = ("pending", "all", "approved", "rejected")


class AdminFilter(BaseFilter):
    async def __call__(self, event: Message | CallbackQuery) -> bool:
        user = event.from_user
        return bool(user and is_admin_tg(user.id))


router = Router(name="admin")
router.message.filter(AdminFilter())
router.callback_query.filter(AdminFilter())


# --- Internal Helpers ---

def _cb_part(data: str | None, idx: int) -> str | None:
    if not data:
        return None
    parts = data.split(":")
    return parts[idx] if 0 <= idx < len(parts) else None


def _parse_int(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _back_btn_kb(text: str, callback_data: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=text, callback_data=callback_data))
    return kb.as_markup()


def _format_user_label(user: User | None, fallback_uid: int) -> str:
    if user is None:
        return f"U#{fallback_uid}"
    if user.username:
        return f"{user.full_name} (@{user.username})"
    return user.full_name or f"U#{fallback_uid}"


def _format_admin_order_detail(order: Order, lang: str = "vi") -> tuple[str, bool]:
    u = order.user
    ulabel = _format_user_label(u, order.user_id)
    tg_id = str(u.tg_id) if u else ""

    item_lines: list[str] = []
    digital_chunks: list[str] = []
    total_digital_lines = 0
    for it in order.items:
        item_lines.append(
            f"• {esc(it.product_name)} ×{it.quantity} ({fmt_vnd(it.line_total, lang)})"
        )
        if it.delivered_payload:
            lines = it.delivered_payload.splitlines()
            total_digital_lines += len(lines)
            digital_chunks.append(f"[{it.product_name}]\n{it.delivered_payload}")

    otype = (
        ta("ord_type_mixed", lang)
        if order.order_type == "mixed"
        else product_type_label(order.order_type, lang)
    )
    completed_line = (
        ta("ord_completed_line", lang, dt=fmt_dt(order.completed_at))
        if order.completed_at
        else ""
    )
    disc_line = (
        ta("ord_disc_line", lang, amt=fmt_vnd(order.discount_amount, lang))
        if order.discount_amount > 0
        else ""
    )
    delivery_block = ""
    if order.delivery_note:
        dnote = order.delivery_note[:800]
        if len(order.delivery_note) > 800:
            dnote += "…"
        delivery_block = ta("ord_delivery_block", lang, note=esc(dnote))

    has_digital = bool(digital_chunks)
    digital_block = ""
    if has_digital:
        joined = "\n\n".join(digital_chunks)
        if len(joined) <= 1000 and total_digital_lines <= 12:
            digital_block = ta(
                "ord_digital_inline",
                lang,
                lines=total_digital_lines,
                payload=esc(joined),
            )
        else:
            digital_block = ta("ord_digital_summary", lang, lines=total_digital_lines)

    cnote_raw = (order.customer_note or "").strip()
    if len(cnote_raw) > 600:
        cnote_raw = cnote_raw[:600] + "…"

    text = ta(
        "ord_detail",
        lang,
        code=esc(order.order_code),
        status=status_badge(order.status, lang),
        otype=otype,
        user_label=esc(ulabel),
        tg_id=tg_id,
        created_at=fmt_dt(order.created_at),
        completed_line=completed_line,
        items="\n".join(item_lines) or "-",
        total=fmt_vnd(order.total_amount, lang),
        disc_line=disc_line,
        customer_note=esc(cnote_raw or ta("none_val", lang)),
        delivery_block=delivery_block,
        digital_block=digital_block,
    )
    return text, has_digital


def _format_admin_user_card(user: User, lang: str = "vi") -> str:
    status_txt = ta("user_status_banned", lang) if user.is_banned else ta("user_status_active", lang)
    if user.is_banned and user.ban_reason:
        status_txt += f" ({esc(user.ban_reason)})"
    return ta(
        "user_card",
        lang,
        uid=user.id,
        name=esc(user.full_name),
        username=esc(user.username or "none"),
        tg_id=user.tg_id,
        ulang=esc((user.language or "vi").upper()),
        balance=fmt_vnd(user.balance, lang),
        deposited=fmt_vnd(user.total_deposited, lang),
        spent=fmt_vnd(user.total_spent, lang),
        points=f"{int(user.points):,}",
        total_points=f"{int(user.total_points_earned):,}",
        created_at=fmt_dt(user.created_at),
        status=status_txt,
    )


async def _show_admin_home(
    target: Message | CallbackQuery, session: AsyncSession, lang: str = "vi"
) -> None:
    stats = await get_dashboard_stats(session)
    cfg = get_settings()
    text = ta(
        "home_text",
        lang,
        rev_today=fmt_vnd(stats["revenue_today"], lang),
        orders_today=stats["orders_today"],
        rev_30d=fmt_vnd(stats["revenue_30d"], lang),
        dep_today=fmt_vnd(stats["deposits_today"], lang),
        total_users=stats["total_users"],
        new_users_today=stats["new_users_today"],
        pending_orders=stats["pending_orders"],
        pending_deposits=stats["pending_deposits"],
        open_tickets=stats["open_tickets"],
    )
    kb = admin_home_kb(
        pending_orders=stats["pending_orders"],
        pending_deposits=stats["pending_deposits"],
        open_tickets=stats["open_tickets"],
        web_url=cfg.normalized_base_url,
        lang=lang,
    )
    await safe_edit_or_send(target, text, reply_markup=kb)


@router.message(Command("admin"))
@router.message(F.text.in_(BTNS_ADMIN))
async def cmd_admin(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    await _show_admin_home(message, session, lang=lang)


@router.callback_query(F.data == "adm:home")
async def cb_admin_home(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    await callback.answer()
    await _show_admin_home(callback, session, lang=lang)


@router.callback_query(F.data == "adm:noop")
async def cb_admin_noop(callback: CallbackQuery) -> None:
    await callback.answer()


# --- Detailed Stats ---

@router.callback_query(F.data == "adm:stats")
async def cb_admin_stats(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    await callback.answer()
    st = await get_dashboard_stats(session)
    top_lines = "\n".join(
        ta(
            "stats_top_row",
            lang,
            idx=i,
            name=esc(p["name"]),
            qty=p["qty"],
            rev=fmt_vnd(p["revenue"], lang),
        )
        for i, p in enumerate(st["top_products"], start=1)
    ) or ta("stats_no_data", lang)

    low_lines = "\n".join(
        ta("stats_low_row", lang, name=esc(pws.product.name), stock=pws.available_stock)
        for pws in st["low_stock"]
    ) or ta("stats_stock_ok", lang)

    text = ta(
        "stats_text",
        lang,
        rev_today=fmt_vnd(st["revenue_today"], lang),
        orders_today=st["orders_today"],
        rev_7d=fmt_vnd(st["revenue_7d"], lang),
        rev_30d=fmt_vnd(st["revenue_30d"], lang),
        rev_total=fmt_vnd(st["revenue_total"], lang),
        orders_total=st["orders_total"],
        total_wallet=fmt_vnd(st["total_wallet_balance"], lang),
        top_lines=top_lines,
        low_lines=low_lines,
    )
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=ta("kb_refresh", lang), callback_data="adm:stats"))
    kb.row(InlineKeyboardButton(text=ta("kb_home", lang), callback_data="adm:home"))
    await safe_edit_or_send(callback, text, reply_markup=kb.as_markup())


# --- Database Backup ---

async def _send_db_backup(target: Message | CallbackQuery, lang: str = "vi") -> None:
    cfg = get_settings()
    msg_obj = target.message if isinstance(target, CallbackQuery) else target
    if not cfg.is_sqlite or ":memory:" in cfg.database_url:
        if msg_obj:
            await msg_obj.answer(ta("backup_pg_info", lang))
        return

    db_rel = cfg.database_url.split(":///", 1)[1]
    src_path = Path(db_rel)
    if not src_path.exists():
        if msg_obj:
            await msg_obj.answer(ta("backup_not_found", lang))
        return

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    try:
        src_conn = sqlite3.connect(str(src_path))
        dst_conn = sqlite3.connect(str(tmp_path))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()

        if msg_obj:
            await msg_obj.answer_document(
                FSInputFile(str(tmp_path), filename="shop_backup.db"),
                caption=ta("backup_caption", lang),
            )
    finally:
        tmp_path.unlink(missing_ok=True)


@router.message(Command("backup"))
async def cmd_backup(message: Message, lang: str = "vi") -> None:
    await _send_db_backup(message, lang=lang)


@router.callback_query(F.data == "adm:backup")
async def cb_backup(callback: CallbackQuery, lang: str = "vi") -> None:
    await callback.answer(ta("backup_preparing", lang))
    await _send_db_backup(callback, lang=lang)


# --- Orders Hub, Pending Manual Orders, Lookup & Actions ---

async def _render_admin_orders_hub(
    target: CallbackQuery | Message,
    session: AsyncSession,
    status: str = "all",
    page: int = 0,
    lang: str = "vi",
) -> None:
    if status not in ALLOWED_ORDER_FILTERS:
        status = "all"
    page = max(0, page)
    db_status = None if status == "all" else status

    orders, total = await list_orders(
        session,
        status=db_status,
        limit=ORDERS_PAGE_SIZE,
        offset=page * ORDERS_PAGE_SIZE,
    )
    total_pages = max(1, (total + ORDERS_PAGE_SIZE - 1) // ORDERS_PAGE_SIZE)
    if page >= total_pages:
        page = total_pages - 1
        orders, total = await list_orders(
            session,
            status=db_status,
            limit=ORDERS_PAGE_SIZE,
            offset=page * ORDERS_PAGE_SIZE,
        )

    filter_label = ta(f"ord_filter_{status}", lang)
    if total == 0:
        text = ta("orders_hub_empty", lang, filter_label=filter_label)
    else:
        text = ta(
            "orders_hub_title",
            lang,
            filter_label=filter_label,
            total=total,
            page=page + 1,
            total_pages=total_pages,
        )
    kb = admin_orders_list_kb(
        orders,
        status=status,
        page=page,
        total_pages=total_pages,
        lang=lang,
    )
    await safe_edit_or_send(target, text, reply_markup=kb)


@router.callback_query(F.data.startswith("adm:orders:"))
async def cb_admin_orders_hub(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    status = _cb_part(callback.data, 2) or "all"
    page = _parse_int(_cb_part(callback.data, 3)) or 0
    await callback.answer()
    await _render_admin_orders_hub(callback, session, status=status, page=page, lang=lang)


@router.callback_query(F.data == "adm:ord_search")
async def cb_admin_order_search_start(
    callback: CallbackQuery, state: FSMContext, lang: str = "vi"
) -> None:
    await state.set_state(AdminStates.search_order)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        ta("ord_search_prompt", lang),
        reply_markup=cancel_inline_kb("adm:orders:all:0", lang=lang),
    )


@router.message(AdminStates.search_order)
async def msg_admin_order_search_exec(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    code = (message.text or "").strip()
    if not code:
        await message.answer(
            ta("empty_input", lang),
            reply_markup=cancel_inline_kb("adm:orders:all:0", lang=lang),
        )
        return
    order = await get_order_by_code(session, code)
    if order is None:
        await message.answer(
            ta("ord_search_not_found", lang, code=esc(code)),
            reply_markup=cancel_inline_kb("adm:orders:all:0", lang=lang),
        )
        return
    await state.clear()
    text, has_digital = _format_admin_order_detail(order, lang=lang)
    await message.answer(
        text,
        reply_markup=admin_manual_order_kb(
            order.id,
            order.status,
            has_digital_payload=has_digital,
            user_id=order.user_id,
            lang=lang,
        ),
    )


@router.callback_query(F.data == "adm:pending_orders")
async def cb_pending_orders(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    await callback.answer()
    pend, _ = await list_orders(session, status="pending", limit=20)
    proc, _ = await list_orders(session, status="processing", limit=20)
    orders = pend + proc
    kb = InlineKeyboardBuilder()
    if not orders:
        kb.row(InlineKeyboardButton(text=ta("kb_all_orders", lang), callback_data="adm:orders:all:0"))
        kb.row(InlineKeyboardButton(text=ta("kb_home", lang), callback_data="adm:home"))
        await safe_edit_or_send(
            callback, ta("pending_orders_empty", lang), reply_markup=kb.as_markup()
        )
        return
    for o in orders[:20]:
        icon = "⏳" if o.status == "pending" else "⚙️"
        kb.row(
            InlineKeyboardButton(
                text=f"{icon} {o.order_code} • {fmt_vnd(o.total_amount, lang)}",
                callback_data=f"adm:ord:{o.id}",
            )
        )
    kb.row(
        InlineKeyboardButton(text=ta("kb_all_orders", lang), callback_data="adm:orders:all:0"),
        InlineKeyboardButton(text=ta("kb_home", lang), callback_data="adm:home"),
    )
    await safe_edit_or_send(
        callback,
        ta("pending_orders_title", lang, count=len(orders)),
        reply_markup=kb.as_markup(),
    )


async def _render_admin_order_detail(
    target: CallbackQuery | Message, order: Order, lang: str = "vi"
) -> None:
    text, has_digital = _format_admin_order_detail(order, lang=lang)
    await safe_edit_or_send(
        target,
        text,
        reply_markup=admin_manual_order_kb(
            order.id,
            order.status,
            has_digital_payload=has_digital,
            user_id=order.user_id,
            lang=lang,
        ),
    )


@router.callback_query(F.data.startswith("adm:ord:"))
async def cb_admin_order_detail(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    oid = _parse_int(_cb_part(callback.data, 2))
    if oid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    order = await get_order_by_id(session, oid)
    if order is None:
        await callback.answer(ta("ord_not_found", lang), show_alert=True)
        return
    await callback.answer()
    await _render_admin_order_detail(callback, order, lang=lang)


@router.callback_query(F.data.startswith("adm:ord_txt:"))
async def cb_admin_order_export_txt(
    callback: CallbackQuery, session: AsyncSession, lang: str = "vi"
) -> None:
    oid = _parse_int(_cb_part(callback.data, 2))
    if oid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    order = await get_order_by_id(session, oid)
    if order is None:
        await callback.answer(ta("ord_not_found", lang), show_alert=True)
        return
    chunks = [
        f"=== {it.product_name} (x{it.quantity}) ===\n{it.delivered_payload}"
        for it in order.items
        if it.delivered_payload
    ]
    if not chunks:
        await callback.answer(ta("ord_no_txt", lang), show_alert=True)
        return
    await callback.answer(ta("ord_exporting_txt", lang))
    doc = build_text_document(f"{order.order_code}.txt", "\n\n".join(chunks))
    if callback.message:
        await callback.message.answer_document(
            doc, caption=ta("ord_txt_caption", lang, code=esc(order.order_code))
        )


@router.callback_query(F.data.startswith("adm:ord_proc:"))
async def cb_admin_order_proc(
    callback: CallbackQuery, session: AsyncSession, lang: str = "vi"
) -> None:
    oid = _parse_int(_cb_part(callback.data, 2))
    if oid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    try:
        order = await mark_order_processing(session, oid, handled_by=callback.from_user.id)
    except OrderError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer(ta("ord_proc_ok", lang))
    if callback.bot and order.user:
        await notify_user(
            callback.bot,
            order.user.tg_id,
            t("notif_order_processing", order.user.language, code=esc(order.order_code)),
        )
    await _render_admin_order_detail(callback, order, lang=lang)


@router.callback_query(F.data.startswith("adm:ord_done:"))
async def cb_admin_order_done_start(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    oid = _parse_int(_cb_part(callback.data, 2))
    if oid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    order = await get_order_by_id(session, oid)
    if order is None:
        await callback.answer(ta("ord_not_found", lang), show_alert=True)
        return
    await state.set_state(AdminStates.fulfill_order)
    await state.update_data(target_order_id=oid)
    await callback.answer()
    if callback.message:
        await callback.message.answer(
            ta("ord_done_prompt", lang),
            reply_markup=cancel_inline_kb(f"adm:ord:{oid}", lang=lang),
        )


@router.message(AdminStates.fulfill_order)
async def msg_admin_order_done_exec(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    note = (message.text or "").strip()
    if not note:
        await message.answer(ta("ord_done_empty", lang))
        return
    data = await state.get_data()
    oid = int(data.get("target_order_id", 0))
    try:
        order = await fulfill_manual_order(
            session, oid, note, handled_by=message.from_user.id  # type: ignore[union-attr]
        )
        await state.clear()
        if order.user:
            await notify_order_fulfilled(
                message.bot,
                user_tg_id=order.user.tg_id,
                order_code=order.order_code,
                delivery_note=note,
                user_lang=order.user.language,
            )
        await message.answer(
            ta("ord_done_ok", lang, code=esc(order.order_code)),
            reply_markup=_back_btn_kb(ta("kb_back", lang), f"adm:ord:{order.id}"),
        )
    except OrderError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")


@router.callback_query(F.data.startswith("adm:ord_refund:"))
async def cb_admin_order_refund_start(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    oid = _parse_int(_cb_part(callback.data, 2))
    if oid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    order = await get_order_by_id(session, oid)
    if order is None:
        await callback.answer(ta("ord_not_found", lang), show_alert=True)
        return
    await state.set_state(AdminStates.refund_order)
    await state.update_data(target_order_id=oid)
    await callback.answer()
    if callback.message:
        await callback.message.answer(
            ta("ord_refund_prompt", lang),
            reply_markup=cancel_inline_kb(f"adm:ord:{oid}", lang=lang),
        )


@router.message(AdminStates.refund_order)
async def msg_admin_order_refund_exec(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    reason = (message.text or "").strip() or ta("ord_refund_default_reason", lang)
    data = await state.get_data()
    oid = int(data.get("target_order_id", 0))
    try:
        order, user = await refund_order(
            session, oid, reason=reason, handled_by=message.from_user.id  # type: ignore[union-attr]
        )
        await state.clear()
        await notify_order_refunded(
            message.bot,
            user_tg_id=user.tg_id,
            order_code=order.order_code,
            amount=order.total_amount,
            reason=reason,
            new_balance=user.balance,
            user_lang=user.language,
        )
        await message.answer(
            ta("ord_refund_ok", lang, amt=fmt_vnd(order.total_amount, lang), code=esc(order.order_code)),
            reply_markup=_back_btn_kb(ta("kb_back", lang), f"adm:ord:{order.id}"),
        )
    except OrderError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")


# --- Deposits Hub, Detail, Exact/Custom Approve & Reject ---

async def _render_admin_deps(
    target: CallbackQuery | Message,
    session: AsyncSession,
    status: str = "pending",
    page: int = 0,
    lang: str = "vi",
) -> None:
    if status not in ALLOWED_DEPOSIT_FILTERS:
        status = "pending"
    page = max(0, page)
    db_status = None if status == "all" else status

    deps, total = await list_deposits(
        session,
        status=db_status,
        limit=DEPS_PAGE_SIZE,
        offset=page * DEPS_PAGE_SIZE,
    )
    total_pages = max(1, (total + DEPS_PAGE_SIZE - 1) // DEPS_PAGE_SIZE)
    if page >= total_pages:
        page = total_pages - 1
        deps, total = await list_deposits(
            session,
            status=db_status,
            limit=DEPS_PAGE_SIZE,
            offset=page * DEPS_PAGE_SIZE,
        )

    filter_label = ta(f"dep_filter_{status}", lang)
    if total == 0:
        text = ta("deps_list_empty", lang, filter_label=filter_label)
    else:
        text = ta(
            "deps_list_title",
            lang,
            filter_label=filter_label,
            total=total,
            page=page + 1,
            total_pages=total_pages,
        )
    await safe_edit_or_send(
        target,
        text,
        reply_markup=admin_deposits_list_kb(
            deps, status=status, page=page, total_pages=total_pages, lang=lang
        ),
    )


@router.callback_query(F.data == "adm:pending_deposits")
async def cb_pending_deposits(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    await callback.answer()
    await _render_admin_deps(callback, session, status="pending", page=0, lang=lang)


@router.callback_query(F.data.startswith("adm:deps:"))
async def cb_admin_deps_list(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    status = _cb_part(callback.data, 2) or "pending"
    page = _parse_int(_cb_part(callback.data, 3)) or 0
    await callback.answer()
    await _render_admin_deps(callback, session, status=status, page=page, lang=lang)


@router.callback_query(F.data.startswith("adm:dep_view:"))
async def cb_admin_dep_view(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    did = _parse_int(_cb_part(callback.data, 2))
    if did is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    dep = await session.get(Deposit, did)
    if dep is None:
        await callback.answer(ta("dep_not_found", lang), show_alert=True)
        return
    await callback.answer()
    user = await get_user_by_id(session, dep.user_id)
    ulabel = _format_user_label(user, dep.user_id)
    tg_id = str(user.tg_id) if user else ""

    actual_line = (
        ta("dep_actual_line", lang, amt=fmt_vnd(dep.actual_amount, lang))
        if dep.actual_amount is not None
        else ""
    )
    processed_line = (
        ta("dep_processed_line", lang, dt=fmt_dt(dep.processed_at))
        if dep.processed_at
        else ""
    )
    dep_note_raw = (dep.note or "").strip()
    if len(dep_note_raw) > 300:
        dep_note_raw = dep_note_raw[:300] + "…"
    text = ta(
        "dep_detail",
        lang,
        code=esc(dep.deposit_code),
        user_label=esc(ulabel),
        tg_id=tg_id,
        amount=fmt_vnd(dep.amount, lang),
        actual_line=actual_line,
        method=esc((dep.method or "vietqr").upper()),
        status=status_badge(dep.status, lang),
        created_at=fmt_dt(dep.created_at),
        processed_line=processed_line,
        receipt_flag=ta("dep_has_receipt", lang) if dep.receipt_file_id else ta("dep_no_receipt", lang),
        note=esc(dep_note_raw or ta("none_val", lang)),
    )
    if dep.status == "pending":
        kb = admin_deposit_action_kb(dep.id, lang=lang, back_cb="adm:deps:pending:0")
    else:
        kb_b = InlineKeyboardBuilder()
        kb_b.row(
            InlineKeyboardButton(
                text=ta("kb_ord_view_user", lang), callback_data=f"adm:u_view:{dep.user_id}"
            )
        )
        kb_b.row(
            InlineKeyboardButton(text=ta("kb_dep_back_list", lang), callback_data="adm:deps:all:0")
        )
        kb = kb_b.as_markup()

    if dep.receipt_file_id and callback.message and len(text) <= 1024:
        try:
            await callback.message.answer_photo(
                photo=dep.receipt_file_id, caption=text, reply_markup=kb
            )
            return
        except Exception:
            pass
    await safe_edit_or_send(callback, text, reply_markup=kb)


@router.callback_query(F.data.startswith("adm:dep_ok:"))
async def cb_admin_dep_approve(
    callback: CallbackQuery, session: AsyncSession, lang: str = "vi"
) -> None:
    did = _parse_int(_cb_part(callback.data, 2))
    if did is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    try:
        dep, user, changed = await approve_deposit(
            session, did, approved_by=callback.from_user.id, method="manual"
        )
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    if not changed:
        await callback.answer(ta("dep_already_processed", lang), show_alert=True)
        return

    await callback.answer(ta("dep_approve_alert", lang))
    ulabel = _format_user_label(user, dep.user_id)
    credited = dep.actual_amount or dep.amount
    await notify_deposit_approved(
        callback.bot,
        user_tg_id=user.tg_id,
        user_label=ulabel,
        deposit_code=dep.deposit_code,
        credited_amount=credited,
        new_balance=user.balance,
        method="manual",
        user_lang=user.language,
    )
    if callback.message:
        await callback.message.answer(
            ta(
                "dep_approve_msg",
                lang,
                code=esc(dep.deposit_code),
                amt=fmt_vnd(credited, lang),
                balance=fmt_vnd(user.balance, lang),
            ),
            reply_markup=_back_btn_kb(ta("kb_dep_back_list", lang), "adm:deps:pending:0"),
        )


@router.callback_query(F.data.startswith("adm:dep_custom:"))
async def cb_admin_dep_custom_start(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    did = _parse_int(_cb_part(callback.data, 2))
    if did is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    dep = await session.get(Deposit, did)
    if dep is None:
        await callback.answer(ta("dep_not_found", lang), show_alert=True)
        return
    if dep.status != "pending":
        await callback.answer(ta("dep_already_processed", lang), show_alert=True)
        return
    await state.set_state(AdminStates.approve_deposit_custom_amount)
    await state.update_data(target_deposit_id=did)
    await callback.answer()
    prompt = ta(
        "dep_custom_prompt",
        lang,
        code=esc(dep.deposit_code),
        declared=fmt_vnd(dep.amount, lang),
    )
    if callback.message:
        await callback.message.answer(
            prompt, reply_markup=cancel_inline_kb(f"adm:dep_view:{did}", lang=lang)
        )


@router.message(AdminStates.approve_deposit_custom_amount)
async def msg_admin_dep_custom_exec(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    raw = (message.text or "").strip()
    parts = raw.split(maxsplit=1)
    if not parts:
        await message.answer(ta("dep_custom_invalid", lang))
        return
    cleaned_num = parts[0].replace(".", "").replace(",", "").lstrip("+")
    if not cleaned_num.isdigit() or int(cleaned_num) <= 0:
        await message.answer(ta("dep_custom_invalid", lang))
        return
    actual_amount = int(cleaned_num)
    custom_note = parts[1].strip() if len(parts) > 1 else None

    data = await state.get_data()
    did = int(data.get("target_deposit_id", 0))
    try:
        dep, user, changed = await approve_deposit(
            session,
            did,
            actual_amount=actual_amount,
            approved_by=message.from_user.id if message.from_user else None,
            method="manual",
            note=custom_note,
        )
    except ValueError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")
        return

    await state.clear()
    if not changed:
        await message.answer(ta("dep_already_processed", lang))
        return

    ulabel = _format_user_label(user, dep.user_id)
    credited = dep.actual_amount or actual_amount
    await notify_deposit_approved(
        message.bot,
        user_tg_id=user.tg_id,
        user_label=ulabel,
        deposit_code=dep.deposit_code,
        credited_amount=credited,
        new_balance=user.balance,
        method="manual",
        user_lang=user.language,
    )
    await message.answer(
        ta(
            "dep_approve_msg",
            lang,
            code=esc(dep.deposit_code),
            amt=fmt_vnd(credited, lang),
            balance=fmt_vnd(user.balance, lang),
        ),
        reply_markup=_back_btn_kb(ta("kb_dep_back_list", lang), "adm:deps:pending:0"),
    )


@router.callback_query(F.data.startswith("adm:dep_no:"))
async def cb_admin_dep_reject_start(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    did = _parse_int(_cb_part(callback.data, 2))
    if did is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    dep = await session.get(Deposit, did)
    if dep is None:
        await callback.answer(ta("dep_not_found", lang), show_alert=True)
        return
    if dep.status != "pending":
        await callback.answer(ta("dep_already_processed", lang), show_alert=True)
        return
    await state.set_state(AdminStates.reject_deposit_reason)
    await state.update_data(target_deposit_id=did)
    await callback.answer()
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text=ta("kb_dep_reject_fast", lang), callback_data=f"adm:dep_no_fast:{did}"
        )
    )
    kb.row(InlineKeyboardButton(text=ta("kb_cancel", lang), callback_data=f"adm:dep_view:{did}"))
    if callback.message:
        await callback.message.answer(
            ta("dep_reject_prompt", lang, code=esc(dep.deposit_code)),
            reply_markup=kb.as_markup(),
        )


@router.message(AdminStates.reject_deposit_reason)
async def msg_admin_dep_reject_exec(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    raw = (message.text or "").strip()
    reason = (
        ta("dep_reject_default_reason", lang)
        if (not raw or raw == "-")
        else raw[:450]
    )
    data = await state.get_data()
    did = int(data.get("target_deposit_id", 0))
    try:
        dep, user, changed = await reject_deposit(
            session,
            did,
            approved_by=message.from_user.id if message.from_user else None,
            note=reason,
        )
    except ValueError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")
        return

    await state.clear()
    if not changed:
        await message.answer(ta("dep_already_processed", lang))
        return

    await notify_deposit_rejected(
        message.bot,
        user_tg_id=user.tg_id,
        deposit_code=dep.deposit_code,
        reason=dep.note or reason,
        user_lang=user.language,
    )
    await message.answer(
        ta("dep_reject_msg", lang, code=esc(dep.deposit_code), reason=esc(dep.note or reason)),
        reply_markup=_back_btn_kb(ta("kb_dep_back_list", lang), "adm:deps:pending:0"),
    )


@router.callback_query(F.data.startswith("adm:dep_no_fast:"))
async def cb_admin_dep_reject_fast(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    did = _parse_int(_cb_part(callback.data, 2))
    if did is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    reason = ta("dep_reject_default_reason", lang)
    try:
        dep, user, changed = await reject_deposit(
            session, did, approved_by=callback.from_user.id, note=reason
        )
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    if not changed:
        await callback.answer(ta("dep_already_processed", lang), show_alert=True)
        return
    await callback.answer(ta("dep_reject_alert", lang))
    await notify_deposit_rejected(
        callback.bot,
        user_tg_id=user.tg_id,
        deposit_code=dep.deposit_code,
        reason=dep.note or reason,
        user_lang=user.language,
    )
    if callback.message:
        await callback.message.answer(
            ta("dep_reject_msg", lang, code=esc(dep.deposit_code), reason=esc(dep.note or reason)),
            reply_markup=_back_btn_kb(ta("kb_dep_back_list", lang), "adm:deps:pending:0"),
        )


# --- Categories Management ---

async def _render_admin_cats(
    target: CallbackQuery | Message, session: AsyncSession, lang: str = "vi"
) -> None:
    cats = await list_categories(session, active_only=False)
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=ta("kb_cat_add", lang), callback_data="adm:cat_add"))
    for c, cnt in cats:
        vis = "🟢" if c.is_active else "🔴"
        kb.row(
            InlineKeyboardButton(
                text=f"{vis} {c.emoji} {c.name} ({cnt})",
                callback_data=f"adm:cat_toggle:{c.id}",
            ),
            InlineKeyboardButton(text="✏️", callback_data=f"adm:cat_edit:{c.id}"),
            InlineKeyboardButton(text="🗑️", callback_data=f"adm:cat_del:{c.id}"),
        )
    kb.row(InlineKeyboardButton(text=ta("kb_home", lang), callback_data="adm:home"))
    await safe_edit_or_send(target, ta("cats_title", lang), reply_markup=kb.as_markup())


@router.callback_query(F.data == "adm:cats")
async def cb_admin_cats(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    await callback.answer()
    await _render_admin_cats(callback, session, lang=lang)


@router.callback_query(F.data.startswith("adm:cat_toggle:"))
async def cb_admin_cat_toggle(
    callback: CallbackQuery, session: AsyncSession, lang: str = "vi"
) -> None:
    cid = _parse_int(_cb_part(callback.data, 2))
    if cid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    cat = await session.get(Category, cid)
    if cat is None:
        await callback.answer(ta("cat_not_found", lang), show_alert=True)
        return
    await update_category(session, cid, is_active=not cat.is_active)
    await callback.answer(ta("cat_toggled", lang))
    await _render_admin_cats(callback, session, lang=lang)


@router.callback_query(F.data == "adm:cat_add")
async def cb_admin_cat_add(
    callback: CallbackQuery, state: FSMContext, lang: str = "vi"
) -> None:
    await state.set_state(AdminStates.add_category)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        ta("cat_add_prompt", lang),
        reply_markup=cancel_inline_kb("adm:cats", lang=lang),
    )


@router.message(AdminStates.add_category)
async def msg_admin_cat_add(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    raw = (message.text or "").strip()
    if not raw:
        await message.answer(ta("empty_input", lang))
        return
    parts = [p.strip() for p in raw.split("|")]
    if len(parts) >= 2:
        emoji, name = parts[0] or "📦", parts[1]
        desc = parts[2] if len(parts) >= 3 else ""
    else:
        emoji, name, desc = "📦", parts[0], ""
    if not name:
        await message.answer(ta("cat_edit_invalid", lang))
        return
    cat = await create_category(session, name=name, emoji=emoji, description=desc)
    await state.clear()
    await message.answer(
        ta("cat_created", lang, emoji=esc(cat.emoji), name=esc(cat.name), cid=cat.id),
        reply_markup=_back_btn_kb(ta("kb_cats", lang), "adm:cats"),
    )


@router.callback_query(F.data.startswith("adm:cat_edit:"))
async def cb_admin_cat_edit_start(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    cid = _parse_int(_cb_part(callback.data, 2))
    if cid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    cat = await session.get(Category, cid)
    if cat is None:
        await callback.answer(ta("cat_not_found", lang), show_alert=True)
        return
    await state.set_state(AdminStates.edit_category)
    await state.update_data(edit_cat_id=cid)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        ta(
            "cat_edit_prompt",
            lang,
            cid=cat.id,
            emoji=esc(cat.emoji),
            name=esc(cat.name),
            desc=esc(cat.description or ta("none_val", lang)),
        ),
        reply_markup=cancel_inline_kb("adm:cats", lang=lang),
    )


@router.message(AdminStates.edit_category)
async def msg_admin_cat_edit_exec(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    raw = (message.text or "").strip()
    if not raw:
        await message.answer(ta("cat_edit_invalid", lang))
        return
    parts = [p.strip() for p in raw.split("|")]
    emoji: str | None = None
    desc: str | None = None
    if len(parts) >= 3:
        emoji = parts[0] or None
        name = parts[1]
        desc = parts[2]
    elif len(parts) == 2:
        emoji = parts[0] or None
        name = parts[1]
    else:
        name = parts[0]

    if not name:
        await message.answer(ta("cat_edit_invalid", lang))
        return

    data = await state.get_data()
    cid = int(data.get("edit_cat_id", 0))
    try:
        cat = await update_category(session, cid, name=name, emoji=emoji, description=desc)
    except ValueError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")
        return
    await state.clear()
    await message.answer(
        ta("cat_updated", lang, cid=cat.id, emoji=esc(cat.emoji), name=esc(cat.name)),
        reply_markup=_back_btn_kb(ta("kb_cats", lang), "adm:cats"),
    )


@router.callback_query(F.data.startswith("adm:cat_del:"))
async def cb_admin_cat_del(
    callback: CallbackQuery, session: AsyncSession, lang: str = "vi"
) -> None:
    cid = _parse_int(_cb_part(callback.data, 2))
    if cid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    await delete_category(session, cid)
    await callback.answer(ta("cat_deleted", lang))
    await _render_admin_cats(callback, session, lang=lang)


# --- Products & Inventory Management ---

async def _count_all_products(session: AsyncSession) -> int:
    stmt = select(func.count(Product.id)).join(Category, Category.id == Product.category_id)
    return int((await session.execute(stmt)).scalar() or 0)


async def _render_admin_prods(
    target: CallbackQuery | Message,
    session: AsyncSession,
    page: int = 0,
    lang: str = "vi",
) -> None:
    page = max(0, page)
    total = await _count_all_products(session)
    total_pages = max(1, (total + PRODS_PAGE_SIZE - 1) // PRODS_PAGE_SIZE)
    if page >= total_pages:
        page = total_pages - 1
    items = await list_products(
        session,
        active_only=False,
        limit=PRODS_PAGE_SIZE,
        offset=page * PRODS_PAGE_SIZE,
    )
    await safe_edit_or_send(
        target,
        ta("prods_title", lang, total=total, page=page + 1, total_pages=total_pages),
        reply_markup=admin_products_kb(items, page=page, total_pages=total_pages, lang=lang),
    )


@router.callback_query(F.data == "adm:prods")
async def cb_admin_prods(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    await callback.answer()
    await _render_admin_prods(callback, session, page=0, lang=lang)


@router.callback_query(F.data.startswith("adm:prods:"))
async def cb_admin_prods_page(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    page = _parse_int(_cb_part(callback.data, 2)) or 0
    await callback.answer()
    await _render_admin_prods(callback, session, page=page, lang=lang)


@router.callback_query(F.data == "adm:add_prod")
async def cb_admin_add_prod_step1(
    callback: CallbackQuery, session: AsyncSession, lang: str = "vi"
) -> None:
    cats = await list_categories(session, active_only=False)
    if not cats:
        await callback.answer(ta("prod_need_cat", lang), show_alert=True)
        return
    await callback.answer()
    kb = InlineKeyboardBuilder()
    for c, _ in cats:
        kb.row(InlineKeyboardButton(text=f"{c.emoji} {c.name}", callback_data=f"adm:addprod_cat:{c.id}"))
    kb.row(InlineKeyboardButton(text=ta("kb_cancel", lang), callback_data="adm:prods:0"))
    await safe_edit_or_send(
        callback, ta("add_prod_step1", lang), reply_markup=kb.as_markup()
    )


@router.callback_query(F.data.startswith("adm:addprod_cat:"))
async def cb_admin_add_prod_step2(
    callback: CallbackQuery, state: FSMContext, lang: str = "vi"
) -> None:
    cid = _parse_int(_cb_part(callback.data, 2))
    if cid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    await state.update_data(new_prod_cat_id=cid)
    await state.set_state(AdminStates.add_product_type)
    await callback.answer()
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=ta("kb_ptype_digital", lang), callback_data="adm:ptype:digital_auto")
    )
    kb.row(
        InlineKeyboardButton(text=ta("kb_ptype_manual", lang), callback_data="adm:ptype:manual_service")
    )
    kb.row(InlineKeyboardButton(text=ta("kb_cancel", lang), callback_data="adm:prods:0"))
    await safe_edit_or_send(
        callback, ta("add_prod_step2", lang), reply_markup=kb.as_markup()
    )


@router.callback_query(AdminStates.add_product_type, F.data.startswith("adm:ptype:"))
async def cb_admin_add_prod_step3(
    callback: CallbackQuery, state: FSMContext, lang: str = "vi"
) -> None:
    ptype = _cb_part(callback.data, 2)
    if ptype not in ("digital_auto", "manual_service"):
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    await state.update_data(new_prod_type=ptype)
    await state.set_state(AdminStates.add_product_name)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        ta("add_prod_step3", lang),
        reply_markup=cancel_inline_kb("adm:prods:0", lang=lang),
    )


@router.message(AdminStates.add_product_name)
async def msg_admin_add_prod_name(
    message: Message, state: FSMContext, lang: str = "vi"
) -> None:
    name = (message.text or "").strip()
    if not name:
        await message.answer(ta("add_prod_name_empty", lang))
        return
    await state.update_data(new_prod_name=name)
    await state.set_state(AdminStates.add_product_price)
    await message.answer(ta("add_prod_step4", lang))


@router.message(AdminStates.add_product_price)
async def msg_admin_add_prod_price(
    message: Message, state: FSMContext, lang: str = "vi"
) -> None:
    cleaned = (message.text or "").replace(".", "").replace(",", "").strip()
    if not cleaned.isdigit():
        await message.answer(ta("invalid_price", lang))
        return
    await state.update_data(new_prod_price=int(cleaned))
    await state.set_state(AdminStates.add_product_desc)
    await message.answer(ta("add_prod_step5", lang))


@router.message(AdminStates.add_product_desc)
async def msg_admin_add_prod_desc(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    desc = (message.text or "").strip()
    if desc == "-":
        desc = ""
    data = await state.get_data()
    if data.get("new_prod_type") == "manual_service":
        await state.update_data(new_prod_desc=desc)
        await state.set_state(AdminStates.add_product_prompt)
        await message.answer(ta("add_prod_manual_prompt", lang))
        return

    prod = await create_product(
        session,
        category_id=int(data["new_prod_cat_id"]),
        name=str(data["new_prod_name"]),
        price=int(data["new_prod_price"]),
        product_type="digital_auto",
        description=desc,
    )
    await state.clear()
    pws = await get_product_with_stock(session, prod.id)
    assert pws is not None
    await message.answer(
        ta("prod_created_digital", lang, name=esc(prod.name), price=fmt_vnd(prod.price, lang)),
        reply_markup=admin_product_manage_kb(pws, lang=lang),
    )


@router.message(AdminStates.add_product_prompt)
async def msg_admin_add_prod_prompt(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    prompt = (message.text or "").strip()
    data = await state.get_data()
    prod = await create_product(
        session,
        category_id=int(data["new_prod_cat_id"]),
        name=str(data["new_prod_name"]),
        price=int(data["new_prod_price"]),
        product_type="manual_service",
        description=str(data.get("new_prod_desc", "")),
        input_prompt=prompt,
    )
    await state.clear()
    pws = await get_product_with_stock(session, prod.id)
    assert pws is not None
    await message.answer(
        ta("prod_created_manual", lang, name=esc(prod.name), price=fmt_vnd(prod.price, lang)),
        reply_markup=admin_product_manage_kb(pws, lang=lang),
    )


async def _render_admin_prod_detail(
    target: CallbackQuery | Message, session: AsyncSession, pid: int, lang: str = "vi"
) -> None:
    pws = await get_product_with_stock(session, pid)
    if pws is None:
        return
    p = pws.product
    desc_preview = (p.description or "").strip()
    if len(desc_preview) > 250:
        desc_preview = desc_preview[:250] + "…"
    prompt_line = ""
    if not pws.is_digital:
        prompt_line = ta(
            "prod_prompt_line",
            lang,
            prompt=esc(p.input_prompt or ta("none_val", lang)),
        )
    text = ta(
        "prod_detail",
        lang,
        pid=p.id,
        name=esc(p.name),
        cat=esc(pws.category_name),
        ptype=product_type_label(p.product_type, lang),
        price=fmt_vnd(p.price, lang),
        stock=pws.available_stock if pws.is_digital else ta("unlimited", lang),
        sold=p.sold_count,
        vis=ta("prod_vis_on", lang) if p.is_active else ta("prod_vis_off", lang),
        img_status=ta("prod_img_set", lang) if p.image_url else ta("none_val", lang),
        warranty=esc(p.warranty_note or ta("none_val", lang)),
        prompt_line=prompt_line,
        desc=esc(desc_preview or ta("none_val", lang)),
    )
    await safe_edit_or_send(target, text, reply_markup=admin_product_manage_kb(pws, lang=lang))


@router.callback_query(F.data.startswith("adm:prod:"))
async def cb_admin_prod_detail(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    pid = _parse_int(_cb_part(callback.data, 2))
    if pid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    pws = await get_product_with_stock(session, pid)
    if pws is None:
        await callback.answer(ta("prod_not_found", lang), show_alert=True)
        return
    await callback.answer()
    await _render_admin_prod_detail(callback, session, pid, lang=lang)


@router.callback_query(F.data.startswith("adm:stock_in:"))
async def cb_admin_stock_in(
    callback: CallbackQuery, state: FSMContext, lang: str = "vi"
) -> None:
    pid = _parse_int(_cb_part(callback.data, 2))
    if pid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    await state.set_state(AdminStates.import_stock)
    await state.update_data(stock_prod_id=pid)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        ta("stock_in_prompt", lang),
        reply_markup=cancel_inline_kb(f"adm:prod:{pid}", lang=lang),
    )


@router.message(AdminStates.import_stock)
async def msg_admin_stock_in(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    data = await state.get_data()
    pid = int(data.get("stock_prod_id", 0))
    raw_content = ""

    if message.document:
        buf = io.BytesIO()
        await message.bot.download(message.document, destination=buf)  # type: ignore[union-attr]
        raw_content = buf.getvalue().decode("utf-8", errors="replace")
    elif message.text:
        raw_content = message.text
    else:
        await message.answer(ta("stock_in_invalid", lang))
        return

    try:
        res = await bulk_import_stock(session, pid, raw_content, deduplicate=True)
    except ValueError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")
        return

    subscribers: list[tuple[int, str]] = []
    prod_name = ""
    prod_price = 0
    if res.added > 0:
        prod = await session.get(Product, pid)
        if prod is not None:
            prod_name = prod.name
            prod_price = int(prod.price)
            subscribers = await pop_restock_subscribers(session, pid)

    await session.commit()

    notified = 0
    if subscribers:
        notified = await notify_restock_available(
            message.bot,
            subscribers=subscribers,
            product_id=pid,
            product_name=prod_name,
            price=prod_price,
            added_count=res.added,
        )

    await state.clear()
    reply_text = ta(
        "stock_in_done",
        lang,
        added=res.added,
        dups=res.duplicates,
        total=res.total_available,
    )
    if subscribers and message.bot is not None:
        if normalize_lang(lang, default="vi") == "en":
            suffix = f"\n🔔 Sent back-in-stock alerts to {notified} subscriber(s)!"
        else:
            suffix = f"\n🔔 Đã gửi thông báo có hàng tới {notified} khách đăng ký!"
        if notified < len(subscribers):
            suffix += f" ({notified}/{len(subscribers)})"
        reply_text += suffix

    await message.answer(
        reply_text,
        reply_markup=_back_btn_kb(ta("kb_back_prod", lang), f"adm:prod:{pid}"),
    )


@router.callback_query(F.data.startswith("adm:stock_out:"))
async def cb_admin_stock_out(
    callback: CallbackQuery, session: AsyncSession, lang: str = "vi"
) -> None:
    pid = _parse_int(_cb_part(callback.data, 2))
    if pid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    lines = await export_available_stock(session, pid)
    if not lines:
        await callback.answer(ta("stock_empty_alert", lang), show_alert=True)
        return
    await callback.answer(ta("stock_exporting", lang))
    doc = build_text_document(f"stock_product_{pid}.txt", "\n".join(lines))
    if callback.message:
        await callback.message.answer_document(
            doc, caption=ta("stock_export_caption", lang, pid=pid, count=len(lines))
        )


@router.callback_query(F.data.startswith("adm:stock_clear:"))
async def cb_admin_stock_clear_ask(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    pid = _parse_int(_cb_part(callback.data, 2))
    if pid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    pws = await get_product_with_stock(session, pid)
    if pws is None:
        await callback.answer(ta("prod_not_found", lang), show_alert=True)
        return
    if pws.available_stock <= 0:
        await callback.answer(ta("stock_empty_alert", lang), show_alert=True)
        return
    await callback.answer()
    await safe_edit_or_send(
        callback,
        ta(
            "stock_clear_confirm",
            lang,
            name=esc(pws.product.name),
            pid=pid,
            count=pws.available_stock,
        ),
        reply_markup=admin_stock_clear_confirm_kb(pid, lang=lang),
    )


@router.callback_query(F.data.startswith("adm:stock_clear_ok:"))
async def cb_admin_stock_clear_exec(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    pid = _parse_int(_cb_part(callback.data, 2))
    if pid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    pws = await get_product_with_stock(session, pid)
    if pws is None:
        await callback.answer(ta("prod_not_found", lang), show_alert=True)
        return
    deleted = await clear_available_stock(session, pid)
    await callback.answer(ta("stock_cleared_alert", lang, count=deleted), show_alert=True)
    await _render_admin_prod_detail(callback, session, pid, lang=lang)


@router.callback_query(F.data.startswith("adm:prod_name:"))
async def cb_admin_prod_name(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    pid = _parse_int(_cb_part(callback.data, 2))
    if pid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    pws = await get_product_with_stock(session, pid)
    if pws is None:
        await callback.answer(ta("prod_not_found", lang), show_alert=True)
        return
    await state.set_state(AdminStates.edit_product_name)
    await state.update_data(edit_prod_id=pid)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        ta("prod_edit_name_prompt", lang, pid=pid),
        reply_markup=cancel_inline_kb(f"adm:prod:{pid}", lang=lang),
    )


@router.message(AdminStates.edit_product_name)
async def msg_admin_prod_name(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    new_name = (message.text or "").strip()
    if not new_name:
        await message.answer(ta("add_prod_name_empty", lang))
        return
    data = await state.get_data()
    pid = int(data.get("edit_prod_id", 0))
    try:
        prod = await update_product(session, pid, name=new_name[:160])
    except ValueError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")
        return
    await state.clear()
    await message.answer(
        ta("prod_edit_name_ok", lang, pid=prod.id, name=esc(prod.name)),
        reply_markup=_back_btn_kb(ta("kb_back_prod", lang), f"adm:prod:{prod.id}"),
    )


@router.callback_query(F.data.startswith("adm:prod_price:"))
async def cb_admin_prod_price(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    pid = _parse_int(_cb_part(callback.data, 2))
    if pid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    pws = await get_product_with_stock(session, pid)
    if pws is None:
        await callback.answer(ta("prod_not_found", lang), show_alert=True)
        return
    await state.set_state(AdminStates.edit_product_price)
    await state.update_data(edit_prod_id=pid)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        ta("prod_edit_price_prompt", lang),
        reply_markup=cancel_inline_kb(f"adm:prod:{pid}", lang=lang),
    )


@router.message(AdminStates.edit_product_price)
async def msg_admin_prod_price(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    cleaned = (message.text or "").replace(".", "").replace(",", "").strip()
    if not cleaned.isdigit():
        await message.answer(ta("invalid_price", lang))
        return
    data = await state.get_data()
    pid = int(data.get("edit_prod_id", 0))
    try:
        prod = await update_product(session, pid, price=int(cleaned))
    except ValueError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")
        return
    await state.clear()
    await message.answer(
        ta("prod_edit_price_ok", lang, name=esc(prod.name), price=fmt_vnd(prod.price, lang)),
        reply_markup=_back_btn_kb(ta("kb_back_prod", lang), f"adm:prod:{prod.id}"),
    )


@router.callback_query(F.data.startswith("adm:prod_desc:"))
async def cb_admin_prod_desc(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    pid = _parse_int(_cb_part(callback.data, 2))
    if pid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    pws = await get_product_with_stock(session, pid)
    if pws is None:
        await callback.answer(ta("prod_not_found", lang), show_alert=True)
        return
    await state.set_state(AdminStates.edit_product_desc)
    await state.update_data(edit_prod_id=pid)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        ta("prod_edit_desc_prompt", lang, pid=pid),
        reply_markup=cancel_inline_kb(f"adm:prod:{pid}", lang=lang),
    )


@router.message(AdminStates.edit_product_desc)
async def msg_admin_prod_desc(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    raw = (message.text or "").strip()
    if not raw:
        await message.answer(ta("empty_input", lang))
        return
    new_desc = "" if (raw == "-" or raw.upper() == "CLEAR") else raw
    data = await state.get_data()
    pid = int(data.get("edit_prod_id", 0))
    try:
        prod = await update_product(session, pid, description=new_desc)
    except ValueError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")
        return
    await state.clear()
    await message.answer(
        ta("prod_edit_desc_ok", lang, name=esc(prod.name)),
        reply_markup=_back_btn_kb(ta("kb_back_prod", lang), f"adm:prod:{prod.id}"),
    )


@router.callback_query(F.data.startswith("adm:prod_img:"))
async def cb_admin_prod_img(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    pid = _parse_int(_cb_part(callback.data, 2))
    if pid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    pws = await get_product_with_stock(session, pid)
    if pws is None:
        await callback.answer(ta("prod_not_found", lang), show_alert=True)
        return
    await state.set_state(AdminStates.edit_product_image)
    await state.update_data(edit_prod_id=pid)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        ta("prod_edit_img_prompt", lang, pid=pid),
        reply_markup=cancel_inline_kb(f"adm:prod:{pid}", lang=lang),
    )


@router.message(AdminStates.edit_product_image)
async def msg_admin_prod_img(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    cleared = False
    img_val = ""
    if message.photo:
        img_val = message.photo[-1].file_id
    elif message.text:
        raw = message.text.strip()
        if raw == "-" or raw.upper() == "CLEAR":
            cleared = True
            img_val = ""
        elif raw.startswith(("http://", "https://")) and len(raw) <= 500:
            img_val = raw
        else:
            await message.answer(ta("prod_edit_img_invalid", lang))
            return
    else:
        await message.answer(ta("prod_edit_img_invalid", lang))
        return

    data = await state.get_data()
    pid = int(data.get("edit_prod_id", 0))
    try:
        prod = await update_product(session, pid, image_url=img_val)
        if cleared:
            prod.image_url = None
            await session.flush()
    except ValueError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")
        return
    await state.clear()
    msg_key = "prod_edit_img_cleared" if cleared else "prod_edit_img_ok"
    await message.answer(
        ta(msg_key, lang, name=esc(prod.name)),
        reply_markup=_back_btn_kb(ta("kb_back_prod", lang), f"adm:prod:{prod.id}"),
    )


@router.callback_query(F.data.startswith("adm:prod_warranty:"))
async def cb_admin_prod_warranty(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    pid = _parse_int(_cb_part(callback.data, 2))
    if pid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    pws = await get_product_with_stock(session, pid)
    if pws is None:
        await callback.answer(ta("prod_not_found", lang), show_alert=True)
        return
    await state.set_state(AdminStates.edit_product_warranty)
    await state.update_data(edit_prod_id=pid)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        ta("prod_edit_warranty_prompt", lang, pid=pid),
        reply_markup=cancel_inline_kb(f"adm:prod:{pid}", lang=lang),
    )


@router.message(AdminStates.edit_product_warranty)
async def msg_admin_prod_warranty(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    raw = (message.text or "").strip()
    if not raw:
        await message.answer(ta("empty_input", lang))
        return
    cleared = raw == "-" or raw.upper() == "CLEAR"
    val = "" if cleared else raw[:300]
    data = await state.get_data()
    pid = int(data.get("edit_prod_id", 0))
    try:
        prod = await update_product(session, pid, warranty_note=val)
        if cleared:
            prod.warranty_note = None
            await session.flush()
    except ValueError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")
        return
    await state.clear()
    await message.answer(
        ta("prod_edit_warranty_ok", lang, name=esc(prod.name)),
        reply_markup=_back_btn_kb(ta("kb_back_prod", lang), f"adm:prod:{prod.id}"),
    )


@router.callback_query(F.data.startswith("adm:prod_prompt:"))
async def cb_admin_prod_prompt(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    pid = _parse_int(_cb_part(callback.data, 2))
    if pid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    pws = await get_product_with_stock(session, pid)
    if pws is None:
        await callback.answer(ta("prod_not_found", lang), show_alert=True)
        return
    await state.set_state(AdminStates.edit_product_prompt)
    await state.update_data(edit_prod_id=pid)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        ta("prod_edit_prompt_ask", lang, pid=pid),
        reply_markup=cancel_inline_kb(f"adm:prod:{pid}", lang=lang),
    )


@router.message(AdminStates.edit_product_prompt)
async def msg_admin_prod_prompt(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    raw = (message.text or "").strip()
    if not raw:
        await message.answer(ta("empty_input", lang))
        return
    cleared = raw == "-" or raw.upper() == "CLEAR"
    val = "" if cleared else raw[:500]
    data = await state.get_data()
    pid = int(data.get("edit_prod_id", 0))
    try:
        prod = await update_product(session, pid, input_prompt=val)
        if cleared:
            prod.input_prompt = None
            await session.flush()
    except ValueError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")
        return
    await state.clear()
    await message.answer(
        ta("prod_edit_prompt_ok", lang, name=esc(prod.name)),
        reply_markup=_back_btn_kb(ta("kb_back_prod", lang), f"adm:prod:{prod.id}"),
    )


@router.callback_query(F.data.startswith("adm:prod_toggle:"))
async def cb_admin_prod_toggle(
    callback: CallbackQuery, session: AsyncSession, lang: str = "vi"
) -> None:
    pid = _parse_int(_cb_part(callback.data, 2))
    if pid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    pws = await get_product_with_stock(session, pid)
    if pws is None:
        await callback.answer(ta("prod_not_found", lang), show_alert=True)
        return
    await update_product(session, pid, is_active=not pws.product.is_active)
    await callback.answer(ta("prod_toggled", lang))
    await _render_admin_prod_detail(callback, session, pid, lang=lang)


@router.callback_query(F.data.startswith("adm:prod_del:"))
async def cb_admin_prod_del(
    callback: CallbackQuery, session: AsyncSession, lang: str = "vi"
) -> None:
    pid = _parse_int(_cb_part(callback.data, 2))
    if pid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    await delete_product(session, pid)
    await callback.answer(ta("prod_deleted", lang))
    await _render_admin_prods(callback, session, page=0, lang=lang)


# --- Customer Lookup, Paginated List, Balance/Points Adjust, History & Ban ---

@router.callback_query(F.data == "adm:users")
async def cb_admin_users(
    callback: CallbackQuery, state: FSMContext, lang: str = "vi"
) -> None:
    await state.set_state(AdminStates.find_user)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        ta("users_hub_prompt", lang),
        reply_markup=admin_users_hub_kb(lang=lang),
    )


async def _render_admin_users_list(
    target: CallbackQuery | Message,
    session: AsyncSession,
    page: int = 0,
    lang: str = "vi",
) -> None:
    page = max(0, page)
    users, total = await list_users(
        session, limit=USERS_PAGE_SIZE, offset=page * USERS_PAGE_SIZE
    )
    total_pages = max(1, (total + USERS_PAGE_SIZE - 1) // USERS_PAGE_SIZE)
    if page >= total_pages:
        page = total_pages - 1
        users, total = await list_users(
            session, limit=USERS_PAGE_SIZE, offset=page * USERS_PAGE_SIZE
        )
    if total == 0:
        text = ta("users_list_empty", lang)
    else:
        text = ta(
            "users_list_title",
            lang,
            total=total,
            page=page + 1,
            total_pages=total_pages,
        )
    await safe_edit_or_send(
        target,
        text,
        reply_markup=admin_users_list_kb(users, page=page, total_pages=total_pages, lang=lang),
    )


@router.callback_query(F.data.startswith("adm:users_list:"))
async def cb_admin_users_list(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    page = _parse_int(_cb_part(callback.data, 2)) or 0
    await callback.answer()
    await _render_admin_users_list(callback, session, page=page, lang=lang)


@router.callback_query(F.data.startswith("adm:u_view:"))
async def cb_admin_user_view(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    uid = _parse_int(_cb_part(callback.data, 2))
    if uid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    user = await get_user_by_id(session, uid)
    if user is None:
        await callback.answer(ta("user_not_found", lang), show_alert=True)
        return
    await callback.answer()
    await safe_edit_or_send(
        callback,
        _format_admin_user_card(user, lang=lang),
        reply_markup=admin_user_manage_kb(user.id, user.is_banned, lang=lang),
    )


@router.message(AdminStates.find_user)
async def msg_admin_find_user(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    q = (message.text or "").strip()
    if not q:
        await message.answer(
            ta("empty_input", lang),
            reply_markup=admin_users_hub_kb(lang=lang),
        )
        return
    if q.startswith("#") and q[1:].isdigit():
        user = await get_user_by_id(session, int(q[1:]))
    else:
        user = await find_user_by_query(session, q)
    if user is None:
        await message.answer(
            ta("user_search_not_found", lang, q=esc(q)),
            reply_markup=admin_users_hub_kb(lang=lang),
        )
        return
    await state.clear()
    await message.answer(
        _format_admin_user_card(user, lang=lang),
        reply_markup=admin_user_manage_kb(user.id, user.is_banned, lang=lang),
    )


@router.callback_query(F.data.startswith("adm:u_bal:"))
async def cb_admin_user_bal(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    uid = _parse_int(_cb_part(callback.data, 2))
    if uid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    user = await get_user_by_id(session, uid)
    if user is None:
        await callback.answer(ta("user_not_found", lang), show_alert=True)
        return
    await state.set_state(AdminStates.adjust_user_balance)
    await state.update_data(target_user_id=uid)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        ta("u_bal_prompt", lang, uid=uid),
        reply_markup=cancel_inline_kb(f"adm:u_view:{uid}", lang=lang),
    )


@router.message(AdminStates.adjust_user_balance)
async def msg_admin_user_bal_exec(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    raw = (message.text or "").strip()
    parts = raw.split(maxsplit=1)
    try:
        delta = int(parts[0].replace(".", "").replace(",", ""))
    except Exception:
        await message.answer(ta("u_bal_syntax", lang))
        return
    if delta == 0:
        await message.answer(ta("u_bal_syntax", lang))
        return
    reason = parts[1].strip() if len(parts) > 1 else ta("u_bal_default_reason", lang)
    data = await state.get_data()
    uid = int(data.get("target_user_id", 0))
    tx_type = "admin_credit" if delta > 0 else "admin_debit"
    try:
        user, _ = await adjust_wallet_balance(
            session,
            user_id=uid,
            delta=delta,
            tx_type=tx_type,
            description=reason,
            allow_negative=True,
        )
    except ValueError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")
        return

    await state.clear()
    sign = "+" if delta > 0 else ""
    await notify_user(
        message.bot,
        user.tg_id,
        t(
            "notif_admin_bal",
            user.language,
            sign=sign,
            amt=fmt_vnd(delta, user.language),
            reason=esc(reason),
            balance=fmt_vnd(user.balance, user.language),
        ),
    )
    await message.answer(
        ta(
            "u_bal_ok",
            lang,
            uid=user.id,
            sign=sign,
            delta=fmt_vnd(delta, lang),
            balance=fmt_vnd(user.balance, lang),
        ),
        reply_markup=_back_btn_kb(ta("kb_u_back_profile", lang), f"adm:u_view:{user.id}"),
    )


@router.callback_query(F.data.startswith("adm:u_pts:"))
async def cb_admin_user_pts(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    uid = _parse_int(_cb_part(callback.data, 2))
    if uid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    user = await get_user_by_id(session, uid)
    if user is None:
        await callback.answer(ta("user_not_found", lang), show_alert=True)
        return
    await state.set_state(AdminStates.adjust_user_points)
    await state.update_data(target_user_id=uid)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        ta("u_pts_prompt", lang, uid=uid),
        reply_markup=cancel_inline_kb(f"adm:u_view:{uid}", lang=lang),
    )


@router.message(AdminStates.adjust_user_points)
async def msg_admin_user_pts_exec(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    raw = (message.text or "").strip()
    parts = raw.split(maxsplit=1)
    try:
        delta = int(parts[0].replace(".", "").replace(",", ""))
    except Exception:
        await message.answer(ta("u_pts_syntax", lang))
        return
    if delta == 0:
        await message.answer(ta("u_pts_syntax", lang))
        return
    reason = parts[1].strip() if len(parts) > 1 else ta("u_pts_default_reason", lang)
    data = await state.get_data()
    uid = int(data.get("target_user_id", 0))
    try:
        user, _ = await adjust_user_points(
            session,
            user_id=uid,
            delta=delta,
            tx_type="admin_adjust",
            description=reason,
            allow_negative=True,
        )
    except ValueError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")
        return

    await state.clear()
    sign = "+" if delta > 0 else ""
    await notify_user(
        message.bot,
        user.tg_id,
        ta(
            "notif_admin_pts",
            user.language,
            sign=sign,
            pts=f"{delta:,}",
            reason=esc(reason),
            total_pts=f"{int(user.points):,}",
        ),
    )
    await message.answer(
        ta(
            "u_pts_ok",
            lang,
            uid=user.id,
            sign=sign,
            delta=f"{delta:,}",
            points=f"{int(user.points):,}",
            total_points=f"{int(user.total_points_earned):,}",
        ),
        reply_markup=_back_btn_kb(ta("kb_u_back_profile", lang), f"adm:u_view:{user.id}"),
    )


@router.callback_query(F.data.startswith("adm:u_orders:"))
async def cb_admin_user_orders(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    uid = _parse_int(_cb_part(callback.data, 2))
    if uid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    user = await get_user_by_id(session, uid)
    if user is None:
        await callback.answer(ta("user_not_found", lang), show_alert=True)
        return
    await callback.answer()
    orders = await list_user_orders(session, uid, limit=15)
    kb = InlineKeyboardBuilder()
    icon_map = {
        "completed": "✅",
        "pending": "⏳",
        "processing": "⚙️",
        "refunded": "↩️",
        "cancelled": "❌",
    }
    for o in orders:
        icon = icon_map.get(o.status, "🧾")
        kb.row(
            InlineKeyboardButton(
                text=f"{icon} {o.order_code} • {fmt_vnd(o.total_amount, lang)}",
                callback_data=f"adm:ord:{o.id}",
            )
        )
    kb.row(
        InlineKeyboardButton(text=ta("kb_u_back_profile", lang), callback_data=f"adm:u_view:{uid}"),
        InlineKeyboardButton(text=ta("kb_home", lang), callback_data="adm:home"),
    )
    text = (
        ta("u_orders_title", lang, uid=uid, name=esc(user.full_name), count=len(orders))
        if orders
        else ta("u_orders_empty", lang, uid=uid, name=esc(user.full_name))
    )
    await safe_edit_or_send(callback, text, reply_markup=kb.as_markup())


@router.callback_query(F.data.startswith("adm:u_wallet:"))
async def cb_admin_user_wallet(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    uid = _parse_int(_cb_part(callback.data, 2))
    if uid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    user = await get_user_by_id(session, uid)
    if user is None:
        await callback.answer(ta("user_not_found", lang), show_alert=True)
        return
    await callback.answer()
    txs = await get_wallet_history(session, uid, limit=15)
    if txs:
        lines: list[str] = []
        for tx in txs:
            sign = "+" if tx.amount > 0 else ""
            ref = f" [{esc(tx.reference_code)}]" if tx.reference_code else ""
            lines.append(
                f"• <code>{fmt_dt(tx.created_at)}</code> | <b>{sign}{fmt_vnd(tx.amount, lang)}</b> "
                f"→ {fmt_vnd(tx.balance_after, lang)} ({esc(tx.tx_type)}{ref})\n"
                f"  <i>{esc(tx.description[:100])}</i>"
            )
        rows_txt = "\n".join(lines)
    else:
        rows_txt = ta("u_wallet_empty", lang)

    text = ta(
        "u_wallet_title",
        lang,
        uid=user.id,
        name=esc(user.full_name),
        balance=fmt_vnd(user.balance, lang),
        points=f"{int(user.points):,}",
        rows=rows_txt,
    )
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=ta("kb_u_back_profile", lang), callback_data=f"adm:u_view:{uid}"),
        InlineKeyboardButton(text=ta("kb_home", lang), callback_data="adm:home"),
    )
    await safe_edit_or_send(callback, text, reply_markup=kb.as_markup())


@router.callback_query(F.data.startswith("adm:u_ban:"))
async def cb_admin_user_ban(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    uid = _parse_int(_cb_part(callback.data, 2))
    if uid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    user = await get_user_by_id(session, uid)
    if user is None:
        await callback.answer(ta("user_not_found", lang), show_alert=True)
        return
    updated = await set_user_ban(
        session, uid, not user.is_banned, reason=ta("u_ban_reason", lang)
    )
    await callback.answer(
        ta("u_banned_alert", lang) if updated.is_banned else ta("u_unbanned_alert", lang)
    )
    await safe_edit_or_send(
        callback,
        _format_admin_user_card(updated, lang=lang),
        reply_markup=admin_user_manage_kb(updated.id, updated.is_banned, lang=lang),
    )


# --- Coupons ---

async def _render_admin_coupons(
    target: CallbackQuery | Message, session: AsyncSession, lang: str = "vi"
) -> None:
    coupons = await list_coupons(session)
    await safe_edit_or_send(
        target,
        ta("coupons_title", lang),
        reply_markup=admin_coupons_kb(coupons, lang=lang),
    )


@router.callback_query(F.data == "adm:coupons")
async def cb_admin_coupons(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    await callback.answer()
    await _render_admin_coupons(callback, session, lang=lang)


@router.callback_query(F.data == "adm:coupon_add")
async def cb_admin_coupon_add(
    callback: CallbackQuery, state: FSMContext, lang: str = "vi"
) -> None:
    await state.set_state(AdminStates.add_coupon)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        ta("coupon_add_prompt", lang),
        reply_markup=cancel_inline_kb("adm:coupons", lang=lang),
    )


@router.message(AdminStates.add_coupon)
async def msg_admin_coupon_add(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    parts = [p.strip() for p in (message.text or "").split("|")]
    if len(parts) < 3:
        await message.answer(ta("coupon_missing_args", lang))
        return
    try:
        code = parts[0]
        dtype = parts[1].lower()
        dval = int(parts[2])
        min_ord = int(parts[3]) if len(parts) >= 4 and parts[3].isdigit() else 0
        max_uses = int(parts[4]) if len(parts) >= 5 and parts[4].isdigit() else None
        c = await create_coupon(
            session,
            code=code,
            discount_type=dtype,
            discount_value=dval,
            min_order_amount=min_ord,
            max_uses=max_uses,
        )
        await state.clear()
        await message.answer(
            ta("coupon_created", lang, code=esc(c.code)),
            reply_markup=_back_btn_kb(ta("kb_coupons", lang), "adm:coupons"),
        )
    except (CouponError, ValueError) as exc:
        await message.answer(f"❌ {esc(str(exc))}")


@router.callback_query(F.data.startswith("adm:coupon_toggle:"))
async def cb_admin_coupon_toggle(
    callback: CallbackQuery, session: AsyncSession, lang: str = "vi"
) -> None:
    cid = _parse_int(_cb_part(callback.data, 2))
    if cid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    try:
        await toggle_coupon(session, cid)
    except CouponError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer(ta("coupon_toggled", lang))
    await _render_admin_coupons(callback, session, lang=lang)


@router.callback_query(F.data.startswith("adm:coupon_del:"))
async def cb_admin_coupon_del(
    callback: CallbackQuery, session: AsyncSession, lang: str = "vi"
) -> None:
    cid = _parse_int(_cb_part(callback.data, 2))
    if cid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    await delete_coupon(session, cid)
    await callback.answer(ta("coupon_deleted", lang))
    await _render_admin_coupons(callback, session, lang=lang)


# --- Admin Tickets ---

@router.callback_query(F.data == "adm:tickets")
async def cb_admin_tickets(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    await callback.answer()
    tks = await list_tickets(session, limit=20)
    open_tks = [tk for tk in tks if tk.status != "closed"]
    kb = InlineKeyboardBuilder()
    for tk in open_tks:
        icon = "🟡" if tk.status == "open" else "🔵"
        kb.row(
            InlineKeyboardButton(
                text=f"{icon} {tk.ticket_code} — {tk.subject[:26]}",
                callback_data=f"adm:tkview:{tk.id}",
            )
        )
    kb.row(InlineKeyboardButton(text=ta("kb_home", lang), callback_data="adm:home"))
    text = ta("tickets_title", lang) if open_tks else ta("tickets_empty", lang)
    await safe_edit_or_send(callback, text, reply_markup=kb.as_markup())


@router.callback_query(F.data.startswith("adm:tkview:"))
async def cb_admin_tkview(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    tid = _parse_int(_cb_part(callback.data, 2))
    if tid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    tk = await get_ticket_by_id(session, tid)
    if tk is None:
        await callback.answer(ta("ticket_not_found", lang), show_alert=True)
        return
    await callback.answer()
    await safe_edit_or_send(
        callback,
        format_ticket_thread(tk, lang=lang),
        reply_markup=ticket_detail_kb(tk, is_admin_view=True, lang=lang),
    )


@router.callback_query(F.data.startswith("adm:tkreply:"))
async def cb_admin_tkreply_start(
    callback: CallbackQuery, state: FSMContext, lang: str = "vi"
) -> None:
    tid = _parse_int(_cb_part(callback.data, 2))
    if tid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    await state.set_state(AdminStates.reply_ticket)
    await state.update_data(adm_reply_tid=tid)
    await callback.answer()
    if callback.message:
        await callback.message.answer(
            ta("ticket_reply_prompt", lang),
            reply_markup=cancel_inline_kb(f"adm:tkview:{tid}", lang=lang),
        )


@router.message(AdminStates.reply_ticket)
async def msg_admin_tkreply_send(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    body = (message.text or "").strip()
    if not body:
        await message.answer(ta("empty_input", lang))
        return
    data = await state.get_data()
    tid = int(data.get("adm_reply_tid", 0))
    try:
        tk = await add_ticket_message(
            session,
            ticket_id=tid,
            sender_role="admin",
            message=body,
            sender_id=message.from_user.id if message.from_user else 0,
        )
    except ValueError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")
        return
    await state.clear()
    if tk.user:
        await notify_ticket_reply_to_user(
            message.bot,
            user_tg_id=tk.user.tg_id,
            ticket_id=tk.id,
            ticket_code=tk.ticket_code,
            reply_text=body,
            user_lang=tk.user.language,
        )
    await message.answer(
        ta("ticket_replied", lang, code=esc(tk.ticket_code)),
        reply_markup=_back_btn_kb(ta("kb_back", lang), f"adm:tkview:{tk.id}"),
    )


@router.callback_query(F.data.startswith("adm:tkclose:"))
async def cb_admin_tkclose(
    callback: CallbackQuery, session: AsyncSession, lang: str = "vi"
) -> None:
    tid = _parse_int(_cb_part(callback.data, 2))
    if tid is None:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    try:
        tk = await close_ticket(session, tid)
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer(ta("ticket_closed_alert", lang))
    await safe_edit_or_send(
        callback,
        ta("ticket_closed_msg", lang, code=esc(tk.ticket_code)),
        reply_markup=cancel_inline_kb("adm:tickets", lang=lang),
    )


# --- Broadcast ---

@router.callback_query(F.data == "adm:broadcast")
async def cb_admin_broadcast(
    callback: CallbackQuery, state: FSMContext, lang: str = "vi"
) -> None:
    await state.set_state(AdminStates.broadcast_message)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        ta("broadcast_prompt", lang),
        reply_markup=cancel_inline_kb("adm:home", lang=lang),
    )


@router.message(AdminStates.broadcast_message)
async def msg_admin_broadcast_exec(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    photo_id = message.photo[-1].file_id if message.photo else None
    text = (message.caption if photo_id else message.text) or ""
    if not text.strip() and not photo_id:
        await message.answer(ta("empty_input", lang))
        return

    status_msg = await message.answer(ta("broadcast_sending", lang))
    report = await send_broadcast(
        message.bot,  # type: ignore[arg-type]
        session,
        text=text,
        photo_file_id=photo_id,
    )
    await status_msg.edit_text(
        ta(
            "broadcast_done",
            lang,
            total=report.total,
            sent=report.sent,
            blocked=report.blocked,
            failed=report.failed,
        )
    )


# --- Dynamic Shop Settings ---

async def _render_admin_settings(
    target: CallbackQuery | Message, session: AsyncSession, lang: str = "vi"
) -> None:
    s = await get_all_settings(session)
    text = ta(
        "settings_text",
        lang,
        shop_name=esc(s["shop_name"]),
        bank_id=esc(s["bank_id"]),
        bank_acc=esc(s["bank_account_no"] or ta("not_set", lang)),
        bank_owner=esc(s["bank_account_name"] or ta("not_set", lang)),
        prefix=esc(s["payment_prefix"]),
        min_dep=fmt_vnd(int(s["min_deposit_amount"] or 0), lang),
        ref_signup=esc(s["referral_signup_points"]),
        ref_order_vnd=fmt_vnd(int(s["referral_order_vnd_per_point"] or 0), lang),
        pt_rate=fmt_vnd(int(s["point_to_vnd_rate"] or 0), lang),
        min_pts=esc(s["min_redeem_points"]),
        force_sub=esc(s["force_sub_channel"] or ta("off_val", lang)),
        support=esc(s["support_username"] or ta("not_set", lang)),
        maint=ta("on_val", lang) if s["maintenance_mode"] == "1" else ta("off_val", lang),
    )
    await safe_edit_or_send(target, text, reply_markup=admin_settings_kb(s, lang=lang))


@router.callback_query(F.data == "adm:settings")
async def cb_admin_settings(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    await state.clear()
    await callback.answer()
    await _render_admin_settings(callback, session, lang=lang)


@router.callback_query(F.data == "adm:toggle_maint")
async def cb_admin_toggle_maint(
    callback: CallbackQuery, session: AsyncSession, lang: str = "vi"
) -> None:
    s = await get_all_settings(session)
    new_val = "0" if s.get("maintenance_mode") == "1" else "1"
    await set_setting(session, "maintenance_mode", new_val)
    await callback.answer(
        ta("maint_enabled_alert", lang) if new_val == "1" else ta("maint_disabled_alert", lang)
    )
    await _render_admin_settings(callback, session, lang=lang)


@router.callback_query(F.data.startswith("adm:set:"))
async def cb_admin_edit_setting(
    callback: CallbackQuery, state: FSMContext, lang: str = "vi"
) -> None:
    key = _cb_part(callback.data, 2) or ""
    if not key:
        await callback.answer(ta("invalid_callback", lang), show_alert=True)
        return
    await state.set_state(AdminStates.edit_setting_value)
    await state.update_data(setting_key=key)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        ta("setting_edit_prompt", lang, key=esc(key)),
        reply_markup=cancel_inline_kb("adm:settings", lang=lang),
    )


@router.message(AdminStates.edit_setting_value)
async def msg_admin_edit_setting(
    message: Message, state: FSMContext, session: AsyncSession, lang: str = "vi"
) -> None:
    data = await state.get_data()
    key = str(data.get("setting_key", ""))
    val = (message.text or "").strip()
    if not val:
        await message.answer(ta("empty_input", lang))
        return
    if val.upper() == "CLEAR":
        val = ""
    int_keys = (
        "min_deposit_amount",
        "referral_percent",
        "referral_signup_points",
        "referral_order_vnd_per_point",
        "point_to_vnd_rate",
        "min_redeem_points",
    )
    if key in int_keys and val and not val.isdigit():
        await message.answer(ta("setting_int_err", lang))
        return
    await set_setting(session, key, val)
    await state.clear()
    await message.answer(
        ta(
            "setting_saved",
            lang,
            key=esc(key),
            val=esc(val or ta("setting_empty_label", lang)),
        ),
        reply_markup=_back_btn_kb(ta("kb_settings", lang), "adm:settings"),
    )
