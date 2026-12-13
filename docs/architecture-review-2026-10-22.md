# Architectural review — 2026-10-22

Review requested after switching the development model to Astra. This is a
source/evidence review with offline reproduction, not a new live quality result.
No worker implementation, dependency, permission, benchmark task or acceptance
threshold was changed by this review.

## Decision

Keep the small Rust host, public Lua policy API, headless child contract and
external credential/execution boundaries. The architecture does not need another
interpreter, a larger agent framework or a parent orchestrator inside the worker.
Stop prompt-by-prompt optimization until the child lifecycle and measurement
contracts below are corrected. Recent successful public cases are useful but do
not establish completion or parity.

## Findings, ordered by consequence

### High: completion policy prevents an honest incomplete handoff

`lua/workflow.lua:130` rejects finish whenever a plan item is pending/in-progress,
regardless of the requested task status. `lua/core.lua` then spends continuations
and eventually raises a completion-gate error. A plan is allowed to remain
unfinished when a bounded child returns partial, blocked, failed or cancelled.
Requiring the model to mark pending work blocked merely to exit distorts that
meaning and can destroy a useful handoff.

Reproduction on a freshly built current Standard binary, without inference:

- `finish(partial)` with no plan returns partial in one fixture request.
- A pending plan followed by the same honest partial finish is deferred; after
  four requests the result is failed/worker_stopped, not the selected partial
  outcome. The final summary is the gate exception.

Fix: distinguish claiming completion from returning control to the parent.
Unfinished-work checks may defer completed; non-completion outcomes must preserve
unfinished work and an honest handoff. Keep shape/effect validation, denied
capabilities and unknown-effect rules for every status. Cover all terminal statuses
and the genuine premature-completed counterexample before any live evaluation.

### High: compaction does not pin the child task and parent memory

`lua/compaction.lua:12` preserves the latest user-role message, not the immutable
initial task. `lua/core.lua` also appends finish-gate feedback as user messages.
After such feedback, the latest user message can be harness guidance rather than
`{objective,parent_memory}`. When the original task falls in the summarized
prefix, its exact requirements are entrusted to a clipped model summary.

The offline diagnostic uses actual compaction code, realistic message roles and
a synthetic summary that omits the original task. It confirms the exact task
payload is absent afterward. This proves the lack of a retention invariant;
it does not estimate live omission frequency or claim every summary loses meaning.

Fix: retain the original child objective/selected memory as a bounded task anchor,
separate from mutable history, and reserve its serialized size before compaction.
Keep its data/authority role unchanged. If anchor plus minimum context cannot fit,
return an explicit bounded stop rather than silently summarizing it away. Test
multiple compactions, finish feedback, large extension context, UTF-8 and budget
exhaustion. No new protocol, dependency or second long-term memory store is needed.

### High: the recovery score tests a weaker mechanism than the product promise

`eval/parent_handoff.py:155` interrupts at the next inference boundary after the
first acknowledged content change. It restarts with a parent-authored path list
and warning, not a first child's actual task_result handoff. That is a valid abrupt
interruption test, but it does not measure cooperative partial-result handoff.

The latest worker218832 run passes the final three checks in seven requests /
11,659 tokens. Offline grading of its protected interruption snapshot also passes
all three checks: the second child verifies an already completed implementation.
Prior observations showed the same limitation. Making a fixture longer alone does
not guarantee interruption leaves work incomplete, especially with batched calls.

Keep three separate scenario outcomes:

1. Cooperative bounded return: first child emits an actual partial result; the
   parent selects its bounded memory for a fresh child with remaining budget.
2. Abrupt interruption: no result is assumed; parent supplies observed facts and
   the second child inspects authoritative state.
3. Ambiguous external effect: ledger/status evidence prevents duplicate commits.

Add a versioned, multi-part fixture and require independent checkpoint failure
plus final acceptance for the incomplete-repair variant. If a checkpoint already
passes, label the variant not exercised instead of claiming repair recovery.
Do not force a model's status, insert grader hints or alter the existing task's
historical score. The deterministic incomplete-edit control already proves
mechanics; it is not a live-model quality measurement.

### High: small output pages are not small file reads

`lua/tools.lua:54` calls `host.read` before selecting lines/bytes; continuation
therefore loads the whole bounded file again. `lua/standard.lua:17` similarly
reads each searched file completely and constructs line-processing strings.
Current file-size and Lua limits bound these operations, but output pagination
alone does not satisfy lazy I/O or a low working set on larger projects.

Fix the product data path directly: introduce a descriptor-relative bounded range
read/scan primitive retaining existing symlink, special-file, hardlink, cancellation
and file-size guards. Bound bytes admitted and bytes scanned separately from output.
Use it through public Lua API for read/search. Preserve exact output/UTF-8/error
semantics, and document current-file versus snapshot behavior. Measure real
transient peaks before claiming reduced memory; do not infer them from output size.

