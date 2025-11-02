#!/bin/bash

echo "🔍 FlowPilot Connection Test"
echo "============================"
echo ""

# Test backend
echo "Testing backend (http://localhost:8000/api)..."
BACKEND_RESPONSE=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/api)

if [ "$BACKEND_RESPONSE" = "200" ]; then
    echo "✅ Backend is running and responding"
    curl -s http://localhost:8000/api | jq .
else
    echo "❌ Backend is NOT responding (HTTP $BACKEND_RESPONSE)"
    echo "   Make sure the backend is running:"
    echo "   cd backend && python3 -m uvicorn main:app --reload --port 8000"
fi

echo ""

# Test frontend
echo "Testing frontend (http://localhost:3000)..."
FRONTEND_RESPONSE=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:3000)

if [ "$FRONTEND_RESPONSE" = "200" ]; then
    echo "✅ Frontend is serving"
else
    echo "❌ Frontend is NOT serving (HTTP $FRONTEND_RESPONSE)"
    echo "   Make sure the frontend is running:"
    echo "   cd frontend && python3 -m http.server 3000"
fi

echo ""
echo "🎯 If both tests pass, open http://localhost:3000 in your browser!"
