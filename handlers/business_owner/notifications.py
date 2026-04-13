"""Notifications management handlers for business owners."""
from datetime import datetime, timedelta
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from database.models import Notification, EndUser
from states import NotificationManagementStates
from .helpers import get_current_business, get_create_business_keyboard
from .limits import check_notification_limit

router = Router()

# Maximum notifications per day
MAX_NOTIFICATIONS_PER_DAY = 3


@router.message(F.text == "📢 Уведомления")
async def show_notifications_menu(message: Message, session: AsyncSession, state: FSMContext):
    """Show notifications management menu."""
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
    
    # Check if notifications are available for this plan
    can_use, limit_message = await check_notification_limit(session, business.id)
    
    if not can_use:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬆️ Улучшить до PREMIUM", callback_data="upgrade_to_PREMIUM")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")],
        ])
        await message.answer(limit_message, reply_markup=keyboard)
        return
    
    # Get stats
    total_notifications = await session.scalar(
        select(func.count(Notification.id)).where(Notification.business_id == business.id)
    )
    
    sent_notifications = await session.scalar(
        select(func.count(Notification.id)).where(
            Notification.business_id == business.id,
            Notification.is_sent == True
        )
    )
    
    # Check today's limit
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0)
    today_sent = await session.scalar(
        select(func.count(Notification.id)).where(
            Notification.business_id == business.id,
            Notification.is_sent == True,
            Notification.sent_at >= today_start
        )
    )
    
    clients_count = await session.scalar(
        select(func.count(EndUser.id)).where(EndUser.business_id == business.id)
    )
    
    text = (
        f"📢 <b>Управление уведомлениями</b>\n\n"
        f"<b>Бизнес:</b> {business.name}\n\n"
        f"📋 <b>Всего уведомлений:</b> {total_notifications}\n"
        f"✅ <b>Отправлено:</b> {sent_notifications}\n"
        f"📊 <b>Сегодня отправлено:</b> {today_sent}/{MAX_NOTIFICATIONS_PER_DAY}\n"
        f"👥 <b>Ваших клиентов:</b> {clients_count}\n\n"
    )
    
    if today_sent >= MAX_NOTIFICATIONS_PER_DAY:
        text += "⚠️ <i>Лимит на сегодня достигнут</i>\n\n"
    
    text += "Выберите действие:"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Список уведомлений", callback_data="notifications_list")],
        [InlineKeyboardButton(text="➕ Создать уведомление", callback_data="create_notification")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")],
    ])
    
    await message.answer(text, reply_markup=keyboard)


