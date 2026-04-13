"""Handler for /data command - unified data management interface."""
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_
from datetime import datetime

from database.models import (
    BusinessOwner, Business, EndUser, Appointment, Order,
    AppointmentStatus, OrderStatus, BusinessStatus
)

router = Router()


# ============= MAIN /DATA COMMAND =============

@router.message(Command("data"))
async def cmd_data(message: Message, state: FSMContext, session: AsyncSession):
    """Handle /data command - show unified data management menu."""
    telegram_id = message.from_user.id
    
    # Get or create business owner
    result = await session.execute(
        select(BusinessOwner).where(BusinessOwner.telegram_id == telegram_id)
    )
    owner = result.scalar_one_or_none()
    
    if not owner:
        # Create new owner
        owner = BusinessOwner(
            telegram_id=telegram_id,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name
        )
        session.add(owner)
        await session.commit()
    
    # Count user's businesses (as owner)
    result = await session.execute(
        select(func.count(Business.id)).where(
            Business.owner_id == owner.id,
            Business.is_active == True
        )
    )
    owned_businesses_count = result.scalar() or 0
    
    # Get all end_user records (as client)
    result = await session.execute(
        select(EndUser).where(EndUser.telegram_id == telegram_id)
    )
    end_users = result.scalars().all()
    
    # Count subscribed businesses (as client)
    subscribed_businesses_count = len(end_users) if end_users else 0
    
    # Count active appointments
    active_appointments = 0
    if end_users:
        result = await session.execute(
            select(func.count(Appointment.id)).where(
                Appointment.end_user_id.in_([eu.id for eu in end_users]),
                Appointment.status.in_([AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED]),
                Appointment.appointment_date >= datetime.utcnow()
            )
        )
        active_appointments = result.scalar() or 0
    
    # Count active orders
    active_orders = 0
    if end_users:
        result = await session.execute(
            select(func.count(Order.id)).where(
                Order.end_user_id.in_([eu.id for eu in end_users]),
                Order.status.in_([OrderStatus.PENDING, OrderStatus.PROCESSING, OrderStatus.SHIPPED])
            )
        )
        active_orders = result.scalar() or 0
    
    # Build text with statistics
    text = (
        f"📊 <b>Мои данные</b>\n\n"
        f"👋 {owner.first_name}, здесь вы можете управлять всеми своими данными:\n\n"
    )
    
    # Business owner statistics
    if owned_businesses_count > 0:
        text += (
            f"🏢 <b>Как владелец бизнеса:</b>\n"
            f"• Бизнесов: {owned_businesses_count}\n\n"
        )
    
    # Client statistics
    if subscribed_businesses_count > 0:
        text += (
            f"👤 <b>Как клиент:</b>\n"
            f"• Подписок на бизнесы: {subscribed_businesses_count}\n"
            f"• Активных записей: {active_appointments}\n"
            f"• Активных заказов: {active_orders}\n\n"
        )
    
    if owned_businesses_count == 0 and subscribed_businesses_count == 0:
        text += (
            "У вас пока нет данных.\n"
            "Создайте бизнес или подпишитесь на услуги!\n\n"
        )
    
    text += "Выберите раздел:"
    
    # Create keyboard
    keyboard = []
    
    # My businesses button (as owner)
    if owned_businesses_count > 0:
        keyboard.append([
            InlineKeyboardButton(
                text=f"🏢 Мои бизнесы ({owned_businesses_count})",
                callback_data="data_my_businesses"
            )
        ])
    else:
        keyboard.append([
            InlineKeyboardButton(
                text="➕ Создать бизнес",
                callback_data="create_business"
            )
        ])
    
    # My appointments/orders button (as client)
    appointments_text = f"📋 Мои записи/заказы"
    if active_appointments > 0 or active_orders > 0:
        appointments_text += f" ({active_appointments + active_orders})"
    
    keyboard.append([
        InlineKeyboardButton(
            text=appointments_text,
            callback_data="data_my_appointments_orders"
        )
    ])
    
    # Subscribed businesses button (as client)
    subscriptions_text = f"🔔 Мои подписки"
    if subscribed_businesses_count > 0:
        subscriptions_text += f" ({subscribed_businesses_count})"
    
    keyboard.append([
        InlineKeyboardButton(
            text=subscriptions_text,
            callback_data="data_my_subscriptions"
        )
    ])
    
    # Close button
    keyboard.append([
        InlineKeyboardButton(text="❌ Закрыть", callback_data="data_close")
    ])
    
    reply_markup = InlineKeyboardMarkup(inline_keyboard=keyboard)
    await message.answer(text, reply_markup=reply_markup)


