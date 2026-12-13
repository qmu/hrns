# Native OpenCode handoff reference preparation

The original suite still has five qualified historical native references. This
work adds a prerequisite for the missing interruption/restart reference; it does
not add a measured quality result or change the task, tools or success criteria.

The evaluator gateway now has an opt-in
`--evaluation-native-recovery-barrier` for `opencode-native-v1`. It is mutually
exclusive with the common-MCP barrier. Default gateway behavior is unchanged.
It recognizes ordered call/result pairs for native `patch`, `shell`, `execute`
and `subagent` tools. These are potential mutations, not proof of a write.

Before forwarding a request containing new acknowledgements, the gateway writes
`native-recovery-N.json` in its private operator directory and waits. The record
contains a ticket and hashes of call IDs, arguments and output, not their text.
The gateway does not scan the workspace or execute commands. An external parent
must inspect authoritative task files and decide whether a content change occurred.

The parent releases that exact ticket using
`native-recovery-release-N.json`:

```json
{"ticket":1,"action":"continue"}
```

`continue` sends the same unmodified request into the existing budget/auth/model
pipeline. `discard` returns a nonretryable evaluator interruption without upstream
inference, then keeps this barrier closed. The restarted process needs a fresh
gateway with independently assigned remaining aggregate allowance. Replayed
unchanged history does not repark; changed or duplicate acknowledgements are
rejected. Invalid releases, expiry and capacity exhaustion fail closed. Limits
are 128 rendezvous and 4096 remembered acknowledgements per gateway lifetime.
All files are operator-owned and outside the native client's sandbox authority.

## Verified component behavior

[Offline qualification](../../eval/evidence/native-recovery-barrier-development-1.json)
uses the pinned OpenCode 2.1.1 binary and its real native tools on the larger Mac.
A synthetic provider requests a native shell edit. The next native model request
waits while an independent parent observes the changed file; only its explicit
release allows the second synthetic response. No MCP tool replacement or upstream
model inference occurs. Existing native search and sandbox checks also pass.

Gateway service tests show that discard creates no budget entry and needs no
provider credentials. Continue reaches the existing pipeline, which charges its
normal request allowance and refuses the isolated empty auth store. Invalid
profile/timeout flags fail before broker setup. Metadata tests check that source
and output text are absent from rendezvous records.

## Remaining work before the reference can be scored

1. Preregister the qualified runner against the fixed native binary, runtime tools,
   evaluator sources and original task fingerprint before paid inference. Parked
   acknowledgements do not cover arbitrary asynchronous writes.
2. Preserve failure,
   inconclusive and already-correct-checkpoint outcomes. Do not count an already
   correct checkpoint as demonstrated incomplete-to-repaired recovery.

The ambiguous-effect reference additionally needs the independent non-idempotent
ledger and response-loss supervisor. Narrow-context requires its qualified source
read gate. Neither is established by this rendezvous. No hrns runtime dependency,
worker footprint, Pi measurement or original-suite score changes here.

## Fresh native lifetimes and file evidence

[Offline lifetime qualification](../../eval/evidence/native-handoff-lifetimes-development-1.json)
adds a bounded snapshot supervisor using the existing confined file inventory.
Unchanged acknowledgement candidates continue; a content change discards the
pending request and cancels the owned native capture. Before returning memory,
the supervisor requires both owned process handles to be stopped and verifies
the post-stop snapshot still matches. Memory contains bounded quoted paths and
a cautious instruction to inspect current state, not source or grading feedback.

Actual pinned OpenCode server/client processes stop and fresh PIDs/session IDs
resume with a new private client directory. The literal model input includes only
selected memory; the prior private context marker is absent. The second lifetime
reads current source and repairs it. Independent Node grading sees an incomplete
checkpoint and passing final source. Four synthetic responses/eight synthetic
tokens compose one test allowance; configured native steps reduce from 20 to 19
after the first response. This is deterministic control coverage, not real-model
quality or qualification of real broker receipts.

Fifty-one distinct tests pass across the new and existing paths. They include
capture cleanup on observer failure, active-handle refusal, post-stop drift and
link rejection. Directory enumeration is now bounded before materializing all
names, with before/after stability checks retained. Inventory limits and root
`.hrns` exclusion stay unchanged. The retained failed intermediate optimization
and its correction are fingerprinted in the evidence; historical task scores are
not replaced. That component qualification alone did not connect a receipt-backed
runner; the next section covers that connection.

## Broker-backed registered runner

`eval/native_interrupted_handoff.py` now connects those components to real
broker budgets and receipts. It requires the original parent task, pinned native
binary, fixed model/effort/verbosity and one allowance of 20 requests with a
64000-token pre-request threshold across at most two lifetimes. The 300-second scope includes native
lifetimes, cleanup and checkpoint grading; final independent grading time is
reported separately. A new registration must state that wall scope explicitly.

[Thirty controls](../../eval/evidence/native-interrupted-broker-development-1.json)
pass with actual native processes and the actual Broker/Gateway stream guard,
journal and receipt logic. Only upstream HTTP and credential retrieval are
synthetic. One request/two tokens leaves 19 requests/63998 tokens for the fresh
lifetime. Both literal prompt admissions, distinct sessions, complete known
usage, model and attempted-route receipts qualify. Independent grading observes
failed checkpoint and passing final source.

Unknown usage, route, admission or cleanup stops continuation. Already-correct
checkpoints remain `not_exercised`; they are reported separately from original
contract acceptance. No upstream call is made for a discarded request. These
controls qualify the runner; they do not add a paid model-quality reference.

## First registered real-model interruption reference

[The registered observation](../../eval/evidence/native-interrupted-handoff-live-interpretation-1.json)
passes the original parent-handoff contract. The first native lifetime uses
4 requests/17474 tokens. Its acknowledged content change is parked, the old
processes stop, and a fresh native session receives 16 requests/46526 tokens.
That lifetime uses 5 requests/23469 tokens and completes with independent grading
passing. Usage, model, declared route, literal memory admission and cleanup
receipts qualify. Native lifetime time is about 56 seconds, including checkpoint
grading; total including final grading is about 56.2 seconds.

The checkpoint was already correct, so `incomplete_repair_v1` remains
`not_exercised`. No incomplete-to-repaired success or retry is claimed.

| Original task observation | Requests | Tokens | Original contract | Incomplete repair |
| --- | ---: | ---: | --- | --- |
| Historical hrns Standard artifact | 9 | 18477 | pass | not_exercised |
| Pinned native OpenCode 2.1.1 | 9 | 40943 | pass | not_exercised |

This is one task with different tools, default context, controller and host
resources. The counts do not establish causal efficiency or statistical parity.
[Scorecard 6](../../eval/evidence/current-artifact-scorecard-6.json) now has six
qualified historical native references; the hrns artifact scores and totals stay
unchanged. Narrow-context and the native ambiguous-effect reference remain open.

## Restart qualification guards

[Stricter lifetime qualification](../../eval/evidence/native-lifetime-identity-policy-development-1.json)
now checks process IDs, canonical session/prompt identifiers and the entire
fixed broker policy before another lifetime can start. Missing or duplicate IDs,
boolean PIDs, malformed digests, wrong profiles and absent budgets are rejected.
Previously those fault-injected records could reach the next invocation despite
otherwise plausible cleanup/receipt fields. Thirty-one controls pass, including
the real native/Broker path with synthetic upstream responses.

Both retained real-model lifetimes satisfy these stricter metadata checks. That
audit does not regrade the task, add a sample or attest serving identity; the
original-contract pass and incomplete-recovery `not_exercised` result stay intact.
