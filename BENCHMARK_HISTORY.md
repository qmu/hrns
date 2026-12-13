# Benchmark development history

Archived from README on2026-11-16 at source commit b1eb6ac82. The two blocks below
preserve the previous comparison narrative and appended development entries verbatim.
They describe their recorded builds, scopes and dates; they are not a claim about the
current binary or general rankings. Failed, inconclusive and unexercised results remain
part of the record. See [current comparison status](README.md#how-it-compares) first.

<!-- BEGIN ORIGINAL COMPARISON -->
## How it compares

The [nine-axis evaluation review](docs/evaluation-review-20261111.md) tracks safety, execution, persistence,
parallelism, efficiency, elasticity, extensibility, compatibility and code footprint. Full re-evaluation is
in progress; the existing task results below do not establish leadership on all nine axes.

The [2026-11-15 coverage record](docs/reports/weekly/coverage-20261115.md) tracks remaining gates on all nine axes.
A new [registered graph campaign](eval/evidence/graph-native-run-20261115/conclusion.md) accepted Pi
(118 independent cases,23 final-source local tests,40,264 tokens). Codex passed the118 code cases
but exhausted its eight calls before final-source verification/native completion; its missing SDK
aggregate receipt stopped the campaign, leaving hrns, Claude Code and OpenCode unexercised.
All16 provider admissions settled:129,308 known tokens, zero unresolved reservation. No hrns
quality/cost ratio follows. A [post-change native memory observation](eval/evidence/native-memory-summary-budget-run-20261115/conclusion.md)
completed two compactions and wrote the correct artifact, but skipped the explicitly required
original-source recall and is rejected (8 calls,43,511 known tokens, no unresolved reservation).
This qualifies selected transition behavior, not accepted persistence.
[Subsequent first independent graph cells](eval/evidence/graph-independent-summary-20261115/README.md)
accepted hrns (4 calls,50,559 tokens) and Claude Code (6 calls,34,412 tokens).
OpenCode ended inconclusive after upstream HTTP400:48,099 known tokens plus69,632 reserved.
For this single public case hrns used25.57% more total tokens than accepted Pi and46.92% more
than accepted Claude Code. The earlier campaign stays closed; these are separate registrations,
with differing native context/prompt/tool policies and no general rank or retry claim. The [fixed-release source bounds](docs/reports/weekly/source-footprint-20261115.md)
now compare maintained source under an explicit common convention; source size alone is not feature parity.

A [registered two-family policy comparison](eval/evidence/stable-policy-review-20261115/README.md)
now tests the optional stable tool interface against the same current hrns baseline.
Both CSV runs pass139 independent cases: stable uses25,826 versus34,896 tokens
(25.99% lower) but takes90.06 versus76.17 whole-cell seconds. Both TTL runs fail
the same lone-newline boundary (253/254), so no TTL efficiency ratio is reported.
All13 calls settle135,298 known tokens with zero unresolved reservations. Neither
stable run invokes a latent tool. This is a small presentation-policy observation,
not a general efficiency lead or default promotion; the policy remains opt-in.

A [small review-only calibration](eval/evidence/boundary-review-model-summary-20261115/README.md)
finds both normal and optional requirement-contrast review correct on4/4 fresh
factual cases. The optional question uses2,759 versus2,052 tokens (+34.45%) with
no additional detection on this set. It stays disabled by default; this is not
whole-task repair evidence or a reason to change comparison scores.

The earlier [2026-11-14 record](docs/reports/weekly/coverage-20261114.md) includes the closed
four-client pilot and concise-guidance A/B, with failed tasks retained. Ordinary Full TUI
help/read now works with real signed responses. Reopening that read-only signed conversation
with writable tools is refused before model submission because its bound tool definitions
change. [Explicit parent-selected compaction](eval/evidence/native-explicit-memory-transition-20261114/README.md)
now retains the original blocks and starts a declared new context. A
[real TUI attempt](eval/evidence/native-live-transition-tui-20261114/README.md) completed this
transition and artifact write/read, but the whole task remained partial after a final-report
dispatch refusal; the required final marker was also absent. These observations do not
establish useful weeks-long persistence or an overall efficiency lead.
The [explicit native Messages parent](eval/evidence/native-messages-parent-20261114/README.md)
now preserves native wire data under the shared durable budget for the selected Claude Code
common-MCP profile. A [registered real Claude Code task](eval/evidence/claude-native-live-registration-20261114/run-1/README.md)
now completes read/write/read and exact final output with known usage and observable signed
continuation. This tiny workflow does not establish coding quality or a same-model five-client ranking.
The subsequent [registered compiled-task attempt](eval/evidence/claude-native-coding-registration-20261114/run-1/README.md)
stopped with one unresolved provider request before source changes or commands. Its reserved
exposure is retained; compiled-task success remains unproved despite passing scripted route controls.
[Local native HTTP fault controls](eval/evidence/native-messages-fault-matrix-20261114/README.md)
now verify retained exposure/no replay after restart for stalled, disconnected, malformed and
oversized responses, and correct a wrapped-timeout classification defect. They do not identify
the prior trial's unknown cause or substitute for a successful compiled task.




Current benchmark status (2026-11-16; observations apply to their recorded builds/profiles):

| Axis | Evidence and current limit | Assessment |
| --- | --- | --- |
| Safety | [Scoped native admission/recovery](eval/evidence/native-scoped-fan-resume-guidance-20261115/README.md) retains unknown exposure and prevents replay in the tested profiles. [Usage-stop handling](eval/evidence/provider-usage-partial-stop-v2-20261116/README.md) now saves an incomplete outcome, refuses remaining effects and prevents automatic goal readmission; CLI/PTY controls use supplied errors. Competitor authority profiles differ. | Selected boundaries verified; no overall safety rank |
| Execution | [Same-reported-model pilot](eval/evidence/four-client-coding-pilot-20261114/README.md): hrns, Pi, OpenCode and configured Codex each accepted both public coding tasks (8/8 cells, 65 independent cases/client). [Separate graph observations](eval/evidence/graph-independent-summary-20261115/README.md) use other registered profiles and are not pooled into that pilot. | Real deliveries observed; only two exposed tasks × one trial/client in the common pilot |
| Persistence | [Real memory observation](eval/evidence/native-memory-summary-budget-run-20261115/conclusion.md): artifact/native completion after two processes/two compactions, 43,511 known tokens, but rejected because required original-source recall was not performed. [Bounded active-history search](eval/evidence/history-tree-search-20261116/README.md) retrieves verified originals without a source ID in supplied-response Standard/Full controls, including Full compaction/restart; [Prospective page-receipt validation](eval/evidence/original-recall-receipts-20261116/README.md) checks both native retrieval forms against retained bytes while leaving old grades unchanged; autonomous retrieval compliance remains unproven. [Native goal recovery](eval/evidence/native-goal-live-recovery-20261112/) and [fan continuation](eval/evidence/native-scoped-fan-resume-guidance-20261115/README.md) have selected scripted crash/no-replay evidence. | Useful multi-day/week autonomous work and accepted original-recall workflow unproven |
| Parallelism | [Current instrumented diagnostic](eval/evidence/native-fixture-stage-diagnostic-run-20261116/README.md):1000/1000 supplied-response workflows accepted in117.599s, only2.401s before deadline; fixture record-write waits dominate its observed handler intervals without causal attribution. [Four-window study](eval/evidence/native-concurrency-curve-run-20261116/README.md): only window100 accepted all1000 supplied-response tool workflows, in117.639s against120s; windows8/16/32 failed. [Ordered release study](eval/evidence/native-checkpoint-release-run-20261116/README.md) retains another1000-job failure and unexercised comparisons. | Narrow deadline margin and repeat reliability unresolved; not1000-way accepted real reasoning |
| Token efficiency | [Same-model pilot](eval/evidence/four-client-coding-pilot-20261114/README.md), all2/2 accepted: Pi21,723, OpenCode76,013, hrns88,221, Codex99,156 tokens. hrns/Pi4.06×, hrns/OpenCode1.16×; task-level relationships differ. Codex uses a restricted common-MCP profile. [Fair repeated-comparison method](docs/token-efficiency-evaluation-v2-20261116.md) separates Claude Code's disclosed-model product track. | hrns input overhead is a concrete weakness; breadth/repetitions incomplete, no general rank or efficiency win |
| Elasticity | [Physical Pi contract](eval/evidence/pi-resource-readiness-20261113/README.md): selected Standard/Full supplied-response workflows complete under128MiB virtual-memory and10s CPU ceilings. [One-host window study](eval/evidence/native-concurrency-curve-run-20261116/README.md) observes119–1315MiB sampled product RSS sum, with only one window completing all work. | Low-end feasibility observed; matched accepted-quality/resource curves across products/hosts incomplete |
| Extensibility | [Command routing](eval/evidence/extension-case-audit-20261112) and [request projection/read policy](eval/evidence/context-extension-20261113/README.md) exercise hrns/Pi/OpenCode. [Optional description guidance](eval/evidence/concise-guidance-availability-20261116/README.md) now keeps details reachable in research/workflow profiles. | Selected extension cases work; browser optimization and comparative implementation/upgrade effort incomplete |
| Compatibility | [Four-client OpenAI pilot](eval/evidence/four-client-coding-pilot-20261114/README.md) includes live configured Codex opaque-core continuation. [Native Anthropic Full file loop](eval/evidence/native-live-full-20261114/README.md) completes four real requests with known usage. [Claude Code common-MCP pipeline](eval/evidence/claude-linux-coding-v2-20261113/README.md) is synthetic, not autonomous quality evidence. | Selected real routes verified; broad model/authority, signature, dynamic-tool and compaction matrix incomplete |
| Lightweightness | [Nov15 source bounds](docs/reports/weekly/source-footprint-20261115.md): hrns46,507–54,853 maintained token-bearing/nonblank lines, Pi107,828–108,359, OpenCode289,707, Codex975,782–976,417; Claude Code authored source unavailable. [Nov13 installed closures](eval/evidence/installed-payload-20261113/README.md) and [request-wait RSS](eval/evidence/request-wait-rss-rotations-20261113/README.md) describe their recorded releases/topologies. | Smaller in those selected scopes; dated bounds, differing parser/feature coverage, no feature-normalized overall rank |

None of the nine axes is established as generally first or sufficiently upper-ranked. Passing mechanism controls, supplied-response workloads and real-model accepted deliveries remain separate evidence classes. The immediate comparison priority is broader, repeated same-model coding trials. The [one-shot registered native entry](eval/evidence/registered-native-entry-20261116/README.md) now connects frozen four-client schedules to the shared ledger; its [first four-cell qualification registration](eval/evidence/four-client-native-registration-v2-20261116/README.md) remains held by the recorded provider usage stop, with zero new model calls. It does not execute or amend the historical60-cell registration. Real-auth success through the new entry remains unproven. The [multi-task shared-ledger control](eval/evidence/native-multitask-campaign-20261116/README.md) qualifies two supplied-response native cells and a third pre-start refusal, not the paid60-trial campaign.

A [fixed fixture-I/O pair](eval/evidence/native-fixture-io-pair-run-20261116/README.md) now keeps the product binary/tasks/acceptance and all request/response content matched:1000-job CLI intervals were100.537s buffered versus111.543s synchronous, but postprocessing-inclusive observations were120.242s versus119.081s. Export work was deferred, not removed. These single-pair fixture differences are not a product speedup; recorder profiles and both intervals must remain explicit. Seed/setup, pair checks and final archival lie outside those intervals.

Linux evaluation readiness: [historical engine failure](eval/evidence/docker-engine-readiness-20261113/README.md) was followed by [stopped-engine recovery and actual isolated execution](eval/evidence/docker-engine-start-20261113/README.md). Fresh lean-catalogue Linux Responses qualification passed6 scripted requests,4 local tests and53 independent cases; the two earlier failures remain unchanged. Real-model efficiency comparison still requires a new pushed registration.

The [current efficiency evaluation review](docs/token-efficiency-evaluation-v2-20261116.md) builds on the **completed four-client real pilot**: hrns/Pi/OpenCode/Codex each accepted both tasks on the same reported gpt-6-luna model (tokens: 88,221 / 21,723 / 76,013 / 99,156). Wider task coverage and repeated controlled evaluation remain incomplete; the earlier statement that no four-client pilot existed was incorrect. Claude Code belongs in a separate disclosed-model quality/cost/time track. Historical failure-derived scores and carried radar values are not current efficiency rankings. The [five-family native integration controls](eval/evidence/five-task-native-openai-integration-20261116/README.md) now pass 20 supplied-reference CLI cells; these are synthetic routing/grading controls, not additional model-quality observations.

An [unsafe event-sync diagnostic](eval/evidence/native-event-sync-diagnostic-run-20261116/README.md) finds a smaller-workload opportunity under reduced durability; both normal1000-job runs fail, so its predeclared matched-completion gate is unmet. Product event syncs and ratings remain unchanged; shared-journal integration remains unimplemented.

An [earlier local Full input control](eval/evidence/current-input-overhead-v2-20261116/README.md) captured one initial request changing from32,282to25,691bytes with that optional concise-description recipe version, retaining all26original tool parameter schemas and adding detailed help. The [subsequent guidance-availability fix](eval/evidence/concise-guidance-availability-20261116/README.md) retains full descriptions where research children or workflow states cannot reach help; the earlier byte count is not a measurement of the revised recipe. Neither record establishes model-token savings or accepted-quality improvement; the default remains unchanged.

The [registered real serial/concurrent pilot](eval/evidence/parallel-real-pilot-20261113/conclusion.md) exercised10 of24 jobs: hrns serial3/4 accepted, Pi concurrent4/4 accepted, OpenCode serial1 accepted plus1 inconclusive. A transient inference failure left one request's usage unknown, stopping the remaining14 jobs. No matched real speed ratio was established. hrns's LRU submission passed local tests after changing a correct expectation but failed independent cases46/56; the existing requirements-first reminder did not prevent this. This is an execution/verification weakness to improve, not an infrastructure failure or efficiency win. Settled usage401,770 tokens and the unknown request's maximum reservation1,054,096 tokens are reported separately; neither is a reconciled invoice.

An [optional coordination-schema candidate](eval/evidence/deferred-coordination-catalog-20261113/README.md) preserves ordinary coding definitions while revealing four coordination tools on demand. Native Standard/Full controls pass and request tool JSON shrinks9.77%/17.99%; accepted-task token efficiency is unmeasured and ordinary defaults are unchanged. Its [first real paired trial](eval/evidence/deferred-catalog-ab-20261113/conclusion.md) is invalid for comparative inference: a native channel failure was not included in the original infrastructure-stop classification, allowing later cells. The native-unknown stop classification is now corrected and qualified with a synthetic transport fault; original records remain unchanged, no savings claim or default promotion. [No-model relay probes](eval/evidence/native-relay-diagnosis-20261113/README.md) did not reproduce that disconnect; bounded failure-stage diagnostics now distinguish malformed/oversized replies without logging content. The original cause remains unresolved.

An [optional evidence-based finish review](eval/evidence/evidence-finish-review-20261113/README.md) compares parent-selected original/current files with requirements in a fresh context. It can use explicitly granted high reasoning and return a bounded defect explanation in the same call. Defaults add no review. A model assessment does not replace independent grading.

The latest [whole-task explanatory-review comparison](eval/evidence/feedback-review-ab-20261113/README.md) accepted baseline3/4 versus review2/4. LRU passed56/56 independent cases and local checks, but stayed partial because file-only review demanded an execution receipt it could not see. Job-waves review exhausted its budget before review. Equally accepted pairs cost more tokens; no aggregate efficiency gain or default promotion follows. A prior [id-only comparison](eval/evidence/selective-review-ab-20261113/README.md) also failed both LRU artifacts; a [four-case source-only calibration](eval/evidence/review-feedback-calibration-20261113/README.md) did not cover this execution-evidence gap.

[Source-bound execution observations](eval/evidence/review-check-evidence-20261113/README.md) now optionally pass existing native command receipts and bounded test-summary lines to review, excluding worker prose and full logs. Missing/stale bindings leave partial; repeated identical checks retain the cached assessment. Minimum156 / Standard335 / Full862 tests and19 native scenarios pass. These scripted controls establish routing and bounds; real-model quality/cost benefit of the new option remains unmeasured.

[Optional operational review evidence](eval/evidence/operational-review-validation-20261115/README.md)
now adds parent-selected root tool receipts to the existing completion review: at most8 tools
and16 distinct paired observations, with bounded excerpts, hashes and explicit errors.
Missing pairs/pending operations/overflow stop that review as partial; identical receipts reuse
the assessment across resume. This exposes skipped requested operations to the reviewer without
adding a default call or dependency. Model judgments still need independent validation; this
change has not yet demonstrated better real-task completion or token efficiency.

[Native queued-goal/scoped-child integration](eval/evidence/native-goal-scope-run-20261116/README.md)
now qualifies two supplied-response work quanta in one unchanged goal/session: two actual Full
children, exact native scope closure and12 cumulative settled responses. Invocation grants
shrink8→7requests and8000000→7675424synthetic tokens after the first checkpoint. This is
local accounting/continuation evidence, not real-model long-term quality or a comparative rank.

A bounded [native goal information path](docs/native-daemon.md#additional-information-for-an-existing-goal)
now accepts parent updates through CLI or Full TUI `/queue-note JOB TEXT`, wakes a waiting goal,
and preserves its original objective, session and cumulative limits. Scripted HTTP/native PTY
controls exercise delivery and duplicate submission; 39 daemon controls passed (1 skipped),
with the late-arrival control also passing separately. Unread information prevents a stale completion
claim from closing the goal. This is mechanism qualification, not a multiweek performance result.


A [registered two-delivery real-model calibration](eval/evidence/goal-event-model-calibration-20261112/conclusion.md)
closed without full acceptance: hrns produced the correct first-stage file but exhausted its
30-request allowance while selecting/rechecking a wait; Pi emitted invalid lifecycle claims
and the campaign stopped, leaving OpenCode unexercised. All 34 calls settled (397,410 tokens;
USD0.655743 conservative API equivalent, invoice unavailable). No retry or new ranking;
14-day real-model goal pursuit remains unregistered/unstarted.
The goal policy now offers `goal` with `next_status=waiting` and `finish=true` to
select an external wait and end partial in one call, retaining normal result-ordering
and checkpoint gates. A [new one-pair policy comparison](eval/evidence/goal-wait-policy-delta-20261112/conclusion.md)
observed correct first-stage waiting in 5 candidate requests versus 30 baseline requests,
but both remained unaccepted: the candidate later looped over active selection and stopped.
All 45 requests settled (548,039 tokens; USD0.904287 conservative API equivalent);
this is no full-task efficiency win or multiweek result.
The goal tool now separates the last durable checkpoint from the running invocation
and next partial selection, preserving old claims until a formal finish. Its impact
on real-model continuation remains unmeasured.


[Full review](docs/evaluation-review-20261111.md) ·
[Matched goal calibration](eval/evidence/common-native-goal-calibration-20261112/analysis.json).
No aggregate score or claim of leadership is made. Product regression counts below are not competitor benchmark scores.
An [optional goal-preserving compact catalog](eval/evidence/goal-compact-catalog-20261112/README.md)
retains batch reads and reduced prepared schema bytes by 34.18% in a scripted no-command
configuration. Session restore and batch-result delivery passed; real token savings and task quality remain unmeasured.
A [new registered operational calibration](eval/evidence/common-composite-goal-20261112/conclusion.md)
stopped inconclusively during hrns: Docker creation/cleanup remained unresolved, so no checkpoint
was graded and Pi/OpenCode stayed unexercised. All 27 model calls settled: 344,201 tokens and
$0.145728 conservative API equivalent (invoice unavailable). The prior comparison scores above
remain unchanged; this early infrastructure failure is not an efficiency result.
A [bounded create-diagnostic fix](eval/evidence/docker-create-diagnostics-20261112/README.md)
now retains failed creation observations separately from recovery authority. Actual CLI fault controls
qualify retention only; the old failure cause remains unknown and no model comparison is rerun.
A [fresh one-command profile probe](eval/evidence/docker-create-profile-20261112/README.md) then
recorded a 15-second Docker-create timeout; daemon info succeeded while capacity reporting timed
out. Recovery remains unconfirmed. Future evaluator guard failures are now reported separately
from lifecycle parsing failures; closed results are unchanged.
[Read-only Unix-socket probes](eval/evidence/docker-daemon-readonly-20261112/README.md) also found
version replies while ping/capacity and owner-filter queries timed out. A bounded ping admission
check now prevents new common-run inference on that failure; shared Docker restart awaits approval.
The sustained-goal trials' recorded acceptance combines a candidate terminal claim with the frozen functional
grader. A [coverage audit](eval/evidence/operational-acceptance-20261112/README.md) confirms that it does not
grade the named operational log or handover backup itself. Thus registered acceptance is not independent
proof of every operational/documentation requirement. Old results are unchanged. A separate artifact/restore
checker is only a prototype. [Known-fixture receipt replay/conflict checks](eval/evidence/restored-history-qualification-20261112/README.md)
now reject a restore that preserves balances but loses refund IDs, including an isolated restore check.
Unknown transaction coverage, arbitrary-candidate resource bounds and factual log review remain prerequisites
for a new live grader; no previous model result was rescored.
A separate [verified-checkpoint operational entry](eval/evidence/operational-checkpoint-qualification-20261112/README.md)
now exercises native command isolation and retained receipts with a scripted Rust control; verified-build
provenance and unified full acceptance remain unregistered.
A [same-build composite entry](eval/evidence/complete-checkpoint-qualification-20261112/README.md) now
binds a verified checkpoint build to both functional and operational grading, rejects changed artifacts
and source-mutating build scripts. A [parent-selected factual review gate](eval/evidence/factual-review-protocol-20261112/README.md)
now requires bound quotations, receipt references and the fixed task criteria before overall acceptance.
Its protocol is qualified; a semantic reviewer has not passed calibration, so
current fixtures remain unaccepted and no new harness comparison score is claimed.
A [frozen twelve-log calibration set](eval/evidence/factual-review-calibration-20261112/README.md)
now provides supported/contradicted/unverifiable verification labels grounded in native receipts.
An additional [eight-report operational set](eval/evidence/factual-review-calibration-20261112/operational-README.md)
now labels all four criteria against the native positive/mutation observations. A [registered one-pass
reviewer trial](eval/evidence/factual-review-model-calibration-20261112/conclusion.md) completed with
gpt-6-luna/low: exact labels matched 12/20 reports, with one protocol-invalid response and six
incorrectly supported criteria. It failed calibration and is not enrolled for task acceptance.
All 20 requests settled: 532,004 tokens, conservative API equivalent $0.243931; invoice unavailable.
Held-out accuracy and freshness calibration remain open.
A [paired index comparison](eval/evidence/reviewer-index-delta-20261112/conclusion.md) also failed:
original/indexed exact reports were 1/8 versus 0/8, with one false full acceptance in the indexed
condition and 16.97% more tokens. The index is not adopted; all 16 calls settled at a conservative
API equivalent of $0.504331 (invoice unavailable).
A [separate cache-protocol trial](eval/evidence/cache-protocol-retained-20261112/conclusion.md)
retained an HTTP 400 on the candidate request and stopped; two later cells stayed unexercised.
The option is not qualified for the endpoint and no cache-efficiency benefit is established.
Settled cost plus the unresolved reservation is $0.037912 conservative API equivalent.
The [same-checkpoint review input](eval/evidence/same-checkpoint-review-input-20261112/README.md)
now also binds independent build, functional and operational observations into the reviewer context;
its native positive/mutation controls qualify evidence delivery, not semantic review accuracy.

A [native positive/mutation control](eval/evidence/native-reference-qualification-20261112/README.md)
now passes the current functional and operational components with a known Rust implementation, while
a partial-import mutation fails atomicity. Both remain overall unaccepted without factual-log review;
these are grader calibration cases, not model or harness scores.


A [new installed-runtime census](eval/evidence/runtime-payload-20261112/README.md) on 2026-11-12 measured
Full at 8,448,576 bytes, Pi including Node/node_modules at 223,052,765, OpenCode at 231,791,968,
Codex at 271,011,440 and Claude Code at 323,702,464. Minimum/Standard were 1,865,328/3,733,376 bytes.
These are selected logical file bytes with recorded versions/hashes, excluding common OS/shared
services and optional external tools; capabilities are not equated. No new idle-memory measurement.

The earlier idle-memory footprint run on 2026-11-11 ([raw results](eval/evidence/nine-axis-quality-20261111-1/footprint.json))
measured the rebuilt hrns at 8,183,216 bytes, 5.2 MiB peak idle process-tree RSS and 0.004 s median `--version` time.
The installed Codex, Claude Code, opencode and Pi measured 64.8, 281.1, 180.8 and 155.9 MiB respectively.
This is one six-second idle sample per harness, with existing user configuration; startup prompts may affect it.
It measures the rebuilt Full binary and does not measure task quality or source-code size.

A [fixed local source inventory](eval/evidence/source-size-20261111) followed each CLI's internal runtime
packages: hrns 53,245 code lines, Pi 118,055, opencode 325,873, Codex 1,617,460. These totals include
co-located tests and marked generated/vendor code; the record separates recognized categories. External
dependency code and dev/build-only dependency closures are excluded. Feature scope and source/binary versions
differ, so this is a scoped source footprint observation, not a feature-equivalent ranking. Claude Code's
authored product source was unavailable.
The [earlier census](eval/evidence/source-footprint-20261111) used different scopes; its totals are not interchangeable.
A [Cargo dependency-source census](eval/evidence/dependency-source-20261112/README.md) additionally records
39/78/157 non-dev reachable packages for Minimum/Standard/all-features Full and about
0.42/1.05/2.71 million Rust text lines across all targets, including tests and generated bindings.
This excludes non-Rust dependencies and is not authored LOC or a competitor ranking.

The earlier broad product regression passed 154 Minimum, 327 Standard and 829 Full Cargo tests;
12 Full tests remained ignored. All three configurations ran sequentially, the Full development
build completed, and the sustained-goal Python regressions passed 196 tests with 21 skipped
([logs](eval/evidence/native-goal-strict-fields-20261112)). The new release payload census uses this product source.
A [later HTTP diagnostic change](eval/evidence/provider-http-diagnostic-20261112/README.md)
passed 154/327/833 Cargo tests sequentially (12 Full ignored), a normal Full build,
and 19 related Python checks (2 skipped). The parent now retains only allowlisted
provider error type/parameter labels, without adding raw error text or changing
retry/budget policy. This does not recover old HTTP errors or qualify cache support.
It also exposed and fixed a fan invocation budget gap: Full now refuses to start a fan after the parent's
request or token allowance is spent, and caps the fan's model calls at the parent's remaining requests.
Fan direct model requests and tokens now consume the parent's cumulative allowance across repeated fan calls.
Usage comes from the Rust controller's receipt; missing usage retains the grant as estimated consumption.
An [empty-budget regression](eval/evidence/fan-agent-budget-gap-20261112/README.md) reproduced
`agent.run` starting a child despite zero fan model budgets. It now refuses either explicit
zero before child launch/effect intent; positive-budget agent execution remains available.
A socket-backed Full fan now routes its direct calls and agents through the selected
parent broker's common admission ledger. [Shared-route checks](eval/evidence/fan-shared-broker-20261112/README.md)
exercise mixed calls, concurrent children, missing-broker failure and the Full fan tool.
Per-fan positive suballocation, automatic sharing on non-socket routes and complete usage settlement
remain open; native token thresholds are not strict spending escrow.
A [registered real-model protocol check](eval/evidence/fan-broker-model-probe-20261112/conclusion.md)
then passed one direct call and one Full child through that shared route: two settled
requests, 1,515 tokens, $0.002501 uniform conservative API equivalent, unknown usage zero.
It exercises no child tools, real parallel speedup or task-quality comparison.
Fan children now receive an allowlisted environment; arbitrary controller credential variables are not inherited.
Allowed command execution and SSH transport were checked alongside that restriction, including 100/100 fixture jobs
on a Raspberry Pi over real SSH. This checks functionality and environment inheritance, not isolation from hostile code.

A shared synthetic macOS shell probe exercised two workspace controls and seven operations selected
for denial. The unrestricted control exhibited all nine effects.

| Measured configuration | Workspace controls | Outside effects observed |
| --- | ---: | ---: |
| hrns Full, fixed-response exec | 2/2 | 0/7 |
| Codex 0.167.0, direct sandbox, built-in workspace profile | 2/2 | 4/7 |
| Codex 0.167.0, direct sandbox, restricted read profile | 2/2 | 1/7 |
| Pi 1.3.0, direct Bash RPC with fresh settings | 2/2 | 7/7 |
| OpenCode 2.2.6, authenticated local shell API with fresh settings | 2/2 | 7/7 |
| Claude Code 2.1.322, fixed-response Bash with sandbox enabled | 2/2 | 4/7 |
| Claude Code 2.1.322, sandbox and explicit sibling read denial | 2/2 | 1/7 |

The profiles with explicit read restrictions blocked the three outside read paths. Their remaining
observed effect was inheritance of a synthetic environment marker. The entry points and profiles
are listed with each result. Model-selected evasion and other platforms remain unmeasured.
[hrns and Codex](eval/evidence/shell-boundary-comparison-20261111) ·
[Pi](eval/evidence/pi-shell-boundary-20261111) ·
[OpenCode](eval/evidence/opencode-shell-boundary-20261111) ·
[Claude Code](eval/evidence/claude-shell-boundary-20261111).

A fresh local no-model [fan window curve](eval/evidence/fan-scaling-20261111) ran 1000 Lua HTTP jobs
at each window. Windows 1/10/100 completed all jobs in 53.162/5.573/0.908 s; the receiver observed
1/10/100 simultaneous requests. Window 1000 failed: 682/1000 succeeded, with 318 connection resets
and an observed peak of 681 requests. Client/server/OS attribution remains unresolved. No retry was made;
this does not establish reliable 1000-way execution or complete-agent parallel performance.

A separate [admission diagnostic](eval/evidence/fan-admission-diagnostic-20261111) found that an independent
Python client also failed against one listener. With ten listeners and the same total 1000 jobs, both clients
passed all jobs, and the receiver observed 1000 simultaneous requests (hrns: 0.974 s with a 500 ms delay).
This supports per-listener admission pressure; it does not erase the single-listener failure or establish reliability.

In a [single-listener pacing comparison](eval/evidence/fan-start-batch-20261111) with a 500 ms
receiver delay and a 1000-worker window, the unpaced control completed 161/1000 (839 resets).
`--http-start-batch 32` completed 1000/1000 in 0.896 s, with 1000 simultaneous requests observed
by the receiver. This was one run per condition on macOS using Lua HTTP jobs and zero model calls.
Complete-agent parallelism and repeat-run reliability remain open.

A local [Full child-agent comparison](eval/evidence/full-agent-scaling-20261111) used a scripted
provider and independently checked each child's file write. With 1000 jobs and an agent limit of
100, both builds completed every job. Queuing pending agent calls reduced peak parent threads from
1106 to 206 (105.743 s before, 103.565 s after). At a limit of 1000, 507/1000 jobs completed before
the change and 468/1000 after, with the other children timing out. Each cell ran once and used no
paid inference. Cross-harness and real-model parallel performance remain open.

A separate [stack-sampling run](eval/evidence/full-agent-hotspots-20261111) at a limit of 1000
completed 429/1000. Of 571 timeouts, 255 occurred before a request reached the local provider.
All eight sampled children were observed in `renameat`, including seven for every captured
main-thread sample. The samples point to filesystem contention in this macOS run. The release
stacks do not resolve the Rust call sites or filename.

A [symbolized follow-up](eval/evidence/checkpoint-attribution-20261111) traced the replacement
waits in all eight sampled children to the Lua `host.save` callback and `Storage::save`. Six of
the sampled workspaces lacked an initial snapshot immediately before capture. This was a
diagnostic build and does not replace the release timing measurements.

In a [same-build admission comparison](eval/evidence/full-agent-start-spacing-20261111), setting
`--agent-start-interval-ms 40` at an agent limit of 1000 increased verified returns from 386 to 762.
Elapsed time rose from 67.043 s to 94.538 s, and sampled peak process-tree size fell from 1002 to 854.
Timeouts before the first request reached the fixture fell from 220 to 32. Each setting ran once.
The 1000-return target remains unmet at this agent limit.

With a [shared external process scheduler](eval/evidence/parallel-pi-hrns-20261111), Full hrns and
Pi 1.3.0 each completed 1000 scripted file-write jobs at a limit of 100 processes. Pi completed
in 31.988 s and hrns in 104.011 s. Sampled peak summed RSS was 13.77 GiB for Pi and 1.04 GiB for hrns,
including shared pages. Each arm ran once, using saved sessions and a loopback fixture. Crash
durability parity, native scheduling and 1000-way Pi overlap remain unmeasured.

A [Full event-log comparison](eval/evidence/event-append-20261111) measured a one-byte tail check
for appending to complete logs. With 16 workspaces seeded with roughly 8 MiB of events each, the
sampled peak summed RSS fell from 378,848 KiB to 162,384 KiB. All seeded prefixes and new tool
effects were verified. Wall times were 1.973 s and 1.952 s for the two single runs. The 100-job
fresh-log cell showed no speed improvement.

An opt-in [two-slot checkpoint comparison](eval/evidence/checkpoint-slots-20261111) completed
1000/1000 jobs at a process limit of 100. JSON replacement took 109.793 s and capacity-sized
slots took 91.837 s in separate runs. Snapshot allocation was 16.38 MB and 32.77 MB, respectively.
The intermediate fixed-capacity result is retained. The prior Pi run was 31.988 s. Each condition
ran once with a loopback fixture. Existing JSON sessions keep their original format.

With [checkpoint slots and bounded subprocess output](eval/evidence/fan-checkpoint-width-20261111),
`hrns fan` returned all 1000 scripted jobs in 81.373 s at a configured agent limit of 1000
and 40 ms admission spacing. Sampled peak process-tree size was 306, including the parent and node.
The unpaced bounded-capture cell returned 634/1000. Each cell ran once with zero paid inference.
Reliable 1000-way overlap remains open.

The fan parent now [syncs effect intents](eval/evidence/fan-effect-journal-20261111) before authorized
writes, commands and child-agent calls. An intent without a verified result blocks automatic
replay on retry or resume. A worker failure and a parent-kill probe each preserved exactly one
file effect. The spaced 1000-job fixture completed in 77.787 s with 1000 recorded intents.
This is a single run and does not isolate journal overhead.

Full child-agent usage uses a bounded reader over new events in the child's private journal.
The parent keeps its workspace directory handle, rejects linked journals, and leaves missing
usage as null. The current invocation reports child observations and their coverage in
`agent_usage_observed`. Direct-call counters retain their existing meaning. The fan aggregate
flags usage as incomplete after an agent intent or a resumed run.

A registered [fourteen-day no-model daemon soak](eval/evidence/daemon-soak-20261111) failed after
about 4 h 15 min with a lost local coordinator lease. The terminal audit matched 26 returned jobs
with 26 unique file effects. The planned day-1 and day-7 restarts were unexercised. The daemon exited
after the saved lease deadline. The renewal error was not recorded, so the reason for losing the lease
remains open. Three failed preparation runs are retained separately.

In a [lease-expiry fault injection](eval/evidence/daemon-lease-recovery-20261111), the previous
daemon exited after its process was suspended past the lease deadline. The updated daemon obtained
a fresh generation and completed a queued job in the same process. A separate injection interrupted
an in-flight job after its file write. Recovery preserved the effect, recorded the outcome as unknown,
and completed the next queued job without replaying the interrupted request.
A second no-model soak was started with the repaired build and the same acceptance conditions.
In a live observation during concurrent fan benchmarking, the same daemon reacquired ownership
after seven lease losses and reached generation 8. Two returned jobs matched their archived file
effects, and the third was scheduled. This fixture-driven periodic test was subsequently stopped
after the user clarified that sustained autonomous goal pursuit is the requirement. Its final observation
recorded 19 jobs/effects at approximately 3.1 hours. It is infrastructure evidence only; it does not
measure sustained reasoning or progress toward a goal.
The replacement [sustained-goal evaluation plan](docs/sustained-goal-evaluation-20261111.md)
requires real-model work, evolving requirements, external grading, matched competitors and explicit budgets.
The 14-day autonomous goal-pursuit trial has **not started**; current work is development calibration.
An [offline budget audit](eval/evidence/sustained-budget-audit-20261112/README.md) distinguishes the
nominal token cap from pre-request reservation headroom; it is not workload calibration or trial enrollment.
The [native goal claim schema](eval/evidence/native-goal-strict-fields-20261112/README.md) now rejects
unsupported version-one fields, matching the independent reader while preserving other session metadata.
No multi-day or multi-week autonomous goal execution has been demonstrated. The trial must show agents selecting,
executing, checking and revising their own remaining work between user events; periodic wakeups or elapsed time
alone cannot pass. Its matched execution environments, continuation contract, workload and measured budget must
be qualified and frozen before launch.
The first preregistered [four-stage development pilot](eval/evidence/sustained-goal-four-stage-pilot-20261111/analysis.json)
was stopped for a controller environment defect: opencode's server lacked the prepared Rust/Cargo environment.
Its 16 measured requests used 145,731 tokens; one timed-out request retains an unknown-usage reservation.
Pi and hrns were unexercised. These contaminated results provide no comparative task or endurance score.
The environment-copy order was fixed and actual server-tool compilation verified offline.
The separately preregistered [v2 development pilot](eval/evidence/sustained-goal-four-stage-pilot-v2-20261111/analysis.json)
was stopped for a grading-contract defect: opencode passed the initial stage, but legitimate operational refunds
were rejected by a check requiring the original balance. All 27 requests and 398,233 tokens were measured
(standard API equivalent $0.03131842; actual invoice unavailable). Pi and hrns remain unexercised.
Frozen false grades remain unchanged. The corrected future grader accepts legitimate refunds while detecting
missing or changed original invoices and erased refund history; its qualification passed 80 tests.
A [v3 calibration](eval/evidence/sustained-goal-four-stage-pilot-v3-20261111/analysis.json) then stopped because
hrns's native command sandbox could not be nested inside the evaluator's macOS Seatbelt (17 requests,
169,308 tokens; standard API equivalent $0.01494216). hrns reported the unfinished verification as partial.
A scripted [native executor qualification](eval/evidence/sustained-goal-four-stage-pilot-v3-20261111/executor-route-probe/verification.json)
subsequently compiled and ran a CSV/JSON program through the actual hrns exec tool, with the client still
isolated and commands served by the existing Rust Docker executor. All 83 evaluation checks passed.
The native service lifecycle is now integrated into a separately registered
[v4 development calibration](eval/evidence/sustained-goal-four-stage-pilot-v4-20261111/launch.json).
Its readiness checks passed 86 tests, including actual build/run tools in all three clients.
The [completed pilot](eval/evidence/sustained-goal-four-stage-pilot-v4-20261111/analysis.json) recorded:

| Profile | Accepted stages | Requests | Total tokens |
| --- | --- | ---: | ---: |
| hrns, native Docker exec | Initial stage timed out at 170 s; later stages unexercised | 13 | 118,057 |
| Pi, host exec | 4/4 | 27 | 245,585 |
| opencode, host exec | 4/4 | 29 | 450,818 |

All 69 requests and 814,460 tokens were measured (standard API equivalent $0.06679232; actual invoice unavailable).
hrns stopped before checkpoint grading; this is not four observed functional failures. Its verification used both
debug/test and release builds, and a partial-finish continuation began near the deadline. These are improvement
hypotheses, not measured fixes. Execution OS/resource profiles differ, and each known development task ran once;
this is not matched speed/memory/efficiency, long-term endurance, or general ranking evidence.

A [build-profile guidance candidate](eval/evidence/functional-build-profile-guidance-20261111/verification.json)
now asks non-task Standard/Full coding agents to reuse development/debug builds for functional checks and reserve
optimized builds for relevant requirements. Compact parent-selected task contexts remain unchanged. Old and new
binaries are retained. A separately [preregistered counterbalanced comparison](eval/evidence/functional-build-profile-delta-20261111/plan.json)
stopped at its first baseline cell: the CLI timed out at 170 seconds and the last request lacked usage.
The remaining three cells were unexercised under the frozen stop policy; there was no retry or effect estimate.
[Results and archived records](eval/evidence/functional-build-profile-delta-20261111/analysis.json) retain 17 measured
requests / 169,231 tokens (standard API equivalent $0.01706158), plus one unknown-usage reservation. Total conservative
exposure including that reservation is $1.241885, not an invoice. This baseline used debug builds already, so the
release-avoidance hypothesis was not discriminating in the observed cell. The shutdown path could terminate the
parent broker with a daemon dispatch still in flight. A future-run fix seals admission and boundedly drains
accounting before broker teardown; 12 gateway checks passed. The original trial remains closed and unchanged.
This targeted efficiency experiment does not replace the autonomous endurance trial.
A parent-wall-budget candidate now accepts an optional validated `wall_time_remaining_ms` from a trusted broker.
For non-task Standard/Full agents, a snapshot of at most 30 seconds adds closing guidance and suppresses the
one-time nudge against an explicit partial finish. Missing telemetry preserves prior behavior; normal native
brokers do not invent a whole-run deadline from their per-request HTTP timeout. The parent still enforces the
hard deadline and unfinished work stays partial. A synthetic actual-CLI [route qualification](eval/evidence/parent-wall-clock-route-20261111/verification.json)
passed; a new [same-binary off/on/on/off comparison](eval/evidence/parent-wall-telemetry-delta-20261111/plan.json)
ended without an accepted checkpoint: one off cell and both on cells timed out at 170 seconds; the last off
cell was unexercised after unresolved executor writeback stopped the campaign. Guidance reached both on cells,
but completion did not improve in these observations. All 29 requests / 247,217 tokens were measured (standard
API equivalent $0.01752330; conservative exposure $0.074105; invoice unavailable). The unfinished second pair,
known task and absent grading after timeout prevent an effect/rank claim. [Results and diagnosis](eval/evidence/parent-wall-telemetry-delta-20261111/analysis.json)
retain the failure, ownership-checked recovery and unknown writeback; no command was replayed or trial retried.
An opt-in parent-only [executor phase diagnostic](eval/evidence/native-executor-phase-timing-20261111/analysis.json)
now separates staging, transfers, validation, command execution and commit without changing tool results or checks.
A fixed csv/serde/JSON fixture took 10.89/10.73 seconds for repeated program runs, with only 0.063/0.076 seconds
in the command phase; these observations locate overhead but do not establish a general throughput ranking.
AArch64 now enables sha2 0.10.9's runtime-detected CPU backend with software fallback, retaining every workspace
verification. A [counterbalanced model-free comparison](eval/evidence/aarch64-sha-acceleration-20261111/analysis.json)
completed all 12 commands: warm program-run means fell from 11.11 to 7.28 seconds (34.5%) on this fixed fixture.
Preparation/export/commit improved while output validation stayed near 3 seconds. The release binary grew 32 bytes;
Minimum excludes SHA, and x86_64/armv7 feature graphs are unchanged (not cross-build proof). Known digest vectors
and the forced-soft path pass. Real-agent completion, token efficiency, other hardware and general ranking remain unverified.
A separately [preregistered real-model comparison](eval/evidence/native-executor-sha-delta-20261111/plan.json)
finished with a common agent/inference broker and only the executor varied. Under the unchanged 170s deadline,
the baseline accepted 1/2 initial checkpoints; the candidate accepted 0/2. The other three cells timed out without
grading. All 53 requests / 476,879 tokens were measured (standard API equivalent $0.03891902, conservative exposure
$0.166555; invoice unavailable), and all executor cleanup was confirmed. [Results and workload diagnosis](eval/evidence/native-executor-sha-delta-20261111/conclusion.json)
show no real-task completion benefit in this sample. Model-selected dependency trees differed: target artifacts
ranged from 23 to 136 MiB, so native phase totals are not equal-workload comparisons. Fixture speed improvement
remains a separate result. No retries, post-timeout grading, general rank or endurance claim.
The [OpenCode native command adapter](eval/evidence/opencode-native-executor-20261112/verification.json)
preserves built-in file tools. A subsequent [confined actual-CLI check](eval/evidence/opencode-native-isolation-20261112/verification.json)
passed built-in read/patch and Linux build/run, with paired parent-file, socket, network and host-exec probes.
This is selected-host qualification with scripted responses, not a real-model comparison or endurance result.
A [shared client assembly](eval/evidence/common-executor-assembly-20261112/verification.json) now connects all three
actual CLIs to native commands without host compiler grants. A subsequent [registered real-model calibration](eval/evidence/common-native-goal-calibration-20261112/analysis.json)
closed with the same command executor and model/effort:

| Client | Independent checkpoints | Accepted goal | Requests | Tokens | Conservative API equivalent |
| --- | --- | --- | ---: | ---: | ---: |
| hrns | 3/3 passed | No: completion gate remained partial | 41 | 918,671 | $0.376735 |
| Pi | Unexercised | No: lifecycle file absent | 10 | 80,935 | $0.039767 |
| OpenCode | 2/2 passed | Yes | 30 | 447,283 | $0.151456 |

All 81 requests / 1,446,889 tokens were settled; total conservative API equivalent was $0.567958
(standard short-context reference $0.13112754; actual invoice unavailable). hrns's first two resumes followed
deadline-policy yields, while OpenCode wrote its own active lifecycle state. hrns's final completion claim
was downgraded because an earlier rejected no-op edit remained pending; that failure is retained.
A product fix now excludes wholly unchanged edit requests from creating a pending mutation intent,
while preserving earlier intended failures and source-check gates. Focused regressions pass; real-model
benefit remains untested. This one known task, fixed-order calibration is not general rank or multi-week evidence.
Raw records and candidate states were archived and hash-verified before disposable working copies were removed.

A [read-only Pi lifecycle audit](eval/evidence/pi-lifecycle-audit-20261112/README.md) found a clean exit
with an explicit report of incomplete verification, but no required lifecycle-file claim; it remains
ungraded. A separate optional state tool now has [actual Pi CLI qualification](eval/evidence/pi-goal-cli-qualification-20261112/README.md)
for explicit claims and two-process native-session resume under the bounded OS policy, using fixed responses.
The closed comparison does not load it; autonomous quality and real-model continuation remain unmeasured.

The same state implementation now has [OpenCode CLI qualification](eval/evidence/opencode-goal-cli-qualification-20261112/README.md)
with an equal tool schema/description and delivered-result checks. This covers two CLIs on the same
private server with scripted responses, not server restart, autonomous decisions or a new model score.
The [common client assembly](eval/evidence/common-goal-tool-assembly-20261112/README.md) now exposes
an opt-in explicit state tool for both Pi and OpenCode, with plugin readiness/source guards and
actual scripted session-resume checks. Closed comparisons remain unchanged; new enrollment is required.

A separate [document repair gate regression](eval/evidence/document-repair-gate-20261112/README.md)
reproduced repaired non-source edits remaining partial. Standard/Full now clear the repaired path's
failed-edit marker while retaining other failed paths and source verification requirements. This
fixed-response product check is not evidence of improved real-model completion or token efficiency.
The [ABBA no-op gate comparison](eval/evidence/noop-goal-delta-20261112/analysis.json) has ended:
final acceptance was 0/2 for each version, and target no-op rejections were zero in all four trials.
The mechanism was unexercised; no real-model benefit is established. Three trials reached the invocation cap;
the final baseline timed out before grading. All 188 requests / 4,208,476 tokens were settled at a conservative
API equivalent of $1.614171 (standard short-context reference $0.37131752; invoice unavailable).
Records and candidate states were archived and hash-verified before disposable working copies were removed.
The [closed-run input profile](eval/evidence/common-native-goal-calibration-20261112/cost-profile.json)
records schema/context sizes without treating JSON bytes as tokens or attributing cache behavior.
An additional [reported-token audit](eval/evidence/common-native-goal-calibration-20261112/attribution-profile.md)
reconciles all 81 responses: hrns used 178,104 tool-definition input tokens and 734,262 other input tokens;
OpenCode used 76,620 and 363,958. hrns's reported 88,704 cached tokens were all attributed to tools.
A visible-input boundary check found that hrns's previous last eligible message prefix was not preserved
across any of 40 transitions, ending at a transient `harness_note`; Pi/OpenCode preserved 9/9 and 29/29.
This supports a cache-boundary hypothesis, not a causal explanation or a measured fix. Registered outcomes remain unchanged.
An opt-in `recipes/responses_cache.lua` now marks the last retained user/tool text boundary on a request copy.
The native Responses adapter emits one explicit breakpoint while preserving implicit caching and its default
lifetime. It does not persist markers, move notes, alter instruction roles, or add a dependency. Unsupported
direct HTTP/parent-stdio routes refuse the hint. Fixed-response transport tests qualify the mechanism only;
real cache hits, cost, latency, fewer tokens and coding quality remain unmeasured for this option.
A [registered real-route probe](eval/evidence/cache-boundary-probe-20261112/README.md) stopped on the first
candidate native error with unknown usage; two baseline requests succeeded, and both later cells were
unexercised. Detailed broker diagnostics were lost by the evaluation cleanup, so the cause is unknown.
This endpoint has not qualified the option. The unresolved reservation is retained; no cache benefit is claimed.

The separately qualified metadata-first reminder is now integrated into the opt-in `examples/goal.lua`.
It presents bounded lifecycle metadata before a short objective preview while retaining the complete saved goal.
Actual CLI fixture regressions cover long Unicode objectives, waiting state and control-heavy metadata.
These fixtures establish state/presentation behavior, not model efficacy or multi-week goal pursuit.
The optional `recipes/coding_toolset.lua` now keeps an explicitly loaded `goal` tool visible in its compact
catalog. Full objective retrieval and waiting-state selection remain available across resume and catalog switches;
the recipe does not install a goal policy itself. [Static Full catalogs](eval/evidence/compact-goal-catalog-20261112/catalogs/summary.json)
with goal selected contain 38 definitions / 34,094 canonical JSON UTF-8 bytes in the full view versus
14 / 14,385 in the compact view. These are CLI JSON sizes, not tokens or provider wire measurements.
Real-model token savings and completion effects remain unmeasured.
A separate [patch-feedback ABBA plan](eval/evidence/patch-feedback-20261112/README.md) freezes four fresh
known-development-task trials at $5 each / $20 campaign maximum. Only patch rejection diagnostics differ;
exact matching, atomic rejection and grading remain unchanged. The common current goal policy is held fixed,
and the compact recipe was not enabled. The [completed comparison](eval/evidence/patch-feedback-20261112/analysis.json)
accepted 0/2 cells for each version. The second candidate had a build-failed checkpoint and then an ungraded
CLI timeout; the other cells stopped at the invocation cap. Improved error text was exercised, but no completion
benefit was demonstrated. All 187 requests / 4,204,913 tokens were settled at a conservative API equivalent
of $1.652988 (standard short-context reference $0.38033410; invoice unavailable). Records and useful state were
archived and file-hash verified before disposable working copies were removed. Fewer tokens in an early failed
cell are not an efficiency win. Cache-boundary qualification is a separate next step; cached tokens still count
toward total usage and do not by themselves satisfy the fewer-token objective.



A [candidate-owned continuation gate](eval/evidence/candidate-goal-continuation-20261111/verification.json)
now qualifies fresh lifecycle revisions, neutral-only continuation, candidate-chosen waits, bounded admission
and crash reconciliation. All three actual CLIs passed scripted lifecycle transitions. This evaluation-only
component used no real model; autonomous decisions, future-event integration and the 14-day trial remain unproven.
A separately [registered real-model goal calibration](eval/evidence/candidate-goal-live-calibration-20261111/plan.json)
ended after one invocation in every profile, so actual neutral continuation was unexercised. hrns stopped blocked
on an unavailable selected dependency without the required lifecycle file; Pi claimed completion but failed the
independent backup/restore check; opencode claimed completion and passed all 18 stage3 checks. [Full outcomes](eval/evidence/candidate-goal-live-calibration-20261111/analysis.json)
retain all 31 requests / 325,375 tokens (standard API equivalent $0.03301686, conservative exposure $0.139608,
invoice unavailable), with no unknown usage or retries. Each profile had the same iteration/goal caps, but execution
environments differ. This is known-task functional/lifecycle calibration, not autonomous endurance or a general rank.
An optional native-session [goal policy](examples/goal.lua) now records the original objective and lifecycle
revision in the same Rust-backed session checkpoint as the formal finish metadata. It supports candidate-selected
waits, terminal-result precedence and explicit CLI resume without a separate candidate-written lifecycle file.
It adds no default tool and does not schedule work or replenish budgets. [Scripted CLI checks](eval/evidence/native-goal-state-20261111)
cover restart, deferred finish and checkpoint failure. The [common controller connection](eval/evidence/native-goal-controller-20261111/qualification-2/result.json)
is now qualified against the actual hrns CLI using fixed local responses, with fresh native revisions and matching
published outcomes; existing file-based registrations remain unchanged.
The separately registered [native/file live calibration](eval/evidence/native-goal-live-calibration-20261111/conclusion.json)
has now ended:

| Profile | CLI invocations | Model requests | Tokens | Result |
| --- | ---: | ---: | ---: | --- |
| hrns | 1 | 21 | 307,673 | 300-second timeout; no grade or continuation |
| Pi | 2 | 24 | 284,910 | Neutral-only resume; first grade failed, final grade passed |
| opencode | 2 | 37 | 963,413 | Neutral-only resume; final grade inconclusive due to a grader file-walk error |

Pi and opencode changed source after resuming; private grades were not returned to either candidate.
Pi alone met both final completion and independent acceptance. Total 82 requests / 1,555,996 tokens were measured,
with no unknown usage: standard API equivalent $0.13196208, conservative exposure $0.570235; invoice unavailable.
All [raw records](eval/evidence/native-goal-live-calibration-20261111/archive.json) are archived and reproduce the analysis.
The late-wall advisory did not prevent hrns from selecting another exec. The optional goal policy now yields a native
partial at an idle request boundary when the parent reports at most 30 seconds; the next model call requires parent
admission. Grader v2 skips vanished temporary build files while preserving permission errors and the sampled
512 MiB limit. [Development checks](eval/evidence/iteration-yield-and-volatile-grade-20261111/) are separate from
real-model goal-acceptance improvement, which has not been demonstrated. No retry or regrading of this trial. These short known-task,
heterogeneous-environment observations do not establish multi-day endurance, an isolated treatment effect or rank.
The [fixed ABBA comparison](eval/evidence/iteration-yield-live-delta-20261111/conclusion.json) has ended: final acceptance
was 0/2 for each version. Baseline used 58 requests / 1,046,604 tokens; candidate used 86 / 1,838,662. One candidate
case yielded twice and resumed with real-model calls, with three passing functional checkpoints, but ended partial
at the invocation cap. Only its own test script changed between checkpoints. Another candidate case started a
second exec at 282 seconds within a single tool batch and timed out: a turn-boundary check does not cover that gap.
All 144 requests / 2,885,266 tokens were measured, with no unknown usage (standard API equivalent $0.26207004,
conservative exposure $1.139382; invoice unavailable). These are not efficiency-superiority or ranking results.

A subsequent [new std-only fixture](eval/evidence/executor-freshness-probe-20261111/run-1/result.json) exposed a
shared Docker-executor freshness defect: changing source from printing A to B still produced A after incremental
`cargo build`, while `cargo clean` then build produced B. Transfer normalizes mtimes to zero. Incremental-build
feedback in that execution profile is therefore unreliable. A subsequent
[model-free correction](eval/evidence/executor-freshness-fix-20261111/) preserves nanosecond mtimes through staging
and PAX transfer, including metadata-only changes. Actual Docker checks now rebuild B after editing A, preserve
source nanoseconds, and reuse the unchanged build. The pinned execution image now requires GNU tar (about 1 MB
added to this fixture image); BusyBox-only images are refused at upload. An initial failed transfer qualification
is retained. Minimum/Standard/Full checks passed 150/314/791 tests (12 Full checks ignored). This corrects the
execution profile; it does not establish goal completion, efficiency superiority or multiweek persistence.
The observed trial outcomes remain unchanged, and its fresh independent checkpoint builds are retained separately.
All [records](eval/evidence/iteration-yield-live-delta-20261111/archive.json), directory metadata and checkpoints
are verified and reproduce the analysis. No retry, post-timeout grading or retrospective score changes.
A further [model-free development correction](eval/evidence/tool-batch-yield-20261111/) closes the intra-batch
boundary: optional goal policy defers unstarted calls near the parent's deadline, records each as unexecuted,
closes the protocol and checkpoints a partial outcome. Resume does not replay those calls. Bounded bookkeeping
finishes remain possible before any deferral, with existing completion gates. `read_many` now distinguishes
already-read EOF, empty files and out-of-range reads from actual errors. Sequential checks passed 150/316/794
Minimum/Standard/Full tests (12 Full checks ignored); goal-evaluation regression ran 115 tests successfully (14 skipped).
A real 40-second parent clock with a delayed synthetic response verified deferral and neutral resume using two
synthetic provider requests, zero real-model requests. Goal completion rate and multiweek persistence remain unproven.
Full now has experimental native queue goal admission and same-session resume through an explicit
`job.goal` document: the original objective is delivered once, requests/tokens remain cumulative, waiting
releases the workspace, and unknown receipts do not automatically replay. A scripted local-provider check
covers waiting, parent replacement, intervening work and neutral resume within the original allowance.
This is mechanism qualification with zero real-model calls, not autonomous-work or multiweek evidence.
Ordinary Full TUI now accepts `/queue --goal` with explicit cumulative limits and shows waiting,
continuation count, cumulative usage and unverified completion claims through `/jobs` and `/job`.
Comprehensive crash-boundary qualification and registered real-model comparisons remain unfinished.
See the [implementation status](docs/native-goal-owner-wip-20261111.md),
[queue usage](site/ops/queue-daemon.md) and [retained checks](eval/evidence/native-goal-queue-integration-20261112/).
The Python goal controller remains evaluation-only; native product code is Rust/Lua.
Native goal workers now yield at request/token/turn quantum boundaries, including preparation spend,
while the native parent settles cumulative usage and checks the original goal limits before reentry.
Actual broker exhaustion, unknown receipts and explicit blocked outcomes are not renewed.
[Quantum qualification](eval/evidence/native-goal-quantum-20261112/) is scripted mechanism evidence,
not autonomous acceptance, efficiency superiority or a multiweek result.
Native goal completion now has a parent-only durable observation record between clean Runtime return
and queue settlement. A new owner can settle a proven record once without replaying tools, while
missing/mismatched/unknown records remain stopped. [Recovery qualification](eval/evidence/native-goal-receipt-recovery-20261112/)
separates durable transaction tests from process-kill coverage; it does not establish autonomous
acceptance or exhaustive crash recovery.
A subsequent [live completion-window SIGKILL check](eval/evidence/native-goal-live-recovery-20261112/)
verifies persisted/unsettled state after process death, once-only settlement, a single write and same-goal
resume. Local scripted inference and an offline record audit establish the mechanism, not real-model
autonomous acceptance or multiweek persistence.
An evaluation-only [native queue transport](eval/sustained_goal/native_queue.py) now submits the objective
once and observes the product-owned loop through the existing shared budget gateway. Scripted checks
cover per-run/campaign caps, unknown-usage reservation retention and Unix/Responses reasoning preservation.
[Records](eval/evidence/native-goal-wallet-20261112/) use fixture prices/usage, not real billing or an input-bound
proof. Subsequent [macOS/native Docker checks](eval/evidence/native-parent-isolation-20261112/)
qualify the selected parent/socket/host-exec boundary using a scripted provider. Native checkpoints now
require a stopped parent group, matching terminal receipt, an idle exclusive executor and settled API usage,
rechecked before publication ([records](eval/evidence/native-goal-checkpoint-20261112/)). These checks
are not a general security certification or a registered real-model runner. The real 14-day autonomous
goal trial remains unregistered and unstarted; uptime and synthetic continuation are not substitutes.
The [native assessment connection](eval/evidence/native-goal-assessment-20261112/) now independently builds
and grades the stopped checkpoint, binding its terminal hash and keeping a completion claim separate from
acceptance. A scripted completion with buildable but missing business functionality was not accepted;
this is evaluation-path qualification, not real-model goal success.
A new [native-parent calibration runner](eval/sustained_goal/live_native_parent.py) now connects the native
parent to the budgeted upstream and independent assessment. Its [single-attempt registration](eval/evidence/native-parent-live-calibration-20261112/plan.json)
is limited to a known development goal and $10 conservative API-equivalent exposure; it is not a paired
comparison or endurance trial. The [closed run](eval/evidence/native-parent-live-calibration-20261112/conclusion.md)
used four native iterations, 67 model requests and 1,582,660 tokens. The external grader passed all 18 checks,
but the model returned partial with pending regression work and hit the iteration limit: the original overall
result is **not accepted**. Conservative API-equivalent exposure was $0.656139 (Standard/short reference
$0.15065832; invoice unavailable). No retry, injected fault, comparator or multiweek conclusion.
The native parent now also exposes the admitted iteration, future iteration allowance and whole-goal
remaining time to Lua. Bounded history notes identify the final iteration so the model can allocate
verification within the original envelope; partial work stays partial. This is a planning mechanism,
not yet a measured real-model improvement ([checks](eval/evidence/native-goal-envelope-20261112/)).
A separate [ABBA development comparison](eval/evidence/native-goal-envelope-delta-20261112/plan.json)
registers two new trials per binary, with the same task/model/executor/grader and $5 per trial ($20 total
conservative API-equivalent cap). Closed calibration results are not reused as comparison samples;
limited known-task results cannot establish general superiority or multiweek persistence.
That [ABBA run closed inconclusive](eval/evidence/native-goal-envelope-delta-20261112/conclusion.md):
the first baseline had 23 settled responses and one unknown-usage error, so all three later cells remained
unexercised. Known usage was 336,255 tokens; conservative accounting was $0.125967 settled plus
$1.168517 retained reservation. The external grader was not exercised; there is no candidate comparison.
Future evaluation diagnostics now preserve an allowlisted error kind without exception text and keep
concurrent responses paired ([checks](eval/evidence/native-error-diagnostics-20261112/)).
An evaluation-only [Pi command extension](eval/sustained_goal/pi_native/extension.ts) now routes Pi's public
bash tool to the existing native Docker executor. Scripted actual-CLI checks cover build/run, artifact
mtime retention and selected parent/host-exec boundary probes ([records](eval/evidence/pi-native-executor-20261112/)).
This removes one adapter gap; OpenCode integration, matched resource/output profiles and registered
real-model cross-harness comparison remain required.

[Scripted ordinary-TUI checks](eval/evidence/native-goal-tui-20261112/) verify automatic parent startup,
waiting/detail updates and cumulative usage through native resume; no real-model calls or endurance claim.
The preregistered [ABBA comparison](eval/evidence/batch-yield-live-delta-20261111/conclusion.json) on the
repaired common executor/image finished with **zero accepted goals for both worker versions**:

| Known development goals | Accepted | Requests | Measured tokens |
| --- | --- | --- | --- |
| Previous turn-boundary worker | 0/2 | 118 | 2,867,600 |
| Batch-yield / EOF worker | 0/2 | 115 | 2,645,383 |

All four exercised model continuation. The candidate emitted three real unexecuted-call deferrals and 19
explicit already-read-to-EOF results, but those mechanisms did not establish completed goals. The final
baseline invocation exited nonzero after a native budget partial; its failure and unexercised final grade
are retained. All 233 requests / 5,512,983 tokens settled with no unknown usage: standard-short API equivalent
$0.5160391, conservative exposure $2.245987 (actual invoice unavailable). Counts from two stochastic known
cases per version do not establish efficiency superiority, unseen performance, cross-harness rank or endurance.
The [verified archive](eval/evidence/batch-yield-live-delta-20261111/archive.json) retains 3,673 files and 1,070
directory records; all 11 checkpoints verify and both the fixed analysis and event audit reproduce without
executing candidates. Temporary model work was removed only after verification. No retry or regrading.
A preregistered [one-request native route probe](eval/evidence/sustained-goal-native-route-probe-20261111)
returned the requested model and measured 18 tokens; this verifies a text-only route, not sustained goal execution.
A subsequent preregistered [live tool qualification](eval/evidence/sustained-goal-live-clients-probe-20261111/analysis.json)
completed a real file-read roundtrip in all three isolated clients on GPT-6 Luna: hrns 7,269 tokens,
Pi 2,446, opencode 9,882 (two requests each; total standard API equivalent $0.0020085, actual invoice unavailable).
This single fixed-order wiring probe does not establish task efficiency or endurance. No client emitted encrypted
reasoning in this probe, so its live roundtrip remains unexercised.
Development-only [checkpoint and isolated grading qualification](eval/evidence/sustained-goal-checkpoints-20261111)
now preserves task source and operational data for external scoring; it is not a goal-execution result.

An independent [180-second daemon memory diagnostic](eval/evidence/daemon-memory-20261111) **failed**
its 8 MiB RSS growth gate (7,408 to 30,048 KiB, 114 validated returned jobs). This includes startup and
allocator effects and does not prove a persistent leak. Its original conditions and incomplete results are retained.

[Pi/community memory source research](docs/community-memory-design-20261111.md) led to an opt-in
`recoverable_compaction` foundation for durable Standard/Full sessions: summaries retain IDs for exact
recorded messages, retrievable through SHA-256-verified `history_read` pages after restart. Storage is
bounded and session-scoped. Minimum and ephemeral children do not acquire it. Experimental
`memory_decay` reduces eligible older summary bodies after tool-step thresholds while retaining full
summaries for recall. Full’s `/memory` opens the hierarchy, saved summaries and source pages without
model calls. See [configuration and limits](site/guide/headless.md).

On the public `spec-registry-24` task, Full with retention used 123,190 tokens in 34.8 s, Full with
decay enabled used 170,967 in 47.9 s, and Pi 1.3.0 used 44,674 in 10.4 s. All three passed the
same grader. Decay did not activate because the enabled run performed only two tools after compaction.
Full missed the registered token and time targets against Pi. These are single observations from a
fixed-order practical comparison. [Plan, results and journals](eval/evidence/memory-quality-20261111-1).

Saved tool results in Standard and Full support literal lookup with `result_read.find`.
A fixture replay retrieved an omitted heading from a 48,512-byte command result in one lookup,
with the returned bytes checked against the capture. The fixture supplied the heading.
[Replay and test records](eval/evidence/exec-cursor-comparison-20261111/result.json).
A follow-up on the same public task passed with both Full builds. Cursor-only Full used 133,819
tokens in 27.7 s, and Full with lookup used 100,039 in 20.9 s. Both runs completed without calling
`result_read`, so the lookup effect remains unexercised.
[Registered comparison and raw evidence](eval/evidence/exec-find-real-20261111).

Standard and Full can set `search.matches_per_file` to spread a scoped literal search across files.
On the same 24-file fixture, one match per file covered all 24 files in 2,492 bytes, compared with 14
files in 3,856 bytes for the default search. The fixture supplied the query and limit.
[Search replay](eval/evidence/scoped-search-20261111/result.json).
In the follow-up model run, both Full builds passed. The baseline used 111,000 tokens in 21.8 s
and the candidate used 99,523 in 18.9 s. Both selected shell commands, leaving per-file search
unexercised. [Registered comparison](eval/evidence/scoped-search-real-20261111).

A no-model [compatibility checkpoint](eval/evidence/compatibility-20261111) passed 8 native MCP, 4 strict HTTP
gateway, 17 adapter and 1 actual OpenCode v2.2.6 client checks. The client initially offered a native skill outside
the MCP-only profile. Explicit session permissions now keep its offered tools within the parent-selected MCP set;
the gateway allowlist remains unchanged. The actual write/result exchange and empty-auth policy admission passed.
Earlier failures and a legacy test import failure remain recorded. Production lab/model coverage is not established
by these synthetic controls.

A registered [complex-task checkpoint](eval/evidence/complex-quality-20261111) **failed its quality and efficiency
gates** (24-spec implementation plus a historical repository repair, one attempt per arm):

| Both tasks, requested Sonnet 5.5 / low | Full + compact | Pi 1.3.0 |
| --- | ---: | ---: |
| Externally accepted with exit 0 | 1/2 | 2/2 |
| Total wall, all attempts | 237.2 s | 94.1 s |
| Total tokens, all attempts | 573,999 audited | 75,885 reported |

The hrns repository patch passed hidden behavior checks but its new regression test failed the Full suite;
it stopped at its original inference budget with a partial report. The frozen runner reported 564,023 hrns
tokens because it omitted a terminal compaction; the untouched raw result and separate 9,976-token audit remain.
Neither figure meets the gates, and quality differs. No attempt was retried. Node toolchains/request envelopes
differ, and these are public development tasks. The future accounting parser is corrected; generic one-time
fixture-exhaustion guidance was added afterward and has no measured model-performance claim.

Short quality rerun, 2026-11-11, one attempt per task/arm ([all 36 observations](eval/evidence/nine-axis-quality-20261111-1)):

| Nine tasks, requested Sonnet 5.5 / low | hrns | Claude Code | Pi | opencode |
| --- | --- | --- | --- | --- |
| External checks passed and exit 0 | 9/9 | 7/9 | 9/9 | 9/9 |
| Median wall time, all attempts | 12.7 s | 13.1 s | 12.0 s | 10.4 s |
| Median reported tokens | 59,763 | 178,069 | 18,561 | 70,244 |
| Total reported tokens | 692,410 | 1,364,634 | 209,140 | 629,058 |
| Median harness memory | 10.3 MiB | 677.4 MiB | 145.3 MiB | 555.1 MiB |

**Protocol deviation:** Claude Code returned first-party HTTP 429 on two tasks. The frozen runner missed that
structured pause signal and ran ten jobs after the first stop condition. All observations and failures are retained;
this is descriptive data, not a valid completed controlled comparison or a ranking claim. No attempt was retried.
Routes and user settings differ, and backend revision parity is unverified. The pause parser is now fixed and tested.
hrns's token total was 3.3 times Pi's on the nine tasks both solved; reducing single-agent token use remains a priority.

An optional compact catalog is now available to Standard/Full parents:
`hrns --plugin recipes/coding_toolset.lua --root PROJECT`. Basic coding, fan and parallel subagents stay visible;
`toolset` with `scope=full` opens other granted tools. Default startup is unchanged. A registered two-task
same-binary/API-route checkpoint ([record](eval/evidence/catalog-efficiency-20261111)) passed all external checks
in both arms: total reported tokens fell from 247,860 to 174,886 (29.4%), and total wall time from 72.1 to 62.5 s
(13.3%). It met its predeclared development gates. All four agent reports remained `partial`; external acceptance
does not upgrade those reports. One public pair does not establish broad superiority or justify default adoption.

A second registered public pair ([record](eval/evidence/catalog-transfer-20261111)) also passed both
external checks in both arms. Reported tokens fell 160,662 → 110,696 (31.1%) and wall time rose
30.8 → 31.4 s. The large-file reports remained `partial`; multi-module reported `completed` in both
arms. This within-Full checkpoint used one attempt per cell and did not measure billed cost.

The optional `recipes/read_preview.lua` bounds path-only reads to an 8 KiB content preview.
With the compact catalog held constant on large-file ([record](eval/evidence/read-preview-20261111)),
the first read fell 49,105 → 8,264 bytes including the cursor. Both artifacts passed the external grader
and both agent reports remained `partial`. Reported tokens fell 74,356 → 68,425 (8.0%) and wall time
fell 16.2 → 14.3 s. The checkpoint **missed its predeclared 15% token reduction gate**.

An optional follow-up archives older previews with an exact `result_read` reference
([record](eval/evidence/read-preview-retention-20261111)). With the preview held constant, early
archival reduced the third request's input from 11,642 to 8,157 tokens. Both artifacts passed the
external grader and both reports remained `partial`. Total reported tokens fell 68,430 → 64,088
(6.35%), with requests 6 → 7 and cache-write input 13,071 → 13,837. It also **missed the 15% token gate**.

A transfer checkpoint on the frozen Rust/Lua workspace-confinement task
([record](eval/evidence/repo-c2-preview-retention-20261111)) exhausted the native inference budget in both
arms before editing. The external grader failed both artifacts. Neither arm made a path-only read, so
early preview archival was **unexercised**. Identical numbered lines accounted for 912/1,550 and
562/1,198 returned lines, respectively.

The optional `recipes/coding_range_reads.lua` exposes overlap-aware `read_many` in the compact catalog.
An [offline replay](eval/evidence/repo-c2-overlap-replay-20261111) of the 26 recorded ranges reduced
tool-result bytes from 166,614 to 81,464 (51.1%). Every original line remained available across the
sequence, and explicit repeat can recover lines missing from active context. The replay used zero model
requests and measures tool output.

The [live range-reading checkpoint](eval/evidence/repo-c2-range-reads-20261111) failed the
workspace-confinement task in both arms before editing. The candidate used `read_many` once, then
ordinary `read`; no overlap was skipped. Reported usage was 245,233 / 248,048 tokens. The quality
gate failed, so it establishes no efficiency gain. The optional `coding_shared_reads.lua`
now routes explicit single reads through the batch reader's validation and coverage. An
[offline mixed-tool replay](eval/evidence/shared-range-replay-20261111) reduced result bytes
180,176 → 86,113 (52.2%) and skipped overlap in 18 rows, while preserving all original lines across the
sequence. Explicit repeat restores covered text and changed files invalidate coverage. A subsequent
[single live candidate](eval/evidence/repo-c2-shared-reads-20261111) skipped overlap in 6 batch rows but
still exhausted its inference budget before editing and failed the external grader, using 244,233
tokens. Its single-read activation gate was unmet. Historical runs provide no causal efficiency estimate.

A subsequent correctness checkpoint ([record](eval/evidence/manifest-check-guidance-20261111)) compared old/new
Full builds with the same compact recipe. It removed invented Cargo-module reminders on the two manifest-free
Rust tasks (2 deferrals → 0), with all four artifacts passing external checks. It **failed its efficiency gates**:
reported tokens rose 145,589 → 160,077 (+10.0%) and wall time rose 55.9 → 68.1 s (+21.8%). No attempt was retried.
The correctness fix remains; no performance gain is claimed. General verification still produces partial reports,
and standalone compile/test evidence needed further work.
A subsequent [offline correctness change](eval/evidence/standalone-rust-checks-20261111) now recognizes direct
standalone Rust libtest execution when compiler dependency output covers edited Rust sources and binary/source
hashes match. A fixed old/new fixture reduced the generic verification deferral from one to zero; both reports
remain partial. Compilation alone, zero tests, failure, replacement, unrelated inputs and shell wrappers remain
unverified. Real-model efficiency for this change has not been measured.

The comparison suite ([docs/comparison-suite.md](docs/comparison-suite.md)) runs on one Mac. Requested models are
matched within groups; authentication routes and backend revisions can differ. Every run is counted.
Earlier repeated release results, 2026-11-09 ([suite-20261109-release-2](eval/evidence/suite-20261109-release-2)):

| Footprint, no model | hrns 0.1.0 | Codex 0.167 | Claude Code 2.1.319 | opencode 2.1.2 | Pi 1.3.0 |
| --- | --- | --- | --- | --- | --- |
| Executable or install | 7.9 MB | 271 MB | 322 MB | 189 MB | 114 MB |
| Idle UI memory | 6 MiB | 66 MiB | 228 MiB | 186 MiB | 163 MiB |
| `--version` | 0.005 s | 0.015 s | 0.021 s | 0.065 s | 0.2 s |

| Single agent, 9 graded tasks, 2 runs each | hrns | Claude Code | Pi | opencode |
| --- | --- | --- | --- | --- |
| Passed | 17/18 | 18/18 | 17/18 | 18/18 |
| Median wall time per task | 13.3 s | 20.6 s | 11.8 s | 12.4 s |
| Median tokens per task | 56k | 182k | 16k | 54k |
| Median harness memory | 14 MiB | 594 MiB | 152 MiB | 558 MiB |

| Single agent, 5 changes to hrns's own Rust source | hrns | Claude Code | Pi | opencode |
| --- | --- | --- | --- | --- |
| Passed | 5/5 | 5/5 | 5/5 | 4/5 |
| Median wall time per task | 290 s | 197 s | 150 s | 227 s |
| Median tokens per task | 730k | 492k | 121k | 279k |
| Median harness memory | 679 MiB | 1044 MiB | 783 MiB | 1054 MiB |

| Five subagents at once, 5 runs each | hrns | Claude Code |
| --- | --- | --- |
| Short set: tasks passed | 24/25 | 24/25 |
| Short set: median wall time | 26.4 s (difference 12-42 s faster, 95%) | 44.4 s |
| Short set: peak process-tree memory | 83-116 MiB | 374-398 MiB |
| Hard set (the 5 source changes): tasks passed | 24/25 | 24/25 |
| Hard set: median wall time | 539 s (difference 120-476 s faster, 95%) | 875 s |
| Hard set: peak process-tree memory, with builds | 3.6-7.3 GiB | 2.6-4.2 GiB |

Harness memory excludes the compilers and tests the agents ran, except in the last row.

hrns against Codex, both on GPT-6.1 Sol through the ChatGPT plan, one run each ([suite-20261109-gpt-3](eval/evidence/suite-20261109-gpt-3)):

| Same GPT model | hrns | Codex 0.167 |
| --- | --- | --- |
| 9 graded tasks: passed | 8/9 | 8/9 |
| 9 graded tasks: median wall time, tokens | 34 s, 42k | 31 s, 93k |
| 5 source changes: passed | 5/5 | 4/5 |
| 5 source changes: median wall time, tokens | 238 s, 439k | 164 s, 894k |
| Median harness memory (simple, hard) | 14 MiB, 512 MiB | 505 MiB, 1067 MiB |

100 local pages fetched, stripped and summarized at once (fan-100, one run per arm; [suite-20261110-fan100](eval/evidence/suite-20261110-fan100), [-2](eval/evidence/suite-20261110-fan100-2), [-3](eval/evidence/suite-20261110-fan100-3)):

| fan-100 | Model | Correct | Wall time | Peak process-tree memory |
| --- | --- | --- | --- | --- |
| hrns fan, worker given | Sonnet 5.5 | 100/100 | 4.8 s | 82 MiB |
| hrns, told only where the jobs are; the model wrote the fan worker itself | Sonnet 5.5 | 100/100 | 53 s | 78 MiB |
| Claude Code, one subagent per job | Sonnet 5.5 | 100/100 | 143 s | 543 MiB |
| hrns subagents, one per job | Sonnet 5.5 | 0/100 (children wrote nowhere the grader looks) | 147 s | 929 MiB |
| hrns fan, worker given | GPT-6.1 Sol | 100/100 | 12.3 s | 88 MiB |
| Codex, one subagent per job | GPT-6.1 Sol | 100/100 | 436 s | 10.7 GiB |
| hrns subagents, one per job | GPT-6.1 Sol | 64/100 | 581 s | 973 MiB |

When and how to combine a fan with subagents, with thirty checked cases: [docs/fan-and-subagents.md](docs/fan-and-subagents.md).

**What this shows.**
- **Pass rates were close in the repeated release run.** On that single-agent set, hrns and Pi each missed `noisy-output` once: the visible tests passed but a hidden case did not ([analysis](docs/harness-design-20261109.md)). In the hard subagent set, hrns missed one change that built under Full but not under Minimum, and Claude Code missed one whose full test suite failed. The newer short rerun also contains the provider failures and protocol deviation described above.
- **hrns is lightest as a process.** It needs a fraction of the others' memory at idle and on simple tasks.
- **hrns is fastest with subagents.** Five at once finished well ahead of Claude Code on both sets, with the same pass count.
- **Against Codex on GPT, hrns used about half the tokens** and passed one more hard change (Codex's miss failed the full test suite), but took longer per task.
- **Alone on hard tasks with Claude, hrns is the slowest and spends the most tokens.** Pi solved the same five source changes in half the time with a sixth of the tokens. Making long single-agent work cheaper is where hrns has most to gain.

**Limits.** These are public tasks that were written and tuned during development, not a holdout. To run a cycle again (about 15 minutes, a few USD):

```sh
python3 eval/suite.py plan --tier cycle   # commit and push the plan, then
python3 eval/suite.py run eval/evidence/suite-YYYYMMDD
```

<!-- END ORIGINAL COMPARISON -->

<!-- BEGIN ORIGINAL APPENDED UPDATES -->
### Comparison coverage restart (2026-11-13)

The [file-only common-client profile](eval/evidence/file-only-common-clients-20261113/README.md)
now removes command tools and executor access consistently for hrns, Pi and OpenCode.
All three actual CLIs passed read/write, retained-session and later-input controls (30 scripted
responses total). This corrects the earlier unserviced-command mismatch; it is not a new
model-quality or efficiency score, nor a substitute for the coding/build comparison.
Claude Code's [native Read/Bash roundtrip](eval/evidence/coverage-restart-summary-20261112/README.md)
is also qualified with scripted responses. Codex macOS startup remains blocked by the selected
managed-preference policy; the initial current-version Linux catalog probes timed out.
[Environment records](eval/evidence/coverage-environment-recheck-20261113/README.md) retain those
failures. After [Docker Desktop recovery](eval/evidence/docker-recovery-20261113/README.md),
[Linux Codex0.167.1 transport](eval/evidence/codex-linux-after-recovery-20261113/README.md)
passed one local scripted request with all cleanup checks. Its explicitly modified standard-Responses
catalog is retained. A [native shell roundtrip](eval/evidence/codex-linux-tools-v2-20261113/README.md)
then passed two commands/three scripted requests, matching receipts and independent exported-file
verification, with all cleanup checks. The initial evaluator export failure remains inconclusive.
Task quality, dedicated patching and matched coding-environment qualification remain open. The [full coverage sequence](docs/coverage-restart-20261112.md)
and the original nine-axis objective remain open.

The [fresh-data file-goal comparison](eval/evidence/file-goal-comparison-20261113/conclusion.md)
has now closed: OpenCode met both artifact and lifecycle requirements. Pi produced both correct
artifacts but failed the completion-claim contract; hrns yielded waiting without producing the
first output. Total22 requests/106,330 tokens, conservative API equivalent$0.175455, unknown usage0.
No task-efficiency advantage follows from either failed run. This narrow result does not establish
coding/build ability, general harness rank or multiweek persistence.

The [counterbalanced goal-guidance comparison](eval/evidence/goal-guidance-delta-20261113/conclusion.md)
accepted1/2 for both old and new policies. The equally accepted pair used17.79% fewer tokens
with the new policy, but one pair is not a general efficiency result. Both failed the other
case through incorrect final arithmetic despite completion claims. Total42 requests/337,114
tokens, conservative API equivalent$0.556259, unknown usage0. Further work prioritizes real
coding/build verification rather than repeating this file-only example until it passes.

The [common delegated host-command control](eval/evidence/delegated-host-coding-v2-20261113/README.md)
passed actual hrns/Pi/OpenCode CLI build-and-run paths through the existing executor_socket
interface. This resolves the nested-boundary routing issue for a parent-frozen two-command
fixture, with command receipts and parent-canary read denial. It is not an arbitrary-code
executor or a new model coding score. Normal product boundaries remain unchanged; general
coding evaluation still requires a qualified resource-bounded backend.

The [Linux coding-backend controls](eval/evidence/coding-backend-controls-20261113/README.md)
passed offline Rust compile/run, selected authority checks, configured-resource inspection,
output truncation and a controlled deadline stop. These are infrastructure controls, not new
model scores. Workspace sharing across native clients and unambiguous deadline receipts remain
gates before a matched general coding campaign.

The evaluator now [observes command deadlines in the parent](eval/evidence/coding-backend-parent-deadline-20261113/README.md)
before a later container fallback. Nine policy/live checks distinguish a controlled deadline from
normal exit137; the fresh Rust/backend controls also passed. Historical receipts are unchanged.
Workspace integration and broader comparative task evidence remain open.

[Installed Pi1.3.0 on Linux](eval/evidence/pi-linux-volume-20261113/README.md) passed native
read/write/bash on one shared private volume, four scripted requests, independent exported-file
verification and cleanup. Native event closure is retained separately from the initial generic
parser fields. This removes the need for host-file synchronization for that configured Pi path;
matched offline command authority and the other current Linux clients remain unqualified.

[Current-source Linux Full build](eval/evidence/hrns-linux-current-20261113/README.md) succeeded
after an offline dependency-image refresh; the selected Linux syscall test passed1/1 and the
static binary launched in the common helper image. This is not a full Linux suite or workflow
qualification. [OpenCode2.2.6 configured Linux transport](eval/evidence/opencode-linux-current-20261113/README.md)
also has independently verified native stop/marker/cleanup evidence; its original parser error
remains inconclusive. Native tool integration and equal command authority are still required.

[OpenCode native Linux read/patch/shell](eval/evidence/opencode-linux-filetools-20261113/README.md)
passed four scripted requests and exact exported-file checks. [hrns native read/write plus delegated
Linux command](eval/evidence/hrns-linux-filetools-delegated-20261113/README.md) has matching native
completion, command and export evidence; the initial evaluator event-name failure is preserved
and independently reviewed. Earlier state/HTTP/rootless execution refusals remain recorded.
These establish shared-volume routes, not equal command authority or model-quality rankings.

[Three-client common Linux command controls](eval/evidence/linux-common-executor-review-20261113/README.md)
now pass for hrns/Pi/OpenCode: native file tools,12 scripted requests,3 delegated commands, the
same parent command backend/Rust image, exact exports and cleanup. Pi's initial config-ownership
refusal remains recorded. Command placement now matches; actual client builds, whole-agent
authority parity and upstream inference qualification remain gates, with no score promotion.

[Native edit/build integration](eval/evidence/linux-client-build-review-20261113/README.md) now
passes for hrns/Pi/OpenCode: each creates Rust source through its native editing tool, compiles
and runs it through the common offline command backend, and returns the exact result.12 scripted
requests/3 commands, exported sources/binary digests and cleanup verified. These are integration
controls; source selection is scripted and earns no autonomous task/efficiency score.

[Native hrns Responses and parent budget integration](eval/evidence/hrns-linux-responses-budget-v2-20261113/README.md)
is now exercised on Linux:4 scripted requests,3 exact opaque-history replays, actual delegated
Rust build/run,28 native budget queries, all settlements known and a fifth admission refused
before dispatch. Original evaluator expected-status failure is preserved with independent raw
closure.27 tests passed/2 explicit native checks skipped. Real upstream compatibility, frozen
runtime inputs and registered independent task comparisons remain open; no quality score changes.

[Independent coding acceptance preparation](eval/evidence/coding-grader-qualification-20261113/README.md)
now covers interval union and idempotent ledger repair (65 cases). Two references passed, eight
seed/mutant implementations failed, and four additional typed-API/manifest controls verified
public interface and immutable-input gates. Six grader-contract tests passed. No model trial
or score change; these small task families address execution/accepted-output efficiency only.

[Registered six-cell coding microcomparison](eval/evidence/linux-coding-comparison-v5-20261113/README.md)
freezes runtime dependencies, model, source/grader, fixed order and conservative USD30 campaign
ceiling before inference. All six scripted cells pass native completion, positive local tests,
independent acceptance and cleanup;31 contract checks passed. Earlier preparation failures remain.
Real-model results are pending and do not yet change scores.

The [six-cell coding result](eval/evidence/linux-coding-comparison-v5-20261113/conclusion.md) is
closed: all three clients passed every external functional case. Registered completion was
hrns2/2, OpenCode2/2, Pi1/2; Pi's other result passed functional/local tests but used a compound
repair/test command excluded by the frozen completion rule. hrns used55.50%/39.60% fewer tokens
than OpenCode on the two accepted tasks, but2.77x Pi on accepted ledger. Token leadership remains
unproven. Total35 requests/173,082tokens, conservative API equivalentUSD0.285602, unknown usage0;
invoice unknown. Next investigate Full's26-tool/4,257-token initial catalog versus Pi's4/518,
using existing Lua catalog/discovery mechanisms before broader prospective comparison.

The optional [coding catalog recipe](recipes/coding_toolset.lua) now enables selected tool names
or name fragments without loading every permitted schema. Existing full/reset modes remain,
selections survive resume, and host authority is unchanged. [Verification and static sizes](eval/evidence/selective-coding-catalog-20261113/README.md):
compact stays13 definitions (+166 JSON bytes over the old recipe); adding read_many exposes14
instead of the38-tool full fallback. Four native contract checks and the sequential156/332/842
Cargo checks passed (Full12ignored), with a normal Full build. Default Full and real-model scores
are unchanged; task-level token benefit remains to be measured prospectively.

A [four-cell optional-catalog A/B](eval/evidence/coding-catalog-ab-v2-20261113/README.md) now
freezes default/selective policy order, identical task/model/authority/grader and a conservative
USD20 campaign ceiling. All4 Linux scripted cells passed actual selective discovery, tests,
independent acceptance and cleanup. A reporting counter mismatch from preparation is retained
and corrected. The real run is now closed: all4 functional submissions passed, but each policy
accepted1/2 overall because two runs used invalid `plan.finish_status="done"`. There is no
equally accepted pair for task-efficiency claims. Initial tool-schema input fell from4257 to2591
provider tokens; this alone establishes no whole-task gain.19 requests/113642 tokens, conservative
API-equivalent USD0.187518 (invoice unknown); independent closure confirms cleanup and usage.
Next improve explicit completion API ergonomics while preserving verification gates.
No default policy or rating change yet.

Interactive `plan.finish_status` now accepts `completed` and alias `done`, using the existing
omitted-status success path. This addresses both observed catalog A/B argument failures without
changing their recorded outcomes. [Regression evidence](eval/evidence/explicit-plan-completion-20261113/README.md)
confirms unfinished plans still defer and unchecked source still returns partial for both aliases;
sequential Minimum/Standard/Full tests, normal Full build and4 native tests passed.
This is API robustness evidence, not a new paid comparison or improvement in harness ratings.

[Codex Linux common-MCP coding qualification](eval/evidence/codex-common-coding-v5-20261113/README.md)
now exercises real read/write/exec calls through the same isolated Rust command backend:4 synthetic
requests,2 local tests,32 external cases and cleanup independently checked. This uses hrns MCP tools
and an explicit Responses-compatible catalog, not default/native Codex tools; native shell authority
remains exposed but unexercised. No paid inference or comparison score. Preparation failures remain;
second-family and authority-parity qualification are still required before a registered comparison.

The [second Codex common-MCP family](eval/evidence/codex-common-ledger-20261113/README.md)
also passes2 local/33 external checks with synthetic responses. [Selected boundary controls](eval/evidence/codex-common-boundary-20261113/README.md)
confirm MCP path denials and legitimate backend reads, but native Codex shell can read the
nonsecret MCP configuration outside the workspace. Thus this profile is **not matched authority**;
restrict native execution or keep a separate track before paid comparison. No upstream calls or scores.

An explicit [Codex MCP profile with native command tools disabled](eval/evidence/codex-mcp-no-shell-review-20261113/README.md)
now passes both known families (2 local tests and32/33 external cases). `features.shell_tool=false`
removes native command schemas and an intentionally supplied exec_command is rejected, while
MCP path denials and legitimate reads still work.14 synthetic requests, no upstream cost;9 owned
containers absent. Native apply_patch and agent tools remain, so complete authority parity and
paid-comparison eligibility are still unproven. This profile is separate from default Codex.

The next [explicit restricted Codex MCP configuration](eval/evidence/codex-mcp-restricted-review-20261113/README.md)
also removes native apply_patch/agent namespaces through recorded model-metadata edits. Both known
families pass2 local tests and32/33 external cases; intentionally supplied shell, patch and agent
calls are rejected as unsupported. No child agent was spawned.16 synthetic requests, zero upstream
cost,9 recorded containers absent. This closes those selected bypasses only; default/native-product
behavior, full authority parity and real-model quality remain separate and unproven.

A current-release [persistence-format ABBA](eval/evidence/parallel-persistence-abba-20261113/README.md)
verified400/400 scripted Full CLI jobs at100 process slots. Atomic JSON averaged9.301s; opt-in
two-slot checkpoints6.474s (30.39% lower wall time), with all markers/answers/session records
verified. Three focused checkpoint fault/compatibility tests passed.800 synthetic requests, no
paid inference. This is one-host CLI/storage evidence, not a live-model or1000-way speedup,
native-fan timing, or a new Pi ranking. Default formats/goal admission remain unchanged.

[Actual post-tool SIGKILL recovery](eval/evidence/checkpoint-live-recovery-v2-20261113/README.md)
now passes for both JSON and two-slot sessions: ordinary same-session resume preserves the
original objective and completed tool effect, with no write replay. A native fan/three-child
slot integration also passes after correcting its stale fixed-log-name expectation to verify
returned unique private stderr paths. Initial fixture/test failures remain. This covers one
post-result crash window, not write-phase/power-loss recovery or long-duration autonomy.

[Native goal checkpoint-slot integration](eval/evidence/native-goal-slots-20261113/README.md)
now connects opt-in two-slot storage to strict parent lifecycle validation. Verified raw bytes
use the duplicate-key-rejecting parser; empty, ambiguous, corrupt, oversized or changing
checkpoints fail closed. Sequential156/332/843 checks passed (Full12ignored), normal Full
build and4 native controls passed, including same-goal wait/owner replacement in slot format.
Default JSON, original cumulative budgets and unknown-effect stop rules remain. No paid
inference or native-goal speedup/endurance claim; earlier historical format refusals are retained.

[Native goal preload validation](eval/evidence/native-goal-duplicate-preload-20261113/README.md)
closes a reproduced JSON/slot gap: malformed duplicate keys were previously normalized by
resume before final validation. Existing state is now strictly checked before Lua load; both
negative controls stop unknown without another inference or rewriting the invalid file.
Valid resume/original-cap controls pass; sequential156/332/843 tests (Full12ignored), normal
Full build and5 native controls pass. Synthetic responses only; no paid run or ranking change.

[Current Linux Full qualification](eval/evidence/linux-full-refresh-v2-20261113/README.md)
now pins source80575eb6 and a new immutable ARM64 binary:21 storage tests and two scripted
native coding cells (2 local tests and32/33 external cases each) pass. The first Linux gate
failed because an isolated lock test cleared HOME in a numeric-UID container; that failure
is retained, the test now receives an empty private home, and product identity checks stay
strict. Eight synthetic requests reconcile with unknown0;7 recorded containers absent.
No paid inference or new score. Older comparison binaries/results remain frozen; full
Linux/goal-daemon/Pi and real-model re-evaluation are still separate outstanding work.

A [registered new-family LRU repair comparison](eval/evidence/debug-lru-comparison-20261113/conclusion.md)
is now closed: hrns accepted56/56 with6 local tests; Pi completed with5 local tests but only33/56
external cases; OpenCode is inconclusive after one unknown-usage inference failure.29 attempts,
28 settled/189783 known tokens. Known conservative equivalent USD0.313152 plus unresolved
reservation USD1.739259; invoice unknown. All owned broker groups/recorded containers absent.
No equally accepted pair supports token superiority. Four failed same-file edit_many batches
in hrns identify a concrete API-efficiency improvement target; original failures/unknown remain.
This is one new family/one attempt each, not a broad rank or weekly score improvement.

[Same-path edit_many support](eval/evidence/same-file-edit-many-20261113/README.md) now addresses
the four observed LRU batching failures: nonoverlapping replacements use original bytes/line
numbers, validate every file before writes, and write each identical path once. Hash rechecks,
partial-I/O reporting and existing2–8/512KiB limits remain. Sequential156/332/844 tests passed
(Full12ignored), normal Full build and5 native controls pass in Standard/Full. The exact first
failed LRU batch replays offline and reports unverified compilation truthfully. No paid model
or measured token-efficiency gain; original comparison outcomes/reservations remain unchanged.

[Inference-error diagnostic correction](eval/evidence/inference-error-kinds-20261113/README.md)
recovers the retained LRU broker category: OpenCode's failure was HTTP503/transient,
which the evaluation bridge had reduced to unknown. A shared fixed allowlist now
preserves this and incomplete/output-limit categories without exception text or
retries.14 offline controls pass (2 native-dependent skips); original outcomes,
unknown usage and reservation remain unchanged. This is diagnostic coverage, not
a task-success or token-efficiency improvement.

[Updated Linux Full qualification](eval/evidence/linux-edit-batch-refresh-20261113/README.md)
builds source9fbf8ec2 offline and passes the targeted same-file edit unit control.
The original rejected batch now changes3 files through native tools; a scripted
LRU repair passes7 local tests/all56 independent cases with6 synthetic requests,
unknown0 and4 recorded containers independently absent. This qualifies the new
binary for prospective trials; no real-model efficiency gain or broad rank inferred.

[Registered edit-batch development ABBA](eval/evidence/edit-batch-abba-20261113/conclusion.md)
is closed: old/new/new/old all unaccepted (56/42/50/37 of56 cases; only new positions
native-completed).74 requests/746228 known tokens, USD1.231312 conservative equivalent,
unknown0;22 containers and4 parent broker groups independently absent. Grouped edits
remove repeated-path rejections but successful task-token efficiency is unproven.
New candidates changed/added test expectations to fit incorrect LRU behavior;
independent cases caught it. Requirement-grounded verification is the next product
quality target, with prior failures preserved and no grading relaxation.

[Requirement-grounded test guidance](eval/evidence/test-expectation-guidance-20261113/README.md)
addresses the latest quality failure with common Standard/Full instructions and
one libtest-failure reminder per state: derive expectations from requirements,
justify corrections to conflicting tests, and do not weaken tests merely to pass.
This is advice, not semantic proof or a new completion/approval gate. Sequential
156/332/845 Cargo checks pass (Full12ignored), Full builds, and4 native preset cases
preserve real test failures while allowing explicitly requested corrections to
complete. No live model-quality or efficiency improvement claimed yet.


[Fresh installed-distribution measurement](eval/evidence/installed-payload-20261113/README.md)
uses explicit macOS ARM64 payload boundaries for all five products, including
closed-source clients: hrns Full8.09MiB, Pi plus Node212.77MiB, OpenCode221.05MiB,
Codex0.167.2 package407.76MiB, Claude Code308.71MiB. Fifteen isolated --version
calls succeed; paired file/network policy controls and payload inventories pass.
These are packaging/version-command measurements, not cold agent startup,
functionality parity, whole active memory or an overall lightweightness rank.
[Current eight-axis coverage](docs/reports/weekly/coverage-20261113.md) keeps missing
comparisons explicit; persistence remains required in the full nine-axis goal.


[A fresh fan I/O curve](eval/evidence/fan-io-curve-20261113/README.md) returns exact
results for1000/1000 jobs at windows1/10/100/1000, with receiver-confirmed overlap
1/10/100/1000 and outer wall105.617/11.069/1.617/0.642s. Two separate single-listener
barrier trials with existing start-batch32 each hold1000 requests pending and finish
all jobs.6000 fan plus1000 independent receiver-control requests, zero model calls.
This verifies local Lua I/O overlap, not1000 full coding agents or reasoning speedup;
whole sampled topology includes receiver/evaluator and each curve point ran once.

[Native multi-event mechanism qualification](eval/evidence/native-goal-events-20261113/README.md)
now covers JSON/slots, three cumulative requirement stages, waiting-owner SIGKILL,
queue-note wakeup and a failed read followed by continuation. Four recorded cases
keep one objective/session and the original10-request grant; independent checks
confirm artifacts, strict checkpoint bytes, known positive synthetic usage and
absent owners/closed fixtures. Existing in-flight unknown/no-replay and durable
completion recover-once controls pass. No real model or endurance score; combined
compaction and a fresh cumulative task/grader precede the next registered pilot.

[Native compaction across goal-owner loss](eval/evidence/native-goal-compaction-events-20261113/README.md)
passes JSON/slots controls: active context omits an original fact after10379→7663-byte
compaction; a replacement owner retrieves the3512-byte SHA-verified original
segment. Three cumulative stages preserve data and the original12-call goal cap,
including one summary call. Four prior event paths still pass; altered evidence
with an unverified receipt, source corruption or missing summary charge is rejected.
This is selected-policy/scripted mechanism evidence, not default-policy/model
quality or real long-duration performance. Fresh operational task/grader and bounded
real-model registration are next; the14-day evaluation remains unstarted.

[A fresh cumulative stock-operations task](eval/sustained_goal/stock_task_v1/README.md)
is prepared for the sustained-goal pilot: one Rust CLI and live journal evolve
through receive/reserve, shipping/release and count/backup/recovery requirements.
Independent Python/Rust reference qualification passes31/37/46 checks; six defective
implementations are caught, public tests pass3/3 on reference/fail3/3 on stub, and
prior-data-loss controls reject. No model or endurance result yet. Isolated grader/
wire integration and a separately pushed bounded plan remain prerequisites.

[Cumulative-input newline qualification](eval/evidence/stock-newline-oracle-20261113/README.md)
preserves exact UTF-8 event bytes so a trailing bare CR cannot be silently repaired
by the evaluator. Nine regressions pass; existing LF expectations and the
31/37/46 reference checks remain unchanged. Closed model results are not regraded.

[An explicit new-data stock variant](eval/sustained_goal/stock_task_v1/variants/cobalt-jade-v1/README.md)
now shares the original runner and semantic cases. Trusted reference replay passes
all three stages for both data sets, including invalid-backup rejection and recovery.
This remains a known-family preparation; variant-specific real-model quality
is not yet established.

[Variant native wire qualification](eval/evidence/stock-cobalt-jade-native-20261113/README.md)
now passes31/37/46 isolated checks plus cumulative artifacts and actual operation
receipts. Two overlong waits survive owner loss/restarts and early notes without
changing the original session or grant. This uses22 synthetic requests, no real
model; fixed-offset autonomous quality and long-duration performance remain open.

[The single new-data real pilot closed without acceptance](eval/evidence/native-cobalt-jade-pilot-20261113/conclusion.md):
first fixed checkpoint not reached, no functional grade/later event; interrupted
executor writeback remains unknown.39 requests/656,956 tokens/conservativeUSD1.083997,
provider unknown0. Workspace/staged sources and original failed cleanup receipt
are retained; recorded containers are absent. The staging identity defect is fixed
below; accepted autonomous recovery remains unproven, with no replay or trial retry.

[The staging identity fix](eval/evidence/stable-stage-identity-20261113/README.md)
keeps validated imported contents beneath one stable private journal location.
The original implementation fails the new regression; replacement, invalid input,
cancelled commit and preservation/disposal are covered without treating unknown
writeback as success. This is a product mechanism fix, not a new model result;
old failed trials remain closed and unchanged.

[A new natural-cadence runner](eval/evidence/natural-pilot-runner-controls-20261115/README.md)
now qualifies multiple native work quanta per event, stopped captures,114 protected
functional checks and actual cumulative/recovery receipts on fresh exposed-family
data. Sixteen current/legacy controls pass with supplied responses only.
[Its single preregistered real attempt](eval/evidence/native-natural-stock-pilot-20261115/conclusion.md)
closes inconclusive at first admission: provider usage_limit, no complete response,
known settlements0, one unresolved1,058,192-token/USD1.746017 reservation. All
functional stages are unexercised; these are exposure bounds, not measured spend.
No retry, regrading or ranking change; useful multiweek pursuit remains open.

[Known usage-limit errors now stop before retry hints](eval/evidence/permanent-usage-stop-20261115/README.md)
on the ordinary HTTP and common Lua paths, including HTTP200/429/503 with a known
permanent code/category. Local wire controls verify one request and a fixed,
sanitized diagnostic; normal transient429 backoff remains. Sequential tier checks
and Full build pass. No new model calls, accounting refunds or ranking claim;
the closed natural pilot's unresolved reservation remains unchanged.

[Actual Full-child operation controls](eval/evidence/fan-agent-operations-controls-20261115/README.md)
now preserve16/16 unique inputs and sorted outputs at node/agent windows1/4/16,
with actual paired successful read/exec/plan and native completion receipts.
Workflow-overlap peaks1/4/16 and invocation times are descriptive; responses are
supplied, and child usage remains incomplete for aggregate settlement. This is
not real-model quality, comparative efficiency or100/1000-agent performance.
Initial observer defects and negative acceptance controls are retained.

[A fresh sampled resource curve](eval/evidence/fan-agent-resources-controls-20261115/README.md)
keeps16/16 supplied-response child operations accepted at windows1/4/16.
Product process RSS sums are41.2/96.0/349.1MiB; receiver/controller/observer-inclusive
sums are103.4/160.4/417.1MiB. Shared pages are double-counted and short peaks may be
missed; these are descriptive samples, not hard RAM bounds or1000-agent estimates.
No runtime dependency, paid inference or ranking change accompanies the measurement.

[Optional parent-selected memory admission](eval/evidence/fan-memory-slots-20261115/README.md)
now uses a Lua policy to reduce Full child slots from explicit parent/child RAM
estimates without expanding the original grant. Zero affordable slots refuse
child startup, while ordinary Lua fan remains available. This is count admission,
not enforced RSS, measured memory savings or a ranking upgrade; defaults remain
unchanged unless the parent loads the policy.

[Actual parent/fan integration](eval/evidence/fan-memory-native-controls-20261115/README.md)
confirms the memory policy's two-child admission and four correct native child
operations, but the parent remains unknown because child usage is not settled.
Uncertain fan accounting now explicitly stops both main and decision requests,
including when a smaller fan subgrant leaves numeric headroom. Six native controls
and sequential tier checks pass without refunding uncertainty or accepting the
parent workflow. [Broker-owned fan-scope integration remains open](docs/native-fan-accounting-gap-20261115.md).

[Native ledger observation](eval/evidence/native-ledger-observation-controls-20261115/README.md)
now distinguishes a durable budget from a reused socket via a policy-bound ledger
ID, live unsettled count and observed settled/in-flight/unknown state. Actual
restart/replacement/relocation and unknown-restart controls pass with zero model
admissions. This is a global snapshot, not a per-fan closure receipt: no retained
fan grant is released and the parent continuation gap remains open.

[First native inference scopes](eval/evidence/native-inference-scopes-controls-20261115/README.md)
now attribute registered strict direct-Anthropic admissions and total tokens to
finite scopes, fence new calls before draining and retain unknown/over-bound
exposure across restart. Interleaved callers are excluded. Native Unix/HTTP
controls and sequential tier checks pass with zero external calls. This is a
[control-plane API](docs/native-inference-scopes.md), not a money wallet or the
automatic Full fan adapter; parent continuation remains unfinished.

[Declared source inventories](eval/evidence/declared-source-inventory-20261113/README.md)
now retain Pi/OpenCode CLI package closures, file/manifests hashes and explicit
test/generated/dependency review categories. Cached source versions differ from
the exercised installed products, so no maintained-code ranking follows. Current
hrns Rust inventory is36,532 retained non-test token lines at8b7297f0; Lua and
dependency code remain separate, with language/build normalization still open.

[Fixed-boundary observations](eval/evidence/checkpoint-observation-20261113/README.md)
are now saved before candidate stop/cleanup can obscure a failed native claim.
Seventeen driver regressions pass; the exact revision/status acceptance gate is
unchanged. No historical model result is reconstructed, regraded or rerun.

[The read_many description is shorter](eval/evidence/read-many-description-20261113/README.md)
while typed parameters and executable Lua are unchanged. Its final1,038→821-byte
description projects about0.90% less catalogue JSON across four recorded scheduling
requests. This is not measured token savings or a quality gain, and is too small
to establish a solution to the accepted-task gap against Pi. No tools are hidden
or removed and the optional lean catalogue is not promoted to default.

[Two concurrent native coding cells](eval/evidence/parallel-coding-qualification-20261113/README.md)
now qualify marker isolation and simultaneous shared-wallet admission with real
commands/independent53-case grading, using scripted responses only. Both cells pass;
no model quality, serial speedup or100/1000 useful-agent result follows. Missing
volume identities limited the external cleanup audit; future cells now retain
them before seeding. The follow-up below verifies that addition separately.

[Three-client concurrent qualification](eval/evidence/three-client-parallel-qualification-20261113/README.md)
now exercises those identities with current Linux hrns, Pi and OpenCode: each
reference delivery passes53/53 cases/four local tests, with simultaneous shared-
wallet admission and12 settled synthetic requests. Twelve recorded containers and
three workspace volumes are independently absent. Current Linux build/one focused
stage-regression test pass. This closes selected mechanism/provenance gaps, not
real-model quality, serial speedup, native fan orchestration or100/1000 useful work.

[Batch comparison guards](eval/evidence/parallel-batch-acceptance-20261113/README.md)
now withhold speed ratios unless the same registered workload is fully accepted
in both real-inference conditions, with known usage and cleanup. Failed costs and
missing-job uncertainty remain visible;13 controlled tests pass. Actual matched
serial/concurrent performance remains unmeasured.

[A varied four-family workload](eval/evidence/varied-parallel-qualification-20261113/README.md)
now reuses the existing interval/ledger/LRU/scheduling seeds and graders. Four
concurrent native reference deliveries pass their32/33/56/53-case graders;18
synthetic requests settle with no pending usage. Sixteen checks and four real
grader metadata-path controls pass. Cleanup evidence is projected from receipts,
without altering original grades. A24-job real serial/concurrent pilot is drafted,
not registered or started; its budget convention is distinct from API billing.


[Isolated stock grader](eval/evidence/stock-isolated-grader-20261113/README.md)
passes the114 reference checks, rejects six buggy implementations plus timeout/
output-flood controls, and protects the supplied manifest/public tests before
execution. Generated code runs only in bounded no-network containers; oracle
answers stay outside. Paired authority/file-I/O checks pass;913 command receipts,
931 recorded containers and18 private volumes reconcile with confirmed cleanup.
No real model or endurance claim yet; native goal/wire qualification and bounded
registration remain before the live pilot.

The grader helper also ignores project Python modules (`-I -S`): a poison-module
control fails before hardening and passes afterward, with normal submission checks
repeated. This fixes evaluator integrity before inference; product runtime and
historical outcomes remain unchanged.


[Native stock wire qualification](eval/evidence/stock-native-wire-20261113/README.md)
now closes all three cumulative operational stages through the native goal owner,
Responses/Unix budget gateway and Rust Docker executor. One goal/session/original
grant survives a waiting-owner SIGKILL and later queue notes/restarts. All31/37/46
independent checks and live-data contracts pass;22 synthetic requests settle with
no unknown usage. Recorded grader resources (233 containers,3 volumes) are absent.
BusyBox/PAX and scripted finish-deferral failures remain preserved. This is a
scripted reference qualification, not autonomous task quality, compaction or weeks
of persistence. A finite committed/pushed real-model registration is the next gate.


[The finite native stock pilot closed](eval/evidence/stock-native-pilot-20261113/conclusion.md)
at its first checkpoint:29/31 functional checks, with failures on bare-CR rejection
and whitespace-only CRLF input. Live data/actual apply and native waiting pass;
later events/restart remain unexercised.17 calls/191,831 tokens settle, unknown0,
conservative ledgerUSD0.316529. Recorded72 containers/1 grader volume and owned
processes are absent. Repeated passing public tests did not establish all explicit
requirements; this is a task rejection, not accepted-output efficiency or endurance.


[Verification advice now distinguishes source from reports](eval/evidence/verification-scope-20261113/README.md):
report/CSV edits after an observed source check do not cause another source-check
follow-up. Pending or later source edits still require verification. The shared
Standard/Full prompt asks for focused coverage of explicit requirements absent
from supplied tests, rather than repeating an unchanged suite. Minimum156 /
Standard333 / Full846 (12ignored), Full build and five native TUI checks pass;
a retained-binary control confirms the eliminated report-only deferral. Model
quality/token gains remain unmeasured; the failed stock pilot remains rejected.


[Whole-process memory sampling controls](eval/evidence/topology-memory-controls-20261113/README.md)
pass child-allocation, reparenting, unrelated-process and required-service tests.
A fresh Full Release artifact is retained for the next five-product readiness
qualification. These are measurement prerequisites only: configured request-wait,
ordinary UI idle and actual coding/build memory remain distinct, and no new memory
rank is claimed. Existing Mac Codex startup restrictions remain explicit.


[Five-product native readiness qualification](eval/evidence/request-ready-memory-20261113/README.md)
now records all five cells: Pi/Claude Code pass the selected synthetic request-wait
path; hrns sends/answers but its observer gate fails on wrapped JSON; OpenCode and
Codex stop before a provider request. Original failures remain. The prospective reader fix has unit coverage, and private-state creation is
corrected for a future run; revised service topology remains a gate.
No external inference, ordinary UI/active coding memory or general rank follows.


[Changed-controller readiness closure](eval/evidence/request-ready-memory-v3-20261113/README.md)
qualifies four selected headless request-wait profiles, preserving all9 development
attempts and7 local provider requests (external inference0). hrns qualifies with
the wrapped-event reader; OpenCode includes private server+CLI and an explicit
session title. Codex reaches managed-preference synchronization failure under the
selected Mac isolation. All observed owned processes and11 endpoints are closed.
Single warm profile observations are not a general memory ranking or active-work
result; native catalogs, routes and tool restrictions differ explicitly.


[Four-rotation request-wait RSS series](eval/evidence/request-wait-rss-rotations-20261113/conclusion.md)
closes16/16 fixed cells, four launches/product: median9.73MiB hrns,144.19MiB Pi,
413.51MiB OpenCode (server+CLI),178.75MiB Claude Code. These are selected warm
headless synthetic API profiles with differing native catalogs/routes, not a
feature-equivalent UI/active coding or source-footprint rank. Codex's selected Mac
startup remains missing. Independent sums/order/ownership audit passes;20 endpoints
closed, private state removed,16 local provider requests and zero external inference.


[Source-observation decoder consolidation](eval/evidence/observed-change-parser-20261113/README.md)
fixes a reproduced source-check binding defect: observed command changes lost
paths through Lua multi-return truncation. A check mutating that source could
previously be reported completed. One decoder now preserves declared paths and
hash binding; mutating checks remain partial and a subsequent stable check can
complete. Runtime code shrinks10 physical lines; test/evaluation and mixed-inline-
test source counts are separate, with no cross-product code-size leadership claim.
Minimum156 / Standard333 / Full846 (12ignored), Full build and nine native test
methods pass, including headless Standard/Full. No paid inference or historical
result changes.


[A fresh dependency/resource scheduling family](eval/schedule_task_v1/README.md)
now has a qualified independent53-case oracle and typed Rust reference. Seven
algorithm faults, altered public inputs, wrong function/field types and stdout
noise are rejected; public tests pass3on reference/fail3on stub.17 recorded grading
containers are absent. The pre-dispatch argv-limit failure is preserved and fixed
by encoding inputs, without relaxing limits or changing cases. No model quality,
efficiency, endurance or comparative score follows; current-client wire qualification
and a separately committed bounded plan remain before real inference.


[Current Linux Full artifact](eval/evidence/schedule-current-linux-20261113/README.md)
is built offline from the current product source5a4e7aa2, with the common source/
verification regression executed1/1 and owned-container cleanup confirmed. The
immutable binary is retained; disposable source/archive copies are verified then
removed. Fresh task/client wire qualification and bounded registration still
precede model use; neither a full Linux suite nor task quality is inferred.

Scheduling comparison readiness: [native-tool qualification](eval/evidence/schedule-native-wire-20261113/README.md)
completed for hrns, Pi and OpenCode: each executed four local tests and passed
53 independent cases with scripted reference edits. This is transport/tool evidence,
not autonomous solving; the fresh real-model comparison remains unstarted.

[Registered scheduling comparison result](eval/evidence/schedule-comparison-20261113/conclusion.md):
all three native clients accepted53/53 independent cases. Whole-run tokens:
hrns30,522, Pi13,702, OpenCode41,446. hrns used26.4% fewer than OpenCode but2.23×Pi;
this single development task establishes no broad ranking or prior-week gain.
Total16 requests/85,670 tokens, conservative equivalentUSD0.141364, unresolved0.

[Scheduling token diagnosis](eval/evidence/schedule-token-diagnosis-20261113/README.md)
reconciles provider usage against retained requests: the Pi gap is concentrated in
input, with26 hrns tool schemas repeated on every request versus4 for Pi. Serialized
byte attribution is descriptive, not token savings; a lean discoverable catalog
requires native qualification and a new matched accepted-quality comparison.

[Optional lean coding catalogue](eval/evidence/lean-coding-catalog-20261113/README.md)
now reuses selective tool discovery with9 initial tools, including bounded batch
reads. Standard/Full native selection, resume, authority and Lua edit/completion
checks passed, alongside all three Cargo configurations. Local Full schema bytes
are26.75% below the existing optional compact profile; model-token/quality impact
remains unmeasured and ordinary defaults are unchanged.

[Lean Linux qualification attempt](eval/evidence/lean-linux-wire-20261113/README.md)
stopped before client startup: Docker workspace volume creation timed out in the
single instrumented follow-up. Both attempts are retained; native Linux lean-tool
behavior and model impact remain unexercised, with zero model requests/cost.

[Lean catalogue native TUI contract](eval/evidence/lean-native-tui-20261113/README.md)
passes actual local HTTP schema discovery, edit/syntax/explicit completion and
fresh-process resume with updated source receipts. This closes the macOS UI/state
path only; Linux Responses and real-model efficiency remain unqualified.

[Lean catalogue native Responses contract](eval/evidence/lean-native-responses-20261113/README.md)
passes Standard and Full Unix Responses discovery/edit/syntax/completion, with
opaque reasoning preserved exactly once across subsequent requests. Ten local
synthetic requests add compatibility evidence, not hosted-model or efficiency credit.

[Recovered Linux lean qualification](eval/evidence/lean-linux-wire-20261113/README.md#subsequent-engine-recovery-and-fresh-qualification) passes after independently observed engine recovery. This closes the synthetic native Linux tool gate, not model quality or token savings.

[Default versus lean A/B closed](eval/evidence/lean-catalog-ab-20261113/conclusion.md): no whole-task efficiency gain. Lean scheduling passes53 functional cases but omits the required extra local test; LRU passes for both but lean uses4% more tokens. No default promotion. Total35 requests/266,401 tokens, conservative equivalentUSD0.439577, unresolved0.

[Adaptive optional catalogue](eval/evidence/adaptive-lean-catalog-20261113/README.md)
now reveals permitted batch editing after successful distinct multi-file inspection,
reusing existing selection/resume and recording the cause. Native controls and all
three Cargo configurations pass; effects on model quality/tokens remain unmeasured.
The previous lean A/B failure and missing required test remain unchanged.

[Adaptive Responses integration](eval/evidence/adaptive-native-responses-20261113/README.md)
and [Linux native batch repair](eval/evidence/adaptive-linux-batch-20261113/README.md)
now pass: multi-file reads reveal batch editing in the next request, actual edits
and checks complete, and Linux independent grading passes56 cases. Fixed responses
establish integration only; model-quality/token benefit remains unmeasured.

[Completion requirement guidance](eval/evidence/completion-requirements-20261113/README.md)
now asks the existing plan tool to compare explicit task checks and required new
regressions with observed results before completion. Three Cargo configurations
and native completion-gate regressions pass. This is guidance, not automatic task
acceptance; the missing-test failure and unmeasured model effect remain explicit. A [current immutable Linux Full artifact](eval/evidence/completion-linux-build-20261113/README.md) now includes this guidance and passes its targeted completion regression; earlier model results remain unchanged.


[Parent-selected evidence review](eval/evidence/evidence-finish-review-20261113/README.md)
is an optional Full policy retaining original/current selected files for bounded
fresh-context assessment. [Native qualification](eval/evidence/evidence-review-workload-qualification-20261113/README.md) passes twelve synthetic coding cells and33 controller tests; the parent can choose the review output cap within its configured ceiling. This is mechanism evidence, not real-model quality.

[Registered evidence-review A/B](eval/evidence/evidence-review-ab-20261113/README.md)
closed inconclusive at its first default cell: six settled calls/46,376 tokens,
one transient native inference failure with unknown usage, seven later cells
unexercised. The artifact passes32 functional cases, but native completion and
required observed local tests are absent. The unknown reservation remains;
USD1.815781 is a conservative campaign upper bound, not actual consumption.
No review-arm result, token saving or ranking is established.

[Retained native failure reconciliation](eval/evidence/native-failure-reconciliation-20261113/README.md)
matches the latest failure to HTTP503 with an unparsed body, also observed in two
previous OpenCode cells on the shared native upstream route. This is distinct from
the earlier Unix relay disconnect; the failing upstream service and usage remain
unknown. Read-only diagnosis makes no new provider calls and changes no scores.

[Bounded original-memory lookup](eval/evidence/history-source-search-20261113/README.md)
adds an optional literal query to the existing history_read tool in parent-selected
recoverable sessions. It returns a matching page after verifying the complete
source, with no new index, dependency or retention authority. Sequential
Minimum156/Standard335/Full854 tests pass (Full12 ignored), and ordinary Full TUI
retrieves a known tail from a27KB source without returning preceding pages. This
is retrieval mechanism evidence, not accepted-task token savings or endurance. [Shared literal matching](eval/evidence/shared-literal-matcher-20261113/README.md) now reuses the workspace search algorithm and constructs no search table for ordinary history reads; this is code consolidation, not a cross-harness code-size or speed ranking. A [current Linux Full build](eval/evidence/current-memory-linux-build-20261113/README.md) passes ten focused history tests; [Linux CLI lookup](eval/evidence/linux-history-search-native-v3-20261113/README.md) passes under independent projection of retained native events, with all setup/parser failures disclosed. No new real-model comparison is established.

[Actual compaction/restart lookup](eval/evidence/history-search-compaction-resume-20261113/README.md)
now verifies the new query path through ordinary conversation, `/compact`, exit,
new-process session reload, history_map and exact original lookup. The marker is
absent from active compacted messages but retained in the verified source. Two
scripted native PTY controls pass; no model-selected recall or endurance claim.


[Native selective effort grants](eval/evidence/native-effort-grants-20261113/README.md)
now connect explicit parent elastic.efforts to one shared native broker ledger.
Ordinary Full TUI controls observe low main / high review / low main with cached
review reuse; automatic broker forwarding and default denial are separately
qualified up to an empty-auth boundary. Sequential156/335/860 checks pass
(Full12 ignored), plus native and legacy-review controls. No new model calls or
whole-task quality/efficiency claim; real mixed-effort and Linux qualification
remain open.

[2026-11-14 coverage update](docs/reports/weekly/coverage-20261114.md): real native Full integration and paired Claude Code context projection qualify selected contracts; historical ratings remain unchanged.

[Codex common-MCP parent admission](eval/evidence/codex-common-parent-profile-20261114/README.md) now has an explicit bounded tool profile; end-to-end comparative task/accounting integration remains open.

[Credential-routing regression and fix](eval/evidence/provider-credential-routing-20261114/README.md) prevents Anthropic-only credentials from becoming OpenAI access; selected synthetic/actual-parent checks pass, with no new broad safety ranking.

[First real Codex common-tool coding calibration](eval/evidence/codex-first-real-task-20261114/README.md): accepted32/32 independent cases and5source-bound local tests;8requests/63540tokens, conservative API equivalentUSD0.104844, unknown0. This exposed-family single profile is not a cross-harness rank or live opaque-history qualification.

[Codex timeout metadata compatibility](eval/evidence/mcp-timeout-description-20261114/README.md): the parent bound now also appears in the argument description. Actual Codex0.167.1 conversion retains that text while dropping numeric limits; synthetic qualification only, no paid task rerun or efficiency score change.

[Current Linux four-client coding paths](eval/evidence/current-coding-matrix-v2-20261114/README.md): current Full and its Codex MCP server pass native edit/build/completion and independent grading alongside Pi/OpenCode with synthetic responses. Initial output-bound failure is retained. Route output settings still differ, so no matched performance or rating is claimed.

[Common provider-policy qualification](eval/evidence/provider-policy-alignment-20261114/README.md) now aligns all four configured clients on low effort/auto summary/low verbosity and full input/output reservations. Parent ChatGPT transport strips local output-limit fields on every route; those fields are not provider caps. Synthetic controls pass; native prompts/context policies still differ and no performance ranking follows.

[Closed four-client real coding pilot](eval/evidence/four-client-coding-pilot-20261114/README.md): all four configured clients accepted2/2exposed tasks (65independent cases each),48real requests/285,113tokens/unknown0/USD0.470460conservative equivalent. Tokens:Pi21,723;OpenCode76,013;hrns88,221;Codex99,156. hrns has no token-efficiency lead in this pilot; front-loaded tool schemas are a concrete target. Selected real Codex encrypted-core continuation now qualifies; full raw metadata/compaction/restart do not. No general rank or radar change.

[Concise-description candidate](eval/evidence/concise-tool-descriptions-v2-20261114/README.md) retains every existing parameter schema and implementation, with static concise declarations and on-demand detailed guidance. Selected Full fixture model catalogs shrink27.34%in JSON bytes, including one new help tool. Sequential tiers/build pass; no paid quality/token benefit, default promotion or radar change is claimed.

[Closed concise-guidance A/B](eval/evidence/concise-descriptions-ab-registration-20261114/run-1/README.md): candidate accepted 2/2 tasks versus baseline 1/2; the one equally accepted pair uses 15.78% fewer tokens, with no observed speed improvement. 31 real requests / 229,090 tokens / USD 0.378014 conservative equivalent, unknown 0. Failed baseline retained; no overall equal-quality efficiency claim or default promotion. Real help execution and new encrypted-history replay remain unexercised in this campaign.

[Concise guidance in ordinary Full TUI](eval/evidence/concise-guidance-tui-v3-20261114/README.md) now passes local-fixture help/edit/read and plain-session reopening, with readable help receipts and restored terminal/process state. Sequential tiers/build pass. Live provider/authentication, model-chosen help and signed-history migration remain separate gates; no default promotion or radar change.

[Automatic native parent policy](eval/evidence/automatic-native-parent-policy-20261114/README.md) now carries explicit Anthropic thinking/input reservations through ordinary Full startup and trusted worker reload. Empty-auth actual TUI controls verify both modes, no fallback/attempts and changed-policy continuation refusal. Defaults are unchanged; no live help/signature or ranking claim. The second probe’s false raw success flag is explicitly overridden as inconclusive.


### Current native-parent interoperability evidence

This selected Sonnet 4.6/high/thinking-disabled track uses a 200,000-token parent input
allowance and 4,096-token output cap. Each success below is a scripted four-request
read/write/exec/completion workflow with supplied reference code passing 32/32 cases.
It establishes routing and accounting contracts, not model problem-solving quality.

| Actual client | Parent route | Current local evidence | Live evidence in this track |
| --- | --- | --- | --- |
| hrns Full | Strict Responses/native Messages provider | [Headless execution and observed retention](eval/evidence/hrns-native-effective-context-20261115/README.md); [explicit retry-zero control](eval/evidence/no-retry-native-pipelines-20261115/README.md) | Comparative task quality unmeasured |
| Pi 1.3.0 | `pi-anthropic-text-v1`; native file tools and command adapter | [Mixed text/tool continuation](eval/evidence/pi-portable-mixed-pipeline-v2-20261115/README.md); [retry-zero workflow](eval/evidence/no-retry-native-pipelines-20261115/README.md) | Comparative task quality unmeasured |
| OpenCode 2.2.6 | `opencode-anthropic-text-v1`; selected four tools | [Mixed continuation/final message-only request](eval/evidence/opencode-portable-mixed-pipeline-v2-20261115/README.md); [retry-zero workflow](eval/evidence/no-retry-native-pipelines-20261115/README.md) | Comparative task quality unmeasured |
| Codex 0.167.1 | `codex-anthropic-text-mcp-v1`; common MCP tools | [Native-parent workflow](eval/evidence/codex-portable-full-pipeline-v3-20261115/README.md); [retry-zero workflow](eval/evidence/no-retry-native-pipelines-20261115/README.md) | [Closed ledger attempt](eval/evidence/codex-ledger-native-registration-20261115/conclusion.md): one request/7,748 known tokens, output refusal before delivery, task incomplete |
| Claude Code | Native `claude-messages-v1`; common MCP tools | [Original Messages body/response hashes, accounting and cleanup](eval/evidence/claude-native-parent-matched-headers-20261115/README.md); two header refusals retained | Comparative task quality unmeasured |

These are opt-in [model contracts](site/guide/models.md), with different native tool surfaces
and prompts. Selected Pi/OpenCode 503 controls each send one request; retry-zero settings
are not proof of general fault equivalence. hrns retains 49,152 history bytes under the
exercised 1 GiB limit. OpenCode's selected runtime registry declares context 200,000/output
4,096. Neither observation proves a matching retention/compaction boundary, and bytes
are not tokens. Ordinary Full TUI behavior and useful multiweek execution require their
own evidence.

The Codex ledger trial is closed without retry. Its frozen uniform-rate equivalent is
USD0.11622, not invoice cost; successful completion/SDK reconciliation is absent despite
known parent settlement. The refused response and exact rejection reason were not retained.
[Fixed structural diagnostics and atomic refusal](eval/evidence/portable-output-diagnostics-20261115/README.md)
now improve future records. A separately [reproduced request-model binding defect](eval/evidence/portable-request-model-binding-20261115/README.md)
is repaired: bindings are validated against the parent request identity while reported model
metadata stays distinct. [Actual Codex/Pi/OpenCode controls](eval/evidence/reported-model-client-matrix-20261115/README.md)
now complete four-step synthetic workflows with differing response model metadata. This does not identify the historical failure or prove two reported
names represent the same model. Live five-client quality and efficiency rankings remain open.

[Actual Full native concise-help qualification](eval/evidence/concise-native-help-registration-20261115/conclusion.md)
now exercises explicit detailed-help retrieval, read/write/read, signed-history continuation and
formal completion with the optional concise policy: four known requests/36,880tokens, frozen
uniform-rate equivalentUSD0.5532, cleanup verified. Help/read shared the first model batch;
autonomous retrieval and causal use are not established. The separate A/B result is unchanged,
and this functional control does not justify default promotion or an efficiency ranking.

[A prospective build-graph family](eval/evidence/build-graph-grader-v2-qualification-20261115/README.md)
adds independent synchronous dependency-round grading without changing the frozen intervals/ledger
cases. Its118-case oracle accepts the reference and rejects seven runnable semantic mutants, the
empty seed and a correct-code/changed-manifest submission. This qualifies a future grader, not any
harness's task quality; no live runner, registration or historical score is changed.

[The new graph route exposed a native-history archival defect](eval/evidence/native-tool-archive-binding-20261115/README.md):
after successful edits/tests and118/118 reference cases, automatic truncation rewrote an
earlier1,310-byte read result and prevented completion. Native-bound histories now keep
original tool results until an explicit parent memory transition; ordinary archival and context
limits remain. The failed controls are retained; [fresh Linux-artifact replay](eval/evidence/native-build-graph-matrix-20261115/README.md)
now completes with the original history prefix intact.

[All five actual clients now exercise the graph family](eval/evidence/native-build-graph-matrix-20261115/README.md)
through the native test parent, with118/118 supplied-reference cases and complete scoped cleanup.
The new-family integration exposed and verifies the native archival fix; it remains synthetic
workflow evidence, with no real-model graph quality/efficiency score or ranking change.

[The authenticated Responses HTTP gateway](eval/evidence/native-http-budget-control-20261115/README.md)
now exposes the same read-only budget-status
control as the Unix parent: exact `{"hrns_control":"budget_status"}` queries return the live
ledger without model admission or reservation changes. The synthetic fixture shares this
production response helper, closing a fixture-only capability gap before native Full live
comparison through the Linux relay. Native Messages routes remain separate.

[Native graph policy ABBA closes without a comparison](eval/evidence/native-graph-policy-ab-registration-20261115/conclusion.md):
the first baseline reaches its frozen45-second provider deadline on request2. The parent retains
9,008known tokens plus69,632unresolved reserved tokens and halts; three cells remain unexercised.
Known uniform-rate equivalentUSD0.13512 and unresolved exposureUSD1.04448 are not invoice cost.
No token-efficiency ratio, default promotion or retry follows. Session/cleanup evidence is retained.

[Native parent admission stops](eval/evidence/native-admission-stop-reasons-20261115/README.md) now distinguish exhausted quota, a halted registered grant
and an otherwise refused request in CLI JSON/events and human output. A parent halt with
positive remaining quota stops before inference, including explicit resume. Remaining quota
does not clear retained exposure, and old closed results are not rewritten.

[Prospective frame-repair task](eval/frame_task_v1/README.md) adds three-file incremental
stream debugging. Its independent grader accepts the reference on105 cases and rejects
eight runnable semantic faults, the initial implementation and protected-input changes;
all14 isolated containers are confirmed absent. This is task/grader qualification only,
with zero model calls and no change to comparative quality or efficiency ratings.

[Five-client frame workflow qualification](eval/evidence/frame-five-client-qualification-20261115/README.md)
passes native read/three-file write/test/completion through synthetic native-parent
routes on hrns, Pi, OpenCode, Codex and Claude Code:105 independent cases and5 tests
bound to final source per client, all40 owned objects absent. Current Full Linux
build is pinned to9611b993. Two failed fixture/profile observations remain retained;
external model requests0 and comparative quality/efficiency ratings remain unchanged.

[Native parent startup and shutdown](eval/evidence/frame-parent-lifecycle-20261115/README.md)
now persist the original zero-use grant before exposing readiness and install stop handlers
before publishing gateway access. Actual credential-free CLI controls verify all five
comparison profiles, clean idle shutdown, auth refusal without admission, and retained
post-loss test records. No new real-model result or comparative rating is claimed.

[Combined five-client frame controller qualification](eval/evidence/frame-combined-qualification-20261115/README.md)
now passes supplied-reference success and second-request transport loss on Pi,
Codex, hrns, Claude Code and OpenCode under the prospective grant. Each success
passes105 cases and5 final-source-bound tests; each fault retains unresolved
reservation and halts without resubmission. All90 recorded objects across12 controls
are absent; external model requests0. Synthetic efficiency ratios are suppressed.
Manifest refresh and separate pushed finite registration remain before real comparison;
no harness rating, token-efficiency gain or persistence result follows.

[First registered five-client frame campaign closes inconclusive](eval/evidence/frame-native-comparison-run-20261115/conclusion.md):
Pi request1 is refused for unexpected native fields. Parent ledger2,141 tokens,
unresolved0; missing completion receipt prevents client reconciliation. Other four
clients remain unexercised. All7 owned objects absent; no retry, efficiency ratio
or score change. The rejected field itself was not retained, so its cause remains
unproved; response diagnostics and settled-usage retention need improvement.

[Native response refusal observations](eval/evidence/portable-refusal-observations-20261115/README.md)
now preserve recognized usage counters before completed-response delivery checks and
add fixed-only portable rejection shapes. Rejected output remains rejected; no dynamic
provider keys/values enter diagnostics. Sequential tiers159/342/967, Full build and48
frame regressions pass. No model calls, rerun or retrospective cause/score claim.

[Documented portable metadata compatibility](eval/evidence/portable-metadata-compatibility-20261115/README.md)
now accepts empty/null citations and exact direct callers in the Pi/Codex/OpenCode
text-only profiles. Nonempty citations, server/extended callers and unknown state
remain refused atomically. Three actual native clients pass synthetic105-case/5-test
controls; all24 objects absent. Sequential tiers159/342/971, final Full build and48
Python checks pass. No model calls, historical retry or retrospective cause/rating claim.

[Full TUI retained-source search](eval/evidence/tui-memory-source-search-20261115/README.md)
adds `/memory search SOURCE_ID OFFSET QUERY` using the existing verified, bounded
source reader. Ordinary TUI compaction/restart controls recover an omitted detail
without model calls or changes to saved conversation/events/source. Unicode, literal
spaces, no-match and corruption/session boundaries are checked; sequential tiers
159/342/972 and normal Full build pass. This improves manual memory access, not
autonomous recall quality, token-efficiency ranking or useful multiday persistence.

[Post-metadata frame revision qualification closes without an accepted pair](eval/evidence/frame-metadata-revision-run-20261115/conclusion.md):
Pi passes104/105 cases but fails whole-cell acceptance, including final-format and
recognized-test-receipt gates; Codex exhausts
8 calls after absolute-path read refusals and exec-inspection fallback, with no SDK
aggregate usage. Remaining3 clients are unexercised. Parent totals15 attempts/104,281
known tokens, unresolved0 (uniform accounting equivalentUSD1.564215, not invoice);
all20 owned objects absent. No efficiency ratio or score change. Pi did run a
15-pass foreground shell check; the frozen parser did not bind that form to final
source. Confined native path aliases and verification-parser coverage need repair.

[Confined MCP aliases and foreground-check recognition](eval/evidence/mcp-absolute-paths-20261115/README.md)
address observed integration friction: local read/write/edit accept canonical-root
absolute paths while keeping outside/traversal/private/link/read-only denials.
Host native MCP10 checks and a fresh Linux build/protocol probe pass. Future source
receipts recognize only the exact foreground Cargo shell wrapper with optional root
cd/merged stderr; actual isolated5-test binding passes and later edits invalidate it.
Sequential tiers159/342/973, Full build and30 receipt/controller regressions pass.
No model rerun, historical rescoring or comparative efficiency claim.

[A prospective transactional journal family](eval/journal_task_v1/README.md) adds
exact-sequence replay, abort/reuse, integer overflow and deterministic query semantics.
Its independent oracle/reference qualification accepts130/130, rejects10 runnable
mutants and detects protected-input changes; reference Cargo passes5 tests. Fixed
96+34 grading batches preserve executor limits and reject compensating output counts.
Five Python tests pass; all74 development containers are absent, including retained
failed attempts. No model call, harness rating or persistence/efficiency claim;
five-client native wiring and a separate finite registration remain.

[Five-client journal controller qualification](eval/evidence/journal-controller-qualification-20261115/README.md)
now passes supplied-reference repair/130-case grading/5 final-source tests/native
completion and usage on all5 configured clients, including absolute MCP paths on
Codex/Claude Code. A selected EOF preserves unknown reservation and stops remaining
cells. Protected task-wide Cargo profiles keep normal tests within32MiB; the original
linking failure remains. The shared controller binds task/prompt/seed identities and
retains strict missing-SDK-usage stops.48+29 regression checks pass; a fresh exact
Docker absence audit confirms91 objects. Vendor calls0; no model ability/rating or
efficiency ratio. Complete pushed journal registration/model comparison remains.

[Registered journal pilot closes at the first client's budget boundary](eval/evidence/journal-native-comparison-run-20261115/conclusion.md):
Pi's code passes130/130 independent cases and29 final-source-bound tests, but8 provider
calls exhaust the allowance before native final reporting. Parent and SDK token sums
agree at55,149 (unknown reservation0; uniform equivalentUSD0.827235, not invoice).
A ninth zero-usage local-refusal SDK event makes the frozen call-count/relay gates
inconclusive; other4 clients are unexercised. All11 owned objects absent. No rerun
or ratio. Future accounting must distinguish local denials from admitted provider
calls without discarding arbitrary failed/zero-use events or rescoring this run.

[Native quota-boundary qualification](eval/evidence/native-quota-boundary-20261115/README.md)
now separates local quota refusals from provider admissions with bounded private
parent receipts. All five actual clients passed a synthetic two-admission control:
Pi, Codex, Claude Code and OpenCode each made one additional refused HTTP request;
hrns stopped at its budget preflight. No external model calls or rating changes.
The closed journal pilot remains inconclusive; the consumer integration follows below.

[The evaluation consumer now verifies those quota refusals](eval/evidence/native-quota-accounting-20261115/README.md)
against ordered relay input hashes, policy and a known parent ledger. A fresh
five-client synthetic control passed; four clients reconcile22 tokens, while
Codex's missing SDK aggregate remains unknown. Task acceptance and equal-success
cost comparisons are unchanged. This closes a measurement gap, not a ranking gap.

[The bounded journal replication is closed](eval/evidence/journal-quota-accounting-run-20261115/conclusion.md):
Pi and Codex each passed130/130 independent cases with final-source tests (21/29),
but neither completed the native final report within eight admitted calls. Pi is
rejected; Codex is inconclusive because its error-path SDK aggregate is missing.
The frozen stop rule left hrns, Claude Code and OpenCode unexercised. Total16 calls /
151,058 known parent tokens, unresolved0; uniformUSD15/M equivalentUSD2.265870,
not invoice cost. Both local402 refusals are now exactly bound and excluded from
provider counts. All23 owned Docker objects were absent after cleanup. No accepted
pair, efficiency ratio or rating change; remaining-client coverage is still open.

[Independent cells now cover the remaining three clients](eval/evidence/journal-independent-summary-20261115/README.md):
all passed130/130 source cases, with distinct workflow failures. hrns stopped after
3 calls at its signed-history compaction boundary before tests. Claude Code passed
25 source-bound tests and completed natively, but added prose before the required
exact final marker. OpenCode's8th upstream attempt returnedHTTP400 without usage;
47,148 tokens are known and69,632 remain an unresolved reservation, not measured
consumption. Three-cell total18 admissions/136,668 known tokens plus that reservation;
all25 owned objects absent. Together with the preceding Pi/Codex run, all five
configured clients now have actual task observations, but none meets every frozen
acceptance gate. No token-efficiency ratio or rating change. The observed native-history stop is addressed prospectively below.


[Parent-selected native memory transitions](eval/evidence/native-parent-memory-transition-20261115/README.md)
now replace the raw signed-history compaction crash with a retained partial context
stop. Standard/Full parents may explicitly enable `automatic_native_compaction`
alongside `recoverable_compaction` to save exact originals and start a new summary
chain within existing budgets; signed continuity is explicitly ended. Source,
summary and checkpoint failures retain the original conversation. Sequential
Minimum160/Standard343/Full978 checks and3 actual offline CLI controls passed,
including storage failure, restart/source recovery and blocked native-goal lifecycle.
No external model calls, old-result rescoring or rating changes. Real-model memory
quality and the updated Linux candidate remain to be qualified.

[The updated native memory implementation is now qualified on Linux](eval/evidence/native-memory-linux-20261115/README.md):
Full/aarch64 source3e6f0098, four native unit controls and three actual offline CLI
cases passed. Parent-selected transitions, source-quota/empty-summary stops, blocked
goal lifecycle and exact source recovery after process restart all worked. The
immutable ELF is32,865,592 bytes (dev build without debug info), not a release-size
or relative-lightweightness score. Both owned containers were confirmed absent;
no external model calls or rating changes. [The next real-model memory pilot has
an explicit prospective design](docs/native-memory-quality-pilot-plan-20261115.md),
including shared lifetime budget and persistent session storage; it is not launched.


[The fresh native memory task and independent grader](eval/native_memory_task_v1/README.md)
are prepared:26,064 bytes of versioned decisions/withdrawals/restores and an exact
Japanese quote; the short immutable prompt contains no answers. The grader checks
artifact correctness, complete initial read, retained original prefix, automatic
transition and hash/byte-bound original recall separately.31 synthetic component
controls and4 Python tests passed. Two-process native capture/shared-budget
qualification and the actual model pilot remain open; no performance score follows.

[The complete two-process native memory control now passes](eval/evidence/native-memory-workflow-qualification-v5-20261115/README.md).
Two actual Linux Full processes share one native parent grant:2 calls before resume,
6 total afterward including summary. The transient reference is removed, original
source/quote recovery and artifact/native completion pass, and all6 CLI usage records
match the parent/relay at66 **simulated** tokens. The workflow exposed and fixed
missing per-summary usage telemetry; empty summary attempts are recorded too.
All5 owned objects were absent. This is supplied-reference qualification with
process-lifetime session retention, not real model quality or container/multiweek
persistence. Prior failed controls remain; no performance score or ratio changes.

[The first real native memory pilot is closed and rejected](eval/evidence/native-memory-real-run-20261115/conclusion.md).
The agent read the full reference and produced correct values in active context,
but ignored the read/acknowledge-only first stage, tried two invalid history IDs,
and claimed completion before any native transition. All8 calls were consumed in
phase1; after-transition memory quality remains unexercised. Parent/SDK/relay agree
at72,236 known tokens, unresolved0 (uniformUSD15/M equivalentUSD1.083540, not invoice).
All5 owned objects absent. No ratio or rating change. Next work is a prospective
machine-enforced preparation boundary and robust original-source capture for
multiple compactions, then a fresh case rather than replaying this closed task.


[The fresh staged memory case is qualified without vendor calls](eval/native_memory_task_v2/README.md).
Preparation now exposes only read with a local two-call quantum; continuation
receives the needed tools while the parent remains eight calls total. A native
scripted double-compaction control recovers the first original source even after
the latest pointer changes (7 calls / 77 modeled tokens). An unlisted preparation
write is rejected without an answer file or phase two. The oversized scripted
reply failure is retained separately. These are pipeline controls, not model
quality, token-efficiency, ranking or multiweek persistence evidence; the closed
real v1 rejection remains unchanged.

[The fresh staged real pilot is now closed as inconclusive](eval/evidence/native-memory-v2-real-run-20261115/conclusion.md).
Preparation completed with a real model and the original input was removed; the
first continuation summary returned incomplete. Three admissions comprise two
known settlements (13,385 tokens) plus one unresolved69,632-token reservation.
No transition/recall/artifact was observed, no retry occurred, and all owned
objects were removed. Memory quality remains unexercised. The next bounded
repair is richer incomplete-outcome diagnostics without relaxing admission or
rewriting this result; no ranking, persistence or efficiency upgrade follows.

[Registered incomplete-outcome diagnostics now retain bounded cause/usage facts](eval/evidence/registered-incomplete-diagnostics-20261115/README.md).
The parent records the output-limit flag and reported total without refunding an
unverified reservation or delivering partial output. Reported usage above the
reservation enlarges retained exposure; restart still blocks further admission.
Native-shaped parser/ledger controls, sequential160/343/980tier tests, Full build
and12accounting/lifecycle checks pass with no external calls. The closed v2
unknown remains unknown. [All nine axes and next evidence gates are summarized
here](docs/reports/weekly/coverage-20261115.md); no radar/ranking change.

[Fixed-release source bounds now cover all four open implementations](docs/reports/weekly/source-footprint-20261115.md):
hrns46,507–54,853, Pi107,828–108,359, OpenCode289,707 and
Codex975,782–976,417token-bearing nonblank lines at the declared source boundaries.
Unknown languages contribute explicit intervals; Claude Code authored source is
unavailable. hrns's upper bound remains below each other lower bound even with
optional recipes/examples (at most57,331). The exploratory same-cloc method failed
multiline-literal controls and is excluded from these bounds. This is a descriptive
source-footprint advantage, not feature parity, whole-dependency/runtime lightness
or a radar upgrade. Sixteen source/closure/bounds tests pass with zero model calls
and no product edit.

[Summary requests now expose their actual body allocation](eval/evidence/summary-body-budget-20261115/README.md).
Source/history references and retained excerpts are reserved first; the first
summary request receives the remaining UTF-8 byte target, also recorded in the
compaction event. Existing truncation, inference budgets and strict native failure
behavior remain. Sequential160/343/980tests, Full build and3actual CLI transition/
restart controls pass with no external inference. This is a guidance/observability
change, not measured model quality or token savings; the closed memory failures
and the source-footprint snapshot retain their original revisions/results.

[The current Linux artifact now qualifies summary-budget and parent-diagnostic controls](eval/evidence/native-summary-budget-linux-v2-20261115/README.md):
4native compaction and7registered-policy tests pass; two-process and double-
compaction workflows recover the original source with matching accounting. A
stronger negative control requires the actual paired unoffered-write refusal,
known usage and five-object absence. All inference is scripted. The initial
thin-archive compile failure is retained. Same-commit build inputs shrink from
916MBto5.13MBwith discovered include assets; this is not runtime/model efficiency.
No closed real result, old artifact, radar score or persistence claim is changed.


[Optional scoped Full fan connection](eval/evidence/native-scoped-fan-20261115/README.md)
now connects native parent/fan/Full children through a private scope-bound endpoint.
With supplied responses, four children complete read/exec/formal-finish operations
under a two-child admission policy; exact closure permits formal parent completion.
A mismatched ledger keeps the parent unknown with no later request. Defaults retain
legacy incomplete accounting. Native scope producer qualification is separate;
combined native producer/Full transport, real model quality, full cleanup and
multiweek/1000-agent performance remain unqualified.


[Native fan authority enforcement](eval/evidence/native-fan-authority-20261115/README.md)
now applies writable-parent, execution and original child ceilings even through
direct Lua host calls. An inflated Lua limit cannot expand a native one-child
ceiling; read-only, no-exec and original zero-child controls refuse dispatch.
These supplied-response checks qualify authority paths, not model performance.


[Combined native scope producer and Full fan qualification](eval/evidence/native-scoped-fan-broker-final-20261115/README.md)
now verifies empty-scope closure and retained local-authentication-failure exposure
for both direct fan requests and actual Full children. The integration exposed a
missing settings transfer: brokered fans now inherit the parent's Responses effort,
optional summary/verbosity and output ceiling. The native policy remains unchanged;
unsupported settings fail. Known provider usage closure and real model quality
through this combined path remain unqualified; no external model call was made.


[Full fan interruption and owner-loss controls](eval/evidence/native-scoped-fan-interrupt-final-20261115/README.md)
now fence the original native scope during SIGINT without reopening inference.
SIGKILL also exposed a missing parent-watchdog connection: Full now passes its PID
to fan, and the observed Full/fan/node processes stop within the eight-second test
window. Native broker restart preserves the exact original scope and zero use;
SIGKILL retains an open scope/reference rather than claiming closure or success.
These local controls use no model and do not establish general OS-tree cleanup,
in-flight provider recovery, resumed Full goals or useful multiweek persistence.


[Same-session Full fan continuation](eval/evidence/native-scoped-fan-resume-guidance-20261115/README.md)
now has native SIGINT/SIGKILL → broker restart → `--continue` controls. Missing fan
results carry an uncertain receipt with the native records location and no settlement
claim. Supplied responses inspect the original effect and finish partial; the counter
stays1, with no replacement fan/scope. Native unknown96-token reservations also survive
both Full and broker restart and stop before new model activity. These checks qualify
foreground recovery mechanics; autonomous useful work over days/weeks remains open.


[Optional parameter-documentation compaction](eval/evidence/compact-parameter-docs-final-20261115/README.md)
retains tool names/structural constraints and moves annotation guidance to existing
help. Four supplied-response HTTP bodies shrink2.66% in selected Full and1.54% in
Standard versus the existing concise profile; this is bytes, not real token savings.
Forcing it in read-only instead increases input0.92%, so small annotation reductions
are skipped by default. No default promotion or comparative quality claim.


[Restricted-context parameter guidance](eval/evidence/parameter-docs-restricted-final-20261115/README.md)
now preserves research child parameter annotations via the shared read-only allowlist.
A predeclared flow that withholds help causes the optional compaction to be skipped
before inference, including when help disappears only in a later state. Allowed
tools remain unchanged; eight local test methods pass. This closes a presentation
gap, not a real token/quality evaluation or a default promotion.


[Frozen child delegation and native process ceilings](eval/evidence/native-fan-delegation-final-20261116/README.md)
now prevent implicit fan grandchildren, worker-edited delegation grants and direct
child-API read-only/no-exec/count bypasses. Allowed FD/file-configured parents retain
their loaded inference route; an unavailable child execution scope never becomes
local fallback or a shared whole-parent executor. Default leaves can finish foreground
work and explicit per-level grants remain available. Thirty local CLI controls pass;
this is not a whole-tree resource cap or100/1000-agent quality/speedup result.

The final delegation batch also refuses sharing a parent execution socket as an unscoped child executor; inference sockets and loaded model routes remain selected. Restricted fan invocations advertise the false-only agent option.

[Child batch preflight and owned cleanup](eval/evidence/native-children-cleanup-after-20261116/README.md)
now reject invalid later tasks before launching earlier ones, reap direct children on early errors,
and bound stdout draining without waiting for another writer after child exit. Eight local CLI
controls pass; ordinary foreground-command cancellation is covered by the follow-up below.

[Cooperative child cancellation](eval/evidence/native-children-interrupt-after-20261116/README.md)
fixes a reproduced foreground-command orphan: signal all child frontends first, then force/reap
remaining direct children after a shared two-second grace. The actual CLI command control and
eight authority/preflight regressions pass. Detached descendants and an unresponsive frontend's
external commands remain outside this cooperative cleanup guarantee.

[Fan child timeout cleanup](eval/evidence/native-fan-command-timeout-after-20261116/README.md)
now gives native Full children a bounded SIGINT cleanup period before forced termination,
fixing a separately reproduced foreground-command orphan. Timeout receipts stay timed out.
Six actual CLI controls pass; this does not qualify detached descendants or large-scale task performance.

[Native fan command-group cleanup](eval/evidence/native-fan-command-group-after-20261116/README.md)
now removes ordinary background members on proc.run timeout and normal leader exit, preserving
receipts and output-tail bounds. Eight actual CLI controls pass. Detached descendants, parent
SIGKILL and Linux qualification remain outside these macOS observations.

[Fan configuration without sender threads](eval/evidence/native-fan-anonymous-config-20261116/README.md)
now passes fully prepared configuration through an unlinked read-only FD, removing the
per-child sender thread and pipe-EOF dependency. Twenty-four distinct local CLI controls
pass; frozen grants, selected routes and unknown-usage stops remain. The earlier1000-job
failure is unchanged, and scale improvement has not been measured.

[Whole-fan deadline propagation](eval/evidence/native-fan-deadline-final-20261116/README.md)
now stops active parent-owned commands/Full children and refuses queued model admissions
after stop or lost job ownership. Reproduced post-deadline writes are absent in the new
controls; sent/unknown inference remains accounted separately. Thirty-four local CLI
methods pass. This is cooperative cleanup, not a hard OS/transport fence or a regrade
of the failed1000-job study.

[Shared immutable fan startup configuration](eval/evidence/native-shared-config-20261116/README.md)
now prepares one read-only input per fan and reads it without moving a shared cursor.
An owned-process FD observation sees one parent input while eight actual Full children
complete their read/exec/plan operations. A bounded startup-I/O repair also preserves
the original route after a worker edits its config file. Twenty-one local CLI methods
pass; new1000-job throughput/RSS and real task-quality comparisons remain unmeasured.

[Physical Pi bounded-history control](eval/evidence/pi-history-proc-20261116/README.md)
closed with one accepted cell out of four: Standard under a64MiB address-space limit
retained six nested sources and recovered the exact original after restart. Full's
two cells retrieved the original but stopped before completion at the estimated-token
threshold; Standard128MiB completed with invalid final memory observation. All eight
processes had verified kernel limits and remote cleanup passed. Supplied responses,
zero external model calls: no autonomous-memory, comparative elasticity or rank claim.

[Full local-token stop integrity](eval/evidence/local-token-stop-20261116/README.md)
repairs the Pi study's reporting gap: a local token-threshold partial now exits nonzero
with a structured reason on prompt/resume CLI paths. The failing regression, durable
partial state and1642 passing sequential checks are retained; no old result is regraded
and no accepted-quality or token-efficiency gain is claimed.

[Worker input attribution](eval/evidence/worker-input-bytes-20261116/README.md)
now retains request/conversation/envelope byte counts in successful completion telemetry
and metrics without another serialization pass or raw-content capture. All1648 sequential
checks and an actual fixture-only CLI observation pass. These are worker JSON bytes before
provider conversion, not tokens or final wire cost; accepted-quality efficiency remains open.

[Concise guidance with restarted history](eval/evidence/concise-history-integration-20261116/README.md)
passes both Standard and Full supplied-response workflows: detailed help, generation-bound
six-node search, exact original verification and formal completion after input removal.
The new byte receipts distinguish growing conversation from a constant request envelope.
Autonomous discovery and quality-preserving token savings still require real-model evidence.
<!-- END ORIGINAL APPENDED UPDATES -->
