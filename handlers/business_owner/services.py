"""Service management handlers."""
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import Service, ServiceType
from states import ServiceManagementStates
from .helpers import get_current_business, get_create_business_keyboard, get_html_help_text, format_delivery_time, format_service_time
from .constants import MENU_BUTTON_TEXTS, SERVICE_TYPE_ICONS, SERVICE_TYPE_NAMES
from .limits import check_service_limit

router = Router()


@router.callback_query(F.data == "manage_services")
@router.message(F.text == "📋 Услуги")
async def manage_services(update, state: FSMContext, session: AsyncSession):
    """Show services management."""
    await state.clear()  # Clear any active FSM state
    
    if isinstance(update, CallbackQuery):
        message = update.message
        telegram_id = update.from_user.id
        is_callback = True
    else:
        message = update
        telegram_id = update.from_user.id
        is_callback = False
    
    # Get owner and business
    owner, business = await get_current_business(session, telegram_id, state)
    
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
            "Создайте свой первый бизнес, чтобы начать принимать записи клиентов!",
            reply_markup=get_create_business_keyboard()
        )
        return
    
    # Get services
    result = await session.execute(
        select(Service).where(Service.business_id == business.id).order_by(Service.sort_order)
    )
    services = result.scalars().all()
    
    text = f"📋 <b>Услуги: {business.name}</b>\n\n"
    
    keyboard = []
    for service in services:
        active = "✅" if service.is_active else "❌"
        keyboard.append([
            InlineKeyboardButton(
                text=f"{active} {service.name} - {service.price}₽",
                callback_data=f"edit_service_{service.id}"
            )
        ])
    
    keyboard.append([InlineKeyboardButton(text="➕ Добавить услугу", callback_data="add_service")])
    
    if not services:
        text += "У вас пока нет услуг.\nДобавьте первую услугу!"
    
    if is_callback:
        keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")])
        await message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
        await update.answer()
    else:
        await message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))


