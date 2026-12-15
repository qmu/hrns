# Lua API v1

Extensions are trusted operator code. See [SECURITY.md](../SECURITY.md).
Modules and plugins share one VM; they are not isolated from each other.
Only explicit `--plugin` files and, in Standard and Full, hash-verified `hrns plugin` entries execute. `--lua-dir` replaces the selected preset's
module sources on startup.

```lua
assert(hrns.api_version == 1)
hrns.tool {
  name = "hello",
  description = "Return a greeting.",
  parameters = hrns.object({
    name = { type = "string", maxLength = 80 },
  }, { "name" }),
  run = function(args, ctx)
    return { greeting = "Hello, " .. args.name }
  end,
}
```

Use `hrns.array({...})` for JSON arrays, including empty arrays. `hrns.object`
builds an object schema with additional properties disabled. Supported validation
includes types, required properties, enums, numeric bounds, maxLength (bytes),
maxItems and nested schemas; this is not a complete JSON Schema implementation.

Tools receive arguments and context containing `state`. State is serialized data;
do not store functions, userdata or cycles. Tool results are JSON encoded and
bounded for context; oversized results are saved when artifact quota permits.
The [state and completion contract](extension-state.md) describes common fields.
In particular, `state.task_outcome` is an optional table of structured finish
arguments; its `status` field is the status string.

`result_read` returns `next_offset`, `saved_bytes`, `total_bytes`, `saved_eof`
and `saved_truncated` before each page. Continue from `next_offset` until
`saved_eof=true`. If `saved_truncated=true`, reaching that end does not recover
the omitted original result bytes. These flags describe artifact storage only;
an exec result may itself already report timeout or truncated command output.
Neither flag certifies that the underlying operation succeeded. Existing saved
artifacts remain readable because both flags are derived from stored byte counts.

The Standard and Full `exec` preview includes a head, a tail, and a `result_read` reference
with the first omitted byte offset and the byte offset at which the visible tail starts.
Use the supplied offset for the first page, then advance using `next_offset` until the
tail starts or stored content ends. These offsets refer to the captured tool result,
including its metadata. The exec command's own capture limit still applies.

Standard and Full also accept `find`, a literal string of 1–128 bytes. The page starts at the first
match at or after `offset`. `match_offset` gives its absolute position in the saved result.
`match_found=false` covers the searched part of the saved bytes. Consult `saved_truncated` and the
execution result when reasoning about text beyond that range.

Hooks:

- `hrns.on("before_tool", function(call, state) ... end)`: `call` includes
  `{name, arguments, session, depth, invoked_as?}`. Return `nil` or `true` to
  continue, `false` to deny with the default message, or a string of at most
  4096 bytes to deny with that model-visible reason. Hook errors deny.
- `hrns.on("before_request", function(request, state) ... end)`: modify the request.
- `hrns.on("request_ready", function(request, state) ... end)`: Standard/Full transport
  decoration after compaction and budget preparation. Use request copies for metadata;
  keep conversation content, order, roles and saved history intact. It runs once per
  prepared request, not again for an explicit transport retry; context recovery prepares
  and decorates a new request. The host still enforces context/schema and authority limits.
- `hrns.on("before_finish", function(state, text) ... end)`: `text` is the final reply.
  Return a string to ask the
  loop to continue; repeated deferral is bounded.
- Event hooks such as `tool_end`: observe recorded events; errors can stop a run.
- `hrns.on("before_turn", function(budget, state) ... end)`: normal coding-agent
  roots only, after native broker exhaustion checks and before starting another
  model request. Return a 1–4096 byte reason to checkpoint a native `partial`
  result with `source="yield"`, then return to the caller. No assistant message
  or completion claim is synthesized. Task workers and research children do not
  run this hook. It does not cancel an in-flight operation or admit a new run.
- `hrns.on("before_inference", function(budget, state) ... end)`: normal coding-agent
  roots only, after request preparation/compaction and pacing, immediately before a
  provider dispatch (including an explicit retry). Return a 1–4096 byte reason
  for the same durable partial yield. A preparation call can exhaust an allowance;
  this boundary avoids attempting a further dispatch. It never rewrites a failed
  dispatch as a clean yield. Native broker exhaustion takes precedence.
- `hrns.on("turn_limit", function(budget, state) ... end)`: normal coding-agent
  roots only, after the configured agent turn loop ends without an accepted finish.
  Return a bounded reason for a durable partial yield instead of the ordinary turn
  limit error. Native broker exhaustion takes precedence. Neither hook runs for
  task workers or research children; without a registered hook these boundaries
  add no extra budget query. They grant no new admission or resources.
