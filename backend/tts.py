# services/tts.py
"""
Text-to-Speech service.
Primary:  gTTS (Google Text-to-Speech) — free, no API key needed, natural voice
Fallback: pyttsx3 system TTS — fully offline, robotic but instant

gTTS uses Google Translate's TTS engine under the hood.
It's free with no key, just needs an internet connection.
Audio quality is clear and natural — much better than robotic system TTS.
"""
import io
import asyncio
from config import cfg


async def synthesize(text: str) -> bytes:
    """
    Returns raw MP3 audio bytes for the given text.
    The mobile app plays these bytes directly through the earbuds.
    """
    if not text or not text.strip():
        return b""

    provider = cfg.TTS_PROVIDER.lower()

    if provider == "gtts":
        return await _gtts_synthesize(text)
    elif provider == "openai":
        return await _openai_tts(text)
    elif provider == "elevenlabs":
        return await _elevenlabs_tts(text)
    else:
        return await _gtts_synthesize(text)  # default to gtts


async def _gtts_synthesize(text: str) -> bytes:
    """
    Free TTS using gTTS (Google Translate engine).
    No API key needed. Requires internet.
    Returns MP3 bytes.
    """
    from gtts import gTTS

    def _generate():
        tts = gTTS(
            text=text,
            lang=cfg.TTS_LANGUAGE,   # "en", "fr", "ar" etc.
            slow=False,
        )
        mp3_buffer = io.BytesIO()
        tts.write_to_fp(mp3_buffer)
        mp3_buffer.seek(0)
        return mp3_buffer.read()

    # gTTS is synchronous — run in executor so we don't block the async server
    result = await asyncio.get_event_loop().run_in_executor(None, _generate)
    return result


async def _openai_tts(text: str) -> bytes:
    """OpenAI TTS — high quality but requires paid API key."""
    from openai import AsyncOpenAI
    client = AsyncOpenAI(api_key=cfg.OPENAI_API_KEY)
    response = await client.audio.speech.create(
        model="tts-1-hd",
        voice=cfg.TTS_VOICE,
        input=text,
        speed=0.95,
        response_format="mp3",
    )
    return response.content


async def _elevenlabs_tts(text: str) -> bytes:
    """ElevenLabs TTS — highest quality but requires paid API key."""
    import httpx
    VOICE_ID = "21m00Tcm4TlvDq8ikWAM"
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE_ID}"
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            url,
            headers={
                "xi-api-key": cfg.ELEVENLABS_API_KEY,
                "Content-Type": "application/json",
            },
            json={
                "text": text,
                "model_id": "eleven_multilingual_v2",
                "voice_settings": {"stability": 0.6, "similarity_boost": 0.8},
            },
            timeout=15.0,
        )
        resp.raise_for_status()
        return resp.content
