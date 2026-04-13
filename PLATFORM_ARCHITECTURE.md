# 🏗️ Архитектура платформы Bot Beledar

**Версия:** 3.0  
**Дата:** Октябрь 2025  
**Архитектура:** Multi-Tenant SaaS

---

## 🎯 Концепция

**Bot Beledar** - это SaaS-платформа для создания Telegram ботов для бизнеса.

### Ключевая идея: Multi-Tenancy

**Один бот → Множество независимых бизнесов → Каждый со своими клиентами**

### Участники системы

1. **Администратор платформы (Вы)**
   - Управляет всей системой
   - Контролирует пользователей и бизнесы
   - Получает платежи за подписки
   - Делает рассылки

2. **Владельцы бизнеса (Клиенты платформы)**
   - Регистрируются в боте
   - Создают свои виртуальные боты
   - Настраивают услуги и расписание
   - Получают уникальные ссылки для клиентов
   - Управляют записями и клиентами
   - Платят подписку (FREE/BASIC/PREMIUM)

3. **Конечные пользователи (Клиенты бизнесов)**
   - Переходят по уникальной ссылке бизнеса
   - Записываются на услуги
   - Видят свою историю записей
   - Получают уведомления (в разработке)

---

## 🏗️ Архитектурная диаграмма

### Общая схема

```
┌─────────────────────────────────────────────────┐
│       TELEGRAM API (Bot API)                    │
│       t.me/bot_beledar                          │
└─────────────────────────────────────────────────┘
                      ↕
┌─────────────────────────────────────────────────┐
│       BOT APPLICATION (bot.py)                  │
│       - aiogram 3.x                             │
│       - async/await                             │
│       - FSM для диалогов                        │
└─────────────────────────────────────────────────┘
         ↕              ↕              ↕
┌───────────────┐  ┌───────────┐  ┌───────────┐
│   HANDLERS    │  │ MIDDLEWARE│  │  STATES   │
│               │  │           │  │           │
│ start.py      │  │ database  │  │ Business  │
│ business_     │  │ logging   │  │ Service   │
│   owner.py    │  │           │  │ Client    │
│ client_       │  └───────────┘  │ Admin     │
│   appointments│                 └───────────┘
│ admin.py      │
└───────────────┘
         ↕
┌─────────────────────────────────────────────────┐
│       DATABASE LAYER                            │
│       - SQLAlchemy 2.0 (async ORM)             │
│       - asyncpg driver                          │
└─────────────────────────────────────────────────┘
         ↕                           ↕
┌───────────────────┐       ┌───────────────────┐
│   POSTGRESQL 16   │       │    REDIS 7        │
│                   │       │                   │
│ Multi-tenant DB   │       │ FSM Storage       │
│ business_id       │       │ Session data      │
│ isolation         │       │                   │
└───────────────────┘       └───────────────────┘
```

---

## 🗃️ Архитектура базы данных

### Multi-Tenancy стратегия

Используется **Shared Database + Row-Level Isolation**:
- Одна база данных для всех
- Каждая запись привязана к `business_id`
- Данные изолированы на уровне строк

### Основные таблицы

```sql
-- ПЛАТФОРМА --

business_owners
├── id (PK)
├── telegram_id (UNIQUE)
├── username
├── first_name
├── last_name
├── phone
├── email
├── is_blocked
├── created_at
└── updated_at

businesses
├── id (PK)
├── owner_id (FK -> business_owners)
├── name
├── slug (UNIQUE) -- для deep links
├── description
├── phone
├── category
├── is_active
├── created_at
└── updated_at

subscriptions
├── id (PK)
├── business_id (FK -> businesses, UNIQUE)
├── plan (enum: FREE/BASIC/PREMIUM)
├── status (enum: TRIAL/ACTIVE/EXPIRED)
├── start_date
├── end_date
├── amount (decimal)
├── trial_days
├── created_at
└── updated_at

bot_templates
├── id (PK)
├── name
├── category
├── description
├── icon
├── default_services (JSONB)
└── created_at

-- БИЗНЕС-ДАННЫЕ --

services
├── id (PK)
├── business_id (FK -> businesses)
├── name
├── description
├── service_type (enum: SCHEDULED/ON_DEMAND/INSTANT)
├── duration (int, nullable)
├── delivery_days (int, nullable)
├── price (decimal)
├── is_active
├── created_at
└── updated_at

end_users (клиенты бизнеса)
├── id (PK)
├── business_id (FK -> businesses)
├── telegram_id
├── username
├── first_name
├── last_name
├── phone
├── created_at
├── updated_at
└── UNIQUE(business_id, telegram_id)

appointments
├── id (PK)
├── business_id (FK -> businesses)
├── service_id (FK -> services)
├── user_id (FK -> end_users)
├── appointment_time
├── status (enum: PENDING/CONFIRMED/COMPLETED/CANCELLED)
├── notes
├── created_at
└── updated_at
```

