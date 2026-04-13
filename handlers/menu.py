"""Menu handlers."""
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession

router = Router()


@router.message(F.text == "📅 Запись на услуги")
async def appointments_menu_text(message: Message):
    """Handle appointments menu button (text)."""
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Доступные услуги", callback_data="services_list")],
        [InlineKeyboardButton(text="📅 Мои записи", callback_data="my_appointments")],
    ])
    
    await message.answer(
        "📅 <b>Запись на услуги</b>\n\n"
        "Выберите услугу из списка и запишитесь на удобное время.",
        reply_markup=keyboard
    )


@router.message(F.text == "🛒 Магазин")
@router.message(Command("menu_busines"))
async def shop_menu_text(message: Message):
    """Handle shop menu button (text)."""
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛍 Каталог товаров", callback_data="products_list")],
        [InlineKeyboardButton(text="🛒 Корзина", callback_data="cart")],
        [InlineKeyboardButton(text="📦 Мои заказы", callback_data="my_orders")],
    ])
    
    await message.answer(
        "🛒 <b>Интернет-магазин</b>\n\n"
        "Добро пожаловать в наш магазин! Выберите категорию товаров.",
        reply_markup=keyboard
    )


@router.message(F.text == "📝 Мои заказы")
async def my_orders_text(message: Message, state: FSMContext, session: AsyncSession):
    """Handle my orders button (text)."""
    from aiogram.types import CallbackQuery
    from modules.shop.handlers import show_my_orders
    
    # Create fake callback for handler reuse
    fake_callback = CallbackQuery(
        id="fake",
        from_user=message.from_user,
        message=message,
        chat_instance="fake",
        data="my_orders"
    )
    
    await show_my_orders(fake_callback, state, session)


@router.message(F.text == "📋 Мои записи")
async def my_appointments_text(message: Message, state: FSMContext, session: AsyncSession):
    """Handle my appointments button (text)."""
    from aiogram.types import CallbackQuery
    from modules.appointments.handlers import show_my_appointments
    
    # Create fake callback for handler reuse
    fake_callback = CallbackQuery(
        id="fake",
        from_user=message.from_user,
        message=message,
        chat_instance="fake",
        data="my_appointments"
    )
    
    await show_my_appointments(fake_callback, state, session)


@router.callback_query(F.data == "main_menu")
async def main_menu_callback(callback: CallbackQuery):
    """Handle main menu callback."""
    from handlers.start import get_main_keyboard
    
    await callback.message.answer(
        "📱 <b>Главное меню</b>\n\n"
        "Выберите действие:",
        reply_markup=get_main_keyboard()
    )
    await callback.answer()


@router.message(F.text == "ℹ️ О боте")
async def about(message: Message):
    """Handle about button."""
    await message.answer(
        "ℹ️ <b>О боте</b>\n\n"
        "🤖 Это платформа для создания Telegram ботов для бизнеса.\n\n"
        "✨ <b>Возможности:</b>\n"
        "• Запись на услуги с автоматическим календарем\n"
        "• CRM система для управления клиентской базой\n"
        "• Интернет-магазин в Telegram\n"
        "• ИИ-интеграция для ответов на вопросы\n"
        "• API интеграции (Bitrix24, Google Calendar, Stripe)\n"
        "• Подробная аналитика\n"
        "• Система подписок\n"
        "• Готовые шаблоны для разных типов бизнеса\n\n"
        "🚀 Версия: 1.0.0"
    )
