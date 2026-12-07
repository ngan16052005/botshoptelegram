from __future__ import annotations

import ipaddress
import logging
from urllib.parse import urlparse

from aiogram import Router
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQuery,
    InlineQueryResultArticle,
    InputTextMessageContent,
)

from app.bot.i18n_pro import tp
from app.bot.utils import esc, fmt_vnd, is_admin_tg, product_type_label
from app.database import get_session_factory
from app.i18n import normalize_lang, t
from app.services.catalog_service import (
    ProductWithStock,
    list_bestseller_products,
    list_products,
)
from app.services.engagement_service import get_products_rating_map
from app.services.settings_service import get_all_settings
from app.services.user_service import get_user_by_tg_id

logger = logging.getLogger(__name__)

router = Router(name="inline")


def _is_public_http_url(url: str | None) -> bool:
    if not url or not isinstance(url, str):
        return False
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() not in ("http", "https"):
        return False
    if parsed.username or parsed.password:
        return False
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or host in ("localhost", "localhost.localdomain") or host.endswith((".localhost", ".local")):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return "." in host
    return not (
        ip.is_loopback
        or ip.is_private
        or ip.is_link_local
        or ip.is_unspecified
        or ip.is_reserved
        or ip.is_multicast
    )


def build_inline_deep_link(bot_username: str, product_id: int, sender_tg_id: int) -> str:
    """Build a Telegram deep-link to a product with referral attribution for the sharer."""
    clean_bot = (bot_username or "").strip().lstrip("@")
    if sender_tg_id > 0:
        return f"https://t.me/{clean_bot}?start=buy_{int(product_id)}_ref_{int(sender_tg_id)}"
    return f"https://t.me/{clean_bot}?start=buy_{int(product_id)}"


def format_inline_product_card(
    pws: ProductWithStock,
    lang: str,
    *,
    rating_summary: tuple[float, int] | None = None,
    shop_name: str = "",
) -> str:
    """Render an HTML-escaped product card suitable for inline message sharing."""
    norm = normalize_lang(lang)
    p = pws.product
    emoji = (pws.category_emoji or "📦").strip() or "📦"

    price_line = f"<b>{fmt_vnd(p.price, norm)}</b>"
    if p.original_price and p.original_price > p.price:
        price_line += f"  <s>{fmt_vnd(p.original_price, norm)}</s>"

    stock_line = (
        t("stock_avail_text", norm, n=pws.available_stock)
        if pws.is_digital
        else t("stock_manual_text", norm)
    )

    lines = [
        f"<b>{esc(emoji)} {esc(p.name)}</b>",
        "━━━━━━━━━━━━━━━━━━",
    ]
    if pws.category_name:
        lines.append(tp("inline_card_cat", norm, val=esc(pws.category_name)))
    lines.append(tp("inline_card_type", norm, val=product_type_label(p.product_type, norm)))
    lines.append(tp("inline_card_price", norm, val=price_line))
    lines.append(tp("inline_card_stock", norm, stock=stock_line, sold=p.sold_count))

    if rating_summary is not None and rating_summary[1] > 0:
        avg, cnt = rating_summary
        lines.append(tp("inline_card_rating", norm, avg=f"{avg:.1f}", count=cnt))
    if p.warranty_note:
        lines.append(tp("inline_card_warranty", norm, val=esc(p.warranty_note)))
    if p.description:
        clean_desc = p.description.strip()
        if len(clean_desc) > 800:
            clean_desc = clean_desc[:797].rstrip() + "..."
        lines.append(tp("inline_card_desc", norm, val=esc(clean_desc)))
    if shop_name:
        lines.append(tp("inline_card_footer", norm, shop_name=esc(shop_name)))

    return "\n".join(lines)


