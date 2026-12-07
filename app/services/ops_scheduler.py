from __future__ import annotations

import asyncio
import logging
import os
import re
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from aiogram import Bot
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.notifications import notify_admins
from app.bot.utils import VN_TZ, esc, fmt_vnd
from app.config import get_settings
from app.database import get_session_factory
from app.models import Deposit, Order, Ticket, User, utcnow
from app.services.catalog_service import get_low_stock_products
from app.services.settings_service import get_setting, set_setting

logger = logging.getLogger(__name__)

_BACKUP_FILENAME_RE = re.compile(r"^shop_(\d{4}-\d{2}-\d{2})\.db$")
_LAST_DIGEST_SETTING_KEY = "last_daily_digest_date"


async def expire_stale_pending_deposits(
    session: AsyncSession,
    older_than_minutes: int = 30,
) -> int:
    """
    Atomically expire pending deposits older than `older_than_minutes` that have
    no uploaded receipt photo (`receipt_file_id IS NULL` or empty).
    Deposits with a receipt uploaded remain `pending` for Admin manual review.
    """
    minutes = max(1, int(older_than_minutes))
    now = utcnow()
    cutoff = now - timedelta(minutes=minutes)

    res = await session.execute(
        update(Deposit)
        .where(
            Deposit.status == "pending",
            or_(Deposit.receipt_file_id.is_(None), Deposit.receipt_file_id == ""),
            Deposit.created_at < cutoff,
        )
        .values(status="expired", processed_at=now)
        .execution_options(synchronize_session="fetch")
    )
    await session.flush()
    return int(res.rowcount or 0)


def _extract_sqlite_path(database_url: str) -> Path | None:
    if not database_url:
        return None
    low = database_url.strip().lower()
    if not low.startswith("sqlite") or ":memory:" in low:
        return None
    if ":///" not in database_url:
        return None
    raw = database_url.split(":///", 1)[1].split("?", 1)[0].strip()
    if not raw:
        return None
    return Path(raw)


def run_sqlite_rolling_backup(
    database_url: str,
    backup_dir: Path | str = "data/backups",
    retain_days: int = 7,
) -> Path | None:
    """
    Create a WAL-safe `sqlite3.backup()` snapshot named `shop_YYYY-MM-DD.db`
    in `backup_dir` and prune rolling snapshots older than `retain_days`.
    Safely skips non-SQLite URLs, `:memory:` URLs, or missing database files.
    """
    src_path = _extract_sqlite_path(database_url)
    if src_path is None or not src_path.exists():
        return None

    backup_root = Path(backup_dir)
    backup_root.mkdir(parents=True, exist_ok=True)

    now_vn = datetime.now(VN_TZ)
    today_vn = now_vn.date()
    target_path = backup_root / f"shop_{today_vn.isoformat()}.db"
    tmp_path = backup_root / f".shop_{today_vn.isoformat()}.db.tmp"
    tmp_path.unlink(missing_ok=True)

    src_conn: sqlite3.Connection | None = None
    dst_conn: sqlite3.Connection | None = None
    try:
        src_conn = sqlite3.connect(str(src_path), timeout=30.0)
        dst_conn = sqlite3.connect(str(tmp_path), timeout=30.0)
        src_conn.backup(dst_conn)
    except Exception:
        if dst_conn is not None:
            dst_conn.close()
            dst_conn = None
        if src_conn is not None:
            src_conn.close()
            src_conn = None
        tmp_path.unlink(missing_ok=True)
        raise
    finally:
        if dst_conn is not None:
            dst_conn.close()
        if src_conn is not None:
            src_conn.close()

    os.replace(tmp_path, target_path)

    retain = max(1, int(retain_days))
    cutoff_ts = now_vn.timestamp() - (retain * 86400)
    target_resolved = target_path.resolve()

    for entry in backup_root.iterdir():
        if not entry.is_file():
            continue
        try:
            if entry.resolve() == target_resolved:
                continue
        except OSError:
            continue
        match = _BACKUP_FILENAME_RE.match(entry.name)
        if not match:
            continue
        try:
            file_date = date.fromisoformat(match.group(1))
        except ValueError:
            continue
        age_days = (today_vn - file_date).days
        try:
            mtime = entry.stat().st_mtime
        except OSError:
            mtime = now_vn.timestamp()
        if age_days >= retain or mtime < cutoff_ts:
            entry.unlink(missing_ok=True)

    return target_path


