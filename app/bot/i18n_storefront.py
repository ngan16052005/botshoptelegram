from __future__ import annotations

from typing import Any

from app.i18n import normalize_lang

STOREFRONT_MESSAGES: dict[str, dict[str, str]] = {
    # --- Common ---
    "invalid_action": {
        "vi": "Dữ liệu thao tác không hợp lệ!",
        "en": "Invalid action payload!",
    },
    "kb_home": {
        "vi": "🏠 Trang chủ",
        "en": "🏠 Home",
    },
    "kb_redeem_points": {
        "vi": "🎁 Đổi điểm thưởng",
        "en": "🎁 Redeem Points",
    },

    # --- Welcome, VIP Loyalty & Daily Check-in ---
    "welcome_menu_ready": {
        "vi": "👋 Chào mừng bạn đến với <b>{shop_name}</b>!",
        "en": "👋 Welcome to <b>{shop_name}</b>!",
    },
    "welcome_account_block": {
        "vi": (
            "👤 <b>Tài khoản:</b> {full_name} (ID: <code>#{user_id}</code>)\n"
            "💰 <b>Số dư ví:</b> <b>{balance}</b>\n"
            "🌟 <b>Điểm thưởng:</b> <b>{points} điểm</b>\n"
            "🏅 <b>Hạng VIP:</b> <b>{vip_badge}</b>\n"
            "{vip_progress}\n\n"
            "👇 Chọn chức năng ở menu bên dưới để bắt đầu:"
        ),
        "en": (
            "👤 <b>Account:</b> {full_name} (ID: <code>#{user_id}</code>)\n"
            "💰 <b>Wallet Balance:</b> <b>{balance}</b>\n"
            "🌟 <b>Reward Points:</b> <b>{points} pts</b>\n"
            "🏅 <b>VIP Tier:</b> <b>{vip_badge}</b>\n"
            "{vip_progress}\n\n"
            "👇 Choose an option from the menu below to get started:"
        ),
    },
    "vip_badge_base": {
        "vi": "{emoji} Hạng {name}",
        "en": "{emoji} {name}",
    },
    "vip_badge_discount": {
        "vi": "{emoji} Hạng {name} (-{pct}%)",
        "en": "{emoji} {name} (-{pct}%)",
    },
    "vip_progress_next": {
        "vi": "<code>[{bar}]</code> {pct}% • Chi thêm <b>{remaining}</b> lên {next_badge}",
        "en": "<code>[{bar}]</code> {pct}% • Spend <b>{remaining}</b> more for {next_badge}",
    },
    "vip_progress_max": {
        "vi": "<code>[████████]</code> 100% • Đã đạt hạng VIP cao nhất!",
        "en": "<code>[████████]</code> 100% • Maximum VIP tier reached!",
    },
    "kb_checkin": {
        "vi": "📅 Điểm danh nhận điểm (+1/+3)",
        "en": "📅 Daily Check-in (+1/+3 pts)",
    },
    "checkin_ok_alert": {
        "vi": "✅ Điểm danh thành công! +{pts} điểm (Chuỗi {streak} ngày)",
        "en": "✅ Checked in! +{pts} pt(s) ({streak}-day streak)",
    },
    "checkin_bonus_alert": {
        "vi": "🎉 Chuỗi {streak} ngày! Nhận thưởng +{pts} điểm!",
        "en": "🎉 {streak}-day streak! Bonus +{pts} pts awarded!",
    },
    "checkin_already_alert": {
        "vi": "📅 Hôm nay bạn đã điểm danh rồi! (Chuỗi hiện tại: {streak} ngày)",
        "en": "📅 You already checked in today! (Current streak: {streak} day(s))",
    },
    "checkin_success_card": {
        "vi": (
            "📅 <b>ĐIỂM DANH HẰNG NGÀY THÀNH CÔNG!</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Điểm vừa nhận: <b>+{pts} điểm</b>\n"
            "• Chuỗi liên tiếp: <b>🔥 {streak} ngày</b>\n"
            "• Tổng điểm hiện có: <b>🌟 {total_pts} điểm</b>\n"
            "{streak_note}"
        ),
        "en": (
            "📅 <b>DAILY CHECK-IN SUCCESSFUL!</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Points Earned: <b>+{pts} pt(s)</b>\n"
            "• Current Streak: <b>🔥 {streak} day(s)</b>\n"
            "• Total Points: <b>🌟 {total_pts} pts</b>\n"
            "{streak_note}"
        ),
    },
    "checkin_bonus_note": {
        "vi": "\n🎉 <b>THƯỞNG CHUỖI 7 NGÀY (+3 điểm)!</b> Tuyệt vời, hãy giữ vững phong độ nhé!",
        "en": "\n🎉 <b>7-DAY STREAK BONUS (+3 pts)!</b> Awesome job, keep the streak going!",
    },
    "checkin_next_bonus_note": {
        "vi": "\n💡 Điểm danh liên tiếp thêm <b>{days_left} ngày</b> nữa để nhận thưởng <b>+3 điểm</b>!",
        "en": "\n💡 Check in for <b>{days_left} more day(s)</b> in a row to earn the <b>+3 pts</b> bonus!",
    },
    "checkin_already_card": {
        "vi": (
            "📅 <b>BẠN ĐÃ ĐIỂM DANH HÔM NAY RỒI!</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Chuỗi liên tiếp: <b>🔥 {streak} ngày</b>\n"
            "• Tổng điểm hiện có: <b>🌟 {total_pts} điểm</b>\n\n"
            "⏰ Quay lại vào ngày mai (giờ Việt Nam) để tiếp tục giữ chuỗi và nhận điểm thưởng nhé!"
        ),
        "en": (
            "📅 <b>YOU ALREADY CHECKED IN TODAY!</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Current Streak: <b>🔥 {streak} day(s)</b>\n"
            "• Total Points: <b>🌟 {total_pts} pts</b>\n\n"
            "⏰ Come back tomorrow (Vietnam time) to keep your streak alive and earn more points!"
        ),
    },

    # --- Storefront Discovery Tabs ---
    "kb_bestsellers": {
        "vi": "🔥 Bán chạy",
        "en": "🔥 Bestsellers",
    },
    "kb_deals": {
        "vi": "🏷️ Đang giảm giá",
        "en": "🏷️ On Sale",
    },
    "kb_favorites": {
        "vi": "❤️ Yêu thích",
        "en": "❤️ Favorites",
    },
    "shop_best_title": {
        "vi": "🔥 <b>SẢN PHẨM BÁN CHẠY NHẤT ({count})</b>\nChọn sản phẩm để xem chi tiết &amp; mua ngay:",
        "en": "🔥 <b>TOP BESTSELLERS ({count})</b>\nSelect a product to view details &amp; purchase:",
    },
    "shop_best_empty": {
        "vi": "🔥 Hiện chưa có sản phẩm bán chạy nào.",
        "en": "🔥 No bestseller products available yet.",
    },
    "shop_deals_title": {
        "vi": "🏷️ <b>SẢN PHẨM ĐANG GIẢM GIÁ ({count})</b>\nSăn ưu đãi hời ngay hôm nay:",
        "en": "🏷️ <b>HOT DEALS &amp; DISCOUNTS ({count})</b>\nGrab discounted items today:",
    },
    "shop_deals_empty": {
        "vi": "🏷️ Hiện chưa có sản phẩm nào đang giảm giá.",
        "en": "🏷️ There are no discounted products right now.",
    },
    "shop_favs_title": {
        "vi": "❤️ <b>DANH SÁCH YÊU THÍCH CỦA BẠN ({count})</b>\nChọn sản phẩm để xem chi tiết hoặc mua nhanh:",
        "en": "❤️ <b>YOUR FAVORITES ({count})</b>\nSelect a product to view details or quick-buy:",
    },
    "shop_favs_empty": {
        "vi": (
            "❤️ <b>Danh sách yêu thích đang trống.</b>\n"
            "Bấm nút <b>🤍 Yêu thích</b> trên trang sản phẩm để lưu lại sản phẩm bạn quan tâm!"
        ),
        "en": (
            "❤️ <b>Your favorites list is empty.</b>\n"
            "Tap <b>🤍 Favorite</b> on any product page to save items for later!"
        ),
    },

    # --- Product Detail: Rating, Wishlist & Restock Alerts ---
    "prod_card_rating": {
        "vi": "⭐ <b>Đánh giá:</b> <b>{avg}/5</b> ({count} đánh giá)",
        "en": "⭐ <b>Rating:</b> <b>{avg}/5</b> ({count} reviews)",
    },
    "kb_fav_add": {
        "vi": "🤍 Yêu thích",
        "en": "🤍 Favorite",
    },
    "kb_fav_remove": {
        "vi": "❤️ Bỏ yêu thích",
        "en": "❤️ Remove Favorite",
    },
    "kb_reviews_count": {
        "vi": "⭐ Đánh giá ({count})",
        "en": "⭐ Reviews ({count})",
    },
    "kb_restock_sub": {
        "vi": "🔔 Báo tôi khi có hàng",
        "en": "🔔 Notify Me When Restocked",
    },
    "kb_restock_subscribed": {
        "vi": "🔕 Đã đăng ký báo hàng",
        "en": "🔕 Restock Alert Active",
    },
    "fav_added_alert": {
        "vi": "❤️ Đã thêm vào danh sách yêu thích!",
        "en": "❤️ Added to your favorites!",
    },
    "fav_removed_alert": {
        "vi": "🤍 Đã bỏ khỏi danh sách yêu thích.",
        "en": "🤍 Removed from your favorites.",
    },
    "restock_sub_ok": {
        "vi": "🔔 Đã đăng ký! Shop sẽ nhắn ngay cho bạn khi có hàng mới.",
        "en": "🔔 Subscribed! We will notify you as soon as this item is restocked.",
    },
    "restock_sub_already": {
        "vi": "🔕 Bạn đã đăng ký nhận thông báo có hàng cho sản phẩm này rồi!",
        "en": "🔕 You are already subscribed to restock alerts for this product!",
    },
    "restock_digital_only": {
        "vi": "⚠️ Chỉ hỗ trợ báo hàng tự động cho sản phẩm số giao ngay.",
        "en": "⚠️ Back-in-stock alerts are only supported for digital auto-delivery products.",
    },
    "restock_already_in_stock": {
        "vi": "✅ Sản phẩm này hiện đã có hàng sẵn — bạn có thể mua ngay!",
        "en": "✅ This product is already in stock — you can buy it now!",
    },

    # --- Quick Buy VIP Discount, Exact Shortfall & Checkout Review ---
    "quick_buy_vip_line": {
        "vi": "{emoji} <b>Ưu đãi VIP ({tier_name} -{pct}%):</b> -{discount}\n",
        "en": "{emoji} <b>VIP Discount ({tier_name} -{pct}%):</b> -{discount}\n",
    },
    "kb_depexact": {
        "vi": "💳 Nạp đúng số thiếu (+{amount})",
        "en": "💳 Top-up Shortfall (+{amount})",
    },
    "checkout_disc_vip_only": {
        "vi": " (đã giảm VIP -{vip_disc})",
        "en": " (saved VIP -{vip_disc})",
    },
    "checkout_disc_vip_and_coupon": {
        "vi": " (đã giảm {total_disc}: VIP -{vip_disc} &amp; mã <code>{coupon}</code>)",
        "en": " (saved {total_disc}: VIP -{vip_disc} &amp; <code>{coupon}</code>)",
    },
    "checkout_disc_generic": {
        "vi": " (đã giảm {discount})",
        "en": " (saved {discount})",
    },
    "kb_review_product": {
        "vi": "⭐ Đánh giá sản phẩm",
        "en": "⭐ Rate Product",
    },

    # --- Orders Detail Review Buttons ---
    "kb_order_review_single": {
        "vi": "⭐ Đánh giá",
        "en": "⭐ Rate Product",
    },
    "kb_order_review_item": {
        "vi": "⭐ Đánh giá: {name}",
        "en": "⭐ Rate: {name}",
    },

    # --- Verified Buyer Reviews Flow ---
    "rev_list_header": {
        "vi": (
            "⭐ <b>ĐÁNH GIÁ SẢN PHẨM: {name}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "📊 Điểm trung bình: <b>⭐ {avg}/5</b> ({count} đánh giá)\n"
            "<i>Hiển thị tối đa 5 đánh giá mới nhất:</i>\n"
        ),
        "en": (
            "⭐ <b>PRODUCT REVIEWS: {name}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "📊 Average Rating: <b>⭐ {avg}/5</b> ({count} reviews)\n"
            "<i>Showing up to 5 latest reviews:</i>\n"
        ),
    },
    "rev_list_empty": {
        "vi": (
            "⭐ <b>ĐÁNH GIÁ SẢN PHẨM: {name}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "<i>Chưa có đánh giá nào cho sản phẩm này. Hãy là người đầu tiên mua &amp; đánh giá nhé!</i>"
        ),
        "en": (
            "⭐ <b>PRODUCT REVIEWS: {name}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "<i>No reviews for this product yet. Be the first verified buyer to leave a review!</i>"
        ),
    },
    "rev_no_comment": {
        "vi": "<i>(Không có nhận xét)</i>",
        "en": "<i>(No comment)</i>",
    },
    "rev_err_order_not_found": {
        "vi": "❌ Không tìm thấy đơn hàng hợp lệ thuộc tài khoản của bạn!",
        "en": "❌ Valid order not found under your account!",
    },
    "rev_err_order_not_completed": {
        "vi": "⚠️ Chỉ có thể đánh giá sản phẩm từ đơn hàng đã hoàn thành!",
        "en": "⚠️ You can only review products from completed orders!",
    },
    "rev_err_product_not_in_order": {
        "vi": "❌ Sản phẩm này không nằm trong đơn hàng đã chọn!",
        "en": "❌ This product is not part of the selected order!",
    },
    "rev_err_product_missing": {
        "vi": "❌ Sản phẩm này hiện không còn tồn tại!",
        "en": "❌ This product no longer exists!",
    },
    "rev_start_prompt": {
        "vi": (
            "⭐ <b>ĐÁNH GIÁ SẢN PHẨM</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Đơn hàng: <code>{code}</code>\n"
            "• Sản phẩm: <b>{name}</b>\n\n"
            "👇 Chọn số sao đánh giá của bạn (1–5 sao):"
        ),
        "en": (
            "⭐ <b>RATE PRODUCT</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Order: <code>{code}</code>\n"
            "• Product: <b>{name}</b>\n\n"
            "👇 Tap a star rating below (1–5 stars):"
        ),
    },
    "rev_comment_prompt": {
        "vi": (
            "✍️ <b>NHẬP NHẬN XÉT (KHÔNG BẮT BUỘC)</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Sản phẩm: <b>{name}</b>\n"
            "• Số sao bạn chọn: {stars} ({rating}/5)\n\n"
            "Hãy gửi tin nhắn nhận xét của bạn (tối đa 1000 ký tự), hoặc bấm nút <b>Bỏ qua</b> bên dưới để gửi đánh giá ngay:"
        ),
        "en": (
            "✍️ <b>WRITE A REVIEW COMMENT (OPTIONAL)</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Product: <b>{name}</b>\n"
            "• Selected Rating: {stars} ({rating}/5)\n\n"
            "Send your text review (up to 1000 characters), or tap <b>Skip</b> below to submit your rating immediately:"
        ),
    },
    "rev_need_text": {
        "vi": "❌ Vui lòng gửi nhận xét bằng tin nhắn văn bản hoặc bấm nút <b>Bỏ qua</b> bên dưới.",
        "en": "❌ Please send a text message for your comment, or tap <b>Skip</b> below.",
    },
    "kb_rev_skip": {
        "vi": "⏭️ Bỏ qua — Gửi đánh giá ngay",
        "en": "⏭️ Skip — Submit Rating Now",
    },
    "kb_rev_back_order": {
        "vi": "⬅️ Quay lại đơn hàng",
        "en": "⬅️ Back to Order",
    },
    "kb_rev_view_list": {
        "vi": "⭐ Xem tất cả đánh giá",
        "en": "⭐ View All Reviews",
    },
    "rev_submitted_alert": {
        "vi": "✅ Cảm ơn bạn đã gửi đánh giá!",
        "en": "✅ Thank you for your review!",
    },
    "rev_submitted_card": {
        "vi": (
            "✅ <b>ĐÃ LƯU ĐÁNH GIÁ CỦA BẠN!</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Sản phẩm: <b>{name}</b>\n"
            "• Đánh giá của bạn: {stars} ({rating}/5)\n"
            "• Nhận xét: {comment}\n"
            "• Điểm sản phẩm hiện tại: <b>⭐ {avg}/5</b> ({count} đánh giá)\n\n"
            "Cảm ơn bạn đã chia sẻ trải nghiệm cùng shop!"
        ),
        "en": (
            "✅ <b>YOUR REVIEW HAS BEEN SAVED!</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Product: <b>{name}</b>\n"
            "• Your Rating: {stars} ({rating}/5)\n"
            "• Comment: {comment}\n"
            "• Current Product Rating: <b>⭐ {avg}/5</b> ({count} reviews)\n\n"
            "Thank you for sharing your feedback!"
        ),
    },
    "rev_cancelled_alert": {
        "vi": "Đã hủy gửi đánh giá.",
        "en": "Review cancelled.",
    },
    "rev_cancelled_card": {
        "vi": "❌ Đã hủy thao tác đánh giá sản phẩm.",
        "en": "❌ Product review cancelled.",
    },
}


def ts(key: str, lang: str = "vi", **kwargs: Any) -> str:
    """Translate a storefront pro UI string into VI or EN."""
    norm = normalize_lang(lang)
    entry = STOREFRONT_MESSAGES.get(key)
    if entry is None:
        return key
    template = entry.get(norm) or entry.get("vi") or key
    if kwargs:
        return template.format(**kwargs)
    return template
