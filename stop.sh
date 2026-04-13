#!/bin/bash
# Stop bot script

echo "🛑 Stopping bot..."

# Change to script directory
cd "$(dirname "$0")"

# Stop Docker containers
docker-compose down 2>/dev/null

# Stop Python bot processes
BOT_PIDS=$(ps aux | grep -E "[p]ython.*(bot\.py|main\.py)" | awk '{print $2}')
if [ ! -z "$BOT_PIDS" ]; then
    echo "🔪 Killing bot processes: $BOT_PIDS"
    kill -9 $BOT_PIDS 2>/dev/null
fi

echo "✅ Bot stopped successfully!"