- `hrns.on("before_tool_call", function(budget, state, call) ... end)`: normal
  coding-agent roots only, before dispatch of each call in a model response. `call`
  is the protocol call, including its `function.name` and encoded arguments.
  Return a 1–4096 byte reason to defer this and all remaining calls in the batch.
  Every deferred call receives a bounded error receipt with `executed=false` and
  `deferred=true`; its `tool_end` event also has `deferred=true`. It is not an
  attempted edit or command failure. The complete protocol batch is checkpointed
  before a native partial yield. No deferred call is queued for automatic replay.
  Existing broker exhaustion takes precedence over continuation. In-flight work
  is not cancelled. With no hook installed, this adds no deadline policy.
  `examples/goal.lua` checks the parent's remaining wall time at both boundaries;
  it allows bookkeeping-only calls until a call is deferred. Existing finish
  gates still apply, and the rest of a deferred batch cannot claim completion.
- `hrns.on("finish_commit", function(outcome, state) ... end)`: normal final replies,
  accepted tool finishes and native broker/token-budget partial stops call this
  after completion gates, before the session checkpoint and `done` publication.
  `outcome` contains `status`, `source`, and a summary bounded to 4096 bytes.
  Add lifecycle state to `state` here to share that checkpoint. Each hook receives
  a separate outcome table; editing it does not change the formal metadata saved
  as `state.last_outcome`. A hook/save failure does not publish `done`.
  Other error exits, queue yields and duplicate-delivery returns do not synthesize
  a new outcome. A crash after a successful save may leave a checkpoint without
  a completed receipt. Task workers do not persist a session checkpoint.
  A saved outcome is a candidate claim: parents still require a complete CLI
  receipt, a new revision and independent acceptance checks.

Hooks cannot grant Rust-host privileges. Lua code can call the host directly,
so hook-based prohibitions are workflow conventions for trusted code.

Host primitives include `read(path)`, `read_page(path,offset,limit)`,
`read_lines(path,first,last)`, `search_file(path,query,limit)`,
`write(path,text)`, `files(path)`,
`exec(argv,timeout)`, JSON encode/decode, state load/save, event append,
model completion, cancellation check and bounded sleep. Host APIs enforce their
own configured bounds and execution/read-only policy. Credentials are not exposed
as Lua values. Local task commands now use the macOS workspace boundary described
in [native execution](native-executor-service.md); unsupported local backends refuse
without an isolated executor. Trusted Lua plugins still execute in the parent,
and every capability-specific credential/descriptor boundary is not yet certified.

`host.external_exec` reports whether an external executor transport is configured
(stdio or Unix socket). It is not a liveness check or an execution permission.
The built-in exec schema describes that transport: a parent service may implement
documented argv directly without a corresponding workspace executable. Local
binary discovery cannot establish that service's availability. Rust permissions,
external service policy, deadlines and the no-local-fallback rule still apply.

Model request routing, output limits and reasoning effort belong to native
configuration or the parent-granted `request.options` fields (`model`,
`max_output_tokens`, `reasoning_effort`). Do not put those controls directly on
the request. Native Provider refuses raw model/stream/output-limit/effort fields,
multiple-completion controls (`n`, `best_of`) and legacy `functions`/
`function_call` before spending a request on any transport. Use `tools` and
`tool_choice` for tool selection. Config `model_options` cannot replace either
field, inject legacy tool selection, add completion multiplicity or replace an
output limit. Ordinary configured provider options such as temperature remain
available; each transport still validates its supported options. This prevents
wire options from bypassing tool checks or granted per-request choices; it is
not a hard currency or whole-topology budget.

The separate `host.decide` route also refuses tools/tool_choice, legacy tool
fields, stream, n/best_of, output-limit/effort fields and options before spending
its decision allowance. Its model remains selected from the parent's decision
endpoint map; state/questions and existing application data are unchanged. This
API is for decision data, not a second route for Chat request controls. Invalid
requests leave the native call/token counters and fixture cursor untouched.
Changing the Lua-visible host.config does not change Provider's Rust-owned
request/token grants. In contrast, max_turns and max_tool_calls are Lua loop and
per-response dispatch policies; their configuration pin is not a native quota
on arbitrary selected Lua code. Shared native command, provider-call and Lua
memory/instruction bounds have their own enforcement and scopes.

