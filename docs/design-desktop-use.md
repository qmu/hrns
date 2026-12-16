# Skydive-Style Desktop Computer Use for `hrns` (with Cloudflare Clef-2)

**Status, 2026-12-16** — Phases 0–2, V and B are implemented for the [Full macOS extension](desktop-use.md). The remaining sections describe design targets. Live tasks, cost, latency and physical takeover timing remain unmeasured.

The Full parent owns AX, the listen-only tap, CGEvent dispatch and single-window ScreenCaptureKit capture on macOS 14.2+. It compares JPEGs in memory and keeps numeric evidence. The separate AppKit helper receives drawing commands over an inherited socket pair. Its click-through surface and interactive confirmation panel both disable sharing. Capture selects only the pinned app window. No display capture is used.

Phase 2 adds one-step visual guidance, operator-enabled drive, and a three-second, one-use confirmation for interactive input. Both the retained AX handle and a digest of the complete command, role, label, rectangle and JPEG must still match. A changed observation discards the approval and spends another step replanning within the original scope. Drive uses tagged pointer motion and PID-directed input pairs. Clef-2 Call C reads notes from the shared TUI/Web spool. Only a local parent with the existing desktop grant can act. A classified note cannot grant approval.

Phase V adds a tool-free chat decider and voice in the local macOS Full TUI.
A positive Clef-2 grant keeps the Clef-2 default. Otherwise the session chat
model answers the same batches, with self-reported probabilities, strict
JSON validation and ordinary request accounting. An optional fast model
must already be granted. The original design below records earlier targets.

