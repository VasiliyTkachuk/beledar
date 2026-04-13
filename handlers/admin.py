"""Admin panel handlers."""
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from datetime import datetime, timedelta

from database.models import (
    BusinessOwner, Business, Subscription, Service, Appointment, EndUser,
    BusinessStatus, SubscriptionPlan, SubscriptionStatus, AppointmentStatus
)
from states import AdminStates
from config import settings

router = Router()


def is_admin(user_id: int) -> bool:
    """Check if user is admin."""
    return user_id in settings.admin_ids_list


@router.message(Command("admin"))
async def admin_panel(message: Message, session: AsyncSession):
    """Show admin panel (only for admins)."""
    if not is_admin(message.from_user.id):
        await message.answer("❌ У вас нет доступа к админ-панели")
        return
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Статистика платформы", callback_data="admin_stats")],
        [InlineKeyboardButton(text="🔍 Поиск", callback_data="admin_search")],
        [InlineKeyboardButton(text="👥 Пользователи", callback_data="admin_users")],
        [InlineKeyboardButton(text="🏢 Бизнесы", callback_data="admin_businesses")],
        [InlineKeyboardButton(text="💰 Подписки", callback_data="admin_subscriptions")],
        [InlineKeyboardButton(text="💬 Отзывы", callback_data="admin_feedbacks")],
        [InlineKeyboardButton(text="📤 Рассылка", callback_data="admin_broadcast")],
    ])
    
    await message.answer(
        "👑 <b>Админ-панель Bot Beledar</b>\n\n"
        "Выберите раздел:",
        reply_markup=keyboard
    )


@router.callback_query(F.data == "admin_stats")
async def admin_statistics(callback: CallbackQuery, session: AsyncSession):
    """Show platform statistics."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    total_users = await session.scalar(select(func.count(BusinessOwner.id)))
    active_users = await session.scalar(
        select(func.count(BusinessOwner.id.distinct()))
        .join(Business)
        .where(Business.is_active == True)
    )
    total_businesses = await session.scalar(
        select(func.count(Business.id))
        .where(Business.is_active == True)
    )
    active_biz = await session.scalar(
        select(func.count(Business.id))
        .where(and_(Business.is_active == True, Business.status == BusinessStatus.ACTIVE))
    )
    free_subs = await session.scalar(
        select(func.count(Subscription.id))
        .where(Subscription.plan == SubscriptionPlan.FREE)
    )
    basic_subs = await session.scalar(
        select(func.count(Subscription.id))
        .where(Subscription.plan == SubscriptionPlan.BASIC)
    )
    premium_subs = await session.scalar(
        select(func.count(Subscription.id))
        .where(Subscription.plan == SubscriptionPlan.PREMIUM)
    )
    total_appointments = await session.scalar(select(func.count(Appointment.id)))
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    appointments_today = await session.scalar(
        select(func.count(Appointment.id))
        .where(Appointment.created_at >= today)
    )
    week_ago = datetime.utcnow() - timedelta(days=7)
    new_users = await session.scalar(
        select(func.count(BusinessOwner.id))
        .where(BusinessOwner.created_at >= week_ago)
    )
    total_revenue = await session.scalar(
        select(func.sum(Subscription.amount))
        .where(Subscription.status == SubscriptionStatus.ACTIVE)
    ) or 0
    
    text = (
        "📊 <b>Статистика платформы</b>\n\n"
        f"👥 <b>Пользователи:</b>\n"
        f"• Всего: {total_users}\n"
        f"• Активных: {active_users}\n"
        f"• Новых за неделю: {new_users}\n\n"
        f"🏢 <b>Бизнесы:</b>\n"
        f"• Всего: {total_businesses}\n"
        f"• Активных: {active_biz}\n\n"
        f"💳 <b>Подписки:</b>\n"
        f"• FREE: {free_subs}\n"
        f"• BASIC: {basic_subs}\n"
        f"• PREMIUM: {premium_subs}\n\n"
        f"📅 <b>Записи:</b>\n"
        f"• Всего: {total_appointments}\n"
        f"• Сегодня: {appointments_today}\n\n"
        f"💰 <b>Доход:</b> {total_revenue:,.0f}₽/мес"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="admin_stats")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="admin_back")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "admin_users")
async def admin_users_list(callback: CallbackQuery, session: AsyncSession):
    """Show users list."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    result = await session.execute(
        select(BusinessOwner)
        .order_by(BusinessOwner.created_at.desc())
        .limit(10)
    )
    users = result.scalars().all()
    
    text = "👥 <b>Последние пользователи</b>\n\n"
    
    keyboard = []
    for user in users:
        user_name = user.first_name or "Без имени"
        if user.username:
            user_name += f" (@{user.username})"
        
        biz_count = await session.scalar(
            select(func.count(Business.id))
            .where(and_(Business.owner_id == user.id, Business.is_active == True))
        )
        
        status_icon = "✅" if user.is_active else "🚫"
        
        keyboard.append([
            InlineKeyboardButton(
                text=f"{status_icon} {user_name[:30]}",
                callback_data=f"admin_user_{user.id}"
            )
        ])
    
    if not users:
        text += "Пользователей пока нет\n"
    
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="admin_back")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()