@router.callback_query(F.data == "manage_notifications")
async def show_notifications_menu_callback(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show notifications management menu (callback version)."""
    await state.clear()
    
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get stats (same as above)
    total_notifications = await session.scalar(
        select(func.count(Notification.id)).where(Notification.business_id == business.id)
    )
    
    sent_notifications = await session.scalar(
        select(func.count(Notification.id)).where(
            Notification.business_id == business.id,
            Notification.is_sent == True
        )
    )
    
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0)
    today_sent = await session.scalar(
        select(func.count(Notification.id)).where(
            Notification.business_id == business.id,
            Notification.is_sent == True,
            Notification.sent_at >= today_start
        )
    )
    
    clients_count = await session.scalar(
        select(func.count(EndUser.id)).where(EndUser.business_id == business.id)
    )
    
    text = (
        f"📢 <b>Управление уведомлениями</b>\n\n"
        f"<b>Бизнес:</b> {business.name}\n\n"
        f"📋 <b>Всего уведомлений:</b> {total_notifications}\n"
        f"✅ <b>Отправлено:</b> {sent_notifications}\n"
        f"📊 <b>Сегодня отправлено:</b> {today_sent}/{MAX_NOTIFICATIONS_PER_DAY}\n"
        f"👥 <b>Ваших клиентов:</b> {clients_count}\n\n"
    )
    
    if today_sent >= MAX_NOTIFICATIONS_PER_DAY:
        text += "⚠️ <i>Лимит на сегодня достигнут</i>\n\n"
    
    text += "Выберите действие:"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Список уведомлений", callback_data="notifications_list")],
        [InlineKeyboardButton(text="➕ Создать уведомление", callback_data="create_notification")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")],
    ])
    
    # Try to edit, if fails (message has photo), delete and send new
    try:
        await callback.message.edit_text(text, reply_markup=keyboard)
    except:
        try:
            await callback.message.delete()
        except:
            pass
        await callback.bot.send_message(callback.from_user.id, text, reply_markup=keyboard)
    
    await callback.answer()


@router.callback_query(F.data == "notifications_list")
async def show_notifications_list(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show list of notifications."""
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get notifications
    result = await session.execute(
        select(Notification).where(
            Notification.business_id == business.id
        ).order_by(Notification.created_at.desc())
    )
    notifications = result.scalars().all()
    
    if not notifications:
        text = (
            f"📢 <b>Уведомления</b>\n\n"
            f"<b>Бизнес:</b> {business.name}\n\n"
            "У вас пока нет уведомлений.\n\n"
            "Создайте первое уведомление для ваших клиентов!"
        )
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="➕ Создать уведомление", callback_data="create_notification")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="manage_notifications")],
        ])
        
        # Delete message and send new one (to handle messages with photos)
        try:
            await callback.message.delete()
        except:
            pass
        
        await callback.bot.send_message(
            callback.from_user.id,
            text,
            reply_markup=keyboard
        )
        await callback.answer()
        return
    
    text = (
        f"📢 <b>Список уведомлений</b>\n\n"
        f"<b>Бизнес:</b> {business.name}\n"
        f"Всего: {len(notifications)}\n\n"
        "Выберите уведомление для просмотра:"
    )
    
    keyboard = []
    for notification in notifications:
        status = "✅" if notification.is_sent else "📝"
        recipients = f" ({notification.recipients_count} клиентов)" if notification.is_sent else ""
        
        keyboard.append([
            InlineKeyboardButton(
                text=f"{status} {notification.title}{recipients}",
                callback_data=f"view_notification_{notification.id}"
            )
        ])
    
    keyboard.append([InlineKeyboardButton(text="➕ Создать новое", callback_data="create_notification")])
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="manage_notifications")])
    
    # Delete message and send new one (to handle messages with photos)
    try:
        await callback.message.delete()
    except:
        pass
    
    await callback.bot.send_message(
        callback.from_user.id,
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("view_notification_"))
async def view_notification(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """View notification details."""
    notification_id = int(callback.data.replace("view_notification_", ""))
    
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get notification
    result = await session.execute(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.business_id == business.id
        )
    )
    notification = result.scalar_one_or_none()
    
    if not notification:
        await callback.answer("❌ Уведомление не найдено", show_alert=True)
        return
    
    # Format notification preview
    status = "✅ Отправлено" if notification.is_sent else "📝 Черновик"
    
    text = (
        f"📢 <b>{notification.title}</b>\n\n"
        f"<b>Статус:</b> {status}\n"
    )
    
    if notification.is_sent:
        text += f"<b>Отправлено:</b> {notification.sent_at.strftime('%d.%m.%Y %H:%M')}\n"
        text += f"<b>Получили:</b> {notification.recipients_count} клиентов\n"
    
    text += f"\n<b>Сообщение:</b>\n{notification.message}\n"
    text += f"\n<i>Создано: {notification.created_at.strftime('%d.%m.%Y %H:%M')}</i>"
    
    # Build keyboard
    keyboard = []
    
    if not notification.is_sent:
        keyboard.append([InlineKeyboardButton(text="📤 Отправить клиентам", callback_data=f"send_notification_{notification_id}")])
        keyboard.append([InlineKeyboardButton(text="✏️ Редактировать", callback_data=f"edit_notification_{notification_id}")])
    
    keyboard.append([InlineKeyboardButton(text="🗑 Удалить", callback_data=f"delete_notification_confirm_{notification_id}")])
    keyboard.append([InlineKeyboardButton(text="🔙 К списку", callback_data="notifications_list")])
    
    # Send with photo if exists
    if notification.photo_id:
        try:
            await callback.message.delete()
            await callback.bot.send_photo(
                callback.from_user.id,
                photo=notification.photo_id,
                caption=text,
                reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
            )
        except:
            await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    else:
        await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    
    await callback.answer()


