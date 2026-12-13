# Native strict HTTP gateway

This is an explicit operator integration endpoint; ordinary Full startup continues
to use its automatic native Unix broker. Build the native OAuth controller and run:

```sh
cargo build --release --locked --features native-oauth --bin hrns-control
target/release/hrns-control gateway --run-dir /private/gateway-run \
  --auth-dir /private/auth --model MODEL --max-requests 8 --max-tokens 8000
```

Only loopback `127.0.0.1` is bound, on an OS-selected port. The run directory is
private and exclusively locked. Its `http-access.json` contains `base_url`, a fresh
256-bit local capability `token`, `request_profile=hrns-strict-v1` and the delivery
mode. The capability is local gateway access, not an upstream OAuth credential.
Do not copy it into evidence. It is removed on orderly shutdown; a crash may leave
a stale file, and restart creates a different token. SIGINT/SIGTERM stop the service.
Auth and run directories must be separate. No Python product process is involved.

The sole route is `POST /v1/responses`, with exact Host, one `Authorization: Bearer
<token>`, JSON content type and an explicit bounded content length. Ambiguous or
duplicate framing, encodings, Origin, extra routes, duplicate JSON keys and nonfinite
JSON values are rejected before model execution. Headers/body have a total five
second input deadline, headers at most 16 KiB, body at most 1 MiB. One request is
handled per connection. Invalid local requests receive fixed HTTP 400 diagnostics.
The Responses route also rejects `anthropic-version` and `anthropic-beta` headers
before broker admission instead of silently discarding native Messages semantics.
This does not enable `/v1/messages`. Strict parsing retains original JSON bytes
alongside the parsed view for future opaque-wire work; Responses delivery remains
the reconstructed buffered sequence described below.

By default the request goes through the **existing** native strict broker validator and shared
model/effort/verbosity policy, credentials and durable request/token accounting.
Receipts are under `inference/` inside the run directory. Auth failures may consume
request admission budget even when no provider request is made; there is no replay
or separate HTTP budget. Budget exhaustion maps to HTTP 402, missing credentials
to 401, policy rejection to 400, other broker failures to 502. Native credential
redaction and fixed upstream errors remain in effect.

Success is a **buffered client event sequence** reconstructed from the validated
final response. It includes created/item/content/function-argument events and the
unchanged final completed response, with monotonic sequence numbers. Nothing is
sent until the entire provider completion passes native policy/redaction checks.
It is not live token streaming or arbitrary upstream-event relay. Delivery is at
most 8 MiB, at most 128 output items and 128 content parts per message, with a total
five-second output deadline. Text, refusal and function arguments are replayed;
final reasoning items retain their opaque context. Unsupported parts fail closed.

The default request profile remains strict hrns; explicit OpenCode request profiles
are described below. An explicit Codex request/custom-output profile is also
implemented; actual Codex conversation and recovery barriers remain unverified. A native stdio MCP server now exists separately. OpenCode 2.1.1
consumes shared native-serializer fixture bytes and completes a real native MCP
write/tool-result conversation against a synthetic local provider; a registered real-provider native HTTP/MCP task also passes (4 requests / 4,416
tokens). Actual Codex client acceptance, recovery and remaining gateway/executor
migration are separate work.

Offline controls run the actual gateway with an empty private auth directory and
empty PATH: fixed native-policy rejection, missing-auth accounting, budget exhaustion,
capability/framing/JSON bounds, split headers on macOS and access-file cleanup.
A Rust control verifies exact final-output preservation in the completed SSE event.
No provider inference is attempted by these controls.

## Explicit pinned OpenCode request profiles

`--request-profile opencode-mcp-v2` permits only the seven named common MCP
functions (`hrns_eval_read/list/search/write/edit/exec/result_read`).
`--request-profile opencode-native-v1` permits the pinned OpenCode 2.1.1 client
catalog (`glob`, `grep`, `patch`, `read`, `shell`, `skill`, `subagent`, `webfetch`,
`websearch`, `execute`) as client-side functions, not hosted provider tools.
These options also work with native Unix `serve`. Default remains `hrns-strict-v1`;
profile choice cannot be inferred or changed by the request body.

