# 🤖 Bot Beledar - Commands Reference

## 🚀 Quick Start

### First Time Setup

```bash
# 1. Установка pyenv (если еще не установлен)
curl https://pyenv.run | bash

# 2. Добавьте в ~/.bashrc (уже сделано)
# export PYENV_ROOT="$HOME/.pyenv"
# [[ -d $PYENV_ROOT/bin ]] && export PATH="$PYENV_ROOT/bin:$PATH"
# eval "$(pyenv init - bash)"

# 3. Перезагрузите shell
source ~/.bashrc

# 4. Установите Python 3.12.8
cd /var/www/bot-beledar
pyenv install 3.12.8
pyenv local 3.12.8

# 5. Создайте виртуальное окружение
python -m venv venv

# 6. Активируйте окружение и установите зависимости
source venv/bin/activate
pip install -r requirements.txt

# 7. Настройте .env файл
cp .env.example .env  # если есть
nano .env
```

## 📋 Management Scripts

### Start Bot
```bash
./start.sh
# Запускает Docker контейнеры и бота
# Docker будет автоматически запущен если не активен
```

### Stop Bot
```bash
./stop.sh
# Останавливает бота
# Спросит, нужно ли остановить Docker контейнеры
```

### Restart Bot
```bash
./restart.sh
# Перезапускает бота в фоновом режиме
# Логи пишутся в logs/bot_startup.log
```

### Check Status
```bash
./status.sh
# Показывает статус бота, Docker контейнеров и последние логи
```

## 🐍 Python Environment

### Check Python Version
```bash
python --version
# Должна быть: Python 3.12.8
```

### Activate Virtual Environment
```bash
source venv/bin/activate
# После активации в начале строки появится (venv)
```

### Deactivate Virtual Environment
```bash
deactivate
```

### Update Dependencies
```bash
source venv/bin/activate
pip install -r requirements.txt --upgrade
```

## 🐳 Docker Commands

### Check Docker Status
```bash
service docker status
```

### Start Docker (WSL2)
```bash
service docker start
```

### View Containers
```bash
docker compose ps
```

### Start Containers
```bash
docker compose up -d postgres redis
```

### Stop Containers
```bash
docker compose stop postgres redis
```

### View Container Logs
```bash
# PostgreSQL logs
docker compose logs -f postgres

# Redis logs
docker compose logs -f redis
```

### Connect to PostgreSQL
```bash
docker exec -it bot-postgres psql -U postgres -d bot_beledar
```

### Connect to Redis
```bash
docker exec -it bot-redis redis-cli
```

## 📝 Logs

### View Bot Logs (real-time)
```bash
tail -f logs/bot_*.log
```

### View Startup Logs
```bash
tail -f logs/bot_startup.log
```

### Search for Errors
```bash
grep ERROR logs/bot_*.log
```

### View Last 50 Lines
```bash
tail -50 logs/bot_*.log
```

## 🗄️ Database Management

### Reset Database
```bash
source venv/bin/activate
python reset_db.py
```

### Seed Test Data
```bash
source venv/bin/activate
python seed_data.py
```

### Clear Data
```bash
source venv/bin/activate
python clear_data.py
```

### Run Migrations
```bash
source venv/bin/activate
alembic upgrade head
```

### Create New Migration
```bash
source venv/bin/activate
alembic revision --autogenerate -m "Description of changes"
```

### Check Database Tables
```bash
docker exec -it bot-postgres psql -U postgres -d bot_beledar -c "\dt"
```

### Check Row Counts
```bash
docker exec -it bot-postgres psql -U postgres -d bot_beledar -c "
SELECT 
    'business_owners' as table_name, COUNT(*) as count FROM business_owners
UNION ALL
SELECT 'clients', COUNT(*) FROM clients
UNION ALL
SELECT 'services', COUNT(*) FROM services
UNION ALL
SELECT 'bookings', COUNT(*) FROM bookings;
"
```

## 🔍 Process Management

### Find Bot Process
```bash
ps aux | grep "[p]ython.*bot.py"
```

### Kill Bot Process Manually
```bash
# Найдите PID
ps aux | grep "[p]ython.*bot.py"

# Остановите процесс
kill <PID>

# Или принудительно
kill -9 <PID>
```

### Check Port Usage
```bash
# Check if a port is in use
netstat -tulpn | grep <PORT>
```

## 🛠️ Troubleshooting

### Bot Won't Start
```bash
# 1. Проверьте Docker
service docker status
service docker start

# 2. Проверьте виртуальное окружение
ls -la venv/bin/python
./venv/bin/python --version

# 3. Проверьте зависимости
source venv/bin/activate
pip list | grep -E "(aiogram|pydantic)"

# 4. Проверьте логи
tail -50 logs/bot_*.log
```

### Import Errors (Module Not Found)
```bash
# Убедитесь что используете правильный Python
which python
# Должен быть: /var/www/bot-beledar/venv/bin/python

# Переустановите зависимости
source venv/bin/activate
pip install -r requirements.txt --force-reinstall
```

### Docker Connection Error
```bash
# Проверьте Docker daemon
service docker status

# Запустите Docker
service docker start

# Проверьте контейнеры
docker compose ps

# Пересоздайте контейнеры
docker compose down
docker compose up -d postgres redis
```

### Database Connection Error
```bash
# Проверьте что PostgreSQL запущен
docker compose ps | grep postgres

# Проверьте логи PostgreSQL
docker compose logs postgres

# Пересоздайте базу
docker compose down
docker compose up -d postgres
sleep 5
source venv/bin/activate
python reset_db.py
```

## 📊 Monitoring

### Watch Bot Status
```bash
watch -n 2 ./status.sh
```

### Monitor Logs in Real-Time
```bash
tail -f logs/bot_*.log | grep -E "(ERROR|WARNING|INFO)"
```

### Check System Resources
```bash
# CPU and Memory
htop

# Disk Usage
df -h

# Bot Memory Usage
ps aux | grep "[p]ython.*bot.py" | awk '{print "Memory: " $4 "% | CPU: " $3 "%"}'
```

## 🔄 Update & Maintenance

### Update Code from Git
```bash
# Остановите бота
./stop.sh

# Получите изменения
git pull

# Проверьте изменения в зависимостях
git diff requirements.txt

# Обновите зависимости если нужно
source venv/bin/activate
pip install -r requirements.txt --upgrade

# Запустите бота
./start.sh
```

### Backup Database
```bash
# Export database
docker exec bot-postgres pg_dump -U postgres bot_beledar > backup_$(date +%Y%m%d_%H%M%S).sql

# Import database
cat backup_file.sql | docker exec -i bot-postgres psql -U postgres -d bot_beledar
```

## 📱 Testing

### Test Bot Locally
```bash
source venv/bin/activate
python bot.py
# Ctrl+C to stop
```

### Run Tests (if available)
```bash
source venv/bin/activate
pytest
```

## 🔐 Environment Variables

### View Current Environment
```bash
cat .env
```

### Edit Environment
```bash
nano .env
# После изменений перезапустите бота
./restart.sh
```

## 📞 Quick Reference

| Command | Description |
|---------|-------------|
| `./start.sh` | Запустить бота |
| `./stop.sh` | Остановить бота |
| `./restart.sh` | Перезапустить бота |
| `./status.sh` | Проверить статус |
| `tail -f logs/bot_*.log` | Просмотр логов |
| `source venv/bin/activate` | Активировать venv |
| `python --version` | Проверить версию Python |
| `docker compose ps` | Статус контейнеров |
| `service docker start` | Запустить Docker |

---

**Note:** Все команды предполагают, что вы находитесь в директории `/var/www/bot-beledar`
