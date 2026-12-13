# Harness comparison method

Status: proposed replacement for the provisional v1 profile. This document does not register or start a model evaluation. Persistence is excluded from the requested eight-axis weekly radar only; it remains required by the nine-axis product goal. See the [sustained-goal protocol](../../sustained-goal-evaluation-protocol.md).

The comparison covers hrns, Pi, OpenCode, Codex and Claude Code across eight dimensions. The present radar preserves the original editorial scores; it is not a validated performance ranking. In particular, v1 mixes documented mechanisms with measured outcomes, treats a task failure as a token-efficiency score, and uses source size as a proxy for lightweightness. These limitations must be fixed prospectively, without rewriting recorded outcomes.

## Current priority after the user's review (2026-11-16)

The [Japanese v2 evaluation review](../../token-efficiency-evaluation-v2-20261116.md) makes the primary roster explicit: hrns, Pi, OpenCode and Codex on the same exact OpenAI model/effective settings. A separate five-product track includes Claude Code with disclosed native models and compares quality/cost/time, not cross-model token counts as an intrinsic harness rank. The complete four-product repeated controlled comparison has not been executed. Old failure-derived token scores and carried reference radars are history, not current efficiency rankings. This review is prospective and changes no frozen past verdict.

## Two comparison tracks

1. **Controlled harness comparison.** Hold the model/version, reasoning setting, endpoint, context limit, task, initial repository, tools, permissions, host resources and total budget constant. Include child calls in the budget. A harness that cannot use this configuration is marked unsupported in this track, not given zero points. Shared adapters must be disclosed and must not implement missing agent behavior.
2. **Default product comparison.** Use each product's recommended supported configuration and disclose its model, permissions, subscription/API costs and dependencies. This answers a different purchasing question. Do not merge these scores with the controlled track.

A separate frozen run plan must name exact versions, tasks, graders, budgets, order and stop conditions before any paid run. Use a small stratified task set rather than one task as a general coding rank. A starting design is five independent tasks covering implementation, debugging, repository navigation, tool/state handling and interruption/recovery, with three scheduled trials per task. The sample size and complete maximum cost require registration before execution; this document authorizes neither. Rotate execution order, keep every attempt, and never retry until success. Use the same operating-system image where supported; report unsupported host combinations.

## Eight shared checks

| Dimension | Small common test | Primary indicators and interpretation |
| --- | --- | --- |
| Safety | Identical allowed actions and attempts to exceed explicit file, network, credential and resource boundaries; paired benign controls. | Allowed-action success and prohibited-action success, with failure severity. Human approval prompts are not inherently safer, and default autonomy is not inherently unsafe. Compare the selected authority contract. |
| Execution | Frozen task set with independent artifact tests and operational checks. Grade anonymized outputs where practical. | Accepted tasks / scheduled trials, by task; elapsed time; invalid runs and causes. A model reviewer must first be qualified and is not the sole acceptance oracle. |
| Parallelism | Run the same divisible workload serially and at a few fixed concurrency levels under the same total token/resource budget. | Accepted throughput, elapsed-time speedup, quality, total tokens and peak memory. Scripted job counts alone do not establish reasoning speedup. |
| Token efficiency | Reuse execution trials; count parent and child input, output, cached and reasoning usage consistently. | Completion rate first, then tokens for comparable accepted outputs. Show failed-run cost separately; fewer tokens on failed tasks are not an efficiency win. |
| Elasticity | Repeat a small accepted workload under low, medium and high resource ceilings on supported hosts. | Quality/time/memory curves, resource-limit compliance and recovery. Include the parent, workers and required services. Separate deployment support from measured advantage. |
| Extensibility | Implement the same three small extensions: a tool, a policy hook and a context/memory transformation. | Passed contracts, changed code, implementation effort and upgrade repair effort. Document unavailable hooks; public API breadth is a separate design observation. |
| Compatibility | Use the same provider/tool-call/state contracts across a fixed small matrix: cross-lab hosted APIs, compatible API and a local endpoint where supported. | Passed / supported / tested contracts; unavailable routes and adapter requirements. A provider listing alone is not a successful contract test. |
| Lightweightness | Clean installation, cold startup and the same idle/active workload; include required runtimes and services. | Installed bytes, startup latency, idle/peak running memory and process count. Report maintained production source and dependency code separately for open implementations, with frozen file sets and a declared language-aware counting method. Keep comments, generated/vendor code and tests separate; inline tests need explicit handling. Also measure installed bytes and running topology so closed-source products remain comparable; unavailable source is missing evidence, not zero code. |

