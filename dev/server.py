"""Loopback-only mock of the assistant's browser interface, with explicit course fixtures."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from uuid import uuid4

MAX_MESSAGE_LENGTH = 500


@dataclass(frozen=True)
class PreviewUnit:
    key: str
    title: str


@dataclass(frozen=True)
class PreviewCourse:
    key: str
    title: str
    units: tuple[PreviewUnit, ...]


COURSES = (
    PreviewCourse(
        "course-v1:finQbit+QP001-EN+main",
        "Quantum Programming in Finance",
        (
            PreviewUnit(
                "block-v1:finQbit+QP001-EN+main+type@vertical+block@preview_l04",
                "1.4 · Algorytmy i bezpieczeństwo",
            ),
            PreviewUnit(
                "block-v1:finQbit+QP001-EN+main+type@vertical+block@preview_l01",
                "1.1 · Wprowadzenie do kursu",
            ),
        ),
    ),
    PreviewCourse(
        "course-v1:finQbit+QP002-EN+main",
        "Quantum Option Pricing",
        (
            PreviewUnit(
                "block-v1:finQbit+QP002-EN+main+type@vertical+block@preview_l01",
                "1.1 · Wprowadzenie do wyceny opcji",
            ),
        ),
    ),
    PreviewCourse(
        "course-v1:finQbit+QP001-PL+main",
        "Programowanie kwantowe w finansach",
        (
            PreviewUnit(
                "block-v1:finQbit+QP001-PL+main+type@vertical+block@preview_l01",
                "1.1 · Wprowadzenie do kursu",
            ),
        ),
    ),
)


class MockError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class PreviewSettings:
    frontend_port: int = 5173
    extra_origin: str = ""
    ratings: dict[str, tuple[str, str | None] | None] = field(default_factory=dict, compare=False)

    @property
    def origins(self) -> set[str]:
        local = {f"http://{host}:{self.frontend_port}" for host in ("localhost", "127.0.0.1")}
        return local | ({self.extra_origin} if self.extra_origin else set())


def load_settings() -> PreviewSettings:
    origin = os.environ.get("QHUB_ASSISTANT_PREVIEW_ORIGIN", "").strip()
    parts = urlsplit(origin)
    if origin and (
        parts.scheme not in {"http", "https"} or origin != f"{parts.scheme}://{parts.netloc}"
    ):
        raise ValueError("Set QHUB_ASSISTANT_PREVIEW_ORIGIN to one exact origin, e.g. http://host.")
    return PreviewSettings(int(os.environ.get("QHUB_ASSISTANT_DEV_PORT", "5173")), origin)


def parse_chat(data: object) -> tuple[str, str | None, str]:
    """The panel's body: {course_id, unit_id, message} with Open edX keys."""
    if not isinstance(data, dict):
        raise MockError(400, "Expected a JSON object.")
    course_id, unit_id, message = data.get("course_id"), data.get("unit_id"), data.get("message")
    if not isinstance(course_id, str) or not (unit_id is None or isinstance(unit_id, str)):
        raise MockError(400, "Expected course_id and unit_id.")
    if not isinstance(message, str) or not message.strip():
        raise MockError(400, "Expected a message.")
    if len(message) > MAX_MESSAGE_LENGTH:
        raise MockError(413, f"A message has at most {MAX_MESSAGE_LENGTH} characters.")
    return course_id, unit_id, message


def mock_answer(course_id: str, unit_id: str | None, message: str) -> str:
    course = next((course for course in COURSES if course.key == course_id), None)
    if any(word in message.lower() for word in ("kubit", "qubit", "superpozyc")):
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
            f"Spójrzmy na Twoje pytanie w kontekście kursu „{course.title if course else course_id}”."
            "\n\nZacznij od wskazania danych wejściowych i wyniku, którego oczekujesz. "
            "Następnie przejdź przez jeden mały przykład krok po kroku. "
            "Porównanie wyniku z definicją pomaga znaleźć miejsce, które wymaga wyjaśnienia.\n\n"
            "Który krok jest dla Ciebie najmniej jasny?"
        )
    if unit_id is None:
        answer += "\n\nRozmawiamy o kursie ogólnie — nie masz teraz wybranej konkretnej lekcji."
    return answer


def mock_sources(course_id: str, unit_id: str | None) -> list[dict[str, str]]:
    """A unit of this course, a unit of another course with its title, and an external link."""
    titles = {u.key: u.title for c in COURSES for u in c.units}
    unit = unit_id or next((c.units[0].key for c in COURSES if c.key == course_id), None)
    other = next(c for c in COURSES if c.key != course_id)
    sources = []
    if unit:
        sources.append(
            {"course_id": course_id, "unit_id": unit, "unit_title": titles.get(unit, unit)}
        )
    return [
        *sources,
        {
            "course_id": other.key,
            "unit_id": other.units[0].key,
            "unit_title": other.units[0].title,
            "course_title": other.title,
        },
        {"url": "https://www.ibm.com/quantum/qiskit", "title": "Qiskit"},
    ]


