"""Loopback-only preview adapter with explicit test identity and course fixtures."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Generator
from contextlib import closing
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from tutor_qhub_assistant.lms.service import (
    POC_ID,
    AdapterError,
    BrowserChatRequest,
    TrustedChatContext,
    build_backend_payload,
    forward_chat,
    parse_chat_request,
)
from tutor_qhub_assistant.lms.streaming import ChatStream, encode_event, forward_chat_stream


@dataclass(frozen=True)
class PreviewUnit:
    key: str
    unit_id: str
    title: str


@dataclass(frozen=True)
class PreviewCourse:
    key: str
    course_id: str
    title: str
    units: tuple[PreviewUnit, ...]


COURSES = (
    PreviewCourse(
        "course-v1:finQbit+QP001-EN+main",
        "qp001-en",
        "Quantum Programming in Finance",
        (
            PreviewUnit(
                "block-v1:finQbit+QP001-EN+main+type@vertical+block@preview_l04",
                "m1_l04",
                "1.4 · Algorytmy i bezpieczeństwo",
            ),
            PreviewUnit(
                "block-v1:finQbit+QP001-EN+main+type@vertical+block@preview_l01",
                "m1_l01",
                "1.1 · Wprowadzenie do kursu",
            ),
        ),
    ),
    PreviewCourse(
        "course-v1:finQbit+QP002-EN+main",
        "qp002-en",
        "Quantum Option Pricing",
        (
            PreviewUnit(
                "block-v1:finQbit+QP002-EN+main+type@vertical+block@preview_l01",
                "m1_l01",
                "1.1 · Wprowadzenie do wyceny opcji",
            ),
        ),
    ),
    PreviewCourse(
        "course-v1:finQbit+QP001-PL+main",
        "qp001-pl",
        "Programowanie kwantowe w finansach",
        (
            PreviewUnit(
                "block-v1:finQbit+QP001-PL+main+type@vertical+block@preview_l01",
                "m1_l01",
                "1.1 · Wprowadzenie do kursu",
            ),
        ),
    ),
)
COURSE_MAP = {course.key: course.course_id for course in COURSES}


@dataclass(frozen=True)
class PreviewSettings:
    backend_url: str = ""
    backend_token: str = ""
    frontend_port: int = 5173
    extra_origin: str = ""

    @property
    def mode(self) -> str:
        return "backend" if self.backend_url else "mock"


def load_settings() -> PreviewSettings:
    url = os.environ.get("QHUB_ASSISTANT_BACKEND_URL", "").strip()
    token = os.environ.get("QHUB_ASSISTANT_BACKEND_TOKEN", "")
    if url:
        parts = urlsplit(url)
        if parts.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("The preview only connects to a local backend.")
        if parts.scheme not in {"http", "https"} or parts.username or parts.query or parts.fragment:
            raise ValueError("Use a plain HTTP(S) base URL for the local backend.")
        if not token.strip():
            raise ValueError("Set QHUB_ASSISTANT_BACKEND_TOKEN for the integration-mode backend.")
    origin = os.environ.get("QHUB_ASSISTANT_PREVIEW_ORIGIN", "").strip()
    parts = urlsplit(origin)
    if origin and (
        parts.scheme not in {"http", "https"} or origin != f"{parts.scheme}://{parts.netloc}"
    ):
        raise ValueError("Set QHUB_ASSISTANT_PREVIEW_ORIGIN to one exact origin, e.g. http://host.")
    return PreviewSettings(
        url, token, int(os.environ.get("QHUB_ASSISTANT_DEV_PORT", "5173")), origin
    )


def resolve_preview_context(request: BrowserChatRequest) -> TrustedChatContext:
    """The preview deliberately replaces LMS access with these fixed server-side fixtures."""
    course = next((course for course in COURSES if course.key == request.course_key), None)
    if course is None:
        raise AdapterError(403, "not_enrolled", "Ten kurs nie należy do konta demonstracyjnego.")
    unit_id = None
    if request.unit_key is not None:
        unit = next((unit for unit in course.units if unit.key == request.unit_key), None)
        # Learning sends its sequence key; the PoC lesson id is the sequential's url_name.
        sequential = "block-v1:" + course.key.removeprefix("course-v1:") + "+type@sequential+block@"
        block_id = request.unit_key.removeprefix(sequential)
        if unit is not None:
            unit_id = unit.unit_id
        elif request.unit_key.startswith(sequential) and POC_ID.fullmatch(block_id):
            unit_id = block_id
        else:
            raise AdapterError(404, "unit_unavailable", "Ta lekcja nie należy do wybranego kursu.")
    return TrustedChatContext(
        user_id="lms-dev:preview",
        enrolled_course_keys=tuple(course.key for course in COURSES),
        course_key=request.course_key,
        unit_id=unit_id,
    )


def mock_answer(payload: dict[str, object], scenario: str) -> dict[str, object]:
    time.sleep(4 if scenario == "slow" else 0.6)
    if scenario == "error":
        raise AdapterError(503, "backend_unavailable", "Asystent jest chwilowo niedostępny.")
    course = next(course for course in COURSES if course.course_id == payload["course_id"])
    unit = next((unit for unit in course.units if unit.unit_id == payload["unit_id"]), None)
    question = str(payload["message"])
    if any(word in question.lower() for word in ("kubit", "qubit", "superpozyc")):
        answer = (
            r"**Kubit** opisujemy jako połączenie stanów $|0\rangle$ i $|1\rangle$. "
            r"Jego stan to $\alpha|0\rangle + \beta|1\rangle$. Współczynniki przy tych stanach "
            "to amplitudy — mogą być liczbami zespolonymi.\n\n"
            "Prawdopodobieństwo wyniku pomiaru to kwadrat modułu odpowiedniej amplitudy. "
            "Suma tych prawdopodobieństw wynosi 1:\n\n"
            "$$\n"
            r"|\alpha|^2 + |\beta|^2 = 1"
            "\n$$"
            "\n\n"
            "Spróbujmy przykładu: dla równych amplitud 1/√2 otrzymamy 0 lub 1 "
            "z prawdopodobieństwem 50%. Chcesz przejść przez obliczenie?"
        )
    else:
        answer = (
            f"Spójrzmy na Twoje pytanie w kontekście kursu „{course.title}”.\n\n"
            "Zacznij od wskazania danych wejściowych i wyniku, którego oczekujesz. "
            "Następnie przejdź przez jeden mały przykład krok po kroku. "
            "Porównanie wyniku z definicją pomaga znaleźć miejsce, które wymaga wyjaśnienia.\n\n"
            "Który krok jest dla Ciebie najmniej jasny?"
        )
    if unit is None:
        answer += "\n\nRozmawiamy o kursie ogólnie — nie masz teraz wybranej konkretnej lekcji."
    source = unit or course.units[0]
    return {
        "answer": answer,
        "route": "answer",
        "citations": [
            {
                "course_id": course.course_id,
                "unit_id": source.unit_id,
                "unit_title": source.title,
            }
        ],
    }


def mock_stream(payload: dict[str, object], scenario: str) -> ChatStream:
    result = mock_answer(payload, scenario)
    answer = str(result["answer"])

    def events() -> Generator[bytes, None, None]:
        for start in range(0, len(answer), 32):
            yield encode_event("delta", answer[start : start + 32])
            time.sleep(0.035)
        yield encode_event("done", result)

    return events()


def create_handler(settings: PreviewSettings) -> type[BaseHTTPRequestHandler]:
    class PreviewHandler(BaseHTTPRequestHandler):
        def send_json(self, status: int, data: object) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path != "/api/dev/context":
                self.send_json(404, {"error": {"message": "Nieznany adres."}})
                return
            self.send_json(
                200,
                {
                    "mode": settings.mode,
                    "courses": [
                        {
                            "key": course.key,
                            "title": course.title,
                            "units": [
                                {"key": unit.key, "title": unit.title} for unit in course.units
                            ],
                        }
                        for course in COURSES
                    ],
                },
            )

        def do_POST(self) -> None:
            try:
                if self.path != "/api/qhub-assistant/v1/chat":
                    raise AdapterError(404, "not_found", "Nieznany adres.")
                origin = self.headers.get("Origin")
                allowed = {
                    f"http://{host}:{settings.frontend_port}" for host in ("localhost", "127.0.0.1")
                } | ({settings.extra_origin} if settings.extra_origin else set())
                if origin and origin not in allowed:
                    raise AdapterError(403, "invalid_origin", "Niedozwolone źródło żądania.")
                if self.headers.get_content_type() != "application/json":
                    raise AdapterError(
                        415, "invalid_content_type", "Wyślij wiadomość w formacie JSON."
                    )
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 65536:
                    raise AdapterError(413, "message_too_large", "Wiadomość jest za duża.")
                browser = parse_chat_request(json.loads(self.rfile.read(length)))
                payload = build_backend_payload(
                    browser, resolve_preview_context(browser), COURSE_MAP
                )
                if "text/event-stream" in self.headers.get("Accept", "").lower():
                    stream = (
                        mock_stream(payload, self.headers.get("X-Qhub-Preview-Scenario", "answer"))
                        if settings.mode == "mock"
                        else forward_chat_stream(
                            payload,
                            backend_url=settings.backend_url,
                            backend_token=settings.backend_token,
                            timeout=90,
                        )
                    )
                    with closing(stream):
                        self.send_response(200)
                        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                        self.send_header("Cache-Control", "no-store")
                        self.send_header("X-Accel-Buffering", "no")
                        self.end_headers()
                        try:
                            for chunk in stream:
                                self.wfile.write(chunk)
                                self.wfile.flush()
                        except (BrokenPipeError, ConnectionResetError):
                            pass
                    return
                if settings.mode == "mock":
                    result = mock_answer(
                        payload, self.headers.get("X-Qhub-Preview-Scenario", "answer")
                    )
                else:
                    result = forward_chat(
                        payload,
                        backend_url=settings.backend_url,
                        backend_token=settings.backend_token,
                        timeout=90,
                    )
                self.send_json(200, result)
            except AdapterError as error:
                self.send_json(
                    error.status_code,
                    {"error": {"code": error.code, "message": error.public_message}},
                )
            except (ValueError, UnicodeError):
                self.send_json(
                    400,
                    {
                        "error": {
                            "code": "invalid_json",
                            "message": "Nieprawidłowy format wiadomości.",
                        }
                    },
                )

    return PreviewHandler


def main() -> None:
    settings = load_settings()
    port = int(os.environ.get("QHUB_ASSISTANT_DEV_API_PORT", "8765"))
    with ThreadingHTTPServer(("127.0.0.1", port), create_handler(settings)) as server:
        print(f"Preview adapter: http://127.0.0.1:{port} ({settings.mode})", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
