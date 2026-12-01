import json
import logging
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from django.conf import settings

from .prompts import SYSTEM_INSTRUCTION


logger = logging.getLogger(__name__)
MODEL_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,100}$")


class GeminiRequestError(Exception):
    pass


def generate_content(contents):
    api_key = settings.GEMINI_API_KEY
    model = settings.GEMINI_MODEL
    if not api_key or not isinstance(model, str) or not MODEL_PATTERN.fullmatch(model):
        raise GeminiRequestError("Gemini is not configured.")

    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_INSTRUCTION}]},
        "contents": contents,
        "generationConfig": {
            "maxOutputTokens": settings.CHAT_GEMINI_MAX_OUTPUT_TOKENS,
        },
        "safetySettings": [
            {"category": category, "threshold": "BLOCK_MEDIUM_AND_ABOVE"}
            for category in (
                "HARM_CATEGORY_HARASSMENT",
                "HARM_CATEGORY_HATE_SPEECH",
                "HARM_CATEGORY_SEXUALLY_EXPLICIT",
                "HARM_CATEGORY_DANGEROUS_CONTENT",
            )
        ],
    }
    request = Request(
        (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{quote(model, safe='')}:generateContent"
        ),
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=settings.CHAT_GEMINI_TIMEOUT_SECONDS) as response:
            data = json.loads(response.read())
    except (
        HTTPError,
        URLError,
        TimeoutError,
        OSError,
        json.JSONDecodeError,
        UnicodeDecodeError,
    ) as error:
        logger.warning("Gemini request failed (%s).", error.__class__.__name__)
        raise GeminiRequestError("Gemini request failed.") from None

    if not isinstance(data, dict):
        raise GeminiRequestError("Gemini returned an invalid response.")
    prompt_feedback = data.get("promptFeedback")
    if isinstance(prompt_feedback, dict) and prompt_feedback.get("blockReason"):
        return "", True

    candidates = data.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        return "", True

    candidate = candidates[0]
    if not isinstance(candidate, dict):
        return "", True
    if candidate.get("finishReason") in {"SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT"}:
        return "", True

    content = candidate.get("content", {})
    parts = content.get("parts", []) if isinstance(content, dict) else []
    if not isinstance(parts, list):
        return "", True
    text = "\n".join(
        part["text"]
        for part in parts
        if (
            isinstance(part, dict)
            and part.get("thought") is not True
            and isinstance(part.get("text"), str)
        )
    )
    return text, False
