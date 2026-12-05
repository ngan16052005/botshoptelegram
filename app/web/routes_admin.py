from __future__ import annotations

import json
import sqlite3
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
)
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.background import BackgroundTask

from app.bot.notifications import (
    notify_deposit_approved,
    notify_deposit_rejected,
    notify_order_fulfilled,
    notify_order_refunded,
    notify_ticket_reply_to_user,
    notify_user,
)
from app.bot.utils import esc, fmt_dt, fmt_vnd, status_badge
from app.config import get_settings
from app.database import get_db_session
from app.i18n import normalize_lang, t
from app.models import WalletTransaction
from app.services.broadcast_service import send_broadcast
from app.services.catalog_service import (
    create_category,
    create_product,
    delete_category,
    delete_product,
    list_categories,
    list_products,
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
    list_orders,
    mark_order_processing,
    refund_order,
)
from app.services.payment_service import approve_deposit, list_deposits, reject_deposit
from app.services.settings_service import get_all_settings, update_settings_bulk
from app.services.stats_service import get_dashboard_stats
from app.services.stock_service import (
    bulk_import_stock,
    clear_available_stock,
    delete_stock_item,
    list_stock_items,
)
from app.services.ticket_service import (
    add_ticket_message,
    close_ticket,
    list_tickets,
)
from app.services.user_service import (
    adjust_user_points,
    adjust_wallet_balance,
    list_users,
    set_user_ban,
)
from app.web.auth import (
    check_login_rate_limit,
    clear_admin_session,
    clear_login_failures,
    create_admin_session,
    get_session_data,
    record_login_failure,
    verify_admin_credentials,
    verify_csrf_token,
)

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
templates.env.filters["vnd"] = fmt_vnd
templates.env.filters["dt"] = fmt_dt
templates.env.filters["badge"] = status_badge

router = APIRouter()


LANG_COOKIE_NAME = "botshop_admin_lang"


def _get_web_lang(request: Request) -> str:
    return normalize_lang(request.cookies.get(LANG_COOKIE_NAME), default="vi")


def _redirect_msg(url: str, msg: str, kind: str = "ok") -> RedirectResponse:
    sep = "&" if "?" in url else "?"
    return RedirectResponse(
        url=f"{url}{sep}flash={quote(msg)}&kind={quote(kind)}", status_code=303
    )


def _require_admin(request: Request) -> dict[str, str] | None:
    return get_session_data(request)


def _ctx(
    request: Request,
    sess: dict[str, str],
    active: str,
    shop_name: str,
    **extra: Any,
) -> dict[str, Any]:
    wlang = _get_web_lang(request)
    return {
        "request": request,
        "admin_user": sess["u"],
        "csrf_token": sess["csrf"],
        "active_nav": active,
        "shop_name": shop_name,
        "web_lang": wlang,
        "tr": lambda key, **kw: t(key, wlang, **kw),
        "flash": request.query_params.get("flash", ""),
        "flash_kind": request.query_params.get("kind", "ok"),
        **extra,
    }


@router.get("/admin/lang/{lang_code}", include_in_schema=False)
async def web_set_lang(lang_code: str, request: Request) -> RedirectResponse:
    chosen = normalize_lang(lang_code, default="vi")
    referer = request.headers.get("referer", "")
    target = "/admin"
    if referer and "/admin" in referer:
        # Keep safe relative path under /admin
        idx = referer.find("/admin")
        cand = referer[idx:]
        if cand.startswith("/admin") and not cand.startswith("/admin/lang/"):
            target = cand
    resp = RedirectResponse(url=target, status_code=302)
    resp.set_cookie(
        key=LANG_COOKIE_NAME,
        value=chosen,
        max_age=60 * 60 * 24 * 365,
        samesite="lax",
        path="/",
    )
    return resp


@router.get("/", include_in_schema=False)
async def root_redirect() -> RedirectResponse:
    return RedirectResponse(url="/admin", status_code=302)


# --- Authentication ---

@router.get("/admin/login", response_class=HTMLResponse)
async def login_page(request: Request) -> HTMLResponse:
    if _require_admin(request):
        return RedirectResponse(url="/admin", status_code=302)  # type: ignore[return-value]
    wlang = _get_web_lang(request)
    return templates.TemplateResponse(
        request,
        "login.html",
        {
            "error": request.query_params.get("error", ""),
            "web_lang": wlang,
            "tr": lambda key, **kw: t(key, wlang, **kw),
        },
    )


