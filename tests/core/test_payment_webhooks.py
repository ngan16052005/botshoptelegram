from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.payment_service import (
    approve_deposit,
    build_vietqr_url,
    compute_payos_signature,
    create_deposit,
    get_personal_topup_code,
    parse_casso_payload,
    parse_payos_payload,
    parse_sepay_payload,
    process_incoming_bank_transfer,
    reject_deposit,
    verify_casso_token,
    verify_payos_signature,
    verify_sepay_auth,
)
from app.services.user_service import get_or_create_user


@pytest.mark.asyncio
async def test_deposit_manual_idempotency_and_vietqr(db_session: AsyncSession) -> None:
    user, _ = await get_or_create_user(db_session, tg_id=30001, username="depuser", full_name="Dep User")
    dep = await create_deposit(db_session, user_id=user.id, amount=100000)
    assert dep.deposit_code.startswith("NAP")

    qr = build_vietqr_url(
        bank_id="MB",
        account_no="0123456789",
        account_name="NGUYEN VAN A",
        amount=100000,
        memo=dep.deposit_code,
    )
    assert "img.vietqr.io/image/MB-0123456789-compact2.png" in qr
    assert dep.deposit_code in qr

    # First approve succeeds
    _, updated_user, changed1 = await approve_deposit(db_session, dep.id, approved_by=999001)
    assert changed1 is True
    assert updated_user.balance == 100000

    # Second approve on same deposit is a no-op (zero double credit!)
    _, updated_user2, changed2 = await approve_deposit(db_session, dep.id, approved_by=999001)
    assert changed2 is False
    assert updated_user2.balance == 100000

    # Reject a new pending deposit
    dep2 = await create_deposit(db_session, user_id=user.id, amount=50000)
    _, _, rej_ok = await reject_deposit(db_session, dep2.id, approved_by=999001, note="Fake bill")
    assert rej_ok is True


@pytest.mark.asyncio
async def test_webhook_invoice_and_personal_code_idempotency(db_session: AsyncSession) -> None:
    user, _ = await get_or_create_user(db_session, tg_id=30002, username="autobank", full_name="Auto Bank")
    dep = await create_deposit(db_session, user_id=user.id, amount=50000)

    # 1. Invoice match via SePay
    res1 = await process_incoming_bank_transfer(
        db_session,
        provider="sepay",
        provider_tx_id="FT2433999111",
        amount=50000,
        content=f"MBVCB.123456 {dep.deposit_code} CHUYEN TIEN",
    )
    assert res1.matched is True
    assert res1.credited_amount == 50000
    await db_session.refresh(user)
    assert user.balance == 50000

    # 2. Exact duplicate webhook retry is ignored
    res_dup = await process_incoming_bank_transfer(
        db_session,
        provider="sepay",
        provider_tx_id="FT2433999111",
        amount=50000,
        content=f"MBVCB.123456 {dep.deposit_code} CHUYEN TIEN",
    )
    assert res_dup.duplicate is True
    assert res_dup.matched is False
    await db_session.refresh(user)
    assert user.balance == 50000

    # 3. Direct personal static topup code match (NAPU<user.id>) via Casso
    pcode = get_personal_topup_code("NAP", user.id)
    res2 = await process_incoming_bank_transfer(
        db_session,
        provider="casso",
        provider_tx_id="CASSO998877",
        amount=75000,
        content=f"KHACH CK {pcode} NAP VI",
    )
    assert res2.matched is True
    assert res2.reason == "matched_personal_code"
    await db_session.refresh(user)
    assert user.balance == 125000


def test_webhook_signatures_and_parsers() -> None:
    # SePay
    assert verify_sepay_auth("Apikey sepay_test_key_999", "sepay_test_key_999") is True
    assert verify_sepay_auth("Apikey wrong", "sepay_test_key_999") is False
    sepay_txs = parse_sepay_payload(
        {"id": 12345, "transferType": "in", "transferAmount": 100000, "content": "NAP10001"}
    )
    assert len(sepay_txs) == 1 and sepay_txs[0]["amount"] == 100000
    assert parse_sepay_payload({"id": 12, "transferType": "out", "transferAmount": 50000}) == []

    # PayOS HMAC-SHA256
    payos_data = {
        "orderCode": 123456,
        "amount": 200000,
        "description": "NAP10002",
        "reference": "FT9999",
    }
    sig = compute_payos_signature(payos_data, "payos_checksum_secret_xyz")
    assert verify_payos_signature(payos_data, sig, "payos_checksum_secret_xyz") is True
    assert verify_payos_signature(payos_data, "bad_sig", "payos_checksum_secret_xyz") is False
    payos_txs = parse_payos_payload({"code": "00", "data": payos_data, "signature": sig})
    assert len(payos_txs) == 1 and payos_txs[0]["provider_tx_id"] == "FT9999"

    # Casso
    assert verify_casso_token("casso_secret_token_abc", "casso_secret_token_abc") is True
    casso_txs = parse_casso_payload(
        {
            "error": 0,
            "data": [
                {"id": 777, "amount": 30000, "description": "NAPU1"},
                {"id": 778, "amount": -10000, "description": "OUTGOING"},
            ],
        }
    )
    assert len(casso_txs) == 1 and casso_txs[0]["provider_tx_id"] == "777"