### Индексы для производительности

```sql
-- Быстрый поиск бизнеса по slug
CREATE INDEX idx_businesses_slug ON businesses(slug);

-- Быстрый поиск по владельцу
CREATE INDEX idx_businesses_owner ON businesses(owner_id);

-- Изоляция по business_id
CREATE INDEX idx_services_business ON services(business_id);
CREATE INDEX idx_end_users_business ON end_users(business_id);
CREATE INDEX idx_appointments_business ON appointments(business_id);

-- Поиск записей по дате
CREATE INDEX idx_appointments_time ON appointments(appointment_time);

-- Поиск по telegram_id
CREATE INDEX idx_business_owners_telegram ON business_owners(telegram_id);
CREATE INDEX idx_end_users_telegram ON end_users(business_id, telegram_id);
```

---

## 🔀 Поток данных

### Сценарий 1: Регистрация владельца бизнеса

```
1. Пользователь → /start
   ↓
2. Bot проверяет наличие в business_owners
   ↓
3. Если нет → Создает запись
   ↓
4. Проверяет наличие бизнесов
   ↓
5. Если нет → Предлагает создать бизнес
   ↓
6. FSM: BusinessCreationStates
   ├─ choosing_template
   ├─ entering_name
   ├─ entering_description
   ├─ entering_phone
   ├─ choosing_plan
   └─ confirming
   ↓
7. Создается:
   - Business (slug генерируется из name + owner_id + timestamp)
   - Subscription (план + 14 дней trial)
   - Services (если выбран шаблон)
   ↓
8. Владелец получает Dashboard с уникальной ссылкой
```

### Сценарий 2: Клиент записывается на услугу

```
1. Клиент открывает deep link:
   t.me/bot?start=biz_salon_krasota_123
   ↓
2. Bot извлекает slug из deep link
   ↓
3. Находит business по slug
   ↓
4. Проверяет/создает end_user для этого business_id
   ↓
5. Показывает клиентский интерфейс
   ↓
6. FSM: ClientAppointmentStates
   ├─ choosing_service
   ├─ choosing_date
   ├─ choosing_time
   └─ confirming
   ↓
7. Создается appointment:
   - business_id
   - service_id
   - user_id (end_user)
   - appointment_time
   - status = PENDING
   ↓
8. Уведомление владельцу (TODO)
```

### Сценарий 3: Админ меняет подписку

```
1. Admin → /admin
   ↓
2. Поиск пользователя/бизнеса
   ↓
3. Выбор бизнеса
   ↓
4. Выбор нового плана
   ↓
5. UPDATE subscriptions SET plan = 'PREMIUM'
   ↓
6. Лимиты применяются при следующем действии
```

---

## 🔐 Изоляция данных (Multi-Tenancy)

### Принцип изоляции

Каждый запрос к данным **обязательно** фильтруется по `business_id`:

```python
# ПРАВИЛЬНО ✅
services = await session.execute(
    select(Service).where(
        and_(
            Service.business_id == current_business_id,
            Service.is_active == True
        )
    )
)

# НЕПРАВИЛЬНО ❌ (может показать данные других бизнесов)
services = await session.execute(
    select(Service).where(Service.is_active == True)
)
```

### Защита от утечки данных

1. **Context Management** - FSM хранит `current_business_id`
2. **Query Filters** - все запросы фильтруются по `business_id`
3. **Deep Link Validation** - проверка существования бизнеса
4. **Admin Access Control** - проверка `ADMIN_IDS`

---

## 🌐 Deep Links система

### Генерация Deep Links

```python
def generate_business_slug(name: str, owner_id: int) -> str:
    """
    Генерирует уникальный slug для бизнеса.
    
    Формат: {sanitized_name}_{owner_id}_{timestamp}
    Пример: salon_krasota_123_1633024800
    """
    slug_base = re.sub(r'[^a-z0-9_]', '', name.lower().replace(' ', '_'))
    timestamp = int(time.time())
    return f"{slug_base}_{owner_id}_{timestamp}"[:100]
```

### Типы ссылок

1. **Web Link** (для браузера):
   ```
   https://t.me/bot_beledar?start=biz_salon_krasota_123_1633024800
   ```

2. **Telegram Deep Link** (для приложения):
   ```
   tg://resolve?domain=bot_beledar&start=biz_salon_krasota_123_1633024800
   ```

### Обработка Deep Links

