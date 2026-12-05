from __future__ import annotations

import secrets

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Order, Ticket, TicketMessage, utcnow


def _gen_ticket_code() -> str:
    return f"TK{utcnow().strftime('%y%m%d')}{secrets.token_hex(2).upper()}"


async def create_ticket(
    session: AsyncSession,
    *,
    user_id: int,
    subject: str,
    message: str,
    order_id: int | None = None,
) -> Ticket:
    clean_subj = subject.strip()[:160] or "Hỗ trợ / Bảo hành"
    clean_msg = message.strip()
    if not clean_msg:
        raise ValueError("Nội dung yêu cầu hỗ trợ không được để trống")

    if order_id is not None:
        order = await session.get(Order, order_id)
        if order is None or order.user_id != user_id:
            order_id = None

    now = utcnow()
    ticket = Ticket(
        ticket_code=_gen_ticket_code(),
        user_id=user_id,
        order_id=order_id,
        subject=clean_subj,
        status="open",
        created_at=now,
        updated_at=now,
    )
    session.add(ticket)
    await session.flush()

    session.add(
        TicketMessage(
            ticket_id=ticket.id,
            sender_role="user",
            sender_id=user_id,
            message=clean_msg,
            created_at=now,
        )
    )
    await session.flush()
    return await get_ticket_by_id(session, ticket.id)  # type: ignore[return-value]


async def add_ticket_message(
    session: AsyncSession,
    *,
    ticket_id: int,
    sender_role: str,
    message: str,
    sender_id: int | None = None,
) -> Ticket:
    ticket = await get_ticket_by_id(session, ticket_id)
    if ticket is None:
        raise ValueError("Không tìm thấy ticket")
    clean_msg = message.strip()
    if not clean_msg:
        raise ValueError("Tin nhắn không được để trống")

    now = utcnow()
    session.add(
        TicketMessage(
            ticket_id=ticket.id,
            sender_role=sender_role,
            sender_id=sender_id,
            message=clean_msg,
            created_at=now,
        )
    )
    ticket.status = "answered" if sender_role == "admin" else "open"
    ticket.updated_at = now
    await session.flush()
    return await get_ticket_by_id(session, ticket.id)  # type: ignore[return-value]


async def close_ticket(session: AsyncSession, ticket_id: int) -> Ticket:
    ticket = await get_ticket_by_id(session, ticket_id)
    if ticket is None:
        raise ValueError("Không tìm thấy ticket")
    ticket.status = "closed"
    ticket.updated_at = utcnow()
    await session.flush()
    return ticket


async def get_ticket_by_id(session: AsyncSession, ticket_id: int) -> Ticket | None:
    stmt = (
        select(Ticket)
        .options(selectinload(Ticket.messages), selectinload(Ticket.user))
        .where(Ticket.id == ticket_id)
        .execution_options(populate_existing=True)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def list_user_tickets(
    session: AsyncSession, user_id: int, limit: int = 15
) -> list[Ticket]:
    stmt = (
        select(Ticket)
        .options(selectinload(Ticket.messages))
        .where(Ticket.user_id == user_id)
        .order_by(desc(Ticket.updated_at))
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().all())


async def list_tickets(
    session: AsyncSession, status: str | None = None, limit: int = 50
) -> list[Ticket]:
    stmt = select(Ticket).options(selectinload(Ticket.messages), selectinload(Ticket.user))
    if status:
        stmt = stmt.where(Ticket.status == status)
    rows = (
        await session.execute(stmt.order_by(desc(Ticket.updated_at)).limit(limit))
    ).scalars().all()
    return list(rows)
