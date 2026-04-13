#!/bin/bash
# Start bot script

echo "🚀 Starting bot..."

# Check and start Docker if needed (for WSL2)
if ! service docker status > /dev/null 2>&1; then
    echo "🐳 Starting Docker..."
    service docker start
    sleep 2
fi

# Change to script directory
cd "$(dirname "$0")"

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "❌ Virtual environment not found!"
    echo "Please run: python -m venv venv && source venv/bin/activate && pip install -r requirements.txt"
    exit 1
fi

# Use Python from virtual environment directly
PYTHON_BIN="./venv/bin/python"

# Stop existing containers if any
echo "🛑 Stopping existing containers..."
docker-compose down 2>/dev/null

# Check for port conflicts
echo "🔍 Checking for port conflicts..."
if lsof -Pi :6379 -sTCP:LISTEN -t >/dev/null 2>&1; then
    echo "⚠️  Warning: Port 6379 (Redis) is in use"
    echo "Attempting to stop local Redis..."
    sudo systemctl stop redis-server 2>/dev/null || sudo service redis-server stop 2>/dev/null || true
fi

if lsof -Pi :5432 -sTCP:LISTEN -t >/dev/null 2>&1; then
    echo "⚠️  Warning: Port 5432 (PostgreSQL) is in use"
    echo "Attempting to stop local PostgreSQL..."
    sudo systemctl stop postgresql 2>/dev/null || sudo service postgresql stop 2>/dev/null || true
fi

# Start Docker containers
echo "📦 Starting Docker containers..."
docker-compose up -d postgres redis

# Wait for PostgreSQL to be ready
echo "⏳ Waiting for PostgreSQL to be ready..."
for i in {1..30}; do
    if docker exec bot-postgres pg_isready -U postgres >/dev/null 2>&1; then
        echo "✅ PostgreSQL is ready!"
        break
    fi
    if [ $i -eq 30 ]; then
        echo "❌ PostgreSQL failed to start in time"
        docker-compose logs postgres
        exit 1
    fi
    sleep 1
done

# Wait for Redis to be ready
echo "⏳ Waiting for Redis to be ready..."
for i in {1..10}; do
    if docker exec bot-redis redis-cli ping >/dev/null 2>&1; then
        echo "✅ Redis is ready!"
        break
    fi
    if [ $i -eq 10 ]; then
        echo "❌ Redis failed to start in time"
        docker-compose logs redis
        exit 1
    fi
    sleep 1
done

# Start the bot
echo "🤖 Starting Telegram bot..."
$PYTHON_BIN bot.py
