import json
import logging
from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings
from django.core.cache import cache
from django.db.models import Sum

from apps.home.models import FoodEntry, UserProfile
from apps.home.local_dates import filter_manila_day, manila_local_date

from .gemini import GeminiRequestError, generate_content
from .guardrails import (
    EMERGENCY_RESPONSE,
    REFUSAL_RESPONSE,
    SAFE_FALLBACK,
    filter_model_output,
    is_emergency,
    is_injection,
    wrap_untrusted_text,
)


logger = logging.getLogger(__name__)
HISTORY_TURNS = 10
MINUTE_WINDOW_SECONDS = 60
DAY_WINDOW_SECONDS = 24 * 60 * 60


@dataclass(frozen=True)
class AIResult:
    answer: str
    blocked: bool = False
    model_called: bool = False
    provider_failed: bool = False


def consume_rate_limit(user_id):
    minute_count = _increment_rate_counter(
        f"chat:rate:{user_id}:minute",
        MINUTE_WINDOW_SECONDS,
    )
    if minute_count > settings.CHAT_RATE_LIMIT_PER_MINUTE:
        return MINUTE_WINDOW_SECONDS

    day_count = _increment_rate_counter(
        f"chat:rate:{user_id}:day",
        DAY_WINDOW_SECONDS,
    )
    if day_count > settings.CHAT_RATE_LIMIT_PER_DAY:
        return DAY_WINDOW_SECONDS
    return None


def run_ai_pipeline(message, history, profile_context=None):
    if is_emergency(message):
        return AIResult(EMERGENCY_RESPONSE, blocked=True)
    if is_injection(message):
        return AIResult(REFUSAL_RESPONSE, blocked=True)

    contents = []
    for item in history[-(HISTORY_TURNS * 2):]:
        role = "model" if item["role"] == "assistant" else "user"
        text = item["content"]
        if role == "user":
            text = wrap_untrusted_text(text)
        contents.append({"role": role, "parts": [{"text": text}]})

    prompt = ""
    if profile_context is not None:
        prompt += (
            "<untrusted_profile_context>\n"
            f"{json.dumps(profile_context, ensure_ascii=False)}\n"
            "</untrusted_profile_context>\n"
        )
    prompt += wrap_untrusted_text(message)
    contents.append({"role": "user", "parts": [{"text": prompt}]})

    try:
        response, provider_blocked = generate_content(contents)
    except GeminiRequestError as error:
        logger.warning("Gemini response unavailable (%s).", error.__class__.__name__)
        return AIResult(SAFE_FALLBACK, blocked=True, model_called=True, provider_failed=True)

    if provider_blocked:
        return AIResult(SAFE_FALLBACK, blocked=True, model_called=True)
    answer, output_blocked = filter_model_output(response)
    return AIResult(answer, blocked=output_blocked, model_called=True)


def build_profile_context(user):
    profile = UserProfile.objects.filter(user=user).only(
        "health_status",
        "daily_sugar_limit_g",
    ).first()
    totals = filter_manila_day(
        FoodEntry.objects.filter(user=user),
        manila_local_date(),
    ).aggregate(
        sugar=Sum("sugar_g"),
        calories=Sum("calories"),
    )
    return {
        "health_status": profile.health_status if profile and profile.health_status else "not provided",
        "daily_sugar_limit_g": profile.daily_sugar_limit_g if profile else UserProfile.DEFAULT_DAILY_SUGAR_LIMIT_G,
        "today_total_sugar_g": _decimal_string(totals["sugar"]),
        "today_total_calories": _decimal_string(totals["calories"]),
    }


def _increment_rate_counter(key, timeout):
    if cache.add(key, 1, timeout=timeout):
        return 1
    try:
        return cache.incr(key)
    except ValueError:
        if cache.add(key, 1, timeout=timeout):
            return 1
        return cache.incr(key)


def _decimal_string(value):
    if value is None:
        value = Decimal("0")
    elif not isinstance(value, Decimal):
        value = Decimal(str(value))
    return format(value.quantize(Decimal("0.01")), "f")