@router.callback_query(F.data.startswith("admin_user_"))
async def admin_user_info(callback: CallbackQuery, session: AsyncSession):
    """Show user details."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    user_id = int(callback.data.replace("admin_user_", ""))
    user = await session.get(BusinessOwner, user_id)
    
    if not user:
        await callback.answer("❌ Пользователь не найден", show_alert=True)
        return
    
    result = await session.execute(
        select(Business)
        .where(and_(Business.owner_id == user.id, Business.is_active == True))
    )
    businesses = result.scalars().all()
    
    text = (
        f"👤 <b>Пользователь #{user.id}</b>\n\n"
        f"🆔 Telegram ID: <code>{user.telegram_id}</code>\n"
        f"👤 Имя: {user.first_name} {user.last_name or ''}\n"
    )
    
    if user.username:
        text += f"📱 Username: @{user.username}\n"
    if user.phone:
        text += f"📞 Телефон: {user.phone}\n"
    if user.email:
        text += f"📧 Email: {user.email}\n"
    
    text += (
        f"\n📅 Регистрация: {user.created_at.strftime('%d.%m.%Y %H:%M')}\n"
        f"{'✅' if user.is_active else '🚫'} Статус: {'Активен' if user.is_active else 'Заблокирован'}\n\n"
        f"🏢 <b>Бизнесы ({len(businesses)}):</b>\n"
    )
    
    for biz in businesses:
        sub = await session.scalar(
            select(Subscription).where(Subscription.business_id == biz.id)
        )
        plan_name = sub.plan.value.upper() if sub else "нет"
        text += f"• {biz.name} ({plan_name})\n"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="🚫 Заблокировать" if user.is_active else "✅ Разблокировать",
            callback_data=f"admin_toggle_user_{user.id}"
        )],
        [InlineKeyboardButton(text="💳 Изменить подписку", callback_data=f"admin_change_sub_{user.id}")],
        [InlineKeyboardButton(text="🔙 К списку", callback_data="admin_users")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("admin_toggle_user_"))
async def admin_toggle_user(callback: CallbackQuery, session: AsyncSession):
    """Toggle user active status."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    user_id = int(callback.data.replace("admin_toggle_user_", ""))
    user = await session.get(BusinessOwner, user_id)
    
    if not user:
        await callback.answer("❌ Пользователь не найден", show_alert=True)
        return
    
    user.is_active = not user.is_active
    await session.commit()
    
    status = "активирован" if user.is_active else "заблокирован"
    await callback.answer(f"✅ Пользователь {status}")
    
    await admin_user_info(callback, session)


