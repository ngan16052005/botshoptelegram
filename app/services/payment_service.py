from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from sqlalchemy import desc, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Deposit, User, utcnow
from app.services.settings_service import get_all_settings, get_setting
from app.services.user_service import adjust_wallet_balance


@dataclass
class WebhookMatchResult:
    matched: bool
    duplicate: bool = False
    deposit: Deposit | None = None
    user: User | None = None
    credited_amount: int = 0
    reason: str = ""


def build_vietqr_url(
    *,
    bank_id: str,
    account_no: str,
    account_name: str,
    amount: int,
    memo: str,
    template: str = "compact2",
) -> str:
    clean_bank = quote(bank_id.strip().upper())
    clean_acc = quote(account_no.strip())
    clean_memo = quote(memo.strip())
    clean_name = quote(account_name.strip())
    url = f"https://img.vietqr.io/image/{clean_bank}-{clean_acc}-{template}.png?addInfo={clean_memo}"
    if amount > 0:
        url += f"&amount={int(amount)}"
    if clean_name:
        url += f"&accountName={clean_name}"
    return url


def get_personal_topup_code(prefix: str, user_id: int) -> str:
    return f"{prefix.strip().upper()}U{user_id}"


async def create_deposit(
    session: AsyncSession,
    *,
    user_id: int,
    amount: int,
    method: str = "vietqr",
) -> Deposit:
    min_dep = int(await get_setting(session, "min_deposit_amount", "10000") or "10000")
    if amount < min_dep:
        raise ValueError(f"Số tiền nạp tối thiểu là {min_dep:,}đ")

    prefix = (await get_setting(session, "payment_prefix", "NAP") or "NAP").strip().upper()
    now = utcnow()
    # Temporary unique placeholder before we get autoincrement id
    temp_code = f"TMP{user_id}{int(now.timestamp() * 1000)}"
    dep = Deposit(
        deposit_code=temp_code,
        user_id=user_id,
        amount=int(amount),
        method=method,
        status="pending",
        created_at=now,
    )
    session.add(dep)
    await session.flush()

    dep.deposit_code = f"{prefix}{10000 + dep.id}"
    await session.flush()
    return dep


async def attach_receipt_to_deposit(
    session: AsyncSession, deposit_id: int, receipt_file_id: str, note: str | None = None
) -> Deposit:
    dep = await session.get(Deposit, deposit_id)
    if dep is None:
        raise ValueError("Không tìm thấy yêu cầu nạp tiền")
    dep.receipt_file_id = receipt_file_id
    if note:
        dep.note = note.strip()[:500]
    await session.flush()
    return dep


async def approve_deposit(
    session: AsyncSession,
    deposit_id: int,
    *,
    actual_amount: int | None = None,
    approved_by: int | None = None,
    provider_tx_id: str | None = None,
    method: str | None = None,
    note: str | None = None,
) -> tuple[Deposit, User, bool]:
    """Idempotently approves a pending deposit and credits the user's wallet."""
    dep = (
        await session.execute(
            select(Deposit).options(selectinload(Deposit.user)).where(Deposit.id == deposit_id)
        )
    ).scalar_one_or_none()
    if dep is None:
        raise ValueError("Không tìm thấy giao dịch nạp tiền")

    credit_amt = int(actual_amount if actual_amount is not None else dep.amount)
    if credit_amt <= 0:
        raise ValueError("Số tiền cộng ví phải lớn hơn 0")

    now = utcnow()
    values: dict[str, Any] = {
        "status": "approved",
        "actual_amount": credit_amt,
        "approved_by": approved_by,
        "processed_at": now,
    }
    if provider_tx_id:
        values["provider_tx_id"] = provider_tx_id
    if method:
        values["method"] = method
    if note:
        values["note"] = note[:500]

    res = await session.execute(
        update(Deposit)
        .where(Deposit.id == deposit_id, Deposit.status == "pending")
        .values(**values)
    )
    if res.rowcount != 1:
        await session.refresh(dep)
        return dep, dep.user, False

    user, _ = await adjust_wallet_balance(
        session,
        user_id=dep.user_id,
        delta=credit_amt,
        tx_type="deposit",
        description=f"Nạp tiền thành công ({method or dep.method}) - {dep.deposit_code}",
        reference_code=dep.deposit_code,
        allow_negative=True,
        track_deposit=True,
    )
    await session.refresh(dep)
    return dep, user, True


