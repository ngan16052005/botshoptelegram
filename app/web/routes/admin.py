from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
import math
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
)
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    Response,
)
from fastapi.templating import Jinja2Templates
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.background import BackgroundTask

from app.bot.handlers.profile import is_valid_https_miniapp_url
from app.bot.notifications import (
    notify_admins,
    notify_deposit_approved,
    notify_deposit_rejected,
    notify_order_fulfilled,
    notify_order_refunded,
    notify_restock_available,
    notify_ticket_reply_to_user,
    notify_user,
)
from app.bot.utils import VN_TZ, esc, fmt_dt, fmt_vnd, status_badge
from app.config import get_settings
from app.database import get_db_session
from app.i18n import normalize_lang, t
from app.models import (
    Category,
    Coupon,
    Deposit,
    Order,
    PointTransaction,
    Product,
    StockItem,
    Ticket,
    User,
    WalletTransaction,
    utcnow,
)
from app.services.broadcast_service import send_broadcast
from app.services.catalog_service import (
    create_category,
    create_product,
    delete_category,
    delete_product,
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
from app.services.engagement_service import (
    get_products_rating_map,
    pop_restock_subscribers,
)
from app.services.ops_scheduler import (
    build_daily_digest_text,
    expire_stale_pending_deposits,
    run_sqlite_rolling_backup,
)
from app.services.order_service import (
    OrderError,
    fulfill_manual_order,
    list_orders,
    list_user_orders,
    mark_order_processing,
    refund_order,
)
from app.services.payment_service import approve_deposit, list_deposits, reject_deposit
from app.services.pricing_service import (
    GiftCodeError,
    create_gift_codes_batch,
    disable_gift_code,
    get_products_tiers_map,
    list_gift_codes,
    set_product_price_tiers,
)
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
    get_point_history,
    get_referral_stats,
    get_user_by_id,
    get_wallet_history,
    list_users,
    set_user_ban,
)
from app.web.security.admin_auth import (
    check_login_rate_limit,
    clear_admin_session,
    clear_login_failures,
    create_admin_session,
    get_session_data,
    record_login_failure,
    verify_admin_credentials,
    verify_csrf_token,
)
from app.web.i18n import wt

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates" / "admin"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
templates.env.filters["vnd"] = fmt_vnd
templates.env.filters["dt"] = fmt_dt
templates.env.filters["badge"] = status_badge

router = APIRouter()

logger = logging.getLogger(__name__)
ROLLING_BACKUP_DIR = Path("data/backups")

LANG_COOKIE_NAME = "botshop_admin_lang"
_CSV_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def _get_web_lang(request: Request) -> str:
    return normalize_lang(request.cookies.get(LANG_COOKIE_NAME), default="vi")


def _redirect_msg(url: str, msg: str, kind: str = "ok") -> RedirectResponse:
    base, frag = (url.split("#", 1) + [""])[:2]
    sep = "&" if "?" in base else "?"
    target = f"{base}{sep}flash={quote(msg)}&kind={quote(kind)}"
    if frag:
        target = f"{target}#{frag}"
    return RedirectResponse(url=target, status_code=303)


def _parse_tiers_text(raw_text: str, wlang: str) -> tuple[list[tuple[int, int]], str | None]:
    """Parse multiline `min_qty:unit_price` or `min_qty=unit_price` wholesale tier lines."""
    parsed: list[tuple[int, int]] = []
    seen_qtys: set[int] = set()
    for line_no, raw_line in enumerate((raw_text or "").splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        sep = ":" if ":" in line else ("=" if "=" in line else None)
        if sep is None:
            return [], wt("flash_tiers_invalid_line", wlang, line=line_no)
        parts = line.split(sep)
        if len(parts) != 2:
            return [], wt("flash_tiers_invalid_line", wlang, line=line_no)
        qty_str = parts[0].strip()
        price_str = parts[1].strip()
        if not qty_str or not price_str:
            return [], wt("flash_tiers_invalid_line", wlang, line=line_no)
        try:
            mq = int(qty_str)
            up = int(price_str)
        except ValueError:
            return [], wt("flash_tiers_invalid_line", wlang, line=line_no)
        if mq < 2:
            return [], wt("flash_tiers_min_qty", wlang, line=line_no)
        if up <= 0:
            return [], wt("flash_tiers_unit_price", wlang, line=line_no)
        if mq in seen_qtys:
            return [], wt("flash_tiers_duplicate_qty", wlang, qty=mq)
        seen_qtys.add(mq)
        parsed.append((mq, up))
    return parsed, None


def _is_dt_expired(dt: datetime | None, now_utc: datetime) -> bool:
    if dt is None:
        return False
    aware = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    return aware < now_utc


def _list_rolling_backups(backup_dir: Path | None = None) -> list[dict[str, Any]]:
    root = backup_dir if backup_dir is not None else ROLLING_BACKUP_DIR
    if not root.exists() or not root.is_dir():
        return []
    entries: list[tuple[float, dict[str, Any]]] = []
    for entry in root.glob("shop_*.db"):
        if not entry.is_file():
            continue
        try:
            st = entry.stat()
        except OSError:
            continue
        mtime_dt = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc)
        entries.append(
            (
                st.st_mtime,
                {
                    "filename": entry.name,
                    "size_kb": round(st.st_size / 1024.0, 1),
                    "mtime": fmt_dt(mtime_dt),
                },
            )
        )
    entries.sort(key=lambda item: (item[0], item[1]["filename"]), reverse=True)
    return [item[1] for item in entries]


def _require_admin(request: Request) -> dict[str, str] | None:
    return get_session_data(request)


