"""Register the diagnostic through supported Tutor and tutor-mfe hooks."""

from importlib.resources import files

# Tutor's public re-export has no explicit __all__ for strict type checkers.
from tutor.hooks import Filters  # type: ignore[attr-defined]
from tutormfe.hooks import PLUGIN_SLOTS

Filters.CONFIG_DEFAULTS.add_item(("QHUB_LEARNING_ASSISTANT_DIAGNOSTIC", False))
Filters.ENV_PATCHES.add_item(
    (
        "mfe-env-config-runtime-definitions-learning",
        files("tutor_qhub_assistant")
        .joinpath("patches/mfe-env-config-runtime-definitions-learning.jsx")
        .read_text(),
    )
)
PLUGIN_SLOTS.add_item(
    (
        "learning",
        "org.openedx.frontend.layout.learning_header_actions.v1",
        """
        {
          op: PLUGIN_OPERATIONS.Insert,
          widget: {
            id: 'qhub_learning_assistant_diagnostic',
            type: DIRECT_PLUGIN,
            RenderWidget: QhubLearningAssistantDiagnostic,
          },
        }""",
    )
)
