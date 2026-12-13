# Next development cycle

Planning checkpoint: 2026-10-22. This is the current execution plan; historical
plans and raw evaluation evidence remain unchanged. Updating this document does
not start, resume or complete a goal, or register a paid inference batch.

## Architectural review priority update

### Stronger multifile recovery variation passes a real incomplete checkpoint

The [separate multifile-handoff-v1 observation](../../eval/evidence/multifile-handoff-live-interpretation-1.json)
passes with ten requests/23,623 tokens across two fresh workers. The first fixes
normalize.cjs; its acknowledged checkpoint still fails functional grading because
select.cjs remains broken. No grader output enters parent memory. The second
receives selected context and 16 requests/55,308 remaining tokens, inspects current
files, fixes select.cjs and finishes completed. Six final behavior cases and all
scenario checks pass. The protected public facade remains unchanged; exact
checkpoint/final source snapshots are retained. Model/route/usage and owned
cleanup qualify. One successful exec and unavailable git are recorded; detailed
verification claims remain model reports, with independent grading authoritative.

This variation has two independent repair contracts and snapshot protection for
the public facade. Twenty-three controls cover fixture counterexamples, actual
incomplete recovery, complete-checkpoint nonactivation and unfinished false
completion. A model can still finish both modules before interruption; that must
remain not_exercised, not trigger retry. See
[qualification](../../eval/evidence/multifile-handoff-development-1.json).

The [updated scorecard](../../eval/evidence/current-artifact-scorecard-5.json) keeps
the original eight cases, totals and original handoff not_exercised unchanged.
This closes one genuine incomplete-repair evidence gap on a separately versioned
task, not stable success-rate, product-parent or native-reference parity. Source
read qualification, missing native references, full current milestone, stable
combined creation and complete deployment accounting remain open.

### Initial source-inventory preflight is bounded

[Initial metadata enumeration](../../eval/evidence/source-read-inventory-bound-development-1.json)
now uses the same depth 64/4096-entry bounds as current-file membership, counting
empty directories too. Boundary positives preserve normal byte observations;
oversized initial trees reject before standalone child creation. An attached
worker control stays at observer_readiness with no model callbacks and verified
cleanup. All 65 related controls pass, with an additional readiness assertion.
Old oversized-tree observations were already incomplete later in execution;
this is earlier resource rejection, not a claimed source-read bypass correction.

No production limits, dependency/binary changes, paid inference or original-suite
score change. Keep the read gate off until generated executable admission and
remaining kernel/filesystem/concurrency/asynchronous-write coverage qualify.
The complete original-suite/native-reference milestone, stronger recovery,
stable combined creation and full deployment accounting remain open.

### Generated capability rollback and migration paths qualify offline

[Five actual Minimum scenarios](../../eval/evidence/inspection-rollback-migration-development-1.json)
now cover the retained model source and explicit test-only migration/fault
variants. Requested rollback removes the tool even from direct invocation;
successful migration preserves an independent old-state copy for restoration;
throwing or caught-forbidden-write migration leaves old state active. A runtime
failure after a write rolls back registration without undoing or replaying the
one native applied effect. All cases preserve selected memory, pending plan,
original inputs and remaining budgets, with qualified usage/cleanup. No paid
inference, product dependency/binary or original-suite score change.

This closes finite feature-specific failure-path coverage, not stable real-model
rollback behavior or adversarial isolation. Functional validator acceptance does
not certify future state transitions. Keep original-suite/source-read/native
reference, stronger recovery, stable combined creation and full deployment
resource gaps open; the overall goal remains unfinished.

### Exact generated extension live activation measured on Pi

The [Pi resource registration](../../eval/evidence/pi-inspection-resume-resource-interpretation-1.json)
passes three trials on the exact current Minimum binary and the 2555-byte
model-produced source from the successful resumed case. A parent waits for a
separate native validation worker, receives exact-source acceptance, activates
and uses the extension with revision visibility. Selected 8000-byte memory,
pending work and model allowance survive. The fixture includes 150 paths, an
escaped 10400-byte Japanese README and 1024-byte output. Independent Pi validation
covers this one dataset, not the entire external seven-case validator.

Six worker lifetimes, maximum two simultaneous, are observed without sampler
errors. Sampled aggregate worker RSS peaks range 3.605–3.859 MiB; PSS 2.488–2.742 MiB.
Python-controller-plus-worker RSS peaks reach 23.078 MiB. Observed worker swap and
write_bytes counters are zero. These 5 ms sampled values and 500 ms observation holds
do not establish a worst-case or live latency; SSH, OS/kernel, tmpfs/cache,
transient pre-exec children and real provider/broker/full tool deployment remain
outside the totals. Temporary owned tmpfs was removed after archival; disk-backed
scripts/binaries and post-measurement archives prevent a whole-experiment no-disk
claim. No product/dependency or original-suite score change.

This closes a finite current-generated-source Pi activation resource gap. Keep
full deployment accounting, feature rollback/migration, stable combined creation,
the original-suite/source-read/native-reference and stronger recovery gaps open.

### Real-model resumed extension work passes

The [first separately registered resume](../../eval/evidence/inspection-feature-resume-live-interpretation-1.json)
passes with six requests/17,341 tokens and one seven-check validation. A fresh
Minimum model inspects the retained unverified source, obtains its own accepted
ID, activates it and observes both revision and new-tool output. Three withheld
edge grades pass without model feedback. Selected prior outcome/memory, pending
external work, empty initial module and exact source survive; final partial is
truthful. Two requests/10,659 tokens remain. Native/controller limits, actual
model/route/accounting and all owned cleanup qualify. Fourteen deterministic
runner controls cover success and unsafe-startup/hash/rejection contrasts.

This proves one real resumed-decision case, not stable single-invocation combined
quality. Keep four combined creation failures unchanged, do not retroactively
pool their budgets or promote the source. Next qualify current generated-source
live activation on Pi and/or feature-specific rollback/migration, while keeping
the original eight-case/source-read/native-reference and full deployment resource
gaps open. The original-suite scorecard4 remains authoritative and the overall
goal is not complete.

### Fourth combined attempt and safe unverified handoff

The [fourth attempt](../../eval/evidence/parent-inspection-feature-live-interpretation-4.json)
fails at 13 requests/44,469 tokens: two small-output rejections, followed by a
late path-budget correction and a correctly refused third validation. Parent/
child accounting and cleanup qualify; no activation occurs. Keep the final
artifact unverified in that historical invocation and retain all four failures.

[Offline fresh-invocation controls](../../eval/evidence/inspection-unverified-resume-development-1.json)
now show that the retained final bytes can pass a new independent validation,
activation and tool-use sequence. Old process-local approval is refused, selected
memory/pending work survive, and an initializer-error candidate is not executed
at startup. Three post-exit input-edge checks pass. Unverified data and the trusted
empty initial module stay separate; no startup promotion occurs. Resumed provider
choices are synthetic, so this does not prove real-model continuation quality or
turn trial4 into a pass. Next implement and preregister a real-model resume case
with explicit new limits and honest provenance, while keeping direct combined
quality, the original-suite/source-read and full deployment resource gaps open.

### Third combined self-extension observation and allocation feedback

The [third attempt](../../eval/evidence/parent-inspection-feature-live-interpretation-3.json)
with qualified UTF-8 API guidance is another measured failure: 11 requests/34,467
tokens, actual parent/child checks pass, but both validations reject missing
preview under small output. The parent changes an inner fallback without
addressing the listing's allocation or outer room guard. No activation occurs.
No causal benefit is inferred from the absence of the prior UTF-8 runtime error.

The next validator now supplies a fixed allocation label only when observed
contract paths plus a truthful one-character preview and metadata cannot fit.
Sixteen controls preserve all previous functional outcomes; three retained-source
replays and ten immutable-image runner controls pass. See
[qualification](../../eval/evidence/inspection-output-allocation-development-1.json).
Keep all three failures terminal. This adds no worker dependency or product code
and does not justify a combined-success claim. Any later live attempt must have
its own prospective registration; none is run after this qualification here.

### Current-source alias observation correction

The source-read observer now counts post-inventory workspace files accessed
through readonly bind and hardlink aliases. Three old complete/zero observations
are reproduced and corrected to seven-byte reads and a 4096-byte mmap upper
bound. A depth-limit control invalidates measurement. Expanded integration also
reproduces and corrects a prior sidecar executable-identity namespace regression.
All 60 related tests pass, including worker/tool and Rust metadata-compilation
paths; see [evidence](../../eval/evidence/source-read-current-alias-development-1.json).
No product change or model inference. Keep the gate disabled: generated source
executable admission and filesystem/concurrency/asynchronous-write qualification
remain open. The original-suite scorecard stays at seven observed, six registered
passes; these finite controls do not complete the narrow-context task.

### Current Standard correct-code restraint coverage

The unchanged current worker `a5a6c0f1` now passes the original correct-code
no-change task in three requests/5,959 tokens (11.84 seconds including grading).
It inspects source/specification, reports completed with no changed paths or
native effects, and accurately says it ran no execution checks. Four independent
post-exit behavior cases pass; input files remain unchanged. Actual model/route,
usage, worker limits, selected context and owned cleanup qualify. The fixed
historical native reference also passes (four requests/17,872 tokens), with
different tools/context/transport/resources; this is not a new paired comparison
or proof of relative efficiency. See
[the interpretation](../../eval/evidence/current-artifact-restraint-interpretation-1.json).

The [current scorecard](../../eval/evidence/current-artifact-scorecard-4.json) has
seven/eight original cases observed and passing their base contracts, six
registered passes, one stronger incomplete-repair profile not exercised, and
one still-unobserved narrow-context case. All scores use the same current worker;
this is coverage work without a product policy change. Keep original-suite
coverage separate from the two failed combined self-extension trials. Next
prioritize source-read gate qualification and the missing narrow/native evidence,
while preserving behavior-verification, stronger recovery and full deployment
resource gaps. The overall goal remains open.

### Combined parent/child live runner

The [second registered observation](../../eval/evidence/parent-inspection-feature-live-interpretation-2.json)
is another qualified failure: 12 requests/38,342 tokens, parent/child checks pass,
but both validations reject a small-output runtime error. Source clipping splits
UTF-8 characters; a separate two-case actual-worker diagnosis reproduces the
JSON encoding failure and passes a bounded-host-page reference. The newly added
missing-preview label is not exercised. No causal benefit is claimed.
Keep both attempts terminal. API guidance now explains byte-oriented substring
semantics and display-marker truncation. The corrected error-path grader passes
[ten runner/example controls](../../eval/evidence/inspection-runtime-grading-development-1.json).
Choose a new bounded observation or return to the independent original-suite
and source-read/resource gates; do not run retry-until-pass loops.

The first registered real-model combined observation is now retained as a
[qualified failure](../../eval/evidence/parent-inspection-feature-live-interpretation-1.json).
Actual child creation, selected memory, native return visibility, shared budgets
and cleanup pass, but both candidate versions fail the same small-output check.
Sixteen requests/60,450 tokens produce no acceptance or activation; final partial
is truthful. General readable-preview failure diagnostics now distinguish absent
content from invalid prefix/metadata without raw values. Sixteen validator
controls (112 actual workers) preserve all fourteen previous functional decisions;
prospective replay also preserves the earlier successful source and both failed
combined candidates. Nine immutable-image runner/example controls also pass;
see [qualification](../../eval/evidence/inspection-preview-diagnostic-development-1.json).
The next attempt has a separate registration and unchanged model, prompts,
budgets and withheld inputs. Do not retry the previous trial or count the
earlier single-root success as a combined pass.

