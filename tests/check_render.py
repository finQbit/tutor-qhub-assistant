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

        def run_tutor(*arguments: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                ["tutor", "--root", str(root), *arguments],
                env=environment,
                capture_output=True,
                text=True,
            )

        def tutor(*arguments: str) -> None:
            result = run_tutor(*arguments)
            if result.returncode:
                raise RuntimeError(result.stdout + result.stderr)

        def render() -> str:
            tutor("config", "save")
            return (root / "env/plugins/mfe/build/mfe/env.config.jsx").read_text()

        def lms_settings() -> list[str]:
            settings = root / "env/apps/openedx/settings/lms"
            return [(settings / name).read_text() for name in ("production.py", "development.py")]

        missing = run_tutor("config", "save")
        assert missing.returncode and "QHUB_ASSISTANT_URL" in missing.stdout + missing.stderr

        url = "https://assistant.learn.example.org/"
        tutor("config", "save", "--set", f"QHUB_ASSISTANT_URL={url}")
        panel = render()
        assert panel.count("await import('./qhub-assistant/frontend/LearningAssistant.jsx')") == 1
        assert url not in panel
        setting = f'MFE_CONFIG["QHUB_ASSISTANT_URL"] = "{url}"'
        for lms in lms_settings():
            assert lms.count(setting) == 1
            assert lms.index("MFE_CONFIG = {") < lms.index(setting)
        assert "id: 'qhub_learning_assistant'" in panel
        assert "function QhubLearningAssistantDiagnostic()" not in panel
        assert "const QhubLearningAssistantDiagnostic = () => null;" in panel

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
        assert render() == panel

        build = root / "env/plugins/mfe/build/mfe"
        install_manifest = "COPY qhub-assistant/frontend/package.json /tmp/qhub-assistant-ui.json"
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
            "chat-messages.js",
            "chat-session.js",
            "chat-transport.js",
            "package.json",
            "assistant.css",
            "learning-assistant.css",
        ):
            assert (build / "qhub-assistant/frontend" / name).read_bytes() == source.joinpath(
                name
            ).read_bytes()

        tutor("plugins", "disable", "qhub-assistant")
        removed = render()
        assert "qhub_learning_assistant_diagnostic" not in removed
        assert "QhubLearningAssistantDiagnostic" not in removed
        assert "qhub_learning_assistant" not in removed
        assert install_manifest not in (build / "Dockerfile").read_text()
        assert not any("QHUB_ASSISTANT_URL" in lms for lms in lms_settings())
    print(
        "PASS: required URL in LMS settings, not in the bundle; panel, diagnostic toggle, "
        "packaged frontend, plugin removed"
    )


if __name__ == "__main__":
    main()
