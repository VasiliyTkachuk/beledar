# 🚀 Быстрая настройка AI-помощника

## Шаг 1: Получить API ключ DeepSeek

1. Зарегистрируйтесь на https://platform.deepseek.com/
2. Перейдите в раздел API Keys
3. Создайте новый API ключ
4. Скопируйте ключ

## Шаг 2: Добавить ключ в .env

```bash
cd /var/www/bot-beledar
nano .env
```

Добавьте строку:
```
DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxx
```

Сохраните (Ctrl+O, Enter, Ctrl+X)

## Шаг 3: Запустить миграцию

```bash
./venv/bin/python migrations/add_ai_requests_table.py
```

Должно появиться:
```
✅ AI requests table created successfully!
```

## Шаг 4: Перезапустить бота

```bash
./stop.sh
./start.sh
```

## Шаг 5: Проверить работу

1. Откройте бота в Telegram
2. Убедитесь, что у вас PREMIUM тариф
3. В меню должна появиться кнопка "🤖 AI-помощник"
4. Нажмите и задайте вопрос

## ✅ Готово!

AI-помощник настроен и готов к использованию!

## 🔍 Проверка статуса

Проверить, что всё работает:

```bash
# Проверить таблицу
./venv/bin/python -c "
from database.engine import engine
from sqlalchemy import text
import asyncio

async def check():
    async with engine.begin() as conn:
        result = await conn.execute(text('SELECT COUNT(*) FROM ai_requests'))
        count = result.scalar()
        print(f'✅ AI requests table exists! Records: {count}')

asyncio.run(check())
"
```

## ❌ Проблемы?

### API ключ не работает:
- Проверьте, что ключ скопирован полностью
- Убедитесь, что на аккаунте DeepSeek есть баланс

### Кнопка не появляется:
- Убедитесь, что тариф = PREMIUM
- Перезапустите бота
- Проверьте логи: `tail -f logs/bot_*.log`

### Миграция не работает:
- Убедитесь, что PostgreSQL запущен
- Проверьте подключение к БД
- Запустите: `./venv/bin/python -c "from database.engine import engine; import asyncio; asyncio.run(engine.dispose())"`

## 📞 Нужна помощь?

Проверьте подробную документацию: `AI_ASSISTANT_GUIDE.md`

