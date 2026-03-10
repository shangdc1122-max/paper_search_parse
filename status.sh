#!/bin/bash

echo "📊 Real-Time Reviewer Status"
echo "=============================="

# 检查后端
if screen -list | grep -q "backend"; then
    echo "✅ Backend:  Running (screen session active)"
    if curl -s http://localhost:8000/health > /dev/null 2>&1; then
        echo "   Health:   OK ✓"
        echo "   URL:      http://localhost:8000"
        echo "   API Docs: http://localhost:8000/docs"
    else
        echo "   Health:   Failed ✗ (not responding)"
    fi
else
    echo "❌ Backend:  Stopped"
fi

echo ""

# 检查前端
if screen -list | grep -q "frontend"; then
    echo "✅ Frontend: Running (screen session active)"
    if curl -s http://localhost:5173 > /dev/null 2>&1; then
        echo "   Health:   OK ✓"
        echo "   URL:      http://localhost:5173"
    else
        echo "   Health:   Failed ✗ (not responding)"
    fi
else
    echo "❌ Frontend: Stopped"
fi

echo ""
echo "📋 Screen Sessions:"
screen -ls 2>&1 | grep -E "backend|frontend" || echo "  No sessions found"

echo ""
echo "💡 Tips:"
echo "  - Start services:     ./start.sh"
echo "  - Stop services:      ./stop.sh"
echo "  - View backend logs:  screen -r backend"
echo "  - View frontend logs: screen -r frontend"
