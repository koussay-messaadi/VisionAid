# VisionAid edge node (Raspberry Pi 4)

Runs the INT8 OpenVINO obstacle detector locally and exposes an MJPEG stream + JSON state to the Android app. A VL53L0X ToF sensor gates inference: when nothing is within range the loop sleeps — the source of the **85 % CPU reduction** reported in the paper.

## Wiring (VL53L0X → Raspberry Pi 4)

| VL53L0X | Pi 4 GPIO | Note |
|---|---|---|
| VIN | 3V3 (pin 1) | **not 5 V** |
| GND | GND (pin 6) | |
| SDA | GPIO2 / SDA (pin 3) | enable I2C |
| SCL | GPIO3 / SCL (pin 5) | enable I2C |
| XSHUT | GPIO17 (optional) | shutdown / address change |

```bash
sudo raspi-config          # Interface Options -> I2C -> enable
sudo apt install python3-picamera2 i2c-tools
i2cdetect -y 1             # sensor should appear at 0x29
```

## Install & run

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python vl53l0x.py                       # sanity-check the sensor

python inference_pi.py \
  --model models/yolo26n_int8_openvino_model \
  --threshold 150 --stream-port 8080
```

Then open:

- `http://<pi-ip>:8080/stream.mjpg` — annotated MJPEG feed
- `http://<pi-ip>:8080/state` — `{distance_cm, gate_open, detections, inference_ms, fps}`

Add `--mqtt-broker <host>` to publish the same JSON state to `visionaid/edge/detections`.

## Run at boot

```bash
sudo cp visionaid-edge.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now visionaid-edge
journalctl -u visionaid-edge -f
```

## Model

`models/yolo26n_int8_openvino_model/` contains the INT8 OpenVINO graph (`.xml` + `.bin` + `metadata.yaml`) — verified to run on a Raspberry Pi 4 CPU. Re-train/re-quantize from `backend/Yolo.ipynb` and re-export here.
