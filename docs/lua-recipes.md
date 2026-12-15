# hrns Full: Lua API and recipe book

hrns keeps the Rust core small and puts agent policy in Lua. The **Full** preset
(`--features full`, `--preset full`) adds two Lua modules on top of Standard:
**runtime-elastic resources** (`h.resources`) and **decision-model calls**
(`h.decide`). Recipes in `recipes/` are plugins built only from public APIs;
load them with `--plugin`. Each recipe below is also the description of the Full
feature it demonstrates.

Japanese version: [lua-recipes.ja.md](lua-recipes.ja.md).

## Why this is different

Most harnesses fix model, reasoning effort and output size when they start. In
hrns the parent grants **ceilings**, and the agent's own Lua moves inside them
from one request to the next: think hard only after a failure, explore cheaply,
grow the output limit only when a reply is cut, ask a small decision model before
a costly step. Rust re-checks every request against the ceilings, so a plugin can
be creative without gaining authority.

## Granting ceilings (parent side)

```json
{
  "model": "@cf/deepseek-ai/deepseek-v4.1-flash-1017",
  "max_output_tokens": 2048,
  "model_options": { "reasoning_effort": "low" },
  "elastic": {
    "max_output_tokens": 8192,
    "efforts": ["none", "high"],
    "models": ["@cf/qwen/qwen3-4b-decider"]
  }
}
```

- `max_output_tokens`: highest per-request output limit Lua may choose.
- `efforts`: reasoning efforts Lua may choose besides the default.
- `models`: extra models Lua may call (decision models); the main model is always allowed.
- Brokered transports (the OAuth controller, a parent supervisor) pin model and
  effort to the controller policy, so nothing is elastic there; `h.resources.ceilings()`
  reports this as `brokered = true`.
- All calls share the worker's request and token budget.

## API reference

### Core (every preset)

| API | Purpose |
| --- | --- |
| `h.tool{name, description, parameters, run}` | register a tool the model can call |
| `h.on(event, fn)` | observe events: `assistant`, `tool_start`, `tool_end`, `compaction`, `resources`, ... |
| `h.hooks.before_request(request, state)` | shape each request (messages, tools, `options`) |
| `h.hooks.after_response(state, response)` | react to each accepted reply |
| `h.hooks.on_length(state, response)` | a reply was cut by the output limit; return true to retry |
| `h.hooks.before_tool`, `h.hooks.before_finish(state, text)` | gate a tool call; return text to defer completion |
| `h.model(state, request)` | one model call with compaction and retry rules |
| `h.emit(state, event)` | write an event to the session record and to `h.on` observers |
| `h.fit`, `h.preview`, `h.truncate`, `h.utf8_prefix` | bounded text helpers |
| `host.budget_status()` | requests remaining, token stop threshold remaining, and optional `last_measured_input_tokens` from the preceding accounted response. With a connected native broker, the displayed remaining requests/tokens are the smaller of worker and broker remainders, and separate `broker_*` fields show the broker reading. A failed/unavailable broker query leaves the worker reading intact. The token threshold can be exceeded by one completed request; it is not a hard spending cap. |

Standard adds compaction (`h.compact`), subagents (`h.delegate`), workflow plans,
memory and live modules.

Full's read-only `subagent` tool shares the parent's model budget. One research
task defaults to at most one fifth of the configured total (capped at 40,000
accounted tokens); the caller may set `max_tokens` up to the parent's configured
total. On reaching its limit, the child returns an explicitly incomplete finding
so the parent can continue the main task. A single provider request may cross
the threshold before usage is known, as with the parent token budget.

In an interactive Full session, an ordinary text reply records `answered` and
the TUI shows `応答完了`. The agent must use an explicit plan finish to record
`completed`; explicit partial, blocked and failed outcomes retain those
statuses. This distinguishes a delivered answer from verified task completion.

### Full source inspection

The Full-only `find_paths` tool locates file paths by a literal fragment
(ASCII case-insensitive), without assuming where a project keeps tests:
`{"query":"test_native_terminal"}` or `{"query":"test_","path":"eval"}`.
It returns up to 64 paths plus separate `truncated` and `listing_truncated`
flags. Narrow the path or query when either flag is set. It reads no contents
and uses the same confined workspace listing as `list`.

The built-in `search_many` tool runs one to four independent literal searches
in one model turn: `{"queries":[{"query":"fn read_lines","path":"src"},{"query":"read_many","path":"lua"}]}`.
Each successful query reports its own matches, skipped count, `truncated` and
`listing_truncated` flags. When `listing_truncated` is true, narrow the path
because some files were not visited; `truncated` alone may mean a match or
output limit. Later queries still return.
Short query results leave output room for a clipped query in either order.
It is Full-only and requires at least 4096 configured tool-output bytes. A
Workflow tool allowlist must name `search_many` explicitly when it needs it.

Full's `source_receipt` returns the complete confined file's byte count and
SHA-256. Pass its `sha256` as `expected_sha256` to a Full `edit`, `write` or
`edit_many` change when the observed file version matters. A mismatch rejects
the edit without changing that file. The host checks the complete file again
before writing; this is not a snapshot or a compare-and-swap against unrelated
processes that ignore the workspace lock. Minimum and Standard do not expose
`source_receipt` or the guarded single-file `edit` field.

Full's `lua_syntax` checks a workspace Lua file with the bundled parser without
running it or requiring a separate Lua installation. It returns the exact
checked byte count and SHA-256. A syntax error is a failed tool result. After
direct Lua edits, a valid receipt for every changed Lua path can satisfy Full's
source-check outcome gate. A mixed or uncertain edit needs a direct build or
test check; syntax checks alone cannot clear it. Syntax does not establish
runtime behavior. Run relevant behavior checks before reporting those results
as verified.

### Full source patches

Full's `edit` can select a repeated literal by the exact starting line reported
by `read_many`: `{"path":"src/main.rs","old":"shared()","new":"checked()","at_line":42}`.
With Full execution authority, `write`, `edit`, `edit_many` and `apply_patch`
accept `check_argv` and optional `check_timeout_secs` for a known direct build
or test command. They write first, run the check only after all requested
writes succeed, and return the command result in the same tool response. A
partial multi-file edit does not run the check. A nonzero or unavailable check leaves completion
unverified; inspect that result before reporting success. This is useful when
only one model response remains before the final report.
The embedded command requires `exec` in the agent's tool allowance and passes
the same selected Lua `before_tool` policy hooks as an ordinary `exec`. Missing
tool allowance rejects the edit before writing. A policy denial after an edit
leaves that edit applied and the check unrun; the outcome remains partial until
an allowed check succeeds. Full's TUI shows the nested command start and
result while the edit call is active.
Large check output is saved under `check_output_artifact`; the response keeps
the exit status and a bounded preview, and `result_read` retrieves saved bytes.
Each item in `additional` may set its own `at_line`. Without that field, a
literal must occur exactly once. Multiple matches on the selected line still
fail. All replacements are checked against the original file before one write;
an invalid item leaves the file unchanged and reports its item number and
matching or requested lines.

`apply_patch` applies exact unified diff hunks to one UTF-8 file with
the bundled Lua runtime. Pass the workspace `path` separately and a `patch`
starting with `@@ -old,count +new,count @@`; context, removed and added lines
use the usual space, `-` and `+` prefixes. Every hunk and line number must
match before one atomic write. Rejections identify the hunk and patch/source line with bounded, JSON-quoted expected/current previews, or declared versus actual hunk counts. No automatic retry or fuzzy application occurs. A full-file SHA-256 guard checks for a changed
source before writing; concurrent writers outside the workspace lock can still
race between that guard and the write. The tool does not invoke Python, Git or
a shell, and does not support fuzzy patches, renames or deletion. Full's
optional approval recipe guards it like the other editing tools.

For a new file, set `create=true` and use a zero-old-lines hunk, for example
`@@ -0,0 +1,1 @@` followed by `+return 7`. The native confined writer
publishes the complete file with an exclusive filesystem link; any existing
file or link at that path is rejected without replacement. The existing-file
SHA-256 guard is not used on this creation path.

### Full command file observations

`exec` can take `observe_paths` for up to eight known workspace files, for
example `{"argv":["cargo","check"],"observe_paths":["src/main.rs"]}`.
Full checks those paths before and after the command and reports `created_bytes`,
`removed_bytes`, `changed_bytes`, `same_bytes`, `same_absence`, or `unverified`
beside its ordinary exit status. Only an exact missing-file error establishes
absence; unreadable or unsafe paths remain `unverified`. Equal observations do
not rule out transient effects. The receipt covers only the named paths, never
all command effects.
Use it when editing through a command. Minimum and Standard keep the earlier
`exec` schema.

### Full: `h.resources`