@router.callback_query(F.data == "admin_businesses")
async def admin_businesses_list(callback: CallbackQuery, session: AsyncSession):
    """Show businesses list."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    result = await session.execute(
        select(Business, BusinessOwner)
        .join(BusinessOwner)
        .where(Business.is_active == True)
        .order_by(Business.created_at.desc())
        .limit(10)
    )
    businesses = result.all()
    
    text = "🏢 <b>Последние бизнесы</b>\n\n"
    
    keyboard = []
    for biz, owner in businesses:
        sub = await session.scalar(
            select(Subscription).where(Subscription.business_id == biz.id)
        )
        plan = sub.plan.value.upper() if sub else "нет"
        
        keyboard.append([
            InlineKeyboardButton(
                text=f"{biz.name[:25]} ({plan})",
                callback_data=f"admin_business_{biz.id}"
            )
        ])
    
    if not businesses:
        text += "Бизнесов пока нет\n"
    
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="admin_back")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()


@router.callback_query(F.data.startswith("admin_business_"))
async def admin_business_info(callback: CallbackQuery, session: AsyncSession):
    """Show business details."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    biz_id = int(callback.data.replace("admin_business_", ""))
    biz = await session.get(Business, biz_id)
    
    if not biz:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    owner = await session.get(BusinessOwner, biz.owner_id)
    sub = await session.scalar(select(Subscription).where(Subscription.business_id == biz.id))
    
    services_count = await session.scalar(
        select(func.count(Service.id)).where(and_(Service.business_id == biz.id, Service.is_active == True))
    )
    clients_count = await session.scalar(
        select(func.count(EndUser.id)).where(EndUser.business_id == biz.id)
    )
    appointments_count = await session.scalar(
        select(func.count(Appointment.id)).where(Appointment.business_id == biz.id)
    )
    
    text = (
        f"🏢 <b>{biz.name}</b>\n\n"
        f"🆔 ID: {biz.id}\n"
        f"🔗 Slug: <code>{biz.slug}</code>\n"
        f"👤 Владелец: {owner.first_name} (ID: {owner.telegram_id})\n\n"
    )
    
    if biz.description:
        text += f"📝 Описание: {biz.description[:100]}\n"
    if biz.phone:
        text += f"📞 Телефон: {biz.phone}\n"
    
    text += (
        f"\n💳 Тариф: {sub.plan.value.upper() if sub else 'нет'}\n"
        f"📊 Статус: {biz.status.value}\n"
        f"{'✅' if biz.is_active else '❌'} {'Активен' if biz.is_active else 'Удален'}\n\n"
        f"📈 <b>Статистика:</b>\n"
        f"• Услуг: {services_count}\n"
        f"• Клиентов: {clients_count}\n"
        f"• Записей: {appointments_count}\n\n"
        f"📅 Создан: {biz.created_at.strftime('%d.%m.%Y %H:%M')}\n"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 К списку", callback_data="admin_businesses")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "admin_subscriptions")
async def admin_subscriptions_list(callback: CallbackQuery, session: AsyncSession):
    """Show subscriptions management."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    text = (
        "💰 <b>Управление подписками</b>\n\n"
        "Выберите действие:"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Статистика подписок", callback_data="admin_subs_stats")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="admin_back")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "admin_subs_stats")
async def admin_subscriptions_stats(callback: CallbackQuery, session: AsyncSession):
    """Show subscriptions statistics."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    free_count = await session.scalar(
        select(func.count(Subscription.id)).where(Subscription.plan == SubscriptionPlan.FREE)
    )
    basic_count = await session.scalar(
        select(func.count(Subscription.id)).where(Subscription.plan == SubscriptionPlan.BASIC)
    )
    premium_count = await session.scalar(
        select(func.count(Subscription.id)).where(Subscription.plan == SubscriptionPlan.PREMIUM)
    )
    
    trial_count = await session.scalar(
        select(func.count(Subscription.id)).where(Subscription.status == SubscriptionStatus.TRIAL)
    )
    active_count = await session.scalar(
        select(func.count(Subscription.id)).where(Subscription.status == SubscriptionStatus.ACTIVE)
    )
    
    basic_revenue = basic_count * 999
    premium_revenue = premium_count * 1999
    total_revenue = basic_revenue + premium_revenue
    
    text = (
        "💰 <b>Статистика подписок</b>\n\n"
        f"📊 <b>По тарифам:</b>\n"
        f"• FREE: {free_count}\n"
        f"• BASIC: {basic_count} ({basic_revenue:,}₽/мес)\n"
        f"• PREMIUM: {premium_count} ({premium_revenue:,}₽/мес)\n\n"
        f"📈 <b>По статусу:</b>\n"
        f"• Пробный период: {trial_count}\n"
        f"• Активные: {active_count}\n\n"
        f"💰 <b>Общий доход:</b> {total_revenue:,}₽/мес"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="admin_subs_stats")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="admin_subscriptions")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "admin_broadcast")