async def reject_deposit(
    session: AsyncSession,
    deposit_id: int,
    *,
    approved_by: int | None = None,
    note: str = "Từ chối bởi Admin",
) -> tuple[Deposit, User, bool]:
    dep = (
        await session.execute(
            select(Deposit).options(selectinload(Deposit.user)).where(Deposit.id == deposit_id)
        )
    ).scalar_one_or_none()
    if dep is None:
        raise ValueError("Không tìm thấy giao dịch nạp tiền")

    res = await session.execute(
        update(Deposit)
        .where(Deposit.id == deposit_id, Deposit.status == "pending")
        .values(
            status="rejected",
            approved_by=approved_by,
            note=note[:500],
            processed_at=utcnow(),
        )
    )
    if res.rowcount != 1:
        await session.refresh(dep)
        return dep, dep.user, False
    await session.refresh(dep)
    return dep, dep.user, True


async def process_incoming_bank_transfer(
    session: AsyncSession,
    *,
    provider: str,
    provider_tx_id: str,
    amount: int,
    content: str,
) -> WebhookMatchResult:
    """
    Processes an incoming bank transfer from SePay / PayOS / Casso idempotently.
    Supports:
      1. Invoice memo code: <PREFIX><digits> (e.g., NAP10001)
      2. Personal permanent code: <PREFIX>U<user_id> (e.g., NAPU12)
    """
    if amount <= 0:
        return WebhookMatchResult(matched=False, reason="non_positive_amount")

    tx_key = f"{provider}:{provider_tx_id}".strip()
    existing_tx = (
        await session.execute(select(Deposit.id).where(Deposit.provider_tx_id == tx_key))
    ).scalar_one_or_none()
    if existing_tx is not None:
        return WebhookMatchResult(matched=False, duplicate=True, reason="duplicate_tx")

    settings_map = await get_all_settings(session)
    prefix = (settings_map.get("payment_prefix") or "NAP").strip().upper()
    upper_content = (content or "").upper()

    # 1. Match invoice deposit code first (e.g. NAP10001)
    invoice_matches = re.findall(rf"{re.escape(prefix)}(\d+)", upper_content)
    for digits in invoice_matches:
        code = f"{prefix}{digits}"
        dep = (
            await session.execute(
                select(Deposit).where(func.upper(Deposit.deposit_code) == code)
            )
        ).scalar_one_or_none()
        if dep is not None and dep.status == "pending":
            dep_obj, user_obj, changed = await approve_deposit(
                session,
                dep.id,
                actual_amount=int(amount),
                approved_by=0,
                provider_tx_id=tx_key,
                method=provider,
                note=f"Tự động qua {provider.upper()} | ND: {content[:200]}",
            )
            if changed:
                return WebhookMatchResult(
                    matched=True,
                    deposit=dep_obj,
                    user=user_obj,
                    credited_amount=int(amount),
                    reason="matched_invoice",
                )

    # 2. Match personal permanent topup code (e.g. NAPU5)
    user_matches = re.findall(rf"{re.escape(prefix)}U(\d+)", upper_content)
    for uid_str in user_matches:
        uid = int(uid_str)
        user = await session.get(User, uid)
        if user is not None:
            now = utcnow()
            dep = Deposit(
                deposit_code=f"{prefix}A{provider[:2].upper()}{int(now.timestamp())}{uid}",
                user_id=user.id,
                amount=int(amount),
                actual_amount=int(amount),
                method=provider,
                status="approved",
                provider_tx_id=tx_key,
                note=f"Nạp trực tiếp bằng mã cá nhân {prefix}U{uid} | ND: {content[:200]}",
                approved_by=0,
                created_at=now,
                processed_at=now,
            )
            session.add(dep)
            await session.flush()
            user, _ = await adjust_wallet_balance(
                session,
                user_id=user.id,
                delta=int(amount),
                tx_type="deposit",
                description=f"Nạp tự động ({provider.upper()}) - {dep.deposit_code}",
                reference_code=dep.deposit_code,
                allow_negative=True,
                track_deposit=True,
            )
            return WebhookMatchResult(
                matched=True,
                deposit=dep,
                user=user,
                credited_amount=int(amount),
                reason="matched_personal_code",
            )

    return WebhookMatchResult(matched=False, reason="no_matching_code")


