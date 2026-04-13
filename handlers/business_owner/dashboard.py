"""Business dashboard handlers."""
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from database.models import (
    BusinessOwner, Business, Service, Subscription,
    EndUser, Appointment, BusinessStatus
)
from .helpers import get_current_business, get_create_business_keyboard
from .constants import STATUS_EMOJI

router = Router()


@router.callback_query(F.data == "goto_dashboard")
@router.message(F.text == "🏢 Мой бизнес")
@router.message(F.text == "⚙️ Настройки")
async def show_business_dashboard(update, state: FSMContext, session: AsyncSession):
    """Show business dashboard."""
    # Save current_business_id before clearing state
    data = await state.get_data()
    saved_business_id = data.get('current_business_id')
    
    # Clear FSM state but preserve business selection
    await state.clear()
    
    # Restore current_business_id
    if saved_business_id:
        await state.update_data(current_business_id=saved_business_id)
    
    if isinstance(update, CallbackQuery):
        message = update.message
        telegram_id = update.from_user.id
    else:
        message = update
        telegram_id = update.from_user.id
    
    # Get owner and businesses
    result = await session.execute(
        select(BusinessOwner).where(BusinessOwner.telegram_id == telegram_id)
    )
    owner = result.scalar_one_or_none()
    
    if not owner:
        await message.answer("❌ Ошибка: владелец не найден")
        return
    
    result = await session.execute(
        select(Business).where(
            Business.owner_id == owner.id,
            Business.is_active == True
        )
    )
    businesses = result.scalars().all()
    
    # If multiple businesses, show selection
    if len(businesses) > 1:
        # Get current business from state (already restored above)
        data = await state.get_data()
        current_business_id = data.get('current_business_id')
        
        if current_business_id:
            business = next((b for b in businesses if b.id == current_business_id), businesses[0])
        else:
            business = businesses[0]
            await state.update_data(current_business_id=business.id)
    elif len(businesses) == 1:
        business = businesses[0]
        await state.update_data(current_business_id=business.id)
    else:
        business = None
    
    if not business:
        await message.answer(
            "❌ <b>У вас еще нет бизнеса</b>\n\n"
            "Создайте свой первый бизнес, чтобы начать принимать записи клиентов!",
            reply_markup=get_create_business_keyboard()
        )
        return
    
    # Get stats
    services_count = await session.scalar(
        select(func.count(Service.id)).where(Service.business_id == business.id)
    )
    clients_count = await session.scalar(
        select(func.count(EndUser.id)).where(EndUser.business_id == business.id)
    )
    appointments_count = await session.scalar(
        select(func.count(Appointment.id)).where(Appointment.business_id == business.id)
    )
    
    # Get subscription
    result = await session.execute(
        select(Subscription).where(Subscription.business_id == business.id)
    )
    subscription = result.scalar_one_or_none()
    
    bot_username = (await message.bot.me()).username
    https_link = f"https://t.me/{bot_username}?start=biz_{business.slug}"
    tg_link = f"tg://resolve?domain={bot_username}&start=biz_{business.slug}"
    
    text = (
        f"🏢 <b>{business.name}</b>\n\n"
        f"<b>Статус:</b> {STATUS_EMOJI.get(business.status.value, '•')} {business.status.value}\n"
        f"<b>Тариф:</b> {subscription.plan.value if subscription else 'FREE'}\n\n"
        f"📊 <b>Статистика:</b>\n"
        f"📋 Услуг: {services_count}\n"
        f"👥 Клиентов: {clients_count}\n"
        f"📅 Записей: {appointments_count}\n\n"
        f"🔗 <b>Ссылки для клиентов:</b>\n"
        f"Веб/универсальная:\n<code>{https_link}</code>\n\n"
        f"Для приложения Telegram:\n<code>{tg_link}</code>"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📤 Поделиться ссылкой", callback_data="share_link")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data="show_business_stats")],
        [InlineKeyboardButton(text="📋 Управление услугами", callback_data="manage_services")],
        [InlineKeyboardButton(text="🛒 Управление товарами", callback_data="manage_products")],
        [InlineKeyboardButton(text="📢 Уведомления клиентам", callback_data="manage_notifications")],
        [InlineKeyboardButton(text="👨‍💼 Работники", callback_data="manage_employees")],
        [InlineKeyboardButton(text="👥 Клиенты", callback_data="view_clients")],
        [InlineKeyboardButton(text="📅 Записи", callback_data="view_appointments")],
        [InlineKeyboardButton(text="📦 Заказы", callback_data="view_orders")],
        [InlineKeyboardButton(text="💬 Обратная связь", callback_data="view_feedbacks")],
        [InlineKeyboardButton(text="⚙️ Настройки", callback_data="business_settings")],
    ])
    
    # Add business management buttons if multiple businesses
    if len(businesses) > 1:
        keyboard.inline_keyboard.append([
            InlineKeyboardButton(text="🔄 Переключить бизнес", callback_data="switch_business")
        ])
    
    # Add business list button
    keyboard.inline_keyboard.append([
        InlineKeyboardButton(text="📋 Мои бизнесы", callback_data="my_businesses")
    ])
    
    if isinstance(update, CallbackQuery):
        await message.edit_text(text, reply_markup=keyboard)
        await update.answer()
    else:
        await message.answer(text, reply_markup=keyboard)


