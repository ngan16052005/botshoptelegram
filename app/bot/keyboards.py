from __future__ import annotations

from urllib.parse import urlparse

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

from app.bot.i18n_admin import ta
from app.bot.i18n_pro import tp
from app.bot.i18n_storefront import ts
from app.bot.utils import fmt_vnd
from app.i18n import btn_texts, t
from app.models import Category, Coupon, Deposit, Order, Ticket, User
from app.services.catalog_service import ProductWithStock

# --- Main Reply Menu ---

BTN_SHOP = "🛍️ Cửa hàng"
BTN_CART = "🛒 Giỏ hàng"
BTN_WALLET = "💰 Nạp tiền / Ví"
BTN_ORDERS = "📦 Đơn hàng"
BTN_AFFILIATE = "🎁 Cộng tác viên"
BTN_SUPPORT = "🎫 Hỗ trợ / Bảo hành"
BTN_SEARCH = "🔎 Tìm sản phẩm"
BTN_LANG = "🌐 Ngôn ngữ / EN"
BTN_ADMIN = "⚙️ Quản trị Admin"

BTNS_SHOP = btn_texts("btn_shop")
BTNS_CART = btn_texts("btn_cart")
BTNS_WALLET = btn_texts("btn_wallet")
BTNS_ORDERS = btn_texts("btn_orders")
BTNS_AFFILIATE = btn_texts("btn_affiliate")
BTNS_SUPPORT = btn_texts("btn_support")
BTNS_SEARCH = btn_texts("btn_search")
BTNS_LANG = btn_texts("btn_lang")
BTNS_ADMIN = btn_texts("btn_admin")


def main_reply_keyboard(is_admin: bool = False, lang: str = "vi") -> ReplyKeyboardMarkup:
    kb = ReplyKeyboardBuilder()
    kb.row(KeyboardButton(text=t("btn_shop", lang)), KeyboardButton(text=t("btn_cart", lang)))
    kb.row(KeyboardButton(text=t("btn_wallet", lang)), KeyboardButton(text=t("btn_orders", lang)))
    kb.row(KeyboardButton(text=t("btn_affiliate", lang)), KeyboardButton(text=t("btn_support", lang)))
    kb.row(KeyboardButton(text=t("btn_search", lang)), KeyboardButton(text=t("btn_lang", lang)))
    if is_admin:
        kb.row(KeyboardButton(text=t("btn_admin", lang)))
    return kb.as_markup(resize_keyboard=True)


def language_picker_kb(current_lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    vi_mark = "✅ " if current_lang == "vi" else ""
    en_mark = "✅ " if current_lang == "en" else ""
    kb.row(
        InlineKeyboardButton(text=f"{vi_mark}🇻🇳 Tiếng Việt", callback_data="lang:vi"),
        InlineKeyboardButton(text=f"{en_mark}🇺🇸 English", callback_data="lang:en"),
    )
    return kb.as_markup()


def force_sub_keyboard(channel: str, lang: str = "vi") -> InlineKeyboardMarkup:
    clean = channel.strip()
    url = clean if clean.startswith("http") else f"https://t.me/{clean.lstrip('@')}"
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=t("kb_join_channel", lang), url=url))
    kb.row(InlineKeyboardButton(text=t("kb_check_joined", lang), callback_data="check_sub"))
    return kb.as_markup()


def cancel_inline_kb(back_cb: str = "home", lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=t("kb_cancel", lang), callback_data=back_cb))
    return kb.as_markup()


def welcome_quick_kb(lang: str = "vi", miniapp_url: str | None = None) -> InlineKeyboardMarkup:
    from app.bot.handlers.profile import is_valid_https_miniapp_url

    kb = InlineKeyboardBuilder()
    if miniapp_url and is_valid_https_miniapp_url(miniapp_url):
        kb.row(
            InlineKeyboardButton(
                text=tp("kb_open_miniapp", lang),
                web_app=WebAppInfo(url=miniapp_url.strip()),
            )
        )
    kb.row(InlineKeyboardButton(text=ts("kb_checkin", lang), callback_data="checkin:do"))
    kb.row(
        InlineKeyboardButton(text=ts("kb_bestsellers", lang), callback_data="shop:best"),
        InlineKeyboardButton(text=ts("kb_favorites", lang), callback_data="shop:favs"),
    )
    kb.row(
        InlineKeyboardButton(text=tp("kb_profile", lang), callback_data="profile:view"),
        InlineKeyboardButton(text=tp("kb_redeem_gift", lang), callback_data="gift:prompt"),
    )
    return kb.as_markup()


