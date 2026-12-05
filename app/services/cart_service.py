from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CartItem, Product, utcnow
from app.services.catalog_service import get_product_with_stock


@dataclass
class CartLine:
    cart_item_id: int
    product: Product
    quantity: int
    available_stock: int
    line_total: int


@dataclass
class CartSummary:
    lines: list[CartLine]
    subtotal: int
    total_qty: int
    needs_customer_note: bool
    input_prompts: list[str]


async def add_to_cart(
    session: AsyncSession,
    user_id: int,
    product_id: int,
    quantity: int = 1,
) -> CartItem:
    pws = await get_product_with_stock(session, product_id)
    if pws is None or not pws.product.is_active:
        raise ValueError("Sản phẩm không tồn tại hoặc đã ngừng bán")
    if quantity <= 0:
        raise ValueError("Số lượng phải lớn hơn 0")

    existing = (
        await session.execute(
            select(CartItem).where(
                CartItem.user_id == user_id,
                CartItem.product_id == product_id,
            )
        )
    ).scalar_one_or_none()

    new_qty = (existing.quantity if existing else 0) + quantity
    if new_qty > pws.product.max_qty:
        new_qty = pws.product.max_qty
    if pws.is_digital and new_qty > pws.available_stock:
        if pws.available_stock <= 0:
            raise ValueError("Sản phẩm hiện đã hết hàng trong kho")
        new_qty = pws.available_stock

    if existing:
        existing.quantity = new_qty
        existing.updated_at = utcnow()
        await session.flush()
        return existing

    item = CartItem(
        user_id=user_id,
        product_id=product_id,
        quantity=new_qty,
        updated_at=utcnow(),
    )
    session.add(item)
    await session.flush()
    return item


async def update_cart_quantity(
    session: AsyncSession,
    user_id: int,
    product_id: int,
    delta: int,
) -> CartItem | None:
    existing = (
        await session.execute(
            select(CartItem).where(
                CartItem.user_id == user_id,
                CartItem.product_id == product_id,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        return None
    new_qty = existing.quantity + delta
    if new_qty <= 0:
        await session.delete(existing)
        await session.flush()
        return None

    pws = await get_product_with_stock(session, product_id)
    if pws is None or not pws.product.is_active:
        await session.delete(existing)
        await session.flush()
        return None

    if new_qty > pws.product.max_qty:
        new_qty = pws.product.max_qty
    if pws.is_digital and new_qty > pws.available_stock:
        raise ValueError(f"Kho chỉ còn {pws.available_stock} sản phẩm")

    existing.quantity = new_qty
    existing.updated_at = utcnow()
    await session.flush()
    return existing


async def remove_from_cart(session: AsyncSession, user_id: int, product_id: int) -> None:
    await session.execute(
        delete(CartItem).where(
            CartItem.user_id == user_id,
            CartItem.product_id == product_id,
        )
    )
    await session.flush()


async def clear_cart(session: AsyncSession, user_id: int) -> None:
    await session.execute(delete(CartItem).where(CartItem.user_id == user_id))
    await session.flush()


async def get_cart_summary(session: AsyncSession, user_id: int) -> CartSummary:
    items = (
        await session.execute(
            select(CartItem).where(CartItem.user_id == user_id).order_by(CartItem.id)
        )
    ).scalars().all()

    lines: list[CartLine] = []
    subtotal = 0
    total_qty = 0
    needs_note = False
    prompts: list[str] = []

    for ci in items:
        pws = await get_product_with_stock(session, ci.product_id)
        if pws is None or not pws.product.is_active:
            continue
        line_total = int(pws.product.price) * int(ci.quantity)
        subtotal += line_total
        total_qty += int(ci.quantity)
        if not pws.is_digital:
            needs_note = True
            prompt_text = pws.product.input_prompt or f"Thông tin xử lý cho {pws.product.name}"
            prompts.append(f"• <b>{pws.product.name}</b>: {prompt_text}")
        lines.append(
            CartLine(
                cart_item_id=ci.id,
                product=pws.product,
                quantity=int(ci.quantity),
                available_stock=pws.available_stock,
                line_total=line_total,
            )
        )

    return CartSummary(
        lines=lines,
        subtotal=subtotal,
        total_qty=total_qty,
        needs_customer_note=needs_note,
        input_prompts=prompts,
    )
