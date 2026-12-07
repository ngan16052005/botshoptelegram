from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.bot.i18n_buyer import tb
from app.bot.utils import fmt_vnd
from app.i18n import t
from app.models import Order, Ticket


# --- Pagination Helper ---

def _append_pagination_row(
    kb: InlineKeyboardBuilder,
    *,
    prev_cb: str,
    next_cb: str,
    page: int,
    total_pages: int,
    lang: str,
) -> None:
    if total_pages <= 1:
        return
    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton(text=tb("kb_prev", lang), callback_data=prev_cb))
    nav.append(InlineKeyboardButton(text=f"📄 {page + 1}/{total_pages}", callback_data="buyer:noop"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton(text=tb("kb_next", lang), callback_data=next_cb))
    kb.row(*nav)


# --- Orders Keyboards ---

def buyer_orders_list_kb(
    orders: list[Order],
    *,
    status: str = "all",
    page: int = 0,
    total_pages: int = 1,
    lang: str = "vi",
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()

    def _pill(key: str, st: str) -> InlineKeyboardButton:
        label = tb(key, lang)
        if status == st:
            label = f"✓ {label}"
        return InlineKeyboardButton(text=label, callback_data=f"orders:p:{st}:0")

    kb.row(
        _pill("ord_filter_all", "all"),
        _pill("ord_filter_completed", "completed"),
    )
    kb.row(
        _pill("ord_filter_pending", "pending"),
        _pill("ord_filter_refunded", "refunded"),
    )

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
                callback_data=f"ord:{o.id}",
            )
        )

    _append_pagination_row(
        kb,
        prev_cb=f"orders:p:{status}:{page - 1}",
        next_cb=f"orders:p:{status}:{page + 1}",
        page=page,
        total_pages=total_pages,
        lang=lang,
    )

    kb.row(
        InlineKeyboardButton(text=tb("kb_order_search", lang), callback_data="orders:search"),
        InlineKeyboardButton(text=t("kb_buy_more", lang), callback_data="shop:cats"),
    )
    return kb.as_markup()


def buyer_orders_empty_kb(lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=t("kb_buy_more", lang), callback_data="shop:cats"))
    return kb.as_markup()


def buyer_order_detail_kb(
    order: Order,
    has_digital_payload: bool,
    lang: str = "vi",
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if has_digital_payload:
        kb.row(
            InlineKeyboardButton(
                text=t("kb_download_txt", lang),
                callback_data=f"ordtxt:{order.id}",
            )
        )
    kb.row(
        InlineKeyboardButton(
            text=tb("kb_order_reorder", lang),
            callback_data=f"ord:reorder:{order.id}",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text=t("kb_open_warranty", lang),
            callback_data=f"tknew:{order.id}",
        )
    )
    kb.row(InlineKeyboardButton(text=t("kb_orders_list", lang), callback_data="orders:list"))
    return kb.as_markup()


def buyer_reorder_result_kb(order_id: int, lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=tb("kb_open_cart", lang), callback_data="cart:view"))
    kb.row(
        InlineKeyboardButton(text=tb("kb_back_order", lang), callback_data=f"ord:{order_id}"),
        InlineKeyboardButton(text=t("kb_continue_shop", lang), callback_data="shop:cats"),
    )
    return kb.as_markup()


# --- Cart Keyboards ---

def buyer_cart_kb(
    product_rows: list[tuple[int, str, int]],
    *,
    has_coupon: bool = False,
    has_stock_issue: bool = False,
    shortfall_topup: int = 0,
    lang: str = "vi",
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for pid, pname, qty in product_rows:
        short = pname[:22] + ("…" if len(pname) > 22 else "")
        kb.row(
            InlineKeyboardButton(text="➖", callback_data=f"cart:dec:{pid}"),
            InlineKeyboardButton(text=f"{short} (x{qty})", callback_data=f"prod:{pid}"),
            InlineKeyboardButton(text="➕", callback_data=f"cart:inc:{pid}"),
            InlineKeyboardButton(text="🗑️", callback_data=f"cart:del:{pid}"),
        )

    if product_rows:
        if has_stock_issue:
            kb.row(
                InlineKeyboardButton(
                    text=tb("kb_cart_autofix", lang),
                    callback_data="cart:autofix",
                )
            )
        if shortfall_topup > 0:
            kb.row(
                InlineKeyboardButton(
                    text=tb("kb_cart_depexact", lang, amount=fmt_vnd(shortfall_topup, lang)),
                    callback_data=f"depexact:{shortfall_topup}",
                )
            )
        kb.row(
            InlineKeyboardButton(
                text=t("kb_checkout_cart", lang),
                callback_data="cart:checkout",
            )
        )
        kb.row(
            InlineKeyboardButton(
                text=t("kb_change_coupon", lang) if has_coupon else t("kb_enter_coupon", lang),
                callback_data="cart:coupon",
            ),
            InlineKeyboardButton(text=t("kb_clear_cart", lang), callback_data="cart:clear"),
        )

    kb.row(InlineKeyboardButton(text=t("kb_continue_shop", lang), callback_data="shop:cats"))
    return kb.as_markup()


# --- Wallet & VietQR Keyboards ---

def buyer_wallet_menu_kb(lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=t("kb_deposit_vietqr", lang), callback_data="wallet:deposit"))
    kb.row(InlineKeyboardButton(text=tb("kb_personal_qr", lang), callback_data="wallet:personal_qr"))
    kb.row(
        InlineKeyboardButton(text=t("kb_wallet_history", lang), callback_data="wallet:history:0"),
        InlineKeyboardButton(text=t("kb_wallet_deposits", lang), callback_data="wallet:deposits:0"),
    )
    return kb.as_markup()


