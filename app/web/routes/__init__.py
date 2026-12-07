from __future__ import annotations

from app.web.routes.admin import router as admin_router
from app.web.routes.miniapp import router as miniapp_router
from app.web.routes.webhook import router as webhook_router

__all__ = [
    "admin_router",
    "miniapp_router",
    "webhook_router",
]