async def admin_broadcast_menu(callback: CallbackQuery, session: AsyncSession):
    """Show broadcast menu."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    total_users = await session.scalar(select(func.count(BusinessOwner.id)))
    
    text = (
        "📤 <b>Рассылка сообщений</b>\n\n"
        f"👥 Всего пользователей: {total_users}\n\n"
        "⚠️ <b>Функция в разработке</b>\n\n"
        "Скоро будет доступно:\n"
        "• Массовая рассылка всем\n"
        "• Рассылка по тарифам\n"
        "• Рассылка активным пользователям\n"
        "• Шаблоны сообщений"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="admin_back")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


# ============= SEARCH =============

@router.callback_query(F.data == "admin_search")
async def admin_search_menu(callback: CallbackQuery, state: FSMContext):
    """Show search menu."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    await state.set_state(AdminStates.searching)
    
    text = (
        "🔍 <b>Поиск</b>\n\n"
        "Введите запрос для поиска:\n\n"
        "• Telegram ID пользователя\n"
        "• Имя пользователя\n"
        "• Username (@username)\n"
        "• Название бизнеса\n"
        "• Slug бизнеса\n\n"
        "Отправьте /cancel для отмены"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="admin_back")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.message(AdminStates.searching)
async def admin_process_search(message: Message, state: FSMContext, session: AsyncSession):
    """Process search query."""
    if not is_admin(message.from_user.id):
        await message.answer("❌ У вас нет доступа")
        return
    
    if message.text == "/cancel":
        await state.clear()
        await message.answer("🔙 Поиск отменен")
        return
    
    query = message.text.strip()
    
    # Search users
    user_stmt = select(BusinessOwner).where(
        or_(
            BusinessOwner.telegram_id == int(query) if query.isdigit() else False,
            BusinessOwner.first_name.ilike(f"%{query}%"),
            BusinessOwner.last_name.ilike(f"%{query}%"),
            BusinessOwner.username.ilike(f"%{query.replace('@', '')}%"),
        )
    ).limit(5)
    
    result = await session.execute(user_stmt)
    users = result.scalars().all()
    
    # Search businesses
    biz_stmt = select(Business).where(
        or_(
            Business.name.ilike(f"%{query}%"),
            Business.slug.ilike(f"%{query}%"),
        )
    ).limit(5)
    
    result = await session.execute(biz_stmt)
    businesses = result.scalars().all()
    
    if not users and not businesses:
        await message.answer(
                "❌ Ничего не найдено по запросу:\n"
                f"<code>{query}</code>\n\n"
                "Попробуйте другой запрос или /cancel"
            )
        return
    
    text = f"🔍 <b>Результаты поиска:</b> <code>{query}</code>\n\n"
    keyboard = []
    
    if users:
        text += f"👥 <b>Пользователи ({len(users)}):</b>\n"
        for user in users:
            name = user.first_name or "Без имени"
            if user.username:
                name += f" (@{user.username})"
            text += f"• {name}\n"
            keyboard.append([
                InlineKeyboardButton(
                    text=f"👤 {name[:30]}",
                    callback_data=f"admin_user_{user.id}"
                )
            ])
        text += "\n"
    
    if businesses:
        text += f"🏢 <b>Бизнесы ({len(businesses)}):</b>\n"
        for biz in businesses:
            text += f"• {biz.name}\n"
            keyboard.append([
                InlineKeyboardButton(
                    text=f"🏢 {biz.name[:30]}",
                    callback_data=f"admin_business_{biz.id}"
                )
            ])
    
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="admin_back")])
    
    await state.clear()
    await message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))


# ============= SUBSCRIPTION MANAGEMENT =============

