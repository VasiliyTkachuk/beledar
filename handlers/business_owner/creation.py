"""Business creation handlers."""
import asyncio
import re
import time
from datetime import datetime, timedelta

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import (
    BusinessOwner, Business, Service, Subscription,
    BusinessStatus, SubscriptionPlan, SubscriptionStatus
)
from states import BusinessCreationStates
from .constants import MENU_BUTTON_TEXTS, TEMPLATE_NAMES
from .helpers import get_create_business_keyboard, get_html_help_text, validate_and_format_phone

router = Router()


# ============= BUSINESS CREATION START =============

@router.callback_query(F.data == "create_business")
async def start_business_creation(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Start business creation flow."""
    # Get owner
    result = await session.execute(
        select(BusinessOwner).where(BusinessOwner.telegram_id == callback.from_user.id)
    )
    owner = result.scalar_one_or_none()
    
    if not owner:
        await callback.message.answer(
            "❌ <b>Ошибка: вы не зарегистрированы</b>\n\n"
            "Для создания бизнеса необходимо сначала зарегистрироваться.\n"
            "Отправьте команду /start для регистрации.",
            reply_markup=get_create_business_keyboard()
        )
        await callback.answer()
        return
    
    # Check existing businesses count
    result = await session.execute(
        select(Business).where(
            Business.owner_id == owner.id,
            Business.is_active == True
        )
    )
    existing_businesses = result.scalars().all()
    
    # Check limits based on plan
    max_businesses = 1  # FREE and BASIC - 1 business
    
    if existing_businesses:
        # Get subscription of first business to check plan
        result = await session.execute(
            select(Subscription).where(Subscription.business_id == existing_businesses[0].id)
        )
        subscription = result.scalar_one_or_none()
        
        if subscription and subscription.plan == SubscriptionPlan.PREMIUM:
            max_businesses = 10  # PREMIUM - up to 10 businesses
    
    if len(existing_businesses) >= max_businesses:
        if max_businesses == 1:
            text = (
                "⚠️ <b>Лимит бизнесов достигнут</b>\n\n"
                "На тарифе FREE/BASIC можно создать только 1 бизнес.\n\n"
                "💎 Улучшите тариф до PREMIUM, чтобы создавать до 10 бизнесов!"
            )
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬆️ Улучшить до PREMIUM", callback_data="upgrade_to_PREMIUM")],
                [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_welcome")],
            ])
        else:
            text = (
                f"⚠️ <b>Лимит бизнесов достигнут</b>\n\n"
                f"На тарифе PREMIUM можно создать до {max_businesses} бизнесов.\n"
                f"У вас уже {len(existing_businesses)} бизнесов."
            )
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_welcome")],
            ])
        
        await callback.message.edit_text(text, reply_markup=keyboard)
        await callback.answer()
        return
    
    # Show creation method selection
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✨ Создать с нуля", callback_data="create_from_scratch")],
        [InlineKeyboardButton(text="🎨 Создать из шаблона", callback_data="create_from_template")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_welcome")],
    ])
    
    await callback.message.edit_text(
        "🎨 <b>Создание бизнеса</b>\n\n"
        "Выберите способ создания:\n\n"
        "✨ <b>Создать с нуля</b>\n"
        "Начните с пустого бизнеса и настройте все самостоятельно.\n\n"
        "🎨 <b>Создать из шаблона</b>\n"
        "Используйте готовый шаблон с настроенными услугами для вашей сферы.",
        reply_markup=keyboard
    )
    await callback.answer()


@router.callback_query(F.data == "create_from_scratch")
async def create_from_scratch(callback: CallbackQuery, state: FSMContext):
    """Start creating business from scratch."""
    await state.update_data(template="blank")
    await state.set_state(BusinessCreationStates.choosing_emoji)
    
    # Emoji options grouped by categories
    emoji_keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            # Салоны красоты и здоровье
            InlineKeyboardButton(text="💇", callback_data="emoji_💇"),
            InlineKeyboardButton(text="💅", callback_data="emoji_💅"),
            InlineKeyboardButton(text="💄", callback_data="emoji_💄"),
            InlineKeyboardButton(text="💆", callback_data="emoji_💆"),
        ],
        [
            # Медицина и здоровье
            InlineKeyboardButton(text="💊", callback_data="emoji_💊"),
            InlineKeyboardButton(text="🏥", callback_data="emoji_🏥"),
            InlineKeyboardButton(text="🩺", callback_data="emoji_🩺"),
            InlineKeyboardButton(text="🦷", callback_data="emoji_🦷"),
        ],
        [
            # Рестораны и кафе
            InlineKeyboardButton(text="☕", callback_data="emoji_☕"),
            InlineKeyboardButton(text="🍰", callback_data="emoji_🍰"),
            InlineKeyboardButton(text="🍕", callback_data="emoji_🍕"),
            InlineKeyboardButton(text="🍜", callback_data="emoji_🍜"),
        ],
        [
            # Магазины и торговля
            InlineKeyboardButton(text="🛍️", callback_data="emoji_🛍️"),
            InlineKeyboardButton(text="👗", callback_data="emoji_👗"),
            InlineKeyboardButton(text="👟", callback_data="emoji_👟"),
            InlineKeyboardButton(text="🛒", callback_data="emoji_🛒"),
        ],
        [
            # Фитнес и спорт
            InlineKeyboardButton(text="💪", callback_data="emoji_💪"),
            InlineKeyboardButton(text="🏋️", callback_data="emoji_🏋️"),
            InlineKeyboardButton(text="🧘", callback_data="emoji_🧘"),
            InlineKeyboardButton(text="⚽", callback_data="emoji_⚽"),
        ],
        [
            # Универсальные бизнес
            InlineKeyboardButton(text="🏢", callback_data="emoji_🏢"),
            InlineKeyboardButton(text="🏪", callback_data="emoji_🏪"),
            InlineKeyboardButton(text="💼", callback_data="emoji_💼"),
            InlineKeyboardButton(text="💰", callback_data="emoji_💰"),
        ],
        [
            # Образование и креатив
            InlineKeyboardButton(text="📚", callback_data="emoji_📚"),
            InlineKeyboardButton(text="🎓", callback_data="emoji_🎓"),
            InlineKeyboardButton(text="🎨", callback_data="emoji_🎨"),
            InlineKeyboardButton(text="🎵", callback_data="emoji_🎵"),
        ],
        [
            # Технологии и услуги
            InlineKeyboardButton(text="💻", callback_data="emoji_💻"),
            InlineKeyboardButton(text="📱", callback_data="emoji_📱"),
            InlineKeyboardButton(text="🔧", callback_data="emoji_🔧"),
            InlineKeyboardButton(text="📊", callback_data="emoji_📊"),
        ],
        [InlineKeyboardButton(text="⏭️ Без эмодзи", callback_data="emoji_none")],
    ])
    
    await callback.message.edit_text(
        "✨ <b>Создание с нуля</b>\n\n"
        "📝 <b>Шаг 1/5: Выберите эмодзи для названия</b>\n\n"
        "Эмодзи будет отображаться рядом с названием вашего бизнеса.\n\n"
        "💡 Выберите из предложенных или введите свой эмодзи в сообщении.\n"
        "Можно также пропустить этот шаг.",
        reply_markup=emoji_keyboard
    )
    await callback.answer()


@router.callback_query(F.data.startswith("emoji_"))
async def choose_emoji(callback: CallbackQuery, state: FSMContext):
    """Handle emoji selection."""
    emoji = callback.data.replace("emoji_", "")
    
    if emoji == "none":
        await state.update_data(selected_emoji="")
    else:
        await state.update_data(selected_emoji=emoji + " ")
    
    await state.set_state(BusinessCreationStates.entering_name)
    
    await callback.message.edit_text(
        "📝 <b>Шаг 2/5: Название бизнеса</b>\n\n"
        f"{'Выбранный эмодзи: ' + emoji if emoji != 'none' else 'Без эмодзи'}\n\n"
        "Введите название вашего бизнеса:\n"
        "Например: Салон красоты \"Elegance\""
    )
    await callback.answer()


@router.message(BusinessCreationStates.choosing_emoji)
async def receive_custom_emoji(message: Message, state: FSMContext):
    """Handle custom emoji input from user."""
    # Check if it's a menu button
    if message.text and message.text in MENU_BUTTON_TEXTS:
        await state.clear()
        return
    
    text = message.text.strip() if message.text else ""
    
    # Check if message contains at least one emoji
    import emoji
    if not text or not any(char in emoji.EMOJI_DATA for char in text):
        await message.answer(
            "❌ Пожалуйста, отправьте эмодзи или выберите из предложенных кнопок выше.\n"
            "Для пропуска нажмите кнопку \"⏭️ Без эмодзи\"."
        )
        return
    
    # Extract only emojis from the text
    user_emoji = ''.join(char for char in text if char in emoji.EMOJI_DATA)
    
    # Limit to first emoji if multiple were sent
    if len(user_emoji) > 2:  # Some emojis can be 2 chars
        # Take first emoji character(s)
        user_emoji = user_emoji[0]
        if len(text) > 1 and text[1] in emoji.EMOJI_DATA:
            user_emoji = text[0:2]
    
    await state.update_data(selected_emoji=user_emoji + " ")
    await state.set_state(BusinessCreationStates.entering_name)
    
    await message.answer(
        f"📝 <b>Шаг 2/5: Название бизнеса</b>\n\n"
        f"Выбранный эмодзи: {user_emoji}\n\n"
        "Введите название вашего бизнеса:\n"
        "Например: Салон красоты \"Elegance\""
    )


@router.callback_query(F.data == "create_from_template")
async def create_from_template(callback: CallbackQuery, state: FSMContext):
    """Show template selection."""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💇 Салон красоты", callback_data="template_beauty")],
        [InlineKeyboardButton(text="🏋️ Фитнес-клуб", callback_data="template_fitness")],
        [InlineKeyboardButton(text="☕️ Кафе/Ресторан", callback_data="template_cafe")],
        [InlineKeyboardButton(text="🚗 Автосервис", callback_data="template_auto")],
        [InlineKeyboardButton(text="🏥 Медицинский центр", callback_data="template_medical")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="create_business")],
    ])
    
    await callback.message.edit_text(
        "🎨 <b>Выберите шаблон для вашего бизнеса</b>\n\n"
        "Каждый шаблон содержит готовые услуги и настройки.\n"
        "Вы сможете изменить их позже.\n\n"
        "Выберите шаблон, который подходит вашему бизнесу:",
        reply_markup=keyboard
    )
    await state.set_state(BusinessCreationStates.choosing_template)
    await callback.answer()


@router.callback_query(F.data.startswith("template_"), BusinessCreationStates.choosing_template)
async def choose_template(callback: CallbackQuery, state: FSMContext):
    """Handle template selection."""
    template = callback.data.replace("template_", "")
    await state.update_data(template=template)
    await state.set_state(BusinessCreationStates.entering_name)
    
    await callback.message.edit_text(
        f"✅ Выбран шаблон: {TEMPLATE_NAMES.get(template, 'Пустой')}\n\n"
        "📝 <b>Шаг 1/4: Название бизнеса</b>\n\n"
        "Введите название вашего бизнеса:\n"
        "Например: Салон красоты \"Elegance\""
    )
    await callback.answer()


@router.message(BusinessCreationStates.entering_name)
async def receive_business_name(message: Message, state: FSMContext):
    """Receive business name."""
    # Check if it's a menu button
    if message.text and message.text in MENU_BUTTON_TEXTS:
        await state.clear()
        return
    
    name = message.text.strip()
    
    if len(name) < 3:
        await message.answer("❌ Название должно быть не менее 3 символов. Попробуйте еще раз:")
        return
    
    if len(name) > 100:
        await message.answer("❌ Название слишком длинное (макс. 100 символов). Попробуйте еще раз:")
        return
    
    # Add emoji if selected
    data = await state.get_data()
    emoji = data.get('selected_emoji', '')
    full_name = f"{emoji}{name}"
    
    # Generate unique slug with timestamp
    slug_base = re.sub(r'[^a-z0-9]+', '_', name.lower())[:40]
    timestamp = int(time.time())
    slug = f"{slug_base}_{message.from_user.id}_{timestamp}"[:100]
    
    await state.update_data(name=full_name, slug=slug)
    await state.set_state(BusinessCreationStates.entering_description)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📖 Шпаргалка по HTML", callback_data="html_help_business")],
        [InlineKeyboardButton(text="⏭️ Пропустить", callback_data="skip_business_description")],
    ])
    
    await message.answer(
        f"✅ Отлично! <b>{name}</b>\n\n"
        "📝 <b>Шаг 3/5: Описание</b>\n\n"
        "Опишите ваш бизнес кратко (1-3 предложения).\n"
        "Это увидят ваши клиенты при входе.\n\n"
        "💡 <b>Можно использовать HTML разметку:</b>\n"
        "• <code>&lt;b&gt;жирный&lt;/b&gt;</code> - <b>жирный</b>\n"
        "• <code>&lt;i&gt;курсив&lt;/i&gt;</code> - <i>курсив</i>\n"
        "• <code>&lt;u&gt;подчеркнутый&lt;/u&gt;</code> - <u>подчеркнутый</u>\n"
        "• Эмодзи для списков: ✅ • ▪️ ➤ 📋\n\n"
        "Нажмите на кнопку ниже для полной шпаргалки 👇",
        reply_markup=keyboard
    )


@router.callback_query(F.data == "html_help_business")
async def show_html_help_business(callback: CallbackQuery):
    """Show HTML formatting help for business description."""
    await callback.message.answer(get_html_help_text())
    await callback.answer()


@router.callback_query(F.data == "skip_business_description")
async def skip_business_description_callback(callback: CallbackQuery, state: FSMContext):
    """Skip description via callback."""
    await state.update_data(description=None, uploaded_photos=[])
    await state.set_state(BusinessCreationStates.uploading_images)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭️ Пропустить", callback_data="skip_images")],
    ])
    
    sent_msg = await callback.message.answer(
        "⏭️ Описание пропущено\n\n"
        "📸 <b>Шаг 4/5: Фотографии (опционально)</b>\n\n"
        "Загрузите до 4 фотографий вашего бизнеса.\n"
        "Они будут показаны клиентам при входе.\n\n"
        "💡 <b>Совет:</b> Используйте качественные фото интерьера, работ или продуктов.\n\n"
        "Отправьте фото или нажмите 'Пропустить'",
        reply_markup=keyboard
    )
    
    # Save message ID to update it later
    await state.update_data(photo_step_message_id=sent_msg.message_id)
    
    await callback.answer()


@router.message(BusinessCreationStates.entering_description)
async def receive_description(message: Message, state: FSMContext):
    """Receive business description."""
    # Check if it's a menu button
    if message.text and message.text in MENU_BUTTON_TEXTS:
        await state.clear()
        return
    
    description = message.text.strip()
    
    if len(description) > 1500:
        await message.answer("❌ Описание слишком длинное (макс. 1500 символов). Попробуйте еще раз:")
        return
    
    await state.update_data(description=description, uploaded_photos=[])
    await state.set_state(BusinessCreationStates.uploading_images)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭️ Пропустить", callback_data="skip_images")],
    ])
    
    sent_msg = await message.answer(
        "✅ Описание сохранено!\n\n"
        "📸 <b>Шаг 4/5: Фотографии (опционально)</b>\n\n"
        "Загрузите до 4 фотографий вашего бизнеса.\n"
        "Они будут показаны клиентам при входе.\n\n"
        "💡 <b>Совет:</b> Используйте качественные фото интерьера, работ или продуктов.\n\n"
        "Отправьте фото или нажмите 'Пропустить'",
        reply_markup=keyboard
    )
    
    # Save message ID to update keyboard later
    await state.update_data(photo_step_message_id=sent_msg.message_id)


@router.callback_query(F.data == "skip_images")
async def skip_images(callback: CallbackQuery, state: FSMContext):
    """Skip image upload."""
    await state.update_data(uploaded_photos=[])
    await callback.message.answer("⏭️ Фотографии пропущены")
    await ask_phone(callback.message, state)
    await callback.answer()


@router.message(BusinessCreationStates.uploading_images, F.photo)
async def receive_photo(message: Message, state: FSMContext):
    """Receive photo upload."""
    # First, delete the photo message immediately to keep chat clean
    try:
        await message.delete()
    except Exception:
        pass
    
    # Get current data
    data = await state.get_data()
    photos = data.get('uploaded_photos', [])
    photo_step_message_id = data.get('photo_step_message_id')
    editing_business_photos = data.get('editing_business_photos', False)
    
    if len(photos) >= 4:
        button_text = "Готово" if editing_business_photos else "Далее"
        temp_msg = await message.answer(f"❌ Максимум 4 фотографии. Нажмите '{button_text}' для продолжения.")
        # Auto-delete error message after 3 seconds
        await asyncio.sleep(3)
        try:
            await temp_msg.delete()
        except Exception:
            pass
        return
    
    # Get the largest photo (best quality)
    photo = message.photo[-1]
    photos.append(photo.file_id)
    
    # Update state with new photo
    await state.update_data(uploaded_photos=photos)
    
    # Re-read state to get actual count (fixes race condition when multiple photos uploaded quickly)
    data = await state.get_data()
    actual_photos = data.get('uploaded_photos', [])
    actual_count = len(actual_photos)
    
    # Update keyboard with actual photo count
    if editing_business_photos:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=f"✅ Готово ({actual_count}/4)", callback_data="finish_adding_photos")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="business_settings")],
        ])
    else:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=f"✅ Далее ({actual_count}/4)", callback_data="finish_images")],
            [InlineKeyboardButton(text="⏭️ Пропустить", callback_data="skip_images")],
        ])
    
    # Update the entire message with new text and keyboard (better UX - message stays on top)
    if photo_step_message_id:
        try:
            remaining = 4 - actual_count
            
            # Правильное склонение
            if remaining == 1:
                photo_text = "фотографию"
            elif remaining in [2, 3, 4]:
                photo_text = "фотографии"
            else:
                photo_text = "фотографий"
            
            updated_text = (
                f"✅ <b>Фото {actual_count}/4 добавлено!</b>\n\n"
                f"📸 <b>Шаг 4/5: Фотографии (опционально)</b>\n\n"
            )
            
            if remaining > 0:
                updated_text += f"Можете добавить еще {remaining} {photo_text}.\n\n"
            else:
                updated_text += "Все 4 фотографии загружены! 🎉\n\n"
            
            updated_text += (
                "💡 <b>Совет:</b> Используйте качественные фото интерьера, работ или продуктов.\n\n"
                "Отправьте еще фото или нажмите кнопку ниже:"
            )
            
            await message.bot.edit_message_text(
                chat_id=message.chat.id,
                message_id=photo_step_message_id,
                text=updated_text,
                reply_markup=keyboard
            )
                
        except Exception as e:
            # If edit fails (e.g., message is identical), just continue silently
            pass


@router.callback_query(F.data == "finish_images")
async def finish_images(callback: CallbackQuery, state: FSMContext):
    """Finish image upload and continue."""
    data = await state.get_data()
    photos = data.get('uploaded_photos', [])
    
    # Show single message with photo count and immediately go to next step
    if photos:
        # Delete the keyboard from the original message
        photo_step_message_id = data.get('photo_step_message_id')
        if photo_step_message_id:
            try:
                await callback.bot.edit_message_reply_markup(
                    chat_id=callback.message.chat.id,
                    message_id=photo_step_message_id,
                    reply_markup=None
                )
            except Exception:
                pass
        
        await callback.message.answer(f"✅ Загружено фото: {len(photos)}/4")
    
    await ask_phone(callback.message, state)
    await callback.answer()


@router.message(BusinessCreationStates.uploading_images)
async def handle_non_photo(message: Message, state: FSMContext):
    """Handle non-photo messages during image upload."""
    if message.text and message.text in MENU_BUTTON_TEXTS:
        await state.clear()
        await message.answer("❌ Сначала завершите загрузку фотографий или нажмите 'Пропустить'")
        return
    
    await message.answer("❌ Пожалуйста, отправьте фотографию или нажмите 'Пропустить'")


async def ask_phone(message: Message, state: FSMContext):
    """Ask for phone number."""
    await state.set_state(BusinessCreationStates.entering_phone)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭️ Пропустить", callback_data="skip_phone")],
    ])
    
    await message.answer(
        "📝 <b>Шаг 5/5: Контактный телефон</b>\n\n"
        "Введите контактный телефон для связи с клиентами:\n\n"
        "📱 <b>Примеры формата:</b>\n"
        "• +7 (999) 123-45-67\n"
        "• 8 999 123 45 67\n"
        "• 79991234567\n"
        "• +1 234 567 8900\n\n"
        "Или нажмите кнопку ниже, чтобы пропустить:",
        reply_markup=keyboard
    )


@router.callback_query(F.data == "skip_phone", BusinessCreationStates.entering_phone)
async def skip_phone_callback(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Skip phone via button."""
    await state.update_data(phone=None, phone_skipped=True)
    await callback.message.answer("⏭️ Телефон пропущен")
    # Call continuation logic directly
    await continue_after_phone(callback.message, state, session)
    await callback.answer()


@router.message(BusinessCreationStates.entering_phone, F.text == "/skip")
async def skip_phone_text(message: Message, state: FSMContext, session: AsyncSession):
    """Skip phone via /skip command (backward compatibility)."""
    await state.update_data(phone=None, phone_skipped=True)
    await message.answer("⏭️ Телефон пропущен")
    # Call continuation logic directly
    await continue_after_phone(message, state, session)


@router.message(BusinessCreationStates.entering_phone)
async def receive_phone(message: Message, state: FSMContext, session: AsyncSession):
    """Receive phone number."""
    # Check if it's a menu button
    if message.text and message.text in MENU_BUTTON_TEXTS:
        await state.clear()
        return
    
    phone = message.text.strip()
    
    # Validate phone
    is_valid, result = validate_and_format_phone(phone)
    
    if not is_valid:
        await message.answer(
            f"❌ <b>Неверный формат телефона</b>\n\n"
            f"Ошибка: {result}\n\n"
            "📱 <b>Примеры правильного формата:</b>\n"
            "• +7 (999) 123-45-67\n"
            "• 8 999 123 45 67\n"
            "• 79991234567\n"
            "• +1 234 567 8900\n\n"
            "Попробуйте еще раз или нажмите кнопку 'Пропустить'."
        )
        return
    
    # Save formatted phone
    formatted_phone = result
    await state.update_data(phone=formatted_phone)
    
    # Show confirmation
    await message.answer(
        f"✅ Телефон сохранен: <code>{formatted_phone}</code>"
    )
    
    # Continue to next step
    await continue_after_phone(message, state, session)


async def continue_after_phone(message: Message, state: FSMContext, session: AsyncSession):
    """Continue business creation after phone input."""
    # Check if this is first business or not
    result = await session.execute(
        select(BusinessOwner).where(BusinessOwner.telegram_id == message.from_user.id)
    )
    owner = result.scalar_one_or_none()
    
    if owner:
        result = await session.execute(
            select(Business).where(
                Business.owner_id == owner.id,
                Business.is_active == True
            )
        )
        existing_businesses = result.scalars().all()
        
        # If there are existing businesses, use PREMIUM plan automatically
        if existing_businesses:
            # Get subscription of first business to verify PREMIUM
            result = await session.execute(
                select(Subscription).where(Subscription.business_id == existing_businesses[0].id)
            )
            subscription = result.scalar_one_or_none()
            
            if subscription and subscription.plan == SubscriptionPlan.PREMIUM:
                # Create business automatically with PREMIUM
                await create_premium_business(message, state, session, owner)
                return
    
    # First business - show plan selection
    await choose_plan(message, state)


async def create_premium_business(message: Message, state: FSMContext, session: AsyncSession, owner: BusinessOwner):
    """Create business with PREMIUM plan for existing PREMIUM customers."""
    await state.update_data(plan="PREMIUM")
    
    data = await state.get_data()
    
    # Prepare images data
    photos = data.get('uploaded_photos', [])
    images_data = {'photo_ids': photos} if photos else None
    
    business = Business(
        owner_id=owner.id,
        name=data['name'],
        slug=data['slug'],
        description=data.get('description'),
        phone=data.get('phone'),
        category=data.get('template', 'other'),
        images=images_data,
        status=BusinessStatus.ACTIVE,
        is_active=True
    )
    session.add(business)
    await session.flush()
    
    # Create subscription with PREMIUM
    new_subscription = Subscription(
        business_id=business.id,
        plan=SubscriptionPlan.PREMIUM,
        status=SubscriptionStatus.ACTIVE,
        amount=1999.0,
        trial_end=None,
        current_period_end=datetime.utcnow() + timedelta(days=30)
    )
    session.add(new_subscription)
    
    # Add template services
    await add_template_services(session, business.id, data.get('template'))
    
    await session.commit()
    await state.clear()
    
    # Set as current business
    await state.update_data(current_business_id=business.id)
    
    # Generate links
    bot_username = (await message.bot.me()).username
    https_link = f"https://t.me/{bot_username}?start=biz_{business.slug}"
    
    text = (
        "🎉 <b>Новый бизнес создан!</b>\n\n"
        f"<b>Название:</b> {business.name}\n"
        f"<b>Тариф:</b> PREMIUM (общий для всех бизнесов)\n\n"
        "🔗 <b>Ссылка для клиентов:</b>\n"
        f"<code>{https_link}</code>\n\n"
        "✨ Бизнес готов к работе!\n\n"
        "<b>Что дальше?</b>\n"
        "1️⃣ Настройте услуги\n"
        "2️⃣ Поделитесь ссылкой с клиентами"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📤 Поделиться ссылкой", callback_data="share_link")],
        [InlineKeyboardButton(text="🏢 Перейти к управлению", callback_data="goto_dashboard")],
        [InlineKeyboardButton(text="📋 Все мои бизнесы", callback_data="my_businesses")],
    ])
    
    await message.answer(text, reply_markup=keyboard)


