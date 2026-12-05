from __future__ import annotations

import io
import sqlite3
import tempfile
from pathlib import Path

from aiogram import F, Router
from aiogram.filters import BaseFilter, Command
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    Message,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.tickets import format_ticket_thread
from app.bot.keyboards import (
    BTNS_ADMIN,
    admin_coupons_kb,
    admin_deposit_action_kb,
    admin_deposits_list_kb,
    admin_home_kb,
    admin_manual_order_kb,
    admin_product_manage_kb,
    admin_products_kb,
    admin_settings_kb,
    cancel_inline_kb,
    ticket_detail_kb,
)
from app.bot.notifications import (
    notify_deposit_approved,
    notify_deposit_rejected,
    notify_order_fulfilled,
    notify_order_refunded,
    notify_ticket_reply_to_user,
)
from app.bot.states import AdminStates
from app.bot.utils import (
    build_text_document,
    esc,
    fmt_dt,
    fmt_vnd,
    is_admin_tg,
    product_type_label,
    safe_edit_or_send,
    status_badge,
)
from app.config import get_settings
from app.models import Category, Deposit
from app.services.broadcast_service import send_broadcast
from app.services.catalog_service import (
    create_category,
    create_product,
    delete_category,
    delete_product,
    get_product_with_stock,
    list_categories,
    list_products,
    update_category,
    update_product,
)
from app.services.coupon_service import (
    CouponError,
    create_coupon,
    delete_coupon,
    list_coupons,
    toggle_coupon,
)
from app.services.order_service import (
    OrderError,
    fulfill_manual_order,
    get_order_by_id,
    list_orders,
    mark_order_processing,
    refund_order,
)
from app.services.payment_service import (
    approve_deposit,
    list_deposits,
    reject_deposit,
)
from app.services.settings_service import get_all_settings, set_setting
from app.services.stats_service import get_dashboard_stats
from app.services.stock_service import bulk_import_stock, export_available_stock
from app.services.ticket_service import (
    add_ticket_message,
    close_ticket,
    get_ticket_by_id,
    list_tickets,
)
from app.services.user_service import (
    adjust_wallet_balance,
    find_user_by_query,
    get_user_by_id,
    set_user_ban,
)


class AdminFilter(BaseFilter):
    async def __call__(self, event: Message | CallbackQuery) -> bool:
        user = event.from_user
        return bool(user and is_admin_tg(user.id))


router = Router(name="admin")
router.message.filter(AdminFilter())
router.callback_query.filter(AdminFilter())


async def _show_admin_home(target: Message | CallbackQuery, session: AsyncSession) -> None:
    stats = await get_dashboard_stats(session)
    cfg = get_settings()
    text = (
        f"⚙️ <b>BẢNG ĐIỀU KHIỂN QUẢN TRỊ (ADMIN)</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"💵 Doanh thu hôm nay: <b>{fmt_vnd(stats['revenue_today'])}</b> ({stats['orders_today']} đơn)\n"
        f"📈 Doanh thu 30 ngày: <b>{fmt_vnd(stats['revenue_30d'])}</b>\n"
        f"💳 Tiền nạp hôm nay: <b>{fmt_vnd(stats['deposits_today'])}</b>\n"
        f"👥 Khách hàng: <b>{stats['total_users']}</b> (+{stats['new_users_today']} hôm nay)\n"
        f"⏳ Chờ duyệt: <b>{stats['pending_orders']}</b> đơn thủ công | <b>{stats['pending_deposits']}</b> lệnh nạp | <b>{stats['open_tickets']}</b> ticket"
    )
    kb = admin_home_kb(
        pending_orders=stats["pending_orders"],
        pending_deposits=stats["pending_deposits"],
        open_tickets=stats["open_tickets"],
        web_url=cfg.normalized_base_url,
    )
    await safe_edit_or_send(target, text, reply_markup=kb)


@router.message(Command("admin"))
@router.message(F.text.in_(BTNS_ADMIN))
async def cmd_admin(message: Message, state: FSMContext, session: AsyncSession) -> None:
    await state.clear()
    await _show_admin_home(message, session)


@router.callback_query(F.data == "adm:home")
async def cb_admin_home(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    await state.clear()
    await callback.answer()
    await _show_admin_home(callback, session)


# --- Detailed Stats ---

@router.callback_query(F.data == "adm:stats")
async def cb_admin_stats(callback: CallbackQuery, session: AsyncSession) -> None:
    await callback.answer()
    st = await get_dashboard_stats(session)
    top_lines = "\n".join(
        f"  {i}. {esc(p['name'])} — {p['qty']} lượt ({fmt_vnd(p['revenue'])})"
        for i, p in enumerate(st["top_products"], start=1)
    ) or "  <i>Chưa có dữ liệu</i>"

    low_lines = "\n".join(
        f"  ⚠️ {esc(pws.product.name)}: còn <b>{pws.available_stock}</b>"
        for pws in st["low_stock"]
    ) or "  ✅ Kho hàng số ổn định"

    text = (
        f"📊 <b>BÁO CÁO KINH DOANH CHI TIẾT</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"• Hôm nay: <b>{fmt_vnd(st['revenue_today'])}</b> ({st['orders_today']} đơn)\n"
        f"• 7 ngày: <b>{fmt_vnd(st['revenue_7d'])}</b>\n"
        f"• 30 ngày: <b>{fmt_vnd(st['revenue_30d'])}</b>\n"
        f"• Toàn thời gian: <b>{fmt_vnd(st['revenue_total'])}</b> ({st['orders_total']} đơn)\n"
        f"• Tổng số dư ví khách: <b>{fmt_vnd(st['total_wallet_balance'])}</b>\n\n"
        f"🏆 <b>Top sản phẩm doanh thu cao:</b>\n{top_lines}\n\n"
        f"📦 <b>Cảnh báo sắp hết hàng (≤5):</b>\n{low_lines}"
    )
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="🔄 Làm mới", callback_data="adm:stats"))
    kb.row(InlineKeyboardButton(text="⬅️ Admin Home", callback_data="adm:home"))
    await safe_edit_or_send(callback, text, reply_markup=kb.as_markup())


# --- Database Backup ---

