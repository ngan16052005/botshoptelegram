from __future__ import annotations

import logging
from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import set_committed_value

from app.bot.notifications import (
    notify_new_order_to_admins,
    notify_referral_order_points,
)
from app.bot.utils import is_admin_tg
from app.config import get_settings
from app.database import get_db_session
from app.models import (
    DailyCheckin,
    FavoriteProduct,
    Order,
    RestockSubscription,
    User,
)
from app.services.cart_service import (
    add_to_cart,
    clear_cart,
    get_cart_summary,
    update_cart_quantity,
)
from app.services.catalog_service import (
    ProductWithStock,
    get_product_with_stock,
    list_categories,
    list_products,
)
from app.services.coupon_service import CouponError, validate_and_calculate_coupon
from app.services.engagement_service import (
    VipTier,
    get_products_rating_map,
    get_user_vip_tier,
    perform_daily_checkin,
    subscribe_restock,
    today_vn_date,
    toggle_favorite,
)
from app.services.order_service import (
    OrderError,
    OutOfStockError,
    checkout_items,
    list_user_orders,
)
from app.services.payment_service import (
    build_vietqr_url,
    create_deposit,
    get_personal_topup_code,
)
from app.services.settings_service import get_all_settings, is_maintenance_enabled
from app.services.user_service import (
    InsufficientBalanceError,
    InsufficientPointsError,
    get_or_create_user,
    get_referral_stats,
    get_user_by_id,
    redeem_points_to_wallet,
    set_user_language,
)
from app.web.security.miniapp_auth import MiniAppAuthError, verify_telegram_init_data

logger = logging.getLogger(__name__)

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(tags=["miniapp"])


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------


class LanguageRequest(BaseModel):
    lang: str = Field(..., min_length=2, max_length=16)


class CartAddRequest(BaseModel):
    product_id: int
    quantity: int = 1


class CartUpdateRequest(BaseModel):
    product_id: int
    delta: int


class QuickItemRequest(BaseModel):
    product_id: int
    quantity: int = 1


class CouponPreviewRequest(BaseModel):
    coupon_code: str = Field(..., min_length=1, max_length=64)
    quick_item: QuickItemRequest | None = None


class CheckoutRequest(BaseModel):
    coupon_code: str | None = None
    customer_note: str | None = None
    quick_item: QuickItemRequest | None = None


class DepositRequest(BaseModel):
    amount: int


class RedeemPointsRequest(BaseModel):
    points: int | None = None


# ---------------------------------------------------------------------------
# Helpers & Serializers
# ---------------------------------------------------------------------------


def _safe_int(raw: str | int | None, default: int) -> int:
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError, AttributeError):
        return default


def _serialize_vip_tier(tier: VipTier) -> dict[str, Any]:
    return {
        "key": tier.key,
        "name_vi": tier.name_vi,
        "name_en": tier.name_en,
        "emoji": tier.emoji,
        "min_spent": int(tier.min_spent),
        "discount_percent": int(tier.discount_percent),
        "next_tier_min_spent": (
            int(tier.next_tier_min_spent)
            if tier.next_tier_min_spent is not None
            else None
        ),
    }


def _serialize_product(
    pws: ProductWithStock,
    *,
    rating_avg: float,
    rating_count: int,
    is_fav: bool,
    is_restock: bool,
) -> dict[str, Any]:
    p = pws.product
    orig = int(p.original_price) if p.original_price else None
    price = int(p.price)
    discount_pct = 0
    if orig and orig > price:
        discount_pct = max(1, round((orig - price) * 100 / orig))

    return {
        "id": p.id,
        "category_id": p.category_id,
        "category_name": pws.category_name,
        "category_emoji": pws.category_emoji,
        "name": p.name,
        "description": p.description or "",
        "product_type": p.product_type,
        "price": price,
        "original_price": orig,
        "discount_percent": discount_pct,
        "min_qty": int(p.min_qty),
        "max_qty": int(p.max_qty),
        "image_url": p.image_url or "",
        "input_prompt": p.input_prompt or "",
        "warranty_note": p.warranty_note or "",
        "sold_count": int(p.sold_count),
        "available_stock": int(pws.available_stock),
        "in_stock": bool(pws.in_stock),
        "rating_avg": float(rating_avg),
        "rating_count": int(rating_count),
        "rating": {"avg": float(rating_avg), "count": int(rating_count)},
        "is_favorite": bool(is_fav),
        "is_restock_subscribed": bool(is_restock),
    }