The voice helper runs Apple's on-device recognizer, microphone engine,
listening overlay and synthesizer on a private channel. Stable partials
can prefetch one named app locally. The worker rechecks the pinned process,
window and observation before acting. Final transcripts enter the normal
turn pipe or the encrypted steer spool. Open mode uses Call C before
accepting speech. Voice cannot approve input. Local double stop bypasses
model routing. See [voice controls and data handling](desktop-use.md#speak-in-the-full-tui).

Phase B routes final voice commands for an explicitly configured app through
the desktop tool policy. Exact labels and bounded shortcuts skip model
planning. Questions have a separate read-only path. The
[voice benchmark](../eval/desktop_bench.py) measures replay against a Swift
fixture and distinguishes unavailable trials from failures and successes.

Continuous capture and luma thresholds, streaming and vendor actors, visual grounding without AX, Linux, Web viewing and live evaluations remain deferred.

Original design by Gemini 4 Carbon (high), 2026-12-16. Sources include OpenAI "Meet Skydive" (2026-12-14), the six open-source clones (freefall, opensky, altitude, localdive, opendive, OpenSkydive), Cloudflare Clef blog and `@cf/cloudflare/clef-2` model page.

**Core thesis:** Clef-2 cannot generate coordinates or free-form text, so it cannot be the sole actor. Instead, it fills the **non-autoregressive decision & fast-picker slot** (answering 3–4 typed questions over a `1024x576` frame + Accessibility tree in one ~220 ms prefill pass at ~$0.0003/call): picking among labeled Accessibility (AX) targets on routine steps (`localdive` pattern), gating irreversible actions, detecting stale plans/completed goals, and escalating to a generative **Actor model** only when visual grounding or text composition is needed (`freefall` pattern). Everything ships as an opt-in **Full** extension (`+desktop_use`), adding **zero bytes** to `core` ([tests/request_shape.rs](../tests/request_shape.rs)) and **zero code** to Minimum/Standard/Pi builds.

## 1. Gap Analysis: Existing `computer_use` vs. Skydive-Class Desktop Agent

| Dimension | Existing `computer_use` ([src/browser/computer.rs](../src/browser/computer.rs), [lua/computer_use.lua](../lua/computer_use.lua)) | Skydive-Class Desktop Agent Target |
| :--- | :--- | :--- |
| **Target surface** | Containerized networkless Chromium via CDP pipe; HTTP origin-allowlisted by `secret_broker`. | Native OS apps/windows (macOS AppKit/AX, Linux Wayland/X11/AT-SPI2); **none** on headless Raspberry Pi. |
| **Observation & grounding** | Full PNG (`1024x768`/`1440x900`, up to 1.5 MiB) captured per turn; pixel-only targeting. | Change-gated frame ring (luma diff ignoring cursor) **+ OS Accessibility tree (`#N`) first**, visual/grounding fallback (`OpenSkydive`/`freefall`/`localdive`). |
| **Loop latency** | Stop-and-wait screenshot → full Responses turn → action batch (~3–8 s/step). | 3-tier speed: (1) `<5 ms` local/AX commands, (2) `~250–500 ms` Clef-2 AX-candidate picker, (3) streaming line/tool Actor when needed. |
| **Model coupling** | Hardcoded OpenAI Responses `{"type":"computer"}` (`store:true`, API key via `login-openai`; ChatGPT OAuth 400'd on 2026-11-24). | Provider-agnostic Actor (any `hrns-control` chat/CLI model via streaming DSL, OpenAI/Anthropic/Gemini computer tools) + pluggable `DecisionProvider`. |
| **Human control & UX** | Batch black-box tool; halts whole run on `pending_safety_checks`; no takeover, overlay, or kill hotkey. | Modes (`dry-run`, `guide`, `background`, `drive`), hardware input tap (`Esc-Esc` <1 s kill, physical mouse/key wins), click-through overlay, mid-run `steer`. |
| **Decision route in `hrns`** | `h.clef` / `Provider::decide` ([lua/decide.lua](../lua/decide.lua), [src/provider.rs](../src/provider.rs#L245-L310)) **already exists**, with separate `decision_calls` and shared token accounting. | Phase 0 added socket and stdio broker support, a separate image envelope and controller-owned Cloudflare credentials. |

## 2. Architecture for `hrns`

```mermaid
flowchart LR
    U["User: TUI / steer spool / Esc-Esc / Mouse"] -->|"takeover or Esc-Esc"| H["hrns-desktop helper (OS Backend + Overlay)"]
    W["Full Worker (+desktop_use)\nsrc/desktop/loop.rs"] <-->|"0600 Unix socket\nframes + AX + bounded actions"| H
    W <-->|"hrns_control: decide / desktop_actor"| B["hrns-control Broker\ncredentials + budgets"]
    B -->|"state + 1..2 JPEGs + questions"| C["DecisionProvider\n(Clef-2 / Clef-v1 / Jev / Fallback)"]
    B -->|"escalate on ask_actor or p < thresh"| A["Actor Route\n(DSL / OpenAI / Anthropic / Gemini)"]
    A -.->|"optional point('label')"| G["Local Grounding\n(Dexter-1 / Deixis loopback)"]
```

### Placement Across Tiers & Processes
- **Tiers & Request Budget:** All Rust modules live under `#[cfg(feature = "full")]` (`src/desktop/`, `src/control/decide.rs`) and Lua wrapper `lua/desktop_use.lua` (`operate_desktop` tool, hidden when `state.depth > 0` or `host.task_mode`, matching [lua/computer_use.lua](../lua/computer_use.lua)). Unselected, it adds 0 tools and 0 prompt bytes; Minimum (`2.5 MiB`) and Standard (`3.4–4.0 MiB` headless) compile none of it.
- **Why an out-of-process `hrns-desktop` helper:** On macOS, `NSWindow` overlays require the main thread (`NSApplication` runloop)—which Full's TUI (`crossterm`, [src/terminal.rs](../src/terminal.rs)) already occupies—and TCC binds Screen Recording, Accessibility, and Input Monitoring to one signed binary. The Full worker spawns `hrns-desktop` (or connects to a parent-owned `0600` Unix socket outside the workspace) with `HRNS_PARENT_PID` watchdog; on exit/crash, `hrns-desktop`'s `Drop` guard synthesizes `keyUp`/`mouseReleased` for all held inputs. Zero Python or Node/Electron anywhere.

### OS Executor Backends (`DesktopBackend` trait)
- **macOS (`macos`):** `ScreenCaptureKit` (`SCStream`, macOS 14+) for per-app window or display capture; `AXUIElement` for bounded control trees (`#1..#96`: `{id, role, title, enabled, focused, rect}`) and **`background` mode** (`kAXPressAction`, `kAXFocusedAttribute`, `kAXValueAttribute`, `CGEventPostToPid`—pointer never moves, user keeps working in other apps, `freefall` style); `CGEvent` HID tap for opt-in **`drive` mode** with interpolated cursor glide; listen-only `CGEventTap` tagging injected events via `CGEventSourceUserData` nonce to separate agent input from physical user input.
- **Linux (`linux`):** (1) *Wayland*: combined XDG `ScreenCast` (PipeWire) + `RemoteDesktop` (`NotifyPointer*`/`NotifyKeyboardKeysym`) D-Bus portals with `0600` restore token saved only when pointer+keyboard are granted (`opendive` pattern). (2) *X11*: `XShm` capture + `XTest` injection + `XInput2` physical input monitor. (3) *Accessibility*: pure-Rust D-Bus `AT-SPI2` reader (replacing `opendive`'s Python script).
- **Headless / Raspberry Pi Zero 2 W (`none`):** Omitted at compile time in Minimum/Standard; in a Full ARM64 build without `$DISPLAY`/`$WAYLAND_DISPLAY` (or over SSH), backend probe returns `{status: "unavailable", reason: "no_display_session"}` immediately with 0 background threads.

### Screen Capture: Change-Gated Ring Buffer (Not Blind Video)
- `hrns-desktop` samples at 2–4 fps in memory (no disk I/O unless frame evidence is enabled) and computes a `64x36` grayscale L1 diff against the last observed frame, masking a `32x32` cursor box. A frame triggers `changed = true` when `mean_diff >= 3/255` or any `8x8` tile shifts `>= 18/255`.
- **Token-aligned sizing:** Decision frames downscale to **`1024x576` JPEG (q=75, ~50–85 KiB)**. Because Clef-2 tokenizes images in `32x32` patches (`<=1024` tokens/image), `1024x576` is an exact `32 x 18 = 576 tokens`—zero padding waste. Unchanged frames are never re-sent (`altitude` rule). Post-action waits poll frame/AX settle up to `600 ms` (2 quiet `100 ms` ticks after first diff) instead of fixed sleeps.

### Actor Model Routes (Behind `hrns-control`)
1. **Clef-2 AX Fast-Lane (0 actor calls):** When AX exposes actionable controls and no free-form text authoring is needed, Rust builds `K <= 16` labeled AX action candidates; Clef-2 selects one directly (`localdive` pattern).
2. **Provider-Agnostic Streaming DSL (default fallback actor):** Any `hrns-control` connection (ChatGPT OAuth, Claude API/`claude` CLI, Gemini, local Ollama) streams 1 command per line (`press #14`, `type #9 "Q4"`, `click 410 290`, `scroll 500 400 0 -360`, `point "Apply"`, `circle #14 "Here"`, `done "..."`). Lines validate and pass the safety gate as they stream. Optional loopback pointer model (`Dexter-1 0.8B` / `Deixis`) resolves `point "..."` when AX is empty.
3. **Native Vendor Computer Tools:** OpenAI Responses `{"type":"computer"}` (defaulting to `store: false` rolling 2-frame window for desktop privacy), Anthropic Messages computer tool ([src/control/anthropic.rs](../src/control/anthropic.rs)), and Gemini computer-use ([src/control/gemini.rs](../src/control/gemini.rs)), all normalized to `DesktopAction`.

### Decision-Model Slot (`DecisionProvider` Trait & Broker Route)
Phase 0 extended `hrns-control` ([src/control/server.rs](../src/control/server.rs)) with `{"hrns_control": "decide"}` + `hrns control login-cloudflare`, lifting `Provider::decide`'s `broker_socket.is_none()` block and separating the `64 KiB` JSON `state`/`questions` cap from an image envelope (`<= 4` JPEGs, `<= 512 KiB` total, magic-byte checked as in [src/prompt_images.rs](../src/prompt_images.rs)).
```rust
pub trait DecisionProvider {
    fn decide(&mut self, req: &DecisionRequest) -> Result<DecisionResponse>; // answers + usage + latency_ms
}
```
Backends: (1) **`Clef2WorkersAi`** (`.../ai/run/%40cf/cloudflare/clef-2`, using `%40` per [src/http_provider.rs](../src/http_provider.rs#L302-L325) and `x-session-affinity`), (2) **`ClefLocal`** (Apache-2.0 Clef v1 27B / flash 9B on `http://127.0.0.1:PORT`, AX+text state), (3) **`Jev`** (Jev/System One wire-compatible API), (4) **`StructuredChatFallback`** (any granted fast model; uses first-token `logprobs` if returned, else reports `confidence: null` truthfully), (5) **`OfflineHeuristic`** (pixel L1 diff + regex/AX-role risk floor when offline).

### Safety Gate, `Esc-Esc` / User-Input-Wins, Overlay & Voice
- **Two-Layer Safety Gate:** *Layer 1 (Rust hard floor)* blocks secure fields, `{{` secret placeholders, broker-known credentials, self/terminal/TCC windows, out-of-app clicks in `app` scope, and acting verbs in `guide`/`dry-run`. *Layer 2 (Semantic + Lua policy)* combines regex/AX-role heuristics with Clef-2 `risk_level`: consequential actions (send, delete, pay, credentials) pause in interactive TUI/overlay with a 3 s minimum cooldown + `Allow once`/`Deny` pill bound to `sha256(action || target_rect || frame_digest)`. In headless `-p`/RPC, `hrns` never blocks for a human (Invariant 3): risky actions return `{status: "blocked", reason_code: "confirmation_required"}` immediately.
- **User-Input-Wins & `Esc-Esc`:** Pressing `Esc` twice within `1,000 ms` aborts any active run, releases held keys/buttons, and returns `cancelled`. Live injection (`background`/`drive`) **refuses to start** if the `Esc-Esc` tap cannot attach. In `drive` mode, any untagged physical key/click or mouse motion exceeding drift tolerance (`12 px` normal, `80 px` assistive/gamepad) immediately aborts dispatch and returns `interrupted_by_user`. Mid-run TUI/Web text notes arrive via the existing [src/steer.rs](../src/steer.rs) spool between steps.
- **Overlay (Phase 2) & Voice (Phase 4):** Click-through window (`sharingType = .none` so overlay ink never enters captured frames) displays active mode/provider (`Screen -> Cloudflare + Anthropic`), target ring, countdown pill, and `guide` annotations (`circle`, `arrow`, `label`). Optional push-to-talk voice uses an external loopback `whisper.cpp` server (`http://127.0.0.1:8178`, literal loopback enforced, no redirects/proxies) feeding `steer`—zero audio runtime bundled in `hrns`.

## 3. Exactly How Clef-2 Is Used

Clef-2 scores **1..64 typed questions in a single non-autoregressive prefill pass** ($0.24/M input tokens, $0 output, zero data retention). Batching 4 questions adds negligible latency over 1 question, so each desktop step uses at most **two batched calls**:

### Call A: Pre-Action Fast Picker & Risk Gate (`1` image = `current_frame` `1024x576`, `576` img tokens)
```json
{
  "state": {
    "goal": "Export Q4 sheet as CSV", "mode": "background", "step": 2, "target_app": "com.apple.iWork.Numbers",
    "recent": [{"step": 1, "act": "press #3 (File)"}],
    "ax": [{"id": "#11", "role": "AXMenuItem", "label": "Export To", "rect": [42,118,160,22]}]
  },
  "images": ["<base64 1024x576 JPEG>"],
  "questions": {
    "goal_done":  { "type": "noul", "instructions": "Is the user's goal already visibly complete on screen?" },
    "plan_stale": { "type": "noul", "instructions": "Did an unexpected modal, error, or focus loss invalidate the context?" },
    "pick_action": {
      "type": "choice",
      "instructions": "Which candidate best advances the goal right now?",
      "criteria": {
        "c1": "press #11 (AXMenuItem 'Export To')",
        "c2": "press #12 (AXMenuItem 'Save')",
        "ask_actor": "none of c1..cN suffices; need visual coordinates, free-form typing, or multi-step planning"
      }
    },
    "risk_level": {
      "type": "score",
      "instructions": "How irreversible or externally visible is the selected action?",
      "criteria": [
        "reversible: navigation, focus, scroll, opening menus, read-only inspection",
        "local_edit: editing unsent draft text or local workspace/app view state",
        "consequential: sending message/email, deleting data, payment/checkout, credentials, permissions"
      ]
    }
  }
}
```
*(When the Actor produced a line command instead, `pick_action` is omitted and `state.proposed_action` carries that command for `plan_stale` + `risk_level` scoring in parallel with streaming.)*

### Call B: Post-Action Verification (`2` images = `[before_frame, after_frame]`, `1,152` img tokens)
Run after settle when pixel diff or AX diff is non-zero (skipped if 0 pixels/AX changed after 600 ms, which directly flags a miss):
- `effect_landed` (`noul`): *"Did the executed action cause its intended UI change from image 1 to image 2?"*
- `goal_done` (`noul`): *"Is the user's overall goal now visibly satisfied in image 2?"*
- `recovery` (`choice`, criteria: `{continue, reground_visual, replan_actor, blocked_external}`).

### Call C: Barge-In / Steer Routing (only when voice/steer arrives mid-run; `1` image)
- `for_agent` (`noul`): *"Is this transcript addressed to the desktop agent rather than background speech?"*
- `intent` (`choice`, criteria: `{stop_now, redirect_goal, approve_pending, ignore}`).

### Confidence Thresholds & Below-Threshold Fallbacks
| Question | Threshold to Act / Accept | Below-Threshold / Error Behavior |
| :--- | :--- | :--- |
| `pick_action` | `p(choice) >= 0.75` **and** `confidence >= 0.60` (`choice != "ask_actor"`) | Escalate to **Actor model** for this step (never guess low-confidence clicks). |
| `risk_level` | Safe only if `score < 1.15`, `p(consequential) < 0.25`, `confidence >= 0.50`, **and** Rust floor passes | **Fail-closed to `consequential`**: trigger confirmation pill/`host.ask`, or return `blocked` in `-p`. |
| `goal_done` | `noul >= 0.85` (after `>=1` landed action, or step 1 for read-only questions) | Keep working; if Actor says `done` while Clef-2 `noul < 0.50`, run 1 re-check turn (`clef_finish_gate` style). |
| `plan_stale` | `noul >= 0.65` | Drop queued actor lines, re-capture AX + frame, and replan. |
| `effect_landed` | `noul >= 0.60` | If `< 0.60` (or `recovery == "reground_visual"`), retry target once via visual/actor coordinates; stop after 3 misses. |
| `for_agent` | `noul >= 0.70` | Ignore utterance (`0.40..0.70` in `drive` mode pauses cursor 1.5 s without dropping goal). |

### Per-Step Latency, Cost & Truthful Logging
- **Latency budget (AX + Clef-2 fast lane):** warm frame + AX read `10–25 ms` + `1024x576` JPEG encode & keep-alive POST `30–55 ms` + Clef-2 prefill `~210–280 ms` + AX/CGEvent dispatch & adaptive settle `30–220 ms` = **`~280–580 ms` per step** (vs `3,000–6,000 ms` per generative VLM turn).
- **Cost budget:** Call A uses `~650` JSON tokens + `576` image tokens = `~1,226` tokens (**`$0.00029`**). Call B uses `~500` JSON + `1,152` image tokens = `~1,652` tokens (**`$0.00040`**). A 15-step task (15 Call A + 12 Call B) spends `~38k` Clef-2 tokens = **`$0.009` (< 1 cent)**, while cutting generative Actor calls by 50–75%.
- **Truthful logging & accounting:** Uses `Provider::decide` (`tokens_scope = "decision_call"`): increments `decision_calls` (never main-model `requests`) and charges `decision_tokens` against worker/broker `max_total_tokens`; missing/partial usage sets `estimated_usage = true` and sticky `estimated_total_tokens = true`. `.hrns/desktop-use/<run>/steps.jsonl` records 6 monotonic clocks (`observe_ms`, `decide_ms`, `actor_ms`, `gate_ms`, `dispatch_ms`, `settle_ms`), raw `probabilities`, `confidence`, `screen_l1_diff`, and `ax_reverified`. Tool results **always** set `"verified": false` and report exact stop codes (`answered`, `step_limit`, `timeout`, `cancelled`, `interrupted_by_user`, `blocked`). Transport errors never synthesize probabilities.

## 4. Authority & Security Boundaries

1. **Strict Downward Authority (Invariants 4 & 7):** Unavailable in Minimum, Standard, `--access hermetic`, `--access workspace`, `--read-only`, `--no-exec`, and every child/service (`--task`, `delegate`, `fan`, `daemon`, `depth > 0`). Requires Full + `--access full` + `--extensions +desktop_use`. Default `desktop_mode` is `"dry-run"`; `"drive"` requires `desktop_allow_drive = true` in operator config. Environment variables cannot widen mode or scope.
2. **App-Scoped ("Private") Default & TOCTOU Guard:** `operate_desktop` requires `target_app` unless config grants `desktop_scope = "display"`. In `"app"` scope, `ScreenCaptureKit`/X11 captures only that PID's windows (masking all others), AX reads only that PID, and before every click/press Rust re-queries the window/element rect at the target point—aborting if a popup or focus switch moved/covered it.
3. **Hard Rust Target Denylist:** Unconditionally refuses observing or injecting input into: `hrns`'s own TUI terminal, `hrns --web` tab, and the confirmation overlay; OS security/auth dialogs (`SecurityAgent`, System Settings Privacy/TCC, polkit, Keychain, 1Password/password managers); and terminal emulators (`Terminal`, `iTerm2`, `Ghostty`, `Alacritty`, `kitty`, `gnome-terminal`) unless explicitly allowlisted in operator config—preventing prompt-injected screen content from escaping into a shell.
4. **Secret & Evidence Isolation:** `AXSecureTextField` / `ATSPI_ROLE_PASSWORD_TEXT` values are stripped in `hrns-desktop` before IPC; typing `{{` or `secret_broker`-known values is rejected. All API keys (`cloudflare.json`, `openai.json`, `anthropic.json`, `gemini.json`) remain in `hrns-control`. Screenshots never enter the main coding conversation; `.hrns/desktop-use/` is `0700` private state (unreadable by workspace file tools), with `desktop_save_frames = false` option for zero-disk-image operation.
5. **Untrusted Screen Containment:** The desktop loop runs inside Rust (like [src/browser/computer.rs](../src/browser/computer.rs)) with no access to workspace `write`/`edit`/`exec`/MCP tools; screen text cannot authorize new tasks or widen scope.

## 5. Phased Plan, Evaluations & Out of Scope

- **Phase 0 — Brokered decisions.** Shipped `login-cloudflare`, brokered `Provider::decide` and up to four images within 512 KiB. Alternate decision backends and the registered live probe remain open.
- **Phase 1 — App-scoped macOS.** Shipped the opt-in in-process [desktop module](../src/desktop/mod.rs) described above. [Rust tests](../src/desktop/tests.rs) use a fake backend and offline Provider fixtures. The [macOS test](../eval/test_native_desktop.py) checks the CLI and previews a Swift fixture with a button, draft and secure field when permissions permit. Live actions, window swaps, physical cancellation and the ten-task model evaluation remain unmeasured.
- **Phase 2 — Overlay, confirmation, drive and steer.** Implemented in the Full parent and [AppKit helper](../src/desktop/overlay.m). [Native safety tests](../eval/test_native_desktop_safety.py) check capture exclusion, modal invalidation and synthetic takeover below 50 ms when permissions permit. The 15-task live comparison remains open.
- **Phase V — On-device voice and chat decisions.** Implemented in [voice](../src/desktop/voice.rs), the [native bridge](../src/desktop/voice.m) and [decider](../src/desktop/decider.rs). [WAV replay](../eval/test_native_voice.py) requires local recognition and permission. Latency, real microphone recognition and live model performance remain unmeasured.
- **Phase 3 — Linux (Wayland Portals, X11, Rust AT-SPI2), Web View & Pi Verification:** Add Linux backends (0 Python), read-only Web UI step viewer (extending [src/computer_evidence.rs](../src/computer_evidence.rs)), and SSH check on `rpi-zero2-01`. *Check:* Xvfb/portal CI tests + Linux OSWorld subset logged once; `rpi-zero2-01` confirms Minimum/Standard RSS unchanged (`2.5–4.0 MiB`) and clean headless refusal.
- **Phase 4 (original alternative, superseded by Phase V) — Loopback Whisper Push-to-Talk & Live WebSocket:** `127.0.0.1` `whisper-server` client into `steer` + Call C; optional Gemini Live / OpenAI Realtime routed through the same Clef-2 + Rust gate. *Check:* WAV replay end-of-speech-to-action latency + barge-in stop test.
- **Explicitly Out of Scope:** Any change to `core` request bytes or Minimum/Standard builds; Python/Node/Electron/bundled STT weights in product runtime; Windows backend; automating `sudo`/TCC/password-manager UIs or CAPTCHAs; silent background app launches in `drive` mode; human confirmation waits in headless `-p`/daemon/children.

## 6. Original design questions (Phase 1 choices recorded above)

1. **macOS helper build:** Should `hrns-desktop` on macOS include a tiny Swift/AppKit target (built with Command Line Tools + local self-signed identity so macOS TCC permissions persist across rebuilds, `freefall` style), or stay 100% `rustc` C-FFI in Phase 1 and add Swift only for Phase 2's visual overlay?
2. **Cloudflare screen-data boundary:** Clef-2 on Workers AI is zero-retention and <$0.01/task, but receives `1024x576` JPEGs. Is `login-cloudflare` acceptable for `scope = "app"` by default, while `scope = "display"` requires per-session opt-in or a loopback `ClefLocal` decider?
3. **Consequential-action policy in `-p` / `corpd`:** Coding tools in `hrns` default to auto-approve (`product-requirements.md`), whereas desktop sends/deletes/payments are irreversible outside the workspace. Should `+desktop_use` ship the consequential-action gate **on by default** (prompting in TUI/overlay, returning `blocked: confirmation_required` in `-p`) unless explicitly overridden?
4. **Default Phase 1 Actor route:** Since ChatGPT OAuth 400'd on OpenAI's `computer` tool (2026-11-24), should the default Actor route be the **provider-agnostic streaming command DSL** over whatever `hrns-control` connection is active (working with ChatGPT/Claude subscriptions at $0 extra API cost), keeping OpenAI `computer` (`login-openai`) as an opt-in route?
5. **Frame retention on disk:** Should `.hrns/desktop-use/<run>/` default to **JSONL clocks/actions/probabilities only** (`desktop_save_frames = false`, like Skydive/Altitude) to avoid persisting personal app pixels on disk, or retain the 8 MiB private frame ring for `--web` inspection?