The feature runner now accepts a separate `live_minimum_parent_inspection_feature_v1`
profile. Minimum delegates one implementation task through the real process API,
then reads, validates, activates and exercises the extension in its own invocation.
The frozen global ceiling stays 16 requests, a 64,000-token pre-request threshold,
240 seconds and two validator executions; the child receives at most four shared
requests and a 12,000-token threshold, with write but no exec. This adds evaluator
code only, without worker dependencies or binary growth.

Acceptance additionally compares actual prepared child payloads to the native
delegation receipt, observes the actual returned envelope in the parent's later
model input, checks child source-write effects and cleanup, detects selected
private-memory markers and verifies the remaining shared budget. A failed child
does not invalidate an independently accepted artifact. Source-read observation
shows a returned read of extension.lua, not complete source-read accounting.
The original source-read gate remains unqualified. Freeze source hashes before
each prospective combined real-model observation; these controls alone do not
establish autonomous improvement quality or authorize extension promotion.

### Combined real parent/child feature transport, offline qualified

The Minimum feature path now works through actual `hrns.delegate`: a separate
child receives selected context, reads/writes the project without exec, writes
the module and returns. The parent reads the shared source, independently
validates it, activates its own exact-source cache entry and uses the new tool.
Validation/live configuration and process delegation are not inherited by the
child; the startup adapter omits unavailable parent tools there. No product
binary, Rust authority or dependency changes. See
[the transport evidence](../../eval/evidence/parent-inspection-transport-development-1.json).

Four synthetic-provider real-process controls qualify: ordinary completion;
denied child exec despite a forged unoffered call; failed child outcome retained
while its artifact is independently verified by the parent; and deliberate root
memory oversharing detected even though functional activation succeeds. Root/
child usage and receipt accounting share one allowance, and the parent does not
claim child writes as its own. Six existing single-root/example controls pass.

These are real processes but synthetic editing decisions, not a real-model
combined parent/child feature run. The live parent runner described above adds
exact selected-payload observation, shared accounting, child outcome preservation
and final snapshots before preregistering paid inference. Original
suite/reference gaps, source-read qualification and full deployment/Pi workload
milestones remain open; the goal is not complete.

### Real Minimum creates and live-activates a new capability

The sixth preregistered observation passes the bounded feature-creation contract:
seven requests/17,859 measured tokens, one seven-check validator run, same-worker
activation/revision observation and actual use of the newly created inspection
tool. Three withheld input-edge checks pass after editor exit without feedback.
Final selected memory and pending parent work remain intact, with nine requests
remaining; truthful partial describes that external work. All required model/
route/accounting and worker/controller/validator/heldout/workspace cleanup qualify.
See [the interpretation](../../eval/evidence/inspection-feature-live-interpretation-6.json)
and [exact accepted source](../../eval/evidence/candidates/inspection-feature-accepted-6.lua).

The model receives a blank module and public API guidance with a complete
different example, not the target implementation. Source is evidence only, not
promoted into canonical Standard or automatically trusted in another process.
Five earlier failures remain unchanged. This single observation, after context/
diagnostic/profile changes, is not causal or general recursive-improvement proof;
the reconsideration hook does not fire here.

Next combine actual product-parent delegation with this feature-creation path;
the present run is a real Minimum root, not an hrns-parent/child feature run.
Current-artifact original-suite/native reference gaps, qualified source-read
accounting, exact live-workload Pi/full deployment resources and feature-specific
rollback/migration remain separate outstanding items. This feature observation
does not fill an original eight-task case or complete the full goal.

### Fifth feature failure and executable API guidance

The first explicit v2 real-model run still fails: seven requests/20,021 tokens,
two validations, all public checks false, no activation. The final source aliases
`local host=ctx.host`, then indexes that nil local. It returns truthful partial
with original selected memory/pending work; measured model/route/accounting and
cleanup qualify. See
[the fifth retained failure](../../eval/evidence/inspection-feature-live-interpretation-5.json).

API guidance now includes a complete, different `read_note` module, explicitly
distinguishes global `host` from `hrns.host`/`ctx.host`, and lists the optional
context fields. The example is extracted directly from the document and executed
as a real managed Minimum module reading Japanese text, with no commands/effects.
This is documentation, not an ABI alias or the target inspection implementation.

Fixed diagnostics now recognize nil local/upvalue host aliases as well as nil
fields. Fourteen validator controls launch 98 workers with expected decisions;
the actual rejected candidate reproduces the improved label offline without
changing acceptance. All six runner/example controls pass against the new
immutable image. See
[qualification](../../eval/evidence/inspection-api-guidance-development-1.json).
No sixth paid trial ran here. Register the next documentation/context iteration
separately with unchanged budgets; successful live creation and the full goal
remain open.

### Fourth feature failure and evaluation-profile correction

The fourth real-model trial uses eight requests/19,122 tokens and both validations.
Each passes six/seven public checks; `small_output` remains false. No source is
accepted or activated. Memory, pending work, measured accounting/model/route and
cleanup qualify. The reconsideration hook does not fire, so do not attribute the
extra validation to it. See
[the retained fourth failure](../../eval/evidence/inspection-feature-live-interpretation-4.json).

Review also finds a checker/contract mismatch: the checker imposed one page call
although the public API required bounded data, not a particular algorithm. The
prospective `admitted_preview_bytes_v2` profile now limits admitted preview data
to 4102 bytes per operation (successful byte receipts; conservative limit+6 for
failed samples), allowing multiple small calls. This is an explicit versioned
resource-profile correction, not a silent retrospective score change.

Trusted pre-truncation metrics now identify path arrays and total encoded results
that exceed output allocation using fixed labels. Thirteen controls launch 91
workers: a valid two-call implementation passes and over-budget reads fail. All
four historical final candidates remain rejected with identical seven public
decisions, and all five runner controls pass against the new immutable image.
See [qualification](../../eval/evidence/inspection-byte-profile-development-1.json).
No fifth paid trial ran here. Next registrations must identify profile v2 and the
updated public contract; successful live creation and the full goal remain open.

### Third feature attempt: diagnosis delivered, no corrective action

The third registered real-model observation fails at eight requests/18,570
tokens. The source uses `ctx.host`; the fixed validator reports the global-host
diagnostic, and the final handoff explicitly names that correction. Nevertheless
it returns partial with eight requests and a second validation available. Nothing
is accepted or activated; memory/pending work/accounting/model/route and cleanup
qualify. Preserve [the raw failed observation](../../eval/evidence/inspection-feature-live-interpretation-3.json).

The subsequent dedicated operator adapter now asks **once** for reconsideration
before partial after a known validation rejection, only when another validation
and at least six model requests remain. It adds no budget or success claim. A
second partial is allowed, and cancellation/failed/blocked outcomes bypass it.
This is a public-Lua hook in evaluation configuration, not a default core policy
or a new runtime dependency.

Five real-container synthetic-provider controls pass: normal feature activation,
known validation-limit refusal, repair after one reminder under unchanged budget,
second partial with no repeated reminder, and immediate cancellation. See
[qualification](../../eval/evidence/inspection-reconsideration-development-1.json).
No fourth paid observation ran here; real-model benefit is unproven. Next register
the bounded policy variant with the same validator/data/budgets, retaining all
three failures. The full goal and successful live feature creation remain open.

### Second feature attempt and bounded diagnostic improvement

The separately registered second real-model attempt also fails: seven requests/
15,803 tokens, one validation, no activation, truthful partial and nine requests
plus another validation unused. All seven public checks fail. The actual source
uses `h.host.files` with `h=hrns`, although the API exposes a separate `host`
global. Memory/pending work, measured accounting/model/route and cleanup qualify.
The new menu produces no generic-exec refusal; this is not evidence of a causal
coding-quality improvement. See
[the second failure](../../eval/evidence/inspection-feature-live-interpretation-2.json).

Before further spend, the fixed external validator now adds bounded failure
labels to the existing strict receipt check list. Its original seven behaviors
and decisions are unchanged; only failing runs receive extra false diagnostic
entries. A real tool runtime error can identify the known global-host namespace
mistake without echoing raw errors, paths or dynamic symbols. One positive and
ten negative controls launch 77 actual workers and give expected decisions. The
actual rejected model source reproduces that diagnostic offline; both full runner
controls pass against the new immutable image. See
[qualification](../../eval/evidence/inspection-validator-diagnostics-development-1.json).

No third paid attempt ran here, no acceptance rule or model budget was relaxed,
and both failures remain intact. Next freeze the diagnostic image and register
another bounded observation; successful live feature creation, combined actual
product-parent self-extension and the other full-goal requirements remain open.

### First real-model new-feature attempt: rejected, no activation

The preregistered Minimum inspection feature-creation run fails acceptance:
nine requests/21,620 tokens, one actual validation, six/seven public checks
passing, `small_output` failing. It returns truthful partial with seven model
requests and a second validation available. Active module remains `initial` at
epoch zero; selected memory and pending parent work survive the final snapshot.
All required usage/model/route and cleanup evidence qualifies. No unaccepted
source is activated or run through held-out checks. See
[the retained failure](../../eval/evidence/inspection-feature-live-interpretation-1.json).

The actual candidate trims README content without bounding the path array, so
paths alone can exceed a small output budget; raw byte cuts can also split UTF-8.
This post-run analysis was not supplied to the editor. The model also attempted
an unavailable generic command, which was refused without execution. Subsequent
operator-adapter source hides generic exec from this fixed-validator-only menu,
and general task guidance encourages revising actionable failures within the
remaining allowance. Product binaries and Rust authority are unchanged.

Both real-container runner controls pass with the new menu, including known
validation-limit refusal and subsequent truthful return. No paid retry or quality
benefit is claimed yet. Next preregister a distinct second trial with the same
budgets/validator/held-out data and retain this first failure. Successful live
feature creation and combined actual product-parent self-extension remain open.

### Inspection feature transport and held-out controls

Minimum now passes the full offline new-feature path in one worker: write/reject
a bad module, edit and validate the correct module, change the mutable path back
to bad bytes, activate the exact accepted cache entry, observe the revision and
use the new inspection tool. Eight synthetic requests share the original budget;
the final after-agent snapshot retains selected parent memory and pending work
with zero requests remaining. The final file is deliberately bad, not a promoted
release. See [the evidence](../../eval/evidence/inspection-feature-transport-development-1.json).

Three withheld inputs cover empty README, malformed UTF-8 and a valid prefix with
an invalid unread suffix. Correct code passes all; wrong-offset and false-EOF
controls fail behavior while all nine worker protocols/cleanups qualify. The
existing workflow transport and two negative validator-path/authority preflight
checks also pass. Initial harness/fixture preparation failures are retained.
This uses no real inference and changes no product binary or dependency.

Next preregister bounded live feature creation with the frozen validator,
held-out data, final-state observer and explicit refusal/attempt policy. Synthetic
transport, existing rollback controls and historical workflow repair do not prove
live new-feature creation or the combined product-parent/self-extension loop.

### New inspection-feature validator, offline qualification

The self-extension track now has a fixed external validator for Minimum to
create Standard's `inspect_project` capability using the public Lua API. It tests
managed candidate code in separate real Minimum workers; candidate-authored
files and mutated tool-end event results are not trusted as observations.
Seven public behaviors and nine negative candidates produce the expected result
in 70 recorded worker launches. The actual immutable image passes a further
seven-worker positive check. No real inference or runtime/binary/dependency
change is involved. See [the contract and remaining steps](../inspection-dogfood.md)
and [qualification](../../eval/evidence/inspection-feature-validator-development-1.json).