async def build_daily_digest_text(
    session: AsyncSession,
    report_date_str: str,
) -> str:
    """
    Build an HTML-formatted Admin daily revenue & operations summary for `report_date_str`
    (`YYYY-MM-DD` in Asia/Ho_Chi_Minh UTC+7).
    """
    target_date = date.fromisoformat(report_date_str.strip())
    start_vn = datetime(target_date.year, target_date.month, target_date.day, tzinfo=VN_TZ)
    start_utc = start_vn.astimezone(timezone.utc)
    end_utc = (start_vn + timedelta(days=1)).astimezone(timezone.utc)

    valid_statuses = ["completed", "pending", "processing"]

    revenue_today = int(
        (
            await session.execute(
                select(func.coalesce(func.sum(Order.total_amount), 0)).where(
                    Order.status.in_(valid_statuses),
                    Order.created_at >= start_utc,
                    Order.created_at < end_utc,
                )
            )
        ).scalar()
        or 0
    )
    orders_today = int(
        (
            await session.execute(
                select(func.count(Order.id)).where(
                    Order.status.in_(valid_statuses),
                    Order.created_at >= start_utc,
                    Order.created_at < end_utc,
                )
            )
        ).scalar()
        or 0
    )
    deposits_today = int(
        (
            await session.execute(
                select(
                    func.coalesce(
                        func.sum(func.coalesce(Deposit.actual_amount, Deposit.amount)),
                        0,
                    )
                ).where(
                    Deposit.status == "approved",
                    Deposit.processed_at >= start_utc,
                    Deposit.processed_at < end_utc,
                )
            )
        ).scalar()
        or 0
    )
    new_users_today = int(
        (
            await session.execute(
                select(func.count(User.id)).where(
                    User.created_at >= start_utc,
                    User.created_at < end_utc,
                )
            )
        ).scalar()
        or 0
    )

    pending_orders = int(
        (
            await session.execute(
                select(func.count(Order.id)).where(
                    Order.status.in_(["pending", "processing"])
                )
            )
        ).scalar()
        or 0
    )
    pending_deposits = int(
        (
            await session.execute(
                select(func.count(Deposit.id)).where(Deposit.status == "pending")
            )
        ).scalar()
        or 0
    )
    open_tickets = int(
        (
            await session.execute(
                select(func.count(Ticket.id)).where(Ticket.status == "open")
            )
        ).scalar()
        or 0
    )

    low_stock_items = await get_low_stock_products(session, threshold=5, limit=1000)
    low_stock_count = len(low_stock_items)

    shop_name = await get_setting(session, "shop_name", "Shop Tự Động 24/7")
    date_display = target_date.strftime("%d/%m/%Y")

    lines = [
        f"📊 <b>BÁO CÁO NGÀY {esc(date_display)} — {esc(shop_name)}</b>",
        "",
        f"💰 Doanh thu hôm nay: <b>{fmt_vnd(revenue_today)}</b>",
        f"🛒 Đơn hàng hôm nay: <b>{orders_today:,}</b>",
        f"🏦 Tổng tiền nạp duyệt: <b>{fmt_vnd(deposits_today)}</b>",
        f"👤 Khách hàng mới: <b>{new_users_today:,}</b>",
        "",
        "📌 <b>Tồn đọng cần xử lý:</b>",
        f"• Đơn dịch vụ chờ xử lý: <b>{pending_orders:,}</b>",
        f"• Lệnh nạp chờ duyệt: <b>{pending_deposits:,}</b>",
        f"• Ticket đang mở: <b>{open_tickets:,}</b>",
        f"• Sản phẩm sắp hết kho (≤5): <b>{low_stock_count:,}</b>",
    ]
    if low_stock_items:
        preview = ", ".join(
            f"{esc(item.product.name)} ({item.available_stock})"
            for item in low_stock_items[:3]
        )
        lines.append(f"  ↳ <code>{preview}</code>")

    return "\n".join(lines)