async def choose_plan(message: Message, state: FSMContext):
    """Ask to choose subscription plan."""
    await state.set_state(BusinessCreationStates.choosing_plan)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🆓 FREE - Бесплатно", callback_data="plan_FREE")],
        [InlineKeyboardButton(text="⭐️ BASIC - 599₽/мес (14 дней бесплатно)", callback_data="plan_BASIC")],
        [InlineKeyboardButton(text="💎 PREMIUM - 999₽/мес (14 дней бесплатно)", callback_data="plan_PREMIUM")],
    ])
    
    await message.answer(
        "✅ <b>Информация собрана!</b>\n\n"
        "💎 <b>Выбор тарифа</b>\n\n"
        "🆓 <b>FREE</b>\n"
        "• 3 услуги\n"
        "• 20 записей/месяц\n\n"
        "⭐️ <b>BASIC (599₽/мес)</b>\n"
        "• До 12 услуг\n"
        "• До 6 работников\n"
        "• Неограниченные записи\n"
        "• Аналитика\n\n"
        "💎 <b>PREMIUM (999₽/мес)</b>\n"
        "• Неограниченно услуг и работников\n"
        "• Интернет-магазин\n"
        "• Уведомления клиентам\n"
        "• CRM + AI\n"
        "• До 10 бизнесов\n\n"
        "Выберите тариф:",
        reply_markup=keyboard
    )