# ============= EDIT NOTIFICATION =============

@router.callback_query(F.data.startswith("edit_notification_"))
async def edit_notification_menu(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show edit notification menu."""
    notification_id = int(callback.data.replace("edit_notification_", ""))
    
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get notification
    result = await session.execute(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.business_id == business.id
        )
    )
    notification = result.scalar_one_or_none()
    
    if not notification:
        await callback.answer("❌ Уведомление не найдено", show_alert=True)
        return
    
    if notification.is_sent:
        await callback.answer("⚠️ Нельзя редактировать отправленное уведомление", show_alert=True)
        return
    
    text = (
        f"✏️ <b>Редактирование уведомления</b>\n\n"
        f"<b>Текущий заголовок:</b> {notification.title}\n\n"
        f"<b>Текущее сообщение:</b>\n{notification.message}\n\n"
        "Что вы хотите изменить?"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📝 Изменить заголовок", callback_data=f"edit_notif_title_{notification_id}")],
        [InlineKeyboardButton(text="✉️ Изменить сообщение", callback_data=f"edit_notif_message_{notification_id}")],
        [InlineKeyboardButton(text="🖼 Изменить фото", callback_data=f"edit_notif_photo_{notification_id}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data=f"view_notification_{notification_id}")],
    ])
    
    # Delete message and send new one (to handle messages with photos)
    try:
        await callback.message.delete()
    except:
        pass
    
    await callback.bot.send_message(
        callback.from_user.id,
        text,
        reply_markup=keyboard
    )
    await callback.answer()


@router.callback_query(F.data.startswith("edit_notif_title_"))
async def start_edit_notification_title(callback: CallbackQuery, state: FSMContext):
    """Start editing notification title."""
    notification_id = int(callback.data.replace("edit_notif_title_", ""))
    
    await state.update_data(editing_notification_id=notification_id)
    await state.set_state(NotificationManagementStates.editing_title)
    
    text = (
        "✏️ <b>Редактирование заголовка</b>\n\n"
        "Введите новый заголовок уведомления:"
    )
    
    try:
        await callback.message.delete()
    except:
        pass
    
    await callback.bot.send_message(callback.from_user.id, text)
    await callback.answer()


@router.message(NotificationManagementStates.editing_title)
async def receive_edited_title(message: Message, state: FSMContext, session: AsyncSession):
    """Receive edited notification title."""
    title = message.text.strip()
    
    if len(title) < 3:
        await message.answer("❌ Заголовок должен быть не менее 3 символов. Попробуйте еще раз:")
        return
    
    if len(title) > 255:
        await message.answer("❌ Заголовок слишком длинный (максимум 255 символов). Попробуйте еще раз:")
        return
    
    data = await state.get_data()
    notification_id = data.get('editing_notification_id')
    
    # Update notification
    result = await session.execute(
        select(Notification).where(Notification.id == notification_id)
    )
    notification = result.scalar_one_or_none()
    
    if notification:
        notification.title = title
        await session.commit()
        
        await state.clear()
        
        await message.answer(
            "✅ Заголовок успешно обновлен!",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="👁 Посмотреть", callback_data=f"view_notification_{notification_id}")],
                [InlineKeyboardButton(text="📋 К списку", callback_data="notifications_list")],
            ])
        )
    else:
        await message.answer("❌ Ошибка обновления")
        await state.clear()


@router.callback_query(F.data.startswith("edit_notif_message_"))
async def start_edit_notification_message(callback: CallbackQuery, state: FSMContext):
    """Start editing notification message."""
    notification_id = int(callback.data.replace("edit_notif_message_", ""))
    
    await state.update_data(editing_notification_id=notification_id)
    await state.set_state(NotificationManagementStates.editing_message)
    
    text = (
        "✏️ <b>Редактирование сообщения</b>\n\n"
        "Введите новый текст уведомления:\n\n"
        "💡 <b>Вы можете использовать форматирование:</b>\n"
        "• <b>Жирный текст:</b> <code>&lt;b&gt;текст&lt;/b&gt;</code>\n"
        "• <i>Курсив:</i> <code>&lt;i&gt;текст&lt;/i&gt;</code>\n"
        "• <u>Подчеркнутый:</u> <code>&lt;u&gt;текст&lt;/u&gt;</code>\n"
        "• Эмодзи: 😊 🎉 ✨"
    )
    
    try:
        await callback.message.delete()
    except:
        pass
    
    await callback.bot.send_message(callback.from_user.id, text)
    await callback.answer()


@router.message(NotificationManagementStates.editing_message)
async def receive_edited_message(message: Message, state: FSMContext, session: AsyncSession):
    """Receive edited notification message."""
    msg_text = message.text.strip()
    
    if len(msg_text) < 10:
        await message.answer("❌ Сообщение слишком короткое (минимум 10 символов). Попробуйте еще раз:")
        return
    
    if len(msg_text) > 4000:
        await message.answer("❌ Сообщение слишком длинное (максимум 4000 символов). Попробуйте еще раз:")
        return
    
    data = await state.get_data()
    notification_id = data.get('editing_notification_id')
    
    # Update notification
    result = await session.execute(
        select(Notification).where(Notification.id == notification_id)
    )
    notification = result.scalar_one_or_none()
    
    if notification:
        notification.message = msg_text
        await session.commit()
        
        await state.clear()
        
        await message.answer(
            "✅ Сообщение успешно обновлено!",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="👁 Посмотреть", callback_data=f"view_notification_{notification_id}")],
                [InlineKeyboardButton(text="📋 К списку", callback_data="notifications_list")],
            ])
        )
    else:
        await message.answer("❌ Ошибка обновления")
        await state.clear()


@router.callback_query(F.data.startswith("edit_notif_photo_"))
async def start_edit_notification_photo(callback: CallbackQuery, state: FSMContext):
    """Start editing notification photo."""
    notification_id = int(callback.data.replace("edit_notif_photo_", ""))
    
    await state.update_data(editing_notification_id=notification_id)
    await state.set_state(NotificationManagementStates.editing_photo)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🗑 Удалить фото", callback_data=f"remove_notif_photo_{notification_id}")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data=f"edit_notification_{notification_id}")],
    ])
    
    text = (
        "✏️ <b>Редактирование фото</b>\n\n"
        "Отправьте новое фото для уведомления\n"
        "или удалите существующее:"
    )
    
    try:
        await callback.message.delete()
    except:
        pass
    
    await callback.bot.send_message(callback.from_user.id, text, reply_markup=keyboard)
    await callback.answer()


@router.message(NotificationManagementStates.editing_photo, F.photo)
async def receive_edited_photo(message: Message, state: FSMContext, session: AsyncSession):
    """Receive edited notification photo."""
    photo = message.photo[-1]
    photo_id = photo.file_id
    
    data = await state.get_data()
    notification_id = data.get('editing_notification_id')
    
    # Update notification
    result = await session.execute(
        select(Notification).where(Notification.id == notification_id)
    )
    notification = result.scalar_one_or_none()
    
    if notification:
        notification.photo_id = photo_id
        await session.commit()
        
        await state.clear()
        
        await message.answer(
            "✅ Фото успешно обновлено!",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="👁 Посмотреть", callback_data=f"view_notification_{notification_id}")],
                [InlineKeyboardButton(text="📋 К списку", callback_data="notifications_list")],
            ])
        )
    else:
        await message.answer("❌ Ошибка обновления")
        await state.clear()


@router.message(NotificationManagementStates.editing_photo)
async def invalid_photo_edit(message: Message):
    """Handle invalid photo input."""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отмена", callback_data="notifications_list")]
    ])
    
    await message.answer(
        "❌ Пожалуйста, отправьте фото или используйте кнопки ниже.",
        reply_markup=keyboard
    )


@router.callback_query(F.data.startswith("remove_notif_photo_"))
async def remove_notification_photo(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Remove notification photo."""
    notification_id = int(callback.data.replace("remove_notif_photo_", ""))
    
    # Update notification
    result = await session.execute(
        select(Notification).where(Notification.id == notification_id)
    )
    notification = result.scalar_one_or_none()
    
    if notification:
        notification.photo_id = None
        await session.commit()
        
        await state.clear()
        
        await callback.message.edit_text(
            "✅ Фото успешно удалено!",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="👁 Посмотреть", callback_data=f"view_notification_{notification_id}")],
                [InlineKeyboardButton(text="📋 К списку", callback_data="notifications_list")],
            ])
        )
    else:
        await callback.answer("❌ Ошибка обновления", show_alert=True)
    
    await callback.answer()