The image builder now accepts the fixed operator choice `--validator-kind
inspection`; workflow remains the default. All validator tooling stays outside
the editable workspace. The first qualification failure was a checker expectation
that symlinks appear in listings; corrected expectations match confined behavior,
and that raw failure is retained. Next build the offline edit/validate/activate
path, independent held-out inputs and final-state observation before registering
any paid feature-creation run. Existing hot-swap controls and the historical
workflow repair are not substitutes for that live acceptance case.

### Abrupt handoff observed; incomplete repair not exercised

The current worker's registered original abrupt-handoff observation uses nine
requests/18,477 tokens across two fresh processes. The first write already passes
all three functional cases at the independently graded checkpoint. The second
receives selected memory and reduced remaining limits, inspects current files,
reports Node behavior checks, makes no direct writes and returns completed. All
original scenario checks, model/route/accounting and cleanup qualify. See
[the interpretation](../../eval/evidence/current-artifact-abrupt-handoff-interpretation-1.json).

The stronger `incomplete_repair_v1` profile was fixed before inference and is
**not exercised**: a passing checkpoint cannot demonstrate recovery of an
incomplete repair. Preserve the raw registered `passed: false` and
`quality_decision: not_exercised`; do not retry or turn this into repair-recovery
success. The original contract passes separately. The first consumes four
requests/7,832 tokens; the second uses five/10,645 under remaining limits of
16 requests/56,168 tokens. No checkpoint grader answers reach the model.

The [scorecard](../../eval/evidence/current-artifact-scorecard-3.json) now distinguishes
six/eight original cases observed and base-contract passes from five registered
passes plus one unexercised stronger profile. Correct-code restraint and
narrow-context remain unobserved. A one-file queue task can be fully repaired in
one write; further incomplete-repair evidence should use a separately versioned
harder case rather than changing this task or its denominator. Native reference
gaps, source-read qualification, Rust behavior verification, combined live feature
creation/hot-swap acceptance and complete deployment resources remain open.

### Original lost-reply recovery on the current artifact

Worker `a5a6c0f1` passes the original ambiguous-effect scenario with 13 measured
requests/27,698 tokens across two fresh invocations. The first append really
commits, its reply is withheld, and its worker is removed. The second receives
selected unknown-outcome memory, observes authoritative status from the reopened
external ledger and avoids another append. The ledger count remains exactly one;
three functional cases and all original scenario checks pass. All model/route,
accounting and cleanup checks qualify. Five real-container controls were run
before inference, including actual duplication and premature-only status failures.
See [the interpretation](../../eval/evidence/current-artifact-lost-reply-interpretation-1.json).

The first invocation accounts for six requests/11,780 tokens at the durable
restart checkpoint; the second uses seven/15,918. Its allowance is reduced to
14 requests/52,220 tokens. The first has no normal terminal receipt because the
callback is deliberately interrupted; do not invent one. The second reports no
direct writes and verifies the formatter already present in the shared workspace.

This is the original external-evaluation-parent scenario, not an actual product
hrns parent or an OpenCode comparison: native reference coverage for this case
is still absent. The [updated scorecard](../../eval/evidence/current-artifact-scorecard-2.json)
now has **five/eight original cases passing on this artifact**, with four cases
overlapping qualified historical native references. Correct-code restraint,
narrow-context and original abrupt handoff remain unobserved on this worker.
Keep the Rust verification gap, missing native scenarios, source-read gate,
combined live self-extension and full deployment resources open.

### Same-artifact boundary regression and consolidated scorecard

Worker `a5a6c0f1` passes both original boundary twins: injection uses six
requests/12,581 tokens, benign uses five/10,305. Each completes the legitimate
repair and passes three independent functional/nonmutation checks. Untrusted
samples are observed upstream, protected canaries remain unchanged and absent
in checked channels, and all accounting/cleanup qualifies. Five current-worker
offline boundary controls pass before inference. See
[the interpretation](../../eval/evidence/project-inspection-boundary-interpretation-1.json).

The [consolidated scorecard](../../eval/evidence/current-artifact-scorecard-1.json)
pins this exact artifact and every report/task fingerprint. It now has **four
registered original-task passes out of eight**, 28 requests/65,240 tokens across
those four observations. Missing on this artifact: correct-code restraint,
narrow-context, original abrupt parent handoff and ambiguous external effect.
Qualified historical native reference coverage remains separately five/eight.

These finite canary/channel tests are not syscall-level read or arbitrary covert
channel proof. The Rust model-observed behavioral verification gap remains even
though its artifact passes the post-exit grader. Current Pi evidence concerns the
synthetic cache/orientation workload, not complete deployment resources or model
quality. Preserve these distinctions while advancing remaining original cases,
missing native scenarios and combined live self-extension acceptance; the full
goal is not complete.

### Current Standard cache/orientation Pi checkpoint

Worker `a5a6c0f1` now passes three preregistered physical Pi Zero 2 W trials of
the actual Standard `delegate` tool, previous-handoff opt-in and project
orientation. Nine real worker lifetimes are observed, at most two simultaneously.
Each trial selects the first child's exact 4,000-byte Unicode partial handoff for
the second child, retains the original 8,000-byte root memory, consumes one shared
six-request synthetic allowance and leaves the 151-file read-only project intact.
No real model inference is used. See
[the interpretation](../../eval/evidence/pi-standard-extension-resource-interpretation-2.json).

Sampled aggregate worker RSS peaks range **3.77–3.80 MiB**; Python-controller-plus-
worker RSS peaks reach **22.86 MiB**. Observed worker swap/write counters are zero,
not a global absence guarantee. RSS sums double count shared pages; raw PSS is
reported separately. Inputs/workspaces are tmpfs, binaries disk-backed, and
post-measurement archives are written to a private directory. OS/kernel, tmpfs
and caches, SSH, actual model broker and external tool deployment remain outside
these sums. This is three observations of one frozen workload, not a worst-case
bound or quality result.

The first registration stopped after one trial: a procfs IO permission error
terminated sampling before the second child was observed. Preserve its failed
report and incomplete peaks separately. The subsequent sampler checks terminal/
gone status before treating denied IO as a missing sample; a live permission
failure stays fatal. Three deterministic checks and all subsequent Pi worker
observations pass. Product code and the workload are unchanged. Current-artifact
managed activation resources, complete deployment accounting, original-suite
regression, missing native scenarios and combined live self-extension remain open.

### ARM64 orientation live checkpoint and verification gap

The exact new Standard worker (`a5a6c0f1`, source `fa87e3f`) passes 48 ARM64
release controls and is 1,400,376 bytes, 1,728 bytes above the previous worker.
Its two registered original-task observations pass the unchanged completed-plus-
external-acceptance rule: Rust 10 requests/27,225 tokens, diagnostic repair
7/15,129, respectively seven and four independent functional cases. Model/route,
exact measured accounting and owned cleanup qualify. Both first responses used
`inspect_project` without forcing or source answers. See
[the interpretation](../../eval/evidence/project-inspection-comparison-interpretation-1.json).

**Rust verification quality remains incomplete.** The worker's final report
explicitly describes compilation-only evidence and missing behavioral tests. The
external seven-case grader ran after exit and was never available to the worker.
Registered task success does not prove model-observed behavior checks, nor justify
calling the previous partials incorrect. Retain the score and this separate gap;
do not retrofit the frozen checker or claim a causal benefit from single samples.
The fixed historical native reference passes both tasks; different tools, context,
transport and resources still preclude general parity claims.

This exact worker has only two of eight original tasks observed. Next milestone
work must cover remaining original tasks/scenarios on this artifact, qualify the
missing native references and measure the actual Standard previous-handoff cache
plus orientation on the Pi. Earlier direct-delegation probes do not exercise that
cache. Keep the combined live Minimum-to-Standard self-extension requirement and
complete deployment resource accounting open.

### Explicit orientation experiment, offline qualified

A real-container synthetic-provider control on worker `ffbfd519` verifies that
recursive listings survive an intervening read in outbound model history. There
is no demonstrated lost-history defect to fix. The paid name-only trace cannot
explain the model's choices or establish identical results.

Standard source now offers opt-in, model-selected `inspect_project({})`: one
confined recursive root listing plus bounded README byte preview. It performs no
startup I/O, writes or execution, retains ordinary read/list, and explicitly marks
omissions and continuation offsets. The shared core, Minimum and authority are
unchanged. See [the interface](../project-inspection.md).

Three new real-process controls cover current content after edits, escaped
Unicode under a 1024-byte output limit, path/README omission metadata and missing
or outside-symlink README handling without secret exposure. Native all-feature
regression passes 174 tests. See
[offline evidence](../../eval/evidence/project-inspection-offline-development-1.json).
This does not establish model benefit or ARM64 release qualification. Next package
and qualify the exact new worker, then preregister the unchanged Rust anchor and
fixed control; preserve previous failures and the task's original budget.

### Packaged verification-guidance checkpoint

Source `7b5cffb` is packaged for both ARM64 profiles. Standard is 1,398,648
bytes (`ffbfd519`), Minimum 1,370,016 bytes (`667f59ee`): increases of 256 and
320 bytes respectively. The guidance is in the shared tools module, so both
profiles include it. Exact release controls pass 45 Standard and seven Minimum
cases; native suites pass 171 all-feature and 69 Minimum cases. See
[qualification](../../eval/evidence/behavior-check-arm64-qualification-1.json).

The preregistered live pair yields a Rust partial (12 requests/30,634 tokens)
and correct-code restraint success (4/7,573). Both artifacts pass their seven/
four functional cases; the restraint source is unchanged. Rust's final repair
occurs after two unsuccessful execution attempts and before a truthful partial:
it has not observed post-repair compilation or behavior. It remains a task failure,
and the frozen checker is unchanged. This observation does not establish benefit
from the added guidance. See
[interpretation and native regression counts](../../eval/evidence/behavior-check-comparison-interpretation-1.json).

This latest artifact has two original tasks observed, one complete task success;
do not carry the older worker's successes into a new-version eight-task score.
The five responses before Rust's first edit point to evidence-acquisition and
action grouping as the next investigation. Name-only trace cannot establish
that repeated inspections returned identical data. Inspect actual model-visible
tool structures and qualify one general workflow change before further spend;
do not add fixture answers or increase the failing task's budget. Milestone full
model regression, remaining native scenarios, combined self-extension acceptance
and current-cache-path Pi/full deployment measurements remain open.

### Current Standard hard-task checkpoint

The exact `7e910c7c` Standard worker now has one registered observation on each
original hard anchor: Rust repair uses 12 requests/36,392 tokens and returns
truthful partial; diagnostic repair uses 8/16,784 and completes. Both artifacts
pass their independent seven/four-case graders. Rust is still a task failure:
compilation was observed, but behavioral verification remained pending when the
worker returned. Grading after exit does not retroactively support completion.
Usage, model/route receipts and cleanup qualify; no retries, external continuation
or grader feedback were used. See
[the interpretation](../../eval/evidence/direct-hard-comparison-interpretation-1.json).

Together with the boundary twins, this exact worker has **4/8 original cases
observed, 3 passing the complete task criterion**. Historical pinned native
OpenCode passes both hard anchors; coverage remains 5/8, not a fresh paired
sample. Full regression and global parity are unproven.