@router.callback_query(F.data == "my_businesses")
async def show_my_businesses(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Show all user's businesses."""
    # Get owner
    result = await session.execute(
        select(BusinessOwner).where(BusinessOwner.telegram_id == callback.from_user.id)
    )
    owner = result.scalar_one()
    
    # Get all businesses
    from database.models import SubscriptionPlan
    result = await session.execute(
        select(Business, Subscription).outerjoin(
            Subscription, Business.id == Subscription.business_id
        ).where(
            Business.owner_id == owner.id,
            Business.is_active == True
        ).order_by(Business.created_at.desc())
    )
    businesses_data = result.all()
    
    # Get current business
    data = await state.get_data()
    current_business_id = data.get('current_business_id')
    
    from .constants import PLAN_EMOJI
    
    text = (
        "📋 <b>Мои бизнесы</b>\n\n"
        f"Всего бизнесов: {len(businesses_data)}\n\n"
    )
    
    keyboard = []
    for business, subscription in businesses_data:
        current_marker = "▶️ " if business.id == current_business_id else ""
        plan = PLAN_EMOJI.get(subscription.plan.value if subscription else "FREE", "")
        
        text += f"{current_marker}<b>{business.name}</b> {plan}\n"
        
        keyboard.append([
            InlineKeyboardButton(
                text=f"{current_marker}{business.name}",
                callback_data=f"select_business_{business.id}"
            )
        ])
    
    # Check if can create more
    from database.models import SubscriptionPlan
    max_businesses = 10 if (businesses_data and businesses_data[0][1] and businesses_data[0][1].plan == SubscriptionPlan.PREMIUM) else 1
    
    if len(businesses_data) < max_businesses:
        keyboard.append([InlineKeyboardButton(text="➕ Создать новый бизнес", callback_data="create_business")])
    
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()


@router.callback_query(F.data.startswith("select_business_"))
async def select_business(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Select and switch to a business."""
    business_id = int(callback.data.replace("select_business_", ""))
    
    # Verify business belongs to user
    result = await session.execute(
        select(Business, BusinessOwner).join(
            BusinessOwner, Business.owner_id == BusinessOwner.id
        ).where(
            Business.id == business_id,
            BusinessOwner.telegram_id == callback.from_user.id
        )
    )
    business_data = result.first()
    
    if not business_data:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Set as current business
    await state.update_data(current_business_id=business_id)
    
    await callback.answer(f"✅ Переключено на: {business_data[0].name}")
    
    # Show business dashboard
    await show_business_dashboard(callback, state, session)


@router.callback_query(F.data == "switch_business")
async def switch_business_menu(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Quick switch between businesses."""
    await show_my_businesses(callback, state, session)


@router.callback_query(F.data == "share_link")
async def share_business_link(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Generate shareable message with business link and quick action buttons."""
    from sqlalchemy import func
    
    # Get owner and business
    result = await session.execute(
        select(BusinessOwner).where(BusinessOwner.telegram_id == callback.from_user.id)
    )
    owner = result.scalar_one()
    
    # Try to get business from state first
    data = await state.get_data()
    current_business_id = data.get('current_business_id')
    
    if current_business_id:
        result = await session.execute(
            select(Business).where(
                Business.id == current_business_id,
                Business.owner_id == owner.id,
                Business.is_active == True
            )
        )
        business = result.scalar_one_or_none()
    else:
        business = None
    
    # If no business from state, get the most recently created active business
    if not business:
        result = await session.execute(
            select(Business).where(
                Business.owner_id == owner.id,
                Business.is_active == True
            ).order_by(Business.created_at.desc())
        )
        business = result.scalars().first()
    
    # Check if business has services or products
    services_count = await session.scalar(
        select(func.count(Service.id)).where(
            Service.business_id == business.id,
            Service.is_active == True
        )
    )
    
    has_services = services_count > 0
    has_products = False  # Placeholder for future products feature
    
    bot_username = (await callback.message.bot.me()).username
    https_link = f"https://t.me/{bot_username}?start=biz_{business.slug}"
    
    # Create shareable message
    share_text = (
        f"📱 <b>{business.name}</b>\n\n"
    )
    
    if business.description:
        share_text += f"{business.description}\n\n"
    
    share_text += (
        "🔗 Записаться на услуги:\n"
        f"{https_link}\n\n"
        "✨ Быстрая и удобная запись онлайн!"
    )
    
    if business.phone:
        share_text += f"\n📞 Телефон: {business.phone}"
    
    # Create inline keyboard with quick actions
    keyboard_buttons = []
    
    if has_services:
        keyboard_buttons.append([
            InlineKeyboardButton(text="📅 Записаться на услугу", url=https_link)
        ])
    
    if has_products:
        keyboard_buttons.append([
            InlineKeyboardButton(text="🛒 Посмотреть товары", url=https_link)
        ])
    
    # If no specific buttons, add general button
    if not keyboard_buttons:
        keyboard_buttons.append([
            InlineKeyboardButton(text="🔗 Открыть", url=https_link)
        ])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
    
    # Get business photos (first 2)
    photo_ids = business.images.get('photo_ids', []) if business.images else []
    photos_to_send = photo_ids[:2]  # First 2 photos max
    
    # Send as a new message that can be forwarded
    if len(photos_to_send) == 1:
        # Send single photo with text
        sent_message = await callback.message.bot.send_photo(
            callback.from_user.id,
            photo=photos_to_send[0],
            caption=share_text,
            reply_markup=keyboard
        )
    elif len(photos_to_send) >= 2:
        # Send media group with 2 photos
        from aiogram.types import InputMediaPhoto
        media = [
            InputMediaPhoto(media=photos_to_send[0], caption=share_text),
            InputMediaPhoto(media=photos_to_send[1])
        ]
        await callback.message.bot.send_media_group(
            callback.from_user.id,
            media=media
        )
        # Send keyboard separately (media group doesn't support reply_markup)
        sent_message = await callback.message.bot.send_message(
            callback.from_user.id,
            "👆 Поделитесь этим с клиентами!",
            reply_markup=keyboard
        )
    else:
        # No photos - send text only
        sent_message = await callback.message.bot.send_message(
            callback.from_user.id,
            share_text,
            reply_markup=keyboard
        )
    
    info_text = (
        "✅ <b>Сообщение для клиентов создано!</b>\n\n"
        "Вы можете:\n"
        "• Переслать это сообщение клиентам\n"
        "• Скопировать ссылку и отправить в любой мессенджер\n"
        "• Разместить ссылку в соцсетях\n\n"
    )
    
    if photos_to_send:
        info_text += f"📸 Отправлено фото: {len(photos_to_send)}/2\n\n"
    
    if has_services or has_products:
        info_text += "🎯 <b>Кнопки для быстрого доступа:</b>\n"
        if has_services:
            info_text += "• Клиенты смогут сразу перейти к записи на услуги\n"
        if has_products:
            info_text += "• Клиенты смогут сразу перейти к товарам\n"
        info_text += "\n"
    
    info_text += "💡 <b>Совет:</b> При клике на ссылку с телефона автоматически откроется приложение Telegram!"
    
    await callback.message.answer(info_text)
    
    await callback.answer()


@router.message(F.text == "❓ Помощь")
async def show_help(message: Message, state: FSMContext):
    """Show help information."""
    await state.clear()  # Clear any active FSM state
    
    text = (
        "❓ <b>Помощь</b>\n\n"
        "<b>Как использовать бота:</b>\n\n"
        "1️⃣ <b>Создание бизнеса</b>\n"
        "Используйте /start для создания вашего бизнеса. Выберите шаблон и заполните информацию.\n\n"
        "2️⃣ <b>Управление услугами</b>\n"
        "📋 Услуги → Добавляйте, редактируйте или удаляйте услуги.\n\n"
        "3️⃣ <b>Ссылка для клиентов</b>\n"
        "🏢 Мой бизнес → 📤 Поделиться ссылкой.\n\n"
        "4️⃣ <b>Управление записями</b>\n"
        "📅 Записи → Просматривайте и управляйте записями клиентов.\n\n"
        "5️⃣ <b>Клиенты</b>\n"
        "👥 Клиенты → Просматривайте информацию о клиентах.\n\n"
        "6️⃣ <b>Несколько бизнесов (PREMIUM)</b>\n"
        "💎 На тарифе PREMIUM можно создать до 10 бизнесов.\n"
        "📋 Мои бизнесы → Управление всеми бизнесами.\n\n"
        "7️⃣ <b>Подписка</b>\n"
        "💳 Подписка → Управляйте тарифным планом.\n\n"
        "<b>Поддержка:</b>\n"
        "Если у вас есть вопросы, напишите нам: @support\n"
    )
    
    await message.answer(text)