async def _send_db_backup(target: Message | CallbackQuery) -> None:
    cfg = get_settings()
    msg_obj = target.message if isinstance(target, CallbackQuery) else target
    if not cfg.is_sqlite or ":memory:" in cfg.database_url:
        if msg_obj:
            await msg_obj.answer(
                "ℹ️ Hệ thống đang dùng PostgreSQL. Trên VPS chạy lệnh:\n"
                "<code>docker compose exec postgres pg_dump -U shopuser shopdb &gt; backup.sql</code>"
            )
        return

    db_rel = cfg.database_url.split(":///", 1)[1]
    src_path = Path(db_rel)
    if not src_path.exists():
        if msg_obj:
            await msg_obj.answer("❌ Không tìm thấy file SQLite để sao lưu.")
        return

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    try:
        src_conn = sqlite3.connect(str(src_path))
        dst_conn = sqlite3.connect(str(tmp_path))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()

        if msg_obj:
            await msg_obj.answer_document(
                FSInputFile(str(tmp_path), filename="shop_backup.db"),
                caption="💾 <b>Sao lưu SQLite hoàn tất (WAL-safe snapshot)</b>",
            )
    finally:
        tmp_path.unlink(missing_ok=True)


@router.message(Command("backup"))
async def cmd_backup(message: Message) -> None:
    await _send_db_backup(message)


@router.callback_query(F.data == "adm:backup")
async def cb_backup(callback: CallbackQuery) -> None:
    await callback.answer("Đang đóng gói backup...")
    await _send_db_backup(callback)


# --- Pending Manual Orders ---

@router.callback_query(F.data == "adm:pending_orders")
async def cb_pending_orders(callback: CallbackQuery, session: AsyncSession) -> None:
    await callback.answer()
    pend, _ = await list_orders(session, status="pending", limit=20)
    proc, _ = await list_orders(session, status="processing", limit=20)
    orders = pend + proc
    if not orders:
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text="⬅️ Admin Home", callback_data="adm:home"))
        await safe_edit_or_send(
            callback, "✅ Hiện không có đơn dịch vụ / thủ công nào đang chờ xử lý!", reply_markup=kb.as_markup()
        )
        return
    kb = InlineKeyboardBuilder()
    for o in orders[:20]:
        icon = "⏳" if o.status == "pending" else "⚙️"
        kb.row(
            InlineKeyboardButton(
                text=f"{icon} {o.order_code} • {fmt_vnd(o.total_amount)}",
                callback_data=f"adm:ord:{o.id}",
            )
        )
    kb.row(InlineKeyboardButton(text="⬅️ Admin Home", callback_data="adm:home"))
    await safe_edit_or_send(
        callback,
        f"🛠️ <b>ĐƠN THỦ CÔNG CẦN XỬ LÝ ({len(orders)})</b>\nChọn đơn để bàn giao hoặc hoàn tiền:",
        reply_markup=kb.as_markup(),
    )


@router.callback_query(F.data.startswith("adm:ord:"))
async def cb_admin_order_detail(callback: CallbackQuery, session: AsyncSession) -> None:
    oid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    order = await get_order_by_id(session, oid)
    if order is None:
        await callback.answer("Không tìm thấy đơn hàng!", show_alert=True)
        return
    await callback.answer()
    u = order.user
    ulabel = f"{u.full_name} (@{u.username})" if u and u.username else (u.full_name if u else f"U#{order.user_id}")
    items_txt = "\n".join(f"• {esc(i.product_name)} ×{i.quantity} ({fmt_vnd(i.line_total)})" for i in order.items)
    text = (
        f"🧾 <b>QUẢN LÝ ĐƠN {esc(order.order_code)}</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"• Trạng thái: <b>{status_badge(order.status)}</b>\n"
        f"• Khách: {esc(ulabel)} (TG: <code>{u.tg_id if u else ''}</code>)\n"
        f"• Thời gian: {fmt_dt(order.created_at)}\n"
        f"• Sản phẩm:\n{items_txt}\n"
        f"• Tổng: <b>{fmt_vnd(order.total_amount)}</b>\n"
        f"• Yêu cầu của khách:\n<blockquote>{esc(order.customer_note or 'Không có')}</blockquote>"
    )
    await safe_edit_or_send(callback, text, reply_markup=admin_manual_order_kb(order.id, order.status))


@router.callback_query(F.data.startswith("adm:ord_proc:"))
async def cb_admin_order_proc(callback: CallbackQuery, session: AsyncSession) -> None:
    oid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    try:
        order = await mark_order_processing(session, oid, handled_by=callback.from_user.id)
        await callback.answer("⚙️ Đã chuyển trạng thái Đang xử lý!")
        if callback.bot and order.user:
            from app.bot.notifications import notify_user
            from app.i18n import t
            await notify_user(
                callback.bot,
                order.user.tg_id,
                t("notif_order_processing", order.user.language, code=esc(order.order_code)),
            )
        await safe_edit_or_send(
            callback,
            f"⚙️ Đơn <code>{esc(order.order_code)}</code> đã chuyển sang <b>Đang xử lý</b>.",
            reply_markup=admin_manual_order_kb(order.id, order.status),
        )
    except OrderError as exc:
        await callback.answer(str(exc), show_alert=True)


@router.callback_query(F.data.startswith("adm:ord_done:"))
async def cb_admin_order_done_start(callback: CallbackQuery, state: FSMContext) -> None:
    oid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    await state.set_state(AdminStates.fulfill_order)
    await state.update_data(target_order_id=oid)
    await callback.answer()
    if callback.message:
        await callback.message.answer(
            "✅ <b>BÀN GIAO KẾT QUẢ ĐƠN HÀNG</b>\n"
            "Nhập nội dung kết quả (tài khoản, link hoàn thành, mã vận đơn...) để gửi thẳng cho khách:",
            reply_markup=cancel_inline_kb("adm:pending_orders"),
        )