async def maybe_send_daily_digest(
    session: AsyncSession,
    bot: Bot | None,
    *,
    now_vn: datetime | None = None,
    digest_hour: int = 22,
) -> bool:
    """
    Send the daily Admin revenue digest once per VN calendar day once
    `now_vn.hour >= digest_hour`. Idempotent via `Setting` key `last_daily_digest_date`.
    """
    if now_vn is None:
        current_vn = datetime.now(VN_TZ)
    elif now_vn.tzinfo is None:
        current_vn = now_vn.replace(tzinfo=VN_TZ)
    else:
        current_vn = now_vn.astimezone(VN_TZ)

    if current_vn.hour < int(digest_hour):
        return False

    if bot is None:
        return False

    report_date_str = current_vn.strftime("%Y-%m-%d")
    last_sent = (await get_setting(session, _LAST_DIGEST_SETTING_KEY, "")).strip()
    if last_sent == report_date_str:
        return False

    digest_text = await build_daily_digest_text(session, report_date_str)
    await notify_admins(bot, digest_text)
    await set_setting(session, _LAST_DIGEST_SETTING_KEY, report_date_str)
    return True


async def run_ops_cycle(
    bot: Bot | None = None,
    *,
    backup_dir: Path | str = "data/backups",
) -> dict[str, Any]:
    """
    Execute one full operational maintenance cycle:
      1. Expire stale unreceipted pending deposits (>30 min)
      2. Send daily Admin digest (idempotent, after 22:00 VN)
      3. Run WAL-safe rolling SQLite backup (7-day retention)
    Each step isolates exceptions so one failure never aborts the rest.
    """
    factory = get_session_factory()
    cfg = get_settings()

    expired_deposits = 0
    digest_sent = False
    backup_path: Path | None = None

    try:
        async with factory() as session:
            expired_deposits = await expire_stale_pending_deposits(session)
            await session.commit()
    except Exception as exc:
        logger.exception("Ops cycle failed expiring stale deposits: %s", exc)

    try:
        async with factory() as session:
            digest_sent = await maybe_send_daily_digest(session, bot)
            if digest_sent:
                await session.commit()
    except Exception as exc:
        logger.exception("Ops cycle failed sending daily digest: %s", exc)

    try:
        backup_path = await asyncio.to_thread(
            run_sqlite_rolling_backup,
            cfg.database_url,
            backup_dir,
        )
    except Exception as exc:
        logger.exception("Ops cycle failed running SQLite rolling backup: %s", exc)

    return {
        "expired_deposits": expired_deposits,
        "digest_sent": digest_sent,
        "backup_path": str(backup_path) if backup_path is not None else None,
    }


def start_ops_scheduler_loop(
    bot: Bot | None = None,
    interval_seconds: float = 300,
) -> asyncio.Task[None]:
    """
    Launch a resilient background asyncio task that runs `run_ops_cycle(bot)` every
    `interval_seconds`. Catches runtime exceptions so it never crashes, and exits
    cleanly on `asyncio.CancelledError`.
    """
    sleep_sec = max(0.01, float(interval_seconds))

    async def _loop() -> None:
        while True:
            try:
                await run_ops_cycle(bot)
            except asyncio.CancelledError:
                logger.info("Ops scheduler loop cancelled; exiting cleanly.")
                return
            except Exception as exc:
                logger.exception("Unhandled error in ops scheduler loop: %s", exc)

            try:
                await asyncio.sleep(sleep_sec)
            except asyncio.CancelledError:
                logger.info("Ops scheduler loop cancelled during sleep; exiting cleanly.")
                return

    return asyncio.create_task(_loop(), name="ops-scheduler")
