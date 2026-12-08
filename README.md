# Quantum Hub assistant Tutor plugin

A small, optional Learning MFE extension for Open edX Verawood. The current
release contains the diagnostic panel used to check the integration point.
It does not call an AI backend.

Tested with Tutor 22.0.4 and tutor-mfe 22.1.2, it is compatible with the
current Open edX release train. It is not compatible with earlier releases.

## Develop the conversation form

This checkout includes a standalone React conversation form and an optional
LMS adapter. The published `0.1.0` Tutor plugin still installs the diagnostic
panel. This checkout also provides an opt-in Learning preview, enabled with
`QHUB_LEARNING_ASSISTANT_PREVIEW=true` in an existing Open edX stack.

Use Node.js 22.15 or later and Python 3.11 or later. No Tutor, Open edX, Docker,
Python packages or model credentials are needed for the default preview.

```bash
npm ci
npm run dev
```

Open <http://127.0.0.1:5173>. The default mode uses a local Python mock. Change
the course, lesson and response scenario in the sidebar. The form supports
pending responses, errors and retries, and separate conversations per course.
Enter sends a message; Shift+Enter adds a line. Conversations and drafts are
saved in `sessionStorage` for this tab, so they survive page reloads, including
the Indigo theme switch. Changing the lesson preserves the course's conversation.
Learning also restores whether the panel was open. Its cache is separate for
each authenticated learner and transport; the standalone preview uses its own
cache, separate for mock and backend mode.

**Wyczyść widok** removes the current course's visible messages and draft from
the tab cache. Other courses keep their conversations. The action is disabled
while an answer is in flight. It does not reset the backend's model context;
the PoC currently exposes no endpoint for starting a fresh conversation.

An interrupted request becomes retryable after reload and is not sent again
automatically. This cache restores only the displayed conversation; it does
not change the backend's history or authorization. If browser storage is
unavailable, the form continues to work in memory.

Frontend changes reload automatically. Changes to the Python adapter restart
the preview API. Ctrl+C stops both processes. Set `QHUB_ASSISTANT_DEV_PORT`
and `QHUB_ASSISTANT_DEV_API_PORT` if ports 5173 and 8765 are occupied.
Set `QHUB_ASSISTANT_PYTHON` if the Python executable is not named `python3`.

The form renders Markdown and LaTeX math: `$...$` inline and display math
between two separate lines containing `$$`. It supports bold text, lists, links and code. Embedded HTML is
ignored. KaTeX and its fonts are bundled locally, without a CDN.

Try asking about a qubit in mock mode to see formatted formulas.
Use **Motyw formularza** to check the light and dark panel in the standalone
preview. In Learning, the panel follows the host theme and its Paragon tokens,
including headings, formulas, source cards and the input.

Answers appear progressively through SSE, including in mock mode. The browser
requests `Accept: text/event-stream` at the existing adapter URL. The adapter
calls the backend's `POST /chat/stream`, forwards `delta` text and strips debug
metadata from `done`. The final `done.answer` replaces the draft text, and its
citations become the source cards. Existing JSON clients continue to use `/chat`.
A stream that ends without `done` leaves a partial answer with a retry button.
The service credential stays in the server adapter. If a reverse proxy buffers
responses, disable buffering for this endpoint; the adapter also sends
`X-Accel-Buffering: no`.
The source list initially shows three unique sources. **Pokaż pozostałe (N)**
expands the rest, and **Pokaż mniej** collapses them again.
Source links appear only when the backend provides a URL; the current PoC
contract does not include one. UI follow-ups are tracked in [TODO.md](TODO.md).

### Use a local assistant backend

Start the existing assistant PoC in its **integration mode**. Configure its
`QH_MODE=integration` and `QH_SERVICE_TOKEN`, then use the same token as
`QHUB_ASSISTANT_BACKEND_TOKEN` in the preview process. Do not use a production
credential. The preview sends the existing `/chat` contract:
`user_id`, `course_id`, `unit_id`, `enrolled_course_ids` and `message`.

```bash
export QHUB_ASSISTANT_BACKEND_URL=http://127.0.0.1:8080
read -rs -p 'Local integration token: ' QHUB_ASSISTANT_BACKEND_TOKEN; echo
export QHUB_ASSISTANT_BACKEND_TOKEN
npm run dev
```

The URL is the backend's base URL, without `/chat`. The preview accepts only
a local backend. The token stays in Python; it never enters the browser bundle
or a browser request. Stop and restart `npm run dev` after changing environment
variables. Unset both variables to return to the mock.

Both modes use a fixed server-side identity (`lms-dev:preview`) enrolled in
`qp001-en` and `qp002-en`. Course and lesson selectors use explicit fixtures
from `dev/server.py`; lesson keys are demonstrative, not real LMS keys. A lesson
maps to a PoC unit ID; no selected lesson sends `unit_id: null`. This preview
does not prove LMS authentication or authorization. The backend may preserve
its own conversation history across preview reloads.

### Acceptance scenario

**Given** the preview runs in mock mode with no selected lesson,
**when** the learner sends a question,
**then** the form shows a pending state followed by an answer and its sources.

Also check that changing a lesson keeps the conversation, changing a course
isolates it, and retrying an error uses the original question and lesson.
A response arriving after a course switch must stay in the original course.

