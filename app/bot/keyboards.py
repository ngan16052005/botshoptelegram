from __future__ import annotations

from urllib.parse import urlparse

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

from app.bot.utils import fmt_vnd
from app.i18n import btn_texts, t
from app.models import Category, Coupon, Deposit, Order, Ticket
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


# --- Shop & Product Keyboards ---

def categories_kb(categories: list[tuple[Category, int]], lang: str = "vi") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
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
        kb.row(
            InlineKeyboardButton(
                text=f"{icon} {p.name} • {fmt_vnd(p.price, lang)} [{stock_tag}]",
                callback_data=f"prod:{p.id}",
            )
        )

    nav_btns: list[InlineKeyboardButton] = []
    if page > 0:
        nav_btns.append(
            InlineKeyboardButton(text=t("kb_prev_page", lang), callback_data=f"cat:{category_id}:{page - 1}")
        )
    if start + page_size < len(items):
        nav_btns.append(
            InlineKeyboardButton(text=t("kb_next_page", lang), callback_data=f"cat:{category_id}:{page + 1}")
        )
    if nav_btns:
        kb.row(*nav_btns)

    kb.row(
        InlineKeyboardButton(text=t("kb_cats", lang), callback_data="shop:cats"),
        InlineKeyboardButton(text=t("kb_cart", lang), callback_data="cart:view"),
    )
    return kb.as_markup()


def product_detail_kb(pws: ProductWithStock, lang: str = "vi") -> InlineKeyboardMarkup:
    p = pws.product
    kb = InlineKeyboardBuilder()
    if pws.in_stock:
        kb.row(
            InlineKeyboardButton(text=t("kb_buy_now", lang), callback_data=f"buy:{p.id}"),
            InlineKeyboardButton(text=t("kb_add_cart", lang), callback_data=f"cart:add:{p.id}"),
        )
    else:
        kb.row(InlineKeyboardButton(text=t("kb_out_of_stock", lang), callback_data="noop"))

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
    product_id: int, qty: int, has_coupon: bool = False, lang: str = "vi"
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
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
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="📊 Thống kê chi tiết", callback_data="adm:stats"),
        InlineKeyboardButton(text="💾 Backup DB", callback_data="adm:backup"),
    )
    kb.row(
        InlineKeyboardButton(
            text=f"⏳ Đơn thủ công ({pending_orders})",
            callback_data="adm:pending_orders",
        ),
        InlineKeyboardButton(
            text=f"💳 Duyệt nạp ({pending_deposits})",
            callback_data="adm:pending_deposits",
        ),
    )
    kb.row(
        InlineKeyboardButton(text="📂 Danh mục", callback_data="adm:cats"),
        InlineKeyboardButton(text="📦 Sản phẩm & Kho", callback_data="adm:prods"),
    )
    kb.row(
        InlineKeyboardButton(text="👥 Khách hàng", callback_data="adm:users"),
        InlineKeyboardButton(text="🎟️ Mã giảm giá", callback_data="adm:coupons"),
    )
    kb.row(
        InlineKeyboardButton(text=f"🎫 Tickets ({open_tickets})", callback_data="adm:tickets"),
        InlineKeyboardButton(text="📣 Broadcast", callback_data="adm:broadcast"),
    )
    kb.row(InlineKeyboardButton(text="⚙️ Cài đặt Shop & Bank", callback_data="adm:settings"))
    if _is_telegram_valid_public_url(web_url):
        kb.row(InlineKeyboardButton(text="🌐 Mở Web Admin Dashboard", url=f"{web_url.rstrip('/')}/admin"))
    return kb.as_markup()


def admin_deposit_action_kb(deposit_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="✅ Duyệt cộng tiền", callback_data=f"adm:dep_ok:{deposit_id}"),
        InlineKeyboardButton(text="❌ Từ chối", callback_data=f"adm:dep_no:{deposit_id}"),
    )
    return kb.as_markup()


def admin_manual_order_kb(order_id: int, status: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if status == "pending":
        kb.row(InlineKeyboardButton(text="⚙️ Nhận xử lý", callback_data=f"adm:ord_proc:{order_id}"))
    if status in ("pending", "processing"):
        kb.row(
            InlineKeyboardButton(text="✅ Giao kết quả", callback_data=f"adm:ord_done:{order_id}"),
            InlineKeyboardButton(text="↩️ Hoàn tiền", callback_data=f"adm:ord_refund:{order_id}"),
        )
    kb.row(InlineKeyboardButton(text="⬅️ Đơn chờ", callback_data="adm:pending_orders"))
    return kb.as_markup()


def admin_products_kb(items: list[ProductWithStock]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="➕ Thêm sản phẩm mới", callback_data="adm:add_prod"))
    for pws in items[:25]:
        p = pws.product
        st = f"Kho:{pws.available_stock}" if pws.is_digital else "Dịch vụ"
        vis = "🟢" if p.is_active else "🔴"
        kb.row(
            InlineKeyboardButton(
                text=f"{vis} #{p.id} {p.name[:22]} | {fmt_vnd(p.price)} | {st}",
                callback_data=f"adm:prod:{p.id}",
            )
        )
    kb.row(InlineKeyboardButton(text="⬅️ Admin Home", callback_data="adm:home"))
    return kb.as_markup()


