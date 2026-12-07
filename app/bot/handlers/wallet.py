from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import desc, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.i18n_buyer import tb
from app.bot.keyboards import BTNS_WALLET, cancel_inline_kb, deposit_amount_kb
from app.bot.keyboards_buyer import (
    buyer_deposit_cancelled_kb,
    buyer_deposit_invoice_kb,
    buyer_personal_qr_kb,
    buyer_wallet_menu_kb,
    buyer_wallet_paginated_kb,
)
from app.bot.notifications import notify_deposit_receipt_submitted
from app.bot.states import WalletStates
from app.bot.utils import esc, fmt_dt, fmt_vnd, safe_edit_or_send, status_badge
from app.i18n import t
from app.models import Deposit, User, WalletTransaction, utcnow
from app.services.payment_service import (
    attach_receipt_to_deposit,
    build_vietqr_url,
    create_deposit,
    get_personal_topup_code,
)
from app.services.settings_service import get_setting

router = Router(name="wallet")

WALLET_HISTORY_PAGE_SIZE = 10
WALLET_DEPOSITS_PAGE_SIZE = 10


def _parse_int(raw: str) -> int | None:
    try:
        return int(raw.strip())
    except (AttributeError, ValueError):
        return None


def _parse_positive_int(raw: str) -> int | None:
    val = _parse_int(raw)
    if val is None or val <= 0:
        return None
    return val


async def _resolve_min_deposit(
    session: AsyncSession, shop_settings: dict[str, str] | None
) -> int:
    raw = (shop_settings or {}).get("min_deposit_amount")
    if not raw:
        raw = await get_setting(session, "min_deposit_amount", "10000")
    try:
        val = int(str(raw or "10000").strip())
        return val if val > 0 else 10000
    except (TypeError, ValueError):
        return 10000


def _wallet_overview_text(db_user: User, shop_settings: dict[str, str], lang: str) -> str:
    prefix = (shop_settings.get("payment_prefix") or "").strip() or "NAP"
    personal_code = get_personal_topup_code(prefix, db_user.id)
    return t(
        "wallet_overview",
        lang,
        balance=fmt_vnd(db_user.balance, lang),
        points=f"{db_user.points:,}",
        deposited=fmt_vnd(db_user.total_deposited, lang),
        spent=fmt_vnd(db_user.total_spent, lang),
        personal_code=esc(personal_code),
    )


