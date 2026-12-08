"""Exercise the installed wheel through Tutor's real CLI, without an LMS."""

import os
import subprocess
import tempfile
from importlib.resources import files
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
        build = root / "env/plugins/mfe/build/mfe"
        install_manifest = "COPY qhub-assistant/frontend/package.json /tmp/qhub-assistant-ui.json"
        assert install_manifest not in (build / "Dockerfile").read_text()
        assert "./qhub-assistant/frontend/LearningAssistant.jsx" not in disabled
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

        tutor("config", "save", "--set", "QHUB_LEARNING_ASSISTANT_PREVIEW=true")
        preview = render()
        assert preview.count("await import('./qhub-assistant/frontend/LearningAssistant.jsx')") == 1
        assert 'qhubWithApiUrl("")' in preview
        tutor(
            "config",
            "save",
            "--set",
            "QHUB_LEARNING_ASSISTANT_PREVIEW_API_URL=/qhub-assistant/api/qhub-assistant/v1/chat",
        )
        assert 'qhubWithApiUrl("/qhub-assistant/api/qhub-assistant/v1/chat")' in render()
        tutor("config", "save", "--set", "QHUB_LEARNING_ASSISTANT_PREVIEW_API_URL=")
        assert render() == preview
        build = root / "env/plugins/mfe/build/mfe"
        assert (
            "COPY qhub-assistant /openedx/app/qhub-assistant" in (build / "Dockerfile").read_text()
        )
        dockerfile = (build / "Dockerfile").read_text()
        learning_stage = dockerfile.split(" AS learning-common", 1)[1].split("\nFROM ", 1)[0]
        assert install_manifest in learning_stage
        assert dockerfile.count(install_manifest) == 1
        source = files("tutor_qhub_assistant").joinpath("templates/qhub-assistant/frontend")
        for name in (
            "LearningAssistant.jsx",
            "AssistantChat.jsx",
            "AssistantAnswer.jsx",
            "chat-session.js",
            "chat-transport.js",
            "package.json",
            "assistant.css",
            "learning-assistant.css",
        ):
            assert (build / "qhub-assistant/frontend" / name).read_bytes() == source.joinpath(
                name
            ).read_bytes()
        tutor("config", "save", "--set", "QHUB_LEARNING_ASSISTANT_PREVIEW=false")
        assert render() == disabled
        assert install_manifest not in (build / "Dockerfile").read_text()

        tutor("plugins", "disable", "qhub-assistant")
        removed = render()
        assert "qhub_learning_assistant_diagnostic" not in removed
        assert "QhubLearningAssistantDiagnostic" not in removed
        assert "qhub_learning_assistant_preview" not in removed
    print("PASS: diagnostic and conversation preview toggle, packaged frontend, plugin removed")


if __name__ == "__main__":
    main()
