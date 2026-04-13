"""Subscription and billing handlers."""
from datetime import datetime, timedelta

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import (
    Subscription, SubscriptionPlan, SubscriptionStatus
)
from .helpers import get_current_business, get_create_business_keyboard
from .constants import PLAN_EMOJI

router = Router()


@router.message(F.text == "💳 Подписка")
async def show_subscription_menu(message: Message, session: AsyncSession, state: FSMContext):
    """Show subscription info."""
    await state.clear()  # Clear any active FSM state
    
    # Get owner and business
    owner, business = await get_current_business(session, message.from_user.id, state)
    
    if not owner:
        await message.answer(
            "❌ <b>Вы не зарегистрированы</b>\n\n"
            "Для начала работы отправьте команду /start для регистрации.",
            reply_markup=get_create_business_keyboard()
        )
        return
    
    if not business:
        await message.answer(
            "❌ <b>У вас еще нет бизнеса</b>\n\n"
            "Создайте свой первый бизнес, чтобы начать принимать записи клиентов!",
            reply_markup=get_create_business_keyboard()
        )
        return
    
    # Get subscription
    result = await session.execute(
        select(Subscription).where(Subscription.business_id == business.id)
    )
    subscription = result.scalar_one_or_none()
    
    if not subscription:
        await message.answer("❌ Подписка не найдена")
        return
    
    status_emoji = {
        SubscriptionStatus.TRIAL: "🎁",
        SubscriptionStatus.ACTIVE: "✅",
        SubscriptionStatus.EXPIRED: "⛔️",
        SubscriptionStatus.CANCELLED: "❌",
    }
    
    text = (
        f"💳 <b>Подписка: {business.name}</b>\n\n"
        f"<b>Тариф:</b> {subscription.plan.value}\n"
        f"<b>Статус:</b> {status_emoji.get(subscription.status, '•')} {subscription.status.value}\n"
        f"<b>Стоимость:</b> {subscription.amount}₽/мес\n"
    )
    
    if subscription.trial_end:
        text += f"<b>Пробный период до:</b> {subscription.trial_end.strftime('%d.%m.%Y')}\n"
    
    if subscription.current_period_end:
        text += f"<b>Оплачен до:</b> {subscription.current_period_end.strftime('%d.%m.%Y')}\n"
    
    text += "\n<b>Доступные тарифы:</b>\n\n"
    text += (
        "🆓 <b>FREE</b>\n"
        "• 3 услуги\n"
        "• 20 записей/месяц\n\n"
        "⭐️ <b>BASIC (599₽/мес)</b>\n"
        "• До 12 услуг\n"
        "• До 6 работников\n"
        "• Неограниченные записи\n"
        "• Аналитика\n\n"
        "💎 <b>PREMIUM (999₽/мес)</b>\n"
        "• Неограниченно услуг и работников\n"
        "• Интернет-магазин\n"
        "• Уведомления клиентам\n"
        "• CRM + AI\n"
        "• До 10 бизнесов\n"
    )
    
    keyboard = []
    
    if subscription.plan != SubscriptionPlan.PREMIUM:
        keyboard.append([InlineKeyboardButton(text="⬆️ Улучшить тариф", callback_data="upgrade_subscription")])
    
    if subscription.plan != SubscriptionPlan.FREE:
        keyboard.append([InlineKeyboardButton(text="💳 Оплатить", callback_data="pay_subscription")])
    
    await message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))


@router.callback_query(F.data == "upgrade_subscription")
async def upgrade_subscription_menu(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show upgrade subscription menu."""
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    result = await session.execute(
        select(Subscription).where(Subscription.business_id == business.id)
    )
    subscription = result.scalar_one()
    
    text = (
        "⬆️ <b>Улучшить тариф</b>\n\n"
        f"<b>Текущий тариф:</b> {subscription.plan.value}\n\n"
        "Выберите новый тариф:"
    )
    
    keyboard = []
    
    if subscription.plan == SubscriptionPlan.FREE:
        keyboard.append([InlineKeyboardButton(text="⭐️ BASIC - 599₽/мес", callback_data="upgrade_to_BASIC")])
        keyboard.append([InlineKeyboardButton(text="💎 PREMIUM - 999₽/мес", callback_data="upgrade_to_PREMIUM")])
    elif subscription.plan == SubscriptionPlan.BASIC:
        keyboard.append([InlineKeyboardButton(text="💎 PREMIUM - 999₽/мес", callback_data="upgrade_to_PREMIUM")])
    
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="show_subscription")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()


@router.callback_query(F.data.startswith("upgrade_to_"))
async def upgrade_subscription(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Upgrade subscription (demo - no real payment)."""
    new_plan_name = callback.data.replace("upgrade_to_", "")
    
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    result = await session.execute(
        select(Subscription).where(Subscription.business_id == business.id)
    )
    subscription = result.scalar_one()
    
    # Update subscription (in real app - process payment first)
    subscription.plan = SubscriptionPlan[new_plan_name]
    subscription.amount = 599.0 if new_plan_name == "BASIC" else 999.0
    subscription.status = SubscriptionStatus.ACTIVE
    subscription.current_period_end = datetime.utcnow() + timedelta(days=30)
    
    await session.commit()
    
    await callback.message.edit_text(
        f"✅ <b>Тариф успешно обновлен!</b>\n\n"
        f"Новый тариф: {new_plan_name}\n"
        f"Стоимость: {subscription.amount}₽/мес\n\n"
        "⚠️ Примечание: В демо-версии платеж не требуется."
    )
    await callback.answer("✅ Тариф обновлен!")