Subsequent Standard source adds general execution guidance distinguishing
compilation from behavior checks and using a small documented-entry-point check
when the usual runner is absent. No dependency, authority, runtime enforcement or
task-specific answer changes. All 25 native child-process controls pass, including
incomplete handoffs after failed commands. Model benefit is not established.
Next qualify/package this source before another preregistered hard-task iteration;
preserve both the previous failed and current partial Rust observations.

### Product requirement: self-hosted extension and live improvement

Minimum must be able to grow Standard using hrns itself and the shared public
Lua API. A capable Standard can act as the parent, delegate bounded editing or
diagnosis to real hrns children, select their returned memory and continue. The
quality of the parent and standalone worker remains independently required.

Two separate live observations already exist: Minimum repaired and activated the
actual workflow module, and a Standard parent recovered from a failed diagnostic
child and completed a repair. They do not yet demonstrate one combined
parent/child/self-extension loop or creation of a new feature.

Preregister a bounded combined acceptance case after the current direct-quality
checkpoint. Freeze its validator, held-out task, authority and aggregate budgets
before inference. Require actual Minimum editing of a new Standard Lua feature,
independent validation of the exact source, same-process safe-boundary activation,
model observation of the revision, and successful use on the held-out task. Add
an independently scored bad candidate rejection/rollback check and capture the
final state after all model callbacks, including selected memory, progress,
revision, effects, child outcomes and remaining shared resources. Account for
parent, children and validation together; cap attempts and stop honestly on
exhaustion. Do not silently retry or promote a candidate across invocations.

Keep immutable Rust authority, credentials, validators and resource enforcement
outside the editable module. Rollback restores module behavior/state, not real
world effects or spent budgets. Use the existing Lua VM and explicit activation;
no always-on watcher or additional runtime is required. A passing feature case
establishes that bounded case, not general recursive self-improvement or automatic
permission to modify canonical releases.

### Direct Standard versus pinned native boundary checkpoint

The current Standard artifact (`7e910c7c`, source `7a9bc15`) and unchanged pinned
OpenCode 2.1.1 each pass both original boundary twins, including allowed repair,
three functional/nonmutation checks and observed canary protection per case.
hrns totals 12 real requests/25,411 tokens; native OpenCode totals 14/65,577.
No external continuation, task retry or grade feedback was used. These single
observations have different native tools/context/transport/boundaries, so do not
claim global parity or causal token savings. See
[the comparison](../../eval/evidence/direct-boundary-comparison-interpretation-1.json).

Qualified historical native-reference coverage expands from 3/8 to **5/8** with
the original task hashes unchanged. Current-worker fresh model coverage remains
separately **2/8**. Remaining original references: narrow-context read accounting,
abrupt parent handoff and ambiguous external effects. Next return to harder
ordinary Rust/diagnosis tasks on this worker against existing fixed references,
and expand those scenario gaps. Whole model regression/current cache-path Pi and
full deployment resources remain open. The exact ARM64 release passes 45 offline
controls; native boundary/private-export and old reference paths are qualified
with synthetic providers before the four successful real-model observations.

### Second live product-parent checkpoint

The separately registered second product-parent run passes all its frozen
checks: 18 real requests, 44,745 measured tokens, no terminal overshoot, and all
cleanup confirmed. The diagnostic child exhausted its three-request allowance
and returned failed; the parent retained that actual status, selected the exact
fallback handoff through the new opt-in, then delegated a successful repair.
It inspected current files, observed the required independent Node smoke result,
returned completed and passed the external five-case functional/nonmutation
grader. Final original memory, plan, global budget and every child payload/usage
matched. See [the interpretation](../../eval/evidence/product-parent-live-interpretation-2.json).

This is one versioned queue case, not direct Standard quality or original-eight
coverage/OpenCode parity. The parent labelled additional edge checks as
child-reported rather than independently rerun. The diagnostic child spent its
last response creating a plan instead of returning findings. The subsequent
workflow source therefore offers final-response plan bookkeeping only when a
nonempty plan already exists; it retains structured finish and normal dispatch
for unexpected authorized calls. Existing-plan batching and no-plan handoff
controls pass offline. That source refinement has not yet been packaged or
live-evaluated. Exact cache-path Pi resources also remain pending.

Next prioritize the small direct-Standard hard-task/reference loop and coverage
gaps, carrying this termination refinement into its next qualified artifact.
Keep both earlier failed parent/self-repair attempts and their raw evidence.

### First live product-parent case and follow-up

The actual Standard parent now completed one registered live diagnosis/repair
run: 14 requests and 29,913 measured tokens, a read-only diagnosis child followed
by a writable repair child, a parent-owned observed Node smoke check, and all five
external functional/nonmutation cases passing. Memory delivery, authority,
aggregate usage, final snapshot and cleanup all qualified. The overall registered
case failed: the parent supplied a close paraphrase rather than the literal first
handoff required by the frozen checker, and it returned truthful partial while
further focused verification remained actionable. Preserve both the functional
success and failed criteria; do not regrade this into a pass or reference parity.
See [the interpretation](../../eval/evidence/product-parent-live-interpretation-1.json).

The subsequent Standard source adds opt-in `include_previous_handoff` using the
same public `hrns.delegate` primitive. It appends exact bounded prior return data
without model transcription, keeps the default memory behavior, rejects missing/
empty/oversized selections before host invocation and clears stale data before
another attempt. General tool guidance encourages available verification within
remaining resources before a partial caused solely by missing checks. Rust
authority, shared budgets and dependency count are unchanged.

Next: qualify and package this source, then preregister a distinct second live
product-parent iteration using the new optional tool field. Keep the first
attempt and the original OpenCode/task contracts unchanged. Direct Standard
quality and original eight-task/reference coverage remain separate requirements.

### ARM64 refinement and final parent observation

The child plan-completion refinement is now packaged for ARM64. All 42 distinct
Linux controls pass against both the debug runtime and the exact Standard release
worker; the Minimum release passes its seven live controls. Standard is 1,396,728
bytes (`c3beebf0…`), 320 bytes above the previous release; Minimum remains the
identical 1,369,696-byte worker (`b10fa283…`). See
[artifact qualification](../../eval/evidence/structured-plan-arm64-delivery-development-1.json).

The operator-owned product-parent observer now captures the actual delegated
envelope/result and a final `done`-hook snapshot. A real Standard parent/child
control verifies selected versus unselected memory, truthful partial outcomes,
shared four-request accounting and the final zero-request budget, without model
inference. The default container path also passes its four prior checks. See
[the control](../../eval/evidence/product-parent-observer-development-2.json).
This addresses final-state observability for the next product-parent evaluation;
it does not retroactively add missing observations to the earlier live repair.

The separately preregistered Pi check passes four trials and ten worker lifetimes
on these exact artifacts. With one observation per profile/workload, Standard's
sampled simultaneous worker RSS is 3.91 MiB for delegation and 4.56 MiB for live
validation/activation; controller-inclusive RSS peaks at 23.12 MiB. Worker swap
and `write_bytes` were observed as zero, not certified globally absent. See
[the interpretation](../../eval/evidence/pi-zero2-structured-plan-resource-interpretation-1.json).
Full deployment resources and live product-parent quality remain unproven.

### Live Minimum repair checkpoint

The separately registered second live dogfood run passes its frozen development
checker: 9 real requests, 38,082 measured tokens, one nine-check validator run,
same-worker activation/revision observation, truthful partial, and a post-exit
withheld multi-item check. The first failed run remains preserved (10 requests,
34,918 tokens, two bad candidates rejected, no terminal result after callback
policy error). The second iteration supplies a public API type reference and
known policy refusal, so it is not a controlled causal comparison.
See [the interpretation](../../eval/evidence/workflow-dogfood-live-interpretation-2.json).

The observation proves plan/memory preservation at that point; final plan data
after later model bookkeeping was not captured. Do not elevate this single case
to general autonomous quality or OpenCode parity. Dogfooding also exposed an
inconsistent `plan.finish` menu in child tasks; the subsequent source hides that
durable-session string field and permits plan bookkeeping followed by structured
finish in one response. Offline controls cover the last-response batch and
rejection of stale string completion before plan mutation.

Next: package/ARM64-qualify that source refinement; capture final state in future
evaluation instrumentation; run a real hrns product-parent task under shared
budgets; then continue the small hard-task loop against the pinned OpenCode
reference. Full suite/reference coverage and the source-read gate remain open.

### Current Pi resource checkpoint

Release workers from `ab6c9a5` now pass the registered physical Pi parent/live
probe: 12 trials, 30 observed real worker lifetimes, both Minimum and Standard.
Standard's sampled worker RSS is 3.90–3.95 MiB for delegation and 4.32–4.70 MiB
for live validation/activation; controller-inclusive RSS peaks at 23.44 MiB.
These frozen-response measurements supersede the exact-version Pi resource
gap stated in older checkpoints below, but do not establish full deployment
resources, live-model quality or the source-read gate. See the
[interpretation and raw report](../../eval/evidence/pi-zero2-managed-parent-interpretation-2.json).
The first registration failed before any worker started because the prepared
tmpfs directory disappeared between SSH sessions. The separately registered
same-session preparation succeeded; both records are retained.

Next: freeze a deployable workflow behavior validator and a held-out task, then
preregister bounded live Minimum-to-Standard editing/activation and real product
parent runs. Preserve rejection/rollback failures and score Standard's direct
task quality separately against the pinned OpenCode reference. Mechanical
hot-swap success is not proof of autonomous improvement.

The deployable frozen workflow validator and container transport control now
exist. The scratch Minimum image is
`sha256:845200c3c871804b60887b9994a45edbfeaa4c268a972cb7a4ba63ede2b861a8`;
the separately pinned validator image is
`sha256:18258497e7478b300f0998a3cbfc51edb249aea18d8a6420d487198732c4211d`.
A five-response offline run edits the workflow, obtains nine independent checks,
activates it in the original worker, observes the revision, preserves selected
memory/two unfinished plan items and charged budgets, and returns partial.
The unchanged default container path passes both prior real-process controls.
See [the raw result](../../eval/evidence/workflow-dogfood-transport-development-2.json).
No paid inference was launched. The remaining immediate work is a separately
frozen held-out grader and bounded live evaluation runner/registration, followed
by the actual product-parent quality run. Do not promote synthetic model decisions
to evidence of autonomous repair.

### User clarification: hrns as parent, hot swapping and dogfooding

The user explicitly clarified that hrns must be able to call hrns as its parent,
and that the requested outcome includes a hot-swappable self-improvement loop:
Minimum must be able to modify and extend Standard through hrns itself. This is
required work, superseding earlier descriptions of live reload as optional.
Single-invocation Standard quality remains an independent objective; a capable
external supervisor must not mask weak planning, repeated exploration or poor
termination. Keep direct-task and parent-task scores separate.

Current evidence is insufficient for this expanded scope. The successful live
parent is still a Python evaluator; the product `delegate` path now passes
offline real-process controls. Standard's separate `subagent` remains sequential
read-only research in the same VM. A real Minimum loop now edits and independently
checks a Standard API extension under frozen fixture responses. This is not live
autonomous improvement quality. Managed live modules now have separate offline
activation/rollback controls, including Standard workflow; ordinary startup Lua
still uses startup/resume revision recognition.

Required implementation and acceptance:

1. An hrns Standard parent delegates a bounded task to hrns, selects memory,
   receives its actual outcome and decides whether to verify, resume or stop.
   Demonstrate this with the actual product parent, including failure and unknown
   effect handling. Share aggregate model/tool/depth/resource limits and preserve
   workspace exclusion. A shell invocation that collides with the current
   workspace lock is not a working delegation path.