def checkin_result_kb(lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=t("kb_shop_cats", lang), callback_data="shop:cats"),
        InlineKeyboardButton(text=ts("kb_redeem_points", lang), callback_data="aff:menu"),
    )
    kb.row(InlineKeyboardButton(text=ts("kb_home", lang), callback_data="home"))
    return kb.as_markup()


# --- Shop & Product Keyboards ---

def categories_kb(categories: list[tuple[Category, int]], lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=ts("kb_bestsellers", lang), callback_data="shop:best"),
        InlineKeyboardButton(text=ts("kb_deals", lang), callback_data="shop:deals"),
        InlineKeyboardButton(text=ts("kb_favorites", lang), callback_data="shop:favs"),
    )
    for cat, count in categories:
        kb.row(
            InlineKeyboardButton(
                text=f"{cat.emoji} {cat.name} ({count})",
                callback_data=f"cat:{cat.id}:0",
            )
        )
    kb.row(
        InlineKeyboardButton(text=t("kb_search", lang), callback_data="shop:search"),
        InlineKeyboardButton(text=t("kb_cart", lang), callback_data="cart:view"),
    )
    return kb.as_markup()


def products_list_kb(
    items: list[ProductWithStock],
    category_id: int,
    page: int = 0,
    page_size: int = 8,
    lang: str = "vi",
    nav_prefix: str | None = None,
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    start = page * page_size
    chunk = items[start : start + page_size]

    for pws in chunk:
        p = pws.product
        stock_tag = (
            t("stock_tag_count", lang, n=pws.available_stock)
            if pws.is_digital
            else t("stock_tag_service", lang)
        )
        if pws.is_digital and pws.available_stock <= 0:
            stock_tag = t("stock_tag_empty", lang)
        icon = "⚡" if pws.is_digital else "🛠️"
        disc_tag = ""
        if p.original_price and p.original_price > p.price:
            pct = int(((p.original_price - p.price) * 100) // p.original_price)
            if pct > 0:
                disc_tag = f" (-{pct}%)"
        kb.row(
            InlineKeyboardButton(
                text=f"{icon} {p.name} • {fmt_vnd(p.price, lang)}{disc_tag} [{stock_tag}]",
                callback_data=f"prod:{p.id}",
            )
        )

    cb_base = nav_prefix if nav_prefix is not None else f"cat:{category_id}"
    nav_btns: list[InlineKeyboardButton] = []
    if page > 0:
        nav_btns.append(
            InlineKeyboardButton(text=t("kb_prev_page", lang), callback_data=f"{cb_base}:{page - 1}")
        )
    if start + page_size < len(items):
        nav_btns.append(
            InlineKeyboardButton(text=t("kb_next_page", lang), callback_data=f"{cb_base}:{page + 1}")
        )
    if nav_btns:
        kb.row(*nav_btns)

    kb.row(
        InlineKeyboardButton(text=t("kb_cats", lang), callback_data="shop:cats"),
        InlineKeyboardButton(text=t("kb_cart", lang), callback_data="cart:view"),
    )
    return kb.as_markup()


def product_detail_kb(
    pws: ProductWithStock,
    lang: str = "vi",
    is_fav: bool = False,
    review_count: int = 0,
    restock_subscribed: bool = False,
) -> InlineKeyboardMarkup:
    p = pws.product
    kb = InlineKeyboardBuilder()
    if pws.in_stock:
        kb.row(
            InlineKeyboardButton(text=t("kb_buy_now", lang), callback_data=f"buy:{p.id}"),
            InlineKeyboardButton(text=t("kb_add_cart", lang), callback_data=f"cart:add:{p.id}"),
        )
    else:
        kb.row(InlineKeyboardButton(text=t("kb_out_of_stock", lang), callback_data="noop"))
        if pws.is_digital:
            restock_text = (
                ts("kb_restock_subscribed", lang)
                if restock_subscribed
                else ts("kb_restock_sub", lang)
            )
            kb.row(
                InlineKeyboardButton(
                    text=restock_text,
                    callback_data=f"restock:sub:{p.id}",
                )
            )

    fav_text = ts("kb_fav_remove", lang) if is_fav else ts("kb_fav_add", lang)
    kb.row(
        InlineKeyboardButton(text=fav_text, callback_data=f"fav:toggle:{p.id}"),
        InlineKeyboardButton(
            text=ts("kb_reviews_count", lang, count=review_count),
            callback_data=f"rev:list:{p.id}",
        ),
    )

    kb.row(
        InlineKeyboardButton(text=t("kb_back", lang), callback_data=f"cat:{p.category_id}:0"),
        InlineKeyboardButton(text=t("kb_shop_cats", lang), callback_data="shop:cats"),
    )
    return kb.as_markup()


def quick_buy_qty_kb(product_id: int, max_allowed: int, lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    presets = [q for q in (1, 2, 3, 5, 10, 20) if q <= max_allowed]
    if not presets:
        presets = [1]
    prefix = "Qty:" if lang == "en" else "SL:"
    row_btns = [
        InlineKeyboardButton(text=f"{prefix} {q}", callback_data=f"buyqty:{product_id}:{q}")
        for q in presets[:3]
    ]
    kb.row(*row_btns)
    if len(presets) > 3:
        kb.row(
            *[
                InlineKeyboardButton(text=f"{prefix} {q}", callback_data=f"buyqty:{product_id}:{q}")
                for q in presets[3:]
            ]
        )
    kb.row(
        InlineKeyboardButton(
            text=t("kb_custom_qty", lang), callback_data=f"buyqty_custom:{product_id}"
        )
    )
    kb.row(InlineKeyboardButton(text=t("kb_back_prod", lang), callback_data=f"prod:{product_id}"))
    return kb.as_markup()


def quick_buy_confirm_kb(
    product_id: int,
    qty: int,
    has_coupon: bool = False,
    lang: str = "vi",
    shortfall_amount: int = 0,
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if shortfall_amount > 0:
        kb.row(
            InlineKeyboardButton(
                text=ts("kb_depexact", lang, amount=fmt_vnd(shortfall_amount, lang)),
                callback_data=f"depexact:{shortfall_amount}",
            )
        )
    kb.row(
        InlineKeyboardButton(
            text=t("kb_confirm_pay", lang),
            callback_data=f"buyconfirm:{product_id}:{qty}",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text=t("kb_change_coupon", lang) if has_coupon else t("kb_enter_coupon", lang),
            callback_data=f"buycoupon:{product_id}:{qty}",
        ),
        InlineKeyboardButton(text=t("kb_topup_more", lang), callback_data="wallet:deposit"),
    )
    kb.row(InlineKeyboardButton(text=t("kb_cancel", lang), callback_data=f"prod:{product_id}"))
    return kb.as_markup()


def checkout_success_review_kb(
    order_id: int, product_id: int, lang: str = "vi"
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text=ts("kb_review_product", lang),
            callback_data=f"rev:start:{order_id}:{product_id}",
        )
    )
    return kb.as_markup()


# --- Product Reviews Keyboards ---

def product_reviews_kb(product_id: int, lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=t("kb_back_prod", lang), callback_data=f"prod:{product_id}"),
        InlineKeyboardButton(text=t("kb_shop_cats", lang), callback_data="shop:cats"),
    )
    return kb.as_markup()


def review_star_picker_kb(
    order_id: int, product_id: int, lang: str = "vi"
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="1⭐", callback_data=f"rev:rate:{order_id}:{product_id}:1"),
        InlineKeyboardButton(text="2⭐", callback_data=f"rev:rate:{order_id}:{product_id}:2"),
        InlineKeyboardButton(text="3⭐", callback_data=f"rev:rate:{order_id}:{product_id}:3"),
    )
    kb.row(
        InlineKeyboardButton(text="4⭐", callback_data=f"rev:rate:{order_id}:{product_id}:4"),
        InlineKeyboardButton(text="5⭐", callback_data=f"rev:rate:{order_id}:{product_id}:5"),
    )
    kb.row(
        InlineKeyboardButton(text=ts("kb_rev_back_order", lang), callback_data=f"ord:{order_id}")
    )
    return kb.as_markup()


def review_comment_kb(
    order_id: int, product_id: int, rating: int, lang: str = "vi"
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text=ts("kb_rev_skip", lang),
            callback_data=f"rev:skip:{order_id}:{product_id}:{rating}",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text=t("kb_cancel", lang),
            callback_data=f"rev:cancel:{order_id}",
        )
    )
    return kb.as_markup()


