"""Trusted request construction and transport, independent of Django/Open edX."""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

MAX_MESSAGE_LENGTH = 8000
POC_ID = re.compile(r"^[\w.-]{1,100}$")


class AdapterError(Exception):
    """An error safe to expose to the browser; never contains an upstream response."""

    def __init__(self, status_code: int, code: str, public_message: str) -> None:
        super().__init__(public_message)
        self.status_code = status_code
        self.code = code
        self.public_message = public_message


@dataclass(frozen=True)
class BrowserChatRequest:
    course_key: str
    unit_key: str | None
    message: str


@dataclass(frozen=True)
class TrustedChatContext:
    """Resolved by the LMS, or by an explicit local development access provider."""

    user_id: str
    enrolled_course_keys: tuple[str, ...]
    course_key: str
    unit_id: str | None


def parse_chat_request(data: object) -> BrowserChatRequest:
    """Reject identity/enrollment injection and validate the browser boundary."""
    if not isinstance(data, dict) or set(data) - {"course_key", "unit_key", "message"}:
        raise AdapterError(400, "invalid_request", "Nieprawidłowe dane wiadomości.")
    course_key, unit_key, message = (
        data.get("course_key"),
        data.get("unit_key"),
        data.get("message"),
    )
    if not isinstance(course_key, str) or not course_key.strip() or len(course_key) > 255:
        raise AdapterError(400, "invalid_course", "Nieprawidłowy identyfikator kursu.")
    if unit_key is not None and (
        not isinstance(unit_key, str) or not unit_key.strip() or len(unit_key) > 512
    ):
        raise AdapterError(400, "invalid_unit", "Nieprawidłowy identyfikator lekcji.")
    if not isinstance(message, str) or not message.strip() or len(message) > MAX_MESSAGE_LENGTH:
        raise AdapterError(400, "invalid_message", "Wpisz wiadomość (maksymalnie 8000 znaków).")
    return BrowserChatRequest(course_key, unit_key, message.strip())


def build_backend_payload(
    request: BrowserChatRequest,
    context: TrustedChatContext,
    course_map: Mapping[str, str],
) -> dict[str, object]:
    """Map only verified LMS enrollments and resolved lesson IDs to the PoC contract."""
    if request.course_key != context.course_key or not context.user_id:
        raise AdapterError(403, "invalid_context", "Nie można potwierdzić dostępu do kursu.")
    if request.course_key not in context.enrolled_course_keys:
        raise AdapterError(403, "not_enrolled", "Nie masz aktywnego zapisu na ten kurs.")
    course_id = course_map.get(request.course_key)
    if not course_id:
        raise AdapterError(404, "course_unavailable", "Asystent nie jest dostępny dla tego kursu.")
    if (request.unit_key is None) != (context.unit_id is None):
        raise AdapterError(403, "invalid_context", "Nie można potwierdzić dostępu do lekcji.")
    enrolled = list(
        dict.fromkeys(course_map[key] for key in context.enrolled_course_keys if key in course_map)
    )
    if (
        len(enrolled) > 100
        or any(not isinstance(value, str) or not POC_ID.fullmatch(value) for value in enrolled)
        or (context.unit_id is not None and not POC_ID.fullmatch(context.unit_id))
    ):
        raise AdapterError(503, "invalid_configuration", "Asystent jest chwilowo niedostępny.")
    return {
        "user_id": context.user_id,
        "course_id": course_id,
        "unit_id": context.unit_id,
        "enrolled_course_ids": enrolled,
        "message": request.message,
    }


class _NoRedirect(HTTPRedirectHandler):
    # A redirect must never forward the service credential to another destination.
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def public_chat_response(data: object) -> dict[str, object]:
    error = AdapterError(
        502, "invalid_backend_response", "Asystent zwrócił nieprawidłową odpowiedź."
    )
    if not isinstance(data, dict) or not isinstance(data.get("answer"), str):
        raise error
    route = data.get("route")
    if route is not None and not isinstance(route, str):
        raise error
    result: dict[str, object] = {"answer": data["answer"], "route": route}
    for key in ("citations", "retrieved_units"):
        if key == "retrieved_units" and key not in data:
            continue
        refs = data.get(key)
        if not isinstance(refs, list):
            raise error
        clean = []
        for ref in refs:
            if not isinstance(ref, dict) or not all(
                isinstance(ref.get(field), str) for field in ("course_id", "unit_id", "unit_title")
            ):
                raise error
            item = {field: ref[field] for field in ("course_id", "unit_id", "unit_title")}
            # Current PoC has no URL. Preserve one only if a future backend explicitly supplies it.
            url = ref.get("url")
            if (
                isinstance(url, str)
                and urlsplit(url).scheme in {"http", "https"}
                and urlsplit(url).netloc
            ):
                item["url"] = url
            clean.append(item)
        result[key] = clean
    return result


def build_backend_request(
    payload: Mapping[str, object],
    *,
    backend_url: str,
    backend_token: str,
    timeout: float,
    path: str = "/chat",
) -> Request:
    """Share configuration checks and server-owned credentials across transports."""
    parts = urlsplit(backend_url)
    if (
        parts.scheme not in {"http", "https"}
        or not parts.netloc
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
        or not backend_token.strip()
        or "\r" in backend_token
        or "\n" in backend_token
        or timeout <= 0
    ):
        raise AdapterError(503, "invalid_configuration", "Asystent jest chwilowo niedostępny.")
    return Request(
        backend_url.rstrip("/") + path,
        data=json.dumps(dict(payload)).encode("utf-8"),
        headers={"Authorization": f"Bearer {backend_token}", "Content-Type": "application/json"},
        method="POST",
    )


def forward_chat(
    payload: Mapping[str, object],
    *,
    backend_url: str,
    backend_token: str,
    timeout: float = 90,
) -> dict[str, object]:
    """POST to a configured service base URL and return only learner-facing fields."""
    request = build_backend_request(
        payload, backend_url=backend_url, backend_token=backend_token, timeout=timeout
    )
    try:
        with build_opener(_NoRedirect()).open(request, timeout=timeout) as response:
            return public_chat_response(json.loads(response.read()))
    except HTTPError as exc:
        exc.close()
        if exc.code == 403:
            raise AdapterError(
                403, "not_enrolled", "Nie można potwierdzić dostępu do kursu."
            ) from None
        if exc.code == 404:
            raise AdapterError(
                404, "context_unavailable", "Ten kurs lub lekcja nie jest dostępna dla asystenta."
            ) from None
        status = 503 if exc.code == 401 else 502
        raise AdapterError(
            status, "backend_unavailable", "Asystent jest chwilowo niedostępny. Spróbuj ponownie."
        ) from None
    except (TimeoutError, URLError) as exc:
        status = (
            504
            if isinstance(exc, TimeoutError)
            or isinstance(getattr(exc, "reason", None), TimeoutError)
            else 503
        )
        raise AdapterError(
            status, "backend_unavailable", "Nie udało się połączyć z asystentem. Spróbuj ponownie."
        ) from None
    except OSError:
        raise AdapterError(
            503, "backend_unavailable", "Nie udało się połączyć z asystentem. Spróbuj ponownie."
        ) from None
    except (ValueError, UnicodeError):
        raise AdapterError(
            502, "invalid_backend_response", "Asystent zwrócił nieprawidłową odpowiedź."
        ) from None
