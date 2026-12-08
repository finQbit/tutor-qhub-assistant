"""Given/When/Then coverage for the trusted LMS-to-PoC boundary."""

import json
import threading
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from typing import ClassVar

from tutor_qhub_assistant.lms.access import OpenEdxAccessProvider, sequential_id_for_unit
from tutor_qhub_assistant.lms.service import (
    AdapterError,
    TrustedChatContext,
    build_backend_payload,
    forward_chat,
    parse_chat_request,
)

COURSE = "course-v1:finQbit+QP001+2026"
OTHER = "course-v1:finQbit+QP002+2026"
COURSE_MAP = {COURSE: "qp001-en", OTHER: "qp002-en"}


class BackendHandler(BaseHTTPRequestHandler):
    calls: ClassVar[list[tuple[str, str | None, object]]] = []
    response_status: ClassVar[int] = 200
    response_body: ClassVar[object] = {
        "answer": "An answer",
        "route": "answer",
        "citations": [],
        "debug": {"secret": "hidden"},
    }

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        self.calls.append(
            (self.path, self.headers.get("Authorization"), json.loads(self.rfile.read(length)))
        )
        self.send_response(self.response_status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(self.response_body).encode())

    def log_message(self, format: str, *args: object) -> None:
        pass


@contextmanager
def backend(status: int = 200, body: object = None) -> Iterator[str]:
    BackendHandler.calls = []
    BackendHandler.response_status = status
    BackendHandler.response_body = (
        body
        if body is not None
        else {
            "answer": "An answer",
            "route": "answer",
            "citations": [],
            "debug": {"secret": "hidden"},
        }
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), BackendHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


@dataclass(frozen=True)
class FakeUsageKey:
    course_key: str
    block_type: str
    block_id: str


class FakeVisibleBlocks:
    def __init__(self, parents: dict[FakeUsageKey, list[FakeUsageKey]]) -> None:
        self.parents = parents

    def __contains__(self, key: object) -> bool:
        return key in self.parents

    def get_parents(self, key: FakeUsageKey) -> list[FakeUsageKey]:
        return self.parents.get(key, [])


class FakeLmsApi:
    def __init__(self, *, enrolled: tuple[str, ...] = (COURSE,), accessible: bool = True) -> None:
        self.enrolled = enrolled
        self.accessible = accessible
        self.resolved: list[str] = []

    def active_course_keys(self, user: object) -> tuple[str, ...]:
        return self.enrolled

    def ensure_course_access(self, user: object, course_key: str) -> None:
        if not self.accessible:
            raise AdapterError(403, "course_forbidden", "Access denied")

    def resolve_unit_id(self, user: object, course_key: str, unit_key: str) -> str:
        self.resolved.append(unit_key)
        return "m1_l04"