Both profiles pin the configured model/effort, stateless streaming and encrypted
reasoning context. They permit bounded instructions/cache keys, optional low text
verbosity, auto/none tool choice and Boolean parallel-tool setting. Tool definitions
must be named permitted functions with object parameters, without duplicates or
extra definition fields. History rejects embedded tool catalogs, other item types,
foreign namespaces and unapproved function names; accepted values are passed
through without normalization. Additional model grants and medium/high text
verbosity are excluded for these profiles. Selection is part of persisted budget
identity and provider-attempt receipts; a restart cannot reinterpret another
profile's budget.

For `tool_choice=none`, only message/reasoning output is delivered. A completed
provider tool call is blocked after accounting for its actual usage; it does not
receive a successful completion receipt. Since this endpoint buffers completion,
no tool delta is delivered before this check.

The 50 shared OpenCode policy cases match the previous Python validators. Actual
native HTTP controls cover both catalogs, rejection, fixed admission limits and
profile/budget restart separation with empty auth and no provider request. This
ports request validation only: a successful OpenCode client conversation, MCP
transport/server, token streaming, recovery barriers, Codex native profile and
registered real-model comparison remain unverified or unimplemented. The fixed
catalog is not a claim of compatibility with newer client versions.

Use a dedicated native HTTP run directory. A `budget.json` at its root (from an
older gateway or Unix run layout) is rejected rather than silently creating a new
nested budget. Existing native HTTP runs preserve their `inference/budget.json`;
changing profile/policy cannot reset or reinterpret that budget.

## Explicit Codex request and custom-output profile

`--request-profile codex-native-v1` pins model/effort and permits only the
`exec_command`, `write_stdin`, `request_user_input`, `request_user_input_async`
functions, custom `apply_patch`, and `clock` / `multi_agent_v1` namespaces.
These are client-owned tool declarations, not new hrns human-approval behavior.
Bounded client metadata is supported. Foreign tools, embedded catalogs and hidden
server-side history are rejected; accepted history is preserved.

Only this explicit profile admits finalized `custom_tool_call` provider outputs.
Both finalized item snapshots and nonempty completed output arrays are checked.
The buffered delivery reconstructs custom input delta/done events and preserves
the exact final response; default hrns and OpenCode profiles reject custom items.
This is protocol implementation with offline controls, not proof of an actual
Codex client conversation or a real-model Codex acceptance run.

## Explicit evaluation recovery rendezvous

`gateway --request-profile opencode-mcp-v2 --evaluation-recovery-barrier`
enables an evaluator-only, one-shot stop before inference after a paired common
`write`/`edit` call and string result appears in validated history. Optional
`--evaluation-barrier-timeout N` is bounded to 1..900 seconds (default 120).
Normal gateway/Full runs have no rendezvous or approval wait. Other profiles and
Unix `serve` reject this option. Existing barrier/release state rejects startup.

The private run root receives `recovery-barrier.json` with only call ID, arguments
SHA-256 and status. This acknowledgement does not establish a successful mutation;
the evaluator must independently check native session state and artifacts. An
atomic `recovery-release.json` containing exactly `{"action":"discard"}` discards
the parked request with HTTP 409 before Broker accounting/provider dispatch. A
later request can proceed under the same native budget; the gateway never replays
the parked request. Expiry, invalid release and cancellation remain closed. Stop
signals interrupt the rendezvous and remove the access capability. The private
parent run directory must remain outside client/candidate authority.

The OpenCode public development runner now starts this native gateway, including
its explicit recovery option, and reads model/budget/route receipts under
`gateway/inference/` while keeping access and rendezvous files at the run root.
Actual client/runner empty-auth control confirms native accounting, retained failure
and cleanup with no provider attempt. Native HTTP controls verify discard/release,
expiry, cancellation, policy rejection and read-only pass-through. Actual-model
recovery acceptance and the separate native-tool acknowledgement barrier remain
open. The runner still uses the existing external Docker/VM executor paths; this
does not establish complete Python service removal or quality parity.

## Native-tool evaluation acknowledgement tickets

