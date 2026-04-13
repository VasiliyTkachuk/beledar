"""Start command handler with context detection."""
from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import BusinessOwner, Business, EndUser, BusinessStatus

router = Router()


def get_business_owner_keyboard(subscription_plan=None) -> ReplyKeyboardMarkup:
    """Get keyboard for business owner based on subscription plan."""
    from database.models import SubscriptionPlan
    
    # Base buttons for all plans
    keyboard = [
        [KeyboardButton(text="🏢 Мой бизнес"), KeyboardButton(text="📊 Статистика")],
        [KeyboardButton(text="📋 Услуги"), KeyboardButton(text="👥 Клиенты")],
    ]
    
    # Premium-only features
    if subscription_plan == SubscriptionPlan.PREMIUM:
        keyboard.append([KeyboardButton(text="🛒 Товары"), KeyboardButton(text="📢 Уведомления")])
        keyboard.append([KeyboardButton(text="🤖 AI-помощник")])
    
    # Common buttons
    keyboard.append([KeyboardButton(text="💳 Подписка"), KeyboardButton(text="👤 Мои записи")])
    keyboard.append([KeyboardButton(text="🏪 Мои бизнесы")])
    
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True)


def get_client_keyboard(business_name: str) -> ReplyKeyboardMarkup:
    """Get keyboard for end user (client)."""
    keyboard = [
        [KeyboardButton(text="📅 Запись на услугу"), KeyboardButton(text="🛒 Магазин")],
        [KeyboardButton(text="📋 Мои записи"), KeyboardButton(text="📦 Мои заказы")],
        [KeyboardButton(text="🛒 Корзина"), KeyboardButton(text="💬 Обратная связь")],
        [KeyboardButton(text="🏪 Мои бизнесы"), KeyboardButton(text="ℹ️ О салоне")],
    ]
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True)


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, session: AsyncSession):
    """Handle /start command with context detection."""
    # Parse deep link
    args = message.text.split()
    deep_link = args[1] if len(args) > 1 else None
    
    # Check if this is a business client link
    if deep_link and deep_link.startswith('biz_'):
        await handle_client_start(message, deep_link, state, session)
    else:
        await handle_owner_start(message, state, session)


async def handle_client_start(message: Message, deep_link: str, state: FSMContext, session: AsyncSession):
    """Handle start for business client."""
    # Extract business slug
    business_slug = deep_link.replace('biz_', '')
    
    # Get business
    result = await session.execute(
        select(Business).where(
            Business.slug == business_slug,
            Business.is_active == True,
            Business.status == BusinessStatus.ACTIVE
        )
    )
    business = result.scalar_one_or_none()
    
    if not business:
        await message.answer(
            "❌ К сожалению, этот бизнес не найден или неактивен.\n"
            "Проверьте ссылку или свяжитесь с владельцем."
        )
        return
    
    # Store business context
    await state.update_data(business_id=business.id, is_client=True)
    
    # Get or create end user
    result = await session.execute(
        select(EndUser).where(
            EndUser.business_id == business.id,
            EndUser.telegram_id == message.from_user.id
        )
    )
    end_user = result.scalar_one_or_none()
    
    if not end_user:
        from datetime import datetime
        end_user = EndUser(
            business_id=business.id,
            telegram_id=message.from_user.id,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name,
            is_subscribed=True,
            subscribed_at=datetime.utcnow()
        )
        session.add(end_user)
        await session.commit()
        
        welcome_text = business.welcome_message or (
            f"<b>{business.name}</b>\n\n"
            f"{business.description or ''}\n\n"
            "Выберите действие из меню ниже:"
        )
    else:
        welcome_text = (
            f"<b>{business.name}</b>\n\n"
            "Выберите действие:"
        )
    
    # Send photos if available
    if business.images and business.images.get('photo_ids'):
        from aiogram.types import InputMediaPhoto
        photo_ids = business.images['photo_ids'][:4]  # Max 4 photos
        
        if len(photo_ids) == 1:
            # Send single photo with caption
            await message.answer_photo(
                photo=photo_ids[0],
                caption=welcome_text,
                reply_markup=get_client_keyboard(business.name)
            )
        else:
            # Send media group
            media_group = []
            for i, photo_id in enumerate(photo_ids):
                if i == 0:
                    # First photo with caption
                    media_group.append(InputMediaPhoto(media=photo_id, caption=welcome_text))
                else:
                    media_group.append(InputMediaPhoto(media=photo_id))
            
            await message.answer_media_group(media=media_group)
            # Send keyboard separately
            await message.answer("Выберите действие:", reply_markup=get_client_keyboard(business.name))
    else:
        # No photos, send text only
        await message.answer(
            welcome_text,
            reply_markup=get_client_keyboard(business.name)
        )


