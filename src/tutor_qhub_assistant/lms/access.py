"""Server-side LMS access checks. Open edX imports are loaded only in the LMS.

The native bridge is source-checked, but still requires a real LMS integration test.
It checks access to the selected context; it cannot filter the PoC retrieval index
by learner-specific visibility of every retrieved unit.
"""

from typing import Any, Protocol

from .service import AdapterError, BrowserChatRequest, TrustedChatContext


class LmsAccessApi(Protocol):
    def active_course_keys(self, user: Any) -> tuple[str, ...]: ...
    def ensure_course_access(self, user: Any, course_key: str) -> None: ...
    def resolve_unit_id(self, user: Any, course_key: str, unit_key: str) -> str: ...


class ChatAccessProvider(Protocol):
    def resolve(self, user: Any, request: BrowserChatRequest) -> TrustedChatContext: ...


class OpenEdxAccessProvider:
    def __init__(self, api: LmsAccessApi | None = None) -> None:
        self._api = api

    def resolve(self, user: Any, request: BrowserChatRequest) -> TrustedChatContext:
        if not user.is_authenticated or user.pk is None:
            raise AdapterError(401, "authentication_required", "Zaloguj się, aby użyć asystenta.")
        api = self._api if self._api is not None else _OpenEdxApi()
        enrolled = api.active_course_keys(user)
        if request.course_key not in enrolled:
            raise AdapterError(403, "not_enrolled", "Nie masz aktywnego zapisu na ten kurs.")
        api.ensure_course_access(user, request.course_key)
        unit_id = None
        if request.unit_key is not None:
            unit_id = api.resolve_unit_id(user, request.course_key, request.unit_key)
        return TrustedChatContext(f"lms:{user.pk}", enrolled, request.course_key, unit_id)


class _OpenEdxApi:
    """Bridge to the Open edX courseware and modulestore APIs; no fake fallback."""

    def active_course_keys(self, user: Any) -> tuple[str, ...]:
        from common.djangoapps.student.models import CourseEnrollment

        return tuple(
            str(key)
            for key in CourseEnrollment.objects.filter(user_id=user.pk, is_active=True).values_list(
                "course_id", flat=True
            )
        )

    def ensure_course_access(self, user: Any, course_key: str) -> None:
        from lms.djangoapps.courseware.courses import check_course_access
        from opaque_keys import InvalidKeyError
        from opaque_keys.edx.keys import CourseKey
        from xmodule.modulestore.django import modulestore

        try:
            key = CourseKey.from_string(course_key)
        except InvalidKeyError:
            raise AdapterError(
                400, "invalid_course", "Nieprawidłowy identyfikator kursu."
            ) from None
        course = modulestore().get_course(key)
        if course is None:
            raise AdapterError(404, "course_unavailable", "Ten kurs jest niedostępny.")
        if not check_course_access(
            course, user, "load", check_if_enrolled=True, check_if_authenticated=True
        ):
            raise AdapterError(403, "course_forbidden", "Nie masz dostępu do tego kursu.")

    def resolve_unit_id(self, user: Any, course_key: str, unit_key: str) -> str:
        from lms.djangoapps.course_blocks.api import get_course_blocks
        from opaque_keys import InvalidKeyError
        from opaque_keys.edx.keys import UsageKey
        from xmodule.modulestore.django import modulestore

        try:
            location = UsageKey.from_string(unit_key)
        except InvalidKeyError:
            raise AdapterError(400, "invalid_unit", "Nieprawidłowy identyfikator lekcji.") from None
        if str(location.course_key) != course_key:
            raise AdapterError(403, "unit_forbidden", "Nie można potwierdzić dostępu do lekcji.")
        course = modulestore().get_course(location.course_key)
        if course is None:
            raise AdapterError(404, "course_unavailable", "Ten kurs jest niedostępny.")
        # Default access transformers apply visibility, groups, dates and content gating.
        visible_blocks = get_course_blocks(user, course.location)
        return sequential_id_for_unit(location, course_key, visible_blocks)


def sequential_id_for_unit(location: Any, course_key: str, visible_blocks: Any) -> str:
    """Resolve an accessible vertical to the PoC's sequential OLX url_name.

    This deterministic helper consumes Open edX's transformed block structure;
    it does not decide which blocks are visible to the learner.
    """
    error = AdapterError(403, "unit_forbidden", "Nie można potwierdzić dostępu do lekcji.")
    if str(location.course_key) != course_key or location not in visible_blocks:
        raise error
    if location.block_type == "sequential":
        return str(location.block_id)
    if location.block_type != "vertical":
        raise error
    parents = visible_blocks.get_parents(location)
    if len(parents) != 1:
        raise error
    parent = parents[0]
    if (
        parent.block_type != "sequential"
        or str(parent.course_key) != course_key
        or parent not in visible_blocks
    ):
        raise error
    return str(parent.block_id)
