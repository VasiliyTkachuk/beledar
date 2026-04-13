"""Client management handlers."""
from datetime import datetime, timedelta

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from database.models import EndUser, Appointment, AppointmentStatus, Service
from .helpers import get_current_business, get_create_business_keyboard

router = Router()


@router.callback_query(F.data == "view_clients")
@router.message(F.text == "👥 Клиенты")
async def view_clients(update, session: AsyncSession, state: FSMContext):
    """Show clients list with statistics."""
    await state.clear()  # Clear any active FSM state
    
    if isinstance(update, CallbackQuery):
        message = update.message
        telegram_id = update.from_user.id
        is_callback = True
    else:
        message = update
        telegram_id = update.from_user.id
        is_callback = False
    
    # Get owner and business
    owner, business = await get_current_business(session, telegram_id, state)
    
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
    
    # Get total clients count
    total_clients = await session.scalar(
        select(func.count(EndUser.id)).where(EndUser.business_id == business.id)
    )
    
    # Get new clients (last 7 days)
    week_ago = datetime.utcnow() - timedelta(days=7)
    new_clients_count = await session.scalar(
        select(func.count(EndUser.id)).where(
            EndUser.business_id == business.id,
            EndUser.created_at >= week_ago
        )
    )
    
    # Get unviewed clients count
    unviewed_count = await session.scalar(
        select(func.count(EndUser.id)).where(
            EndUser.business_id == business.id,
            EndUser.last_viewed_by_owner.is_(None)
        )
    )
    
    # Get clients with appointments count
    from sqlalchemy import case
    result = await session.execute(
        select(
            EndUser,
            func.count(Appointment.id).label('total_appointments'),
            func.sum(case((Appointment.status == AppointmentStatus.PENDING, 1), else_=0)).label('pending_appointments')
        ).outerjoin(Appointment).where(
            EndUser.business_id == business.id
        ).group_by(EndUser.id).order_by(
            EndUser.last_viewed_by_owner.is_(None).desc(),  # Unviewed first
            EndUser.created_at.desc()
        ).limit(20)
    )
    clients = result.all()
    
    text = (
        f"👥 <b>Клиенты: {business.name}</b>\n\n"
        f"📊 <b>Статистика:</b>\n"
        f"• Всего клиентов: {total_clients}\n"
        f"• Новых за неделю: {new_clients_count}\n"
        f"• Непросмотренных: {unviewed_count}\n\n"
    )
    
    if not clients:
        text += "У вас пока нет клиентов.\nОни появятся после первой записи."
        keyboard = [
            [InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")],
        ]
    else:
        text += "<b>Список клиентов:</b>\n"
        text += "🔵 - новый клиент (не просмотрен)\n"
        text += "⚪ - просмотренный клиент\n\n"
        
        keyboard = []
        
        for client, total_apps, pending_apps in clients:
            # Build full name
            name_parts = []
            if client.first_name:
                name_parts.append(client.first_name)
            if client.last_name:
                name_parts.append(client.last_name)
            name = " ".join(name_parts) if name_parts else (f"@{client.username}" if client.username else f"ID {client.telegram_id}")
            
            # Visual indicator
            if client.last_viewed_by_owner is None:
                indicator = "🔵"  # Unviewed - blue
            else:
                indicator = "⚪"  # Viewed - white
            
            # Show pending appointments if any
            pending_text = f" ⏳{pending_apps}" if pending_apps and pending_apps > 0 else ""
            
            keyboard.append([
                InlineKeyboardButton(
                    text=f"{indicator} {name} ({total_apps or 0} зап.{pending_text})",
                    callback_data=f"client_info_{client.id}"
                )
            ])
        
        keyboard.append([InlineKeyboardButton(text="🔄 Обновить", callback_data="view_clients")])
        keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")])
    
    if is_callback:
        await message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
        await update.answer()
    else:
        await message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))


# Placeholder for other client handlers
# TODO: Add remaining client handlers:
# - show_client_info
# - show_client_appointments