async def add_template_services(session: AsyncSession, business_id: int, template: str):
    """Add template services to business."""
    if template == 'beauty':
        services = [
            Service(business_id=business_id, name="Стрижка женская", duration=60, price=1500, sort_order=1),
            Service(business_id=business_id, name="Стрижка мужская", duration=30, price=800, sort_order=2),
            Service(business_id=business_id, name="Окрашивание", duration=120, price=3000, sort_order=3),
            Service(business_id=business_id, name="Маникюр", duration=90, price=1200, sort_order=4),
        ]
        for service in services:
            session.add(service)
    elif template == 'fitness':
        services = [
            Service(business_id=business_id, name="Персональная тренировка", duration=60, price=2000, sort_order=1),
            Service(business_id=business_id, name="Групповое занятие", duration=60, price=800, sort_order=2),
        ]
        for service in services:
            session.add(service)


@router.callback_query(F.data.startswith("plan_"))
async def confirm_business_creation(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Confirm and create business."""
    # Check if we're in the right state
    current_state = await state.get_state()
    if current_state != BusinessCreationStates.choosing_plan:
        # Set state if not set
        await state.set_state(BusinessCreationStates.choosing_plan)
    
    plan = callback.data.replace("plan_", "")
    await state.update_data(plan=plan)
    
    data = await state.get_data()
    
    # Validate required data
    if 'name' not in data:
        await callback.answer("❌ Ошибка: название не найдено", show_alert=True)
        await state.clear()
        return
    
    # Get owner
    result = await session.execute(
        select(BusinessOwner).where(BusinessOwner.telegram_id == callback.from_user.id)
    )
    owner = result.scalar_one_or_none()
    
    if not owner:
        await callback.answer("❌ Ошибка: владелец не найден", show_alert=True)
        return
    
    # Create business
    # Prepare images data
    photos = data.get('uploaded_photos', [])
    images_data = {'photo_ids': photos} if photos else None
    
    business = Business(
        owner_id=owner.id,
        name=data['name'],
        slug=data['slug'],
        description=data.get('description'),
        phone=data.get('phone'),
        category=data.get('template', 'other'),
        images=images_data,
        status=BusinessStatus.ACTIVE,
        is_active=True
    )
    session.add(business)
    await session.flush()
    
    # Create subscription
    trial_days = 14 if plan != "FREE" else 0
    subscription = Subscription(
        business_id=business.id,
        plan=SubscriptionPlan[plan],
        status=SubscriptionStatus.TRIAL if trial_days > 0 else SubscriptionStatus.ACTIVE,
        amount=0.0 if plan == "FREE" else (599.0 if plan == "BASIC" else 999.0),
        trial_end=datetime.utcnow() + timedelta(days=trial_days) if trial_days > 0 else None,
        current_period_end=datetime.utcnow() + timedelta(days=30)
    )
    session.add(subscription)
    
    # Add template services
    await add_template_services(session, business.id, data.get('template'))
    
    await session.commit()
    
    # Generate links
    bot_username = (await callback.message.bot.me()).username
    https_link = f"https://t.me/{bot_username}?start=biz_{business.slug}"
    tg_link = f"tg://resolve?domain={bot_username}&start=biz_{business.slug}"
    
    # Save current business ID to state before clearing
    await state.update_data(current_business_id=business.id)
    await state.clear()
    # Restore business ID after clear
    await state.update_data(current_business_id=business.id)
    
    text = (
        "🎉 <b>Поздравляем! Ваш бизнес создан!</b>\n\n"
        f"<b>Название:</b> {business.name}\n"
        f"<b>Тариф:</b> {plan}\n"
    )
    
    if trial_days > 0:
        text += f"<b>Пробный период:</b> {trial_days} дней\n\n"
    
    text += (
        "🔗 <b>Ссылки для ваших клиентов:</b>\n\n"
        "📱 Универсальная (работает везде):\n"
        f"<code>{https_link}</code>\n\n"
        "💬 Для приложения Telegram:\n"
        f"<code>{tg_link}</code>\n\n"
        "✨ При клике на ссылку с телефона автоматически откроется приложение Telegram!\n\n"
        "<b>Что дальше?</b>\n"
        "1️⃣ Настройте услуги (📋 Услуги)\n"
        "2️⃣ Настройте рабочее время (⚙️ Настройки)\n"
        "3️⃣ Поделитесь ссылкой с клиентами (📤 Поделиться)"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📤 Поделиться ссылкой", callback_data="share_link")],
        [InlineKeyboardButton(text="🏢 Перейти к управлению", callback_data="goto_dashboard")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer("✅ Бизнес создан!")

