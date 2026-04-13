"""FSM States for platform."""
from aiogram.fsm.state import State, StatesGroup


# Business Owner States
class BusinessCreationStates(StatesGroup):
    """States for creating a new business."""
    choosing_template = State()
    choosing_emoji = State()
    entering_name = State()
    entering_category = State()
    entering_description = State()
    uploading_images = State()
    entering_phone = State()
    entering_address = State()
    choosing_plan = State()
    confirming = State()


class BusinessManagementStates(StatesGroup):
    """States for managing business."""
    editing_info = State()
    editing_welcome = State()
    editing_hours = State()
    adding_photo = State()


class EmployeeManagementStates(StatesGroup):
    """States for managing employees."""
    entering_name = State()
    editing_name = State()
    editing_phone = State()
    editing_description = State()


class ServiceManagementStates(StatesGroup):
    """States for managing services."""
    adding_service = State()
    choosing_service_type = State()
    entering_name = State()
    entering_description = State()
    entering_duration = State()
    entering_delivery_days = State()
    choosing_time_format = State()  # For on-demand: days or hours:minutes
    entering_price = State()
    confirming = State()
    editing_service = State()
    editing_name = State()
    editing_description = State()
    editing_duration = State()
    editing_delivery_time = State()
    editing_price = State()


class ProductManagementStates(StatesGroup):
    """States for managing products."""
    # Adding product
    entering_name = State()
    entering_description = State()
    entering_price = State()
    entering_stock = State()
    entering_category = State()
    uploading_photo = State()
    entering_characteristics = State()
    entering_sku = State()
    confirming = State()
    
    # Editing product
    editing_name = State()
    editing_description = State()
    editing_price = State()
    editing_stock = State()
    editing_category = State()
    editing_photo = State()
    editing_characteristics = State()
    editing_sku = State()


class NotificationManagementStates(StatesGroup):
    """States for managing notifications/announcements."""
    # Creating notification
    entering_title = State()
    entering_message = State()
    uploading_photo = State()
    confirming = State()
    
    # Editing notification
    editing_title = State()
    editing_message = State()
    editing_photo = State()


# Client States (same as before but with business context)
class ClientAppointmentStates(StatesGroup):
    """States for client appointment booking."""
    choosing_service = State()
    choosing_employee = State()
    choosing_date = State()
    choosing_time = State()
    entering_notes = State()
    confirming = State()


class ClientShopStates(StatesGroup):
    """States for client shopping."""
    browsing_categories = State()
    viewing_product = State()
    in_cart = State()
    entering_address = State()
    confirming_order = State()


class ClientFeedbackStates(StatesGroup):
    """States for client feedback."""
    choosing_rating = State()
    entering_message = State()
    confirming = State()


# Admin States
class AdminStates(StatesGroup):
    """States for admin panel."""
    searching = State()
    changing_subscription = State()
    creating_broadcast = State()
    entering_broadcast_text = State()
    confirming_broadcast = State()


# Feedback States
class FeedbackStates(StatesGroup):
    """States for submitting feedback."""
    entering_message = State()
    choosing_rating = State()
    confirming = State()


# AI Assistant States
class AIAssistantStates(StatesGroup):
    """States for AI assistant interaction."""
    waiting_for_question = State()