@router.callback_query(F.data.startswith("admin_change_sub_"))
async def admin_change_subscription(callback: CallbackQuery, session: AsyncSession):
    """Show subscription change menu."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    user_id = int(callback.data.replace("admin_change_sub_", ""))
    user = await session.get(BusinessOwner, user_id)
    
    if not user:
        await callback.answer("❌ Пользователь не найден", show_alert=True)
        return
    
    # Get user's businesses
    result = await session.execute(
        select(Business)
        .where(and_(Business.owner_id == user.id, Business.is_active == True))
    )
    businesses = result.scalars().all()
    
    if not businesses:
        await callback.answer("❌ У пользователя нет бизнесов", show_alert=True)
        return
    
    text = (
        f"💳 <b>Изменить подписку</b>\n\n"
        f"Пользователь: {user.first_name}\n\n"
        f"Выберите бизнес:\n"
    )
    
    keyboard = []
    for biz in businesses:
        sub = await session.scalar(
            select(Subscription).where(Subscription.business_id == biz.id)
        )
        plan = sub.plan.value.upper() if sub else "нет"
        keyboard.append([
            InlineKeyboardButton(
                text=f"{biz.name} ({plan})",
                callback_data=f"admin_select_biz_sub_{biz.id}"
            )
        ])
    
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data=f"admin_user_{user.id}")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()


@router.callback_query(F.data.startswith("admin_select_biz_sub_"))
async def admin_select_plan_for_business(callback: CallbackQuery, session: AsyncSession):
    """Select new plan for business."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    biz_id = int(callback.data.replace("admin_select_biz_sub_", ""))
    biz = await session.get(Business, biz_id)
    
    if not biz:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    sub = await session.scalar(select(Subscription).where(Subscription.business_id == biz.id))
    current_plan = sub.plan.value.upper() if sub else "нет"
    
    text = (
        f"💳 <b>Изменить подписку</b>\n\n"
        f"Бизнес: {biz.name}\n"
        f"Текущий тариф: {current_plan}\n\n"
        f"Выберите новый тариф:"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🆓 FREE", callback_data=f"admin_set_plan_{biz.id}_FREE")],
        [InlineKeyboardButton(text="⭐ BASIC (999₽)", callback_data=f"admin_set_plan_{biz.id}_BASIC")],
        [InlineKeyboardButton(text="💎 PREMIUM (1999₽)", callback_data=f"admin_set_plan_{biz.id}_PREMIUM")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data=f"admin_change_sub_{biz.owner_id}")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("admin_set_plan_"))
