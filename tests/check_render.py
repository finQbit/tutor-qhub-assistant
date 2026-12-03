"""Exercise the installed wheel through Tutor's real CLI, without an LMS."""

import os
import subprocess
import tempfile
from pathlib import Path


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="qhub-assistant-render-") as temporary:
        root = Path(temporary)
        (root / "plugins").mkdir()
        environment = {**os.environ, "TUTOR_PLUGINS_ROOT": str(root / "plugins")}
        (root / "config.yml").write_text(
            "PLUGINS:\n- mfe\n- qhub-assistant\nLMS_HOST: local.openedx.io\n"
        )

        def tutor(*arguments: str) -> None:
            result = subprocess.run(
                ["tutor", "--root", str(root), *arguments],
                env=environment,
                capture_output=True,
                text=True,
            )
            if result.returncode:
                raise RuntimeError(result.stdout + result.stderr)

        def render() -> str:
            tutor("config", "save")
            return (root / "env/plugins/mfe/build/mfe/env.config.jsx").read_text()

        disabled = render()
        assert "function QhubLearningAssistantDiagnostic()" not in disabled
        assert "const QhubLearningAssistantDiagnostic = () => null;" in disabled

        tutor("config", "save", "--set", "QHUB_LEARNING_ASSISTANT_DIAGNOSTIC=true")
        enabled = render()
        learning = enabled.split("if (process.env.APP_ID == 'learning') {", 1)[1].split(
            "if (process.env.APP_ID ==", 1
        )[0]
        assert "function QhubLearningAssistantDiagnostic()" in learning
        assert "RenderWidget: QhubLearningAssistantDiagnostic" in learning
        assert "keepDefault: true" in enabled
        assert "const { courseId, sequenceId, unitId } = useParams();" in learning
        assert "Test asystenta" in learning
        assert enabled.count("function QhubLearningAssistantDiagnostic()") == 1

        tutor("config", "save", "--set", "QHUB_LEARNING_ASSISTANT_DIAGNOSTIC=false")
        assert render() == disabled

        tutor("plugins", "disable", "qhub-assistant")
        removed = render()
        assert "qhub_learning_assistant_diagnostic" not in removed
        assert "QhubLearningAssistantDiagnostic" not in removed
    print("PASS: default off, enabled in Learning, off again, plugin removed")


if __name__ == "__main__":
    main()