# ============= CREATE NOTIFICATION =============

@router.callback_query(F.data == "create_notification")
async def start_create_notification(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Start creating new notification."""
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Check today's limit
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0)
    today_sent = await session.scalar(
        select(func.count(Notification.id)).where(
            Notification.business_id == business.id,
            Notification.is_sent == True,
            Notification.sent_at >= today_start
        )
    )
    
    if today_sent >= MAX_NOTIFICATIONS_PER_DAY:
        await callback.answer(
            f"⚠️ Вы достигли дневного лимита ({MAX_NOTIFICATIONS_PER_DAY} уведомлений в день). Попробуйте завтра.",
            show_alert=True
        )
        return
    
    await state.update_data(business_id=business.id)
    await state.set_state(NotificationManagementStates.entering_title)
    
    text = (
        "➕ <b>Создание уведомления</b>\n\n"
        "Шаг 1 из 3\n\n"
        "Введите заголовок уведомления:\n\n"
        "<i>Например: Новая акция!, Важное объявление, Новинки</i>"
    )
    
    # Delete message and send new one (to handle messages with photos)
    try:
        await callback.message.delete()
    except:
        pass
    
    await callback.bot.send_message(callback.from_user.id, text)
    await callback.answer()


@router.message(NotificationManagementStates.entering_title)
async def receive_notification_title(message: Message, state: FSMContext):
    """Receive notification title."""
    title = message.text.strip()
    
    if len(title) < 3:
        await message.answer("❌ Заголовок должен быть не менее 3 символов. Попробуйте еще раз:")
        return
    
    if len(title) > 255:
        await message.answer("❌ Заголовок слишком длинный (максимум 255 символов). Попробуйте еще раз:")
        return
    
    await state.update_data(title=title)
    await state.set_state(NotificationManagementStates.entering_message)
    
    text = (
        "✅ Заголовок сохранен!\n\n"
        "Шаг 2 из 3\n\n"
        "Теперь введите текст уведомления:\n\n"
        "💡 <b>Вы можете использовать форматирование:</b>\n"
        "• <b>Жирный текст:</b> <code>&lt;b&gt;текст&lt;/b&gt;</code>\n"
        "• <i>Курсив:</i> <code>&lt;i&gt;текст&lt;/i&gt;</code>\n"
        "• <u>Подчеркнутый:</u> <code>&lt;u&gt;текст&lt;/u&gt;</code>\n"
        "• <code>Моноширинный:</code> <code>&lt;code&gt;текст&lt;/code&gt;</code>\n"
        "• Эмодзи: просто вставьте 😊 🎉 ✨\n\n"
        "<i>Пример:\n"
        "&lt;b&gt;🎉 Акция!&lt;/b&gt;\n"
        "Скидка &lt;u&gt;20%&lt;/u&gt; на все услуги!\n"
        "&lt;i&gt;До конца недели&lt;/i&gt;</i>"
    )
    
    await message.answer(text)


@router.message(NotificationManagementStates.entering_message)
async def receive_notification_message(message: Message, state: FSMContext):
    """Receive notification message."""
    msg_text = message.text.strip()
    
    if len(msg_text) < 10:
        await message.answer("❌ Сообщение слишком короткое (минимум 10 символов). Попробуйте еще раз:")
        return
    
    if len(msg_text) > 4000:
        await message.answer("❌ Сообщение слишком длинное (максимум 4000 символов). Попробуйте еще раз:")
        return
    
    await state.update_data(message=msg_text)
    await state.set_state(NotificationManagementStates.uploading_photo)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭ Пропустить", callback_data="skip_notification_photo")]
    ])
    
    await message.answer(
        "✅ Текст сохранен!\n\n"
        "Шаг 3 из 3\n\n"
        "Загрузите фото для уведомления (опционально):\n\n"
        "<i>Отправьте одно изображение</i>",
        reply_markup=keyboard
    )


@router.callback_query(F.data == "skip_notification_photo", NotificationManagementStates.uploading_photo)
async def skip_notification_photo(callback: CallbackQuery, state: FSMContext):
    """Skip notification photo."""
    await state.update_data(photo_id=None)
    
    # Show preview
    data = await state.get_data()
    
    text = (
        "📋 <b>Предпросмотр уведомления:</b>\n\n"
        f"<b>Заголовок:</b> {data['title']}\n\n"
        f"{data['message']}"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Сохранить", callback_data="confirm_create_notification")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_create_notification")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.message(NotificationManagementStates.uploading_photo, F.photo)
async def receive_notification_photo(message: Message, state: FSMContext):
    """Receive notification photo."""
    photo = message.photo[-1]
    photo_id = photo.file_id
    
    await state.update_data(photo_id=photo_id)
    
    # Show preview
    data = await state.get_data()
    
    text = (
        "📋 <b>Предпросмотр уведомления:</b>\n\n"
        f"<b>Заголовок:</b> {data['title']}\n\n"
        f"{data['message']}"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Сохранить", callback_data="confirm_create_notification")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_create_notification")],
    ])
    
    try:
        await message.answer_photo(
            photo=photo_id,
            caption=text,
            reply_markup=keyboard
        )
    except:
        await message.answer(text, reply_markup=keyboard)


@router.message(NotificationManagementStates.uploading_photo)
async def invalid_notification_photo(message: Message):
    """Handle invalid photo."""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭ Пропустить", callback_data="skip_notification_photo")]
    ])
    
    await message.answer(
        "❌ Пожалуйста, отправьте фото или нажмите кнопку, чтобы пропустить.",
        reply_markup=keyboard
    )


@router.callback_query(F.data == "confirm_create_notification")
async def confirm_create_notification(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Confirm and create notification."""
    data = await state.get_data()
    
    # Create notification
    notification = Notification(
        business_id=data['business_id'],
        title=data['title'],
        message=data['message'],
        photo_id=data.get('photo_id'),
        is_sent=False
    )
    
    session.add(notification)
    await session.commit()
    
    await state.clear()
    
    text = (
        f"✅ <b>Уведомление создано!</b>\n\n"
        f"Заголовок: {notification.title}\n\n"
        "Теперь вы можете отправить его своим клиентам из списка уведомлений."
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 К уведомлениям", callback_data="notifications_list")],
        [InlineKeyboardButton(text="📤 Отправить сейчас", callback_data=f"send_notification_{notification.id}")],
    ])
    
    await callback.message.answer(text, reply_markup=keyboard)