async def admin_set_plan(callback: CallbackQuery, session: AsyncSession):
    """Set new plan for business."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    parts = callback.data.replace("admin_set_plan_", "").split("_")
    biz_id = int(parts[0])
    new_plan = parts[1]
    
    biz = await session.get(Business, biz_id)
    if not biz:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Update subscription
    sub = await session.scalar(select(Subscription).where(Subscription.business_id == biz.id))
    if sub:
        sub.plan = SubscriptionPlan[new_plan]
        sub.amount = 0.0 if new_plan == "FREE" else (999.0 if new_plan == "BASIC" else 1999.0)
        await session.commit()
    
    await callback.answer(f"✅ Тариф изменен на {new_plan}")
    await admin_business_info(callback, session)


# ============= BROADCAST =============

@router.callback_query(F.data == "admin_broadcast")
async def admin_broadcast_menu(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show broadcast menu."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    total_users = await session.scalar(select(func.count(BusinessOwner.id)))
    
    text = (
        "📤 <b>Рассылка сообщений</b>\n\n"
        f"👥 Всего пользователей: {total_users}\n\n"
        "Выберите тип рассылки:"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📢 Всем пользователям", callback_data="admin_broadcast_all")],
        [InlineKeyboardButton(text="⭐ Только BASIC", callback_data="admin_broadcast_basic")],
        [InlineKeyboardButton(text="💎 Только PREMIUM", callback_data="admin_broadcast_premium")],
        [InlineKeyboardButton(text="🆓 Только FREE", callback_data="admin_broadcast_free")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="admin_back")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("admin_broadcast_"))
async def admin_start_broadcast(callback: CallbackQuery, state: FSMContext):
    """Start creating broadcast message."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    broadcast_type = callback.data.replace("admin_broadcast_", "")
    
    if broadcast_type == "menu":
        return
    
    await state.update_data(broadcast_type=broadcast_type)
    await state.set_state(AdminStates.entering_broadcast_text)
    
    type_names = {
        "all": "всем пользователям",
        "basic": "пользователям BASIC",
        "premium": "пользователям PREMIUM",
        "free": "пользователям FREE"
    }
    
    text = (
        f"📤 <b>Рассылка {type_names.get(broadcast_type)}</b>\n\n"
        "Введите текст сообщения для рассылки.\n"
        "Можно использовать HTML разметку.\n\n"
        "Отправьте /cancel для отмены"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Отмена", callback_data="admin_back")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.message(AdminStates.entering_broadcast_text)
async def admin_receive_broadcast_text(message: Message, state: FSMContext, session: AsyncSession):
    """Receive broadcast text and confirm."""
    if not is_admin(message.from_user.id):
        await message.answer("❌ У вас нет доступа")
        return
    
    if message.text == "/cancel":
        await state.clear()
        await message.answer("🔙 Рассылка отменена")
        return
    
    data = await state.get_data()
    broadcast_type = data.get("broadcast_type", "all")
    
    await state.update_data(broadcast_text=message.text)
    await state.set_state(AdminStates.confirming_broadcast)
    
    # Count recipients
    if broadcast_type == "all":
        count = await session.scalar(select(func.count(BusinessOwner.id)))
    else:
        count = await session.scalar(
            select(func.count(BusinessOwner.id.distinct()))
            .join(Business)
            .join(Subscription)
            .where(Subscription.plan == SubscriptionPlan[broadcast_type.upper()])
        )
    
    type_names = {
        "all": "всем пользователям",
        "basic": "пользователям BASIC",
        "premium": "пользователям PREMIUM",
        "free": "пользователям FREE"
    }
    
    text = (
        f"📤 <b>Подтверждение рассылки</b>\n\n"
        f"Получатели: {type_names.get(broadcast_type)} ({count} чел.)\n\n"
        f"<b>Текст сообщения:</b>\n"
        f"{'─' * 30}\n"
        f"{message.text}\n"
        f"{'─' * 30}\n\n"
        f"⚠️ Подтвердите отправку рассылки"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Отправить", callback_data="admin_confirm_broadcast")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="admin_back")],
    ])
    
    await message.answer(text, reply_markup=keyboard)


@router.callback_query(F.data == "admin_confirm_broadcast")
async def admin_confirm_broadcast(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Send broadcast to users."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    data = await state.get_data()
    broadcast_type = data.get("broadcast_type", "all")
    broadcast_text = data.get("broadcast_text", "")
    
    # Get recipients
    if broadcast_type == "all":
        result = await session.execute(select(BusinessOwner))
    else:
        result = await session.execute(
            select(BusinessOwner).distinct()
            .join(Business)
            .join(Subscription)
            .where(Subscription.plan == SubscriptionPlan[broadcast_type.upper()])
        )
    
    users = result.scalars().all()
    
    await callback.message.edit_text(
        f"📤 Начинаю рассылку...\n"
        f"Всего получателей: {len(users)}"
    )
    
    # Send messages
    sent = 0
    failed = 0
    
    for user in users:
        try:
            await callback.message.bot.send_message(
                chat_id=user.telegram_id,
                text=broadcast_text
            )
            sent += 1
        except Exception as e:
            failed += 1
            continue
    
    await state.clear()
    
    result_text = (
        f"✅ <b>Рассылка завершена!</b>\n\n"
        f"📤 Отправлено: {sent}\n"
        f"❌ Не доставлено: {failed}\n"
        f"👥 Всего: {len(users)}"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 В админку", callback_data="admin_back")],
    ])
    
    await callback.message.edit_text(result_text, reply_markup=keyboard)
    await callback.answer()


# ============= FEEDBACKS =============

