from __future__ import annotations

import hashlib
from dataclasses import dataclass

from sqlalchemy import delete, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Product, StockItem, utcnow


@dataclass
class StockImportResult:
    added: int
    duplicates: int
    empty_lines: int
    total_available: int


def _hash_content(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()


async def bulk_import_stock(
    session: AsyncSession,
    product_id: int,
    raw_lines: str,
    deduplicate: bool = True,
) -> StockImportResult:
    product = await session.get(Product, product_id)
    if product is None:
        raise ValueError("Không tìm thấy sản phẩm")
    if product.product_type != "digital_auto":
        raise ValueError("Sản phẩm này thuộc loại xử lý thủ công, không dùng kho tự động")

    lines = raw_lines.splitlines()
    existing_hashes: set[str] = set()
    if deduplicate:
        rows = (
            await session.execute(
                select(StockItem.content_hash).where(StockItem.product_id == product_id)
            )
        ).scalars().all()
        existing_hashes = set(rows)

    added = 0
    duplicates = 0
    empty_lines = 0
    now = utcnow()
    to_insert: list[StockItem] = []

    for line in lines:
        cleaned = line.strip()
        if not cleaned:
            empty_lines += 1
            continue
        h = _hash_content(cleaned)
        if deduplicate and h in existing_hashes:
            duplicates += 1
            continue
        existing_hashes.add(h)
        to_insert.append(
            StockItem(
                product_id=product_id,
                content=cleaned,
                content_hash=h,
                status="available",
                created_at=now,
            )
        )
        added += 1

    if to_insert:
        session.add_all(to_insert)
        await session.flush()

    total_available = await count_available_stock(session, product_id)
    return StockImportResult(
        added=added,
        duplicates=duplicates,
        empty_lines=empty_lines,
        total_available=total_available,
    )


async def count_available_stock(session: AsyncSession, product_id: int) -> int:
    return int(
        (
            await session.execute(
                select(func.count(StockItem.id)).where(
                    StockItem.product_id == product_id,
                    StockItem.status == "available",
                )
            )
        ).scalar()
        or 0
    )


async def list_stock_items(
    session: AsyncSession,
    product_id: int | None = None,
    status: str | None = "available",
    limit: int = 100,
    offset: int = 0,
) -> list[StockItem]:
    stmt = select(StockItem)
    if product_id is not None:
        stmt = stmt.where(StockItem.product_id == product_id)
    if status:
        stmt = stmt.where(StockItem.status == status)
    rows = (
        await session.execute(stmt.order_by(desc(StockItem.id)).limit(limit).offset(offset))
    ).scalars().all()
    return list(rows)


async def export_available_stock(session: AsyncSession, product_id: int) -> list[str]:
    rows = (
        await session.execute(
            select(StockItem.content)
            .where(StockItem.product_id == product_id, StockItem.status == "available")
            .order_by(StockItem.id)
        )
    ).scalars().all()
    return list(rows)


async def delete_stock_item(session: AsyncSession, stock_id: int) -> bool:
    item = await session.get(StockItem, stock_id)
    if item is None or item.status == "sold":
        return False
    await session.delete(item)
    await session.flush()
    return True


async def clear_available_stock(session: AsyncSession, product_id: int) -> int:
    res = await session.execute(
        delete(StockItem).where(
            StockItem.product_id == product_id,
            StockItem.status == "available",
        )
    )
    await session.flush()
    return int(res.rowcount or 0)
