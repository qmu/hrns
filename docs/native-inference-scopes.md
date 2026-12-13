# Native inference scopes, first registered route

This is a parent control-plane API for attributing request/total-token usage to
one finite run. It is used by an optional Full fan adapter, and is not an independent
money wallet. The current `input_token_bound` policy accepts only a single direct
Anthropic strict route through the native Responses facade. Native Messages,
portable/unregistered routes and other models are rejected, without fallback.
Do not infer broader compatibility from the Responses-shaped envelope.

The existing authenticated Unix and HTTP control transports accept:

```json
{"hrns_control":"scope_open","max_requests":4,"max_tokens":100000,"deadline":1800000000}
```

Use a real absolute Unix deadline greater than now and no more than3600s ahead,
and no later than the parent's original goal deadline. The example timestamp
above is illustrative, not a suggested registration. Scope ceilings must fit
the observed remaining original broker limits when opened. Opening is not a
preallocation: scopes share the same original ledger, and every request still
passes global admission. Other callers can exhaust global capacity first.
At most128 scope records are kept; closed IDs remain recorded and cannot reopen.

The reply binds `ledger_id` and a freshly generated `scope.scope_id`. Submit an
unchanged native model body through this envelope:

```json
{"hrns_scope":{"ledger_id":"...","scope_id":"..."},"request":{"model":"claude-...","input":[],"max_output_tokens":32}}
```

The inner request still needs every normal frozen-policy field. Scope metadata
is stripped before provider validation/serialization, not appended to the model
prompt, tool catalogue or native-history prefix. Remaining scope capacity must
cover the registered input bound plus requested output (up to the parent ceiling).
The actual reservation is attributed durably before fallible credential checks;
a later credential/receipt failure cannot turn that admission into unused credit.
A request's native journal carries scope attribution; scope reservation records
also cover failures before provider-attempt logging.

### Opening identity and read-only recovery lookup

A registered strict native broker advertises `scope_opening_lookup=true` in
`budget_status`. Full then generates a fresh random 256-bit `opening_id`, persists
it in its opening intent before sending `scope_open`, and includes it as an
optional fifth control field. It is a non-secret parent correlation ID, not model
input, a credential or a second grant. The broker atomically binds it to exactly
one scope in the original ledger. Legacy four-field opens/registry rows remain
readable and usable; they do not acquire a guessed correlation ID.

A repeated `opening_id` in the same ledger is rejected, even after closure. There
is no retry/reopen operation. Recover the original ID through a separate read:

```json
{"hrns_control":"scope_lookup","ledger_id":"...","opening_id":"..."}
```

Use the exact IDs from the original private intent. `found=true` returns the
original scope row with its bound opening ID, grant, deadline, counters and state.
Validate those bindings before closing that exact scope through `scope_close`.
The lookup itself changes no scope, reservation, budget or lifecycle. Identical
grant/deadline values in another scope cannot change this association. Wrong
ledger, malformed ID or extra control fields are rejected. `found=false` has null
scope and `usage_complete=false`: it is only absence at observation, not proof
that an earlier open cannot still commit, permission to retry, or unused money.
Closed/unknown scopes retain their IDs across restart. A found open/unknown row
is not settlement or permission for parent inference to continue.

Without the advertised capability, Full keeps the legacy protocol and its
unresolved-intent limitation; it does not send a new field and retry on rejection.
The private descendant endpoint never advertises/exposes the opening ID and
refuses `scope_lookup` like all child control operations. Closed receipt matching
also checks the bound opening ID when negotiated. A mismatched opening reply
is not an acknowledged identity: setup does not close the returned scope ID. It
keeps the original intent for exact lookup instead of fencing a possibly foreign scope.

The bounded 128-entry registry accepts old eight-field rows and new nine-field
rows, rejects duplicate/malformed opening IDs on load, and saves correlation with
the scope in one atomic record. Older binaries with the old strict row schema
will refuse extended rows; do not erase the identity field to force a rollback.

Status and closure use the exact original identities:

