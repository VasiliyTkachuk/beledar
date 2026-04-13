"""Statistics and analytics handlers."""
from datetime import datetime, timedelta
from collections import Counter

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_

from database.models import (
    Appointment, EndUser, Service, AppointmentStatus
)
from .helpers import get_current_business, get_create_business_keyboard

router = Router()


@router.message(F.text == "📊 Статистика")
async def show_statistics(message: Message, session: AsyncSession, state: FSMContext):
    """Show business statistics."""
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
    
    # Get statistics
    services_count = await session.scalar(
        select(func.count(Service.id)).where(Service.business_id == business.id, Service.is_active == True)
    )
    
    clients_count = await session.scalar(
        select(func.count(EndUser.id)).where(EndUser.business_id == business.id)
    )
    
    total_appointments = await session.scalar(
        select(func.count(Appointment.id)).where(Appointment.business_id == business.id)
    )
    
    completed_appointments = await session.scalar(
        select(func.count(Appointment.id)).where(
            Appointment.business_id == business.id,
            Appointment.status == AppointmentStatus.COMPLETED
        )
    )
    
    # This month
    month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0)
    month_appointments = await session.scalar(
        select(func.count(Appointment.id)).where(
            Appointment.business_id == business.id,
            Appointment.created_at >= month_start
        )
    )
    
    # Revenue (completed appointments only)
    result = await session.execute(
        select(func.sum(Service.price)).select_from(Appointment).join(
            Service, Appointment.service_id == Service.id
        ).where(
            Appointment.business_id == business.id,
            Appointment.status == AppointmentStatus.COMPLETED
        )
    )
    total_revenue = result.scalar() or 0
    
    text = (
        f"📊 <b>Статистика: {business.name}</b>\n\n"
        f"📋 <b>Услуги:</b> {services_count}\n"
        f"👥 <b>Клиенты:</b> {clients_count}\n"
        f"📅 <b>Всего записей:</b> {total_appointments}\n"
        f"✅ <b>Завершено:</b> {completed_appointments}\n"
        f"📆 <b>За этот месяц:</b> {month_appointments}\n\n"
        f"💰 <b>Общий доход:</b> {total_revenue:.2f}₽\n"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📅 Подробная аналитика", callback_data="detailed_analytics")],
        [InlineKeyboardButton(text="📊 Записи по статусам", callback_data="analytics_appointments")],
        [InlineKeyboardButton(text="💰 Анализ доходов", callback_data="analytics_revenue")],
    ])
    
    await message.answer(text, reply_markup=keyboard)


