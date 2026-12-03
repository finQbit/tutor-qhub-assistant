# Quantum Hub assistant Tutor plugin

A small, optional Learning MFE extension for Open edX Verawood. The current
release contains the diagnostic panel used to check the integration point.
It does not call an AI backend.

Tested with Tutor 22.0.4 and tutor-mfe 22.1.2, it is compatible with the
current Open edX release train. It is not compatible with earlier releases.

## Install

Download the wheel and `SHA256SUMS` from the matching
[GitHub Release](https://github.com/finQbit/tutor-qhub-assistant/releases).
Verify the wheel checksum, install it in the environment that runs Tutor,
then enable it:

```bash
pip install /path/to/tutor_qhub_assistant-0.1.0-py3-none-any.whl
tutor plugins enable mfe qhub-assistant
tutor config save --set QHUB_LEARNING_ASSISTANT_DIAGNOSTIC=true
tutor images build mfe
```

Use the resulting MFE image through your environment's existing deployment
process. Enabling this plugin does not deploy an environment.

The flag is a **build-time** setting. Changing it does not change an existing
bundle or a page already loaded in a browser. To turn diagnostics off, rebuild
with the flag set to `false`, or restore the previous MFE image and reload.

## Integration boundary

The plugin contributes to
`org.openedx.frontend.layout.learning_header_actions.v1` through Tutor's
`PLUGIN_SLOTS` hook. It preserves the header's default content. The panel uses
the React and React Router versions already installed by Learning, so it needs
no separate npm package.

The fields shown are `pathname`, `courseId`, `sequenceId` and `unitId` from
`useLocation()` and `useParams()`. Missing parameters are shown explicitly. This
is diagnostic context, not proof of authorization. A future LMS adapter must
authenticate the learner and check access before calling an assistant backend.

## Verify

```bash
uv sync
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run python tests/check_render.py
uv build
```

The render check uses real Tutor in an isolated temporary directory and tests
the default, enabled, disabled and plugin-removed states. It does not start an
LMS or claim to replace a browser test.

The diagnostic's browser behavior was tested before extraction on the local
Curriculum stack: direct lesson entry, SPA navigation to another unit,
Progress/Dates, another course and restoration of the original bundle.
After installing a release, repeat those cases with the generated MFE image.

## Release and source availability

GitHub Actions runs lint, strict type checking, the real Tutor render scenario,
package builds and the installed-wheel scenario on Python 3.12 and 3.14.
It runs for pull requests, pushes to `main`, version tags and manual requests.

After all checks pass on `main`, a new version from `pyproject.toml` is published
as `v<version>`. Each release contains the wheel, source archive and `SHA256SUMS`.
The workflow creates the tag at the checked commit. An existing release is never
overwritten: bump `project.version` to publish a new version.

Version tags can also start the workflow, but must match `project.version`.
For a retry, run **Check and release** manually on `main`. Publication uses only
GitHub's automatic token; it needs no PyPI credentials or cloud secrets.

Consumers should pin the release wheel and its SHA-256. Do not copy plugin
sources into a consumer repository. Local artifacts can be built with `uv build`.

This package is licensed under **AGPL-3.0-only**; see [LICENSE](LICENSE).
The public source location is
<https://github.com/finQbit/tutor-qhub-assistant>.

Publishing this package alone does not provide the complete corresponding
source of a combined Learning deployment. Its operator must also provide the
matching upstream sources, local changes and required build instructions under
the applicable licenses. Deployment secrets and learner data are not release
artifacts.
