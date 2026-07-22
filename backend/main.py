# main.py
"""
VisionAid Backend — FastAPI application

Endpoints:
  POST /voice          → Full pipeline: audio → STT → agent → TTS → MP3 back
  POST /text           → Text in → agent → text out (for testing)
  POST /describe-image → Image → VLM → description text
  WS   /ws             → WebSocket for real-time streaming interaction
  GET  /health         → Health check
"""
import asyncio
import base64
import json
import uuid
from typing import Optional

from fastapi import FastAPI, UploadFile, File, Form, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, JSONResponse
from pydantic import BaseModel

from agent import run_agent
from stt import transcribe
from tts import synthesize
from vlm import describe_scene
from store import update_profile
from config import cfg

app = FastAPI(
    title="VisionAid Agent API",
    description="Voice assistant backend for the VisionAid blind assistance system",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory session store (use Redis in production)
_sessions: dict[str, list[dict]] = {}


# ─── Models ───────────────────────────────────────────────────────────────────

class TextRequest(BaseModel):
    text: str
    session_id: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    return_audio: bool = False

class ImageRequest(BaseModel):
    image_b64: Optional[str] = None   # base64 JPEG. None = use mock
    mode: str = "scene"               # scene | objects | text | product
    return_audio: bool = True

class SessionReset(BaseModel):
    session_id: str


# ─── Health ───────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"status": "ok", "version": "1.0.0"}


# ─── Voice pipeline ───────────────────────────────────────────────────────────

@app.post("/voice")
async def voice_endpoint(
    audio: UploadFile = File(...),
    session_id: str   = Form(default=""),
    lat: float        = Form(default=0.0),
    lng: float        = Form(default=0.0),
    language: str     = Form(default=""),
):
    """
    Full voice pipeline:
      1. Receive audio file (WebM/WAV/MP4 from mobile mic)
      2. Transcribe with Whisper
      3. Run agent
      4. Synthesize response with TTS
      5. Return MP3 audio + JSON metadata
    """
    audio_bytes = await audio.read()

    # Step 1: STT
    transcript = await transcribe(audio_bytes, language=language or None)
    if not transcript:
        error_text = "Sorry, I didn't catch that. Could you repeat?"
        audio_out = await synthesize(error_text)
        return Response(
            content=audio_out,
            media_type="audio/mpeg",
            headers={"X-Transcript": "", "X-Response": error_text},
        )

    # Step 2: Agent
    sid = session_id or str(uuid.uuid4())
    history = _sessions.get(sid, [])
    context = {"lat": lat, "lng": lng} if lat or lng else {}

    response_text, updated_history = await run_agent(transcript, history, context)
    _sessions[sid] = updated_history[-20:]  # Keep last 10 turns (20 messages)

    # Step 3: TTS
    audio_out = await synthesize(response_text)

    return Response(
        content=audio_out,
        media_type="audio/mpeg",
        headers={
            "X-Session-Id":  sid,
            "X-Transcript":  transcript,
            "X-Response":    response_text[:500],
            "X-Call-Action": _extract_action(response_text, "CALL_ACTION"),
            "X-Sms-Action":  _extract_action(response_text, "SMS_ACTION"),
        },
    )


# ─── Text-only endpoint (for testing / debugging) ─────────────────────────────

@app.post("/text")
async def text_endpoint(req: TextRequest):
    """
    Text in, text (+ optionally audio) out.
    Useful for testing without a microphone.
    """
    sid = req.session_id or str(uuid.uuid4())
    history = _sessions.get(sid, [])
    context = {}
    if req.lat or req.lng:
        context = {"lat": req.lat or 0.0, "lng": req.lng or 0.0}

    response_text, updated_history = await run_agent(req.text, history, context)
    _sessions[sid] = updated_history[-20:]

    result: dict = {
        "session_id":  sid,
        "transcript":  req.text,
        "response":    response_text,
        "call_action": _extract_action(response_text, "CALL_ACTION"),
        "sms_action":  _extract_action(response_text, "SMS_ACTION"),
    }

    if req.return_audio:
        audio_bytes = await synthesize(response_text)
        result["audio_b64"] = base64.b64encode(audio_bytes).decode()

    return JSONResponse(result)


# ─── Image description ────────────────────────────────────────────────────────

@app.post("/describe-image")
async def describe_image_endpoint(req: ImageRequest):
    """
    Accepts an image (base64) and returns a spoken description.
    mode: scene | objects | text | product
    If image_b64 is omitted, uses the mock Pi camera image.
    """
    description = await describe_scene(image_b64=req.image_b64, mode=req.mode)

    result: dict = {"description": description, "mode": req.mode}

    if req.return_audio:
        audio_bytes = await synthesize(description)
        result["audio_b64"] = base64.b64encode(audio_bytes).decode()

    return JSONResponse(result)


# ─── Session management ────────────────────────────────────────────────────────

@app.post("/session/reset")
async def reset_session(req: SessionReset):
    """Clears conversation history for a session."""
    _sessions.pop(req.session_id, None)
    return {"message": f"Session {req.session_id} cleared."}


@app.get("/session/{session_id}")
async def get_session(session_id: str):
    """Returns the conversation history for a session."""
    history = _sessions.get(session_id, [])
    return {"session_id": session_id, "turns": len(history) // 2, "history": history}


# ─── WebSocket — real-time streaming ─────────────────────────────────────────

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    """
    WebSocket protocol:

    Client → Server (JSON):
      { "type": "audio",   "data": "<base64_audio>", "session_id": "...", "lat": 0, "lng": 0 }
      { "type": "text",    "data": "user message",   "session_id": "..." }
      { "type": "image",   "data": "<base64_jpeg>",  "mode": "scene" }
      { "type": "ping" }

    Server → Client (JSON):
      { "type": "transcript",  "data": "what whisper heard" }
      { "type": "response",    "data": "agent text response" }
      { "type": "audio",       "data": "<base64_mp3>" }
      { "type": "action",      "action": "CALL", "phone": "...", "name": "..." }
      { "type": "error",       "message": "..." }
      { "type": "pong" }
    """
    await ws.accept()
    sid = str(uuid.uuid4())

    try:
        while True:
            raw = await ws.receive_text()
            msg = json.loads(raw)
            msg_type = msg.get("type")

            if msg_type == "ping":
                await ws.send_json({"type": "pong"})
                continue

            # Use provided session_id or persist this connection's sid
            session_id = msg.get("session_id", sid)
            history = _sessions.get(session_id, [])

            # ── Audio message ──────────────────────────────────────────
            if msg_type == "audio":
                audio_bytes = base64.b64decode(msg["data"])
                transcript = await transcribe(audio_bytes)

                if not transcript:
                    await ws.send_json({"type": "error", "message": "Could not transcribe audio."})
                    continue

                await ws.send_json({"type": "transcript", "data": transcript})

            # ── Text message ───────────────────────────────────────────
            elif msg_type == "text":
                transcript = msg["data"]

            # ── Image only (describe without conversation) ─────────────
            elif msg_type == "image":
                image_b64 = msg.get("data")
                mode = msg.get("mode", "scene")
                description = await describe_scene(image_b64=image_b64, mode=mode)
                audio_bytes = await synthesize(description)
                await ws.send_json({"type": "response", "data": description})
                await ws.send_json({
                    "type": "audio",
                    "data": base64.b64encode(audio_bytes).decode(),
                })
                continue

            else:
                await ws.send_json({"type": "error", "message": f"Unknown type: {msg_type}"})
                continue

            # ── Run agent ──────────────────────────────────────────────
            context = {}
            lat = msg.get("lat")
            lng = msg.get("lng")
            if lat or lng:
                context = {"lat": lat or 0.0, "lng": lng or 0.0}
                # ✅ Save real phone GPS into the profile store so tools
                # (where_am_i, navigate_to, find_nearby, get_weather) use it
                update_profile(lat=lat or 0.0, lng=lng or 0.0)

            response_text, updated_history = await run_agent(transcript, history, context)
            _sessions[session_id] = updated_history[-20:]

            await ws.send_json({"type": "response", "data": response_text})

            # Check for native app actions
            call_action = _extract_action(response_text, "CALL_ACTION")
            sms_action  = _extract_action(response_text, "SMS_ACTION")
            if call_action:
                parts = call_action.split(":")
                await ws.send_json({"type": "action", "action": "CALL",
                                    "phone": parts[0], "name": parts[1] if len(parts) > 1 else ""})
            if sms_action:
                parts = sms_action.split(":", 1)
                await ws.send_json({"type": "action", "action": "SMS",
                                    "phone": parts[0], "message": parts[1] if len(parts) > 1 else ""})

            # Synthesize and send audio
            clean_response = _clean_actions(response_text)
            audio_bytes = await synthesize(clean_response)
            await ws.send_json({
                "type": "audio",
                "data": base64.b64encode(audio_bytes).decode(),
            })

    except WebSocketDisconnect:
        _sessions.pop(sid, None)
    except Exception as e:
        try:
            await ws.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _extract_action(text: str, prefix: str) -> str:
    """Extract action payload like CALL_ACTION:phone:name from agent response."""
    for line in text.splitlines():
        if line.startswith(f"{prefix}:"):
            return line[len(prefix)+1:]
    return ""

def _clean_actions(text: str) -> str:
    """Remove action lines before sending to TTS."""
    lines = [l for l in text.splitlines()
             if not l.startswith("CALL_ACTION:") and not l.startswith("SMS_ACTION:")]
    return "\n".join(lines).strip()


# ─── Run ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host=cfg.APP_HOST, port=cfg.APP_PORT, reload=cfg.DEBUG)
