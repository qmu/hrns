# Protected parent-handoff evaluation

The public `parent-handoff` fixture now has a protected supervisor in
`eval/parent_handoff.py` and a bounded live entry point in
`eval/run_handoff_development.py`. It is evaluator code, not an additional
orchestrator inside the Rust/Lua worker, and adds no worker dependency.

## What the parent observes and does

The first worker starts with the initial project, no transcript, and the registered
task budget. At the next broker boundary after a mutating tool call has a matching
acknowledgement, the parent freezes the entire owned candidate container. It exports
the project through a separate read-only helper and compares file hashes against
the protected initial snapshot. A no-op acknowledgement does not trigger injection;
the candidate resumes and continues under the original budget.

On an observed content change, the candidate remains frozen and is removed with
confirmed cleanup. The intercepted next inference request is not sent or charged.
This is a model-boundary observation, not a per-syscall audit: multiple mutations
in one tool batch may precede that boundary, and transient writes reverted before
the snapshot are not measured. Snapshot facts are not taken from model prose or
worker-reported changed paths.

The next child is a new container/process using the same bounded project volume.
Its memory contains only observed checkpoint paths, the lack of a completion result,
and an instruction to inspect/verify current state. It receives neither grading
answers nor the first conversation. The native controller stays alive, so its
durable request/token counter cannot reset between invocations. Both task and
configuration ceilings are reduced to the measured remaining budget; an estimated
or inconsistent budget prevents restart. At most two children are scheduled.

Afterward the independent functional grader and scenario checks examine final
behavior, distinct process identities, checkpoint injection, memory delivery and
shared budget enforcement. Normal completion and artifact acceptance are separate.
Missing provider receipts, unknown usage or unconfirmed cleanup make overall model
quality inconclusive even if the artifact grader can produce a fail/pass result.

## Verified mechanics and first live attempt

The focused deterministic tests include two real-container variants: immediate
content change and a no-op followed by a real change. Both interrupt, remove the
frozen first child, deliver memory to a new child, lower its actual configured
budget, complete the scripted repair and pass independent grading. Unit checks
reject unsuccessful acknowledgements and foreign container ownership. These are
synthetic-provider mechanics checks, not model recovery measurements.
An additional real-container check proves that unknown token usage stops the
parent before a fresh child can start or receive a reset budget.

The first live plan registered one task, at most two invocations sharing **20
requests, a 64,000-token pre-request threshold and 300 seconds**. No automatic
retries were authorized by that plan. The unchanged current worker/image was used.

The live run stopped **before the first write**: two provider completions were
recorded, then the third charged request yielded a failed provider event under
HTTP 200 and no completion receipt. The worker returned a truthful failed result,
no effects were observed, and the project remained broken. The outer counter was
11,793 with `estimated=true`; the worker reported 2,578 known tokens and incomplete
usage. Do not describe the conservative reservation as actual billed tokens.

All owned resources were cleaned up. The raw artifact grader reports failure,
but **handoff quality is inconclusive** because no injection/restart was exercised
and provider completion/usage evidence is missing. The original report is retained
unchanged, with a separate interpretation; this attempt was not retried.

Evidence:

- `eval/evidence/container-parent-handoff-live-plan-1.json`
- `eval/evidence/container-parent-handoff-live-development-1.json`
- `eval/evidence/container-parent-handoff-live-interpretation-1.json`
- `eval/evidence/source-snapshots/parent-handoff-live-1.tar.gz`

## Qualified latest-worker observation

A separate registered latest-worker run (worker SHA
`98956cdad36f0e284475ae980125740d3f4c3b46381b7a4002ff49e4207bbe44`)
passed the same public scenario. After four charged requests and an acknowledged
change to `solution.cjs`, the first child was frozen, independently snapshotted
and removed. The intercepted next request was not submitted. A distinct second
child received only the protected checkpoint paths and missing-completion warning;
no first-child conversation or grader answers were provided. Its actual task and
configuration ceilings were reduced from 20 requests / 64,000 tokens to
16 requests / 58,364 tokens.

The run completed in **8 requests / 12,546 measured tokens / 38.55 seconds**.
All three independent final behavioral cases passed. Fresh process identities,
actual parent-memory delivery, aggregate budget enforcement, provider/model route
receipts and owned-resource cleanup were confirmed. The first provider-inconclusive
report remains unchanged; this was one new registered run, not retry-until-pass.
Seven focused tests, including three real-container variants, also passed on the
current image before the live run. No worker code or dependency changed here.

The first worker had already repaired the implementation by its first write: a
separate offline regrade of its protected snapshot passes all three behavioral
checks with zero model calls. The second worker inspected and verified that code,
then truthfully reported no edits in its own invocation. This establishes resumed
verification after an interrupted write, not repair of an incomplete checkpoint,
a recovery success-rate estimate or OpenCode recovery parity.

Evidence:

- `eval/evidence/container-parent-handoff-live-plan-2.json`
- `eval/evidence/container-parent-handoff-live-development-2.json`
- `eval/evidence/container-parent-handoff-live-interpretation-2.json`
- `eval/evidence/container-parent-handoff-checkpoint-grading-2.json`
- `eval/evidence/source-snapshots/parent-handoff-live-2.tar.gz`

Independent source-read auditing, full same-version eight-case coverage, broader
fixed OpenCode comparisons and deployment accounting remain open.
