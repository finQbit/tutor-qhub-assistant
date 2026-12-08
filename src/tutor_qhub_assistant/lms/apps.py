"""Optional Django application; activation in the LMS is a separate step."""

from django.apps import AppConfig


class QHubAssistantLmsConfig(AppConfig):  # type: ignore[misc]  # Optional untyped Django base.
    name = "tutor_qhub_assistant.lms"
    label = "qhub_assistant"
    verbose_name = "Quantum Hub Assistant"
