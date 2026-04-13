"""Client feedback handlers."""
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import Business, Feedback, FeedbackType
from states import ClientFeedbackStates

router = Router()


@router.message(F.text == "💬 Обратная связь")
@router.callback_query(F.data == "client_feedback")
async def start_feedback(update, state: FSMContext, session: AsyncSession):
    """Start feedback process."""
    if isinstance(update, CallbackQuery):
        message = update.message
        callback = update
    else:
        message = update
        callback = None
    
    # Get business context
    data = await state.get_data()
    business_id = data.get('business_id')
    
    if not business_id:
        await message.answer("❌ Контекст бизнеса не найден")
        return
    
    # Get business
    result = await session.execute(
        select(Business).where(Business.id == business_id)
    )
    business = result.scalar_one_or_none()
    
    if not business:
        await message.answer("❌ Бизнес не найден")
        return
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⭐️ Оставить отзыв с оценкой", callback_data="feedback_with_rating")],
        [InlineKeyboardButton(text="💬 Написать сообщение", callback_data="feedback_message_only")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="client_main_menu")],
    ])
    
    text = (
        f"💬 <b>Обратная связь: {business.name}</b>\n\n"
        f"Мы ценим ваше мнение!\n\n"
        f"Выберите способ связи:"
    )
    
    if callback:
        await message.edit_text(text, reply_markup=keyboard)
        await callback.answer()
    else:
        await message.answer(text, reply_markup=keyboard)


@router.callback_query(F.data == "feedback_with_rating")
async def choose_rating(callback: CallbackQuery, state: FSMContext):
    """Ask user to choose rating."""
    await state.set_state(ClientFeedbackStates.choosing_rating)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="⭐️ 1", callback_data="rating_1"),
            InlineKeyboardButton(text="⭐️ 2", callback_data="rating_2"),
            InlineKeyboardButton(text="⭐️ 3", callback_data="rating_3"),
            InlineKeyboardButton(text="⭐️ 4", callback_data="rating_4"),
            InlineKeyboardButton(text="⭐️ 5", callback_data="rating_5"),
        ],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="client_feedback")],
    ])
    
    await callback.message.edit_text(
        "⭐️ <b>Оцените наш сервис</b>\n\n"
        "От 1 (плохо) до 5 (отлично):",
        reply_markup=keyboard
    )
    await callback.answer()


@router.callback_query(F.data.startswith("rating_"), ClientFeedbackStates.choosing_rating)
async def receive_rating(callback: CallbackQuery, state: FSMContext):
    """Receive rating and ask for message."""
    rating = int(callback.data.replace("rating_", ""))
    await state.update_data(rating=rating)
    await state.set_state(ClientFeedbackStates.entering_message)
    
    stars = "⭐️" * rating
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭️ Отправить без комментария", callback_data="skip_message")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="feedback_with_rating")],
    ])
    
    await callback.message.edit_text(
        f"⭐️ <b>Спасибо за оценку!</b>\n\n"
        f"Ваша оценка: {stars} ({rating}/5)\n\n"
        f"Теперь напишите ваш комментарий или нажмите 'Отправить без комментария':",
        reply_markup=keyboard
    )
    await callback.answer()


@router.callback_query(F.data == "feedback_message_only")
async def ask_message_only(callback: CallbackQuery, state: FSMContext):
    """Ask for message without rating."""
    await state.update_data(rating=None)
    await state.set_state(ClientFeedbackStates.entering_message)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="client_feedback")],
    ])
    
    await callback.message.edit_text(
        "💬 <b>Напишите ваше сообщение</b>\n\n"
        "Расскажите о вашем опыте, предложениях или задайте вопрос:",
        reply_markup=keyboard
    )
    await callback.answer()


@router.callback_query(F.data == "skip_message", ClientFeedbackStates.entering_message)
async def skip_message(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Send feedback without message (rating only)."""
    await save_feedback(callback.message, state, session, callback=callback, message_text="")


@router.message(ClientFeedbackStates.entering_message)
async def receive_message(message: Message, state: FSMContext, session: AsyncSession):
    """Receive feedback message."""
    await save_feedback(message, state, session, message_text=message.text)


async def save_feedback(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    callback: CallbackQuery = None,
    message_text: str = ""
):
    """Save feedback to database."""
    data = await state.get_data()
    business_id = data.get('business_id')
    rating = data.get('rating')
    
    if not business_id:
        await message.answer("❌ Ошибка: контекст бизнеса не найден")
        await state.clear()
        return
    
    # Get business
    result = await session.execute(
        select(Business).where(Business.id == business_id)
    )
    business = result.scalar_one_or_none()
    
    if not business:
        await message.answer("❌ Бизнес не найден")
        await state.clear()
        return
    
    # Create feedback
    user = message.from_user if not callback else callback.from_user
    
    feedback = Feedback(
        user_telegram_id=user.id,
        user_name=f"{user.first_name or ''} {user.last_name or ''}".strip(),
        user_username=user.username,
        user_type=FeedbackType.CLIENT,
        business_id=business_id,
        message=message_text or "(без комментария)",
        rating=rating
    )
    
    session.add(feedback)
    await session.commit()
    
    # Prepare response
    rating_text = f"\n⭐️ Оценка: {'⭐️' * rating} ({rating}/5)" if rating else ""
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📅 Записаться на услугу", callback_data="book_another")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="client_main_menu")],
    ])
    
    response_text = (
        f"✅ <b>Спасибо за обратную связь!</b>\n\n"
        f"<b>{business.name}</b> получил ваше сообщение.{rating_text}\n\n"
        f"Мы ценим ваше мнение и обязательно его учтем!"
    )
    
    # Clear state
    await state.clear()
    # Restore business context
    await state.update_data(business_id=business_id, is_client=True)
    
    if callback:
        await message.edit_text(response_text, reply_markup=keyboard)
        await callback.answer("✅ Отзыв отправлен!")
    else:
        await message.answer(response_text, reply_markup=keyboard)

