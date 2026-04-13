"""Feedback handlers."""
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import Feedback, FeedbackType, Business
from states import FeedbackStates

router = Router()


@router.callback_query(F.data == "leave_feedback")
async def start_feedback(callback: CallbackQuery, state: FSMContext):
    """Start feedback process."""
    await callback.message.edit_text(
        "📝 <b>Оставить отзыв</b>\n\n"
        "Мы ценим ваше мнение! Расскажите, что вам понравилось или что можно улучшить.\n\n"
        "Напишите ваш отзыв:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_feedback")]
        ])
    )
    await state.set_state(FeedbackStates.entering_message)
    await callback.answer()


@router.message(FeedbackStates.entering_message)
async def receive_feedback_message(message: Message, state: FSMContext):
    """Receive feedback message."""
    if len(message.text) < 10:
        await message.answer(
            "❌ Слишком короткий отзыв. Пожалуйста, напишите минимум 10 символов."
        )
        return
    
    if len(message.text) > 2000:
        await message.answer(
            "❌ Слишком длинный отзыв. Максимум 2000 символов."
        )
        return
    
    await state.update_data(feedback_message=message.text)
    await state.set_state(FeedbackStates.choosing_rating)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="⭐", callback_data="rating_1"),
            InlineKeyboardButton(text="⭐⭐", callback_data="rating_2"),
            InlineKeyboardButton(text="⭐⭐⭐", callback_data="rating_3"),
        ],
        [
            InlineKeyboardButton(text="⭐⭐⭐⭐", callback_data="rating_4"),
            InlineKeyboardButton(text="⭐⭐⭐⭐⭐", callback_data="rating_5"),
        ],
        [InlineKeyboardButton(text="⏭️ Пропустить оценку", callback_data="rating_skip")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_feedback")],
    ])
    
    await message.answer(
        "⭐ <b>Оцените платформу</b>\n\n"
        "Выберите количество звезд (по желанию):",
        reply_markup=keyboard
    )


@router.callback_query(FeedbackStates.choosing_rating, F.data.startswith("rating_"))
async def receive_rating(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Receive rating and save feedback."""
    rating_str = callback.data.replace("rating_", "")
    rating = None if rating_str == "skip" else int(rating_str)
    
    data = await state.get_data()
    feedback_message = data.get("feedback_message")
    business_id = data.get("current_business_id")  # If from client interface
    
    # Determine user type
    if business_id:
        # Check if user is client
        user_type = FeedbackType.CLIENT
    else:
        # Check if user is owner
        from database.models import BusinessOwner
        owner = await session.scalar(
            select(BusinessOwner).where(BusinessOwner.telegram_id == callback.from_user.id)
        )
        user_type = FeedbackType.OWNER if owner else FeedbackType.VISITOR
    
    # Create feedback
    feedback = Feedback(
        user_telegram_id=callback.from_user.id,
        user_name=callback.from_user.first_name,
        user_username=callback.from_user.username,
        user_type=user_type,
        business_id=business_id,
        message=feedback_message,
        rating=rating
    )
    
    session.add(feedback)
    await session.commit()
    
    await state.clear()
    
    stars = "⭐" * rating if rating else "без оценки"
    await callback.message.edit_text(
        f"✅ <b>Спасибо за ваш отзыв!</b>\n\n"
        f"Ваш отзыв {stars} получен и будет рассмотрен администратором.\n\n"
        f"Мы ценим ваше мнение и стремимся стать лучше! 🙏",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="main_menu")]
        ])
    )
    await callback.answer("✅ Отзыв отправлен!")


@router.callback_query(F.data == "cancel_feedback")
async def cancel_feedback(callback: CallbackQuery, state: FSMContext):
    """Cancel feedback process."""
    await state.clear()
    await callback.message.edit_text(
        "❌ Отправка отзыва отменена.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="main_menu")]
        ])
    )
    await callback.answer()