def review_submitted_kb(
    product_id: int, order_id: int, lang: str = "vi"
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text=ts("kb_rev_view_list", lang),
            callback_data=f"rev:list:{product_id}",
        )
    )
    kb.row(
        InlineKeyboardButton(text=t("kb_back_prod", lang), callback_data=f"prod:{product_id}"),
        InlineKeyboardButton(text=ts("kb_rev_back_order", lang), callback_data=f"ord:{order_id}"),
    )
    return kb.as_markup()


# --- Cart Keyboards ---

def cart_kb(
    product_rows: list[tuple[int, str, int]], has_coupon: bool = False, lang: str = "vi"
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
        kb.row(
            InlineKeyboardButton(text=t("kb_checkout_cart", lang), callback_data="cart:checkout"),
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


# --- Wallet & Deposit Keyboards ---

def wallet_menu_kb(lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=t("kb_deposit_vietqr", lang), callback_data="wallet:deposit"))
    kb.row(
        InlineKeyboardButton(text=t("kb_wallet_history", lang), callback_data="wallet:history"),
        InlineKeyboardButton(text=t("kb_wallet_deposits", lang), callback_data="wallet:deposits"),
    )
    return kb.as_markup()


def deposit_amount_kb(lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=fmt_vnd(20000, lang), callback_data="depamt:20000"),
        InlineKeyboardButton(text=fmt_vnd(50000, lang), callback_data="depamt:50000"),
        InlineKeyboardButton(text=fmt_vnd(100000, lang), callback_data="depamt:100000"),
    )
    kb.row(
        InlineKeyboardButton(text=fmt_vnd(200000, lang), callback_data="depamt:200000"),
        InlineKeyboardButton(text=fmt_vnd(500000, lang), callback_data="depamt:500000"),
        InlineKeyboardButton(text=fmt_vnd(1000000, lang), callback_data="depamt:1000000"),
    )
    kb.row(InlineKeyboardButton(text=t("kb_custom_amount", lang), callback_data="depamt:custom"))
    kb.row(InlineKeyboardButton(text=t("kb_back_wallet", lang), callback_data="wallet:menu"))
    return kb.as_markup()