@router.callback_query(F.data == "cancel_create_notification")
async def cancel_create_notification(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Cancel creating notification."""
    await state.clear()
    
    # Delete current message
    try:
        await callback.message.delete()
    except:
        pass
    
    # Show notifications menu
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get stats
    total_notifications = await session.scalar(
        select(func.count(Notification.id)).where(Notification.business_id == business.id)
    )
    
    sent_notifications = await session.scalar(
        select(func.count(Notification.id)).where(
            Notification.business_id == business.id,
            Notification.is_sent == True
        )
    )
    
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0)
    today_sent = await session.scalar(
        select(func.count(Notification.id)).where(
            Notification.business_id == business.id,
            Notification.is_sent == True,
            Notification.sent_at >= today_start
        )
    )
    
    clients_count = await session.scalar(
        select(func.count(EndUser.id)).where(EndUser.business_id == business.id)
    )
    
    text = (
        "❌ Создание уведомления отменено.\n\n"
        f"📢 <b>Управление уведомлениями</b>\n\n"
        f"<b>Бизнес:</b> {business.name}\n\n"
        f"📋 <b>Всего уведомлений:</b> {total_notifications}\n"
        f"✅ <b>Отправлено:</b> {sent_notifications}\n"
        f"📊 <b>Сегодня отправлено:</b> {today_sent}/{MAX_NOTIFICATIONS_PER_DAY}\n"
        f"👥 <b>Ваших клиентов:</b> {clients_count}\n\n"
    )
    
    if today_sent >= MAX_NOTIFICATIONS_PER_DAY:
        text += "⚠️ <i>Лимит на сегодня достигнут</i>\n\n"
    
    text += "Выберите действие:"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Список уведомлений", callback_data="notifications_list")],
        [InlineKeyboardButton(text="➕ Создать уведомление", callback_data="create_notification")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")],
    ])
    
    await callback.bot.send_message(callback.from_user.id, text, reply_markup=keyboard)
    await callback.answer()


# ============= SEND NOTIFICATION =============

@router.callback_query(F.data.startswith("send_notification_"))
async def send_notification_confirm(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Confirm sending notification to clients."""
    notification_id = int(callback.data.replace("send_notification_", ""))
    
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get notification
    result = await session.execute(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.business_id == business.id
        )
    )
    notification = result.scalar_one_or_none()
    
    if not notification:
        await callback.answer("❌ Уведомление не найдено", show_alert=True)
        return
    
    if notification.is_sent:
        await callback.answer("⚠️ Это уведомление уже было отправлено", show_alert=True)
        return
    
    # Check today's limit
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0)
    today_sent = await session.scalar(
        select(func.count(Notification.id)).where(
            Notification.business_id == business.id,
            Notification.is_sent == True,
            Notification.sent_at >= today_start
        )
    )
    
    if today_sent >= MAX_NOTIFICATIONS_PER_DAY:
        await callback.answer(
            f"⚠️ Вы достигли дневного лимита ({MAX_NOTIFICATIONS_PER_DAY} уведомлений в день). Попробуйте завтра.",
            show_alert=True
        )
        return
    
    # Get clients count
    clients_count = await session.scalar(
        select(func.count(EndUser.id)).where(EndUser.business_id == business.id)
    )
    
    if clients_count == 0:
        await callback.answer("⚠️ У вас пока нет клиентов для рассылки", show_alert=True)
        return
    
    text = (
        f"📤 <b>Отправка уведомления</b>\n\n"
        f"<b>Заголовок:</b> {notification.title}\n\n"
        f"Уведомление будет отправлено <b>{clients_count}</b> клиентам вашего бизнеса.\n\n"
        "Продолжить?"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, отправить", callback_data=f"confirm_send_{notification_id}")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data=f"view_notification_{notification_id}")],
    ])
    
    # Delete message and send new one (to handle messages with photos)
    try:
        await callback.message.delete()
    except:
        pass
    
    await callback.bot.send_message(
        callback.from_user.id,
        text,
        reply_markup=keyboard
    )
    await callback.answer()