### Optional LMS adapter

`src/tutor_qhub_assistant/lms/` contains the future server boundary. Its Django
view requires an authenticated LMS session and CSRF protection. The Open edX
provider checks active enrollments and course access, then resolves an
accessible vertical to its parent sequential's PoC ID. The browser sends only
`course_key`, nullable `unit_key` and `message`; identity and enrollments come
from the server on each message. The transport adds the service token and
removes backend debug data from the response.

The app and URLs are **not enabled automatically**. Mounting the app and route,
providing course mappings and settings, and connecting the Learning form to
that endpoint are separate work. The Learning preview uses a browser mock or,
optionally, the loopback preview adapter. Tests use an explicit fake LMS provider; this checkout does not verify
the provider inside a running Open edX instance. Filtering all retrieved
units against learner-specific content visibility is also not implemented.

The local preview reuses request validation, payload construction and backend
transport. It deliberately substitutes fixed development data for LMS access.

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

## Preview in an existing Open edX stack

Build a wheel from this checkout with `uv build` and install it in the Tutor
environment used by the existing stack. The published `0.1.0` wheel contains
only the diagnostic, so it does not provide this conversation preview.

Use the existing stack's Tutor wrapper and configuration root:

```bash
tutor plugins enable mfe qhub-assistant
tutor config save --set QHUB_LEARNING_ASSISTANT_DIAGNOSTIC=false --set QHUB_LEARNING_ASSISTANT_PREVIEW=true
tutor images build mfe
```

Select the resulting image through the stack's existing deployment process.
In Learning, **Asystent** opens the conversation panel beside the lesson. Its
mock replies show the current course and unit keys from the real router. The
standalone preview imports the same conversation component.

Rebuild with `QHUB_LEARNING_ASSISTANT_PREVIEW=false`, or restore the previous
MFE image, to remove the panel. This repo does not provision a separate Open edX
stack. Connecting the panel to the LMS adapter remains separate work.

### Talk to a local assistant backend

Optionally, the panel sends questions to the loopback preview adapter
`dev/server.py` instead of the browser mock. The token stays in that Python
process; the browser sends only `course_key`, `unit_key` and `message`. The
adapter still uses the fixed identity `lms-dev:preview` and no LMS access check.
Learning sends the current **sequence** key as `unit_key`; the adapter accepts
only a `type@sequential` key of the requested course and forwards its block id
as the PoC `unit_id`.

Build with a same-origin adapter URL; empty (the default) keeps the mock. The
host's web server must proxy that path to the adapter on `127.0.0.1:8765`.

```bash
tutor config save --set QHUB_LEARNING_ASSISTANT_PREVIEW=true \
  --set QHUB_LEARNING_ASSISTANT_PREVIEW_API_URL=/qhub-assistant/api/qhub-assistant/v1/chat
tutor images build mfe
```

Run the adapter on that host. `QHUB_ASSISTANT_PREVIEW_ORIGIN` is the one exact
Learning origin it trusts, in addition to the standalone preview's origins.

```bash
export QHUB_ASSISTANT_BACKEND_URL=http://127.0.0.1:8081
read -rs -p 'Local integration token: ' QHUB_ASSISTANT_BACKEND_TOKEN; echo
export QHUB_ASSISTANT_BACKEND_TOKEN
QHUB_ASSISTANT_PREVIEW_ORIGIN=http://apps.local.openedx.io PYTHONPATH=src python3 dev/server.py
```

## Integration boundary

The plugin contributes to
`org.openedx.frontend.layout.learning_header_actions.v1` through Tutor's
`PLUGIN_SLOTS` hook. It preserves the header's default content. The panel uses
the React and React Router versions already installed by Learning. The plugin
installs its Markdown and math dependencies only in the Learning build when the
preview is enabled. Both builds read versions from the frontend `package.json`.

The fields shown are `pathname`, `courseId`, `sequenceId` and `unitId` from
`useLocation()` and `useParams()`. Missing parameters are shown explicitly. This
is diagnostic context, not proof of authorization. The optional LMS adapter
must be enabled and verified separately before calling an assistant backend
from Learning.

## Verify

```bash
uv sync
npm ci
make check
npm test
npm run build
```

The adapter tests cover trusted payloads, the protected Django view and a
local HTTP transport. The preview tests exercise its real HTTP handler without
a listening socket. The frontend build compiles the reusable conversation form.
The render scenario also checks the Learning preview toggle and packaged
frontend assets, using a temporary Tutor configuration without starting Open edX.

The render check uses real Tutor in an isolated temporary directory and tests
the default, enabled, disabled and plugin-removed states. It does not start an
LMS or claim to replace a browser test.

The diagnostic's browser behavior was tested before extraction on the local
Curriculum stack: direct lesson entry, SPA navigation to another unit,
Progress/Dates, another course and restoration of the original bundle.
After installing a release, repeat those cases with the generated MFE image.

## Release and source availability

GitHub Actions runs lint, strict type checking, adapter tests, the real Tutor
render scenario, package builds and the installed-wheel scenario on Python
3.12 and 3.14. A separate Node.js job tests conversation recovery and SSE parsing, then builds
the conversation preview.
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
