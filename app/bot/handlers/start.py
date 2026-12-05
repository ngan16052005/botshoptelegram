from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards import main_reply_keyboard
from app.bot.utils import esc, fmt_vnd, safe_edit_or_send
from app.models import User

router = Router(name="start")


def _build_welcome_text(db_user: User, shop_settings: dict[str, str]) -> str:
    shop_name = shop_settings.get("shop_name") or "Shop Tự Động 24/7"
    raw_welcome = shop_settings.get("welcome_message") or "Chào mừng đến với {shop_name}!"
    welcome = raw_welcome.replace("{shop_name}", esc(shop_name))
    banner = (shop_settings.get("announcement_banner") or "").strip()
    banner_block = f"\n\n📣 <i>{esc(banner)}</i>" if banner else ""
    return (
        f"{welcome}{banner_block}\n\n"
        f"👤 <b>Tài khoản:</b> {esc(db_user.full_name)} (ID: <code>#{db_user.id}</code>)\n"
        f"💰 <b>Số dư ví:</b> <b>{fmt_vnd(db_user.balance)}</b>\n\n"
        f"👇 Chọn chức năng ở menu bên dưới để bắt đầu:"
    )


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    state: FSMContext,
    db_user: User,
    is_admin: bool,
    shop_settings: dict[str, str],
) -> None:
    await state.clear()
    await message.answer(
        _build_welcome_text(db_user, shop_settings),
        reply_markup=main_reply_keyboard(is_admin=is_admin),
    )


@router.message(Command("help"))
async def cmd_help(message: Message, shop_settings: dict[str, str]) -> None:
    sup = shop_settings.get("support_username") or ""
    sup_line = f"\n• Liên hệ trực tiếp: @{esc(sup)}" if sup else ""
    await message.answer(
        "<b>📖 HƯỚNG DẪN SỬ DỤNG SHOP</b>\n\n"
        "1️⃣ Bấm <b>💰 Nạp tiền / Ví</b> để quét mã VietQR nạp số dư (tự động cộng sau 3–10 giây, hoặc gửi ảnh bill để Admin duyệt tay).\n"
        "2️⃣ Bấm <b>🛍️ Cửa hàng</b> để chọn sản phẩm số giao ngay hoặc dịch vụ theo yêu cầu.\n"
        "3️⃣ Hỗ trợ <b>🛒 Giỏ hàng</b> nhiều sản phẩm & áp <b>🎟️ Mã giảm giá</b>.\n"
        "4️⃣ Kiểm tra lịch sử & tải lại hàng đã mua tại mục <b>📦 Đơn hàng</b>.\n"
        "5️⃣ Cần bảo hành? Bấm <b>🎫 Hỗ trợ / Bảo hành</b> để mở ticket."
        f"{sup_line}"
    )


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext, is_admin: bool) -> None:
    await state.clear()
    await message.answer(
        "✅ Đã hủy thao tác hiện tại.",
        reply_markup=main_reply_keyboard(is_admin=is_admin),
    )


@router.callback_query(F.data == "home")
async def cb_home(
    callback: CallbackQuery,
    state: FSMContext,
    db_user: User,
    shop_settings: dict[str, str],
) -> None:
    await state.clear()
    await callback.answer()
    await safe_edit_or_send(callback, _build_welcome_text(db_user, shop_settings))


@router.callback_query(F.data == "check_sub")
async def cb_check_sub(
    callback: CallbackQuery,
    db_user: User,
    is_admin: bool,
    shop_settings: dict[str, str],
    session: AsyncSession,
) -> None:
    from app.bot.middlewares import DbAndAccessMiddleware

    channel = (shop_settings.get("force_sub_channel") or "").strip()
    if channel and callback.bot is not None:
        ok = await DbAndAccessMiddleware._check_channel_membership(
            callback.bot, channel, callback.from_user.id
        )
        if not ok:
            await callback.answer("❌ Bạn vẫn chưa tham gia kênh!", show_alert=True)
            return
    await callback.answer("✅ Xác nhận thành công!", show_alert=False)
    if callback.message:
        await callback.message.answer(
            _build_welcome_text(db_user, shop_settings),
            reply_markup=main_reply_keyboard(is_admin=is_admin),
        )


@router.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery) -> None:
    await callback.answer("Sản phẩm tạm hết hàng!", show_alert=True)
