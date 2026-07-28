# services/stt.py
"""
Speech-to-Text service using OpenAI Whisper.
Accepts raw audio bytes (WAV/WebM/MP4) and returns transcript string.
"""
import tempfile
import pathlib
import asyncio
from config import cfg


async def transcribe(audio_bytes: bytes, language: str | None = None) -> str:
    """
    Transcribe audio bytes to text.
    language: ISO-639-1 code ("en", "fr", "ar") or None to use config default.
    """
    if not audio_bytes:
        return ""

    # Use config language if caller didn't specify one
    # This prevents Whisper from mis-detecting accented English as Arabic/French
    lang = language or cfg.WHISPER_LANGUAGE or None

    provider = cfg.STT_PROVIDER.lower()

    if provider == "openai-api":
        return await _openai_api_transcribe(audio_bytes, lang)
    else:
        return await _whisper_local_transcribe(audio_bytes, lang)


async def _openai_api_transcribe(audio_bytes: bytes, language: str | None) -> str:
    """Uses OpenAI Whisper API — best accuracy, requires internet."""
    from openai import AsyncOpenAI
    import io

    client = AsyncOpenAI(api_key=cfg.OPENAI_API_KEY)

    # Write to temp file — OpenAI SDK needs a file-like with a name
    with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    try:
        with open(tmp_path, "rb") as audio_file:
            kwargs = dict(
                model="whisper-1",
                file=audio_file,
                response_format="text",
            )
            if language:
                kwargs["language"] = language

            transcript = await client.audio.transcriptions.create(**kwargs)
            return str(transcript).strip()
    finally:
        pathlib.Path(tmp_path).unlink(missing_ok=True)


async def _whisper_local_transcribe(audio_bytes: bytes, language: str | None) -> str:
    """Uses local Whisper model — offline capable, slower on CPU."""
    import whisper

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    try:
        # Load model (cached after first load)
        model = whisper.load_model(cfg.WHISPER_MODEL)
        opts = {}
        if language:
            opts["language"] = language

        result = await asyncio.get_event_loop().run_in_executor(
            None, lambda: model.transcribe(tmp_path, **opts)
        )
        return result["text"].strip()
    finally:
        pathlib.Path(tmp_path).unlink(missing_ok=True)