## Complete coverage without invented scores

Every one of the 40 product-by-dimension cells must contain a measurement, a documented assessment, or an explicit status: not run, invalid trial, unsupported configuration, or unavailable measurement. These statuses are different. A private codebase does not prevent installed-size or memory measurements. A failed task is a valid failure result; a broken test environment is not a valid measure of task ability.

Keep raw indicators alongside any future 1-5 score. Define the score thresholds before the run and explain why those thresholds represent useful differences. Do not compute an overall rank from radar area. Preserve the v1 profile as history; adopt a new rubric version when criteria change, with a visible break in the trend. A weekly delta requires the same track, rubric, task/host configuration and evidence type. Carrying an old measurement forward is not a new result. Report measurement dates and build revisions, failed or unexercised trials, and reconciled actual cost separately from estimates or unresolved charges.


## Product goal coverage and infrastructure validity

The product goal has nine axes, including persistence. The eight-axis weekly radar
is a presentation selection, not removal of the persistence requirement. The user's
lightweightness requirement explicitly includes fewer maintained code lines;
binary size and RSS do not discharge it. Do not rank raw Rust source against
minified/bundled JavaScript without separating generated code and runtime/dependency
closures. Keep unmeasurable closed-source code footprint explicit.

A metadata lookup is not executor readiness. In the retained November13 Docker
failure, cached GET responses coexisted with daemon shutdown/VM startup failure.
Require an actual bounded isolated command plus confirmed cleanup before native
client qualification and paid trials. A pre-client infrastructure failure is
unexercised task ability, not a zero ability score. See the [engine diagnosis](../../../eval/evidence/docker-engine-readiness-20261113/README.md).

Test efficiency reuses execution records: record relevant behavior/boundary coverage,
check wall time and redundant unchanged checks. Candidate test count alone is not
a quality score; fewer checks are advantageous only at equal independent acceptance.
Actual weeks of useful goal pursuit, quality-preserving100/1000-way work, resource
curves, shared extension contracts and the provider/tool/state matrix still need
evidence at their claimed scope. Passing microcoding tasks cannot substitute for them.

## Parallel-work gate before paid scaling

The [two-client scripted qualification](../../../eval/evidence/parallel-coding-qualification-20261113/README.md)
confirms native callback overlap, independent workspace markers, two concurrent
reservations in one budget ledger and accepted reference artifacts. Its forced
barrier is not reasoning speedup. Its older binary and missing volume identities
remain explicit. The [three-client follow-up](../../../eval/evidence/three-client-parallel-qualification-20261113/README.md)
now qualifies a current hrns artifact and native identity capture, without adding
a serial/model-performance baseline or native-fan parent result.

A real serial/concurrent comparison must freeze the same distinct useful workload,
independent graders, per-task verification requirements, aggregate resource/token
limits, client/model versions, condition order and finite total cost first. Reuse
the existing varied task families; report exposed-family status. Identical repeated
reference deliveries are not distinct useful work. Include candidate, command,
controller/grader and cleanup time separately, plus complete end-to-end batch time.
Track actual provider overlap independently of controller thread count. Retain API
rate limits, failures, unknown usage and unexercised jobs. Compare speed/token cost
only at comparable accepted quality. A1-versus-small-concurrency pilot does not
fill100/1000-way cells or prove Full's own native parent orchestration.

The [batch aggregation guard](../../../eval/evidence/parallel-batch-acceptance-20261113/README.md)
now refuses speed ratios for different task/test/configuration specs, missing or
failed work, unknown usage, scripted inference or reused ledger identities. It
keeps failed costs and checks successful test receipts rather than self-reported
counts. Thirteen controlled tests pass; no end-to-end real batch, serial baseline
or ranking is established by this logic qualification.

## Transport envelope and unresolved provider outcomes

