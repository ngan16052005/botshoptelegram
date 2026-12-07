from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Category, Product, StockItem, utcnow


@dataclass
class ProductWithStock:
    product: Product
    available_stock: int
    category_name: str = ""
    category_emoji: str = "📦"

    @property
    def is_digital(self) -> bool:
        return self.product.product_type == "digital_auto"

    @property
    def in_stock(self) -> bool:
        return (not self.is_digital) or self.available_stock > 0


def slugify(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    norm = re.sub(r"[^a-zA-Z0-9]+", "-", norm).strip("-").lower()
    return norm or "cat"


async def create_category(
    session: AsyncSession,
    name: str,
    emoji: str = "📦",
    description: str = "",
    sort_order: int = 0,
    is_active: bool = True,
) -> Category:
    base_slug = slugify(name)
    slug = base_slug
    idx = 1
    while (await session.execute(select(Category.id).where(Category.slug == slug))).scalar_one_or_none():
        idx += 1
        slug = f"{base_slug}-{idx}"

    cat = Category(
        name=name.strip()[:120],
        slug=slug,
        emoji=(emoji or "📦").strip()[:16],
        description=description.strip(),
        sort_order=sort_order,
        is_active=is_active,
        created_at=utcnow(),
    )
    session.add(cat)
    await session.flush()
    return cat


async def update_category(
    session: AsyncSession,
    category_id: int,
    *,
    name: str | None = None,
    emoji: str | None = None,
    description: str | None = None,
    sort_order: int | None = None,
    is_active: bool | None = None,
) -> Category:
    cat = await session.get(Category, category_id)
    if cat is None:
        raise ValueError("Không tìm thấy danh mục")
    if name is not None:
        cat.name = name.strip()[:120]
    if emoji is not None:
        cat.emoji = (emoji.strip() or "📦")[:16]
    if description is not None:
        cat.description = description.strip()
    if sort_order is not None:
        cat.sort_order = sort_order
    if is_active is not None:
        cat.is_active = is_active
    await session.flush()
    return cat


async def delete_category(session: AsyncSession, category_id: int) -> bool:
    cat = await session.get(Category, category_id)
    if cat is None:
        return False
    await session.delete(cat)
    await session.flush()
    return True


async def list_categories(
    session: AsyncSession,
    active_only: bool = True,
) -> list[tuple[Category, int]]:
    prod_subq = (
        select(Product.category_id, func.count(Product.id).label("pcnt"))
        .where(Product.is_active.is_(True) if active_only else True)
        .group_by(Product.category_id)
        .subquery()
    )
    stmt = (
        select(Category, func.coalesce(prod_subq.c.pcnt, 0).label("pcnt"))
        .outerjoin(prod_subq, Category.id == prod_subq.c.category_id)
        .order_by(asc(Category.sort_order), asc(Category.id))
    )
    if active_only:
        stmt = stmt.where(Category.is_active.is_(True))
    rows = (await session.execute(stmt)).all()
    return [(r[0], int(r[1])) for r in rows]


async def create_product(
    session: AsyncSession,
    *,
    category_id: int,
    name: str,
    price: int,
    product_type: str = "digital_auto",
    description: str = "",
    original_price: int | None = None,
    min_qty: int = 1,
    max_qty: int = 50,
    image_url: str | None = None,
    input_prompt: str | None = None,
    warranty_note: str | None = None,
    sort_order: int = 0,
    is_active: bool = True,
) -> Product:
    if product_type not in ("digital_auto", "manual_service"):
        raise ValueError("Loại sản phẩm phải là digital_auto hoặc manual_service")
    if price < 0:
        raise ValueError("Giá sản phẩm không hợp lệ")

    product = Product(
        category_id=category_id,
        name=name.strip()[:160],
        description=description.strip(),
        product_type=product_type,
        price=int(price),
        original_price=int(original_price) if original_price else None,
        min_qty=max(1, int(min_qty)),
        max_qty=max(1, int(max_qty)),
        image_url=(image_url or "").strip() or None,
        input_prompt=(input_prompt or "").strip() or None,
        warranty_note=(warranty_note or "").strip() or None,
        sort_order=int(sort_order),
        is_active=is_active,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    session.add(product)
    await session.flush()
    return product


async def update_product(
    session: AsyncSession,
    product_id: int,
    **kwargs: object,
) -> Product:
    product = await session.get(Product, product_id)
    if product is None:
        raise ValueError("Không tìm thấy sản phẩm")
    allowed = {
        "category_id",
        "name",
        "description",
        "product_type",
        "price",
        "original_price",
        "min_qty",
        "max_qty",
        "image_url",
        "input_prompt",
        "warranty_note",
        "sort_order",
        "is_active",
    }
    for k, v in kwargs.items():
        if k in allowed and v is not None:
            setattr(product, k, v)
    product.updated_at = utcnow()
    await session.flush()
    return product


async def delete_product(session: AsyncSession, product_id: int) -> bool:
    product = await session.get(Product, product_id)
    if product is None:
        return False
    await session.delete(product)
    await session.flush()
    return True


def _stock_count_subquery():
    return (
        select(StockItem.product_id, func.count(StockItem.id).label("avail"))
        .where(StockItem.status == "available")
        .group_by(StockItem.product_id)
        .subquery()
    )


async def get_product_with_stock(
    session: AsyncSession, product_id: int
) -> ProductWithStock | None:
    subq = _stock_count_subquery()
    stmt = (
        select(Product, func.coalesce(subq.c.avail, 0), Category.name, Category.emoji)
        .join(Category, Category.id == Product.category_id)
        .outerjoin(subq, Product.id == subq.c.product_id)
        .where(Product.id == product_id)
    )
    row = (await session.execute(stmt)).first()
    if row is None:
        return None
    return ProductWithStock(
        product=row[0],
        available_stock=int(row[1]),
        category_name=row[2],
        category_emoji=row[3],
    )


async def list_products(
    session: AsyncSession,
    *,
    category_id: int | None = None,
    active_only: bool = True,
    search: str = "",
    product_type: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[ProductWithStock]:
    subq = _stock_count_subquery()
    stmt = (
        select(Product, func.coalesce(subq.c.avail, 0), Category.name, Category.emoji)
        .join(Category, Category.id == Product.category_id)
        .outerjoin(subq, Product.id == subq.c.product_id)
    )
    if category_id is not None:
        stmt = stmt.where(Product.category_id == category_id)
    if active_only:
        stmt = stmt.where(Product.is_active.is_(True), Category.is_active.is_(True))
    if product_type:
        stmt = stmt.where(Product.product_type == product_type)
    if search.strip():
        q = search.strip().lower()
        stmt = stmt.where(
            or_(
                func.lower(Product.name).contains(q),
                func.lower(Product.description).contains(q),
            )
        )
    stmt = stmt.order_by(asc(Product.sort_order), desc(Product.sold_count), asc(Product.id))
    rows = (await session.execute(stmt.limit(limit).offset(offset))).all()
    return [
        ProductWithStock(
            product=r[0],
            available_stock=int(r[1]),
            category_name=r[2],
            category_emoji=r[3],
        )
        for r in rows
    ]


async def get_low_stock_products(
    session: AsyncSession, threshold: int = 5, limit: int = 10
) -> list[ProductWithStock]:
    subq = _stock_count_subquery()
    stmt = (
        select(Product, func.coalesce(subq.c.avail, 0).label("avail"), Category.name, Category.emoji)
        .join(Category, Category.id == Product.category_id)
        .outerjoin(subq, Product.id == subq.c.product_id)
        .where(
            Product.is_active.is_(True),
            Product.product_type == "digital_auto",
            func.coalesce(subq.c.avail, 0) <= threshold,
        )
        .order_by(asc("avail"), asc(Product.id))
        .limit(limit)
    )
    rows = (await session.execute(stmt)).all()
    return [
        ProductWithStock(
            product=r[0],
            available_stock=int(r[1]),
            category_name=r[2],
            category_emoji=r[3],
        )
        for r in rows
    ]


async def list_bestseller_products(
    session: AsyncSession, limit: int = 10
) -> list[ProductWithStock]:
    subq = _stock_count_subquery()
    safe_limit = max(1, int(limit))
    stmt = (
        select(Product, func.coalesce(subq.c.avail, 0), Category.name, Category.emoji)
        .join(Category, Category.id == Product.category_id)
        .outerjoin(subq, Product.id == subq.c.product_id)
        .where(Product.is_active.is_(True), Category.is_active.is_(True))
        .order_by(desc(Product.sold_count), asc(Product.sort_order), asc(Product.id))
        .limit(safe_limit)
    )
    rows = (await session.execute(stmt)).all()
    return [
        ProductWithStock(
            product=r[0],
            available_stock=int(r[1]),
            category_name=r[2],
            category_emoji=r[3],
        )
        for r in rows
    ]


async def list_discounted_products(
    session: AsyncSession, limit: int = 10
) -> list[ProductWithStock]:
    subq = _stock_count_subquery()
    safe_limit = max(1, int(limit))
    stmt = (
        select(Product, func.coalesce(subq.c.avail, 0), Category.name, Category.emoji)
        .join(Category, Category.id == Product.category_id)
        .outerjoin(subq, Product.id == subq.c.product_id)
        .where(
            Product.is_active.is_(True),
            Category.is_active.is_(True),
            Product.original_price.is_not(None),
            Product.original_price > Product.price,
        )
        .order_by(
            desc(Product.original_price - Product.price),
            desc(Product.sold_count),
            asc(Product.id),
        )
        .limit(safe_limit)
    )
    rows = (await session.execute(stmt)).all()
    return [
        ProductWithStock(
            product=r[0],
            available_stock=int(r[1]),
            category_name=r[2],
            category_emoji=r[3],
        )
        for r in rows
    ]
