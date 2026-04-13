"""Client appointments handlers - booking services."""
from datetime import datetime, timedelta, time
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from database.models import (
    Business, Service, Appointment, EndUser,
    AppointmentStatus, BusinessStatus
)
from states import ClientAppointmentStates

router = Router()


# ============= CONSTANTS =============

# Client menu button texts that should not be processed by FSM handlers
CLIENT_MENU_BUTTON_TEXTS = [
    "📅 Запись на услугу",
    "🛒 Магазин",
    "🛒 Корзина",
    "📋 Мои записи",
    "📦 Мои заказы",
    "💬 Обратная связь",
    "ℹ️ О салоне",
]


# ============= APPOINTMENTS LIST =============

@router.message(F.text == "📅 Запись на услугу")
async def start_appointment_booking(message: Message, state: FSMContext, session: AsyncSession):
    """Start appointment booking process."""
    # Get business context
    data = await state.get_data()
    business_id = data.get('business_id')
    is_client = data.get('is_client', False)
    
    if not is_client or not business_id:
        await message.answer(
            "❌ Эта функция доступна только клиентам.\n"
            "Перейдите по ссылке от вашего бизнеса."
        )
        return
    
    # Get business
    result = await session.execute(
        select(Business).where(Business.id == business_id)
    )
    business = result.scalar_one_or_none()
    
    if not business or business.status != BusinessStatus.ACTIVE:
        await message.answer("❌ Бизнес неактивен или не найден.")
        return
    
    # Get active services
    result = await session.execute(
        select(Service).where(
            Service.business_id == business_id,
            Service.is_active == True
        ).order_by(Service.sort_order, Service.name)
    )
    services = result.scalars().all()
    
    if not services:
        await message.answer(
            "❌ К сожалению, сейчас нет доступных услуг.\n"
            "Попробуйте позже или свяжитесь с нами."
        )
        return
    
    # Show services list
    keyboard = []
    for service in services:
        duration_text = f"{service.duration} мин" if service.duration else ""
        price_text = f"{service.price:,.0f}₽" if service.price else "Бесплатно"
        
        button_text = f"{service.name} • {duration_text} • {price_text}"
        keyboard.append([
            InlineKeyboardButton(
                text=button_text,
                callback_data=f"book_service_{service.id}"
            )
        ])
    
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="client_main_menu")])
    
    await message.answer(
        f"📅 <b>Запись на услугу</b>\n\n"
        f"<b>{business.name}</b>\n\n"
        "Выберите услугу:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await state.set_state(ClientAppointmentStates.choosing_service)


@router.callback_query(F.data.startswith("book_service_"), ClientAppointmentStates.choosing_service)
async def choose_service(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Handle service selection."""
    service_id = int(callback.data.replace("book_service_", ""))
    
    # Get service with employees (eager loading to avoid lazy load in async context)
    result = await session.execute(
        select(Service)
        .options(selectinload(Service.employees))
        .where(Service.id == service_id)
    )
    service = result.scalar_one_or_none()
    
    if not service:
        await callback.answer("❌ Услуга не найдена", show_alert=True)
        return
    
    await state.update_data(service_id=service_id, service_name=service.name)
    
    # Get employees who can provide this service
    employees = [emp for emp in service.employees if emp.is_active]
    
    # If there are employees, show employee selection
    if employees:
        await state.set_state(ClientAppointmentStates.choosing_employee)
        
        duration_text = f"{service.duration} минут" if service.duration else ""
        price_text = f"{service.price:,.0f}₽" if service.price else "Бесплатно"
        
        keyboard = []
        for employee in employees:
            keyboard.append([
                InlineKeyboardButton(
                    text=f"👤 {employee.name}",
                    callback_data=f"employee_{employee.id}"
                )
            ])
        
        keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_services")])
        
        await callback.message.edit_text(
            f"📅 <b>Запись: {service.name}</b>\n\n"
            f"⏱ Длительность: {duration_text}\n"
            f"💰 Стоимость: {price_text}\n\n"
            f"<b>Выберите мастера:</b>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
        )
        await callback.answer()
    else:
        # No employees assigned, go directly to date selection
        await state.update_data(employee_id=None)
        await show_date_selection(callback, state, session)


@router.callback_query(F.data.startswith("employee_"), ClientAppointmentStates.choosing_employee)
async def choose_employee(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Handle employee selection."""
    employee_id = int(callback.data.replace("employee_", ""))
    
    # Save employee to state
    await state.update_data(employee_id=employee_id)
    
    # Show date selection
    await show_date_selection(callback, state, session)


async def show_date_selection(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Show date selection."""
    await state.set_state(ClientAppointmentStates.choosing_date)
    
    # Get data
    data = await state.get_data()
    service_id = data.get('service_id')
    
    # Get service
    result = await session.execute(
        select(Service).where(Service.id == service_id)
    )
    service = result.scalar_one_or_none()
    
    # Generate dates for next 14 days
    today = datetime.now().date()
    keyboard = []
    
    for i in range(14):
        date = today + timedelta(days=i)
        date_str = date.strftime("%Y-%m-%d")
        
        # Format date nicely
        if i == 0:
            display = f"Сегодня ({date.strftime('%d.%m')})"
        elif i == 1:
            display = f"Завтра ({date.strftime('%d.%m')})"
        else:
            weekdays = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']
            weekday = weekdays[date.weekday()]
            display = f"{weekday}, {date.strftime('%d.%m')}"
        
        keyboard.append([
            InlineKeyboardButton(
                text=display,
                callback_data=f"date_{date_str}"
            )
        ])
    
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_services")])
    
    duration_text = f"{service.duration} минут" if service.duration else ""
    price_text = f"{service.price:,.0f}₽" if service.price else "Бесплатно"
    
    await callback.message.edit_text(
        f"📅 <b>Запись: {service.name}</b>\n\n"
        f"⏱ Длительность: {duration_text}\n"
        f"💰 Стоимость: {price_text}\n\n"
        f"<b>Выберите дату:</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()


@router.callback_query(F.data == "back_to_services")
async def back_to_services(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Go back to services list."""
    await state.set_state(ClientAppointmentStates.choosing_service)
    
    # Get business context
    data = await state.get_data()
    business_id = data.get('business_id')
    
    # Get services
    result = await session.execute(
        select(Service).where(
            Service.business_id == business_id,
            Service.is_active == True
        ).order_by(Service.sort_order, Service.name)
    )
    services = result.scalars().all()
    
    keyboard = []
    for service in services:
        duration_text = f"{service.duration} мин" if service.duration else ""
        price_text = f"{service.price:,.0f}₽" if service.price else "Бесплатно"
        
        button_text = f"{service.name} • {duration_text} • {price_text}"
        keyboard.append([
            InlineKeyboardButton(
                text=button_text,
                callback_data=f"book_service_{service.id}"
            )
        ])
    
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="client_main_menu")])
    
    await callback.message.edit_text(
        "📅 <b>Запись на услугу</b>\n\n"
        "Выберите услугу:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("date_"), ClientAppointmentStates.choosing_date)
async def choose_date(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Handle date selection."""
    date_str = callback.data.replace("date_", "")
    selected_date = datetime.strptime(date_str, "%Y-%m-%d").date()
    
    await state.update_data(appointment_date=date_str)
    await state.set_state(ClientAppointmentStates.choosing_time)
    
    # Get employee_id from state
    data = await state.get_data()
    employee_id = data.get('employee_id')
    service_id = data.get('service_id')
    
    # Get existing appointments for this employee on this date (or all appointments if no employee)
    from sqlalchemy import and_
    start_of_day = datetime.combine(selected_date, time(0, 0))
    end_of_day = datetime.combine(selected_date, time(23, 59))
    
    if employee_id:
        # Check specific employee's appointments
        result = await session.execute(
            select(Appointment).where(
                and_(
                    Appointment.employee_id == employee_id,
                    Appointment.appointment_date >= start_of_day,
                    Appointment.appointment_date <= end_of_day,
                    Appointment.status != AppointmentStatus.CANCELLED
                )
            )
        )
    else:
        # No employee system - check all appointments for this service (legacy behavior)
        result = await session.execute(
            select(Appointment).where(
                and_(
                    Appointment.service_id == service_id,
                    Appointment.appointment_date >= start_of_day,
                    Appointment.appointment_date <= end_of_day,
                    Appointment.status != AppointmentStatus.CANCELLED
                )
            )
        )
    
    existing_appointments = result.scalars().all()
    booked_times = {apt.appointment_date.time() for apt in existing_appointments}
    
    # Generate time slots (every 30 minutes from 9:00 to 20:00)
    keyboard = []
    
    # Working hours: 9:00 - 20:00
    for hour in range(9, 20):
        for minute in [0, 30]:
            time_obj = time(hour, minute)
            time_str = time_obj.strftime("%H:%M")
            
            # Check if time is available
            if time_obj in booked_times:
                # Slot is taken - show with different emoji
                button_text = f"❌ {time_str} (занято)"
                # Don't make it clickable - just for display
                continue
            else:
                button_text = f"🕐 {time_str}"
            
            keyboard.append([
                InlineKeyboardButton(
                    text=button_text,
                    callback_data=f"time_{time_str}"
                )
            ])
    
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_dates")])
    
    date_display = selected_date.strftime("%d.%m.%Y")
    weekdays = ['Понедельник', 'Вторник', 'Среда', 'Четверг', 'Пятница', 'Суббота', 'Воскресенье']
    weekday = weekdays[selected_date.weekday()]
    
    await callback.message.edit_text(
        f"📅 <b>Выбрана дата</b>\n\n"
        f"{weekday}, {date_display}\n\n"
        f"<b>Выберите время:</b>\n"
        f"{'⏰ Показаны только свободные слоты' if booked_times else ''}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()


@router.callback_query(F.data == "back_to_dates")
async def back_to_dates(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Go back to date selection."""
    await state.set_state(ClientAppointmentStates.choosing_date)
    
    # Get service info
    data = await state.get_data()
    service_id = data.get('service_id')
    
    result = await session.execute(
        select(Service).where(Service.id == service_id)
    )
    service = result.scalar_one_or_none()
    
    # Generate dates
    today = datetime.now().date()
    keyboard = []
    
    for i in range(14):
        date = today + timedelta(days=i)
        date_str = date.strftime("%Y-%m-%d")
        
        if i == 0:
            display = f"Сегодня ({date.strftime('%d.%m')})"
        elif i == 1:
            display = f"Завтра ({date.strftime('%d.%m')})"
        else:
            weekdays = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']
            weekday = weekdays[date.weekday()]
            display = f"{weekday}, {date.strftime('%d.%m')}"
        
        keyboard.append([
            InlineKeyboardButton(
                text=display,
                callback_data=f"date_{date_str}"
            )
        ])
    
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_services")])
    
    await callback.message.edit_text(
        f"📅 <b>Запись: {service.name}</b>\n\n"
        f"<b>Выберите дату:</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("time_"), ClientAppointmentStates.choosing_time)
async def choose_time(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Handle time selection and show confirmation."""
    time_str = callback.data.replace("time_", "")
    await state.update_data(appointment_time=time_str)
    await state.set_state(ClientAppointmentStates.entering_notes)
    
    # Get all data
    data = await state.get_data()
    business_id = data.get('business_id')
    service_id = data.get('service_id')
    appointment_date = data.get('appointment_date')
    
    # Get service and business
    result = await session.execute(
        select(Service).where(Service.id == service_id)
    )
    service = result.scalar_one_or_none()
    
    result = await session.execute(
        select(Business).where(Business.id == business_id)
    )
    business = result.scalar_one_or_none()
    
    date_obj = datetime.strptime(appointment_date, "%Y-%m-%d").date()
    date_display = date_obj.strftime("%d.%m.%Y")
    weekdays = ['Понедельник', 'Вторник', 'Среда', 'Четверг', 'Пятница', 'Суббота', 'Воскресенье']
    weekday = weekdays[date_obj.weekday()]
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Подтвердить запись", callback_data="confirm_appointment")],
        [InlineKeyboardButton(text="💬 Добавить комментарий", callback_data="add_notes")],
        [InlineKeyboardButton(text="🔙 Изменить время", callback_data="back_to_times")],
    ])
    
    await callback.message.edit_text(
        f"✅ <b>Подтверждение записи</b>\n\n"
        f"<b>{business.name}</b>\n\n"
        f"📋 Услуга: {service.name}\n"
        f"📅 Дата: {weekday}, {date_display}\n"
        f"🕐 Время: {time_str}\n"
        f"⏱ Длительность: {service.duration} мин\n"
        f"💰 Стоимость: {service.price:,.0f}₽\n\n"
        f"Подтвердите запись или добавьте комментарий:",
        reply_markup=keyboard
    )
    await callback.answer()


@router.callback_query(F.data == "add_notes")
async def ask_for_notes(callback: CallbackQuery, state: FSMContext):
    """Ask user to add notes."""
    await callback.message.edit_text(
        "💬 <b>Комментарий к записи</b>\n\n"
        "Напишите ваш комментарий или пожелания:\n"
        "Или отправьте /skip чтобы пропустить"
    )
    await state.set_state(ClientAppointmentStates.entering_notes)
    await callback.answer()


@router.message(ClientAppointmentStates.entering_notes)
async def receive_notes(message: Message, state: FSMContext, session: AsyncSession):
    """Receive notes and create appointment."""
    # Check if it's a menu button
    if message.text and message.text in CLIENT_MENU_BUTTON_TEXTS:
        await state.clear()
        return
    
    notes = None if message.text == "/skip" else message.text.strip()
    await state.update_data(notes=notes)
    
    # Create appointment
    await create_appointment_from_state(message, state, session)


@router.callback_query(F.data == "confirm_appointment")
async def confirm_appointment(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Confirm appointment without notes."""
    await create_appointment_from_state(callback.message, state, session, callback=callback)


@router.callback_query(F.data == "back_to_times")
async def back_to_times(callback: CallbackQuery, state: FSMContext):
    """Go back to time selection."""
    await state.set_state(ClientAppointmentStates.choosing_time)
    
    # Generate time slots
    keyboard = []
    
    for hour in range(9, 20):
        for minute in [0, 30]:
            time_obj = time(hour, minute)
            time_str = time_obj.strftime("%H:%M")
            
            keyboard.append([
                InlineKeyboardButton(
                    text=f"🕐 {time_str}",
                    callback_data=f"time_{time_str}"
                )
            ])
    
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_dates")])
    
    await callback.message.edit_text(
        "🕐 <b>Выберите время:</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()


async def create_appointment_from_state(
    message: Message, 
    state: FSMContext, 
    session: AsyncSession,
    callback: CallbackQuery = None
):
    """Create appointment from state data."""
    data = await state.get_data()
    
    business_id = data.get('business_id')
    service_id = data.get('service_id')
    employee_id = data.get('employee_id')  # Can be None
    appointment_date = data.get('appointment_date')
    appointment_time = data.get('appointment_time')
    notes = data.get('notes')
    
    # Get or create end user
    result = await session.execute(
        select(EndUser).where(
            EndUser.business_id == business_id,
            EndUser.telegram_id == message.from_user.id
        )
    )
    end_user = result.scalar_one_or_none()
    
    if not end_user:
        end_user = EndUser(
            business_id=business_id,
            telegram_id=message.from_user.id,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name
        )
        session.add(end_user)
        await session.flush()
    
    # Combine date and time
    date_obj = datetime.strptime(appointment_date, "%Y-%m-%d").date()
    time_obj = datetime.strptime(appointment_time, "%H:%M").time()
    appointment_datetime = datetime.combine(date_obj, time_obj)
    
    # Create appointment
    appointment = Appointment(
        business_id=business_id,
        service_id=service_id,
        end_user_id=end_user.id,
        employee_id=employee_id,  # Link to employee if selected
        appointment_date=appointment_datetime,
        status=AppointmentStatus.PENDING,
        notes=notes
    )
    session.add(appointment)
    await session.commit()
    
    # Get service and business for confirmation
    result = await session.execute(
        select(Service).where(Service.id == service_id)
    )
    service = result.scalar_one()
    
    result = await session.execute(
        select(Business).where(Business.id == business_id)
    )
    business = result.scalar_one()
    
    date_display = date_obj.strftime("%d.%m.%Y")
    weekdays = ['Понедельник', 'Вторник', 'Среда', 'Четверг', 'Пятница', 'Суббота', 'Воскресенье']
    weekday = weekdays[date_obj.weekday()]
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Мои записи", callback_data="my_appointments")],
        [InlineKeyboardButton(text="📅 Записаться еще", callback_data="book_another")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="client_main_menu")],
    ])
    
    success_text = (
        f"✅ <b>Запись успешно создана!</b>\n\n"
        f"<b>{business.name}</b>\n\n"
        f"📋 Услуга: {service.name}\n"
        f"📅 Дата: {weekday}, {date_display}\n"
        f"🕐 Время: {appointment_time}\n"
        f"💰 Стоимость: {service.price:,.0f}₽\n"
    )
    
    if notes:
        success_text += f"\n💬 Комментарий: {notes}\n"
    
    success_text += (
        f"\n📱 Вам придет напоминание за день до визита.\n"
        f"📞 Телефон: {business.phone or 'не указан'}"
    )
    
    # Clear state
    await state.clear()
    # Restore business context
    await state.update_data(business_id=business_id, is_client=True)
    
    if callback:
        await message.edit_text(success_text, reply_markup=keyboard)
        await callback.answer("✅ Запись создана!")
    else:
        await message.answer(success_text, reply_markup=keyboard)
    
    # TODO: Send notification to business owner
    # await notify_owner_about_appointment(business, appointment, service, end_user)


# ============= MY APPOINTMENTS =============

@router.message(F.text == "📋 Мои записи")
@router.message(Command("order"))
@router.callback_query(F.data == "my_appointments")
async def show_my_appointments(update, state: FSMContext, session: AsyncSession):
    """Show user's appointments."""
    if isinstance(update, CallbackQuery):
        message = update.message
        user_id = update.from_user.id
    else:
        message = update
        user_id = update.from_user.id
    
    # Get business context
    data = await state.get_data()
    business_id = data.get('business_id')
    
    if not business_id:
        await message.answer("❌ Контекст бизнеса не найден")
        return
    
    # Get user
    result = await session.execute(
        select(EndUser).where(
            EndUser.business_id == business_id,
            EndUser.telegram_id == user_id
        )
    )
    end_user = result.scalar_one_or_none()
    
    if not end_user:
        text = "У вас пока нет записей."
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📅 Записаться", callback_data="book_another")],
        ])
        
        if isinstance(update, CallbackQuery):
            await message.edit_text(text, reply_markup=keyboard)
            await update.answer()
        else:
            await message.answer(text, reply_markup=keyboard)
        return
    
    # Get appointments (only upcoming/future appointments)
    result = await session.execute(
        select(Appointment, Service).join(Service).where(
            Appointment.end_user_id == end_user.id,
            Appointment.business_id == business_id,
            Appointment.appointment_date >= datetime.now(),  # Only future appointments
            Appointment.status != AppointmentStatus.CANCELLED  # Exclude cancelled
        ).order_by(Appointment.appointment_date.asc())  # Earliest first
    )
    appointments = result.all()
    
    if not appointments:
        text = "У вас пока нет записей."
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📅 Записаться", callback_data="book_another")],
        ])
    else:
        text = "📋 <b>Ваши записи:</b>\n\n"
        
        for appt, service in appointments:
            status_emoji = {
                AppointmentStatus.PENDING: "🟡",
                AppointmentStatus.CONFIRMED: "✅",
                AppointmentStatus.COMPLETED: "✔️",
                AppointmentStatus.CANCELLED: "❌"
            }
            
            date_str = appt.appointment_date.strftime("%d.%m.%Y")
            time_str = appt.appointment_date.strftime("%H:%M")
            
            text += (
                f"{status_emoji.get(appt.status, '•')} <b>{service.name}</b>\n"
                f"   📅 {date_str} в {time_str}\n"
                f"   Статус: {appt.status.value}\n\n"
            )
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📅 Записаться еще", callback_data="book_another")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="client_main_menu")],
        ])
    
    if isinstance(update, CallbackQuery):
        await message.edit_text(text, reply_markup=keyboard)
        await update.answer()
    else:
        await message.answer(text, reply_markup=keyboard)