# ============= MY BUSINESSES (AS OWNER) =============

@router.callback_query(F.data == "data_my_businesses")
async def show_my_businesses_as_owner(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Show user's businesses as owner."""
    telegram_id = callback.from_user.id
    
    # Get owner
    result = await session.execute(
        select(BusinessOwner).where(BusinessOwner.telegram_id == telegram_id)
    )
    owner = result.scalar_one_or_none()
    
    if not owner:
        await callback.answer("❌ Ошибка: владелец не найден", show_alert=True)
        return
    
    # Get user's businesses
    result = await session.execute(
        select(Business).where(
            Business.owner_id == owner.id,
            Business.is_active == True
        ).order_by(Business.created_at.desc())
    )
    businesses = result.scalars().all()
    
    if not businesses:
        text = (
            "🏢 <b>Мои бизнесы</b>\n\n"
            "У вас пока нет бизнесов.\n\n"
            "Создайте свой первый бизнес, чтобы начать принимать записи и заказы от клиентов!"
        )
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="➕ Создать бизнес", callback_data="create_business")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="data_back_to_main")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
        await callback.answer()
        return
    
    # Build text with businesses list
    text = f"🏢 <b>Мои бизнесы ({len(businesses)})</b>\n\n"
    
    for business in businesses:
        status_emoji = {
            BusinessStatus.SETUP: "⚙️",
            BusinessStatus.ACTIVE: "✅",
            BusinessStatus.SUSPENDED: "⏸",
            BusinessStatus.DELETED: "❌"
        }
        
        # Get business statistics
        result = await session.execute(
            select(func.count(EndUser.id)).where(EndUser.business_id == business.id)
        )
        clients_count = result.scalar() or 0
        
        result = await session.execute(
            select(func.count(Appointment.id)).where(
                Appointment.business_id == business.id,
                Appointment.status.in_([AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED])
            )
        )
        active_appointments = result.scalar() or 0
        
        text += (
            f"{status_emoji.get(business.status, '•')} <b>{business.name}</b>\n"
            f"  👥 Клиентов: {clients_count}\n"
            f"  📅 Активных записей: {active_appointments}\n\n"
        )
    
    # Create keyboard with business buttons
    keyboard = []
    for business in businesses:
        display_name = business.name[:30] + "..." if len(business.name) > 30 else business.name
        keyboard.append([
            InlineKeyboardButton(
                text=f"📊 {display_name}",
                callback_data=f"data_view_business_{business.id}"
            )
        ])
    
    keyboard.append([
        InlineKeyboardButton(text="➕ Создать еще бизнес", callback_data="create_business")
    ])
    keyboard.append([
        InlineKeyboardButton(text="🔙 Назад", callback_data="data_back_to_main")
    ])
    
    reply_markup = InlineKeyboardMarkup(inline_keyboard=keyboard)
    await callback.message.edit_text(text, reply_markup=reply_markup)
    await callback.answer()