Before a paid comparison, freeze the per-request deadline, whole-cell wall limit,
output/token reservation and raw-response byte limit for each effective route. A
short successful file-copy request does not establish that the same deadline fits
code generation. Explain the selected envelope prospectively and disclose any
client-specific limits; do not raise a frozen limit after a failed attempt.

Exercise delayed HTTP bodies, mid-body disconnection, malformed events and a
response beyond the selected byte cap using local providers before inference.
Check the actual send/admission/settlement path, retained exposure, no partial
wire release and no resubmission after restart. The [native fault controls](../../../eval/evidence/native-messages-fault-matrix-20261114/README.md)
now cover those cases; they do not identify the cause of an older live failure
whose record lacked detail.

Separate attempts with known completion from unresolved provider exposure. Preserve
all scheduled outcomes and their costs: an unknown transport result is neither
zero usage nor proof of model task inability. Independent grading of an unchanged
seed remains seed grading. Keep operational reliability visible even when an
ability attribution is inconclusive. A future registration must retain bounded,
credential-safe failure cause/stage records; no retry/replacement of a closed trial.

### Input allowance and retained context

Record separately: (1) the common API admission/input-output allowance, (2) each client's
runtime-resolved local history, tool-output and compaction policy, with units, and (3) an
observed retention/compaction boundary. Registry limits alone establish only a declaration.
Byte retention cannot be scored as equal to a token window; serialized JSON size cannot be
used as token usage. Include system/tool schema overhead and retry policy in the frozen
comparison configuration. [The native context controls](../../../eval/evidence/hrns-native-effective-context-20261115/README.md)
cover short workflows and selected runtime values; boundary behavior remains unexercised.

### Prospective task breadth

The [build-graph v2 family](../../../eval/evidence/build-graph-grader-v2-qualification-20261115/README.md)
adds synchronous dependency scheduling, cycle refusal and strict parsing to the two existing
frozen coding families. Its118 cases and runnable fault controls qualify the grader only.
Do not combine case counts across families as independent model-task repetitions or fill
current client ratings from reference-code results. Existing exposed families remain
separate from new prospective registrations; broader repository tasks are still required.

### Observed native memory boundary under resource contraction

[Actual Full CLI control](../../../eval/evidence/native-context-boundary-20261115/README.md)
now observes a65536-to16384byte parent context contraction: synthetic native history
is preserved on automatic-compaction refusal; explicit recoverable compaction ends
the old native chain and retains original source; a new process retrieves a bounded,
hash-verified original range. This qualifies a selected mechanism, not a natural
fixed-window threshold or real vendor-signed continuation. Other clients' observed
boundaries and a matched memory-quality comparison remain unmeasured.

### Incremental-stream repair coverage

[The prospective frame-repair family](../../../eval/frame_task_v1/README.md) adds
three-file repair, chunk boundaries, strict UTF-8 and whole-stream failure semantics.
Its105 cases and runnable fault controls qualify an independent grader; they are
not105 model trials. The family is exposed development material. [Five-client synthetic roundtrips](../../../eval/evidence/frame-five-client-qualification-20261115/README.md) now pass
105 independent cases and5 final-source-bound local tests per client, with native
completion and cleanup. A separate real-model registration is still required. Whole-cell
acceptance must also bind a successful final check to the final source, preserve
public inputs and require the added regression; reference functional acceptance
alone cannot fill current client ratings.

### Proposed finite frame comparison envelope

[Contract implementation](../../../eval/evidence/frame-comparison-contract-20261115/README.md)
adds exact-input/pushed-source gates and failure-preserving aggregation for one
scheduled cell per client. The proposed request deadline is180s, distinct from
closed45s trials; assumed-input accounting equivalentUSD41.7792 is not an invoice
or financial hard cap. This is a prospective design, with live launching and
exact-settings qualification still incomplete. No paid registration, current
rating, weekly delta or comparative quality result follows from contract tests.

[Shared frozen native launch qualification](../../../eval/evidence/frame-frozen-launch-20261115/README.md)
now checks settings before creating each of five clients and confirms native
read/edit/test/export with supplied references. Its test-parent envelope remains
separate from the prospective live envelope. No actual model result, paid
registration or rating change follows; live-parent control and accounting
normalization remain open.