```python
@router.message(CommandStart())
async def start_handler(message: Message, state: FSMContext):
    # Извлечение deep link
    args = message.text.split(maxsplit=1)
    deep_link = args[1] if len(args) > 1 else None
    
    if deep_link and deep_link.startswith('biz_'):
        # Клиентский контекст
        slug = deep_link.replace('biz_', '')
        business = await get_business_by_slug(slug)
        
        if business:
            await show_client_interface(message, business, state)
        else:
            await message.answer("❌ Бизнес не найден")
    else:
        # Контекст владельца
        owner = await get_or_create_owner(message.from_user)
        await show_owner_interface(message, owner, state)
```

---

## 🧩 FSM (Finite State Machine)

### Зачем нужен FSM?

- Управление многошаговыми диалогами
- Хранение промежуточных данных
- Возможность отмены на любом этапе
- Изоляция состояний разных пользователей

### Группы состояний

```python
# Создание бизнеса
class BusinessCreationStates(StatesGroup):
    choosing_template = State()
    entering_name = State()
    entering_category = State()
    entering_description = State()
    entering_phone = State()
    choosing_plan = State()
    confirming = State()

# Управление услугами
class ServiceManagementStates(StatesGroup):
    adding_service = State()
    choosing_service_type = State()
    entering_name = State()
    entering_description = State()
    entering_duration = State()
    entering_delivery_days = State()
    entering_price = State()
    confirming = State()

# Запись клиента
class ClientAppointmentStates(StatesGroup):
    choosing_service = State()
    choosing_date = State()
    choosing_time = State()
    entering_notes = State()
    confirming = State()

# Админка
class AdminStates(StatesGroup):
    searching = State()
    changing_subscription = State()
    creating_broadcast = State()
    entering_broadcast_text = State()
    confirming_broadcast = State()
```

### Хранение данных в FSM

```python
# Сохранение
await state.update_data(
    business_id=123,
    service_type='SCHEDULED',
    service_name='Стрижка'
)

# Получение
data = await state.get_data()
business_id = data.get('business_id')

# Очистка
await state.clear()
   ```

---

## 🔄 Lifecycle бизнеса

### Создание

1. Владелец регистрируется (`/start`)
2. Выбирает "Создать бизнес"
3. Выбирает метод:
   - "Создать с нуля" → Пустой бизнес
   - "Создать из шаблона" → Шаблон + предзаполненные услуги
4. Заполняет информацию (name, description, phone)
5. Выбирает тариф (FREE/BASIC/PREMIUM)
6. Подтверждает создание
7. **Результат:**
   - Business (is_active=True)
   - Subscription (status=TRIAL, trial_days=14)
   - Services (если шаблон)
   - Уникальный slug для deep link

### Использование

- Владелец добавляет/редактирует услуги
- Владелец делится ссылкой с клиентами
- Клиенты записываются через deep link
- Владелец видит записи в Dashboard
- Владелец подтверждает/отменяет записи

### Удаление

**Мягкое удаление** (is_active=False):
- Бизнес остается в БД
- Недоступен для клиентов
- Можно восстановить через админку или SQL

**Жесткое удаление** (DELETE):
- Удаляется из БД со всеми связанными данными
- Невозможно восстановить
- Рекомендуется только для тестовых данных

---

## 💳 Система подписок

### Тарифные планы

```python
class SubscriptionPlan(str, Enum):
    FREE = 'free'
    BASIC = 'basic'
    PREMIUM = 'premium'
```

### Лимиты по тарифам

| Возможность            | FREE | BASIC    | PREMIUM    |
|------------------------|------|----------|------------|
| Кол-во бизнесов        | 1    | 1        | ∞          |
| Кол-во услуг           | 3    | 20       | ∞          |
| Записей/месяц          | 20   | ∞        | ∞          |
| Аналитика              | ✅   | ✅✅     | ✅✅✅     |
| Уведомления            | ❌   | ✅       | ✅         |
| Поддержка              | ❌   | ✅       | ✅✅       |
| Цена                   | 0₽   | 999₽/мес | 1999₽/мес  |
| Пробный период         | -    | 14 дней  | 14 дней    |

### Проверка лимитов

```python
async def can_add_service(business: Business, session: AsyncSession) -> bool:
    """Проверка возможности добавления услуги."""
    subscription = await session.scalar(
        select(Subscription).where(Subscription.business_id == business.id)
    )
    
    if subscription.plan == SubscriptionPlan.PREMIUM:
        return True
    
    # Подсчет существующих услуг
    count = await session.scalar(
        select(func.count(Service.id))
        .where(and_(
            Service.business_id == business.id,
            Service.is_active == True
        ))
    )
    
    limits = {
        SubscriptionPlan.FREE: 3,
        SubscriptionPlan.BASIC: 20
    }
    
    return count < limits.get(subscription.plan, 0)
```

