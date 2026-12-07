from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.i18n.storefront import ts
from app.bot.keyboards import (
    product_reviews_kb,
    review_comment_kb,
    review_star_picker_kb,
    review_submitted_kb,
)
from app.bot.utils import esc, fmt_dt, safe_edit_or_send
from app.i18n import t
from app.models import Order, OrderItem, Product, User
from app.services.catalog_service import get_product_with_stock
from app.services.engagement_service import (
    get_product_rating_summary,
    list_product_reviews,
    submit_product_review,
)
from app.services.order_service import get_order_by_id

router = Router(name="reviews")


class ReviewStates(StatesGroup):
    entering_comment = State()


def _parse_positive_int(raw: str) -> int | None:
    try:
        val = int(raw.strip())
        return val if val > 0 else None
    except (AttributeError, ValueError):
        return None


def _parse_rating(raw: str) -> int | None:
    val = _parse_positive_int(raw)
    if val is None or val < 1 or val > 5:
        return None
    return val


async def _verify_review_target(
    session: AsyncSession,
    *,
    user_id: int,
    order_id: int,
    product_id: int,
    lang: str,
) -> tuple[Order | None, OrderItem | None, str | None]:
    order = await get_order_by_id(session, order_id)
    if order is None or order.user_id != user_id:
        return None, None, ts("rev_err_order_not_found", lang)
    if order.status != "completed":
        return None, None, ts("rev_err_order_not_completed", lang)
    item = next((it for it in order.items if it.product_id == product_id), None)
    if item is None:
        return None, None, ts("rev_err_product_not_in_order", lang)
    product = await session.get(Product, product_id)
    if product is None:
        return None, None, ts("rev_err_product_missing", lang)
    return order, item, None


@router.callback_query(F.data.startswith("rev:list:"))
async def cb_review_list(
    callback: CallbackQuery,
    session: AsyncSession,
    lang: str,
) -> None:
    parts = (callback.data or "").split(":")
    prod_id = _parse_positive_int(parts[2]) if len(parts) == 3 else None
    if prod_id is None:
        await callback.answer(ts("invalid_action", lang), show_alert=True)
        return

    pws = await get_product_with_stock(session, prod_id)
    if pws is None:
        await callback.answer(t("prod_not_found", lang), show_alert=True)
        return

    avg, count = await get_product_rating_summary(session, prod_id)
    reviews = await list_product_reviews(session, prod_id, limit=5)
    await callback.answer()

    if count == 0 or not reviews:
        text = ts("rev_list_empty", lang, name=esc(pws.product.name))
    else:
        lines = [
            ts(
                "rev_list_header",
                lang,
                name=esc(pws.product.name),
                avg=f"{avg:.1f}",
                count=count,
            )
        ]
        for rev in reviews:
            if rev.user is not None and rev.user.full_name:
                buyer_name = esc(rev.user.full_name)
            elif rev.user is not None and rev.user.username:
                buyer_name = f"@{esc(rev.user.username)}"
            else:
                buyer_name = f"User #{rev.user_id}"
            stars = "⭐" * max(1, min(5, int(rev.rating)))
            dt_str = fmt_dt(rev.updated_at or rev.created_at)
            comment_str = esc(rev.comment) if (rev.comment or "").strip() else ts("rev_no_comment", lang)
            lines.append(
                f"👤 <b>{buyer_name}</b> • {stars}\n"
                f"💬 {comment_str}\n"
                f"🕒 <i>{dt_str}</i>"
            )
        text = "\n\n".join(lines)

    await safe_edit_or_send(
        callback,
        text,
        reply_markup=product_reviews_kb(prod_id, lang=lang),
    )


