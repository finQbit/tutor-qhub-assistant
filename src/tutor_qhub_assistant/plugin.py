"""Register optional Learning panels through supported Tutor and tutor-mfe hooks."""

from importlib.resources import files

# Tutor's public re-export has no explicit __all__ for strict type checkers.
from tutor.hooks import Filters  # type: ignore[attr-defined]
from tutormfe.hooks import PLUGIN_SLOTS

Filters.CONFIG_DEFAULTS.add_items(
    [
        ("QHUB_LEARNING_ASSISTANT_DIAGNOSTIC", False),
        ("QHUB_LEARNING_ASSISTANT_PREVIEW", False),
        # Empty keeps the browser mock; otherwise a same-origin URL of the local preview adapter.
        ("QHUB_LEARNING_ASSISTANT_PREVIEW_API_URL", ""),
    ]
)
Filters.ENV_TEMPLATE_ROOTS.add_item(str(files("tutor_qhub_assistant").joinpath("templates")))
Filters.ENV_TEMPLATE_TARGETS.add_item(("qhub-assistant", "plugins/mfe/build/mfe"))


def preserve_frontend_source(render: bool, path: str) -> bool:
    """Frontend assets are source files; leave their braces out of Jinja rendering."""
    return False if path.startswith("qhub-assistant/frontend/") else render


Filters.IS_FILE_RENDERED.add()(preserve_frontend_source)
Filters.ENV_PATCHES.add_items(
    [
        (
            "mfe-env-config-runtime-definitions-learning",
            """
{% if QHUB_LEARNING_ASSISTANT_PREVIEW %}
const { withApiUrl: qhubWithApiUrl } = await import('./qhub-assistant/frontend/LearningAssistant.jsx');
const QhubLearningAssistant = qhubWithApiUrl({{ QHUB_LEARNING_ASSISTANT_PREVIEW_API_URL|tojson }});
{% else %}
const QhubLearningAssistant = () => null;
{% endif %}
""",
        ),
        (
            "mfe-dockerfile-post-npm-install-learning",
            """
{% if QHUB_LEARNING_ASSISTANT_PREVIEW %}
COPY qhub-assistant/frontend/package.json /tmp/qhub-assistant-ui.json
RUN node -e "const fs = require('fs'); const pkg = require('./package.json'); pkg.overrides = {...pkg.overrides, ...require('/tmp/qhub-assistant-ui.json').overrides}; fs.writeFileSync('package.json', JSON.stringify(pkg))"
RUN --mount=type=cache,target=/root/.npm,sharing=shared npm install --no-save --no-audit --no-fund --registry=$NPM_REGISTRY $(node -p "Object.entries(require('/tmp/qhub-assistant-ui.json').dependencies).map(([name, version]) => name + '@' + version).join(' ')")
{% endif %}
""",
        ),
        (
            "mfe-dockerfile-pre-npm-build",
            "{% if QHUB_LEARNING_ASSISTANT_PREVIEW %}COPY qhub-assistant /openedx/app/qhub-assistant{% endif %}",
        ),
    ]
)
PLUGIN_SLOTS.add_item(
    (
        "learning",
        "org.openedx.frontend.layout.learning_header_actions.v1",
        """{
      op: PLUGIN_OPERATIONS.Insert,
      widget: {
        id: 'qhub_learning_assistant_preview',
        type: DIRECT_PLUGIN,
        RenderWidget: QhubLearningAssistant,
      },
    }""",
    )
)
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