@router.callback_query(F.data.startswith("data_view_business_"))
async def view_business_details(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """View details of a specific business."""
    business_id = int(callback.data.split("_")[-1])
    
    # Get business
    result = await session.execute(
        select(Business).where(
            Business.id == business_id,
            Business.owner_id == (
                select(BusinessOwner.id).where(
                    BusinessOwner.telegram_id == callback.from_user.id
                )
            )
        )
    )
    business = result.scalar_one_or_none()
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get business link
    bot_username = (await callback.message.bot.me()).username
    business_link = f"https://t.me/{bot_username}?start=biz_{business.slug}"
    
    # Get statistics
    result = await session.execute(
        select(func.count(EndUser.id)).where(EndUser.business_id == business.id)
    )
    clients_count = result.scalar() or 0
    
    result = await session.execute(
        select(func.count(Appointment.id)).where(Appointment.business_id == business.id)
    )
    total_appointments = result.scalar() or 0
    
    result = await session.execute(
        select(func.count(Order.id)).where(Order.business_id == business.id)
    )
    total_orders = result.scalar() or 0
    
    status_emoji = {
        BusinessStatus.SETUP: "⚙️ Настройка",
        BusinessStatus.ACTIVE: "✅ Активен",
        BusinessStatus.SUSPENDED: "⏸ Приостановлен",
        BusinessStatus.DELETED: "❌ Удален"
    }
    
    text = (
        f"🏢 <b>{business.name}</b>\n\n"
        f"<b>Статус:</b> {status_emoji.get(business.status, business.status.value)}\n"
        f"<b>Создан:</b> {business.created_at.strftime('%d.%m.%Y')}\n\n"
        f"📊 <b>Статистика:</b>\n"
        f"• Клиентов: {clients_count}\n"
        f"• Всего записей: {total_appointments}\n"
        f"• Всего заказов: {total_orders}\n\n"
        f"🔗 <b>Ссылка для клиентов:</b>\n"
        f"<code>{business_link}</code>\n\n"
        f"<i>Поделитесь этой ссылкой с клиентами, чтобы они могли записываться к вам!</i>"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Открыть панель управления", callback_data=f"switch_to_business_{business.id}")],
        [InlineKeyboardButton(text="🔙 К списку бизнесов", callback_data="data_my_businesses")],
        [InlineKeyboardButton(text="🏠 Главное меню /data", callback_data="data_back_to_main")]
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("switch_to_business_"))
async def switch_to_business_context(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Switch to business owner context."""
    business_id = int(callback.data.split("_")[-1])
    
    # Get business
    result = await session.execute(
        select(Business).where(
            Business.id == business_id,
            Business.owner_id == (
                select(BusinessOwner.id).where(
                    BusinessOwner.telegram_id == callback.from_user.id
                )
            )
        )
    )
    business = result.scalar_one_or_none()
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Set business context
    await state.update_data(current_business_id=business.id)
    await state.clear()
    await state.update_data(current_business_id=business.id)
    
    await callback.answer(f"✅ Переключено на бизнес: {business.name}")
    
    # Simulate /start command to show business dashboard
    from handlers.start import show_owner_dashboard
    from aiogram.types import Message as MessageType
    
    # Create a fake message object to pass to show_owner_dashboard
    # We'll delete the current message and send a new one
    await callback.message.delete()
    
    # Get owner
    result = await session.execute(
        select(BusinessOwner).where(BusinessOwner.telegram_id == callback.from_user.id)
    )
    owner = result.scalar_one_or_none()
    
    if owner:
        # Create a message-like object
        message = callback.message.model_copy(update={"text": "/start"})
        await show_owner_dashboard(message, owner, business, session)


# ============= MY APPOINTMENTS/ORDERS (AS CLIENT) =============

@router.callback_query(F.data == "data_my_appointments_orders")
async def show_my_appointments_orders(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Show user's appointments and orders as client."""
    telegram_id = callback.from_user.id
    
    # Get all end_user records
    result = await session.execute(
        select(EndUser).where(EndUser.telegram_id == telegram_id)
    )
    end_users = result.scalars().all()
    
    if not end_users:
        text = (
            "📋 <b>Мои записи и заказы</b>\n\n"
            "У вас пока нет записей и заказов.\n\n"
            "Чтобы записаться на услугу или сделать заказ, "
            "перейдите по ссылке от интересующего вас бизнеса."
        )
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="data_back_to_main")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
        await callback.answer()
        return
    
    # Get appointments
    result = await session.execute(
        select(Appointment)
        .join(Business)
        .where(
            Appointment.end_user_id.in_([eu.id for eu in end_users]),
            Appointment.appointment_date >= datetime.utcnow(),
            Appointment.status.in_([AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED])
        )
        .order_by(Appointment.appointment_date.asc())
        .limit(10)
    )
    appointments = result.scalars().all()
    
    # Get orders
    result = await session.execute(
        select(Order)
        .join(Business)
        .where(
            Order.end_user_id.in_([eu.id for eu in end_users]),
            Order.status.in_([OrderStatus.PENDING, OrderStatus.PROCESSING, OrderStatus.SHIPPED])
        )
        .order_by(Order.created_at.desc())
        .limit(10)
    )
    orders = result.scalars().all()
    
    text = "📋 <b>Мои записи и заказы</b>\n\n"
    
    # Show appointments
    if appointments:
        text += "📅 <b>Предстоящие записи:</b>\n\n"
        for apt in appointments:
            status_emoji = {
                AppointmentStatus.PENDING: "⏳",
                AppointmentStatus.CONFIRMED: "✅"
            }
            date_str = apt.appointment_date.strftime("%d.%m.%Y %H:%M")
            text += (
                f"{status_emoji.get(apt.status, '•')} <b>{apt.service.business.name}</b>\n"
                f"  Услуга: {apt.service.name}\n"
                f"  Дата: {date_str}\n"
                f"  Цена: {apt.service.price} {apt.service.currency}\n\n"
            )
    else:
        text += "📅 <b>Предстоящие записи:</b> Нет\n\n"
    
    # Show orders
    if orders:
        text += "📦 <b>Активные заказы:</b>\n\n"
        for order in orders:
            status_emoji = {
                OrderStatus.PENDING: "⏳",
                OrderStatus.PROCESSING: "🔨",
                OrderStatus.SHIPPED: "🚚"
            }
            date_str = order.created_at.strftime("%d.%m.%Y")
            text += (
                f"{status_emoji.get(order.status, '•')} <b>Заказ #{order.id}</b>\n"
                f"  Бизнес: {order.business.name}\n"
                f"  Сумма: {order.total_amount} {order.currency}\n"
                f"  Дата: {date_str}\n\n"
            )
    else:
        text += "📦 <b>Активные заказы:</b> Нет\n\n"
    
    if not appointments and not orders:
        text += "\n<i>У вас нет активных записей и заказов.</i>"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📜 История записей", callback_data="data_appointments_history")],
        [InlineKeyboardButton(text="📦 История заказов", callback_data="data_orders_history")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="data_back_to_main")]
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


