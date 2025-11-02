#!/usr/bin/env python3
"""
Quick test to verify FlowPilot backend is running
"""
import requests
import json

print("🔍 FlowPilot API Test")
print("=" * 40)
print()

# Test backend root endpoint
try:
    print("Testing http://localhost:8000/api ...")
    response = requests.get("http://localhost:8000/api", timeout=5)

    if response.status_code == 200:
        print("✅ Backend is running!")
        data = response.json()
        print(f"   Response: {data}")
    else:
        print(f"❌ Backend returned HTTP {response.status_code}")

except requests.exceptions.ConnectionError:
    print("❌ Cannot connect to backend")
    print("   Make sure it's running:")
    print("   cd backend && python3 -m uvicorn main:app --reload --port 8000")
    exit(1)
except Exception as e:
    print(f"❌ Error: {e}")
    exit(1)

print()

# Test demo_state endpoint
try:
    print("Testing http://localhost:8000/api/demo_state ...")
    response = requests.get("http://localhost:8000/api/demo_state", timeout=5)

    if response.status_code == 200:
        print("✅ State endpoint working!")
        data = response.json()
        print(f"   Tasks: {len(data.get('tasks', []))}")
    else:
        print(f"❌ State endpoint returned HTTP {response.status_code}")

except Exception as e:
    print(f"❌ Error: {e}")

print()
print("🎯 Backend is ready! Now:")
print("   1. Open http://localhost:3000 in your browser")
print("   2. Click 'Sync All' to connect to Google")
print("   3. Try: 'remind me to call mom tomorrow at 7pm'")
