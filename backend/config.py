# config.py
from dotenv import load_dotenv
import os

load_dotenv()

class Config:
    # ── AGENT BRAIN (Groq — free, 14,400 requests/day) ───────────────
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL:   str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

    # ── IMAGE DESCRIPTION (Gemini direct — no LangChain) ─────────────
    # Only used for image description, one direct API call per photo
    # Free tier: 15 requests/minute — plenty for image description
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")

    # ── TTS ───────────────────────────────────────────────────────────
    TTS_PROVIDER:  str = os.getenv("TTS_PROVIDER", "gtts")
    TTS_LANGUAGE:  str = os.getenv("TTS_LANGUAGE", "en")
    TTS_VOICE:     str = os.getenv("TTS_VOICE", "nova")
    ELEVENLABS_API_KEY: str = os.getenv("ELEVENLABS_API_KEY", "")
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")

    # ── STT ───────────────────────────────────────────────────────────
    STT_PROVIDER:    str = os.getenv("STT_PROVIDER", "whisper-local")
    WHISPER_MODEL:   str = os.getenv("WHISPER_MODEL", "base")
    WHISPER_LANGUAGE: str = os.getenv("WHISPER_LANGUAGE", "en")  # Force language — prevents wrong accent detection

    # ── Maps / Location ───────────────────────────────────────────────
    GOOGLE_MAPS_API_KEY:  str = os.getenv("GOOGLE_MAPS_API_KEY", "")
    OPENWEATHER_API_KEY:  str = os.getenv("OPENWEATHER_API_KEY", "")

    # ── App ───────────────────────────────────────────────────────────
    APP_HOST: str = os.getenv("APP_HOST", "0.0.0.0")
    APP_PORT: int = int(os.getenv("APP_PORT", "8000"))
    DEBUG:    bool = os.getenv("DEBUG", "true").lower() == "true"

    # ── User profile ──────────────────────────────────────────────────
    USER_NAME:         str   = os.getenv("USER_NAME", "User")
    USER_HOME_ADDRESS: str   = os.getenv("USER_HOME_ADDRESS", "")
    USER_LAT:          float = float(os.getenv("USER_LAT", "0.0"))
    USER_LNG:          float = float(os.getenv("USER_LNG", "0.0"))

cfg = Config()