async def _serialize_cart(session: AsyncSession, user: User) -> dict[str, Any]:
    summary = await get_cart_summary(session, user.id)
    vip_tier = get_user_vip_tier(int(user.total_spent))
    vip_discount_preview = (int(summary.subtotal) * vip_tier.discount_percent) // 100
    estimated_total = max(0, int(summary.subtotal) - vip_discount_preview)

    items: list[dict[str, Any]] = []
    plain_prompts: list[str] = []
    has_stock_issue = False

    for line in summary.lines:
        p = line.product
        is_digital = p.product_type == "digital_auto"
        in_stock = (not is_digital) or line.available_stock > 0
        if is_digital and line.quantity > line.available_stock:
            has_stock_issue = True
        if not is_digital:
            prompt_text = p.input_prompt or f"Thông tin xử lý cho {p.name}"
            plain_prompts.append(f"{p.name}: {prompt_text}")
        items.append(
            {
                "cart_item_id": line.cart_item_id,
                "product_id": p.id,
                "name": p.name,
                "product_type": p.product_type,
                "price": int(p.price),
                "quantity": int(line.quantity),
                "min_qty": int(p.min_qty),
                "max_qty": int(p.max_qty),
                "available_stock": int(line.available_stock),
                "in_stock": bool(in_stock),
                "line_total": int(line.line_total),
                "image_url": p.image_url or "",
                "input_prompt": p.input_prompt or "",
            }
        )

    return {
        "items": items,
        "subtotal": int(summary.subtotal),
        "total_qty": int(summary.total_qty),
        "vip_discount_percent": int(vip_tier.discount_percent),
        "vip_discount_preview": int(vip_discount_preview),
        "estimated_total": int(estimated_total),
        "needs_customer_note": bool(summary.needs_customer_note),
        "input_prompts": plain_prompts,
        "has_stock_issue": bool(has_stock_issue),
    }


def _serialize_order(order: Order) -> dict[str, Any]:
    return {
        "id": order.id,
        "order_code": order.order_code,
        "order_type": order.order_type,
        "status": order.status,
        "subtotal": int(order.subtotal),
        "discount_amount": int(order.discount_amount),
        "total_amount": int(order.total_amount),
        "coupon_code": order.coupon_code,
        "customer_note": order.customer_note,
        "delivery_note": order.delivery_note,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "completed_at": order.completed_at.isoformat() if order.completed_at else None,
        "items": [
            {
                "id": it.id,
                "product_id": it.product_id,
                "product_name": it.product_name,
                "product_type": it.product_type,
                "unit_price": int(it.unit_price),
                "quantity": int(it.quantity),
                "line_total": int(it.line_total),
                "delivered_payload": it.delivered_payload,
            }
            for it in order.items
        ],
    }


async def _resolve_bot_username(request: Request) -> str:
    cached = getattr(request.app.state, "miniapp_bot_username", None)
    if isinstance(cached, str) and cached:
        return cached
    bot = getattr(request.app.state, "bot", None)
    if bot is None:
        return ""
    try:
        me = await bot.get_me()
        uname = str(getattr(me, "username", "") or "").lstrip("@")
        if uname:
            request.app.state.miniapp_bot_username = uname
        return uname
    except Exception:
        return ""


async def _get_checkin_status(session: AsyncSession, user_id: int) -> tuple[bool, int]:
    today = today_vn_date()
    today_str = today.isoformat()
    yesterday_str = (today - timedelta(days=1)).isoformat()

    rows = (
        await session.execute(
            select(DailyCheckin).where(
                DailyCheckin.user_id == user_id,
                DailyCheckin.checkin_date.in_([today_str, yesterday_str]),
            )
        )
    ).scalars().all()
    by_date = {row.checkin_date: row for row in rows}
    if today_str in by_date:
        return True, int(by_date[today_str].streak)
    if yesterday_str in by_date:
        return False, int(by_date[yesterday_str].streak)
    return False, 0


