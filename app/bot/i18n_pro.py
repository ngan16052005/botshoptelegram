from __future__ import annotations

from typing import Any

from app.i18n import normalize_lang

PRO_MESSAGES: dict[str, dict[str, str]] = {
    # --- Inline Storefront Sharing ---
    "inline_buy_btn": {
        "vi": "⚡ Xem & Mua ngay",
        "en": "⚡ View & Buy Now",
    },
    "inline_card_cat": {
        "vi": "🏷️ <b>Danh mục:</b> {val}",
        "en": "🏷️ <b>Category:</b> {val}",
    },
    "inline_card_type": {
        "vi": "⚡ <b>Hình thức:</b> {val}",
        "en": "⚡ <b>Delivery:</b> {val}",
    },
    "inline_card_price": {
        "vi": "💵 <b>Giá bán:</b> {val}",
        "en": "💵 <b>Price:</b> {val}",
    },
    "inline_card_stock": {
        "vi": "📦 <b>Kho hàng:</b> {stock} | Đã bán: <b>{sold}</b>",
        "en": "📦 <b>Stock:</b> {stock} | Sold: <b>{sold}</b>",
    },
    "inline_card_rating": {
        "vi": "⭐ <b>Đánh giá:</b> <b>{avg}/5</b> ({count} đánh giá)",
        "en": "⭐ <b>Rating:</b> <b>{avg}/5</b> ({count} reviews)",
    },
    "inline_card_warranty": {
        "vi": "🛡️ <b>Bảo hành:</b> {val}",
        "en": "🛡️ <b>Warranty:</b> {val}",
    },
    "inline_card_desc": {
        "vi": "\n📝 <b>Mô tả:</b>\n{val}",
        "en": "\n📝 <b>Description:</b>\n{val}",
    },
    "inline_card_footer": {
        "vi": "\n👉 Bấm nút bên dưới để xem chi tiết &amp; mua tự động 24/7 tại <b>{shop_name}</b>!",
        "en": "\n👉 Tap the button below to view details &amp; buy 24/7 at <b>{shop_name}</b>!",
    },
    "inline_desc_rating": {
        "vi": "⭐ {avg} ({count})",
        "en": "⭐ {avg} ({count})",
    },
    "kb_share_inline": {
        "vi": "📤 Chia sẻ sản phẩm",
        "en": "📤 Share Product",
    },

    # --- Customer VIP Membership Profile Card ---
    "profile_card": {
        "vi": (
            "🪪 <b>THẺ THÀNH VIÊN VIP</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "👤 <b>Khách hàng:</b> {full_name}{username_part}\n"
            "🆔 <b>Mã thành viên:</b> <code>#{user_id}</code> • TG: <code>{tg_id}</code>\n"
            "🏅 <b>Hạng VIP:</b> <b>{vip_badge}</b>\n"
            "{vip_progress}\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "💰 <b>Số dư ví:</b> <b>{balance}</b>\n"
            "🌟 <b>Điểm thưởng:</b> <b>{points} điểm</b> (Tổng đã tích: {total_points} điểm)\n"
            "📦 <b>Tổng đơn hàng:</b> <b>{order_count}</b> • Đã chi tiêu: <b>{total_spent}</b>\n"
            "👥 <b>Bạn bè đã mời:</b> <b>{invited}</b>\n"
            "⚡ <b>Mã nạp nhanh:</b> <code>{personal_code}</code>\n"
            "🌐 <b>Ngôn ngữ:</b> {lang_label}"
        ),
        "en": (
            "🪪 <b>VIP MEMBERSHIP CARD</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "👤 <b>Member:</b> {full_name}{username_part}\n"
            "🆔 <b>Member ID:</b> <code>#{user_id}</code> • TG: <code>{tg_id}</code>\n"
            "🏅 <b>VIP Tier:</b> <b>{vip_badge}</b>\n"
            "{vip_progress}\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "💰 <b>Wallet Balance:</b> <b>{balance}</b>\n"
            "🌟 <b>Reward Points:</b> <b>{points} pts</b> (Lifetime: {total_points} pts)\n"
            "📦 <b>Total Orders:</b> <b>{order_count}</b> • Total Spent: <b>{total_spent}</b>\n"
            "👥 <b>Invited Referrals:</b> <b>{invited}</b>\n"
            "⚡ <b>Fast Top-up Code:</b> <code>{personal_code}</code>\n"
            "🌐 <b>Language:</b> {lang_label}"
        ),
    },
    "profile_lang_vi": {
        "vi": "🇻🇳 Tiếng Việt",
        "en": "🇻🇳 Tiếng Việt",
    },
    "profile_lang_en": {
        "vi": "🇺🇸 English",
        "en": "🇺🇸 English",
    },
    "kb_profile_checkin": {
        "vi": "📅 Điểm danh",
        "en": "📅 Check-in",
    },
    "kb_profile_favs": {
        "vi": "❤️ Yêu thích",
        "en": "❤️ Favorites",
    },
    "kb_profile_deposit": {
        "vi": "💰 Nạp ví",
        "en": "💰 Top-up",
    },
    "kb_profile_orders": {
        "vi": "📦 Đơn hàng",
        "en": "📦 Orders",
    },
    "kb_profile_affiliate": {
        "vi": "🎁 CTV & Đổi điểm",
        "en": "🎁 Affiliate & Points",
    },
    "kb_profile_lang": {
        "vi": "🌐 Đổi ngôn ngữ",
        "en": "🌐 Language",
    },
    "kb_profile_miniapp": {
        "vi": "📱 Mở Shop Mini App",
        "en": "📱 Open Shop Mini App",
    },
    "kb_profile_back": {
        "vi": "⬅️ Quay lại hồ sơ",
        "en": "⬅️ Back to Profile",
    },

    # --- Global Resilient Error Shield ---
    "err_generic": {
        "vi": "⚠️ Đã xảy ra lỗi tạm thời. Vui lòng thử lại sau giây lát!",
        "en": "⚠️ A temporary error occurred. Please try again in a moment!",
    },

    # --- Gift Code & Mini App Prompts ---
    "kb_gift_redeem": {
        "vi": "🎁 Nhập Gift Code",
        "en": "🎁 Redeem Gift Code",
    },
    "gift_prompt": {
        "vi": (
            "🎁 <b>NHẬP MÃ GIFT CODE</b>\n"
            "Gửi mã quà tặng của bạn để cộng số dư trực tiếp vào ví:"
        ),
        "en": (
            "🎁 <b>REDEEM GIFT CODE</b>\n"
            "Send your gift code to credit funds directly into your wallet:"
        ),
    },
    "gift_redeem_ok": {
        "vi": (
            "🎉 <b>ĐỔI GIFT CODE THÀNH CÔNG!</b>\n"
            "• Mã quà tặng: <code>{code}</code>\n"
            "• Đã cộng vào ví: <b>+{amount}</b>\n"
            "• Số dư ví mới: <b>{balance}</b>"
        ),
        "en": (
            "🎉 <b>GIFT CODE REDEEMED!</b>\n"
            "• Gift Code: <code>{code}</code>\n"
            "• Wallet Credited: <b>+{amount}</b>\n"
            "• New Wallet Balance: <b>{balance}</b>"
        ),
    },
    "gift_redeem_err": {
        "vi": "❌ Không thể sử dụng Gift Code: {err}",
        "en": "❌ Unable to redeem Gift Code: {err}",
    },
    "miniapp_prompt": {
        "vi": (
            "📱 <b>MỞ SHOP MINI APP</b>\n"
            "Trải nghiệm mua sắm siêu mượt ngay trong Telegram:"
        ),
        "en": (
            "📱 <b>OPEN SHOP MINI APP</b>\n"
            "Enjoy a fast, native shopping experience right inside Telegram:"
        ),
    },
    "miniapp_unavailable": {
        "vi": "⚠️ Mini App hiện chưa sẵn sàng (cần cấu hình tên miền HTTPS công khai).",
        "en": "⚠️ Mini App is not available yet (requires a public HTTPS domain).",
    },

    # --- Welcome Quick-Action Buttons ---
    "kb_open_miniapp": {
        "vi": "📱 Mở Shop Mini App",
        "en": "📱 Open Shop Mini App",
    },
    "kb_profile": {
        "vi": "🪪 Hồ sơ VIP",
        "en": "🪪 VIP Profile",
    },
    "kb_redeem_gift": {
        "vi": "🎁 Nhập Gift Code",
        "en": "🎁 Redeem Gift Code",
    },

    # --- Gift Code Redemption Flow ---
    "gift_prompt_detail": {
        "vi": (
            "🎁 <b>NHẬP MÃ GIFT CODE</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "Gửi mã quà tặng của bạn (ví dụ: <code>GIFT-XXXX-XXXX</code>) để nhận <b>số dư ví</b> hoặc <b>điểm thưởng</b> ngay lập tức.\n"
            "<i>Bạn cũng có thể dùng nhanh lệnh <code>/redeem MÃ_QUÀ_TẶNG</code>.</i>"
        ),
        "en": (
            "🎁 <b>REDEEM GIFT CODE</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "Send your gift code (e.g. <code>GIFT-XXXX-XXXX</code>) to instantly claim <b>wallet credit</b> or <b>reward points</b>.\n"
            "<i>You can also run <code>/redeem YOUR_CODE</code> directly.</i>"
        ),
    },
    "gift_redeem_points_ok": {
        "vi": (
            "🎉 <b>ĐỔI GIFT CODE THÀNH CÔNG!</b>\n"
            "• Mã quà tặng: <code>{code}</code>\n"
            "• Đã cộng điểm thưởng: <b>+{points} điểm</b>\n"
            "• Tổng điểm hiện có: <b>{total_points} điểm</b>"
        ),
        "en": (
            "🎉 <b>GIFT CODE REDEEMED!</b>\n"
            "• Gift Code: <code>{code}</code>\n"
            "• Reward Points Credited: <b>+{points} pts</b>\n"
            "• New Points Balance: <b>{total_points} pts</b>"
        ),
    },
    "gift_redeem_note": {
        "vi": "\n📝 Ghi chú: <i>{note}</i>",
        "en": "\n📝 Note: <i>{note}</i>",
    },
    "gift_need_text": {
        "vi": "❌ Vui lòng gửi mã quà tặng dưới dạng tin nhắn văn bản hoặc bấm Hủy.",
        "en": "❌ Please send your gift code as a text message or tap Cancel.",
    },
    "gift_cancelled_alert": {
        "vi": "Đã hủy nhập Gift Code.",
        "en": "Gift code redemption cancelled.",
    },
    "gift_cancelled_msg": {
        "vi": "❌ Đã hủy thao tác nhập Gift Code.",
        "en": "❌ Gift code redemption cancelled.",
    },
    "gift_err_empty": {
        "vi": "Vui lòng nhập mã quà tặng hợp lệ.",
        "en": "Please enter a valid gift code.",
    },
    "gift_err_user": {
        "vi": "Không tìm thấy tài khoản người dùng.",
        "en": "User account not found.",
    },
    "gift_err_not_found": {
        "vi": "Mã quà tặng không tồn tại.",
        "en": "Gift code does not exist.",
    },
    "gift_err_disabled": {
        "vi": "Mã quà tặng đã bị vô hiệu hóa.",
        "en": "This gift code has been disabled.",
    },
    "gift_err_used": {
        "vi": "Mã quà tặng này đã được sử dụng.",
        "en": "This gift code has already been redeemed.",
    },
    "gift_err_expired": {
        "vi": "Mã quà tặng đã hết hạn sử dụng.",
        "en": "This gift code has expired.",
    },

    # --- Wholesale / Bulk Price Tiers & Quick Buy Preview ---
    "prod_bulk_tiers_header": {
        "vi": "📦 <b>Bảng giá sỉ (mua nhiều giảm sâu):</b>",
        "en": "📦 <b>Wholesale / Bulk Price Tiers:</b>",
    },
    "prod_bulk_tier_row": {
        "vi": "• Từ <b>{min_qty}+</b> cái: <b>{unit_price}</b>/cái <i>(-{pct}%)</i>",
        "en": "• Buy <b>{min_qty}+</b>: <b>{unit_price}</b>/unit <i>(-{pct}%)</i>",
    },
    "quick_buy_tier_line": {
        "vi": "📦 <b>Giá sỉ ({min_qty}+):</b> <s>{base_price}</s> → <b>{unit_price}</b>/cái (tiết kiệm <b>{saved}</b>)\n",
        "en": "📦 <b>Bulk Tier ({min_qty}+):</b> <s>{base_price}</s> → <b>{unit_price}</b>/unit (save <b>{saved}</b>)\n",
    },

    # --- Deep-Link Product Fallback ---
    "deeplink_prod_unavailable": {
        "vi": "⚠️ Sản phẩm bạn chọn hiện không tồn tại hoặc đã ngừng kinh doanh. Mời bạn xem các sản phẩm khác tại cửa hàng!",
        "en": "⚠️ The requested product does not exist or is no longer available. Please browse our other products below!",
    },
}


def tp(key: str, lang: str = "vi", **kwargs: Any) -> str:
    """Translate a pro bot UI string into VI or EN."""
    norm = normalize_lang(lang)
    entry = PRO_MESSAGES.get(key)
    if entry is None:
        return key
    template = entry.get(norm) or entry.get("vi") or key
    if kwargs:
        return template.format(**kwargs)
    return template