@router.callback_query(F.data == "add_service")
async def add_service(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Start adding a service - choose type first."""
    # Get current business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Check service limit
    can_add, limit_message = await check_service_limit(session, business.id)
    
    if not can_add:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬆️ Улучшить тариф", callback_data="upgrade_subscription")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="manage_services")],
        ])
        await callback.message.edit_text(limit_message, reply_markup=keyboard)
        await callback.answer()
        return
    
    await state.set_state(ServiceManagementStates.choosing_service_type)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏰ По расписанию", callback_data="service_type_scheduled")],
        [InlineKeyboardButton(text="📝 По заявке", callback_data="service_type_on_demand")],
        [InlineKeyboardButton(text="⚡ Мгновенная", callback_data="service_type_instant")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="manage_services")],
    ])
    
    text = (
        "➕ <b>Добавление услуги</b>\n\n"
        "Шаг 1/5: Выберите тип услуги:\n\n"
        "⏰ <b>По расписанию</b>\n"
        "Клиент выбирает дату и время записи.\n"
        "Для: салоны, массаж, тренировки, консультации.\n\n"
        "📝 <b>По заявке</b>\n"
        "Клиент оставляет заявку, вы отвечаете когда удобно.\n"
        "Для: изготовление под заказ, проекты, сложные услуги.\n\n"
        "⚡ <b>Мгновенная</b>\n"
        "Заявка подтверждается автоматически.\n"
        "Для: цифровые услуги, консультации без времени."
    )
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("service_type_"), ServiceManagementStates.choosing_service_type)
async def choose_service_type(callback: CallbackQuery, state: FSMContext):
    """Handle service type selection."""
    service_type_map = {
        "service_type_scheduled": ServiceType.SCHEDULED,
        "service_type_on_demand": ServiceType.ON_DEMAND,
        "service_type_instant": ServiceType.INSTANT,
    }
    
    service_type = service_type_map.get(callback.data)
    if not service_type:
        await callback.answer("❌ Неизвестный тип услуги", show_alert=True)
        return
    
    await state.update_data(service_type=service_type)
    await state.set_state(ServiceManagementStates.entering_name)
    
    type_names = {
        ServiceType.SCHEDULED: "По расписанию",
        ServiceType.ON_DEMAND: "По заявке",
        ServiceType.INSTANT: "Мгновенная",
    }
    
    await callback.message.edit_text(
        f"➕ <b>Добавление услуги</b>\n\n"
        f"Тип: {type_names[service_type]}\n\n"
        f"Шаг 2/5: Введите название услуги:\n"
        f"Например: Стрижка, Маникюр, Консультация"
    )
    await callback.answer()


@router.message(ServiceManagementStates.entering_name)
async def receive_service_name(message: Message, state: FSMContext):
    """Receive service name."""
    if message.text and message.text in MENU_BUTTON_TEXTS:
        await state.clear()
        return
    
    name = message.text.strip()
    
    if len(name) < 2:
        await message.answer("❌ Название должно быть не менее 2 символов. Попробуйте еще раз:")
        return
    
    if len(name) > 100:
        await message.answer("❌ Название слишком длинное (макс. 100 символов). Попробуйте еще раз:")
        return
    
    await state.update_data(service_name=name)
    await state.set_state(ServiceManagementStates.entering_description)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭️ Пропустить описание", callback_data="skip_service_description")],
    ])
    
    await message.answer(
        f"✅ Название: <b>{name}</b>\n\n"
        f"Шаг 3/5: Введите описание услуги:\n"
        f"Опишите что входит в услугу, особенности и т.д.\n\n"
        f"Или нажмите 'Пропустить'",
        reply_markup=keyboard
    )


@router.callback_query(F.data == "skip_service_description", ServiceManagementStates.entering_description)
async def skip_service_description(callback: CallbackQuery, state: FSMContext):
    """Skip description and move to duration/delivery."""
    await state.update_data(service_description=None)
    await ask_for_duration_or_delivery(callback.message, state)
    await callback.answer()


@router.message(ServiceManagementStates.entering_description)
async def receive_service_description(message: Message, state: FSMContext):
    """Receive service description."""
    if message.text and message.text in MENU_BUTTON_TEXTS:
        await state.clear()
        return
    
    description = message.text.strip()
    await state.update_data(service_description=description)
    
    await ask_for_duration_or_delivery(message, state)


async def ask_for_duration_or_delivery(message: Message, state: FSMContext):
    """Ask for time format choice (days or hh:mm)."""
    data = await state.get_data()
    service_type = data.get('service_type')
    
    if service_type == ServiceType.INSTANT:
        # For instant services, skip time input
        await state.update_data(service_duration=None, delivery_days=None)
        await ask_for_price(message, state)
    else:
        # For SCHEDULED and ON_DEMAND, let user choose format
        await state.set_state(ServiceManagementStates.choosing_time_format)
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📅 В днях", callback_data="time_format_days")],
            [InlineKeyboardButton(text="⏱ В часах:минутах", callback_data="time_format_hhmm")],
            [InlineKeyboardButton(text="⏭️ Пропустить", callback_data="skip_time_input")],
        ])
        
        time_label = "Длительность" if service_type == ServiceType.SCHEDULED else "Срок выполнения"
        
        await message.answer(
            f"⏱ <b>Шаг 4/5: {time_label} услуги</b>\n\n"
            f"Выберите формат ввода времени:\n\n"
            f"📅 <b>В днях</b> - для длительных услуг\n"
            f"Например: 1, 3, 7 дней\n\n"
            f"⏱ <b>В часах:минутах</b> - для быстрых услуг\n"
            f"Например: 01:30 (1 час 30 минут)\n\n"
            f"Или пропустите этот шаг",
            reply_markup=keyboard
        )


@router.callback_query(F.data == "time_format_days", ServiceManagementStates.choosing_time_format)
async def choose_time_format_days(callback: CallbackQuery, state: FSMContext):
    """User chose to input time in days."""
    await state.set_state(ServiceManagementStates.entering_delivery_days)
    
    await callback.message.edit_text(
        "📅 <b>Введите время в днях</b>\n\n"
        "Введите количество дней:\n"
        "Например: 1, 3, 7, 14\n\n"
        "Минимум: 1 день\n"
        "Максимум: 365 дней"
    )
    await callback.answer()


@router.callback_query(F.data == "time_format_hhmm", ServiceManagementStates.choosing_time_format)
async def choose_time_format_hhmm(callback: CallbackQuery, state: FSMContext):
    """User chose to input time in hh:mm format."""
    await state.set_state(ServiceManagementStates.entering_duration)
    
    await callback.message.edit_text(
        "⏱ <b>Введите время в формате чч:мм</b>\n\n"
        "Введите часы и минуты:\n"
        "Например:\n"
        "• 01:30 (1 час 30 минут)\n"
        "• 02:00 (2 часа)\n"
        "• 00:45 (45 минут)\n\n"
        "Максимум: 24:00"
    )
    await callback.answer()


@router.callback_query(F.data == "skip_time_input", ServiceManagementStates.choosing_time_format)
async def skip_time_input(callback: CallbackQuery, state: FSMContext):
    """Skip time input."""
    await state.update_data(service_duration=None, delivery_days=None)
    await ask_for_price(callback.message, state)
    await callback.answer()


@router.message(ServiceManagementStates.entering_duration)
async def receive_service_duration(message: Message, state: FSMContext):
    """Receive service duration in hh:mm format."""
    if message.text and message.text in MENU_BUTTON_TEXTS:
        await state.clear()
        return
    
    time_str = message.text.strip()
    
    # Try to parse hh:mm format
    if ':' in time_str:
        try:
            parts = time_str.split(':')
            if len(parts) != 2:
                await message.answer("❌ Неверный формат. Используйте чч:мм, например: 01:30")
                return
            
            hours = int(parts[0])
            minutes = int(parts[1])
            
            if hours < 0 or hours > 24:
                await message.answer("❌ Часы должны быть от 0 до 24. Попробуйте еще раз:")
                return
            
            if minutes < 0 or minutes >= 60:
                await message.answer("❌ Минуты должны быть от 0 до 59. Попробуйте еще раз:")
                return
            
            total_minutes = hours * 60 + minutes
            
            if total_minutes == 0:
                await message.answer("❌ Время должно быть больше 0. Попробуйте еще раз:")
                return
            
            if total_minutes > 1440:  # Max 24 hours
                await message.answer("❌ Максимальная длительность - 24 часа (24:00). Попробуйте еще раз:")
                return
            
            await state.update_data(service_duration=total_minutes, delivery_days=None)
            await ask_for_price(message, state)
            
        except ValueError:
            await message.answer("❌ Неверный формат. Используйте чч:мм, например: 01:30")
    else:
        # Old format fallback: just minutes
        try:
            duration = int(time_str)
            if duration <= 0 or duration > 1440:
                await message.answer("❌ Длительность должна быть от 1 до 1440 минут. Попробуйте еще раз:")
                return
            
            await state.update_data(service_duration=duration, delivery_days=None)
            await ask_for_price(message, state)
            
        except ValueError:
            await message.answer("❌ Введите время в формате чч:мм, например: 01:30")


@router.callback_query(F.data == "skip_delivery_days", ServiceManagementStates.entering_delivery_days)
async def skip_delivery_days(callback: CallbackQuery, state: FSMContext):
    """Skip delivery days."""
    await state.update_data(delivery_days=None, service_duration=None)
    await ask_for_price(callback.message, state)
    await callback.answer()


@router.message(ServiceManagementStates.entering_delivery_days)
async def receive_delivery_days(message: Message, state: FSMContext):
    """Receive delivery days."""
    if message.text and message.text in MENU_BUTTON_TEXTS:
        await state.clear()
        return
    
    try:
        days = int(message.text.strip())
        if days <= 0 or days > 365:
            await message.answer("❌ Срок должен быть от 1 до 365 дней. Попробуйте еще раз:")
            return
        
        # Store only in delivery_days, clear duration
        await state.update_data(delivery_days=days, service_duration=None)
        await ask_for_price(message, state)
        
    except ValueError:
        await message.answer("❌ Введите число. Например: 7")


async def ask_for_price(message: Message, state: FSMContext):
    """Ask for service price."""
    await state.set_state(ServiceManagementStates.entering_price)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🆓 Бесплатно (0₽)", callback_data="price_free")],
    ])
    
    await message.answer(
        "💰 <b>Шаг 5/5: Стоимость услуги</b>\n\n"
        "Введите стоимость в рублях:\n"
        "Например: 500, 1000, 2500\n\n"
        "Или нажмите 'Бесплатно'",
        reply_markup=keyboard
    )


@router.callback_query(F.data == "price_free", ServiceManagementStates.entering_price)
async def set_price_free(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Set price to 0."""
    await state.update_data(service_price=0)
    await create_service_from_state(callback.message, state, session, callback.from_user.id)
    await callback.answer()


@router.message(ServiceManagementStates.entering_price)
async def receive_service_price(message: Message, state: FSMContext, session: AsyncSession):
    """Receive service price."""
    if message.text and message.text in MENU_BUTTON_TEXTS:
        await state.clear()
        return
    
    try:
        price = float(message.text.strip().replace(',', '.'))
        if price < 0 or price > 1000000:
            await message.answer("❌ Цена должна быть от 0 до 1,000,000₽. Попробуйте еще раз:")
            return
        
        await state.update_data(service_price=price)
        await create_service_from_state(message, state, session, message.from_user.id)
        
    except ValueError:
        await message.answer("❌ Введите число. Например: 1000")


async def create_service_from_state(message: Message, state: FSMContext, session: AsyncSession, user_id: int):
    """Create service from state data."""
    data = await state.get_data()
    
    # Get current business
    owner, business = await get_current_business(session, user_id, state)
    
    if not business:
        await message.answer("❌ Бизнес не найден")
        await state.clear()
        return
    
    # Create service
    service = Service(
        business_id=business.id,
        name=data.get('service_name'),
        description=data.get('service_description'),
        service_type=data.get('service_type'),
        duration=data.get('service_duration'),
        delivery_days=data.get('delivery_days'),
        price=data.get('service_price'),
        is_active=True
    )
    
    session.add(service)
    await session.commit()
    await session.refresh(service)
    
    await state.clear()
    
    # Format output
    type_names = {
        ServiceType.SCHEDULED: "⏰ По расписанию",
        ServiceType.ON_DEMAND: "📝 По заявке",
        ServiceType.INSTANT: "⚡ Мгновенная",
    }
    
    text = (
        f"✅ <b>Услуга создана!</b>\n\n"
        f"<b>{service.name}</b>\n"
        f"Тип: {type_names[service.service_type]}\n"
    )
    
    if service.description:
        text += f"Описание: {service.description[:100]}...\n" if len(service.description) > 100 else f"Описание: {service.description}\n"
    
    # Show time in appropriate format
    if service.duration or service.delivery_days:
        time_label = "Длительность" if service.service_type == ServiceType.SCHEDULED else "Срок"
        text += f"{time_label}: {format_service_time(service.duration, service.delivery_days)}\n"
    
    text += f"Стоимость: {service.price:,.0f}₽"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 К списку услуг", callback_data="manage_services")],
        [InlineKeyboardButton(text="➕ Добавить еще услугу", callback_data="add_service")],
    ])
    
    await message.answer(text, reply_markup=keyboard)