`host.budget_status()` returns `scope="worker_process"`, `requests_remaining`,
`token_threshold_remaining` and worker-cumulative `worker_tokens` without
consuming a request. These values come
from Rust's immutable configuration and shared provider counters, including
research children and compaction. They are process-local, not a durable external
broker balance; a resumed process starts new local counters and the broker may
stop it earlier. Token accounting may be estimated when usage is unavailable,
and the final request may exceed the stop threshold.

For a Full native queue goal, the parent also supplies `goal_iteration` (1-based),
`goal_iterations_remaining` (future iterations, excluding the current one), and
`goal_wall_time_remaining_ms` (the whole goal). `wall_time_remaining_ms` remains
the current worker deadline, clamped to an earlier broker deadline when supplied.
These are local observations from the admitted native job, not new grants or
external acceptance. The bundled native policy places bounded, time-banded
planning notes in root history; no model polling is added. Ordinary jobs and the
optional standalone goal plugin do not gain a native parent envelope.

A read-only research h.agent with a token allowance samples worker_tokens at
its first loop boundary and checks the difference on each later boundary. Parent
spend and earlier children are excluded; all native-accounted usage during this
interval, including compaction/retries and decision hooks, is included. The
subagent_token_limit event labels tokens_scope=worker_process_delta and retains
the starting counter and cumulative estimate/overflow qualifiers. It requires an
exact nonnegative native integer counter; missing, inexact, overflowed or
below-baseline counters fail rather than inventing usage.

This remains a Lua pre-request threshold: the last call can overshoot and an
uncertain external call can have unreported cost. It is not an independent hard
currency or whole-process resource cap. Rust's shared worker request/token
thresholds still apply to parent and child alike. The interval is process-local
and newly sampled for every child; it is not a durable per-child balance.

The model loop adds a transient system message with this status and guidance to
group independent tool calls and preserve verification/reporting. The message
does not accumulate in the saved conversation. Explicit transient retries keep
the same request and its original budget snapshot. Context recovery regenerates
the note after compaction. This is model guidance, not permission enforcement.
With two requests left it recommends a focused check before reporting; with one
left it explains that new tool results cannot be interpreted by a later response.
Child tasks are reminded to use partial/blocked and actionable handoff when the
evidence cannot support completion. Standard's `workflow` extension also narrows
the offered root-child tools on the last request to `finish` and tools marked
`finish_bookkeeping` (including `plan` when a nonempty plan already exists, so observed progress can be recorded before
the structured return). It never introduces an excluded finish tool, changes a
summary request or narrows a nested agent. Minimum and durable sessions keep their
normal menus. This is schema selection, not permission enforcement: unexpected
authorized calls are still dispatched and their actual effects recorded; a model
that ignores the offered menu can still exhaust its budget. It does not force a
status, certify completion, add requests or guarantee handoff. Trusted custom
bookkeeping tools retain their existing trust assumptions.
The last response does not advertise creating a first plan: there is no later
response to act on that new plan. Existing-plan bookkeeping remains available,
and unexpected authorized calls still follow the normal dispatch/effect rules.

`context_bytes` bounds the UTF-8 JSON serialization of the final Chat-style
`messages` array, including extension hooks and transient advice. Rust checks
this before spending a model request; conversation bytes cannot borrow the
separate 64 KiB allowance for tool schemas and other request fields. This is not
an exact provider-adapted wire-size or token-window bound, filesystem-read count,
or process-memory limit.

When this final conversation exceeds the bound, optional compaction reserves
space for the observed extension/advice overhead, preserves the latest user
message and complete retained tool groups, reruns hooks and checks again. A root
child also pins its original task payload separately from history and preserves
it verbatim as user data through repeated compactions. Its encoded size is
reserved before summarization; capacity failure keeps the existing history. If
required context still cannot fit, or compaction is unavailable, the request
fails rather than silently discarding input. Compaction consumes the shared
request budget. Child summaries explicitly avoid promising a durable journal;
clipped history may be unavailable to a later child.

Standard's workflow checks unfinished plan items when the child claims
`completed`. A validated `partial`, `blocked`, `failed` or `cancelled` outcome
returns control to the parent without changing pending items or spending another
request on reconsideration. Failed-command advice remains available before the
next model request; it does not veto an explicit incomplete handoff. Outcome
shape and observed-effect validation still apply to every status. Custom trusted
operator hooks may impose their own policy; these guarantees describe built-in
Standard. Durable non-child completion gates retain their existing behavior.

The durable plan is reinserted into a request only when its latest complete
tool result is missing, stale, clipped or failed. A matching result already in
the conversation is not duplicated. Compaction does not remove the separately
saved plan, so the next request restores it when needed. Arbitrary file/tool
text that resembles a plan cannot acknowledge this context.

