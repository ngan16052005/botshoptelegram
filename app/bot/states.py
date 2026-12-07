from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class ShopStates(StatesGroup):
    searching = State()
    quick_buy_custom_qty = State()
    quick_buy_coupon = State()
    quick_buy_note = State()


class CartStates(StatesGroup):
    entering_coupon = State()
    entering_note = State()


class WalletStates(StatesGroup):
    entering_custom_amount = State()
    uploading_receipt = State()


class AffiliateStates(StatesGroup):
    entering_redeem_points = State()


class TicketStates(StatesGroup):
    entering_subject = State()
    entering_message = State()
    replying_ticket = State()


class AdminStates(StatesGroup):
    add_category = State()
    edit_category = State()
    add_product_name = State()
    add_product_type = State()
    add_product_price = State()
    add_product_desc = State()
    add_product_prompt = State()
    edit_product_name = State()
    edit_product_price = State()
    edit_product_desc = State()
    edit_product_image = State()
    edit_product_warranty = State()
    edit_product_prompt = State()
    import_stock = State()
    search_order = State()
    fulfill_order = State()
    refund_order = State()
    find_user = State()
    adjust_user_balance = State()
    adjust_user_points = State()
    approve_deposit_custom_amount = State()
    reject_deposit_reason = State()
    add_coupon = State()
    broadcast_message = State()
    edit_setting_value = State()
    reply_ticket = State()