async def _send_deposit_invoice(
    target: Message | CallbackQuery,
    session: AsyncSession,
    db_user: User,
    amount: int,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    bank_id = shop_settings.get("bank_id") or "MB"
    acc_no = shop_settings.get("bank_account_no") or ""
    acc_name = shop_settings.get("bank_account_name") or ""

    if not acc_no:
        if isinstance(target, CallbackQuery):
            await target.answer(t("deposit_no_bank", lang), show_alert=True)
            return
        await safe_edit_or_send(
            target, t("deposit_no_bank", lang), reply_markup=buyer_wallet_menu_kb(lang)
        )
        return

    try:
        dep = await create_deposit(session, user_id=db_user.id, amount=amount, method="vietqr")
    except ValueError as exc:
        if isinstance(target, CallbackQuery):
            await target.answer(str(exc), show_alert=True)
        else:
            await target.answer(f"❌ {esc(str(exc))}")
        return

    if isinstance(target, CallbackQuery):
        await target.answer(t("deposit_creating_qr", lang))

    qr_url = build_vietqr_url(
        bank_id=bank_id,
        account_no=acc_no,
        account_name=acc_name,
        amount=dep.amount,
        memo=dep.deposit_code,
    )
    caption = t(
        "deposit_invoice",
        lang,
        bank_id=esc(bank_id),
        acc_no=esc(acc_no),
        acc_name=esc(acc_name),
        amount=fmt_vnd(dep.amount, lang),
        code=esc(dep.deposit_code),
    )
    kb = buyer_deposit_invoice_kb(dep.id, lang=lang)
    msg_obj = target.message if isinstance(target, CallbackQuery) else target
    if msg_obj:
        try:
            await msg_obj.answer_photo(photo=qr_url, caption=caption, reply_markup=kb)
            return
        except Exception:
            await msg_obj.answer(caption, reply_markup=kb)


@router.message(F.text.in_(BTNS_WALLET))
async def msg_wallet(
    message: Message, state: FSMContext, db_user: User, shop_settings: dict[str, str], lang: str
) -> None:
    await state.clear()
    await message.answer(
        _wallet_overview_text(db_user, shop_settings, lang),
        reply_markup=buyer_wallet_menu_kb(lang),
    )


@router.callback_query(F.data == "wallet:menu")
async def cb_wallet_menu(
    callback: CallbackQuery,
    state: FSMContext,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    await state.clear()
    await callback.answer()
    await safe_edit_or_send(
        callback,
        _wallet_overview_text(db_user, shop_settings, lang),
        reply_markup=buyer_wallet_menu_kb(lang),
    )


@router.callback_query(F.data == "wallet:deposit")
async def cb_wallet_deposit(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    await state.clear()
    await callback.answer()
    min_dep = await _resolve_min_deposit(session, shop_settings)
    await safe_edit_or_send(
        callback,
        t("deposit_choose_amount", lang, min_dep=fmt_vnd(min_dep, lang)),
        reply_markup=deposit_amount_kb(lang),
    )


@router.callback_query(F.data == "wallet:personal_qr")
async def cb_wallet_personal_qr(
    callback: CallbackQuery,
    state: FSMContext,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    await state.clear()
    bank_id = shop_settings.get("bank_id") or "MB"
    acc_no = shop_settings.get("bank_account_no") or ""
    acc_name = shop_settings.get("bank_account_name") or ""
    if not acc_no:
        await callback.answer(t("deposit_no_bank", lang), show_alert=True)
        return

    prefix = (shop_settings.get("payment_prefix") or "").strip() or "NAP"
    personal_code = get_personal_topup_code(prefix, db_user.id)
    qr_url = build_vietqr_url(
        bank_id=bank_id,
        account_no=acc_no,
        account_name=acc_name,
        amount=0,
        memo=personal_code,
    )
    await callback.answer(t("deposit_creating_qr", lang))
    caption = tb(
        "wallet_personal_qr_caption",
        lang,
        bank_id=esc(bank_id),
        acc_no=esc(acc_no),
        acc_name=esc(acc_name),
        code=esc(personal_code),
    )
    kb = buyer_personal_qr_kb(lang=lang)
    if callback.message:
        try:
            await callback.message.answer_photo(photo=qr_url, caption=caption, reply_markup=kb)
            return
        except Exception:
            await callback.message.answer(caption, reply_markup=kb)


@router.callback_query(F.data == "depamt:custom")
async def cb_deposit_custom(callback: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.set_state(WalletStates.entering_custom_amount)
    await callback.answer()
    await safe_edit_or_send(
        callback,
        t("deposit_custom_prompt", lang),
        reply_markup=cancel_inline_kb("wallet:menu", lang=lang),
    )


@router.callback_query(F.data.startswith("depamt:"))
async def cb_deposit_preset(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    parts = (callback.data or "").split(":")
    amount = _parse_positive_int(parts[1]) if len(parts) == 2 else None
    if amount is None:
        await callback.answer(tb("invalid_action", lang), show_alert=True)
        return
    await state.set_state(None)
    await _send_deposit_invoice(callback, session, db_user, amount, shop_settings, lang)


@router.callback_query(F.data.startswith("depexact:"))
async def cb_deposit_exact(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    parts = (callback.data or "").split(":")
    raw_amount = _parse_positive_int(parts[1]) if len(parts) == 2 else None
    if raw_amount is None:
        await callback.answer(tb("invalid_action", lang), show_alert=True)
        return

    await state.set_state(None)
    min_dep = await _resolve_min_deposit(session, shop_settings)
    effective_amount = max(raw_amount, min_dep)
    await _send_deposit_invoice(callback, session, db_user, effective_amount, shop_settings, lang)


@router.message(WalletStates.entering_custom_amount)
async def msg_deposit_custom_amount(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    cleaned = (message.text or "").replace(".", "").replace(",", "").replace("đ", "").strip()
    if not cleaned.isdigit() or int(cleaned) <= 0:
        await message.answer(t("deposit_invalid_amount", lang))
        return
    await state.clear()
    await _send_deposit_invoice(message, session, db_user, int(cleaned), shop_settings, lang)


@router.callback_query(F.data.startswith("depreceipt:"))
async def cb_deposit_receipt(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    parts = (callback.data or "").split(":")
    dep_id = _parse_positive_int(parts[1]) if len(parts) == 2 else None
    if dep_id is None:
        await callback.answer(tb("invalid_action", lang), show_alert=True)
        return

    dep = await session.get(Deposit, dep_id)
    if dep is None or dep.user_id != db_user.id:
        await callback.answer(tb("dep_not_found", lang), show_alert=True)
        return
    if dep.status != "pending":
        await callback.answer(tb("dep_not_pending_receipt", lang), show_alert=True)
        return

    await state.set_state(WalletStates.uploading_receipt)
    await state.update_data(receipt_deposit_id=dep_id)
    await callback.answer()
    if callback.message:
        await callback.message.answer(
            t("receipt_prompt", lang),
            reply_markup=cancel_inline_kb("wallet:menu", lang=lang),
        )


@router.message(WalletStates.uploading_receipt)
async def msg_deposit_receipt(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    data = await state.get_data()
    dep_id = int(data.get("receipt_deposit_id", 0))
    if not message.photo:
        await message.answer(t("receipt_need_photo", lang))
        return

    dep_check = await session.get(Deposit, dep_id)
    if dep_check is None or dep_check.user_id != db_user.id:
        await state.clear()
        await message.answer(f"❌ {esc(tb('dep_not_found', lang))}")
        return
    if dep_check.status != "pending":
        await state.clear()
        await message.answer(f"❌ {esc(tb('dep_not_pending_receipt', lang))}")
        return

    file_id = message.photo[-1].file_id
    note = (message.caption or "").strip() or None
    try:
        dep = await attach_receipt_to_deposit(session, dep_id, file_id, note)
    except ValueError as exc:
        await state.clear()
        await message.answer(f"❌ {esc(str(exc))}")
        return

    await state.clear()
    user_label = (
        f"{db_user.full_name} (@{db_user.username})"
        if db_user.username
        else f"{db_user.full_name} (TG:{db_user.tg_id})"
    )
    await notify_deposit_receipt_submitted(message.bot, dep, user_label)
    await message.answer(t("receipt_sent", lang, code=esc(dep.deposit_code)))


@router.callback_query(F.data.startswith("depcheck:"))
async def cb_deposit_check(
    callback: CallbackQuery, session: AsyncSession, db_user: User, lang: str
) -> None:
    parts = (callback.data or "").split(":")
    dep_id = _parse_positive_int(parts[1]) if len(parts) == 2 else None
    if dep_id is None:
        await callback.answer(tb("invalid_action", lang), show_alert=True)
        return

    dep = await session.get(Deposit, dep_id)
    if dep is None or dep.user_id != db_user.id:
        await callback.answer(tb("dep_not_found", lang), show_alert=True)
        return

    if dep.status == "approved":
        await callback.answer(
            t(
                "dep_status_approved",
                lang,
                amt=fmt_vnd(dep.actual_amount or dep.amount, lang),
                bal=fmt_vnd(db_user.balance, lang),
            ),
            show_alert=True,
        )
    elif dep.status == "rejected":
        await callback.answer(t("dep_status_rejected", lang, note=dep.note or ""), show_alert=True)
    elif dep.status == "cancelled":
        await callback.answer(tb("dep_status_cancelled", lang), show_alert=True)
    else:
        await callback.answer(t("dep_status_pending", lang), show_alert=True)


@router.callback_query(F.data.startswith("depcancel:"))
async def cb_deposit_cancel(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    parts = (callback.data or "").split(":")
    dep_id = _parse_positive_int(parts[1]) if len(parts) == 2 else None
    if dep_id is None:
        await callback.answer(tb("invalid_action", lang), show_alert=True)
        return

    dep = await session.get(Deposit, dep_id)
    if dep is None or dep.user_id != db_user.id:
        await callback.answer(tb("dep_not_found", lang), show_alert=True)
        return

    if dep.status != "pending":
        await callback.answer(tb("dep_cancel_not_pending", lang), show_alert=True)
        return

    res = await session.execute(
        update(Deposit)
        .where(
            Deposit.id == dep_id,
            Deposit.user_id == db_user.id,
            Deposit.status == "pending",
        )
        .values(status="cancelled", processed_at=utcnow())
    )
    if res.rowcount != 1:
        await callback.answer(tb("dep_cancel_not_pending", lang), show_alert=True)
        return

    await session.flush()
    await session.refresh(dep)
    await state.clear()
    await callback.answer(tb("dep_cancelled_alert", lang))

    cancelled_text = tb(
        "dep_cancelled_card",
        lang,
        code=esc(dep.deposit_code),
        amount=fmt_vnd(dep.amount, lang),
    )
    kb = buyer_deposit_cancelled_kb(lang=lang)
    msg = callback.message
    if msg is not None and isinstance(msg, Message) and msg.photo:
        try:
            await msg.edit_caption(caption=cancelled_text, reply_markup=kb)
            return
        except Exception:
            pass
    await safe_edit_or_send(callback, cancelled_text, reply_markup=kb)


@router.callback_query((F.data == "wallet:history") | F.data.startswith("wallet:history:"))
async def cb_wallet_history(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    data = callback.data or "wallet:history"
    page = 0
    if data != "wallet:history":
        parts = data.split(":")
        parsed = _parse_int(parts[2]) if len(parts) == 3 else None
        if parsed is None:
            await callback.answer(tb("invalid_action", lang), show_alert=True)
            return
        page = parsed

    await state.clear()
    await callback.answer()

    total = int(
        (
            await session.execute(
                select(func.count(WalletTransaction.id)).where(
                    WalletTransaction.user_id == db_user.id
                )
            )
        ).scalar()
        or 0
    )
    if total == 0:
        await safe_edit_or_send(
            callback, t("wallet_history_empty", lang), reply_markup=buyer_wallet_menu_kb(lang)
        )
        return

    total_pages = max(1, (total + WALLET_HISTORY_PAGE_SIZE - 1) // WALLET_HISTORY_PAGE_SIZE)
    clamped_page = max(0, min(page, total_pages - 1))
    offset = clamped_page * WALLET_HISTORY_PAGE_SIZE

    txs = list(
        (
            await session.execute(
                select(WalletTransaction)
                .where(WalletTransaction.user_id == db_user.id)
                .order_by(desc(WalletTransaction.id))
                .limit(WALLET_HISTORY_PAGE_SIZE)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )

    lines = [
        tb(
            "wallet_history_paginated_title",
            lang,
            total=total,
            page=clamped_page + 1,
            total_pages=total_pages,
        )
    ]
    for tx in txs:
        sign = "+" if tx.amount > 0 else ""
        icon = "🟢" if tx.amount > 0 else "🔴"
        lines.append(
            f"{icon} <b>{sign}{fmt_vnd(tx.amount, lang)}</b> → {fmt_vnd(tx.balance_after, lang)}\n"
            f"   <i>{esc(tx.description)}</i> • {fmt_dt(tx.created_at)}"
        )

    await safe_edit_or_send(
        callback,
        "\n".join(lines),
        reply_markup=buyer_wallet_paginated_kb(
            prefix="wallet:history",
            page=clamped_page,
            total_pages=total_pages,
            lang=lang,
        ),
    )


@router.callback_query((F.data == "wallet:deposits") | F.data.startswith("wallet:deposits:"))
async def cb_wallet_deposits(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    data = callback.data or "wallet:deposits"
    page = 0
    if data != "wallet:deposits":
        parts = data.split(":")
        parsed = _parse_int(parts[2]) if len(parts) == 3 else None
        if parsed is None:
            await callback.answer(tb("invalid_action", lang), show_alert=True)
            return
        page = parsed

    await state.clear()
    await callback.answer()

    total = int(
        (
            await session.execute(
                select(func.count(Deposit.id)).where(Deposit.user_id == db_user.id)
            )
        ).scalar()
        or 0
    )
    if total == 0:
        await safe_edit_or_send(
            callback, t("wallet_deposits_empty", lang), reply_markup=buyer_wallet_menu_kb(lang)
        )
        return

    total_pages = max(1, (total + WALLET_DEPOSITS_PAGE_SIZE - 1) // WALLET_DEPOSITS_PAGE_SIZE)
    clamped_page = max(0, min(page, total_pages - 1))
    offset = clamped_page * WALLET_DEPOSITS_PAGE_SIZE

    deps = list(
        (
            await session.execute(
                select(Deposit)
                .where(Deposit.user_id == db_user.id)
                .order_by(desc(Deposit.id))
                .limit(WALLET_DEPOSITS_PAGE_SIZE)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )

    lines = [
        tb(
            "wallet_deposits_paginated_title",
            lang,
            total=total,
            page=clamped_page + 1,
            total_pages=total_pages,
        )
    ]
    for d in deps:
        amt = d.actual_amount or d.amount
        lines.append(
            f"• <code>{esc(d.deposit_code)}</code> — <b>{fmt_vnd(amt, lang)}</b> — "
            f"{status_badge(d.status, lang)} ({fmt_dt(d.created_at)})"
        )

    await safe_edit_or_send(
        callback,
        "\n".join(lines),
        reply_markup=buyer_wallet_paginated_kb(
            prefix="wallet:deposits",
            page=clamped_page,
            total_pages=total_pages,
            lang=lang,
        ),
    )
