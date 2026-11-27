# VisionAid Agent Backend

FastAPI backend for the VisionAid voice agent. It uses Whisper for speech-to-text,
Groq Llama 3.3 for the LangGraph agent, Llama 4 Scout for image descriptions,
and gTTS or OpenAI TTS for speech output.

---

## Architecture

```
Mobile App / Pi
      │
      │  audio (WebM) or text
      ▼
┌─────────────────────────────────────────┐
│           FastAPI Server                │
│                                         │
│  /voice  →  STT → Agent → TTS → MP3   │
│  /text   →       Agent        → JSON  │
│  /ws     →  Real-time WebSocket        │
│  /describe-image → VLM → text + MP3   │
│                                         │
│  ┌─────────────────────────────────┐   │
│  │      LangGraph Agent            │   │
│  │  Groq Llama 3.3 + tools         │   │
│  │                                 │   │
│  │  Tools:                         │   │
│  │  • describe_scene (VLM)         │   │
│  │  • read_text_in_view            │   │
│  │  • save_note / read_notes       │   │
│  │  • get_contacts / initiate_call │   │
│  │  • send_sms                     │   │
│  │  • where_am_i / navigate_to     │   │
│  │  • find_nearby / get_weather    │   │
│  │  • get_time_and_date            │   │
│  │  • add_reminder / list_reminders│   │
│  └─────────────────────────────────┘   │
│                                         │
│  Persistent Storage (TinyDB JSON)       │
│  • contacts  • notes  • reminders       │
│  • profile   • saved places            │
└─────────────────────────────────────────┘
```

---

## Quick Start

### 1. Install dependencies
```bash
cd visionaid-backend
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure environment
```bash
cp .env.example .env
# Edit .env with your API keys
```

### 3. Add mock camera image
```bash
# Add any scene photo as:
cp your_photo.jpg mock/scene.jpg
```

### 4. Run
```bash
python main.py
# Server starts at http://localhost:8000
# Docs at http://localhost:8000/docs
```

---

## API Reference

### `POST /voice`
Full pipeline: audio → transcript → agent → TTS → MP3

**Request:** `multipart/form-data`
- `audio`: audio file (WebM, WAV, MP4)
- `session_id`: string (optional, for conversation continuity)
- `lat`, `lng`: float (user's GPS coordinates)
- `language`: string (optional, e.g. "en", "fr")

**Response:** `audio/mpeg` (MP3 bytes)

Headers returned:
- `X-Session-Id`: session identifier
- `X-Transcript`: what Whisper heard
- `X-Response`: agent's text response (truncated)
- `X-Call-Action`: `phone:name` if agent wants to make a call
- `X-Sms-Action`: `phone:message` if agent wants to send SMS

---

### `POST /text`
Text in → agent → text (+ optional audio) out. Useful for testing.

```json
{
  "text": "What's around me?",
  "session_id": "abc123",
  "lat": 36.7372,
  "lng": 3.0865,
  "return_audio": false
}
```

**Response:**
```json
{
  "session_id": "abc123",
  "transcript": "What's around me?",
  "response": "You are standing on a wide sidewalk...",
  "call_action": "",
  "sms_action": "",
  "audio_b64": "<base64 mp3 if return_audio=true>"
}
```

---

### `POST /describe-image`
Send an image → get a spoken description.

```json
{
  "image_b64": "<base64 JPEG or null for mock>",
  "mode": "scene",
  "return_audio": true
}
```

Modes: `scene` | `objects` | `text` | `product`

---

### `WS /ws`
Real-time WebSocket for the mobile app.

**Client → Server:**
```json
{ "type": "audio",  "data": "<base64 audio>", "session_id": "...", "lat": 0, "lng": 0 }
{ "type": "text",   "data": "navigate to the pharmacy" }
{ "type": "image",  "data": "<base64 jpeg>", "mode": "scene" }
```

**Server → Client:**
```json
{ "type": "transcript", "data": "navigate to the pharmacy" }
{ "type": "response",   "data": "Sure, navigating you to the nearest pharmacy..." }
{ "type": "audio",      "data": "<base64 mp3>" }
{ "type": "action",     "action": "CALL", "phone": "+213555001", "name": "Maman" }
```

---

## Voice Commands (Examples)

| You say | Agent does |
|---------|-----------|
| "What's around me?" | VLM scene description |
| "Read that sign" | OCR on camera view |
| "Call Maman" | Returns CALL_ACTION → app places call |
| "Text Ahmed I'm on my way" | Returns SMS_ACTION → app sends SMS |
| "Navigate to the hospital" | Fetches directions, reads first steps |
| "Find a pharmacy near me" | Searches nearby places |
| "Note that: buy milk tomorrow" | Saves to notepad |
| "What are my notes?" | Reads recent notes |
| "What time is it?" | Returns current time |
| "Remind me to take my medicine in 2 hours" | Saves reminder |
| "What's the weather?" | Fetches weather for user location |
| "Where am I?" | Reverse geocodes GPS coordinates |

---

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Agent framework | LangGraph 0.2 |
| LLM / Reasoning | Groq Llama 3.3 (`llama-3.3-70b-versatile`) |
| Vision / VLM | Groq Llama 4 Scout (`meta-llama/llama-4-scout-17b-16e-instruct`) |
| STT | OpenAI Whisper (API or local) |
| TTS | OpenAI TTS tts-1-hd (or ElevenLabs) |
| Navigation | Google Maps Directions API |
| Places | Google Places API |
| Weather | OpenWeatherMap |
| Storage | TinyDB (JSON flat files) |
| API server | FastAPI + uvicorn |
| Real-time | WebSocket |

---

## Production Notes

- Replace TinyDB with PostgreSQL for multi-user or persistent deployment
- Use Redis for session storage instead of in-memory dict
- Add authentication (JWT) on all endpoints
- Rate limit the `/voice` endpoint (Whisper + LLM calls are expensive)
- Deploy on a server close to the user (latency matters for voice UX)
- Target end-to-end latency: STT ~0.5s + Agent ~1.5s + TTS ~0.4s = ~2.5s total