### Medium: the observer has become a critical path without proving the property

The Linux syscall observer is evaluator-only and currently unqualified. Its known
generated-executable direct/alias inconsistency is documented in
`docs/history/source-read-evaluation.md:588`. Positive native controls and a passing
prototype report do not close it. Broad syscall/kernel-path accounting is a
separate systems project; accumulating conservative special cases has not yet
produced a qualified 24 KiB acceptance measurement.

Retain the original criterion and its inconclusive status. Do not silently replace
it with model-visible output bytes, product read counters or an easier threshold.
Work on product streaming and ordinary quality independently. Decide explicitly
which independent observer profile can soundly measure the existing metric,
including generated executables and delegated commands, before further live
narrow-context spend. A different metric requires a new version/registration and
must not retroactively pass the old case.

### Medium: the experiment unit is not just the worker binary

The same worker218832 failed Rust with guidance alone and later passed with factual
parent environment memory. Both remain valid individual observations. A changed
parent payload, service semantics or scenario supervisor is a changed experiment,
even when the binary hash matches. One before/after pair does not establish cause.

Freeze worker + extension selection + parent/context + tool backend + model/route +
scenario + grader + budgets as the evaluated configuration. Avoid repeated easy
no-change controls dominating evidence; choose controls by recorded rotation.
Extend pinned OpenCode reference coverage fairly before broad claims. Keep native
product comparisons separate from common-parent/tool comparisons. The current
public eight cases can expose failure classes, not establish statistical parity.

### Medium: worker microbenchmarks do not establish the deployment objective

Historical Pi worker-only peaks around 2.4 MiB are useful, but are neither current
binary evidence nor concurrent deployment totals. Tool containers have much larger
limits, and outsourcing their cost does not make it disappear. Local arbitrary
exec is explicitly not a sandbox; public Lua plugins are trusted operator code.
Do not describe either as protecting against hostile code without the actual
external isolation boundary.

Measure current worker, parent/broker and representative tool services separately
and concurrently on the intended topology. Report where each runs; a remote tool
service is a valid deployment choice with separately reported resources. Include
startup, context pressure, repeated pages, cancellation, disk writes and swap.
Resource limits are safety ceilings, not observed consumption or Pi performance.

## Revised implementation sequence

1. Correct lifecycle invariants: status-aware handoff and pinned task context.
   Use offline adverse controls first; add no model-facing exhortations to mask
   contract problems.
2. Correct product I/O: bounded range/scan primitives and public Standard tools.
   Measure actual resource changes while preserving filesystem/security guards.
3. Repair the measuring instrument: distinct cooperative/abrupt/ambiguous recovery
   cases, independently graded incomplete checkpoints and qualified outcome records.
   Preserve old cases and results. Register any new live pair before execution.
4. Freeze a complete candidate configuration. Run a small predetermined feedback
   pair, then the same-version milestone and missing fair reference scenarios.
   Keep the existing narrow-read gate unpassed until its independent observer
   qualifies; no unregistered retry-until-pass or large new paid campaign.
5. Validate the exact release binary and intended complete deployment on Pi, finish
   packaging and parent integration examples, and audit every original exit gate.

This sequence changes priorities, not the goal or its acceptance thresholds.
Remaining gates are still open. A product fix and its new evidence must not replace
an earlier failed or inconclusive observation.

## Reproduction and retained evidence

```sh
cargo build --offline --no-default-features --features standard --bin hrns
python3 eval/fixtures/architecture_review_probe.py \
  --binary target/debug/hrns --output /tmp/hrns-review-new-report.json
```

The probe is diagnostic, not a test that blesses the defects: after fixes its
expected observations must change. It contains a trusted synthetic Lua harness
for the compaction check, not an adversarial plugin/security test. No credentials,
external commands or upstream inference are used. The Rust build is a native
debug review artifact, not a new ARM64 release or a memory measurement.

Reports: `eval/evidence/architecture-review-offline-diagnosis-{1,2}.json`.
The second report is bound to the retained probe source. Latest live recovery and
checkpoint interpretation: `eval/evidence/execution-context-recovery-interpretation-1.json`.

## Lifecycle correction followup

The first two findings now have product corrections and offline regressions:
status-aware incomplete return, followed by original child task retention through
compaction. The updated diagnostic exercises the real root-state entry and now
requires the original payload to survive. Historical diagnosis reports remain
unchanged. See `eval/evidence/status-aware-handoff-correction-development-1.json`,
`task-anchor-retention-development-1.json` and
`architecture-review-after-lifecycle-fixes-1.json`. This does not close I/O,
recovery-quality, source-read, reference or deployment-resource findings.