`--request-profile opencode-native-v1 --evaluation-native-recovery-barrier` selects
the separate bounded native-tool hook. It conflicts with the MCP evaluation hook;
normal gateway/Full runs never wait. The same explicit 1..900 second timeout applies.
Up to 128 tickets and 4,096 acknowledged calls are tracked. Ordered paired string
results for `patch`, `shell`, `execute`, `subagent` create a ticket; unchanged
acknowledged history does not create another. Duplicate calls/results, changed
acknowledgements or policy errors close the hook before inference.

Private `native-recovery-N.json` contains ticket/status plus hashes of call ID,
arguments and output, not raw values. Exact `native-recovery-release-N.json` with
`{"ticket":N,"action":"continue"}` forwards that original request to the same
native budget/auth pipeline. `discard` returns409 without accounting/dispatch and
keeps this native hook closed. Invalid release, expiry, cancellation and capacity
exhaustion also stay closed. Startup rejects prior native marker/ticket state;
restart is not durable acknowledgement restoration or a new grant on the old run.

The checkpoint evaluator independently checks native files and owned processes;
an acknowledgement alone does not prove an effect succeeded. Its production
gateway now uses standalone Rust with registered controller hash and nested
inference receipts. Python gateway CLI, old smoke helper and own service tests
are deleted. Legacy transport/auth/processor/executor modules remain unfinished
migration debt. Native HTTP, bound and scripted client controls are recorded in
`eval/evidence/native-ticket-barrier-offline-1/`; no actual provider inference.


## Explicit effort allowances on the strict hrns route

`serve` and `gateway` accept `--efforts '["high"]'` alongside a default
`--effort low`. Only the default and explicitly granted strings are accepted;
summary/verbosity, model, output and request/token constraints remain unchanged.
The allowance is a bounded array (at most8 nonempty strings, at most128 bytes
each, no whitespace/control characters). Empty grants preserve default policy
identity. All choices use the same cumulative ledger, and request receipts record
the actual requested effort. An unsupported upstream effort still fails normally.

The ordinary Full TUI forwards parent-configured `elastic.efforts` to its automatic
broker and includes nonempty allowances in its durable grant identity. Changing
allowances does not silently renew an existing session budget. Non-hrns frozen
request profiles reject effort allowances, preserving their fixed-effort contracts.

## Explicit registered input reservations

`serve` and `gateway` accept optional `--input-token-bound N` for a single
`claude-*` model on the default strict hrns profile. The parent must establish
the complete input bound independently, including cached input, tool/system
overhead and all history. This option freezes the assertion; it does not tokenize
requests or prove it. N must be positive and no larger than `--max-tokens`. Extra
model grants and OpenCode/Codex profiles are excluded. Direct Anthropic API
credentials are required: missing credentials return a fixed auth failure with
no inference reservation and no fallback to the Claude command or ChatGPT plan.

Each admission reserves N plus the client's explicit `max_output_tokens` from
the same cumulative request/token ledger before inference. If the whole amount
does not fit, admission is refused; the output limit is never lowered. Concurrent
requests hold separate full reservations. Complete, consistent input/output/total
usage within both registered limits replaces only its own reservation. The
existing Anthropic converter passes the client's output limit to Messages max_tokens.

Any failed/incomplete/unknown usage or exceeded registered input/output bound
sets a durable `halted` flag and retains at least the full reservation. Complete
observed usage larger than the reservation raises the recorded exposure instead
of hiding the excess. Already admitted requests may settle; they cannot clear
the halt or erase an unknown reservation. New requests receive a fixed budget
error with retryable=false. A reserved admission that fails before forming a
ticket also leaves a sticky halt. On restart, any estimated reservation halts the
run; no automatic replay, refund, reconciliation or new grant occurs. Changing
N or removing the mode conflicts with the saved policy. `resume-usage` affects
the separate auth pause only and does not clear this run's halt.

Budget status reports registered_input_token_bound and halted for this mode.
Provider-attempt receipts identify reservation_mode, input_token_bound and
reservation_tokens. Halt receipts retain fixed failure categories, optional HTTP
status and valid observed token counts; credentials/provider text are excluded.