@router.message(AdminStates.fulfill_order)
async def msg_admin_order_done_exec(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    note = (message.text or "").strip()
    if not note:
        await message.answer("❌ Vui lòng nhập nội dung bàn giao.")
        return
    data = await state.get_data()
    oid = int(data.get("target_order_id", 0))
    try:
        order = await fulfill_manual_order(session, oid, note, handled_by=message.from_user.id)  # type: ignore[union-attr]
        await state.clear()
        if order.user:
            await notify_order_fulfilled(
                message.bot,
                user_tg_id=order.user.tg_id,
                order_code=order.order_code,
                delivery_note=note,
                user_lang=order.user.language,
            )
        await message.answer(f"✅ Đã hoàn thành đơn <code>{esc(order.order_code)}</code> và gửi kết quả cho khách!")
    except OrderError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")


@router.callback_query(F.data.startswith("adm:ord_refund:"))
async def cb_admin_order_refund_start(callback: CallbackQuery, state: FSMContext) -> None:
    oid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    await state.set_state(AdminStates.refund_order)
    await state.update_data(target_order_id=oid)
    await callback.answer()
    if callback.message:
        await callback.message.answer(
            "↩️ <b>HOÀN TIỀN ĐƠN HÀNG</b>\nNhập lý do hoàn tiền (số tiền sẽ tự động cộng lại vào ví khách):",
            reply_markup=cancel_inline_kb("adm:pending_orders"),
        )


@router.message(AdminStates.refund_order)
async def msg_admin_order_refund_exec(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    reason = (message.text or "").strip() or "Hoàn tiền theo yêu cầu"
    data = await state.get_data()
    oid = int(data.get("target_order_id", 0))
    try:
        order, user = await refund_order(session, oid, reason=reason, handled_by=message.from_user.id)  # type: ignore[union-attr]
        await state.clear()
        await notify_order_refunded(
            message.bot,
            user_tg_id=user.tg_id,
            order_code=order.order_code,
            amount=order.total_amount,
            reason=reason,
            new_balance=user.balance,
            user_lang=user.language,
        )
        await message.answer(
            f"↩️ Đã hoàn <b>{fmt_vnd(order.total_amount)}</b> cho đơn <code>{esc(order.order_code)}</code>!"
        )
    except OrderError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")


# --- Pending Deposits ---

@router.callback_query(F.data == "adm:pending_deposits")
async def cb_pending_deposits(callback: CallbackQuery, session: AsyncSession) -> None:
    await callback.answer()
    deps, _ = await list_deposits(session, status="pending", limit=20)
    if not deps:
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text="⬅️ Admin Home", callback_data="adm:home"))
        await safe_edit_or_send(
            callback, "✅ Không có lệnh nạp tiền nào đang chờ duyệt!", reply_markup=kb.as_markup()
        )
        return
    await safe_edit_or_send(
        callback,
        f"💳 <b>LỆNH NẠP TIỀN CHỜ DUYỆT ({len(deps)})</b>",
        reply_markup=admin_deposits_list_kb(deps),
    )


@router.callback_query(F.data.startswith("adm:dep_view:"))
async def cb_admin_dep_view(callback: CallbackQuery, session: AsyncSession) -> None:
    did = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    dep = await session.get(Deposit, did)
    if dep is None:
        await callback.answer("Không tìm thấy lệnh nạp!", show_alert=True)
        return
    await callback.answer()
    user = await get_user_by_id(session, dep.user_id)
    ulabel = f"{user.full_name} (@{user.username})" if user and user.username else f"U#{dep.user_id}"
    text = (
        f"💳 <b>CHI TIẾT LỆNH NẠP {esc(dep.deposit_code)}</b>\n"
        f"• Khách: {esc(ulabel)}\n"
        f"• Số tiền: <b>{fmt_vnd(dep.amount)}</b>\n"
        f"• Trạng thái: {status_badge(dep.status)}\n"
        f"• Tạo lúc: {fmt_dt(dep.created_at)}\n"
        f"• Ghi chú: {esc(dep.note or 'Không có')}"
    )
    kb = admin_deposit_action_kb(dep.id) if dep.status == "pending" else cancel_inline_kb("adm:pending_deposits")
    if dep.receipt_file_id and callback.message:
        try:
            await callback.message.answer_photo(photo=dep.receipt_file_id, caption=text, reply_markup=kb)
            return
        except Exception:
            pass
    await safe_edit_or_send(callback, text, reply_markup=kb)


@router.callback_query(F.data.startswith("adm:dep_ok:"))
async def cb_admin_dep_approve(callback: CallbackQuery, session: AsyncSession) -> None:
    did = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    try:
        dep, user, changed = await approve_deposit(
            session, did, approved_by=callback.from_user.id, method="manual"
        )
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    if not changed:
        await callback.answer("⚠️ Lệnh nạp này đã được xử lý trước đó!", show_alert=True)
        return

    await callback.answer("✅ Đã duyệt cộng tiền!")
    ulabel = f"{user.full_name} (@{user.username})" if user.username else user.full_name
    await notify_deposit_approved(
        callback.bot,
        user_tg_id=user.tg_id,
        user_label=ulabel,
        deposit_code=dep.deposit_code,
        credited_amount=dep.actual_amount or dep.amount,
        new_balance=user.balance,
        method="manual",
        user_lang=user.language,
    )
    if callback.message:
        await callback.message.answer(
            f"✅ Đã duyệt lệnh <code>{esc(dep.deposit_code)}</code> (+{fmt_vnd(dep.actual_amount or dep.amount)})."
        )


@router.callback_query(F.data.startswith("adm:dep_no:"))
async def cb_admin_dep_reject(callback: CallbackQuery, session: AsyncSession) -> None:
    did = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    try:
        dep, user, changed = await reject_deposit(
            session, did, approved_by=callback.from_user.id, note="Không tìm thấy giao dịch khớp"
        )
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    if not changed:
        await callback.answer("⚠️ Lệnh nạp này đã được xử lý trước đó!", show_alert=True)
        return
    await callback.answer("❌ Đã từ chối lệnh nạp.")
    await notify_deposit_rejected(
        callback.bot,
        user_tg_id=user.tg_id,
        deposit_code=dep.deposit_code,
        reason=dep.note or "Bị từ chối bởi Admin",
        user_lang=user.language,
    )
    if callback.message:
        await callback.message.answer(f"❌ Đã từ chối lệnh <code>{esc(dep.deposit_code)}</code>.")


# --- Categories Management ---

