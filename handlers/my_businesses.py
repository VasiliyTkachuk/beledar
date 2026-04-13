"""Handler for viewing all businesses a user has visited."""
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import Optional

from database.models import Business, EndUser, BusinessStatus

router = Router()

# Количество бизнесов на странице
BUSINESSES_PER_PAGE = 5


async def get_user_businesses(telegram_id: int, session: AsyncSession) -> list[Business]:
    """Get all businesses the user has visited."""
    # Получаем все EndUser записи для данного пользователя
    result = await session.execute(
        select(EndUser).where(EndUser.telegram_id == telegram_id)
    )
    end_users = result.scalars().all()
    
    if not end_users:
        return []
    
    # Получаем все бизнесы, связанные с этими EndUser записями
    business_ids = [eu.business_id for eu in end_users]
    result = await session.execute(
        select(Business).where(
            Business.id.in_(business_ids),
            Business.is_active == True,
            Business.status == BusinessStatus.ACTIVE
        ).order_by(Business.name)
    )
    businesses = result.scalars().all()
    
    return businesses


def create_businesses_keyboard(businesses: list[Business], page: int = 0) -> InlineKeyboardMarkup:
    """Create keyboard with paginated list of businesses."""
    start_idx = page * BUSINESSES_PER_PAGE
    end_idx = start_idx + BUSINESSES_PER_PAGE
    page_businesses = businesses[start_idx:end_idx]
    
    keyboard = []
    
    # Добавляем кнопки с бизнесами
    for business in page_businesses:
        # Обрезаем название если слишком длинное
        display_name = business.name[:35] + "..." if len(business.name) > 35 else business.name
        keyboard.append([
            InlineKeyboardButton(
                text=display_name,
                callback_data=f"select_business_{business.id}"
            )
        ])
    
    # Кнопки пагинации
    pagination_buttons = []
    if page > 0:
        pagination_buttons.append(
            InlineKeyboardButton(text="⬅️ Назад", callback_data=f"businesses_page_{page-1}")
        )
    
    # Показываем текущую страницу
    total_pages = (len(businesses) + BUSINESSES_PER_PAGE - 1) // BUSINESSES_PER_PAGE
    if total_pages > 1:
        pagination_buttons.append(
            InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="noop")
        )
    
    if end_idx < len(businesses):
        pagination_buttons.append(
            InlineKeyboardButton(text="Вперёд ➡️", callback_data=f"businesses_page_{page+1}")
        )
    
    if pagination_buttons:
        keyboard.append(pagination_buttons)
    
    # Кнопка закрытия
    keyboard.append([
        InlineKeyboardButton(text="❌ Закрыть", callback_data="close_businesses_list")
    ])
    
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


async def show_businesses_list(
    update: Message | CallbackQuery,
    session: AsyncSession,
    state: FSMContext,
    page: int = 0
):
    """Show list of businesses with pagination."""
    # Определяем telegram_id
    if isinstance(update, Message):
        telegram_id = update.from_user.id
    else:
        telegram_id = update.from_user.id
    
    # Получаем список бизнесов
    businesses = await get_user_businesses(telegram_id, session)
    
    if not businesses:
        text = (
            "🏪 <b>Мои бизнесы</b>\n\n"
            "Вы пока не посещали ни один бизнес.\n\n"
            "Чтобы записаться на услугу или сделать заказ, "
            "перейдите по ссылке от интересующего вас бизнеса."
        )
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ Закрыть", callback_data="close_businesses_list")]
        ])
    else:
        # Сохраняем список бизнесов в состоянии для пагинации
        await state.update_data(user_businesses_ids=[b.id for b in businesses])
        
        text = (
            f"🏪 <b>Мои бизнесы ({len(businesses)})</b>\n\n"
            "Выберите бизнес, чтобы перейти к нему:\n\n"
            "💡 Вы сможете записаться на услуги, "
            "сделать заказы и просмотреть свою историю."
        )
        keyboard = create_businesses_keyboard(businesses, page)
    
    # Отправляем или редактируем сообщение
    if isinstance(update, Message):
        await update.answer(text, reply_markup=keyboard)
    else:
        await update.message.edit_text(text, reply_markup=keyboard)


@router.message(F.text == "🏪 Мои бизнесы")
async def my_businesses_handler(message: Message, state: FSMContext, session: AsyncSession):
    """Handle 'My businesses' button."""
    await show_businesses_list(message, session, state, page=0)


@router.callback_query(F.data.startswith("businesses_page_"))
async def businesses_pagination(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Handle pagination for businesses list."""
    page = int(callback.data.split("_")[-1])
    await show_businesses_list(callback, session, state, page)
    await callback.answer()


@router.callback_query(F.data.startswith("select_business_"))
async def select_business(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Handle business selection from list."""
    business_id = int(callback.data.split("_")[-1])
    
    # Получаем бизнес
    result = await session.execute(
        select(Business).where(
            Business.id == business_id,
            Business.is_active == True,
            Business.status == BusinessStatus.ACTIVE
        )
    )
    business = result.scalar_one_or_none()
    
    if not business:
        await callback.answer("❌ Бизнес не найден или неактивен", show_alert=True)
        return
    
    # Устанавливаем контекст бизнеса
    await state.update_data(business_id=business.id, is_client=True)
    
    # Получаем информацию о бизнесе
    from handlers.start import get_client_keyboard
    
    welcome_text = (
        f"<b>{business.name}</b>\n\n"
        f"{business.description or ''}\n\n"
        "Выберите действие из меню:"
    )
    
    # Отправляем фото если есть
    if business.images and business.images.get('photo_ids'):
        photo_ids = business.images['photo_ids'][:1]  # Берем первое фото
        await callback.message.delete()
        await callback.message.answer_photo(
            photo=photo_ids[0],
            caption=welcome_text,
            reply_markup=get_client_keyboard(business.name)
        )
    else:
        # Без фото
        await callback.message.edit_text(
            welcome_text,
            reply_markup=None
        )
        await callback.message.answer(
            "Выберите действие:",
            reply_markup=get_client_keyboard(business.name)
        )
    
    await callback.answer(f"✅ Переход в {business.name}")


@router.callback_query(F.data == "close_businesses_list")
async def close_businesses_list(callback: CallbackQuery):
    """Close businesses list."""
    await callback.message.delete()
    await callback.answer()


@router.callback_query(F.data == "noop")
async def noop_callback(callback: CallbackQuery):
    """Handle no-operation callback (page indicator)."""
    await callback.answer()