def _paginate(page: int, total: int, per_page: int) -> dict[str, Any]:
    safe_per_page = max(1, min(int(per_page), 100))
    total_pages = max(1, math.ceil(total / safe_per_page))
    safe_page = max(1, min(int(page), total_pages))
    offset = (safe_page - 1) * safe_per_page

    # Build compact page list with ellipsis markers (None)
    pages: list[int | None] = []
    if total_pages <= 7:
        pages = list(range(1, total_pages + 1))
    else:
        window_start = max(2, safe_page - 1)
        window_end = min(total_pages - 1, safe_page + 1)
        pages.append(1)
        if window_start > 2:
            pages.append(None)
        pages.extend(range(window_start, window_end + 1))
        if window_end < total_pages - 1:
            pages.append(None)
        pages.append(total_pages)

    return {
        "page": safe_page,
        "per_page": safe_per_page,
        "total": total,
        "total_pages": total_pages,
        "offset": offset,
        "has_prev": safe_page > 1,
        "has_next": safe_page < total_pages,
        "prev_page": max(1, safe_page - 1),
        "next_page": min(total_pages, safe_page + 1),
        "pages": pages,
    }


def _sanitize_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection (leading =, +, -, @, tab, CR)."""
    if value is None:
        return ""
    text = str(value)
    if not text:
        return ""
    if text.startswith(_CSV_FORMULA_STARTS) or text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def _build_csv_response(
    headers: list[str], rows: list[list[Any]], filename: str
) -> Response:
    buf = io.StringIO()
    buf.write("\ufeff")  # UTF-8 BOM for clean Excel Vietnamese/Unicode support
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow([_sanitize_csv_cell(h) for h in headers])
    for row in rows:
        writer.writerow([_sanitize_csv_cell(cell) for cell in row])
    return Response(
        content=buf.getvalue().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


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
        "tr": lambda key, **kw: wt(key, wlang, **kw),
        "flash": request.query_params.get("flash", ""),
        "flash_kind": request.query_params.get("kind", "ok"),
        **extra,
    }


@router.get("/admin/lang/{lang_code}", include_in_schema=False)
async def web_set_lang(lang_code: str, request: Request) -> RedirectResponse:
    chosen = normalize_lang(lang_code, default="vi")
    referer = request.headers.get("referer", "")
    target = "/admin"
    if referer:
        parsed = urlsplit(referer)
        if parsed.path.startswith("/admin") and not parsed.path.startswith("/admin/lang/"):
            target = parsed.path + (f"?{parsed.query}" if parsed.query else "")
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
            "tr": lambda key, **kw: wt(key, wlang, **kw),
        },
    )


@router.post("/admin/login")
async def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
) -> RedirectResponse:
    wlang = _get_web_lang(request)
    ip = request.client.host if request.client else "unknown"
    if not check_login_rate_limit(ip):
        return RedirectResponse(
            url=f"/admin/login?error={quote(wt('web_err_rate_limit', wlang))}",
            status_code=303,
        )

    if not verify_admin_credentials(username, password):
        record_login_failure(ip)
        return RedirectResponse(
            url=f"/admin/login?error={quote(wt('web_err_bad_creds', wlang))}",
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
    products = await list_products(session, active_only=False, limit=300)
    product_ids = [p.product.id for p in products]
    rating_map = await get_products_rating_map(session, product_ids)
    tiers_map = await get_products_tiers_map(session, product_ids)
    tier_text_map = {
        pid: "\n".join(f"{tier.min_qty}:{tier.unit_price}" for tier in tlist)
        for pid, tlist in tiers_map.items()
    }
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
            rating_map=rating_map,
            tiers_map=tiers_map,
            tier_text_map=tier_text_map,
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
    wlang = _get_web_lang(request)
    clean_name = name.strip()
    if not clean_name:
        return _redirect_msg(
            "/admin/products",
            wt("flash_invalid_input", wlang, err="Category name is required"),
            kind="err",
        )
    await create_category(
        session, name=clean_name, emoji=emoji, description=description, sort_order=sort_order
    )
    await session.commit()
    return _redirect_msg("/admin/products", wt("flash_cat_created", wlang, name=clean_name))


@router.post("/admin/categories/{cid}/update")
async def web_update_category(
    cid: int,
    request: Request,
    csrf_token: str = Form(...),
    name: str = Form(...),
    emoji: str = Form("📦"),
    description: str = Form(""),
    sort_order: int = Form(0),
    is_active: str = Form("1"),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    wlang = _get_web_lang(request)
    clean_name = name.strip()
    if not clean_name:
        return _redirect_msg(
            "/admin/products",
            wt("flash_invalid_input", wlang, err="Category name is required"),
            kind="err",
        )
    try:
        active_flag = is_active in ("1", "true", "True", "on")
        await update_category(
            session,
            cid,
            name=clean_name,
            emoji=emoji,
            description=description,
            sort_order=int(sort_order),
            is_active=active_flag,
        )
        await session.commit()
        return _redirect_msg("/admin/products", wt("flash_cat_updated", wlang, cid=cid))
    except ValueError as exc:
        return _redirect_msg("/admin/products", str(exc), kind="err")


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
    wlang = _get_web_lang(request)
    await delete_category(session, cid)
    await session.commit()
    return _redirect_msg("/admin/products", wt("flash_cat_deleted", wlang))


@router.post("/admin/products/create")
async def web_create_product(
    request: Request,
    csrf_token: str = Form(...),
    category_id: int = Form(...),
    name: str = Form(...),
    product_type: str = Form("digital_auto"),
    price: int = Form(...),
    original_price: str = Form(""),
    min_qty: int = Form(1),
    max_qty: int = Form(50),
    description: str = Form(""),
    input_prompt: str = Form(""),
    warranty_note: str = Form(""),
    image_url: str = Form(""),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    wlang = _get_web_lang(request)
    orig = int(original_price.strip()) if original_price.strip().isdigit() else None
    safe_min = max(1, int(min_qty))
    safe_max = max(safe_min, int(max_qty))
    try:
        await create_product(
            session,
            category_id=category_id,
            name=name,
            price=price,
            original_price=orig,
            min_qty=safe_min,
            max_qty=safe_max,
            product_type=product_type,
            description=description,
            input_prompt=input_prompt,
            warranty_note=warranty_note,
            image_url=image_url,
        )
        await session.commit()
        return _redirect_msg("/admin/products", wt("flash_prod_created", wlang, name=name.strip()))
    except ValueError as exc:
        return _redirect_msg("/admin/products", str(exc), kind="err")


@router.post("/admin/products/{pid}/update")
async def web_update_product(
    pid: int,
    request: Request,
    csrf_token: str = Form(...),
    name: str = Form(...),
    price: int = Form(...),
    category_id: int | None = Form(None),
    original_price: str | None = Form(None),
    description: str = Form(""),
    warranty_note: str | None = Form(None),
    input_prompt: str | None = Form(None),
    image_url: str | None = Form(None),
    min_qty: int | None = Form(None),
    max_qty: int | None = Form(None),
    sort_order: int | None = Form(None),
    is_active: str | None = Form(None),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    wlang = _get_web_lang(request)
    clean_name = name.strip()
    if not clean_name or int(price) < 0:
        return _redirect_msg(
            "/admin/products",
            wt("flash_invalid_input", wlang, err="Invalid product name or price"),
            kind="err",
        )
    if category_id is not None:
        cat = await session.get(Category, int(category_id))
        if cat is None:
            return _redirect_msg(
                "/admin/products",
                wt("flash_invalid_input", wlang, err=f"Category #{category_id} not found"),
                kind="err",
            )

    raw_form = await request.form()

    parsed_orig: int | None = None
    clear_orig = False
    if "original_price" in raw_form:
        raw_orig = str(raw_form.get("original_price", "")).strip()
        if raw_orig == "":
            clear_orig = True
        elif raw_orig.isdigit():
            val_orig = int(raw_orig)
            if val_orig == 0:
                clear_orig = True
            else:
                parsed_orig = val_orig
        else:
            return _redirect_msg(
                "/admin/products",
                wt("flash_invalid_input", wlang, err="Original price must be a non-negative number"),
                kind="err",
            )

    safe_min: int | None = max(1, int(min_qty)) if min_qty is not None else None
    safe_max: int | None = max(1, int(max_qty)) if max_qty is not None else None
    if safe_min is not None and safe_max is not None and safe_max < safe_min:
        safe_max = safe_min

    try:
        update_kwargs: dict[str, object] = {
            "name": clean_name[:160],
            "price": int(price),
            "description": description.strip(),
        }
        if category_id is not None:
            update_kwargs["category_id"] = int(category_id)
        if parsed_orig is not None:
            update_kwargs["original_price"] = parsed_orig
        if safe_min is not None:
            update_kwargs["min_qty"] = safe_min
        if safe_max is not None:
            update_kwargs["max_qty"] = safe_max
        if sort_order is not None:
            update_kwargs["sort_order"] = int(sort_order)
        if is_active is not None:
            update_kwargs["is_active"] = is_active in ("1", "true", "True", "on")

        prod = await update_product(session, pid, **update_kwargs)

        # Explicitly support clearing nullable optional fields when submitted empty in form
        if clear_orig:
            prod.original_price = None
        if "warranty_note" in raw_form:
            prod.warranty_note = str(raw_form.get("warranty_note", "")).strip()[:300] or None
        if "input_prompt" in raw_form:
            prod.input_prompt = str(raw_form.get("input_prompt", "")).strip()[:500] or None
        if "image_url" in raw_form:
            prod.image_url = str(raw_form.get("image_url", "")).strip()[:500] or None
        if prod.max_qty < prod.min_qty:
            prod.max_qty = prod.min_qty

        await session.commit()
        return _redirect_msg("/admin/products", wt("flash_prod_updated", wlang, pid=pid))
    except ValueError as exc:
        return _redirect_msg("/admin/products", str(exc), kind="err")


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
    wlang = _get_web_lang(request)
    prod = await session.get(Product, pid)
    if prod:
        prod.is_active = not prod.is_active
        await session.commit()
    return _redirect_msg("/admin/products", wt("flash_prod_toggled", wlang, pid=pid))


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
    wlang = _get_web_lang(request)
    await delete_product(session, pid)
    await session.commit()
    return _redirect_msg("/admin/products", wt("flash_prod_deleted", wlang, pid=pid))


@router.post("/admin/products/{product_id}/tiers")
async def web_set_product_tiers(
    product_id: int,
    request: Request,
    csrf_token: str = Form(...),
    tiers_text: str = Form(""),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    wlang = _get_web_lang(request)

    parsed_tiers, err_msg = _parse_tiers_text(tiers_text, wlang)
    if err_msg is not None:
        return _redirect_msg("/admin/products", err_msg, kind="err")

    prod = await session.get(Product, product_id)
    if prod is None:
        return _redirect_msg(
            "/admin/products", wt("flash_prod_not_found", wlang, pid=product_id), kind="err"
        )

    try:
        saved = await set_product_price_tiers(session, product_id, parsed_tiers)
        await session.commit()
    except ValueError as exc:
        return _redirect_msg("/admin/products", str(exc), kind="err")

    if not saved:
        return _redirect_msg(
            "/admin/products", wt("flash_tiers_cleared", wlang, pid=product_id)
        )
    return _redirect_msg(
        "/admin/products",
        wt("flash_tiers_saved", wlang, pid=product_id, count=len(saved)),
    )


# --- Digital Inventory (Stock) ---

@router.get("/admin/stock", response_class=HTMLResponse)
async def admin_stock_page(
    request: Request,
    product_id: str | None = None,
    status: str = "available",
    page: int = 1,
    per_page: int = 30,
    session: AsyncSession = Depends(get_db_session),
) -> Any:
    sess = _require_admin(request)
    if not sess:
        return RedirectResponse(url="/admin/login", status_code=302)

    parsed_product_id: int | None = None
    if product_id is not None and product_id.strip().isdigit():
        parsed_product_id = int(product_id.strip())

    settings_map = await get_all_settings(session)
    digital_products = await list_products(
        session, active_only=False, product_type="digital_auto", limit=300
    )

    status_filter = status if status != "all" else None
    count_stmt = select(func.count(StockItem.id))
    if parsed_product_id is not None:
        count_stmt = count_stmt.where(StockItem.product_id == parsed_product_id)
    if status_filter:
        count_stmt = count_stmt.where(StockItem.status == status_filter)
    total_stock = int((await session.execute(count_stmt)).scalar() or 0)

    pager = _paginate(page, total_stock, per_page)
    stock_rows = await list_stock_items(
        session,
        product_id=parsed_product_id,
        status=status_filter,
        limit=pager["per_page"],
        offset=pager["offset"],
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
            total_stock=total_stock,
            pager=pager,
            prod_name_map=prod_name_map,
            selected_product_id=parsed_product_id,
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
    wlang = _get_web_lang(request)

    combined = raw_lines or ""
    if stock_file is not None and stock_file.filename:
        raw_bytes = await stock_file.read()
        combined = combined + "\n" + raw_bytes.decode("utf-8", errors="replace")

    try:
        res = await bulk_import_stock(session, product_id, combined, deduplicate=True)
        subscribers: list[tuple[int, str]] = []
        prod_name = ""
        prod_price = 0
        if res.added > 0:
            prod = await session.get(Product, product_id)
            if prod is not None:
                prod_name = prod.name
                prod_price = int(prod.price)
                subscribers = await pop_restock_subscribers(session, product_id)
        await session.commit()

        notified = 0
        if subscribers:
            bot = getattr(request.app.state, "bot", None)
            notified = await notify_restock_available(
                bot,
                subscribers=subscribers,
                product_id=product_id,
                product_name=prod_name,
                price=prod_price,
                added_count=res.added,
            )

        flash_msg = wt(
            "flash_stock_imported",
            wlang,
            added=res.added,
            dups=res.duplicates,
            avail=res.total_available,
        )
        if subscribers:
            if wlang == "en":
                flash_msg += f" • 🔔 Notified {notified}/{len(subscribers)} restock subscriber(s)"
            else:
                flash_msg += f" • 🔔 Đã báo có hàng tới {notified}/{len(subscribers)} khách đăng ký"

        return _redirect_msg(
            f"/admin/stock?product_id={product_id}",
            flash_msg,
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
    wlang = _get_web_lang(request)
    await delete_stock_item(session, sid)
    await session.commit()
    return _redirect_msg("/admin/stock", wt("flash_stock_deleted", wlang, sid=sid))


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
    wlang = _get_web_lang(request)
    removed = await clear_available_stock(session, pid)
    await session.commit()
    return _redirect_msg(
        f"/admin/stock?product_id={pid}",
        wt("flash_stock_cleared", wlang, n=removed),
    )


# --- Orders ---

@router.get("/admin/orders", response_class=HTMLResponse)
async def admin_orders_page(
    request: Request,
    status: str = "",
    q: str = "",
    page: int = 1,
    per_page: int = 25,
    session: AsyncSession = Depends(get_db_session),
) -> Any:
    sess = _require_admin(request)
    if not sess:
        return RedirectResponse(url="/admin/login", status_code=302)

    settings_map = await get_all_settings(session)
    safe_per_page = max(1, min(int(per_page), 100))
    req_page = max(1, int(page))
    orders, total = await list_orders(
        session,
        status=status or None,
        search=q,
        limit=safe_per_page,
        offset=(req_page - 1) * safe_per_page,
    )
    pager = _paginate(req_page, total, safe_per_page)
    if req_page > pager["total_pages"] and total > 0:
        orders, total = await list_orders(
            session,
            status=status or None,
            search=q,
            limit=pager["per_page"],
            offset=pager["offset"],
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
            pager=pager,
            filter_status=status,
            search_q=q,
        ),
    )


@router.get("/admin/export/orders.csv")
async def export_orders_csv(
    request: Request,
    status: str = "",
    q: str = "",
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)

    orders, _ = await list_orders(
        session, status=status or None, search=q, limit=10000, offset=0
    )
    headers = [
        "order_code",
        "created_at",
        "status",
        "order_type",
        "user_id",
        "tg_id",
        "username",
        "full_name",
        "items",
        "subtotal",
        "discount_amount",
        "total_amount",
        "coupon_code",
        "customer_note",
        "delivery_note",
    ]
    rows: list[list[Any]] = []
    for o in orders:
        items_summary = "; ".join(
            f"{it.product_name} x{it.quantity} ({it.line_total})" for it in o.items
        )
        rows.append(
            [
                o.order_code,
                fmt_dt(o.created_at),
                o.status,
                o.order_type,
                o.user_id,
                o.user.tg_id if o.user else "",
                o.user.username if o.user and o.user.username else "",
                o.user.full_name if o.user else "",
                items_summary,
                o.subtotal,
                o.discount_amount,
                o.total_amount,
                o.coupon_code or "",
                o.customer_note or "",
                o.delivery_note or "",
            ]
        )
    return _build_csv_response(headers, rows, "orders.csv")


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
    wlang = _get_web_lang(request)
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
        return _redirect_msg(
            "/admin/orders", wt("flash_order_processing", wlang, code=order.order_code)
        )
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
    wlang = _get_web_lang(request)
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
        return _redirect_msg(
            "/admin/orders", wt("flash_order_fulfilled", wlang, code=order.order_code)
        )
    except OrderError as exc:
        return _redirect_msg("/admin/orders", str(exc), kind="err")


@router.post("/admin/orders/{oid}/refund")
async def web_order_refund(
    oid: int,
    request: Request,
    csrf_token: str = Form(...),
    reason: str = Form(""),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    wlang = _get_web_lang(request)
    clean_reason = reason.strip() or wt("web_orders_refund_default", wlang)
    try:
        order, user = await refund_order(session, oid, reason=clean_reason, handled_by=0)
        await session.commit()
        bot = getattr(request.app.state, "bot", None)
        await notify_order_refunded(
            bot,
            user_tg_id=user.tg_id,
            order_code=order.order_code,
            amount=order.total_amount,
            reason=clean_reason,
            new_balance=user.balance,
            user_lang=user.language,
        )
        return _redirect_msg(
            "/admin/orders", wt("flash_order_refunded", wlang, code=order.order_code)
        )
    except OrderError as exc:
        return _redirect_msg("/admin/orders", str(exc), kind="err")


# --- Deposits & Audit Ledgers ---

@router.get("/admin/deposits", response_class=HTMLResponse)
async def admin_deposits_page(
    request: Request,
    status: str = "",
    page: int = 1,
    per_page: int = 25,
    session: AsyncSession = Depends(get_db_session),
) -> Any:
    sess = _require_admin(request)
    if not sess:
        return RedirectResponse(url="/admin/login", status_code=302)

    settings_map = await get_all_settings(session)
    safe_per_page = max(1, min(int(per_page), 100))
    req_page = max(1, int(page))
    deposits, total = await list_deposits(
        session,
        status=status or None,
        limit=safe_per_page,
        offset=(req_page - 1) * safe_per_page,
    )
    pager = _paginate(req_page, total, safe_per_page)
    if req_page > pager["total_pages"] and total > 0:
        deposits, total = await list_deposits(
            session,
            status=status or None,
            limit=pager["per_page"],
            offset=pager["offset"],
        )

    ledger = list(
        (
            await session.execute(
                select(WalletTransaction).order_by(desc(WalletTransaction.id)).limit(40)
            )
        ).scalars().all()
    )
    point_ledger = list(
        (
            await session.execute(
                select(PointTransaction).order_by(desc(PointTransaction.id)).limit(40)
            )
        ).scalars().all()
    )

    ledger_uids = {tx.user_id for tx in ledger} | {ptx.user_id for ptx in point_ledger}
    user_map: dict[int, User] = {}
    if ledger_uids:
        u_rows = (
            await session.execute(select(User).where(User.id.in_(ledger_uids)))
        ).scalars().all()
        user_map = {u.id: u for u in u_rows}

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
            pager=pager,
            ledger=ledger,
            point_ledger=point_ledger,
            user_map=user_map,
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
    wlang = _get_web_lang(request)
    raw_amt = actual_amount.strip()
    amt: int | None = None
    if raw_amt:
        if not raw_amt.isdigit() or int(raw_amt) <= 0:
            return _redirect_msg(
                "/admin/deposits",
                wt("flash_invalid_input", wlang, err="Actual amount must be a positive integer"),
                kind="err",
            )
        amt = int(raw_amt)
    try:
        dep, user, changed = await approve_deposit(
            session, did, actual_amount=amt, approved_by=0, method="manual"
        )
        await session.commit()
        if not changed:
            return _redirect_msg("/admin/deposits", wt("flash_dep_already", wlang), kind="err")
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
        return _redirect_msg(
            "/admin/deposits",
            wt(
                "flash_dep_approved",
                wlang,
                code=dep.deposit_code,
                amt=fmt_vnd(dep.actual_amount or dep.amount, wlang),
            ),
        )
    except ValueError as exc:
        return _redirect_msg("/admin/deposits", str(exc), kind="err")


@router.post("/admin/deposits/{did}/reject")
async def web_reject_deposit(
    did: int,
    request: Request,
    csrf_token: str = Form(...),
    reason: str = Form(""),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    wlang = _get_web_lang(request)
    clean_reason = reason.strip() or wt("web_deps_reject_default", wlang)
    try:
        dep, user, changed = await reject_deposit(
            session, did, approved_by=0, note=clean_reason
        )
        await session.commit()
        if changed:
            bot = getattr(request.app.state, "bot", None)
            await notify_deposit_rejected(
                bot,
                user_tg_id=user.tg_id,
                deposit_code=dep.deposit_code,
                reason=clean_reason,
                user_lang=user.language,
            )
        return _redirect_msg(
            "/admin/deposits", wt("flash_dep_rejected", wlang, code=dep.deposit_code)
        )
    except ValueError as exc:
        return _redirect_msg("/admin/deposits", str(exc), kind="err")


# --- Users ---

async def _build_user_detail_payload(
    session: AsyncSession, uid: int
) -> dict[str, Any] | None:
    user = await get_user_by_id(session, uid)
    if user is None:
        return None
    ref_stats = await get_referral_stats(session, uid)
    orders_count = int(
        (
            await session.execute(
                select(func.count(Order.id)).where(Order.user_id == uid)
            )
        ).scalar()
        or 0
    )
    recent_orders = await list_user_orders(session, uid, limit=10)
    wallet_txs = await get_wallet_history(session, uid, limit=15)
    point_txs = await get_point_history(session, uid, limit=15)

    return {
        "user": {
            "id": user.id,
            "tg_id": user.tg_id,
            "username": user.username,
            "full_name": user.full_name,
            "language": user.language,
            "balance": int(user.balance),
            "points": int(user.points),
            "total_points_earned": int(user.total_points_earned),
            "total_deposited": int(user.total_deposited),
            "total_spent": int(user.total_spent),
            "total_commission": int(user.total_commission),
            "is_banned": bool(user.is_banned),
            "ban_reason": user.ban_reason,
            "created_at": fmt_dt(user.created_at),
            "last_active_at": fmt_dt(user.last_active_at),
        },
        "referral_count": ref_stats["invited_count"],
        "orders_count": orders_count,
        "recent_orders": [
            {
                "id": o.id,
                "order_code": o.order_code,
                "status": o.status,
                "order_type": o.order_type,
                "total_amount": int(o.total_amount),
                "created_at": fmt_dt(o.created_at),
                "items": [
                    {
                        "product_name": it.product_name,
                        "quantity": int(it.quantity),
                        "line_total": int(it.line_total),
                    }
                    for it in o.items
                ],
            }
            for o in recent_orders
        ],
        "wallet_transactions": [
            {
                "id": tx.id,
                "tx_type": tx.tx_type,
                "amount": int(tx.amount),
                "balance_before": int(tx.balance_before),
                "balance_after": int(tx.balance_after),
                "reference_code": tx.reference_code,
                "description": tx.description,
                "created_at": fmt_dt(tx.created_at),
            }
            for tx in wallet_txs
        ],
        "point_transactions": [
            {
                "id": ptx.id,
                "tx_type": ptx.tx_type,
                "points": int(ptx.points),
                "points_before": int(ptx.points_before),
                "points_after": int(ptx.points_after),
                "reference_code": ptx.reference_code,
                "description": ptx.description,
                "created_at": fmt_dt(ptx.created_at),
            }
            for ptx in point_txs
        ],
    }


@router.get("/admin/users", response_class=HTMLResponse)
async def admin_users_page(
    request: Request,
    q: str = "",
    page: int = 1,
    per_page: int = 25,
    session: AsyncSession = Depends(get_db_session),
) -> Any:
    sess = _require_admin(request)
    if not sess:
        return RedirectResponse(url="/admin/login", status_code=302)

    settings_map = await get_all_settings(session)
    safe_per_page = max(1, min(int(per_page), 100))
    req_page = max(1, int(page))
    users, total = await list_users(
        session, search=q, limit=safe_per_page, offset=(req_page - 1) * safe_per_page
    )
    pager = _paginate(req_page, total, safe_per_page)
    if req_page > pager["total_pages"] and total > 0:
        users, total = await list_users(
            session, search=q, limit=pager["per_page"], offset=pager["offset"]
        )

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
            pager=pager,
            search_q=q,
            inspected_detail=None,
        ),
    )


@router.get("/admin/export/users.csv")
async def export_users_csv(
    request: Request,
    q: str = "",
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)

    users, _ = await list_users(session, search=q, limit=10000, offset=0)
    headers = [
        "id",
        "tg_id",
        "username",
        "full_name",
        "language",
        "balance",
        "points",
        "total_points_earned",
        "total_deposited",
        "total_spent",
        "total_commission",
        "is_banned",
        "ban_reason",
        "created_at",
        "last_active_at",
    ]
    rows: list[list[Any]] = []
    for u in users:
        rows.append(
            [
                u.id,
                u.tg_id,
                u.username or "",
                u.full_name,
                u.language,
                u.balance,
                u.points,
                u.total_points_earned,
                u.total_deposited,
                u.total_spent,
                u.total_commission,
                "1" if u.is_banned else "0",
                u.ban_reason or "",
                fmt_dt(u.created_at),
                fmt_dt(u.last_active_at),
            ]
        )
    return _build_csv_response(headers, rows, "users.csv")


@router.get("/admin/api/users/{uid}")
async def admin_api_user_detail(
    uid: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> JSONResponse:
    if not _require_admin(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    detail = await _build_user_detail_payload(session, uid)
    if detail is None:
        raise HTTPException(status_code=404, detail="User not found")
    return JSONResponse(detail)


@router.get("/admin/users/{uid}", response_class=HTMLResponse)
async def admin_user_detail_page(
    uid: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> Any:
    sess = _require_admin(request)
    if not sess:
        return RedirectResponse(url="/admin/login", status_code=302)

    detail = await _build_user_detail_payload(session, uid)
    if detail is None:
        raise HTTPException(status_code=404, detail="User not found")

    settings_map = await get_all_settings(session)
    users, total = await list_users(session, limit=25, offset=0)
    pager = _paginate(1, total, 25)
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
            pager=pager,
            search_q="",
            inspected_detail=detail,
        ),
    )


@router.post("/admin/users/{uid}/balance")
async def web_adjust_user_balance(
    uid: int,
    request: Request,
    csrf_token: str = Form(...),
    delta: int = Form(...),
    reason: str = Form(""),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    wlang = _get_web_lang(request)
    clean_reason = reason.strip() or (
        "Admin điều chỉnh từ Web Dashboard"
        if wlang == "vi"
        else "Admin adjustment from Web Dashboard"
    )
    try:
        tx_type = "admin_credit" if delta > 0 else "admin_debit"
        user, _ = await adjust_wallet_balance(
            session,
            user_id=uid,
            delta=delta,
            tx_type=tx_type,
            description=clean_reason,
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
                reason=esc(clean_reason),
                balance=fmt_vnd(user.balance, user.language),
            ),
        )
        return _redirect_msg(
            "/admin/users",
            wt(
                "flash_user_bal_updated",
                wlang,
                uid=uid,
                sign=sign,
                amt=fmt_vnd(delta, wlang),
            ),
        )
    except ValueError as exc:
        return _redirect_msg("/admin/users", str(exc), kind="err")


@router.post("/admin/users/{uid}/points")
async def web_adjust_user_points(
    uid: int,
    request: Request,
    csrf_token: str = Form(...),
    delta: int = Form(...),
    reason: str = Form(""),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    wlang = _get_web_lang(request)
    clean_reason = reason.strip() or (
        "Admin điều chỉnh điểm thưởng"
        if wlang == "vi"
        else "Admin reward points adjustment"
    )
    try:
        user, _ = await adjust_user_points(
            session,
            user_id=uid,
            delta=delta,
            tx_type="admin_adjust",
            description=clean_reason,
            allow_negative=True,
        )
        await session.commit()
        sign = "+" if delta > 0 else ""
        return _redirect_msg(
            "/admin/users",
            wt(
                "flash_user_pts_updated",
                wlang,
                uid=uid,
                sign=sign,
                delta=f"{delta:,}",
                total=f"{user.points:,}",
            ),
        )
    except ValueError as exc:
        return _redirect_msg("/admin/users", str(exc), kind="err")


@router.post("/admin/users/{uid}/ban")
async def web_toggle_user_ban(
    uid: int,
    request: Request,
    csrf_token: str = Form(...),
    is_banned: str = Form("1"),
    reason: str = Form(""),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    wlang = _get_web_lang(request)
    flag = is_banned in ("1", "true", "True")
    clean_reason = reason.strip() or t("ban_default_reason", wlang)
    try:
        await set_user_ban(session, uid, flag, reason=clean_reason)
        await session.commit()
        return _redirect_msg(
            "/admin/users",
            wt("flash_user_banned" if flag else "flash_user_unbanned", wlang, uid=uid),
        )
    except ValueError as exc:
        return _redirect_msg("/admin/users", str(exc), kind="err")


# --- Coupons ---

@router.get("/admin/coupons", response_class=HTMLResponse)
async def admin_coupons_page(
    request: Request,
    gc_status: str = "all",
    session: AsyncSession = Depends(get_db_session),
) -> Any:
    sess = _require_admin(request)
    if not sess:
        return RedirectResponse(url="/admin/login", status_code=302)

    settings_map = await get_all_settings(session)
    coupons = await list_coupons(session)

    raw_gc = (gc_status or "all").strip().lower()
    if raw_gc in ("active", "unused"):
        norm_gc_status = "active"
        svc_gc_status = "unused"
    elif raw_gc == "redeemed":
        norm_gc_status = "redeemed"
        svc_gc_status = "redeemed"
    elif raw_gc == "disabled":
        norm_gc_status = "disabled"
        svc_gc_status = "disabled"
    else:
        norm_gc_status = "all"
        svc_gc_status = "all"

    gift_codes = await list_gift_codes(session, status=svc_gc_status, limit=80)
    now_utc = utcnow()
    gc_expired_map = {gc.id: _is_dt_expired(gc.expires_at, now_utc) for gc in gift_codes}

    return templates.TemplateResponse(
        request,
        "coupons.html",
        _ctx(
            request,
            sess,
            "coupons",
            settings_map["shop_name"],
            coupons=coupons,
            gift_codes=gift_codes,
            gc_status=norm_gc_status,
            gc_expired_map=gc_expired_map,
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
    wlang = _get_web_lang(request)
    try:
        c = await create_coupon(
            session,
            code=code,
            discount_type=discount_type,
            discount_value=discount_value,
            max_discount=int(max_discount.strip()) if max_discount.strip().isdigit() else None,
            min_order_amount=min_order_amount,
            max_uses=int(max_uses.strip()) if max_uses.strip().isdigit() else None,
            per_user_limit=per_user_limit,
        )
        await session.commit()
        return _redirect_msg("/admin/coupons", wt("flash_coupon_created", wlang, code=c.code))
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
    wlang = _get_web_lang(request)
    await toggle_coupon(session, cid)
    await session.commit()
    return _redirect_msg("/admin/coupons", wt("flash_coupon_toggled", wlang))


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
    wlang = _get_web_lang(request)
    await delete_coupon(session, cid)
    await session.commit()
    return _redirect_msg("/admin/coupons", wt("flash_coupon_deleted", wlang))


# --- Prepaid Gift Codes ---


@router.post("/admin/giftcodes/batch")
async def web_create_giftcodes_batch(
    request: Request,
    csrf_token: str = Form(...),
    count: int = Form(1),
    reward_type: str = Form("balance"),
    reward_value: int = Form(...),
    prefix: str = Form("GIFT"),
    expires_days: str = Form(""),
    note: str = Form(""),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    wlang = _get_web_lang(request)

    expires_at: datetime | None = None
    raw_exp = (expires_days or "").strip()
    if raw_exp:
        try:
            days_int = int(raw_exp)
        except ValueError:
            return _redirect_msg(
                "/admin/coupons#giftcodes",
                wt("flash_gc_invalid_expires", wlang),
                kind="err",
            )
        if days_int <= 0:
            return _redirect_msg(
                "/admin/coupons#giftcodes",
                wt("flash_gc_invalid_expires", wlang),
                kind="err",
            )
        expires_at = datetime.now(timezone.utc) + timedelta(days=days_int)

    try:
        created = await create_gift_codes_batch(
            session,
            count=count,
            reward_type=reward_type,
            reward_value=reward_value,
            prefix=prefix,
            note=note,
            expires_at=expires_at,
        )
        await session.commit()
    except GiftCodeError as exc:
        return _redirect_msg("/admin/coupons#giftcodes", str(exc), kind="err")

    preview = ", ".join(gc.code for gc in created[:3])
    if len(created) > 3:
        preview += f", ... (+{len(created) - 3})"
    return _redirect_msg(
        "/admin/coupons#giftcodes",
        wt("flash_gc_batch_created", wlang, count=len(created), codes=preview),
    )


@router.post("/admin/giftcodes/{gift_code_id}/disable")
async def web_disable_giftcode(
    gift_code_id: int,
    request: Request,
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    wlang = _get_web_lang(request)

    disabled = await disable_gift_code(session, gift_code_id)
    if not disabled:
        return _redirect_msg(
            "/admin/coupons#giftcodes",
            wt("flash_gc_not_found", wlang, gid=gift_code_id),
            kind="err",
        )
    await session.commit()
    return _redirect_msg(
        "/admin/coupons#giftcodes",
        wt("flash_gc_disabled", wlang, gid=gift_code_id),
    )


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
    wlang = _get_web_lang(request)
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
    return _redirect_msg(
        "/admin/tickets", wt("flash_ticket_replied", wlang, code=tk.ticket_code)
    )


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
    wlang = _get_web_lang(request)
    tk = await close_ticket(session, tid)
    await session.commit()
    return _redirect_msg(
        "/admin/tickets", wt("flash_ticket_closed", wlang, code=tk.ticket_code)
    )


# --- Settings, System Health, Broadcast & Backup ---

@router.get("/admin/settings", response_class=HTMLResponse)
async def admin_settings_page(
    request: Request, session: AsyncSession = Depends(get_db_session)
) -> Any:
    sess = _require_admin(request)
    if not sess:
        return RedirectResponse(url="/admin/login", status_code=302)

    settings_map = await get_all_settings(session)
    cfg = get_settings()

    users_cnt = int((await session.execute(select(func.count(User.id)))).scalar() or 0)
    products_cnt = int((await session.execute(select(func.count(Product.id)))).scalar() or 0)
    stock_avail_cnt = int(
        (
            await session.execute(
                select(func.count(StockItem.id)).where(StockItem.status == "available")
            )
        ).scalar()
        or 0
    )
    orders_cnt = int((await session.execute(select(func.count(Order.id)))).scalar() or 0)
    deposits_cnt = int((await session.execute(select(func.count(Deposit.id)))).scalar() or 0)
    tickets_cnt = int((await session.execute(select(func.count(Ticket.id)))).scalar() or 0)
    coupons_cnt = int((await session.execute(select(func.count(Coupon.id)))).scalar() or 0)

    sys_health = {
        "bot_connected": getattr(request.app.state, "bot", None) is not None,
        "bot_mode": cfg.bot_mode,
        "db_type": "SQLite" if cfg.is_sqlite else "PostgreSQL",
        "admin_ids_count": len(cfg.admin_id_list),
        "notify_chat_configured": cfg.notify_chat_id_int is not None or bool(cfg.admin_id_list),
        "records": {
            "users": users_cnt,
            "products": products_cnt,
            "stock_available": stock_avail_cnt,
            "orders": orders_cnt,
            "deposits": deposits_cnt,
            "tickets": tickets_cnt,
            "coupons": coupons_cnt,
        },
    }

    miniapp_url = f"{cfg.normalized_base_url}/app"
    miniapp_https_ready = is_valid_https_miniapp_url(miniapp_url)
    backups = _list_rolling_backups()

    return templates.TemplateResponse(
        request,
        "settings.html",
        _ctx(
            request,
            sess,
            "settings",
            settings_map["shop_name"],
            s=settings_map,
            sys_health=sys_health,
            base_url=cfg.normalized_base_url,
            miniapp_url=miniapp_url,
            miniapp_https_ready=miniapp_https_ready,
            backups=backups,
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
    wlang = _get_web_lang(request)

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
    return _redirect_msg("/admin/settings", wt("flash_settings_saved", wlang))


@router.post("/admin/settings/test-notify")
async def web_settings_test_notify(
    request: Request,
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    sess = _require_admin(request)
    if not sess:
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    wlang = _get_web_lang(request)

    bot = getattr(request.app.state, "bot", None)
    if bot is None:
        return _redirect_msg("/admin/settings", wt("flash_bot_offline", wlang), kind="err")

    cfg = get_settings()
    if cfg.notify_chat_id_int is None and not cfg.admin_id_list:
        return _redirect_msg(
            "/admin/settings", wt("flash_test_notify_no_target", wlang), kind="err"
        )

    settings_map = await get_all_settings(session)
    ping_text = (
        f"🔔 <b>TEST NOTIFICATION PING</b>\n"
        f"• Shop: <b>{esc(settings_map['shop_name'])}</b>\n"
        f"• Admin: <code>{esc(sess['u'])}</code>\n"
        f"• Time: <code>{fmt_dt(utcnow())}</code>\n"
        f"✅ Web Admin → Telegram notification channel is working!"
    )
    await notify_admins(bot, ping_text)
    return _redirect_msg("/admin/settings", wt("flash_test_notify_sent", wlang))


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
    wlang = _get_web_lang(request)
    bot = getattr(request.app.state, "bot", None)
    if bot is None:
        return _redirect_msg("/admin/settings", wt("flash_bot_offline", wlang), kind="err")

    report = await send_broadcast(bot, session, text=message_html)
    return _redirect_msg(
        "/admin/settings",
        wt(
            "flash_broadcast_done",
            wlang,
            sent=report.sent,
            total=report.total,
            blocked=report.blocked,
            failed=report.failed,
        ),
    )


@router.get("/admin/backup")
async def web_download_backup(request: Request) -> Any:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    wlang = _get_web_lang(request)

    cfg = get_settings()
    if not cfg.is_sqlite or ":memory:" in cfg.database_url:
        return _redirect_msg(
            "/admin/settings",
            wt("flash_backup_pg", wlang),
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


# --- Automated Operations Hub ---


@router.post("/admin/ops/expire-deposits")
async def web_ops_expire_deposits(
    request: Request,
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    wlang = _get_web_lang(request)

    expired_count = await expire_stale_pending_deposits(session, older_than_minutes=30)
    await session.commit()
    return _redirect_msg(
        "/admin/settings",
        wt("flash_ops_expired_deposits", wlang, count=expired_count),
    )


@router.post("/admin/ops/run-backup")
async def web_ops_run_backup(
    request: Request,
    csrf_token: str = Form(...),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    wlang = _get_web_lang(request)

    cfg = get_settings()
    try:
        backup_path = await asyncio.to_thread(
            run_sqlite_rolling_backup,
            cfg.database_url,
            ROLLING_BACKUP_DIR,
        )
    except Exception as exc:
        logger.exception("Manual rolling SQLite backup failed: %s", exc)
        return _redirect_msg(
            "/admin/settings",
            wt("flash_ops_backup_skipped", wlang),
            kind="err",
        )

    if backup_path is None:
        return _redirect_msg(
            "/admin/settings",
            wt("flash_ops_backup_skipped", wlang),
            kind="err",
        )
    return _redirect_msg(
        "/admin/settings",
        wt("flash_ops_backup_created", wlang, filename=backup_path.name),
    )


@router.post("/admin/ops/send-digest")
async def web_ops_send_digest(
    request: Request,
    csrf_token: str = Form(...),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if not _require_admin(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    verify_csrf_token(request, csrf_token)
    wlang = _get_web_lang(request)

    today_vn = datetime.now(VN_TZ).strftime("%Y-%m-%d")
    digest_text = await build_daily_digest_text(session, today_vn)

    bot = getattr(request.app.state, "bot", None)
    if bot is None:
        return _redirect_msg("/admin/settings", wt("flash_bot_offline", wlang), kind="err")

    cfg = get_settings()
    admin_ids = cfg.admin_id_list
    if not admin_ids:
        return _redirect_msg(
            "/admin/settings", wt("flash_ops_digest_no_admins", wlang), kind="err"
        )

    sent = 0
    for admin_id in admin_ids:
        try:
            await bot.send_message(chat_id=admin_id, text=digest_text, parse_mode="HTML")
            sent += 1
        except Exception as exc:
            logger.warning("Failed sending daily digest to admin %s: %s", admin_id, exc)

    if sent == 0:
        return _redirect_msg(
            "/admin/settings",
            wt("flash_ops_digest_failed", wlang, date=today_vn, total=len(admin_ids)),
            kind="err",
        )
    return _redirect_msg(
        "/admin/settings",
        wt("flash_ops_digest_sent", wlang, date=today_vn, sent=sent, total=len(admin_ids)),
    )