@router.callback_query(F.data == "book_another")
async def book_another_appointment(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Start new appointment booking."""
    # Get business context
    data = await state.get_data()
    business_id = data.get('business_id')
    
    # Get services
    result = await session.execute(
        select(Service).where(
            Service.business_id == business_id,
            Service.is_active == True
        ).order_by(Service.sort_order, Service.name)
    )
    services = result.scalars().all()
    
    keyboard = []
    for service in services:
        duration_text = f"{service.duration} мин" if service.duration else ""
        price_text = f"{service.price:,.0f}₽" if service.price else "Бесплатно"
        
        button_text = f"{service.name} • {duration_text} • {price_text}"
        keyboard.append([
            InlineKeyboardButton(
                text=button_text,
                callback_data=f"book_service_{service.id}"
            )
        ])
    
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="client_main_menu")])
    
    await callback.message.edit_text(
        "📅 <b>Запись на услугу</b>\n\n"
        "Выберите услугу:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await state.set_state(ClientAppointmentStates.choosing_service)
    await callback.answer()


@router.callback_query(F.data == "client_main_menu")
async def back_to_client_menu(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Return to client main menu."""
    data = await state.get_data()
    business_id = data.get('business_id')
    
    result = await session.execute(
        select(Business).where(Business.id == business_id)
    )
    business = result.scalar_one()
    
    text = (
        f"🏠 <b>{business.name}</b>\n\n"
        f"{business.description or 'Добро пожаловать!'}\n\n"
        "Выберите действие:"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📅 Запись на услугу", callback_data="book_another")],
        [InlineKeyboardButton(text="🛒 Магазин", callback_data="client_shop")],
        [InlineKeyboardButton(text="📋 Мои записи", callback_data="my_appointments")],
        [InlineKeyboardButton(text="📦 Мои заказы", callback_data="my_orders")],
        [InlineKeyboardButton(text="💬 Обратная связь", callback_data="client_feedback")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()
