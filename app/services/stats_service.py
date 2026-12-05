from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Deposit, Order, OrderItem, Product, Ticket, User, utcnow
from app.services.catalog_service import get_low_stock_products


def _start_of_day_utc(dt: datetime) -> datetime:
    return dt.replace(hour=0, minute=0, second=0, microsecond=0)


async def get_dashboard_stats(session: AsyncSession) -> dict[str, Any]:
    now = utcnow()
    today_start = _start_of_day_utc(now)
    days_7_start = today_start - timedelta(days=6)
    days_30_start = today_start - timedelta(days=29)
    days_14_start = today_start - timedelta(days=13)

    valid_statuses = ["completed", "pending", "processing"]

    revenue_today = int(
        (
            await session.execute(
                select(func.coalesce(func.sum(Order.total_amount), 0)).where(
                    Order.status.in_(valid_statuses),
                    Order.created_at >= today_start,
                )
            )
        ).scalar()
        or 0
    )
    revenue_7d = int(
        (
            await session.execute(
                select(func.coalesce(func.sum(Order.total_amount), 0)).where(
                    Order.status.in_(valid_statuses),
                    Order.created_at >= days_7_start,
                )
            )
        ).scalar()
        or 0
    )
    revenue_30d = int(
        (
            await session.execute(
                select(func.coalesce(func.sum(Order.total_amount), 0)).where(
                    Order.status.in_(valid_statuses),
                    Order.created_at >= days_30_start,
                )
            )
        ).scalar()
        or 0
    )
    revenue_total = int(
        (
            await session.execute(
                select(func.coalesce(func.sum(Order.total_amount), 0)).where(
                    Order.status.in_(valid_statuses)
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
                    Order.created_at >= today_start,
                )
            )
        ).scalar()
        or 0
    )
    orders_total = int(
        (
            await session.execute(
                select(func.count(Order.id)).where(Order.status.in_(valid_statuses))
            )
        ).scalar()
        or 0
    )
    pending_orders = int(
        (
            await session.execute(
                select(func.count(Order.id)).where(Order.status.in_(["pending", "processing"]))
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
    deposits_today = int(
        (
            await session.execute(
                select(func.coalesce(func.sum(Deposit.actual_amount), 0)).where(
                    Deposit.status == "approved",
                    Deposit.processed_at >= today_start,
                )
            )
        ).scalar()
        or 0
    )
    total_users = int((await session.execute(select(func.count(User.id)))).scalar() or 0)
    new_users_today = int(
        (
            await session.execute(
                select(func.count(User.id)).where(User.created_at >= today_start)
            )
        ).scalar()
        or 0
    )
    total_wallet_balance = int(
        (await session.execute(select(func.coalesce(func.sum(User.balance), 0)))).scalar() or 0
    )

    # 14-day revenue & order chart (DB-agnostic Python bucketing so SQLite & Postgres behave identically)
    recent_orders = (
        await session.execute(
            select(Order.created_at, Order.total_amount).where(
                Order.status.in_(valid_statuses),
                Order.created_at >= days_14_start,
            )
        )
    ).all()

    chart_buckets: dict[str, dict[str, int]] = {}
    for offset in range(14):
        day_dt = days_14_start + timedelta(days=offset)
        key = day_dt.strftime("%Y-%m-%d")
        chart_buckets[key] = {"revenue": 0, "orders": 0}

    for created_at, total_amt in recent_orders:
        if created_at is None:
            continue
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        key = created_at.astimezone(timezone.utc).strftime("%Y-%m-%d")
        if key in chart_buckets:
            chart_buckets[key]["revenue"] += int(total_amt or 0)
            chart_buckets[key]["orders"] += 1

    chart_labels = [k[5:] for k in chart_buckets.keys()]  # MM-DD
    chart_revenue = [v["revenue"] for v in chart_buckets.values()]
    chart_orders = [v["orders"] for v in chart_buckets.values()]

    # Top products by revenue
    top_rows = (
        await session.execute(
            select(
                OrderItem.product_name,
                func.sum(OrderItem.quantity).label("qty"),
                func.sum(OrderItem.line_total).label("rev"),
            )
            .join(Order, Order.id == OrderItem.order_id)
            .where(Order.status.in_(valid_statuses))
            .group_by(OrderItem.product_name)
            .order_by(desc("rev"))
            .limit(6)
        )
    ).all()
    top_products = [
        {"name": r[0], "qty": int(r[1] or 0), "revenue": int(r[2] or 0)} for r in top_rows
    ]

    low_stock = await get_low_stock_products(session, threshold=5, limit=8)

    total_products = int((await session.execute(select(func.count(Product.id)))).scalar() or 0)

    return {
        "revenue_today": revenue_today,
        "revenue_7d": revenue_7d,
        "revenue_30d": revenue_30d,
        "revenue_total": revenue_total,
        "orders_today": orders_today,
        "orders_total": orders_total,
        "pending_orders": pending_orders,
        "pending_deposits": pending_deposits,
        "open_tickets": open_tickets,
        "deposits_today": deposits_today,
        "total_users": total_users,
        "new_users_today": new_users_today,
        "total_wallet_balance": total_wallet_balance,
        "total_products": total_products,
        "chart_labels": chart_labels,
        "chart_revenue": chart_revenue,
        "chart_orders": chart_orders,
        "top_products": top_products,
        "low_stock": low_stock,
    }