@router.callback_query(F.data.startswith("rev:start:"))
async def cb_review_start(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 4:
        await callback.answer(ts("invalid_action", lang), show_alert=True)
        return
    order_id = _parse_positive_int(parts[2])
    prod_id = _parse_positive_int(parts[3])
    if order_id is None or prod_id is None:
        await callback.answer(ts("invalid_action", lang), show_alert=True)
        return

    order, item, err = await _verify_review_target(
        session, user_id=db_user.id, order_id=order_id, product_id=prod_id, lang=lang
    )
    if err is not None or order is None or item is None:
        await callback.answer(err or ts("invalid_action", lang), show_alert=True)
        return

    await state.clear()
    await callback.answer()
    await safe_edit_or_send(
        callback,
        ts(
            "rev_start_prompt",
            lang,
            code=esc(order.order_code),
            name=esc(item.product_name),
        ),
        reply_markup=review_star_picker_kb(order_id, prod_id, lang=lang),
    )


@router.callback_query(F.data.startswith("rev:rate:"))
async def cb_review_rate(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 5:
        await callback.answer(ts("invalid_action", lang), show_alert=True)
        return
    order_id = _parse_positive_int(parts[2])
    prod_id = _parse_positive_int(parts[3])
    stars = _parse_rating(parts[4])
    if order_id is None or prod_id is None or stars is None:
        await callback.answer(ts("invalid_action", lang), show_alert=True)
        return

    order, item, err = await _verify_review_target(
        session, user_id=db_user.id, order_id=order_id, product_id=prod_id, lang=lang
    )
    if err is not None or order is None or item is None:
        await callback.answer(err or ts("invalid_action", lang), show_alert=True)
        return

    await state.set_state(ReviewStates.entering_comment)
    await state.update_data(
        rev_order_id=order_id,
        rev_product_id=prod_id,
        rev_rating=stars,
        rev_product_name=item.product_name,
    )
    await callback.answer()
    await safe_edit_or_send(
        callback,
        ts(
            "rev_comment_prompt",
            lang,
            name=esc(item.product_name),
            stars="⭐" * stars,
            rating=stars,
        ),
        reply_markup=review_comment_kb(order_id, prod_id, stars, lang=lang),
    )


@router.callback_query(F.data.startswith("rev:skip:"))
async def cb_review_skip(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 5:
        await callback.answer(ts("invalid_action", lang), show_alert=True)
        return
    order_id = _parse_positive_int(parts[2])
    prod_id = _parse_positive_int(parts[3])
    stars = _parse_rating(parts[4])
    if order_id is None or prod_id is None or stars is None:
        await callback.answer(ts("invalid_action", lang), show_alert=True)
        return

    try:
        review = await submit_product_review(
            session,
            user_id=db_user.id,
            product_id=prod_id,
            order_id=order_id,
            rating=stars,
            comment="",
        )
    except ValueError as exc:
        await state.clear()
        await callback.answer(str(exc), show_alert=True)
        return

    await state.clear()
    product = await session.get(Product, prod_id)
    prod_name = product.name if product is not None else f"#{prod_id}"
    avg, count = await get_product_rating_summary(session, prod_id)

    await callback.answer(ts("rev_submitted_alert", lang))
    await safe_edit_or_send(
        callback,
        ts(
            "rev_submitted_card",
            lang,
            name=esc(prod_name),
            stars="⭐" * review.rating,
            rating=review.rating,
            comment=ts("rev_no_comment", lang),
            avg=f"{avg:.1f}",
            count=count,
        ),
        reply_markup=review_submitted_kb(prod_id, order_id, lang=lang),
    )


@router.callback_query(F.data.startswith("rev:cancel:"))
async def cb_review_cancel(
    callback: CallbackQuery,
    state: FSMContext,
    lang: str,
) -> None:
    parts = (callback.data or "").split(":")
    order_id = _parse_positive_int(parts[2]) if len(parts) == 3 else None
    await state.clear()
    await callback.answer(ts("rev_cancelled_alert", lang))

    kb = InlineKeyboardBuilder()
    if order_id is not None:
        kb.row(
            InlineKeyboardButton(
                text=ts("kb_rev_back_order", lang), callback_data=f"ord:{order_id}"
            )
        )
    kb.row(InlineKeyboardButton(text=t("kb_shop_cats", lang), callback_data="shop:cats"))
    await safe_edit_or_send(
        callback,
        ts("rev_cancelled_card", lang),
        reply_markup=kb.as_markup(),
    )


@router.message(ReviewStates.entering_comment)
async def msg_review_comment(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    data = await state.get_data()
    order_id = int(data.get("rev_order_id", 0) or 0)
    prod_id = int(data.get("rev_product_id", 0) or 0)
    stars = int(data.get("rev_rating", 0) or 0)
    if order_id <= 0 or prod_id <= 0 or stars < 1 or stars > 5:
        await state.clear()
        await message.answer(ts("invalid_action", lang))
        return

    if message.text is None:
        await message.answer(
            ts("rev_need_text", lang),
            reply_markup=review_comment_kb(order_id, prod_id, stars, lang=lang),
        )
        return

    comment = message.text.strip()
    try:
        review = await submit_product_review(
            session,
            user_id=db_user.id,
            product_id=prod_id,
            order_id=order_id,
            rating=stars,
            comment=comment,
        )
    except ValueError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")
        return

    await state.clear()
    product = await session.get(Product, prod_id)
    prod_name = (
        product.name
        if product is not None
        else str(data.get("rev_product_name") or f"#{prod_id}")
    )
    avg, count = await get_product_rating_summary(session, prod_id)
    comment_display = (
        esc(review.comment) if (review.comment or "").strip() else ts("rev_no_comment", lang)
    )
    await message.answer(
        ts(
            "rev_submitted_card",
            lang,
            name=esc(prod_name),
            stars="⭐" * review.rating,
            rating=review.rating,
            comment=comment_display,
            avg=f"{avg:.1f}",
            count=count,
        ),
        reply_markup=review_submitted_kb(prod_id, order_id, lang=lang),
    )
