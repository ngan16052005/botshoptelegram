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
