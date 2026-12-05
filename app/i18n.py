from __future__ import annotations

from typing import Any

SUPPORTED_LANGS = ("vi", "en")


def normalize_lang(code: str | None, default: str = "vi") -> str:
    if not code:
        return default
    c = code.strip().lower()
    if c.startswith("en"):
        return "en"
    if c.startswith("vi"):
        return "vi"
    return default


# --- Bilingual Text Catalog ---

MESSAGES: dict[str, dict[str, str]] = {
    # Main Reply Buttons
    "btn_shop": {"vi": "🛍️ Cửa hàng", "en": "🛍️ Shop"},
    "btn_cart": {"vi": "🛒 Giỏ hàng", "en": "🛒 Cart"},
    "btn_wallet": {"vi": "💰 Nạp tiền / Ví", "en": "💰 Wallet / Top-up"},
    "btn_orders": {"vi": "📦 Đơn hàng", "en": "📦 My Orders"},
    "btn_affiliate": {"vi": "🎁 Cộng tác viên", "en": "🎁 Affiliate"},
    "btn_support": {"vi": "🎫 Hỗ trợ / Bảo hành", "en": "🎫 Support / Warranty"},
    "btn_search": {"vi": "🔎 Tìm sản phẩm", "en": "🔎 Search"},
    "btn_lang": {"vi": "🌐 Ngôn ngữ / EN", "en": "🌐 Language / VI"},
    "btn_admin": {"vi": "⚙️ Quản trị Admin", "en": "⚙️ Admin Panel"},

    # Common buttons
    "kb_cancel": {"vi": "❌ Hủy thao tác", "en": "❌ Cancel"},
    "kb_back": {"vi": "⬅️ Quay lại", "en": "⬅️ Back"},
    "kb_cats": {"vi": "⬅️ Danh mục", "en": "⬅️ Categories"},
    "kb_shop_cats": {"vi": "🛍️ Danh mục", "en": "🛍️ Categories"},
    "kb_continue_shop": {"vi": "🛍️ Tiếp tục mua sắm", "en": "🛍️ Continue Shopping"},
    "kb_buy_more": {"vi": "🛍️ Mua thêm", "en": "🛍️ Shop More"},
    "kb_search": {"vi": "🔎 Tìm kiếm", "en": "🔎 Search"},
    "kb_cart": {"vi": "🛒 Giỏ hàng", "en": "🛒 Cart"},
    "kb_prev_page": {"vi": "⬅️ Trang trước", "en": "⬅️ Previous"},
    "kb_next_page": {"vi": "Trang sau ➡️", "en": "Next ➡️"},
    "kb_buy_now": {"vi": "⚡ Mua ngay", "en": "⚡ Buy Now"},
    "kb_add_cart": {"vi": "🛒 Thêm vào giỏ", "en": "🛒 Add to Cart"},
    "kb_out_of_stock": {"vi": "🚫 Tạm hết hàng", "en": "🚫 Out of Stock"},
    "kb_custom_qty": {"vi": "✏️ Nhập số lượng khác", "en": "✏️ Custom Quantity"},
    "kb_back_prod": {"vi": "⬅️ Quay lại sản phẩm", "en": "⬅️ Back to Product"},
    "kb_confirm_pay": {"vi": "✅ Xác nhận thanh toán bằng Ví", "en": "✅ Pay with Wallet"},
    "kb_change_coupon": {"vi": "🎟️ Đổi mã giảm giá", "en": "🎟️ Change Coupon"},
    "kb_enter_coupon": {"vi": "🎟️ Nhập mã giảm giá", "en": "🎟️ Apply Coupon"},
    "kb_topup_more": {"vi": "💰 Nạp thêm ví", "en": "💰 Top-up Wallet"},
    "kb_checkout_cart": {"vi": "✅ Thanh toán giỏ hàng", "en": "✅ Checkout Cart"},
    "kb_clear_cart": {"vi": "🧹 Xóa sạch giỏ", "en": "🧹 Clear Cart"},
    "kb_deposit_vietqr": {"vi": "💳 Nạp tiền VietQR (Tự động)", "en": "💳 Top-up via VietQR (Auto)"},
    "kb_wallet_history": {"vi": "📜 Lịch sử biến động", "en": "📜 Ledger History"},
    "kb_wallet_deposits": {"vi": "🧾 Lệnh nạp gần đây", "en": "🧾 Recent Top-ups"},
    "kb_custom_amount": {"vi": "✏️ Nhập số tiền khác", "en": "✏️ Custom Amount"},
    "kb_back_wallet": {"vi": "⬅️ Quay lại ví", "en": "⬅️ Back to Wallet"},
    "kb_send_receipt": {
        "vi": "📸 Đã CK — Gửi ảnh bill (Duyệt tay)",
        "en": "📸 Paid — Send Receipt (Manual Review)",
    },
    "kb_check_deposit": {"vi": "🔄 Kiểm tra trạng thái nạp", "en": "🔄 Check Payment Status"},
    "kb_download_txt": {"vi": "📥 Tải file .txt hàng đã mua", "en": "📥 Download .txt Items"},
    "kb_open_warranty": {"vi": "🎫 Mở ticket bảo hành đơn này", "en": "🎫 Open Warranty Ticket"},
    "kb_orders_list": {"vi": "⬅️ Danh sách đơn", "en": "⬅️ Order List"},
    "kb_new_ticket": {"vi": "➕ Tạo ticket hỗ trợ / bảo hành mới", "en": "➕ Create Support / Warranty Ticket"},
    "kb_direct_support": {"vi": "💬 Nhắn trực tiếp @{username}", "en": "💬 Chat directly @{username}"},
    "kb_reply_ticket": {"vi": "💬 Phản hồi ticket", "en": "💬 Reply to Ticket"},
    "kb_close_ticket": {"vi": "🔒 Đóng ticket", "en": "🔒 Close Ticket"},
    "kb_join_channel": {"vi": "📢 Tham gia kênh ngay", "en": "📢 Join Channel Now"},
    "kb_check_joined": {"vi": "✅ Tôi đã tham gia — Kiểm tra lại", "en": "✅ I Joined — Verify"},

    # Status badges
    "st_completed": {"vi": "✅ Hoàn thành", "en": "✅ Completed"},
    "st_pending": {"vi": "⏳ Chờ xử lý", "en": "⏳ Pending"},
    "st_processing": {"vi": "⚙️ Đang xử lý", "en": "⚙️ Processing"},
    "st_refunded": {"vi": "↩️ Đã hoàn tiền", "en": "↩️ Refunded"},
    "st_cancelled": {"vi": "❌ Đã hủy", "en": "❌ Cancelled"},
    "st_approved": {"vi": "✅ Đã duyệt", "en": "✅ Approved"},
    "st_rejected": {"vi": "❌ Từ chối", "en": "❌ Rejected"},
    "st_open": {"vi": "🟡 Đang mở", "en": "🟡 Open"},
    "st_answered": {"vi": "🔵 Admin đã trả lời", "en": "🔵 Admin Replied"},
    "st_closed": {"vi": "⚫ Đã đóng", "en": "⚫ Closed"},

    # Product type & stock labels
    "ptype_digital": {"vi": "⚡ Giao tự động", "en": "⚡ Instant Auto-Delivery"},
    "ptype_manual": {"vi": "🛠️ Dịch vụ / Thủ công", "en": "🛠️ Manual Service"},
    "stock_tag_count": {"vi": "Còn {n}", "en": "{n} left"},
    "stock_tag_service": {"vi": "Dịch vụ", "en": "Service"},
    "stock_tag_empty": {"vi": "Hết hàng", "en": "Sold out"},
    "stock_avail_text": {"vi": "<b>{n}</b> có sẵn", "en": "<b>{n}</b> available"},
    "stock_manual_text": {"vi": "Nhận xử lý theo yêu cầu", "en": "Fulfilled on demand"},

    # Middleware / Access
    "rate_limit": {
        "vi": "⏳ Bạn thao tác quá nhanh, vui lòng chậm lại vài giây!",
        "en": "⏳ You're sending requests too fast. Please wait a few seconds!",
    },
    "banned_msg": {
        "vi": "🚫 Tài khoản của bạn đã bị khóa.\nLý do: {reason}",
        "en": "🚫 Your account has been suspended.\nReason: {reason}",
    },
    "ban_default_reason": {
        "vi": "Vi phạm quy định cửa hàng",
        "en": "Violation of store terms",
    },
    "maintenance_alert": {
        "vi": "Hệ thống đang bảo trì!",
        "en": "The store is currently under maintenance!",
    },
    "maintenance_msg": {
        "vi": "🔧 <b>Hệ thống đang bảo trì nâng cấp.</b>\nVui lòng quay lại sau ít phút!",
        "en": "🔧 <b>System Maintenance in Progress.</b>\nPlease check back in a few minutes!",
    },
    "force_sub_prompt": {
        "vi": "📢 <b>Vui lòng tham gia kênh thông báo của Shop để tiếp tục mua hàng!</b>\nTham gia xong bấm nút bên dưới để xác nhận.",
        "en": "📢 <b>Please join our official channel to continue shopping!</b>\nAfter joining, tap the button below to verify.",
    },
    "force_sub_alert": {
        "vi": "Bạn chưa tham gia kênh thông báo!",
        "en": "You haven't joined the channel yet!",
    },
    "force_sub_ok": {
        "vi": "✅ Xác nhận thành công!",
        "en": "✅ Verification successful!",
    },

    # Start / Help / Language
    "welcome_default_en": {
        "vi": (
            "Chào mừng bạn đến với <b>{shop_name}</b>!\n"
            "• Giao sản phẩm số tự động 24/7 trong 1 giây\n"
            "• Nhận xử lý dịch vụ / đơn đặt theo yêu cầu\n"
            "• Nạp ví VietQR tự động, hỗ trợ bảo hành nhanh"
        ),
        "en": (
            "Welcome to <b>{shop_name}</b>!\n"
            "• 24/7 instant digital delivery in 1 second\n"
            "• Custom services & manual orders handled fast\n"
            "• Auto VietQR wallet top-up & rapid warranty support"
        ),
    },
    "welcome_footer": {
        "vi": (
            "👤 <b>Tài khoản:</b> {full_name} (ID: <code>#{user_id}</code>)\n"
            "💰 <b>Số dư ví:</b> <b>{balance}</b>\n\n"
            "👇 Chọn chức năng ở menu bên dưới để bắt đầu:"
        ),
        "en": (
            "👤 <b>Account:</b> {full_name} (ID: <code>#{user_id}</code>)\n"
            "💰 <b>Wallet Balance:</b> <b>{balance}</b>\n\n"
            "👇 Choose an option from the menu below to get started:"
        ),
    },
    "help_text": {
        "vi": (
            "<b>📖 HƯỚNG DẪN SỬ DỤNG SHOP</b>\n\n"
            "1️⃣ Bấm <b>💰 Nạp tiền / Ví</b> để quét mã VietQR nạp số dư (tự động cộng sau 3–10 giây, hoặc gửi ảnh bill để Admin duyệt tay).\n"
            "2️⃣ Bấm <b>🛍️ Cửa hàng</b> để chọn sản phẩm số giao ngay hoặc dịch vụ theo yêu cầu.\n"
            "3️⃣ Hỗ trợ <b>🛒 Giỏ hàng</b> nhiều sản phẩm & áp <b>🎟️ Mã giảm giá</b>.\n"
            "4️⃣ Kiểm tra lịch sử & tải lại hàng đã mua tại mục <b>📦 Đơn hàng</b>.\n"
            "5️⃣ Cần bảo hành? Bấm <b>🎫 Hỗ trợ / Bảo hành</b> để mở ticket.\n"
            "6️⃣ Đổi ngôn ngữ bất cứ lúc nào bằng lệnh /lang hoặc nút <b>🌐 Ngôn ngữ / EN</b>."
            "{support_line}"
        ),
        "en": (
            "<b>📖 HOW TO USE THE STORE</b>\n\n"
            "1️⃣ Tap <b>💰 Wallet / Top-up</b> to scan VietQR and top up your balance (auto-credited in 3–10s, or send receipt photo for manual approval).\n"
            "2️⃣ Tap <b>🛍️ Shop</b> to browse instant digital products and on-demand services.\n"
            "3️⃣ Multi-item <b>🛒 Cart</b> & <b>🎟️ Coupon codes</b> supported.\n"
            "4️⃣ View history & re-download purchased items in <b>📦 My Orders</b>.\n"
            "5️⃣ Need help or warranty? Tap <b>🎫 Support / Warranty</b> to open a ticket.\n"
            "6️⃣ Switch language anytime with /lang or <b>🌐 Language / VI</b>."
            "{support_line}"
        ),
    },
    "help_support_line": {
        "vi": "\n• Liên hệ trực tiếp: @{username}",
        "en": "\n• Direct support: @{username}",
    },
    "cancelled_msg": {
        "vi": "✅ Đã hủy thao tác hiện tại.",
        "en": "✅ Current action cancelled.",
    },
    "lang_picker_title": {
        "vi": "🌐 <b>CHỌN NGÔN NGỮ / CHOOSE LANGUAGE</b>\nChọn ngôn ngữ hiển thị cho giao diện bot:",
        "en": "🌐 <b>CHOOSE LANGUAGE / CHỌN NGÔN NGỮ</b>\nSelect your preferred bot interface language:",
    },
    "lang_switched": {
        "vi": "✅ Đã chuyển sang <b>Tiếng Việt 🇻🇳</b>!",
        "en": "✅ Switched to <b>English 🇺🇸</b>!",
    },
    "noop_oos": {
        "vi": "Sản phẩm tạm hết hàng!",
        "en": "This product is temporarily out of stock!",
    },

    # Shop & Checkout
    "shop_empty": {
        "vi": "🛍️ <b>Cửa hàng hiện chưa có danh mục nào.</b>\nAdmin hãy dùng /admin hoặc Web Dashboard để thêm sản phẩm!",
        "en": "🛍️ <b>No categories available yet.</b>\nAdmins can add products via /admin or the Web Dashboard!",
    },
    "shop_cats_title": {
        "vi": "🛍️ <b>DANH MỤC SẢN PHẨM</b>\nChọn danh mục bạn muốn xem:",
        "en": "🛍️ <b>PRODUCT CATEGORIES</b>\nSelect a category to browse:",
    },
    "search_prompt": {
        "vi": "🔎 <b>TÌM KIẾM SẢN PHẨM</b>\nNhập tên hoặc từ khóa sản phẩm cần tìm:",
        "en": "🔎 <b>SEARCH PRODUCTS</b>\nEnter a product name or keyword:",
    },
    "search_invalid": {
        "vi": "❌ Từ khóa không hợp lệ.",
        "en": "❌ Invalid search keyword.",
    },
    "search_none": {
        "vi": "🔎 Không tìm thấy sản phẩm nào khớp với <b>{query}</b>.",
        "en": "🔎 No products found matching <b>{query}</b>.",
    },
    "search_results": {
        "vi": "🔎 Kết quả tìm kiếm cho <b>{query}</b> ({count} sản phẩm):",
        "en": "🔎 Search results for <b>{query}</b> ({count} items):",
    },
    "cat_empty": {
        "vi": "📦 Danh mục này hiện chưa có sản phẩm nào.",
        "en": "📦 No products in this category yet.",
    },
    "cat_choose_prod": {
        "vi": "Chọn sản phẩm để xem chi tiết & mua hàng:",
        "en": "Select a product to view details & purchase:",
    },
    "prod_not_found": {
        "vi": "Sản phẩm không tồn tại hoặc đã ẩn!",
        "en": "Product does not exist or is unavailable!",
    },
    "prod_card_cat": {"vi": "🏷️ <b>Danh mục:</b> {val}", "en": "🏷️ <b>Category:</b> {val}"},
    "prod_card_type": {"vi": "⚡ <b>Hình thức:</b> {val}", "en": "⚡ <b>Delivery:</b> {val}"},
    "prod_card_price": {"vi": "💵 <b>Giá bán:</b> {val}", "en": "💵 <b>Price:</b> {val}"},
    "prod_card_stock": {
        "vi": "📦 <b>Kho hàng:</b> {stock} | Đã bán: <b>{sold}</b>",
        "en": "📦 <b>Stock:</b> {stock} | Sold: <b>{sold}</b>",
    },
    "prod_card_warranty": {"vi": "🛡️ <b>Bảo hành:</b> {val}", "en": "🛡️ <b>Warranty:</b> {val}"},
    "prod_card_desc": {"vi": "\n📝 <b>Mô tả:</b>\n{val}", "en": "\n📝 <b>Description:</b>\n{val}"},
    "quick_buy_title": {
        "vi": (
            "⚡ <b>MUA NHANH: {name}</b>\n"
            "• Đơn giá: <b>{price}</b>\n"
            "• Tối đa có thể mua: <b>{max_qty}</b>\n\n"
            "👇 Chọn số lượng muốn mua:"
        ),
        "en": (
            "⚡ <b>QUICK BUY: {name}</b>\n"
            "• Unit price: <b>{price}</b>\n"
            "• Maximum allowed: <b>{max_qty}</b>\n\n"
            "👇 Select quantity:"
        ),
    },
    "confirm_order_card": {
        "vi": (
            "🧾 <b>XÁC NHẬN ĐƠN HÀNG</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Sản phẩm: <b>{name}</b>\n"
            "• Hình thức: {ptype}\n"
            "• Số lượng: <b>{qty}</b> × {price}\n"
            "• Tạm tính: {subtotal}\n"
            "{coupon_line}"
            "💵 <b>TỔNG THANH TOÁN: {total}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "💰 Ví hiện tại: <b>{balance}</b>\n"
            "{balance_status}"
        ),
        "en": (
            "🧾 <b>ORDER CONFIRMATION</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Product: <b>{name}</b>\n"
            "• Delivery: {ptype}\n"
            "• Quantity: <b>{qty}</b> × {price}\n"
            "• Subtotal: {subtotal}\n"
            "{coupon_line}"
            "💵 <b>TOTAL DUE: {total}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "💰 Current Balance: <b>{balance}</b>\n"
            "{balance_status}"
        ),
    },
    "balance_ok": {
        "vi": "✅ Đủ số dư thanh toán",
        "en": "✅ Sufficient balance to pay",
    },
    "balance_short": {
        "vi": "❌ Thiếu <b>{missing}</b> — hãy bấm Nạp thêm ví",
        "en": "❌ Short by <b>{missing}</b> — please top up your wallet",
    },
    "coupon_applied_line": {
        "vi": "🎟️ <b>Mã giảm giá ({code}):</b> -{discount}\n",
        "en": "🎟️ <b>Coupon ({code}):</b> -{discount}\n",
    },
    "coupon_invalid_line": {
        "vi": "⚠️ <i>Mã giảm giá không hợp lệ: {err}</i>\n",
        "en": "⚠️ <i>Invalid coupon: {err}</i>\n",
    },
    "enter_custom_qty": {
        "vi": "✏️ Nhập số lượng bạn muốn mua (ví dụ: <code>15</code>):",
        "en": "✏️ Enter the quantity you want to buy (e.g. <code>15</code>):",
    },
    "invalid_qty": {
        "vi": "❌ Vui lòng nhập một số nguyên dương hợp lệ.",
        "en": "❌ Please enter a valid positive whole number.",
    },
    "qty_range_err": {
        "vi": "❌ Số lượng hợp lệ từ <b>{min_q}</b> đến <b>{max_q}</b>.",
        "en": "❌ Allowed quantity is from <b>{min_q}</b> to <b>{max_q}</b>.",
    },
    "enter_coupon_prompt": {
        "vi": "🎟️ Nhập <b>mã giảm giá</b> của bạn (gửi <code>0</code> để bỏ mã):",
        "en": "🎟️ Enter your <b>coupon code</b> (send <code>0</code> to remove):",
    },
    "manual_note_prompt": {
        "vi": (
            "📝 <b>THÔNG TIN XỬ LÝ ĐƠN HÀNG</b>\n"
            "Sản phẩm: <b>{name}</b> (×{qty})\n\n"
            "👉 {prompt}"
        ),
        "en": (
            "📝 <b>ORDER PROCESSING DETAILS</b>\n"
            "Product: <b>{name}</b> (×{qty})\n\n"
            "👉 {prompt}"
        ),
    },
    "manual_note_default": {
        "vi": "Nhập thông tin đơn hàng (link, tài khoản cần làm, hoặc SĐT & địa chỉ giao hàng):",
        "en": "Enter required order details (account, link, or shipping phone & address):",
    },
    "manual_note_empty": {
        "vi": "❌ Vui lòng gửi đầy đủ thông tin bằng tin nhắn văn bản.",
        "en": "❌ Please provide the details as a text message.",
    },
    "checkout_ok_alert": {"vi": "✅ Mua hàng thành công!", "en": "✅ Purchase successful!"},
    "checkout_failed": {
        "vi": "❌ Thanh toán thất bại: {err}",
        "en": "❌ Checkout failed: {err}",
    },
    "checkout_success_header": {
        "vi": (
            "🎉 <b>THANH TOÁN THÀNH CÔNG!</b>\n"
            "• Mã đơn hàng: <code>{code}</code>\n"
            "• Tổng thanh toán: <b>{total}</b>{disc}\n"
            "• Số dư ví còn lại: <b>{balance}</b>\n"
        ),
        "en": (
            "🎉 <b>PAYMENT SUCCESSFUL!</b>\n"
            "• Order Code: <code>{code}</code>\n"
            "• Total Paid: <b>{total}</b>{disc}\n"
            "• Remaining Balance: <b>{balance}</b>\n"
        ),
    },
    "checkout_disc_suffix": {
        "vi": " (đã giảm {discount} với mã <code>{coupon}</code>)",
        "en": " (saved {discount} with <code>{coupon}</code>)",
    },
    "checkout_manual_notice": {
        "vi": (
            "\n⏳ <b>Đơn dịch vụ / xử lý thủ công</b> của bạn đã được chuyển tới Admin.\n"
            "Hệ thống sẽ tự động nhắn cho bạn ngay khi Admin bàn giao kết quả!"
        ),
        "en": (
            "\n⏳ Your <b>manual/service order</b> has been sent to our Admin team.\n"
            "You will receive a Telegram message as soon as it is delivered!"
        ),
    },
    "checkout_digital_inline": {
        "vi": "\n\n⚡ <b>HÀNG GIAO TỰ ĐỘNG:</b>\n<pre>{content}</pre>",
        "en": "\n\n⚡ <b>INSTANT DIGITAL DELIVERY:</b>\n<pre>{content}</pre>",
    },
    "checkout_digital_file_notice": {
        "vi": "\n\n⚡ Đã xuất <b>{count}</b> mục sản phẩm ra file đính kèm bên dưới 👇",
        "en": "\n\n⚡ Exported <b>{count}</b> delivered items into the attached file below 👇",
    },
    "checkout_digital_file_caption": {
        "vi": "📦 Hàng giao tự động đơn {code}",
        "en": "📦 Instant digital items for order {code}",
    },

    # Cart
    "cart_empty": {
        "vi": "🛒 <b>Giỏ hàng của bạn đang trống.</b>\nHãy ghé Cửa hàng chọn sản phẩm nhé!",
        "en": "🛒 <b>Your cart is empty.</b>\nVisit the Shop to add items!",
    },
    "cart_title": {
        "vi": "🛒 <b>GIỎ HÀNG CỦA BẠN ({qty} sản phẩm)</b>",
        "en": "🛒 <b>YOUR CART ({qty} items)</b>",
    },
    "cart_summary_footer": {
        "vi": (
            "• Tạm tính: {subtotal}{coupon_info}\n"
            "💵 <b>TỔNG CỘNG: {total}</b>\n"
            "💰 Ví hiện tại: <b>{balance}</b>"
        ),
        "en": (
            "• Subtotal: {subtotal}{coupon_info}\n"
            "💵 <b>TOTAL: {total}</b>\n"
            "💰 Current Balance: <b>{balance}</b>"
        ),
    },
    "cart_added": {
        "vi": "✅ Đã thêm vào giỏ (SL trong giỏ: {qty})",
        "en": "✅ Added to cart (in cart: {qty})",
    },
    "cart_removed": {"vi": "🗑️ Đã xóa khỏi giỏ", "en": "🗑️ Removed from cart"},
    "cart_cleared": {"vi": "🧹 Đã dọn sạch giỏ hàng", "en": "🧹 Cart cleared"},
    "cart_manual_prompt": {
        "vi": (
            "📝 <b>GIỎ HÀNG CÓ SẢN PHẨM DỊCH VỤ / THỦ CÔNG</b>\n"
            "Vui lòng gửi thông tin cần thiết trong 1 tin nhắn:\n\n{prompts}"
        ),
        "en": (
            "📝 <b>CART CONTAINS MANUAL / SERVICE ITEMS</b>\n"
            "Please send all required details in a single message:\n\n{prompts}"
        ),
    },

    # Wallet & Deposit
    "wallet_overview": {
        "vi": (
            "💰 <b>VÍ TIỀN CỦA BẠN</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Số dư khả dụng: <b>{balance}</b>\n"
            "• Điểm thưởng CTV: <b>{points} điểm</b>\n"
            "• Tổng đã nạp: {deposited}\n"
            "• Tổng đã chi tiêu: {spent}\n"
            "• Mã nạp nhanh cá nhân: <code>{personal_code}</code>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "⚡ Hỗ trợ nạp VietQR tự động 24/7 (cộng tiền trong 3–10 giây) & duyệt tay qua ảnh bill."
        ),
        "en": (
            "💰 <b>YOUR WALLET</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Available Balance: <b>{balance}</b>\n"
            "• Reward Points: <b>{points} pts</b>\n"
            "• Total Topped Up: {deposited}\n"
            "• Total Spent: {spent}\n"
            "• Personal Fast Top-up Code: <code>{personal_code}</code>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "⚡ 24/7 automatic VietQR top-up (credited in 3–10s) & manual receipt review."
        ),
    },
    "deposit_choose_amount": {
        "vi": "💳 <b>NẠP TIỀN VÀO VÍ</b>\nChọn mệnh giá muốn nạp (tối thiểu <b>{min_dep}</b>):",
        "en": "💳 <b>TOP UP WALLET</b>\nChoose an amount to deposit (minimum <b>{min_dep}</b>):",
    },
    "deposit_custom_prompt": {
        "vi": "✏️ Nhập số tiền bạn muốn nạp (VNĐ, ví dụ: <code>75000</code>):",
        "en": "✏️ Enter the amount to deposit in VND (e.g. <code>75000</code>):",
    },
    "deposit_invalid_amount": {
        "vi": "❌ Vui lòng nhập số tiền hợp lệ (ví dụ: 50000).",
        "en": "❌ Please enter a valid integer amount (e.g. 50000).",
    },
    "deposit_no_bank": {
        "vi": "⚠️ Shop chưa cấu hình số tài khoản ngân hàng. Vui lòng liên hệ Admin!",
        "en": "⚠️ Store bank account is not configured yet. Please contact Admin!",
    },
    "deposit_creating_qr": {"vi": "Đang tạo mã VietQR...", "en": "Generating VietQR..."},
    "deposit_invoice": {
        "vi": (
            "💳 <b>HÓA ĐƠN NẠP TIỀN VIETQR</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Ngân hàng: <b>{bank_id}</b>\n"
            "• Số tài khoản: <code>{acc_no}</code>\n"
            "• Chủ tài khoản: <b>{acc_name}</b>\n"
            "• Số tiền: <b>{amount}</b>\n"
            "• Nội dung CK (chạm để copy): <code>{code}</code>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "⚠️ <b>LƯU Ý:</b> Nhập đúng nội dung <code>{code}</code> để hệ thống tự động cộng ví sau 3–10 giây!\n"
            "Nếu sau 1 phút chưa thấy cộng, bấm nút <b>Gửi ảnh bill</b> bên dưới để Admin duyệt tay."
        ),
        "en": (
            "💳 <b>VIETQR TOP-UP INVOICE</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Bank: <b>{bank_id}</b>\n"
            "• Account No: <code>{acc_no}</code>\n"
            "• Account Name: <b>{acc_name}</b>\n"
            "• Amount: <b>{amount}</b>\n"
            "• Transfer Memo (tap to copy): <code>{code}</code>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "⚠️ <b>NOTE:</b> Include the exact memo <code>{code}</code> for automatic wallet credit within 3–10 seconds!\n"
            "If not credited after 1 minute, tap <b>Send Receipt</b> below for manual approval."
        ),
    },
    "receipt_prompt": {
        "vi": (
            "📸 <b>GỬI ẢNH BIÊN LAI CHUYỂN KHOẢN</b>\n"
            "Hãy gửi ảnh chụp màn hình chuyển khoản thành công (có thể kèm ghi chú ở caption) để Admin duyệt ngay:"
        ),
        "en": (
            "📸 <b>UPLOAD PAYMENT RECEIPT</b>\n"
            "Send a screenshot of your successful transfer (optional caption note) for immediate Admin review:"
        ),
    },
    "receipt_need_photo": {
        "vi": "❌ Vui lòng gửi <b>ảnh chụp biên lai</b> (dạng hình ảnh).",
        "en": "❌ Please send a <b>receipt photo</b> (image).",
    },
    "receipt_sent": {
        "vi": "✅ <b>Đã gửi biên lai cho lệnh <code>{code}</code>!</b>\nAdmin đã nhận được thông báo và sẽ duyệt cộng tiền sớm nhất.",
        "en": "✅ <b>Receipt submitted for <code>{code}</code>!</b>\nAdmin has been notified and will review it shortly.",
    },
    "dep_status_approved": {
        "vi": "✅ Đã nạp thành công +{amt}! Ví: {bal}",
        "en": "✅ Credited +{amt}! Balance: {bal}",
    },
    "dep_status_rejected": {
        "vi": "❌ Lệnh nạp bị từ chối: {note}",
        "en": "❌ Top-up rejected: {note}",
    },
    "dep_status_pending": {
        "vi": "⏳ Chưa nhận được biến động ngân hàng. Chờ thêm ít giây hoặc gửi ảnh bill!",
        "en": "⏳ Payment not detected yet. Wait a few seconds or upload your receipt photo!",
    },
    "wallet_history_empty": {
        "vi": "📜 Chưa có biến động số dư nào.",
        "en": "📜 No wallet transactions yet.",
    },
    "wallet_history_title": {
        "vi": "📜 <b>LỊCH SỬ BIẾN ĐỘNG SỐ DƯ (15 gần nhất)</b>\n",
        "en": "📜 <b>WALLET LEDGER HISTORY (Latest 15)</b>\n",
    },
    "wallet_deposits_empty": {
        "vi": "🧾 Bạn chưa tạo lệnh nạp tiền nào.",
        "en": "🧾 You haven't created any top-up requests yet.",
    },
    "wallet_deposits_title": {
        "vi": "🧾 <b>LỆNH NẠP TIỀN GẦN ĐÂY</b>\n",
        "en": "🧾 <b>RECENT TOP-UP REQUESTS</b>\n",
    },

    # Orders
    "orders_empty": {
        "vi": "📦 <b>Bạn chưa có đơn hàng nào.</b>\nHãy ghé Cửa hàng để trải nghiệm mua sắm tự động nhé!",
        "en": "📦 <b>You have no orders yet.</b>\nVisit the Shop to make your first instant purchase!",
    },
    "orders_list_title": {
        "vi": "📦 <b>ĐƠN HÀNG CỦA BẠN ({count} gần nhất)</b>\nBấm vào mã đơn để xem chi tiết & lấy lại sản phẩm:",
        "en": "📦 <b>YOUR ORDERS (Latest {count})</b>\nTap an order code to view details & re-download items:",
    },
    "order_not_found": {"vi": "Không tìm thấy đơn hàng!", "en": "Order not found!"},
    "order_detail_header": {
        "vi": (
            "🧾 <b>CHI TIẾT ĐƠN HÀNG {code}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Trạng thái: <b>{status}</b>\n"
            "• Thời gian: {created_at}\n"
            "• Sản phẩm:\n{items}\n"
            "• Tổng thanh toán: <b>{total}</b>"
        ),
        "en": (
            "🧾 <b>ORDER DETAILS {code}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Status: <b>{status}</b>\n"
            "• Date: {created_at}\n"
            "• Items:\n{items}\n"
            "• Total Paid: <b>{total}</b>"
        ),
    },
    "order_disc_tag": {"vi": " (Giảm {amt})", "en": " (Discount {amt})"},
    "order_your_note": {"vi": "\n• Ghi chú của bạn: <i>{note}</i>", "en": "\n• Your Note: <i>{note}</i>"},
    "order_admin_result": {
        "vi": "\n\n📦 <b>Kết quả từ Admin:</b>\n<pre>{note}</pre>",
        "en": "\n\n📦 <b>Admin Delivery Result:</b>\n<pre>{note}</pre>",
    },
    "order_digital_inline": {
        "vi": "\n\n⚡ <b>Sản phẩm số đã giao:</b>\n<pre>{payload}</pre>",
        "en": "\n\n⚡ <b>Delivered Digital Items:</b>\n<pre>{payload}</pre>",
    },
    "order_digital_long": {
        "vi": "\n\n⚡ <i>Nội dung hàng số khá dài — bấm nút Tải file .txt bên dưới để nhận đầy đủ.</i>",
        "en": "\n\n⚡ <i>Payload is long — tap Download .txt below to receive the full file.</i>",
    },
    "order_no_txt": {
        "vi": "Đơn hàng này không có nội dung file số.",
        "en": "This order has no digital file payload.",
    },
    "order_sending_txt": {"vi": "Đang gửi file...", "en": "Sending file..."},
    "order_txt_caption": {
        "vi": "📥 Nội dung đơn hàng <code>{code}</code>",
        "en": "📥 Items for order <code>{code}</code>",
    },

    # Affiliate & Reward Points
    "kb_redeem_all": {
        "vi": "💸 Đổi toàn bộ ({pts} điểm → {vnd})",
        "en": "💸 Redeem All ({pts} pts → {vnd})",
    },
    "kb_redeem_custom": {
        "vi": "✏️ Nhập số điểm muốn đổi",
        "en": "✏️ Redeem Custom Points",
    },
    "kb_point_history": {
        "vi": "📜 Lịch sử tích điểm",
        "en": "📜 Points History",
    },
    "kb_back_affiliate": {
        "vi": "⬅️ Quay lại Cộng tác viên",
        "en": "⬅️ Back to Affiliate",
    },
    "affiliate_page": {
        "vi": (
            "🎁 <b>CHƯƠNG TRÌNH CỘNG TÁC VIÊN & TÍCH ĐIỂM</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "📌 <b>Cách tích điểm:</b>\n"
            "• Mời 1 bạn mới bấm link <code>/start</code>: <b>+{signup_pts} điểm</b>\n"
            "• Bạn bè mua hàng: cứ mỗi <b>{vnd_per_pt}</b> nhận thêm <b>+1 điểm</b>\n"
            "• Quy đổi sang Ví: <b>1 điểm = {rate}</b> (tối thiểu <b>{min_pts} điểm</b>)\n\n"
            "🔗 <b>Link giới thiệu của bạn:</b>\n<code>{link}</code>\n\n"
            "📊 <b>Thống kê của bạn:</b>\n"
            "• Số người đã mời: <b>{invited}</b>\n"
            "• Điểm hiện có: <b>{points} điểm</b> (≈ {redeem_val})\n"
            "• Tổng điểm đã tích: <b>{total_points} điểm</b>\n\n"
            "🏆 <b>TOP TÍCH ĐIỂM CTV:</b>\n{leaderboard}"
        ),
        "en": (
            "🎁 <b>AFFILIATE & REWARD POINTS PROGRAM</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "📌 <b>How to Earn Points:</b>\n"
            "• Each new friend who joins via your link: <b>+{signup_pts} pt(s)</b>\n"
            "• Friend purchases: earn <b>+1 pt</b> for every <b>{vnd_per_pt}</b> spent\n"
            "• Redeem to Wallet: <b>1 pt = {rate}</b> (minimum <b>{min_pts} pts</b>)\n\n"
            "🔗 <b>Your Referral Link:</b>\n<code>{link}</code>\n\n"
            "📊 <b>Your Stats:</b>\n"
            "• Invited Users: <b>{invited}</b>\n"
            "• Current Points: <b>{points} pts</b> (≈ {redeem_val})\n"
            "• Lifetime Points Earned: <b>{total_points} pts</b>\n\n"
            "🏆 <b>TOP AFFILIATES:</b>\n{leaderboard}"
        ),
    },
    "affiliate_no_lb": {
        "vi": "<i>Chưa có dữ liệu bảng xếp hạng.</i>",
        "en": "<i>No leaderboard data yet.</i>",
    },
    "redeem_custom_prompt": {
        "vi": (
            "✏️ <b>ĐỔI ĐIỂM SANG VÍ</b>\n"
            "• Điểm hiện có: <b>{points} điểm</b>\n"
            "• Tỷ giá: <b>1 điểm = {rate}</b> (tối thiểu <b>{min_pts} điểm</b>)\n\n"
            "Nhập số điểm bạn muốn quy đổi (VD: <code>{min_pts}</code>):"
        ),
        "en": (
            "✏️ <b>REDEEM POINTS TO WALLET</b>\n"
            "• Available Points: <b>{points} pts</b>\n"
            "• Rate: <b>1 pt = {rate}</b> (minimum <b>{min_pts} pts</b>)\n\n"
            "Enter the number of points to redeem (e.g. <code>{min_pts}</code>):"
        ),
    },
    "redeem_success": {
        "vi": (
            "✅ <b>ĐỔI ĐIỂM THÀNH CÔNG!</b>\n"
            "• Đã quy đổi: <b>-{pts} điểm</b>\n"
            "• Cộng vào Ví: <b>+{vnd}</b>\n"
            "• Điểm còn lại: <b>{rem_pts} điểm</b>\n"
            "• Số dư Ví mới: <b>{balance}</b>"
        ),
        "en": (
            "✅ <b>POINTS REDEEMED SUCCESSFULLY!</b>\n"
            "• Redeemed: <b>-{pts} pts</b>\n"
            "• Credited to Wallet: <b>+{vnd}</b>\n"
            "• Remaining Points: <b>{rem_pts} pts</b>\n"
            "• New Wallet Balance: <b>{balance}</b>"
        ),
    },
    "point_history_empty": {
        "vi": "📜 Bạn chưa có lịch sử tích điểm nào.",
        "en": "📜 No points history yet.",
    },
    "point_history_title": {
        "vi": "📜 <b>LỊCH SỬ ĐIỂM THƯỞNG (15 gần nhất)</b>\n",
        "en": "📜 <b>REWARD POINTS HISTORY (Latest 15)</b>\n",
    },

    # Tickets
    "tickets_hub_title": {
        "vi": "🎫 <b>TRUNG TÂM HỖ TRỢ & BẢO HÀNH</b>\nTạo ticket mới hoặc xem phản hồi từ Admin bên dưới:",
        "en": "🎫 <b>SUPPORT & WARRANTY CENTER</b>\nOpen a new ticket or view Admin replies below:",
    },
    "ticket_thread_header": {
        "vi": "🎫 <b>TICKET {code}</b>\n• Tiêu đề: <b>{subject}</b>\n• Trạng thái: {status}\n━━━━━━━━━━━━━━━━━━",
        "en": "🎫 <b>TICKET {code}</b>\n• Subject: <b>{subject}</b>\n• Status: {status}\n━━━━━━━━━━━━━━━━━━",
    },
    "ticket_who_user": {"vi": "👤 Bạn", "en": "👤 You"},
    "ticket_who_admin": {"vi": "🛡️ Admin", "en": "🛡️ Admin"},
    "ticket_new_step1": {
        "vi": "🎫 <b>TẠO TICKET HỖ TRỢ / BẢO HÀNH</b>\nBước 1/2: Nhập ngắn gọn <b>tiêu đề vấn đề</b> (VD: <i>Bảo hành tài khoản lỗi login</i>):",
        "en": "🎫 <b>CREATE SUPPORT / WARRANTY TICKET</b>\nStep 1/2: Enter a short <b>subject</b> (e.g. <i>Account login warranty</i>):",
    },
    "ticket_new_step2": {
        "vi": "Bước 2/2: Nhập <b>chi tiết vấn đề</b> cần hỗ trợ (mã đơn, mô tả lỗi...):",
        "en": "Step 2/2: Describe your <b>issue in detail</b> (order code, error details...):",
    },
    "ticket_created": {
        "vi": "✅ <b>Đã mở Ticket <code>{code}</code>!</b>\nAdmin sẽ phản hồi ngay cho bạn trong tin nhắn này.",
        "en": "✅ <b>Ticket <code>{code}</code> created!</b>\nOur Admin team will reply to you directly here.",
    },
    "ticket_reply_prompt": {
        "vi": "💬 Nhập nội dung phản hồi gửi tới Admin:",
        "en": "💬 Type your reply to Admin:",
    },
    "ticket_reply_sent": {
        "vi": "✅ Đã gửi phản hồi tới Admin.",
        "en": "✅ Reply sent to Admin.",
    },
    "ticket_empty_err": {
        "vi": "❌ Nội dung không được để trống.",
        "en": "❌ Content cannot be empty.",
    },

    # User Push Notifications (localized per recipient!)
    "notif_dep_approved": {
        "vi": (
            "✅ <b>NẠP TIỀN THÀNH CÔNG!</b>\n"
            "• Mã giao dịch: <code>{code}</code>\n"
            "• Số tiền cộng: <b>+{amt}</b>\n"
            "• Phương thức: <code>{method}</code>\n"
            "• Số dư ví hiện tại: <b>{balance}</b>\n\n"
            "Cảm ơn bạn đã ủng hộ shop!"
        ),
        "en": (
            "✅ <b>TOP-UP SUCCESSFUL!</b>\n"
            "• Transaction Code: <code>{code}</code>\n"
            "• Credited Amount: <b>+{amt}</b>\n"
            "• Method: <code>{method}</code>\n"
            "• New Wallet Balance: <b>{balance}</b>\n\n"
            "Thank you for shopping with us!"
        ),
    },
    "notif_dep_rejected": {
        "vi": (
            "❌ <b>YÊU CẦU NẠP TIỀN BỊ TỪ CHỐI</b>\n"
            "• Mã lệnh: <code>{code}</code>\n"
            "• Lý do: {reason}\n"
            "Nếu có nhầm lẫn, vui lòng mở Ticket hỗ trợ kèm ảnh biên lai."
        ),
        "en": (
            "❌ <b>TOP-UP REQUEST REJECTED</b>\n"
            "• Code: <code>{code}</code>\n"
            "• Reason: {reason}\n"
            "If this was a mistake, please open a Support Ticket with your receipt."
        ),
    },
    "notif_order_processing": {
        "vi": "⚙️ Đơn hàng <code>{code}</code> của bạn đã được Admin tiếp nhận và đang xử lý!",
        "en": "⚙️ Your order <code>{code}</code> is now being processed by our Admin team!",
    },
    "notif_order_fulfilled": {
        "vi": (
            "🎉 <b>ĐƠN HÀNG {code} ĐÃ HOÀN THÀNH!</b>\n\n"
            "📦 <b>Kết quả bàn giao từ Shop:</b>\n"
            "<pre>{note}</pre>\n\n"
            "Nếu cần hỗ trợ thêm, bạn có thể mở Ticket ngay trong mục Đơn hàng."
        ),
        "en": (
            "🎉 <b>ORDER {code} COMPLETED!</b>\n\n"
            "📦 <b>Delivery Result:</b>\n"
            "<pre>{note}</pre>\n\n"
            "Need help? You can open a Ticket directly from My Orders."
        ),
    },
    "notif_order_refunded": {
        "vi": (
            "↩️ <b>ĐƠN HÀNG {code} ĐÃ ĐƯỢC HOÀN TIỀN</b>\n"
            "• Số tiền hoàn: <b>+{amt}</b> về ví\n"
            "• Lý do: {reason}\n"
            "• Số dư ví hiện tại: <b>{balance}</b>"
        ),
        "en": (
            "↩️ <b>ORDER {code} REFUNDED</b>\n"
            "• Refunded to Wallet: <b>+{amt}</b>\n"
            "• Reason: {reason}\n"
            "• New Wallet Balance: <b>{balance}</b>"
        ),
    },
    "notif_commission": {
        "vi": (
            "🎁 <b>BẠN NHẬN ĐƯỢC HOA HỒNG CTV!</b>\n"
            "• Tiền thưởng: <b>+{amt}</b> đã cộng vào ví\n"
            "• Nguồn: Đơn hàng <code>{code}</code> từ người bạn giới thiệu"
        ),
        "en": (
            "🎁 <b>AFFILIATE COMMISSION RECEIVED!</b>\n"
            "• Reward: <b>+{amt}</b> credited to your wallet\n"
            "• Source: Order <code>{code}</code> from your referral"
        ),
    },
    "notif_ref_signup_points": {
        "vi": (
            "🌟 <b>CỘNG ĐIỂM MỜI BẠN MỚI!</b>\n"
            "• Bạn vừa nhận <b>+{pts} điểm</b> khi <b>{friend}</b> tham gia shop qua link của bạn.\n"
            "• Tổng điểm hiện có: <b>{total_pts} điểm</b> (vào mục Cộng tác viên để đổi sang Ví)."
        ),
        "en": (
            "🌟 <b>NEW REFERRAL SIGNUP BONUS!</b>\n"
            "• You earned <b>+{pts} pt(s)</b> because <b>{friend}</b> joined via your referral link.\n"
            "• Current Points: <b>{total_pts} pts</b> (open Affiliate to redeem to Wallet)."
        ),
    },
    "notif_ref_order_points": {
        "vi": (
            "🌟 <b>CỘNG ĐIỂM THƯỞNG CTV!</b>\n"
            "• Điểm thưởng: <b>+{pts} điểm</b> từ đơn hàng <code>{code}</code> của bạn bè.\n"
            "• Tổng điểm hiện có: <b>{total_pts} điểm</b> (vào mục Cộng tác viên để đổi sang Ví)."
        ),
        "en": (
            "🌟 <b>AFFILIATE ORDER POINTS EARNED!</b>\n"
            "• Reward: <b>+{pts} pt(s)</b> from your referral's order <code>{code}</code>.\n"
            "• Current Points: <b>{total_pts} pts</b> (open Affiliate to redeem to Wallet)."
        ),
    },
    "notif_ticket_reply": {
        "vi": "🔵 <b>ADMIN PHẢN HỒI TICKET {code}</b>\n\n<blockquote>{reply}</blockquote>",
        "en": "🔵 <b>ADMIN REPLIED TO TICKET {code}</b>\n\n<blockquote>{reply}</blockquote>",
    },
    "notif_ticket_view_btn": {
        "vi": "💬 Xem & Trả lời Ticket",
        "en": "💬 View & Reply Ticket",
    },
    "notif_admin_bal": {
        "vi": "💰 <b>BIẾN ĐỘNG SỐ DƯ TỪ ADMIN</b>\n• Số tiền: <b>{sign}{amt}</b>\n• Lý do: {reason}\n• Số dư mới: <b>{balance}</b>",
        "en": "💰 <b>ADMIN BALANCE ADJUSTMENT</b>\n• Amount: <b>{sign}{amt}</b>\n• Reason: {reason}\n• New Balance: <b>{balance}</b>",
    },

    # Web Admin Navigation & Shell Labels
    "web_nav_dashboard": {"vi": "📊 Tổng quan", "en": "📊 Overview"},
    "web_nav_products": {"vi": "📦 Sản phẩm & Danh mục", "en": "📦 Products & Categories"},
    "web_nav_stock": {"vi": "🔑 Kho hàng số", "en": "🔑 Digital Stock"},
    "web_nav_orders": {"vi": "🧾 Đơn hàng", "en": "🧾 Orders"},
    "web_nav_deposits": {"vi": "💳 Nạp tiền & Sổ cái", "en": "💳 Top-ups & Ledger"},
    "web_nav_users": {"vi": "👥 Khách hàng", "en": "👥 Customers"},
    "web_nav_coupons": {"vi": "🎟️ Mã giảm giá", "en": "🎟️ Coupons"},
    "web_nav_tickets": {"vi": "🎫 Hỗ trợ & Bảo hành", "en": "🎫 Support Tickets"},
    "web_nav_settings": {"vi": "⚙️ Cài đặt & Broadcast", "en": "⚙️ Settings & Broadcast"},
    "web_signed_in": {"vi": "Đăng nhập:", "en": "Signed in:"},
    "web_logout": {"vi": "🚪 Đăng xuất", "en": "🚪 Sign Out"},
    "web_login_title": {"vi": "Đăng nhập Quản trị", "en": "Admin Sign In"},
    "web_login_sub": {"vi": "Đăng nhập hệ thống quản trị Telegram Bot", "en": "Sign in to Telegram Sales Bot Admin"},
    "web_login_user": {"vi": "Tài khoản", "en": "Username"},
    "web_login_pass": {"vi": "Mật khẩu", "en": "Password"},
    "web_login_btn": {"vi": "Đăng nhập", "en": "Sign In"},
    "web_dash_title": {"vi": "Tổng quan cửa hàng", "en": "Store Overview"},
    "web_dash_sub": {
        "vi": "Theo dõi doanh thu, đơn hàng, kho tự động và lệnh nạp tiền theo thời gian thực",
        "en": "Real-time revenue, orders, digital inventory, and payment webhooks",
    },
    "web_btn_backup": {"vi": "💾 Tải Backup DB", "en": "💾 Download DB Backup"},
    "web_btn_quick_stock": {"vi": "📥 Nhập kho nhanh", "en": "📥 Quick Stock Import"},
    "web_kpi_rev_today": {"vi": "Doanh thu hôm nay", "en": "Today's Revenue"},
    "web_kpi_rev_30d": {"vi": "Doanh thu 30 ngày", "en": "30-Day Revenue"},
    "web_kpi_dep_today": {"vi": "Nạp tiền hôm nay", "en": "Today's Top-ups"},
    "web_kpi_users": {"vi": "Khách hàng", "en": "Customers"},
    "web_kpi_pending": {"vi": "Cần xử lý ngay", "en": "Action Needed"},
}


def t(key: str, lang: str = "vi", **kwargs: Any) -> str:
    l = normalize_lang(lang)
    entry = MESSAGES.get(key)
    if entry is None:
        return key
    template = entry.get(l) or entry.get("vi") or key
    if kwargs:
        return template.format(**kwargs)
    return template


def btn_texts(key: str) -> set[str]:
    entry = MESSAGES.get(key, {})
    return set(entry.values())