@router.callback_query(F.data == "detailed_analytics")
async def show_detailed_analytics(callback: CallbackQuery):
    """Show detailed analytics menu."""
    text = (
        "📊 <b>Детальная аналитика</b>\n\n"
        "Выберите раздел для просмотра:"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📅 Записи по датам", callback_data="analytics_by_date")],
        [InlineKeyboardButton(text="👥 Активность клиентов", callback_data="analytics_clients")],
        [InlineKeyboardButton(text="📋 Популярные услуги", callback_data="analytics_services")],
        [InlineKeyboardButton(text="💰 Доходы по периодам", callback_data="analytics_revenue_detailed")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_stats")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "show_business_stats")
async def show_business_stats_callback(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show business statistics from dashboard."""
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get statistics (same as in show_statistics)
    services_count = await session.scalar(
        select(func.count(Service.id)).where(Service.business_id == business.id, Service.is_active == True)
    )
    
    clients_count = await session.scalar(
        select(func.count(EndUser.id)).where(EndUser.business_id == business.id)
    )
    
    total_appointments = await session.scalar(
        select(func.count(Appointment.id)).where(Appointment.business_id == business.id)
    )
    
    completed_appointments = await session.scalar(
        select(func.count(Appointment.id)).where(
            Appointment.business_id == business.id,
            Appointment.status == AppointmentStatus.COMPLETED
        )
    )
    
    # This month
    month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0)
    month_appointments = await session.scalar(
        select(func.count(Appointment.id)).where(
            Appointment.business_id == business.id,
            Appointment.created_at >= month_start
        )
    )
    
    # Revenue (completed appointments only)
    result = await session.execute(
        select(func.sum(Service.price)).select_from(Appointment).join(
            Service, Appointment.service_id == Service.id
        ).where(
            Appointment.business_id == business.id,
            Appointment.status == AppointmentStatus.COMPLETED
        )
    )
    total_revenue = result.scalar() or 0
    
    text = (
        f"📊 <b>Статистика: {business.name}</b>\n\n"
        f"📋 <b>Услуги:</b> {services_count}\n"
        f"👥 <b>Клиенты:</b> {clients_count}\n"
        f"📅 <b>Всего записей:</b> {total_appointments}\n"
        f"✅ <b>Завершено:</b> {completed_appointments}\n"
        f"📆 <b>За этот месяц:</b> {month_appointments}\n\n"
        f"💰 <b>Общий доход:</b> {total_revenue:.2f}₽\n"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📅 Подробная аналитика", callback_data="detailed_analytics")],
        [InlineKeyboardButton(text="📊 Записи по статусам", callback_data="analytics_appointments")],
        [InlineKeyboardButton(text="💰 Анализ доходов", callback_data="analytics_revenue")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "back_to_stats")
async def back_to_statistics(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Return to main statistics."""
    await show_business_stats_callback(callback, session, state)


@router.callback_query(F.data == "analytics_appointments")
async def show_analytics_appointments(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show appointments analytics by status."""
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get counts by status
    pending_count = await session.scalar(
        select(func.count(Appointment.id)).where(
            Appointment.business_id == business.id,
            Appointment.status == AppointmentStatus.PENDING
        )
    )
    
    confirmed_count = await session.scalar(
        select(func.count(Appointment.id)).where(
            Appointment.business_id == business.id,
            Appointment.status == AppointmentStatus.CONFIRMED
        )
    )
    
    completed_count = await session.scalar(
        select(func.count(Appointment.id)).where(
            Appointment.business_id == business.id,
            Appointment.status == AppointmentStatus.COMPLETED
        )
    )
    
    cancelled_count = await session.scalar(
        select(func.count(Appointment.id)).where(
            Appointment.business_id == business.id,
            Appointment.status == AppointmentStatus.CANCELLED
        )
    )
    
    total = pending_count + confirmed_count + completed_count + cancelled_count
    
    text = (
        f"📊 <b>Записи по статусам</b>\n\n"
        f"<b>Бизнес:</b> {business.name}\n\n"
        f"⏳ <b>Ожидают:</b> {pending_count}\n"
        f"✅ <b>Подтверждены:</b> {confirmed_count}\n"
        f"✔️ <b>Завершены:</b> {completed_count}\n"
        f"❌ <b>Отменены:</b> {cancelled_count}\n\n"
        f"📈 <b>Всего записей:</b> {total}\n"
    )
    
    if total > 0:
        text += f"\n<b>Процент завершения:</b> {(completed_count / total * 100):.1f}%\n"
        text += f"<b>Процент отмен:</b> {(cancelled_count / total * 100):.1f}%"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_stats")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "analytics_revenue")
async def show_analytics_revenue(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show revenue analytics."""
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Total revenue
    result = await session.execute(
        select(func.sum(Service.price)).select_from(Appointment).join(
            Service, Appointment.service_id == Service.id
        ).where(
            Appointment.business_id == business.id,
            Appointment.status == AppointmentStatus.COMPLETED
        )
    )
    total_revenue = result.scalar() or 0
    
    # This month
    month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0)
    result = await session.execute(
        select(func.sum(Service.price)).select_from(Appointment).join(
            Service, Appointment.service_id == Service.id
        ).where(
            Appointment.business_id == business.id,
            Appointment.status == AppointmentStatus.COMPLETED,
            Appointment.created_at >= month_start
        )
    )
    month_revenue = result.scalar() or 0
    
    # This week
    week_start = datetime.utcnow() - timedelta(days=7)
    result = await session.execute(
        select(func.sum(Service.price)).select_from(Appointment).join(
            Service, Appointment.service_id == Service.id
        ).where(
            Appointment.business_id == business.id,
            Appointment.status == AppointmentStatus.COMPLETED,
            Appointment.created_at >= week_start
        )
    )
    week_revenue = result.scalar() or 0
    
    # Today
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0)
    result = await session.execute(
        select(func.sum(Service.price)).select_from(Appointment).join(
            Service, Appointment.service_id == Service.id
        ).where(
            Appointment.business_id == business.id,
            Appointment.status == AppointmentStatus.COMPLETED,
            Appointment.created_at >= today_start
        )
    )
    today_revenue = result.scalar() or 0
    
    # Completed appointments count
    completed_count = await session.scalar(
        select(func.count(Appointment.id)).where(
            Appointment.business_id == business.id,
            Appointment.status == AppointmentStatus.COMPLETED
        )
    )
    
    avg_revenue = total_revenue / completed_count if completed_count > 0 else 0
    
    text = (
        f"💰 <b>Анализ доходов</b>\n\n"
        f"<b>Бизнес:</b> {business.name}\n\n"
        f"💵 <b>Сегодня:</b> {today_revenue:.2f}₽\n"
        f"📅 <b>За неделю:</b> {week_revenue:.2f}₽\n"
        f"📆 <b>За месяц:</b> {month_revenue:.2f}₽\n"
        f"💎 <b>Всего:</b> {total_revenue:.2f}₽\n\n"
        f"📊 <b>Статистика:</b>\n"
        f"✔️ Завершено записей: {completed_count}\n"
        f"💵 Средний чек: {avg_revenue:.2f}₽\n"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Детальный анализ", callback_data="analytics_revenue_detailed")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_stats")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "analytics_by_date")
async def show_analytics_by_date(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show appointments analytics by date."""
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get appointments for last 7 days and next 7 days (14 days total)
    days_data = []
    today = datetime.utcnow().replace(hour=0, minute=0, second=0)
    
    # Last 7 days (including today)
    for i in range(7, 0, -1):
        day_start = today - timedelta(days=i-1)
        day_end = day_start + timedelta(days=1)
        
        count = await session.scalar(
            select(func.count(Appointment.id)).where(
                Appointment.business_id == business.id,
                Appointment.appointment_date >= day_start,
                Appointment.appointment_date < day_end
            )
        )
        
        days_data.append((day_start, count, 'past'))
    
    # Next 7 days
    for i in range(1, 8):
        day_start = today + timedelta(days=i)
        day_end = day_start + timedelta(days=1)
        
        count = await session.scalar(
            select(func.count(Appointment.id)).where(
                Appointment.business_id == business.id,
                Appointment.appointment_date >= day_start,
                Appointment.appointment_date < day_end
            )
        )
        
        days_data.append((day_start, count, 'future'))
    
    text = (
        f"📅 <b>Записи по датам</b>\n\n"
        f"<b>Бизнес:</b> {business.name}\n\n"
        f"<b>Последние 7 дней + следующие 7 дней:</b>\n\n"
    )
    
    for day_start, count, period in days_data:
        day_name = day_start.strftime("%d.%m")
        weekday = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"][day_start.weekday()]
        bar = "▓" * min(count, 10)
        
        # Highlight today
        if day_start.date() == datetime.utcnow().date():
            text += f"<b>👉 {day_name} ({weekday}): {bar} {count} - Сегодня</b>\n"
        else:
            text += f"{day_name} ({weekday}): {bar} {count}\n"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="detailed_analytics")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "analytics_clients")
async def show_analytics_clients(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show client activity analytics."""
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Total clients
    total_clients = await session.scalar(
        select(func.count(EndUser.id)).where(EndUser.business_id == business.id)
    )
    
    # New clients this month
    month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0)
    new_clients = await session.scalar(
        select(func.count(EndUser.id)).where(
            EndUser.business_id == business.id,
            EndUser.created_at >= month_start
        )
    )
    
    # Active clients (with at least one appointment)
    result = await session.execute(
        select(func.count(func.distinct(Appointment.end_user_id))).where(
            Appointment.business_id == business.id
        )
    )
    active_clients = result.scalar() or 0
    
    # Top clients
    result = await session.execute(
        select(
            EndUser.first_name,
            EndUser.last_name,
            func.count(Appointment.id).label('count')
        ).select_from(Appointment).join(
            EndUser, Appointment.end_user_id == EndUser.id
        ).where(
            Appointment.business_id == business.id
        ).group_by(EndUser.id, EndUser.first_name, EndUser.last_name).order_by(
            func.count(Appointment.id).desc()
        ).limit(5)
    )
    top_clients = result.all()
    
    text = (
        f"👥 <b>Активность клиентов</b>\n\n"
        f"<b>Бизнес:</b> {business.name}\n\n"
        f"👤 <b>Всего клиентов:</b> {total_clients}\n"
        f"✅ <b>Активных:</b> {active_clients}\n"
        f"🆕 <b>Новых за месяц:</b> {new_clients}\n\n"
    )
    
    if top_clients:
        text += "<b>🏆 Топ клиентов:</b>\n"
        for i, (first_name, last_name, count) in enumerate(top_clients, 1):
            name = f"{first_name or ''} {last_name or ''}".strip() or "Без имени"
            text += f"{i}. {name} - {count} записей\n"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="detailed_analytics")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "analytics_services")