async def _render_admin_cats(callback: CallbackQuery, session: AsyncSession) -> None:
    cats = await list_categories(session, active_only=False)
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="➕ Thêm danh mục mới", callback_data="adm:cat_add"))
    for c, cnt in cats:
        vis = "🟢" if c.is_active else "🔴"
        kb.row(
            InlineKeyboardButton(
                text=f"{vis} {c.emoji} {c.name} ({cnt} SP)",
                callback_data=f"adm:cat_toggle:{c.id}",
            ),
            InlineKeyboardButton(text="🗑️ Xóa", callback_data=f"adm:cat_del:{c.id}"),
        )
    kb.row(InlineKeyboardButton(text="⬅️ Admin Home", callback_data="adm:home"))
    await safe_edit_or_send(
        callback,
        "📂 <b>QUẢN LÝ DANH MỤC</b>\nBấm vào tên danh mục để ẩn/hiện nhanh:",
        reply_markup=kb.as_markup(),
    )


@router.callback_query(F.data == "adm:cats")
async def cb_admin_cats(callback: CallbackQuery, session: AsyncSession) -> None:
    await callback.answer()
    await _render_admin_cats(callback, session)


@router.callback_query(F.data.startswith("adm:cat_toggle:"))
async def cb_admin_cat_toggle(callback: CallbackQuery, session: AsyncSession) -> None:
    cid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    cat = await session.get(Category, cid)
    if cat is None:
        await callback.answer("Không tìm thấy danh mục!", show_alert=True)
        return
    await update_category(session, cid, is_active=not cat.is_active)
    await callback.answer("✅ Đã đổi trạng thái danh mục!")
    await _render_admin_cats(callback, session)


@router.callback_query(F.data == "adm:cat_add")
async def cb_admin_cat_add(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.add_category)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        "➕ <b>THÊM DANH MỤC MỚI</b>\n"
        "Nhập theo định dạng: <code>Emoji | Tên danh mục | Mô tả</code>\n"
        "Ví dụ: <code>🔑 | Tài khoản AI & Key | Giao tự động 24/7</code>\n"
        "(Hoặc chỉ nhập tên danh mục)",
        reply_markup=cancel_inline_kb("adm:cats"),
    )


@router.message(AdminStates.add_category)
async def msg_admin_cat_add(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    raw = (message.text or "").strip()
    if not raw:
        await message.answer("❌ Nội dung trống.")
        return
    parts = [p.strip() for p in raw.split("|")]
    if len(parts) >= 2:
        emoji, name = parts[0], parts[1]
        desc = parts[2] if len(parts) >= 3 else ""
    else:
        emoji, name, desc = "📦", parts[0], ""
    cat = await create_category(session, name=name, emoji=emoji, description=desc)
    await state.clear()
    await message.answer(f"✅ Đã tạo danh mục <b>{esc(cat.emoji)} {esc(cat.name)}</b> (ID #{cat.id}).")


@router.callback_query(F.data.startswith("adm:cat_del:"))
async def cb_admin_cat_del(callback: CallbackQuery, session: AsyncSession) -> None:
    cid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    await delete_category(session, cid)
    await callback.answer("🗑️ Đã xóa danh mục!")
    await _render_admin_cats(callback, session)


# --- Products & Inventory Management ---

async def _render_admin_prods(callback: CallbackQuery, session: AsyncSession) -> None:
    items = await list_products(session, active_only=False, limit=30)
    await safe_edit_or_send(
        callback,
        f"📦 <b>QUẢN LÝ SẢN PHẨM & KHO HÀNG ({len(items)})</b>\nBấm vào sản phẩm để nhập kho, sửa giá hoặc ẩn/hiện:",
        reply_markup=admin_products_kb(items),
    )


@router.callback_query(F.data == "adm:prods")
async def cb_admin_prods(callback: CallbackQuery, session: AsyncSession) -> None:
    await callback.answer()
    await _render_admin_prods(callback, session)


@router.callback_query(F.data == "adm:add_prod")
async def cb_admin_add_prod_step1(callback: CallbackQuery, session: AsyncSession) -> None:
    cats = await list_categories(session, active_only=False)
    if not cats:
        await callback.answer("Hãy tạo ít nhất 1 danh mục trước!", show_alert=True)
        return
    await callback.answer()
    kb = InlineKeyboardBuilder()
    for c, _ in cats:
        kb.row(InlineKeyboardButton(text=f"{c.emoji} {c.name}", callback_data=f"adm:addprod_cat:{c.id}"))
    kb.row(InlineKeyboardButton(text="❌ Hủy", callback_data="adm:prods"))
    await safe_edit_or_send(
        callback, "➕ <b>THÊM SẢN PHẨM (Bước 1/5)</b>\nChọn danh mục cho sản phẩm:", reply_markup=kb.as_markup()
    )


@router.callback_query(F.data.startswith("adm:addprod_cat:"))
async def cb_admin_add_prod_step2(callback: CallbackQuery, state: FSMContext) -> None:
    cid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    await state.update_data(new_prod_cat_id=cid)
    await state.set_state(AdminStates.add_product_type)
    await callback.answer()
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="⚡ Sản phẩm số giao tự động", callback_data="adm:ptype:digital_auto"),
    )
    kb.row(
        InlineKeyboardButton(text="🛠️ Dịch vụ / Giao thủ công", callback_data="adm:ptype:manual_service"),
    )
    kb.row(InlineKeyboardButton(text="❌ Hủy", callback_data="adm:prods"))
    await safe_edit_or_send(
        callback, "➕ <b>THÊM SẢN PHẨM (Bước 2/5)</b>\nChọn loại sản phẩm:", reply_markup=kb.as_markup()
    )


@router.callback_query(AdminStates.add_product_type, F.data.startswith("adm:ptype:"))
async def cb_admin_add_prod_step3(callback: CallbackQuery, state: FSMContext) -> None:
    ptype = callback.data.split(":")[2]  # type: ignore[union-attr]
    await state.update_data(new_prod_type=ptype)
    await state.set_state(AdminStates.add_product_name)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        "➕ <b>THÊM SẢN PHẨM (Bước 3/5)</b>\nNhập <b>tên sản phẩm</b>:",
        reply_markup=cancel_inline_kb("adm:prods"),
    )


