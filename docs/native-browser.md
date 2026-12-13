# Native browser workflows

Full's bundled `recipes/browser.lua` provides `browser_run`: real Chromium DOM
navigation, form input, clicks, waits, snapshots and link downloads. The Rust
parent controls Chrome over its DevTools pipe. No Python, Node, Playwright server
or separately installed language runtime runs in this harness path. Chromium,
Docker and the image's shell/BusyBox are explicit task-tool dependencies.

The browser runs in a disposable, networkless Docker container. Fetch interception
passes HTTP requests to the parent's existing HTTPS broker, which verifies TLS,
uses the selected client certificate, expands named secrets and holds cookies.
The browser receives redacted page content and no Set-Cookie headers or secret
values. Form values such as `{{password}}` are placeholders until the parent
decodes the URL-encoded submission and fills them. Client certificates/private
keys, policy files and the actual workspace are not mounted in the container.
The browser uses the image plus a bounded `/tmp` tmpfs without a host bind;
its input and results pass through the parent-owned DevTools and HTTPS channels.
This is browser rendering/form execution with parent-mediated mTLS, not Chrome
certificate-store installation or a certificate-selection dialog.

## Setup

Configure the existing [HTTPS policy](native-secrets.md), then select an installed
immutable Docker image and its in-image Chromium executable. Replace the example
image placeholder with its actual 64-digit SHA-256 ID; no image is pulled implicitly.

```json
{
  "secret_broker": "/operator/actions.json",
  "docker": {
    "program": "/usr/local/bin/docker",
    "images": ["sha256:<installed-image-id>"],
    "browser": {
      "image": "sha256:<installed-image-id>",
      "program": "/opt/ms-playwright/chromium-1140/chrome-linux/chrome"
    }
  }
}
```

The executable path above matches the existing evaluation tool image; other
images must supply their actual path. The image may contain PDF/DuckDB task
tools, but browser control launches only its shell and Chromium.

Ordinary interactive startup uses the Full TUI:

```sh
hrns --preset full --config /operator/worker.json
```

When the parent has a secret broker and browser image configured, ordinary Full
automatically registers the bundled recipe. An explicit plugin providing
`browser_run` takes precedence. corpd can use the same configuration with `-p`.
The broker resolves command-backed secrets on first use before starting Chromium.
If the operator uses 1Password's app integration, 1Password can prompt for approval
during that fetch. The configured broker also exposes
`broker_actions` for action discovery. Scoped pipeline children select `browser.lua`, an
explicit image/exec capability, and declared PDF outputs; their requests return
to the original parent before any generic command execution.

## Workflow

```json
{
  "action": "portal",
  "steps": [
    {"op":"navigate", "url":"https://portal.example.test/login"},
    {"op":"fill", "selector":"#user", "value":"{{user}}"},
    {"op":"fill", "selector":"#password", "value":"{{password}}"},
    {"op":"click", "selector":"#submit"},
    {"op":"wait", "selector":"#reports"},
    {"op":"click", "selector":"#reports"},
    {"op":"wait", "selector":"#period"},
    {"op":"fill", "selector":"#period", "value":"2026-09"},
    {"op":"click", "selector":"#search"},
    {"op":"wait", "selector":"#results"},
    {"op":"snapshot"},
    {"op":"download", "selector":"a.pdf", "save_as":"invoice.pdf"}
  ]
}
```

`navigate` waits for document readiness. `fill` dispatches input/change events.
`click` issues the DOM click once; follow it with an explicit `wait` for the expected
selector, optionally a `value` substring in its text. A click alone does not prove
login/business success. `snapshot` returns bounded main-frame text, links, field
names/types and up to 32 button IDs/names/types/text (128 characters per button),
not password values. `download` resolves a link from the live DOM,
fetches it through the parent broker and writes exact bytes into `save_as`, returning
size and SHA-256. It does not scrape a PDF viewer or synthesize an artifact.

For a large page, scope a snapshot to one main-frame DOM subtree and limit its text:

```json
{"op":"snapshot", "selector":"#results", "max_text_chars":1200, "timeout_ms":1000}
```