# ---------------------------------------------------------------------------
# Auth Dependency
# ---------------------------------------------------------------------------


async def get_miniapp_user(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> User:
    """
    Authenticate Telegram Mini App request via ``X-Telegram-Init-Data`` header,
    upsert the User record, and enforce ban (403) + maintenance mode (503 for non-admins).
    """
    init_data = request.headers.get("X-Telegram-Init-Data") or ""
    cfg = get_settings()
    try:
        verified = verify_telegram_init_data(init_data, cfg.bot_token)
    except MiniAppAuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    tg_user = verified["user"]
    tg_id = int(tg_user["id"])
    first_name = (tg_user.get("first_name") or "").strip()
    last_name = (tg_user.get("last_name") or "").strip()
    full_name = f"{first_name} {last_name}".strip() or f"User {tg_id}"

    ref_tg_id: int | None = None
    start_param = verified.get("start_param") or ""
    if isinstance(start_param, str) and start_param.startswith("ref_"):
        raw_ref = start_param[4:].strip()
        if raw_ref.isdigit():
            ref_tg_id = int(raw_ref)

    user, _ = await get_or_create_user(
        session,
        tg_id=tg_id,
        username=tg_user.get("username"),
        full_name=full_name,
        referrer_tg_id=ref_tg_id,
        language_code=tg_user.get("language_code"),
    )
    await session.commit()

    if user.is_banned:
        reason = user.ban_reason or "Account is suspended"
        raise HTTPException(status_code=403, detail=reason)

    if not is_admin_tg(user.tg_id) and await is_maintenance_enabled(session):
        raise HTTPException(
            status_code=503,
            detail="Store is currently under maintenance",
        )

    return user


# ---------------------------------------------------------------------------
# Public Shell Route
# ---------------------------------------------------------------------------


@router.get("/app", response_class=HTMLResponse, include_in_schema=False)
async def miniapp_shell(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> HTMLResponse:
    settings_map = await get_all_settings(session)
    shop_name = settings_map.get("shop_name") or get_settings().shop_name
    response = templates.TemplateResponse(
        request,
        "miniapp/index.html",
        {"shop_name": shop_name},
    )
    response.headers["Cache-Control"] = "no-cache"
    return response


# ---------------------------------------------------------------------------
# Authenticated Mini App JSON API
# ---------------------------------------------------------------------------


@router.get("/api/miniapp/bootstrap")
async def api_miniapp_bootstrap(
    request: Request,
    user: User = Depends(get_miniapp_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    cfg = get_settings()
    settings_map = await get_all_settings(session)
    categories_raw = await list_categories(session, active_only=True)
    products_raw = await list_products(session, active_only=True, limit=500)

    product_ids = [pws.product.id for pws in products_raw]
    rating_map = await get_products_rating_map(session, product_ids)

    fav_ids = set(
        (
            await session.execute(
                select(FavoriteProduct.product_id).where(
                    FavoriteProduct.user_id == user.id
                )
            )
        )
        .scalars()
        .all()
    )
    restock_ids = set(
        (
            await session.execute(
                select(RestockSubscription.product_id).where(
                    RestockSubscription.user_id == user.id
                )
            )
        )
        .scalars()
        .all()
    )

    vip_tier = get_user_vip_tier(int(user.total_spent))
    checked_in_today, checkin_streak = await _get_checkin_status(session, user.id)
    ref_stats = await get_referral_stats(session, user.id)
    bot_username = await _resolve_bot_username(request)
    referral_link = (
        f"https://t.me/{bot_username}?start=ref_{user.tg_id}" if bot_username else ""
    )

    bank_id = (settings_map.get("bank_id") or "").strip().upper()
    bank_account_no = (settings_map.get("bank_account_no") or "").strip()
    bank_account_name = (settings_map.get("bank_account_name") or "").strip()
    bank_configured = bool(bank_id and bank_account_no)
    min_deposit_amount = max(
        1000, _safe_int(settings_map.get("min_deposit_amount"), cfg.min_deposit_amount)
    )
    payment_prefix = (settings_map.get("payment_prefix") or cfg.payment_prefix).strip().upper()
    point_to_vnd_rate = max(1, _safe_int(settings_map.get("point_to_vnd_rate"), 1000))
    min_redeem_points = max(1, _safe_int(settings_map.get("min_redeem_points"), 10))
    referral_signup_points = max(0, _safe_int(settings_map.get("referral_signup_points"), 1))
    referral_order_vnd_per_point = max(
        0, _safe_int(settings_map.get("referral_order_vnd_per_point"), 10000)
    )

    cart_data = await _serialize_cart(session, user)

    return {
        "shop_name": settings_map.get("shop_name") or cfg.shop_name,
        "currency": cfg.currency,
        "support_username": (settings_map.get("support_username") or "").lstrip("@"),
        "announcement_banner": (settings_map.get("announcement_banner") or "").strip(),
        "bank_configured": bank_configured,
        "min_deposit_amount": min_deposit_amount,
        "bank": {
            "bank_id": bank_id if bank_configured else "",
            "account_no": bank_account_no if bank_configured else "",
            "account_name": bank_account_name if bank_configured else "",
        },
        "points_config": {
            "point_to_vnd_rate": point_to_vnd_rate,
            "min_redeem_points": min_redeem_points,
            "referral_signup_points": referral_signup_points,
            "referral_order_vnd_per_point": referral_order_vnd_per_point,
        },
        "user": {
            "id": user.id,
            "tg_id": int(user.tg_id),
            "full_name": user.full_name,
            "username": user.username,
            "balance": int(user.balance),
            "points": int(user.points),
            "total_spent": int(user.total_spent),
            "total_deposited": int(user.total_deposited),
            "total_points_earned": int(user.total_points_earned),
            "language": user.language,
            "is_admin": bool(is_admin_tg(user.tg_id)),
            "vip_tier": _serialize_vip_tier(vip_tier),
            "checked_in_today": bool(checked_in_today),
            "checkin_streak": int(checkin_streak),
            "personal_topup_code": get_personal_topup_code(payment_prefix, user.id),
            "invited_count": int(ref_stats["invited_count"]),
            "referral_link": referral_link,
        },
        "categories": [
            {
                "id": cat.id,
                "name": cat.name,
                "slug": cat.slug,
                "emoji": cat.emoji,
                "description": cat.description or "",
                "sort_order": int(cat.sort_order),
                "product_count": int(prod_count),
            }
            for cat, prod_count in categories_raw
        ],
        "products": [
            _serialize_product(
                pws,
                rating_avg=rating_map.get(pws.product.id, (0.0, 0))[0],
                rating_count=rating_map.get(pws.product.id, (0.0, 0))[1],
                is_fav=pws.product.id in fav_ids,
                is_restock=pws.product.id in restock_ids,
            )
            for pws in products_raw
        ],
        "cart": cart_data,
    }


@router.post("/api/miniapp/language")
async def api_miniapp_language(
    body: LanguageRequest,
    user: User = Depends(get_miniapp_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    clean = body.lang.strip().lower()
    if clean not in ("vi", "en"):
        raise HTTPException(
            status_code=400,
            detail="Unsupported language. Use 'vi' or 'en'.",
        )
    updated = await set_user_language(session, user.id, clean)
    await session.commit()
    return {"ok": True, "language": updated.language}


@router.post("/api/miniapp/checkin")
async def api_miniapp_checkin(
    user: User = Depends(get_miniapp_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    result = await perform_daily_checkin(session, user.id)
    await session.commit()
    return {
        "already_checked_in": bool(result.already_checked_in),
        "streak": int(result.streak),
        "points_awarded": int(result.points_awarded),
        "total_points": int(result.total_points),
    }


@router.post("/api/miniapp/favorites/{product_id}/toggle")
async def api_miniapp_toggle_favorite(
    product_id: int,
    user: User = Depends(get_miniapp_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    try:
        favorited = await toggle_favorite(session, user.id, product_id)
    except ValueError as exc:
        await session.rollback()
        msg = str(exc)
        status = 404 if "sản phẩm" in msg.lower() else 400
        raise HTTPException(status_code=status, detail=msg) from exc

    await session.commit()
    return {"product_id": product_id, "favorited": bool(favorited)}


@router.post("/api/miniapp/restock/{product_id}")
async def api_miniapp_subscribe_restock(
    product_id: int,
    user: User = Depends(get_miniapp_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    try:
        subscribed = await subscribe_restock(session, user.id, product_id)
    except ValueError as exc:
        await session.rollback()
        msg = str(exc)
        status = 404 if "không tìm thấy sản phẩm" in msg.lower() else 400
        raise HTTPException(status_code=status, detail=msg) from exc

    await session.commit()
    return {
        "product_id": product_id,
        "subscribed": bool(subscribed),
        "already_subscribed": not bool(subscribed),
    }


@router.post("/api/miniapp/cart/add")
async def api_miniapp_cart_add(
    body: CartAddRequest,
    user: User = Depends(get_miniapp_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    try:
        await add_to_cart(session, user.id, body.product_id, body.quantity)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    await session.commit()
    return await _serialize_cart(session, user)


@router.post("/api/miniapp/cart/update")
async def api_miniapp_cart_update(
    body: CartUpdateRequest,
    user: User = Depends(get_miniapp_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    try:
        await update_cart_quantity(session, user.id, body.product_id, body.delta)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    await session.commit()
    return await _serialize_cart(session, user)


@router.post("/api/miniapp/cart/clear")
async def api_miniapp_cart_clear(
    user: User = Depends(get_miniapp_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    await clear_cart(session, user.id)
    await session.commit()
    return await _serialize_cart(session, user)


@router.post("/api/miniapp/coupon/preview")
async def api_miniapp_coupon_preview(
    body: CouponPreviewRequest,
    user: User = Depends(get_miniapp_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    if body.quick_item is not None:
        if body.quick_item.quantity <= 0:
            raise HTTPException(status_code=400, detail="Quantity must be greater than 0")
        pws = await get_product_with_stock(session, body.quick_item.product_id)
        if pws is None or not pws.product.is_active:
            raise HTTPException(status_code=404, detail="Product not found")
        subtotal = int(pws.product.price) * int(body.quick_item.quantity)
    else:
        cart = await get_cart_summary(session, user.id)
        if not cart.lines:
            raise HTTPException(status_code=400, detail="Cart is empty")
        subtotal = int(cart.subtotal)

    vip_tier = get_user_vip_tier(int(user.total_spent))
    vip_discount = (subtotal * vip_tier.discount_percent) // 100

    try:
        coupon, coupon_discount = await validate_and_calculate_coupon(
            session, body.coupon_code, user.id, subtotal
        )
    except CouponError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    total_discount = min(subtotal, vip_discount + coupon_discount)
    total_amount = max(0, subtotal - total_discount)
    return {
        "valid": True,
        "code": coupon.code,
        "subtotal": subtotal,
        "vip_discount": int(vip_discount),
        "coupon_discount": int(coupon_discount),
        "total_discount": int(total_discount),
        "total_amount": int(total_amount),
    }


@router.post("/api/miniapp/checkout")
async def api_miniapp_checkout(
    request: Request,
    body: CheckoutRequest = Body(default_factory=CheckoutRequest),
    user: User = Depends(get_miniapp_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    if body.quick_item is not None:
        items_spec = [(body.quick_item.product_id, body.quick_item.quantity)]
        clear_user_cart = False
    else:
        cart = await get_cart_summary(session, user.id)
        if not cart.lines:
            raise HTTPException(status_code=400, detail="Giỏ hàng đang trống")
        items_spec = [(line.product.id, line.quantity) for line in cart.lines]
        clear_user_cart = True

    try:
        result = await checkout_items(
            session,
            user_id=user.id,
            items_spec=items_spec,
            coupon_code=body.coupon_code,
            customer_note=body.customer_note,
            clear_user_cart=clear_user_cart,
        )
    except (
        InsufficientBalanceError,
        OutOfStockError,
        CouponError,
        OrderError,
        ValueError,
    ) as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    ref_lang = "vi"
    ref_total_pts = 0
    if result.referrer_tg_id and result.buyer.referrer_id:
        ref_user = await get_user_by_id(session, result.buyer.referrer_id)
        if ref_user is not None:
            ref_lang = ref_user.language
            ref_total_pts = int(ref_user.points)

    await session.commit()

    bot = getattr(request.app.state, "bot", None)
    if bot is not None:
        set_committed_value(result.order, "user", result.buyer)
        set_committed_value(result.order, "items", list(result.items))
        try:
            await notify_new_order_to_admins(bot, result.order)
        except Exception as exc:
            logger.warning("MiniApp admin order notification failed: %s", exc)
        if result.referrer_tg_id and result.commission_points > 0:
            try:
                await notify_referral_order_points(
                    bot,
                    referrer_tg_id=result.referrer_tg_id,
                    points_earned=result.commission_points,
                    total_points=ref_total_pts,
                    order_code=result.order.order_code,
                    user_lang=ref_lang,
                )
            except Exception as exc:
                logger.warning("MiniApp referral order notification failed: %s", exc)

    new_vip = get_user_vip_tier(int(result.buyer.total_spent))
    return {
        "order_id": result.order.id,
        "order_code": result.order.order_code,
        "order_type": result.order.order_type,
        "status": result.order.status,
        "subtotal": int(result.order.subtotal),
        "discount_amount": int(result.order.discount_amount),
        "vip_discount": int(result.vip_discount),
        "vip_tier_key": result.vip_tier_key,
        "coupon_code": result.order.coupon_code,
        "total_amount": int(result.order.total_amount),
        "customer_note": result.order.customer_note,
        "remaining_balance": int(result.buyer.balance),
        "total_spent": int(result.buyer.total_spent),
        "vip_tier": _serialize_vip_tier(new_vip),
        "created_at": (
            result.order.created_at.isoformat() if result.order.created_at else None
        ),
        "items": [
            {
                "id": it.id,
                "product_id": it.product_id,
                "product_name": it.product_name,
                "product_type": it.product_type,
                "unit_price": int(it.unit_price),
                "quantity": int(it.quantity),
                "line_total": int(it.line_total),
                "delivered_payload": it.delivered_payload,
            }
            for it in result.items
        ],
    }


@router.get("/api/miniapp/orders")
async def api_miniapp_orders(
    user: User = Depends(get_miniapp_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    orders = await list_user_orders(session, user.id, limit=20)
    return {"orders": [_serialize_order(o) for o in orders]}


@router.post("/api/miniapp/deposit")
async def api_miniapp_deposit(
    body: DepositRequest,
    user: User = Depends(get_miniapp_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    if body.amount <= 0:
        raise HTTPException(status_code=400, detail="Deposit amount must be positive")

    settings_map = await get_all_settings(session)
    bank_id = (settings_map.get("bank_id") or "").strip().upper()
    account_no = (settings_map.get("bank_account_no") or "").strip()
    account_name = (settings_map.get("bank_account_name") or "").strip()
    if not bank_id or not account_no:
        raise HTTPException(
            status_code=400,
            detail="Shop bank account is not configured yet",
        )

    try:
        dep = await create_deposit(
            session,
            user_id=user.id,
            amount=int(body.amount),
            method="vietqr",
        )
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    qr_url = build_vietqr_url(
        bank_id=bank_id,
        account_no=account_no,
        account_name=account_name,
        amount=int(dep.amount),
        memo=dep.deposit_code,
    )
    await session.commit()

    return {
        "deposit_id": dep.id,
        "deposit_code": dep.deposit_code,
        "amount": int(dep.amount),
        "status": dep.status,
        "qr_url": qr_url,
        "bank_id": bank_id,
        "account_no": account_no,
        "account_name": account_name,
        "memo": dep.deposit_code,
        "created_at": dep.created_at.isoformat() if dep.created_at else None,
    }


@router.post("/api/miniapp/points/redeem")
async def api_miniapp_points_redeem(
    body: RedeemPointsRequest = Body(default_factory=RedeemPointsRequest),
    user: User = Depends(get_miniapp_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    if body.points is not None and body.points <= 0:
        raise HTTPException(status_code=400, detail="Points must be greater than 0")

    try:
        updated_user, redeemed_pts, vnd_credited = await redeem_points_to_wallet(
            session,
            user.id,
            points_to_redeem=body.points,
        )
    except (ValueError, InsufficientPointsError) as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    await session.commit()
    return {
        "redeemed_pts": int(redeemed_pts),
        "vnd_credited": int(vnd_credited),
        "new_balance": int(updated_user.balance),
        "remaining_points": int(updated_user.points),
    }
