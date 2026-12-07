from __future__ import annotations

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import set_committed_value

from app.bot.i18n.pro import tp
from app.bot.i18n.storefront import ts
from app.bot.keyboards import (
    BTNS_SEARCH,
    BTNS_SHOP,
    cancel_inline_kb,
    categories_kb,
    checkout_success_review_kb,
    product_detail_kb,
    products_list_kb,
    quick_buy_confirm_kb,
    quick_buy_qty_kb,
)
from app.bot.notifications import (
    notify_new_order_to_admins,
    notify_referral_commission,
    notify_referral_order_points,
)
from app.bot.states import ShopStates
from app.bot.utils import (
    build_text_document,
    esc,
    fmt_vnd,
    product_type_label,
    safe_edit_or_send,
)
from app.i18n import normalize_lang, t
from app.models import ProductPriceTier, User
from app.services.catalog_service import (
    ProductWithStock,
    get_product_with_stock,
    list_bestseller_products,
    list_categories,
    list_discounted_products,
    list_products,
)
from app.services.coupon_service import CouponError, validate_and_calculate_coupon
from app.services.engagement_service import (
    get_product_rating_summary,
    get_user_vip_tier,
    is_favorite,
    is_restock_subscribed,
    list_user_favorites,
    subscribe_restock,
    toggle_favorite,
)
from app.services.order_service import CheckoutResult, OrderError, OutOfStockError, checkout_items
from app.services.pricing_service import list_product_price_tiers, resolve_unit_price
from app.services.user_service import InsufficientBalanceError, get_user_by_id

router = Router(name="shop")


def _parse_int(raw: str) -> int | None:
    try:
        return int(raw.strip())
    except (AttributeError, ValueError):
        return None


def _parse_positive_int(raw: str) -> int | None:
    val = _parse_int(raw)
    if val is None or val <= 0:
        return None
    return val


def _parse_tab_page(data: str, base: str) -> int | None:
    if data == base:
        return 0
    parts = data.split(":")
    if len(parts) != 3:
        return None
    return _parse_int(parts[2])


async def send_checkout_success(
    target: Message | CallbackQuery,
    result: CheckoutResult,
    lang: str = "vi",
    session: AsyncSession | None = None,
) -> None:
    """Delivers order confirmation, inline digital items (or .txt file), and triggers notifications."""
    order = result.order
    msg_obj = target.message if isinstance(target, CallbackQuery) else target

    vip_disc = max(0, int(getattr(result, "vip_discount", 0) or 0))
    if order.discount_amount > 0:
        if vip_disc > 0 and order.coupon_code:
            disc = ts(
                "checkout_disc_vip_and_coupon",
                lang,
                total_disc=fmt_vnd(order.discount_amount, lang),
                vip_disc=fmt_vnd(vip_disc, lang),
                coupon=esc(order.coupon_code),
            )
        elif vip_disc > 0:
            disc = ts(
                "checkout_disc_vip_only",
                lang,
                vip_disc=fmt_vnd(vip_disc, lang),
            )
        elif order.coupon_code:
            disc = t(
                "checkout_disc_suffix",
                lang,
                discount=fmt_vnd(order.discount_amount, lang),
                coupon=esc(order.coupon_code),
            )
        else:
            disc = ts(
                "checkout_disc_generic",
                lang,
                discount=fmt_vnd(order.discount_amount, lang),
            )
    else:
        disc = ""

    header = t(
        "checkout_success_header",
        lang,
        code=esc(order.order_code),
        total=fmt_vnd(order.total_amount, lang),
        disc=disc,
        balance=fmt_vnd(result.buyer.balance, lang),
    )

    review_kb: InlineKeyboardMarkup | None = None
    if order.status == "completed":
        first_pid = next((it.product_id for it in result.items if it.product_id is not None), None)
        if first_pid is not None:
            review_kb = checkout_success_review_kb(order.id, first_pid, lang=lang)

    digital_blocks: list[str] = []
    total_digital_lines = 0
    has_manual = False

    for item in result.items:
        if item.product_type == "digital_auto" and item.delivered_payload:
            lines = item.delivered_payload.splitlines()
            total_digital_lines += len(lines)
            digital_blocks.append(f"=== {item.product_name} (x{item.quantity}) ===\n{item.delivered_payload}")
        elif item.product_type == "manual_service":
            has_manual = True

    if has_manual:
        header += t("checkout_manual_notice", lang)

    if digital_blocks:
        combined = "\n\n".join(digital_blocks)
        if total_digital_lines <= 10 and len(combined) <= 2800:
            header += t("checkout_digital_inline", lang, content=esc(combined))
            if msg_obj:
                await msg_obj.answer(header, reply_markup=review_kb)
        else:
            header += t("checkout_digital_file_notice", lang, count=total_digital_lines)
            if msg_obj:
                await msg_obj.answer(header, reply_markup=review_kb)
                doc = build_text_document(f"{order.order_code}.txt", combined)
                await msg_obj.answer_document(
                    doc, caption=t("checkout_digital_file_caption", lang, code=order.order_code)
                )
    else:
        if msg_obj:
            await msg_obj.answer(header, reply_markup=review_kb)

    bot = target.bot
    set_committed_value(order, "user", result.buyer)
    set_committed_value(order, "items", list(result.items))
    await notify_new_order_to_admins(bot, order)

    if result.referrer_tg_id and (result.commission_points > 0 or result.commission_amount > 0):
        ref_lang = "vi"
        ref_total_pts = 0
        if session is not None and result.buyer.referrer_id:
            ref_u = await get_user_by_id(session, result.buyer.referrer_id)
            if ref_u:
                ref_lang = ref_u.language
                ref_total_pts = int(ref_u.points)
        if result.commission_points > 0:
            await notify_referral_order_points(
                bot,
                referrer_tg_id=result.referrer_tg_id,
                points_earned=result.commission_points,
                total_points=ref_total_pts,
                order_code=order.order_code,
                user_lang=ref_lang,
            )
        elif result.commission_amount > 0:
            await notify_referral_commission(
                bot,
                referrer_tg_id=result.referrer_tg_id,
                commission_amount=result.commission_amount,
                order_code=order.order_code,
                user_lang=ref_lang,
            )