def deposit_invoice_kb(deposit_id: int, lang: str = "vi") -> InlineKeyboardMarkup:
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
    kb.row(InlineKeyboardButton(text=t("kb_back_wallet", lang), callback_data="wallet:menu"))
    return kb.as_markup()


# --- Orders & Tickets ---

def orders_list_kb(orders: list[Order], lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for o in orders:
        icon = "✅" if o.status == "completed" else ("⏳" if o.status in ("pending", "processing") else "↩️")
        kb.row(
            InlineKeyboardButton(
                text=f"{icon} {o.order_code} • {fmt_vnd(o.total_amount, lang)}",
                callback_data=f"ord:{o.id}",
            )
        )
    kb.row(InlineKeyboardButton(text=t("kb_buy_more", lang), callback_data="shop:cats"))
    return kb.as_markup()


def order_detail_kb(order: Order, has_digital_payload: bool, lang: str = "vi") -> InlineKeyboardMarkup:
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
            text=t("kb_open_warranty", lang),
            callback_data=f"tknew:{order.id}",
        )
    )
    kb.row(InlineKeyboardButton(text=t("kb_orders_list", lang), callback_data="orders:list"))
    return kb.as_markup()


def tickets_menu_kb(
    tickets: list[Ticket], support_username: str = "", lang: str = "vi"
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=t("kb_new_ticket", lang), callback_data="tknew:0"))
    for tk in tickets[:8]:
        icon = "🟡" if tk.status == "open" else ("🔵" if tk.status == "answered" else "⚫")
        kb.row(
            InlineKeyboardButton(
                text=f"{icon} {tk.ticket_code} — {tk.subject[:26]}",
                callback_data=f"tkview:{tk.id}",
            )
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


def ticket_detail_kb(
    ticket: Ticket, is_admin_view: bool = False, lang: str = "vi"
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if ticket.status != "closed":
        cb = f"adm:tkreply:{ticket.id}" if is_admin_view else f"tkreply:{ticket.id}"
        kb.row(InlineKeyboardButton(text=t("kb_reply_ticket", lang), callback_data=cb))
        if is_admin_view:
            kb.row(InlineKeyboardButton(text=t("kb_close_ticket", lang), callback_data=f"adm:tkclose:{ticket.id}"))
    back = "adm:tickets" if is_admin_view else "tickets:list"
    kb.row(InlineKeyboardButton(text=t("kb_back", lang), callback_data=back))
    return kb.as_markup()


def _is_telegram_valid_public_url(url: str) -> bool:
    if not url:
        return False
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        return False
    host = (parsed.hostname or "").lower()
    if not host or host in ("localhost", "127.0.0.1", "0.0.0.0", "::1"):
        return False
    return "." in host


# --- Admin Panel Keyboards ---

def admin_home_kb(
    pending_orders: int = 0,
    pending_deposits: int = 0,
    open_tickets: int = 0,
    web_url: str = "",
    lang: str = "vi",
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=ta("kb_stats", lang), callback_data="adm:stats"),
        InlineKeyboardButton(text=ta("kb_backup", lang), callback_data="adm:backup"),
    )
    kb.row(
        InlineKeyboardButton(
            text=ta("kb_pending_orders", lang, n=pending_orders),
            callback_data="adm:pending_orders",
        ),
        InlineKeyboardButton(
            text=ta("kb_all_orders", lang),
            callback_data="adm:orders:all:0",
        ),
    )
    kb.row(
        InlineKeyboardButton(
            text=ta("kb_pending_deposits", lang, n=pending_deposits),
            callback_data="adm:deps:pending:0",
        ),
        InlineKeyboardButton(
            text=ta("kb_tickets", lang, n=open_tickets),
            callback_data="adm:tickets",
        ),
    )
    kb.row(
        InlineKeyboardButton(text=ta("kb_cats", lang), callback_data="adm:cats"),
        InlineKeyboardButton(text=ta("kb_prods", lang), callback_data="adm:prods:0"),
    )
    kb.row(
        InlineKeyboardButton(text=ta("kb_users", lang), callback_data="adm:users"),
        InlineKeyboardButton(text=ta("kb_coupons", lang), callback_data="adm:coupons"),
    )
    kb.row(
        InlineKeyboardButton(text=ta("kb_broadcast", lang), callback_data="adm:broadcast"),
        InlineKeyboardButton(text=ta("kb_settings", lang), callback_data="adm:settings"),
    )
    if _is_telegram_valid_public_url(web_url):
        kb.row(
            InlineKeyboardButton(
                text=ta("kb_web_admin", lang), url=f"{web_url.rstrip('/')}/admin"
            )
        )
    return kb.as_markup()


def admin_orders_list_kb(
    orders: list[Order],
    status: str = "all",
    page: int = 0,
    total_pages: int = 1,
    lang: str = "vi",
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()

    def _pill(key: str, st: str) -> InlineKeyboardButton:
        label = ta(key, lang)
        if status == st:
            label = f"✓ {label}"
        return InlineKeyboardButton(text=label, callback_data=f"adm:orders:{st}:0")

    kb.row(
        _pill("ord_filter_all", "all"),
        _pill("ord_filter_pending", "pending"),
        _pill("ord_filter_processing", "processing"),
    )
    kb.row(
        _pill("ord_filter_completed", "completed"),
        _pill("ord_filter_refunded", "refunded"),
    )
    kb.row(InlineKeyboardButton(text=ta("kb_ord_search", lang), callback_data="adm:ord_search"))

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

    if total_pages > 1:
        nav: list[InlineKeyboardButton] = []
        if page > 0:
            nav.append(
                InlineKeyboardButton(
                    text=ta("kb_prev", lang), callback_data=f"adm:orders:{status}:{page - 1}"
                )
            )
        nav.append(InlineKeyboardButton(text=f"📄 {page + 1}/{total_pages}", callback_data="adm:noop"))
        if page + 1 < total_pages:
            nav.append(
                InlineKeyboardButton(
                    text=ta("kb_next", lang), callback_data=f"adm:orders:{status}:{page + 1}"
                )
            )
        kb.row(*nav)

    kb.row(
        InlineKeyboardButton(text=ta("kb_ord_back_pending", lang), callback_data="adm:pending_orders"),
        InlineKeyboardButton(text=ta("kb_home", lang), callback_data="adm:home"),
    )
    return kb.as_markup()


def admin_deposit_action_kb(
    deposit_id: int,
    lang: str = "vi",
    back_cb: str | None = None,
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text=ta("kb_dep_approve", lang), callback_data=f"adm:dep_ok:{deposit_id}"
        )
    )
    kb.row(
        InlineKeyboardButton(
            text=ta("kb_dep_custom", lang), callback_data=f"adm:dep_custom:{deposit_id}"
        )
    )
    kb.row(
        InlineKeyboardButton(
            text=ta("kb_dep_reject", lang), callback_data=f"adm:dep_no:{deposit_id}"
        )
    )
    if back_cb:
        kb.row(InlineKeyboardButton(text=ta("kb_dep_back_list", lang), callback_data=back_cb))
    return kb.as_markup()


def admin_manual_order_kb(
    order_id: int,
    status: str,
    has_digital_payload: bool = False,
    user_id: int | None = None,
    back_cb: str = "adm:orders:all:0",
    lang: str = "vi",
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if status == "pending":
        kb.row(
            InlineKeyboardButton(
                text=ta("kb_ord_proc", lang), callback_data=f"adm:ord_proc:{order_id}"
            )
        )
    if status in ("pending", "processing"):
        kb.row(
            InlineKeyboardButton(
                text=ta("kb_ord_done", lang), callback_data=f"adm:ord_done:{order_id}"
            ),
            InlineKeyboardButton(
                text=ta("kb_ord_refund", lang), callback_data=f"adm:ord_refund:{order_id}"
            ),
        )
    elif status == "completed":
        kb.row(
            InlineKeyboardButton(
                text=ta("kb_ord_refund", lang), callback_data=f"adm:ord_refund:{order_id}"
            )
        )
    if has_digital_payload:
        kb.row(
            InlineKeyboardButton(
                text=ta("kb_ord_txt", lang), callback_data=f"adm:ord_txt:{order_id}"
            )
        )
    if user_id is not None:
        kb.row(
            InlineKeyboardButton(
                text=ta("kb_ord_view_user", lang), callback_data=f"adm:u_view:{user_id}"
            )
        )
    if back_cb not in ("adm:orders:all:0", "adm:pending_orders"):
        kb.row(InlineKeyboardButton(text=ta("kb_back", lang), callback_data=back_cb))
    kb.row(
        InlineKeyboardButton(text=ta("kb_ord_back_all", lang), callback_data="adm:orders:all:0"),
        InlineKeyboardButton(text=ta("kb_ord_back_pending", lang), callback_data="adm:pending_orders"),
    )
    return kb.as_markup()


def admin_products_kb(
    items: list[ProductWithStock],
    page: int = 0,
    total_pages: int = 1,
    lang: str = "vi",
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=ta("kb_add_prod", lang), callback_data="adm:add_prod"))
    for pws in items:
        p = pws.product
        st = (
            ta("prod_stock_short", lang, n=pws.available_stock)
            if pws.is_digital
            else ta("prod_service_short", lang)
        )
        vis = "🟢" if p.is_active else "🔴"
        kb.row(
            InlineKeyboardButton(
                text=f"{vis} #{p.id} {p.name[:22]} | {fmt_vnd(p.price, lang)} | {st}",
                callback_data=f"adm:prod:{p.id}",
            )
        )
    if total_pages > 1:
        nav: list[InlineKeyboardButton] = []
        if page > 0:
            nav.append(
                InlineKeyboardButton(
                    text=ta("kb_prev", lang), callback_data=f"adm:prods:{page - 1}"
                )
            )
        nav.append(InlineKeyboardButton(text=f"📄 {page + 1}/{total_pages}", callback_data="adm:noop"))
        if page + 1 < total_pages:
            nav.append(
                InlineKeyboardButton(
                    text=ta("kb_next", lang), callback_data=f"adm:prods:{page + 1}"
                )
            )
        kb.row(*nav)
    kb.row(InlineKeyboardButton(text=ta("kb_home", lang), callback_data="adm:home"))
    return kb.as_markup()


def admin_product_manage_kb(pws: ProductWithStock, lang: str = "vi") -> InlineKeyboardMarkup:
    p = pws.product
    kb = InlineKeyboardBuilder()
    if pws.is_digital:
        kb.row(
            InlineKeyboardButton(text=ta("kb_stock_in", lang), callback_data=f"adm:stock_in:{p.id}"),
            InlineKeyboardButton(text=ta("kb_stock_out", lang), callback_data=f"adm:stock_out:{p.id}"),
        )
        kb.row(
            InlineKeyboardButton(
                text=ta("kb_stock_clear", lang), callback_data=f"adm:stock_clear:{p.id}"
            )
        )
    kb.row(
        InlineKeyboardButton(text=ta("kb_prod_edit_name", lang), callback_data=f"adm:prod_name:{p.id}"),
        InlineKeyboardButton(text=ta("kb_prod_edit_price", lang), callback_data=f"adm:prod_price:{p.id}"),
    )
    kb.row(
        InlineKeyboardButton(text=ta("kb_prod_edit_desc", lang), callback_data=f"adm:prod_desc:{p.id}"),
        InlineKeyboardButton(text=ta("kb_prod_edit_img", lang), callback_data=f"adm:prod_img:{p.id}"),
    )
    if not pws.is_digital:
        kb.row(
            InlineKeyboardButton(
                text=ta("kb_prod_edit_warranty", lang), callback_data=f"adm:prod_warranty:{p.id}"
            ),
            InlineKeyboardButton(
                text=ta("kb_prod_edit_prompt", lang), callback_data=f"adm:prod_prompt:{p.id}"
            ),
        )
    else:
        kb.row(
            InlineKeyboardButton(
                text=ta("kb_prod_edit_warranty", lang), callback_data=f"adm:prod_warranty:{p.id}"
            )
        )
    kb.row(
        InlineKeyboardButton(
            text=ta("kb_prod_hide", lang) if p.is_active else ta("kb_prod_show", lang),
            callback_data=f"adm:prod_toggle:{p.id}",
        ),
        InlineKeyboardButton(text=ta("kb_prod_del", lang), callback_data=f"adm:prod_del:{p.id}"),
    )
    kb.row(InlineKeyboardButton(text=ta("kb_prod_list", lang), callback_data="adm:prods:0"))
    return kb.as_markup()


def admin_stock_clear_confirm_kb(product_id: int, lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text=ta("kb_stock_clear_ok", lang),
            callback_data=f"adm:stock_clear_ok:{product_id}",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text=ta("kb_cancel", lang),
            callback_data=f"adm:prod:{product_id}",
        )
    )
    return kb.as_markup()