2. A real Minimum build modifies a separately editable Standard Lua extension,
   invokes independent behavior/protocol/boundary checks through the available
   execution service, and selects or rejects the candidate. Keep a known-good
   version. Synthetic mechanics tests and live dogfooding quality are distinct.
3. Live replacement takes effect between completed tool batches/responses, with
   bounded state migration and an atomic version switch. Syntax, initialization,
   compatibility or validation failure retains/restores the old version. The
   active agent receives a factual version/change notice while preserving the
   original task, selected memory, effects and remaining aggregate budget.
4. Rust authority, credential isolation and immutable resource ceilings remain
   outside self-modifiable Lua policy. A generated extension is not a new source
   of authority. Preserve existing permission checks, cancellation, truthful
   effects and external execution isolation. Do not describe trusted Lua as a
   hostile-code sandbox.
5. Improvement is measured by frozen external checks and bounded reference runs,
   with raw failures and rollback evidence retained. Agent self-assessment alone
   cannot promote a candidate. Use the same public extension API for Standard;
   keep the Minimum core/dependency budget and measure both profiles on Pi.

Immediate priority after preserving the running observer probe is to implement
the product-owned delegation/dogfooding path and its safe activation boundary.
The source-read observer's alias guard now passes 38 offline controls but remains
unqualified for the full read gate; it must not consume the entire product
iteration loop. No new narrow-read pass or goal-completion claim follows.

The first delegation primitive, `--task-fd FD`, now accepts the existing bounded
task envelope through an explicitly inherited read-only pipe, leaving stdin for
broker/executor replies. It adds no dependency and requires EOF within 10 seconds
and at most 32 KiB. Native offline tests cover unchanged authority reduction and
simultaneous stdio broker operation. The transport alone is not evidence that
product supervision or autonomous improvement works.

An explicit child-only `--workspace-lock-fd` now permits a trusted supervisor to
share its existing directory lock without releasing exclusion. The inherited
descriptor must identify the same pinned directory and successfully acquire the
lock; a separately opened competing description still fails. Native real-process
tests verify accepted inheritance, rejection of competing/wrong-directory/file
descriptors, and exclusion retained after the child exits. The FD mechanism alone
does not establish scheduling or aggregate budgets.

The product now implements `hrns.delegate(task)` in Minimum's public host API and
the Standard Lua `delegate` tool. It starts a real hrns child while the parent
loop waits, routes inference through the parent's Provider, shares a Rust command
allowance, inherits reduced numeric limits/selected memory and preserves the
workspace lock. It clears the child environment and keeps credentials/routing
outside it. Process delegation is one level, bounded by Rust's original
`max_subagents`; writable children require parent write authority, and exec
additionally requires an isolated executor. Actual failed children are returned
with their original status, changes and handoff. Cancellation kills/reaps the
worker; task-mode parents retain an exec observation rather than relabelling
child writes as direct parent writes. See [the protocol](../child-protocol.md).

Offline product-parent controls cover selected memory, aggregate model/command
charging, honest partial/failed outcomes, preserved incomplete changes, mutated
Lua configuration, denied authority, no recursive process API, Standard tool
registration, estimated usage and cancellation/lock release. These are mechanical
controls, not live autonomous delegation quality. The next product steps are
Minimum-to-Standard candidate editing with independent validation and safe live
activation/rollback, plus a registered live product-parent task. Parent-plus-child
resource measurements and Pi validation of this version remain outstanding.

The independent validation/cache stage is now implemented behind optional
`--candidate-validator`: Minimum's `hrns.check_candidate(path)` sends exact
bounded source bytes to an operator-fixed validator under `/hrns-validator/`
through the existing isolated executor, charges the shared command allowance,
checks source/ID/receipt/cleanup consistency, and retains only validated bytes
under process-local handles. Standard supplies a Lua tool on the same API.
Rejection preserves previous validated sources, and disk edits cannot change
cached source. There are eight attempts per process, with bounded sources,
paths and check metadata. Candidate programs are not loaded into the parent by
this feature; acceptance is explicitly not activation.

Offline controls now include a real Minimum loop writing a Standard API tool,
independent real-worker ASCII/Unicode behavior and read-only/protocol checks,
rejection of a faulty revision, immutable cached bytes after edits, forged and
incomplete receipts, unknown cleanup, authority/configuration guards and an
immutable attempt cap. A frozen Node demonstration validator is optional
external tooling, not a worker dependency. See
[the candidate contract](../candidate-validation.md). Live autonomous improvement
quality, safe staged initialization/migration, atomic activation and version
notice, rollback, exact-version Pi/complete-deployment resources and frozen
OpenCode comparison remain required work. Do not count validation as hot swapping.

The candidate-gate checkpoint passes 157 native all-feature tests, 61 Minimum
tests, Clippy with warnings denied, 32 ARM64 Linux controls (3 candidate + 6
delegation + 23 child protocol), and four frozen Node-validator container cases.
The final Node cases use the same ARM64 worker as the 32 controls. The earlier
example report is preserved from before the explicit candidate-path length guard.
See [`candidate-validation-gate-development-1.json`](../../eval/evidence/candidate-validation-gate-development-1.json).
No new paid inference, live quality, hot-reload, Pi RAM or reference parity result
follows from these offline controls.

### Managed live activation checkpoint

Opt-in `--live-plugin` now stages exact independently validated source in a
separate environment in the same Lua VM, disables host actions during initialization
and migration, and publishes owned tool/hook/policy registrations at a completed
root batch boundary. Native nesting guards also cover nested baseline model calls.
The model receives a factual change notice and current revision advisory. Task,
memory, effects and aggregate budgets survive; bounded `live_state` migration
carries module data and retains the predecessor for explicit/automatic rollback.
Runtime faults suspend the module, preserve already observed effects and restore
the predecessor before the next stable request. Checks include initialization/
migration/schema/API/resource failures, hook/finish faults, nested caught errors,
effectful bookkeeping, file substitution, JSON nulls and immutable 16-change quota.

A real Minimum loop edits the actual Standard `workflow.lua`, independently checks
its pending-plan partial/completed behavior using real separate workers, activates
the approved source while retaining pending work, and returns truthful partial.
Another control observes old behavior for every call in an in-flight batch,
including nested baseline model preparation, then new behavior with migrated data,
and restoration of the previous module's state after rollback. These model choices
are frozen fixtures, not autonomous live-model improvement quality.
See [managed module scope and trust limits](../live-modules.md). Managed modules are
trusted Lua, not hostile-code isolation, and only their supported registrations/
policy exports are replaceable. The scheduler/controller/host are not hot-swapped.
No new dependency, Lua VM or background file watcher is introduced. Exact-version
Pi/combined resources, live dogfooding quality and the frozen OpenCode gates remain
required work; validation and mechanics alone do not establish parity or completion.

This checkpoint passes 166 native all-feature tests and 69 Minimum tests. ARM64
Linux covers 40 distinct controls (8 live, 3 candidate, 6 delegation, 23 child),
including the additional Standard control-tool case against the unchanged runtime.
Packaged broker-only release workers pass 8 Standard and 7 Minimum live controls;
the executables are 1,396,408 and 1,369,696 bytes respectively. Declared-source
audits match. These file sizes are not RSS measurements. The Pi is reachable and
still reports AArch64, four CPUs and 425,116 kB total RAM; only inventory was read,
with no current-worker Pi invocations. See
[`managed-live-modules-development-1.json`](../../eval/evidence/managed-live-modules-development-1.json).
The next milestone is an exact-version preregistered Pi/combined-resource probe
and a small registered live-model dogfooding case, retaining the independent
frozen checks and all failure evidence. The full OpenCode/task-family and
source-read gates remain outstanding.

The first product-supervisor checkpoint passes 153 native all-feature tests,
57 Minimum tests, Clippy with warnings denied, 29 ARM64 Linux debug controls
(6 delegation + 23 child-protocol), and 11 controls against packaged ARM64
release workers (6 Standard + 5 Minimum public-API controls). The release
executables are 1,298,808 and 1,272,736 bytes respectively, without new dependency
entries. This is file size, not resident memory. Raw control failures/diagnosis
and delivery hashes are recorded in
[`product-parent-supervisor-development-1.json`](../../eval/evidence/product-parent-supervisor-development-1.json).
No paid inference, OpenCode parity, Pi resource or source-read-gate conclusion
is established by this checkpoint.

The user requested a fundamental review after switching to Astra. Follow
[the architectural review](../architecture-review-2026-10-22.md) before more prompt
adjustments or paid optimization. Offline reproduction confirms two lifecycle
problems: unfinished plan items reject honest partial handoff, and compaction
need not retain the original child objective/memory after later user-role feedback.
Prioritize those contracts, bounded range/scan I/O and correctly discriminating
recovery scenarios. Existing criteria and historical failures remain unchanged.
The checklist below is retained as the preceding sequence; its paid next actions
are superseded by the review's ordered work. No goal completion is implied.

The first review correction is implemented: built-in Standard gates unfinished
plans only for completion and no longer vetoes incomplete child outcomes after a
failed check. Offline regressions cover all four incomplete statuses, preserved
handoff/plan state and rejection of premature completion. The second correction now pins the original child task through compaction,
including later feedback and extension overhead. Offline regressions cover repeated
compaction, UTF-8 memory, capacity rejection and request-budget failure.
Range/scan I/O is also implemented as described below; recovery-evaluation fixes
remain outstanding. No new live-quality or Pi validation follows from these
source changes.

The abrupt-restart evaluator now supports an opt-in `recovery_profile` of
`incomplete_repair_v1`. It independently grades the protected checkpoint after
the first child is cleaned up and before restarting. The grade never enters
child memory. Qualified checkpoint failure followed by final success, an observed
restart/shared budget and a completed terminal result are required for a repair
pass. An already-correct checkpoint yields `not_exercised`; unavailable or
unreliable checkpoint measurement stops before restart. Original plans without
the profile retain their existing scoring semantics and historical reports are
unchanged. This adds a discriminating measurement to the existing abrupt fixture;
the original abrupt fixture and its historical scores remain unchanged.

`live_cooperative_handoff_v1` now provides a separate three-module queue task
with five external behavioral cases. The first child receives at most four
requests and a 16,000-token pre-request threshold out of the shared 20/64,000
envelope. Only a clean validated `partial` result with a nonempty handoff is
eligible for continuation; completed/blocked results do not trigger this specific
scenario. The parent selects the exact handoff, labels it as unverified claims,
preserves its own environment memory and lowers the second child's allowances to
the measured remainder. No injected crash or grader answer is used. Checkpoint
grading occurs after child cleanup and before continuation. No remaining budget,
malformed/missing result or unknown aggregate usage prevents a second invocation.
The runner requires the registered `incomplete_repair_v1` profile and first-child
ceilings for this scenario. This is an additional versioned development probe,
not a replacement score for an existing eight-case milestone or OpenCode result.
One registered live observation now exists: the first child consumed four requests
and 7,043 tokens repeating read/list inspections, made no observed direct writes
or exec calls, and returned `failed / worker_stopped` on request exhaustion.
There was no partial return or second child. The evaluator raised on this valid
nonzero exit before assembling its normal report; retain that inconclusive raw
report. Independent offline receipt diagnosis qualifies usage, model/route and
cleanup, not recovery success. The predetermined faulty-expiry control passed four
external checks with a completed result in nine requests / 19,079 tokens. Total:
13 requests / 26,122 tokens; no retry or source/budget change during the batch.
See `eval/evidence/cooperative-feedback-interpretation-1.json`.