def _format_product_card(
    pws: ProductWithStock,
    lang: str,
    rating_summary: tuple[float, int] | None = None,
    price_tiers: list[ProductPriceTier] | None = None,
) -> str:
    p = pws.product
    base_price = int(p.price)
    price_line = f"<b>{fmt_vnd(base_price, lang)}</b>"
    if p.original_price and p.original_price > base_price:
        price_line += f"  <s>{fmt_vnd(p.original_price, lang)}</s>"
    stock_line = (
        t("stock_avail_text", lang, n=pws.available_stock)
        if pws.is_digital
        else t("stock_manual_text", lang)
    )
    lines = [
        f"<b>{esc(pws.category_emoji)} {esc(p.name)}</b>",
        "━━━━━━━━━━━━━━━━━━",
        t("prod_card_cat", lang, val=esc(pws.category_name)),
        t("prod_card_type", lang, val=product_type_label(p.product_type, lang)),
        t("prod_card_price", lang, val=price_line),
        t("prod_card_stock", lang, stock=stock_line, sold=p.sold_count),
    ]
    if rating_summary is not None and rating_summary[1] > 0:
        avg, cnt = rating_summary
        lines.append(ts("prod_card_rating", lang, avg=f"{avg:.1f}", count=cnt))
    effective_tiers = [
        tier for tier in (price_tiers or []) if int(tier.unit_price) < base_price
    ]
    if effective_tiers:
        lines.append("")
        lines.append(tp("prod_bulk_tiers_header", lang))
        for tier in effective_tiers:
            t_price = int(tier.unit_price)
            pct = (
                max(1, int(round((base_price - t_price) * 100 / base_price)))
                if base_price > 0
                else 0
            )
            lines.append(
                tp(
                    "prod_bulk_tier_row",
                    lang,
                    min_qty=int(tier.min_qty),
                    unit_price=fmt_vnd(t_price, lang),
                    pct=pct,
                )
            )
    if p.warranty_note:
        lines.append(t("prod_card_warranty", lang, val=esc(p.warranty_note)))
    if p.description:
        lines.append(t("prod_card_desc", lang, val=esc(p.description)))
    return "\n".join(lines)


