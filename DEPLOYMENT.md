# 📦 Развертывание на хостинге Beget

Это руководство поможет вам развернуть Telegram бота на хостинге Beget.

## 🔧 Требования

- VPS или выделенный сервер на Beget с доступом по SSH
- Python 3.10+
- PostgreSQL или возможность установки Docker
- Минимум 512 MB RAM

## 📋 Шаг 1: Подключение к серверу

```bash
ssh your_username@your_server.beget.tech
```

## 📋 Шаг 2: Установка зависимостей

### Установка PostgreSQL (если не установлен)

```bash
sudo apt update
sudo apt install postgresql postgresql-contrib
```

### Установка Redis (опционально)

```bash
sudo apt install redis-server
sudo systemctl start redis-server
sudo systemctl enable redis-server
```

## 📋 Шаг 3: Создание базы данных

```bash
sudo -u postgres psql

# В консоли PostgreSQL:
CREATE DATABASE bot_beledar;
CREATE USER bot_user WITH ENCRYPTED PASSWORD 'your_strong_password';
GRANT ALL PRIVILEGES ON DATABASE bot_beledar TO bot_user;
\q
```

## 📋 Шаг 4: Загрузка проекта

### Вариант 1: Через Git (рекомендуется)

```bash
cd /home/your_username/
git clone <your-repo-url> bot-beledar
cd bot-beledar
```

### Вариант 2: Через SCP

Локально:
```bash
scp -r /var/www/bot-beledar your_username@your_server.beget.tech:/home/your_username/
```

## 📋 Шаг 5: Настройка окружения

```bash
cd /home/your_username/bot-beledar

# Создать виртуальное окружение
python3 -m venv venv
source venv/bin/activate

# Установить зависимости
pip install --upgrade pip
pip install -r requirements.txt
```

## 📋 Шаг 6: Конфигурация

Отредактируйте файл `.env`:

```bash
nano .env
```

Установите правильные значения:

```env
BOT_TOKEN=8436682722:AAEv_YOU9bv-IqNQyYY1zaclRuvKxjXA3F0
ADMIN_IDS=your_telegram_id

DB_HOST=localhost
DB_PORT=5432
DB_NAME=bot_beledar
DB_USER=bot_user
DB_PASSWORD=your_strong_password

REDIS_HOST=localhost
REDIS_PORT=6379

DEBUG=False
```

## 📋 Шаг 7: Запуск через systemd (рекомендуется)

Создайте systemd service:

```bash
sudo nano /etc/systemd/system/bot-beledar.service
```

Содержимое файла:

```ini
[Unit]
Description=Bot Beledar - Telegram Bot Platform
After=network.target postgresql.service redis.service

[Service]
Type=simple
User=your_username
WorkingDirectory=/home/your_username/bot-beledar
Environment="PATH=/home/your_username/bot-beledar/venv/bin"
ExecStart=/home/your_username/bot-beledar/venv/bin/python /home/your_username/bot-beledar/bot.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Запустите сервис:

```bash
sudo systemctl daemon-reload
sudo systemctl start bot-beledar
sudo systemctl enable bot-beledar
sudo systemctl status bot-beledar
```

## 📋 Шаг 8: Управление ботом

### Проверка статуса
```bash
sudo systemctl status bot-beledar
```

### Просмотр логов
```bash
sudo journalctl -u bot-beledar -f
# или
tail -f /home/your_username/bot-beledar/logs/bot_*.log
```

### Перезапуск
```bash
sudo systemctl restart bot-beledar
```

### Остановка
```bash
sudo systemctl stop bot-beledar
```

## 🔒 Безопасность

### Настройка firewall

```bash
# Разрешить SSH
sudo ufw allow ssh

# Разрешить PostgreSQL только локально
sudo ufw allow from 127.0.0.1 to any port 5432

# Включить firewall
sudo ufw enable
```

### Ограничение прав

```bash
chmod 600 .env
chmod 600 credentials.json  # если используется Google Calendar
```

## 🔄 Обновление бота

```bash
cd /home/your_username/bot-beledar

# Получить последние изменения
git pull

# Активировать окружение
source venv/bin/activate

# Обновить зависимости
pip install -r requirements.txt

# Перезапустить бота
sudo systemctl restart bot-beledar
```

## 📊 Мониторинг

### Настройка логирования

Логи автоматически сохраняются в `logs/` с ротацией каждые 7 дней.

### Мониторинг ресурсов

```bash
# Проверка использования памяти
ps aux | grep python

# Проверка использования диска
df -h

# Проверка логов
tail -f logs/bot_*.log
```

## 🐛 Решение проблем

### Бот не запускается

1. Проверьте логи:
```bash
sudo journalctl -u bot-beledar -n 50
```

2. Проверьте подключение к БД:
```bash
psql -U bot_user -d bot_beledar -h localhost
```

3. Проверьте Redis:
```bash
redis-cli ping
```

### Бот не отвечает

1. Проверьте статус:
```bash
sudo systemctl status bot-beledar
```

2. Проверьте токен бота через BotFather в Telegram

3. Проверьте интернет соединение:
```bash
ping api.telegram.org
```

## 📝 Полезные команды

```bash
# Просмотр активных процессов Python
ps aux | grep python

# Остановка процесса вручную
kill <PID>

# Проверка портов
netstat -tulpn | grep LISTEN

# Очистка старых логов
find logs/ -name "*.log" -mtime +30 -delete
```

## 🎯 Рекомендации для продакшена

1. **Используйте HTTPS** для webhook (вместо polling)
2. **Настройте мониторинг** (например, Prometheus + Grafana)
3. **Включите автоматические бэкапы** базы данных
4. **Используйте Nginx** как reverse proxy
5. **Настройте SSL сертификаты** (Let's Encrypt)
6. **Включите rate limiting** для защиты от DDoS
7. **Регулярно обновляйте** зависимости

## 📞 Поддержка

Если возникли проблемы:
1. Проверьте логи бота и системные логи
2. Проверьте документацию в README.md
3. Создайте issue в репозитории проекта
