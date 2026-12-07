from __future__ import annotations

from typing import Any

from app.i18n import normalize_lang

BUYER_MESSAGES: dict[str, dict[str, str]] = {
    # --- Common ---
    "invalid_action": {
        "vi": "Dữ liệu thao tác không hợp lệ!",
        "en": "Invalid action payload!",
    },
    "kb_prev": {"vi": "⬅️ Trang trước", "en": "⬅️ Previous"},
    "kb_next": {"vi": "Trang sau ➡️", "en": "Next ➡️"},
    "kb_open_cart": {"vi": "🛒 Mở giỏ hàng ngay", "en": "🛒 Open Cart Now"},
    "kb_back_order": {"vi": "⬅️ Quay lại đơn hàng", "en": "⬅️ Back to Order"},

    # --- Orders ---
    "ord_filter_all": {"vi": "Tất cả", "en": "All"},
    "ord_filter_completed": {"vi": "✅ Hoàn thành", "en": "✅ Completed"},
    "ord_filter_pending": {"vi": "⏳ Chờ xử lý", "en": "⏳ Pending"},
    "ord_filter_refunded": {"vi": "↩️ Hoàn tiền", "en": "↩️ Refunded"},
    "orders_paginated_title": {
        "vi": (
            "📦 <b>ĐƠN HÀNG CỦA BẠN ({total})</b>\n"
            "• Bộ lọc: <b>{filter_label}</b> | Trang <b>{page}/{total_pages}</b>\n"
            "Bấm vào mã đơn để xem chi tiết &amp; tải lại sản phẩm:"
        ),
        "en": (
            "📦 <b>YOUR ORDERS ({total})</b>\n"
            "• Filter: <b>{filter_label}</b> | Page <b>{page}/{total_pages}</b>\n"
            "Tap an order code to view details &amp; re-download items:"
        ),
    },
    "orders_filter_empty": {
        "vi": (
            "📦 <b>ĐƠN HÀNG CỦA BẠN</b>\n"
            "• Bộ lọc: <b>{filter_label}</b>\n\n"
            "<i>Bạn chưa có đơn hàng nào ở trạng thái này.</i>"
        ),
        "en": (
            "📦 <b>YOUR ORDERS</b>\n"
            "• Filter: <b>{filter_label}</b>\n\n"
            "<i>You have no orders with this status yet.</i>"
        ),
    },
    "kb_order_search": {"vi": "🔎 Tra cứu mã đơn", "en": "🔎 Lookup Order Code"},
    "kb_order_reorder": {"vi": "🔁 Mua lại nhanh", "en": "🔁 Quick Reorder"},
    "order_search_prompt": {
        "vi": (
            "🔎 <b>TRA CỨU ĐƠN HÀNG CỦA BẠN</b>\n"
            "Nhập chính xác <b>mã đơn hàng</b> (VD: <code>ORD261207ABC123</code>):"
        ),
        "en": (
            "🔎 <b>LOOKUP YOUR ORDER</b>\n"
            "Enter your exact <b>order code</b> (e.g. <code>ORD261207ABC123</code>):"
        ),
    },
    "order_search_empty": {
        "vi": "❌ Vui lòng nhập mã đơn hàng hợp lệ.",
        "en": "❌ Please enter a valid order code.",
    },
    "order_search_not_found": {
        "vi": (
            "❌ Không tìm thấy đơn hàng có mã <code>{code}</code> thuộc tài khoản của bạn.\n"
            "Vui lòng kiểm tra lại mã hoặc bấm Hủy:"
        ),
        "en": (
            "❌ No order with code <code>{code}</code> was found under your account.\n"
            "Please check the code and try again, or tap Cancel:"
        ),
    },
    "reorder_added_alert": {
        "vi": "🔁 Đã thêm {count} sản phẩm vào giỏ hàng!",
        "en": "🔁 Added {count} item(s) to your cart!",
    },
    "reorder_none_available_alert": {
        "vi": "⚠️ Các sản phẩm trong đơn này hiện đã hết hàng hoặc ngừng bán!",
        "en": "⚠️ All items in this order are currently out of stock or unavailable!",
    },
    "reorder_summary_title": {
        "vi": (
            "🔁 <b>MUA LẠI NHANH ĐƠN {code}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "✅ <b>Đã thêm vào giỏ hàng:</b>\n"
            "{added_lines}{skipped_block}"
        ),
        "en": (
            "🔁 <b>QUICK REORDER FOR {code}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "✅ <b>Added to your cart:</b>\n"
            "{added_lines}{skipped_block}"
        ),
    },
    "reorder_skipped_block": {
        "vi": "\n\n⚠️ <b>Bỏ qua (không khả dụng):</b>\n{skipped_lines}",
        "en": "\n\n⚠️ <b>Skipped (unavailable):</b>\n{skipped_lines}",
    },
    "reorder_reason_unavailable": {"vi": "Ngừng bán", "en": "Unavailable"},
    "reorder_reason_oos": {"vi": "Hết hàng", "en": "Out of stock"},
    "reorder_qty_clamped": {
        "vi": "điều chỉnh theo kho: ×{qty}",
        "en": "clamped to stock: ×{qty}",
    },

    # --- Cart ---
    "cart_line_stock_warn": {
        "vi": " — ⚠️ <i>Kho chỉ còn {stock}</i>",
        "en": " — ⚠️ <i>Only {stock} left in stock</i>",
    },
    "cart_line_oos_warn": {
        "vi": " — ⚠️ <i>Hết hàng trong kho</i>",
        "en": " — ⚠️ <i>Out of stock</i>",
    },
    "cart_stock_warning_banner": {
        "vi": (
            "\n⚠️ <b>Cảnh báo tồn kho:</b> Một số sản phẩm vượt quá tồn kho hiện tại. "
            "Bấm <b>Tự điều chỉnh giỏ theo kho</b> để cập nhật ngay!"
        ),
        "en": (
            "\n⚠️ <b>Stock warning:</b> Some items exceed available stock. "
            "Tap <b>Auto-fix Cart to Stock</b> to update automatically!"
        ),
    },
    "cart_shortfall_line": {
        "vi": "\n⚠️ Thiếu <b>{missing}</b> để thanh toán — bấm nạp nhanh bên dưới!",
        "en": "\n⚠️ Short by <b>{missing}</b> to checkout — tap quick top-up below!",
    },
    "cart_shortfall_min_line": {
        "vi": (
            "\n⚠️ Thiếu <b>{missing}</b> (mức nạp tối thiểu <b>{min_dep}</b>) — "
            "bấm nạp nhanh bên dưới!"
        ),
        "en": (
            "\n⚠️ Short by <b>{missing}</b> (min top-up <b>{min_dep}</b>) — "
            "tap quick top-up below!"
        ),
    },
    "cart_balance_ready_line": {
        "vi": "\n✅ Đủ số dư để thanh toán ngay",
        "en": "\n✅ Sufficient balance for instant checkout",
    },
    "kb_cart_autofix": {
        "vi": "🔧 Tự điều chỉnh giỏ theo kho",
        "en": "🔧 Auto-fix Cart to Stock",
    },
    "kb_cart_depexact": {
        "vi": "💳 Nạp đúng số thiếu (+{amount})",
        "en": "💳 Top-up Shortfall (+{amount})",
    },
    "cart_autofix_done": {
        "vi": "🔧 Đã điều chỉnh giỏ hàng (cập nhật {adjusted}, xóa {removed})!",
        "en": "🔧 Cart adjusted ({adjusted} updated, {removed} removed)!",
    },
    "cart_autofix_none": {
        "vi": "✅ Giỏ hàng của bạn đã khớp tồn kho hiện tại!",
        "en": "✅ Your cart already matches current stock!",
    },

    # --- Wallet & VietQR ---
    "kb_personal_qr": {
        "vi": "⚡ QR Nạp nhanh cá nhân",
        "en": "⚡ Personal Fast-Topup QR",
    },
    "kb_dep_cancel": {
        "vi": "❌ Hủy lệnh nạp này",
        "en": "❌ Cancel This Top-up",
    },
    "kb_dep_new": {
        "vi": "💳 Tạo lệnh nạp mới",
        "en": "💳 Create New Top-up",
    },
    "wallet_personal_qr_caption": {
        "vi": (
            "⚡ <b>MÃ VIETQR NẠP NHANH CÁ NHÂN (DÙNG NHIỀU LẦN)</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Ngân hàng: <b>{bank_id}</b>\n"
            "• Số tài khoản: <code>{acc_no}</code>\n"
            "• Chủ tài khoản: <b>{acc_name}</b>\n"
            "• Nội dung CK cố định (chạm để copy): <code>{code}</code>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "💡 Quét mã này trên app ngân hàng và <b>nhập số tiền bất kỳ</b>. "
            "Giữ nguyên nội dung <code>{code}</code> để hệ thống tự động cộng ví sau 3–10 giây!"
        ),
        "en": (
            "⚡ <b>PERSONAL REUSABLE FAST-TOPUP VIETQR</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Bank: <b>{bank_id}</b>\n"
            "• Account No: <code>{acc_no}</code>\n"
            "• Account Name: <b>{acc_name}</b>\n"
            "• Permanent Memo (tap to copy): <code>{code}</code>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "💡 Scan this QR in your banking app and <b>enter any amount</b>. "
            "Keep the memo <code>{code}</code> unchanged for automatic wallet credit in 3–10 seconds!"
        ),
    },
    "dep_not_found": {
        "vi": "Không tìm thấy giao dịch nạp tiền!",
        "en": "Deposit transaction not found!",
    },
    "dep_cancel_not_pending": {
        "vi": "⚠️ Chỉ có thể hủy lệnh nạp đang ở trạng thái chờ xử lý!",
        "en": "⚠️ Only pending top-up requests can be cancelled!",
    },
    "dep_not_pending_receipt": {
        "vi": "⚠️ Lệnh nạp này không còn ở trạng thái chờ duyệt!",
        "en": "⚠️ This deposit is no longer pending approval!",
    },
    "dep_cancelled_alert": {
        "vi": "✅ Đã hủy lệnh nạp tiền!",
        "en": "✅ Top-up request cancelled!",
    },
    "dep_cancelled_card": {
        "vi": (
            "❌ <b>ĐÃ HỦY LỆNH NẠP <code>{code}</code></b>\n"
            "• Số tiền: <b>{amount}</b>\n"
            "• Trạng thái: ❌ Đã hủy\n\n"
            "Bạn có thể tạo lệnh nạp mới bất cứ lúc nào."
        ),
        "en": (
            "❌ <b>TOP-UP REQUEST <code>{code}</code> CANCELLED</b>\n"
            "• Amount: <b>{amount}</b>\n"
            "• Status: ❌ Cancelled\n\n"
            "You can create a new top-up request anytime."
        ),
    },
    "dep_status_cancelled": {
        "vi": "❌ Lệnh nạp này đã bị hủy trước đó.",
        "en": "❌ This top-up request was already cancelled.",
    },
    "wallet_history_paginated_title": {
        "vi": "📜 <b>LỊCH SỬ BIẾN ĐỘNG SỐ DƯ ({total})</b> — Trang <b>{page}/{total_pages}</b>\n",
        "en": "📜 <b>WALLET LEDGER HISTORY ({total})</b> — Page <b>{page}/{total_pages}</b>\n",
    },
    "wallet_deposits_paginated_title": {
        "vi": "🧾 <b>LỆNH NẠP TIỀN ({total})</b> — Trang <b>{page}/{total_pages}</b>\n",
        "en": "🧾 <b>TOP-UP REQUESTS ({total})</b> — Page <b>{page}/{total_pages}</b>\n",
    },

    # --- Tickets ---
    "tickets_hub_paginated": {
        "vi": (
            "🎫 <b>TRUNG TÂM HỖ TRỢ &amp; BẢO HÀNH ({total} ticket)</b> — "
            "Trang <b>{page}/{total_pages}</b>\n"
            "Tạo ticket mới hoặc bấm vào ticket bên dưới để xem phản hồi:"
        ),
        "en": (
            "🎫 <b>SUPPORT &amp; WARRANTY CENTER ({total} tickets)</b> — "
            "Page <b>{page}/{total_pages}</b>\n"
            "Open a new ticket or tap one below to view replies:"
        ),
    },
    "tickets_empty_hint": {
        "vi": "\n\n<i>Bạn chưa có ticket hỗ trợ nào.</i>",
        "en": "\n\n<i>You haven't created any support tickets yet.</i>",
    },
    "kb_ticket_self_close": {
        "vi": "✅ Đã xong — Đóng ticket",
        "en": "✅ Resolved — Close Ticket",
    },
    "kb_ticket_view_order": {
        "vi": "🧾 Xem đơn liên quan",
        "en": "🧾 View Related Order",
    },
    "ticket_not_found": {
        "vi": "Không tìm thấy ticket!",
        "en": "Ticket not found!",
    },
    "ticket_already_closed": {
        "vi": "Ticket này đã được đóng trước đó!",
        "en": "This ticket is already closed!",
    },
    "ticket_closed_alert": {
        "vi": "✅ Đã đóng ticket thành công!",
        "en": "✅ Ticket closed successfully!",
    },
    "ticket_reply_closed_err": {
        "vi": "❌ Ticket này đã đóng. Vui lòng tạo ticket mới nếu cần hỗ trợ thêm.",
        "en": "❌ This ticket is closed. Please open a new ticket if you still need help.",
    },
}


def tb(key: str, lang: str = "vi", **kwargs: Any) -> str:
    """Translate a buyer UX string into VI or EN."""
    norm = normalize_lang(lang)
    entry = BUYER_MESSAGES.get(key)
    if entry is None:
        return key
    template = entry.get(norm) or entry.get("vi") or key
    if kwargs:
        return template.format(**kwargs)
    return template