async def list_deposits(
    session: AsyncSession,
    *,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Deposit], int]:
    stmt = select(Deposit).options(selectinload(Deposit.user))
    count_stmt = select(func.count(Deposit.id))
    if status:
        stmt = stmt.where(Deposit.status == status)
        count_stmt = count_stmt.where(Deposit.status == status)
    total = int((await session.execute(count_stmt)).scalar() or 0)
    rows = (
        await session.execute(stmt.order_by(desc(Deposit.id)).limit(limit).offset(offset))
    ).scalars().all()
    return list(rows), total


async def list_user_deposits(
    session: AsyncSession, user_id: int, limit: int = 15
) -> list[Deposit]:
    rows = (
        await session.execute(
            select(Deposit)
            .where(Deposit.user_id == user_id)
            .order_by(desc(Deposit.id))
            .limit(limit)
        )
    ).scalars().all()
    return list(rows)


# --- Webhook Signature Verification & Payload Parsers ---

def verify_sepay_auth(authorization_header: str | None, expected_api_key: str) -> bool:
    if not expected_api_key:
        return False
    if not authorization_header:
        return False
    parts = authorization_header.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() not in ("apikey", "bearer"):
        return False
    return hmac.compare_digest(parts[1].strip(), expected_api_key.strip())


def parse_sepay_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    transfer_type = str(payload.get("transferType", "")).lower()
    if transfer_type and transfer_type != "in":
        return []
    amount = int(payload.get("transferAmount") or 0)
    tx_id = str(payload.get("id") or payload.get("referenceCode") or "").strip()
    content = str(payload.get("content") or payload.get("description") or "").strip()
    if amount <= 0 or not tx_id:
        return []
    return [{"provider_tx_id": tx_id, "amount": amount, "content": content}]


def compute_payos_signature(data: dict[str, Any], checksum_key: str) -> str:
    """Official PayOS webhook HMAC-SHA256 signature over sorted data fields."""
    parts: list[str] = []
    for key in sorted(data.keys()):
        val = data[key]
        if val is None or val == "null" or val == "undefined":
            val_str = ""
        elif isinstance(val, bool):
            val_str = "true" if val else "false"
        else:
            val_str = str(val)
        parts.append(f"{key}={val_str}")
    raw = "&".join(parts)
    return hmac.new(
        checksum_key.encode("utf-8"),
        raw.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_payos_signature(data: dict[str, Any], signature: str | None, checksum_key: str) -> bool:
    if not checksum_key or not signature:
        return False
    expected = compute_payos_signature(data, checksum_key)
    return hmac.compare_digest(expected.lower(), signature.strip().lower())


def parse_payos_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if str(payload.get("code", "")) != "00":
        return []
    data = payload.get("data")
    if not isinstance(data, dict):
        return []
    amount = int(data.get("amount") or 0)
    tx_id = str(data.get("reference") or data.get("orderCode") or "").strip()
    content = str(data.get("description") or "").strip()
    if amount <= 0 or not tx_id:
        return []
    return [{"provider_tx_id": tx_id, "amount": amount, "content": content}]


def verify_casso_token(header_token: str | None, expected_token: str) -> bool:
    if not expected_token or not header_token:
        return False
    return hmac.compare_digest(header_token.strip(), expected_token.strip())


def parse_casso_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    data = payload.get("data")
    if not isinstance(data, list):
        return []
    results: list[dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        amount = int(item.get("amount") or 0)
        tx_id = str(item.get("id") or item.get("tid") or "").strip()
        content = str(item.get("description") or "").strip()
        if amount > 0 and tx_id:
            results.append({"provider_tx_id": tx_id, "amount": amount, "content": content})
    return results
