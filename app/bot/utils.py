from __future__ import annotations

import html
from datetime import datetime, timedelta, timezone

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import BufferedInputFile, CallbackQuery, InlineKeyboardMarkup, Message

from app.config import get_settings

VN_TZ = timezone(timedelta(hours=7))


def fmt_vnd(amount: int | float | None) -> str:
    val = int(amount or 0)
    return f"{val:,}đ".replace(",", ".")


def esc(text: str | None) -> str:
    return html.escape(str(text or ""), quote=False)


def fmt_dt(dt: datetime | None) -> str:
    if dt is None:
        return "-"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(VN_TZ).strftime("%d/%m/%Y %H:%M")


def is_admin_tg(tg_id: int | None) -> bool:
    if tg_id is None:
        return False
    return int(tg_id) in get_settings().admin_id_list


def status_badge(status: str) -> str:
    mapping = {
        "completed": "✅ Hoàn thành",
        "pending": "⏳ Chờ xử lý",
        "processing": "⚙️ Đang xử lý",
        "refunded": "↩️ Đã hoàn tiền",
        "cancelled": "❌ Đã hủy",
        "approved": "✅ Đã duyệt",
        "rejected": "❌ Từ chối",
        "open": "🟡 Đang mở",
        "answered": "🔵 Admin đã trả lời",
        "closed": "⚫ Đã đóng",
    }
    return mapping.get(status, status)


def product_type_label(product_type: str) -> str:
    if product_type == "digital_auto":
        return "⚡ Giao tự động"
    return "🛠️ Dịch vụ / Thủ công"


async def safe_edit_or_send(
    target: CallbackQuery | Message,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    disable_web_page_preview: bool = True,
) -> None:
    if isinstance(target, CallbackQuery):
        msg = target.message
        if msg is not None and isinstance(msg, Message):
            if msg.text is not None:
                try:
                    await msg.edit_text(
                        text=text,
                        reply_markup=reply_markup,
                        disable_web_page_preview=disable_web_page_preview,
                    )
                    return
                except TelegramBadRequest as exc:
                    if "message is not modified" in str(exc).lower():
                        return
            # If previous message was a photo/document or edit failed, send fresh
            await msg.answer(
                text=text,
                reply_markup=reply_markup,
                disable_web_page_preview=disable_web_page_preview,
            )
        return

    await target.answer(
        text=text,
        reply_markup=reply_markup,
        disable_web_page_preview=disable_web_page_preview,
    )


def build_text_document(filename: str, content: str) -> BufferedInputFile:
    return BufferedInputFile(content.encode("utf-8"), filename=filename)
