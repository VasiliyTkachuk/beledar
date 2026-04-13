"""Appointment booking handlers."""
from datetime import datetime, timedelta
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import Service, Appointment, AppointmentStatus, EndUser
from states import AppointmentStates

router = Router()


@router.callback_query(F.data == "services_list")
async def show_services(callback: CallbackQuery, session: AsyncSession):
    """Show list of available services."""
    result = await session.execute(
        select(Service).where(Service.is_active == True)
    )
    services = result.scalars().all()
    
    if not services:
        await callback.message.answer(
            "😔 К сожалению, услуги пока недоступны.\n"
            "Попробуйте позже или свяжитесь с поддержкой."
        )
        await callback.answer()
        return
    
    keyboard = []
    for service in services:
        keyboard.append([
            InlineKeyboardButton(
                text=f"{service.name} - {service.price}₽ ({service.duration} мин)",
                callback_data=f"service_{service.id}"
            )
        ])
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="main_menu")])
    
    await callback.message.edit_text(
        "📋 <b>Доступные услуги:</b>\n\n"
        "Выберите услугу для записи:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("service_"))
async def choose_service(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Handle service selection."""
    service_id = int(callback.data.split("_")[1])
    
    result = await session.execute(
        select(Service).where(Service.id == service_id)
    )
    service = result.scalar_one_or_none()
    
    if not service:
        await callback.answer("❌ Услуга не найдена", show_alert=True)
        return
    
    await state.update_data(service_id=service_id)
    await state.set_state(AppointmentStates.choosing_date)
    
    # Generate dates for next 7 days
    keyboard = []
    today = datetime.now()
    for i in range(7):
        date = today + timedelta(days=i)
        date_str = date.strftime("%Y-%m-%d")
        display_date = date.strftime("%d.%m (%a)")
        keyboard.append([
            InlineKeyboardButton(
                text=display_date,
                callback_data=f"date_{date_str}"
            )
        ])
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="services_list")])
    
    await callback.message.edit_text(
        f"📅 <b>Запись на услугу:</b>\n"
        f"<b>{service.name}</b>\n"
        f"Стоимость: {service.price}₽\n"
        f"Длительность: {service.duration} минут\n\n"
        f"Выберите удобную дату:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("date_"), AppointmentStates.choosing_date)
async def choose_date(callback: CallbackQuery, state: FSMContext):
    """Handle date selection."""
    date_str = callback.data.split("_")[1]
    await state.update_data(appointment_date=date_str)
    await state.set_state(AppointmentStates.choosing_time)
    
    # Generate time slots
    keyboard = []
    start_hour = 9
    end_hour = 18
    
    for hour in range(start_hour, end_hour):
        row = []
        for minute in [0, 30]:
            time_str = f"{hour:02d}:{minute:02d}"
            row.append(
                InlineKeyboardButton(
                    text=time_str,
                    callback_data=f"time_{time_str}"
                )
            )
        keyboard.append(row)
    
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_service")])
    
    date_obj = datetime.strptime(date_str, "%Y-%m-%d")
    display_date = date_obj.strftime("%d.%m.%Y (%A)")
    
    await callback.message.edit_text(
        f"🕐 <b>Выбор времени</b>\n"
        f"Дата: {display_date}\n\n"
        f"Выберите удобное время:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("time_"), AppointmentStates.choosing_time)
async def choose_time(callback: CallbackQuery, state: FSMContext):
    """Handle time selection."""
    time_str = callback.data.split("_")[1]
    await state.update_data(appointment_time=time_str)
    await state.set_state(AppointmentStates.entering_notes)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭️ Пропустить", callback_data="skip_notes")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_date")]
    ])
    
    await callback.message.edit_text(
        "💬 <b>Комментарий к записи</b>\n\n"
        "Если есть пожелания или особые требования, напишите их.\n"
        "Или нажмите 'Пропустить' для продолжения:",
        reply_markup=keyboard
    )
    await callback.answer()


@router.callback_query(F.data == "skip_notes", AppointmentStates.entering_notes)
async def skip_notes(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Skip notes and show confirmation."""
    await show_confirmation(callback.message, state, session)
    await callback.answer()


@router.message(AppointmentStates.entering_notes)
async def receive_notes(message: Message, state: FSMContext, session: AsyncSession):
    """Receive appointment notes."""
    await state.update_data(notes=message.text)
    await show_confirmation(message, state, session)


async def show_confirmation(message: Message, state: FSMContext, session: AsyncSession):
    """Show appointment confirmation."""
    data = await state.get_data()
    service_id = data.get("service_id")
    date_str = data.get("appointment_date")
    time_str = data.get("appointment_time")
    notes = data.get("notes", "Нет комментариев")
    
    # Get service info
    result = await session.execute(
        select(Service).where(Service.id == service_id)
    )
    service = result.scalar_one_or_none()
    
    date_obj = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
    display_datetime = date_obj.strftime("%d.%m.%Y в %H:%M")
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Подтвердить", callback_data="confirm_appointment")],
        [InlineKeyboardButton(text="❌ Отменить", callback_data="cancel_appointment")],
    ])
    
    await state.set_state(AppointmentStates.confirming)
    
    text = (
        "📋 <b>Подтверждение записи</b>\n\n"
        f"<b>Услуга:</b> {service.name}\n"
        f"<b>Стоимость:</b> {service.price}₽\n"
        f"<b>Длительность:</b> {service.duration} минут\n"
        f"<b>Дата и время:</b> {display_datetime}\n"
        f"<b>Комментарий:</b> {notes}\n\n"
        "Подтвердите запись или отмените для изменения."
    )
    
    if isinstance(message, Message):
        await message.answer(text, reply_markup=keyboard)
    else:
        await message.edit_text(text, reply_markup=keyboard)