async def render_product_detail(
    target: Message | CallbackQuery,
    session: AsyncSession,
    db_user: User,
    pws: ProductWithStock,
    lang: str,
    *,
    allow_send_photo: bool = True,
) -> None:
    rating_summary = await get_product_rating_summary(session, pws.product.id)
    price_tiers = await list_product_price_tiers(session, pws.product.id)
    fav = await is_favorite(session, db_user.id, pws.product.id)
    restock_sub = (
        await is_restock_subscribed(session, db_user.id, pws.product.id)
        if (not pws.in_stock and pws.is_digital)
        else False
    )
    card = _format_product_card(
        pws,
        lang,
        rating_summary=rating_summary,
        price_tiers=price_tiers,
    )
    kb = product_detail_kb(
        pws,
        lang=lang,
        is_fav=fav,
        review_count=rating_summary[1],
        restock_subscribed=restock_sub,
    )
    msg = target.message if isinstance(target, CallbackQuery) else target
    if allow_send_photo and pws.product.image_url and msg is not None:
        try:
            await msg.answer_photo(
                photo=pws.product.image_url,
                caption=card,
                reply_markup=kb,
            )
            return
        except Exception:
            pass
    if (
        isinstance(target, CallbackQuery)
        and not allow_send_photo
        and msg is not None
        and isinstance(msg, Message)
        and msg.photo
    ):
        try:
            await msg.edit_caption(caption=card, reply_markup=kb)
            return
        except TelegramBadRequest as exc:
            if "message is not modified" in str(exc).lower():
                return
        except Exception:
            pass
    await safe_edit_or_send(target, card, reply_markup=kb)


_render_product_detail = render_product_detail


