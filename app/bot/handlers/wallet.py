from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards import (
    BTNS_WALLET,
    cancel_inline_kb,
    deposit_amount_kb,
    deposit_invoice_kb,
    wallet_menu_kb,
)
from app.bot.notifications import notify_deposit_receipt_submitted
from app.bot.states import WalletStates
from app.bot.utils import esc, fmt_dt, fmt_vnd, safe_edit_or_send, status_badge
from app.i18n import t
from app.models import Deposit, User
from app.services.payment_service import (
    attach_receipt_to_deposit,
    build_vietqr_url,
    create_deposit,
    get_personal_topup_code,
    list_user_deposits,
)
from app.services.user_service import get_wallet_history

router = Router(name="wallet")


def _wallet_overview_text(db_user: User, shop_settings: dict[str, str], lang: str) -> str:
    prefix = shop_settings.get("payment_prefix") or "NAP"
    personal_code = get_personal_topup_code(prefix, db_user.id)
    return t(
        "wallet_overview",
        lang,
        balance=fmt_vnd(db_user.balance, lang),
        deposited=fmt_vnd(db_user.total_deposited, lang),
        spent=fmt_vnd(db_user.total_spent, lang),
        commission=fmt_vnd(db_user.total_commission, lang),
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
            target, t("deposit_no_bank", lang), reply_markup=wallet_menu_kb(lang)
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
    kb = deposit_invoice_kb(dep.id, lang=lang)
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
        reply_markup=wallet_menu_kb(lang),
    )


@router.callback_query(F.data == "wallet:menu")
async def cb_wallet_menu(
    callback: CallbackQuery, state: FSMContext, db_user: User, shop_settings: dict[str, str], lang: str
) -> None:
    await state.clear()
    await callback.answer()
    await safe_edit_or_send(
        callback,
        _wallet_overview_text(db_user, shop_settings, lang),
        reply_markup=wallet_menu_kb(lang),
    )


@router.callback_query(F.data == "wallet:deposit")
async def cb_wallet_deposit(
    callback: CallbackQuery, shop_settings: dict[str, str], lang: str
) -> None:
    await callback.answer()
    min_dep = int(shop_settings.get("min_deposit_amount") or "10000")
    await safe_edit_or_send(
        callback,
        t("deposit_choose_amount", lang, min_dep=fmt_vnd(min_dep, lang)),
        reply_markup=deposit_amount_kb(lang),
    )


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
    session: AsyncSession,
    db_user: User,
    shop_settings: dict[str, str],
    lang: str,
) -> None:
    raw = callback.data.split(":")[1]  # type: ignore[union-attr]
    if not raw.isdigit():
        return
    await _send_deposit_invoice(callback, session, db_user, int(raw), shop_settings, lang)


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
    if not cleaned.isdigit():
        await message.answer(t("deposit_invalid_amount", lang))
        return
    await state.clear()
    await _send_deposit_invoice(message, session, db_user, int(cleaned), shop_settings, lang)


@router.callback_query(F.data.startswith("depreceipt:"))
async def cb_deposit_receipt(callback: CallbackQuery, state: FSMContext, lang: str) -> None:
    dep_id = int(callback.data.split(":")[1])  # type: ignore[union-attr]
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
    dep_id = int(callback.data.split(":")[1])  # type: ignore[union-attr]
    dep = await session.get(Deposit, dep_id)
    if dep is None or dep.user_id != db_user.id:
        await callback.answer("Transaction not found!" if lang == "en" else "Không tìm thấy giao dịch!", show_alert=True)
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
    else:
        await callback.answer(t("dep_status_pending", lang), show_alert=True)


@router.callback_query(F.data == "wallet:history")
async def cb_wallet_history(
    callback: CallbackQuery, session: AsyncSession, db_user: User, lang: str
) -> None:
    await callback.answer()
    txs = await get_wallet_history(session, db_user.id, limit=15)
    if not txs:
        await safe_edit_or_send(
            callback, t("wallet_history_empty", lang), reply_markup=wallet_menu_kb(lang)
        )
        return
    lines = [t("wallet_history_title", lang)]
    for tx in txs:
        sign = "+" if tx.amount > 0 else ""
        icon = "🟢" if tx.amount > 0 else "🔴"
        lines.append(
            f"{icon} <b>{sign}{fmt_vnd(tx.amount, lang)}</b> → {fmt_vnd(tx.balance_after, lang)}\n"
            f"   <i>{esc(tx.description)}</i> • {fmt_dt(tx.created_at)}"
        )
    await safe_edit_or_send(callback, "\n".join(lines), reply_markup=wallet_menu_kb(lang))


@router.callback_query(F.data == "wallet:deposits")
async def cb_wallet_deposits(
    callback: CallbackQuery, session: AsyncSession, db_user: User, lang: str
) -> None:
    await callback.answer()
    deps = await list_user_deposits(session, db_user.id, limit=12)
    if not deps:
        await safe_edit_or_send(
            callback, t("wallet_deposits_empty", lang), reply_markup=wallet_menu_kb(lang)
        )
        return
    lines = [t("wallet_deposits_title", lang)]
    for d in deps:
        amt = d.actual_amount or d.amount
        lines.append(
            f"• <code>{esc(d.deposit_code)}</code> — <b>{fmt_vnd(amt, lang)}</b> — {status_badge(d.status, lang)} ({fmt_dt(d.created_at)})"
        )
    await safe_edit_or_send(callback, "\n".join(lines), reply_markup=wallet_menu_kb(lang))