```json
{"hrns_control":"scope_status","ledger_id":"...","scope_id":"..."}
{"hrns_control":"scope_close","ledger_id":"...","scope_id":"..."}
```

Close fences new admissions immediately. Pending requests yield `closing` and
`usage_complete=false`; known settlement of every original ticket yields `closed`.
The returned `scope.requests/tokens` cover only that scope, excluding interleaved
unrelated callers. Closing zero-use scope is allowed. No global counter difference
is used. `usage_complete=true` covers request and total-token accounting only;
cache/currency breakdowns, task acceptance and external effects remain separate.
The reply explicitly says task acceptance is not assessed.

Unknown/invalid usage keeps reservation or larger observed exposure and halts the
original ledger. Outstanding scope reservations on restart become unknown; no
request is replayed. A closure-persistence failure cannot be acknowledged as
closed in memory. Scope/global metadata storage failures keep the conservative
stop path. Query replies also disclose global_halted: a closed known scope is not
permission to run through an unrelated halted global ledger.

Ledger identity is validated against parent-private state and original policy.
The control endpoint and storage remain trusted parent authority; this API does
not protect against code explicitly allowed to rewrite that parent state, or
prove single ownership across intentionally cloned private ledger directories.
Fan descendants in the optional adapter use a parent-controlled scoped endpoint
instead of receiving unrestricted global control authority. No credentials belong in scope
records, candidates or evidence.

## Optional Full fan adapter

Load `recipes/fan_scoped_broker.lua` as a parent policy before tool interfaces seal.
It requires a registered scoped upstream broker, private Unix IPC outside the
workspace and permission to bind a fresh endpoint. Unsupported routes fail before
fan dispatch; there is no alternate login or model fallback. Defaults remain unchanged.
The native host rejects fan in read-only and task invocations, rejects agent
processes without execution authority or a nonzero original child ceiling, and
caps parallel children by that immutable ceiling even if Lua changes its config.
Disabled tool-server inference and previously uncertain fan usage also refuse
dispatch through this API.

Rust opens the scope and records its exact upstream, ledger, scope, original grant
and deadline in a private `hs-*/scope.json` before accepting child requests. Both
direct fan calls and Full children receive only the dedicated endpoint. Child
control commands and scope overrides are refused; budget queries disclose remaining
allowance without the parent scope IDs. The resolved upstream parent is pinned.
The endpoint bounds frames, simultaneous workers and request/read/write timeouts.

Before `scope_open`, Rust durably publishes a private `scope.json` opening intent
(`kind=hrns_scoped_endpoint_opening_v1`) with the pinned upstream, original ledger,
grant/deadline and null scope ID (plus `opening_id` when negotiated). An acknowledged, validated ID replaces it
atomically with the existing `hrns_scoped_endpoint_v1` record before any endpoint
worker or fan dispatch. If validation/publication fails after a valid identity is
returned, setup attempts exactly one close for that original identity, removes the
socket and returns failure; it does not claim successful closure or release a grant.
The private record is retained even if the close attempt succeeds.

A lost open reply can leave a scope on the broker without returning its ID. The
opening intent then remains as an unresolved control operation, not a closure
receipt or permission to retry `scope_open`. With a negotiated `opening_id`, use
the read-only lookup above against the original ledger. Legacy intents without
that ID require inspection of the original parent-private registry; equal
grant/deadline values alone cannot identify a scope. Do not invent an ID, open a
replacement scope or replay work. Intent/atomic-record failures before the
open RPC dispatch no scope request. Setup failure never starts child inference.
The trusted-parent storage/control boundary and OS cleanup limits still apply.

After successful managed-process exits, the parent fences admissions, drains endpoint
workers and reads the exact closed receipt. Only matching, fully known request/total-token
usage replaces the original fan reservation. Mismatch, unknown usage or unsuccessful
managed exits retain uncertainty and stop later inference. The private recovery record
is retained on that path; recovery must query the original scope without replaying work.
This accounting does not establish task acceptance, external effects or quiescence of
all OS descendants. Parent state/control authority remains trusted.

