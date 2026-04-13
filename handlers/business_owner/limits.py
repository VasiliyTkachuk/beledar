"""Subscription plan limits and validators."""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from database.models import (
    Business, Subscription, Service, Employee, Product, Notification,
    SubscriptionPlan
)


# Plan limits configuration
PLAN_LIMITS = {
    SubscriptionPlan.FREE: {
        'services': 3,
        'employees': 1,  # Owner only
        'products': 0,  # No shop
        'notifications': 0,  # No notifications
        'businesses': 1,
    },
    SubscriptionPlan.BASIC: {
        'services': 12,
        'employees': 6,
        'products': 0,  # No shop
        'notifications': 0,  # No notifications
        'businesses': 1,
    },
    SubscriptionPlan.PREMIUM: {
        'services': None,  # Unlimited
        'employees': None,  # Unlimited
        'products': None,  # Unlimited
        'notifications': None,  # Unlimited
        'businesses': 10,
    }
}


async def check_service_limit(session: AsyncSession, business_id: int) -> tuple[bool, str]:
    """
    Check if business can add more services.
    
    Returns:
        tuple: (can_add: bool, message: str)
    """
    # Get subscription
    result = await session.execute(
        select(Subscription).where(Subscription.business_id == business_id)
    )
    subscription = result.scalar_one_or_none()
    
    if not subscription:
        return False, "❌ Подписка не найдена"
    
    plan = subscription.plan
    limit = PLAN_LIMITS[plan]['services']
    
    # If unlimited
    if limit is None:
        return True, ""
    
    # Count current services
    result = await session.execute(
        select(func.count(Service.id)).where(
            Service.business_id == business_id,
            Service.is_active == True
        )
    )
    current_count = result.scalar() or 0
    
    if current_count >= limit:
        if plan == SubscriptionPlan.FREE:
            return False, (
                f"⚠️ <b>Лимит услуг достигнут</b>\n\n"
                f"На тарифе FREE можно создать до {limit} услуг.\n"
                f"У вас уже {current_count} услуг.\n\n"
                f"💡 Улучшите тариф до BASIC (599₽/мес) для 12 услуг\n"
                f"или до PREMIUM (999₽/мес) для неограниченного количества!"
            )
        elif plan == SubscriptionPlan.BASIC:
            return False, (
                f"⚠️ <b>Лимит услуг достигнут</b>\n\n"
                f"На тарифе BASIC можно создать до {limit} услуг.\n"
                f"У вас уже {current_count} услуг.\n\n"
                f"💎 Улучшите тариф до PREMIUM (999₽/мес) для неограниченного количества!"
            )
    
    return True, ""


async def check_employee_limit(session: AsyncSession, business_id: int) -> tuple[bool, str]:
    """
    Check if business can add more employees.
    
    Returns:
        tuple: (can_add: bool, message: str)
    """
    # Get subscription
    result = await session.execute(
        select(Subscription).where(Subscription.business_id == business_id)
    )
    subscription = result.scalar_one_or_none()
    
    if not subscription:
        return False, "❌ Подписка не найдена"
    
    plan = subscription.plan
    limit = PLAN_LIMITS[plan]['employees']
    
    # If unlimited
    if limit is None:
        return True, ""
    
    # Count current employees
    result = await session.execute(
        select(func.count(Employee.id)).where(
            Employee.business_id == business_id,
            Employee.is_active == True
        )
    )
    current_count = result.scalar() or 0
    
    if current_count >= limit:
        if plan == SubscriptionPlan.FREE:
            return False, (
                f"⚠️ <b>Лимит работников достигнут</b>\n\n"
                f"На тарифе FREE можно иметь только владельца (без дополнительных работников).\n\n"
                f"💡 Улучшите тариф до BASIC (599₽/мес) для 6 работников\n"
                f"или до PREMIUM (999₽/мес) для неограниченного количества!"
            )
        elif plan == SubscriptionPlan.BASIC:
            return False, (
                f"⚠️ <b>Лимит работников достигнут</b>\n\n"
                f"На тарифе BASIC можно добавить до {limit} работников.\n"
                f"У вас уже {current_count} работников.\n\n"
                f"💎 Улучшите тариф до PREMIUM (999₽/мес) для неограниченного количества!"
            )
    
    return True, ""


async def check_product_limit(session: AsyncSession, business_id: int) -> tuple[bool, str]:
    """
    Check if business can add products (shop).
    
    Returns:
        tuple: (can_add: bool, message: str)
    """
    # Get subscription
    result = await session.execute(
        select(Subscription).where(Subscription.business_id == business_id)
    )
    subscription = result.scalar_one_or_none()
    
    if not subscription:
        return False, "❌ Подписка не найдена"
    
    plan = subscription.plan
    limit = PLAN_LIMITS[plan]['products']
    
    # If unlimited
    if limit is None:
        return True, ""
    
    # If limit is 0, feature is disabled
    if limit == 0:
        return False, (
            "⚠️ <b>Интернет-магазин недоступен</b>\n\n"
            "Интернет-магазин доступен только на тарифе PREMIUM.\n\n"
            "💎 Улучшите тариф до PREMIUM (999₽/мес) для доступа к магазину!"
        )
    
    return True, ""


async def check_notification_limit(session: AsyncSession, business_id: int) -> tuple[bool, str]:
    """
    Check if business can send notifications.
    
    Returns:
        tuple: (can_send: bool, message: str)
    """
    # Get subscription
    result = await session.execute(
        select(Subscription).where(Subscription.business_id == business_id)
    )
    subscription = result.scalar_one_or_none()
    
    if not subscription:
        return False, "❌ Подписка не найдена"
    
    plan = subscription.plan
    limit = PLAN_LIMITS[plan]['notifications']
    
    # If unlimited
    if limit is None:
        return True, ""
    
    # If limit is 0, feature is disabled
    if limit == 0:
        return False, (
            "⚠️ <b>Уведомления недоступны</b>\n\n"
            "Отправка уведомлений клиентам доступна только на тарифе PREMIUM.\n\n"
            "💎 Улучшите тариф до PREMIUM (999₽/мес) для доступа к уведомлениям!"
        )
    
    return True, ""


async def get_plan_usage(session: AsyncSession, business_id: int) -> dict:
    """
    Get current usage statistics for the business plan.
    
    Returns:
        dict: Usage statistics
    """
    # Get subscription
    result = await session.execute(
        select(Subscription).where(Subscription.business_id == business_id)
    )
    subscription = result.scalar_one_or_none()
    
    if not subscription:
        return {}
    
    plan = subscription.plan
    limits = PLAN_LIMITS[plan]
    
    # Count services
    result = await session.execute(
        select(func.count(Service.id)).where(
            Service.business_id == business_id,
            Service.is_active == True
        )
    )
    services_count = result.scalar() or 0
    
    # Count employees
    result = await session.execute(
        select(func.count(Employee.id)).where(
            Employee.business_id == business_id,
            Employee.is_active == True
        )
    )
    employees_count = result.scalar() or 0
    
    # Count products
    result = await session.execute(
        select(func.count(Product.id)).where(
            Product.business_id == business_id,
            Product.is_active == True
        )
    )
    products_count = result.scalar() or 0
    
    return {
        'plan': plan,
        'services': {
            'current': services_count,
            'limit': limits['services'],
            'unlimited': limits['services'] is None
        },
        'employees': {
            'current': employees_count,
            'limit': limits['employees'],
            'unlimited': limits['employees'] is None
        },
        'products': {
            'current': products_count,
            'limit': limits['products'],
            'unlimited': limits['products'] is None
        }
    }