def admin_users_hub_kb(lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=ta("kb_users_list", lang), callback_data="adm:users_list:0"))
    kb.row(InlineKeyboardButton(text=ta("kb_home", lang), callback_data="adm:home"))
    return kb.as_markup()


def admin_users_list_kb(
    users: list[User],
    page: int = 0,
    total_pages: int = 1,
    lang: str = "vi",
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for u in users:
        icon = "🚫" if u.is_banned else "👤"
        label = (u.full_name or f"User {u.id}")[:20]
        kb.row(
            InlineKeyboardButton(
                text=f"{icon} #{u.id} {label} • {fmt_vnd(u.balance, lang)}",
                callback_data=f"adm:u_view:{u.id}",
            )
        )
    if total_pages > 1:
        nav: list[InlineKeyboardButton] = []
        if page > 0:
            nav.append(
                InlineKeyboardButton(
                    text=ta("kb_prev", lang), callback_data=f"adm:users_list:{page - 1}"
                )
            )
        nav.append(InlineKeyboardButton(text=f"📄 {page + 1}/{total_pages}", callback_data="adm:noop"))
        if page + 1 < total_pages:
            nav.append(
                InlineKeyboardButton(
                    text=ta("kb_next", lang), callback_data=f"adm:users_list:{page + 1}"
                )
            )
        kb.row(*nav)
    kb.row(
        InlineKeyboardButton(text=ta("kb_user_search", lang), callback_data="adm:users"),
        InlineKeyboardButton(text=ta("kb_home", lang), callback_data="adm:home"),
    )
    return kb.as_markup()


def admin_user_manage_kb(
    user_id: int, is_banned: bool, lang: str = "vi"
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=ta("kb_u_bal", lang), callback_data=f"adm:u_bal:{user_id}"),
        InlineKeyboardButton(text=ta("kb_u_pts", lang), callback_data=f"adm:u_pts:{user_id}"),
    )
    kb.row(
        InlineKeyboardButton(text=ta("kb_u_orders", lang), callback_data=f"adm:u_orders:{user_id}"),
        InlineKeyboardButton(text=ta("kb_u_wallet", lang), callback_data=f"adm:u_wallet:{user_id}"),
    )
    kb.row(
        InlineKeyboardButton(
            text=ta("kb_u_unban", lang) if is_banned else ta("kb_u_ban", lang),
            callback_data=f"adm:u_ban:{user_id}",
        )
    )
    kb.row(
        InlineKeyboardButton(text=ta("kb_users_list", lang), callback_data="adm:users_list:0"),
        InlineKeyboardButton(text=ta("kb_home", lang), callback_data="adm:home"),
    )
    return kb.as_markup()


