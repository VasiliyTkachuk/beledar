"""Helper functions for business owner handlers."""
import re
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import BusinessOwner, Business


async def get_current_business(session: AsyncSession, telegram_id: int, state: FSMContext):
    """
    Get current business for owner, using state context if available.
    Returns (owner, business) tuple or (owner, None) if no business found.
    """
    # Get owner
    result = await session.execute(
        select(BusinessOwner).where(BusinessOwner.telegram_id == telegram_id)
    )
    owner = result.scalar_one_or_none()
    
    if not owner:
        return None, None
    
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
        if business:
            return owner, business
    
    # If no business from state, get the most recently created active business
    result = await session.execute(
        select(Business).where(
            Business.owner_id == owner.id,
            Business.is_active == True
        ).order_by(Business.created_at.desc())
    )
    business = result.scalars().first()
    
    # Save to state for future use
    if business:
        await state.update_data(current_business_id=business.id)
    
    return owner, business


def get_create_business_keyboard():
    """Get keyboard with create business options."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 Создать бизнес", callback_data="create_business")],
        [InlineKeyboardButton(text="ℹ️ Как это работает", callback_data="how_it_works")],
        [InlineKeyboardButton(text="💰 Тарифы и цены", callback_data="show_pricing")],
    ])


def get_html_help_text():
    """Get HTML formatting help text."""
    return """
📝 <b>Доступная HTML разметка:</b>

<b>📌 Шрифты:</b>
• <b>Жирный текст</b> - <code>&lt;b&gt;текст&lt;/b&gt;</code>
• <i>Курсив</i> - <code>&lt;i&gt;текст&lt;/i&gt;</code>
• <code>Моноширинный</code> - <code>&lt;code&gt;текст&lt;/code&gt;</code>
• <u>Подчеркнутый</u> - <code>&lt;u&gt;текст&lt;/u&gt;</code>
• <s>Зачеркнутый</s> - <code>&lt;s&gt;текст&lt;/s&gt;</code>

<b>📋 Списки:</b>
Используйте символы или эмодзи:
• Пункт 1
• Пункт 2
✅ Пункт 3

<b>🎨 Пример:</b>
<b>Профессиональная стрижка</b>

Включает:
✅ Консультация мастера
✅ Мытье головы
✅ Стрижка
✅ Укладка

<i>Длительность: 60 минут</i>

<b>💡 Совет:</b> Используйте эмодзи для красоты! 🎨✨🌟
""".strip()


def format_delivery_time(minutes: int) -> str:
    """Format delivery time from minutes to readable format."""
    if minutes == 0:
        return "не определен"
    
    days = minutes // (24 * 60)
    remaining_minutes = minutes % (24 * 60)
    hours = remaining_minutes // 60
    mins = remaining_minutes % 60
    
    if days > 0:
        return f"{days} дней"
    elif hours > 0 and mins > 0:
        return f"{hours} ч {mins} мин"
    elif hours > 0:
        return f"{hours} ч"
    else:
        return f"{mins} мин"


def format_service_time(duration: int = None, delivery_days: int = None) -> str:
    """Format service time (duration in minutes or delivery in days).
    
    Args:
        duration: Duration in minutes (for hh:mm format)
        delivery_days: Delivery time in days
        
    Returns:
        Formatted time string
    """
    if duration:
        hours = duration // 60
        minutes = duration % 60
        if hours > 0 and minutes > 0:
            return f"{hours}ч {minutes}мин"
        elif hours > 0:
            return f"{hours}ч"
        else:
            return f"{minutes}мин"
    elif delivery_days:
        if delivery_days == 1:
            return "1 день"
        elif delivery_days < 5:
            return f"{delivery_days} дня"
        else:
            return f"{delivery_days} дней"
    else:
        return "не указано"


def validate_and_format_phone(phone: str) -> tuple[bool, str]:
    """Validate and format phone number.
    
    Returns:
        tuple[bool, str]: (is_valid, formatted_phone or error_message)
    """
    # Remove all non-digit characters except +
    cleaned = re.sub(r'[^\d+]', '', phone)
    
    # Check if starts with +
    if cleaned.startswith('+'):
        digits = cleaned[1:]
        country_code = '+'
    else:
        # Assume Russian number if no +
        if cleaned.startswith('8') and len(cleaned) == 11:
            # Convert 8 to +7
            digits = '7' + cleaned[1:]
            country_code = '+'
        elif cleaned.startswith('7') and len(cleaned) == 11:
            digits = cleaned
            country_code = '+'
        else:
            digits = cleaned
            country_code = '+'
    
    # Validate length (should be 10-15 digits for international)
    if len(digits) < 10 or len(digits) > 15:
        return False, "Номер телефона должен содержать от 10 до 15 цифр"
    
    # Format based on length
    if len(digits) == 11 and digits.startswith('7'):
        # Russian format: +7 (XXX) XXX-XX-XX
        formatted = f"+7 ({digits[1:4]}) {digits[4:7]}-{digits[7:9]}-{digits[9:11]}"
    elif len(digits) == 10:
        # Assume Russian without country code: +7 (XXX) XXX-XX-XX
        formatted = f"+7 ({digits[0:3]}) {digits[3:6]}-{digits[6:8]}-{digits[8:10]}"
    else:
        # International format: +XXX XXXXXXXXX
        formatted = f"{country_code}{digits}"
    
    return True, formatted

