import asyncio
import json
import time
import threading

import board
import busio
import adafruit_vl53l0x
import cv2

from flask import Flask, Response
from picamera2 import Picamera2
from ultralytics import YOLO
from websockets.asyncio.server import serve

# =========================
# 1. Flask app
# =========================
app = Flask(__name__)

# =========================
# 2. Hardware / AI init
# =========================
print("Initializing Distance Sensor...")
i2c = busio.I2C(board.SCL, board.SDA)
sensor = adafruit_vl53l0x.VL53L0X(i2c)

print("Warming up Camera V2...")
picam2 = Picamera2()
config = picam2.create_still_configuration(main={"size": (640, 480)})
picam2.configure(config)
picam2.start()

# Prevent simultaneous camera access from Flask + YOLO thread
camera_lock = threading.Lock()

print("Loading YOLO Nano model...")
model = YOLO("yolo26n_int8_openvino_model", task="detect")

# =========================
# 3. State / config
# =========================
connected_apps = set()

TRIGGER_DISTANCE_MM = 1200
COOLDOWN_SECONDS = 2.0
CONFIDENCE_THRESHOLD = 0.5

# =========================
# 4. Camera helpers
# =========================
def safe_capture_frame():
    """Capture a frame safely from Picamera2."""
    with camera_lock:
        return picam2.capture_array()


# =========================
# 5. Flask routes
# =========================
def generate_frames():
    """Continuous MJPEG stream for app preview."""
    while True:
        try:
            frame = safe_capture_frame()
            small_frame = cv2.resize(frame, (320, 240))
            ok, buffer = cv2.imencode(".jpg", small_frame)
            if not ok:
                continue

            frame_bytes = buffer.tobytes()
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n"
            )

            time.sleep(0.05)

        except Exception as e:
            print(f"[Flask video_feed] Error: {e}")
            time.sleep(0.2)


@app.route("/video_feed")
def video_feed():
    return Response(
        generate_frames(),
        mimetype="multipart/x-mixed-replace; boundary=frame"
    )


@app.route("/snapshot")
def snapshot():
    """Single JPEG frame for Android / AI snapshot usage."""
    try:
        frame = safe_capture_frame()
        ok, buffer = cv2.imencode(".jpg", frame)
        if not ok:
            return Response("Failed to encode image", status=500)

        return Response(buffer.tobytes(), mimetype="image/jpeg")

    except Exception as e:
        return Response(f"Snapshot error: {e}", status=500)


def run_flask():
    """Run Flask in background thread."""
    app.run(host="0.0.0.0", port=5000, threaded=True, use_reloader=False)


# =========================
# 6. WebSocket helpers
# =========================
async def broadcast_to_app(alert_data):
    """Send JSON to all connected WebSocket clients."""
    if not connected_apps:
        return

    message = json.dumps(alert_data)
    dead_connections = set()

    for ws in connected_apps.copy():
        try:
            await ws.send(message)
        except Exception as e:
            print(f"[WebSocket] Send failed: {e}")
            dead_connections.add(ws)

    for ws in dead_connections:
        connected_apps.discard(ws)


async def websocket_handler(websocket):
    """
    websockets 16 handler:
    receives only one argument (the connection object).
    """
    print("📱 Mobile App Connected to WebSocket!")
    connected_apps.add(websocket)

    try:
        # Immediate test message so Postman shows something right away
        await websocket.send(json.dumps({
            "status": "connected",
            "message": "WebSocket connection established successfully"
        }))

        await websocket.wait_closed()

    except Exception as e:
        print(f"[WebSocket] Client error: {e}")

    finally:
        print("📱 Mobile App Disconnected.")
        connected_apps.discard(websocket)


# =========================
# 7. Vision logic
# =========================
def process_vision(distance):
    """
    Run YOLO detection and return alert JSON if objects are found.
    """
    try:
        frame = safe_capture_frame()

        results = model.predict(
            frame,
            imgsz=320,
            stream=False,
            verbose=False
        )

        detections = []

        if not results or len(results) == 0:
            return None

        for box in results[0].boxes:
            confidence = float(box.conf[0])
            if confidence < CONFIDENCE_THRESHOLD:
                continue

            cls_id = int(box.cls[0])
            label = model.names[cls_id]

            x_center = float(box.xywh[0][0])

            # 640px width split into 3 zones
            if x_center < 213:
                pos = "left"
            elif x_center > 426:
                pos = "right"
            else:
                pos = "center"

            detections.append({
                "label": label,
                "position": pos,
                "confidence": round(confidence, 2)
            })

        if detections:
            return {
                "distance_mm": distance,
                "alerts": detections,
                "timestamp": time.time()
            }

        return None

    except Exception as e:
        print(f"[Vision] Error: {e}")
        return None


# =========================
# 8. Sensor loop
# =========================
async def distance_sensor_loop():
    """Continuously monitor distance sensor and trigger AI."""
    last_trigger = 0.0

    while True:
        try:
            dist = sensor.range

            # Optional debug line:
            # print(f"[Sensor] Distance: {dist} mm")

            now = time.time()
            if dist < TRIGGER_DISTANCE_MM and (now - last_trigger) > COOLDOWN_SECONDS:
                last_trigger = now  # apply cooldown immediately

                print(f"⚠️ Obstacle at {dist} mm! Triggering AI...")

                # process_vision is blocking, so run it in a thread
                vision_data = await asyncio.to_thread(process_vision, dist)

                if vision_data:
                    print(f"📡 WebSocket Broadcast: {vision_data}")
                    await broadcast_to_app(vision_data)
                else:
                    print("👀 No detection found by YOLO, nothing sent.")

        except Exception as e:
            print(f"[Sensor] Error: {e}")

        await asyncio.sleep(0.05)


# =========================
# 9. Main
# =========================
async def main():
    # Start Flask in background
    threading.Thread(target=run_flask, daemon=True).start()

    print("🎥 Video Stream: http://raspberrypi.local:5000/video_feed")
    print("📸 Snapshot URL: http://raspberrypi.local:5000/snapshot")
    print("🔌 WebSocket URL: ws://raspberrypi.local:8765")

    # Start WebSocket server
    async with serve(websocket_handler, "0.0.0.0", 8765):
        print("🚀 All Systems Online.")
        await distance_sensor_loop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("System shutdown.")
    finally:
        try:
            picam2.stop()
        except Exception:
            pass