@router.message(AdminStates.add_product_name)
async def msg_admin_add_prod_name(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()
    if not name:
        await message.answer("❌ Tên sản phẩm không được trống.")
        return
    await state.update_data(new_prod_name=name)
    await state.set_state(AdminStates.add_product_price)
    await message.answer("Bước 4/5: Nhập <b>giá bán (VNĐ)</b> (ví dụ: <code>49000</code>):")


@router.message(AdminStates.add_product_price)
async def msg_admin_add_prod_price(message: Message, state: FSMContext) -> None:
    cleaned = (message.text or "").replace(".", "").replace(",", "").strip()
    if not cleaned.isdigit():
        await message.answer("❌ Giá phải là số nguyên (VNĐ).")
        return
    await state.update_data(new_prod_price=int(cleaned))
    await state.set_state(AdminStates.add_product_desc)
    await message.answer(
        "Bước 5/5: Nhập <b>mô tả sản phẩm</b> (gửi <code>-</code> nếu bỏ qua):"
    )


@router.message(AdminStates.add_product_desc)
async def msg_admin_add_prod_desc(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    desc = (message.text or "").strip()
    if desc == "-":
        desc = ""
    data = await state.get_data()
    if data.get("new_prod_type") == "manual_service":
        await state.update_data(new_prod_desc=desc)
        await state.set_state(AdminStates.add_product_prompt)
        await message.answer(
            "📝 Sản phẩm thuộc loại <b>thủ công / dịch vụ</b>.\n"
            "Nhập câu nhắc yêu cầu khách cung cấp thông tin khi đặt đơn (VD: <i>Nhập email cần nâng cấp hoặc SĐT & địa chỉ giao hàng</i>):"
        )
        return

    prod = await create_product(
        session,
        category_id=int(data["new_prod_cat_id"]),
        name=str(data["new_prod_name"]),
        price=int(data["new_prod_price"]),
        product_type="digital_auto",
        description=desc,
    )
    await state.clear()
    pws = await get_product_with_stock(session, prod.id)
    assert pws is not None
    await message.answer(
        f"✅ Đã tạo sản phẩm tự động <b>{esc(prod.name)}</b> ({fmt_vnd(prod.price)})!\n"
        f"Bấm nút bên dưới để nạp hàng vào kho ngay:",
        reply_markup=admin_product_manage_kb(pws),
    )


@router.message(AdminStates.add_product_prompt)
async def msg_admin_add_prod_prompt(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    prompt = (message.text or "").strip()
    data = await state.get_data()
    prod = await create_product(
        session,
        category_id=int(data["new_prod_cat_id"]),
        name=str(data["new_prod_name"]),
        price=int(data["new_prod_price"]),
        product_type="manual_service",
        description=str(data.get("new_prod_desc", "")),
        input_prompt=prompt,
    )
    await state.clear()
    pws = await get_product_with_stock(session, prod.id)
    assert pws is not None
    await message.answer(
        f"✅ Đã tạo dịch vụ / sản phẩm thủ công <b>{esc(prod.name)}</b> ({fmt_vnd(prod.price)})!",
        reply_markup=admin_product_manage_kb(pws),
    )


async def _render_admin_prod_detail(
    callback: CallbackQuery, session: AsyncSession, pid: int
) -> None:
    pws = await get_product_with_stock(session, pid)
    if pws is None:
        return
    p = pws.product
    text = (
        f"📦 <b>QUẢN LÝ SP #{p.id}: {esc(p.name)}</b>\n"
        f"• Danh mục: {esc(pws.category_name)}\n"
        f"• Loại: {product_type_label(p.product_type)}\n"
        f"• Giá bán: <b>{fmt_vnd(p.price)}</b>\n"
        f"• Kho sẵn có: <b>{pws.available_stock if pws.is_digital else 'Không giới hạn'}</b>\n"
        f"• Đã bán: <b>{p.sold_count}</b> | Hiển thị: {'🟢 Đang bán' if p.is_active else '🔴 Đang ẩn'}"
    )
    await safe_edit_or_send(callback, text, reply_markup=admin_product_manage_kb(pws))


@router.callback_query(F.data.startswith("adm:prod:"))
async def cb_admin_prod_detail(callback: CallbackQuery, session: AsyncSession) -> None:
    pid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    pws = await get_product_with_stock(session, pid)
    if pws is None:
        await callback.answer("Không tìm thấy sản phẩm!", show_alert=True)
        return
    await callback.answer()
    await _render_admin_prod_detail(callback, session, pid)


@router.callback_query(F.data.startswith("adm:stock_in:"))
async def cb_admin_stock_in(callback: CallbackQuery, state: FSMContext) -> None:
    pid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    await state.set_state(AdminStates.import_stock)
    await state.update_data(stock_prod_id=pid)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        "📥 <b>NẠP KHO HÀNG SỐ</b>\n"
        "Gửi danh sách tài khoản / key (<b>mỗi dòng 1 sản phẩm</b>) HOẶC tải lên file <code>.txt</code>.\n"
        "Hệ thống tự động loại bỏ dòng trống & lọc trùng!",
        reply_markup=cancel_inline_kb(f"adm:prod:{pid}"),
    )


@router.message(AdminStates.import_stock)
async def msg_admin_stock_in(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    data = await state.get_data()
    pid = int(data.get("stock_prod_id", 0))
    raw_content = ""

    if message.document:
        buf = io.BytesIO()
        await message.bot.download(message.document, destination=buf)  # type: ignore[union-attr]
        raw_content = buf.getvalue().decode("utf-8", errors="replace")
    elif message.text:
        raw_content = message.text
    else:
        await message.answer("❌ Vui lòng dán văn bản hoặc gửi file .txt.")
        return

    try:
        res = await bulk_import_stock(session, pid, raw_content, deduplicate=True)
    except ValueError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")
        return

    await state.clear()
    await message.answer(
        f"✅ <b>NẠP KHO THÀNH CÔNG!</b>\n"
        f"• Thêm mới: <b>+{res.added}</b>\n"
        f"• Bỏ qua do trùng: <b>{res.duplicates}</b>\n"
        f"• Tổng tồn kho khả dụng: <b>{res.total_available}</b>"
    )


@router.callback_query(F.data.startswith("adm:stock_out:"))
async def cb_admin_stock_out(callback: CallbackQuery, session: AsyncSession) -> None:
    pid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    lines = await export_available_stock(session, pid)
    if not lines:
        await callback.answer("Kho sản phẩm này đang trống!", show_alert=True)
        return
    await callback.answer("Đang xuất file kho...")
    doc = build_text_document(f"stock_product_{pid}.txt", "\n".join(lines))
    if callback.message:
        await callback.message.answer_document(doc, caption=f"📤 Kho chưa bán SP #{pid} ({len(lines)} mục)")


@router.callback_query(F.data.startswith("adm:prod_price:"))
async def cb_admin_prod_price(callback: CallbackQuery, state: FSMContext) -> None:
    pid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    await state.set_state(AdminStates.edit_product_price)
    await state.update_data(edit_prod_id=pid)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        "💲 Nhập <b>giá bán mới (VNĐ)</b>:",
        reply_markup=cancel_inline_kb(f"adm:prod:{pid}"),
    )


@router.message(AdminStates.edit_product_price)
async def msg_admin_prod_price(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    cleaned = (message.text or "").replace(".", "").replace(",", "").strip()
    if not cleaned.isdigit():
        await message.answer("❌ Giá không hợp lệ.")
        return
    data = await state.get_data()
    pid = int(data.get("edit_prod_id", 0))
    prod = await update_product(session, pid, price=int(cleaned))
    await state.clear()
    await message.answer(f"✅ Đã cập nhật giá <b>{esc(prod.name)}</b> thành <b>{fmt_vnd(prod.price)}</b>.")


@router.callback_query(F.data.startswith("adm:prod_toggle:"))
async def cb_admin_prod_toggle(callback: CallbackQuery, session: AsyncSession) -> None:
    pid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    pws = await get_product_with_stock(session, pid)
    if pws is None:
        await callback.answer("Không tìm thấy SP", show_alert=True)
        return
    await update_product(session, pid, is_active=not pws.product.is_active)
    await callback.answer("✅ Đã đổi trạng thái hiển thị!")
    await _render_admin_prod_detail(callback, session, pid)


@router.callback_query(F.data.startswith("adm:prod_del:"))
async def cb_admin_prod_del(callback: CallbackQuery, session: AsyncSession) -> None:
    pid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    await delete_product(session, pid)
    await callback.answer("🗑️ Đã xóa sản phẩm!")
    await _render_admin_prods(callback, session)


# --- User Lookup, Balance Adjust, Ban ---

@router.callback_query(F.data == "adm:users")
async def cb_admin_users(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.find_user)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        "👥 <b>TRA CỨU & QUẢN LÝ KHÁCH HÀNG</b>\n"
        "Nhập <code>@username</code>, <code>Telegram ID</code> hoặc <code>User ID (#)</code>:",
        reply_markup=cancel_inline_kb("adm:home"),
    )


def _user_manage_kb(user_id: int, is_banned: bool):
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="💰 Cộng / Trừ số dư", callback_data=f"adm:u_bal:{user_id}"))
    kb.row(
        InlineKeyboardButton(
            text="🔓 Mở khóa (Unban)" if is_banned else "🚫 Khóa tài khoản (Ban)",
            callback_data=f"adm:u_ban:{user_id}",
        )
    )
    kb.row(InlineKeyboardButton(text="⬅️ Admin Home", callback_data="adm:home"))
    return kb.as_markup()


