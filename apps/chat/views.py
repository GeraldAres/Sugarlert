import json
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import RequestDataTooBig
from django.core.paginator import Paginator
from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .guardrails import sanitize_message
from .models import ChatPreference, Conversation, Message
from .services import build_profile_context, consume_rate_limit, run_ai_pipeline


MAX_JSON_BODY_BYTES = 12_000
HISTORY_LIMIT = 50
AILERT_PAGE_SIZE = 50


@login_required(login_url="login:login")
def ailert_archive(request):
    conversation = Conversation.objects.filter(
        user=request.user,
        kind=Conversation.Kind.AI,
    ).first()
    messages = (
        conversation.messages.order_by("-created_at", "-pk")
        if conversation is not None
        else Message.objects.none()
    )
    page_obj = Paginator(messages, AILERT_PAGE_SIZE).get_page(
        request.GET.get("page")
    )
    chat_messages = list(page_obj.object_list)
    chat_messages.reverse()
    return render(
        request,
        "chat/ailert.html",
        {"chat_messages": chat_messages, "page_obj": page_obj},
    )


def json_login_required(view):
    protected_view = login_required(view)

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"error": "Please log in to use chat."}, status=401)
        return protected_view(request, *args, **kwargs)

    return wrapped


@json_login_required
@require_GET
def history(request, kind):
    conversation = _get_conversation(request.user, kind)
    messages = list(
        conversation.messages.order_by("-created_at", "-pk")
        .values("role", "content", "created_at", "blocked")[:HISTORY_LIMIT]
    )
    messages.reverse()
    preference, _ = ChatPreference.objects.get_or_create(user=request.user)
    return JsonResponse(
        {
            "messages": [
                {
                    "role": item["role"],
                    "content": item["content"],
                    "created_at": item["created_at"].isoformat(),
                    "blocked": item["blocked"],
                    "status": "Sent" if kind == Conversation.Kind.DOCTOR and item["role"] == Message.Role.USER else None,
                }
                for item in messages
            ],
            "consent_accepted": preference.ai_consent_accepted_at is not None,
            "use_profile_context": preference.use_profile_context,
        }
    )


@json_login_required
@require_POST
def ai_send(request):
    payload, error = _read_json_object(request)
    if error:
        return error
    if set(payload) != {"message"}:
        return JsonResponse({"error": "Send only a message."}, status=400)
    message_text, validation_error = sanitize_message(payload.get("message"))
    if validation_error:
        return JsonResponse({"error": validation_error}, status=400)

    preference, _ = ChatPreference.objects.get_or_create(user=request.user)
    if preference.ai_consent_accepted_at is None:
        return JsonResponse(
            {"error": "Accept the AI privacy notice before sending a message.", "consent_required": True},
            status=428,
        )

    retry_after = consume_rate_limit(request.user.pk)
    if retry_after is not None:
        return JsonResponse(
            {"error": "Chat message limit reached. Please try again later.", "retry_after": retry_after},
            status=429,
        )

    conversation = _get_conversation(request.user, Conversation.Kind.AI)
    prior_messages = list(
        conversation.messages.order_by("-created_at", "-pk")
        .values("role", "content")[:20]
    )
    prior_messages.reverse()
    user_message = Message.objects.create(
        conversation=conversation,
        role=Message.Role.USER,
        content=message_text,
    )
    profile_context = build_profile_context(request.user) if preference.use_profile_context else None
    result = run_ai_pipeline(message_text, prior_messages, profile_context)
    if result.blocked:
        user_message.blocked = True
        user_message.save(update_fields=("blocked",))
    assistant_message = Message.objects.create(
        conversation=conversation,
        role=Message.Role.ASSISTANT,
        content=result.answer,
        blocked=result.blocked,
    )
    return JsonResponse(
        {
            "user_message": _serialize_message(user_message),
            "assistant_message": _serialize_message(assistant_message),
            "provider_failed": result.provider_failed,
        }
    )


@json_login_required
@require_POST
def doctor_send(request):
    payload, error = _read_json_object(request)
    if error:
        return error
    if set(payload) != {"message"}:
        return JsonResponse({"error": "Send only a message."}, status=400)
    message_text, validation_error = sanitize_message(payload.get("message"))
    if validation_error:
        return JsonResponse({"error": validation_error}, status=400)

    retry_after = consume_rate_limit(request.user.pk)
    if retry_after is not None:
        return JsonResponse(
            {"error": "Chat message limit reached. Please try again later.", "retry_after": retry_after},
            status=429,
        )
    conversation = _get_conversation(request.user, Conversation.Kind.DOCTOR)
    message = Message.objects.create(
        conversation=conversation,
        role=Message.Role.USER,
        content=message_text,
    )
    return JsonResponse({"message": _serialize_message(message), "status": "Sent"})


@json_login_required
@require_GET
def chat_settings(request):
    preference, _ = ChatPreference.objects.get_or_create(user=request.user)
    return JsonResponse(_serialize_preference(preference))


@json_login_required
@require_POST
def update_chat_settings(request):
    payload, error = _read_json_object(request)
    if error:
        return error
    allowed_fields = {"accept_ai_notice", "use_profile_context"}
    if not payload or set(payload) - allowed_fields:
        return JsonResponse({"error": "Invalid chat settings."}, status=400)
    if any(not isinstance(value, bool) for value in payload.values()):
        return JsonResponse({"error": "Chat settings must be true or false."}, status=400)

    preference, _ = ChatPreference.objects.get_or_create(user=request.user)
    update_fields = []
    if "accept_ai_notice" in payload:
        if payload["accept_ai_notice"]:
            preference.ai_consent_accepted_at = timezone.now()
        else:
            preference.ai_consent_accepted_at = None
        update_fields.append("ai_consent_accepted_at")
    if "use_profile_context" in payload:
        preference.use_profile_context = payload["use_profile_context"]
        update_fields.append("use_profile_context")
    preference.save(update_fields=update_fields)
    return JsonResponse(_serialize_preference(preference))


@json_login_required
@require_POST
def clear_history(request, kind):
    payload, error = _read_json_object(request)
    if error:
        return error
    if payload:
        return JsonResponse({"error": "Clear requests do not accept data."}, status=400)
    conversation = _get_conversation(request.user, kind)
    deleted_count, _ = conversation.messages.all().delete()
    return JsonResponse({"deleted": deleted_count})


def _get_conversation(user, kind):
    if kind not in Conversation.Kind.values:
        raise Http404("Unknown chat.")
    conversation, _ = Conversation.objects.get_or_create(user=user, kind=kind)
    return conversation


def _read_json_object(request):
    try:
        body = request.body
    except RequestDataTooBig:
        return None, JsonResponse({"error": "Request is too large."}, status=400)
    if len(body) > MAX_JSON_BODY_BYTES:
        return None, JsonResponse({"error": "Request is too large."}, status=400)
    if request.content_type != "application/json":
        return None, JsonResponse({"error": "Send JSON data."}, status=400)
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None, JsonResponse({"error": "Invalid JSON data."}, status=400)
    if not isinstance(payload, dict):
        return None, JsonResponse({"error": "JSON data must be an object."}, status=400)
    return payload, None


def _serialize_message(message):
    return {
        "role": message.role,
        "content": message.content,
        "created_at": message.created_at.isoformat(),
        "blocked": message.blocked,
        "status": "Sent" if message.role == Message.Role.USER and message.conversation.kind == Conversation.Kind.DOCTOR else None,
    }


def _serialize_preference(preference):
    return {
        "consent_accepted": preference.ai_consent_accepted_at is not None,
        "use_profile_context": preference.use_profile_context,
    }