# ============= MY SUBSCRIPTIONS (AS CLIENT) =============

@router.callback_query(F.data == "data_my_subscriptions")
async def show_my_subscriptions(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Show businesses the user is subscribed to (as client)."""
    telegram_id = callback.from_user.id
    
    # Get all end_user records
    result = await session.execute(
        select(EndUser).where(EndUser.telegram_id == telegram_id)
    )
    end_users = result.scalars().all()
    
    if not end_users:
        text = (
            "🔔 <b>Мои подписки</b>\n\n"
            "Вы пока не подписаны ни на один бизнес.\n\n"
            "Чтобы подписаться на бизнес, перейдите по ссылке от него "
            "и воспользуйтесь его услугами."
        )
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="data_back_to_main")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
        await callback.answer()
        return
    
    # Get businesses
    business_ids = [eu.business_id for eu in end_users]
    result = await session.execute(
        select(Business).where(
            Business.id.in_(business_ids),
            Business.is_active == True,
            Business.status == BusinessStatus.ACTIVE
        ).order_by(Business.name)
    )
    businesses = result.scalars().all()
    
    if not businesses:
        text = (
            "🔔 <b>Мои подписки</b>\n\n"
            "У вас нет активных подписок на бизнесы.\n\n"
            "Возможно, бизнесы были удалены или деактивированы."
        )
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="data_back_to_main")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
        await callback.answer()
        return
    
    text = f"🔔 <b>Мои подписки ({len(businesses)})</b>\n\n"
    text += "Бизнесы, которыми вы пользовались:\n\n"
    
    # Get statistics for each business
    for business in businesses:
        # Get end_user for this business
        end_user = next((eu for eu in end_users if eu.business_id == business.id), None)
        if not end_user:
            continue
        
        # Count appointments
        result = await session.execute(
            select(func.count(Appointment.id)).where(
                Appointment.end_user_id == end_user.id
            )
        )
        appointments_count = result.scalar() or 0
        
        # Count orders
        result = await session.execute(
            select(func.count(Order.id)).where(
                Order.end_user_id == end_user.id
            )
        )
        orders_count = result.scalar() or 0
        
        # Get last visit date
        last_visit = end_user.updated_at.strftime("%d.%m.%Y")
        
        text += (
            f"🏪 <b>{business.name}</b>\n"
            f"  📅 Записей: {appointments_count}\n"
            f"  📦 Заказов: {orders_count}\n"
            f"  🕐 Последнее посещение: {last_visit}\n\n"
        )
    
    # Create keyboard with business buttons
    keyboard = []
    for business in businesses:
        display_name = business.name[:30] + "..." if len(business.name) > 30 else business.name
        keyboard.append([
            InlineKeyboardButton(
                text=f"👉 {display_name}",
                callback_data=f"data_open_business_{business.id}"
            )
        ])
    
    keyboard.append([
        InlineKeyboardButton(text="🔙 Назад", callback_data="data_back_to_main")
    ])
    
    reply_markup = InlineKeyboardMarkup(inline_keyboard=keyboard)
    await callback.message.edit_text(text, reply_markup=reply_markup)
    await callback.answer()


@router.callback_query(F.data.startswith("data_open_business_"))
async def open_subscribed_business(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Open a business the user is subscribed to."""
    business_id = int(callback.data.split("_")[-1])
    
    # Get business
    result = await session.execute(
        select(Business).where(
            Business.id == business_id,
            Business.is_active == True,
            Business.status == BusinessStatus.ACTIVE
        )
    )
    business = result.scalar_one_or_none()
    
    if not business:
        await callback.answer("❌ Бизнес не найден или неактивен", show_alert=True)
        return
    
    # Set business context as client
    await state.update_data(business_id=business.id, is_client=True)
    
    # Get client keyboard
    from handlers.start import get_client_keyboard
    
    welcome_text = (
        f"<b>{business.name}</b>\n\n"
        f"{business.description or ''}\n\n"
        "Выберите действие из меню:"
    )
    
    # Delete current message
    await callback.message.delete()
    
    # Send photos if available
    if business.images and business.images.get('photo_ids'):
        photo_ids = business.images['photo_ids'][:1]
        await callback.message.answer_photo(
            photo=photo_ids[0],
            caption=welcome_text,
            reply_markup=get_client_keyboard(business.name)
        )
    else:
        await callback.message.answer(
            welcome_text,
            reply_markup=get_client_keyboard(business.name)
        )
    
    await callback.answer(f"✅ Открыт бизнес: {business.name}")


# ============= HISTORY HANDLERS =============

@router.callback_query(F.data == "data_appointments_history")
async def show_appointments_history(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Show full appointments history."""
    telegram_id = callback.from_user.id
    
    # Get all end_user records
    result = await session.execute(
        select(EndUser).where(EndUser.telegram_id == telegram_id)
    )
    end_users = result.scalars().all()
    
    if not end_users:
        await callback.answer("У вас нет записей", show_alert=True)
        return
    
    # Get all appointments (including completed)
    result = await session.execute(
        select(Appointment)
        .join(Business)
        .where(
            Appointment.end_user_id.in_([eu.id for eu in end_users])
        )
        .order_by(Appointment.appointment_date.desc())
        .limit(20)
    )
    appointments = result.scalars().all()
    
    if not appointments:
        text = "📜 <b>История записей</b>\n\nУ вас пока нет записей."
    else:
        text = f"📜 <b>История записей</b>\n\n"
        text += f"Показано последних {len(appointments)} записей:\n\n"
        
        for apt in appointments:
            status_emoji = {
                AppointmentStatus.PENDING: "⏳ Ожидает",
                AppointmentStatus.CONFIRMED: "✅ Подтверждена",
                AppointmentStatus.COMPLETED: "✔️ Завершена",
                AppointmentStatus.CANCELLED: "❌ Отменена",
                AppointmentStatus.NO_SHOW: "⭕ Не пришел"
            }
            date_str = apt.appointment_date.strftime("%d.%m.%Y %H:%M")
            text += (
                f"• <b>{apt.service.business.name}</b>\n"
                f"  {apt.service.name}\n"
                f"  {date_str}\n"
                f"  {status_emoji.get(apt.status, apt.status.value)}\n\n"
            )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="data_my_appointments_orders")]
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "data_orders_history")
async def show_orders_history(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Show full orders history."""
    telegram_id = callback.from_user.id
    
    # Get all end_user records
    result = await session.execute(
        select(EndUser).where(EndUser.telegram_id == telegram_id)
    )
    end_users = result.scalars().all()
    
    if not end_users:
        await callback.answer("У вас нет заказов", show_alert=True)
        return
    
    # Get all orders
    result = await session.execute(
        select(Order)
        .join(Business)
        .where(
            Order.end_user_id.in_([eu.id for eu in end_users])
        )
        .order_by(Order.created_at.desc())
        .limit(20)
    )
    orders = result.scalars().all()
    
    if not orders:
        text = "📦 <b>История заказов</b>\n\nУ вас пока нет заказов."
    else:
        text = f"📦 <b>История заказов</b>\n\n"
        text += f"Показано последних {len(orders)} заказов:\n\n"
        
        for order in orders:
            status_emoji = {
                OrderStatus.PENDING: "⏳ Ожидает",
                OrderStatus.PAID: "💳 Оплачен",
                OrderStatus.PROCESSING: "🔨 Обработка",
                OrderStatus.SHIPPED: "🚚 Отправлен",
                OrderStatus.DELIVERED: "✅ Доставлен",
                OrderStatus.CANCELLED: "❌ Отменен",
                OrderStatus.REFUNDED: "↩️ Возврат"
            }
            date_str = order.created_at.strftime("%d.%m.%Y")
            text += (
                f"• <b>Заказ #{order.id}</b>\n"
                f"  {order.business.name}\n"
                f"  {order.total_amount} {order.currency}\n"
                f"  {date_str}\n"
                f"  {status_emoji.get(order.status, order.status.value)}\n\n"
            )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="data_my_appointments_orders")]
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


# ============= NAVIGATION =============

@router.callback_query(F.data == "data_back_to_main")
async def back_to_data_main(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Return to main /data menu."""
    # Recreate the main menu
    # We'll fake a message object to reuse the cmd_data function
    from aiogram.types import User
    
    # Delete current message and send new one
    await callback.message.delete()
    
    # Create fake message
    fake_message = callback.message.model_copy(update={
        "text": "/data",
        "from_user": callback.from_user
    })
    
    await cmd_data(fake_message, state, session)
    await callback.answer()


@router.callback_query(F.data == "data_close")
async def close_data_menu(callback: CallbackQuery):
    """Close /data menu."""
    await callback.message.delete()
    await callback.answer("Меню закрыто")

