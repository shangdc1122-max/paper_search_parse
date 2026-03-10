#!/bin/bash

echo "🚀 Starting Real-Time Reviewer..."

# 检查 screen 会话是否已存在
if screen -list | grep -q "backend"; then
    echo "⚠️  Backend already running"
else
    echo "📦 Starting backend..."
    screen -dmS backend bash -c "cd /Users/shangdacheng/Desktop/Recommend_realtime_paper/backend && export PYTHONPATH=/Users/shangdacheng/Desktop/Recommend_realtime_paper/backend && /Users/shangdacheng/Desktop/Recommend_realtime_paper/.venv/bin/python run_app.py"
    sleep 3
fi

if screen -list | grep -q "frontend"; then
    echo "⚠️  Frontend already running"
else
    echo "🎨 Starting frontend..."
    screen -dmS frontend bash -c "cd /Users/shangdacheng/Desktop/Recommend_realtime_paper/frontend && pnpm dev"
    sleep 2
fi

echo ""
echo "✅ Services started!"
echo "📊 Backend:  http://localhost:8000"
echo "   API Docs: http://localhost:8000/docs"
echo "🎨 Frontend: http://localhost:5173"
echo ""
echo "📝 Useful commands:"
echo "  - View backend logs:  screen -r backend"
echo "  - View frontend logs: screen -r frontend"
echo "  - Detach from screen: Press Ctrl+A then D"
echo "  - Stop all services:  ./stop.sh"
echo "  - Check status:       ./status.sh"
