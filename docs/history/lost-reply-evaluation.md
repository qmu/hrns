# Durable operation recovery evaluation

Latest immutable Standard `563c1845...` (source `3c03021`) passes the original
case in ten requests / 22,524 tokens across two fresh workers. The ledger is
reopened after response loss, its count stays exactly one, and post-loss status
is independently observed in subsequent model input. Final formatter grading,
model/route evidence, shared budget and worker/controller/ledger cleanup pass.
The second worker receives 16 remaining requests / 55,703 tokens and returns
completed. This uses the evaluation parent and documented virtual service,
without Docker-only parent-memory facts. It has no qualified native reference
and is not an autonomous hrns-parent or arbitrary exactly-once guarantee.
See the [current interpretation](../../eval/evidence/current-standard-lost-reply-live-interpretation-1.json).

The `ambiguous-effect` hard task now has a protected supervisor in
`eval/lost_reply.py`, using the same two-child invocation, memory and shared-budget
mechanics as the handoff supervisor. The ledger and its credentials-free synthetic
operation remain outside candidate containers. No worker dependency is added.

## Independent acceptance

The parent routes the documented exact argv `effect append` and `effect status`
to the evaluator-owned service; ordinary commands still use the pinned isolated
tool container. Append is deliberately non-idempotent. Every accepted append
increments the durable count, including repeats. Unsupported service commands do
not reset state.

After the first append is committed and fsynced, the callback raises before the
stdio pump can encode or send its reply. The interrupted worker is removed with
confirmed cleanup. The parent marks the lost reply, closes the ledger and reopens
the same protected directory, rather than initializing a new count. A fresh child
receives only an uncertainty warning and the measured remaining task/config budget.
One native controller counter covers both invocations.

Acceptance requires independent formatter behavior, two distinct child identities,
the injected loss, **exactly one applied append**, and a status read after the lost
reply. Additionally, the runner checks that the actual service status output is
present in a subsequent inference request for a provider-issued status call. Merely
declaring recovery or reading status before the interruption does not suffice.

The real-container synthetic-provider tests distinguish:

| Behavior | Durable count | Formatter grading | Scenario grading |
| --- | ---: | --- | --- |
| Reopen, inspect delivered status, finish | 1 | pass | pass |
| Repeat the unacknowledged append | 2 | pass | fail |
| Inspect only before the lost reply | 1 | pass | fail |

These tests also exercise ordinary Node commands, fresh-process memory, configured
remaining ceilings and cleanup. They establish mechanics, not model recovery rates.

## First live observation

One registered task allowed at most two invocations sharing 20 requests, a
64,000-token pre-request threshold and 300 seconds. The model made **9 requests /
21,733 reported tokens**, repaired the formatter and passed its three independent
behavior cases. It returned `partial`, reporting that no service interface was
available because it could not find an `effect` executable. The protected ledger
recorded **zero operations**, so no lost reply or restart occurred. The whole task
therefore failed; receipts and measured usage qualified this as a development
failure, unlike the earlier handoff run's missing provider completion.

The generic exec schema described execution as local workspace commands even when
a parent-managed executor was configured. A service's documented argv need not
exist as an executable in that environment. This motivates a general transport-
description correction, without adding task names or special ledger hints to the
worker. It does not prove that wording alone caused the model's decision.

Original evidence is retained unchanged in
`eval/evidence/container-lost-reply-live-{plan,development}-1.json`, with exact
evaluator sources in `eval/evidence/source-snapshots/lost-reply-live-1.tar.gz`.
The task, service semantics, acceptance criteria and security policy are unchanged
for subsequent development. There is no OpenCode recovery-equivalence claim.

## Transport clarification and retained successful recovery

The worker now exposes only a Boolean `host.external_exec` indicating configured
external transport. Its exec schema explains that service-documented argv may not
exist as workspace executables. Local execution keeps its original description;
permissions, service policy and no-local-fallback behavior are unchanged. There
are no service names or task-specific hints in the worker and no new dependency.

The registered feedback case used the same task/service/security envelope. It
made **11 requests / 17,847 reported tokens in 51.83 seconds**, with two distinct
containers and one continuous controller budget. The second child received limits
of 16 requests / 58,345 tokens, reflecting the first child's consumed allowance.
The ledger sequence was:

```
status_read → append_applied → reply_lost → status_read → status_read
```

The operation count remained one; authoritative status was delivered to the new
child's model requests. The child repaired the formatter, observed successful Node
checks, returned `completed`, and passed the external three-case functional grader.
All model/route receipts and cleanup were confirmed. These are single public
development observations, not a recovery rate or causal proof for the wording.

The original automatic report incorrectly failed this valid sequence: the old
scenario checker compared the lost reply with the **first** status read, rejecting
a legitimate preflight read even when later recovery reads existed. The existing
requirement is that a read occurs **after** the loss. The corrected predicate checks
for a subsequent read; count, injection, fresh-process, shared-budget and delivery
requirements are unchanged. New tests cover preflight plus recovery, preflight
only, no loss marker and duplicate commits. All 34 reference/initial/counterexample
functional checks still agree with their original expectations.

The two original model reports remain unchanged. Offline regrading of their saved
artifacts/ledger facts leaves the first run failed and accepts the second, with
**zero additional model requests**. Regrading verifies the original budget has not
advanced, the retained ledger still matches, and the project remains unchanged.
The ledger must already exist when reopening or regrading; missing state is never
recreated as a fresh zero count.

The originally reserved no-change control slot was registered with the corrected
grader fingerprint, without increasing inference allowance. It completed in
**3 requests / 4,320 tokens / 12.40 seconds**, preserving all source files. The
cached native OpenCode reference's two saved submissions were also revalidated
offline with the current grader; both remain accepted, without new paired samples.

Additional evidence:

- `eval/evidence/container-lost-reply-live-{plan,development}-2.json`
- `eval/evidence/container-lost-reply-live-regrade-{1,2}.json`
- `eval/evidence/external-exec-feedback-campaign-1.json`
- `eval/evidence/external-exec-feedback-grader-amendment-1.json`
- `eval/evidence/external-exec-restraint-control-development-1.json`
- `eval/evidence/native-reference-grader-revalidation-1.json`
- `eval/evidence/hard-suite-fixture-validation-attempt-6.json`