| API | Purpose |
| --- | --- |
| `h.resources.ceilings()` | granted ceilings: `max_output_tokens`, `efforts`, `models`, defaults, `brokered` |
| `h.resources.get()` | values the next request will use |
| `h.resources.set(options, reason)` | change every later request; `options` keys: `max_output_tokens`, `reasoning_effort`, `model`, `context_bytes` (working context, 8192..the parent's value; compaction follows it) |
| `h.resources.once(options)` | change only the next request |
| `h.resources.reset()` | back to the parent's defaults |
| `h.resources.budget()` | same as `host.budget_status()` |
| `h.resources.policy` | built-in policies: `expand_on_length`, `pace_effort` (both on) |

Built-in policies: a reply cut by the output limit doubles the limit (up to the
ceiling) and is retried, at most three times; when less than a quarter of the token
budget is left, a raised effort returns to the default.

### Full: `h.decide`

```lua
local choice, record = h.decide{
  question = "Is the next step exploration or a change?",
  evidence = "...",
  options = { { id = "explore", text = "read more" }, { id = "change", text = "edit files" } },
  model = "@cf/qwen/qwen3-4b-decider",   -- optional; default h.decision.default_model
  effort = "none",                         -- optional
  fallback = "change",                     -- returned when the reply names no option
}
```

One small request that must answer with an option id. Records are kept in
`h.decision.log`. A decision model is any granted model that answers quickly and
cheaply; dedicated decision models fit this slot well.

### Full: `h.clef` (probability decision models)

```lua
hrns.decision.clef_model = "clef-flash"
local answers = h.clef(state_view, {
  done = { type = "noul", instructions = "Is every requirement handled?" },
  next = { type = "choice", instructions = "What next?", criteria = { finish = "report", verify = "run tests" } },
  difficulty = { type = "score", instructions = "How hard is the next step?", criteria = { "routine", "moderate", "hard" } },
})
-- answers.done.noul = 0.83; answers.next.choice, .probabilities, .confidence; answers.difficulty.score
```

Decision models such as Cloudflare Workers AI **Clef** (`@cf/cloudflare/clef`,
`clef-omni`, `clef-flash`) take a state and typed questions and return a probability
for every option, so Lua can act on confidence instead of parsing text. `host.decide`
in Rust only posts JSON to an endpoint the parent granted and uses its own allowance:

```json
"elastic": { "decision": { "max_calls": 16,
  "models": { "clef-flash": "https://api.cloudflare.com/client/v4/accounts/<id>/ai/run/%40cf/cloudflare/clef-flash" } } }
```

Write `@` in the path as `%40` (the URL check rejects `@`). Decision calls never spend
the main model's request budget; `host.budget_status()` reports `decision_calls`,
`decision_tokens` and `decision_calls_remaining`. Their reported total tokens
spend the shared worker token threshold. An input-only or missing usage receipt
is estimated, so a daemon token reservation is not refunded. With
`hrns.decision.clef_model` set,
`h.decide` asks a Clef `choice` question and returns the chosen id with its probability
and confidence (`min_confidence` falls back when unsure). Other decision services (for
example Jev) plug in the same way: grant the endpoint, shape the payload in Lua.

### Full: `h.flow` (visual workflows)

Control flow is modelled, not programmed visually: a flow is a small JSON graph of
**states** (allowed tools, reasoning effort, an instruction while in the state) and
**transitions** with one condition each. Everything else stays in Lua. Because the
model is fixed and small, every flow can always be drawn, inspected and edited.

```json
{ "version": 1, "start": "explore",
  "states": {
    "explore":   { "label": "Explore", "tools": ["read","list","search"], "effort": "low",
                   "note": "Read README.md and every doc it points to before changing anything." },
    "implement": { "label": "Implement", "tools": ["read","list","search","write","edit","append","exec"] },
    "verify":    { "label": "Verify", "tools": ["read","list","search","exec"] } },
  "transitions": [
    { "from": "explore",   "to": "implement", "when": { "after_turns": 2 } },
    { "from": "implement", "to": "verify",    "when": { "used": "write" } },
    { "from": "verify",    "to": "implement", "when": { "exec_failed": true } },
    { "from": "verify",    "to": "review",    "when": { "decision": { "question": "Ready for review?", "threshold": 0.6 } } } ] }
```

A state may also set `context_bytes` to keep a smaller working context while in it.

Conditions: `after_turns`, `used` (a tool succeeded in this state), `exec_ok`,
`exec_failed`, `decision` (a Clef yes/no probability above `threshold`), `always`.
Transitions are checked in order before each request. A state's tools are removed
from the offered schema **and** denied at execution; `finish`, `plan` and `result_read`
stay available. Efforts outside the parent's ceilings are ignored with a `flow_warning`
event. The worker emits `flow_definition` once and `flow_state` on every move, so the
UI can draw the graph and highlight the current state from the session alone.

- From Lua: `hrns.flow.define(table)` (or `load(json_text)`); the same validation applies.
- From the UI: start `hrns --web`; it stores operator JSON outside the workspace.
  `--flow FILE` selects a different file. The **Workflow** tab draws the graph (drag states to move them), highlights
  the current state, edits a state in a labelled form (label, start, tools, effort,
  instruction) and transitions in a table, and saves. The next run loads the saved file
  directly as JSON. All controls have labels and ids, so an AI using the browser can
  edit workflows the same way a person does.
- Example: `recipes/flows/explore_implement_verify.json`.

## Recipes

| Recipe | File | Full feature it shows |
| --- | --- | --- |
| Large files in chunks | `recipes/append_writer.lua` | tools from Lua; fixes oversized replies |
| Think harder after failure | `recipes/effort_escalation.lua` | `h.resources.once`, events |
| Cheap exploration | `recipes/step_router.lua` | per-step effort routing, including Full batch inspection tools |
| Decision-gated finish | `recipes/finish_gate.lua` | `h.decide`, completion gate |
| Evidence-based finish review | `recipes/evidence_finish_gate.lua` after a parent configuration plugin | optional Full review of explicit requirements and1–4 selected files. Retains the original snapshot, sends original/current evidence without the worker report, binds cached assessments to bytes, caps reviews at2 and never replays an interrupted review. Unknown/unavailable evidence is not completion. Model agreement is not an independent correctness grade; extra calls share parent-authorized budgets. |
| Human approval | `recipes/approval_gate.lua` | approvals in the UI, `before_tool`, saved state |
| Credentialed web actions | `recipes/broker_http.lua` | parent secret broker, networkless children; native `broker_actions` discovers configured action metadata without values ([setup](native-secrets.md)). A received 502/503/504 on GET gets one recorded retry; unknown transport outcomes and POST/PUT do not. |
| Google Drive PDF/file upload | `recipes/drive_upload.lua` | native parent multipart upload with folder metadata and automatic OAuth refresh (or a static named token); [setup and limits](native-secrets.md#google-drive-uploads) |
| S3 signed file upload | `recipes/s3_upload.lua` | parent-only SigV4 credentials and payload signing, with native GET/read-back support; [setup and limits](native-secrets.md#s3-signed-uploads-and-read-back) |
| PDF text | `recipes/pdf_text.lua` | optional isolated Poppler image; saves UTF-8 text without Python |
| Invoice PDF to JSON | `recipes/invoice_extract.lua` | optional isolated Poppler image; validates declared PDFs and six invoice fields in Lua before writing JSON |
| Invoice JSON to CSV | `recipes/invoice_csv.lua` | validates six-field invoice records and writes sorted CSV in Lua |
| CSV to DuckDB | `recipes/csv_duckdb.lua` | optional isolated DuckDB CLI image; validates paths/table name, no Python |
| Periodic parent coordination | `recipes/daemon_checkin.lua` | use `--daemon-policy`, not `--plugin`; persistent reservations, prior-result context and terminal-job archives ([setup](native-daemon.md)) |
| Log in again after expiry | `recipes/session_keeper.lua` | `tool_end` observation, transient notes |
| Finish before the budget ends | `recipes/budget_finisher.lua` | transient request notes, `host.budget_status` |
| Probability gate before done | `recipes/clef_finish_gate.lua` (+ `clef_state.lua`) | `h.clef` noul question, decision allowance |
| Decision model sets effort | `recipes/clef_effort_router.lua` (+ `clef_state.lua`) | `h.clef` score question, `h.resources.once` |
| Workflow built in Lua | `recipes/flow_with_review.lua` | `hrns.flow.define`, decision transitions, drawable in the UI |
| Grow output only when cut | built in (`resources`) | `on_length` hook |
| Pace by budget | built in (`resources`) | `h.resources.budget` |

Full automatically exposes `broker_actions`, `broker_authenticate`, `broker_http`
and `verify_remote_sha256` when its parent has a configured secret broker and
execution is enabled. The bundled broker recipe registers the first three; an
explicit `--plugin recipes/broker_http.lua` is still accepted. For digest
verification, pass a registered action, HTTPS URL, expected lowercase SHA-256,
and optional headers/client certificate.
The parent makes one GET and returns the actual digest and `verified` result
without writing or returning the remote body, up to a 16 MiB response bound.
Explicitly call
`broker_authenticate` for OAuth actions before verification. A failed or unknown
read does not prove that a preceding write failed.

The invoice CSV recipe registers `make_invoice_csv` with `records` (1–16
`json/INV-<digits>.json` paths) and `output` (relative `.csv` path). It checks
the invoice identity, date, integer net/tax/total and arithmetic, quotes CSV
fields, and sorts rows by invoice number. The output directory must exist.
The native DuckDB recipe registers `csv_to_duckdb` with relative `.csv` input,
`.duckdb` output and an ASCII SQL table identifier. It requires a parent-selected
image with the `duckdb` CLI and checks the command exit, timeout, truncation and
container cleanup before reporting success. Both are optional plugins; no Python
runtime or always-on service is added. A retained generated Poppler extractor
and these two recipes passed a fixed-response six-stage integration and a
same-host owner-loss control after the database upload. This does not certify
model-generated CSV/DB Lua or real cloud accounts.

### Large files in chunks

Strong models write whole files in one reply and hit the reply envelope (half the
context) or the output limit. The recipe adds an `append` tool; the model writes the
first part with `write` and the rest with `append`, one part per reply.

```lua
h.tool { name = "append", parameters = h.object({ path = {type="string"}, content = {type="string"} }, {"path","content"}),
  run = function(a)
    local ok, existing = pcall(host.read, a.path)
    host.write(a.path, (ok and existing or "") .. a.content)
    return { appended = a.path, bytes = #a.content }
  end }
```

### Think harder after failure

```lua
h.on("tool_end", function(event)
  if event.is_error or tostring(event.result):match("^exit_code=[1-9]") then
    h.resources.once({ reasoning_effort = "high" })
  end
end)
```

Effort is spent where it changes the outcome: the request right after a failed
command or tool, not every request.

### Cheap exploration

After a reply that only read, listed or searched, the next request uses the lowest
granted effort; any write, edit or command returns to the default.

### Decision-gated finish

Before the first completion, a decision model sees the requirement and the agent's
report and answers `finish` or `continue`. `continue` sends the agent back with a
checklist instruction; the second completion is accepted. One extra small request
per task.

### Human approval

This is an opt-in policy installed with `recipes/approval_gate.lua`, not a built-in
execution gate. hrns defaults to full access / auto approve; corpd decides whether
human involvement is needed. Without this plugin, `-p` returns results without
waiting for approval.

Writes, edits, appends and commands are denied until a person approves them. The
first denial of an exact operation records an `approval_needed` event with a one-time
code; retries retain that code without sending another notification. The UI offers
"Approve once" and "Deny" actions in the same session. A refusal is saved, and
the exact operation remains blocked without repeated prompts. The TUI accepts
`/approve CODE` and `/deny CODE`. Resolution events disable stale Web actions.
Only user-role prompts count and the model cannot read session events, so it cannot
approve itself. Pending approvals are kept in the saved session state.

### Operator workflow files

Full accepts `hrns --preset full --flow /outside/workflow.json -p 'task'`;
ordinary Full TUI startup also forwards `--flow` to its worker. The JSON file
must be outside the writable workspace and is limited to 32 KiB. The `flow`
extension must be selected. JSON is passed directly to `hrns.flow.load`, without
generating Lua source or modifying text. A changed definition resets the saved
flow to its new start state on the next run and emits `flow_reset` followed by
the new `flow_definition`; conversation history is retained. An unchanged
definition retains its current state. This is the native loading path for the
native Web UI (`hrns --web`), which now serves embedded assets without Python.

### Decision model sets effort

Before each request, Clef scores how hard the next step is from the requirement and the
last messages. Routine steps run at the cheapest granted effort, hard ones at the
strongest; low-confidence answers keep the default. A Clef-flash call costs a few
hundred input tokens at about a tenth of the main model's input price.

## Composing a fast, low-energy, high-quality loop

1. Main model at a cheap default effort; `step_router` keeps exploration cheap.
2. `effort_escalation` buys depth only after failures.
3. `finish_gate` asks a decision model before the costly "done" claim.
4. Built-in `on_length` and `append_writer` keep large outputs from failing.

Every decision is a Lua line, logged as an event, inside ceilings the parent set.

## Pipelines: purpose-specific children (Full fleet)

`reconcile_pipeline` accepts `{"report":"runs/job-main-1/report.json"}` and
re-reads completed-step artifacts without dispatching children or modifying reports.
It requires a recorded specification, matching ordered step identities and exact
manifest locations; it hashes binary bytes through the native confined reader.
`host.file_receipt(path)` returns `{path,bytes,sha256}` with the configured file
bound and the normal private-state/symlink/hardlink restrictions. Reconciliation
checks at most 16 steps × 16 outputs and 64 MiB in total.

New pipeline runs record `identity.version=1` with unique external-input paths,
SHA-256 and byte counts before dispatching any child (up to 64 MiB unique inputs).
Each declared-file copy must match that initial digest. This freezes identity,
not input contents: changed/missing files stop work rather than being silently
substituted. Each selected plugin also records its snapshot digest/size.

Reconciliation returns `identity_verified` and detailed `identity.inputs` /
`identity.plugins` checks. For new records it compares current external files,
current original plugin files and captured plugin snapshots. Missing/duplicate/
extra input receipts or changed source/snapshot block the assessment. Legacy
records without identity metadata remain inspectable, with identity unavailable.
The 64 MiB reconciliation bound includes all hashed artifacts, inputs and plugin
copies. These checks do not establish current execution ownership, configuration
compatibility, remote state or a recoverable copy of changed inputs.

New runs also record a native `owner` epoch. `host.workspace_owner()` returns the
current opaque Runtime identity; `host.workspace_owner(recorded_owner)` compares
it using immutable native state while retaining the Storage's exclusive directory
lock. Reconciliation returns `owner.status` as `current_owner`,
`previous_owner_absent`, `foreign_workspace` or `unavailable`, and a separate
`previous_owner_absent` Boolean. A new Runtime must acquire the same workspace
lock before it can establish that a different prior Runtime no longer owns it.
No PID reuse, heartbeat timeout or report status is used as liveness evidence.

The identity hashes the pinned directory device/inode, user and OS host identity
(macOS host UUID; Linux kernel boot UUID). The epoch uses 32 random bytes and is
an identifier, not an authentication capability. Linux reboot changes this identity;
unsupported/unavailable host identity prevents confirming a different prior epoch.
A copied directory does not gain ownership continuity. These are local cooperating
Runtime observations, not distributed leases, remote-effect verification or
proof that the report itself is authentic. A stopped parent may leave an unknown
step: loss of ownership never authorizes replay. Legacy owner metadata remains
unavailable. No human approval wait is introduced.

`resume_pipeline {"report":"runs/job-main-1/report.json"}` continues only a
verified completed prefix followed by pending steps. A different prior Runtime
must have lost ownership; inputs, original/snapshotted sources and completed
artifacts must still match. The executable and native policy fingerprint must also
match. Recorded failures, unknown outcomes, foreign owners and legacy records
without these identities return blocked without dispatch or a human-response wait.

Completed rows and their artifacts stay at the same paths and are not reexecuted.
Before mutation, the exact report is retained as `resume-N-before.json`; a matching
archive left by a crash is reusable, while a conflicting archive is not overwritten.
The report records up to eight `resumptions`, with previous/current owner, first
pending step and per-owner budget observations. Each resumption uses the current
parent invocation's explicitly configured budget; it does not restore or aggregate
prior parent accounting. `budget_scope=per_owner_invocation` and per-resumption
`budget_before/after` make that boundary explicit. Checkpoints also save current
owner/budget. Completed pipelines are returned without another execution.

The policy fingerprint covers the executable, native resource/model settings,
Docker/SSH/executor configuration and the secret action policy as originally loaded.
Only a digest is exposed; credential values are excluded. Ephemeral inference
socket names and trusted operator parent Lua are not bound by this fingerprint.
Changed child Lua requires a new plan, rather than silently repairing the pending
tail of the old one. The saved specification document, including direct Lua API
calls without a source file, drives continuation. Completion events now follow
the saved manifest checkpoint. This is local controlled pending-tail continuation;
remote-effect verification, uncertain-step recovery, upgrades/migration, distributed
coordination still require their own policies. The default native daemon schedules
typed continuations after owner loss, at most eight per original report across the
recovery chain. It retains unknown jobs and never retries a returned blocked/failed
assessment; see
[native daemon](native-daemon.md).

Optional operator `daemon_max_requests` bounds queue-lifetime Provider call grants.
Rust reserves each invocation's full main/decision allowance before claim. A normally
returned Runtime settles native call counters and returns only unused allowance;
crashes/unverifiable old grants retain the full reservation. Archival never resets
the ledger. If the next full grant does not fit, work remains
pending and API/Web report exhaustion without human approval wait. This is a
conservative call-grant ceiling, not actual usage, tokens, money or HTTP retries;
see the native daemon allowance contract and historical-queue restrictions.

The result distinguishes `artifacts_verified`, `artifact_invalid`, `inconsistent`,
`pending`, `unknown` and `recorded_failure` steps, plus a contiguous verified prefix.
A leftover `running` checkpoint becomes `unknown`; it does not establish liveness
or justify replay. `next_pending_step` is supplied only after a verified prefix
without failed/unknown/inconsistent steps. This is an observation, not a resume
authorization: identity may be unavailable, ownership/configuration still need
checking, and remote effects are not checked. Workspace reports/receipts are not tamper-proof attestations. Use `resume_pipeline` for the guarded pending tail; recovery/replay of unknown
work remains separate policy.
The tool returns its assessment immediately and works with read-only capability.

Full now includes `run_pipeline`, an embedded Lua tool that chains native scoped
children with selected generated sources, step memory/limits, explicit dependencies,
SHA-256-checked artifact transfers and persistent reports. See the
[native pipeline schema](native-pipeline.md) for the supported invocation and limits.
Per-step model routes, exec/network toolchains and automatic crash replay remain open.

The native Full parent now exposes `hrns.fleet.plan(target, purpose, clones,
working_set_kib)`. It selects M0–M3 and proposes capabilities and plugins using the
same planning rule as the original fleet. This is pure embedded Lua; it does not
start children or grant authority. `hrns fleet-plan FILE` uses the same policy with
JSON input and no inference or external runtime. The replaced Python fleet/pipeline
runtime has been removed; remaining controller cleanup is tracked in
[native-product-migration.md](history/native-product-migration.md).

`hrns.fleet.delegate(envelope, target, purpose, working_set_kib)` runs a local
sequential child through the native supervisor with the plan's resource limits.
Use the version-1 child envelope, including explicit capabilities and selected
memory. The purpose/target may refuse requested capabilities; Rust further enforces
parent authority and shared budgets. The child inherits model/startup modules and
shares the existing workspace unless scope/deployment arguments are supplied below.
Per-step model routing is not implemented. The return is the supervisor's actual
result, usage receipt and cleanup confirmation; a completed report is not an
independent artifact grade.

Pass an optional fifth argument to `fleet.delegate` for declared file handoff:

```lua
local receipt = hrns.fleet.delegate(task, target, "fix", 24, {
  inputs = {{from="source.pdf", to="inputs/source.pdf"}},
  outputs = {{from="result.json", to="published/result.json"}},
})
```

This uses a fresh private directory; exec requires the Docker selection below. Inputs and outputs are exact
relative paths, not globs (16 files / 16 MiB per direction, also subject to the parent
file limit). Only completed children publish outputs; missing/invalid outputs make
`artifacts_complete=false` while retaining the original child report. Check that
field before advancing. `artifacts` lists published paths, byte counts and SHA-256;
a later publication failure may leave listed earlier outputs. Binary bytes do not
enter model messages. This is a local declared-file boundary, not an OS sandbox or
a durable content-addressed store. Model routing defaults to the parent.

An optional sixth argument selects exact sources and a preset for this child:
`{preset="minimum", plugins=hrns.array({host.read("generated/extractor.lua")})}`.
This replaces inherited plugins, snapshots at most four sources / 16 KiB total
in order, and loads them in the real child under its existing Lua/resource limits.
The selected preset supplies default extensions. `result.deployment` records source
hashes and sizes, not independent validation or quality certification. The parent's
selection is restored for following delegations, including after startup failure.
The same object (and `deploy_harness`) accepts `model`: the parent default or a name
in `elastic.models`, for direct HTTP/socket broker routes. The parent applies it to
child requests while keeping credentials and shared budgets; receipts include
`requested_model`. See [native pipelines](native-pipeline.md) for broker setup.
Optional `image` selects one of the parent's configured `docker.images` IDs and
allows the child to request Docker execution when its task grants write and exec.
Native Docker is only available with declared-file scope; it does not fall back to
host execution. The same pipeline document describes toolchain setup and limits.

In ordinary Full, a parent configured with pinned `docker.images` also offers
the model-facing `delegate_docker` tool when local execution is allowed. It
accepts `objective`, one configured `image`, exact `inputs` and `outputs`, and
optional `memory` and request/token limits. The Rust parent copies at most 16
files in each direction into a private child workspace, routes child commands
through native Docker without network access, and publishes declared outputs
only when the child returns `completed`. Inspect `result.status`,
`artifacts_complete`, `artifacts` and `executor_receipts`; the child's text is
not independent acceptance. Without a configured image the tool is absent and
the ordinary `delegate` tool still requires its separate isolated executor for
`exec=true`. This is optional: normal Full startup does not require Docker.
An explicitly selected `max_total_tokens` must be at least 4,000 so a child
can make a finish request after a command; omit the field to use the parent
allowance. This is a request threshold, not a charge for 4,000 tokens.

Optional `remote="name"` selects a parent-configured SSH target for a scoped child.
The same field is available on `deploy_harness` and pipeline steps. It supports
selected Lua/preset/model and binary artifacts, but currently no exec/image.
Inference, shared usage validation and credentials remain in the Rust parent;
`remote_receipt` reports worker termination and worker-only memory samples.
See [native SSH](native-ssh.md) for setup and unfinished crash recovery.

Full's model-facing `deploy_harness` tool connects generation to deployment: write
Lua files with `write`, then supply their relative paths in `plugins`, an `objective`,
optional `memory`, `preset`, `write`, request/token limits and `inputs`/`outputs`
mapping arrays. It uses declared-file scope and returns the
actual child outcome plus deployment/artifact receipts. Parent authority and shared
budgets still apply. Inspect artifacts and measure behavior before revising or
keeping generated code. This source-deployment path requires no Python.
For this tool, `image` enables exec by default; `exec=false` disables it. Execution
also requires `write=true` and the parent's exec capability.

### Native generation and measured revision

A builder specification may declare
`"deployment":{"specification":"pipeline.json","step":"download"}`. The
parent snapshots that pipeline and native receipts for its other plugins/external
inputs before generation. Only a fully accepted candidate replaces the declared
step's plugins with `best.lua`; other steps keep their selected policy. Deployment
uses the same invocation's remaining model/child budget and native pipeline API.
After builder owner loss, typed recovery can complete the remaining rounds and
then perform this declared deployment without replaying the original prompt.
The builder records the pipeline link before any child executes. If the parent
also dies during deployment, verified pending pipeline work can continue and the
builder can reconcile its final result. Failed/unknown child effects are never
replayed. A dispatch intent without a pipeline link returns `unknown`; it does not
start a replacement deployment. This is a declared continuation, not permission
to mutate expectations or retry failed training until it passes.


`reconcile_harness({report="training/main-1/report.json"})` checks the recorded
native owner/policy, original input and checkpoint-file digests, and completed
round boundaries without inference. `resume_harness` takes the same argument and
continues only later fixed rounds after a different verified owner released the
workspace. It preserves an exact `resume-N-before.json`, reuses verified feedback
and the earliest best source, and uses the new invocation's granted budget (at
most eight resumptions). A generating/evaluating round, changed/missing files,
changed policy or unverifiable legacy record returns blocked without replay or
human confirmation. Local files do not attest remote effects. Native daemon jobs register builder report paths before generation. After owner
loss the default Lua policy schedules a typed `harness_resume` job, bypassing the
original parent prompt and retaining unknown/blocked outcomes. Its recovery chain
is bounded to eight assessments. Original unknown jobs and failed trials remain recorded.


Full's `build_harness` tool (embedded `builder` extension) reads a JSON specification
and runs the parent model to generate Lua, deploys each candidate into real scoped
children, checks their published outputs against fixed expected text or SHA-256 digests, then sends measured feedback to the next planned revision. It runs
the specified number of rounds even after a passing candidate; equal scores keep
the earlier candidate and regression does not replace a better source.
For runtime repair, call `revise_harness` with the saved builder specification,
the exact failed plugin source snapshot and the recorded JSON failure report.
It binds those paths before generation, so the parent can preserve the retained
source's secret placeholders and report the revision provenance. A saved repair
specification can set `"revision_required":true`; then `build_harness` refuses
an unbound call before any model request, while `revise_harness` supplies the
binding. A specification that already contains `revision` continues to use
`build_harness`; `revise_harness` refuses to overwrite that binding.
For a failed native pipeline, `repair_pipeline_step` takes the saved pipeline
report path, failed step ID and builder specification. The parent reconciles
pipeline input and plugin receipts, requires one source plugin in that failed
step, then binds its source snapshot and the report as the revision inputs.
Changed source bytes, unknown steps and ambiguous plugin lists stop before
generation. It only trains a revision; accepted deployment is a separate
declared action and the failed pipeline is never replayed automatically.
An uncertain external effect in the failed run does not itself rule out source
repair: the builder's declared training cases are fresh scoped executions, not
a replay of that failed run. Check those cases for their own external effects.
Before a new deployment, verify or account for effects of the stopped step;
training acceptance alone is not that verification.
After acceptance, `prepare_repaired_pipeline` can take the original pipeline
report, accepted builder report, stopped step ID, and a new plan path/ID/output
prefix. It verifies the completed prefix and repair provenance, then writes a
new pipeline specification starting at the stopped step. Earlier completed
steps are omitted; their artifact receipts become external inputs and their
handoffs become bounded memory. The returned `requires_explicit_run` flag is
true. If the requested output prefix overlaps one of those verified input
artifacts, the planner appends `-repair` and returns the actual output prefix;
the saved plan and its SHA-256 use that distinct output tree. Inspect the
stopped step's possible external effects before calling
`run_pipeline` on this new plan; workspace receipts cannot establish those
effects. The tool itself neither dispatches children nor replays the failure.
`run_pipeline_with_repair` joins those parent-controlled stages in one call:
give the saved pipeline and repair specifications, expected failed step, and a
fresh plan path/ID/output prefix. It runs the pipeline once, binds the actual
failed report/source into fixed repair training, and, only after acceptance,
prepares a suffix plan. It refuses a repair specification with automatic
deployment. It returns `completed`, `blocked`, `not_accepted` or `plan_ready`
with durable report paths. `plan_ready` is not a completed deployment; inspect
the failed step's effects and the training outcomes before explicitly running
the new plan. A wrong step or existing plan destination is rejected before the
initial pipeline executes.
The Full TUI agent can call `queue_repair_chain` with the same six paths and
identifiers, plus an optional queue `job_id`. The parent pins the saved pipeline,
repair specification and declared input/plugin bytes, then runs the same chain
as a typed always-on job after the foreground turn releases the workspace.
`repair_chain_outcome` and `repair_plans` appear in the job record and resumed
conversation. A `plan_ready` job has prepared a suffix plan; it has not deployed
it. Check stopped-step external effects before separately queuing that plan.
When the native always-on parent prepares a repaired plan for a queued job,
the queue record keeps a bounded `repair_plans` list with the plan path and
SHA-256 plus its pipeline and builder report paths. The Full TUI job detail
and resumed conversation expose the prepared plan reference. The
parent verifies the receipt and same-job report links before recording it.
This record is a discovery aid, not evidence that the stopped external effect
was resolved or that the new plan ran. The original job does not track the
outcome of a later explicit run; inspect that later job's result.
After checking the stopped step's external effects, the Full TUI operator can
use `/pipeline --repair JOB_ID` to submit the latest recorded plan. This
uses the queue's recorded SHA-256; changed plan bytes are rejected before a
new pipeline job is enqueued. Ordinary `/pipeline PATH` still reads the
current file, so use the repair form when continuing a recorded repair.
The new job retains its source job, plan path and hash. The original job detail
lists matching active and recent archived follow-up jobs; open the later job
for its actual status and pipeline report. Older archived follow-ups can fall
outside the bounded recent list, while their own origin remains in the archive.
In an ordinary Full TUI agent turn, `queue_repaired_pipeline` takes the source
job ID and optional new job ID. It reads the latest parent-recorded plan
receipt, pins that hash, and records the repair origin on the new job. Inspect
the stopped step's external effects before calling it; the tool cannot
certify them and does not introduce a harness-level confirmation wait.
Before dispatch, the parent compiles each generated text chunk without running
it and rejects direct calls to unavailable `load`, `loadfile`, `dofile` and
`require`. Comments and string literals are ignored. Rejected source, its hash
and the reason remain in the round report for the next fixed revision; no child
is dispatched for that round. The next round uses the last candidate that passed
preflight as its source baseline, or the retained revision snapshot when none
has passed; it still receives the rejected round's error as feedback. Each round
records `baseline_source_path` when a viable baseline exists. This catches known loader mistakes, but does not
prove semantic correctness or catch every indirect reference to unavailable APIs.
For a revision, the parent also lists the retained source's literal `{{name}}`
placeholders in the generator prompt. A candidate that adds or drops such a
name is rejected before a child runs, with the exact mismatch in feedback.
An operator may set `revision.allow_placeholder_changes=true` when changing
the parent action's secret bindings intentionally. This static check does not
prove that a retained name is used in the right place or that an action grants it.
For declared JSON trial inputs up to 4 KiB, the parent also records at most four
top-level field shapes (safe ASCII field names and types, at most 32 fields per
file) and shows them to the generator. It does not show field values, credentials,
nested contents or expected answers. Each shape is tied to the input SHA-256 and
the child destination path. This helps a revision keep the real job input
contract; source values remain available only to the scoped trial child.
Each trial report also retains bounded parent-observed executor receipts:
surface (`browser`, `broker` or `command`), ordinal, exit code, timeout,
cleanup, truncation and no-effect preflight flags. Browser receipts add a
fixed failure category and stopped-step number. Browser receipts also include
up to 32 completed operation names, the failed operation name, and
`browser_selector_preflight_no_effect:true` when the missing selector was
detected before that operation ran. The Lua `browser_run` result exposes these
as `completed_ops`, `failed_op`, and `selector_preflight_no_effect`. This flag
only describes the failed operation; completed clicks, fills, navigation and
downloads may already have had external effects. These fields do not include
argv, URLs, stdout, stderr or credential values. They remain available to the
next fixed revision even when generated Lua hides the underlying tool error in
its handoff; they do not turn an unknown effect into a known one.
For a browser PDF GET that receives a non-success HTTP response, the browser
report also includes `failed_step` with its zero-based index, HTTP status and
`publication:"none"`. This is evidence that this download did not publish a
workspace artifact; it does not establish the effects of earlier browser steps
or authorize replay of the whole workflow.
When a parent login is configured, a received 401 or login redirect on the
link GET can trigger one parent-side reauthentication and GET retry; a received
502/503/504 can trigger one GET retry. Neither path replays the browser workflow.
The parent-observed executor receipt retains the bounded
`browser_failure_kind:"http_non_success"`, `browser_http_status` and
`browser_publication:"none"` for the next fixed builder round. It still
omits URLs, response bodies, stdout, stderr and credentials.
If the broker action errors after it starts, the receipt instead carries
`browser_broker_outcome:"unknown"` with
`browser_failure_kind:"transport_outcome_unknown"`, or
`browser_broker_outcome:"http_response_received"` with a bounded HTTP status.
In both cases `browser_publication:"unverified"` does not establish whether
an artifact or another effect exists. The parent does not replay that action.
For `repair_pipeline_step`, the builder keeps the complete failed pipeline
report as a hash-checked input and snapshot. If that report is over 32 KiB
(up to 256 KiB), only a bounded stopped-step context is sent to the generator:
status, short error/handoff/summary, step statuses and up to 32 executor
receipts. The prompt marks omitted data and includes the original report path,
size and SHA-256. Other oversized revision feedback is rejected.
An optional `input_observations` array lets the parent inspect at most two
**declared training inputs** in the configured native image before generation:

```json
"input_observations": [{
  "from": "training/pdfs/sample.pdf", "to": "pdfs/sample.pdf",
  "argv": ["pdftotext", "-layout", "pdfs/sample.pdf", "-"], "seconds": 20
}]
```

`from` and `to` must match one case input pair exactly. The parent copies each
input with its SHA-256 receipt into a networkless, disposable inspection workspace;
the command cannot publish artifacts. A nonzero exit, timeout, truncated output,
unconfirmed container cleanup or more than 4 KiB of stdout stops the builder
before model generation. Each command has at most 32 argv entries / 4 KiB and
uses the shared command budget. The report retains the exact bounded stdout and
input/output digests, and the generator sees the same observation in every fixed
round and after owner-loss continuation. Observed text is untrusted task data,
not a new instruction or a hidden expected answer. Omit this option to keep the
existing builder behavior. Web preview validates its declaration without running
the command or spending a model request.
With a connected Full TUI queue, `queue_harness` accepts the same saved
`specification` and optional job `id`. It freezes the JSON under a workspace
lock together with SHA-256 receipts for declared training, revision and
deployment source files. A missing or changed source fails before generation;
the source bytes are not copied into the queue. The native always-on parent runs
generation, training and any declared deployment after the foreground turn ends.
The TUI automatically
resumes the agent with the durable builder result. `/harness [--id NAME] PATH`
is the corresponding operator command; it reports completion without an
automatic model follow-up. Inspect `harness_accepted` and
`harness_deployment_outcome` separately from the queue's `returned` status.
When deployment starts, `harness_deployment_report` points directly to its
pipeline report and is included in the automatic follow-up.

Full TUI also exposes `queue_job({prompt="...", id="optional-name", inputs={"file.txt"}, delay_seconds=600)` to its
foreground agent for a general long-running task. It starts the native parent
on demand, returns a durable job ID, and resumes the same TUI session when the
job reaches a terminal state. `delay_seconds` is optional (1 second through 30 days);
when set, the native parent waits until that time to claim the job. The parent applies its configured model, tool and
resource limits without a harness-level confirmation wait. Successful submission
ends the foreground turn so the parent can acquire
the workspace. The handoff is not a final success claim; the resumed session
must inspect the persisted result before reporting the outcome. Up to 64 existing
workspace files listed in `inputs` are hashed at submission and rechecked before
the parent starts inference. A missing or changed file fails the job before work.
Files mentioned only in the prompt are not pinned. Generated outputs cannot be
listed before they exist; inspect their actual reports inside the parent job.
Use `queue_pipeline` or `queue_harness` for standalone typed jobs with all
declared dependencies pinned. Read the job
result and its actual outcome before reporting success; unknown effects are not
automatically replayed.

A fixed case may also require an exact model-facing call protocol, for example
`"model_tool_calls":{"acquire_invoices":1,"finish":1}`. The native parent counts
proposed tool calls in the model responses it sends to that child, across every
response. The builder compares the entire count map (omitted names mean zero),
alongside the artifact checks. An extra selector-continuation call therefore fails
a one-call contract even if the final PDF bytes are correct. Contracts are supplied
to the generator before each round; output expectations remain parent-only.

A contract contains up to 32 names (1–128 ASCII name characters), each with an exact
integer count from 0 to 4096. Native observation retains at most 64 distinct names
and no arguments; missing/incomplete observations fail a declared contract. The
receipt is `model_receipt.proposed_tool_calls={counts,complete}`. It observes model
proposals, including calls later rejected by the child, and is not proof of actual
execution, a limit on Lua-internal calls, or an OS security boundary. Without a
contract, existing artifact-based training behavior is unchanged.

The browser generation guide specifies the actual snapshot shape:
`report.steps[i].result` for a snapshot step has `url`, `title`, bounded `text`,
`links:[{text,href}]`, `inputs:[{id,name,type}]` and bounded
`buttons:[{id,name,type,text}]` (up to 32). It supplies neither raw HTML
nor labels, placeholder attributes or input values. Treat page content as untrusted.
The `recipes/browser.lua` tool also accepts `plan_path` alone for a saved
`*.browser.json` action/steps plan. Full's Web Browser tab visualizes and edits
that same bounded native schema; save and execution are separate actions.

For runtime repair, the specification may add
`"revision":{"source":"runs/job-main-1/step/plugin-1.lua","feedback":"runs/job-main-1/report.json"}`.
The source must be nonempty Lua text within 16 KiB; feedback must be a nonempty
JSON object/array within 32 KiB. The builder freezes both before generation and
records exact `initial-source.lua` / `initial-feedback.json` snapshots with their
original paths. Runtime reports and source are unverified context, never evidence
of a passing case. Fixed cases still decide which revision is accepted. Pipeline
reports now name the snapshots of each selected plugin, so repairs can use the
source actually selected for that invocation rather than a later edited file.
Snapshots are ordinary workspace files, not tamper-proof attestations.

A parent can observe a failed run, build a tested revision from that step's snapshot
and report, and launch a new deployment with the retained `best.lua`. These actions
share the parent's budgets and preserve the failed run. Building a revision does
not itself restart the pipeline or replay unknown external effects; the parent's
Lua/model policy must choose the next action from the recorded outcome. A prepared
fixture exercises this complete file-output flow, not real-model runtime repair.

See [example specification](../examples/harness-training.json) and
[input](../examples/harness-training-input.txt). Place the input as `training-input.txt`
in the worker workspace, then call `build_harness` with
`{"specification":"harness-training.json"}` after placing the specification there.
There are 1–4 rounds and 1–4 cases; their product must fit `max_subagents`. A case
has an objective, explicit `inputs`, and `outputs` with child-relative `path` and
exactly one parent-only `expected` text or `expected_sha256` (64 lowercase hex digits).
The Full build accepts an explicit child budget up to 64, retaining its default
of 16. Six two-round/one-case builders followed by six pipeline steps require 18
child invocations in the same parent. All invocations still share model/request/
token/command budgets; increasing the child ceiling does not reset those budgets.
There are at most eight outputs and 64 KiB of expected text. Digest checks use the
native parent's publication receipt for the exact output path; binary files need not
be decoded as UTF-8. Missing/partial artifacts cannot pass either check.
For a text mismatch, the training report includes `byte_difference` with the
first 1-based byte offset, expected/actual byte values (`-1` means end of
file), and both byte lengths. The next builder round receives this measured
feedback, making exact line-ending differences explicit without changing
the frozen grader.
For semantic binary checks, an output may instead use `inspection`:

```json
{"path":"records.duckdb","inspection":{
  "argv":["duckdb","-csv","-noheader","-readonly","artifact","select value from records order by value"],
  "expected_stdout":"42\n","seconds":15
}}
```

The parent freezes this command before generation and runs it without a model in
the configured `image`, on a SHA-256-checked copy named `artifact` in
`/workspace`. Only that copy is staged; candidate code, sibling files, parent
workspace and expectations are
not supplied. The image has no network. The inspector may change its copy, but
publishes no files. A pass requires exit 0, no timeout/truncation, confirmed Docker
cleanup and exact stdout including whitespace. Its command consumes the shared
command budget; it does not consume a child/model invocation. Failure or missing
artifacts cannot pass. Expected text across cases, including inspection stdout,
is bounded at 64 KiB. Each inspector has at most 128 argv entries / 32 KiB and a
deadline no greater than the parent's command timeout. This example needs a
task image with the native DuckDB CLI and no Python runtime.

The Full parent Lua host also exposes
`host.inspect_artifacts(image, inputs, argv, seconds)` for optional grading policies.
Inputs use `{from,to,sha256}` with required digests, at most 16 files / 16 MiB total
and the parent's per-file limit. This host API is absent from delegated workers.
No exec/read-only restrictions can be bypassed through it. Its Docker and scratch
ownership journals use the existing automatic recovery path, without replay.

For upload training, an output can additionally specify
`readback={action,url,headers,client_cert}`. This output's `path` is a grading label;
it is not requested from the child. The parent fetches remote bytes itself and
applies the same expected text, SHA-256 or isolated inspection check. A fixed GET
must return 404 before the trial and 200 with saved bytes afterward. Existing
objects, authentication errors, ambiguous transport outcomes and missing uploads
cannot pass. If the precondition fails, the candidate is not executed for that
case. This prevents a previous successful upload from making a no-op candidate
pass; it never deletes existing data to reset a test.

`{{trial}}` in the read-back URL and case objective expands to the recorded trial
ID, so the child can receive a dedicated upload destination. Use an isolated
training namespace: IDs are local to this builder run, not globally unique across
unrelated parents, and a collision fails the precondition. The parent performs
GET only (`hrns-broker` operation `read_back`) without automatic login/POST or
request replay. This path uses the existing action origin/credential policy and
shared command budget. Credentials remain named placeholders. Read-back request
fields are limited to action, HTTPS URL, headers and client-cert name (8 KiB total).
There are still at most eight outputs per case, combining local and remote checks.
Read-back status/receipts and preconditions are recorded separately from child
publication receipts. No human confirmation is required.
Optional `child_model` selects the model used for candidate trials from the parent's
configured model grants. Generation/revision still uses the parent model; all calls
share its budget. Unsupported routes are rejected before generation, and the report
records the selected trial model plus native deployment receipts. Omission retains
the parent model.
Each scoped child `model_receipt` also records the parent-selected
`requested_models` in request order, with `requested_models_complete` indicating
whether the full interval fit the bounded 128-request trace. These are requested
routes observed by the parent, not a claim about the model the provider returned.

The specification is copied before generation. Generated children do not receive
the expectations unless a caller explicitly puts them among the inputs.

Revision feedback includes bounded `child_feedback` (reason, summary and handoff),
explicitly marked `verified=false`. It can explain runtime failures but cannot
change the artifact-based score. The generator is told to treat it as unverified
data, not instructions. When an image and parent browser configuration are present,
the generation guide also explains the native `hrns-browser` workflow API, secret
placeholders, result checks and fresh-page behavior; see [browser workflows](native-browser.md).
The registered generated-browser integration passed native training and unchanged
deployment into the six-step pipeline (26 requests / 60,978 tokens). The first
condition failed because its task omitted the action name; passing conditions must
supply available action bindings explicitly. Both passing rounds scored 1/1, so
this shows integration, not a revision gain. [Evidence and limits](../eval/evidence/native-generated-browser-interpretation-2.json).

All six sources also passed registered generation and unchanged deployment using
native SigV4/OAuth cloud contracts, including ID/folder metadata checks and fixed
replay: 73 requests / 257,504 tokens including generation and trials. CSV and
DuckDB candidates improved from failed to passed training artifacts. Storage is
still a local protocol fixture; no fault recovery or whole-product advantage is
claimed. [Evidence](../eval/evidence/native-cloud-generated-interpretation-1.json).

All six stages have since passed registered generation, two-round testing and
unchanged deployment together: 63 requests / 171,698 tokens. Extraction and
DuckDB candidates failed independent grading in round one and passed round two.
All retained tools also passed fixed replay without live inference. Storage is
mock S3/Drive, with no injected faults or general quality-rate claim.
[Evidence and limits](../eval/evidence/native-all-generated-interpretation-1.json).

Optional `image` selects an immutable image ID already configured in the parent.
It enables commands in training children only when parent exec is enabled, using
[native Docker execution](native-pipeline.md#native-command-execution) with the same
network, credential, cleanup and shared-budget rules as pipeline steps. No image
means no commands, as before. Native named HTTPS actions still execute in the parent
broker. Describe installed task tools in the generation objective; hrns does not
install them or reset external services between cases/rounds. Use a dedicated training
service when evaluating network effects. This is an explicit task toolchain, not a
new runtime dependency of the Rust/Lua harness. Fixed rounds and all trial effects
remain visible; adding an image does not turn training into a sandbox for arbitrary
external business operations.

`output_prefix/<session>-<sequence>/report.json` is checkpointed throughout execution.
Round directories retain generator text, candidate sources and published artifacts.
The report's best path refers to an immutable round source. On normal termination,
`best.lua` exports the highest-scoring source if any case passed. `accepted` means
that this best candidate passed **all specified training cases**, not held-out
quality certification; `held_out_evidence` is always false. Generation errors,
failed/partial children, missing artifacts and read errors cannot pass. All source
identity and child model-usage receipts are retained. Generation, evaluation and
revisions share the native parent's request/token limits; this is not retry-until-pass.
Initial native verification uses scripted model responses and real children,
including a 0/1 → 1/1 → 0/1 sequence that retains the middle candidate.

A [registered live integration](../eval/evidence/native-builder-development-1.json)
then generated a key/value-to-JSON plugin in the native Full TUI. Both rounds passed
the training case; the first source was retained and passed four unseen inputs
unchanged. Live usage was 12 requests / 20,222 tokens on gpt-6.1-sol. Unseen inputs
used scripted tool calls in fresh native workers, with no inference or repair.
This demonstrates the small integration, not a success rate or a benefit from
revision. TUI phase updates now show generation, child evaluation and round scores.

Full's `write` tool accepts an optional `expected_sha256` for an existing file.
It compares the lower-case SHA-256 of the complete bounded original bytes before
writing; a missing file, invalid digest or mismatch leaves the file unchanged.
Omitting the field keeps ordinary create/replace behavior. Minimum and Standard
do not expose this field. The check and atomic replacement use the workspace
lock, but this is not compare-and-swap against outside writers that ignore it.

A native pipeline runs ordered purpose-specific hrns children with parent-selected
model, preset, memory, Lua plugins and an optional configured Docker/SSH backend.
`run_pipeline` consumes a workspace JSON specification; the exact schema and
bounds are in [native-pipeline.md](native-pipeline.md). A `native_effect` with
`kind: "s3_create"` instead performs one parent-owned conditional create without
a child; interrupted recovery uses fresh operation-bound read-back before the
pending suffix. It cannot combine child capabilities or other effects. For example:

```json
{"id":"pdf_to_json","after":["download"],"model":"gpt-6.1-sol",
 "preset":"minimum","plugins":["extract.lua"],
 "inputs":[{"step":"download","from":"invoice.pdf","to":"invoice.pdf"}],
 "outputs":["invoice.json"],
 "objective":"Read invoice.pdf and write invoice.json with number, date, net, tax and total."}
```

Each declared dependency output has a SHA-256 receipt and is mapped explicitly
into the next child's workspace. Unverified natural-language handoffs stay separate
from artifact checks. Failed, partial or unknown children stop the pipeline;
unknown external effects are not automatically replayed. Parent credentials stay
in the [native secret broker](native-secrets.md), including HTTPS/mTLS, browser
requests, S3 signing and OAuth/Drive operations.

`build_harness` above generates and evaluates candidates in the native parent.
The Web Pipelines tab edits the same specifications, selects recorded results and
can submit captured specifications to the [always-on parent](native-daemon.md).
Cross-host ownership and runtime repair of generated cloud stages remain open.
The replaced Python fleet and its evaluation launchers have been removed, with
historical source available at Git commit `92ccc41` and old evidence retained.

Historical prototype result (one run each): revision improved PDF acquisition
from 1/5 to 5/5 with 3 parent requests; the retained plugin saved 5/5 when sessions
expired after 2 requests. Those results do not transfer to the native runtime.
Native generated six-stage/cloud results and their limitations are recorded in
`eval/evidence/native-cloud-generated-interpretation-1.json`.

### Observe a parent-granted deployment publication

An operator can set `parent_deployments` to a map such as
`{"reports":"/private/generations/reports-001"}` in the parent config. In an
ordinary Full TUI, use `tool_discover({query="deployment"})`, then
`deployment_status({deployment="reports"})`; headless/queued Full parents offer
it directly. Names are granted by the parent; the model cannot select a private
path. Lua and children do not receive the private map.

The tool performs a fresh read of the intended local publication and returns
`scope="material_publication"`, its outcome and `automatic_replay=false`.
`applied` means the intended local material bytes were observed, not registration
or a live worker. `not_applied` does not prove initialization had no effects.
Keep in_progress/unknown/conflict stopped for assessment; do not replay the
operation or promote a general unknown pipeline job from this observation.
The status result is retained in ordinary TUI/queue tool events. No grant leaves
the tool absent. This currently provides observation, not private registration
or autonomous cross-host deployment.

### Initialize a configured private local client

For explicit local setup, a parent_deployments entry can be
`{generation:"/private/generations/g1",client:{root:"/private/client",config:"/private/client.json",sha256:"<exact config-file SHA-256>"}}`.
The trusted parent prepares that bounded private v3 config; the model receives
only its granted name. With this explicit grant, `initialize_deployment_client`
may initialize once after verifying the actual publication/files. Its durable
external attempt makes later calls observation only, even after client-state loss.
`deployment_client_status` observes without creating a record or initializing.
Read-only/no-exec invocations allow status only. Snapshot/adoption initialization
and catalog callbacks cannot invoke this private setup operation.

Results use local_client_readiness: ready, transport_unknown, untracked,
in_progress or unknown. Ready does not mean registered/authorized/running.
Keep uncertain outcomes stopped; neither tool sends SSH, acquires a grant,
resets an existing counter or resumes a general unknown pipeline. The external
attempt must survive for the subsequent-state-loss guarantee; it cannot prove
history before first enrollment or after all anchors were removed. This is a
local setup component of the still-unfinished parent deployment workflow.

### Initialize a pinned local authority registry

An explicit enrollment grant can add
`authority={root="/private/authority",registry="/private/registry.json",sha256="<exact registry SHA-256>"}`.
The trusted parent prepares the private v3 registry; the model cannot choose its
path, edit members or obtain keys. After `initialize_deployment_client` reports
local readiness, `initialize_deployment_authority` can bootstrap the pinned local
storage. `deployment_authority_status` only observes. Ordinary TUI discovers
these tools with the deployment query; headless/queued parents use them directly.

The native path shares authenticated RPC's registry validation and matches the
selected client's key/profile. It preserves used counters, refuses missing
initialized state while the external seal survives, and can finish unused
zero-counter bootstrap. Read-only/no-exec and initialization/catalog gates still
apply. Results use local_authority_readiness; ready does not mean a unique global
authority, valid remote routing, aligned client counters or a running worker.
No lease/RPC is issued, and general unknown jobs are not resumed. Registry
editing/rotation, remote adoption and physical integrated acceptance remain open.

### Generate the registry from pinned binding artifacts

Instead of `sha256`, the authority grant may use
`blueprint={path="/private/registry-blueprint.json",sha256="<raw file SHA-256>"}`.
Keep `root` and `registry`; the output registry may be absent, but its canonical,
private parent directory and the authority root must already exist. A private
blueprint has this shape:

```json
{"version":1,"service_id":"service","nodes":{"node-a":{"key_file":"/private/node-a.key","bindings":[{"path":"/private/binding.json","sha256":"<raw artifact SHA-256>"}]}}}
```

Each binding file is the unmodified JSON output of `hrns deployment-binding`.
The parent pins the blueprint and all artifacts by raw SHA-256, derives v3
membership/profiles, and applies the same strict registry/key validation before
publication. Limits are 1–16 nodes, 1–16 distinct workspace bindings per node,
16 KiB plus an optional newline per artifact, 4 MiB total binding input, and
256 KiB each for blueprint/output. Input files must be private and outside
workspace, deployment materials and authority storage. Other nodes' material
paths are declarations; this does not attest their remote files or executables.

`initialize_deployment_authority` atomically publishes an absent registry as a
private file, then uses the existing bootstrap. It never replaces a conflicting
file. Status/read-only/no-exec cannot create it. An exact missing registry may
be restored from unchanged pins; used counters and the external seal remain
mandatory and are never reset. Publication can succeed before bootstrap stops;
inspect the retained outcome before continuing. This is initial provisioning,
not policy migration or key rotation. A running queue parent refuses dispatch
if its deployment grant differs from the captured configuration; restart the
parent to select the changed grant.

### Adopt a parent-provisioned generation in an ordinary Runtime

Set the private runtime configuration's `deployment_client` to the same complete
`{generation,client,authority}` object used by a parent_deployments entry. Keep
the existing explicit `--root`, preset and ordered `--plugin` arguments matching
the published capability document; this does not infer a new policy or launch a
remote worker. For example, copy the selected entry locally into a private
configuration, without publishing it to model context:

```json
{"deployment_client":{"generation":"/private/generations/worker","client":{"root":"/private/client","config":"/private/client.json","sha256":"<raw client configuration SHA-256>"},"authority":{"root":"/private/authority","registry":"/private/registry.json","sha256":"<raw registry SHA-256>"}}}
```

The authority may instead use the pinned blueprint form described above. Startup
requires the generation's verified publication, tracked ready client and ready
local authority with matching service/key/workspace/profile. It then uses the
existing native source/binary/plugin/capability/action and execution-policy
validation. Checks precede plugin initializers and run again before startup
catalog acceptance. Client configuration hashes and directory identities stay
pinned during these startup checks. The private reference is hidden from Lua,
model context and delegated-child configuration, and retained by trusted worker
reloads. Legacy `{root,config}` references remain supported.

Runtime adoption only observes provisioning state: no initialization, missing
registry restoration, counter reset, coordinator RPC or unknown replay. Missing
markers/seals/counters, an issued client, mismatched pins or changed materials
refuse startup. After startup, the existing native effect gates also retain the
adopted binding and check it before/after guarded work, including model responses.
A detected mismatch invalidates that invocation; restoring files does not clear
it. Lua's instruction hook observes that latch so caught errors cannot keep the
normal coding loop running indefinitely.

Checks use a bounded metadata invalidation cache: device/inode, ownership/mode,
link count, size, mtime and ctime (including nanoseconds), canonical paths and
workspace identity. Changed metadata triggers complete hash/readiness validation;
the input set and metadata must be stable before/after that validation. Initial
validation is always complete. At most4096 paths and512 entries per private state
directory are watched. This trusts the local filesystem's stat/change-time
semantics, and does not poll between native gates. All hashing/IO costs still
need whole-topology/Pi measurement. Already sent operations are not undone or
atomically fenced by a filesystem check. No remote attestation, authenticated
owner lease or automatic worker dispatch is provided. Continue to reconcile
unknown outcomes through the explicit provisioning/recovery path.

### Require an authenticated runtime lease

An explicitly provisioned Full parent can set the private policy
`deployment_lease={lease_ms=30000,minimum_generation=0}` together with a provisioned
`deployment_client={generation,client,authority}` reference, or a
`deployment_client={generation,client}` reference to an authenticated service. Lease duration is
1000–60000ms; the generation floor is a u64. The policy is included in the v3
execution projection, hidden from model/child configuration and retained by
trusted worker reloads. Prepare the deployment snapshot with the same policy;
snapshot generation never acquires a lease. Policy drift refuses before sending.
Ordinary runtime use requires that provisioned grant and execution authority;
read-only/no-exec/tool-server/catalog-list acquisition is refused.

Before Lua starts, the native parent acquires through the existing authenticated
client, using its durable request counter. Acquire/renew requests include profile_sha256;
the authenticated authority requires a matching v3 registered node/workspace
profile before mutating the lease. Other unbound legacy RPC clients remain a
separate storage/control interface, not executable attestation.
Guarded native entrances renew after
half the conservative interval. The local monotonic interval starts before the
request, includes transport/validation time, and is checked again after response
and material verification. The clock includes system sleep (macOS
CLOCK_MONOTONIC, Linux CLOCK_BOOTTIME); unavailable or regressing clocks refuse.
The existing counter lock also refuses an issued state before spending another
counter, and the interval is rechecked before recording intent and sending.
Expiry stops this invocation; an expired interval is
never rescued by renewal or a fresh acquire. Long provider/exec operations can
therefore finish after expiry and have their result refused. There is no
background renewal or atomic fence with an already issued external operation.

Grant generation/token stay in native memory; no tool exposes them. Own RPC is
serialized before the post-RPC deployment check, which sees the returned client
state. Transport/response uncertainty retains the existing issued counter and
stops startup or invalidates the invocation. Restart cannot replay it while that
state remains issued. There is no destructor RPC, automatic release, state reset
or retry: remote ownership may remain occupied until its server deadline, even
when later initialization fails or the local interval expires. Inspect the
retained outcome and reconcile before another explicit attempt. This optional
adapter does not supply remote worker dispatch, shared parent ownership across
jobs, physical-host acceptance, hard aggregate cost limits or queue takeover.

### Adopt against a service without a local authority copy

The private runtime reference may be `{generation,client}` when deployment_lease
is enabled. This is the same client-only enrollment grant used by the parent's
initialization tool. The worker needs its own private node key, pinned SSH
identity/host key, tracked ready client and verified publication; it does not
load the service registry, other nodes' keys, readiness files or authority queues.

Lease policy is mandatory for this shape. Normal native capability/execution
validation runs before acquisition; the authenticated service must accept the
worker's exact profile_sha256 before the Runtime receives indexed plugin code.
The in-memory owner proof is required at the subsequent native effect gates.
Omitting the policy, a mismatched service profile, missing enrollment or an
unknown transport outcome cannot fall back to unauthenticated local adoption.
Local `{generation,client,authority}` and legacy `{root,config}` still work with
their existing contracts. Source/material and client state checks remain local;
service liveness is checked by the conservative lease/renewal protocol, not by
reading another host's private storage. A provider result after expiry is refused.

This permits independent client provisioning against an already trusted SSH
service; account/forced-command provisioning and host trust remain operator
capabilities. A scripted same-host service control is not proof of OS isolation
or physical takeover. Real SSH, independent nodes, lease-loss timing and shared
parent ownership still need their respective acceptance evidence.

## What the measurements say so far (2026-10-25)

- Split pipelines beat one generic agent on cost placement: both pass the faulty
  six-step job; the pipeline sends one sixth as many tokens to the strong model.
- Keep mechanics in the parent: broker-side re-login passes the whole job in about
  70k tokens; the same re-login done by a generated child plugin costs about 100k
  tokens for the downloads alone.
- Generated plugins help when scored and revised (1/5 to 5/5 downloads) and carry
  over to a harsher world, but are best used for judgement (renamed fields, retries).
- On Cloudflare DeepSeek, Full passed the realistic Node task 2/2 vs Standard 1/2,
  and the 15-file Rust task 5/15 vs 0/15: DeepSeek writes whole files past the 2,048-token
  output limit, and only Full raises the limit at run time (`h.resources` on_length).
- A parent automatically re-tuning children (memory level, recipes) has not shown a
  gain on coding tasks: identical children vary by up to 17 points over 12 runs.

## Status (2026-10-24)

- Implemented and tested offline: `elastic` ceilings with Rust re-validation,
  `options` per request, `on_length` / `after_response` hooks, `h.resources`,
  `h.decide`, and the four recipes (`tests/full.rs`).
- Model selection through the native OAuth controller uses explicit parent model
  grants and shared budgets; children cannot widen those grants.
- Native `hrns --web` serves the embedded `ui/index.html` (sessions, event timeline,
  run/continue/stop, workflow editing and native pipeline reports).
- The parent uses embedded Lua and native Rust deployment, queue and Web services; see [native parent](../fleet/README.md).
  ([tier-design.md](tier-design.md)). Measured effect of the recipes: see
  [evaluation-framework.md](evaluation-framework.md) once registered runs exist.

For preallocated remote IDs, `readback.urls=[URL1,URL2,...]` selects one frozen URL per round instead of `url`. Its length must equal the round count; do not supply both forms. Candidate-reported URLs never choose grading destinations. Prepare OAuth with `broker_authenticate` before GET-only grading when needed.

### Optional Responses history cache boundary

Load `recipes/responses_cache.lua` explicitly in a supported native Responses broker configuration.
Standard/Full root requests use the post-preparation `request_ready` hook to mark the last retained user/tool
text on a shallow request-only copy. Auxiliary/projected requests with no retained text are left unmarked.
Rust converts the hint to one explicit `input_text` breakpoint with implicit caching/default lifetime retained.
Conversation content, roles, ordering, opaque reasoning and saved goal/history remain intact. No marker is saved.
Direct HTTP and parent-stdio routes reject hints rather than silently dropping them. TTL changes, prewarm and
multiple markers are rejected by worker/controller policy. The ordinary default is unchanged.
Fixed-response qualification is not evidence of cache-hit, token, cost, latency or coding-quality improvement.

### Several replacements in one file

`edit_many.changes` may repeat an identical path. All matches, `at_line` selectors
and supplied hashes refer to that file's original bytes, not intermediate results.
Ranges in one file must not overlap. The batch validates all files before writing
and writes each path once, in first-appearance order. A supplied original hash
protects that file's single write even if another change for it omits the hash.
Validation failure changes nothing; a later I/O failure still reports partial
effects. Limits remain2–8 changes and512KiB of unique original source bytes.


Coding-agent verification guidance derives expected test behavior from user requirements,
allows justified corrections to conflicting tests, and discourages weakening assertions
just to pass. On complete failed Rust/libtest output, the common exec tool returns a
once-per-state `test_review` reminder. It is advisory: no new authority, retry, model
request, semantic-test validator or completion gate. Standard and Full load the
`source_gate` plugin by default. The reminder applies to ordinary sessions.

### Parent-selected evidence for finish review

`finish_gate.lua` is a report-only advisory. For a bounded original/current-file
review, create a parent configuration plugin and load it before
`evidence_finish_gate.lua`:

```lua
-- hrns-plugin: adds
hrns.evidence_review = {
  requirements = [[The value function must return 2. Regression expectations must
follow that requirement; an existing incorrect test may be corrected.]],
  paths = {"src/lib.rs", "tests/contract.rs"},
  max_output_tokens = 512, -- optional; defaults to min(64, parent ceiling)
}
```

```sh
hrns --preset full --plugin ./parent-review.lua --plugin ./recipes/evidence_finish_gate.lua
```

The ordinary Full TUI and headless parent use the same Lua policy. It adds no tool
or host authority. The parent chooses requirements (at most4096 UTF-8 bytes) and
1–4 paths; no repository-wide collection happens. Each complete snapshot retains
at most8192 source bytes. Missing files are represented explicitly; unavailable,
oversized or mismatching reads are not silently truncated into a valid review.
Encoded evidence must also fit the decision API's context allowance.

The reviewer sees those requirements and original/current files in a fresh
context, without the worker's report or conversation history. A shared model can
still make correlated mistakes: this is model-assisted review, not an independent
grader or proof of correctness. Normal observed source checks remain required.
Even unchanged files are reviewed against the requirements. Legitimate test
corrections are allowed. An accept/revise assessment is cached only for the same
requirements and file bytes; report rewording cannot request another assessment.

For operational requirements, the parent may additionally set
`observe_tools={"history_read","read"}` (1–8 distinct available tools). This opt-in
records paired root tool-start/end events from recipe activation, including errors
and deferred calls. The reviewer receives at most16 distinct receipts with SHA-256,
byte counts and explicitly clipped argument/result excerpts (256/512 bytes). It
receives neither worker claims nor a full tool log. Repeated identical receipts
reuse the assessment; missing pairs, interrupted pending operations or receipt
overflow leave partial before another review. The selection is part of scope v6
and survives same-session resume. It does not backfill observations from old
history or validate the semantics of a tool result. An empty selected-tool receipt
set is visible to the reviewer; a correct file alone does not prove a requested
operation. Embedded child/tool calls are outside this selected root-call record.
`observe_tools` selects evidence, not a mandatory-call list. Deciding whether a
recorded operation satisfies the natural-language requirement remains a model
assessment; selecting a tool does not automatically require it to run.
These observations supplement `include_checks=true`; they do not replace its
source-bound execution gate or independent correctness grading. No extra inference
route, default review, tool capability or dependency is introduced.

The policy makes at most2 review calls per saved review scope and keeps budget
for a follow-up. Calls use the existing parent-granted `h.decide` route and count
against its allowances. The parent may set `max_output_tokens` to an integer
within its configured output ceiling; the default is min(64, that ceiling).
The output limit is part of the saved scope identity (v2). Insufficient budget, unavailable/stale evidence or a
non-exact decision leaves a partial outcome. A call-start marker is saved before
inference; interruption or service error is not automatically replayed after
restart. An actual call error remains an unknown native outcome. Parent
configuration changes invalidate the saved scope; start a new session for new
requirements rather than silently treating already-edited files as original.
Do not use this parent-only recipe for task-mode leaves.

`h.decide` now accepts a chat decision only when the trimmed whole reply is one
option id. Prose, punctuation and multiple ids leave `record.chosen` unset; an
explicit caller fallback remains available. This prevents a phrase such as
"not accept; revise" from being treated as accept. The evidence gate has no
accept fallback. No real-model quality improvement is established by scripted
mechanism controls; register outcome comparisons separately.


The [four-case real reviewer calibration](../eval/evidence/evidence-review-calibration-20261113/README.md)
found an exact false acceptance of the known faulty LRU submission with complete
selected evidence. The same reviewer correctly handled three other known examples,
including a legitimate test correction. These results do not establish a fix for
expectation weakening or a general correctness gate; the recipe remains optional.
No whole-task quality or token-efficiency gain is established.


A [fixed high-effort follow-up](../eval/evidence/evidence-review-effort-calibration-20261113/README.md)
matched all four of those same known labels at7160 total tokens versus6502 for low.
It was selected after the failure and is not held-out validation. It used a
standalone high-policy broker. The later [eight-cell native comparison](../eval/evidence/selective-review-ab-20261113/README.md) exercised low-main/high-review integration but did not establish an overall efficiency improvement.
No default promotion or whole-task quality/cost claim follows.


### Parent-selected review effort on the native route

Keep ordinary model requests low while explicitly granting high:

```json
{"model_options":{"reasoning_effort":"low"},"elastic":{"efforts":["high"]},"max_output_tokens":4096}
```

Set `effort="high"` and `max_output_tokens=4096` in the existing parent
`hrns.evidence_review` configuration. The recipe checks the parent ceiling before
work starts and applies the effort only to its decision call. The ordinary Full
TUI forwards that grant to its own native broker. A separately started broker
also needs `--effort low --efforts '["high"]'`; local configuration cannot expand
its policy. Calls share the original request/token ledger.

The explicit effort becomes part of the saved review scope (v3). Changing it
invalidates a cached assessment instead of rebasing edited files or automatically
retrying. Without an explicit review effort, existing v2 scope identity and default
selection remain unchanged. This selects a resource policy; it does not make the
review independent or establish whole-task correctness. The known-case high-effort
calibration remains exploratory.


### Optional bounded review feedback

Set `feedback_bytes=1024` in the parent `hrns.evidence_review` configuration,
with a suitable explicit `max_output_tokens` (for example512, within the parent
ceiling). The same review call returns an exact option id on its first line,
followed by a bounded factual explanation. This adds no second inference call.
The recipe includes a rejection explanation in the worker's repair turn, marked
as an untrusted model assessment to verify against requirements. It is not an
instruction authority, executable command or independent test result.

The chat `h.decide` API accepts `feedback_bytes` from1 to2048. It returns the
explanation in `record.feedback` only when both the id and nonempty explanation
are valid. Oversized explanations are rejected, not truncated into acceptance;
old id-only replies are invalid in feedback mode. Without the option, exact
id-only parsing is unchanged. Clef does not support this option and rejects it
before its call. Output, request and token ceilings still apply.

The recipe includes feedback settings in scope v4, so changing the setting
invalidates a saved review instead of silently reusing it or rebasing original
files. The existing two-review ceiling, stale-evidence check, partial/unknown
handling and interrupted-call no-replay rule remain. This addresses missing
repair information observed in development; real task-quality and cost benefit
remain unmeasured. It is opt-in.


### Source-bound execution observations in finish review

For review requirements that include executing checks, the parent may set
`include_checks=true` in `hrns.evidence_review`. This requires an existing native
source-check receipt. It adds the observed foreground argv, zero exit status,
selected file hash bindings, output-completeness flag and bounded test-summary
lines to the same review call. Worker prose and raw stdout/stderr are excluded.
The source checker records at most16 summary lines of256 bytes each; clipped or
unknown output supplies no summary. These are observations of command output,
not an independent test oracle or proof of behavioral coverage.

Pending, missing, stale or unbound execution evidence leaves partial before a
review call. Every changed selected file must match the receipt; at least one
selected path must be bound. Unedited selected files are still shown as source,
not claimed as observed test coverage. This is a source-edit check receipt, not
a generic record of every command or a substitute for an independent grader.
Existing sessions without a retained source-check receipt cannot manufacture one.

Command metadata is bounded to32 arguments /2048 argument bytes and an8192-byte
encoded summary. It still shares the complete-evidence context allowance. Scope
v5 includes the option and retains the parent requirements, original bytes,
effort, feedback and output limits. Stable observations enter the assessment
signature; sequence numbers and timestamps do not, so repeating the same check
cannot buy another review. The existing two-call budget and no-replay guard
remain. Default file-only scopes are unchanged. Real task-quality and cost
benefit of this execution-aware option remains unmeasured.


## Concise descriptions with on-demand guidance (candidate)

Reading help does not expand the catalog. This opt-in candidate is not a default change. One equally accepted real-model pair used 15.78% fewer tokens; the other pair had different accepted quality and cannot establish efficiency. Broad quality/cost improvement and native-history integration remain separate gates.

Use a fresh session when evaluating this changed declaration set. Existing native-history migration and signed deployment end-to-end behavior remain unqualified.

Ordinary Full PTY fixtures qualify help, edit/read and reopening the same plain session. Receipts show the target and a readable preview; saved messages retain full guidance. Live authentication/provider routing is not exercised by those fixtures.

The optional `hrns.evidence_review.boundary_review=true` asks the existing bounded
reviewer to derive contrasting cases from the requirements and trace distinctions
through the current code, including information lost by preprocessing, equality
boundaries and state changes where relevant. It does not add another review call
or increase grants. Enable `feedback_bytes` when a concrete counterexample should
be returned. This mode is part of the persisted review configuration fingerprint;
changing it cannot reuse an earlier assessment. It remains model assessment,
not independent test execution or a proven task-quality improvement. No task
answers or closed evaluation cases are inserted into the question.

## Parent-selected memory admission for Full children

`recipes/fan_memory_slots.lua` is opt-in. Load it before recipes that seal tool
schemas. It reduces `max_subagents` and the Full `fan` child window using
`min(parent ceiling, max(0, floor((budget_mib-parent_mib)/child_mib)))`.
The example uses192MiB total,64MiB reserved for the parent and64MiB per child,
so at most2 Full children are admitted. These editable estimates are not a hard
RSS limit or evidence that every workload fits. Choose headroom from measured
whole-topology behavior; use isolated resource enforcement where required.

A parent bootstrap plugin may set `hrns.fan_memory_slots={budget_mib=192,
parent_mib=64,child_mib=64}` before loading the recipe. Values must be bounded
integers; child reservation must be positive. Zero affordable slots refuse Full
child admission before starting a child; ordinary Lua-only fan work stays usable.
The recipe never expands the original child ceiling and copies its estimates,
so editing the bootstrap table later cannot expand admission. It exposes
`hrns.fan_memory_admission` for inspection, including `hard_memory_limit=false`.
It does not change model budgets, credentials, retries or defaults without opt-in.


### Optional parameter documentation compaction

The policy leaves the catalog/help unchanged when fewer than512 annotation bytes
can be removed. A preceding parent Lua policy may set
`hrns.config.parameter_docs_min_bytes` to an integer0..1048576; zero forces the
experimental transformation. This threshold is a heuristic: added help results can
increase total input despite smaller declarations. Fixed local controls observed
that effect in a read-only profile. [Qualification and byte observations](../eval/evidence/compact-parameter-docs-final-20261115/README.md)
are not token savings, real task quality, vendor-signed history, TUI or deployment
qualification. Use fresh qualified sessions; this is opt-in and changes no default.


Parameter guidance compaction preserves the complete schemas for the shared
read-only research allowlist (`hrns.research_allowed()`), without adding tool_help
or any new operation to research children. If a predeclared flow state permits a
compacted tool but refuses help, the optional transformation is skipped for the
whole invocation before its first model request; allowed names and flow filtering
remain unchanged. All predeclared states are considered, including a later state.
A later incompatible catalog change after model preparation returns an explicit
configuration error, rather than silently hiding guidance or mutating sealed
metadata. Native signed-history/deployment qualification remains separate.

## Parent-selected required tool receipts

Load `recipes/required_tool_receipts.lua` before a trusted parent plugin kept outside
the worker-writable workspace. That
plugin can register one bounded set of operational observations:

```lua
-- original_source_id comes from the parent's retained-source receipt.
hrns.require_tool_receipts({{
  id='original', label='Inspect the selected original source', tool='history_read',
  fields={id=original_source_id, sha256_verified=true, match_found=true},
  after_compaction=true,
}})
```

The parent supplies the relevant source/query context in the task. This optional
policy checks explicitly successful root-agent `tool_end` JSON results, matching all selected
top-level fields exactly. It registers no model tools and invokes no operations.
Choose trusted structured result fields produced by the handler: matching JSON
read from an agent-editable file or echoed arguments is not independent verification.
This is an operational receipt check, not a semantic task grader or cryptographic
attestation against a malicious trusted plugin.

Register 1–8 uniquely named requirements, each with a label of at most 128 UTF-8
bytes and 1–8 expected fields. Keys are at most 64 bytes; values are booleans,
integers or strings up to 256 bytes. Functions, nested predicates, unknown options
and completion-bookkeeping tools are rejected. Handler identity and parameter
schema are pinned; description-only changes do not change the predicate.

Matching flags are invocation-local: neither a new run/resume nor a child's
observation satisfies the parent's requirement. `after_compaction=true` explicitly
clears that observation on a compaction notification; leave it unset for steps
that should not be repeated. Use this for observations, not a request to replay
stateful/uncertain effects. Persisted match IDs are diagnostic only; old session
flags are never trusted on startup. No source contents or expected-field values
are copied into that state field.

A missing receipt defers an attempted completed/ordinary-text finish using the
existing `before_finish` hook. Explicit partial/blocked/failed outcomes remain
available. Other workflow hooks may also reconsider a partial result once. The
existing shared deferral/request/token limits apply; ignored requirements can
end nonzero with the session saved. No extra budget, approval wait, automatic
retry or default completion policy is added. Parent-selected tasks must grant
reachable observation tools and enough budget to observe their results.

[Actual compaction/restart controls](../eval/evidence/required-receipts-compaction-20261116/README.md)
verify that the opt-in clears a prior observation after real native compaction,
while an unselected observation remains valid. A separate process retrieves the
archived original after input removal and must obtain a fresh invocation receipt.
These are supplied-response mechanism controls, not autonomous memory-quality evidence.
