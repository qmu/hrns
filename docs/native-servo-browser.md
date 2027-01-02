# Servo browser (`servo_browse`, opt-in)

A minimal, lightweight browser route for agent page work where startup speed and
footprint matter more than full web compatibility. The parent starts a locally
installed, headless [Servo](https://servo.org/) shell with its WebDriver endpoint
on a loopback port, runs a bounded step list and always stops the shell. One
Servo process serves one call; nothing persists between calls.

Compared with [`browser_run`](native-browser.md) (real Chromium in a networkless
Docker container with parent-mediated HTTPS, cookies and secrets), this route
trades those guarantees for size and speed: no Docker image, no container
startup, no broker round-trips. It is the fast sibling of
[`web_fetch`](web-fetch.md) for pages that need a real engine (JavaScript,
DOM-built content) rather than a single GET.

## What it is not

- Servo fetches pages itself over the network. There is no secret broker, no
  parent-held cookies, no client certificates and no redaction. Step values are
  literal text; a `{{name}}` placeholder is refused before the shell starts.
  Credentialed or secret-bearing workflows stay on `browser_run`.
- No downloads, multi-tab, iframe traversal or file uploads.
- Servo's web compatibility is narrower than Chromium's; a page that renders
  incompletely is a page to take to `browser_run`, not a harness failure.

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

The tool registers only in a Full root run with all three present; a child run
never gets it. `https://` URLs only; `HRNS_SERVO_LOCAL=1` additionally admits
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

The operations, selector waits (15 s default, `timeout_ms` 1..60000), snapshot
bounds (`max_text_chars` 0..16000, 32-item link/input/button caps with
truncation flags, no input values) and the completed-steps/`stopped_at` report
match `browser_run`'s semantics, so a plan written for one route reads the same
on the other. `download` and secret placeholders are the deliberate exceptions.

## Bounds

- At most 32 steps and a 32 KiB workflow, validated before any process starts.
- The whole call is bounded by the configured command timeout (at most 120
  seconds); shell startup gets at most 20 seconds of that. The report is
  bounded at 192 KiB; the shell is killed when the call returns, on success and
  on failure alike.
- The WebDriver endpoint is loopback-only and exists only while the call runs.
  Step scripts are the same read/fill/click/snapshot expressions `browser_run`
  issues over DevTools, sent over WebDriver `execute/sync`.

## Implementation and evidence

`src/servo_browser.rs` holds validation, the shell lifecycle and the WebDriver
client; `lua/servo_browse.lua` owns the tool text (`servo_browse` extension,
registered like `web_fetch`). Unit tests cover step validation, a scripted
loopback WebDriver exchange (completed and failed runs, bounded failure text)
and shell startup failures. They run in the Full Cargo configuration without a
Servo install. A real-Servo check needs an installed shell and is operator-run;
no web-compatibility or speed claim is made beyond the bounds above.