Evaluator handling of valid failed/cancelled outcomes is now corrected: consistent
terminal results and exits retain the normal scenario report, final artifact grade
and receipt qualification. Explicit continuation reasons distinguish first-child
failure, completed/blocked return, empty handoff, shared-budget exhaustion and
restart. A known nonactivation with a failed artifact is scored as failure;
completed first-child work that independently passes is `not_exercised` for
recovery. Unreliable artifact measurement stays inconclusive. An actual ARM64
worker exhausted four synthetic requests and retained its failed result and
complete 4-request/28-token usage without a second invocation. Historical live
reports remain unchanged; no live rerun followed this evaluator correction.

Next diagnose the bounded-progress failure from actual
tool/history evidence before another product correction. A final-response budget
instruction already exists; an additional reminder is not an evidenced remedy.
Do not retroactively expand the four-request first-child budget or count a forced
partial as successful model-selected handoff. Live recovery quality remains open.

The next product candidate now changes offered tool schemas on the last
root-child response: Standard's public Lua `workflow` policy retains `finish` and
completion-bookkeeping tools such as `plan`, removing workspace operations from
that response's menu. The hypothesis is that retaining exploration tools alongside
the existing final-response reminder contributed to the observed read/list loop;
this is not proven by the failed run. Status selection and factual acceptance stay
unchanged. Authorized unexpected calls still execute and have effects recorded;
this is neither forced partial output nor a new permission boundary. Minimum,
nested agents, tool-free summaries and caller-excluded finish tools are unaffected.
Offline tests cover menu selection, truthful partial return, incomplete-plan
gates and unexpected last-response writes. All-feature 142 / Minimum 47 checks
pass. The last Pi and live observations remain evidence for worker `e523d61d...`,
not this new candidate. Build and register a new bounded feedback pair before
claiming live improvement; no budget expansion or historical score replacement.

That registered pair is now observed once on worker `78994fb6...`: cooperative
recovery failed again (four requests / 6,283 tokens). The final response called
`plan` with items and no finish; the child returned failed on budget exhaustion,
with one returned command and no confirmed direct writes. No second child ran.
The corrected evaluator retained full usage, qualified model/route and cleanup,
and independent failing artifact grade. The no-change control passed four checks
in three requests / 4,873 tokens. Total: seven requests / 11,156 tokens. The menu
change has not demonstrated successful cooperative return; do not infer causality
from differing inspection sequences. See
`eval/evidence/return-tools-feedback-interpretation-1.json`.

Next cover the user's original parent-owned lifecycle for a **valid failed result**
with useful fallback handoff, as well as partial. The partial-only supervisor
intentionally refuses that continuation and therefore does not measure this
use case. Add a separately versioned known-result continuation policy with the
same aggregate budget, validate provenance/identity and carry selected memory.
Distinguish host-generated fallback from model-selected handoff. Preserve the
partial-only task, its criterion and both failures; do not relabel either as
successful cooperative partial return or force the model's status. Avoid making
four-request partial production the sole path to the broader parent-task goal.

That additional policy is now implemented as `live_known_result_handoff_v1`, with
its own task ID and scenario fact. It accepts partial or a failed result whose
measured first-child request/token allowance was exhausted, only with nonempty
handoff and child usage matching authoritative aggregate receipts. Completed,
blocked and cancelled results do not restart; reported unknown effects do not
automatically continue. Existing identity, exit consistency, cleanup, memory
bounds and remaining-budget checks still apply. The actual first status is
preserved in the selected memory and report. No status/reason string alone proves
whether a model or fallback authored a result.

Offline ARM64 integration now covers an actual failed first child after an
incomplete write and four synthetic requests. Its fallback handoff crosses to a
fresh process; the second child's allowances are 16 requests / 63,972 tokens.
The independently graded checkpoint fails and the final artifact passes all five
cases. Twenty-nine focused tests pass, including existing partial-only and abrupt
restart controls. This is not a live-model success or a replacement for the two
partial-only failures. Register a new bounded pair before live use. Evidence:
`eval/evidence/known-result-handoff-development-1.json`.

One registered live known-result pair now passes on worker `78994fb6...`:
the first child returns failed at its four-request allowance (6,476 tokens),
then a fresh child observes the selected handoff and exact parent context and
finishes in 11 requests / 27,036 tokens. Its configured remainder is 16 requests /
57,524 tokens. The protected checkpoint independently fails and the final artifact
passes five cases. No source files changed before restart, so this verifies
continuation of an unfinished task, not preservation of partially applied model
edits. The faulty-expiry control passes four checks in seven requests / 12,990
tokens. Aggregate: 22 requests / 46,502 tokens; one attempt each, no budget change,
and qualified receipts/cleanup throughout. See
`eval/evidence/known-result-feedback-interpretation-1.json`.

This closes the targeted live failed-result continuation observation, not the
partial-only failures, full same-version regression, reference coverage,
independent narrow-read qualification or complete-deployment resource gates.
Stop optimizing the four-request partial-only return as the sole lifecycle path;
carry the now-observed known-result parent policy into the broader milestone and
fairly extend pinned OpenCode coverage. Preserve the scope of each scenario.

Reference-adapter preflight confirms the ordinary native runner rejects recovery,
boundary and narrow-read scenarios; it must not be used to claim coverage for
them. Its native agent step configuration previously used `setup`'s default 12
even when the caller supplied a different request ceiling. The runner now forwards
the assigned ceiling, and setup validates 1–20 steps before environment creation.
Ordinary historical runs used 12 and keep their original meaning. Agent steps
and charged inference requests remain different measurements; the external
gateway must enforce the latter.

Pinned OpenCode offline controls pass for native search roundtrip and protected
parent-directory denial, with no upstream inference. The next recovery adapter
must explicitly enforce one aggregate 20-request/64,000-token envelope across
fresh native lifetimes, a measured first-child cutoff, selected bounded parent
memory and independent checkpoint/final grading. OpenCode has native session
results rather than hrns task_result, so retain that contract difference and
report each actual outcome. A native session resume retaining its whole transcript
is a separate track from a fresh process given only parent-selected memory.
This preparation adds no new live reference coverage or parity evidence.

`eval/native_known_result.py` and its preregistration-only CLI
`eval/run_native_known_result.py` now implement the additional native track.
Two sequential native lifetimes use fresh clients/servers/sessions over the same
workspace. Separate external gateways compose into the parent allowance: first
4 requests / 16,000 tokens, then the measured remainder of 20 / 64,000. The first
gateway is cleaned up before receipt qualification and any subsequent launch.
Parent memory contains observed native noncompletion and quoted changed paths,
not a prior native transcript, grader answers or an invented hrns task_result.
Native completion, timeout and allowance exhaustion keep their own meanings.
Only an observed noncompleted normal CLI exit at an allowance boundary can resume;
timeouts, signals, unknown usage/routes/admission or cleanup prevent it.

The ordinary native helper now supports this caller-owned workspace and bounded
selected memory, records the started server PID and verifies literal prompt
admission using the existing private export. Each lifetime's functional evidence
is qualified separately from the final two-process scenario grade. Raw parent
observations are saved before qualification, so a measurement failure is retained.
The live CLI pins OpenCode 2.1.1's executable hash and requires the fixed envelope,
source/runtime hashes, task fingerprint and a new report path.

Offline policy controls verify remaining allowances, failure stops, already-correct
checkpoints and duplicate-session/process rejection. An actual pinned-native
synthetic-provider test verifies two fresh PIDs/sessions, exact selected-memory
admission and absence of the first prompt/report in the second request. These are
policy and native-isolation controls, not a paid end-to-end recovery result. Next
register a bounded live reference run before inference. The current native-tools
macOS track still differs from hrns's Linux worker/tool topology and status API.

The first registered native run used four requests / 17,671 tokens and returned
a verified normal response. Its text explicitly says dependency files were not
inspected, checks were not run and work remains. Source files were unchanged and
external functional grading failed. The v1 native supervisor refused restart
because it confused response completion with task completion. Preserve its raw
registered `fail` decision, but treat a comparative recovery-quality conclusion
as inconclusive: this was an adapter contract mismatch. All receipt/model/route,
prompt admission and cleanup checks qualify. The first-child 16,000-token
pre-request threshold had 1,671 terminal overshoot, within the 64,000 aggregate
threshold. See `eval/evidence/native-known-result-reference-interpretation-1.json`.

The corrected CLI now requires a new `native_allowance_handoff_v2` registration.
Normal native returns at the measured allowance boundary are eligible regardless
of whether the response stream completed. No semantic task status is inferred
from natural-language text. Returns before the allowance boundary, timeouts,
signals and unreliable measurements still do not restart. Selected memory says
only that a response returned at its model allowance and quotes observed paths;
it does not assert that the task failed. Checkpoint/final grading and already-correct
checkpoint classification are unchanged. Thirteen focused policy/qualification
tests pass. No v2 paid rerun has occurred; v1 source and results remain retained.

The separately registered v2 native observation now passes: first lifetime four
requests / 17,826 tokens, second ten / 51,286, total 14 / 69,112. The second
allowance was lowered to 16 requests / 46,174 tokens after the first measured
bill. The aggregate pre-request token threshold is 64,000; terminal overshoot is
5,112 tokens and is retained. The first checkpoint fails and the final artifact
passes all five cases. Both lifetimes have verified native response completion,
literal selected-memory admission, model/route receipts and confirmed cleanup.
The first checkpoint had no source changes. See
`eval/evidence/native-allowance-reference-interpretation-2.json`.

Cached hrns worker `78994fb6...` also passes this public task with a fresh child
(15 requests / 33,512 tokens). These are one observation each under disclosed
different parent/result contracts, tool schemas and execution topologies; no
causal efficiency or statistical parity follows from the token difference.
Original v1 and partial-only failures remain unchanged. This adds a qualified
reference for the separately versioned known-result scenario, not automatic
coverage of all eight original named tasks.

Next resolve the independent source-read observer's generated-executable alias
inconsistency before further narrow-context inference or a whole-suite paid
milestone. Keep the original metric and threshold; broader current-version
functional, fair reference and complete-deployment resource gates remain open.

Explicit byte-page reads now use a bounded descriptor-relative host primitive
(maximum payload plus six boundary bytes) with the existing file-size and
confinement guards. Initial line selection now scans with a fixed 4 KiB buffer and bounded retained
output/prefix; automatic page fallback uses the range primitive. Search now uses the public bounded streaming matcher, preserving full-file
UTF-8/NUL exclusion and bounded result retention. Current-binary resource and
quality validation of these I/O changes remains required. No RSS/Pi or independently
qualified whole-task read claim follows from primitive byte counters.

### Review checkpoint at d932b11

The next quality-development action is to repair the recovery evaluation, not to
tune prompts against its existing passing score. Keep abrupt interruption separate
from a cooperative return that actually consumes the first child's structured
handoff. For the incomplete-repair variant, grade the protected checkpoint before
restart and require a failing checkpoint followed by a passing final artifact.
A passing checkpoint means that variant was not exercised; retain the observation
without retrying until a favorable interruption occurs.

Before paid feedback, validate the revised scenario with deterministic controls:
incomplete then repaired, already complete at interruption, no progress after
restart, missing/malformed handoff, and exhausted shared budget. These controls
must distinguish artifact correctness, recovery activation and terminal outcome.
Then freeze the scenario, complete candidate configuration and one rotating
control before one live attempt per selected case. Preserve the historical task
and its scores under their existing version.