def build_inline_article(
    pws: ProductWithStock,
    *,
    lang: str,
    bot_username: str,
    sender_tg_id: int,
    rating_summary: tuple[float, int] | None = None,
    shop_name: str = "",
) -> InlineQueryResultArticle:
    """Build a single InlineQueryResultArticle for a catalog product."""
    norm = normalize_lang(lang)
    p = pws.product
    emoji = (pws.category_emoji or "📦").strip() or "📦"
    title = f"{emoji} {p.name} — {fmt_vnd(p.price, norm)}"[:256]

    if pws.is_digital:
        stock_tag = (
            t("stock_tag_count", norm, n=pws.available_stock)
            if pws.available_stock > 0
            else t("stock_tag_empty", norm)
        )
    else:
        stock_tag = t("stock_tag_service", norm)

    desc_parts: list[str] = [stock_tag]
    if rating_summary is not None and rating_summary[1] > 0:
        avg, cnt = rating_summary
        desc_parts.append(tp("inline_desc_rating", norm, avg=f"{avg:.1f}", count=cnt))
    snippet = " ".join((p.description or "").split())
    if snippet:
        if len(snippet) > 100:
            snippet = snippet[:99].rstrip() + "…"
        desc_parts.append(snippet)
    description = " • ".join(desc_parts)[:250]

    card_html = format_inline_product_card(
        pws,
        norm,
        rating_summary=rating_summary,
        shop_name=shop_name,
    )

    reply_markup: InlineKeyboardMarkup | None = None
    clean_bot = (bot_username or "").strip().lstrip("@")
    if clean_bot:
        deep_link = build_inline_deep_link(clean_bot, p.id, sender_tg_id)
        reply_markup = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text=tp("inline_buy_btn", norm), url=deep_link)]
            ]
        )

    thumb_url = p.image_url.strip() if _is_public_http_url(p.image_url) else None

    return InlineQueryResultArticle(
        id=f"prod_{p.id}",
        title=title,
        description=description,
        input_message_content=InputTextMessageContent(
            message_text=card_html,
            parse_mode="HTML",
        ),
        reply_markup=reply_markup,
        thumbnail_url=thumb_url,
    )


@router.inline_query()
async def on_inline_query(inline_query: InlineQuery) -> None:
    """Handle Telegram Inline Mode (@bot <keyword>) product search & referral sharing."""
    from_user = getattr(inline_query, "from_user", None)
    tg_id = int(from_user.id) if from_user is not None else 0
    admin_flag = is_admin_tg(tg_id)

    factory = get_session_factory()
    async with factory() as session:
        settings_map = await get_all_settings(session)

        maintenance_raw = (settings_map.get("maintenance_mode") or "0").strip().lower()
        if maintenance_raw in ("1", "true", "yes", "on") and not admin_flag:
            await inline_query.answer([], cache_time=5, is_personal=True)
            return

        db_user = await get_user_by_tg_id(session, tg_id) if tg_id else None
        if db_user is not None and db_user.is_banned and not admin_flag:
            await inline_query.answer([], cache_time=5, is_personal=True)
            return

        if db_user is not None and getattr(db_user, "language", None):
            lang = normalize_lang(db_user.language)
        else:
            lang = normalize_lang(getattr(from_user, "language_code", None))

        query = (inline_query.query or "").strip()
        if query:
            products = await list_products(session, active_only=True, search=query, limit=15)
        else:
            products = await list_bestseller_products(session, limit=10)
            if not products:
                products = await list_products(session, active_only=True, limit=10)

        rating_map = await get_products_rating_map(
            session, [pws.product.id for pws in products]
        )
        shop_name = (settings_map.get("shop_name") or "").strip()

    bot_username = ""
    bot = getattr(inline_query, "bot", None)
    if bot is not None:
        try:
            me = await bot.get_me()
            bot_username = (getattr(me, "username", None) or "").strip().lstrip("@")
        except Exception:
            logger.warning("Failed to fetch bot username for inline query", exc_info=True)

    results = [
        build_inline_article(
            pws,
            lang=lang,
            bot_username=bot_username,
            sender_tg_id=tg_id,
            rating_summary=rating_map.get(pws.product.id),
            shop_name=shop_name,
        )
        for pws in products
    ]

    await inline_query.answer(results, cache_time=15, is_personal=True)
