#!/bin/bash
# Start bot script for WSL2 (without Docker)

echo "🚀 Starting bot on WSL2..."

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

# Check if PostgreSQL is running
echo "🐘 Checking PostgreSQL..."
if ! pg_isready -q; then
    echo "❌ PostgreSQL is not running. Starting it..."
    sudo systemctl start postgresql
    sleep 3
    if ! pg_isready -q; then
        echo "❌ Failed to start PostgreSQL"
        exit 1
    fi
fi
echo "✅ PostgreSQL is running"

# Check if Redis is running
echo "🔴 Checking Redis..."
if ! redis-cli ping > /dev/null 2>&1; then
    echo "❌ Redis is not running. Starting it..."
    sudo systemctl start redis-server
    sleep 2
    if ! redis-cli ping > /dev/null 2>&1; then
        echo "❌ Failed to start Redis"
        exit 1
    fi
fi
echo "✅ Redis is running"

# Check if .env file exists
if [ ! -f ".env" ]; then
    echo "❌ .env file not found!"
    echo "Please create .env file with your configuration"
    exit 1
fi

# Start the bot
echo "🤖 Starting Telegram bot..."
$PYTHON_BIN bot.py
