"""AI Assistant handlers for business owners."""
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession

from states import AIAssistantStates
from .helpers import get_current_business, get_create_business_keyboard
from .constants import MENU_BUTTON_TEXTS
from utils.ai_agent import ask_ai, get_ai_usage_stats, check_ai_access

router = Router()


@router.message(F.text == "🤖 AI-помощник")
async def show_ai_assistant_menu(message: Message, session: AsyncSession, state: FSMContext):
    """Show AI assistant menu."""
    await state.clear()
    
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
            "Создайте свой первый бизнес, чтобы начать!",
            reply_markup=get_create_business_keyboard()
        )
        return
    
    # Check access
    has_access, error_message, requests_left = await check_ai_access(session, business.id)
    
    if not has_access:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬆️ Улучшить до PREMIUM", callback_data="upgrade_to_PREMIUM")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")],
        ])
        await message.answer(error_message, reply_markup=keyboard)
        return
    
    # Get usage stats
    stats = await get_ai_usage_stats(session, business.id)
    
    text = (
        f"🤖 <b>AI-Помощник</b>\n\n"
        f"<b>Бизнес:</b> {business.name}\n\n"
        f"💬 <b>Использовано в этом месяце:</b> {stats['used']}/{stats['limit']}\n"
        f"✨ <b>Осталось запросов:</b> {stats['left']}\n\n"
        "AI-помощник знает всё о вашем бизнесе и может:\n"
        "• Анализировать статистику\n"
        "• Давать советы по улучшению\n"
        "• Отвечать на вопросы\n"
        "• Предлагать идеи для роста\n\n"
        "💡 <b>Примеры вопросов:</b>\n"
        "• Как увеличить число клиентов?\n"
        "• Какая моя самая популярная услуга?\n"
        "• Посоветуй новые услуги\n"
        "• Как оптимизировать цены?\n\n"
        "Задайте свой вопрос ниже 👇"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Проанализировать бизнес", callback_data="ai_analyze_business")],
        [InlineKeyboardButton(text="💡 Идеи для роста", callback_data="ai_growth_ideas")],
        [InlineKeyboardButton(text="💰 Советы по ценам", callback_data="ai_pricing_advice")],
        [InlineKeyboardButton(text="📈 История запросов", callback_data="ai_history")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")],
    ])
    
    await message.answer(text, reply_markup=keyboard)
    await state.set_state(AIAssistantStates.waiting_for_question)


@router.callback_query(F.data == "show_ai_assistant")
async def show_ai_assistant_callback(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show AI assistant menu (callback version)."""
    await state.clear()
    
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Check access
    has_access, error_message, requests_left = await check_ai_access(session, business.id)
    
    if not has_access:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬆️ Улучшить до PREMIUM", callback_data="upgrade_to_PREMIUM")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")],
        ])
        await callback.message.edit_text(error_message, reply_markup=keyboard)
        await callback.answer()
        return
    
    # Get usage stats
    stats = await get_ai_usage_stats(session, business.id)
    
    text = (
        f"🤖 <b>AI-Помощник</b>\n\n"
        f"<b>Бизнес:</b> {business.name}\n\n"
        f"💬 <b>Использовано в этом месяце:</b> {stats['used']}/{stats['limit']}\n"
        f"✨ <b>Осталось запросов:</b> {stats['left']}\n\n"
        "AI-помощник знает всё о вашем бизнесе и может:\n"
        "• Анализировать статистику\n"
        "• Давать советы по улучшению\n"
        "• Отвечать на вопросы\n"
        "• Предлагать идеи для роста\n\n"
        "💡 <b>Примеры вопросов:</b>\n"
        "• Как увеличить число клиентов?\n"
        "• Какая моя самая популярная услуга?\n"
        "• Посоветуй новые услуги\n"
        "• Как оптимизировать цены?\n\n"
        "Задайте свой вопрос или выберите готовый вариант:"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Проанализировать бизнес", callback_data="ai_analyze_business")],
        [InlineKeyboardButton(text="💡 Идеи для роста", callback_data="ai_growth_ideas")],
        [InlineKeyboardButton(text="💰 Советы по ценам", callback_data="ai_pricing_advice")],
        [InlineKeyboardButton(text="📈 История запросов", callback_data="ai_history")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()
    await state.set_state(AIAssistantStates.waiting_for_question)


@router.callback_query(F.data == "ai_analyze_business")
async def ai_analyze_business(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Analyze business with AI."""
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    await callback.answer("⏳ Анализирую ваш бизнес...")
    await callback.message.edit_text("⏳ <b>Анализирую ваш бизнес...</b>\n\nПожалуйста, подождите.")
    
    question = "Проанализируй мой бизнес: какие у меня сильные стороны, что можно улучшить, и какие есть рекомендации для роста?"
    
    result = await ask_ai(session, business.id, question)
    
    if result['success']:
        text = (
            f"🤖 <b>Анализ бизнеса</b>\n\n"
            f"{result['answer']}\n\n"
            f"💬 Осталось запросов: {result['requests_left']}"
        )
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💡 Задать свой вопрос", callback_data="show_ai_assistant")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")],
        ])
        
        await callback.message.edit_text(text, reply_markup=keyboard)
    else:
        await callback.message.edit_text(
            f"❌ <b>Ошибка</b>\n\n{result['error']}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data="show_ai_assistant")]
            ])
        )