---

## 🔒 Безопасность

### 1. Изоляция данных

✅ **Реализовано:**
- Row-level isolation по `business_id`
- Проверка прав доступа в каждом handler
- Валидация deep links

### 2. Аутентификация

✅ **Реализовано:**
- Telegram ID как уникальный идентификатор
- Admin access через `ADMIN_IDS` в .env
- Блокировка пользователей

### 3. Валидация данных

✅ **Реализовано:**
- Pydantic для конфигурации
- SQLAlchemy constraints
- Проверка форматов (телефон, email)

⚠️ **TODO:**
- Rate limiting для защиты от спама
- Input sanitization для предотвращения инъекций
- HTTPS webhook вместо polling

### 4. Секреты

✅ **Реализовано:**
- Хранение в `.env` файле
- `.gitignore` для защиты
- Не логируются в консоль

---

## 📈 Масштабирование

### Горизонтальное масштабирование

**Возможно** запустить несколько экземпляров бота:

1. **Polling mode** - не поддерживает (конфликт getUpdates)
2. **Webhook mode** - поддерживает через load balancer

```
┌──────────────┐
│ Load Balance │
│    (Nginx)   │
└──────────────┘
       ↓
    ┌─────┬─────┬─────┐
    │Bot 1│Bot 2│Bot 3│
    └─────┴─────┴─────┘
         ↓
    ┌──────────┐
    │PostgreSQL│
    │  Redis   │
    └──────────┘
```

### Оптимизация производительности

1. **Connection Pooling** - уже настроен в SQLAlchemy
2. **Redis для кеша** - используется для FSM
3. **Индексы БД** - добавлены для всех частых запросов
4. **Async/await** - все операции асинхронные

### Рекомендации для роста

- **< 100 бизнесов:** Текущая архитектура идеальна
- **100-1000 бизнесов:** Добавить кеширование запросов
- **1000-10000 бизнесов:** Перейти на webhook + горизонтальное масштабирование
- **> 10000 бизнесов:** Рассмотреть шардинг БД

---

## 🧪 Тестирование архитектуры

### Юнит-тесты

```python
# tests/test_isolation.py
async def test_business_isolation():
    """Проверка изоляции данных бизнесов."""
    # Создать 2 бизнеса
    biz1 = await create_business("Business 1", owner1)
    biz2 = await create_business("Business 2", owner2)
    
    # Добавить услуги
    service1 = await add_service(biz1, "Service 1")
    service2 = await add_service(biz2, "Service 2")
    
    # Проверить изоляцию
    services_biz1 = await get_services(biz1.id)
    assert len(services_biz1) == 1
    assert services_biz1[0].id == service1.id
```

### Нагрузочное тестирование

```bash
# Использовать локust для нагрузочных тестов
locust -f tests/load_test.py --host https://api.telegram.org
```

---

## 📊 Мониторинг

### Логирование

```python
# middleware/logging.py
logger.info(f"User {user_id} accessed business {business_id}")
logger.error(f"Failed to create appointment: {error}")
```

### Метрики

Рекомендуется добавить:
- **Prometheus** - сбор метрик
- **Grafana** - визуализация
- **Sentry** - отслеживание ошибок

```python
# Примеры метрик
- appointments_created_total
- businesses_created_total  
- subscription_revenue_monthly
- api_requests_duration_seconds
```

---

## 🚀 Деплой и DevOps

### Docker Compose

```yaml
version: '3.8'

services:
  postgres:
    image: postgres:16-alpine
    volumes:
      - postgres_data:/var/lib/postgresql/data
  
  redis:
    image: redis:7-alpine
    volumes:
      - redis_data:/var/lib/redis
  
  bot:
    build: .
    depends_on:
      - postgres
      - redis
    env_file:
      - .env
```

### CI/CD Pipeline (рекомендуется)

```yaml
# .github/workflows/deploy.yml
name: Deploy Bot
on:
  push:
    branches: [ main ]

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      - name: Deploy to server
        run: |
          ssh user@server 'cd /var/www/bot-beledar && git pull && docker-compose up -d --build'
```

---

## 📝 Заключение

Архитектура Bot Beledar построена на принципах:

✅ **Модульность** - легко добавлять новые функции  
✅ **Масштабируемость** - поддержка роста  
✅ **Безопасность** - изоляция данных  
✅ **Производительность** - async/await + индексы  
✅ **Простота** - понятная структура кода

**Платформа готова к использованию и масштабированию!** 🚀

---

**Версия:** 3.0  
**Дата:** Октябрь 2025  
**Статус:** Production Ready