@router.message(AdminStates.find_user)
async def msg_admin_find_user(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    q = (message.text or "").strip()
    user = await find_user_by_query(session, q)
    if user is None:
        await message.answer(f"❌ Không tìm thấy khách hàng nào khớp <code>{esc(q)}</code>.")
        return
    await state.clear()
    await message.answer(
        f"👤 <b>HỒ SƠ KHÁCH HÀNG #{user.id}</b>\n"
        f"• Tên: <b>{esc(user.full_name)}</b> (@{esc(user.username or 'none')})\n"
        f"• TG ID: <code>{user.tg_id}</code>\n"
        f"• Số dư ví: <b>{fmt_vnd(user.balance)}</b>\n"
        f"• Đã nạp: {fmt_vnd(user.total_deposited)} | Đã mua: {fmt_vnd(user.total_spent)}\n"
        f"• Trạng thái: {'🚫 ĐANG BỊ KHÓA' if user.is_banned else '🟢 Hoạt động'}",
        reply_markup=_user_manage_kb(user.id, user.is_banned),
    )


@router.callback_query(F.data.startswith("adm:u_bal:"))
async def cb_admin_user_bal(callback: CallbackQuery, state: FSMContext) -> None:
    uid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    await state.set_state(AdminStates.adjust_user_balance)
    await state.update_data(target_user_id=uid)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        "💰 <b>ĐIỀU CHỈNH SỐ DƯ KHÁCH HÀNG</b>\n"
        "Nhập: <code>+50000 Lý do cộng</code> hoặc <code>-20000 Lý do trừ</code>:",
        reply_markup=cancel_inline_kb("adm:home"),
    )