[Actual CLI qualification](../eval/evidence/native-scoped-fan-20261115/README.md)
uses a supplied scope protocol backend: known closure permits formal parent completion;
a changed ledger identity keeps the parent unknown. The [combined native producer/Full transport checks](../eval/evidence/native-scoped-fan-broker-final-20261115/README.md)
now cover zero-use closure and local authentication failure for direct fan and Full
children. The latter keep the native reservation and halt the parent. [Combined native-ledger/Full supplied-provider controls](../eval/evidence/native-scope-pipeline-v2-run-20261116/README.md) now cover nonzero known scope closure, an interleaved unrelated caller and parent completion, plus missing child usage that retains exposure and stops the parent. Fixed supplied usage is not real provider settlement. [Nonzero cancellation controls](../eval/evidence/native-nonzero-cancel-run-20261116/README.md) now cover settled SIGINT closure, outstanding usage retention/halt and owner SIGKILL with the original scope left open; all tasks remain incomplete and observed managed processes exit. Provider HTTP/authentication, nonzero restart/recovery and full OS cleanup remain open.
This is not accepted real autonomous work, useful multiweek pursuit, complete
financial settlement or100/1000 complete-agent performance.


### Parent-selected model settings

The Full host passes its original Responses model options and output limit to the
fan parent via `--broker-options`. This contains only `max_output_tokens` and
`model_options` (effort, optional reasoning summary and verbosity); credentials are
excluded and unsupported options fail before fan dispatch. Both direct calls and
Full child configuration use the same selected policy. A direct worker may lower
its output limit but cannot raise it. Effort is never inferred from the remote
broker: configure the parent to match its registered policy. Omitting required
settings still fails explicitly. The selection is bound into the fan resume
identity; changing it cannot silently resume an old run.


### Interruption and owner loss

Graceful Full interruption still stops ordinary inference immediately. Its cleanup
can send exactly one `scope_close` for the original ledger/scope despite cancellation,
using a separate two-second transport deadline. This exception cannot open scopes
or send inference and does not retry. An unavailable closure keeps the private
recovery reference and uncertainty. Even a known zero-use close on interruption
does not become successful work or automatic parent continuation.

Full also passes its PID to the native fan's existing parent-loss watchdog. If the
owner is killed without cleanup, the watchdog cancels fan after noticing reparenting
and forces its exit after the existing grace interval. The original scope/reference
remain; no destructor closure is presumed after SIGKILL. Fence/query that exact
scope through the original controller before considering recovery; opening a new
scope or replaying uncertain effects is not recovery.

[Actual native controls](../eval/evidence/native-scoped-fan-interrupt-final-20261115/README.md)
cover local fan work under SIGINT and SIGKILL, observed Full/fan/node exit and a
native broker restart preserving the original zero-use scope. This does not prove
all OS descendants, in-flight provider settlement, Full goal resume or sustained
useful work over days/weeks. The first SIGINT open-scope failure and the observed
SIGKILL survivors before the watchdog connection remain recorded separately.


### Scripted Full continuation qualification

[Actual same-session Full continuation](../eval/evidence/native-scoped-fan-resume-guidance-20261115/README.md)
now covers SIGINT/SIGKILL → broker restart → `--continue`. Missing fan results are
completed with an uncertain tool receipt, never by executing the saved call. The
receipt names `.hrns/fan` as the place to inspect existing native run/intent records,
says absence does not prove no effects, and explicitly withholds inference settlement.
Workspace records cannot replace a private controller receipt. Earlier already-saved
generic interrupted results are not retroactively rewritten.

Supplied responses inspect an effect counter and end formally partial through the
normal partial-finish continuation policy; the counter stays1 and no replacement
fan/scope is opened. Separate direct-fan and Full-child local-auth failures retain
one96-token native reservation across broker and Full restart and stop before any
new model activity. These are mechanism/admission controls with zero provider HTTP;
they do not establish model-selected useful work, real settlement or days/weeks of
goal pursuit. Native goal-owner lifecycle/cumulative-budget qualification remains
separate from ordinary foreground `--continue`.
