# Computer use: an OpenAI model operates hrns's own browser

Status: implemented (opt-in Full extension `computer_use`). Live subscription support has not been measured.

Implementation decisions for this change:

- Only the existing Sign in with ChatGPT Responses route is authorized. The proposed live probe and API-key fallback are deferred by owner instruction. A Claude-led automatic broker can use a single unambiguous registered ChatGPT connection. Multiple eligible accounts require using the intended ChatGPT connection as the main connection.
- Requests ask for one ordered computer call per observation. Multiple calls in a response stop the run because their separate screenshot results would be ambiguous. The initial request includes the first screenshot alongside the goal.
- Concrete limits and retention are listed in [Computer use](native-browser.md#computer-use). A full evidence directory stops new invocations and preserves prior runs. The shared broker request and token budgets apply in addition to the persistent computer counter.
- Like the designer extension, the worker needs a native control broker socket. A directly configured main-model endpoint alone cannot supply this route.
- No TUI review flow, stateless continuation, Codex backend, or Anthropic computer-use transport is included.

## Goal

A model looks at screenshots of a page and returns clicks, typing and scrolling;
hrns performs them in the Chromium it already runs on the user's machine. The
browser is self-hosted: nothing but the screenshots and the goal leaves the machine,
and only for the model request.

This complements `browser_run` ([native-browser.md](native-browser.md)), which
needs CSS selectors written in advance. Computer use handles pages whose
structure is unknown or changes.

## Facts this design relies on (checked 2026-11-24, re-check before release)

- OpenAI's Responses API has a `computer` tool (`{"type":"computer"}`). The model
  returns a `computer_call` item with a `call_id` and an ordered `actions` array:
  `click`, `double_click`, `drag`, `move`, `scroll`, `keypress`, `type`, `wait`,
  `screenshot`. The caller executes them and answers with a
  `computer_call_output` item holding `{"type":"computer_screenshot",
  "image_url":"data:image/png;base64,...","detail":"original"}`, continuing with
  `previous_response_id`. The guide's examples use `gpt-6.2-sol`; it does not list
  supported models. The old `computer-use-preview` model is shut down.
- Billing is ordinary input and output tokens; screenshots are image input. The
  pricing page lists no separate fee. `gpt-6.2-sol`: $2 input, $0.10 cached input,
  $10 output per million tokens. Tokens per screenshot are not documented; the first
  runs measure them.
- hrns's current ChatGPT connection is hrns's own "Sign in with ChatGPT" client
  (scopes `chatgpt.tokens.use.direct`, `resource.invoke`). Its requests go to
  `https://api.openai.com/v1/responses`, the same public endpoint, and are billed
  to the ChatGPT plan. Whether that route allows the `computer` tool is unknown:
  the provider can answer `subscription_sharing_unsupported_capability`. The
  Codex-client route (`HRNS_LOGIN_ROUTE=codex`) uses a different backend and is
  out of scope.
- hrns-control has no store for an OpenAI API key today (only ChatGPT sign-in,
  Anthropic and Gemini keys).
- hrns already drives Chromium from Rust over the DevTools pipe, in a disposable
  Docker container without network. Every HTTP request is intercepted and sent
  by the parent's HTTPS broker, which enforces the origin allowlist of the named
  action, holds cookies and expands secret placeholders. This machine has Docker
  28.1 and tool images; no browser image is configured for the user's own TUI yet.

## Shape

Everything is opt-in and outside the core request (tests/request_shape.rs stays unchanged).

1. **Extension `computer_use`** (`lua/computer_use.lua`, Full only, enabled by
   `--extensions +computer_use`). Requires the same setup as `browser_run`: a
   secret-broker policy with a named action and a configured browser image.
2. **Tool `operate_browser`** `{action, goal, start_url, login_steps?, max_steps?}`.
   - `action` names the broker action whose origins bound the whole run.
   - `login_steps` are ordinary `browser_run` steps (selectors, `{{secret}}`
     placeholders) that run first, so the model never handles credentials.
   - The tool returns `{status, answer, steps, final_url, usage,
     estimated_cost_usd, log_path, last_screenshot_path, blocked_requests,
     blocked_origins, failed_requests}`. Screenshots never enter
     the main conversation.
3. **The loop** lives in Rust beside the browser (`src/browser/computer.rs`):
   1. Start the container browser as today, with a fixed viewport (default
      1024x768, optional 1440x900). Run `login_steps`, then navigate to `start_url`.
   2. Capture a PNG with `Page.captureScreenshot`.
   3. Send one request through the control broker
      (`{"hrns_control":"computer", ...}`). The broker builds the Responses
      request (model, `tools:[{"type":"computer"}]`, fixed instructions, the goal
      or the `computer_call_output`, `previous_response_id`), adds the
      credential, charges the run's budget and returns only: response id,
      `computer_call` items, final message text, usage, and whether a safety
      check is pending.
   4. Validate every action, then perform it with `Input.dispatchMouseEvent`,
      `Input.insertText` and `Input.dispatchKeyEvent`. Network effects keep
      passing through Fetch interception and the broker. During the visual
      loop, Chromium receives `BlockedByClient` for denied origins, including
      document navigations, and `Failed` for eligible GET/HEAD subresource
      failures. Start-page subresources use the same handling. The start
      document and login steps stay strict. The model request stays unchanged.
   5. Repeat from 2 until the model answers without a `computer_call`, or a limit
      is reached.
4. **Evidence**: each step's actions and result go to
   `.hrns/computer-use/<run>/steps.jsonl`. The runner keeps `last.png` and
   saves the observation for each computer request as `step-<n>.png` until
   the next image would exceed the separate 8 MiB per-run step-image budget.
   Later rows indicate that the image was not saved. The embedded Full Web UI
   can list and open these runs, navigate steps, and load their PNGs through
   authenticated, read-only routes using confined workspace handles. Old
   logs and `last.png` remain readable. The answer is reported as unverified.

The designer route of `orchestrate` is the pattern: a second model called by the
broker for one bounded job, whose output returns to the main model as data. Any
main model (Fable, GPT, a local one) can therefore delegate browsing.

## Bounds

- Steps: `computer_max_steps` default 30, maximum 60. Wall clock:
  `computer_timeout_secs` (300 seconds, range 30–1800) covers setup, login,
  navigation, inference and actions. A timeout reports completed steps and the
  configured limit, and triggers owned container cleanup. The broker uses a
  separate per-turn HTTP limit for computer requests. `browser_run` keeps its
  original command deadline.
- Per call: at most 16 actions; coordinates inside the viewport; typed text at
  most 4 KiB; keys from a fixed list; scroll deltas bounded; `wait` at most 5 s.
- Broker budget: `computer_max_requests` per run (default 120), kept across
  restarts like the designer budget; tokens count toward the run's total.
- The run stops at 2,000 combined blocked and failed requests. Results
  retain up to 32 distinct denied origins of at most 255 bytes each without
  URL paths or queries. Step logs include both request counts for each step.
- One browser run at a time; not available to children (`depth > 0`), headless
  task mode or any access below Full.

## Security

- **Page content is untrusted.** A page can tell the model to do something else.
  The model has no tool but the browser, and the browser can reach only the
  action's allowed origins, so a hijacked run cannot send data elsewhere.
- **Secrets**: the model never receives them. Typed text containing `{{` is
  refused, so a page cannot make the model submit a secret placeholder into
  another field. Logins use `login_steps` or broker-held cookies.
- **Screenshots go to OpenAI.** They can show whatever the allowed pages show.
  The tool description and README say so. `previous_response_id` needs
  server-side storage of the response; a stateless mode (`store:false`, resending
  a rolling window) is a later option.
- **Provider safety checks**: when the response carries a pending safety check,
  the run stops with `status:"needs_review"` and reports the check. hrns does not
  acknowledge it automatically. An approval prompt in the TUI is a later step.
- **No new capabilities in the page**: downloads, uploads and new windows stay
  off (JavaScript dialogs are dismissed; extra targets are closed). Downloads
  remain the explicit `download` step of `browser_run`.
- **Credentials** stay in hrns-control; the worker gets neither the token nor an
  API key.

## Credential route

1. First, the existing ChatGPT connection (subscription). The first implementation
   step is one registered probe request with the `computer` tool. If the provider
   refuses the capability, hrns reports that refusal as it is.
2. If refused: add `hrns control login-openai` to store an OpenAI API key (same
   store and permissions as the other keys) and use it only for this tool, as
   pay-as-you-go.

Result (2026-11-24): the subscription route answered the first request with HTTP
400 twice, with a JSON body that is not the standard error shape; the reason is
not identified (docs/replan-ledger.md). `hrns control login-openai` was added and
is used for computer requests whenever a key is stored.

## Cost (estimate, to be replaced by measurement)

Assuming about 1,500 tokens per step (one screenshot plus actions) and cached
pricing for the earlier part of the conversation, a 30-step run on `gpt-6.2-sol`
is roughly 700k input tokens, of which about 650k cached, and 5k output: about
$0.20. The tool result reports measured usage, and a cost estimate only for
models whose prices hrns knows.

## Config

New `Config` keys, emitted by `to_json` only when not the default:
`computer_model` (default `gpt-6.2-sol`), `computer_max_steps` (30),
`computer_max_requests` (120), `computer_timeout_secs` (300), `computer_viewport` (`1024x768`).

## Tests

- Unit: action validation and its bounds; translation to DevTools input events;
  request building and response parsing, including a pending safety check and a
  refused capability; budget persistence; `{{` refusal.
- With a fake Responses endpoint (loopback, `evaluation-compat`, as for Gemini)
  and a scripted browser pipe: goal → screenshot → actions → final answer, and
  each stop reason (step limit, timeout, cancel, origin denied, needs_review).
- With the real browser image when present (`eval/test_native_*.py`): a local
  page served through the broker fixture is operated by a scripted model.
- `tests/request_shape.rs` unchanged.
- Real-model runs are registered in `docs/replan-ledger.md` first, one run each.

## Alternatives not taken

- **Give the main model the `computer` tool directly.** It would grow the core
  request, put every screenshot into the main context and tie the main model to
  OpenAI.
- **Playwright or another driver process.** hrns already controls Chromium from
  Rust; a Node or Python runtime adds weight and a second trust boundary.
- **Hosted browser providers.** Not self-hosted.
- **Anthropic's computer-use tool.** Possible later behind the same tool: only
  the broker's request builder and action parser differ.

## Decisions (user, 2026-11-24)

1. Try the subscription route first; add the API-key route only if the provider
   refuses the capability.
2. For v1, screenshots of the allowed pages go to OpenAI and the conversation is
   stored server-side for `previous_response_id`.
3. Open: the site and action for the first real run. It needs a secret-broker
   policy and a browser image configured for the user's TUI.