Default admission remains the prior soft estimate. This optional mode is token
reservation accounting conditioned on a correct parent bound and a provider that
honors max_tokens, not a financial limit or a completed native Claude Code route.
Frozen monetary rates, proof of the input bound, Messages request/header profile
and opaque transport are required separately before a registered paid comparison.
Offline controls cover out-of-order settlement, no-clamp refusal, unknown/shared
halt, post-reservation admission failure, crash/restart, policy identity and
over-bound recording. An actual empty-auth Unix broker control verifies no
fallback or reservation; no real provider call has qualified this mode yet.

## Anthropic effort projection

For claude-* requests, the shared native validator checks an explicit reasoning
object contains only effort and that its string is low/medium/high/xhigh/max.
The usual parent policy/effort allowance still applies independently. Native
Messages conversion copies the exact value to output_config.effort; model and
max_tokens stay unchanged. No model-specific thinking mode, token budget, beta
header or downgrade is invented. Unsupported model/effort combinations still
receive the provider's error; this mapping is not model capability discovery.

reasoning.summary (including auto) is unsupported on this route and now fails
before auth access or reservation, rather than being silently ignored and then
retried as a transport failure. This also applies to Claude-command broker
requests, whose existing effort flag does not implement the summary option.
Default broker requests require explicit effort. The low-level converter can
still convert a request without reasoning for legacy callers; that intentionally
unspecified case is not a matched-effort assertion. OpenAI routes are unchanged.

Offline controls exercise the converter, actual serialized HTTP payload through
the production API send/parse helper against loopback with a synthetic key, and
no auth/budget/network effects for unsupported summary/effort. The production
caller still fixes the official endpoint; no URL override is exposed by CLI,
environment or request. Signed thinking-history round trips, header/provider
acceptance and an actual matched-effort comparison remain separate work.

## Native Anthropic assistant history

The direct API collector retains native text/tool/thinking/redacted_thinking
blocks in `_hrns_anthropic_block` metadata on their corresponding Responses
items. Thinking becomes an opaque reasoning item with empty summary, not visible
assistant text or a fabricated OpenAI encrypted_content. Native strings/unknown
block fields, block order and nonempty initial tool input are retained. Streaming
thinking/signature fragments are assembled without interpretation; active block
indexes, matching delta types, closing blocks and nonempty final signatures are
checked. This is the supported local-tool block profile, not a full arbitrary
Messages/fallback/server-tool parser.

Before delivery, the parent binds each block to the requested model alias and a
rolling prefix digest. The hash includes canonical system/tools and each prior
role/block, excluding API cache_control markers at their structural locations.
Literal fields inside tool input remain part of the digest. Hashing is linear in
prefix content, rather than repeatedly serializing the full history. Model/output
limits and native effort remain separately validated. Prefix hashes detect
incompatible edits; they are not keyed parent attestations, proof of origin or
cryptographic verification of provider signatures. The API remains the verifier.

The Responses adapter and private storage preserve the native metadata. A later
Messages request restores the native blocks, checks their visible tool/text views
agree and refuses reordered/partly omitted or changed-prefix history before auth
and reservation. Retained native history cannot go to another model or direct
Chat Completions HTTP. Same-model parent/broker delegation remains available.
An API key is required to continue native API history: no Claude-command fallback
can silently discard it. Existing credential reflection screening also covers
native text and opaque strings split over blocks; this is not a general covert
encoding detector. Buffered HTTP delivery retains the final native metadata.

For a main-history continuation, Lua retains already-sent tail advice when the
response carries native blocks; separate research/compaction requests cannot
replace the chosen history. Ordinary responses retain existing transient advice
behavior. Dynamic tool/instruction changes or partial history pruning require an
explicit parent memory transition, not an automatically repaired prefix. Native
per-message changes, all compaction/extension combinations, actual provider
signature acceptance and ordinary interactive Full workflows remain unqualified
by these synthetic controls. They do not enable opaque Claude Code Messages
transport or establish a compatibility/performance ranking.

### Native final-response catalog continuity

On a final-response boundary, ordinary policy narrows offered tool schemas to
completion bookkeeping. With retained native history that changes the signed
prefix. Native conversations now keep only the tool definitions already offered
by the caller, while dispatch permits exactly the same computed completion subset.
Workspace calls are refused before argument/hooks/tool execution, even though
their declarations remain. An empty completion subset permits no tool execution.
No caller-excluded tool is restored and the parent capability checks still apply.

