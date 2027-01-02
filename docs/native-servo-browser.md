# Servo browser (`servo_browse`, opt-in)

Use one local [Servo](https://servo.org/) process for up to 32 page operations in
one tool call. Only Full builds include this adapter. It uses the existing HTTP
client and Lua runtime. Servo itself is a separate executable. This avoids
linking a rendering engine into hrns, starting a container or sending the DOM
back to the model between steps. It does not establish a speed or size advantage.

Use [web_fetch](web-fetch.md) for a single GET. Use [browser_run](native-browser.md)
for credentials, parent-mediated HTTPS, or Chromium compatibility.

## Trust boundary

- Run only a trusted headless shell on a trusted host. The process gets a new
  temporary working directory and home, with no inherited environment. It runs
  with the local user's filesystem and network permissions. The shell must bind
  WebDriver to loopback only. The port is selected before launch and cannot be
  reserved across startup. Other local processes could interfere.
- The URL check applies to explicit navigation. Servo itself handles redirects,
  clicks and subresources. There is no network filter, broker or redaction.
  A page can set cookies during a call. Never pass secrets. Credentials in the
  URL authority and `{{name}}` placeholders are refused before launch.
- No download or upload tool, multi-tab control or iframe traversal.

## Setup

Install a Servo shell that accepts `--headless --webdriver=PORT URL` (upstream
`servoshell`, or a leaner custom embedder with the same flags), then configure
its absolute path and select the extension:

```json
{"servo": {"program": "/usr/local/bin/servo"}}
```

```sh
hrns --preset full --access full --config /operator/hrns.json --extensions +servo_browse
```

Add `--list-tools` to inspect registration without starting Servo. The tool
requires a Full parent with local command execution enabled. It is unavailable
to tasks and to runs using `--no-exec`, `--read-only` or external execution. `https://` URLs only; `HRNS_SERVO_LOCAL=1` additionally admits
plain http to this machine (host exactly localhost or a loopback address), as
for `web_fetch`'s dev-server escape hatch.

## Workflow

```json
{"steps": [
  {"op": "navigate", "url": "https://docs.example.test/search"},
  {"op": "fill", "selector": "#q", "value": "quota"},
  {"op": "click", "selector": "#go"},
  {"op": "wait", "selector": "#results", "value": "quota", "timeout_ms": 5000},
  {"op": "snapshot", "selector": "#results", "max_text_chars": 1200}
]}
```

Selector waits (15 s default, `timeout_ms` 1..60000), snapshot
bounds (`max_text_chars` 0..16000, 32-item link/input/button caps with
truncation flags, no input values) and the completed-steps/`stopped_at` report
use the same step format as `browser_run`. After a click, wait for evidence of
the desired effect. A failed step is excluded from `steps` and its zero-based
index appears in `stopped_at`.

## Bounds

- At most 32 steps and a 32 KiB workflow, validated before any process starts.
- The whole call is bounded by the configured command timeout (at most 120
  seconds); shell startup gets at most 20 seconds of that. The report is
  bounded at 192 KiB; the shell is killed when the call returns, on success and
  on failure alike.
- The client connects directly to 127.0.0.1 without a proxy or redirects.
  Step scripts use WebDriver `execute/sync`. Each response is capped at 2 MiB.

## Implementation and evidence

`src/servo_browser.rs` holds validation, the shell lifecycle and the WebDriver
client; `lua/servo_browse.lua` owns the tool text (`servo_browse` extension,
registered like `web_fetch`). Unit tests cover step validation, a scripted
loopback WebDriver exchange (completed and failed runs, bounded failure text)
and shell startup failures. They run without Servo.

With a compatible shell installed, run the separate local-page check.

```sh
HRNS_TEST_SERVO=/usr/local/bin/servo cargo test --all-features --bin hrns real_servo_local_page -- --ignored --nocapture
```

It checks text rendered after filling and clicking a form on loopback. Only
after the DOM assertion passes does it print the executable file size and
elapsed time for one call including startup and teardown. This excludes shared
libraries and assets. One observation is not a comparative benchmark.
