from __future__ import annotations

from typing import Any

from app.i18n import normalize_lang, t as base_t

# Complete bilingual VI / EN catalog for the FastAPI + Jinja2 Web Admin Dashboard.
# Core keys already in app/i18n.py (web_login_btn, web_dash_title, web_logout, etc.)
# are preserved identically via fallback to app.i18n.t().

WEB_MESSAGES: dict[str, dict[str, str]] = {
    # --- Shared / Base / Common ---
    "web_brand_sub": {"vi": "Quản trị Shop Telegram", "en": "Telegram Shop Admin"},
    "web_login_brand": {"vi": "Shop Admin Panel", "en": "Shop Admin Panel"},
    "web_page_title_suffix": {"vi": "Quản trị", "en": "Admin"},
    "web_err_rate_limit": {
        "vi": "Đăng nhập sai quá nhiều lần. Thử lại sau 5 phút.",
        "en": "Too many failed login attempts. Please retry in 5 minutes.",
    },
    "web_err_bad_creds": {
        "vi": "Sai tài khoản hoặc mật khẩu quản trị.",
        "en": "Invalid admin username or password.",
    },
    "web_btn_filter": {"vi": "Lọc", "en": "Filter"},
    "web_btn_search": {"vi": "🔎 Tìm", "en": "🔎 Search"},
    "web_btn_reset": {"vi": "Đặt lại", "en": "Reset"},
    "web_btn_save": {"vi": "💾 Lưu thay đổi", "en": "💾 Save Changes"},
    "web_btn_cancel": {"vi": "Hủy", "en": "Cancel"},
    "web_btn_close": {"vi": "Đóng", "en": "Close"},
    "web_btn_edit": {"vi": "✏️ Sửa", "en": "✏️ Edit"},
    "web_btn_delete": {"vi": "Xóa", "en": "Delete"},
    "web_btn_copy": {"vi": "Copy", "en": "Copy"},
    "web_btn_view_all": {"vi": "Xem tất cả", "en": "View All"},
    "web_btn_export_csv": {"vi": "📥 Xuất CSV", "en": "📥 Export CSV"},
    "web_status_all": {"vi": "Tất cả", "en": "All"},
    "web_status_all_states": {"vi": "Tất cả trạng thái", "en": "All statuses"},
    "web_status_active": {"vi": "Đang hoạt động", "en": "Active"},
    "web_status_hidden": {"vi": "Đang ẩn", "en": "Hidden"},
    "web_col_id": {"vi": "ID", "en": "ID"},
    "web_col_status": {"vi": "Trạng thái", "en": "Status"},
    "web_col_actions": {"vi": "Thao tác", "en": "Actions"},
    "web_col_time": {"vi": "Thời gian", "en": "Time"},
    "web_col_customer": {"vi": "Khách hàng", "en": "Customer"},
    "web_col_amount": {"vi": "Số tiền", "en": "Amount"},
    "web_col_desc": {"vi": "Mô tả", "en": "Description"},
    "web_col_type": {"vi": "Loại", "en": "Type"},
    "web_pager_prev": {"vi": "← Trang trước", "en": "← Prev"},
    "web_pager_next": {"vi": "Trang sau →", "en": "Next →"},
    "web_pager_info": {
        "vi": "Trang {page} / {total_pages} ({total} mục)",
        "en": "Page {page} / {total_pages} ({total} items)",
    },
    "web_dismiss": {"vi": "Đóng thông báo", "en": "Dismiss"},
    "web_loading": {"vi": "Đang tải...", "en": "Loading..."},

    # --- Dashboard ---
    "web_dash_refresh": {"vi": "🔄 Làm mới KPI", "en": "🔄 Refresh KPI"},
    "web_dash_kpi_orders_7d": {"vi": "{orders} đơn • 7 ngày: {rev7d}", "en": "{orders} orders • 7d: {rev7d}"},
    "web_dash_kpi_total": {"vi": "Tổng tích lũy: {total}", "en": "Lifetime total: {total}"},
    "web_dash_kpi_wallets": {"vi": "Tổng ví khách: {wallets}", "en": "User wallets: {wallets}"},
    "web_dash_kpi_users_meta": {"vi": "+{today} hôm nay • {products} sản phẩm", "en": "+{today} today • {products} products"},
    "web_dash_kpi_pending_meta": {
        "vi": "{orders} đơn • {deps} nạp • {tickets} ticket",
        "en": "{orders} orders • {deps} top-ups • {tickets} tickets",
    },
    "web_dash_chart_title": {
        "vi": "📈 Biểu đồ doanh thu & số đơn 14 ngày gần nhất",
        "en": "📈 14-Day Revenue & Orders Chart",
    },
    "web_dash_chart_hint": {
        "vi": "Di chuột vào cột để xem chi tiết",
        "en": "Hover over bars for details",
    },
    "web_dash_low_stock_title": {
        "vi": "⚠️ Cảnh báo kho số sắp hết (≤ 5)",
        "en": "⚠️ Low Digital Stock Alert (≤ 5)",
    },
    "web_dash_restock_btn": {"vi": "Nạp kho", "en": "Restock"},
    "web_dash_restock_short": {"vi": "+ Nạp", "en": "+ Add"},
    "web_dash_col_product": {"vi": "Sản phẩm", "en": "Product"},
    "web_dash_col_stock": {"vi": "Tồn kho", "en": "Stock"},
    "web_dash_stock_ok": {
        "vi": "✅ Tất cả sản phẩm giao tự động đều đủ tồn kho.",
        "en": "✅ All auto-delivery products have healthy stock.",
    },
    "web_dash_top_products": {"vi": "🏆 Top sản phẩm bán chạy", "en": "🏆 Top Selling Products"},
    "web_dash_no_orders": {"vi": "Chưa có đơn hàng nào.", "en": "No orders yet."},
    "web_dash_recent_orders": {"vi": "🧾 Đơn hàng gần đây", "en": "🧾 Recent Orders"},
    "web_dash_col_order_code": {"vi": "Mã đơn", "en": "Order Code"},
    "web_dash_col_total": {"vi": "Tổng", "en": "Total"},
    "web_dash_pending_deps": {"vi": "💳 Lệnh nạp tiền đang chờ", "en": "💳 Pending Top-up Requests"},
    "web_dash_manage_deps": {"vi": "Quản lý nạp", "en": "Manage Top-ups"},
    "web_dash_col_dep_code": {"vi": "Mã nạp", "en": "Code"},
    "web_dash_col_quick_approve": {"vi": "Duyệt nhanh", "en": "Quick Approve"},
    "web_dash_btn_approve_short": {"vi": "✓ Duyệt", "en": "✓ Approve"},
    "web_dash_no_pending_deps": {
        "vi": "Không có lệnh nạp chờ duyệt.",
        "en": "No pending top-up requests.",
    },

    # --- Products & Categories ---
    "web_prod_title": {"vi": "Sản phẩm & Danh mục", "en": "Products & Categories"},
    "web_prod_sub": {
        "vi": "Quản lý cả sản phẩm số giao tự động (có kho) lẫn dịch vụ / đơn đặt xử lý thủ công",
        "en": "Manage instant digital auto-delivery products and manual on-demand services",
    },
    "web_cat_add_title": {"vi": "📂 Thêm danh mục mới", "en": "📂 Add New Category"},
    "web_cat_edit_title": {"vi": "✏️ Chỉnh sửa danh mục", "en": "✏️ Edit Category"},
    "web_cat_emoji": {"vi": "Icon Emoji", "en": "Icon Emoji"},
    "web_cat_name": {"vi": "Tên danh mục", "en": "Category Name"},
    "web_cat_name_ph": {"vi": "VD: Tài khoản AI & Key", "en": "e.g. AI Accounts & Keys"},
    "web_cat_sort": {"vi": "Thứ tự", "en": "Sort Order"},
    "web_cat_desc": {"vi": "Mô tả ngắn", "en": "Short Description"},
    "web_cat_desc_ph": {"vi": "Giao tự động 24/7...", "en": "24/7 instant delivery..."},
    "web_cat_create_btn": {"vi": "➕ Tạo danh mục", "en": "➕ Create Category"},
    "web_cat_col_name": {"vi": "Danh mục", "en": "Category"},
    "web_cat_col_count": {"vi": "Số SP", "en": "Items"},
    "web_cat_empty": {"vi": "Chưa có danh mục nào.", "en": "No categories yet."},
    "web_cat_confirm_delete": {
        "vi": "Xóa danh mục và toàn bộ sản phẩm bên trong?",
        "en": "Delete this category and all products inside it?",
    },
    "web_prod_add_title": {"vi": "📦 Thêm sản phẩm mới", "en": "📦 Add New Product"},
    "web_prod_edit_title": {"vi": "✏️ Chỉnh sửa sản phẩm", "en": "✏️ Edit Product"},
    "web_prod_category": {"vi": "Danh mục", "en": "Category"},
    "web_prod_delivery_type": {"vi": "Hình thức giao hàng", "en": "Delivery Type"},
    "web_prod_type_digital": {"vi": "⚡ Sản phẩm số giao tự động", "en": "⚡ Instant Digital Auto-Delivery"},
    "web_prod_type_manual": {"vi": "🛠️ Dịch vụ / Giao thủ công", "en": "🛠️ Manual / On-Demand Service"},
    "web_prod_pill_auto": {"vi": "⚡ Tự động", "en": "⚡ Auto"},
    "web_prod_pill_manual": {"vi": "🛠️ Thủ công", "en": "🛠️ Manual"},
    "web_prod_name": {"vi": "Tên sản phẩm", "en": "Product Name"},
    "web_prod_name_ph": {
        "vi": "VD: ChatGPT Plus 1 tháng / Tăng 1000 Follow",
        "en": "e.g. ChatGPT Plus 1 Month / Custom Service",
    },
    "web_prod_price": {"vi": "Giá bán (VNĐ)", "en": "Price (VND)"},
    "web_prod_orig_price": {"vi": "Giá gốc gạch ngang (tùy chọn)", "en": "Original Price (optional)"},
    "web_prod_min_qty": {"vi": "SL tối thiểu", "en": "Min Qty"},
    "web_prod_max_qty": {"vi": "SL tối đa", "en": "Max Qty"},
    "web_prod_desc": {"vi": "Mô tả sản phẩm", "en": "Product Description"},
    "web_prod_desc_ph": {
        "vi": "Thông tin chi tiết, hướng dẫn sử dụng...",
        "en": "Detailed specifications, usage instructions...",
    },
    "web_prod_input_prompt": {
        "vi": "Câu nhắc nhập thông tin (Dịch vụ / Thủ công)",
        "en": "Customer Input Prompt (Manual Service)",
    },
    "web_prod_input_prompt_ph": {
        "vi": "VD: Nhập email cần nâng cấp hoặc SĐT & địa chỉ",
        "en": "e.g. Enter account email or target link",
    },
    "web_prod_warranty": {"vi": "Ghi chú bảo hành", "en": "Warranty Note"},
    "web_prod_warranty_ph": {
        "vi": "VD: Bảo hành full thời gian sử dụng",
        "en": "e.g. Full warranty for subscription period",
    },
    "web_prod_image": {
        "vi": "Link ảnh minh họa / Telegram file_id (tùy chọn)",
        "en": "Image URL / Telegram file_id (optional)",
    },
    "web_prod_create_btn": {"vi": "➕ Thêm sản phẩm", "en": "➕ Add Product"},
    "web_prod_list_title": {"vi": "📋 Danh sách sản phẩm", "en": "📋 Product Catalog"},
    "web_prod_search_ph": {"vi": "Tìm nhanh theo tên sản phẩm...", "en": "Search products by name..."},
    "web_prod_all_cats": {"vi": "Tất cả danh mục", "en": "All categories"},
    "web_prod_all_types": {"vi": "Tất cả hình thức", "en": "All types"},
    "web_prod_col_price": {"vi": "Giá", "en": "Price"},
    "web_prod_col_stock_sold": {"vi": "Kho / Đã bán", "en": "Stock / Sold"},
    "web_prod_lbl_stock": {"vi": "Kho:", "en": "Stock:"},
    "web_prod_lbl_sold": {"vi": "Bán:", "en": "Sold:"},
    "web_prod_selling": {"vi": "Đang bán", "en": "Selling"},
    "web_prod_hidden": {"vi": "Đang ẩn", "en": "Hidden"},
    "web_prod_btn_stock": {"vi": "📥 Kho", "en": "📥 Stock"},
    "web_prod_btn_hide": {"vi": "Ẩn", "en": "Hide"},
    "web_prod_btn_show": {"vi": "Hiện", "en": "Show"},
    "web_prod_empty": {"vi": "Chưa có sản phẩm nào.", "en": "No products yet."},
    "web_prod_no_match": {"vi": "Không có sản phẩm khớp bộ lọc.", "en": "No products match your filter."},
    "web_prod_confirm_delete": {"vi": "Xóa sản phẩm này?", "en": "Delete this product?"},
    "web_prod_btn_tiers": {"vi": "🏷️ Giá sỉ", "en": "🏷️ Tiers"},
    "web_prod_tiers_modal_title": {
        "vi": "🏷️ Bậc giá sỉ (Wholesale Price Tiers)",
        "en": "🏷️ Wholesale Price Tiers",
    },
    "web_prod_tiers_label": {
        "vi": "Danh sách bậc giá (mỗi dòng: SL:Đơn_giá hoặc SL=Đơn_giá)",
        "en": "Price tiers (one per line: min_qty:unit_price or min_qty=unit_price)",
    },
    "web_prod_tiers_hint": {
        "vi": "Số lượng tối thiểu ≥ 2, đơn giá > 0. Để trống và lưu để xóa toàn bộ bậc giá sỉ.",
        "en": "Minimum quantity ≥ 2, unit price > 0. Leave blank and save to clear all tiers.",
    },
    "web_prod_tiers_ph": {
        "vi": "3:45000\n10:40000\n50=35000",
        "en": "3:45000\n10:40000\n50=35000",
    },

    # --- Stock ---
    "web_stock_title": {"vi": "Kho hàng số", "en": "Digital Inventory"},
    "web_stock_heading": {"vi": "Kho hàng số (Digital Inventory)", "en": "Digital Inventory"},
    "web_stock_sub": {
        "vi": "Nạp tài khoản / key / mã kích hoạt hàng loạt — tự động lọc trùng và xuất kho tức thì khi khách mua",
        "en": "Bulk import accounts, license keys, or codes — auto-deduplicated for instant checkout delivery",
    },
    "web_stock_import_title": {"vi": "📥 Nhập kho hàng loạt", "en": "📥 Bulk Stock Import"},
    "web_stock_select_prod": {"vi": "Chọn sản phẩm giao tự động", "en": "Select Auto-Delivery Product"},
    "web_stock_left": {"vi": "Còn {n}", "en": "{n} left"},
    "web_stock_upload_file": {
        "vi": "Hoặc tải lên file .txt (mỗi dòng 1 mục)",
        "en": "Or upload a .txt/.csv file (1 item per line)",
    },
    "web_stock_paste_lines": {
        "vi": "Dán danh sách tài khoản / key (mỗi dòng 1 sản phẩm)",
        "en": "Paste accounts / license keys (1 item per line)",
    },
    "web_stock_import_btn": {"vi": "⚡ Nạp vào kho", "en": "⚡ Import Stock"},
    "web_stock_list_title": {"vi": "🔑 Danh sách kho ({total} mục)", "en": "🔑 Stock Items ({total} total)"},
    "web_stock_all_prods": {"vi": "Tất cả sản phẩm", "en": "All products"},
    "web_stock_st_avail": {"vi": "Chưa bán", "en": "Available"},
    "web_stock_st_sold": {"vi": "Đã bán", "en": "Sold"},
    "web_stock_clear_btn": {
        "vi": "🧹 Xóa toàn bộ kho chưa bán của SP #{pid}",
        "en": "🧹 Clear all unsold stock for Product #{pid}",
    },
    "web_stock_clear_confirm": {
        "vi": "Xóa toàn bộ hàng CHƯA BÁN của sản phẩm này?",
        "en": "Delete ALL unsold stock items for this product?",
    },
    "web_stock_col_content": {"vi": "Nội dung", "en": "Payload Content"},
    "web_stock_ready": {"vi": "Sẵn sàng", "en": "Available"},
    "web_stock_sold_order": {"vi": "Đã bán (Đơn #{oid})", "en": "Sold (Order #{oid})"},
    "web_stock_empty": {"vi": "Kho chưa có dữ liệu khớp bộ lọc.", "en": "No stock items match your filter."},

    # --- Orders ---
    "web_orders_title": {"vi": "Đơn hàng", "en": "Orders"},
    "web_orders_heading": {"vi": "Quản lý Đơn hàng ({total})", "en": "Order Management ({total})"},
    "web_orders_sub": {
        "vi": "Xem chi tiết hàng số đã giao, bàn giao đơn thủ công / dịch vụ (gửi thẳng Telegram) hoặc hoàn tiền về ví",
        "en": "Inspect delivered digital payloads, fulfill manual service orders via Telegram, or issue wallet refunds",
    },
    "web_orders_search_ph": {
        "vi": "Tìm mã đơn, @username, tên...",
        "en": "Search order code, @username, name...",
    },
    "web_orders_filter_btn": {"vi": "Lọc đơn", "en": "Filter Orders"},
    "web_orders_col_code_time": {"vi": "Mã đơn / Thời gian", "en": "Order Code / Time"},
    "web_orders_col_items_notes": {"vi": "Sản phẩm & Ghi chú", "en": "Items & Notes"},
    "web_orders_col_payment": {"vi": "Thanh toán", "en": "Payment"},
    "web_orders_col_fulfill": {"vi": "Xử lý / Bàn giao", "en": "Fulfillment / Actions"},
    "web_orders_customer_note": {"vi": "📝 Khách gửi:", "en": "📝 Customer Note:"},
    "web_orders_delivery_note": {"vi": "📦 Đã giao:", "en": "📦 Delivered:"},
    "web_orders_discount_tag": {"vi": "Giảm {amt} ({code})", "en": "Saved {amt} ({code})"},
    "web_orders_payload_toggle": {
        "vi": "🔑 Nội dung số đã giao ({lines} dòng)",
        "en": "🔑 Delivered Payload ({lines} line(s))",
    },
    "web_orders_copy_payload": {"vi": "📋 Copy nội dung", "en": "📋 Copy Payload"},
    "web_orders_btn_process": {"vi": "⚙️ Nhận xử lý", "en": "⚙️ Mark Processing"},
    "web_orders_fulfill_ph": {
        "vi": "Nhập kết quả giao cho khách...",
        "en": "Enter delivery result for customer...",
    },
    "web_orders_btn_fulfill": {"vi": "✅ Giao kết quả & Báo khách", "en": "✅ Deliver & Notify"},
    "web_orders_refund_default": {"vi": "Hoàn tiền đơn hàng", "en": "Order refund"},
    "web_orders_refund_ph": {"vi": "Lý do hoàn tiền...", "en": "Refund reason..."},
    "web_orders_btn_refund": {"vi": "↩️ Hoàn tiền", "en": "↩️ Refund"},
    "web_orders_confirm_refund": {
        "vi": "Hoàn tiền đơn {code} về ví khách?",
        "en": "Refund order {code} back to customer wallet?",
    },

    # --- Deposits & Ledgers ---
    "web_deps_title": {"vi": "Nạp tiền & Sổ cái", "en": "Top-ups & Ledgers"},
    "web_deps_heading": {"vi": "Nạp tiền VietQR & Sổ cái Kiểm toán", "en": "VietQR Top-ups & Audit Ledgers"},
    "web_deps_sub": {
        "vi": "Duyệt tay dự phòng (đẩy thông báo Telegram tự động), kiểm tra webhook SePay / PayOS / Casso và sổ cái Ví / Điểm thưởng",
        "en": "Manual top-up approval with Telegram alerts, webhook tracking, and Wallet / Points audit ledgers",
    },
    "web_deps_tab_all": {"vi": "📋 Tất cả", "en": "📋 All Sections"},
    "web_deps_tab_deposits": {"vi": "💳 Lệnh nạp ({n})", "en": "💳 Top-ups ({n})"},
    "web_deps_tab_wallet": {"vi": "📒 Sổ cái Ví ({n})", "en": "📒 Wallet Ledger ({n})"},
    "web_deps_tab_points": {"vi": "🌟 Sổ cái Điểm ({n})", "en": "🌟 Points Ledger ({n})"},
    "web_deps_list_title": {"vi": "💳 Danh sách lệnh nạp tiền ({total})", "en": "💳 Top-up Requests ({total})"},
    "web_deps_col_channel": {"vi": "Kênh / TxID / Biên lai", "en": "Channel / TxID / Receipt"},
    "web_deps_created_amt": {"vi": "Tạo: {amt}", "en": "Requested: {amt}"},
    "web_deps_receipt_badge": {"vi": "📸 Có ảnh bill Telegram", "en": "📸 Telegram Receipt"},
    "web_deps_actual_ph": {"vi": "Thực nhận ({amt})", "en": "Actual ({amt})"},
    "web_deps_btn_approve": {"vi": "✅ Duyệt", "en": "✅ Approve"},
    "web_deps_reject_reason_ph": {"vi": "Lý do từ chối...", "en": "Rejection reason..."},
    "web_deps_reject_default": {
        "vi": "Không khớp giao dịch ngân hàng",
        "en": "Bank transfer not matched",
    },
    "web_deps_btn_reject": {"vi": "❌ Từ chối", "en": "❌ Reject"},
    "web_deps_empty": {"vi": "Chưa có giao dịch nạp tiền nào.", "en": "No top-up requests yet."},
    "web_wallet_ledger_title": {
        "vi": "📒 Sổ cái biến động số dư gần nhất (Wallet Ledger)",
        "en": "📒 Recent Wallet Audit Ledger",
    },
    "web_ledger_col_user": {"vi": "Khách hàng", "en": "User"},
    "web_ledger_col_change": {"vi": "Biến động", "en": "Delta"},
    "web_ledger_col_before_after": {"vi": "Trước → Sau", "en": "Before → After"},
    "web_wallet_ledger_empty": {"vi": "Chưa có giao dịch sổ cái nào.", "en": "No wallet transactions yet."},
    "web_points_ledger_title": {
        "vi": "🌟 Sổ cái Điểm thưởng CTV gần nhất (Points Ledger)",
        "en": "🌟 Recent Reward Points Audit Ledger",
    },
    "web_points_col_delta": {"vi": "Điểm (+/-)", "en": "Points (+/-)"},
    "web_points_unit": {"vi": "điểm", "en": "pts"},
    "web_points_ledger_empty": {"vi": "Chưa có biến động điểm thưởng nào.", "en": "No point transactions yet."},

    # --- Users ---
    "web_users_title": {"vi": "Khách hàng", "en": "Customers"},
    "web_users_heading": {"vi": "Quản lý Khách hàng ({total})", "en": "Customer Management ({total})"},
    "web_users_sub": {
        "vi": "Tra cứu chi tiết khách hàng, lịch sử đơn/ví/điểm, điều chỉnh số dư và khóa tài khoản vi phạm",
        "en": "Inspect customer profiles, orders, wallet & points ledgers, adjust balances, and manage access",
    },
    "web_users_search_ph": {
        "vi": "Tìm tên, @username, Telegram ID...",
        "en": "Search name, @username, Telegram ID...",
    },
    "web_users_col_id_tg": {"vi": "ID / TG", "en": "ID / TG"},
    "web_users_col_wallet_pts": {"vi": "Ví / Điểm thưởng", "en": "Wallet / Points"},
    "web_users_col_stats": {"vi": "Thống kê", "en": "Stats"},
    "web_users_col_adjust": {"vi": "Điều chỉnh Ví / Điểm", "en": "Adjust Wallet / Points"},
    "web_users_col_access": {"vi": "Chi tiết / Khóa", "en": "Inspect / Ban"},
    "web_users_lbl_dep": {"vi": "Nạp:", "en": "In:"},
    "web_users_lbl_spent": {"vi": "Chi:", "en": "Spent:"},
    "web_users_lbl_earned_pts": {"vi": "Tích:", "en": "Earned:"},
    "web_users_banned": {"vi": "Bị khóa", "en": "Banned"},
    "web_users_bal_ph": {"vi": "+50000 VNĐ", "en": "+50000 VND"},
    "web_users_bal_reason_ph": {"vi": "Lý do ví...", "en": "Wallet reason..."},
    "web_users_btn_wallet": {"vi": "Ví", "en": "Wallet"},
    "web_users_pts_ph": {"vi": "+10 / -5 điểm", "en": "+10 / -5 pts"},
    "web_users_pts_reason_ph": {"vi": "Lý do điểm...", "en": "Points reason..."},
    "web_users_btn_points": {"vi": "Điểm", "en": "Points"},
    "web_users_btn_detail": {"vi": "🔍 Chi tiết", "en": "🔍 Detail"},
    "web_users_btn_ban": {"vi": "Khóa", "en": "Ban"},
    "web_users_btn_unban": {"vi": "Mở khóa", "en": "Unban"},
    "web_users_empty": {"vi": "Chưa có khách hàng nào.", "en": "No customers found."},
    "web_users_modal_title": {"vi": "👤 Hồ sơ chi tiết khách hàng", "en": "👤 Customer Detail Profile"},
    "web_users_referrals": {"vi": "Số người đã giới thiệu", "en": "Referrals"},
    "web_users_recent_orders": {"vi": "Đơn hàng gần đây", "en": "Recent Orders"},
    "web_users_recent_wallet": {"vi": "Biến động ví gần đây", "en": "Recent Wallet Transactions"},
    "web_users_recent_points": {"vi": "Biến động điểm gần đây", "en": "Recent Point Transactions"},
    "web_users_no_data": {"vi": "Chưa có dữ liệu.", "en": "No records yet."},

    # --- Coupons ---
    "web_coupons_title": {"vi": "Mã giảm giá", "en": "Coupons"},
    "web_coupons_heading": {"vi": "Mã giảm giá (Coupons)", "en": "Discount Coupons"},
    "web_coupons_sub": {
        "vi": "Tạo voucher giảm theo % hoặc tiền mặt, kiểm soát lượt dùng và giá trị đơn tối thiểu",
        "en": "Create percentage or fixed-amount promo codes with usage caps and minimum order thresholds",
    },
    "web_coupons_add_title": {"vi": "➕ Tạo mã giảm giá mới", "en": "➕ Create New Coupon"},
    "web_coupons_code": {"vi": "Mã Code", "en": "Coupon Code"},
    "web_coupons_code_ph": {"vi": "VD: SALE20", "en": "e.g. SALE20"},
    "web_coupons_type": {"vi": "Loại giảm", "en": "Discount Type"},
    "web_coupons_type_percent": {"vi": "Theo phần trăm (%)", "en": "Percentage (%)"},
    "web_coupons_type_fixed": {"vi": "Số tiền cố định (VNĐ)", "en": "Fixed Amount (VND)"},
    "web_coupons_value": {"vi": "Giá trị giảm", "en": "Discount Value"},
    "web_coupons_value_ph": {"vi": "10 hoặc 20000", "en": "10 or 20000"},
    "web_coupons_max_disc": {"vi": "Giảm tối đa (VNĐ, tùy chọn)", "en": "Max Discount (VND, optional)"},
    "web_coupons_min_order": {"vi": "Đơn tối thiểu (VNĐ)", "en": "Min Order Amount (VND)"},
    "web_coupons_max_uses": {"vi": "Tổng lượt dùng (trống = ∞)", "en": "Total Usage Limit (blank = ∞)"},
    "web_coupons_per_user": {"vi": "Giới hạn / mỗi khách", "en": "Limit per Customer"},
    "web_coupons_create_btn": {"vi": "🎟️ Tạo mã giảm giá", "en": "🎟️ Create Coupon"},
    "web_coupons_list_title": {"vi": "📋 Danh sách mã giảm giá", "en": "📋 Coupon List"},
    "web_coupons_col_disc": {"vi": "Mức giảm", "en": "Discount"},
    "web_coupons_col_used": {"vi": "Đã dùng", "en": "Used"},
    "web_coupons_max_cap": {"vi": "tối đa {amt}", "en": "max {amt}"},
    "web_coupons_enabled": {"vi": "Đang bật", "en": "Enabled"},
    "web_coupons_disabled": {"vi": "Đã tắt", "en": "Disabled"},
    "web_coupons_btn_off": {"vi": "Tắt", "en": "Disable"},
    "web_coupons_btn_on": {"vi": "Bật", "en": "Enable"},
    "web_coupons_empty": {"vi": "Chưa có mã giảm giá nào.", "en": "No coupons created yet."},

    # --- Prepaid Gift Codes ---
    "web_gc_section_title": {
        "vi": "🎁 Mã quà tặng trả trước (Prepaid Gift Codes)",
        "en": "🎁 Prepaid Gift Codes",
    },
    "web_gc_section_sub": {
        "vi": "Tạo hàng loạt mã nạp ví hoặc cộng điểm dùng 1 lần — khách đổi bằng lệnh /redeem trên Bot",
        "en": "Batch generate one-time wallet balance or reward point gift codes — redeemed via /redeem on Bot",
    },
    "web_gc_batch_title": {"vi": "✨ Tạo hàng loạt Gift Code", "en": "✨ Batch Generate Gift Codes"},
    "web_gc_count": {"vi": "Số lượng mã (1–100)", "en": "Quantity (1–100)"},
    "web_gc_reward_type": {"vi": "Loại phần thưởng", "en": "Reward Type"},
    "web_gc_type_balance": {"vi": "💰 Cộng số dư Ví (VNĐ)", "en": "💰 Wallet Balance (VND)"},
    "web_gc_type_points": {"vi": "🌟 Cộng Điểm thưởng", "en": "🌟 Reward Points"},
    "web_gc_reward_value": {"vi": "Giá trị phần thưởng", "en": "Reward Value"},
    "web_gc_reward_value_ph": {"vi": "VD: 50000 hoặc 25", "en": "e.g. 50000 or 25"},
    "web_gc_prefix": {"vi": "Tiền tố mã (Prefix)", "en": "Code Prefix"},
    "web_gc_expires_days": {
        "vi": "Hết hạn sau (ngày, trống = ∞)",
        "en": "Expires in (days, blank = ∞)",
    },
    "web_gc_note": {"vi": "Ghi chú chiến dịch (tùy chọn)", "en": "Campaign Note (optional)"},
    "web_gc_note_ph": {"vi": "VD: Quà tri ân VIP", "en": "e.g. VIP appreciation drop"},
    "web_gc_create_btn": {"vi": "🎁 Tạo Gift Codes", "en": "🎁 Generate Gift Codes"},
    "web_gc_list_title": {"vi": "📋 Danh sách Gift Codes ({n})", "en": "📋 Gift Codes ({n})"},
    "web_gc_filter_all": {"vi": "Tất cả", "en": "All"},
    "web_gc_filter_active": {"vi": "🟢 Đang hoạt động", "en": "🟢 Active"},
    "web_gc_filter_redeemed": {"vi": "🔵 Đã đổi", "en": "🔵 Redeemed"},
    "web_gc_col_code": {"vi": "Mã Gift Code", "en": "Gift Code"},
    "web_gc_col_reward": {"vi": "Phần thưởng", "en": "Reward"},
    "web_gc_col_redeemed_by": {"vi": "Người đổi / Thời gian", "en": "Redeemed By / Time"},
    "web_gc_col_expires": {"vi": "Hạn dùng", "en": "Expires"},
    "web_gc_col_note": {"vi": "Ghi chú", "en": "Note"},
    "web_gc_status_active": {"vi": "Khả dụng", "en": "Active"},
    "web_gc_status_redeemed": {"vi": "Đã đổi", "en": "Redeemed"},
    "web_gc_status_disabled": {"vi": "Đã vô hiệu hóa", "en": "Disabled"},
    "web_gc_status_expired": {"vi": "Hết hạn", "en": "Expired"},
    "web_gc_badge_balance": {"vi": "Ví", "en": "Balance"},
    "web_gc_badge_points": {"vi": "Điểm", "en": "Points"},
    "web_gc_btn_disable": {"vi": "Khóa mã", "en": "Disable"},
    "web_gc_confirm_disable": {
        "vi": "Vô hiệu hóa mã quà tặng {code}?",
        "en": "Disable gift code {code}?",
    },
    "web_gc_empty": {
        "vi": "Chưa có mã quà tặng nào khớp bộ lọc.",
        "en": "No gift codes match this filter.",
    },

    # --- Tickets ---
    "web_tickets_title": {"vi": "Hỗ trợ & Bảo hành", "en": "Support & Warranty"},
    "web_tickets_heading": {"vi": "Ticket Hỗ trợ & Bảo hành", "en": "Support & Warranty Tickets"},
    "web_tickets_sub": {
        "vi": "Trả lời ticket ngay từ trình duyệt — tin nhắn tự động đẩy thẳng về Telegram khách hàng",
        "en": "Reply to tickets from the dashboard — messages are pushed instantly to customer Telegram",
    },
    "web_tickets_filter_open": {"vi": "🟡 Đang mở", "en": "🟡 Open"},
    "web_tickets_filter_answered": {"vi": "🔵 Đã trả lời", "en": "🔵 Answered"},
    "web_tickets_filter_closed": {"vi": "⚫ Đã đóng", "en": "⚫ Closed"},
    "web_tickets_meta": {"vi": "Khách: {user} • Cập nhật: {dt}", "en": "Customer: {user} • Updated: {dt}"},
    "web_tickets_btn_close": {"vi": "🔒 Đóng", "en": "🔒 Close"},
    "web_tickets_sender_admin": {"vi": "🛡️ Admin", "en": "🛡️ Admin"},
    "web_tickets_sender_user": {"vi": "👤 Khách", "en": "👤 Customer"},
    "web_tickets_reply_ph": {
        "vi": "Nhập phản hồi gửi tới Telegram của khách...",
        "en": "Type a reply to push to the customer's Telegram...",
    },
    "web_tickets_btn_reply": {"vi": "📤 Gửi trả lời", "en": "📤 Send Reply"},
    "web_tickets_empty": {"vi": "Không có ticket nào khớp bộ lọc.", "en": "No tickets match your filter."},

    # --- Settings & Operational Health ---
    "web_settings_title": {"vi": "Cài đặt & Broadcast", "en": "Settings & Broadcast"},
    "web_settings_heading": {"vi": "Cài đặt Shop, Thanh toán & Hệ thống", "en": "Shop Settings, Payments & System Health"},
    "web_settings_sub": {
        "vi": "Chỉnh sửa thông tin cửa hàng, VietQR, điểm thưởng, giám sát trạng thái Bot và gửi Broadcast",
        "en": "Configure storefront, VietQR, rewards, monitor live Bot health, and send Telegram broadcasts",
    },
    "web_settings_shop_card": {"vi": "⚙️ Cấu hình Shop & VietQR", "en": "⚙️ Store & VietQR Configuration"},
    "web_settings_shop_name": {"vi": "Tên cửa hàng", "en": "Shop Name"},
    "web_settings_support_user": {"vi": "Username hỗ trợ (không có @)", "en": "Support Username (without @)"},
    "web_settings_welcome": {
        "vi": "Lời chào /start (hỗ trợ HTML & biến {shop_name})",
        "en": "/start Welcome Message (HTML & {shop_name} supported)",
    },
    "web_settings_banner": {
        "vi": "Banner thông báo nổi bật (để trống nếu tắt)",
        "en": "Announcement Banner (leave blank to hide)",
    },
    "web_settings_banner_ph": {
        "vi": "VD: Khuyến mãi giảm 15% nhập mã SALE15!",
        "en": "e.g. Flash sale 15% off with code SALE15!",
    },
    "web_settings_bank_id": {
        "vi": "Mã Ngân hàng VietQR (MB, VCB, TCB, ACB...)",
        "en": "VietQR Bank ID (MB, VCB, TCB, ACB...)",
    },
    "web_settings_bank_no": {"vi": "Số tài khoản nhận tiền", "en": "Bank Account Number"},
    "web_settings_bank_name": {"vi": "Tên chủ tài khoản", "en": "Account Holder Name"},
    "web_settings_prefix": {"vi": "Tiền tố nội dung CK (VD: NAP)", "en": "Transfer Memo Prefix (e.g. NAP)"},
    "web_settings_min_dep": {"vi": "Nạp tối thiểu (VNĐ)", "en": "Minimum Top-up (VND)"},
    "web_settings_ref_signup": {
        "vi": "🌟 Điểm thưởng mời /start (0 = tắt)",
        "en": "🌟 Referral /start Signup Points (0 = off)",
    },
    "web_settings_ref_order": {
        "vi": "🛍️ Mỗi X VNĐ đơn F1 = +1 điểm (0 = tắt)",
        "en": "🛍️ VND Spent per +1 Referral Point (0 = off)",
    },
    "web_settings_pt_rate": {"vi": "💱 Quy đổi: 1 điểm = ? VNĐ", "en": "💱 Redemption Rate: 1 pt = ? VND"},
    "web_settings_min_redeem": {"vi": "🎯 Số điểm tối thiểu để đổi Ví", "en": "🎯 Minimum Points to Redeem"},
    "web_settings_force_sub": {
        "vi": "Kênh bắt buộc tham gia (VD: @mychannel, trống = tắt)",
        "en": "Force-Subscribe Channel (e.g. @mychannel, blank = off)",
    },
    "web_settings_maint": {
        "vi": "Chế độ bảo trì (Admin vẫn vào được)",
        "en": "Maintenance Mode (Admins keep access)",
    },
    "web_settings_maint_off": {"vi": "🟢 Đang hoạt động", "en": "🟢 Online / Active"},
    "web_settings_maint_on": {"vi": "🔧 Bật bảo trì", "en": "🔧 Maintenance Enabled"},
    "web_settings_save_btn": {"vi": "💾 Lưu cấu hình", "en": "💾 Save Configuration"},

    # System Health Card
    "web_health_title": {"vi": "🩺 Trạng thái Hệ thống & Kết nối Bot", "en": "🩺 System Status & Operational Health"},
    "web_health_bot": {"vi": "Telegram Bot", "en": "Telegram Bot"},
    "web_health_bot_active": {"vi": "🟢 Đang kết nối", "en": "🟢 Connected"},
    "web_health_bot_skipped": {"vi": "🟡 Chưa kết nối / Skipped", "en": "🟡 Offline / Skipped"},
    "web_health_mode": {"vi": "Chế độ Bot", "en": "Bot Mode"},
    "web_health_db": {"vi": "Cơ sở dữ liệu", "en": "Database Engine"},
    "web_health_admins": {"vi": "Admin IDs cấu hình", "en": "Configured Admin IDs"},
    "web_health_records": {"vi": "Tổng bản ghi cơ sở dữ liệu", "en": "Database Record Counts"},
    "web_health_rec_users": {"vi": "Khách", "en": "Users"},
    "web_health_rec_products": {"vi": "Sản phẩm", "en": "Products"},
    "web_health_rec_stock": {"vi": "Kho sẵn", "en": "Avail. Stock"},
    "web_health_rec_orders": {"vi": "Đơn hàng", "en": "Orders"},
    "web_health_rec_deposits": {"vi": "Lệnh nạp", "en": "Deposits"},
    "web_health_rec_tickets": {"vi": "Ticket", "en": "Tickets"},
    "web_health_test_notify_btn": {
        "vi": "🔔 Gửi Ping Kiểm Tra Tới Admin Telegram",
        "en": "🔔 Send Test Ping to Admin Telegram",
    },

    # Webhooks, Broadcast & Backup
    "web_webhooks_title": {"vi": "🔗 Webhook Thanh toán tự động", "en": "🔗 Automatic Payment Webhooks"},
    "web_webhooks_desc": {
        "vi": "Dán URL tương ứng vào cổng thanh toán và cấu hình khóa bí mật trong file .env trên VPS:",
        "en": "Paste the matching webhook URL into your payment gateway and configure secret keys in .env:",
    },
    "web_wh_key_set": {"vi": "Đã cấu hình Key", "en": "Key Configured"},
    "web_wh_key_missing": {"vi": "Chưa đặt Key", "en": "Not Set"},
    "web_wh_checksum_set": {"vi": "Đã cấu hình Checksum", "en": "Checksum Set"},
    "web_wh_token_set": {"vi": "Đã cấu hình Token", "en": "Token Set"},
    "web_wh_token_missing": {"vi": "Chưa đặt Token", "en": "Not Set"},
    "web_broadcast_title": {"vi": "📣 Broadcast tới toàn bộ khách", "en": "📣 Broadcast to All Customers"},
    "web_broadcast_confirm": {
        "vi": "Gửi tin nhắn này tới TẤT CẢ khách hàng trên Telegram?",
        "en": "Send this broadcast message to ALL Telegram customers?",
    },
    "web_broadcast_label": {
        "vi": "Nội dung thông báo (hỗ trợ HTML: <b>, <i>, <code>)",
        "en": "Broadcast HTML Content (supports <b>, <i>, <code>)",
    },
    "web_broadcast_ph": {
        "vi": "🔥 <b>FLASH SALE HÔM NAY!</b>\nNhập mã <code>SALE20</code> giảm ngay 20%...",
        "en": "🔥 <b>TODAY'S FLASH SALE!</b>\nUse code <code>SALE20</code> for 20% off...",
    },
    "web_broadcast_btn": {"vi": "📣 Gửi Broadcast ngay", "en": "📣 Send Broadcast Now"},
    "web_backup_title": {"vi": "💾 Sao lưu cơ sở dữ liệu", "en": "💾 Database Backup"},
    "web_backup_dl_btn": {
        "vi": "⬇️ Tải file shop_backup.db (WAL-safe)",
        "en": "⬇️ Download shop_backup.db (WAL-safe)",
    },

    # Telegram Mini App & Automated Ops Hub
    "web_miniapp_title": {
        "vi": "📱 Telegram Mini App Storefront",
        "en": "📱 Telegram Mini App Storefront",
    },
    "web_miniapp_https_ready": {"vi": "🟢 HTTPS Sẵn sàng", "en": "🟢 HTTPS Ready"},
    "web_miniapp_https_needed": {
        "vi": "🟡 Cần domain HTTPS công khai",
        "en": "🟡 Public HTTPS Domain Required",
    },
    "web_miniapp_url_label": {"vi": "Đường dẫn Mini App (/app)", "en": "Mini App URL (/app)"},
    "web_miniapp_open_btn": {"vi": "↗ Mở App", "en": "↗ Open App"},
    "web_miniapp_hint": {
        "vi": "Cấu hình trong @BotFather bằng lệnh /newapp hoặc /setmenubutton và đặt PUBLIC_BASE_URL=https://domain-cua-ban trong .env để kích hoạt nút Mini App trên Bot.",
        "en": "Configure in @BotFather with /newapp or /setmenubutton and set PUBLIC_BASE_URL=https://your-domain in .env to activate the Mini App button on the Bot.",
    },
    "web_ops_title": {
        "vi": "🛠️ Vận hành & Sao lưu Định kỳ (Ops & Backups)",
        "en": "🛠️ Operations & Rolling Backups",
    },
    "web_ops_sub": {
        "vi": "Chạy nhanh tác vụ bảo trì, gửi báo cáo doanh thu ngày tới Admin và quản lý sao lưu SQLite định kỳ",
        "en": "Trigger maintenance tasks, dispatch the daily revenue digest to Admins, and manage rolling SQLite backups",
    },
    "web_ops_btn_expire": {
        "vi": "🧹 Hết hạn lệnh nạp cũ (>30p)",
        "en": "🧹 Expire Stale Deposits (>30m)",
    },
    "web_ops_btn_backup": {
        "vi": "💾 Chạy Backup SQLite ngay",
        "en": "💾 Run SQLite Backup Now",
    },
    "web_ops_btn_digest": {
        "vi": "📊 Gửi Báo cáo Ngày tới Admin",
        "en": "📊 Send Daily Digest to Admins",
    },
    "web_ops_backups_list": {
        "vi": "📂 Bản sao lưu gần nhất (data/backups)",
        "en": "📂 Recent Rolling Backups (data/backups)",
    },
    "web_ops_backups_col_file": {"vi": "Tên file", "en": "Filename"},
    "web_ops_backups_col_size": {"vi": "Dung lượng", "en": "Size"},
    "web_ops_backups_col_mtime": {"vi": "Cập nhật", "en": "Modified"},
    "web_ops_backups_empty": {
        "vi": "Chưa có bản sao lưu định kỳ nào trong data/backups.",
        "en": "No rolling backup snapshots found in data/backups yet.",
    },

    # --- Flash Messages ---
    "flash_cat_created": {"vi": "Đã tạo danh mục '{name}'", "en": "Created category '{name}'"},
    "flash_cat_updated": {"vi": "Đã cập nhật danh mục #{cid}", "en": "Updated category #{cid}"},
    "flash_cat_deleted": {"vi": "Đã xóa danh mục", "en": "Deleted category"},
    "flash_prod_created": {"vi": "Đã thêm sản phẩm '{name}'", "en": "Added product '{name}'"},
    "flash_prod_updated": {"vi": "Đã cập nhật sản phẩm #{pid}", "en": "Updated product #{pid}"},
    "flash_prod_toggled": {"vi": "Đã đổi trạng thái sản phẩm #{pid}", "en": "Toggled product #{pid} status"},
    "flash_prod_deleted": {"vi": "Đã xóa sản phẩm #{pid}", "en": "Deleted product #{pid}"},
    "flash_stock_imported": {
        "vi": "Nhập kho xong: +{added} mới, {dups} trùng. Tổng khả dụng: {avail}",
        "en": "Import complete: +{added} added, {dups} duplicates. Available: {avail}",
    },
    "flash_stock_deleted": {"vi": "Đã xóa item kho #{sid}", "en": "Deleted stock item #{sid}"},
    "flash_stock_cleared": {"vi": "Đã xóa {n} mục chưa bán", "en": "Cleared {n} unsold items"},
    "flash_order_processing": {
        "vi": "Đã nhận xử lý đơn {code}",
        "en": "Marked order {code} as processing",
    },
    "flash_order_fulfilled": {
        "vi": "Đã bàn giao đơn {code} tới Telegram khách!",
        "en": "Delivered order {code} to customer Telegram!",
    },
    "flash_order_refunded": {
        "vi": "Đã hoàn tiền đơn {code} về ví khách",
        "en": "Refunded order {code} to customer wallet",
    },
    "flash_dep_already": {
        "vi": "Lệnh nạp này đã xử lý trước đó",
        "en": "This top-up request was already processed",
    },
    "flash_dep_approved": {
        "vi": "Đã duyệt {code} (+{amt})",
        "en": "Approved {code} (+{amt})",
    },
    "flash_dep_rejected": {"vi": "Đã từ chối lệnh {code}", "en": "Rejected top-up {code}"},
    "flash_user_bal_updated": {
        "vi": "Đã cập nhật số dư user #{uid} ({sign}{amt})",
        "en": "Updated user #{uid} balance ({sign}{amt})",
    },
    "flash_user_pts_updated": {
        "vi": "Đã cập nhật điểm user #{uid} ({sign}{delta} điểm → {total} điểm)",
        "en": "Updated user #{uid} points ({sign}{delta} pts → {total} pts)",
    },
    "flash_user_banned": {"vi": "Đã khóa user #{uid}", "en": "Banned user #{uid}"},
    "flash_user_unbanned": {"vi": "Đã mở khóa user #{uid}", "en": "Unbanned user #{uid}"},
    "flash_coupon_created": {"vi": "Đã tạo mã '{code}'", "en": "Created coupon '{code}'"},
    "flash_coupon_toggled": {"vi": "Đã đổi trạng thái mã giảm giá", "en": "Toggled coupon status"},
    "flash_coupon_deleted": {"vi": "Đã xóa mã giảm giá", "en": "Deleted coupon"},
    "flash_ticket_replied": {
        "vi": "Đã gửi phản hồi cho ticket {code}",
        "en": "Sent reply for ticket {code}",
    },
    "flash_ticket_closed": {"vi": "Đã đóng ticket {code}", "en": "Closed ticket {code}"},
    "flash_settings_saved": {"vi": "Đã lưu cấu hình cửa hàng!", "en": "Store settings saved!"},
    "flash_bot_offline": {
        "vi": "Bot Telegram chưa được kết nối (kiểm tra BOT_TOKEN)",
        "en": "Telegram Bot is not connected (check BOT_TOKEN)",
    },
    "flash_broadcast_done": {
        "vi": "Broadcast hoàn tất: gửi {sent}/{total} (chặn: {blocked}, lỗi: {failed})",
        "en": "Broadcast finished: sent {sent}/{total} (blocked: {blocked}, failed: {failed})",
    },
    "flash_backup_pg": {
        "vi": "Đang dùng PostgreSQL — dùng pg_dump trên VPS để sao lưu.",
        "en": "Using PostgreSQL — run pg_dump on your VPS to create a backup.",
    },
    "flash_test_notify_sent": {
        "vi": "Đã gửi ping kiểm tra tới Admin Telegram!",
        "en": "Test notification ping sent to Admin Telegram!",
    },
    "flash_test_notify_no_target": {
        "vi": "Chưa cấu hình ADMIN_IDS hoặc NOTIFY_CHAT_ID trong .env",
        "en": "No ADMIN_IDS or NOTIFY_CHAT_ID configured in .env",
    },
    "flash_invalid_input": {"vi": "Dữ liệu không hợp lệ: {err}", "en": "Invalid input: {err}"},
    "flash_prod_not_found": {
        "vi": "Không tìm thấy sản phẩm #{pid}",
        "en": "Product #{pid} not found",
    },
    "flash_tiers_saved": {
        "vi": "Đã lưu {count} bậc giá sỉ cho sản phẩm #{pid}",
        "en": "Saved {count} wholesale price tier(s) for product #{pid}",
    },
    "flash_tiers_cleared": {
        "vi": "Đã xóa toàn bộ bậc giá sỉ cho sản phẩm #{pid}",
        "en": "Cleared all wholesale price tiers for product #{pid}",
    },
    "flash_tiers_invalid_line": {
        "vi": "Dòng {line} sai định dạng bậc giá (dùng SL:Đơn_giá hoặc SL=Đơn_giá, VD: 3:45000)",
        "en": "Line {line} has invalid tier format (use min_qty:unit_price or min_qty=unit_price, e.g. 3:45000)",
    },
    "flash_tiers_min_qty": {
        "vi": "Dòng {line}: số lượng tối thiểu phải từ 2 trở lên",
        "en": "Line {line}: minimum quantity must be at least 2",
    },
    "flash_tiers_unit_price": {
        "vi": "Dòng {line}: đơn giá sỉ phải lớn hơn 0",
        "en": "Line {line}: unit price must be greater than 0",
    },
    "flash_tiers_duplicate_qty": {
        "vi": "Trùng mốc số lượng tối thiểu ({qty}) trong danh sách bậc giá",
        "en": "Duplicate minimum quantity ({qty}) in wholesale price tiers",
    },
    "flash_gc_batch_created": {
        "vi": "Đã tạo {count} Gift Code: {codes}",
        "en": "Generated {count} gift code(s): {codes}",
    },
    "flash_gc_disabled": {
        "vi": "Đã vô hiệu hóa Gift Code #{gid}",
        "en": "Disabled gift code #{gid}",
    },
    "flash_gc_not_found": {
        "vi": "Không tìm thấy Gift Code #{gid}",
        "en": "Gift code #{gid} not found",
    },
    "flash_gc_invalid_expires": {
        "vi": "Số ngày hết hạn phải là số nguyên dương (> 0)",
        "en": "Expiry days must be a positive integer (> 0)",
    },
    "flash_ops_expired_deposits": {
        "vi": "Đã chuyển hết hạn {count} lệnh nạp quá hạn chưa gửi bill",
        "en": "Expired {count} stale unreceipted pending deposit(s)",
    },
    "flash_ops_backup_created": {
        "vi": "Đã tạo bản sao lưu SQLite định kỳ: {filename}",
        "en": "Created rolling SQLite backup: {filename}",
    },
    "flash_ops_backup_skipped": {
        "vi": "Bỏ qua sao lưu SQLite (không dùng SQLite cục bộ hoặc chưa tìm thấy file DB)",
        "en": "Skipped SQLite backup (non-SQLite database or DB file not found)",
    },
    "flash_ops_digest_sent": {
        "vi": "Đã gửi báo cáo ngày {date} tới {sent}/{total} Admin Telegram",
        "en": "Sent daily digest ({date}) to {sent}/{total} Telegram admin(s)",
    },
    "flash_ops_digest_failed": {
        "vi": "Không thể gửi báo cáo ngày {date} tới Admin nào (0/{total})",
        "en": "Failed sending daily digest ({date}) to any admin (0/{total})",
    },
    "flash_ops_digest_no_admins": {
        "vi": "Chưa cấu hình ADMIN_IDS trong .env để gửi báo cáo ngày",
        "en": "No ADMIN_IDS configured in .env for daily digest",
    },
}


def wt(key: str, lang: str = "vi", **kwargs: Any) -> str:
    """Resolve a Web Admin translation key in VI or EN, falling back to app.i18n.t()."""
    chosen = normalize_lang(lang, default="vi")
    entry = WEB_MESSAGES.get(key)
    if entry is not None:
        template = entry.get(chosen) or entry.get("vi") or key
        if kwargs:
            return template.format(**kwargs)
        return template
    return base_t(key, chosen, **kwargs)
