"""Constants for business owner handlers."""

# Menu button texts that should not be processed by FSM handlers
MENU_BUTTON_TEXTS = [
    "🏢 Мой бизнес",
    "📊 Статистика",
    "📋 Услуги",
    "🛒 Товары",
    "👥 Клиенты",
    "📅 Записи",
    "⚙️ Настройки",
    "💰 Подписка",
    "❓ Помощь",
]

# Template names mapping
TEMPLATE_NAMES = {
    "beauty": "💇 Салон красоты",
    "fitness": "🏋️ Фитнес-клуб",
    "cafe": "☕️ Кафе/Ресторан",
    "auto": "🚗 Автосервис",
    "medical": "🏥 Медицинский центр",
    "blank": "✨ Пустой шаблон"
}

# Service type icons and names
SERVICE_TYPE_ICONS = {
    "scheduled": "⏰",
    "on_demand": "📝",
    "instant": "⚡"
}

SERVICE_TYPE_NAMES = {
    "scheduled": "По расписанию",
    "on_demand": "По заявке",
    "instant": "Мгновенная"
}

# Status emojis
STATUS_EMOJI = {
    "setup": "⚙️",
    "active": "✅",
    "suspended": "⏸",
    "deleted": "🗑"
}

# Day names translation
DAY_NAMES_RU = {
    'Monday': 'Пн',
    'Tuesday': 'Вт',
    'Wednesday': 'Ср',
    'Thursday': 'Чт',
    'Friday': 'Пт',
    'Saturday': 'Сб',
    'Sunday': 'Вс'
}

# Subscription plan emojis
PLAN_EMOJI = {
    "FREE": "🆓",
    "BASIC": "⭐️",
    "PREMIUM": "💎"
}