class LmsAdapterTests(unittest.TestCase):
    def test_given_accessible_vertical_when_resolved_then_parent_sequential_id_is_used(
        self,
    ) -> None:
        vertical = FakeUsageKey(COURSE, "vertical", "page-42")
        sequential = FakeUsageKey(COURSE, "sequential", "m1_l04")
        blocks = FakeVisibleBlocks({vertical: [sequential], sequential: []})
        self.assertEqual(sequential_id_for_unit(vertical, COURSE, blocks), "m1_l04")
        self.assertEqual(sequential_id_for_unit(sequential, COURSE, blocks), "m1_l04")

    def test_given_foreign_hidden_or_malformed_unit_when_resolved_then_denied(self) -> None:
        vertical = FakeUsageKey(COURSE, "vertical", "page-42")
        sequential = FakeUsageKey(COURSE, "sequential", "m1_l04")
        chapter = FakeUsageKey(COURSE, "chapter", "module1")
        foreign = FakeUsageKey(OTHER, "sequential", "m1_l04")
        cases: tuple[tuple[FakeUsageKey, dict[FakeUsageKey, list[FakeUsageKey]]], ...] = (
            (vertical, {}),
            (vertical, {vertical: []}),
            (vertical, {vertical: [chapter], chapter: []}),
            (vertical, {vertical: [foreign], foreign: []}),
            (vertical, {vertical: [sequential]}),
            (vertical, {vertical: [sequential, sequential], sequential: []}),
            (chapter, {chapter: []}),
            (foreign, {foreign: []}),
        )
        for location, parents in cases:
            with self.subTest(location=location, parents=parents), self.assertRaises(AdapterError):
                sequential_id_for_unit(location, COURSE, FakeVisibleBlocks(parents))

    def test_given_authenticated_lms_actor_when_resolved_then_enrollments_and_lesson_are_server_owned(
        self,
    ) -> None:
        api = FakeLmsApi()
        request = parse_chat_request(
            {"course_key": COURSE, "unit_key": "vertical-key", "message": "Hello"}
        )
        context = OpenEdxAccessProvider(api).resolve(
            SimpleNamespace(pk=123, is_authenticated=True), request
        )
        self.assertEqual(context, TrustedChatContext("lms:123", (COURSE,), COURSE, "m1_l04"))
        self.assertEqual(api.resolved, ["vertical-key"])

    def test_given_anonymous_or_unenrolled_or_inaccessible_actor_when_resolved_then_denied(
        self,
    ) -> None:
        request = parse_chat_request({"course_key": COURSE, "message": "Hello"})
        for user, api, status in (
            (SimpleNamespace(pk=None, is_authenticated=False), FakeLmsApi(), 401),
            (SimpleNamespace(pk=123, is_authenticated=True), FakeLmsApi(enrolled=()), 403),
            (SimpleNamespace(pk=123, is_authenticated=True), FakeLmsApi(accessible=False), 403),
        ):
            with self.subTest(user=user, api=api), self.assertRaises(AdapterError) as raised:
                OpenEdxAccessProvider(api).resolve(user, request)
            self.assertEqual(raised.exception.status_code, status)
            self.assertEqual(api.resolved, [])

    def test_given_no_unit_when_lms_context_resolved_then_unit_resolver_not_called(self) -> None:
        api = FakeLmsApi()
        request = parse_chat_request({"course_key": COURSE, "message": "Hello"})
        context = OpenEdxAccessProvider(api).resolve(
            SimpleNamespace(pk=123, is_authenticated=True), request
        )
        self.assertIsNone(context.unit_id)
        self.assertEqual(api.resolved, [])

    def test_given_browser_identity_when_parsed_then_rejected(self) -> None:
        for extra in ({"user_id": "intruder"}, {"enrolled_course_ids": ["qp002-en"]}):
            with self.subTest(extra=extra), self.assertRaises(AdapterError) as raised:
                parse_chat_request({"course_key": COURSE, "message": "Hello", **extra})
            self.assertEqual(raised.exception.status_code, 400)

    def test_given_invalid_message_when_parsed_then_rejected(self) -> None:
        for message in ("", "   ", 12, "x" * 8001):
            with self.subTest(message=repr(message)[:30]), self.assertRaises(AdapterError):
                parse_chat_request({"course_key": COURSE, "message": message})

    def test_given_trusted_context_when_built_then_only_server_identity_and_mapping_sent(
        self,
    ) -> None:
        request = parse_chat_request(
            {"course_key": COURSE, "unit_key": "vertical-key", "message": " Hello "}
        )
        context = TrustedChatContext(
            "lms:123", (COURSE, OTHER, "unmapped-course"), COURSE, "m1_l04"
        )
        self.assertEqual(
            build_backend_payload(request, context, COURSE_MAP),
            {
                "user_id": "lms:123",
                "course_id": "qp001-en",
                "unit_id": "m1_l04",
                "enrolled_course_ids": ["qp001-en", "qp002-en"],
                "message": "Hello",
            },
        )

    def test_given_no_lesson_when_built_then_unit_remains_null(self) -> None:
        request = parse_chat_request({"course_key": COURSE, "unit_key": None, "message": "Hello"})
        context = TrustedChatContext("lms:123", (COURSE,), COURSE, None)
        self.assertIsNone(build_backend_payload(request, context, COURSE_MAP)["unit_id"])

    def test_given_no_enrollment_when_built_then_access_denied(self) -> None:
        request = parse_chat_request({"course_key": COURSE, "message": "Hello"})
        context = TrustedChatContext("lms:123", (OTHER,), COURSE, None)
        with self.assertRaises(AdapterError) as raised:
            build_backend_payload(request, context, COURSE_MAP)
        self.assertEqual(raised.exception.status_code, 403)

    def test_given_foreign_or_unresolved_context_when_built_then_rejected(self) -> None:
        request = parse_chat_request(
            {"course_key": COURSE, "unit_key": "vertical", "message": "Hello"}
        )
        for context in (
            TrustedChatContext("lms:123", (COURSE,), OTHER, "m1_l04"),
            TrustedChatContext("lms:123", (COURSE,), COURSE, None),
        ):
            with self.subTest(context=context), self.assertRaises(AdapterError):
                build_backend_payload(request, context, COURSE_MAP)

    def test_given_server_token_when_forwarded_then_token_sent_only_in_header_and_debug_removed(
        self,
    ) -> None:
        with backend() as url:
            response = forward_chat(
                {"message": "Hello"}, backend_url=url, backend_token="service-secret"
            )
        self.assertEqual(
            BackendHandler.calls, [("/chat", "Bearer service-secret", {"message": "Hello"})]
        )
        self.assertEqual(response, {"answer": "An answer", "route": "answer", "citations": []})

    def test_given_backend_error_when_forwarded_then_body_not_exposed(self) -> None:
        for status, expected in ((401, 503), (403, 403), (404, 404), (422, 502), (500, 502)):
            with self.subTest(status=status), backend(status, {"detail": "service-secret"}) as url:
                with self.assertRaises(AdapterError) as raised:
                    forward_chat({}, backend_url=url, backend_token="service-secret")
                self.assertEqual(raised.exception.status_code, expected)
                self.assertNotIn("service-secret", raised.exception.public_message)

    def test_given_malformed_answer_when_forwarded_then_bad_gateway(self) -> None:
        with backend(body={"answer": ["bad"], "citations": []}) as url:
            with self.assertRaises(AdapterError) as raised:
                forward_chat({}, backend_url=url, backend_token="service-secret")
        self.assertEqual(raised.exception.status_code, 502)


if __name__ == "__main__":
    unittest.main()
