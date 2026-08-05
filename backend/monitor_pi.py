"""
Pi WebSocket Monitor
Connects to the Raspberry Pi sensor script on port 8765
and prints every obstacle alert it receives in real-time.

Usage:
    python monitor_pi.py <PI_IP>
    e.g. python monitor_pi.py 192.168.1.50
"""
import asyncio
import json
import sys
import websockets
from datetime import datetime

PI_IP = sys.argv[1] if len(sys.argv) > 1 else input("Enter Pi IP address: ").strip()
URL   = f"ws://{PI_IP}:8765"

async def monitor():
    print(f"\n🔌 Connecting to Pi sensor at {URL} ...\n")
    try:
        async with websockets.connect(URL) as ws:
            print("✅ Connected! Waiting for obstacle alerts...\n")
            async for message in ws:
                ts   = datetime.now().strftime("%H:%M:%S")
                try:
                    data = json.loads(message)
                    dist = data.get("distance_mm", "?")
                    alerts = data.get("alerts", [])
                    print(f"[{ts}] ⚠️  {dist}mm  →  {', '.join(alerts)}")
                except Exception:
                    print(f"[{ts}] RAW: {message}")
    except ConnectionRefusedError:
        print(f"❌ Could not connect to {URL}")
        print("   Make sure the Pi sensor script is running.")
    except KeyboardInterrupt:
        print("\nMonitor stopped.")

asyncio.run(monitor())