The native final restriction is recalculated at each budget preparation; a later
valid budget can resume normal dispatch. Non-native schema behavior is unchanged.
Final guidance explains the declaration/execution distinction. This addresses
the ordinary closing boundary, not arbitrary dynamic tool/flow/capability changes
or signature validation. The actual Full headless scripted-loop evidence retains
the initial fixture-control failure and the subsequent real catalog mismatch; it
is not a model ability, ordinary TUI or multiweek persistence evaluation.

### Explicit parent thinking mode

`serve` and `gateway --anthropic-thinking adaptive|disabled` freeze a parent-owned
mode for a single strict Anthropic model. The parent injects a private transport
field after client validation; callers cannot set that field. Messages serializes
exactly `thinking: {type: MODE}` with no invented manual budget, beta or model
substitution. Unsupported model/effort combinations remain provider errors.
Direct API credentials are required before reservation; CLI fallback is refused.
The durable budget policy compares the mode on restart. Explicit mode also binds
the native prefix, so switching, adding or removing it invalidates retained native
history. Unspecified mode preserves the old digest and outgoing request behavior.
No real provider acceptance or thinking-quality claim follows from local tests.

The [first registered real provider gate](../eval/evidence/native-live-history-20261114/README.md)
now observes a Sonnet4.6/high/adaptive signed thinking/tool-result continuation
accepted by the API. The frozen overall terminal-format check fails despite
correct arithmetic; no retry or score upgrade. This selected two-turn observation
does not qualify Full/TUI, cross-model/account signature behavior or compaction.

[Actual Full headless integration](../eval/evidence/native-live-full-20261114/README.md)
also qualifies one real Sonnet4.6/high/adaptive read/write/read/plan-completion
session with retained signatures and known cache-split usage. This is selected
Full integration evidence, separate from ordinary TUI or general compatibility.

### Explicit Codex common-MCP profile

`serve` / `gateway --request-profile codex-common-mcp-v1` is a separate,
parent-selected profile for the configured Codex0.167.1 common-tool route.
It preserves the native Responses namespace/history/client metadata rather
than translating tool identities. It permits `mcp__hrns_eval.read/write/exec`,
`clock.curr_time/sleep`, MCP resource lookup and the existing user-input helper
declarations. It rejects native exec_command/write_stdin, custom apply_patch,
additional code-tool declarations, collaboration and foreign MCP namespaces.
Nested functions require object parameter schemas, allowed fields and unique
names. Historical function calls are checked against the same named subset.
The existing codex-native-v1/default profiles are unchanged.

This admission profile does not disable tools inside a Codex process. The
separately qualified client catalog/shell configuration and common MCP/executor
capability boundaries are still necessary. Resource/helper interfaces differ
from other harnesses; full authority parity and real provider compatibility
are not established by admitting captured request frames. Selection is durable
budget policy identity and uses existing model/effort/accounting rules.

## Completed-response usage observations and portable refusal shapes

Current native runs append per-request receipts to `inference/receipts.jsonl` as
`{"name":"settlement-N.json","value":{...}}` (and the analogous request,
wire-request, input-layout, completion and provider-error names). References
below to individual filenames identify journal records and older run files.
`budget.json` remains a separate durable budget snapshot. An incomplete journal
tail prevents broker restart rather than silently discarding evidence.

After a validated completed provider response updates the budget, the broker writes
`inference/settlement-N.json` before credential filtering and portable projection.
The versioned receipt contains only bounded recognized canonical usage counters,
request number, cumulative ledger count/estimated flag and a fixed delivery disclaimer.
Missing/malformed counters stay absent; `request_total_known=false` does not release
an unresolved reservation. This receipt is neither `completion-N.json` nor proof
of client delivery. Transport failures, incomplete or invalid completions do not
necessarily produce one. Existing completion/accounting success gates remain.