def encode_event(kind: str, data: object) -> bytes:
    return f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode()


def save_rating(settings: PreviewSettings, data: object) -> None:
    if not isinstance(data, dict) or data.keys() - {"answer_id", "rating", "comment"}:
        raise MockError(422, "Invalid rating body.")
    answer_id = data.get("answer_id")
    rating = data.get("rating")
    comment = data.get("comment")
    if not isinstance(answer_id, str) or rating not in ("up", "down"):
        raise MockError(422, "Invalid answer or rating.")
    if "comment" in data and (not isinstance(comment, str) or len(comment) > MAX_MESSAGE_LENGTH):
        raise MockError(422, "Invalid comment.")
    if answer_id not in settings.ratings:
        raise MockError(404, "Unknown answer.")
    settings.ratings[answer_id] = (rating, comment)


def create_handler(settings: PreviewSettings) -> type[BaseHTTPRequestHandler]:
    class PreviewHandler(BaseHTTPRequestHandler):
        def start(self, status: int, content_type: str | None = None) -> None:
            self.send_response(status)
            origin = self.headers.get("Origin")
            if origin in settings.origins:
                # Error responses carry CORS too, so the panel can read 401/403/413.
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Credentials", "true")
                self.send_header("Vary", "Origin")
            if content_type:
                self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")

        def send_json(self, status: int, data: object) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.start(status, "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path != "/api/dev/context":
                self.send_json(404, {"detail": "Not found."})
                return
            self.send_json(
                200,
                {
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

        def do_OPTIONS(self) -> None:
            if self.headers.get("Origin") not in settings.origins:
                self.send_json(403, {"detail": "Origin not allowed."})
                return
            self.start(204)
            self.send_header("Access-Control-Allow-Methods", "POST")
            self.send_header(
                "Access-Control-Allow-Headers", "Content-Type, X-Qhub-Preview-Scenario"
            )
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_POST(self) -> None:
            try:
                if self.path not in {"/api/chat/stream", "/api/chat/new", "/api/chat/rating"}:
                    raise MockError(404, "Not found.")
                origin = self.headers.get("Origin")
                if origin and origin not in settings.origins:
                    raise MockError(403, "Origin not allowed.")
                if self.headers.get_content_type() != "application/json":
                    raise MockError(415, "Send JSON.")
                length = int(self.headers.get("Content-Length", "0"))
                if length == 0 and self.path == "/api/chat/rating":
                    raise MockError(422, "Missing rating body.")
                if not 0 < length <= 65536:
                    raise MockError(413, "Request too large.")
                data = json.loads(self.rfile.read(length))
                scenario = self.headers.get("X-Qhub-Preview-Scenario", "answer")
                time.sleep(4 if scenario == "slow" else 0.6)
                if scenario == "forbidden":
                    raise MockError(403, "Not enrolled in this course.")
                if scenario == "error":
                    raise MockError(503, "The assistant is unavailable.")
                if self.path == "/api/chat/rating":
                    save_rating(settings, data)
                if self.path != "/api/chat/stream":
                    if self.path == "/api/chat/new" and (
                        not isinstance(data, dict) or not isinstance(data.get("course_id"), str)
                    ):
                        raise MockError(400, "Expected course_id.")
                    self.start(204)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                course_id, unit_id, message = parse_chat(data)
                answer = mock_answer(course_id, unit_id, message)
                self.start(200, "text/event-stream; charset=utf-8")
                self.send_header("X-Accel-Buffering", "no")
                self.end_headers()
                try:
                    for start in range(0, len(answer), 32):
                        self.wfile.write(encode_event("delta", answer[start : start + 32]))
                        self.wfile.flush()
                        time.sleep(0.035)
                    self.wfile.write(encode_event("sources", mock_sources(course_id, unit_id)))
                    answer_id = uuid4().hex
                    settings.ratings[answer_id] = None
                    self.wfile.write(
                        encode_event("done", {"answer": answer, "answer_id": answer_id})
                    )
                except (BrokenPipeError, ConnectionResetError):
                    pass
            except MockError as error:
                self.send_json(error.status, {"detail": str(error)})
            except (ValueError, UnicodeError):
                self.send_json(
                    422 if self.path == "/api/chat/rating" else 400, {"detail": "Invalid JSON."}
                )

    return PreviewHandler


def main() -> None:
    settings = load_settings()
    port = int(os.environ.get("QHUB_ASSISTANT_DEV_API_PORT", "8765"))
    with ThreadingHTTPServer(("127.0.0.1", port), create_handler(settings)) as server:
        print(f"Mock assistant: http://127.0.0.1:{port}/api/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