def admin_coupons_kb(coupons: list[Coupon], lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=ta("kb_coupon_add", lang), callback_data="adm:coupon_add"))
    for c in coupons[:15]:
        state = "🟢" if c.is_active else "🔴"
        val = f"{c.discount_value}%" if c.discount_type == "percent" else fmt_vnd(c.discount_value, lang)
        kb.row(
            InlineKeyboardButton(
                text=f"{state} {c.code} (-{val}) [{c.used_count}/{c.max_uses or '∞'}]",
                callback_data=f"adm:coupon_toggle:{c.id}",
            ),
            InlineKeyboardButton(text="🗑️", callback_data=f"adm:coupon_del:{c.id}"),
        )
    kb.row(InlineKeyboardButton(text=ta("kb_home", lang), callback_data="adm:home"))
    return kb.as_markup()


def affiliate_kb(
    points: int,
    min_redeem: int,
    point_rate: int,
    lang: str = "vi",
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if points >= min_redeem:
        kb.row(
            InlineKeyboardButton(
                text=t("kb_redeem_all", lang, pts=f"{points:,}", vnd=fmt_vnd(points * point_rate, lang)),
                callback_data="aff:redeem_all",
            )
        )
        kb.row(
            InlineKeyboardButton(
                text=t("kb_redeem_custom", lang),
                callback_data="aff:redeem_custom",
            )
        )
    kb.row(InlineKeyboardButton(text=t("kb_point_history", lang), callback_data="aff:history"))
    return kb.as_markup()


def admin_settings_kb(settings_map: dict[str, str], lang: str = "vi") -> InlineKeyboardMarkup:
    maint = settings_map.get("maintenance_mode", "0") == "1"
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=ta("kb_set_shop_name", lang), callback_data="adm:set:shop_name"),
        InlineKeyboardButton(text=ta("kb_set_welcome", lang), callback_data="adm:set:welcome_message"),
    )
    kb.row(
        InlineKeyboardButton(text=ta("kb_set_bank_id", lang), callback_data="adm:set:bank_id"),
        InlineKeyboardButton(text=ta("kb_set_bank_acc", lang), callback_data="adm:set:bank_account_no"),
    )
    kb.row(
        InlineKeyboardButton(text=ta("kb_set_bank_owner", lang), callback_data="adm:set:bank_account_name"),
        InlineKeyboardButton(text=ta("kb_set_prefix", lang), callback_data="adm:set:payment_prefix"),
    )
    kb.row(
        InlineKeyboardButton(text=ta("kb_set_min_dep", lang), callback_data="adm:set:min_deposit_amount"),
        InlineKeyboardButton(text=ta("kb_set_ref_signup", lang), callback_data="adm:set:referral_signup_points"),
    )
    kb.row(
        InlineKeyboardButton(text=ta("kb_set_ref_order", lang), callback_data="adm:set:referral_order_vnd_per_point"),
        InlineKeyboardButton(text=ta("kb_set_pt_rate", lang), callback_data="adm:set:point_to_vnd_rate"),
    )
    kb.row(
        InlineKeyboardButton(text=ta("kb_set_min_pts", lang), callback_data="adm:set:min_redeem_points"),
        InlineKeyboardButton(text=ta("kb_set_force_sub", lang), callback_data="adm:set:force_sub_channel"),
    )
    kb.row(
        InlineKeyboardButton(text=ta("kb_set_support", lang), callback_data="adm:set:support_username"),
    )
    kb.row(
        InlineKeyboardButton(
            text=ta("kb_maint_on", lang) if maint else ta("kb_maint_off", lang),
            callback_data="adm:toggle_maint",
        )
    )
    kb.row(InlineKeyboardButton(text=ta("kb_home", lang), callback_data="adm:home"))
    return kb.as_markup()


