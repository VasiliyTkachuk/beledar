#!/bin/bash
# Check bot status

echo "📊 Bot Status"
echo "============="

# Change to script directory
cd "$(dirname "$0")"

# Check Python version
if [ -f ".python-version" ]; then
    echo "🐍 Python version: $(cat .python-version)"
fi

# Check bot process
BOT_PID=$(ps aux | grep "[p]ython.*bot.py" | awk '{print $2}')
if [ ! -z "$BOT_PID" ]; then
    echo "🤖 Bot: RUNNING (PID: $BOT_PID)"
    # Show memory usage
    ps aux | grep "[p]ython.*bot.py" | awk '{print "   Memory: " $4 "% | CPU: " $3 "%"}'
else
    echo "🤖 Bot: STOPPED"
fi

echo ""
echo "📦 Docker Containers:"
docker compose ps

echo ""
echo "📝 Recent logs (last 15 lines):"
if [ -f "logs/bot_startup.log" ]; then
    echo "--- Startup log ---"
    tail -5 logs/bot_startup.log 2>/dev/null
    echo ""
fi
tail -10 logs/bot_*.log 2>/dev/null | grep -v "^=" || echo "No logs found"
