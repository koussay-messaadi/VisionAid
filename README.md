# VisionAid

**Raspberry Pi obstacle detection, a Groq-powered voice agent and a Kotlin Android app that gives blind users spoken guidance.**

[![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?style=flat-square&logo=langchain&logoColor=white)](https://langchain-ai.github.io/langgraph/)
[![YOLOv8](https://img.shields.io/badge/YOLOv8-042A65?style=flat-square&logo=ultralytics&logoColor=white)](https://docs.ultralytics.com/)
[![OpenVINO](https://img.shields.io/badge/OpenVINO-INT8-0071C5?style=flat-square&logo=intel&logoColor=white)](https://docs.openvino.ai/)
[![Kotlin](https://img.shields.io/badge/Kotlin-Android-7F52FF?style=flat-square&logo=kotlin&logoColor=white)](https://kotlinlang.org/)
[![Raspberry Pi 4](https://img.shields.io/badge/Raspberry%20Pi-4-A22846?style=flat-square&logo=raspberrypi&logoColor=white)](https://www.raspberrypi.com/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker&logoColor=white)](https://docker.com/)

---

## Overview

A cane tells you what is directly in front of you. VisionAid adds spoken context about the surroundings: who is approaching, what a sign says, or where the nearest pharmacy is. Responses take about 2.5 seconds.

There are three parts: a Raspberry Pi 4 runs the obstacle detector locally, a FastAPI + LangGraph backend handles speech, reasoning and tool calls, and a Kotlin Android app handles the microphone, speaker, camera feed and haptics.

## Architecture

```mermaid
flowchart LR
    subgraph Phone["Android client (Kotlin)"]
        UI[MainActivity / AudioRecorder / AudioPlayer]
        WS1[WebSocket : voice + text]
        WS2[WebSocket : MJPEG video]
        UI --- WS1
        UI --- WS2
    end

    subgraph Cloud["AI brain (FastAPI + LangGraph)"]
        API["/voice · /text · /describe-image · /health"]
        STT[Whisper STT]
        AG[LangGraph agent<br/>Groq Llama 3.3 / tools]
        VLM["VLM: Llama 4 Scout<br/>(Groq vision)"]
        TTS[gTTS / optional OpenAI TTS]
        API --> STT --> AG --> TTS
        AG --> VLM
    end

    subgraph Edge["Raspberry Pi 4 (edge)"]
        TOF[VL53L0X ToF sensor]
        GATE{Hardware gate<br/>distance &lt; threshold?}
        OV[YOLOv8 / YOLOv26n<br/>INT8 OpenVINO]
        MJ[MJPEG stream :8080]
        TOF --> GATE
        GATE -->|yes| OV --> MJ
        GATE -->|no: sleep, ~85% lower CPU| MJ
    end

    WS1 <-->|audio / JSON| API
    WS2 <-->|video frames| MJ
    API <-->|MQTT: detections & commands| Edge
```

## Benchmarks (from the IEEE paper)

| Metric | Result |
|---|---|
| Training set | 8,265 images, 28 obstacle classes |
| Detection quality | **90.5 % mAP@0.5** |
| Edge inference | YOLOv8n / YOLOv26n quantized to **INT8 with OpenVINO** on Raspberry Pi 4 |
| ToF hardware gating | **85 % reduction in CPU load** when no obstacle is in range |
| Voice round-trip | **~2.5 s** (STT ~0.5 s + agent ~1.5 s + TTS ~0.4 s) |
| Agent tools | **15** callable tools |
| Mobile transport | Dual WebSocket + live MJPEG |

## Features

**Edge perception**
- Fine-tuned obstacle detector, quantized to INT8 for the Pi 4.
- VL53L0X Time-of-Flight sensor acts as a *hardware gate*: inference only runs when something is close.
- Local MJPEG streaming so the phone can show/verify what the Pi sees.

**Conversational agent** (all 15 tools — see [`backend/tools.py`](backend/tools.py))
`describe_scene` · `read_text_in_view` · `save_note` · `read_notes` · `delete_note` · `get_contacts` · `initiate_call` · `send_sms` · `where_am_i` · `navigate_to` · `find_nearby` · `get_weather` · `get_time_and_date` · `add_reminder` · `list_reminders`

**Android client**
- Native Kotlin, WebSockets for audio/text and for MJPEG video.
- Priority audio interruptions so spoken guidance wins over media playback.
- Settings screen for backend host, Pi host, language and voice profile.

**Research**
- IEEE-format paper: [`paper/visionaid_paper.tex`](paper/visionaid_paper.tex).

## Repository structure

```
VisionAid/
├── backend/           FastAPI server, LangGraph agent, 15 tools, VLM/STT/TTS
│   ├── main.py        HTTP + WebSocket endpoints
│   ├── agent.py       LangGraph state machine
│   ├── tools.py       Tool implementations
│   ├── Dockerfile
│   └── paper/         IEEE paper + result figures
├── android/           Native Kotlin Android app (Gradle)
└── edge-pi/           Raspberry Pi 4 inference node
    ├── inference_pi.py
    ├── vl53l0x.py
    ├── models/        INT8 OpenVINO model
    └── visionaid-edge.service
```

## Quick start

### 1. AI backend

```bash
cd backend
cp .env.example .env          # add your GROQ_API_KEY (and optional Maps/Weather keys)
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python main.py                # http://localhost:8000 · docs at /docs
```

### 2. Docker

```bash
cp backend/.env.example backend/.env
docker compose up --build
curl localhost:8000/health
```

### 3. Android app

Open `android/` in Android Studio (JDK 17), set `backendHost` / `piHost` in the app settings, then run on a device or emulator.

### 4. Raspberry Pi edge node

```bash
cd edge-pi
pip install -r requirements.txt
python inference_pi.py --model models/yolo26n_int8_openvino_model --stream-port 8080
sudo cp visionaid-edge.service /etc/systemd/system/ && sudo systemctl enable --now visionaid-edge
```

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Liveness probe |
| `POST` | `/voice` | Audio in → transcript → agent → MP3 out |
| `POST` | `/text` | Text in → agent JSON (+ optional audio) |
| `POST` | `/describe-image` | Image → VLM description (+ optional audio) |
| `POST` | `/session/reset` | Clear conversation memory |
| `GET` | `/session/{id}` | Inspect a session |
| `WS` | `/ws` | Real-time audio / text / image streaming |

## Results

![YOLO training results](backend/paper/figures/results.png)

![Confusion matrix](backend/paper/figures/confusion_matrix.png)

## Roadmap

- [ ] PostgreSQL + Redis for multi-user sessions (currently TinyDB + in-memory)
- [ ] JWT authentication on all endpoints
- [ ] Local wake-word instead of push-to-talk
- [ ] Haptic navigation cues from the Pi

## Contact

[Mohamed Koussay Ben Messadi](https://github.com/koussay-messaadi) · mohamedkoussay.benmessadi@esprit.tn
