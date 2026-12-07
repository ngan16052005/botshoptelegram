from __future__ import annotations

import hmac
import logging
from typing import Any

from aiogram.types import Update
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.notifications import notify_deposit_approved
from app.config import get_settings
from app.database import get_db_session
from app.services.payment_service import (
    parse_casso_payload,
    parse_payos_payload,
    parse_sepay_payload,
    process_incoming_bank_transfer,
    verify_casso_token,
    verify_payos_signature,
    verify_sepay_auth,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["webhooks"])


@router.get("/health")
async def health_check(session: AsyncSession = Depends(get_db_session)) -> dict[str, Any]:
    await session.execute(text("SELECT 1"))
    cfg = get_settings()
    return {
        "status": "ok",
        "bot_mode": cfg.bot_mode,
        "database": "sqlite" if cfg.is_sqlite else "postgresql",
    }


async def _handle_parsed_transfers(
    request: Request,
    session: AsyncSession,
    provider: str,
    transfers: list[dict[str, Any]],
) -> dict[str, Any]:
    bot = getattr(request.app.state, "bot", None)
    matched_count = 0
    duplicate_count = 0
    unmatched_count = 0
    notifications: list[dict[str, Any]] = []

    for tx in transfers:
        res = await process_incoming_bank_transfer(
            session,
            provider=provider,
            provider_tx_id=tx["provider_tx_id"],
            amount=tx["amount"],
            content=tx["content"],
        )
        if res.duplicate:
            duplicate_count += 1
        elif res.matched and res.deposit and res.user:
            matched_count += 1
            ulabel = (
                f"{res.user.full_name} (@{res.user.username})"
                if res.user.username
                else res.user.full_name
            )
            notifications.append(
                {
                    "user_tg_id": res.user.tg_id,
                    "user_label": ulabel,
                    "deposit_code": res.deposit.deposit_code,
                    "credited_amount": res.credited_amount,
                    "new_balance": res.user.balance,
                    "method": provider,
                    "user_lang": res.user.language,
                }
            )
        else:
            unmatched_count += 1

    await session.commit()

    for note in notifications:
        await notify_deposit_approved(bot, **note)

    return {
        "success": True,
        "provider": provider,
        "processed": len(transfers),
        "matched": matched_count,
        "duplicates": duplicate_count,
        "unmatched": unmatched_count,
    }


@router.post("/webhooks/sepay")
async def webhook_sepay(
    request: Request,
    authorization: str | None = Header(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    cfg = get_settings()
    if not verify_sepay_auth(authorization, cfg.sepay_api_key):
        raise HTTPException(status_code=401, detail="Invalid SePay API Key")

    payload = await request.json()
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    transfers = parse_sepay_payload(payload)
    return await _handle_parsed_transfers(request, session, "sepay", transfers)


@router.post("/webhooks/payos")
async def webhook_payos(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    cfg = get_settings()
    payload = await request.json()
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    data = payload.get("data")
    signature = payload.get("signature")
    if not isinstance(data, dict) or not verify_payos_signature(
        data, str(signature or ""), cfg.payos_checksum_key
    ):
        raise HTTPException(status_code=401, detail="Invalid PayOS webhook signature")

    transfers = parse_payos_payload(payload)
    return await _handle_parsed_transfers(request, session, "payos", transfers)


@router.post("/webhooks/casso")
async def webhook_casso(
    request: Request,
    secure_token: str | None = Header(default=None, alias="secure-token"),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    cfg = get_settings()
    if not verify_casso_token(secure_token, cfg.casso_secure_token):
        raise HTTPException(status_code=401, detail="Invalid Casso secure-token")

    payload = await request.json()
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    transfers = parse_casso_payload(payload)
    return await _handle_parsed_transfers(request, session, "casso", transfers)


@router.post("/webhooks/telegram")
async def webhook_telegram(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, Any]:
    cfg = get_settings()
    if not x_telegram_bot_api_secret_token or not hmac.compare_digest(
        x_telegram_bot_api_secret_token, cfg.telegram_webhook_secret
    ):
        raise HTTPException(status_code=403, detail="Invalid Telegram secret token")

    bot = getattr(request.app.state, "bot", None)
    dp = getattr(request.app.state, "dp", None)
    if bot is None or dp is None:
        raise HTTPException(status_code=503, detail="Bot runtime not initialized")

    body = await request.json()
    update = Update.model_validate(body, context={"bot": bot})
    await dp.feed_update(bot, update)
    return {"ok": True}