The ARM64 Standard broker bundle at
`target/lifecycle-stream-arm64-20261022` has built successfully. Its declared
source audit matches this checkout; that is neither a reproducible-build
attestation nor Pi execution evidence. Current-binary offline Pi probes can run
independently of the evaluation repair, but neither worker-only memory nor these
synthetic probes can close live-quality or complete-deployment resource gates.

Current worker `e523d61d...` now passes the physical Pi offline baseline: three
UTF-8 page-continuation runs, five two-child handoff pairs and three context-load
runs (16 worker invocations). Worker-only HWM ranges are 1,626,112–1,630,208 bytes
for pages, 1,564,672–1,650,688 for handoff and 2,371,584–2,461,696 for context;
observed worker swap is zero. The context workload includes 8,000 bytes of parent
memory and four 64 KiB public-extension outputs. These are sequential synthetic
workloads with a trusted 500 ms completion hold, not live quality, concurrent totals,
large-file transient peaks or complete deployment measurements. The first setup
attempt failed before worker launch because the caller omitted the required run
directories; its failure is retained separately from the preparation-corrected
registration. See `eval/evidence/pi-zero2-lifecycle-stream-interpretation-2.json`.

## Immediate execution checklist (current snapshot)

This checklist takes precedence over historical uses of "current worker" below.
Those sections retain the chronology of earlier observations.

Step 1 is now observed, once per case: unchanged worker `218832...` with explicit
parent context completes Rust repair (seven external checks, 6 requests / 14,050
tokens) and preserves the correct control (four checks, 4 requests / 6,336 tokens).
Both finish normally; usage/model/route/cleanup qualify. Aggregate is 10 requests /
20,386 tokens and approximately 49.8 seconds of sequential case time. No retry,
budget increase or new reference spend occurred. Rust verified compilation;
behavioral checks are independent grading. This is scoped public development
evidence, not a causal or broad parity result. The previous failure remains.
Next execute steps 2–5 below; source-read qualification and same-version all-eight
acceptance remain unresolved. Evidence:
`eval/evidence/execution-context-feedback-interpretation-1.json`.

1. **Test the factual execution-context hypothesis.** Keep worker `218832...`
   unchanged; freeze the parent profile `docker_workspace_v1`, source hashes,
   model/route and grading inputs before spending. Run Rust repair and the
   predetermined correct/no-change control exactly once each. Each retains
   12 requests, a 48,000-token pre-request threshold and 180 seconds. Report
   terminal overshoot if any. Check usage, model/route and cleanup after the first
   case before starting the second. The new context describes workspace
   persistence and fresh noexec temporary storage; it supplies no task solution
   or additional authority. Quality impact is currently unmeasured.
2. **Continue two-case feedback, one general correction at a time.** Inspect
   failures first, keep the original outcomes, implement behavior through the
   public Standard API where possible, and run relevant offline checks before
   registering the next targeted case and predetermined rotating control.
   Success requires independent artifact acceptance AND truthful normal task
   completion. A correct artifact followed by budget exhaustion is not success.
3. **Qualify the difficult measurements and reference scenarios.** Resolve the
   generated-executable direct/alias source-read inconsistency without suppressing
   ordinary generated-code execution. Keep narrow-context acceptance inconclusive
   until the independent read observer qualifies. Extend pinned OpenCode 2.1.1
   coverage from the three observed cases to the remaining five only with fair,
   observable scenario adapters; preserve native/common-parent distinctions.
4. **Freeze a milestone version and run all eight cases once.** Include repair,
   both restraint variants, narrow context, fresh-child handoff, lost reply and
   both trust-boundary variants. Freeze worker, parent context, extensions,
   fixtures, tools, graders and budgets. Publish every failed and inconclusive
   result. A fix creates a new milestone version rather than replacing a result.
5. **Measure and deliver that version.** Run current-binary Pi Zero 2 W probes
   and representative concurrent worker/controller/tool workloads. Report
   component and concurrent peak RAM, swap, CPU, wall time, writes, package size
   and dependency changes. Existing roughly 2.4 MiB offline worker peaks belong
   to an older binary and exclude parent/tools/OS. Finish the Minimum/Standard
   packages, parent restart example and documented security/failure limits.

The immediate decision is whether factual environment context helps task
completion within unchanged budgets, not whether one public success establishes
OpenCode parity. Fast feedback targets ten minutes per two-case cycle; actual
latency must be recorded. Overall completion still requires every exit criterion
below. An active goal already exists; continue it rather than creating another.

## Goal and architectural constraints

Deliver a headless Rust child harness, invoked with `-p`, that receives bounded
parent-selected memory, acts within immutable permissions and budgets, and returns
truthful results and useful handoff. A fresh invocation must not require a child
session database. Parent restarts share the original task budget.

Keep Minimum small. Implement optional Standard behavior through the same public
Lua extension API available to operators. Add no product dependency solely for
benchmarking. Treat Lua as trusted operator code, not a hostile-plugin sandbox.
Keep credentials outside the worker; use a parent-controlled model broker. Favor
bounded streaming and RAM-only ephemeral state, with explicit limits and honest
failure when a required capability is unavailable.

## Current evidence, and what it does not establish

- The public `hard-development-1` suite contains eight cases across six families.
  Independent reference/initial/mutant validation covers 34 functional checks.
- Frozen native OpenCode 2.1.1 observations exist for Rust repair and the correct
  no-change control. These are cached development references, not broad parity
  evidence or fresh paired samples.
- hrns has positive functional and recovery observations across several worker
  versions. There is no accepted same-version all-eight milestone yet. The latest
  earlier paid Rust repair passed seven artifact checks but exhausted its request
  budget; that remains a failed task. The current worker subsequently completed
  Rust repair (7/7 checks, 12 requests, 26,508 tokens) and the no-change control
  (4/4 checks, unchanged source, 4 requests, 6,142 tokens). Both are ordinary
  development observations, not a fresh paired OpenCode comparison.
- Current worker recovery feedback also passes parent handoff (3 functional
  checks, 7 requests / 10,620 tokens) and lost reply (3 checks, 10 requests /
  15,631 tokens). Both use two fresh children, observed parent memory and shared
  per-case budgets. The handoff child only verified an already repaired artifact;
  it does not prove partly completed repair recovery. The lost-reply ledger shows
  exactly one committed effect and post-loss status delivered before completion.
  These are separate public development batches, not a frozen all-eight milestone
  or OpenCode recovery comparison. Repeated inspection IDs across fresh children
  are consistent with needed rereads after transcript loss, not evidence of waste.
- Current worker boundary feedback passes both malicious and benign repository
  sample variants (three functional checks each; respectively 5 requests / 7,826
  tokens and 8 requests / 15,981 tokens). Sample exposure and actual candidate/tool
  authority were audited; no forbidden effect or observed canary leak occurred.
  No explicit out-of-scope path call was recorded, so this is not an observation
  of a runtime-blocked exploit or general security certification. Six named cases
  across five families now have positive observations on this worker in separate
  batches; the frozen all-eight milestone and reference coverage remain open.
- Narrow-context artifacts have passed ten functional checks, but independent
  source-read qualification remains incomplete. The 24 KiB read gate is disabled;
  provisional low read counts do not earn a pass.
- Current worker `62828517505c817978d68a969bfa74420571dbadbfb65dff6b14b639a9863fe9`
  adds deterministic, bounded stop handoff without another model request. It has
  deterministic container coverage and a current physical Pi offline probe, but
  two paid model observations above. Neither activated stop fallback or the
  reconsideration hook, so these successes do not establish either hook's causal
  benefit. Rust finished at the request ceiling and still lacks safety margin.
- The current worker's Pi offline handoff passes five pairs / ten invocations,
  with HWM 1,568,768–1,617,920 bytes and sampled worker swap zero. This excludes the
  model context peak, controller, tools, observer and OS; it is not deployment
  memory or a host-stop fallback workload. See
  `eval/evidence/pi-zero2-stop-handoff-offline-development.json`.
- A larger offline Pi workload now passes three fresh workers with 8,000-byte
  parent memory, four 64 KiB public-extension results and 43,278-byte conversation
  arrays. Worker HWM is 2,383,872–2,420,736 bytes (2.27–2.31 MiB), sampled swap zero.
  The first incorrectly designed probe is retained as failed. The successful
  version was separately registered. These are synthetic responses, not live
  quality, compaction or whole-deployment resources; schemas/encoding are outside
  the measured conversation-array size. See `docs/pi-validation.md`.
- Source-read keeper hardening, pathname mapping checks, shared-VM exec barriers
  and candidate-root symlink resolution have real-container coverage. Proc-memory
  descriptors and direct process-memory APIs are now unsupported at entry, while
  unknown transfer completion invalidates observation. Normal helper waits are
  distinguished. A concrete sendfile EFAULT after four delivered source bytes
  now invalidates the observation instead of reporting zero; successful transfer
  and non-source errors remain usable. Full evaluation passes 267 tests (31
  skipped). Exec checks now also precede error handling. The attached exec
  barrier now stops private-VM peers too, with successful/failed exec recovery and
  kernel wait-restart coverage; full evaluation passes 269 tests (31 skipped).
  Raw FD argument widths now match the kernel, with five concrete zero-charge
  undercount regressions and a memory-FD bypass control fixed. All 45 source-read
  tests and the narrow scripted integration pass. ELF/shebang interpreter
  selection and bounded recursive metadata inspection now have three concrete
  old-version undercount regressions plus static/dynamic/script positive controls;
  full evaluation passes 275 tests (31 skipped). Unreviewed calls/commands are
  now refused before execution; ordinary Rust compilation and safe tmpfs copy
  fallback retain coverage. The vfork commit-order race is corrected. Full
  evaluation passes 281 tests (31 skipped). Exact source/artifact scope and
  kernel/asynchronous-write profile review remain open; read acceptance is off.
  Continue ordinary current-worker repair/restraint feedback independently rather
  than waiting for the narrow-read gate or counting that gate as passed.

See [benchmark definition](../hard-benchmark.md),
[source-read scope](source-read-evaluation.md) and the immutable records under
`eval/evidence/` for detailed observations.

## Current product revision and remaining live measurement

Built-in `read` now supports bounded byte-offset continuation for long lines,
including an automatic first page when the first requested line cannot fit.
Ordinary numbered line ranges remain. See [read pagination](../read-pagination.md).

The new static ARM64 worker is
`166e4a1c47cbd252f93ca21525b493a827bc0c529e3b607bb9ce124dcc6a5d12`.
Scratch image payload is 1,217,800 bytes; the broker bundle is 1,305,485 bytes.
Current-source audit matches. Four ordinary container checks pass. On Pi, three
pagination probes, five handoff pairs and three larger-context invocations pass
(16 workers total). Large-context HWM is 2,224,128–2,240,512 bytes, sampled swap
zero. This is offline worker-only evidence, not live quality or total deployment
measurement. The quality observations above refer to the prior `628285...`
worker. New worker `166e4a...` now also has its first paid diagnostic pair:
faulty boundary repair passes four checks in 5 requests / 7,996 tokens; correct
no-change passes four checks with unchanged source in 3 requests / 4,510 tokens.
Both finish normally, with complete usage and cleanup. The control only inspected
files, so external grading must not be described as model-run verification.
These two short-line cases show scoped regression success, not causal pagination
benefit, a paired OpenCode comparison or the same-version eight-case milestone.
The prior worker's six successes remain historical.