@router.post("/admin/login")
async def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
) -> RedirectResponse:
    ip = request.client.host if request.client else "unknown"
    if not check_login_rate_limit(ip):
        return RedirectResponse(
            url=f"/admin/login?error={quote('Đăng nhập sai quá nhiều lần. Thử lại sau 5 phút.')}",
            status_code=303,
        )

    if not verify_admin_credentials(username, password):
        record_login_failure(ip)
        return RedirectResponse(
            url=f"/admin/login?error={quote('Sai tài khoản hoặc mật khẩu quản trị.')}",
            status_code=303,
        )

    clear_login_failures(ip)
    resp = RedirectResponse(url="/admin", status_code=303)
    create_admin_session(resp, username.strip())
    return resp


@router.post("/admin/logout")
async def logout_submit(request: Request, csrf_token: str = Form(...)) -> RedirectResponse:
    verify_csrf_token(request, csrf_token)
    resp = RedirectResponse(url="/admin/login", status_code=303)
    clear_admin_session(resp)
    return resp


# --- Dashboard Overview ---

@router.get("/admin", response_class=HTMLResponse)
async def admin_dashboard(
    request: Request, session: AsyncSession = Depends(get_db_session)
) -> Any:
    sess = _require_admin(request)
    if not sess:
        return RedirectResponse(url="/admin/login", status_code=302)

    settings_map = await get_all_settings(session)
    stats = await get_dashboard_stats(session)
    recent_orders, _ = await list_orders(session, limit=8)
    pending_deps, _ = await list_deposits(session, status="pending", limit=6)

    return templates.TemplateResponse(
        request,
        "dashboard.html",
        _ctx(
            request,
            sess,
            "dashboard",
            settings_map["shop_name"],
            stats=stats,
            recent_orders=recent_orders,
            pending_deps=pending_deps,
            chart_labels_json=json.dumps(stats["chart_labels"]),
            chart_revenue_json=json.dumps(stats["chart_revenue"]),
            chart_orders_json=json.dumps(stats["chart_orders"]),
        ),
    )