def admin_product_manage_kb(pws: ProductWithStock) -> InlineKeyboardMarkup:
    p = pws.product
    kb = InlineKeyboardBuilder()
    if pws.is_digital:
        kb.row(
            InlineKeyboardButton(text="📥 Nhập kho (text/.txt)", callback_data=f"adm:stock_in:{p.id}"),
            InlineKeyboardButton(text="📤 Xuất kho chưa bán", callback_data=f"adm:stock_out:{p.id}"),
        )
    kb.row(
        InlineKeyboardButton(text="💲 Đổi giá", callback_data=f"adm:prod_price:{p.id}"),
        InlineKeyboardButton(
            text="🔴 Ẩn SP" if p.is_active else "🟢 Hiện SP",
            callback_data=f"adm:prod_toggle:{p.id}",
        ),
    )
    kb.row(InlineKeyboardButton(text="🗑️ Xóa sản phẩm", callback_data=f"adm:prod_del:{p.id}"))
    kb.row(InlineKeyboardButton(text="⬅️ Danh sách SP", callback_data="adm:prods"))
    return kb.as_markup()


def admin_coupons_kb(coupons: list[Coupon]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="➕ Tạo mã giảm giá mới", callback_data="adm:coupon_add"))
    for c in coupons[:15]:
        state = "🟢" if c.is_active else "🔴"
        val = f"{c.discount_value}%" if c.discount_type == "percent" else fmt_vnd(c.discount_value)
        kb.row(
            InlineKeyboardButton(
                text=f"{state} {c.code} (-{val}) [{c.used_count}/{c.max_uses or '∞'}]",
                callback_data=f"adm:coupon_toggle:{c.id}",
            ),
            InlineKeyboardButton(text="🗑️", callback_data=f"adm:coupon_del:{c.id}"),
        )
    kb.row(InlineKeyboardButton(text="⬅️ Admin Home", callback_data="adm:home"))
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


def admin_settings_kb(settings_map: dict[str, str]) -> InlineKeyboardMarkup:
    maint = settings_map.get("maintenance_mode", "0") == "1"
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="🏷️ Tên Shop", callback_data="adm:set:shop_name"),
        InlineKeyboardButton(text="👋 Lời chào", callback_data="adm:set:welcome_message"),
    )
    kb.row(
        InlineKeyboardButton(text="🏦 Mã Bank (VietQR)", callback_data="adm:set:bank_id"),
        InlineKeyboardButton(text="🔢 Số TK Bank", callback_data="adm:set:bank_account_no"),
    )
    kb.row(
        InlineKeyboardButton(text="👤 Tên chủ TK", callback_data="adm:set:bank_account_name"),
        InlineKeyboardButton(text="🔖 Tiền tố nạp", callback_data="adm:set:payment_prefix"),
    )
    kb.row(
        InlineKeyboardButton(text="💵 Nạp tối thiểu", callback_data="adm:set:min_deposit_amount"),
        InlineKeyboardButton(text="🌟 Điểm mời /start", callback_data="adm:set:referral_signup_points"),
    )
    kb.row(
        InlineKeyboardButton(text="🛍️ VNĐ / 1 điểm đơn", callback_data="adm:set:referral_order_vnd_per_point"),
        InlineKeyboardButton(text="💱 Tỷ giá 1 điểm→VNĐ", callback_data="adm:set:point_to_vnd_rate"),
    )
    kb.row(
        InlineKeyboardButton(text="🎯 Mốc đổi tối thiểu", callback_data="adm:set:min_redeem_points"),
        InlineKeyboardButton(text="📢 Kênh bắt buộc sub", callback_data="adm:set:force_sub_channel"),
    )
    kb.row(
        InlineKeyboardButton(text="💬 Support @user", callback_data="adm:set:support_username"),
    )
    kb.row(
        InlineKeyboardButton(
            text="🔧 Bảo trì: ĐANG BẬT (Bấm tắt)" if maint else "🟢 Bảo trì: ĐANG TẮT (Bấm bật)",
            callback_data="adm:toggle_maint",
        )
    )
    kb.row(InlineKeyboardButton(text="⬅️ Admin Home", callback_data="adm:home"))
    return kb.as_markup()


def admin_deposits_list_kb(deposits: list[Deposit]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for d in deposits[:15]:
        kb.row(
            InlineKeyboardButton(
                text=f"💳 {d.deposit_code} • {fmt_vnd(d.amount)} (U#{d.user_id})",
                callback_data=f"adm:dep_view:{d.id}",
            )
        )
    kb.row(InlineKeyboardButton(text="⬅️ Admin Home", callback_data="adm:home"))
    return kb.as_markup()
