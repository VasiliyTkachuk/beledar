"""Business settings handlers."""
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import Business, BusinessStatus, BusinessOwner
from states import BusinessManagementStates
from .helpers import get_current_business, get_html_help_text
from .constants import MENU_BUTTON_TEXTS, TEMPLATE_NAMES

router = Router()


@router.callback_query(F.data == "business_settings")
async def business_settings(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show business settings."""
    await state.clear()  # Clear any active FSM state
    
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    # Russify category
    category_display = TEMPLATE_NAMES.get(business.category, business.category or "Не указана")
    
    # Status with emoji
    status_display = "✔️ Активен" if business.status.value == "active" else "❌ Неактивен"
    
    # Count images
    images_count = len(business.images.get('photo_ids', [])) if business.images else 0
    
    text = (
        f"⚙️ <b>Настройки: {business.name}</b>\n\n"
        f"<b>Название:</b> {business.name}\n"
    )
    
    if business.description:
        text += f"<b>Описание:</b> {business.description[:100]}{'...' if len(business.description) > 100 else ''}\n"
    
    if business.phone:
        text += f"<b>Телефон:</b> {business.phone}\n"
    
    text += f"\n<b>Категория:</b> {category_display}\n"
    text += f"<b>Статус:</b> {status_display}\n"
    text += f"<b>Фотографий:</b> {images_count}/4\n"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📝 Изменить название", callback_data="edit_business_name")],
        [InlineKeyboardButton(text="📄 Изменить описание", callback_data="edit_business_description")],
        [InlineKeyboardButton(text="📞 Изменить телефон", callback_data="edit_business_phone")],
        [InlineKeyboardButton(text="📸 Управление фотографиями", callback_data="manage_business_photos")],
        [InlineKeyboardButton(text="🗑 Удалить бизнес", callback_data="delete_business_menu")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "edit_business_name")
async def edit_business_name_start(callback: CallbackQuery, state: FSMContext):
    """Start editing business name."""
    await state.set_state(BusinessManagementStates.editing_info)
    await state.update_data(editing_field="name")
    
    await callback.message.edit_text(
        "📝 <b>Изменение названия</b>\n\n"
        "Введите новое название вашего бизнеса:"
    )
    await callback.answer()


@router.callback_query(F.data == "edit_business_description")
async def edit_business_description_start(callback: CallbackQuery, state: FSMContext):
    """Start editing business description."""
    await state.set_state(BusinessManagementStates.editing_info)
    await state.update_data(editing_field="description")
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📖 Шпаргалка по HTML", callback_data="html_help_edit_description")],
    ])
    
    await callback.message.edit_text(
        "📄 <b>Изменение описания</b>\n\n"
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
    await callback.answer()


@router.callback_query(F.data == "html_help_edit_description")
async def show_html_help_edit_description(callback: CallbackQuery):
    """Show HTML formatting help for business description editing."""
    await callback.message.answer(get_html_help_text())
    await callback.answer()


@router.callback_query(F.data == "edit_business_phone")
async def edit_business_phone_start(callback: CallbackQuery, state: FSMContext):
    """Start editing business phone."""
    await state.set_state(BusinessManagementStates.editing_info)
    await state.update_data(editing_field="phone")
    
    await callback.message.edit_text(
        "📞 <b>Изменение телефона</b>\n\n"
        "Введите новый контактный телефон:"
    )
    await callback.answer()


@router.message(BusinessManagementStates.editing_info)
async def save_business_info(message: Message, state: FSMContext, session: AsyncSession):
    """Save edited business info."""
    # Check if it's a menu button
    if message.text and message.text in MENU_BUTTON_TEXTS:
        await state.clear()
        return
    
    data = await state.get_data()
    field = data.get('editing_field')
    new_value = message.text.strip()
    
    # Get owner and business
    owner, business = await get_current_business(session, message.from_user.id, state)
    
    # Update field
    if field == "name":
        business.name = new_value
        field_name = "Название"
    elif field == "description":
        business.description = new_value
        field_name = "Описание"
    elif field == "phone":
        business.phone = new_value
        field_name = "Телефон"
    else:
        await message.answer("❌ Ошибка: неизвестное поле")
        await state.clear()
        return
    
    await session.commit()
    await state.clear()
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚙️ К настройкам", callback_data="business_settings")],
    ])
    
    await message.answer(
        f"✅ <b>{field_name} обновлен!</b>\n\n"
        f"Новое значение: {new_value}",
        reply_markup=keyboard
    )


@router.callback_query(F.data == "manage_business_photos")
async def manage_business_photos(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show business photos management."""
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    # Get existing photos
    photo_ids = business.images.get('photo_ids', []) if business.images else []
    photos_count = len(photo_ids)
    
    text = (
        f"📸 <b>Управление фотографиями</b>\n\n"
        f"Бизнес: {business.name}\n"
        f"Загружено фотографий: {photos_count}/4\n\n"
    )
    
    if photos_count > 0:
        text += "Текущие фотографии:"
    else:
        text += "У вас пока нет фотографий. Добавьте первую!"
    
    keyboard = []
    
    # Show delete buttons for existing photos
    for idx, photo_id in enumerate(photo_ids, 1):
        keyboard.append([
            InlineKeyboardButton(
                text=f"🗑 Удалить фото {idx}",
                callback_data=f"delete_photo_{idx-1}"
            )
        ])
    
    # Add photo button if not at limit
    if photos_count < 4:
        keyboard.append([
            InlineKeyboardButton(text="➕ Добавить фото", callback_data="add_business_photo")
        ])
    
    keyboard.append([
        InlineKeyboardButton(text="🔙 К настройкам", callback_data="business_settings")
    ])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()


@router.callback_query(F.data == "add_business_photo")
async def add_business_photo_start(callback: CallbackQuery, state: FSMContext):
    """Start adding a business photo."""
    await state.set_state(BusinessManagementStates.adding_photo)
    
    await callback.message.edit_text(
        "📸 <b>Добавление фотографии</b>\n\n"
        "Отправьте фотографию вашего бизнеса.\n\n"
        "💡 <i>Совет: используйте качественные фото, чтобы привлечь больше клиентов!</i>"
    )
    await callback.answer()


@router.message(BusinessManagementStates.adding_photo, F.photo)
async def save_business_photo(message: Message, state: FSMContext, session: AsyncSession):
    """Save business photo."""
    # Get owner and business
    owner, business = await get_current_business(session, message.from_user.id, state)
    
    # Get photo file_id (largest size)
    photo_id = message.photo[-1].file_id
    
    # Initialize images dict if needed
    if not business.images:
        business.images = {'photo_ids': []}
    elif 'photo_ids' not in business.images:
        business.images['photo_ids'] = []
    
    # Add photo
    business.images['photo_ids'].append(photo_id)
    
    # Mark as modified for SQLAlchemy to detect change
    from sqlalchemy.orm.attributes import flag_modified
    flag_modified(business, 'images')
    
    await session.commit()
    await state.clear()
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📸 Управление фотографиями", callback_data="manage_business_photos")],
    ])
    
    await message.answer(
        f"✅ <b>Фотография добавлена!</b>\n\n"
        f"Всего фотографий: {len(business.images['photo_ids'])}/4",
        reply_markup=keyboard
    )