@router.callback_query(F.data.startswith("confirm_send_"))
async def confirm_send_notification(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Actually send notification to all clients."""
    notification_id = int(callback.data.replace("confirm_send_", ""))
    
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get notification
    result = await session.execute(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.business_id == business.id
        )
    )
    notification = result.scalar_one_or_none()
    
    if not notification or notification.is_sent:
        await callback.answer("❌ Ошибка отправки", show_alert=True)
        return
    
    # Get all clients
    result = await session.execute(
        select(EndUser).where(
            EndUser.business_id == business.id,
            EndUser.is_blocked == False
        )
    )
    clients = result.scalars().all()
    
    # Send notification to all clients
    success_count = 0
    failed_count = 0
    
    text = f"📢 <b>{notification.title}</b>\n\n{notification.message}"
    
    for client in clients:
        try:
            if notification.photo_id:
                await callback.bot.send_photo(
                    client.telegram_id,
                    photo=notification.photo_id,
                    caption=text
                )
            else:
                await callback.bot.send_message(
                    client.telegram_id,
                    text=text
                )
            success_count += 1
        except Exception as e:
            failed_count += 1
    
    # Update notification
    notification.is_sent = True
    notification.sent_at = datetime.utcnow()
    notification.recipients_count = success_count
    await session.commit()
    
    result_text = (
        f"✅ <b>Рассылка завершена!</b>\n\n"
        f"<b>Успешно отправлено:</b> {success_count}\n"
    )
    
    if failed_count > 0:
        result_text += f"<b>Не удалось отправить:</b> {failed_count}\n"
    
    result_text += f"\n<i>Некоторые клиенты могли заблокировать бота</i>"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 К уведомлениям", callback_data="notifications_list")],
        [InlineKeyboardButton(text="🏠 В главное меню", callback_data="manage_notifications")],
    ])
    
    # Delete message and send new one (to handle messages with photos)
    try:
        await callback.message.delete()
    except:
        pass
    
    await callback.bot.send_message(
        callback.from_user.id,
        result_text,
        reply_markup=keyboard
    )
    await callback.answer("✅ Рассылка завершена!", show_alert=True)


# ============= DELETE NOTIFICATION =============

@router.callback_query(F.data.startswith("delete_notification_confirm_"))
async def confirm_delete_notification(callback: CallbackQuery):
    """Confirm notification deletion."""
    notification_id = int(callback.data.replace("delete_notification_confirm_", ""))
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, удалить", callback_data=f"delete_notification_{notification_id}")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data=f"view_notification_{notification_id}")],
    ])
    
    text = (
        "⚠️ <b>Удаление уведомления</b>\n\n"
        "Вы уверены, что хотите удалить это уведомление?\n"
        "Это действие нельзя отменить!"
    )
    
    # Delete message and send new one (to handle messages with photos)
    try:
        await callback.message.delete()
    except:
        pass
    
    await callback.bot.send_message(
        callback.from_user.id,
        text,
        reply_markup=keyboard
    )
    await callback.answer()


@router.callback_query(F.data.startswith("delete_notification_"))
async def delete_notification(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Delete notification."""
    notification_id = int(callback.data.replace("delete_notification_", "").replace("confirm_", ""))
    
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get notification
    result = await session.execute(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.business_id == business.id
        )
    )
    notification = result.scalar_one_or_none()
    
    if not notification:
        await callback.answer("❌ Уведомление не найдено", show_alert=True)
        return
    
    # Delete notification
    await session.delete(notification)
    await session.commit()
    
    # Delete message and send success message
    try:
        await callback.message.delete()
    except:
        pass
    
    await callback.bot.send_message(
        callback.from_user.id,
        "✅ Уведомление удалено!"
    )
    await callback.answer("Уведомление удалено!", show_alert=True)
    
    # Show notifications list
    await show_notifications_list(callback, session, state)