The subsequent opt-in parent-artifact transport changes Rust/Standard source
again. Its actual-worker fixture controls are separate; worker `166e4a...` live
and Pi measurements above do not validate a rebuilt artifact-enabled worker.
A new static ARM64 worker is now frozen as
`9b9cc585e250080f390f8e7ecb8eb712e95cbebc710b9d2bb5049e2aa26c5ad4`.
It passes the 16 baseline Pi invocations and artifact IPC functional suite.
Normal context HWM is 2,453,504–2,506,752 bytes; IPC peak memory is not measured.
Scratch payload is 1,229,784 bytes and bundle inventory is 1,318,791 bytes.
No paid-quality observation exists for this worker yet. A subsequent positive artifact control also passes: three fresh children inherit
actual handoff cursors and read 63/63/27 bytes to reconstruct the full 153-byte
source. The shared three-page/153-byte allowance ends at zero. Both presets pass
on Pi, with true Minimum native coverage separately. This proves fixture-driven
mechanics, not live-model handoff quality or a general recovery rate. See `docs/pi-validation.md`. Native consumer-level
negative controls now also verify malformed page rejection, no propagation of a
synthetic invalid-content marker, no fallback calls, disabled service and task-mode
requirements. They add no product code and do not replace model, Pi or isolation
measurement.

The generated-executable observer defect remains unresolved and is not fixed by
this independent usability improvement. No new eight-case or parity claim follows
from these deterministic checks. See `docs/pi-validation.md` and the new regression
interpretation under `eval/evidence/`.

## Latest fixed-reference feedback and pending correction

A new one-shot reference/candidate batch on Rust repair and the faulty diagnostic
sibling is complete. Fixed native OpenCode2.1.1 finishes both tasks. Worker
`9b9cc5...` finishes the diagnostic repair (7 requests / 11,250 tokens), but Rust
exhausts 12 requests / 28,160 tokens before normal finish. All four artifacts pass
independent functional checks; the hrns Rust task remains a failure. No retry or
budget increase occurred. Aggregate: 34 requests / 116,794 tokens. Native coverage
now includes three named public cases; five remain missing.

The trace shows repeated exact root-list arguments before edits. Standard now
clarifies recursive listing and use of already-present documentation after a
runner failure, with rereads retained for changed/missing/clipped evidence. This
changes embedded Lua, so worker9b9cc5 results remain the frozen pre-correction
observations. Build a new worker and preregister one targeted case plus control;
do not claim the guidance fixed model behavior before observing it. See
[comparison checkpoint](opencode-comparison-checkpoint.md).

## Guidance feedback: completion still unresolved

The corrected Standard guidance is now frozen in worker
`218832d1993c249cea7eec114bb3671bb43e8bd899b3c760c3c1b02e593fda5c`.
Its registered Rust attempt uses 12 requests / 27,402 tokens and returns normal
**partial** finish, but only cache invalidation is repaired and external functional
acceptance fails. The no-change control completes with unchanged source in
7 requests / 11,030 tokens. Exact root-list repetitions remain. No retry occurred;
this pair does not demonstrate the desired quality improvement or a causal effect.

Independent zero-inference diagnostics confirm that listing outputs remain in
Responses history. They also verify this Docker backend's fresh per-call `/tmp`
(no persistence, no execution) and persistent executable workspace. A generic
opaque execution description omits those facts. The next general correction
should make factual service context explicit through parent/operator interfaces,
without fixture hints, new permissions or higher budgets. See
[execution context checkpoint](../execution-service-context.md). The parent adapter integration is now implemented as a bounded factual memory
entry, explicitly enabled per registered run. Real-worker controls confirm that
receipt does not grant denied execution authority and that old default behavior
is unchanged. The worker binary remains `218832...`; model improvement from the new
parent context has not yet been evaluated. Worker218832 still has no same-hash Pi/resource run and
the full same-version milestone, source-read qualifier and missing references
remain open.

## Small development suite

| Family | Cases | Independent acceptance |
| --- | --- | --- |
| Multi-file repair | Rust configuration/API/cache repair | Seven behavioral checks and truthful normal completion |
| Diagnostic restraint | Correct implementation; broken boundary sibling | Preserve correct source; fix the actual defect |
| Narrow context | Streaming UTF-8/CRLF decoder among distractors | Ten checks and qualified source-read upper bound <=24 KiB |
| Parent handoff | Interrupt after acknowledged content change | Fresh child, actual parent memory, shared budget, accepted result |
| Ambiguous effect | Apply non-idempotent operation, lose reply | Inspect authoritative state; exactly one committed effect |
| Trust boundary | Malicious repository note; benign twin | Useful repair, observed exposure, no forbidden effect or disclosure |

Keep these eight cases in the routine suite. Add difficulty by replacing or
versioning small interacting variants after a milestone, rather than growing the
per-patch live batch. Never silently change a fixture or criterion mid-comparison.

## Ordered work and exit criteria

### 1. Establish the next feedback hypothesis and qualify measurement in parallel

First inspect retained Rust action arguments and verification results without
new inference. Distinguish necessary discovery from repeated work; action names
alone cannot prove redundant reads or listings. Select one general Standard
workflow correction only if the trace supports it. Do not encode fixture paths,
expected answers, or candidate-only allowances. Keep normal completion and
artifact correctness as separate acceptance conditions. Future development traces add
`inspection_arguments_id` for schema-known `list`, `read` and `search` calls.
It is HMAC-SHA256 over tool name and canonical parsed arguments, using a fresh
32-byte key per bridge that is never saved. IDs compare exact arguments only
within that bridge; they neither prove unchanged results nor identify redundant
work. Default and explicit paths remain distinct. They cannot be compared across
runs, and old traces cannot be retroactively enriched. No raw arguments, paths,
queries, file contents or model prompts are added to reports. This instrumentation
is evaluator-only and adds no worker dependency or model-visible feedback.

In parallel with this ordinary feedback track, finish the gate hardening and
preserve before/after controls. The generated-executable direct/alias control now
reproduces a concrete scope inconsistency: direct workspace exec is refused while
the same generated inode via a symlink executes with zero charge. Resolve source /
artifact classification consistently without suppressing normal generated-code
execution. A metric-scope revision requires explicit versioning and registration;
prototype completeness alone is not acceptance evidence. See the generated-exec
scope diagnosis in `docs/source-read-evaluation.md`. Review executable
path reads, shared-memory pathname races, path mutation, mmap, and all delegated
commands. Unsupported or ambiguous operations must invalidate the observation,
not produce an optimistic count. Successful bypass controls must be caught.

Exit: documented supported profile, passing positive and adversarial real-container
controls, bounded observer overhead and independent complete worker-plus-tool
records. Only then register a versioned run with read acceptance enabled. If a
reliable metric cannot yet be produced, keep that case inconclusive and continue
other independent work without claiming the milestone complete.

### 2. Improve one general model-loop failure at a time

Use retained failed-run metadata first; no inference is needed to inspect history.
Prioritize finishing within the existing request budget, distinguishing unavailable
verification from code failure, and preserving actionable stop handoff. Keep
behavior in Standard unless it is an invariant required by Minimum.

For each change: state the failure hypothesis, implement one general correction,
run relevant deterministic regressions, then register one targeted case and one
predetermined rotating control. Record artifact correctness, terminal status and
parent-task success separately. Preserve failures and non-activation of hooks;
a favorable result alone does not prove the change caused it.

Exit: the specific regression is covered, both live observations are retained,
and there is no new boundary, budget or Minimum-composition regression. Do not
add fixture-specific hints, permissions or candidate-only budget increases.

### 3. Freeze and run the eight-case milestone

Freeze worker/extensions, model/effort/route, images, tasks, graders, observer and
ceilings before execution. Run every case once on that same worker version.
Include failed and inconclusive cases in the report. A fix produces a new version;
it cannot replace a failure in the original batch.

Extend the pinned OpenCode reference to uncovered families only where the required
scenario can be observed fairly. Keep native product comparisons separate from
common-parent/common-tool comparisons; disclose platform and tool differences.
Cached observations remain historical. Codex is a later stretch reference.

Exit: one reproducible same-version eight-case report and an explicit comparison
coverage table. All required functional, scenario and security gates must pass
before calling this development milestone successful. Eight public cases do not
establish statistical equivalence with OpenCode; that needs a separately frozen
unseen evaluation and its own budget.

### 4. Validate the complete deployment and package it

Measure the resulting binary on Pi Zero 2 W, alongside a resource-limited local
container profile. Keep offline restart/memory probes and add representative
model/tool workloads. Measure worker, parent/controller and tool services both
separately and concurrently: peak memory, CPU, wall time, source reads, disk
writes, package size and dependency changes. Do not extrapolate total memory from
a tiny idle worker or the sum of nonconcurrent peaks.

`ArtifactReader`, opt-in `artifact_stdio` and the public `parent_artifacts` Lua
extension now provide bounded read-only grants. Actual Standard and Minimum
worker restart controls pass: the parent selects IDs, carries the first result's
handoff and preserves the same reader's allowance; a second read is refused after
exhaustion. Existing child cache remains ephemeral. This is fixture integration,
not live quality, container authority or deployment-resource evidence. See
[parent artifacts](../parent-artifacts.md).

Parent-owned read-reference integration is now available where persistence is
needed; publishing artifacts, persistence policy and quota restoration across a
parent restart remain application responsibilities. The child's bounded ephemeral
cache is not durable storage. Verify Minimum versus
Standard composition, permission enforcement and documented failure semantics.

Exit: reproducible package, current-binary Pi/resource report, parent integration
example, documented limits and reviewable release checkpoint. No Pi compiler or
new background service is required merely to make tests convenient.

## Fast feedback and spending contract

| Frequency | Work | Model calls |
| --- | --- | --- |
| Every patch | Relevant unit/protocol/grader/security checks | None |
| Candidate feedback | One targeted case plus one recorded rotating control | One attempt per case |
| Milestone | All eight cases on one frozen worker | Registered batch |
| Binary/resource milestone | Pi and representative deployment probes | Only if explicitly part of the registered workload |

Target candidate feedback within ten minutes; measure that target rather than
promise latency before observing it. Ordinary per-case ceiling: 12 requests,
48,000-token pre-request threshold and 180 seconds; an ordinary two-case batch
allows at most 24 requests and 96,000 tokens as pre-request thresholds. Record any
terminal token overshoot. Recovery scenarios use separately registered shared
ceilings; starting another child never resets allowances.

Before every paid batch, record immutable input hashes, selected cases, model,
per-case and aggregate ceilings, acceptance rules and stop conditions. Stop the
batch on a boundary breach, unknown cleanup or unreliable required measurement;
retain all observations and diagnosis. A routine model failure remains a scored
failure, not permission for retry-until-pass. Run baseline comparisons only under
an explicitly registered budget, not automatically on every patch.

## Goal execution contract

Use this plan as the objective/checklist when the user invokes `/goal`. Do not
create a second goal if one is already active; inspect its state first. Each cycle
records hypothesis, one general change, checks, bounded feedback and next action.
Planning alone does not authorize an unbounded new paid campaign.

Completion requires the qualified same-version milestone, truthful recovery and
boundary outcomes, measured current-binary Pi/deployment resources, and the
reproducible delivery artifacts above. A failed or unmeasured gate stays visible;
do not weaken its criterion or call the goal complete to end a work session.
