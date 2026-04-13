"""Business owner feedback management handlers."""
from datetime import datetime, timedelta

from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from database.models import Feedback, FeedbackType
from .helpers import get_current_business

router = Router()


@router.callback_query(F.data == "view_feedbacks")
async def view_feedbacks(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show feedbacks overview."""
    await state.clear()  # Clear any active FSM state
    
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    # Get feedback statistics
    result = await session.execute(
        select(
            func.count(Feedback.id).label('total'),
            func.count(Feedback.id).filter(Feedback.is_read == False).label('unread'),
            func.avg(Feedback.rating).filter(Feedback.rating.isnot(None)).label('avg_rating')
        ).where(
            Feedback.business_id == business.id,
            Feedback.user_type == FeedbackType.CLIENT
        )
    )
    stats = result.one()
    
    total_count = stats.total or 0
    unread_count = stats.unread or 0
    avg_rating = stats.avg_rating or 0
    
    # Get recent feedbacks
    result = await session.execute(
        select(Feedback).where(
            Feedback.business_id == business.id,
            Feedback.user_type == FeedbackType.CLIENT
        ).order_by(Feedback.created_at.desc()).limit(10)
    )
    feedbacks = result.scalars().all()
    
    text = f"💬 <b>Обратная связь: {business.name}</b>\n\n"
    text += f"📊 <b>Статистика:</b>\n"
    text += f"   Всего отзывов: {total_count}\n"
    text += f"   Непрочитанных: {unread_count}\n"
    if avg_rating > 0:
        text += f"   Средняя оценка: {'⭐️' * round(avg_rating)} ({avg_rating:.1f}/5)\n"
    text += "\n"
    
    keyboard = []
    
    if feedbacks:
        text += "<b>Последние отзывы:</b>\n\n"
        
        for fb in feedbacks[:5]:  # Show only 5 in preview
            status = "🔴" if not fb.is_read else "✅"
            rating_text = f" {'⭐️' * fb.rating}" if fb.rating else ""
            name = fb.user_name or f"@{fb.user_username}" if fb.user_username else "Клиент"
            message_preview = fb.message[:50] + "..." if len(fb.message) > 50 else fb.message
            date_str = fb.created_at.strftime("%d.%m %H:%M")
            
            keyboard.append([
                InlineKeyboardButton(
                    text=f"{status} {date_str} | {name}{rating_text}",
                    callback_data=f"feedback_view_{fb.id}"
                )
            ])
        
        keyboard.append([InlineKeyboardButton(text="📋 Показать все отзывы", callback_data="feedback_list_all")])
        
        if unread_count > 0:
            keyboard.append([InlineKeyboardButton(text="✅ Отметить все как прочитанные", callback_data="feedback_mark_all_read")])
    else:
        text += "Пока нет отзывов от клиентов."
    
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()


@router.callback_query(F.data == "feedback_list_all")
async def list_all_feedbacks(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show all feedbacks."""
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    # Get all feedbacks
    result = await session.execute(
        select(Feedback).where(
            Feedback.business_id == business.id,
            Feedback.user_type == FeedbackType.CLIENT
        ).order_by(Feedback.created_at.desc()).limit(20)
    )
    feedbacks = result.scalars().all()
    
    text = f"💬 <b>Все отзывы: {business.name}</b>\n\n"
    
    keyboard = []
    
    if feedbacks:
        for fb in feedbacks:
            status = "🔴" if not fb.is_read else "✅"
            rating_text = f" {'⭐️' * fb.rating}" if fb.rating else ""
            name = fb.user_name or f"@{fb.user_username}" if fb.user_username else "Клиент"
            date_str = fb.created_at.strftime("%d.%m %H:%M")
            
            keyboard.append([
                InlineKeyboardButton(
                    text=f"{status} {date_str} | {name}{rating_text}",
                    callback_data=f"feedback_view_{fb.id}"
                )
            ])
        
        text += f"Показано {len(feedbacks)} последних отзывов"
    else:
        text += "Отзывов пока нет."
    
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="view_feedbacks")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()


@router.callback_query(F.data.startswith("feedback_view_"))
async def view_feedback_detail(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """View feedback details."""
    feedback_id = int(callback.data.replace("feedback_view_", ""))
    
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    # Get feedback
    result = await session.execute(
        select(Feedback).where(
            Feedback.id == feedback_id,
            Feedback.business_id == business.id
        )
    )
    feedback = result.scalar_one_or_none()
    
    if not feedback:
        await callback.answer("❌ Отзыв не найден", show_alert=True)
        return
    
    # Mark as read
    if not feedback.is_read:
        feedback.is_read = True
        await session.commit()
    
    # Format feedback
    name = feedback.user_name or f"@{feedback.user_username}" if feedback.user_username else "Клиент"
    rating_text = f"\n⭐️ Оценка: {'⭐️' * feedback.rating} ({feedback.rating}/5)" if feedback.rating else ""
    date_str = feedback.created_at.strftime("%d.%m.%Y в %H:%M")
    
    text = (
        f"💬 <b>Отзыв от клиента</b>\n\n"
        f"<b>От кого:</b> {name}\n"
        f"<b>Дата:</b> {date_str}{rating_text}\n\n"
        f"<b>Сообщение:</b>\n{feedback.message}\n"
    )
    
    keyboard = [
        [InlineKeyboardButton(text="🔙 К списку отзывов", callback_data="view_feedbacks")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="goto_dashboard")],
    ]
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()


@router.callback_query(F.data == "feedback_mark_all_read")
async def mark_all_read(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Mark all feedbacks as read."""
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    # Get all unread feedbacks
    result = await session.execute(
        select(Feedback).where(
            Feedback.business_id == business.id,
            Feedback.user_type == FeedbackType.CLIENT,
            Feedback.is_read == False
        )
    )
    feedbacks = result.scalars().all()
    
    # Mark all as read
    for fb in feedbacks:
        fb.is_read = True
    
    await session.commit()
    
    await callback.answer(f"✅ Отмечено прочитанными: {len(feedbacks)}", show_alert=True)
    
    # Return to feedbacks list
    await view_feedbacks(callback, session, state)