async def show_analytics_services(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show popular services analytics."""
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get services with appointment counts
    result = await session.execute(
        select(
            Service.name,
            Service.price,
            func.count(Appointment.id).label('count'),
            func.sum(Service.price).label('revenue')
        ).select_from(Service).outerjoin(
            Appointment, and_(
                Service.id == Appointment.service_id,
                Appointment.status == AppointmentStatus.COMPLETED
            )
        ).where(
            Service.business_id == business.id,
            Service.is_active == True
        ).group_by(Service.id, Service.name, Service.price).order_by(
            func.count(Appointment.id).desc()
        )
    )
    services_data = result.all()
    
    total_services = len(services_data)
    total_appointments = sum(s.count for s in services_data)
    
    text = (
        f"📋 <b>Популярные услуги</b>\n\n"
        f"<b>Бизнес:</b> {business.name}\n\n"
        f"📊 <b>Всего услуг:</b> {total_services}\n"
        f"📅 <b>Всего записей:</b> {total_appointments}\n\n"
    )
    
    if services_data:
        text += "<b>🏆 Топ услуг:</b>\n\n"
        for i, service in enumerate(services_data[:10], 1):
            revenue = service.revenue or 0
            text += f"{i}. <b>{service.name}</b>\n"
            text += f"   💰 {service.price:.2f}₽ | 📅 {service.count} записей | 💵 {revenue:.2f}₽\n\n"
    else:
        text += "Пока нет данных о записях на услуги."
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="detailed_analytics")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "analytics_revenue_detailed")
async def show_analytics_revenue_detailed(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show detailed revenue analytics by periods."""
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get revenue for last 6 months
    months_data = []
    for i in range(6):
        if i == 0:
            month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0)
        else:
            # Previous month
            current = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0)
            month_start = current - timedelta(days=30 * i)
            month_start = month_start.replace(day=1)
        
        # Next month start
        if month_start.month == 12:
            month_end = month_start.replace(year=month_start.year + 1, month=1)
        else:
            month_end = month_start.replace(month=month_start.month + 1)
        
        result = await session.execute(
            select(func.sum(Service.price), func.count(Appointment.id)).select_from(Appointment).join(
                Service, Appointment.service_id == Service.id
            ).where(
                Appointment.business_id == business.id,
                Appointment.status == AppointmentStatus.COMPLETED,
                Appointment.created_at >= month_start,
                Appointment.created_at < month_end
            )
        )
        data = result.first()
        revenue = data[0] or 0
        count = data[1] or 0
        
        months_data.append((month_start, revenue, count))
    
    text = (
        f"💰 <b>Доходы по периодам</b>\n\n"
        f"<b>Бизнес:</b> {business.name}\n\n"
        f"<b>Последние 6 месяцев:</b>\n\n"
    )
    
    for month_start, revenue, count in reversed(months_data):
        month_name = month_start.strftime("%B %Y")
        # Translate month names
        month_names = {
            "January": "Январь", "February": "Февраль", "March": "Март",
            "April": "Апрель", "May": "Май", "June": "Июнь",
            "July": "Июль", "August": "Август", "September": "Сентябрь",
            "October": "Октябрь", "November": "Ноябрь", "December": "Декабрь"
        }
        for eng, rus in month_names.items():
            month_name = month_name.replace(eng, rus)
        
        text += f"<b>{month_name}</b>\n"
        text += f"💵 Доход: {revenue:.2f}₽\n"
        text += f"📅 Записей: {count}\n\n"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 К анализу доходов", callback_data="analytics_revenue")],
        [InlineKeyboardButton(text="🏠 В главное меню", callback_data="back_to_stats")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()