def admin_deposits_list_kb(
    deposits: list[Deposit],
    status: str = "pending",
    page: int = 0,
    total_pages: int = 1,
    lang: str = "vi",
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()

    def _pill(key: str, st: str) -> InlineKeyboardButton:
        label = ta(key, lang)
        if status == st:
            label = f"✓ {label}"
        return InlineKeyboardButton(text=label, callback_data=f"adm:deps:{st}:0")

    kb.row(_pill("dep_filter_pending", "pending"), _pill("dep_filter_all", "all"))
    kb.row(_pill("dep_filter_approved", "approved"), _pill("dep_filter_rejected", "rejected"))

    icon_map = {"pending": "⏳", "approved": "✅", "rejected": "❌", "expired": "⌛"}
    for d in deposits:
        icon = icon_map.get(d.status, "💳")
        photo_tag = " 📸" if d.receipt_file_id else ""
        shown_amt = fmt_vnd(d.actual_amount or d.amount, lang)
        kb.row(
            InlineKeyboardButton(
                text=f"{icon} {d.deposit_code} • {shown_amt} (U#{d.user_id}){photo_tag}",
                callback_data=f"adm:dep_view:{d.id}",
            )
        )

    if total_pages > 1:
        nav: list[InlineKeyboardButton] = []
        if page > 0:
            nav.append(
                InlineKeyboardButton(
                    text=ta("kb_prev", lang), callback_data=f"adm:deps:{status}:{page - 1}"
                )
            )
        nav.append(InlineKeyboardButton(text=f"📄 {page + 1}/{total_pages}", callback_data="adm:noop"))
        if page + 1 < total_pages:
            nav.append(
                InlineKeyboardButton(
                    text=ta("kb_next", lang), callback_data=f"adm:deps:{status}:{page + 1}"
                )
            )
        kb.row(*nav)

    kb.row(InlineKeyboardButton(text=ta("kb_home", lang), callback_data="adm:home"))
    return kb.as_markup()
