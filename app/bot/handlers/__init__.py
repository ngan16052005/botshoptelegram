from __future__ import annotations

from aiogram import Dispatcher

from app.bot.handlers import (
    admin,
    affiliate,
    cart,
    giftcode,
    inline,
    orders,
    profile,
    reviews,
    shop,
    start,
    tickets,
    wallet,
)


def register_all_routers(dp: Dispatcher) -> None:
    dp.include_router(admin.router)
    dp.include_router(start.router)
    dp.include_router(shop.router)
    dp.include_router(cart.router)
    dp.include_router(wallet.router)
    dp.include_router(orders.router)
    dp.include_router(reviews.router)
    dp.include_router(affiliate.router)
    dp.include_router(tickets.router)
    dp.include_router(inline.router)
    dp.include_router(profile.router)
    dp.include_router(giftcode.router)
