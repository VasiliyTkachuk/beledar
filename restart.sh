#!/bin/bash
# Restart bot script

echo "🔄 Restarting bot..."

# Change to script directory
cd "$(dirname "$0")"

# Stop bot (non-interactive)
./stop.sh < /dev/null

# Wait a bit
sleep 2

# Start bot in background
nohup ./start.sh > logs/bot_startup.log 2>&1 &

echo "✅ Bot restarted in background"
echo "📝 Check logs/bot_startup.log for startup logs"