def buyer_deposit_invoice_kb(deposit_id: int, lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text=t("kb_send_receipt", lang),
            callback_data=f"depreceipt:{deposit_id}",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text=t("kb_check_deposit", lang),
            callback_data=f"depcheck:{deposit_id}",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text=tb("kb_dep_cancel", lang),
            callback_data=f"depcancel:{deposit_id}",
        )
    )
    kb.row(InlineKeyboardButton(text=t("kb_back_wallet", lang), callback_data="wallet:menu"))
    return kb.as_markup()


def buyer_deposit_cancelled_kb(lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=tb("kb_dep_new", lang), callback_data="wallet:deposit"),
        InlineKeyboardButton(text=t("kb_back_wallet", lang), callback_data="wallet:menu"),
    )
    return kb.as_markup()


def buyer_personal_qr_kb(lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=t("kb_wallet_deposits", lang), callback_data="wallet:deposits:0"),
        InlineKeyboardButton(text=t("kb_back_wallet", lang), callback_data="wallet:menu"),
    )
    return kb.as_markup()


def buyer_wallet_paginated_kb(
    *,
    prefix: str,
    page: int,
    total_pages: int,
    lang: str = "vi",
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    _append_pagination_row(
        kb,
        prev_cb=f"{prefix}:{page - 1}",
        next_cb=f"{prefix}:{page + 1}",
        page=page,
        total_pages=total_pages,
        lang=lang,
    )
    kb.row(
        InlineKeyboardButton(text=t("kb_deposit_vietqr", lang), callback_data="wallet:deposit"),
        InlineKeyboardButton(text=t("kb_back_wallet", lang), callback_data="wallet:menu"),
    )
    return kb.as_markup()


# --- Tickets Keyboards ---

def buyer_tickets_menu_kb(
    tickets: list[Ticket],
    *,
    page: int = 0,
    total_pages: int = 1,
    support_username: str = "",
    lang: str = "vi",
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=t("kb_new_ticket", lang), callback_data="tknew:0"))

    for tk in tickets:
        icon = "🟡" if tk.status == "open" else ("🔵" if tk.status == "answered" else "⚫")
        subj = tk.subject[:26] + ("…" if len(tk.subject) > 26 else "")
        kb.row(
            InlineKeyboardButton(
                text=f"{icon} {tk.ticket_code} — {subj}",
                callback_data=f"tkview:{tk.id}",
            )
        )

    _append_pagination_row(
        kb,
        prev_cb=f"tickets:list:{page - 1}",
        next_cb=f"tickets:list:{page + 1}",
        page=page,
        total_pages=total_pages,
        lang=lang,
    )

    clean_sup = support_username.strip().lstrip("@")
    if clean_sup:
        kb.row(
            InlineKeyboardButton(
                text=t("kb_direct_support", lang, username=clean_sup),
                url=f"https://t.me/{clean_sup}",
            )
        )
    return kb.as_markup()


def buyer_ticket_detail_kb(ticket: Ticket, lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if ticket.status != "closed":
        kb.row(
            InlineKeyboardButton(
                text=t("kb_reply_ticket", lang),
                callback_data=f"tkreply:{ticket.id}",
            )
        )
        kb.row(
            InlineKeyboardButton(
                text=tb("kb_ticket_self_close", lang),
                callback_data=f"tkclose:{ticket.id}",
            )
        )
    if ticket.order_id:
        kb.row(
            InlineKeyboardButton(
                text=tb("kb_ticket_view_order", lang),
                callback_data=f"ord:{ticket.order_id}",
            )
        )
    kb.row(InlineKeyboardButton(text=t("kb_back", lang), callback_data="tickets:list"))
    return kb.as_markup()
