"""CRM lead collection handlers."""
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import CRMLead, User
from states import CRMStates

router = Router()


@router.message(F.text == "💬 Поддержка")
async def support_menu(message: Message):
    """Show support menu."""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📝 Оставить заявку", callback_data="create_lead")],
        [InlineKeyboardButton(text="📞 Связаться с нами", callback_data="contact_info")],
        [InlineKeyboardButton(text="❓ Частые вопросы", callback_data="faq")],
    ])
    
    await message.answer(
        "💬 <b>Поддержка</b>\n\n"
        "Как мы можем вам помочь?",
        reply_markup=keyboard
    )


@router.callback_query(F.data == "create_lead")
async def start_lead_creation(callback: CallbackQuery, state: FSMContext):
    """Start lead creation process."""
    await state.set_state(CRMStates.entering_name)
    
    await callback.message.edit_text(
        "📝 <b>Создание заявки</b>\n\n"
        "Шаг 1 из 4\n\n"
        "Представьтесь, пожалуйста. Как вас зовут?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отменить", callback_data="cancel_lead")]
        ])
    )
    await callback.answer()


@router.message(CRMStates.entering_name)
async def receive_name(message: Message, state: FSMContext):
    """Receive lead's name."""
    await state.update_data(name=message.text)
    await state.set_state(CRMStates.entering_phone)
    
    await message.answer(
        "📝 <b>Создание заявки</b>\n\n"
        "Шаг 2 из 4\n\n"
        "Укажите ваш номер телефона:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⏭️ Пропустить", callback_data="skip_phone")],
            [InlineKeyboardButton(text="❌ Отменить", callback_data="cancel_lead")]
        ])
    )


@router.callback_query(F.data == "skip_phone", CRMStates.entering_phone)
async def skip_phone(callback: CallbackQuery, state: FSMContext):
    """Skip phone entry."""
    await state.set_state(CRMStates.entering_email)
    
    await callback.message.edit_text(
        "📝 <b>Создание заявки</b>\n\n"
        "Шаг 3 из 4\n\n"
        "Укажите ваш email:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⏭️ Пропустить", callback_data="skip_email")],
            [InlineKeyboardButton(text="❌ Отменить", callback_data="cancel_lead")]
        ])
    )
    await callback.answer()


@router.message(CRMStates.entering_phone)
async def receive_phone(message: Message, state: FSMContext):
    """Receive lead's phone."""
    await state.update_data(phone=message.text)
    await state.set_state(CRMStates.entering_email)
    
    await message.answer(
        "📝 <b>Создание заявки</b>\n\n"
        "Шаг 3 из 4\n\n"
        "Укажите ваш email:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⏭️ Пропустить", callback_data="skip_email")],
            [InlineKeyboardButton(text="❌ Отменить", callback_data="cancel_lead")]
        ])
    )


@router.callback_query(F.data == "skip_email", CRMStates.entering_email)
async def skip_email(callback: CallbackQuery, state: FSMContext):
    """Skip email entry."""
    await state.set_state(CRMStates.entering_message)
    
    await callback.message.edit_text(
        "📝 <b>Создание заявки</b>\n\n"
        "Шаг 4 из 4\n\n"
        "Опишите ваш вопрос или проблему:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отменить", callback_data="cancel_lead")]
        ])
    )
    await callback.answer()


@router.message(CRMStates.entering_email)
async def receive_email(message: Message, state: FSMContext):
    """Receive lead's email."""
    await state.update_data(email=message.text)
    await state.set_state(CRMStates.entering_message)
    
    await message.answer(
        "📝 <b>Создание заявки</b>\n\n"
        "Шаг 4 из 4\n\n"
        "Опишите ваш вопрос или проблему:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отменить", callback_data="cancel_lead")]
        ])
    )


@router.message(CRMStates.entering_message)
async def receive_message(message: Message, state: FSMContext):
    """Receive lead's message."""
    await state.update_data(message=message.text)
    await state.set_state(CRMStates.confirming_lead)
    
    data = await state.get_data()
    
    text = (
        "📋 <b>Подтверждение заявки</b>\n\n"
        f"<b>Имя:</b> {data.get('name', 'Не указано')}\n"
        f"<b>Телефон:</b> {data.get('phone', 'Не указан')}\n"
        f"<b>Email:</b> {data.get('email', 'Не указан')}\n"
        f"<b>Сообщение:</b>\n{data.get('message', 'Не указано')}\n\n"
        "Отправить заявку?"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Отправить", callback_data="confirm_lead")],
        [InlineKeyboardButton(text="❌ Отменить", callback_data="cancel_lead")],
    ])
    
    await message.answer(text, reply_markup=keyboard)


@router.callback_query(F.data == "confirm_lead", CRMStates.confirming_lead)
async def confirm_lead(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Confirm and save lead."""
    data = await state.get_data()
    
    # Get user
    result = await session.execute(
        select(User).where(User.telegram_id == callback.from_user.id)
    )
    user = result.scalar_one_or_none()
    
    if not user:
        await callback.answer("❌ Пользователь не найден", show_alert=True)
        await state.clear()
        return
    
    # Create lead
    lead = CRMLead(
        user_id=user.id,
        source="telegram_bot",
        status="new",
        notes=data.get('message'),
        data={
            "name": data.get('name'),
            "phone": data.get('phone'),
            "email": data.get('email'),
            "telegram_username": callback.from_user.username,
            "telegram_id": callback.from_user.id
        }
    )
    
    session.add(lead)
    await session.commit()
    
    await callback.message.edit_text(
        f"✅ <b>Заявка #{lead.id} успешно создана!</b>\n\n"
        "Мы свяжемся с вами в ближайшее время.\n"
        "Спасибо за обращение!"
    )
    
    await state.clear()
    await callback.answer()


@router.callback_query(F.data == "cancel_lead")
async def cancel_lead(callback: CallbackQuery, state: FSMContext):
    """Cancel lead creation."""
    await state.clear()
    
    await callback.message.edit_text(
        "❌ Создание заявки отменено.\n"
        "Вы можете начать заново в любое время через меню 'Поддержка'."
    )
    await callback.answer()


@router.callback_query(F.data == "contact_info")
async def show_contact_info(callback: CallbackQuery):
    """Show contact information."""
    await callback.message.edit_text(
        "📞 <b>Контактная информация</b>\n\n"
        "📧 Email: support@example.com\n"
        "📱 Телефон: +7 (XXX) XXX-XX-XX\n"
        "🕐 Время работы: Пн-Пт 9:00-18:00\n\n"
        "Мы всегда рады помочь вам!"
    )
    await callback.answer()


@router.callback_query(F.data == "faq")
async def show_faq(callback: CallbackQuery):
    """Show FAQ."""
    await callback.message.edit_text(
        "❓ <b>Частые вопросы</b>\n\n"
        "<b>Q: Как записаться на услугу?</b>\n"
        "A: Перейдите в раздел 'Запись на услуги' и выберите нужную услугу.\n\n"
        "<b>Q: Как оформить заказ?</b>\n"
        "A: Добавьте товары в корзину и нажмите 'Оформить заказ'.\n\n"
        "<b>Q: Как отменить запись?</b>\n"
        "A: Свяжитесь с нами через раздел 'Поддержка'.\n\n"
        "<b>Q: Какие способы оплаты доступны?</b>\n"
        "A: Мы принимаем оплату картой и наличными при получении."
    )
    await callback.answer()
