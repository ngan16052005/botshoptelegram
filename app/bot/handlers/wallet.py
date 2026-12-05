from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards import (
    BTN_WALLET,
    cancel_inline_kb,
    deposit_amount_kb,
    deposit_invoice_kb,
    wallet_menu_kb,
)
from app.bot.notifications import notify_deposit_receipt_submitted
from app.bot.states import WalletStates
from app.bot.utils import esc, fmt_dt, fmt_vnd, safe_edit_or_send, status_badge
from app.models import Deposit, User
from app.services.payment_service import (
    attach_receipt_to_deposit,
    build_vietqr_url,
    create_deposit,
    get_personal_topup_code,
    list_user_deposits,
)
from app.services.user_service import get_wallet_history

router = Router(name="wallet")


def _wallet_overview_text(db_user: User, shop_settings: dict[str, str]) -> str:
    prefix = shop_settings.get("payment_prefix") or "NAP"
    personal_code = get_personal_topup_code(prefix, db_user.id)
    return (
        f"💰 <b>VÍ TIỀN CỦA BẠN</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"• Số dư khả dụng: <b>{fmt_vnd(db_user.balance)}</b>\n"
        f"• Tổng đã nạp: {fmt_vnd(db_user.total_deposited)}\n"
        f"• Tổng đã chi tiêu: {fmt_vnd(db_user.total_spent)}\n"
        f"• Tổng hoa hồng CTV: {fmt_vnd(db_user.total_commission)}\n"
        f"• Mã nạp nhanh cá nhân: <code>{esc(personal_code)}</code>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"⚡ Hỗ trợ nạp VietQR tự động 24/7 (cộng tiền trong 3–10 giây) & duyệt tay qua ảnh bill."
    )


async def _send_deposit_invoice(
    target: Message | CallbackQuery,
    session: AsyncSession,
    db_user: User,
    amount: int,
    shop_settings: dict[str, str],
) -> None:
    bank_id = shop_settings.get("bank_id") or "MB"
    acc_no = shop_settings.get("bank_account_no") or ""
    acc_name = shop_settings.get("bank_account_name") or ""

    if not acc_no:
        if isinstance(target, CallbackQuery):
            await target.answer("Shop chưa cấu hình tài khoản ngân hàng!", show_alert=True)
            return
        await safe_edit_or_send(
            target,
            "⚠️ Shop chưa cấu hình số tài khoản ngân hàng. Vui lòng liên hệ Admin!",
            reply_markup=wallet_menu_kb(),
        )
        return

    try:
        dep = await create_deposit(session, user_id=db_user.id, amount=amount, method="vietqr")
    except ValueError as exc:
        if isinstance(target, CallbackQuery):
            await target.answer(str(exc), show_alert=True)
        else:
            await target.answer(f"❌ {esc(str(exc))}")
        return

    if isinstance(target, CallbackQuery):
        await target.answer("Đang tạo mã VietQR...")

    qr_url = build_vietqr_url(
        bank_id=bank_id,
        account_no=acc_no,
        account_name=acc_name,
        amount=dep.amount,
        memo=dep.deposit_code,
    )
    caption = (
        f"💳 <b>HÓA ĐƠN NẠP TIỀN VIETQR</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"• Ngân hàng: <b>{esc(bank_id)}</b>\n"
        f"• Số tài khoản: <code>{esc(acc_no)}</code>\n"
        f"• Chủ tài khoản: <b>{esc(acc_name)}</b>\n"
        f"• Số tiền: <b>{fmt_vnd(dep.amount)}</b>\n"
        f"• Nội dung CK (chạm để copy): <code>{esc(dep.deposit_code)}</code>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"⚠️ <b>LƯU Ý:</b> Nhập đúng nội dung <code>{esc(dep.deposit_code)}</code> để hệ thống tự động cộng ví sau 3–10 giây!\n"
        f"Nếu sau 1 phút chưa thấy cộng, bấm nút <b>Gửi ảnh bill</b> bên dưới để Admin duyệt tay."
    )
    kb = deposit_invoice_kb(dep.id)
    msg_obj = target.message if isinstance(target, CallbackQuery) else target
    if msg_obj:
        try:
            await msg_obj.answer_photo(photo=qr_url, caption=caption, reply_markup=kb)
            return
        except Exception:
            await msg_obj.answer(caption, reply_markup=kb)


@router.message(F.text == BTN_WALLET)
async def msg_wallet(
    message: Message, state: FSMContext, db_user: User, shop_settings: dict[str, str]
) -> None:
    await state.clear()
    await message.answer(
        _wallet_overview_text(db_user, shop_settings),
        reply_markup=wallet_menu_kb(),
    )


@router.callback_query(F.data == "wallet:menu")
async def cb_wallet_menu(
    callback: CallbackQuery, state: FSMContext, db_user: User, shop_settings: dict[str, str]
) -> None:
    await state.clear()
    await callback.answer()
    await safe_edit_or_send(
        callback,
        _wallet_overview_text(db_user, shop_settings),
        reply_markup=wallet_menu_kb(),
    )


@router.callback_query(F.data == "wallet:deposit")
async def cb_wallet_deposit(
    callback: CallbackQuery, shop_settings: dict[str, str]
) -> None:
    await callback.answer()
    min_dep = int(shop_settings.get("min_deposit_amount") or "10000")
    await safe_edit_or_send(
        callback,
        f"💳 <b>NẠP TIỀN VÀO VÍ</b>\n"
        f"Chọn mệnh giá muốn nạp (tối thiểu <b>{fmt_vnd(min_dep)}</b>):",
        reply_markup=deposit_amount_kb(),
    )


