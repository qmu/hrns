# macOS desktop use

**Phase 2 · 2026-12-16**

Full can inspect one visible window of a running app on macOS 14.2 or later. Give the
launching program Accessibility and Screen Recording access. For background and drive actions
it also needs Input Monitoring and a working Esc listener. The tool never requests
permissions or launches the target. Other operating systems return `unavailable`.

For the Cloudflare broker, store the credential with `hrns control login-cloudflare`.
Add the following decision grant to the parent configuration, alongside the usual
main model settings.

```json
{"elastic":{"decision":{"models":{"clef-2":"cloudflare"},"max_calls":20}}}
```

```sh
hrns --preset full --access full --config /operator/hrns.json --extensions +desktop_use
```

Ask the parent to call `operate_desktop` with the exact app name or bundle ID.
For example, open a test document in TextEdit and request a preview.

```json
{"target_app":"com.apple.TextEdit","goal":"Focus the document text area","mode":"dry-run","max_steps":1}
```

## Modes

- `dry-run` is the default. It previews a proposed action without changing the app.
- `guide` shows one hint for 3.5 seconds and returns it in `answer`. The click-through
  overlay can circle a control, draw an arrow, place a label or show a message.
  Guide never sends input. The mode, target and model routes appear on the display
  containing the center of the target window.
- `background` can press, focus or set a nonsecure control using Accessibility.
- `drive` also requires `"desktop_allow_drive": true` at the top level of the
  operator configuration. Have the target in front before the tool starts.
  Drive glides the pointer, clicks, scrolls, types into focused nonsecure fields
  and sends a small set of keys (arrows, Tab, Return, Delete, Cmd+A and Cmd+S).
  The actor uses global screen coordinates in points from the upper left,
  with y increasing downward. A target must resolve to an enabled AX control
  in the pinned window. An unrecognized surface cannot receive input.

## Stopping, changing the goal and confirming

Press Esc twice within one second to cancel when the listener is attached.
During active drive, a physical key or click, scrolling, or mouse movement over
12 pixels interrupts dispatch with `interrupted_by_user`. An outstanding model
request may finish before the tool reports the stop. Loss of the listener stops input.

For consequential actions or uncertain risk in the TUI, check the app, control and
full command on the Mac. Choose **Deny** or **Allow once**. Allow becomes available
after three seconds. Drive pauses while you use the panel. A changed control or
frame voids the decision and triggers replanning. A replaced window can end the run.
There is no session approval. Headless calls such as `-p` and RPC return
`blocked` with `confirmation_required` when approval is needed.

Between steps, the tool checks the session's TUI/Web note spool. Each new note
costs a Clef-2 decision with the current frame. A note addressed to the agent
with a score of at least 0.70 can stop the run or replace the goal within the
same app and mode. In drive, a score from 0.40 up to 0.70 pauses movement for
1.5 seconds. Notes cannot authorize input. They remain available to the parent
conversation. The Web worker retains its existing restriction on desktop tools.

## Data and budgets

- Clef-2 receives the goal, window JPEG, control labels, proposed actions and steer notes. The
  overlay is excluded from the window capture. The main model may receive text and control labels to propose one command. Only use
  windows you are willing to share with these providers. Secure controls are
  excluded from AX actions, but visible personal information can appear in images.
- An action that changes the window normally costs two decisions. A text proposal needs an extra
  decision to check risk and one main-model request. The existing `computer_max_steps`
  and `computer_timeout_secs` limits apply (defaults 30 steps and 300 seconds).
  Use `max_steps` to lower the step limit. No call can increase the parent grant.
- Read `status`, `stop_reason`, `answer`, call counts and `usage`. Model judgments
  remain `verified: false`. Each run keeps timing and numeric evidence in
  `.hrns/desktop-use/<run>/steps.jsonl` without screenshots or typed values.
  The workspace holds up to 64 runs. Preserve or archive logs before removing them.

The extension requires a writable local parent with execution enabled. It is
unavailable in child tasks, the daemon and the Web UI. Terminals, hrns itself,
system authorization windows and known password managers are denied.
