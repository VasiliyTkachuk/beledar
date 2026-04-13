"""Appointment management handlers."""
from datetime import datetime

from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import Appointment, EndUser, Service, AppointmentStatus
from .helpers import get_current_business

router = Router()


@router.callback_query(F.data == "view_appointments")
async def view_appointments(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show appointments list."""
    await state.clear()  # Clear any active FSM state
    
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    # Get upcoming appointments
    result = await session.execute(
        select(Appointment, EndUser, Service).join(
            EndUser, Appointment.end_user_id == EndUser.id
        ).join(
            Service, Appointment.service_id == Service.id
        ).where(
            Appointment.business_id == business.id,
            Appointment.appointment_date >= datetime.utcnow()
        ).order_by(Appointment.appointment_date).limit(10)
    )
    appointments = result.all()
    
    text = f"📅 <b>Записи: {business.name}</b>\n\n"
    
    if not appointments:
        text += "Пока нет предстоящих записей."
        keyboard = [
            [InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")],
        ]
    else:
        text += f"Предстоящих записей: {len(appointments)}\n\n"
        keyboard = []
        
        for appointment, client, service in appointments:
            status_emoji = {
                AppointmentStatus.PENDING: "⏳",
                AppointmentStatus.CONFIRMED: "✅",
                AppointmentStatus.CANCELLED: "❌",
            }
            emoji = status_emoji.get(appointment.status, "•")
            
            name_parts = []
            if client.first_name:
                name_parts.append(client.first_name)
            if client.last_name:
                name_parts.append(client.last_name)
            client_name = " ".join(name_parts) if name_parts else (f"@{client.username}" if client.username else "Клиент")
            date_str = appointment.appointment_date.strftime('%d.%m %H:%M')
            
            keyboard.append([
                InlineKeyboardButton(
                    text=f"{emoji} {date_str} | {client_name} | {service.name}",
                    callback_data=f"appointment_info_{appointment.id}"
                )
            ])
        
        keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()


# Placeholder for other appointment handlers
# TODO: Add remaining appointment handlers:
# - show_appointment_info
# - confirm_appointment
# - cancel_appointment
# - complete_appointment