@router.callback_query(F.data == "depamt:custom")
async def cb_deposit_custom(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(WalletStates.entering_custom_amount)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        "✏️ Nhập số tiền bạn muốn nạp (VNĐ, ví dụ: <code>75000</code>):",
        reply_markup=cancel_inline_kb("wallet:menu"),
    )


@router.callback_query(F.data.startswith("depamt:"))
async def cb_deposit_preset(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
) -> None:
    raw = callback.data.split(":")[1]  # type: ignore[union-attr]
    if not raw.isdigit():
        return
    await _send_deposit_invoice(callback, session, db_user, int(raw), shop_settings)


@router.message(WalletStates.entering_custom_amount)
async def msg_deposit_custom_amount(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
) -> None:
    cleaned = (message.text or "").replace(".", "").replace(",", "").replace("đ", "").strip()
    if not cleaned.isdigit():
        await message.answer("❌ Vui lòng nhập số tiền hợp lệ (ví dụ: 50000).")
        return
    await state.clear()
    await _send_deposit_invoice(message, session, db_user, int(cleaned), shop_settings)


@router.callback_query(F.data.startswith("depreceipt:"))
async def cb_deposit_receipt(callback: CallbackQuery, state: FSMContext) -> None:
    dep_id = int(callback.data.split(":")[1])  # type: ignore[union-attr]
    await state.set_state(WalletStates.uploading_receipt)
    await state.update_data(receipt_deposit_id=dep_id)
    await callback.answer()
    if callback.message:
        await callback.message.answer(
            "📸 <b>GỬI ẢNH BIÊN LAI CHUYỂN KHOẢN</b>\n"
            "Hãy gửi ảnh chụp màn hình chuyển khoản thành công (có thể kèm ghi chú ở caption) để Admin duyệt ngay:",
            reply_markup=cancel_inline_kb("wallet:menu"),
        )


@router.message(WalletStates.uploading_receipt)
async def msg_deposit_receipt(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User
) -> None:
    data = await state.get_data()
    dep_id = int(data.get("receipt_deposit_id", 0))
    if not message.photo:
        await message.answer("❌ Vui lòng gửi <b>ảnh chụp biên lai</b> (dạng hình ảnh).")
        return
    file_id = message.photo[-1].file_id
    note = (message.caption or "").strip() or None
    try:
        dep = await attach_receipt_to_deposit(session, dep_id, file_id, note)
    except ValueError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")
        return

    await state.clear()
    user_label = f"{db_user.full_name} (@{db_user.username})" if db_user.username else f"{db_user.full_name} (TG:{db_user.tg_id})"
    await notify_deposit_receipt_submitted(message.bot, dep, user_label)
    await message.answer(
        f"✅ <b>Đã gửi biên lai cho lệnh <code>{esc(dep.deposit_code)}</code>!</b>\n"
        f"Admin đã nhận được thông báo và sẽ duyệt cộng tiền sớm nhất."
    )


@router.callback_query(F.data.startswith("depcheck:"))
async def cb_deposit_check(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    dep_id = int(callback.data.split(":")[1])  # type: ignore[union-attr]
    dep = await session.get(Deposit, dep_id)
    if dep is None or dep.user_id != db_user.id:
        await callback.answer("Không tìm thấy giao dịch!", show_alert=True)
        return
    if dep.status == "approved":
        await callback.answer(
            f"✅ Đã nạp thành công +{fmt_vnd(dep.actual_amount or dep.amount)}! Ví: {fmt_vnd(db_user.balance)}",
            show_alert=True,
        )
    elif dep.status == "rejected":
        await callback.answer(f"❌ Lệnh nạp bị từ chối: {dep.note or ''}", show_alert=True)
    else:
        await callback.answer(
            "⏳ Chưa nhận được biến động ngân hàng. Nếu bạn đã chuyển khoản, chờ thêm ít giây hoặc gửi ảnh bill!",
            show_alert=True,
        )


@router.callback_query(F.data == "wallet:history")
async def cb_wallet_history(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    await callback.answer()
    txs = await get_wallet_history(session, db_user.id, limit=15)
    if not txs:
        await safe_edit_or_send(
            callback, "📜 Chưa có biến động số dư nào.", reply_markup=wallet_menu_kb()
        )
        return
    lines = ["📜 <b>LỊCH SỬ BIẾN ĐỘNG SỐ DƯ (15 gần nhất)</b>\n"]
    for tx in txs:
        sign = "+" if tx.amount > 0 else ""
        icon = "🟢" if tx.amount > 0 else "🔴"
        lines.append(
            f"{icon} <b>{sign}{fmt_vnd(tx.amount)}</b> → {fmt_vnd(tx.balance_after)}\n"
            f"   <i>{esc(tx.description)}</i> • {fmt_dt(tx.created_at)}"
        )
    await safe_edit_or_send(callback, "\n".join(lines), reply_markup=wallet_menu_kb())


@router.callback_query(F.data == "wallet:deposits")
async def cb_wallet_deposits(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    await callback.answer()
    deps = await list_user_deposits(session, db_user.id, limit=12)
    if not deps:
        await safe_edit_or_send(
            callback, "🧾 Bạn chưa tạo lệnh nạp tiền nào.", reply_markup=wallet_menu_kb()
        )
        return
    lines = ["🧾 <b>LỆNH NẠP TIỀN GẦN ĐÂY</b>\n"]
    for d in deps:
        amt = d.actual_amount or d.amount
        lines.append(
            f"• <code>{esc(d.deposit_code)}</code> — <b>{fmt_vnd(amt)}</b> — {status_badge(d.status)} ({fmt_dt(d.created_at)})"
        )
    await safe_edit_or_send(callback, "\n".join(lines), reply_markup=wallet_menu_kb())
