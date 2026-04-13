"""FSM States for bot dialogues."""
from aiogram.fsm.state import State, StatesGroup


class AppointmentStates(StatesGroup):
    """States for appointment booking flow."""
    choosing_service = State()
    choosing_date = State()
    choosing_time = State()
    entering_notes = State()
    confirming = State()


class ShopStates(StatesGroup):
    """States for shopping flow."""
    browsing_categories = State()
    viewing_product = State()
    in_cart = State()
    entering_address = State()
    confirming_order = State()


class CRMStates(StatesGroup):
    """States for CRM lead collection."""
    entering_name = State()
    entering_phone = State()
    entering_email = State()
    entering_message = State()
    confirming_lead = State()


class AdminStates(StatesGroup):
    """States for admin operations."""
    broadcast_message = State()
    adding_service = State()
    adding_product = State()