@router.message(BusinessManagementStates.adding_photo)
async def invalid_photo_format(message: Message):
    """Handle invalid photo format."""
    await message.answer(
        "❌ <b>Ошибка!</b>\n\n"
        "Пожалуйста, отправьте фотографию (не файл)."
    )


@router.callback_query(F.data.startswith("delete_photo_"))
async def delete_business_photo(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Delete a business photo."""
    # Get photo index
    photo_idx = int(callback.data.split("_")[-1])
    
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    # Remove photo
    if business.images and 'photo_ids' in business.images:
        photo_ids = business.images['photo_ids']
        if 0 <= photo_idx < len(photo_ids):
            removed_photo = photo_ids.pop(photo_idx)
            
            # Mark as modified
            from sqlalchemy.orm.attributes import flag_modified
            flag_modified(business, 'images')
            
            await session.commit()
            
            await callback.answer("✅ Фотография удалена", show_alert=True)
        else:
            await callback.answer("❌ Фотография не найдена", show_alert=True)
    else:
        await callback.answer("❌ Нет фотографий", show_alert=True)
    
    # Return to photo management
    await manage_business_photos(callback, session, state)


@router.callback_query(F.data == "delete_business_menu")
async def delete_business_menu(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show business deletion confirmation menu."""
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    text = (
        f"🗑 <b>Удаление бизнеса</b>\n\n"
        f"⚠️ <b>ВНИМАНИЕ!</b> Вы собираетесь удалить бизнес:\n\n"
        f"<b>{business.name}</b>\n\n"
        f"Будут удалены:\n"
        f"• Все услуги\n"
        f"• Все записи клиентов\n"
        f"• Вся статистика\n"
        f"• Все настройки\n\n"
        f"❗️ <b>Это действие нельзя отменить!</b>\n\n"
        f"Вы уверены?"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, удалить", callback_data="confirm_delete_business")],
        [InlineKeyboardButton(text="❌ Нет, отменить", callback_data="business_settings")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "confirm_delete_business")
async def confirm_delete_business(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Confirm and delete business."""
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    business_name = business.name
    
    # Soft delete - set status to deleted
    business.status = BusinessStatus.DELETED
    
    await session.commit()
    await state.clear()
    
    # Clear current business from state
    await state.update_data(current_business_id=None)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 В главное меню", callback_data="goto_dashboard")],
    ])
    
    await callback.message.edit_text(
        f"✅ <b>Бизнес удален</b>\n\n"
        f"Бизнес <b>{business_name}</b> успешно удален.\n\n"
        f"Вы можете создать новый бизнес в любое время.",
        reply_markup=keyboard
    )
    await callback.answer()