@router.callback_query(F.data.startswith("edit_service_"))
async def edit_service_menu(callback: CallbackQuery, session: AsyncSession):
    """Show service edit menu."""
    service_id = int(callback.data.split("_")[-1])
    
    # Get service
    result = await session.execute(
        select(Service).where(Service.id == service_id)
    )
    service = result.scalar_one_or_none()
    
    if not service:
        await callback.answer("❌ Услуга не найдена", show_alert=True)
        return
    
    type_names = {
        ServiceType.SCHEDULED: "⏰ По расписанию",
        ServiceType.ON_DEMAND: "📝 По заявке",
        ServiceType.INSTANT: "⚡ Мгновенная",
    }
    
    status = "✅ Активна" if service.is_active else "❌ Неактивна"
    
    text = (
        f"📋 <b>{service.name}</b>\n\n"
        f"<b>Статус:</b> {status}\n"
        f"<b>Тип:</b> {type_names[service.service_type]}\n"
    )
    
    if service.description:
        text += f"<b>Описание:</b> {service.description[:150]}...\n" if len(service.description) > 150 else f"<b>Описание:</b> {service.description}\n"
    
    # Show time in appropriate format
    if service.duration or service.delivery_days:
        time_label = "Длительность" if service.service_type == ServiceType.SCHEDULED else "Срок"
        text += f"<b>{time_label}:</b> {format_service_time(service.duration, service.delivery_days)}\n"
    
    text += f"<b>Стоимость:</b> {service.price:,.0f}₽"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="❌ Деактивировать" if service.is_active else "✅ Активировать",
                callback_data=f"toggle_service_{service_id}"
            )
        ],
        [InlineKeyboardButton(text="🗑 Удалить услугу", callback_data=f"delete_service_{service_id}")],
        [InlineKeyboardButton(text="🔙 К списку услуг", callback_data="manage_services")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("toggle_service_"))