@router.callback_query(F.data == "ai_growth_ideas")
async def ai_growth_ideas(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Get growth ideas from AI."""
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    await callback.answer("⏳ Генерирую идеи...")
    await callback.message.edit_text("⏳ <b>Генерирую идеи для роста...</b>\n\nПожалуйста, подождите.")
    
    question = "Дай мне 5 конкретных идей, как увеличить прибыль и привлечь больше клиентов. Учитывай специфику моего бизнеса."
    
    result = await ask_ai(session, business.id, question)
    
    if result['success']:
        text = (
            f"💡 <b>Идеи для роста</b>\n\n"
            f"{result['answer']}\n\n"
            f"💬 Осталось запросов: {result['requests_left']}"
        )
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💡 Задать свой вопрос", callback_data="show_ai_assistant")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")],
        ])
        
        await callback.message.edit_text(text, reply_markup=keyboard)
    else:
        await callback.message.edit_text(
            f"❌ <b>Ошибка</b>\n\n{result['error']}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data="show_ai_assistant")]
            ])
        )


@router.callback_query(F.data == "ai_pricing_advice")
async def ai_pricing_advice(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Get pricing advice from AI."""
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    await callback.answer("⏳ Анализирую цены...")
    await callback.message.edit_text("⏳ <b>Анализирую ценообразование...</b>\n\nПожалуйста, подождите.")
    
    question = "Проанализируй мои цены на услуги. Правильно ли я их установил? Может ли быть выгоднее другое ценообразование?"
    
    result = await ask_ai(session, business.id, question)
    
    if result['success']:
        text = (
            f"💰 <b>Анализ цен</b>\n\n"
            f"{result['answer']}\n\n"
            f"💬 Осталось запросов: {result['requests_left']}"
        )
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💡 Задать свой вопрос", callback_data="show_ai_assistant")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")],
        ])
        
        await callback.message.edit_text(text, reply_markup=keyboard)
    else:
        await callback.message.edit_text(
            f"❌ <b>Ошибка</b>\n\n{result['error']}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data="show_ai_assistant")]
            ])
        )


@router.callback_query(F.data == "ai_history")
async def show_ai_history(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show AI request history."""
    from database.models import AIRequest
    from sqlalchemy import select
    
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    # Get last 5 requests
    result = await session.execute(
        select(AIRequest).where(
            AIRequest.business_id == business.id
        ).order_by(AIRequest.created_at.desc()).limit(5)
    )
    requests = result.scalars().all()
    
    if not requests:
        text = (
            "📈 <b>История запросов</b>\n\n"
            "У вас пока нет запросов к AI-помощнику."
        )
    else:
        text = "📈 <b>История запросов</b>\n\n"
        
        for req in requests:
            date_str = req.created_at.strftime("%d.%m %H:%M")
            question_short = req.question[:60] + "..." if len(req.question) > 60 else req.question
            text += f"🕐 {date_str}\n"
            text += f"❓ {question_short}\n\n"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💡 Новый вопрос", callback_data="show_ai_assistant")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.message(AIAssistantStates.waiting_for_question)
async def process_ai_question(message: Message, state: FSMContext, session: AsyncSession):
    """Process user's question to AI."""
    # Check for menu buttons
    if message.text and message.text in MENU_BUTTON_TEXTS:
        await state.clear()
        return
    
    owner, business = await get_current_business(session, message.from_user.id, state)
    
    if not business:
        await message.answer("❌ Бизнес не найден")
        await state.clear()
        return
    
    question = message.text.strip()
    
    if len(question) < 5:
        await message.answer("❌ Вопрос слишком короткий. Задайте более развёрнутый вопрос.")
        return
    
    # Show processing message
    processing_msg = await message.answer("⏳ <b>Думаю...</b>\n\nПожалуйста, подождите.")
    
    # Ask AI
    result = await ask_ai(session, business.id, question)
    
    if result['success']:
        text = (
            f"🤖 <b>Ответ AI-помощника:</b>\n\n"
            f"{result['answer']}\n\n"
            f"💬 Осталось запросов в этом месяце: {result['requests_left']}"
        )
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💡 Задать ещё вопрос", callback_data="show_ai_assistant")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")],
        ])
        
        await processing_msg.delete()
        await message.answer(text, reply_markup=keyboard)
        await state.clear()
    else:
        await processing_msg.delete()
        await message.answer(
            f"❌ <b>Ошибка</b>\n\n{result['error']}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data="show_ai_assistant")]
            ])
        )
        await state.clear()

