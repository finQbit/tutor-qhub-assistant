# Quantum Hub assistant Tutor plugin

A Learning MFE extension for Open edX Verawood: the Quantum Hub assistant
panel in the Learning header. The panel calls the assistant directly from the
browser; the plugin adds only the assistant's URL to the LMS settings, no LMS
code. An optional diagnostic panel shows the route parameters the header slot
receives.

Tested with Tutor 22.0.4 and tutor-mfe 22.1.2, it is compatible with the
current Open edX release train. It is not compatible with earlier releases.

## The panel

**Asystent** / **Assistant** in the Learning header opens the panel beside the
lesson. The panel:

- posts each question to `<QHUB_ASSISTANT_URL>chat/stream` with
  `Content-Type: application/json`, `credentials: 'include'` and the body
  `{course_id, unit_id, message}`. `course_id` is the course key and `unit_id`
  the usage key of the current unit (`unitId` from Learning's route), or
  `null` outside a unit. The browser sends Learning's session cookies; the
  assistant authenticates the learner with them;
- on `401`, refreshes the session token with frontend-platform's
  `fetchAuthenticatedUser({ forceRefresh: true })` and retries once. A `403`
  shows an error without a retry;
- shows text deltas as they arrive, then the `sources` as links: a unit opens in
  Learning at `/course/<course key>/<usage key>`, and a source from another
  course shows that course's title when the event carries `course_title`. Other
  sources link to their own `http(s)` URL;
- says, before the first answer, that the assistant is AI, that only the team
  running it reads stored conversations, and that the learner must not enter
  their bank's data;
- blocks a message over 500 characters and shows the count. Characters are
  counted as code points, as the assistant counts them;
- **Nowa rozmowa** / **New conversation** posts `{course_id}` to
  `<QHUB_ASSISTANT_URL>chat/new`. The panel clears the course's conversation
  only after the assistant confirms; if the request fails, the history stays;
- shows every string in Polish when Learning renders in Polish (react-intl's
  locale from frontend-platform), otherwise in English.

### Stream format

The assistant's event schema is not final. The panel reads `text/event-stream`
events with a `data:` line each:

- `delta`: a JSON string, appended to the answer;
- `sources`: a JSON array of objects with `course_id` and `unit_id` (Open edX
  keys), `unit_title`, and optionally `course_title`; or `url` and `title` for
  a link;
- `done`: a JSON object. When it carries an `answer` string, that replaces the
  streamed text; when no `sources` event came, its `citations` array is used.
  This keeps the panel compatible with the PoC's current `done` event.

Other event names are ignored. A stream that ends without `done` leaves a
partial answer with a retry button.

The panel also keeps each course's conversation, draft and open state in
`sessionStorage` for the tab, separately for each learner and assistant URL. An
interrupted request becomes retryable after a reload and is not sent again
automatically. If browser storage is unavailable, the panel works in memory.

The panel renders Markdown and LaTeX math: `$...$` inline and display math
between two separate lines containing `$$`. Embedded HTML is ignored. KaTeX and
its fonts are bundled locally, without a CDN. The panel follows the host theme
and its Paragon tokens. UI follow-ups are tracked in [TODO.md](TODO.md).

## Set up and check a fresh clone

**Given** a fresh clone with only Git, a shell and [mise](https://mise.jdx.dev/),
**when** you install the tools and run setup twice,
**then** both check suites pass without a Docker daemon, secrets or cloud access.

Run these commands from the repository root. For everyday use, run setup once.

```bash
mise trust && mise install
mise exec -- make setup
mise exec -- make setup
mise exec -- make check
```

`mise.toml` pins Make, uv and Node.js. uv reads `.python-version` and
downloads Python if needed. Setup installs dependencies from `uv.lock`
and `package-lock.json`. Downloads need network access.

## Develop the panel

Start the preview after setup. It runs without a Tutor stack or model credentials.
`make dev` runs npm through uv so the mock uses `python3` from `.venv`.

```bash
mise exec -- make dev
```

Open <http://127.0.0.1:5173>. The preview renders the same conversation
component against a local mock of the assistant, `dev/server.py`, which streams
`delta`, `sources` and `done` and confirms `chat/new`. Change the course,
lesson, Learning language, theme and response scenario (normal, slow, error,
`403`) in the sidebar. The mock uses the `COURSES` fixtures in `dev/server.py`
and skips login. Ask “What is a qubit?” to test math rendering.

### Debug the preview

Inspect `/api/chat/stream` in the browser's Network tab to see the events.
Select **Błąd połączenia** in the sidebar to reproduce a `503` response.
Frontend changes reload automatically. Changes to `dev/*.py` restart the mock.
Ctrl+C stops both processes. Set `QHUB_ASSISTANT_DEV_PORT` and
`QHUB_ASSISTANT_DEV_API_PORT` if ports 5173 and 8765 are occupied. Set
`QHUB_ASSISTANT_PYTHON` to override the mock's Python executable.

### Acceptance scenario

**Given** the preview with a selected lesson,
**when** the learner opens it and sends a question,
**then** the AI and data notice is visible before the answer, the answer
streams, and its sources appear as cards. A message over 500 characters cannot
be sent. **New conversation** clears the course only after the mock confirms;
with the error scenario, the history stays.

Also check that changing a lesson keeps the conversation, changing a course
isolates it, and retrying an error uses the original question and lesson.

## Install

Download the wheel and `SHA256SUMS` from the matching
[GitHub Release](https://github.com/finQbit/tutor-qhub-assistant/releases).
Verify the wheel checksum, install it in the environment that runs Tutor,
then enable it:

```bash
pip install /path/to/tutor_qhub_assistant-<version>-py3-none-any.whl
tutor plugins enable mfe qhub-assistant
tutor config save --set QHUB_ASSISTANT_URL=https://assistant.example.org/
tutor images build mfe
```

`QHUB_ASSISTANT_URL` is the assistant's base URL, ending with `/`. It has no
default: `tutor config save` without it fails with
`Missing configuration value: 'QHUB_ASSISTANT_URL' is undefined`. The assistant
must run on a host that receives Learning's session cookies, allow Learning's
origin with credentials, and send the CORS headers on error responses too, so
the panel can read `401` and `403`.

Use the resulting MFE image through your environment's existing deployment
process. Enabling this plugin does not deploy an environment.

The URL is a **runtime** setting of the LMS, so one MFE image serves every
environment. The plugin adds it to the LMS's `MFE_CONFIG`, which the LMS serves
at `/api/mfe_config/v1`; Learning merges it into frontend-platform's
`getConfig()` at startup and the panel reads it when it renders. The panel
renders nothing when the value is missing or empty, for example when the LMS
lacks the plugin or the config request fails. The environment that runs the LMS
must enable the plugin and set the URL. To change it, run `tutor config save`
with the new URL and restart the LMS; no MFE rebuild is needed. Browsers may
keep the previous value for up to 5 minutes: frontend-platform caches the
response. A `MFE_CONFIG` in an LMS site configuration replaces the settings'
`MFE_CONFIG` and must then carry `QHUB_ASSISTANT_URL` itself.

`QHUB_LEARNING_ASSISTANT_DIAGNOSTIC` (default `false`) is a **build-time**
setting: changing it does not change an existing bundle or a page already
loaded in a browser. To remove the panel, disable the plugin and rebuild, or
restore the previous MFE image and reload.

## Try it in a local Open edX stack

`make local-mfe` rebuilds Learning of an existing local Tutor stack with this
checkout and swaps the stack's MFE image (`STACK=` selects the stack, default
`~/Projects/quantum-hub-curriculum`). It also enables the plugin in the stack,
sets `QHUB_ASSISTANT_URL` there and restarts the stack's LMS, which serves the
URL; it uses the stack's Tutor pins plus this checkout's wheel. The panel calls
`QHUB_ASSISTANT_URL`, by default the mock at `http://127.0.0.1:8765/api/`. Run
the mock with the stack's Learning origin, which it then allows with
credentials:

```bash
QHUB_ASSISTANT_PREVIEW_ORIGIN=http://apps.local.openedx.io mise exec -- uv run python dev/server.py   # keep it running
mise exec -- make local-mfe   # in another terminal
```

To use another assistant, export `QHUB_ASSISTANT_URL` before `make local-mfe`.
The script prints the rollback command.

## Integration boundary

The plugin contributes to
`org.openedx.frontend.layout.learning_header_actions.v1` through tutor-mfe's
`PLUGIN_SLOTS` hook and preserves the header's default content. It sets
`MFE_CONFIG["QHUB_ASSISTANT_URL"]` through tutor-mfe's
`mfe-lms-production-settings` and `mfe-lms-development-settings` patches. The
panel uses the React, React Router, frontend-platform and react-intl versions
already installed by Learning. The plugin installs its Markdown and math
dependencies only in the Learning build. Both builds read versions from the
frontend `package.json`.

The diagnostic panel (`QHUB_LEARNING_ASSISTANT_DIAGNOSTIC=true`) shows
`pathname`, `courseId`, `sequenceId` and `unitId` from `useLocation()` and
`useParams()`.

## Verify

`mise exec -- make check` runs both targets. Run either target separately
to investigate a failure.

1. `mise exec -- make check-python` runs Ruff lint and format checks, strict
   mypy, the Python tests, the Tutor render scenario and the package build.
2. `mise exec -- make check-frontend` runs `npm test` and builds the
   conversation preview with `npm run build`.

`npm test` covers stream parsing, the 401 refresh and single retry, the
500-character limit, the language choice, source links, conversation recovery,
the new-conversation rule, and the panel's runtime URL: it renders nothing
without the value and posts to it when present. The Python tests exercise the
mock's real HTTP handler without a listening socket. The render scenario uses
real Tutor in an isolated temporary directory: the missing URL, the URL in the
LMS settings and not in the bundle, the panel, the diagnostic toggle, the
packaged frontend and the removed plugin. It does not start an LMS.

Run the [browser scenario](#acceptance-scenario) against the mock without
Docker. Only the [Learning rebuild and browser check in Open edX](#try-it-in-a-local-open-edx-stack)
need the Tutor stack with Docker.

## Release and source availability

GitHub Actions runs lint, strict type checking, mock tests, the real Tutor
render scenario, package builds and the installed-wheel scenario on Python
3.12 and 3.14. A separate Node.js job tests the panel logic, then builds
the conversation preview. **Fresh clone** repeats setup and runs both check
targets in a minimal Debian container.
The workflow runs for pull requests, pushes to `main`, version tags and manual requests.

Publication on `main` waits for both Python jobs and **Conversation preview**.
It runs independently of **Fresh clone**. The workflow publishes a new version
from `pyproject.toml` as `v<version>`. Each release contains the wheel,
source archive and `SHA256SUMS`.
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
