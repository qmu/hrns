# Full-parent fan continuation: unsettled child accounting

The [actual memory-policy integration](../eval/evidence/fan-memory-native-integration-20261115/)
exercises native Full parent -> fan tool -> four actual Full children. Each child
reads its unique input, executes sorting and formally completes; the configured
memory estimate reduces an original eight-child ceiling to two. These operation
and admission gates pass, but the parent returns unknown before its next model
request. This is not an accepted integrated parent workflow.

The supplied Unix Responses broker is an evaluation fixture, not a native Rust
financial ledger. Its twelve response usages are known to the fixture only.
Native fan correctly reports direct requests/tokens separately, child-observed
usage and usage_complete=false. Runtime::run_fan passes that trusted incomplete
receipt to Provider::account_fan. Parent accounting conservatively retains the
fan grant; the original full-budget case then exhausted the parent's allowance.
A child-writable summary cannot settle this liability, even if every artifact is
correct and a controller fixture knows the expected twelve requests.

The new guard explicitly stops both main and decision inference whenever fan
accounting is uncertain, even when a smaller fan subgrant leaves numeric headroom.
It exposes fan_inference_halted alongside existing uncertainty and emits a fixed
cause. It never restores allowance or turns incomplete receipts into acceptance.
The original full-workflow failure remains; a new regression verifies the known
limitation, native child/admission gates, unknown parent outcome and no replay.

## Required product integration

A future complete parent workflow needs a broker-owned, fan-specific admission
scope. It must not infer settlement from global before/after counters: concurrent
unrelated callers and outstanding requests make that attribution ambiguous.
A socket-path match alone also does not establish ledger identity across restart.

1. Native Rust parent requests one finite scope within its original grant, model,
   route and absolute deadline before launching a fan. The controller persists
   ledger/scope/grant identity, request/token reservations and lifecycle outside
   the candidate mount. No credential is placed in a scope capability.
2. Both direct fan calls and Full descendants use the scoped parent endpoint.
   The scope shares the original global admission limits and never confers a
   second grant. Unsupported native clients/routes fail explicitly, without
   independent login or alternate-model fallback.
3. Parent stop/drain establishes that no new scoped request or child can be
   admitted before closing. Pending, unknown, malformed or over-reservation usage
   keeps the relevant exposure and halts automatic continuation. Owner loss must
   not create a new scope or replay a request merely to recover a receipt.
4. A bounded native receipt is returned only over the trusted parent channel and
   binds exact ledger, scope, original grant and closure. It distinguishes known
   provider usage from reservations and cached-input splits. The ordinary
   workspace results remain untrusted for accounting. Parent-owned global
   counters and worker/fan local observations must not double-charge or refund
   the same request.
5. Only a matching fully settled receipt can replace uncertainty for that scope;
   it does not grade the task or prove external effects. Correct artifacts,
   native completion, original authority, remaining budget and cleanup remain
   separate conditions for the parent's next action.

Qualification must include interleaved unrelated callers, scope/grant mismatches,
owner/broker restart and reused socket paths, stale/forged child summaries, pending
requests, unknown usage, oversized usage, cancellation, incomplete cleanup and
rejected scopes with zero provider admissions. A fresh bounded real-model trial
requires a pushed registration after deterministic native qualification and after
the external route is available. No old paid or fixture outcome is regraded.
This scope integration is unfinished; the memory-estimate recipe is not a
substitute for it or for hard RAM enforcement, accepted real serial/parallel work,
100/1000-agent scaling or useful multiweek goal pursuit.

## First native prerequisite: ledger observation

The native budget query now includes a non-secret durable ledger_id,
in_flight_requests and observed_settlement_state (settled/in_flight/unknown).
Identity is stored with the budget owner and bound to the exact frozen policy;
restart keeps it, replacement creates another, and a malformed/policy-mismatched
identity refuses startup. Moving the socket does not define ledger identity.
Existing old budgets without an identity receive a fresh ID on first upgrade;
that is not proof of continuity with an earlier untagged observation. Keep the
identity file with the budget when preserving a ledger.

This is a global counter observation, not a scope, an admission fence or a closure
receipt. Settled means the current request/token ledger has no live outstanding
requests and no estimated/halted usage at that instant; it proves neither task
acceptance nor complete cache/money accounting. Another caller can immediately
admit work. No fan grant is released, no unknown flag cleared and no parent
continuation enabled from this query. Scope-specific authority/drain/receipt
integration described above remains unfinished. Legacy replies lacking the new
bundle are readable but cannot establish this observation capability.

## First scoped control-plane implementation

[Native inference scopes](native-inference-scopes.md) now attribute registered
strict direct-Anthropic requests and total-token reservations to parent-owned
finite scopes, fence new admissions before drain and retain unknown exposure.
Interleaved unrelated requests do not enter a scope's counters. An opt-in Full adapter now supplies a restricted descendant endpoint and exact
original-grant reconciliation; see [the adapter contract](native-inference-scopes.md#optional-full-fan-adapter).
Its actual CLI qualification uses a supplied scope protocol backend. [Combined native ledger/Full supplied-provider qualification](../eval/evidence/native-scope-pipeline-v2-run-20261116/README.md) now demonstrates known nonzero scope closure and parent completion, while missing usage keeps the parent incomplete and native exposure retained. Real provider HTTP/authentication/settlement qualification remains open. Default legacy
fan uncertainty is still retained.