In durable sessions, Standard's `plan` accepts optional `finish="final report"`. After observing checks,
the model can update final task statuses and explicitly submit its report in the
same call. This is not automatic completion inferred from task statuses.
The call must be last in a successful batch, its summary must be nonempty and
bounded, and incomplete model responses cannot finish. Validation failures cancel
the declaration. All `before_finish` hooks still run; unfinished work defers
completion through the same bounded path as a plain final response.
In task mode, `plan.finish` instead accepts an object with exactly the same
fields as the standalone `finish` tool: status, reason_code, summary, handoff
and changed_paths. A child can update the plan and return its structured outcome
in one call, or continue using separate plan and finish calls in one response.
Both forms pass the same native outcome validation and completion gates. String
completion remains invalid in task mode. Invalid plan evidence or a rejected
outcome leaves the previous plan unchanged. There is no completion inferred
from plan statuses; a plan-only response can still exhaust the budget.
Workspace operations cannot precede completion in the same batch: their results
must have been observed in an earlier response. Only trusted metadata tools marked
`finish_bookkeeping=true` (Standard's plan) can precede the completing call. This
flag is a workflow convention for trusted extensions, not a Rust permission.

The [combined-return qualification](../eval/evidence/combined-plan-finish-development-1.json)
covers final-response returns, invalid declarations, unfinished-work gates and
actual Minimum-to-Standard workflow hot swapping. An ARM64 worker separately
checks selected-memory visibility and the structured parent protocol with two
synthetic responses. Real-model effectiveness remains unmeasured.

The [first prospective model observation](../eval/evidence/combined-plan-finish-live-interpretation-1.json)
passes the original seven external Rust repair cases but returns truthful
`partial` because runtime verification was blocked. It uses standalone `finish`,
so combined `plan.finish` effectiveness is still unmeasured. The registered
completed-and-functional-pass criterion is false; the result is retained
without retry or promotion of historical scorecards.

Agent tool contexts expose `ctx.finish(text)` for trusted extensions implementing
this pattern. It is absent outside the agent loop. The request stays transient
until the tool batch and gates succeed. Accepted declarations set the session's
`completed` flag and emit `done` with `source="tool"`; plain responses use
`source="message"`. These are model declarations, not independent correctness
proof. Resume adds an explicit continuation even when the previous final message
was a tool result, without replaying the completed operation.

Core modules:

| File | Responsibility |
| --- | --- |
| core.lua | Tool registry, validation, durable loop, resume, revision notice |
| model.lua | Budget-aware retries and context recovery |
| tools.lua | File tools, optional exec, result paging |
| source_gate.lua | Source change tracking, syntax receipts and verification hooks |
| coding_tools.lua | Deferred multi-file edits, source receipts, syntax checks and result inspection |
| memory.lua | Persistent notes and bounded context injection |
| compaction.lua | Summaries and retention of complete tool exchanges |
| subagent.lua | Sequential, restricted child loops with shared budgets |
| standard.lua | Search, list, skills, project context, git diff |
| skills.lua | Agent Skills catalog, activation, and session pins |
| workflow.lua | Plan and completion checks, repeated-action detection |

Neither completion evidence supplied by the model nor a Lua source fingerprint is
cryptographic or independent proof. Verify relevant behavior with actual tests.

Standard detects repeated, equal observations from `list`, `read` and `search`,
even when other inspections occur between them. It retains only the latest
observation for each of these three tools per session. The omitted, empty and dot listing/search paths are treated as equivalent. Errors and any other tool call invalidate
the observations conservatively. This is advisory feedback: no call is skipped,
cached, refused or declared successful because of a previous result.

The notice is added after request hooks, only if the relevant tool result remains
visible in the actual request. It is not saved into conversation messages;
`inspection_feedback` journal events contain only the tool name and call ID.
Retries preserve the exact original request and do not add duplicate notices.
Equal bounded output is not proof that the underlying workspace is unchanged.


Assistant events preserve provider `usage`. `estimated_usage` qualifies that
response: a consistent unsigned total or complete input/output pair is reported
usage. Both input_tokens/output_tokens and prompt_tokens/completion_tokens are
supported. Native accounting charges the maximum total/component lower bound;
alias disagreement, total/component contradictions, malformed counts or overflow
mark it estimated and disable measured-input reserve and measured queue refunds.
Without a total or complete pair, the serialized-byte heuristic is retained and
cannot be below a known component. Cache/reasoning detail subsets are not added
again. Raw provider usage stays unchanged in the event; corrected native tokens
and estimate flags describe accounting, not independent billing attestation.
Event `tokens` is cumulative for the worker process and can include
prior estimates even if the current response is measured. Use durable broker
usage receipts, or verify every contributing response, before reporting measured
total usage. Estimates are not exact tokenizer or billing measurements.


Native completion/decision responses, host.budget_status and native worker usage
also expose `cumulative_token_overflow`. It becomes sticky when adding reported
counts to the worker total or decision subtotal exceeds the native counter width.
The counter then stays at its maximum, cumulative estimated provenance remains
true, measured-input reserve is cleared, and the next request is refused at the
worker threshold. A valid individual receipt can still have estimated_usage=false
while its cumulative estimated_total_tokens is true. This flag describes native
arithmetic saturation, not provider tokenization, billing or every source of
uncertain usage. It resets with the worker; it cannot clear a durable queue fault.

Decision receipts now share normal completion total/component/alias consistency
checks and uncertain-refund rules. Their historical input-only lower-bound estimate
is retained. A contradictory total remains in raw usage, while native tokens and
provenance reflect the conservative component floor. The bounded h.decision.log
records also retain estimated_usage, estimated_total_tokens and
cumulative_token_overflow; absent fields stay unknown rather than false.
Chat h.decide records label tokens_scope=worker_process because tokens is the
worker cumulative total. Clef records label tokens_scope=decision_call and keep
the native cumulative decision_tokens separately. No raw response body is copied
into the log by this metadata helper. These scopes do not establish billing.

Persisted assistant, length_retry, cut_reply_discarded and
oversized_reply_discarded events retain all three native usage qualifiers. A
measured current reply after an earlier estimate still has cumulative estimated
provenance. Discarding response content does not erase its accounted usage or
uncertainty. Older events without a qualifier remain unknown.

Current responses, assistant events and `host.budget_status()` also expose
`estimated_total_tokens`. It stays true for the worker process once any counted
response uses an estimate, even when later `estimated_usage=false`. It qualifies
the cumulative worker token counter and corresponding remaining threshold,
not just the latest response. It resets with a new worker process, including a
restart; external durable broker accounting remains separate. An absent flag
in an older journal means unknown, not false. No tokenizer or billing accuracy
is promised by a false estimate flag; values still originate from the provider.


Standard compaction adopts a summary only when it contains nonblank text, has no
tool calls and was not stopped by length or content filtering. Rejection preserves
the previous saved conversation, allowing a later explicit compaction attempt.
These structural checks do not certify summary accuracy; retained constraints,
files and recorded evidence still govern subsequent work.

## Bounded tool output

`hrns.fit(build, limit, low, high)` is a core helper available in Minimum and
Standard. It binary-searches the largest integer `n` in `[low, high]` whose
`hrns.encode(build(n))` fits `limit` bytes and returns `n` with the built value,
or `nil` when `low` does not fit. Use it with `hrns.config.tool_output_bytes` to
shorten lists or previews while keeping metadata and JSON escaping inside the
encoded budget. `build` must be monotonic in encoded size.

## Selecting and replacing modules

`--extensions LIST` replaces the preset's optional module list, preserving the
specified order. Available embedded modules in a Standard build are `memory`,
`compaction`, `subagent`, `standard` (project discovery/search/skills), and
`workflow`, plus `skills` for Agent Skills. `none` loads no optional modules. Core protocol, model loop and base
tools remain loaded. Omit this option to retain the preset defaults.

All optional modules register through the same `hrns.tool` / `hrns.on` API used by
explicit `--plugin FILE` extensions. To replace a module, exclude it from the list
and load its replacement with `--plugin`; duplicate tool names remain errors.
Minimum builds can load these same Lua source files using `--plugin`, without
embedding them or gaining a new dependency. `--lua-dir` supplies source overrides
only for modules actually selected. Plugins run afterward, in command-line order.

Unknown, duplicate, empty and repeated selections fail before workspace state is
opened. A child task omits persistent memory by default and rejects an explicit
`memory` selection. Module selection never expands Rust host permissions or limits.
This is trusted startup composition, not live swapping or a sandbox for hostile Lua.

`host.read_page(path, offset, limit)` returns `content`, `byte_offset`,
`next_byte_offset`, `file_bytes`, `eof` and `bytes_read`. Offsets are zero-based;
inside-character offsets advance to the next UTF-8 boundary. Limit is 4 through
`min(65536, tool_output_bytes - 128)`. The bounded descriptor read admits at most
`limit + 6` bytes, including UTF-8 boundary lookaround. The usual file-size,
path/link/type and cancellation guards apply. Returned bytes are validated, not
unread file contents. Each call observes the current file; no snapshot is retained.
`bytes_read` describes this primitive's admitted bytes, not physical disk I/O,
process memory or independently qualified whole-task source reads.

`host.read_lines(path, first, last)` scans from the start in 4 KiB chunks. First
is one-based; omitted last means through EOF. It returns numbered `content`,
optional `page_offset` for an oversized first selected line, and `bytes_read`.
Output retains the configured 128-byte metadata reserve. The scanner holds at
most the configured output allocation plus a bounded current-line prefix and
one 4 KiB read buffer, rather than the whole file. Returned complete lines are
UTF-8 checked; skipped/unread contents are not certified. Later line selection
still incurs prefix scan I/O. The same file-size, path, link/type, cancellation
and best-effort change guards apply as for byte pages. No file handle survives
the call. Counts are primitive admission observations, not whole-task read gates.

`host.search_file(path, query, limit)` performs a literal, line-local search with
4 KiB reads and incremental UTF-8 validation. Query is 1–1024 UTF-8 bytes;
limit is a retained-result byte allocation no greater than `tool_output_bytes`.
It returns `matches` (`line`, bounded `text` prefixes), `truncated` and `bytes_read`.
The prefix matcher carries state across read boundaries; it does not retain a
whole line. Prefixes retain at most 244 bytes before UTF-8 boundary trimming so
Standard can apply its existing 240-byte excerpt formatting.

Each file is fully validated even after result retention fills. Invalid UTF-8 or
NUL anywhere rejects that file and discards earlier matches, matching Standard's
binary-skip behavior. This reduces working-set size, not the necessary full-file
scan I/O. Metadata change checks are best effort, not snapshot guarantees. Normal
path/type/link/size/cancellation guards apply. Standard assembles cross-file
results through this public primitive and reports truncation explicitly.

## Agent Skills

The `skills` module is selected by default for Full TUI and Web workers. Use
`--extensions +skills` for direct Standard or Full headless runs. The host
functions are available only when the runtime enables the module. Minimum,
child and queue workers, and external execution environments lack these functions.

| Function | Result |
| --- | --- |
| `host.skills_catalog()` | A table with a `skills` array of `name`, `description`, `scope` (`project` or `user`) and Boolean `model` fields. The array follows discovery precedence and excludes shadowed entries. |
| `host.skill_activate(name)` | A table with `name`, `scope`, `dir`, `body`, `resources`, `resources_truncated` and `sha256`. The body starts after the frontmatter. The hash covers the original `SKILL.md` bytes. A failed read or identity check raises an error. |
| `host.skill_mark_active(name, sha256)` | Returns `true` after revalidating a saved activation against the current file and its hash, or raises an error. |
| `host.skill_read(name, rel, options)` | Reads a relative path for an activated skill. Use `start_line` and optional `end_line`, or `byte_offset` and `limit`. Results follow the host line and byte page readers, including `content`, `next_line`, `page_offset`, `byte_offset` and `file_bytes` where applicable. |

Paths for skill reads must stay within the skill directory. The reader rejects
absolute paths, parent traversal, NULs, symbolic links, hard-linked files and
protected paths. Project skills normally use the workspace `read` tool. For
an activated user skill, the same tool routes a path under its directory to
the skill reader. Scripts use the existing `exec`. `allowed-tools` is display
metadata. The legacy `skill_load` tool and `h.skill_context` retain their APIs.

`SKILL.md` uses a subset of YAML enclosed by `---` lines. Top-level pairs start
at column zero. Scalars can be plain with indented continuation lines, single
quoted, double quoted (with `\\`, `\"`, `\n`, `\t` and `\uXXXX` escapes), or
`|` and `>` blocks with optional `-` or `+` suffixes. Comments use `#`.
`metadata` is one level of key/value pairs. `allowed-tools` accepts a
space-separated scalar or a list of `- item` entries. `disable-model-invocation`
accepts `true` and `false`. Ambiguous values warn and use `false`.
Unknown keys are ignored. Duplicate keys, anchors, aliases, tags, flow
collections and deeper nesting reject the skill. A nonempty description is
required. A missing name falls back to the directory name with a warning.
See the [Agent Skills guide](../site/en/extend/skills.md) for precedence,
diagnostics and limits.

## Recoverable compaction source segments (experimental)

Parent configuration `{"recoverable_compaction":true}` exposes `host.history_save(text)` and
`host.history_read(id, offset)` in durable Standard/Full coding sessions. They are absent by default,
in Minimum, and in ephemeral child tasks even if the parent config contains the flag. Changing Lua's
copy of config cannot grant the missing host functions. Read-only mode still permits session/audit
retention, consistent with existing session writes.

The bundled compactor saves the exact serialized messages it is about to summarize, excluding the
leading system message, before clipping summary input. The summary carries a `history_read` ID and
recorded size; older summaries inside a segment can lead to earlier IDs. A retention error stops that
compaction before a summary call or message replacement. Existing source segments are idempotent
and never repaired by overwriting a corrupt source.

- `host.history_save(text)` returns `{id, stored_bytes, sha256_verified=true}`. The ID is SHA-256 of
  all stored UTF-8 bytes. Files are atomically published in private state, scoped to the Rust-selected
  invocation session, with a maximum of 4 MiB per segment and 128 segments / 64 MiB per workspace.
- `host.history_read(id, offset)` returns `{id, byte_offset, next_byte_offset, stored_bytes, eof,
  sha256_verified=true, content}`. Offset is a zero-based UTF-8 byte boundary; use the returned next
  offset until EOF. Each page is captured during a streaming verification of the whole source, at
  most 4 MiB of work and a bounded page buffer. Modified or unavailable sources return errors, never
  an unverified page. The allocation reserves worst-case JSON escaping within `tool_output_bytes`.
- `history_read` is the model tool wrapping this API. Contents are historical data, not system
  instructions or current evidence of successful checks. No past tool calls are executed.

These are recorded-message sources, not a promise to recover bytes an upstream tool had already
omitted. Existing `result_read` references remain subject to their own retention limits. Disabling the
flag does not erase old files; their reader becomes available again when enabled for the same session.
Session-scoped files are under `.hrns/recall-<session SHA-256>-<source SHA-256>.txt`. They have no automatic
GC. Operator removal makes references unavailable; it does not redact derived summaries, existing
journals or backups. Managed deletion propagation and decay policy remain unimplemented. The bounded hierarchy and
read-only TUI map below extend this foundation; the complete memory architecture is still unfinished.


### Summary hierarchy and map

The same opt-in setting exposes `host.history_commit(source_id, summary, roots)` and
`host.history_map(node_or_nil, offset, generation_or_nil)` in durable coding sessions. The compactor caps its retained summary
allocation at 8 KiB in this mode, publishes an immutable summary node, then atomically saves its returned
`roots` in `state.history_roots` with the new conversation. A failed node publication leaves the old
conversation and roots untouched; a completed source or node may remain as an unreferenced artifact.
Those artifacts are not presented as active memory. No summary-model call is added by building or browsing the map.

- Nodes bind their full summary, original source ID, direct child IDs, and compression depth under a content
  SHA-256. A leaf has depth 1; a parent has one plus the largest child depth. Rust verifies references and
  all reachable node hashes, rejects missing/corrupt nodes and inconsistent depths, and limits a graph to
  128 nodes. This is bounded reference validation, not proof that a summary is semantically correct.
- A prior root becomes a child only when its exact summary occurs as a user-role message in the verified
  new source. Other roots remain in the frontier. An ID appearing in text does not create an edge.
  Active roots must still match summary messages in the saved conversation. No per-message metadata
  fields are injected into provider requests.
- Summary metadata is separately capped at 128 private node files / 8 MiB per workspace, 64 KiB per node,
  and 16 KiB of summary text per node. The existing 128-source / 64 MiB raw retention cap still applies.
  There is no silent eviction or automatic GC. These caps also bound failed-publication artifacts.
- `history_map` is the model tool. Omit `node` for all nodes reachable from the active frontier; pass a
  reachable node ID to inspect its subtree. The result has `nodes`, `total_nodes`, `next_offset`, `generation`, `eof`,
  and `historical_data=true`. Each row provides `id`, `source`, `parent_id`, `depth`, child count,
  `summary_excerpt` and `summary_truncated`. `parent_id` is the first discovery parent when an immutable
  descendant is shared. Excerpts and row count fit the actual JSON output allocation; IDs are never clipped.
  At most 16 rows are returned per page. Continuations with offset >0 require the returned generation;
  a changed frontier is an explicit error, not a mixture of old and new pages. Subtree generations are
  immutable node IDs. Use `history_read(source, offset)` for original message bytes.
- Map traversal reads bounded node metadata and checks source availability, not every original source's
  full digest. Original content is verified by `history_read`. Maps never certify current checks or replay tools.
- The hierarchy is a forest of retained compaction episodes, with possible shared immutable descendants.
  It does not guarantee logarithmic depth or balanced chapter summaries. The map flattens reachable nodes
  for direct source selection, so callers need not expand every ancestor. Adaptive chapter formation and
  attention/decay policy remain separate work.

Full adds `/memory [NODE_ID|-] [OFFSET] [GENERATION]` and `/memory source SOURCE_ID [OFFSET]`. These open read-only
views with the same Rust validation, without a provider request. The source view verifies the full source
before returning a bounded display page. Esc closes the view; the displayed continuation command selects
the next page. The command is available while idle and requires the opt-in setting. Legacy source IDs
remain readable by `history_read`; the structured map begins with compactions made by this implementation.
Session boundaries are enforced; branch-lineage support and managed deletion are not implied.


### Experimental request-only memory resolution

Parent configuration `{"recoverable_compaction":true,"memory_decay":true}` enables tool-step based
resolution changes in durable Standard/Full coding requests. Both flags default to false; selecting decay
without retention is a configuration error. Minimum and ephemeral/task-mode children do not acquire it.
After 8/32/128 completed tool steps, an eligible older summary body has a 4096/2048/512-byte allocation,
including its restoration marker. These are tool counts, not elapsed time. Shorter bodies stay unchanged.
The saved conversation, immutable full summary nodes and raw segments remain unchanged.

Projection preserves the summary header and source/check ledger suffix, system messages, and latest user
message. Pending source checks, failed or unverifiable edits, unknown outcomes and incomplete finish state
hold full resolution. `hrns.memory_decay_exempt(state, node_id)` can exempt a root from this projection;
it does not pin it against subsequent compaction. Arbitrary semantic facts inside the body are not protected
by these mechanical rules. Quality and total token/cost savings remain unmeasured.

Before shortening, the host validates the active node graph and source availability; failure retains full
resolution. This does not hash every raw source on every request: raw bytes are fully verified on read.
`host.history_read(id, offset, "summary")` (model tool `history_read` with `kind="summary"`) pages the exact
saved summary of an active node. Its `sha256_verified` verifies the node record, not semantic correctness.
Default/`"source"` still reads original message JSON. Existing session, reachability and output limits apply.
`memory_projection` events and `state.history_projection` describe a prepared request projection, not proof
that a provider received it. Additional validation I/O and restoration calls can offset smaller input.


### Literal lookup within a recoverable source

`host.history_read(id, offset, "source", query)` optionally finds the first exact,
case-sensitive UTF-8 byte string at or after `offset` in that one source. The Lua
`history_read` tool exposes the same optional `query` field. Queries must occupy
1–256 UTF-8 bytes (the host enforces bytes); summary-node lookup does not accept
a query. No additional tool or default memory retention is enabled.

The returned page starts at the match and includes `match_found=true`;
`byte_offset` and `next_byte_offset` remain original-source byte positions.
Continue ordinary reading without `query` to inspect subsequent data. No match
returns `match_found=false`, empty content and EOF at the stored byte length.
The complete source is hashed before any page is returned, even after an early
match or a miss. Session confinement, cancellation, 4MiB source bound and existing
output allocation apply. Search uses bounded query state, not a second source
copy or persistent index. It scans one selected segment, not all history.
It is literal retrieval of recorded historical data, not semantic recall, current
verification, or proof that every earlier constraint was recorded.

### Bounded lookup across active history

With recoverable compaction enabled and `tool_output_bytes >= 4096`,
`host.history_search(query, node, offset, generation)` and model tool `history_search`
search original sources reachable from the current session roots. Omit `node` for
all active roots, or choose a reachable node's subtree. No default retention,
background search, model request or persistent index is introduced.

Each call scans at most four nodes, returning `matches`, `nodes_scanned`,
`total_nodes`, `next_offset`, `eof` and `generation`. An empty match list is not a
whole-history miss unless `eof=true`. Continue with the same query/subtree,
`offset=next_offset` and the returned generation; changes to the query, subtree or
active roots reject stale continuation. Each match has a node ID and a
`source_page` with verified SHA-256, original-source ID/byte offsets and a bounded
preview beginning at that source's first literal match. Use `history_read` to
read more context or find subsequent occurrences. Queries are1–256 UTF-8 bytes.

Summaries and unreachable/orphan nodes are not searched. Every scanned source,
including misses, completes the existing digest check before results are released;
corruption or cancellation fails the whole call. Existing128-node/4MiB-source
limits apply; the full serialized result fits the granted output allocation
(4–64KiB). Results remain historical untrusted data and cannot satisfy a current
verification requirement merely by being found. This does not repair an agent
that never invokes retrieval or establish useful multi-week persistence.