@router.get("/admin/api/stats")
async def admin_api_stats(
    request: Request, session: AsyncSession = Depends(get_db_session)
) -> JSONResponse:
    if not _require_admin(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    stats = await get_dashboard_stats(session)
    serializable = {k: v for k, v in stats.items() if k != "low_stock"}
    serializable["low_stock"] = [
        {"id": p.product.id, "name": p.product.name, "stock": p.available_stock}
        for p in stats["low_stock"]
    ]
    return JSONResponse(serializable)


# --- Categories & Products ---

@router.get("/admin/products", response_class=HTMLResponse)
async def admin_products_page(
    request: Request, session: AsyncSession = Depends(get_db_session)
) -> Any:
    sess = _require_admin(request)
    if not sess:
        return RedirectResponse(url="/admin/login", status_code=302)

    settings_map = await get_all_settings(session)
    categories = await list_categories(session, active_only=False)
    products = await list_products(session, active_only=False, limit=200)
    return templates.TemplateResponse(
        request,
        "products.html",
        _ctx(
            request,
            sess,
            "products",
            settings_map["shop_name"],
            categories=categories,
            products=products,
        ),
    )


@router.post("/admin/categories/create")
async def web_create_category(
    request: Request,
    csrf_token: str = Form(...),
    name: str = Form(...),
    emoji: str = Form("📦"),
    description: str = Form(""),
    sort_order: int = Form(0),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    await create_category(
        session, name=name, emoji=emoji, description=description, sort_order=sort_order
    )
    await session.commit()
    return _redirect_msg("/admin/products", f"Đã tạo danh mục '{name}'")


@router.post("/admin/categories/{cid}/delete")
async def web_delete_category(
    cid: int,
    request: Request,
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    await delete_category(session, cid)
    await session.commit()
    return _redirect_msg("/admin/products", "Đã xóa danh mục")


@router.post("/admin/products/create")
async def web_create_product(
    request: Request,
    csrf_token: str = Form(...),
    category_id: int = Form(...),
    name: str = Form(...),
    product_type: str = Form("digital_auto"),
    price: int = Form(...),
    original_price: str = Form(""),
    description: str = Form(""),
    input_prompt: str = Form(""),
    warranty_note: str = Form(""),
    image_url: str = Form(""),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    orig = int(original_price) if original_price.strip().isdigit() else None
    try:
        await create_product(
            session,
            category_id=category_id,
            name=name,
            price=price,
            original_price=orig,
            product_type=product_type,
            description=description,
            input_prompt=input_prompt,
            warranty_note=warranty_note,
            image_url=image_url,
        )
        await session.commit()
        return _redirect_msg("/admin/products", f"Đã thêm sản phẩm '{name}'")
    except ValueError as exc:
        return _redirect_msg("/admin/products", str(exc), kind="err")


@router.post("/admin/products/{pid}/update")
async def web_update_product(
    pid: int,
    request: Request,
    csrf_token: str = Form(...),
    name: str = Form(...),
    price: int = Form(...),
    description: str = Form(""),
    warranty_note: str = Form(""),
    input_prompt: str = Form(""),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    await update_product(
        session,
        pid,
        name=name.strip(),
        price=int(price),
        description=description.strip(),
        warranty_note=warranty_note.strip() or None,
        input_prompt=input_prompt.strip() or None,
    )
    await session.commit()
    return _redirect_msg("/admin/products", f"Đã cập nhật sản phẩm #{pid}")


@router.post("/admin/products/{pid}/toggle")
async def web_toggle_product(
    pid: int,
    request: Request,
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    from app.models import Product

    prod = await session.get(Product, pid)
    if prod:
        prod.is_active = not prod.is_active
        await session.commit()
    return _redirect_msg("/admin/products", f"Đã đổi trạng thái sản phẩm #{pid}")


@router.post("/admin/products/{pid}/delete")
async def web_delete_product(
    pid: int,
    request: Request,
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    await delete_product(session, pid)
    await session.commit()
    return _redirect_msg("/admin/products", f"Đã xóa sản phẩm #{pid}")


# --- Digital Inventory (Stock) ---

@router.get("/admin/stock", response_class=HTMLResponse)
async def admin_stock_page(
    request: Request,
    product_id: int | None = None,
    status: str = "available",
    session: AsyncSession = Depends(get_db_session),
) -> Any:
    sess = _require_admin(request)
    if not sess:
        return RedirectResponse(url="/admin/login", status_code=302)

    settings_map = await get_all_settings(session)
    digital_products = await list_products(
        session, active_only=False, product_type="digital_auto", limit=200
    )
    stock_rows = await list_stock_items(
        session,
        product_id=product_id,
        status=status if status != "all" else None,
        limit=120,
    )
    prod_name_map = {p.product.id: p.product.name for p in digital_products}

    return templates.TemplateResponse(
        request,
        "stock.html",
        _ctx(
            request,
            sess,
            "stock",
            settings_map["shop_name"],
            digital_products=digital_products,
            stock_rows=stock_rows,
            prod_name_map=prod_name_map,
            selected_product_id=product_id,
            selected_status=status,
        ),
    )


@router.post("/admin/stock/import")
async def web_import_stock(
    request: Request,
    csrf_token: str = Form(...),
    product_id: int = Form(...),
    raw_lines: str = Form(""),
    stock_file: UploadFile | None = File(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)

    combined = raw_lines or ""
    if stock_file is not None and stock_file.filename:
        raw_bytes = await stock_file.read()
        combined = combined + "\n" + raw_bytes.decode("utf-8", errors="replace")

    try:
        res = await bulk_import_stock(session, product_id, combined, deduplicate=True)
        await session.commit()
        return _redirect_msg(
            f"/admin/stock?product_id={product_id}",
            f"Nhập kho xong: +{res.added} mới, {res.duplicates} trùng. Tổng khả dụng: {res.total_available}",
        )
    except ValueError as exc:
        return _redirect_msg("/admin/stock", str(exc), kind="err")


@router.post("/admin/stock/{sid}/delete")
async def web_delete_stock(
    sid: int,
    request: Request,
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    await delete_stock_item(session, sid)
    await session.commit()
    return _redirect_msg("/admin/stock", f"Đã xóa item kho #{sid}")


@router.post("/admin/stock/clear/{pid}")
async def web_clear_stock(
    pid: int,
    request: Request,
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    removed = await clear_available_stock(session, pid)
    await session.commit()
    return _redirect_msg(f"/admin/stock?product_id={pid}", f"Đã xóa {removed} mục chưa bán")


# --- Orders ---

@router.get("/admin/orders", response_class=HTMLResponse)
async def admin_orders_page(
    request: Request,
    status: str = "",
    q: str = "",
    session: AsyncSession = Depends(get_db_session),
) -> Any:
    sess = _require_admin(request)
    if not sess:
        return RedirectResponse(url="/admin/login", status_code=302)

    settings_map = await get_all_settings(session)
    orders, total = await list_orders(
        session, status=status or None, search=q, limit=80
    )
    return templates.TemplateResponse(
        request,
        "orders.html",
        _ctx(
            request,
            sess,
            "orders",
            settings_map["shop_name"],
            orders=orders,
            total=total,
            filter_status=status,
            search_q=q,
        ),
    )


@router.post("/admin/orders/{oid}/processing")
async def web_order_processing(
    oid: int,
    request: Request,
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    try:
        order = await mark_order_processing(session, oid, handled_by=0)
        await session.commit()
        bot = getattr(request.app.state, "bot", None)
        if order.user:
            await notify_user(
                bot,
                order.user.tg_id,
                t("notif_order_processing", order.user.language, code=esc(order.order_code)),
            )
        return _redirect_msg("/admin/orders", f"Đã nhận xử lý đơn {order.order_code}")
    except OrderError as exc:
        return _redirect_msg("/admin/orders", str(exc), kind="err")


@router.post("/admin/orders/{oid}/fulfill")
async def web_order_fulfill(
    oid: int,
    request: Request,
    csrf_token: str = Form(...),
    delivery_note: str = Form(...),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    try:
        order = await fulfill_manual_order(session, oid, delivery_note, handled_by=0)
        await session.commit()
        bot = getattr(request.app.state, "bot", None)
        if order.user:
            await notify_order_fulfilled(
                bot,
                user_tg_id=order.user.tg_id,
                order_code=order.order_code,
                delivery_note=delivery_note,
                user_lang=order.user.language,
            )
        return _redirect_msg("/admin/orders", f"Đã bàn giao đơn {order.order_code} tới Telegram khách!")
    except OrderError as exc:
        return _redirect_msg("/admin/orders", str(exc), kind="err")


@router.post("/admin/orders/{oid}/refund")
async def web_order_refund(
    oid: int,
    request: Request,
    csrf_token: str = Form(...),
    reason: str = Form("Hoàn tiền bởi Admin"),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    try:
        order, user = await refund_order(session, oid, reason=reason, handled_by=0)
        await session.commit()
        bot = getattr(request.app.state, "bot", None)
        await notify_order_refunded(
            bot,
            user_tg_id=user.tg_id,
            order_code=order.order_code,
            amount=order.total_amount,
            reason=reason,
            new_balance=user.balance,
            user_lang=user.language,
        )
        return _redirect_msg("/admin/orders", f"Đã hoàn tiền đơn {order.order_code} về ví khách")
    except OrderError as exc:
        return _redirect_msg("/admin/orders", str(exc), kind="err")


# --- Deposits & Ledger ---

@router.get("/admin/deposits", response_class=HTMLResponse)
async def admin_deposits_page(
    request: Request,
    status: str = "",
    session: AsyncSession = Depends(get_db_session),
) -> Any:
    sess = _require_admin(request)
    if not sess:
        return RedirectResponse(url="/admin/login", status_code=302)

    settings_map = await get_all_settings(session)
    deposits, total = await list_deposits(session, status=status or None, limit=80)
    ledger = list(
        (
            await session.execute(
                select(WalletTransaction).order_by(desc(WalletTransaction.id)).limit(40)
            )
        ).scalars().all()
    )
    return templates.TemplateResponse(
        request,
        "deposits.html",
        _ctx(
            request,
            sess,
            "deposits",
            settings_map["shop_name"],
            deposits=deposits,
            total=total,
            ledger=ledger,
            filter_status=status,
        ),
    )


@router.post("/admin/deposits/{did}/approve")
async def web_approve_deposit(
    did: int,
    request: Request,
    csrf_token: str = Form(...),
    actual_amount: str = Form(""),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    amt = int(actual_amount) if actual_amount.strip().isdigit() else None
    try:
        dep, user, changed = await approve_deposit(
            session, did, actual_amount=amt, approved_by=0, method="manual"
        )
        await session.commit()
        if not changed:
            return _redirect_msg("/admin/deposits", "Lệnh nạp này đã xử lý trước đó", kind="err")
        bot = getattr(request.app.state, "bot", None)
        ulabel = f"{user.full_name} (@{user.username})" if user.username else user.full_name
        await notify_deposit_approved(
            bot,
            user_tg_id=user.tg_id,
            user_label=ulabel,
            deposit_code=dep.deposit_code,
            credited_amount=dep.actual_amount or dep.amount,
            new_balance=user.balance,
            method="manual",
            user_lang=user.language,
        )
        return _redirect_msg("/admin/deposits", f"Đã duyệt {dep.deposit_code} (+{fmt_vnd(dep.actual_amount or dep.amount)})")
    except ValueError as exc:
        return _redirect_msg("/admin/deposits", str(exc), kind="err")


@router.post("/admin/deposits/{did}/reject")
async def web_reject_deposit(
    did: int,
    request: Request,
    csrf_token: str = Form(...),
    reason: str = Form("Không khớp giao dịch ngân hàng"),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    try:
        dep, user, changed = await reject_deposit(session, did, approved_by=0, note=reason)
        await session.commit()
        if changed:
            bot = getattr(request.app.state, "bot", None)
            await notify_deposit_rejected(
                bot,
                user_tg_id=user.tg_id,
                deposit_code=dep.deposit_code,
                reason=reason,
                user_lang=user.language,
            )
        return _redirect_msg("/admin/deposits", f"Đã từ chối lệnh {dep.deposit_code}")
    except ValueError as exc:
        return _redirect_msg("/admin/deposits", str(exc), kind="err")


# --- Users ---

@router.get("/admin/users", response_class=HTMLResponse)
async def admin_users_page(
    request: Request,
    q: str = "",
    session: AsyncSession = Depends(get_db_session),
) -> Any:
    sess = _require_admin(request)
    if not sess:
        return RedirectResponse(url="/admin/login", status_code=302)

    settings_map = await get_all_settings(session)
    users, total = await list_users(session, search=q, limit=100)
    return templates.TemplateResponse(
        request,
        "users.html",
        _ctx(
            request,
            sess,
            "users",
            settings_map["shop_name"],
            users=users,
            total=total,
            search_q=q,
        ),
    )


@router.post("/admin/users/{uid}/balance")
async def web_adjust_user_balance(
    uid: int,
    request: Request,
    csrf_token: str = Form(...),
    delta: int = Form(...),
    reason: str = Form("Admin điều chỉnh từ Web Dashboard"),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    try:
        tx_type = "admin_credit" if delta > 0 else "admin_debit"
        user, _ = await adjust_wallet_balance(
            session,
            user_id=uid,
            delta=delta,
            tx_type=tx_type,
            description=reason,
            allow_negative=True,
        )
        await session.commit()
        bot = getattr(request.app.state, "bot", None)
        sign = "+" if delta > 0 else ""
        await notify_user(
            bot,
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
        return _redirect_msg("/admin/users", f"Đã cập nhật số dư user #{uid} ({sign}{fmt_vnd(delta)})")
    except ValueError as exc:
        return _redirect_msg("/admin/users", str(exc), kind="err")


@router.post("/admin/users/{uid}/points")
async def web_adjust_user_points(
    uid: int,
    request: Request,
    csrf_token: str = Form(...),
    delta: int = Form(...),
    reason: str = Form("Admin điều chỉnh điểm thưởng"),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    try:
        user, _ = await adjust_user_points(
            session,
            user_id=uid,
            delta=delta,
            tx_type="admin_adjust",
            description=reason,
            allow_negative=True,
        )
        await session.commit()
        sign = "+" if delta > 0 else ""
        return _redirect_msg(
            "/admin/users", f"Đã cập nhật điểm user #{uid} ({sign}{delta:,} điểm → {user.points:,} điểm)"
        )
    except ValueError as exc:
        return _redirect_msg("/admin/users", str(exc), kind="err")


@router.post("/admin/users/{uid}/ban")
async def web_toggle_user_ban(
    uid: int,
    request: Request,
    csrf_token: str = Form(...),
    is_banned: str = Form("1"),
    reason: str = Form("Vi phạm quy định"),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    flag = is_banned in ("1", "true", "True")
    await set_user_ban(session, uid, flag, reason=reason)
    await session.commit()
    return _redirect_msg("/admin/users", f"Đã {'khóa' if flag else 'mở khóa'} user #{uid}")


# --- Coupons ---

@router.get("/admin/coupons", response_class=HTMLResponse)
async def admin_coupons_page(
    request: Request, session: AsyncSession = Depends(get_db_session)
) -> Any:
    sess = _require_admin(request)
    if not sess:
        return RedirectResponse(url="/admin/login", status_code=302)

    settings_map = await get_all_settings(session)
    coupons = await list_coupons(session)
    return templates.TemplateResponse(
        request,
        "coupons.html",
        _ctx(
            request,
            sess,
            "coupons",
            settings_map["shop_name"],
            coupons=coupons,
        ),
    )


@router.post("/admin/coupons/create")
async def web_create_coupon(
    request: Request,
    csrf_token: str = Form(...),
    code: str = Form(...),
    discount_type: str = Form("percent"),
    discount_value: int = Form(...),
    max_discount: str = Form(""),
    min_order_amount: int = Form(0),
    max_uses: str = Form(""),
    per_user_limit: int = Form(1),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    try:
        c = await create_coupon(
            session,
            code=code,
            discount_type=discount_type,
            discount_value=discount_value,
            max_discount=int(max_discount) if max_discount.strip().isdigit() else None,
            min_order_amount=min_order_amount,
            max_uses=int(max_uses) if max_uses.strip().isdigit() else None,
            per_user_limit=per_user_limit,
        )
        await session.commit()
        return _redirect_msg("/admin/coupons", f"Đã tạo mã '{c.code}'")
    except CouponError as exc:
        return _redirect_msg("/admin/coupons", str(exc), kind="err")


@router.post("/admin/coupons/{cid}/toggle")
async def web_toggle_coupon(
    cid: int,
    request: Request,
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    await toggle_coupon(session, cid)
    await session.commit()
    return _redirect_msg("/admin/coupons", "Đã đổi trạng thái mã giảm giá")


@router.post("/admin/coupons/{cid}/delete")
async def web_delete_coupon(
    cid: int,
    request: Request,
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    await delete_coupon(session, cid)
    await session.commit()
    return _redirect_msg("/admin/coupons", "Đã xóa mã giảm giá")


# --- Tickets ---

@router.get("/admin/tickets", response_class=HTMLResponse)
async def admin_tickets_page(
    request: Request,
    status: str = "",
    session: AsyncSession = Depends(get_db_session),
) -> Any:
    sess = _require_admin(request)
    if not sess:
        return RedirectResponse(url="/admin/login", status_code=302)

    settings_map = await get_all_settings(session)
    tickets = await list_tickets(session, status=status or None, limit=60)
    return templates.TemplateResponse(
        request,
        "tickets.html",
        _ctx(
            request,
            sess,
            "tickets",
            settings_map["shop_name"],
            tickets=tickets,
            filter_status=status,
        ),
    )


@router.post("/admin/tickets/{tid}/reply")
async def web_reply_ticket(
    tid: int,
    request: Request,
    csrf_token: str = Form(...),
    message: str = Form(...),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    tk = await add_ticket_message(
        session, ticket_id=tid, sender_role="admin", message=message, sender_id=0
    )
    await session.commit()
    bot = getattr(request.app.state, "bot", None)
    if tk.user:
        await notify_ticket_reply_to_user(
            bot,
            user_tg_id=tk.user.tg_id,
            ticket_id=tk.id,
            ticket_code=tk.ticket_code,
            reply_text=message,
            user_lang=tk.user.language,
        )
    return _redirect_msg("/admin/tickets", f"Đã gửi phản hồi cho ticket {tk.ticket_code}")


@router.post("/admin/tickets/{tid}/close")
async def web_close_ticket(
    tid: int,
    request: Request,
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    tk = await close_ticket(session, tid)
    await session.commit()
    return _redirect_msg("/admin/tickets", f"Đã đóng ticket {tk.ticket_code}")


# --- Settings, Broadcast & Backup ---

@router.get("/admin/settings", response_class=HTMLResponse)
async def admin_settings_page(
    request: Request, session: AsyncSession = Depends(get_db_session)
) -> Any:
    sess = _require_admin(request)
    if not sess:
        return RedirectResponse(url="/admin/login", status_code=302)

    settings_map = await get_all_settings(session)
    cfg = get_settings()
    return templates.TemplateResponse(
        request,
        "settings.html",
        _ctx(
            request,
            sess,
            "settings",
            settings_map["shop_name"],
            s=settings_map,
            base_url=cfg.normalized_base_url,
            is_sqlite=cfg.is_sqlite,
            has_sepay=bool(cfg.sepay_api_key),
            has_payos=bool(cfg.payos_checksum_key),
            has_casso=bool(cfg.casso_secure_token),
        ),
    )


@router.post("/admin/settings")
async def web_save_settings(
    request: Request,
    csrf_token: str = Form(...),
    shop_name: str = Form(...),
    welcome_message: str = Form(""),
    support_username: str = Form(""),
    bank_id: str = Form("MB"),
    bank_account_no: str = Form(""),
    bank_account_name: str = Form(""),
    payment_prefix: str = Form("NAP"),
    min_deposit_amount: str = Form("10000"),
    referral_signup_points: str = Form("1"),
    referral_order_vnd_per_point: str = Form("10000"),
    point_to_vnd_rate: str = Form("1000"),
    min_redeem_points: str = Form("10"),
    force_sub_channel: str = Form(""),
    announcement_banner: str = Form(""),
    maintenance_mode: str = Form("0"),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)

    await update_settings_bulk(
        session,
        {
            "shop_name": shop_name,
            "welcome_message": welcome_message,
            "support_username": support_username,
            "bank_id": bank_id,
            "bank_account_no": bank_account_no,
            "bank_account_name": bank_account_name,
            "payment_prefix": payment_prefix,
            "min_deposit_amount": min_deposit_amount,
            "referral_signup_points": referral_signup_points,
            "referral_order_vnd_per_point": referral_order_vnd_per_point,
            "point_to_vnd_rate": point_to_vnd_rate,
            "min_redeem_points": min_redeem_points,
            "force_sub_channel": force_sub_channel,
            "announcement_banner": announcement_banner,
            "maintenance_mode": "1" if maintenance_mode in ("1", "on", "true") else "0",
        },
    )
    return _redirect_msg("/admin/settings", "Đã lưu cấu hình cửa hàng!")


@router.post("/admin/broadcast")
async def web_broadcast(
    request: Request,
    csrf_token: str = Form(...),
    message_html: str = Form(...),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    bot = getattr(request.app.state, "bot", None)
    if bot is None:
        return _redirect_msg("/admin/settings", "Bot Telegram chưa được kết nối (kiểm tra BOT_TOKEN)", kind="err")

    report = await send_broadcast(bot, session, text=message_html)
    return _redirect_msg(
        "/admin/settings",
        f"Broadcast hoàn tất: gửi {report.sent}/{report.total} (chặn: {report.blocked}, lỗi: {report.failed})",
    )


@router.get("/admin/backup")
async def web_download_backup(request: Request) -> Any:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)

    cfg = get_settings()
    if not cfg.is_sqlite or ":memory:" in cfg.database_url:
        return _redirect_msg(
            "/admin/settings",
            "Đang dùng PostgreSQL — dùng pg_dump trên VPS để sao lưu.",
            kind="err",
        )

    db_rel = cfg.database_url.split(":///", 1)[1]
    src_path = Path(db_rel)
    if not src_path.exists():
        raise HTTPException(status_code=404, detail="SQLite database file not found")

    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp_path = Path(tmp.name)
    tmp.close()

    src_conn = sqlite3.connect(str(src_path))
    dst_conn = sqlite3.connect(str(tmp_path))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    return FileResponse(
        path=str(tmp_path),
        filename="shop_backup.db",
        media_type="application/octet-stream",
        background=BackgroundTask(lambda: tmp_path.unlink(missing_ok=True)),
    )
