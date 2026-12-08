"""Relay only the PoC's public SSE events, closing upstream on disconnect."""

import json
from collections.abc import Callable, Generator, Iterator, Mapping
from email.message import Message
from typing import Protocol, cast
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

from .service import (
    AdapterError,
    _NoRedirect,
    build_backend_request,
    public_chat_response,
)


class ChatStream(Protocol):
    def __iter__(self) -> Iterator[bytes]: ...
    def close(self) -> None: ...


class BackendResponse(Protocol):
    headers: Message

    def readline(self, limit: int = -1, /) -> bytes: ...
    def close(self) -> None: ...


def encode_event(kind: str, data: object) -> bytes:
    return f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode()


def backend_events(response: BackendResponse) -> Iterator[tuple[str, object]]:
    """Read LF/CRLF frames; never assume a network read equals one SSE event."""
    kind = "message"
    data: list[str] = []
    while raw := response.readline(1024 * 1024 + 1):
        if len(raw) > 1024 * 1024:
            raise ValueError("Oversized SSE line")
        line = raw.decode("utf-8").rstrip("\r\n")
        if not line:
            if data:
                yield kind, json.loads("\n".join(data))
            kind, data = "message", []
        elif line.startswith(":"):
            continue
        else:
            field, _, value = line.partition(":")
            value = value.removeprefix(" ")
            if field == "event":
                kind = value
            elif field == "data":
                data.append(value)


class BackendChatStream:
    def __init__(self, response: BackendResponse) -> None:
        self.response = response
        self.events = self._relay()

    def __iter__(self) -> Iterator[bytes]:
        return self

    def __next__(self) -> bytes:
        return next(self.events)

    def close(self) -> None:
        # Also close a response whose iterator was never started.
        self.events.close()
        self.response.close()

    def _relay(self) -> Generator[bytes, None, None]:
        try:
            for kind, data in backend_events(self.response):
                if kind == "delta":
                    if not isinstance(data, str):
                        raise ValueError("Invalid delta")
                    yield encode_event("delta", data)
                elif kind == "done":
                    yield encode_event("done", public_chat_response(data))
                    return
            raise ValueError("Missing done event")
        except (AdapterError, ValueError, UnicodeError, OSError):
            yield encode_event(
                "error",
                {
                    "code": "stream_interrupted",
                    "message": "Odbieranie odpowiedzi zostało przerwane.",
                },
            )
        finally:
            self.response.close()


def _open_response(request: Request, timeout: float) -> BackendResponse:
    return cast(BackendResponse, build_opener(_NoRedirect()).open(request, timeout=timeout))


def forward_chat_stream(
    payload: Mapping[str, object],
    *,
    backend_url: str,
    backend_token: str,
    timeout: float = 90,
    open_response: Callable[[Request, float], BackendResponse] = _open_response,
) -> ChatStream:
    """Open upstream before sending HTTP 200, so access errors keep their status."""
    request = build_backend_request(
        payload,
        backend_url=backend_url,
        backend_token=backend_token,
        timeout=timeout,
        path="/chat/stream",
    )
    request.add_header("Accept", "text/event-stream")
    try:
        response = open_response(request, timeout)
    except HTTPError as exc:
        exc.close()
        if exc.code in {403, 404}:
            raise AdapterError(
                exc.code, "context_unavailable", "Ten kurs lub lekcja nie jest dostępna."
            ) from None
        raise AdapterError(
            503 if exc.code == 401 else 502,
            "backend_unavailable",
            "Asystent jest chwilowo niedostępny.",
        ) from None
    except (TimeoutError, URLError, OSError):
        raise AdapterError(
            503, "backend_unavailable", "Nie udało się połączyć z asystentem."
        ) from None
    if response.headers.get_content_type() != "text/event-stream":
        response.close()
        raise AdapterError(
            502, "invalid_backend_response", "Asystent zwrócił nieprawidłową odpowiedź."
        )
    return BackendChatStream(response)