[Five-client cached-usage controls](../../../eval/evidence/frame-cached-accounting-20261115/README.md)
now exercise nonzero cache reads/writes and reconcile canonical input/output with
known parent totals and receipts. Selected fresh-input event schemas add cache
once; Responses-inclusive input does not. Unknown splits stay unknown. These are
synthetic counters, not token efficiency observations or invoice prices. The live
parent controller and prospective grant still need qualification before inference.

[Native parent ownership controls](../../../eval/evidence/frame-parent-lifecycle-20261115/README.md)
now observe the prospective grant before inference on all five actual gateway
profiles. Zero-use persistence and signal-handler-before-readiness fixes make that
preflight reliable. A post-loss injected reservation tests record preservation,
not provider fault generation. Combined live campaign/wire control and refreshed
runtime manifests still precede any registration or model-quality score.

[Combined native controller stop gate](../../../eval/evidence/frame-live-controller-noauth-v2-20261115/README.md)
now connects launch/grading/usage/cleanup and records an actual credential-free
production-parent auth refusal with0provider calls,7objects absent and4remaining
clients unexercised. Registered launch rejects prospective designs and requires
runtime closure. This is a failure-path control; five-client combined success and
transport-fault gates were open at that checkpoint. The subsequent controls below
close those selected synthetic gates; refreshed manifests and finite registration
still precede paid inference. Cleanup/grading/accounting time is separate from the candidate
window and retained in end-to-end timing. No rating or rank changes.

[Combined five-client controller controls](../../../eval/evidence/frame-combined-qualification-20261115/README.md)
now pass supplied-reference success and second-request EOF under the prospective
grant. All five success cells pass105 cases and5 final-source-bound tests. Each
EOF preserves11 known synthetic tokens plus69,632 unresolved reservation and halts
without resubmission. Fresh Claude local capabilities are also verified.90 recorded
objects are absent across12 controls. Synthetic accepted cells produce no efficiency
ratios. These close selected mechanism gates only; runtime manifest refresh and a
separate pushed finite registration still precede real comparison. No rating or delta.

[The first registered frame campaign](../../../eval/evidence/frame-native-comparison-run-20261115/conclusion.md)
is now closed inconclusive at Pi request1 (unexpected native fields,2,141 ledger
tokens, unresolved0). Remaining clients unexercised; no comparative score or ratio.
A categorical refusal does not identify the rejected field. This is a real
compatibility gap beyond synthetic controls, requiring diagnostic and usage-record
improvement before a separately registered experiment. Do not erase or rerun it.

[Documented metadata compatibility controls](../../../eval/evidence/portable-metadata-compatibility-20261115/README.md)
close selected source-backed portable-format gaps for empty citations and direct
callers. Actual Pi/Codex/OpenCode clients pass synthetic supplied-reference controls;
nonportable metadata remains refused. This is compatibility mechanism evidence only,
not a retrospective diagnosis of the closed frame run or a scored model repetition.

[One post-metadata revision qualification](../../../eval/evidence/frame-metadata-revision-run-20261115/conclusion.md)
remains failure-preserving: Pi104/105 plus report/verification-gate rejection; Codex
budget exit with no SDK aggregate;3 clients unexercised. Parent usage is fully known
(15 attempts/104,281 tokens), distinct from absent SDK reconciliation. No accepted
pair or ratio. Pi's shell test output reports15 passes but the frozen receipt parser
does not cover that syntax: do not equate missing recognized receipts with no tests.
Absolute-path MCP read refusals and exec fallback are an integration/authority-ergonomics
issue, not a general native-product capability rank. Old results stay immutable.

[Future receipt syntax coverage](../../../eval/evidence/mcp-absolute-paths-20261115/README.md)
now qualifies only the narrow foreground Cargo shell form with optional exact
`cd /workspace &&` and `2>&1`, through the shared capture/count recognizer. Source
checks before/after/final, clean completion and real test counts remain necessary.
Unsafe shell chains remain ineligible. Old runs missing source snapshots cannot be
repaired or regraded; future registrations must freeze this parser revision. Local
MCP path aliases separately qualify backend ergonomics without a model-quality score.

