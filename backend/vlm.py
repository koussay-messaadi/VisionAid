# services/vlm.py
import logging

logger = logging.getLogger(__name__)

"""
Vision Language Model service.
Uses Google Gemini directly (no LangChain) for image description.

Why no LangChain here?
- LangChain adds overhead and multiple calls that burn quota
- Image description is ONE simple call: send image → get description
- Direct API call = 1 request per description, no retries, no chain overhead
- Gemini free tier: 15 image requests per minute — plenty for this use case

This is your idea and it's the right call.
"""
import base64
import pathlib
import httpx
from config import cfg

MOCK_IMAGE_PATH = pathlib.Path(__file__).parent / "mock" / "scene.jpg"

SCENE_PROMPT = """You are the eyes of a blind person. Describe this image with the care and 
precision of a trusted friend standing right beside them.

Your description must:
- Open with the most important safety or situational fact (e.g. "You are indoors in a café")  
- Describe spatial layout: what is in front, left, right, near, far
- Mention people: how many, approximate distance, what they are doing
- Note any text visible (signs, labels, screens)
- Describe lighting, atmosphere, and any hazards
- End with one practical sentence ("The path ahead looks clear" or "Watch for the step on your right")

Be vivid but efficient. No bullet points. Speak directly to the person in second person ("You are…").
Max 5 sentences."""

OBJECT_PROMPT = """List every significant object visible in this image.
For each: name it, estimate its position (left/center/right, near/mid/far).
Be brief. Max 10 objects. Respond in plain sentences, no bullet points."""

TEXT_PROMPT = """Read every piece of text visible in this image, exactly as written.
If there is no text, say "No text visible." """

PRODUCT_PROMPT = """Identify the product(s) in this image.
State: product name, brand, key details visible (flavor, size, expiry date if shown).
If food, mention any obvious allergens visible on packaging."""


async def describe_scene(image_b64: str | None = None, mode: str = "scene") -> str:
    """
    One direct Gemini API call — no LangChain, no overhead, no retry chains.
    mode: "scene" | "objects" | "text" | "product"
    image_b64: base64-encoded JPEG. If None, uses mock image.
    """
    if image_b64 is None:
        image_b64 = _load_mock_image()

    prompt_map = {
        "scene":   SCENE_PROMPT,
        "objects": OBJECT_PROMPT,
        "text":    TEXT_PROMPT,
        "product": PRODUCT_PROMPT,
    }
    prompt = prompt_map.get(mode, SCENE_PROMPT)

    # Groq vision API — OpenAI-compatible, uses the same GROQ_API_KEY already in .env
    url = "https://api.groq.com/openai/v1/chat/completions"

    payload = {
        "model": "meta-llama/llama-4-scout-17b-16e-instruct",
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{image_b64}"
                        }
                    },
                    {
                        "type": "text",
                        "text": prompt
                    }
                ]
            }
        ],
        "max_tokens": 400,
        "temperature": 0.3,
    }

    headers = {
        "Authorization": f"Bearer {cfg.GROQ_API_KEY}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(url, json=payload, headers=headers)

        if not response.is_success:
            error_body = response.text
            logger.error(
                "Groq vision API error | status=%s | body=%s",
                response.status_code,
                error_body,
            )
            if response.status_code == 429:
                return "I cannot describe the image right now — vision quota exceeded. Please try again in a moment."
            if response.status_code == 401:
                return "Vision service authentication failed (401). Please check GROQ_API_KEY in .env."
            return f"Vision service error ({response.status_code}). Check logs for details."

        data = response.json()

    # Extract text from Groq response (OpenAI-compatible format)
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError):
        logger.error("Unexpected Groq vision response structure: %s", data)
        return "I was unable to describe the scene at this moment."



def _load_mock_image() -> str:
    """Return base64 of the mock scene image."""
    if MOCK_IMAGE_PATH.exists():
        return base64.b64encode(MOCK_IMAGE_PATH.read_bytes()).decode()
    placeholder = (
        "/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkS"
        "Ew8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/wAARCAAB"
        "AAEDASIAAhEBAxEB/8QAFAABAAAAAAAAAAAAAAAAAAAACf/EABQQAQAAAAAAAAAAAA"
        "AAAAAAAD/xAAUAQEAAAAAAAAAAAAAAAAAAAAA/8QAFBEBAAAAAAAAAAAAAAAAAAAAAP/"
        "2gAMAwEAAhEDEQA/AFQAB//Z"
    )
    return placeholder