@router.callback_query(F.data == "admin_feedbacks")
async def admin_feedbacks_menu(callback: CallbackQuery, session: AsyncSession):
    """Show feedbacks menu."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    # Count feedback by status
    from database.models import Feedback
    total_feedbacks = await session.scalar(select(func.count(Feedback.id)))
    unread_feedbacks = await session.scalar(
        select(func.count(Feedback.id)).where(Feedback.is_read == False)
    )
    
    text = (
        "💬 <b>Отзывы пользователей</b>\n\n"
        f"📊 Всего отзывов: {total_feedbacks}\n"
        f"🆕 Непрочитанных: {unread_feedbacks}\n\n"
        f"Выберите действие:"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🆕 Непрочитанные", callback_data="admin_feedbacks_unread_0")],
        [InlineKeyboardButton(text="📋 Все отзывы", callback_data="admin_feedbacks_all_0")],
        [InlineKeyboardButton(text="⭐ По рейтингу", callback_data="admin_feedbacks_rating")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="admin_back")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("admin_feedbacks_unread_"))
async def admin_view_unread_feedbacks(callback: CallbackQuery, session: AsyncSession):
    """View unread feedbacks with pagination."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    page = int(callback.data.split("_")[-1])
    limit = 5
    offset = page * limit
    
    from database.models import Feedback
    
    # Get unread feedbacks
    result = await session.execute(
        select(Feedback)
        .where(Feedback.is_read == False)
        .order_by(Feedback.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    feedbacks = result.scalars().all()
    
    # Count total
    total = await session.scalar(
        select(func.count(Feedback.id)).where(Feedback.is_read == False)
    )
    
    if not feedbacks:
        await callback.answer("✅ Все отзывы прочитаны!", show_alert=True)
        return
    
    # Build message
    text = f"💬 <b>Непрочитанные отзывы</b> (стр. {page + 1})\n\n"
    keyboard = []
    
    for fb in feedbacks:
        user_type_icon = {"owner": "👔", "client": "👤", "visitor": "👥"}.get(fb.user_type.value, "👤")
        stars = "⭐" * fb.rating if fb.rating else "без оценки"
        
        # Short preview
        preview = fb.message[:50] + "..." if len(fb.message) > 50 else fb.message
        date_str = fb.created_at.strftime("%d.%m %H:%M")
        
        text += f"{user_type_icon} <b>{fb.user_name or 'Аноним'}</b> {stars}\n"
        text += f"📅 {date_str}\n"
        text += f"💬 {preview}\n\n"
        
        keyboard.append([
            InlineKeyboardButton(
                text=f"👁️ Просмотреть #{fb.id}",
                callback_data=f"admin_feedback_{fb.id}"
            )
        ])
    
    # Pagination
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"admin_feedbacks_unread_{page-1}"))
    if offset + limit < total:
        nav_buttons.append(InlineKeyboardButton(text="Вперед ➡️", callback_data=f"admin_feedbacks_unread_{page+1}"))
    
    if nav_buttons:
        keyboard.append(nav_buttons)
    
    keyboard.append([InlineKeyboardButton(text="🔙 К отзывам", callback_data="admin_feedbacks")])
    
    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin_feedbacks_all_"))
