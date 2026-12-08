"""Given/When/Then coverage for the standalone preview's trust boundary."""

import os
import unittest
from unittest import mock

from preview_http import preview_request

from dev.server import COURSES, PreviewSettings, load_settings, resolve_preview_context
from tutor_qhub_assistant.lms.service import AdapterError, BrowserChatRequest

LEARNING_ORIGIN = "http://apps.local.openedx.io"
SEQUENCE = "block-v1:finQbit+QP001-EN+main+type@sequential+block@m2_l01"


class PreviewTests(unittest.TestCase):
    def test_given_preview_when_context_loaded_then_no_service_token_reaches_browser(self) -> None:
        status, result = preview_request(
            "GET", "/api/dev/context", settings=PreviewSettings("http://localhost:8000", "secret")
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["mode"], "backend")
        self.assertNotIn("secret", str(result))
        self.assertEqual(len(result["courses"]), len(COURSES))

    def test_given_other_origin_when_posted_then_backend_not_called(self) -> None:
        status, result = preview_request(
            "POST", "/api/qhub-assistant/v1/chat", {}, headers={"Origin": "https://example.com"}
        )
        self.assertEqual(status, 403)
        self.assertEqual(result["error"]["code"], "invalid_origin")

    def test_given_browser_identity_when_posted_then_rejected(self) -> None:
        status, _ = preview_request(
            "POST",
            "/api/qhub-assistant/v1/chat",
            {"course_key": COURSES[0].key, "message": "Hello", "user_id": "spoof"},
        )
        self.assertEqual(status, 400)

    def test_given_foreign_unit_when_posted_then_rejected(self) -> None:
        status, result = preview_request(
            "POST",
            "/api/qhub-assistant/v1/chat",
            {"course_key": COURSES[0].key, "unit_key": COURSES[1].units[0].key, "message": "Hello"},
        )
        self.assertEqual(status, 404)
        self.assertEqual(result["error"]["code"], "unit_unavailable")

    def test_given_learning_sequence_key_when_resolved_then_poc_unit_is_its_block_id(self) -> None:
        context = resolve_preview_context(BrowserChatRequest(COURSES[0].key, SEQUENCE, "Hi"))
        self.assertEqual(context.unit_id, "m2_l01")
        self.assertEqual(context.user_id, "lms-dev:preview")

    def test_given_foreign_or_non_sequential_key_when_resolved_then_rejected(self) -> None:
        for unit_key in (
            SEQUENCE.replace("QP001-EN", "QP002-EN"),
            SEQUENCE.replace("type@sequential", "type@vertical"),
            SEQUENCE + "/../x",
        ):
            with self.subTest(unit_key), self.assertRaises(AdapterError) as raised:
                resolve_preview_context(BrowserChatRequest(COURSES[0].key, unit_key, "Hi"))
            self.assertEqual(raised.exception.code, "unit_unavailable")

    def test_given_configured_learning_origin_when_posted_then_only_it_is_trusted(self) -> None:
        settings = PreviewSettings(extra_origin=LEARNING_ORIGIN)
        for origin, status in ((LEARNING_ORIGIN, 400), (LEARNING_ORIGIN + ".evil.com", 403)):
            with self.subTest(origin):
                code, _ = preview_request(
                    "POST",
                    "/api/qhub-assistant/v1/chat",
                    {},
                    headers={"Origin": origin},
                    settings=settings,
                )
                self.assertEqual(code, status)

    def test_given_non_exact_origin_setting_when_loaded_then_refused(self) -> None:
        for origin in ("http://*.openedx.io/", "apps.local.openedx.io", LEARNING_ORIGIN + "/x"):
            with (
                self.subTest(origin),
                mock.patch.dict(os.environ, {"QHUB_ASSISTANT_PREVIEW_ORIGIN": origin}),
                self.assertRaises(ValueError),
            ):
                load_settings()


if __name__ == "__main__":
    unittest.main()