async def handle_owner_start(message: Message, state: FSMContext, session: AsyncSession):
    """Handle start with intelligent context detection."""
    # Clear client context
    await state.update_data(business_id=None, is_client=False)
    
    telegram_id = message.from_user.id
    
    # Get or create business owner
    result = await session.execute(
        select(BusinessOwner).where(BusinessOwner.telegram_id == telegram_id)
    )
    owner = result.scalar_one_or_none()
    
    if not owner:
        # New user - create owner record
        owner = BusinessOwner(
            telegram_id=telegram_id,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name
        )
        session.add(owner)
        await session.commit()
    
    # Check if user has businesses
    result = await session.execute(
        select(Business).where(
            Business.owner_id == owner.id,
            Business.is_active == True
        )
    )
    businesses = result.scalars().all()
    
    if businesses:
        # User has business -> show owner dashboard
        await show_owner_dashboard(message, owner, businesses[0], session)
    else:
        # No business -> check if user has appointments/orders as client
        from sqlalchemy import or_
        result = await session.execute(
            select(EndUser).where(EndUser.telegram_id == telegram_id)
        )
        end_users = result.scalars().all()
        
        if end_users:
            # User has appointments/orders -> show client interface
            await show_client_dashboard(message, owner, end_users, session)
        else:
            # Completely new user -> show role selection
            await show_role_selection(message, owner)


def get_universal_client_keyboard() -> ReplyKeyboardMarkup:
    """Get universal keyboard for client (not tied to specific business)."""
    keyboard = [
        [KeyboardButton(text="📋 Мои записи"), KeyboardButton(text="📦 Мои заказы")],
        [KeyboardButton(text="🏪 Мои бизнесы")],
        [KeyboardButton(text="🏢 Создать бизнес")],
    ]
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True)


async def show_role_selection(message: Message, owner: BusinessOwner):
    """Show role selection for completely new users."""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏢 Создать бизнес", callback_data="create_business")],
        [InlineKeyboardButton(text="👤 Искать услуги", callback_data="search_services")],
        [InlineKeyboardButton(text="📖 Как это работает?", callback_data="how_it_works")],
    ])
    
    text = (
        f"👋 <b>Добро пожаловать, {owner.first_name}!</b>\n\n"
        "🤖 <b>Bot Beledar</b> - платформа для бизнеса и клиентов.\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "🏢 <b>ДЛЯ ВЛАДЕЛЬЦЕВ БИЗНЕСА:</b>\n\n"
        "Создайте своего бота прямо в Telegram!\n\n"
        "✨ <b>Что вы получите:</b>\n"
        "📅 <b>Онлайн-запись</b> - клиенты записываются сами 24/7\n"
        "🛒 <b>Интернет-магазин</b> - продавайте товары в боте\n"
        "👥 <b>CRM-система</b> - управляйте клиентской базой\n"
        "📊 <b>Аналитика</b> - отслеживайте статистику и доходы\n"
        "🤖 <b>AI-помощник</b> - умный советник для роста бизнеса\n"
        "📱 <b>Всё в Telegram</b> - не нужен сайт или приложение!\n\n"
        "💰 <b>Тарифы:</b>\n"
        "• FREE - бесплатно навсегда\n"
        "• BASIC - от 599₽/мес\n"
        "• PREMIUM - от 999₽/мес (с AI)\n"
        "🎁 14 дней бесплатно на платных тарифах!\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "👤 <b>ДЛЯ КЛИЕНТОВ:</b>\n\n"
        "Записывайтесь на услуги и делайте заказы!\n\n"
        "✨ <b>Удобно:</b>\n"
        "📝 Записаться на услугу за 2 минуты\n"
        "🛍 Заказать товары с доставкой\n"
        "📋 Все записи в одном месте\n"
        "📦 Отслеживать статус заказов\n"
        "⭐️ Оставлять отзывы\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "🎯 <b>Что вас интересует?</b>"
    )
    
    await message.answer(text, reply_markup=keyboard)