@router.callback_query(F.data == "confirm_appointment", AppointmentStates.confirming)
async def confirm_appointment(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Confirm and save appointment."""
    data = await state.get_data()
    business_id = data.get('business_id')
    
    if not business_id:
        await callback.answer("❌ Контекст бизнеса не найден", show_alert=True)
        return
    
    # Create appointment
    appointment_datetime = datetime.strptime(
        f"{data['appointment_date']} {data['appointment_time']}", 
        "%Y-%m-%d %H:%M"
    )
    
    # Get or create end user
    result = await session.execute(
        select(EndUser).where(
            EndUser.business_id == business_id,
            EndUser.telegram_id == callback.from_user.id
        )
    )
    end_user = result.scalar_one_or_none()
    
    if not end_user:
        end_user = EndUser(
            business_id=business_id,
            telegram_id=callback.from_user.id,
            username=callback.from_user.username,
            first_name=callback.from_user.first_name,
            last_name=callback.from_user.last_name
        )
        session.add(end_user)
        await session.flush()
    
    appointment = Appointment(
        business_id=business_id,
        end_user_id=end_user.id,
        service_id=data["service_id"],
        appointment_date=appointment_datetime,
        status=AppointmentStatus.PENDING,
        notes=data.get("notes")
    )
    
    session.add(appointment)
    await session.commit()
    
    await callback.message.edit_text(
        "✅ <b>Запись успешно создана!</b>\n\n"
        f"Дата: {appointment_datetime.strftime('%d.%m.%Y в %H:%M')}\n"
        "Мы отправим вам напоминание за день до записи.\n\n"
        "Спасибо за обращение!"
    )
    
    await state.clear()
    await callback.answer()


@router.callback_query(F.data == "cancel_appointment")
async def cancel_appointment(callback: CallbackQuery, state: FSMContext):
    """Cancel appointment booking."""
    await state.clear()
    await callback.message.edit_text(
        "❌ Запись отменена.\n"
        "Вы можете начать заново в любое время."
    )
    await callback.answer()


@router.callback_query(F.data == "my_appointments")
async def show_my_appointments(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Show user's appointments."""
    data = await state.get_data()
    business_id = data.get('business_id')
    
    if not business_id:
        await callback.answer("❌ Контекст бизнеса не найден", show_alert=True)
        return
    
    # Get end user
    result = await session.execute(
        select(EndUser).where(
            EndUser.business_id == business_id,
            EndUser.telegram_id == callback.from_user.id
        )
    )
    end_user = result.scalar_one_or_none()
    
    if not end_user:
        await callback.message.answer(
            "📋 У вас пока нет записей.\n"
            "Создайте первую запись в разделе 'Запись на услуги'!"
        )
        await callback.answer()
        return
    
    # Get appointments
    result = await session.execute(
        select(Appointment)
        .where(
            Appointment.end_user_id == end_user.id,
            Appointment.business_id == business_id
        )
        .order_by(Appointment.appointment_date.desc())
    )
    appointments = result.scalars().all()
    
    if not appointments:
        await callback.message.answer(
            "📋 У вас пока нет записей.\n"
            "Создайте первую запись в разделе 'Запись на услуги'!"
        )
        await callback.answer()
        return
    
    text = "📋 <b>Ваши записи:</b>\n\n"
    
    for apt in appointments[:10]:  # Show last 10
        # Get service info
        result = await session.execute(
            select(Service).where(Service.id == apt.service_id)
        )
        service = result.scalar_one_or_none()
        
        status_emoji = {
            AppointmentStatus.PENDING: "🕐",
            AppointmentStatus.CONFIRMED: "✅",
            AppointmentStatus.CANCELLED: "❌",
            AppointmentStatus.COMPLETED: "✔️"
        }
        
        text += (
            f"{status_emoji.get(apt.status, '•')} <b>{service.name if service else 'Услуга'}</b>\n"
            f"   Дата: {apt.appointment_date.strftime('%d.%m.%Y %H:%M')}\n"
            f"   Статус: {apt.status.value}\n\n"
        )
    
    await callback.message.answer(text)
    await callback.answer()
