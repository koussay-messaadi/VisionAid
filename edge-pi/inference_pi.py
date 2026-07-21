#!/usr/bin/env python3
"""VisionAid edge node: INT8 OpenVINO obstacle detection with VL53L0X gating.

The ToF sensor is the power switch: when no obstacle is within ``--threshold``
centimetres the inference loop sleeps and the camera stream carries a simple
"clear" overlay. This is the hardware gate that removes ~85% of the CPU load
measured in the IEEE paper.

Outputs:
  * MJPEG stream   http://<pi>:8080/stream.mjpg
  * JSON state     http://<pi>:8080/state
  * MQTT (optional) visionaid/edge/detections

Usage:
    python inference_pi.py --model models/yolo26n_int8_openvino_model \\
        --threshold 150 --stream-port 8080
"""
from __future__ import annotations

import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np
from openvino.runtime import Core

try:
    from vl53l0x import VL53L0X
except ImportError:  # sensor absent (e.g. desktop dry-run)
    VL53L0X = None  # type: ignore[assignment]


class SharedState:
    """Thread-safe snapshot of the latest edge-node observation."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.data = {
            "status": "starting",
            "distance_cm": None,
            "gate_open": False,
            "detections": [],
            "inference_ms": 0.0,
            "fps": 0.0,
        }

    def update(self, **changes: object) -> None:
        with self._lock:
            self.data.update(changes)

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self.data)

    def snapshot_public(self) -> dict:
        """JSON-safe view (the raw video frame is never serialised)."""
        return {key: value for key, value in self.snapshot().items() if key != "frame"}


STATE = SharedState()


class ResultHandler(BaseHTTPRequestHandler):
    """Minimal MJPEG + JSON endpoint, deliberately dependency-free."""

    def do_GET(self) -> None:  # noqa: N802 - stdlib naming
        if self.path.startswith("/state"):
            body = json.dumps(STATE.snapshot_public()).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)
        elif self.path.startswith("/stream.mjpg"):
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=FRAME")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            while True:
                state = STATE.snapshot()
                frame = state.get("frame")
                if frame is None:
                    continue
                ok, encoded = cv2.imencode(".jpg", frame)
                if not ok:
                    continue
                chunk = encoded.tobytes()
                self.wfile.write(b"--FRAME\r\n")
                self.wfile.write(b"Content-Type: image/jpeg\r\n")
                self.wfile.write(f"Content-Length: {len(chunk)}\r\n\r\n".encode())
                self.wfile.write(chunk)
                self.wfile.write(b"\r\n")
        elif self.path.startswith("/health"):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, fmt: str, *args: object) -> None:
        pass  # keep the edge node quiet


def decode_yolo(output: np.ndarray, confidence: float, input_size: int) -> list[dict]:
    """Decode a YOLOv8 OpenVINO [1, 4+nc, N] output into detections."""
    pred = np.asarray(output)[0]
    if pred.ndim != 2 or pred.shape[0] <= 4:
        return []
    results = []
    for idx in range(pred.shape[1]):
        scores = pred[4:, idx]
        class_id = int(np.argmax(scores))
        score = float(scores[class_id])
        if score < confidence:
            continue
        x, y, w, h = (float(v) for v in pred[:4, idx])
        results.append({
            "class_id": class_id,
            "confidence": round(score, 3),
            "box": [
                round((x - w / 2) / input_size, 4),
                round((y - h / 2) / input_size, 4),
                round(w / input_size, 4),
                round(h / input_size, 4),
            ],
        })
    return results[:20]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", default="models/yolo26n_int8_openvino_model",
                        help="Directory containing .xml and .bin")
    parser.add_argument("--camera", type=int, default=0, help="OpenCV camera index")
    parser.add_argument("--threshold", type=float, default=150.0,
                        help="ToF distance in cm below which inference runs")
    parser.add_argument("--conf", type=float, default=0.5)
    parser.add_argument("--input-size", type=int, default=640)
    parser.add_argument("--stream-port", type=int, default=8080)
    parser.add_argument("--mqtt-broker", default="", help="Optional MQTT broker host")
    args = parser.parse_args()

    import pathlib

    model_dir = pathlib.Path(args.model)
    xml = next(model_dir.glob("*.xml"), None)
    bin_file = next(model_dir.glob("*.bin"), None)
    if xml is None or bin_file is None:
        raise SystemExit(f"OpenVINO model (.xml + .bin) not found in {model_dir}")

    core = Core()
    compiled = core.compile_model(str(xml), device_name="CPU")
    infer_request = compiled.create_infer_request()
    input_name = compiled.inputs[0].get_any_name()

    sensor = VL53L0X() if VL53L0X is not None else None
    if sensor is not None and not sensor.start():
        print("[WARN] VL53L0X unavailable - gate permanently open", flush=True)
        sensor = None

    client = None
    if args.mqtt_broker:
        import paho.mqtt.client as mqtt

        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="visionaid-edge")
        client.connect(args.mqtt_broker, 1883, 60)
        client.loop_start()

    server = ThreadingHTTPServer(("0.0.0.0", args.stream_port), ResultHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"[INFO] MJPEG stream on http://0.0.0.0:{args.stream_port}/stream.mjpg", flush=True)

    capture = cv2.VideoCapture(args.camera)
    if not capture.isOpened():
        raise SystemExit(f"Cannot open camera {args.camera}")

    frames = 0
    last_report = time.time()
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                time.sleep(0.05)
                continue

            distance = sensor.read_range_mm() / 10.0 if sensor else 0.0
            gate_open = distance <= args.threshold if sensor else True
            detections: list[dict] = []
            inference_ms = 0.0

            if gate_open:
                resized = cv2.resize(frame, (args.input_size, args.input_size))
                blob = resized[:, :, ::-1].transpose(2, 0, 1).astype(np.float32) / 255.0
                started = time.perf_counter()
                infer_request.infer({input_name: blob[None, ...]})
                output = infer_request.get_output_tensor().data
                inference_ms = (time.perf_counter() - started) * 1000
                detections = decode_yolo(output, args.conf, args.input_size)

                for det in detections:
                    x, y, w, h = det["box"]
                    x1, y1 = int(x * frame.shape[1]), int(y * frame.shape[0])
                    x2, y2 = int((x + w) * frame.shape[1]), int((y + h) * frame.shape[0])
                    cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                    cv2.putText(frame, f"{det['confidence']:.2f}", (x1, max(y1 - 6, 12)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)

            cv2.putText(frame, f"ToF {distance:5.0f} cm | gate {'OPEN' if gate_open else 'SLEEP'}",
                        (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                        (0, 255, 0) if gate_open else (0, 0, 255), 2)

            frames += 1
            now = time.time()
            if now - last_report >= 1.0:
                STATE.update(status="running", frame=frame.copy(), distance_cm=round(distance, 1),
                             gate_open=gate_open, detections=detections,
                             inference_ms=round(inference_ms, 1),
                             fps=round(frames / (now - last_report), 1))
                frames, last_report = 0, now
                if client:
                    client.publish("visionaid/edge/detections", json.dumps(STATE.snapshot_public()))
            else:
                STATE.update(frame=frame.copy(), distance_cm=round(distance, 1),
                             gate_open=gate_open, detections=detections,
                             inference_ms=round(inference_ms, 1))
    except KeyboardInterrupt:
        print("\n[INFO] stopping edge node", flush=True)
    finally:
        capture.release()
        server.shutdown()
        if client:
            client.loop_stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