Portable output refusals add a fixed `shape` taxonomy (block index/type and presence
of recognized extra fields or other fields). Dynamic keys, values, text and tool
arguments are never diagnostics. Diagnostics do not authorize additional forms. The explicitly supported metadata
forms are listed below; opaque-state rejection remains. Historical failures without these observations cannot be diagnosed
retroactively or converted to reconciled successes.

## Portable direct-call and empty-citation metadata

The text-only Pi/Codex/OpenCode profiles accept text blocks with `citations:null`
or `citations:[]` and tool-use blocks with exactly `caller:{"type":"direct"}`.
These represent no citation payload or server-tool dependency. Projection keeps
text/call ID/name/arguments and normal offered-tool/namespace checks; subsequent
Messages reconstruction uses ordinary text/client-tool blocks. Native history
profiles still retain their full native blocks.

Nonempty/malformed citations and every other caller shape (including null, server
callers or an extended direct object) refuse with `nonportable_native_metadata`.
Unknown fields, signatures, thinking and unoffered tools remain refused. Validation
finishes for every block before any native binding is removed.

Basis: [official TextBlock type](https://github.com/anthropics/anthropic-sdk-python/blob/main/src/anthropic/types/text_block.py),
[DirectCaller](https://github.com/anthropics/anthropic-sdk-python/blob/main/src/anthropic/types/direct_caller.py)
and [optional caller in continuation input](https://github.com/anthropics/anthropic-sdk-python/blob/main/src/anthropic/types/tool_use_block_param.py),
checked2026-11-15. These documented forms do not prove what was present in a past
rejected response whose native fields were not retained.

## Pre-provider quota refusal evidence

A validated request rejected because the existing request/token quota is exhausted
now adds an entry to private `inference/admission-refusals.json`, before returning
the same budget error. This does not increment provider admissions or tokens.
Each entry binds the parsed input (before projection) and policy by SHA-256 and
records the ledger and `provider_attempted=false`; it stores no prompt, headers or
credentials. Input encoding is explicitly `serde_json_compact_v1`, not a raw-wire
hash or a universal JSON canonicalization standard.

Storage retains the first 64 entries. The next refusal sets `overflowed=true` and
`observed_at_least=65`; subsequent refusals do not rewrite the saturated record.
Overflow therefore means incomplete evidence. Malformed existing records fail
closed. An unresolved reservation remains halted and never becomes a clean quota
refusal. Other rejection paths are outside this receipt's scope. These receipts
alone establish neither SDK accounting agreement nor task completion; closed
comparison results are not reinterpreted using this new mechanism.

## Content-free serialized input layout

HTTP transports retain `inference/input-layout-N.json` beside the admission and
settlement receipts. The receipt describes the body **after** transport projection
(e.g. Responses to Anthropic Messages), immediately before the HTTP call. Its
stage is `serialized_before_transport_not_delivery`: serialization does not prove
that the provider received, processed or billed the request. The existing
`request-N.json` hash describes the admitted request; it is not substituted for
this transport-body identity.

`serialized_payload_bytes` and `serialized_payload_sha256` describe the exact
serialized body. `canonical_json_bytes` and `canonical_components_bytes` describe
compact JSON serialization: `tools`, `system`, `instructions`, `messages`, `input`
and `framing_and_other` sum to that canonical total. The latter includes JSON keys,
delimiters and remaining options. Messages/input include complete message objects,
not only their text. These are **UTF-8 JSON bytes, not model tokens**. For native
Messages passthrough, whitespace/escaping are preserved on the wire, so the exact
body size/hash may differ from canonical component sizes.

Tool/message/input array counts are included; a missing field counts as zero, but
a present non-array count is null. Routes without this HTTP observation (such as
local commands or an early projection rejection) have no layout receipt, not an
invented zero-byte observation. The transport clears old metadata before another
attempt. No prompt, argument, result, tool name, unknown key or credential value
is copied into this record; only fixed field names, route labels, counts and a
body hash are retained. The serializer counts component bytes without allocating
copies of those components. No extra provider request or dependency is added.

Layout persistence failure stops further admission, but normal provider usage
observation/settlement runs first: known spend is not discarded or relabeled
unknown merely because the additional diagnostic file could not be saved. This
metadata does not change request/token grants, retry rules or delivery acceptance.
