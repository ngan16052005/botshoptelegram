from __future__ import annotations

from typing import Any

from app.i18n import normalize_lang

ADMIN_MESSAGES: dict[str, dict[str, str]] = {
    # --- Common Admin Buttons & Labels ---
    "kb_home": {"vi": "⬅️ Admin Home", "en": "⬅️ Admin Home"},
    "kb_refresh": {"vi": "🔄 Làm mới", "en": "🔄 Refresh"},
    "kb_cancel": {"vi": "❌ Hủy", "en": "❌ Cancel"},
    "kb_back": {"vi": "⬅️ Quay lại", "en": "⬅️ Back"},
    "kb_prev": {"vi": "⬅️ Trang trước", "en": "⬅️ Prev"},
    "kb_next": {"vi": "Trang sau ➡️", "en": "Next ➡️"},
    "none_val": {"vi": "Không có", "en": "None"},
    "not_set": {"vi": "Chưa đặt", "en": "Not set"},
    "off_val": {"vi": "Tắt", "en": "Off"},
    "on_val": {"vi": "ĐANG BẬT", "en": "ENABLED"},
    "unlimited": {"vi": "Không giới hạn", "en": "Unlimited"},
    "invalid_callback": {"vi": "Dữ liệu thao tác không hợp lệ!", "en": "Invalid action payload!"},
    "empty_input": {"vi": "❌ Nội dung không được để trống.", "en": "❌ Content cannot be empty."},

    # --- Admin Home ---
    "home_text": {
        "vi": (
            "⚙️ <b>BẢNG ĐIỀU KHIỂN QUẢN TRỊ (ADMIN)</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "💵 Doanh thu hôm nay: <b>{rev_today}</b> ({orders_today} đơn)\n"
            "📈 Doanh thu 30 ngày: <b>{rev_30d}</b>\n"
            "💳 Tiền nạp hôm nay: <b>{dep_today}</b>\n"
            "👥 Khách hàng: <b>{total_users}</b> (+{new_users_today} hôm nay)\n"
            "⏳ Chờ duyệt: <b>{pending_orders}</b> đơn thủ công | <b>{pending_deposits}</b> lệnh nạp | <b>{open_tickets}</b> ticket"
        ),
        "en": (
            "⚙️ <b>ADMIN CONTROL PANEL</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "💵 Revenue today: <b>{rev_today}</b> ({orders_today} orders)\n"
            "📈 30-day revenue: <b>{rev_30d}</b>\n"
            "💳 Deposits today: <b>{dep_today}</b>\n"
            "👥 Customers: <b>{total_users}</b> (+{new_users_today} today)\n"
            "⏳ Pending: <b>{pending_orders}</b> manual orders | <b>{pending_deposits}</b> deposits | <b>{open_tickets}</b> tickets"
        ),
    },
    "kb_stats": {"vi": "📊 Thống kê chi tiết", "en": "📊 Detailed Stats"},
    "kb_backup": {"vi": "💾 Backup DB", "en": "💾 Backup DB"},
    "kb_pending_orders": {"vi": "⏳ Đơn thủ công ({n})", "en": "⏳ Manual Orders ({n})"},
    "kb_all_orders": {"vi": "🧾 Tất cả đơn / Tìm đơn", "en": "🧾 All Orders / Search"},
    "kb_pending_deposits": {"vi": "💳 Duyệt nạp ({n})", "en": "💳 Deposits ({n})"},
    "kb_cats": {"vi": "📂 Danh mục", "en": "📂 Categories"},
    "kb_prods": {"vi": "📦 Sản phẩm & Kho", "en": "📦 Products & Stock"},
    "kb_users": {"vi": "👥 Khách hàng", "en": "👥 Customers"},
    "kb_coupons": {"vi": "🎟️ Mã giảm giá", "en": "🎟️ Coupons"},
    "kb_tickets": {"vi": "🎫 Tickets ({n})", "en": "🎫 Tickets ({n})"},
    "kb_broadcast": {"vi": "📣 Broadcast", "en": "📣 Broadcast"},
    "kb_settings": {"vi": "⚙️ Cài đặt Shop & Bank", "en": "⚙️ Shop & Bank Settings"},
    "kb_web_admin": {"vi": "🌐 Mở Web Admin Dashboard", "en": "🌐 Open Web Admin Dashboard"},

    # --- Stats ---
    "stats_text": {
        "vi": (
            "📊 <b>BÁO CÁO KINH DOANH CHI TIẾT</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Hôm nay: <b>{rev_today}</b> ({orders_today} đơn)\n"
            "• 7 ngày: <b>{rev_7d}</b>\n"
            "• 30 ngày: <b>{rev_30d}</b>\n"
            "• Toàn thời gian: <b>{rev_total}</b> ({orders_total} đơn)\n"
            "• Tổng số dư ví khách: <b>{total_wallet}</b>\n\n"
            "🏆 <b>Top sản phẩm doanh thu cao:</b>\n{top_lines}\n\n"
            "📦 <b>Cảnh báo sắp hết hàng (≤5):</b>\n{low_lines}"
        ),
        "en": (
            "📊 <b>DETAILED BUSINESS REPORT</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Today: <b>{rev_today}</b> ({orders_today} orders)\n"
            "• Last 7 days: <b>{rev_7d}</b>\n"
            "• Last 30 days: <b>{rev_30d}</b>\n"
            "• All time: <b>{rev_total}</b> ({orders_total} orders)\n"
            "• Total customer wallet balance: <b>{total_wallet}</b>\n\n"
            "🏆 <b>Top Revenue Products:</b>\n{top_lines}\n\n"
            "📦 <b>Low Stock Alerts (≤5):</b>\n{low_lines}"
        ),
    },
    "stats_top_row": {
        "vi": "  {idx}. {name} — {qty} lượt ({rev})",
        "en": "  {idx}. {name} — {qty} sold ({rev})",
    },
    "stats_no_data": {"vi": "  <i>Chưa có dữ liệu</i>", "en": "  <i>No data yet</i>"},
    "stats_low_row": {
        "vi": "  ⚠️ {name}: còn <b>{stock}</b>",
        "en": "  ⚠️ {name}: <b>{stock}</b> left",
    },
    "stats_stock_ok": {"vi": "  ✅ Kho hàng số ổn định", "en": "  ✅ Digital stock healthy"},

    # --- Backup ---
    "backup_preparing": {"vi": "Đang đóng gói backup...", "en": "Preparing backup..."},
    "backup_pg_info": {
        "vi": (
            "ℹ️ Hệ thống đang dùng PostgreSQL. Trên VPS chạy lệnh:\n"
            "<code>docker compose exec postgres pg_dump -U shopuser shopdb &gt; backup.sql</code>"
        ),
        "en": (
            "ℹ️ System is using PostgreSQL. Run on your VPS:\n"
            "<code>docker compose exec postgres pg_dump -U shopuser shopdb &gt; backup.sql</code>"
        ),
    },
    "backup_not_found": {
        "vi": "❌ Không tìm thấy file SQLite để sao lưu.",
        "en": "❌ SQLite database file not found.",
    },
    "backup_caption": {
        "vi": "💾 <b>Sao lưu SQLite hoàn tất (WAL-safe snapshot)</b>",
        "en": "💾 <b>SQLite backup completed (WAL-safe snapshot)</b>",
    },

    # --- Orders Hub, Lookup & Actions ---
    "pending_orders_empty": {
        "vi": "✅ Hiện không có đơn dịch vụ / thủ công nào đang chờ xử lý!",
        "en": "✅ There are currently no pending manual/service orders!",
    },
    "pending_orders_title": {
        "vi": "🛠️ <b>ĐƠN THỦ CÔNG CẦN XỬ LÝ ({count})</b>\nChọn đơn để bàn giao hoặc hoàn tiền:",
        "en": "🛠️ <b>PENDING MANUAL ORDERS ({count})</b>\nSelect an order to fulfill or refund:",
    },
    "orders_hub_title": {
        "vi": (
            "🧾 <b>QUẢN LÝ ĐƠN HÀNG</b>\n"
            "• Bộ lọc: <b>{filter_label}</b> | Tổng: <b>{total}</b> đơn (Trang {page}/{total_pages})\n"
            "Chọn đơn để xem chi tiết, xuất .txt hoặc xử lý:"
        ),
        "en": (
            "🧾 <b>ORDERS MANAGEMENT</b>\n"
            "• Filter: <b>{filter_label}</b> | Total: <b>{total}</b> orders (Page {page}/{total_pages})\n"
            "Select an order to view details, export .txt, or process:"
        ),
    },
    "orders_hub_empty": {
        "vi": "🧾 <b>QUẢN LÝ ĐƠN HÀNG</b>\n• Bộ lọc: <b>{filter_label}</b>\n<i>Không có đơn hàng nào khớp bộ lọc.</i>",
        "en": "🧾 <b>ORDERS MANAGEMENT</b>\n• Filter: <b>{filter_label}</b>\n<i>No orders match this filter.</i>",
    },
    "ord_filter_all": {"vi": "Tất cả", "en": "All"},
    "ord_filter_pending": {"vi": "Chờ xử lý", "en": "Pending"},
    "ord_filter_processing": {"vi": "Đang xử lý", "en": "Processing"},
    "ord_filter_completed": {"vi": "Hoàn thành", "en": "Completed"},
    "ord_filter_refunded": {"vi": "Hoàn tiền", "en": "Refunded"},
    "kb_ord_search": {"vi": "🔎 Tìm theo mã đơn", "en": "🔎 Search by Order Code"},
    "ord_search_prompt": {
        "vi": "🔎 <b>TÌM ĐƠN HÀNG THEO MÃ ĐƠN</b>\nNhập mã đơn hàng (ví dụ: <code>ORD261207ABC123</code>):",
        "en": "🔎 <b>SEARCH ORDER BY CODE</b>\nEnter the order code (e.g. <code>ORD261207ABC123</code>):",
    },
    "ord_search_not_found": {
        "vi": "❌ Không tìm thấy đơn hàng có mã <code>{code}</code>. Thử lại hoặc bấm Hủy:",
        "en": "❌ No order found with code <code>{code}</code>. Try again or Cancel:",
    },
    "ord_not_found": {"vi": "Không tìm thấy đơn hàng!", "en": "Order not found!"},
    "ord_detail": {
        "vi": (
            "🧾 <b>QUẢN LÝ ĐƠN {code}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Trạng thái: <b>{status}</b>\n"
            "• Loại đơn: {otype}\n"
            "• Khách: {user_label} (TG: <code>{tg_id}</code>)\n"
            "• Tạo lúc: {created_at}{completed_line}\n"
            "• Sản phẩm:\n{items}\n"
            "• Tổng thanh toán: <b>{total}</b>{disc_line}\n"
            "• Ghi chú của khách:\n<blockquote>{customer_note}</blockquote>"
            "{delivery_block}"
            "{digital_block}"
        ),
        "en": (
            "🧾 <b>MANAGE ORDER {code}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Status: <b>{status}</b>\n"
            "• Order Type: {otype}\n"
            "• Customer: {user_label} (TG: <code>{tg_id}</code>)\n"
            "• Created: {created_at}{completed_line}\n"
            "• Items:\n{items}\n"
            "• Total Paid: <b>{total}</b>{disc_line}\n"
            "• Customer Note:\n<blockquote>{customer_note}</blockquote>"
            "{delivery_block}"
            "{digital_block}"
        ),
    },
    "ord_completed_line": {"vi": "\n• Hoàn thành lúc: {dt}", "en": "\n• Completed: {dt}"},
    "ord_disc_line": {"vi": " (Giảm {amt})", "en": " (Discount {amt})"},
    "ord_delivery_block": {
        "vi": "\n• Ghi chú bàn giao:\n<pre>{note}</pre>",
        "en": "\n• Delivery Note:\n<pre>{note}</pre>",
    },
    "ord_digital_inline": {
        "vi": "\n\n⚡ <b>Hàng số đã giao ({lines} dòng):</b>\n<pre>{payload}</pre>",
        "en": "\n\n⚡ <b>Delivered Digital Items ({lines} lines):</b>\n<pre>{payload}</pre>",
    },
    "ord_digital_summary": {
        "vi": "\n\n⚡ <b>Hàng số đã giao:</b> <b>{lines}</b> dòng — bấm nút <b>Xuất file .txt</b> bên dưới để tải đầy đủ.",
        "en": "\n\n⚡ <b>Delivered Digital Items:</b> <b>{lines}</b> lines — tap <b>Export .txt</b> below for the full file.",
    },
    "ord_type_mixed": {"vi": "📦 Hỗn hợp (Tự động + Thủ công)", "en": "📦 Mixed (Auto + Manual)"},
    "kb_ord_proc": {"vi": "⚙️ Nhận xử lý", "en": "⚙️ Mark Processing"},
    "kb_ord_done": {"vi": "✅ Giao kết quả", "en": "✅ Deliver Result"},
    "kb_ord_refund": {"vi": "↩️ Hoàn tiền", "en": "↩️ Refund"},
    "kb_ord_txt": {"vi": "📥 Xuất file .txt hàng đã giao", "en": "📥 Export Delivered .txt"},
    "kb_ord_view_user": {"vi": "👤 Hồ sơ khách", "en": "👤 Customer Profile"},
    "kb_ord_back_pending": {"vi": "⏳ Đơn thủ công", "en": "⏳ Manual Orders"},
    "kb_ord_back_all": {"vi": "🧾 Tất cả đơn", "en": "🧾 All Orders"},
    "ord_no_txt": {
        "vi": "Đơn hàng này không có nội dung hàng số.",
        "en": "This order has no delivered digital payload.",
    },
    "ord_exporting_txt": {"vi": "Đang xuất file .txt...", "en": "Exporting .txt file..."},
    "ord_txt_caption": {
        "vi": "📥 Nội dung hàng số đơn <code>{code}</code>",
        "en": "📥 Delivered digital items for order <code>{code}</code>",
    },
    "ord_proc_ok": {
        "vi": "⚙️ Đã chuyển trạng thái Đang xử lý!",
        "en": "⚙️ Marked order as Processing!",
    },
    "ord_done_prompt": {
        "vi": (
            "✅ <b>BÀN GIAO KẾT QUẢ ĐƠN HÀNG</b>\n"
            "Nhập nội dung kết quả (tài khoản, link hoàn thành, mã vận đơn...) để gửi thẳng cho khách:"
        ),
        "en": (
            "✅ <b>FULFILL MANUAL ORDER</b>\n"
            "Enter the delivery result (account details, completion link, tracking code...) to send directly to the customer:"
        ),
    },
    "ord_done_empty": {
        "vi": "❌ Vui lòng nhập nội dung bàn giao.",
        "en": "❌ Please enter delivery content.",
    },
    "ord_done_ok": {
        "vi": "✅ Đã hoàn thành đơn <code>{code}</code> và gửi kết quả cho khách!",
        "en": "✅ Order <code>{code}</code> fulfilled and sent to the customer!",
    },
    "ord_refund_prompt": {
        "vi": (
            "↩️ <b>HOÀN TIỀN ĐƠN HÀNG</b>\n"
            "Nhập lý do hoàn tiền (số tiền sẽ tự động cộng lại vào ví khách):"
        ),
        "en": (
            "↩️ <b>REFUND ORDER</b>\n"
            "Enter refund reason (amount will be automatically credited back to the customer's wallet):"
        ),
    },
    "ord_refund_default_reason": {
        "vi": "Hoàn tiền theo yêu cầu",
        "en": "Refunded per request",
    },
    "ord_refund_ok": {
        "vi": "↩️ Đã hoàn <b>{amt}</b> cho đơn <code>{code}</code>!",
        "en": "↩️ Refunded <b>{amt}</b> for order <code>{code}</code>!",
    },

    # --- Deposits ---
    "dep_filter_pending": {"vi": "⏳ Chờ duyệt", "en": "⏳ Pending"},
    "dep_filter_all": {"vi": "Tất cả", "en": "All"},
    "dep_filter_approved": {"vi": "✅ Đã duyệt", "en": "✅ Approved"},
    "dep_filter_rejected": {"vi": "❌ Từ chối", "en": "❌ Rejected"},
    "deps_list_title": {
        "vi": (
            "💳 <b>QUẢN LÝ LỆNH NẠP TIỀN</b>\n"
            "• Bộ lọc: <b>{filter_label}</b> | Tổng: <b>{total}</b> lệnh (Trang {page}/{total_pages})"
        ),
        "en": (
            "💳 <b>DEPOSITS MANAGEMENT</b>\n"
            "• Filter: <b>{filter_label}</b> | Total: <b>{total}</b> requests (Page {page}/{total_pages})"
        ),
    },
    "deps_list_empty": {
        "vi": "✅ Không có lệnh nạp tiền nào trong mục <b>{filter_label}</b>!",
        "en": "✅ No deposit requests in <b>{filter_label}</b>!",
    },
    "dep_not_found": {"vi": "Không tìm thấy lệnh nạp!", "en": "Deposit request not found!"},
    "dep_already_processed": {
        "vi": "⚠️ Lệnh nạp này đã được xử lý trước đó!",
        "en": "⚠️ This deposit has already been processed!",
    },
    "dep_detail": {
        "vi": (
            "💳 <b>CHI TIẾT LỆNH NẠP {code}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Khách: {user_label} (TG: <code>{tg_id}</code>)\n"
            "• Số tiền khai báo: <b>{amount}</b>{actual_line}\n"
            "• Phương thức: <code>{method}</code>\n"
            "• Trạng thái: <b>{status}</b>\n"
            "• Tạo lúc: {created_at}{processed_line}\n"
            "• Biên lai ảnh: {receipt_flag}\n"
            "• Ghi chú: {note}"
        ),
        "en": (
            "💳 <b>DEPOSIT DETAILS {code}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Customer: {user_label} (TG: <code>{tg_id}</code>)\n"
            "• Declared Amount: <b>{amount}</b>{actual_line}\n"
            "• Method: <code>{method}</code>\n"
            "• Status: <b>{status}</b>\n"
            "• Created: {created_at}{processed_line}\n"
            "• Receipt Photo: {receipt_flag}\n"
            "• Note: {note}"
        ),
    },
    "dep_actual_line": {"vi": "\n• Thực nhận: <b>{amt}</b>", "en": "\n• Actual Credited: <b>{amt}</b>"},
    "dep_processed_line": {"vi": "\n• Xử lý lúc: {dt}", "en": "\n• Processed: {dt}"},
    "dep_has_receipt": {"vi": "📸 Có đính kèm", "en": "📸 Attached"},
    "dep_no_receipt": {"vi": "Không có", "en": "None"},
    "kb_dep_approve": {"vi": "✅ Duyệt đúng số tiền", "en": "✅ Approve Exact Amount"},
    "kb_dep_custom": {
        "vi": "✏️ Duyệt với số tiền thực nhận khác",
        "en": "✏️ Approve Custom Actual Amount",
    },
    "kb_dep_reject": {"vi": "❌ Từ chối (nhập lý do)", "en": "❌ Reject (Enter Reason)"},
    "kb_dep_reject_fast": {
        "vi": "❌ Từ chối nhanh (lý do mặc định)",
        "en": "❌ Quick Reject (Default Reason)",
    },
    "kb_dep_back_list": {"vi": "⬅️ Danh sách nạp", "en": "⬅️ Deposits List"},
    "dep_approve_alert": {"vi": "✅ Đã duyệt cộng tiền!", "en": "✅ Deposit approved & credited!"},
    "dep_approve_msg": {
        "vi": "✅ Đã duyệt lệnh <code>{code}</code> (+<b>{amt}</b>) → Số dư mới: <b>{balance}</b>.",
        "en": "✅ Approved deposit <code>{code}</code> (+<b>{amt}</b>) → New balance: <b>{balance}</b>.",
    },
    "dep_custom_prompt": {
        "vi": (
            "✏️ <b>DUYỆT NẠP VỚI SỐ TIỀN THỰC NHẬN KHÁC</b>\n"
            "• Mã lệnh: <code>{code}</code>\n"
            "• Số tiền khách khai báo: <b>{declared}</b>\n\n"
            "Nhập số tiền thực nhận (VNĐ), có thể kèm ghi chú:\n"
            "VD: <code>45000</code> hoặc <code>45000 Khách chuyển thiếu 5k</code>"
        ),
        "en": (
            "✏️ <b>APPROVE WITH CUSTOM ACTUAL AMOUNT</b>\n"
            "• Deposit Code: <code>{code}</code>\n"
            "• Declared Amount: <b>{declared}</b>\n\n"
            "Enter the actual received amount (VND), optionally followed by a note:\n"
            "e.g. <code>45000</code> or <code>45000 Customer sent 45k</code>"
        ),
    },
    "dep_custom_invalid": {
        "vi": "❌ Số tiền không hợp lệ. Nhập số nguyên dương (VD: <code>50000</code> hoặc <code>50000 Ghi chú</code>).",
        "en": "❌ Invalid amount. Enter a positive integer (e.g. <code>50000</code> or <code>50000 Note</code>).",
    },
    "dep_reject_prompt": {
        "vi": (
            "❌ <b>TỪ CHỐI LỆNH NẠP {code}</b>\n"
            "Nhập lý do từ chối gửi tới khách (hoặc gửi <code>-</code> để dùng lý do mặc định):"
        ),
        "en": (
            "❌ <b>REJECT DEPOSIT {code}</b>\n"
            "Enter the rejection reason for the customer (or send <code>-</code> for the default reason):"
        ),
    },
    "dep_reject_default_reason": {
        "vi": "Không tìm thấy giao dịch khớp",
        "en": "No matching bank transfer found",
    },
    "dep_reject_alert": {"vi": "❌ Đã từ chối lệnh nạp.", "en": "❌ Deposit rejected."},
    "dep_reject_msg": {
        "vi": "❌ Đã từ chối lệnh <code>{code}</code>.\n• Lý do: {reason}",
        "en": "❌ Rejected deposit <code>{code}</code>.\n• Reason: {reason}",
    },

    # --- Categories ---
    "cats_title": {
        "vi": "📂 <b>QUẢN LÝ DANH MỤC</b>\nBấm vào tên để ẩn/hiện nhanh, ✏️ để sửa, 🗑️ để xóa:",
        "en": "📂 <b>CATEGORIES MANAGEMENT</b>\nTap name to toggle visibility, ✏️ to edit, 🗑️ to delete:",
    },
    "kb_cat_add": {"vi": "➕ Thêm danh mục mới", "en": "➕ Add New Category"},
    "cat_not_found": {"vi": "Không tìm thấy danh mục!", "en": "Category not found!"},
    "cat_toggled": {"vi": "✅ Đã đổi trạng thái danh mục!", "en": "✅ Category visibility updated!"},
    "cat_deleted": {"vi": "🗑️ Đã xóa danh mục!", "en": "🗑️ Category deleted!"},
    "cat_add_prompt": {
        "vi": (
            "➕ <b>THÊM DANH MỤC MỚI</b>\n"
            "Nhập theo định dạng: <code>Emoji | Tên danh mục | Mô tả</code>\n"
            "Ví dụ: <code>🔑 | Tài khoản AI &amp; Key | Giao tự động 24/7</code>\n"
            "(Hoặc chỉ nhập tên danh mục)"
        ),
        "en": (
            "➕ <b>ADD NEW CATEGORY</b>\n"
            "Format: <code>Emoji | Category Name | Description</code>\n"
            "Example: <code>🔑 | AI Accounts &amp; Keys | Instant 24/7 delivery</code>\n"
            "(Or simply enter the category name)"
        ),
    },
    "cat_created": {
        "vi": "✅ Đã tạo danh mục <b>{emoji} {name}</b> (ID #{cid}).",
        "en": "✅ Created category <b>{emoji} {name}</b> (ID #{cid}).",
    },
    "cat_edit_prompt": {
        "vi": (
            "✏️ <b>SỬA DANH MỤC #{cid}</b>\n"
            "• Hiện tại: <b>{emoji} {name}</b>\n"
            "• Mô tả: <i>{desc}</i>\n\n"
            "Nhập mới theo định dạng:\n"
            "• <code>Tên mới</code> (chỉ đổi tên)\n"
            "• <code>Emoji | Tên mới</code> (đổi emoji &amp; tên)\n"
            "• <code>Emoji | Tên mới | Mô tả mới</code>"
        ),
        "en": (
            "✏️ <b>EDIT CATEGORY #{cid}</b>\n"
            "• Current: <b>{emoji} {name}</b>\n"
            "• Description: <i>{desc}</i>\n\n"
            "Enter updated value:\n"
            "• <code>New Name</code> (rename only)\n"
            "• <code>Emoji | New Name</code> (emoji &amp; name)\n"
            "• <code>Emoji | New Name | New Description</code>"
        ),
    },
    "cat_edit_invalid": {
        "vi": "❌ Tên danh mục không được để trống.",
        "en": "❌ Category name cannot be empty.",
    },
    "cat_updated": {
        "vi": "✅ Đã cập nhật danh mục #{cid}: <b>{emoji} {name}</b>.",
        "en": "✅ Updated category #{cid}: <b>{emoji} {name}</b>.",
    },

    # --- Products & Inventory ---
    "prods_title": {
        "vi": (
            "📦 <b>QUẢN LÝ SẢN PHẨM &amp; KHO HÀNG ({total})</b> — Trang {page}/{total_pages}\n"
            "Bấm vào sản phẩm để nhập kho, sửa thông tin hoặc ẩn/hiện:"
        ),
        "en": (
            "📦 <b>PRODUCTS &amp; INVENTORY ({total})</b> — Page {page}/{total_pages}\n"
            "Tap a product to manage stock, edit details, or toggle visibility:"
        ),
    },
    "kb_add_prod": {"vi": "➕ Thêm sản phẩm mới", "en": "➕ Add New Product"},
    "prod_stock_short": {"vi": "Kho:{n}", "en": "Stock:{n}"},
    "prod_service_short": {"vi": "Dịch vụ", "en": "Service"},
    "prod_need_cat": {
        "vi": "Hãy tạo ít nhất 1 danh mục trước!",
        "en": "Please create at least 1 category first!",
    },
    "add_prod_step1": {
        "vi": "➕ <b>THÊM SẢN PHẨM (Bước 1/5)</b>\nChọn danh mục cho sản phẩm:",
        "en": "➕ <b>ADD PRODUCT (Step 1/5)</b>\nChoose a category:",
    },
    "add_prod_step2": {
        "vi": "➕ <b>THÊM SẢN PHẨM (Bước 2/5)</b>\nChọn loại sản phẩm:",
        "en": "➕ <b>ADD PRODUCT (Step 2/5)</b>\nChoose product type:",
    },
    "kb_ptype_digital": {"vi": "⚡ Sản phẩm số giao tự động", "en": "⚡ Instant Digital Product"},
    "kb_ptype_manual": {"vi": "🛠️ Dịch vụ / Giao thủ công", "en": "🛠️ Manual / On-Demand Service"},
    "add_prod_step3": {
        "vi": "➕ <b>THÊM SẢN PHẨM (Bước 3/5)</b>\nNhập <b>tên sản phẩm</b>:",
        "en": "➕ <b>ADD PRODUCT (Step 3/5)</b>\nEnter the <b>product name</b>:",
    },
    "add_prod_name_empty": {
        "vi": "❌ Tên sản phẩm không được trống.",
        "en": "❌ Product name cannot be empty.",
    },
    "add_prod_step4": {
        "vi": "Bước 4/5: Nhập <b>giá bán (VNĐ)</b> (ví dụ: <code>49000</code>):",
        "en": "Step 4/5: Enter <b>price (VND)</b> (e.g. <code>49000</code>):",
    },
    "invalid_price": {
        "vi": "❌ Giá phải là số nguyên không âm (VNĐ).",
        "en": "❌ Price must be a non-negative integer (VND).",
    },
    "add_prod_step5": {
        "vi": "Bước 5/5: Nhập <b>mô tả sản phẩm</b> (gửi <code>-</code> nếu bỏ qua):",
        "en": "Step 5/5: Enter <b>product description</b> (send <code>-</code> to skip):",
    },
    "add_prod_manual_prompt": {
        "vi": (
            "📝 Sản phẩm thuộc loại <b>thủ công / dịch vụ</b>.\n"
            "Nhập câu nhắc yêu cầu khách cung cấp thông tin khi đặt đơn "
            "(VD: <i>Nhập email cần nâng cấp hoặc SĐT &amp; địa chỉ giao hàng</i>):"
        ),
        "en": (
            "📝 This is a <b>manual / service</b> product.\n"
            "Enter the customer input prompt shown at checkout "
            "(e.g. <i>Enter account email to upgrade or shipping phone &amp; address</i>):"
        ),
    },
    "prod_created_digital": {
        "vi": (
            "✅ Đã tạo sản phẩm tự động <b>{name}</b> ({price})!\n"
            "Bấm nút bên dưới để nạp hàng vào kho ngay:"
        ),
        "en": (
            "✅ Created instant digital product <b>{name}</b> ({price})!\n"
            "Use the buttons below to import stock now:"
        ),
    },
    "prod_created_manual": {
        "vi": "✅ Đã tạo dịch vụ / sản phẩm thủ công <b>{name}</b> ({price})!",
        "en": "✅ Created manual/service product <b>{name}</b> ({price})!",
    },
    "prod_not_found": {"vi": "Không tìm thấy sản phẩm!", "en": "Product not found!"},
    "prod_detail": {
        "vi": (
            "📦 <b>QUẢN LÝ SP #{pid}: {name}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Danh mục: {cat}\n"
            "• Loại: {ptype}\n"
            "• Giá bán: <b>{price}</b>\n"
            "• Kho sẵn có: <b>{stock}</b>\n"
            "• Đã bán: <b>{sold}</b> | Hiển thị: {vis}\n"
            "• Ảnh: {img_status}\n"
            "• Bảo hành: {warranty}\n"
            "{prompt_line}"
            "• Mô tả: <i>{desc}</i>"
        ),
        "en": (
            "📦 <b>MANAGE PRODUCT #{pid}: {name}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Category: {cat}\n"
            "• Type: {ptype}\n"
            "• Price: <b>{price}</b>\n"
            "• Available Stock: <b>{stock}</b>\n"
            "• Sold: <b>{sold}</b> | Visibility: {vis}\n"
            "• Image: {img_status}\n"
            "• Warranty: {warranty}\n"
            "{prompt_line}"
            "• Description: <i>{desc}</i>"
        ),
    },
    "prod_vis_on": {"vi": "🟢 Đang bán", "en": "🟢 Active"},
    "prod_vis_off": {"vi": "🔴 Đang ẩn", "en": "🔴 Hidden"},
    "prod_img_set": {"vi": "🖼️ Đã đặt", "en": "🖼️ Configured"},
    "prod_prompt_line": {
        "vi": "• Câu nhắc khách: <i>{prompt}</i>\n",
        "en": "• Customer Prompt: <i>{prompt}</i>\n",
    },
    "kb_stock_in": {"vi": "📥 Nhập kho (text/.txt)", "en": "📥 Import Stock (text/.txt)"},
    "kb_stock_out": {"vi": "📤 Xuất kho chưa bán", "en": "📤 Export Unsold Stock"},
    "kb_stock_clear": {"vi": "🧹 Xóa kho chưa bán", "en": "🧹 Clear Unsold Stock"},
    "kb_stock_clear_ok": {
        "vi": "⚠️ Xác nhận xóa sạch kho chưa bán",
        "en": "⚠️ Confirm Clear Unsold Stock",
    },
    "kb_prod_edit_name": {"vi": "✏️ Sửa tên", "en": "✏️ Edit Name"},
    "kb_prod_edit_price": {"vi": "💲 Đổi giá", "en": "💲 Edit Price"},
    "kb_prod_edit_desc": {"vi": "📝 Sửa mô tả", "en": "📝 Edit Desc"},
    "kb_prod_edit_img": {"vi": "🖼️ Sửa ảnh", "en": "🖼️ Edit Image"},
    "kb_prod_edit_warranty": {"vi": "🛡️ Sửa bảo hành", "en": "🛡️ Edit Warranty"},
    "kb_prod_edit_prompt": {"vi": "💬 Sửa câu nhắc", "en": "💬 Edit Prompt"},
    "kb_prod_hide": {"vi": "🔴 Ẩn SP", "en": "🔴 Hide"},
    "kb_prod_show": {"vi": "🟢 Hiện SP", "en": "🟢 Show"},
    "kb_prod_del": {"vi": "🗑️ Xóa sản phẩm", "en": "🗑️ Delete Product"},
    "kb_prod_list": {"vi": "⬅️ Danh sách SP", "en": "⬅️ Products List"},
    "kb_back_prod": {"vi": "⬅️ Quay lại sản phẩm", "en": "⬅️ Back to Product"},
    "stock_in_prompt": {
        "vi": (
            "📥 <b>NẠP KHO HÀNG SỐ</b>\n"
            "Gửi danh sách tài khoản / key (<b>mỗi dòng 1 sản phẩm</b>) HOẶC tải lên file <code>.txt</code>.\n"
            "Hệ thống tự động loại bỏ dòng trống &amp; lọc trùng!"
        ),
        "en": (
            "📥 <b>IMPORT DIGITAL STOCK</b>\n"
            "Send a list of accounts/keys (<b>1 item per line</b>) OR upload a <code>.txt</code> file.\n"
            "Empty lines and duplicates are automatically filtered!"
        ),
    },
    "stock_in_invalid": {
        "vi": "❌ Vui lòng dán văn bản hoặc gửi file .txt.",
        "en": "❌ Please paste text or upload a .txt file.",
    },
    "stock_in_done": {
        "vi": (
            "✅ <b>NẠP KHO THÀNH CÔNG!</b>\n"
            "• Thêm mới: <b>+{added}</b>\n"
            "• Bỏ qua do trùng: <b>{dups}</b>\n"
            "• Tổng tồn kho khả dụng: <b>{total}</b>"
        ),
        "en": (
            "✅ <b>STOCK IMPORTED!</b>\n"
            "• Added: <b>+{added}</b>\n"
            "• Duplicates skipped: <b>{dups}</b>\n"
            "• Total available stock: <b>{total}</b>"
        ),
    },
    "stock_empty_alert": {
        "vi": "Kho sản phẩm này đang trống!",
        "en": "This product's stock is empty!",
    },
    "stock_exporting": {"vi": "Đang xuất file kho...", "en": "Exporting stock file..."},
    "stock_export_caption": {
        "vi": "📤 Kho chưa bán SP #{pid} ({count} mục)",
        "en": "📤 Unsold stock for Product #{pid} ({count} items)",
    },
    "stock_clear_confirm": {
        "vi": (
            "⚠️ <b>XÁC NHẬN XÓA KHO CHƯA BÁN</b>\n"
            "Sản phẩm: <b>{name}</b> (#{pid})\n"
            "Số lượng chưa bán sẽ bị xóa vĩnh viễn: <b>{count}</b> mục.\n\n"
            "<i>(Hàng đã bán cho khách vẫn được giữ nguyên lịch sử.)</i>\n"
            "Bạn chắc chắn muốn tiếp tục?"
        ),
        "en": (
            "⚠️ <b>CONFIRM CLEAR UNSOLD STOCK</b>\n"
            "Product: <b>{name}</b> (#{pid})\n"
            "Unsold items to permanently delete: <b>{count}</b>.\n\n"
            "<i>(Already sold items remain preserved in order history.)</i>\n"
            "Are you sure you want to proceed?"
        ),
    },
    "stock_cleared_alert": {
        "vi": "🧹 Đã xóa {count} mục kho chưa bán!",
        "en": "🧹 Cleared {count} unsold stock item(s)!",
    },
    "prod_edit_name_prompt": {
        "vi": "✏️ Nhập <b>tên mới</b> cho sản phẩm #{pid}:",
        "en": "✏️ Enter the <b>new name</b> for product #{pid}:",
    },
    "prod_edit_name_ok": {
        "vi": "✅ Đã đổi tên sản phẩm #{pid} thành <b>{name}</b>.",
        "en": "✅ Renamed product #{pid} to <b>{name}</b>.",
    },
    "prod_edit_price_prompt": {
        "vi": "💲 Nhập <b>giá bán mới (VNĐ)</b>:",
        "en": "💲 Enter the <b>new price (VND)</b>:",
    },
    "prod_edit_price_ok": {
        "vi": "✅ Đã cập nhật giá <b>{name}</b> thành <b>{price}</b>.",
        "en": "✅ Updated price for <b>{name}</b> to <b>{price}</b>.",
    },
    "prod_edit_desc_prompt": {
        "vi": "📝 Nhập <b>mô tả mới</b> cho sản phẩm #{pid} (gửi <code>-</code> hoặc <code>CLEAR</code> để xóa mô tả):",
        "en": "📝 Enter the <b>new description</b> for product #{pid} (send <code>-</code> or <code>CLEAR</code> to clear):",
    },
    "prod_edit_desc_ok": {
        "vi": "✅ Đã cập nhật mô tả cho <b>{name}</b>.",
        "en": "✅ Updated description for <b>{name}</b>.",
    },
    "prod_edit_img_prompt": {
        "vi": (
            "🖼️ <b>CẬP NHẬT ẢNH SẢN PHẨM #{pid}</b>\n"
            "Gửi trực tiếp <b>hình ảnh Telegram</b> HOẶC dán <b>URL ảnh</b> (<code>https://...</code>).\n"
            "Gửi <code>CLEAR</code> hoặc <code>-</code> để gỡ ảnh hiện tại:"
        ),
        "en": (
            "🖼️ <b>UPDATE PRODUCT IMAGE #{pid}</b>\n"
            "Send a <b>Telegram photo</b> directly OR paste an <b>image URL</b> (<code>https://...</code>).\n"
            "Send <code>CLEAR</code> or <code>-</code> to remove the current image:"
        ),
    },
    "prod_edit_img_invalid": {
        "vi": "❌ Vui lòng gửi một ảnh, một link <code>http(s)://...</code> hợp lệ, hoặc <code>CLEAR</code>.",
        "en": "❌ Please send a photo, a valid <code>http(s)://...</code> URL, or <code>CLEAR</code>.",
    },
    "prod_edit_img_ok": {
        "vi": "✅ Đã cập nhật ảnh cho sản phẩm <b>{name}</b>.",
        "en": "✅ Updated image for <b>{name}</b>.",
    },
    "prod_edit_img_cleared": {
        "vi": "✅ Đã gỡ ảnh của sản phẩm <b>{name}</b>.",
        "en": "✅ Removed image from <b>{name}</b>.",
    },
    "prod_edit_warranty_prompt": {
        "vi": "🛡️ Nhập <b>chính sách bảo hành mới</b> cho SP #{pid} (gửi <code>CLEAR</code> hoặc <code>-</code> để xóa):",
        "en": "🛡️ Enter the <b>new warranty note</b> for Product #{pid} (send <code>CLEAR</code> or <code>-</code> to clear):",
    },
    "prod_edit_warranty_ok": {
        "vi": "✅ Đã cập nhật ghi chú bảo hành cho <b>{name}</b>.",
        "en": "✅ Updated warranty note for <b>{name}</b>.",
    },
    "prod_edit_prompt_ask": {
        "vi": "💬 Nhập <b>câu nhắc yêu cầu khách</b> khi đặt SP #{pid} (gửi <code>CLEAR</code> hoặc <code>-</code> để xóa):",
        "en": "💬 Enter the <b>customer checkout prompt</b> for Product #{pid} (send <code>CLEAR</code> or <code>-</code> to clear):",
    },
    "prod_edit_prompt_ok": {
        "vi": "✅ Đã cập nhật câu nhắc đặt hàng cho <b>{name}</b>.",
        "en": "✅ Updated checkout prompt for <b>{name}</b>.",
    },
    "prod_toggled": {
        "vi": "✅ Đã đổi trạng thái hiển thị!",
        "en": "✅ Product visibility updated!",
    },
    "prod_deleted": {"vi": "🗑️ Đã xóa sản phẩm!", "en": "🗑️ Product deleted!"},

    # --- Customers ---
    "users_hub_prompt": {
        "vi": (
            "👥 <b>TRA CỨU &amp; QUẢN LÝ KHÁCH HÀNG</b>\n"
            "Nhập <code>@username</code>, <code>Telegram ID</code> hoặc <code>User ID (#)</code> để tìm nhanh,\n"
            "hoặc bấm nút bên dưới để xem danh sách khách hàng:"
        ),
        "en": (
            "👥 <b>CUSTOMER LOOKUP &amp; MANAGEMENT</b>\n"
            "Type <code>@username</code>, <code>Telegram ID</code>, or <code>User ID (#)</code> to search,\n"
            "or tap below to browse customers:"
        ),
    },
    "kb_users_list": {"vi": "📋 Top / Khách gần đây", "en": "📋 Recent / Top Customers"},
    "kb_user_search": {"vi": "🔎 Tìm khách hàng", "en": "🔎 Search Customer"},
    "users_list_title": {
        "vi": (
            "📋 <b>DANH SÁCH KHÁCH HÀNG ({total})</b> — Trang {page}/{total_pages}\n"
            "Chọn khách hàng để xem hồ sơ, số dư, điểm thưởng &amp; lịch sử:"
        ),
        "en": (
            "📋 <b>CUSTOMERS LIST ({total})</b> — Page {page}/{total_pages}\n"
            "Select a customer to view profile, balance, points &amp; history:"
        ),
    },
    "users_list_empty": {
        "vi": "📋 Hiện chưa có khách hàng nào.",
        "en": "📋 No customers registered yet.",
    },
    "user_not_found": {"vi": "Không tìm thấy khách hàng!", "en": "Customer not found!"},
    "user_search_not_found": {
        "vi": "❌ Không tìm thấy khách hàng nào khớp <code>{q}</code>.",
        "en": "❌ No customer found matching <code>{q}</code>.",
    },
    "user_card": {
        "vi": (
            "👤 <b>HỒ SƠ KHÁCH HÀNG #{uid}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Tên: <b>{name}</b> (@{username})\n"
            "• TG ID: <code>{tg_id}</code> | Ngôn ngữ: <code>{ulang}</code>\n"
            "• Số dư ví: <b>{balance}</b>\n"
            "• Đã nạp: {deposited} | Đã mua: {spent}\n"
            "• Điểm thưởng: <b>{points} điểm</b> (Tổng đã tích: <b>{total_points} điểm</b>)\n"
            "• Tham gia: {created_at}\n"
            "• Trạng thái: {status}"
        ),
        "en": (
            "👤 <b>CUSTOMER PROFILE #{uid}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Name: <b>{name}</b> (@{username})\n"
            "• TG ID: <code>{tg_id}</code> | Language: <code>{ulang}</code>\n"
            "• Wallet Balance: <b>{balance}</b>\n"
            "• Total Deposited: {deposited} | Spent: {spent}\n"
            "• Reward Points: <b>{points} pts</b> (Lifetime earned: <b>{total_points} pts</b>)\n"
            "• Joined: {created_at}\n"
            "• Status: {status}"
        ),
    },
    "user_status_active": {"vi": "🟢 Hoạt động", "en": "🟢 Active"},
    "user_status_banned": {"vi": "🚫 ĐANG BỊ KHÓA", "en": "🚫 BANNED"},
    "kb_u_bal": {"vi": "💰 Cộng / Trừ số dư", "en": "💰 Adjust Balance"},
    "kb_u_pts": {"vi": "🌟 Cộng / Trừ điểm", "en": "🌟 Adjust Points"},
    "kb_u_orders": {"vi": "📦 Xem đơn của khách", "en": "📦 Customer Orders"},
    "kb_u_wallet": {"vi": "📜 Lịch sử ví", "en": "📜 Wallet History"},
    "kb_u_ban": {"vi": "🚫 Khóa tài khoản (Ban)", "en": "🚫 Ban Account"},
    "kb_u_unban": {"vi": "🔓 Mở khóa (Unban)", "en": "🔓 Unban Account"},
    "kb_u_back_profile": {"vi": "⬅️ Hồ sơ khách", "en": "⬅️ Customer Profile"},
    "u_bal_prompt": {
        "vi": (
            "💰 <b>ĐIỀU CHỈNH SỐ DƯ KHÁCH HÀNG #{uid}</b>\n"
            "Nhập: <code>+50000 Lý do cộng</code> hoặc <code>-20000 Lý do trừ</code>:"
        ),
        "en": (
            "💰 <b>ADJUST CUSTOMER BALANCE #{uid}</b>\n"
            "Enter: <code>+50000 Credit reason</code> or <code>-20000 Debit reason</code>:"
        ),
    },
    "u_bal_syntax": {
        "vi": "❌ Cú pháp sai. VD: <code>+50000 Thưởng nạp</code> hoặc <code>-10000 Trừ nhầm</code>",
        "en": "❌ Invalid syntax. Example: <code>+50000 Bonus</code> or <code>-10000 Adjustment</code>",
    },
    "u_bal_default_reason": {
        "vi": "Admin điều chỉnh số dư",
        "en": "Admin balance adjustment",
    },
    "u_bal_ok": {
        "vi": "✅ Đã cập nhật ví user #{uid}: <b>{sign}{delta}</b> → Số dư mới: <b>{balance}</b>.",
        "en": "✅ Updated wallet for user #{uid}: <b>{sign}{delta}</b> → New balance: <b>{balance}</b>.",
    },
    "u_pts_prompt": {
        "vi": (
            "🌟 <b>ĐIỀU CHỈNH ĐIỂM THƯỞNG KHÁCH #{uid}</b>\n"
            "Nhập: <code>+50 Lý do cộng</code> hoặc <code>-20 Lý do trừ</code>:"
        ),
        "en": (
            "🌟 <b>ADJUST CUSTOMER REWARD POINTS #{uid}</b>\n"
            "Enter: <code>+50 Bonus reason</code> or <code>-20 Deduction reason</code>:"
        ),
    },
    "u_pts_syntax": {
        "vi": "❌ Cú pháp sai. VD: <code>+50 Thưởng sự kiện</code> hoặc <code>-10 Điều chỉnh</code>",
        "en": "❌ Invalid syntax. Example: <code>+50 Event bonus</code> or <code>-10 Correction</code>",
    },
    "u_pts_default_reason": {
        "vi": "Admin điều chỉnh điểm thưởng",
        "en": "Admin reward points adjustment",
    },
    "u_pts_ok": {
        "vi": (
            "✅ Đã cập nhật điểm user #{uid}: <b>{sign}{delta} điểm</b>\n"
            "• Điểm hiện có: <b>{points} điểm</b> (Tổng tích lũy: <b>{total_points} điểm</b>)"
        ),
        "en": (
            "✅ Updated points for user #{uid}: <b>{sign}{delta} pts</b>\n"
            "• Current Points: <b>{points} pts</b> (Lifetime earned: <b>{total_points} pts</b>)"
        ),
    },
    "notif_admin_pts": {
        "vi": (
            "🌟 <b>BIẾN ĐỘNG ĐIỂM THƯỞNG TỪ ADMIN</b>\n"
            "• Số điểm: <b>{sign}{pts} điểm</b>\n"
            "• Lý do: {reason}\n"
            "• Điểm hiện có: <b>{total_pts} điểm</b>"
        ),
        "en": (
            "🌟 <b>ADMIN REWARD POINTS ADJUSTMENT</b>\n"
            "• Points: <b>{sign}{pts} pts</b>\n"
            "• Reason: {reason}\n"
            "• Current Points: <b>{total_pts} pts</b>"
        ),
    },
    "u_orders_title": {
        "vi": "📦 <b>ĐƠN HÀNG CỦA KHÁCH #{uid} ({name})</b> — {count} gần nhất:",
        "en": "📦 <b>ORDERS FOR CUSTOMER #{uid} ({name})</b> — Latest {count}:",
    },
    "u_orders_empty": {
        "vi": "📦 Khách hàng #{uid} ({name}) chưa có đơn hàng nào.",
        "en": "📦 Customer #{uid} ({name}) has no orders yet.",
    },
    "u_wallet_title": {
        "vi": (
            "📜 <b>LỊCH SỬ VÍ KHÁCH #{uid} ({name})</b>\n"
            "• Số dư hiện tại: <b>{balance}</b> | Điểm: <b>{points} điểm</b>\n"
            "━━━━━━━━━━━━━━━━━━\n{rows}"
        ),
        "en": (
            "📜 <b>WALLET HISTORY FOR #{uid} ({name})</b>\n"
            "• Current Balance: <b>{balance}</b> | Points: <b>{points} pts</b>\n"
            "━━━━━━━━━━━━━━━━━━\n{rows}"
        ),
    },
    "u_wallet_empty": {
        "vi": "<i>Chưa có giao dịch ví nào.</i>",
        "en": "<i>No wallet transactions yet.</i>",
    },
    "u_ban_reason": {"vi": "Khóa bởi Admin", "en": "Banned by Admin"},
    "u_banned_alert": {"vi": "🚫 Đã khóa tài khoản!", "en": "🚫 Account banned!"},
    "u_unbanned_alert": {"vi": "🔓 Đã mở khóa tài khoản!", "en": "🔓 Account unbanned!"},

    # --- Coupons ---
    "coupons_title": {
        "vi": "🎟️ <b>QUẢN LÝ MÃ GIẢM GIÁ</b>\nBấm vào mã để bật/tắt nhanh:",
        "en": "🎟️ <b>COUPONS MANAGEMENT</b>\nTap a coupon to toggle active/inactive:",
    },
    "kb_coupon_add": {"vi": "➕ Tạo mã giảm giá mới", "en": "➕ Create New Coupon"},
    "coupon_add_prompt": {
        "vi": (
            "➕ <b>TẠO MÃ GIẢM GIÁ</b>\n"
            "Nhập theo cú pháp:\n<code>CODE | percent hoặc fixed | giá_trị | đơn_tối_thiểu | tổng_lượt</code>\n"
            "Ví dụ:\n<code>SALE10 | percent | 10 | 50000 | 100</code>\n"
            "<code>GIAM20K | fixed | 20000 | 100000 | 50</code>"
        ),
        "en": (
            "➕ <b>CREATE COUPON</b>\n"
            "Format:\n<code>CODE | percent or fixed | value | min_order | max_uses</code>\n"
            "Examples:\n<code>SALE10 | percent | 10 | 50000 | 100</code>\n"
            "<code>SAVE20K | fixed | 20000 | 100000 | 50</code>"
        ),
    },
    "coupon_missing_args": {
        "vi": "❌ Thiếu tham số. VD: <code>SALE10 | percent | 10 | 50000 | 100</code>",
        "en": "❌ Missing fields. Example: <code>SALE10 | percent | 10 | 50000 | 100</code>",
    },
    "coupon_created": {
        "vi": "✅ Đã tạo mã giảm giá <code>{code}</code>!",
        "en": "✅ Created coupon <code>{code}</code>!",
    },
    "coupon_toggled": {"vi": "✅ Đã cập nhật mã!", "en": "✅ Coupon status updated!"},
    "coupon_deleted": {"vi": "🗑️ Đã xóa mã!", "en": "🗑️ Coupon deleted!"},

    # --- Tickets ---
    "tickets_title": {
        "vi": "🎫 <b>TICKET HỖ TRỢ ĐANG MỞ</b>",
        "en": "🎫 <b>OPEN SUPPORT TICKETS</b>",
    },
    "tickets_empty": {
        "vi": "🎫 <b>TICKET HỖ TRỢ ĐANG MỞ</b>\n<i>Hiện không có ticket nào đang mở.</i>",
        "en": "🎫 <b>OPEN SUPPORT TICKETS</b>\n<i>No open tickets right now.</i>",
    },
    "ticket_not_found": {"vi": "Không tìm thấy ticket!", "en": "Ticket not found!"},
    "ticket_reply_prompt": {
        "vi": "💬 Nhập nội dung trả lời khách hàng cho ticket này:",
        "en": "💬 Enter your reply to the customer for this ticket:",
    },
    "ticket_replied": {
        "vi": "✅ Đã phản hồi ticket <code>{code}</code>!",
        "en": "✅ Replied to ticket <code>{code}</code>!",
    },
    "ticket_closed_alert": {"vi": "🔒 Đã đóng ticket!", "en": "🔒 Ticket closed!"},
    "ticket_closed_msg": {
        "vi": "🔒 Ticket <code>{code}</code> đã được đóng.",
        "en": "🔒 Ticket <code>{code}</code> has been closed.",
    },

    # --- Broadcast ---
    "broadcast_prompt": {
        "vi": (
            "📣 <b>GỬI THÔNG BÁO HÀNG LOẠT (BROADCAST)</b>\n"
            "Gửi tin nhắn văn bản hoặc ảnh kèm chú thích (hỗ trợ HTML) để phát tới toàn bộ khách hàng:"
        ),
        "en": (
            "📣 <b>BROADCAST ANNOUNCEMENT</b>\n"
            "Send a text message or a photo with caption (HTML supported) to broadcast to all customers:"
        ),
    },
    "broadcast_sending": {
        "vi": "📣 Đang tiến hành gửi broadcast tới khách hàng...",
        "en": "📣 Sending broadcast to customers...",
    },
    "broadcast_done": {
        "vi": (
            "✅ <b>BROADCAST HOÀN TẤT</b>\n"
            "• Tổng khách: <b>{total}</b>\n"
            "• Đã gửi: <b>{sent}</b>\n"
            "• Đã chặn bot: <b>{blocked}</b>\n"
            "• Lỗi khác: <b>{failed}</b>"
        ),
        "en": (
            "✅ <b>BROADCAST COMPLETE</b>\n"
            "• Total users: <b>{total}</b>\n"
            "• Delivered: <b>{sent}</b>\n"
            "• Blocked bot: <b>{blocked}</b>\n"
            "• Other errors: <b>{failed}</b>"
        ),
    },

    # --- Settings ---
    "settings_text": {
        "vi": (
            "⚙️ <b>CÀI ĐẶT SHOP &amp; NGÂN HÀNG</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Tên Shop: <b>{shop_name}</b>\n"
            "• Bank VietQR: <b>{bank_id}</b> | STK: <code>{bank_acc}</code>\n"
            "• Chủ TK: <b>{bank_owner}</b>\n"
            "• Tiền tố nạp: <code>{prefix}</code> | Tối thiểu: <b>{min_dep}</b>\n"
            "• Tích điểm CTV: <b>+{ref_signup} điểm</b>/mời | <b>1 điểm</b>/{ref_order_vnd} đơn\n"
            "• Đổi điểm: <b>1 điểm = {pt_rate}</b> (tối thiểu <b>{min_pts} điểm</b>)\n"
            "• Kênh bắt buộc sub: <code>{force_sub}</code>\n"
            "• Support: @{support}\n"
            "• Bảo trì: <b>{maint}</b>"
        ),
        "en": (
            "⚙️ <b>SHOP &amp; BANK SETTINGS</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Shop Name: <b>{shop_name}</b>\n"
            "• VietQR Bank: <b>{bank_id}</b> | Acc No: <code>{bank_acc}</code>\n"
            "• Account Name: <b>{bank_owner}</b>\n"
            "• Top-up Prefix: <code>{prefix}</code> | Min Deposit: <b>{min_dep}</b>\n"
            "• Affiliate Points: <b>+{ref_signup} pt</b>/invite | <b>1 pt</b>/{ref_order_vnd} order\n"
            "• Point Redeem: <b>1 pt = {pt_rate}</b> (min <b>{min_pts} pts</b>)\n"
            "• Force-Sub Channel: <code>{force_sub}</code>\n"
            "• Support: @{support}\n"
            "• Maintenance: <b>{maint}</b>"
        ),
    },
    "kb_set_shop_name": {"vi": "🏷️ Tên Shop", "en": "🏷️ Shop Name"},
    "kb_set_welcome": {"vi": "👋 Lời chào", "en": "👋 Welcome Msg"},
    "kb_set_bank_id": {"vi": "🏦 Mã Bank (VietQR)", "en": "🏦 Bank ID (VietQR)"},
    "kb_set_bank_acc": {"vi": "🔢 Số TK Bank", "en": "🔢 Bank Account No"},
    "kb_set_bank_owner": {"vi": "👤 Tên chủ TK", "en": "👤 Account Name"},
    "kb_set_prefix": {"vi": "🔖 Tiền tố nạp", "en": "🔖 Payment Prefix"},
    "kb_set_min_dep": {"vi": "💵 Nạp tối thiểu", "en": "💵 Min Deposit"},
    "kb_set_ref_signup": {"vi": "🌟 Điểm mời /start", "en": "🌟 Invite Points"},
    "kb_set_ref_order": {"vi": "🛍️ VNĐ / 1 điểm đơn", "en": "🛍️ VND / 1 Order Pt"},
    "kb_set_pt_rate": {"vi": "💱 Tỷ giá 1 điểm→VNĐ", "en": "💱 1 Pt → VND Rate"},
    "kb_set_min_pts": {"vi": "🎯 Mốc đổi tối thiểu", "en": "🎯 Min Redeem Pts"},
    "kb_set_force_sub": {"vi": "📢 Kênh bắt buộc sub", "en": "📢 Force-Sub Channel"},
    "kb_set_support": {"vi": "💬 Support @user", "en": "💬 Support @user"},
    "kb_maint_on": {
        "vi": "🔧 Bảo trì: ĐANG BẬT (Bấm tắt)",
        "en": "🔧 Maintenance: ON (Tap to Disable)",
    },
    "kb_maint_off": {
        "vi": "🟢 Bảo trì: ĐANG TẮT (Bấm bật)",
        "en": "🟢 Maintenance: OFF (Tap to Enable)",
    },
    "maint_enabled_alert": {"vi": "🔧 Đã bật bảo trì!", "en": "🔧 Maintenance enabled!"},
    "maint_disabled_alert": {"vi": "🟢 Đã tắt bảo trì!", "en": "🟢 Maintenance disabled!"},
    "setting_edit_prompt": {
        "vi": "✏️ Nhập giá trị mới cho <code>{key}</code> (gửi <code>CLEAR</code> để xóa trống):",
        "en": "✏️ Enter new value for <code>{key}</code> (send <code>CLEAR</code> to clear):",
    },
    "setting_int_err": {
        "vi": "❌ Giá trị phải là số nguyên.",
        "en": "❌ Value must be an integer.",
    },
    "setting_saved": {
        "vi": "✅ Đã lưu <code>{key}</code> = <code>{val}</code>.",
        "en": "✅ Saved <code>{key}</code> = <code>{val}</code>.",
    },
    "setting_empty_label": {"vi": "(trống)", "en": "(empty)"},
}


def ta(key: str, lang: str = "vi", **kwargs: Any) -> str:
    """Translate an Admin Panel string into VI or EN."""
    norm = normalize_lang(lang)
    entry = ADMIN_MESSAGES.get(key)
    if entry is None:
        return key
    template = entry.get(norm) or entry.get("vi") or key
    if kwargs:
        return template.format(**kwargs)
    return template
