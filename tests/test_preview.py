"""Given/When/Then coverage for the mock assistant behind the dev previews."""

import json
import os
import re
import unittest
from unittest import mock

from preview_http import preview_request, preview_response

from dev.server import COURSES, PreviewSettings, load_settings

LEARNING_ORIGIN = "http://apps.local.openedx.io"
LEARNING = PreviewSettings(extra_origin=LEARNING_ORIGIN)
QUESTION = {"course_id": COURSES[0].key, "unit_id": COURSES[0].units[0].key, "message": "Kubit?"}


@mock.patch("dev.server.time.sleep")
class PreviewTests(unittest.TestCase):
    def test_given_answer_when_rated_then_validate_and_overwrite(self, _: object) -> None:
        settings = PreviewSettings()
        _, _, stream = preview_response("POST", "/api/chat/stream", QUESTION, settings=settings)
        done = json.loads(stream.split(b"event: done\ndata: ")[1])
        body = {"answer_id": done["answer_id"], "rating": "down"}

        def rate(data: object, scenario: str = "answer") -> int:
            return preview_response(
                "POST",
                "/api/chat/rating",
                data,
                settings=settings,
                headers={"X-Qhub-Preview-Scenario": scenario},
            )[0]

        self.assertEqual(rate(None), 422)
        self.assertEqual(rate(body), 204)
        self.assertEqual(rate({**body, "comment": "😀" * 500}), 204)
        self.assertEqual(rate({**body, "answer_id": "missing"}), 404)
        self.assertEqual(rate(body, "error"), 503)
        for change in (
            {"comment": "x" * 501},
            {"extra": 1},
            {"rating": "other"},
            {"comment": None},
            {"answer_id": 1},
        ):
            self.assertEqual(rate({**body, **change}), 422)

    def test_given_other_origin_when_posted_then_refused_without_cors(self, _: object) -> None:
        status, headers, _body = preview_response(
            "POST", "/api/chat/stream", QUESTION, headers={"Origin": "https://example.com"}
        )
        self.assertEqual(status, 403)
        self.assertNotIn("Access-Control-Allow-Origin", headers)

    def test_given_learning_origin_when_preflighted_then_credentials_allowed(
        self, _: object
    ) -> None:
        status, headers, _body = preview_response(
            "OPTIONS", "/api/chat/stream", headers={"Origin": LEARNING_ORIGIN}, settings=LEARNING
        )
        self.assertEqual(status, 204)
        self.assertEqual(headers["Access-Control-Allow-Origin"], LEARNING_ORIGIN)
        self.assertEqual(headers["Access-Control-Allow-Credentials"], "true")

    def test_given_501_characters_when_posted_then_413_readable_by_panel(self, _: object) -> None:
        status, headers, _body = preview_response(
            "POST",
            "/api/chat/stream",
            {**QUESTION, "message": "x" * 501},
            headers={"Origin": LEARNING_ORIGIN},
            settings=LEARNING,
        )
        self.assertEqual(status, 413)
        self.assertEqual(headers["Access-Control-Allow-Origin"], LEARNING_ORIGIN)

    def test_given_question_when_streamed_then_deltas_sources_done(self, _: object) -> None:
        status, headers, body = preview_response("POST", "/api/chat/stream", QUESTION)
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("text/event-stream"))
        kinds = re.findall(r"^event: (\w+)$", body.decode(), re.MULTILINE)
        self.assertEqual(kinds[-2:], ["sources", "done"])
        self.assertEqual(set(kinds[:-2]), {"delta"})

    def test_given_course_when_new_conversation_then_confirmed(self, _: object) -> None:
        status, _headers, _body = preview_response(
            "POST", "/api/chat/new", {"course_id": COURSES[0].key}
        )
        self.assertEqual(status, 204)
        status, _result = preview_request("POST", "/api/chat/new", {})
        self.assertEqual(status, 400)

    def test_given_non_exact_origin_setting_when_loaded_then_refused(self, _: object) -> None:
        for origin in ("http://*.openedx.io/", "apps.local.openedx.io", LEARNING_ORIGIN + "/x"):
            with (
                self.subTest(origin),
                mock.patch.dict(os.environ, {"QHUB_ASSISTANT_PREVIEW_ORIGIN": origin}),
                self.assertRaises(ValueError),
            ):
                load_settings()


if __name__ == "__main__":
    unittest.main()