async def toggle_service(callback: CallbackQuery, session: AsyncSession):
    """Toggle service active status."""
    service_id = int(callback.data.split("_")[-1])
    
    result = await session.execute(
        select(Service).where(Service.id == service_id)
    )
    service = result.scalar_one_or_none()
    
    if not service:
        await callback.answer("❌ Услуга не найдена", show_alert=True)
        return
    
    service.is_active = not service.is_active
    await session.commit()
    
    status_text = "активирована" if service.is_active else "деактивирована"
    await callback.answer(f"✅ Услуга {status_text}")
    
    # Refresh the menu
    await edit_service_menu(callback, session)


@router.callback_query(F.data.startswith("delete_service_"))
async def confirm_delete_service(callback: CallbackQuery):
    """Confirm service deletion."""
    service_id = int(callback.data.split("_")[-1])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, удалить", callback_data=f"confirm_delete_svc_{service_id}")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data=f"edit_service_{service_id}")],
    ])
    
    await callback.message.edit_text(
        "🗑 <b>Удаление услуги</b>\n\n"
        "⚠️ <b>ВНИМАНИЕ!</b>\n"
        "Удаление услуги приведет к:\n"
        "• Удалению всех связей с работниками\n"
        "• Записи клиентов сохранятся, но услуга станет недоступна\n\n"
        "Вы уверены?",
        reply_markup=keyboard
    )
    await callback.answer()


@router.callback_query(F.data.startswith("confirm_delete_svc_"))
async def delete_service(callback: CallbackQuery, session: AsyncSession):
    """Delete service."""
    service_id = int(callback.data.split("_")[-1])
    
    result = await session.execute(
        select(Service).where(Service.id == service_id)
    )
    service = result.scalar_one_or_none()
    
    if not service:
        await callback.answer("❌ Услуга не найдена", show_alert=True)
        return
    
    service_name = service.name
    await session.delete(service)
    await session.commit()
    
    await callback.answer(f"✅ Услуга '{service_name}' удалена")
    
    # Return to services list
    from aiogram.fsm.context import FSMContext
    await manage_services(callback, None, session)

