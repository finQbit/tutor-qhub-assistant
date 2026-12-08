"""Streaming contract through the transport and the real preview handler, without sockets."""

import io
import json
import unittest
from email.message import Message
from urllib.error import HTTPError
from urllib.request import Request

from preview_http import preview_response

from dev.server import COURSES
from tutor_qhub_assistant.lms.service import AdapterError
from tutor_qhub_assistant.lms.streaming import (
    BackendResponse,
    backend_events,
    encode_event,
    forward_chat_stream,
)

DONE = {
    "answer": "Końcowa odpowiedź",
    "route": "answer",
    "citations": [],
    "debug": {"secret": "hidden"},
}


class FakeBackendResponse(io.BytesIO):
    def __init__(self, data: bytes, content_type: str = "text/event-stream") -> None:
        super().__init__(data)
        self.headers = Message()
        self.headers["Content-Type"] = content_type


class FakeOpener:
    def __init__(self, response: FakeBackendResponse, status: int = 200) -> None:
        self.response = response
        self.status = status
        self.calls: list[Request] = []

    def __call__(self, request: Request, timeout: float) -> BackendResponse:
        self.calls.append(request)
        if self.status != 200:
            raise HTTPError(
                request.full_url, self.status, "private upstream details", Message(), self.response
            )
        return self.response


def public_events(data: bytes) -> list[tuple[str, object]]:
    return list(backend_events(FakeBackendResponse(data)))


class StreamingTests(unittest.TestCase):
    def test_given_sse_when_relayed_then_delta_first_and_sanitized_done_closes_upstream(
        self,
    ) -> None:
        response = FakeBackendResponse(encode_event("delta", "Zażółć") + encode_event("done", DONE))
        opener = FakeOpener(response)
        stream = forward_chat_stream(
            {"message": "Hello"},
            backend_url="http://backend.test",
            backend_token="service-secret",
            open_response=opener,
        )
        self.assertEqual(next(iter(stream)), encode_event("delta", "Zażółć"))
        self.assertFalse(response.closed)
        rest = b"".join(stream)
        self.assertNotIn(b"hidden", rest)
        self.assertEqual(
            public_events(rest),
            [("done", {"answer": DONE["answer"], "route": "answer", "citations": []})],
        )
        self.assertTrue(response.closed)
        request = opener.calls[0]
        self.assertEqual(request.full_url, "http://backend.test/chat/stream")
        self.assertEqual(request.get_header("Authorization"), "Bearer service-secret")
        assert isinstance(request.data, bytes)
        self.assertEqual(json.loads(request.data), {"message": "Hello"})

    def test_given_unstarted_stream_when_closed_then_upstream_is_closed(self) -> None:
        response = FakeBackendResponse(encode_event("done", DONE))
        stream = forward_chat_stream(
            {},
            backend_url="http://backend.test",
            backend_token="secret",
            open_response=FakeOpener(response),
        )
        stream.close()
        self.assertTrue(response.closed)

    def test_given_broken_stream_when_relayed_then_public_error_replaces_infinite_wait(
        self,
    ) -> None:
        for body in (
            encode_event("delta", "partial"),
            encode_event("delta", {}),
            b"event: done\ndata: secret-invalid-json\n\n",
        ):
            with self.subTest(body=body):
                response = FakeBackendResponse(body)
                stream = forward_chat_stream(
                    {},
                    backend_url="http://backend.test",
                    backend_token="secret",
                    open_response=FakeOpener(response),
                )
                events = public_events(b"".join(stream))
                self.assertEqual(events[-1][0], "error")
                self.assertNotIn("secret", str(events))
                self.assertTrue(response.closed)

    def test_given_rejected_request_when_opened_then_error_precedes_http_stream(self) -> None:
        for status, expected in ((401, 503), (403, 403), (404, 404), (422, 502), (500, 502)):
            response = FakeBackendResponse(b"secret")
            with self.subTest(status=status), self.assertRaises(AdapterError) as raised:
                forward_chat_stream(
                    {},
                    backend_url="http://backend.test",
                    backend_token="secret",
                    open_response=FakeOpener(response, status),
                )
            self.assertEqual(raised.exception.status_code, expected)
            self.assertTrue(response.closed)

    def test_given_wrong_content_type_when_opened_then_upstream_is_closed(self) -> None:
        response = FakeBackendResponse(b"{}", "application/json")
        with self.assertRaises(AdapterError):
            forward_chat_stream(
                {},
                backend_url="http://backend.test",
                backend_token="secret",
                open_response=FakeOpener(response),
            )
        self.assertTrue(response.closed)

    def test_given_mock_when_requested_as_stream_then_handler_sends_deltas_and_done(self) -> None:
        status, headers, body = preview_response(
            "POST",
            "/api/qhub-assistant/v1/chat",
            {"course_key": COURSES[0].key, "unit_key": None, "message": "kubit"},
            headers={"Accept": "text/event-stream"},
        )
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("text/event-stream"))
        events = public_events(body)
        self.assertGreater(len(events), 2)
        self.assertTrue(all(kind == "delta" for kind, _ in events[:-1]))
        self.assertEqual(events[-1][0], "done")
        done = events[-1][1]
        assert isinstance(done, dict)
        self.assertEqual("".join(str(data) for _, data in events[:-1]), done["answer"])

    def test_given_browser_identity_when_stream_requested_then_handler_rejects_before_stream(
        self,
    ) -> None:
        status, headers, _ = preview_response(
            "POST",
            "/api/qhub-assistant/v1/chat",
            {"course_key": COURSES[0].key, "message": "Hello", "user_id": "spoof"},
            headers={"Accept": "text/event-stream"},
        )
        self.assertEqual(status, 400)
        self.assertTrue(headers["Content-Type"].startswith("application/json"))