Omit `selector` for the existing whole-document view. A supplied selector waits for its
first match; a missing match fails the step without falling back to the whole page or
replaying earlier actions. The root element itself is included when it is an input,
link or button. This does not traverse frames or shadow roots. `max_text_chars` is
0–16000 (default 16000), measured in Chromium string code units without splitting a
surrogate pair; 0 omits body text while retaining control metadata. `timeout_ms` on a
snapshot requires `selector`.

The result's `scope` is the selected CSS selector or null for the whole document.
`text_truncated` marks omitted body/subtree text; `links_truncated`, `inputs_truncated`
and `buttons_truncated` mark entries omitted by each 32-item cap. A false flag only
covers that selected subtree, not the rest of the page. Existing 256/128-character
link/button label limits remain. Input values are still excluded and the parent
still redacts named secrets. This option reduces irrelevant output; no model-token
saving or task-quality improvement is established by the API alone.

Selector steps (`fill`, `click`, `wait`, `download`) wait up to 15 seconds by
default; `timeout_ms` may override this with 1–60000 ms, within the overall
browser deadline. A missing selector stops the step with the bounded
`selector_not_found` failure kind and `stopped_at` index. No click or fill is
performed for the missing selector. This does not by itself prove that earlier
steps lacked side effects or make a workflow safe to replay.

Each call starts a fresh browser profile. Cookies persist only in the parent
broker during that parent process. Reports list completed steps and the stopped
index/error on failure. Failed writes/POSTs are not automatically replayed; unknown
HTTP effects retain the existing private journal and recovery notices. Docker
ownership/restart recovery also covers interrupted browser containers. Recovery
does not reconstruct browser DOM state or restart the workflow.

`recipes/browser.lua` accepts either inline `action` plus `steps`, or one
`plan_path` to a saved workspace JSON file containing that same object. A saved
plan may also include `plan_sha256`, the exact lowercase SHA-256 of the saved
bytes. A mismatch stops before Chromium or any browser step runs. Full's
Web Browser tab can graph and edit `*.browser.json` plans with a stale-file hash
check and passes that receipt to Use in Session. The native browser validates the saved plan again when it runs; the Web
save does not execute it or grant an action, model or Docker image.

## Bounds and current limits

- At most 32 steps and a 32 KiB workflow; global deadline/cancellation, shared
  command budget and existing HTTPS response/artifact limits apply. Every parent
  HTTP request consumes that budget, including browser subresources.
- Browser resources are bounded at 512 MiB memory, one CPU, 256 processes/threads
  and a 128 MiB temporary filesystem. These are ceilings, not measured memory
  claims. Browser startup is optional and is not part of a Minimum worker.
- Container network is disabled, root/helper mount is read-only, capabilities are
  dropped, and the existing seccomp/ownership controls apply. Chrome's internal
  sandbox is disabled inside this container; do not claim it is enabled.
- Exact action origins apply to every intercepted request, including redirects.
  CSP/CORS and duplicate response headers are retained; cookies and transfer framing
  stay with the parent. Compressed browser responses are refused if the server
  ignores the requested identity encoding, because secret redaction must inspect
  the bytes before they enter the browser.
- Current operations target the main page. Multi-tab/iframe workflows, service
  workers, WebSockets, browser file uploads/blob downloads, duplicate form fields,
  browser state resumption and general modern-app compatibility remain unfinished.
  Multipart/omitted request bodies fail rather than silently dropping fields.
  The underlying broker currently supports GET, POST and PUT; HEAD/OPTIONS and
  applications requiring those methods are not yet supported.
- Browser link downloads use the parent HTTP tool's bounded recovery for a
  received GET response: one retry for 502/503/504, or one configured login
  followed by a GET retry for 401 or a login redirect. The login action must
  be configured for the same origin. Unknown transport outcomes and POST/PUT
  are not replayed. DOM navigation and form interactions still need explicit
  workflow steps. Per-step action narrowing and real cloud adapters remain
  separate pending work.

## Evidence

