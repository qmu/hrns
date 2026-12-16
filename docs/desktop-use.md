# macOS desktop use

**Phase V · 2026-12-16**

Full can inspect one visible window of a running app on macOS 14.2 or later. Give the
launching program Accessibility and Screen Recording access. For background and drive actions
it also needs Input Monitoring and a working Esc listener. The tool never requests
permissions or launches the target. Other operating systems return `unavailable`.

## Choose a decider

Without a Clef-2 grant, start with a vision-capable chat model on the session's
usual connection. No Cloudflare key is needed.

```sh
hrns --preset full --access full --extensions +desktop_use --voice
```

The optional top-level `desktop_decider` setting accepts `chat`, `clef-2`,
`clef` or `clef-flash`. A Clef-2 grant with a positive call limit selects
`clef-2` by default. Otherwise the default is `chat`. A failed or exhausted
route stops the step. It never switches providers mid-run.

Chat uses the session model unless you specify `desktop_decider_model`. Grant
that model separately through the usual `elastic.models` policy and connection.
For example, replace `fast-model` with an available vision model and merge these
fields into your parent config.

```json
{"desktop_decider":"chat","desktop_decider_model":"fast-model","elastic":{"models":["fast-model"]}}
```

Each chat decision sends one isolated request with the same typed questions
and any window images. Invalid or incomplete JSON stops the step before input.
The log and result mark `decider: "chat"` and `self_reported: true`. The model
estimates its own probabilities. These values have no calibration guarantee.
Thresholds and the human confirmation rules apply equally to all routes.

To use Cloudflare, store the credential with `hrns control login-cloudflare`
and grant the selected decision model in the parent configuration.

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

## Speak in the Full TUI

Start with `--voice` or type `/voice` to enable voice for this session.
Press **Ctrl+T** once to start recording, then again to finish. Wait for the
listening badge before speaking. Try “Use operate desktop to preview focusing
the document in TextEdit.” Type `/voice` again to turn off the microphone.
Voice alone grants no desktop access.

- Allow Microphone and Speech Recognition in macOS Privacy & Security.
  The system locale is used unless you set `"voice_locale": "ja-JP"` or
  `"voice_locale": "en-US"`, for example. If the device lacks permission or
  local recognition for that language, continue by typing.
- Audio stays in memory on the Mac. The overlay shows partial text. Once it
  stays stable for about 600 ms, the desktop extension can read controls and
  capture one window of a uniquely named running app. The launch pipe can
  carry that observation to the first decision for the same app and window.
  It expires after five seconds. A fresh observation must match before use.
  Partial speech never starts a model turn or injects input.
- A final utterance starts a user turn, queued if a non-desktop turn is busy.
  During desktop operation it enters the private steer spool encrypted with
  a per-worker key. Only an accepted redirection joins conversation history.
  The human must still click **Allow once** to confirm an action.
- The default `voice_mode` is `push-to-talk`. With `"voice_mode": "open"`,
  listening resumes after each utterance. **All final transcripts, including
  possible background speech, go to the selected decider** for filtering.
  A `for_agent` score of at least 0.70 is required. Outside a desktop run
  this check uses text alone. Accepted text also goes to the main model.
- Say “stop stop” or “止めて、止めて” while listening, or press Esc twice within
  a second to stop the worker and voice locally. Global Esc requires Input
  Monitoring. In drive, pressing Ctrl+T also counts as physical takeover.
- Short replies, questions, confirmation notices and guide commands such as
  `say "ここです"` use the Mac's speech synthesizer. Use headphones in open
  mode to avoid picking up spoken replies. Leaving or switching sessions
  turns listening off.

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
costs one decision with the current frame. A note addressed to the agent
with a score of at least 0.70 can stop the run or replace the goal within the
same app and mode. In drive, a score from 0.40 up to 0.70 pauses movement for
1.5 seconds. Notes cannot authorize input. Typed notes remain available to the parent
conversation. The Web worker retains its existing restriction on desktop tools.

## Data and budgets

- The selected decider receives the goal, window JPEG, control labels, proposed actions and steer notes. The
  overlay is excluded from the window capture. The main model may receive text and control labels to propose one command. Only use
  windows you are willing to share with these providers. Secure controls are
  excluded from AX actions, but visible personal information can appear in images.
- An action that changes the window normally costs two decisions. A text proposal needs an extra
  decision to check risk and one main-model request. The existing `computer_max_steps`
  and `computer_timeout_secs` limits apply (defaults 30 steps and 300 seconds).
  Use `max_steps` to lower the step limit. No call can increase the parent grant.
- Chat decisions count against normal requests and tokens. The result separates
  `chat_decider_calls` from `actor_calls`. Clef routes consume `decision_calls`
  and share the worker token threshold. Open listening can spend calls even
  on speech that is filtered out.
- Read `status`, `stop_reason`, `answer`, call counts and `usage`. Model judgments
  remain `verified: false`. Each run keeps timing and numeric evidence in
  `.hrns/desktop-use/<run>/steps.jsonl` without screenshots or typed values.
  The workspace holds up to 64 runs. Preserve or archive logs before removing them.

The extension requires a writable local parent with execution enabled. It is
unavailable in child tasks, the daemon and the Web UI. Terminals, hrns itself,
system authorization windows and known password managers are denied.