@router.message(AdminStates.adjust_user_balance)
async def msg_admin_user_bal_exec(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    raw = (message.text or "").strip()
    parts = raw.split(maxsplit=1)
    try:
        delta = int(parts[0].replace(".", "").replace(",", ""))
    except Exception:
        await message.answer("❌ Cú pháp sai. VD: <code>+50000 Thưởng nạp</code> hoặc <code>-10000 Trừ nhầm</code>")
        return
    reason = parts[1] if len(parts) > 1 else "Admin điều chỉnh số dư"
    data = await state.get_data()
    uid = int(data.get("target_user_id", 0))
    tx_type = "admin_credit" if delta > 0 else "admin_debit"
    try:
        user, _ = await adjust_wallet_balance(
            session,
            user_id=uid,
            delta=delta,
            tx_type=tx_type,
            description=reason,
            allow_negative=True,
        )
    except ValueError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")
        return

    await state.clear()
    sign = "+" if delta > 0 else ""
    from app.bot.notifications import notify_user
    from app.i18n import t
    await notify_user(
        message.bot,
        user.tg_id,
        t(
            "notif_admin_bal",
            user.language,
            sign=sign,
            amt=fmt_vnd(delta, user.language),
            reason=esc(reason),
            balance=fmt_vnd(user.balance, user.language),
        ),
    )
    await message.answer(
        f"✅ Đã cập nhật ví user #{user.id}: <b>{sign}{fmt_vnd(delta)}</b> → Số dư mới: <b>{fmt_vnd(user.balance)}</b>."
    )


@router.callback_query(F.data.startswith("adm:u_ban:"))
async def cb_admin_user_ban(callback: CallbackQuery, session: AsyncSession) -> None:
    uid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    user = await get_user_by_id(session, uid)
    if user is None:
        await callback.answer("Không tìm thấy user!", show_alert=True)
        return
    updated = await set_user_ban(session, uid, not user.is_banned, reason="Khóa bởi Admin")
    await callback.answer("🚫 Đã khóa tài khoản!" if updated.is_banned else "🔓 Đã mở khóa!")
    await safe_edit_or_send(
        callback,
        f"👤 User #{updated.id} ({esc(updated.full_name)}) — Trạng thái mới: {'🚫 BỊ KHÓA' if updated.is_banned else '🟢 Hoạt động'}",
        reply_markup=_user_manage_kb(updated.id, updated.is_banned),
    )


# --- Coupons ---

async def _render_admin_coupons(callback: CallbackQuery, session: AsyncSession) -> None:
    coupons = await list_coupons(session)
    await safe_edit_or_send(
        callback,
        "🎟️ <b>QUẢN LÝ MÃ GIẢM GIÁ</b>\nBấm vào mã để bật/tắt nhanh:",
        reply_markup=admin_coupons_kb(coupons),
    )


@router.callback_query(F.data == "adm:coupons")
async def cb_admin_coupons(callback: CallbackQuery, session: AsyncSession) -> None:
    await callback.answer()
    await _render_admin_coupons(callback, session)


@router.callback_query(F.data == "adm:coupon_add")
async def cb_admin_coupon_add(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.add_coupon)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        "➕ <b>TẠO MÃ GIẢM GIÁ</b>\n"
        "Nhập theo cú pháp:\n<code>CODE | percent hoặc fixed | giá_trị | đơn_tối_thiểu | tổng_lượt</code>\n"
        "Ví dụ:\n<code>SALE10 | percent | 10 | 50000 | 100</code>\n"
        "<code>GIAM20K | fixed | 20000 | 100000 | 50</code>",
        reply_markup=cancel_inline_kb("adm:coupons"),
    )