async def admin_view_all_feedbacks(callback: CallbackQuery, session: AsyncSession):
    """View all feedbacks with pagination."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    page = int(callback.data.split("_")[-1])
    limit = 5
    offset = page * limit
    
    from database.models import Feedback
    
    # Get all feedbacks
    result = await session.execute(
        select(Feedback)
        .order_by(Feedback.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    feedbacks = result.scalars().all()
    
    # Count total
    total = await session.scalar(select(func.count(Feedback.id)))
    
    if not feedbacks:
        await callback.answer("❌ Нет отзывов", show_alert=True)
        return
    
    # Build message
    text = f"💬 <b>Все отзывы</b> (стр. {page + 1})\n\n"
    keyboard = []
    
    for fb in feedbacks:
        user_type_icon = {"owner": "👔", "client": "👤", "visitor": "👥"}.get(fb.user_type.value, "👤")
        stars = "⭐" * fb.rating if fb.rating else "без оценки"
        read_icon = "✅" if fb.is_read else "🆕"
        
        # Short preview
        preview = fb.message[:50] + "..." if len(fb.message) > 50 else fb.message
        date_str = fb.created_at.strftime("%d.%m %H:%M")
        
        text += f"{read_icon} {user_type_icon} <b>{fb.user_name or 'Аноним'}</b> {stars}\n"
        text += f"📅 {date_str}\n"
        text += f"💬 {preview}\n\n"
        
        keyboard.append([
            InlineKeyboardButton(
                text=f"👁️ Просмотреть #{fb.id}",
                callback_data=f"admin_feedback_{fb.id}"
            )
        ])
    
    # Pagination
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"admin_feedbacks_all_{page-1}"))
    if offset + limit < total:
        nav_buttons.append(InlineKeyboardButton(text="Вперед ➡️", callback_data=f"admin_feedbacks_all_{page+1}"))
    
    if nav_buttons:
        keyboard.append(nav_buttons)
    
    keyboard.append([InlineKeyboardButton(text="🔙 К отзывам", callback_data="admin_feedbacks")])
    
    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin_feedback_"))
async def admin_view_feedback_detail(callback: CallbackQuery, session: AsyncSession):
    """View feedback details."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    feedback_id = int(callback.data.replace("admin_feedback_", ""))
    
    from database.models import Feedback, Business
    
    feedback = await session.get(Feedback, feedback_id)
    if not feedback:
        await callback.answer("❌ Отзыв не найден", show_alert=True)
        return
    
    # Mark as read
    if not feedback.is_read:
        feedback.is_read = True
        await session.commit()
    
    user_type_icon = {"owner": "👔 Владелец", "client": "👤 Клиент", "visitor": "👥 Посетитель"}.get(feedback.user_type.value, "👤")
    stars = "⭐" * feedback.rating if feedback.rating else "без оценки"
    
    text = (
        f"💬 <b>Отзыв #{feedback.id}</b>\n\n"
        f"👤 <b>От:</b> {feedback.user_name or 'Аноним'}\n"
        f"🏷️ <b>Тип:</b> {user_type_icon}\n"
    )
    
    if feedback.user_username:
        text += f"📱 @{feedback.user_username}\n"
    
    text += f"⭐ <b>Оценка:</b> {stars}\n"
    text += f"📅 <b>Дата:</b> {feedback.created_at.strftime('%d.%m.%Y %H:%M')}\n"
    
    # Business context
    if feedback.business_id:
        business = await session.get(Business, feedback.business_id)
        if business:
            text += f"🏢 <b>Бизнес:</b> {business.name}\n"
    
    text += f"\n💬 <b>Сообщение:</b>\n{feedback.message}\n"
    
    if feedback.admin_response:
        text += f"\n📝 <b>Ответ админа:</b>\n{feedback.admin_response}\n"
        text += f"📅 {feedback.responded_at.strftime('%d.%m.%Y %H:%M')}\n"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Отметить прочитанным", callback_data=f"admin_feedback_read_{feedback_id}")],
        [InlineKeyboardButton(text="🔙 К списку", callback_data="admin_feedbacks")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("admin_feedback_read_"))
async def admin_mark_feedback_read(callback: CallbackQuery, session: AsyncSession):
    """Mark feedback as read."""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    feedback_id = int(callback.data.replace("admin_feedback_read_", ""))
    
    from database.models import Feedback
    
    feedback = await session.get(Feedback, feedback_id)
    if feedback:
        feedback.is_read = True
        await session.commit()
        await callback.answer("✅ Отмечено как прочитанное")
        # Refresh view
        await admin_view_feedback_detail(callback, session)
    else:
        await callback.answer("❌ Отзыв не найден", show_alert=True)


@router.callback_query(F.data == "admin_back")
async def admin_back(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Return to admin panel."""
    await state.clear()
    
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Статистика платформы", callback_data="admin_stats")],
        [InlineKeyboardButton(text="🔍 Поиск", callback_data="admin_search")],
        [InlineKeyboardButton(text="👥 Пользователи", callback_data="admin_users")],
        [InlineKeyboardButton(text="🏢 Бизнесы", callback_data="admin_businesses")],
        [InlineKeyboardButton(text="💰 Подписки", callback_data="admin_subscriptions")],
        [InlineKeyboardButton(text="💬 Отзывы", callback_data="admin_feedbacks")],
        [InlineKeyboardButton(text="📤 Рассылка", callback_data="admin_broadcast")],
    ])
    
    await callback.message.edit_text(
        "👑 <b>Админ-панель Bot Beledar</b>\n\n"
        "Выберите раздел:",
        reply_markup=keyboard
    )
    await callback.answer()
