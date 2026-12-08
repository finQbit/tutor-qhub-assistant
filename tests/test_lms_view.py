"""Exercise the protected Django view with real login, sessions and CSRF checks.

Given a logged-in learner and a valid CSRF token, when the browser posts JSON,
then the view resolves trusted context and forwards the validated question.
Given an anonymous, forged, malformed or CSRF-less request, when it reaches the
view, then it fails before the trusted transport is called.
"""

import unittest
from collections.abc import Generator, Mapping
from typing import Any

import django
from django.conf import settings

if not settings.configured:
    settings.configure(
        SECRET_KEY="test-only-not-a-service-token",
        ROOT_URLCONF=__name__,
        ALLOWED_HOSTS=["testserver"],
        INSTALLED_APPS=["django.contrib.auth", "django.contrib.contenttypes"],
        MIDDLEWARE=[
            "django.contrib.sessions.middleware.SessionMiddleware",
            "django.contrib.auth.middleware.AuthenticationMiddleware",
        ],
        DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
        SESSION_ENGINE="django.contrib.sessions.backends.signed_cookies",
        PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
        QHUB_ASSISTANT_COURSE_MAP={"course-v1:finQbit+QP001+2026": "qp001-en"},
        QHUB_ASSISTANT_BACKEND_URL="https://assistant.invalid",
        QHUB_ASSISTANT_BACKEND_TOKEN="server-only-test-token",
        QHUB_ASSISTANT_TIMEOUT=90,
        DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
        USE_TZ=True,
    )

django.setup()

from django.contrib.auth import get_user_model  # noqa: E402
from django.core.management import call_command  # noqa: E402
from django.http import HttpRequest, HttpResponse  # noqa: E402
from django.test import Client  # noqa: E402
from django.urls import path  # noqa: E402
from django.views.decorators.csrf import ensure_csrf_cookie  # noqa: E402

from tutor_qhub_assistant.lms.service import (  # noqa: E402
    AdapterError,
    BrowserChatRequest,
    TrustedChatContext,
)
from tutor_qhub_assistant.lms.streaming import ChatStream, encode_event  # noqa: E402
from tutor_qhub_assistant.lms.views import make_chat_view  # noqa: E402

COURSE = "course-v1:finQbit+QP001+2026"
CHAT_URL = "/api/qhub-assistant/v1/chat"


class FakeAccessProvider:
    def __init__(self) -> None:
        self.calls: list[tuple[int, BrowserChatRequest]] = []
        self.allowed = True

    def resolve(self, user: Any, request: BrowserChatRequest) -> TrustedChatContext:
        self.calls.append((user.pk, request))
        if not self.allowed:
            raise AdapterError(403, "not_enrolled", "No active enrollment")
        unit_id = "m1_l04" if request.unit_key is not None else None
        return TrustedChatContext(f"lms:{user.pk}", (COURSE,), COURSE, unit_id)


class FakeChatTransport:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.error: AdapterError | None = None

    def __call__(
        self,
        payload: Mapping[str, object],
        *,
        backend_url: str,
        backend_token: str,
        timeout: float,
    ) -> dict[str, object]:
        self.calls.append(dict(payload))
        if self.error is not None:
            raise self.error
        return {"answer": "A course answer", "route": "answer", "citations": []}


class FakeStreamTransport:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.error: AdapterError | None = None

    def __call__(
        self,
        payload: Mapping[str, object],
        *,
        backend_url: str,
        backend_token: str,
        timeout: float,
    ) -> ChatStream:
        self.calls.append(dict(payload))
        if self.error is not None:
            raise self.error

        def events() -> Generator[bytes, None, None]:
            yield encode_event("delta", "Partial answer")
            yield encode_event(
                "done", {"answer": "A course answer", "route": "answer", "citations": []}
            )

        return events()


access_provider = FakeAccessProvider()
transport = FakeChatTransport()
stream_transport = FakeStreamTransport()


def csrf_cookie(request: HttpRequest) -> HttpResponse:
    return HttpResponse("Host page issues its normal CSRF cookie")


urlpatterns = [
    path(
        "api/qhub-assistant/v1/chat",
        make_chat_view(access_provider, transport=transport, stream_transport=stream_transport),
    ),
    path("csrf/", ensure_csrf_cookie(csrf_cookie)),
]


class LmsChatViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        call_command("migrate", verbosity=0)
        cls.user = get_user_model().objects.create_user(
            username="learner", password="test-password"
        )

    user: Any

    def setUp(self) -> None:
        access_provider.calls.clear()
        access_provider.allowed = True
        transport.calls.clear()
        transport.error = None
        stream_transport.calls.clear()
        stream_transport.error = None
        self.client = Client(enforce_csrf_checks=True)

    def login(self) -> None:
        self.assertTrue(self.client.login(username="learner", password="test-password"))

    def post(
        self,
        data: object,
        *,
        csrf: bool = True,
        content_type: str = "application/json",
        accept: str = "application/json",
    ) -> Any:
        headers = {"HTTP_ACCEPT": accept}
        if csrf:
            self.client.get("/csrf/")
            headers["HTTP_X_CSRFTOKEN"] = self.client.cookies["csrftoken"].value
        return self.client.post(CHAT_URL, data, content_type=content_type, **headers)

    def test_given_login_and_csrf_when_json_posted_then_trusted_payload_and_answer_returned(
        self,
    ) -> None:
        self.login()
        response = self.post(
            {"course_key": COURSE, "unit_key": "vertical-42", "message": " Explain "}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(), {"answer": "A course answer", "route": "answer", "citations": []}
        )
        self.assertEqual(
            access_provider.calls,
            [(self.user.pk, BrowserChatRequest(COURSE, "vertical-42", "Explain"))],
        )
        self.assertEqual(
            transport.calls,
            [
                {
                    "user_id": f"lms:{self.user.pk}",
                    "course_id": "qp001-en",
                    "unit_id": "m1_l04",
                    "enrolled_course_ids": ["qp001-en"],
                    "message": "Explain",
                }
            ],
        )
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertNotIn("server-only-test-token", response.content.decode())

    def test_given_no_login_when_json_posted_then_authentication_required(self) -> None:
        response = self.post({"course_key": COURSE, "message": "Explain"})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "authentication_required")
        self.assertEqual(access_provider.calls, [])
        self.assertEqual(transport.calls, [])

    def test_given_login_without_csrf_when_posted_then_request_rejected(self) -> None:
        self.login()
        response = self.post({"course_key": COURSE, "message": "Explain"}, csrf=False)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(access_provider.calls, [])
        self.assertEqual(transport.calls, [])

    def test_given_login_when_get_requested_then_post_required(self) -> None:
        self.login()
        response = self.client.get(CHAT_URL)
        self.assertEqual(response.status_code, 405)
        self.assertEqual(response.headers["Allow"], "POST")
        self.assertEqual(transport.calls, [])

    def test_given_browser_identity_or_enrollments_when_posted_then_rejected(self) -> None:
        self.login()
        for extra in ({"user_id": "forged"}, {"enrolled_course_ids": ["other-course"]}):
            with self.subTest(extra=extra):
                response = self.post({"course_key": COURSE, "message": "Explain", **extra})
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["error"]["code"], "invalid_request")
        self.assertEqual(access_provider.calls, [])
        self.assertEqual(transport.calls, [])

    def test_given_invalid_json_message_or_content_type_when_posted_then_rejected(self) -> None:
        self.login()
        for data, content_type, status, code in (
            ("{", "application/json", 400, "invalid_json"),
            ({"course_key": COURSE, "message": "  "}, "application/json", 400, "invalid_message"),
            ("message=Explain", "text/plain", 415, "invalid_content_type"),
        ):
            with self.subTest(data=data):
                response = self.post(data, content_type=content_type)
                self.assertEqual(response.status_code, status)
                self.assertEqual(response.json()["error"]["code"], code)
        self.assertEqual(access_provider.calls, [])
        self.assertEqual(transport.calls, [])

    def test_given_no_lesson_when_posted_then_null_context_preserved(self) -> None:
        self.login()
        response = self.post({"course_key": COURSE, "unit_key": None, "message": "Explain"})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(transport.calls[0]["unit_id"])

    def test_given_access_denied_when_posted_then_backend_not_called(self) -> None:
        self.login()
        access_provider.allowed = False
        response = self.post({"course_key": COURSE, "message": "Explain"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "not_enrolled")
        self.assertEqual(transport.calls, [])

    def test_given_transport_failure_when_posted_then_public_error_returned(self) -> None:
        self.login()
        transport.error = AdapterError(503, "backend_unavailable", "Please retry")
        response = self.post({"course_key": COURSE, "message": "Explain"})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json(), {"error": {"code": "backend_unavailable", "message": "Please retry"}}
        )
        self.assertNotIn("server-only-test-token", response.content.decode())

    def test_given_authenticated_stream_request_when_posted_then_trusted_context_is_streamed(
        self,
    ) -> None:
        self.login()
        response = self.post(
            {"course_key": COURSE, "message": "Explain"}, accept="text/event-stream"
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.streaming)
        self.assertEqual(response["Content-Type"], "text/event-stream")
        chunks = iter(response.streaming_content)
        self.assertEqual(next(chunks), encode_event("delta", "Partial answer"))
        self.assertIn(b"event: done", b"".join(chunks))
        self.assertEqual(stream_transport.calls[0]["user_id"], f"lms:{self.user.pk}")
        self.assertEqual(stream_transport.calls[0]["enrolled_course_ids"], ["qp001-en"])
        self.assertEqual(transport.calls, [])
        response.close()

    def test_given_no_login_or_csrf_when_stream_requested_then_rejected_before_stream(self) -> None:
        response = self.post(
            {"course_key": COURSE, "message": "Explain"}, accept="text/event-stream"
        )
        self.assertEqual(response.status_code, 401)
        self.login()
        response = self.post(
            {"course_key": COURSE, "message": "Explain"}, csrf=False, accept="text/event-stream"
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(stream_transport.calls, [])

    def test_given_stream_access_error_when_posted_then_real_http_status_is_preserved(self) -> None:
        self.login()
        stream_transport.error = AdapterError(404, "context_unavailable", "Unavailable lesson")
        response = self.post(
            {"course_key": COURSE, "message": "Explain"}, accept="text/event-stream"
        )
        self.assertEqual(response.status_code, 404)
        self.assertFalse(response.streaming)
        self.assertNotIn("server-only-test-token", response.content.decode())


if __name__ == "__main__":
    unittest.main()