async def _render_product_collection(
    callback: CallbackQuery,
    items: list[ProductWithStock],
    *,
    nav_prefix: str,
    title_key: str,
    empty_key: str,
    page: int,
    lang: str,
) -> None:
    if not items:
        await safe_edit_or_send(
            callback,
            ts(empty_key, lang),
            reply_markup=cancel_inline_kb("shop:cats", lang=lang),
        )
        return
    page_size = 8
    total_pages = max(1, (len(items) + page_size - 1) // page_size)
    clamped_page = max(0, min(page, total_pages - 1))
    await safe_edit_or_send(
        callback,
        ts(title_key, lang, count=len(items)),
        reply_markup=products_list_kb(
            items,
            category_id=0,
            page=clamped_page,
            page_size=page_size,
            lang=lang,
            nav_prefix=nav_prefix,
        ),
    )


async def _show_categories(
    target: Message | CallbackQuery, session: AsyncSession, lang: str
) -> None:
    cats = await list_categories(session, active_only=True)
    if not cats:
        await safe_edit_or_send(target, t("shop_empty", lang))
        return
    await safe_edit_or_send(
        target,
        t("shop_cats_title", lang),
        reply_markup=categories_kb(cats, lang=lang),
    )


@router.message(F.text.in_(BTNS_SHOP))
async def msg_shop(
    message: Message, state: FSMContext, session: AsyncSession, lang: str
) -> None:
    await state.clear()
    await _show_categories(message, session, lang)


@router.callback_query(F.data == "shop:cats")
async def cb_shop_cats(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str
) -> None:
    await state.clear()
    await callback.answer()
    await _show_categories(callback, session, lang)


@router.callback_query((F.data == "shop:best") | F.data.startswith("shop:best:"))
async def cb_shop_bestsellers(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str
) -> None:
    page = _parse_tab_page(callback.data or "shop:best", "shop:best")
    if page is None:
        await callback.answer(ts("invalid_action", lang), show_alert=True)
        return
    await state.clear()
    await callback.answer()
    items = await list_bestseller_products(session, limit=24)
    await _render_product_collection(
        callback,
        items,
        nav_prefix="shop:best",
        title_key="shop_best_title",
        empty_key="shop_best_empty",
        page=page,
        lang=lang,
    )


@router.callback_query((F.data == "shop:deals") | F.data.startswith("shop:deals:"))
async def cb_shop_deals(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str
) -> None:
    page = _parse_tab_page(callback.data or "shop:deals", "shop:deals")
    if page is None:
        await callback.answer(ts("invalid_action", lang), show_alert=True)
        return
    await state.clear()
    await callback.answer()
    items = await list_discounted_products(session, limit=24)
    await _render_product_collection(
        callback,
        items,
        nav_prefix="shop:deals",
        title_key="shop_deals_title",
        empty_key="shop_deals_empty",
        page=page,
        lang=lang,
    )


@router.callback_query((F.data == "shop:favs") | F.data.startswith("shop:favs:"))
async def cb_shop_favorites(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    page = _parse_tab_page(callback.data or "shop:favs", "shop:favs")
    if page is None:
        await callback.answer(ts("invalid_action", lang), show_alert=True)
        return
    await state.clear()
    await callback.answer()
    items = await list_user_favorites(session, db_user.id)
    await _render_product_collection(
        callback,
        items,
        nav_prefix="shop:favs",
        title_key="shop_favs_title",
        empty_key="shop_favs_empty",
        page=page,
        lang=lang,
    )


@router.message(F.text.in_(BTNS_SEARCH))
async def msg_search_start(message: Message, state: FSMContext, lang: str) -> None:
    await state.set_state(ShopStates.searching)
    await message.answer(
        t("search_prompt", lang),
        reply_markup=cancel_inline_kb("shop:cats", lang=lang),
    )


@router.callback_query(F.data == "shop:search")
async def cb_search_start(callback: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.set_state(ShopStates.searching)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        t("search_prompt", lang),
        reply_markup=cancel_inline_kb("shop:cats", lang=lang),
    )


@router.message(ShopStates.searching)
async def msg_search_exec(
    message: Message, state: FSMContext, session: AsyncSession, lang: str
) -> None:
    query = (message.text or "").strip()
    await state.clear()
    if not query:
        await message.answer(t("search_invalid", lang))
        return
    products = await list_products(session, active_only=True, search=query, limit=24)
    if not products:
        await message.answer(
            t("search_none", lang, query=esc(query)),
            reply_markup=cancel_inline_kb("shop:cats", lang=lang),
        )
        return
    await message.answer(
        t("search_results", lang, query=esc(query), count=len(products)),
        reply_markup=products_list_kb(products, category_id=0, page=0, lang=lang),
    )


@router.callback_query(F.data.startswith("cat:"))
async def cb_category_products(
    callback: CallbackQuery, session: AsyncSession, lang: str
) -> None:
    parts = (callback.data or "").split(":")
    cat_id = _parse_int(parts[1]) if len(parts) >= 2 else None
    page = _parse_int(parts[2]) if len(parts) >= 3 else 0
    if cat_id is None or cat_id < 0 or page is None:
        await callback.answer(ts("invalid_action", lang), show_alert=True)
        return
    await callback.answer()

    items = await list_products(
        session,
        category_id=cat_id if cat_id > 0 else None,
        active_only=True,
    )
    if not items:
        await safe_edit_or_send(
            callback,
            t("cat_empty", lang),
            reply_markup=cancel_inline_kb("shop:cats", lang=lang),
        )
        return

    total_pages = max(1, (len(items) + 7) // 8)
    clamped_page = max(0, min(page, total_pages - 1))
    title = (
        f"{items[0].category_emoji} <b>{esc(items[0].category_name)}</b>"
        if cat_id > 0
        else ("🛍️ <b>PRODUCTS</b>" if lang == "en" else "🛍️ <b>SẢN PHẨM</b>")
    )
    await safe_edit_or_send(
        callback,
        f"{title}\n{t('cat_choose_prod', lang)}",
        reply_markup=products_list_kb(items, category_id=cat_id, page=clamped_page, lang=lang),
    )


@router.callback_query(F.data.startswith("prod:"))
async def cb_product_detail(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    parts = (callback.data or "").split(":")
    prod_id = _parse_positive_int(parts[1]) if len(parts) == 2 else None
    if prod_id is None:
        await callback.answer(ts("invalid_action", lang), show_alert=True)
        return
    await state.clear()
    pws = await get_product_with_stock(session, prod_id)
    if pws is None or not pws.product.is_active:
        await callback.answer(t("prod_not_found", lang), show_alert=True)
        return
    await callback.answer()
    await _render_product_detail(callback, session, db_user, pws, lang, allow_send_photo=True)


@router.callback_query(F.data.startswith("fav:toggle:"))
async def cb_toggle_favorite(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    parts = (callback.data or "").split(":")
    prod_id = _parse_positive_int(parts[2]) if len(parts) == 3 else None
    if prod_id is None:
        await callback.answer(ts("invalid_action", lang), show_alert=True)
        return
    pws = await get_product_with_stock(session, prod_id)
    if pws is None or not pws.product.is_active:
        await callback.answer(t("prod_not_found", lang), show_alert=True)
        return
    try:
        added = await toggle_favorite(session, db_user.id, prod_id)
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    await callback.answer(
        ts("fav_added_alert" if added else "fav_removed_alert", lang),
        show_alert=False,
    )
    await _render_product_detail(callback, session, db_user, pws, lang, allow_send_photo=False)


@router.callback_query(F.data.startswith("restock:sub:"))
async def cb_subscribe_restock(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    parts = (callback.data or "").split(":")
    prod_id = _parse_positive_int(parts[2]) if len(parts) == 3 else None
    if prod_id is None:
        await callback.answer(ts("invalid_action", lang), show_alert=True)
        return
    pws = await get_product_with_stock(session, prod_id)
    if pws is None or not pws.product.is_active:
        await callback.answer(t("prod_not_found", lang), show_alert=True)
        return
    if not pws.is_digital:
        await callback.answer(ts("restock_digital_only", lang), show_alert=True)
        return
    if pws.in_stock:
        await callback.answer(ts("restock_already_in_stock", lang), show_alert=True)
        await _render_product_detail(callback, session, db_user, pws, lang, allow_send_photo=False)
        return
    try:
        newly_subbed = await subscribe_restock(session, db_user.id, prod_id)
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    await callback.answer(
        ts("restock_sub_ok" if newly_subbed else "restock_sub_already", lang),
        show_alert=False,
    )
    await _render_product_detail(callback, session, db_user, pws, lang, allow_send_photo=False)


@router.callback_query(F.data.startswith("buy:"))
async def cb_quick_buy_start(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str
) -> None:
    parts = (callback.data or "").split(":")
    prod_id = _parse_positive_int(parts[1]) if len(parts) == 2 else None
    if prod_id is None:
        await callback.answer(ts("invalid_action", lang), show_alert=True)
        return
    pws = await get_product_with_stock(session, prod_id)
    if pws is None or not pws.product.is_active:
        await callback.answer(t("prod_not_found", lang), show_alert=True)
        return
    if not pws.in_stock:
        await callback.answer(t("noop_oos", lang), show_alert=True)
        return

    await state.update_data(qb_product_id=prod_id, qb_coupon=None, qb_note=None)
    await callback.answer()

    max_allowed = min(pws.product.max_qty, pws.available_stock) if pws.is_digital else pws.product.max_qty
    await safe_edit_or_send(
        callback,
        t(
            "quick_buy_title",
            lang,
            name=esc(pws.product.name),
            price=fmt_vnd(pws.product.price, lang),
            max_qty=max_allowed,
        ),
        reply_markup=quick_buy_qty_kb(prod_id, max_allowed, lang=lang),
    )


async def _render_quick_buy_confirm(
    target: Message | CallbackQuery,
    session: AsyncSession,
    db_user: User,
    product_id: int,
    qty: int,
    lang: str,
    coupon_code: str | None = None,
) -> None:
    pws = await get_product_with_stock(session, product_id)
    if pws is None or not pws.product.is_active:
        await safe_edit_or_send(target, t("prod_not_found", lang))
        return

    base_price = int(pws.product.price)
    unit_price, active_tier = await resolve_unit_price(session, pws.product, qty)
    subtotal = unit_price * qty

    tier_line = ""
    if active_tier is not None:
        saved_total = max(0, (base_price - unit_price) * qty)
        tier_line = tp(
            "quick_buy_tier_line",
            lang,
            min_qty=int(active_tier.min_qty),
            base_price=fmt_vnd(base_price, lang),
            unit_price=fmt_vnd(unit_price, lang),
            saved=fmt_vnd(saved_total, lang),
        )

    vip_tier = get_user_vip_tier(int(getattr(db_user, "total_spent", 0) or 0))
    vip_discount = (subtotal * vip_tier.discount_percent) // 100
    vip_line = ""
    if vip_discount > 0:
        norm = normalize_lang(lang)
        tier_name = vip_tier.name_en if norm == "en" else vip_tier.name_vi
        vip_line = ts(
            "quick_buy_vip_line",
            norm,
            emoji=vip_tier.emoji,
            tier_name=tier_name,
            pct=vip_tier.discount_percent,
            discount=fmt_vnd(vip_discount, norm),
        )

    coupon_discount = 0
    coupon_line = ""
    if coupon_code:
        try:
            c, coupon_discount = await validate_and_calculate_coupon(
                session, coupon_code, db_user.id, subtotal
            )
            coupon_line = t(
                "coupon_applied_line", lang, code=esc(c.code), discount=fmt_vnd(coupon_discount, lang)
            )
        except CouponError as exc:
            coupon_line = t("coupon_invalid_line", lang, err=esc(str(exc)))
            coupon_code = None

    discount_amount = min(subtotal, vip_discount + coupon_discount)
    total = max(0, subtotal - discount_amount)
    missing = max(0, total - int(db_user.balance))
    status_balance = (
        t("balance_ok", lang)
        if missing == 0
        else t("balance_short", lang, missing=fmt_vnd(missing, lang))
    )
    text = t(
        "confirm_order_card",
        lang,
        name=esc(pws.product.name),
        ptype=product_type_label(pws.product.product_type, lang),
        qty=qty,
        price=fmt_vnd(unit_price, lang),
        subtotal=fmt_vnd(subtotal, lang),
        coupon_line=f"{tier_line}{vip_line}{coupon_line}",
        total=fmt_vnd(total, lang),
        balance=fmt_vnd(db_user.balance, lang),
        balance_status=status_balance,
    )
    await safe_edit_or_send(
        target,
        text,
        reply_markup=quick_buy_confirm_kb(
            product_id,
            qty,
            has_coupon=bool(coupon_code),
            lang=lang,
            shortfall_amount=missing,
        ),
    )


@router.callback_query(F.data.startswith("buyqty:"))
async def cb_quick_buy_qty(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    parts = (callback.data or "").split(":")
    pid = _parse_positive_int(parts[1]) if len(parts) == 3 else None
    qty = _parse_positive_int(parts[2]) if len(parts) == 3 else None
    if pid is None or qty is None:
        await callback.answer(ts("invalid_action", lang), show_alert=True)
        return
    await state.set_state(None)
    await state.update_data(qb_product_id=pid, qb_qty=qty)
    data = await state.get_data()
    await callback.answer()
    await _render_quick_buy_confirm(
        callback, session, db_user, pid, qty, lang, coupon_code=data.get("qb_coupon")
    )


@router.callback_query(F.data.startswith("buyqty_custom:"))
async def cb_quick_buy_custom_qty(
    callback: CallbackQuery, state: FSMContext, lang: str
) -> None:
    parts = (callback.data or "").split(":")
    pid = _parse_positive_int(parts[1]) if len(parts) == 2 else None
    if pid is None:
        await callback.answer(ts("invalid_action", lang), show_alert=True)
        return
    await state.set_state(ShopStates.quick_buy_custom_qty)
    await state.update_data(qb_product_id=pid)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        t("enter_custom_qty", lang),
        reply_markup=cancel_inline_kb(f"prod:{pid}", lang=lang),
    )


@router.message(ShopStates.quick_buy_custom_qty)
async def msg_quick_buy_custom_qty(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    data = await state.get_data()
    pid = int(data.get("qb_product_id", 0))
    raw = (message.text or "").strip()
    if not raw.isdigit() or int(raw) <= 0:
        await message.answer(t("invalid_qty", lang))
        return
    qty = int(raw)
    pws = await get_product_with_stock(session, pid)
    if pws is None:
        await state.clear()
        await message.answer(t("prod_not_found", lang))
        return
    max_allowed = min(pws.product.max_qty, pws.available_stock) if pws.is_digital else pws.product.max_qty
    if qty < pws.product.min_qty or qty > max_allowed:
        await message.answer(t("qty_range_err", lang, min_q=pws.product.min_qty, max_q=max_allowed))
        return

    await state.set_state(None)
    await state.update_data(qb_qty=qty)
    await _render_quick_buy_confirm(
        message, session, db_user, pid, qty, lang, coupon_code=data.get("qb_coupon")
    )


@router.callback_query(F.data.startswith("buycoupon:"))
async def cb_quick_buy_coupon(
    callback: CallbackQuery, state: FSMContext, lang: str
) -> None:
    parts = (callback.data or "").split(":")
    pid = _parse_positive_int(parts[1]) if len(parts) == 3 else None
    qty = _parse_positive_int(parts[2]) if len(parts) == 3 else None
    if pid is None or qty is None:
        await callback.answer(ts("invalid_action", lang), show_alert=True)
        return
    await state.set_state(ShopStates.quick_buy_coupon)
    await state.update_data(qb_product_id=pid, qb_qty=qty)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        t("enter_coupon_prompt", lang),
        reply_markup=cancel_inline_kb(f"buyqty:{pid}:{qty}", lang=lang),
    )


@router.message(ShopStates.quick_buy_coupon)
async def msg_quick_buy_coupon(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    data = await state.get_data()
    pid = int(data.get("qb_product_id", 0))
    qty = int(data.get("qb_qty", 1))
    code = (message.text or "").strip()
    if code == "0":
        code = ""
    await state.set_state(None)
    await state.update_data(qb_coupon=code or None)
    await _render_quick_buy_confirm(message, session, db_user, pid, qty, lang, coupon_code=code or None)


@router.callback_query(F.data.startswith("buyconfirm:"))
async def cb_quick_buy_confirm(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    parts = (callback.data or "").split(":")
    pid = _parse_positive_int(parts[1]) if len(parts) == 3 else None
    qty = _parse_positive_int(parts[2]) if len(parts) == 3 else None
    if pid is None or qty is None:
        await callback.answer(ts("invalid_action", lang), show_alert=True)
        return
    pws = await get_product_with_stock(session, pid)
    if pws is None or not pws.product.is_active:
        await callback.answer(t("prod_not_found", lang), show_alert=True)
        return

    if not pws.is_digital:
        await state.set_state(ShopStates.quick_buy_note)
        await state.update_data(qb_product_id=pid, qb_qty=qty)
        await callback.answer()
        prompt = pws.product.input_prompt or t("manual_note_default", lang)
        await safe_edit_or_send(
            callback,
            t("manual_note_prompt", lang, name=esc(pws.product.name), qty=qty, prompt=esc(prompt)),
            reply_markup=cancel_inline_kb(f"prod:{pid}", lang=lang),
        )
        return

    data = await state.get_data()
    coupon_code = data.get("qb_coupon")
    try:
        result = await checkout_items(
            session,
            user_id=db_user.id,
            items_spec=[(pid, qty)],
            coupon_code=coupon_code,
        )
        await state.clear()
        await callback.answer(t("checkout_ok_alert", lang))
        await send_checkout_success(callback, result, lang=lang, session=session)
    except (InsufficientBalanceError, OutOfStockError, CouponError, OrderError) as exc:
        await callback.answer(str(exc), show_alert=True)


@router.message(ShopStates.quick_buy_note)
async def msg_quick_buy_note_and_checkout(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    note = (message.text or "").strip()
    if not note:
        await message.answer(t("manual_note_empty", lang))
        return
    data = await state.get_data()
    pid = int(data.get("qb_product_id", 0))
    qty = int(data.get("qb_qty", 1))
    coupon_code = data.get("qb_coupon")
    try:
        result = await checkout_items(
            session,
            user_id=db_user.id,
            items_spec=[(pid, qty)],
            coupon_code=coupon_code,
            customer_note=note,
        )
        await state.clear()
        await send_checkout_success(message, result, lang=lang, session=session)
    except (InsufficientBalanceError, OutOfStockError, CouponError, OrderError) as exc:
        await state.clear()
        await message.answer(t("checkout_failed", lang, err=esc(str(exc))))
