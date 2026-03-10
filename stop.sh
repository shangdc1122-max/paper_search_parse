#!/bin/bash

echo "🛑 Stopping Real-Time Reviewer..."

if screen -list | grep -q "backend"; then
    screen -X -S backend quit
    echo "✓ Backend stopped"
else
    echo "  Backend not running"
fi

if screen -list | grep -q "frontend"; then
    screen -X -S frontend quit
    echo "✓ Frontend stopped"
else
    echo "  Frontend not running"
fi

echo "✅ All services stopped"