async def show_client_dashboard(message: Message, owner: BusinessOwner, end_users: list, session: AsyncSession):
    """Show client dashboard with all appointments/orders across businesses."""
    from sqlalchemy import func
    from database.models import Appointment, Order, AppointmentStatus, OrderStatus
    
    # Count active appointments
    result = await session.execute(
        select(func.count(Appointment.id)).where(
            Appointment.end_user_id.in_([eu.id for eu in end_users]),
            Appointment.status.in_([AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED])
        )
    )
    active_appointments = result.scalar() or 0
    
    # Count active orders
    result = await session.execute(
        select(func.count(Order.id)).where(
            Order.end_user_id.in_([eu.id for eu in end_users]),
            Order.status.in_([OrderStatus.PENDING, OrderStatus.PROCESSING, OrderStatus.SHIPPED])
        )
    )
    active_orders = result.scalar() or 0
    
    text = (
        f"👋 Привет, {owner.first_name}!\n\n"
        f"📋 <b>Активные записи:</b> {active_appointments}\n"
        f"📦 <b>Активные заказы:</b> {active_orders}\n\n"
        "Выберите действие из меню ниже.\n"
        "Если хотите создать свой бизнес - нажмите <b>🏢 Создать бизнес</b>"
    )
    
    await message.answer(text, reply_markup=get_universal_client_keyboard())


async def show_welcome_and_registration(message: Message, owner: BusinessOwner):
    """Show welcome message and registration options."""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 Создать бизнес", callback_data="create_business")],
        [InlineKeyboardButton(text="📖 Как это работает?", callback_data="how_it_works")],
        [InlineKeyboardButton(text="💰 Тарифы и цены", callback_data="pricing")],
    ])
    
    text = (
        f"👋 Добро пожаловать, {owner.first_name}!\n\n"
        "🤖 <b>Bot Beledar</b> - платформа для создания Telegram ботов для вашего бизнеса.\n\n"
        "✨ <b>Что вы получите:</b>\n"
        "📅 Система онлайн-записи клиентов\n"
        "🛒 Интернет-магазин в Telegram\n"
        "💼 CRM для управления клиентами\n"
        "📊 Аналитика и статистика\n"
        "🔗 Уникальная ссылка для ваших клиентов\n"
        "📱 Все работает прямо в Telegram!\n\n"
        "🎁 <b>14 дней бесплатно</b> для тестирования\n\n"
        "Готовы создать своего бота?"
    )
    
    await message.answer(text, reply_markup=keyboard)


async def show_owner_dashboard(message: Message, owner: BusinessOwner, business: Business, session: AsyncSession):
    """Show owner dashboard."""
    from database.models import Subscription
    
    link = f"https://t.me/{(await message.bot.me()).username}?start=biz_{business.slug}"
    
    # Get subscription to determine available features
    result = await session.execute(
        select(Subscription).where(Subscription.business_id == business.id)
    )
    subscription = result.scalar_one_or_none()
    subscription_plan = subscription.plan if subscription else None
    
    status_emoji = {
        BusinessStatus.SETUP: "⚙️",
        BusinessStatus.ACTIVE: "✅",
        BusinessStatus.SUSPENDED: "⏸",
        BusinessStatus.DELETED: "❌"
    }
    
    text = (
        f"🏢 <b>Панель управления</b>\n\n"
        f"<b>Бизнес:</b> {business.name}\n"
        f"<b>Статус:</b> {status_emoji.get(business.status, '•')} {business.status.value}\n\n"
        f"🔗 <b>Ссылка для клиентов:</b>\n"
        f"<code>{link}</code>\n\n"
        "Используйте меню ниже для управления вашим бизнесом."
    )
    
    await message.answer(
        text,
        reply_markup=get_business_owner_keyboard(subscription_plan)
    )


