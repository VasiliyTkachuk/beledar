"""Handlers package."""
from aiogram import Dispatcher
from handlers import start, business_owner, client_appointments, client_feedback, client_shop, admin, feedback, my_businesses, data

def register_handlers(dp: Dispatcher):
    """Register all handlers."""
    # Register routers in priority order
    dp.include_router(admin.router)  # Admin first for priority
    dp.include_router(data.router)  # Data command handler
    dp.include_router(start.router)
    dp.include_router(my_businesses.router)  # My businesses list
    dp.include_router(business_owner.router)
    dp.include_router(client_appointments.router)
    dp.include_router(client_feedback.router)
    dp.include_router(client_shop.router)
    dp.include_router(feedback.router)
