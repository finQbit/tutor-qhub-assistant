"""Session-authenticated, CSRF-protected LMS endpoint."""

import json
from collections.abc import Callable, Mapping
from typing import Any, Protocol, cast

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse, StreamingHttpResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST

from .access import ChatAccessProvider, OpenEdxAccessProvider
from .service import (
    AdapterError,
    build_backend_payload,
    forward_chat,
    parse_chat_request,
)
from .streaming import ChatStream, forward_chat_stream


def _error(error: AdapterError) -> JsonResponse:
    return JsonResponse(
        {"error": {"code": error.code, "message": error.public_message}},
        status=error.status_code,
    )


class ChatTransport(Protocol):
    def __call__(
        self,
        payload: Mapping[str, object],
        *,
        backend_url: str,
        backend_token: str,
        timeout: float,
    ) -> dict[str, object]: ...


class StreamChatTransport(Protocol):
    def __call__(
        self,
        payload: Mapping[str, object],
        *,
        backend_url: str,
        backend_token: str,
        timeout: float,
    ) -> ChatStream: ...


def make_chat_view(
    access_provider: ChatAccessProvider,
    *,
    transport: ChatTransport = forward_chat,
    stream_transport: StreamChatTransport = forward_chat_stream,
) -> Callable[[HttpRequest], HttpResponse]:
    """Allow tests to mount the same protected view with an explicit fake LMS provider."""

    def view(request: HttpRequest) -> HttpResponse:
        user: Any = request.user
        if not user.is_authenticated:
            return _error(
                AdapterError(401, "authentication_required", "Zaloguj się, aby użyć asystenta.")
            )
        if request.content_type != "application/json":
            return _error(
                AdapterError(415, "invalid_content_type", "Wyślij wiadomość w formacie JSON.")
            )
        try:
            browser = parse_chat_request(json.loads(request.body))
        except AdapterError as exc:
            return _error(exc)
        except (ValueError, UnicodeError):
            return _error(AdapterError(400, "invalid_json", "Nieprawidłowy format wiadomości."))
        try:
            context = access_provider.resolve(user, browser)
            payload = build_backend_payload(
                browser, context, getattr(settings, "QHUB_ASSISTANT_COURSE_MAP", {})
            )
            if "text/event-stream" in request.headers.get("Accept", "").lower():
                stream = stream_transport(
                    payload,
                    backend_url=getattr(settings, "QHUB_ASSISTANT_BACKEND_URL", ""),
                    backend_token=getattr(settings, "QHUB_ASSISTANT_BACKEND_TOKEN", ""),
                    timeout=getattr(settings, "QHUB_ASSISTANT_TIMEOUT", 90),
                )
                response = StreamingHttpResponse(stream, content_type="text/event-stream")
                response["Cache-Control"] = "no-store"
                response["X-Accel-Buffering"] = "no"
                return response
            result = transport(
                payload,
                backend_url=getattr(settings, "QHUB_ASSISTANT_BACKEND_URL", ""),
                backend_token=getattr(settings, "QHUB_ASSISTANT_BACKEND_TOKEN", ""),
                timeout=getattr(settings, "QHUB_ASSISTANT_TIMEOUT", 90),
            )
        except AdapterError as exc:
            return _error(exc)
        return JsonResponse(result)

    # Django is an optional untyped dependency; keep the cast at its boundary.
    return cast(
        Callable[[HttpRequest], HttpResponse], never_cache(csrf_protect(require_POST(view)))
    )


chat = make_chat_view(OpenEdxAccessProvider())