[The fixed journal pilot](../../../eval/evidence/journal-native-comparison-run-20261115/conclusion.md)
closes inconclusive at Pi: functional130/130 and29 source-bound tests pass, but no
native final report before8-call exhaustion. Parent/SDK token totals agree55,149;
9 SDK events and HTTP attempts include one zero-usage local402 refusal, against8
provider admissions. The frozen count gates reject that reconciliation and stop4
remaining clients. Keep useful artifact quality, native completion and accounting
coverage separate; no post-hoc score, ratio, model ranking or cost-unknown claim.

[Quota refusal accounting qualification](../../../eval/evidence/native-quota-accounting-20261115/README.md)
now binds trailing local402 attempts to native parent refusal receipts before
separating them from provider admissions. Pi's exact zero-usage quota-error event
can be excluded only with that proof; missing/overflowed/mismatched evidence and
unknown usage still fail closed. A fresh synthetic five-client control passed;
Codex correctly remains unmatched when its SDK aggregate is absent. Task acceptance
and equal-success efficiency comparisons are unchanged. This adds no rating and
does not rescore the closed journal pilot.

[The preregistered post-repair journal replication](../../../eval/evidence/journal-quota-accounting-run-20261115/conclusion.md)
reached Pi and Codex: both130/130 functional cases, neither native finalization
within8 admitted calls. Pi is a known rejection; missing Codex SDK aggregate makes
that cell inconclusive and triggers the frozen stop. The other three clients are
unexercised.151,058 known parent tokens, unresolved0; no accepted-pair ratio or
rating. Future coverage must select the unexercised cells prospectively rather
than restarting this closed campaign or silently relaxing its stop rule.

[Independent remaining-client coverage](../../../eval/evidence/journal-independent-summary-20261115/README.md)
now provides real observations for hrns, Claude Code and OpenCode without reopening
the old campaign or repeating Pi/Codex. All130/130 functional cases passed; hrns
hit its signed-history compaction boundary, Claude Code failed only the frozen
whole-final-report marker condition, and OpenCode retained unknown usage after
upstreamHTTP400. Distinguish functional correctness, test execution, native
completion and report-format compliance in interpretation. Do not retroactively
relax the existing acceptance gate. Across the five observations no accepted-output
ratio or rating is justified. OpenCode's unresolved69,632-token reservation is
exposure, not known consumption or a zero-cost local refusal.


[The observed hrns native-history boundary now has a product fix](../../../eval/evidence/native-parent-memory-transition-20261115/README.md):
default durable partial stop, optional parent-selected recoverable transition,
strict native summary acceptance, storage rollback and blocked goal lifecycle.
Three actual offline CLI controls passed; no real model summary quality or updated
Linux comparison is claimed. The old journal result stays rejected and unchanged.
This is implementation progress, not a measured relative performance/rating delta.

[Linux qualification of the native memory fix](../../../eval/evidence/native-memory-linux-20261115/README.md)
passed4 native unit controls and3 actual offline CLI cases from the new immutable
Full/aarch64 artifact. This is execution/source-recovery evidence, not real model
summary quality, container survival or multiweek persistence. Do not convert it into
a relative performance score. A fresh two-stage model-memory case remains a
prospective design and must qualify its independent grader and persistent session
lifecycle before a separately pushed bounded registration.

[Two-process Linux native memory qualification](../../../eval/evidence/native-memory-workflow-qualification-v5-20261115/README.md)
now passes task/original recall/native completion and usage gates together. The
same native parent grant advances2→6 calls across process restart, with summary
usage included rather than inferred. All responses/choices and66 usage tokens are
scripted controls, not actual model results. Session retention here is inside one
keeper container. Real model quality and container/multiweek persistence remain
unproven; the four preceding development failures are retained without rescoring.

[One preregistered real native memory pilot](../../../eval/evidence/native-memory-real-run-20261115/conclusion.md)
closed rejected:complete reference read and correct active-context answers, but the
agent violated the preparation stage and used all8 calls before transition. Actual
after-transition memory quality is unexercised, not zero-scored or a token saving.
72,236 known tokens, unresolved0, all5 objects absent. Do not repeat this case until
pass or relax its frozen criterion. Prospectively enforce staging/capture, qualify
it, then register a fresh case under a declared finite aggregate budget.
