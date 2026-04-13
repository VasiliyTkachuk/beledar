"""Business owner handlers package.

This package contains all handlers for business owners split into logical modules:
- creation.py: Business creation flow
- dashboard.py: Business dashboard and navigation  
- services.py: Service management
- products.py: Product/shop management
- notifications.py: Client notifications/announcements
- employees.py: Employee/worker management
- clients.py: Client management and viewing
- appointments.py: Appointment management
- settings.py: Business settings
- statistics.py: Statistics and analytics
- subscription.py: Subscription and billing
- helpers.py: Helper functions
- constants.py: Constants
"""
from aiogram import Router

from . import (
    creation,
    dashboard,
    services,
    products,
    notifications,
    employees,
    clients,
    appointments,
    orders,
    feedback,
    settings,
    statistics,
    subscription,
    ai_assistant,
)

# Main router for business owner handlers
router = Router()

# Include all sub-routers
router.include_router(creation.router)
router.include_router(dashboard.router)
router.include_router(services.router)
router.include_router(products.router)
router.include_router(notifications.router)
router.include_router(employees.router)
router.include_router(clients.router)
router.include_router(appointments.router)
router.include_router(orders.router)
router.include_router(feedback.router)
router.include_router(settings.router)
router.include_router(statistics.router)
router.include_router(subscription.router)
router.include_router(ai_assistant.router)

__all__ = ["router"]