`eval/test_native_browser.py` runs actual Chromium with a JavaScript-dependent login
form, real certificate-authenticated HTTPS, parent-held cookies and binary PDF
comparison. It inspects the running container's network/mount configuration and
checks known-secret absence from workspace/session artifacts. Negative controls
cover cross-origin requests, invalid selectors, CSP enforcement and parent SIGKILL
during a POST without replay.

`eval/test_native_browser_pipeline.py` replaces the download stage of the existing
six-step control with actual browser login/report forms. The unchanged independent
grader checks five PDFs, JSON, CSV, uploaded DuckDB SQL results and mock Drive bytes.
The other stages are prepared and inference is scripted. This is not real-model
quality evidence, all-generated harness acceptance, real S3/Drive compatibility or
Full v1 completion.

The builder control also runs a deliberately broken browser candidate, passes its
bounded child-reported failure to the next generation request, grades the revised
candidate by PDF SHA-256 and redeploys the retained Lua into a native pipeline.
The generator and child responses in this control are scripted: the 0/1 to 1/1
sequence proves feedback and deployment plumbing, not that a model learned to
repair the workflow. `child_feedback.verified=false` distinguishes reported causes
from the parent's artifact checks. No human approval is involved.

Protocol references: [Chromium DevTools Fetch](https://chromedevtools.github.io/devtools-protocol/tot/Fetch/)
and [Chromium's debugging pipe descriptors](https://chromium.googlesource.com/chromium/src/+/e972c575b9a075ab5dcadddf269d60bb23d4af35).

A [registered real-model integration](../eval/evidence/native-generated-browser-interpretation-2.json)
subsequently passed generation/training, retained-source deployment into the six-step
pipeline and a fixed-tool replay on a different month. Cost: 26 requests / 60,978
tokens. The earlier [failed condition](../eval/evidence/native-generated-browser-interpretation-1.json)
used 8 requests / 18,915 tokens: the objective omitted the registered action name,
and both candidates guessed the tool name instead. Supplying `job.action` explicitly
was the only condition change. Both passing training rounds scored 1/1; no revision
gain is demonstrated. Five downstream stages remain prepared, the portal/template
is synthetic, no faults were injected and cloud storage is mocked.

## Computer use

With the browser image and named HTTPS action configured as above, sign in with
`hrns control login` (Sign in with ChatGPT) and start the Full parent:

```sh
hrns --preset full --access full --config /operator/hrns.json --extensions +computer_use
```

Automatic Full startup grants the computer route to its native control broker.
For an already managed broker, pass `--computer-model MODEL` and
`--computer-max-requests N` to `hrns control serve` and configure its
`broker_socket`. Set `--computer-timeout SECONDS` on a managed broker to match
a non-default tool time limit. This sets the broker's per-turn HTTP phase and
total limits for computer requests, subject to any explicit shorter broker
`--total-timeout`. A direct main-model endpoint alone supplies no computer broker.

To use an OpenAI API key instead (pay-as-you-go), store it once with
`hrns control login-openai`. Computer requests then use that key and the ChatGPT
sign-in is not used for them; `hrns control logout` removes it. On 2026-11-24 the
ChatGPT sign-in route answered the first computer request with HTTP 400 twice
(reason not identified), so the key is currently the working route.

Ask the main model to use `operate_browser`. For example:

```json
{"action":"portal","goal":"Read the displayed invoice total","start_url":"https://portal.example/invoices","max_steps":8}
```

`action` selects the allowed origins. Optional `login_steps` are up to 32
ordinary `browser_run` steps executed before navigation to `start_url`.
Use selectors and secret placeholders for login. The model sees the goal and a
PNG of the viewport, including visible account or business data. OpenAI stores
the Responses conversation so subsequent screenshots can be sent with the
previous response ID. The worker receives no OpenAI token. The main conversation
receives the reported answer, usage, cost estimate when available and local
evidence paths. Answers carry `verified:false`.

Login steps and the initial document navigation keep their strict checks.
During the visual run, Chromium receives `BlockedByClient` for requests outside
the action's origins, including document navigations. The parent never sends
those requests. If Chromium opens an error page, the model can return to the
previous history entry with Alt+Left. A GET or HEAD subresource (including one
on the start page) that fails during request preparation or transport receives
`Failed`. HTTP responses, including non-success status codes, still follow
the existing broker handling. Allowed document failures, failed or uncertain
writes, placeholder refusals and run-wide safety checks still stop the run.
`browser_run` still stops on broker errors.

The tool result includes `blocked_requests` and `failed_requests` across the
run, and `blocked_origins` with up to 32 distinct denied origins. Each origin is
at most 255 bytes and contains only scheme, host and port if present. Origins
that would expose a protected value are omitted. The run stops with `failed`
and a limit reason when the combined count reaches 2,000, subject to the
existing run limits. These fields are for the caller. The computer model's
request continues to contain its goal or continuation and a screenshot.

| Config key | Default | Meaning |
| --- | --- | --- |
| `computer_model` | `gpt-6.2-sol` | OpenAI model to request through the existing ChatGPT Responses connection |
| `computer_viewport` | `1024x768` | Also accepts `1440x900` |
| `computer_max_steps` | 30 | Maximum model turns per tool invocation, configurable from 1 to 60. The tool argument `max_steps` may lower it. |
| `computer_timeout_secs` | 300 | Wall-clock seconds per tool invocation, configurable from 30 to 1800. |
| `computer_max_requests` | 120 | Computer requests per broker run, persisted across broker restarts. The shared request and token budgets also apply. |

The wall-clock limit covers startup, login, navigation, model turns and actions.
On expiry, the tool returns `timeout` with the configured limit and completed
steps, and removes the owned container. Cleanup can finish after the deadline.
`browser_run` retains its ordinary command deadline. One computer browser
operates per workspace. Each call allows 1–16 actions with
integer coordinates inside the viewport, up to 64 drag points, scroll deltas
up to 4096 per axis, waits up to 5000 milliseconds, and up to 4096 UTF-8 bytes
of typed text. Text containing `{{` stops the call. Keypresses accept one main key
(Enter, Tab, Escape, the four arrows, Backspace, Delete, Home, End, PageUp,
PageDown or Space), optionally held with Ctrl, Shift, Alt or Meta, plus
Ctrl/Meta+A to select all. A single printable character, alone or with Shift,
is typed as text. Ctrl/Meta+L followed by typed text and Enter is treated as the
address bar: the parent navigates to that `https://` URL (anything else stops the
call), and the action's origin allowlist applies as for any other navigation.
Other shortcuts stop the call. While the model operates the page, one
response may be up to 4 MiB (1 MiB elsewhere), and a failed GET of a document
shows the browser's error page instead of ending the run. File choosers are
intercepted, browser downloads are denied and additional pages are closed.

The private directory `.hrns/computer-use/<run>/` holds a step log
(`steps.jsonl`, up to 1 MiB), the most recent PNG (`last.png`, up to 1.5 MiB), and
`step-<n>.png` for each saved screenshot passed to the computer request at step
`n` (starting at 1). The per-step images have a separate 8 MiB budget per run.
When the next image would exceed that budget, that step and subsequent steps
record `"screenshot_saved":false`. The runner still updates `last.png`.
Each step row records the `blocked_requests` and `failed_requests` handled
since the previous row, including start-page subresources in the first row.
The workspace retains up to 64 runs. Archive evidence before removing
old runs to free space. A safety check returns `needs_review` and stops without
acknowledgment. If the subscription refuses the capability, the tool returns
`refused` and the provider's recognized code. A local fixture does not establish
whether a particular subscription or model supports the tool.

Run `hrns --web --root DIR` with the workspace that holds the evidence and open
the URL printed by hrns. Select **コンピューター操作**, choose a run, and click
**開く**. The view starts with the latest screenshot when available. Use the
step selector or previous and next buttons to see the recorded actions,
provider status, errors, and any saved screenshot for each step. The latest
screenshot can show the page after the final recorded actions. Older runs can
still display their `last.png`. The Web interface serves only private evidence
files, and each PNG response is limited to 1.5 MiB.