@router.message(AdminStates.add_coupon)
async def msg_admin_coupon_add(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    parts = [p.strip() for p in (message.text or "").split("|")]
    if len(parts) < 3:
        await message.answer("❌ Thiếu tham số. VD: <code>SALE10 | percent | 10 | 50000 | 100</code>")
        return
    try:
        code = parts[0]
        dtype = parts[1].lower()
        dval = int(parts[2])
        min_ord = int(parts[3]) if len(parts) >= 4 and parts[3].isdigit() else 0
        max_uses = int(parts[4]) if len(parts) >= 5 and parts[4].isdigit() else None
        c = await create_coupon(
            session,
            code=code,
            discount_type=dtype,
            discount_value=dval,
            min_order_amount=min_ord,
            max_uses=max_uses,
        )
        await state.clear()
        await message.answer(f"✅ Đã tạo mã giảm giá <code>{esc(c.code)}</code>!")
    except (CouponError, ValueError) as exc:
        await message.answer(f"❌ {esc(str(exc))}")


@router.callback_query(F.data.startswith("adm:coupon_toggle:"))
async def cb_admin_coupon_toggle(callback: CallbackQuery, session: AsyncSession) -> None:
    cid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    await toggle_coupon(session, cid)
    await callback.answer("✅ Đã cập nhật mã!")
    await _render_admin_coupons(callback, session)


@router.callback_query(F.data.startswith("adm:coupon_del:"))
async def cb_admin_coupon_del(callback: CallbackQuery, session: AsyncSession) -> None:
    cid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    await delete_coupon(session, cid)
    await callback.answer("🗑️ Đã xóa mã!")
    await _render_admin_coupons(callback, session)


# --- Admin Tickets ---

@router.callback_query(F.data == "adm:tickets")
async def cb_admin_tickets(callback: CallbackQuery, session: AsyncSession) -> None:
    await callback.answer()
    tks = await list_tickets(session, limit=20)
    kb = InlineKeyboardBuilder()
    for tk in tks:
        if tk.status == "closed":
            continue
        icon = "🟡" if tk.status == "open" else "🔵"
        kb.row(
            InlineKeyboardButton(
                text=f"{icon} {tk.ticket_code} — {tk.subject[:26]}",
                callback_data=f"adm:tkview:{tk.id}",
            )
        )
    kb.row(InlineKeyboardButton(text="⬅️ Admin Home", callback_data="adm:home"))
    await safe_edit_or_send(callback, "🎫 <b>TICKET HỖ TRỢ ĐANG MỞ</b>", reply_markup=kb.as_markup())


@router.callback_query(F.data.startswith("adm:tkview:"))
async def cb_admin_tkview(callback: CallbackQuery, session: AsyncSession) -> None:
    tid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    tk = await get_ticket_by_id(session, tid)
    if tk is None:
        await callback.answer("Không tìm thấy ticket!", show_alert=True)
        return
    await callback.answer()
    await safe_edit_or_send(
        callback, format_ticket_thread(tk), reply_markup=ticket_detail_kb(tk, is_admin_view=True)
    )


@router.callback_query(F.data.startswith("adm:tkreply:"))
async def cb_admin_tkreply_start(callback: CallbackQuery, state: FSMContext) -> None:
    tid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    await state.set_state(AdminStates.reply_ticket)
    await state.update_data(adm_reply_tid=tid)
    await callback.answer()
    if callback.message:
        await callback.message.answer(
            "💬 Nhập nội dung trả lời khách hàng cho ticket này:",
            reply_markup=cancel_inline_kb(f"adm:tkview:{tid}"),
        )


@router.message(AdminStates.reply_ticket)
async def msg_admin_tkreply_send(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    body = (message.text or "").strip()
    if not body:
        await message.answer("❌ Nội dung trống.")
        return
    data = await state.get_data()
    tid = int(data.get("adm_reply_tid", 0))
    tk = await add_ticket_message(
        session,
        ticket_id=tid,
        sender_role="admin",
        message=body,
        sender_id=message.from_user.id if message.from_user else 0,
    )
    await state.clear()
    if tk.user:
        await notify_ticket_reply_to_user(
            message.bot,
            user_tg_id=tk.user.tg_id,
            ticket_id=tk.id,
            ticket_code=tk.ticket_code,
            reply_text=body,
            user_lang=tk.user.language,
        )
    await message.answer(f"✅ Đã phản hồi ticket <code>{esc(tk.ticket_code)}</code>!")


@router.callback_query(F.data.startswith("adm:tkclose:"))
async def cb_admin_tkclose(callback: CallbackQuery, session: AsyncSession) -> None:
    tid = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    tk = await close_ticket(session, tid)
    await callback.answer("🔒 Đã đóng ticket!")
    await safe_edit_or_send(
        callback, f"🔒 Ticket <code>{esc(tk.ticket_code)}</code> đã được đóng.", reply_markup=cancel_inline_kb("adm:tickets")
    )


# --- Broadcast ---

@router.callback_query(F.data == "adm:broadcast")
async def cb_admin_broadcast(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.broadcast_message)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        "📣 <b>GỬI THÔNG BÁO HÀNG LOẠT (BROADCAST)</b>\n"
        "Gửi tin nhắn văn bản hoặc ảnh kèm chú thích (hỗ trợ HTML) để phát tới toàn bộ khách hàng:",
        reply_markup=cancel_inline_kb("adm:home"),
    )


@router.message(AdminStates.broadcast_message)
async def msg_admin_broadcast_exec(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    await state.clear()
    photo_id = message.photo[-1].file_id if message.photo else None
    text = (message.caption if photo_id else message.text) or ""
    if not text.strip() and not photo_id:
        await message.answer("❌ Nội dung trống.")
        return

    status_msg = await message.answer("📣 Đang tiến hành gửi broadcast tới khách hàng...")
    report = await send_broadcast(
        message.bot,  # type: ignore[arg-type]
        session,
        text=text,
        photo_file_id=photo_id,
    )
    await status_msg.edit_text(
        f"✅ <b>BROADCAST HOÀN TẤT</b>\n"
        f"• Tổng khách: <b>{report.total}</b>\n"
        f"• Đã gửi: <b>{report.sent}</b>\n"
        f"• Đã chặn bot: <b>{report.blocked}</b>\n"
        f"• Lỗi khác: <b>{report.failed}</b>"
    )


# --- Dynamic Shop Settings ---

async def _render_admin_settings(callback: CallbackQuery, session: AsyncSession) -> None:
    s = await get_all_settings(session)
    text = (
        f"⚙️ <b>CÀI ĐẶT SHOP & NGÂN HÀNG</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"• Tên Shop: <b>{esc(s['shop_name'])}</b>\n"
        f"• Bank VietQR: <b>{esc(s['bank_id'])}</b> | STK: <code>{esc(s['bank_account_no'] or 'Chưa đặt')}</code>\n"
        f"• Chủ TK: <b>{esc(s['bank_account_name'] or 'Chưa đặt')}</b>\n"
        f"• Tiền tố nạp: <code>{esc(s['payment_prefix'])}</code> | Tối thiểu: <b>{fmt_vnd(int(s['min_deposit_amount'] or 0))}</b>\n"
        f"• Tích điểm CTV: <b>+{esc(s['referral_signup_points'])} điểm</b>/mời | <b>1 điểm</b>/{fmt_vnd(int(s['referral_order_vnd_per_point'] or 0))} đơn\n"
        f"• Đổi điểm: <b>1 điểm = {fmt_vnd(int(s['point_to_vnd_rate'] or 0))}</b> (tối thiểu <b>{esc(s['min_redeem_points'])} điểm</b>)\n"
        f"• Kênh bắt buộc sub: <code>{esc(s['force_sub_channel'] or 'Tắt')}</code>\n"
        f"• Support: @{esc(s['support_username'] or 'Chưa đặt')}\n"
        f"• Bảo trì: <b>{'ĐANG BẬT' if s['maintenance_mode'] == '1' else 'Tắt'}</b>"
    )
    await safe_edit_or_send(callback, text, reply_markup=admin_settings_kb(s))


@router.callback_query(F.data == "adm:settings")
async def cb_admin_settings(callback: CallbackQuery, session: AsyncSession) -> None:
    await callback.answer()
    await _render_admin_settings(callback, session)


@router.callback_query(F.data == "adm:toggle_maint")
async def cb_admin_toggle_maint(callback: CallbackQuery, session: AsyncSession) -> None:
    s = await get_all_settings(session)
    new_val = "0" if s.get("maintenance_mode") == "1" else "1"
    await set_setting(session, "maintenance_mode", new_val)
    await callback.answer("🔧 Đã bật bảo trì!" if new_val == "1" else "🟢 Đã tắt bảo trì!")
    await _render_admin_settings(callback, session)


@router.callback_query(F.data.startswith("adm:set:"))
async def cb_admin_edit_setting(callback: CallbackQuery, state: FSMContext) -> None:
    key = callback.data.split(":")[2]  # type: ignore[union-attr]
    await state.set_state(AdminStates.edit_setting_value)
    await state.update_data(setting_key=key)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        f"✏️ Nhập giá trị mới cho <code>{esc(key)}</code> (gửi <code>CLEAR</code> để xóa trống):",
        reply_markup=cancel_inline_kb("adm:settings"),
    )


@router.message(AdminStates.edit_setting_value)
async def msg_admin_edit_setting(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    data = await state.get_data()
    key = str(data.get("setting_key", ""))
    val = (message.text or "").strip()
    if val.upper() == "CLEAR":
        val = ""
    int_keys = (
        "min_deposit_amount",
        "referral_percent",
        "referral_signup_points",
        "referral_order_vnd_per_point",
        "point_to_vnd_rate",
        "min_redeem_points",
    )
    if key in int_keys and val and not val.isdigit():
        await message.answer("❌ Giá trị phải là số nguyên.")
        return
    await set_setting(session, key, val)
    await state.clear()
    await message.answer(f"✅ Đã lưu <code>{esc(key)}</code> = <code>{esc(val or '(trống)')}</code>.")