@router.callback_query(F.data == "how_it_works")
async def how_it_works(callback: CallbackQuery):
    """Explain how the platform works."""
    text = (
        "📖 <b>Как это работает?</b>\n\n"
        "<b>🎨 Создание бизнеса</b>\n"
        "1️⃣ Выберите способ создания:\n"
        "   • С нуля - настройте всё вручную\n"
        "   • Из шаблона - используйте готовые решения\n\n"
        "2️⃣ Заполните информацию о вашем бизнесе\n"
        "3️⃣ Добавьте услуги с ценами и длительностью\n"
        "4️⃣ Выберите тариф (FREE, BASIC или PREMIUM)\n\n"
        "<b>🔗 Привлечение клиентов</b>\n"
        "5️⃣ Получите уникальную ссылку для клиентов\n"
        "6️⃣ Поделитесь ссылкой в соцсетях, на сайте\n"
        "7️⃣ Клиенты переходят по ссылке и попадают в ваш бот\n\n"
        "<b>📅 Работа с записями</b>\n"
        "8️⃣ Клиенты выбирают услугу и время\n"
        "9️⃣ Вы получаете уведомления о новых записях\n"
        "🔟 Управляйте записями: подтверждайте, отменяйте\n\n"
        "<b>📊 Аналитика и управление</b>\n"
        "• Просматривайте статистику по записям\n"
        "• Анализируйте доходы и популярные услуги\n"
        "• Управляйте клиентской базой\n"
        "• Отслеживайте активность по датам\n\n"
        "<b>💎 PREMIUM возможности</b>\n"
        "• До 10 бизнесов в одном аккаунте\n"
        "• Интернет-магазин товаров\n"
        "• CRM система с AI-помощником\n"
        "• Расширенная аналитика\n\n"
        "✨ <b>Все это работает в одном боте!</b>\n"
        "Каждый бизнес видит только свои данные, клиенты - только ваш бизнес."
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 Создать бизнес", callback_data="create_business")],
        [InlineKeyboardButton(text="💰 Посмотреть тарифы", callback_data="pricing")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_welcome")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "pricing")
async def show_pricing(callback: CallbackQuery):
    """Show pricing plans."""
    text = (
        "💰 <b>Тарифы и цены</b>\n\n"
        "🆓 <b>FREE (Бесплатно навсегда)</b>\n"
        "• 1 бизнес\n"
        "• 3 услуги\n"
        "• 20 записей в месяц\n"
        "• Базовая аналитика\n"
        "• Уникальная ссылка для клиентов\n\n"
        "⭐️ <b>BASIC (599₽/месяц)</b>\n"
        "• 1 бизнес\n"
        "• До 12 услуг\n"
        "• До 6 работников\n"
        "• Неограниченные записи\n"
        "• Расширенная аналитика\n"
        "• Детальная статистика\n"
        "• Управление клиентами\n"
        "• 🎁 14 дней бесплатно\n\n"
        "💎 <b>PREMIUM (999₽/месяц)</b>\n"
        "• До 10 бизнесов\n"
        "• Неограниченно услуг и работников\n"
        "• Интернет-магазин товаров\n"
        "• Уведомления клиентам\n"
        "• CRM система\n"
        "• AI-помощник\n"
        "• Интеграции (Bitrix24, Google Calendar)\n"
        "• Приоритетная поддержка\n"
        "• 🎁 14 дней бесплатно\n\n"
        "✨ <b>Все тарифы включают:</b>\n"
        "• Онлайн-запись клиентов 24/7\n"
        "• Календарь с выбором времени\n"
        "• Работа в Telegram (без своего сайта)\n\n"
        "💡 Можно начать с FREE и улучшить тариф позже!"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 Начать бесплатно", callback_data="create_business")],
        [InlineKeyboardButton(text="📖 Как это работает", callback_data="how_it_works")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_welcome")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "back_to_welcome")
async def back_to_welcome(callback: CallbackQuery, session: AsyncSession):
    """Return to welcome screen."""
    # Get owner
    result = await session.execute(
        select(BusinessOwner).where(BusinessOwner.telegram_id == callback.from_user.id)
    )
    owner = result.scalar_one_or_none()
    
    if not owner:
        await callback.answer("❌ Ошибка", show_alert=True)
        return
    
    # Show welcome screen
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 Создать бизнес", callback_data="create_business")],
        [InlineKeyboardButton(text="📖 Как это работает?", callback_data="how_it_works")],
        [InlineKeyboardButton(text="💰 Тарифы и цены", callback_data="pricing")],
    ])
    
    text = (
        f"👋 Добро пожаловать, {owner.first_name}!\n\n"
        "🤖 <b>Bot Beledar</b> - платформа для создания Telegram ботов для вашего бизнеса.\n\n"
        "✨ <b>Что вы получите:</b>\n"
        "📅 Система онлайн-записи клиентов\n"
        "🛒 Интернет-магазин в Telegram\n"
        "💼 CRM для управления клиентами\n"
        "📊 Аналитика и статистика\n"
        "🔗 Уникальная ссылка для ваших клиентов\n"
        "📱 Все работает прямо в Telegram!\n\n"
        "🎁 <b>14 дней бесплатно</b> для тестирования\n\n"
        "Готовы создать своего бота?"
    )
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "search_services")
async def search_services_callback(callback: CallbackQuery):
    """Handle search services button."""
    text = (
        "🔍 <b>Поиск услуг</b>\n\n"
        "Чтобы записаться на услугу или сделать заказ, вам нужна ссылка от бизнеса.\n\n"
        "📱 <b>Как это работает:</b>\n"
        "1️⃣ Найдите бизнес (салон, магазин, мастера)\n"
        "2️⃣ Попросите у них ссылку на их бот\n"
        "3️⃣ Перейдите по ссылке\n"
        "4️⃣ Записывайтесь на услуги прямо в Telegram!\n\n"
        "После первой записи все ваши записи и заказы будут доступны здесь в разделе <b>📋 Мои записи</b> и <b>📦 Мои заказы</b>."
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏢 Создать бизнес", callback_data="create_business")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_welcome")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


# ============= TEXT HANDLERS FOR CLIENT MODE =============

@router.message(F.text == "📋 Мои записи")
async def my_all_appointments(message: Message, state: FSMContext, session: AsyncSession):
    """Show all user appointments across all businesses."""
    from database.models import Appointment, Business, Service, AppointmentStatus
    from datetime import datetime
    
    # Check if we're in a business context (client of specific business)
    data = await state.get_data()
    business_id = data.get('business_id')
    
    # If in business context, let client_appointments handler take over
    # It's registered after this router, so we need to skip this handler
    if business_id:
        # Import and call the handler from client_appointments
        from handlers.client_appointments import show_my_appointments
        await show_my_appointments(message, state, session)
        return
    
    telegram_id = message.from_user.id
    
    # Get all end_user records for this telegram_id
    result = await session.execute(
        select(EndUser).where(EndUser.telegram_id == telegram_id)
    )
    end_users = result.scalars().all()
    
    if not end_users:
        await message.answer(
            "У вас пока нет записей.\n\n"
            "Чтобы записаться на услугу, перейдите по ссылке от интересующего вас бизнеса."
        )
        return
    
    # Get all appointments for these end_users
    result = await session.execute(
        select(Appointment)
        .join(Service)
        .join(Business)
        .where(
            Appointment.end_user_id.in_([eu.id for eu in end_users]),
            Appointment.status.in_([
                AppointmentStatus.PENDING,
                AppointmentStatus.CONFIRMED,
                AppointmentStatus.COMPLETED
            ])
        )
        .order_by(Appointment.appointment_date.desc())
        .limit(20)
    )
    appointments = result.scalars().all()
    
    if not appointments:
        await message.answer(
            "У вас пока нет записей.\n\n"
            "Чтобы записаться на услугу, перейдите по ссылке от интересующего вас бизнеса."
        )
        return
    
    # Group appointments by status
    pending = []
    confirmed = []
    completed = []
    
    for appointment in appointments:
        if appointment.status == AppointmentStatus.PENDING:
            pending.append(appointment)
        elif appointment.status == AppointmentStatus.CONFIRMED:
            confirmed.append(appointment)
        elif appointment.status == AppointmentStatus.COMPLETED:
            completed.append(appointment)
    
    text = "📋 <b>Мои записи</b>\n\n"
    
    if pending:
        text += "⏳ <b>Ожидают подтверждения:</b>\n"
        for apt in pending:
            date_str = apt.appointment_date.strftime("%d.%m.%Y %H:%M")
            text += f"• {apt.service.business.name} - {apt.service.name}\n"
            text += f"  📅 {date_str}\n\n"
    
    if confirmed:
        text += "✅ <b>Подтверждённые:</b>\n"
        for apt in confirmed:
            date_str = apt.appointment_date.strftime("%d.%m.%Y %H:%M")
            text += f"• {apt.service.business.name} - {apt.service.name}\n"
            text += f"  📅 {date_str}\n\n"
    
    if completed:
        text += "✔️ <b>Завершённые:</b>\n"
        for apt in completed[:5]:  # Show only last 5 completed
            date_str = apt.appointment_date.strftime("%d.%m.%Y %H:%M")
            text += f"• {apt.service.business.name} - {apt.service.name}\n"
            text += f"  📅 {date_str}\n\n"
    
    await message.answer(text)


@router.message(F.text == "📦 Мои заказы")
async def my_all_orders(message: Message, state: FSMContext, session: AsyncSession):
    """Show all user orders across all businesses."""
    from database.models import Order, Business, OrderStatus, OrderItem
    
    telegram_id = message.from_user.id
    
    # Get all end_user records for this telegram_id
    result = await session.execute(
        select(EndUser).where(EndUser.telegram_id == telegram_id)
    )
    end_users = result.scalars().all()
    
    if not end_users:
        await message.answer(
            "У вас пока нет заказов.\n\n"
            "Чтобы сделать заказ, перейдите по ссылке от интересующего вас магазина."
        )
        return
    
    # Get all orders for these end_users
    result = await session.execute(
        select(Order)
        .join(Business)
        .where(
            Order.end_user_id.in_([eu.id for eu in end_users])
        )
        .order_by(Order.created_at.desc())
        .limit(20)
    )
    orders = result.scalars().all()
    
    if not orders:
        await message.answer(
            "У вас пока нет заказов.\n\n"
            "Чтобы сделать заказ, перейдите по ссылке от интересующего вас магазина."
        )
        return
    
    # Group orders by status
    active = []
    completed = []
    cancelled = []
    
    for order in orders:
        if order.status in [OrderStatus.PENDING, OrderStatus.PROCESSING, OrderStatus.SHIPPED]:
            active.append(order)
        elif order.status == OrderStatus.DELIVERED:
            completed.append(order)
        elif order.status in [OrderStatus.CANCELLED, OrderStatus.REFUNDED]:
            cancelled.append(order)
    
    text = "📦 <b>Мои заказы</b>\n\n"
    
    if active:
        text += "🔄 <b>Активные заказы:</b>\n"
        for order in active:
            status_emoji = {
                OrderStatus.PENDING: "⏳",
                OrderStatus.PROCESSING: "🔨",
                OrderStatus.SHIPPED: "🚚"
            }
            date_str = order.created_at.strftime("%d.%m.%Y")
            text += f"{status_emoji.get(order.status, '•')} Заказ #{order.id}\n"
            text += f"  {order.business.name}\n"
            text += f"  💰 {order.total_amount} {order.currency}\n"
            text += f"  📅 {date_str}\n\n"
    
    if completed:
        text += "✅ <b>Завершённые:</b>\n"
        for order in completed[:5]:  # Show only last 5 completed
            date_str = order.created_at.strftime("%d.%m.%Y")
            text += f"• Заказ #{order.id} - {order.business.name}\n"
            text += f"  💰 {order.total_amount} {order.currency}\n"
            text += f"  📅 {date_str}\n\n"
    
    await message.answer(text)


@router.message(F.text == "🏢 Создать бизнес")
async def create_business_from_client(message: Message, session: AsyncSession):
    """Handle create business button from client menu."""
    # Get owner
    result = await session.execute(
        select(BusinessOwner).where(BusinessOwner.telegram_id == message.from_user.id)
    )
    owner = result.scalar_one_or_none()
    
    if owner:
        await show_welcome_and_registration(message, owner)
    else:
        await message.answer("❌ Произошла ошибка. Попробуйте нажать /start")


@router.message(F.text == "👤 Мои записи")
async def switch_to_client_mode(message: Message, state: FSMContext, session: AsyncSession):
    """Switch from owner mode to client mode."""
    telegram_id = message.from_user.id
    
    # Get owner
    result = await session.execute(
        select(BusinessOwner).where(BusinessOwner.telegram_id == telegram_id)
    )
    owner = result.scalar_one_or_none()
    
    if not owner:
        await message.answer("❌ Произошла ошибка. Попробуйте нажать /start")
        return
    
    # Get all end_user records
    result = await session.execute(
        select(EndUser).where(EndUser.telegram_id == telegram_id)
    )
    end_users = result.scalars().all()
    
    if end_users:
        # Show client dashboard
        await show_client_dashboard(message, owner, end_users, session)
    else:
        # No appointments/orders yet
        text = (
            "У вас пока нет записей и заказов как клиент.\n\n"
            "Чтобы записаться на услугу или сделать заказ, перейдите по ссылке от интересующего вас бизнеса."
        )
        await message.answer(text, reply_markup=get_universal_client_keyboard())
