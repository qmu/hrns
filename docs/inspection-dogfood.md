# Independent checks for a new Standard inspection capability

This prepares the feature-creation stage of Minimum-to-Standard dogfooding.
The fixed validator accepts a Lua module registering the existing
[`inspect_project` interface](project-inspection.md) through the public API.
It runs candidates as managed modules in separate Minimum workers. The editing
worker must not receive writable access to the validator, its worker or its image.

`examples/inspection-validator.js` implements seven public checks: ordinary
project orientation, missing README, denied outside symlink, a long escaped
Unicode preview, omitted file paths, a 1024-byte output allocation, and current
content after an edit. It uses the standard exact-source receipt protocol at
`/hrns-validator/inspection-check`. Validation does not activate or promote code.

The trusted startup observer captures the actual `hrns.execute` return before
candidate tool-end hooks, and prints it through a channel unavailable to the
managed module. It does not read a candidate-authored result file. Lifecycle
metadata is captured after the agent returns. The observer rejects unbounded
content reads and eager orientation calls, while allowing the baseline's ordinary
AGENTS.md lookup. Preview requests use the confined `read_page` primitive with
at most 4096 requested bytes; its UTF-8 lookaround is separate. These are finite
functional controls, not a general certification of hostile Lua, all I/O paths,
physical disk reads or model quality.

Each probe has a 4 MiB Lua allocation and one-million-instruction allowance,
no subagents, synthetic responses, and an external two-second process timeout.
The validator has an aggregate eight-second deadline. The outer offline controls
use a networkless container with a read-only root, no capabilities, 128 MiB/no
swap, one CPU, 16 PIDs and a 16 MiB noexec tmpfs. Node is an optional external
validation dependency; Minimum and Standard binaries are unchanged.

Qualification runs the real Standard implementation as the positive module and
nine negative controls: wrong offset, false EOF, hidden omissions, excessive
paths, absent tool, initialization I/O, eager hook reads, unbounded preview and
forged tool-end event results. All 70 recorded worker launches give the expected
accept/reject decision. The packaged immutable image separately passes all seven
checks without host mounts replacing its validator files. See
[the evidence](../eval/evidence/inspection-feature-validator-development-1.json).
An initial checker error expected symlinks in confined file listings; that failed
qualification is retained and the expected paths corrected.

Build the optional image with:

```sh
PYTHONPATH=eval:eval/legacy_control eval/legacy_control/.venv/bin/python eval/prepare_workflow_dogfood.py \
  --validator-kind inspection --worker /absolute/path/to/minimum/hrns \
  --helper-image sha256:PINNED_HELPER_ID --directory /new/build/directory
```

The offline checkpoint below supplies transport, input-edge, rejection and
final-state controls. Live acceptance still requires a preregistered bounded
real-model run. That run must create the feature from Minimum, activate
the accepted exact source without restarting, observe its revision and actually
use the capability. No such live feature-creation result is established here.

## End-to-end offline checkpoint

The [transport control](../eval/evidence/inspection-feature-transport-development-1.json)
now joins editing, rejection, exact-source validation, activation and actual new
tool use in one Minimum worker under eight synthetic requests. After approval it
deliberately overwrites the candidate path with rejected bytes; the active tool
still uses the accepted source retained in Rust. The file is not a promoted release.

An operator-owned wrapper records actual tool output and a final state snapshot
after the agent returns, including all managed completion hooks. Original selected
memory, pending parent work and the zero remaining request allowance are checked.
The candidate cannot replace that wrapper through the managed API. This is an
evaluation adapter, not a new worker dependency.

Separate withheld-input controls cover empty text, invalid UTF-8 at the beginning,
and an invalid suffix beyond the valid preview. Correct code passes; wrong offsets
and false EOF are rejected while their worker protocols and cleanup still qualify.
Binary fixtures are authored by the evaluator before worker startup using the
fixed Node helper; the existing text-only seed interface is unchanged. These are
input edge cases of the same interface, not unseen task families.

The evaluator permits exactly the fixed workflow and inspection validator paths;
traversal, other programs and missing execution authority fail before worker
creation. The previous workflow transport also passes. Real-model feature creation
is still pending; register attempts and budgets first and reuse bounded known
policy refusals rather than interrupting transport for an unavailable command.

The [first real-model attempt](../eval/evidence/inspection-feature-live-interpretation-1.json)
has now been recorded as a failure: six of seven public checks passed, but the
1024-byte output case failed. The model returned truthful partial without
activation, despite remaining repair/validation allowance. Memory, pending work,
accounting and cleanup qualified. The subsequent dedicated adapter omits generic
exec from the model menu and encourages actionable revisions; two runner controls
pass, but successful live feature creation is still pending. The original failed
run is neither retried nor regraded into success.

The [second trial](../eval/evidence/inspection-feature-live-interpretation-2.json)
also fails: the generated module uses `hrns.host` instead of the separate `host`
global and stops after one rejected validation. The new
[diagnostic validator](../eval/evidence/inspection-validator-diagnostics-development-1.json)
keeps the original seven acceptance checks and adds fixed false diagnostic labels
on failing runs, within the existing strict receipt schema. These are bounded
hints, not raw error messages or a new acceptance shortcut. Eleven controls launch
77 workers, the actual rejected source reproduces the namespace diagnostic, and
two full runner controls pass. The diagnostic change has no real-model success
observation yet; worker binaries and dependencies remain unchanged.

The [third trial](../eval/evidence/inspection-feature-live-interpretation-3.json)
receives the diagnostic and names the correction in its handoff, but still returns
partial without correcting or activating the source. The subsequent operator
profile therefore asks once for reconsideration when a known rejection leaves
another validation and at least six model requests. It preserves all budgets,
accepts a second partial and immediately accepts cancellation; it never invents
success. Five [real-container orchestration controls](../eval/evidence/inspection-reconsideration-development-1.json)
pass. This policy is not a default worker change, and real-model improvement is
not yet established. All three failed live observations remain preserved.

Trial four also fails, now after two validations, at the small output case; the
reconsideration hook does not fire. An audit finds an extra one-page-call rule in
the checker that was not in the published feature contract. Prospective resource
profile `admitted_preview_bytes_v2` replaces that method restriction with a
4102-byte cumulative admitted-data bound per inspection. Successful page byte
receipts are summed; failed reads charge their requested limit plus six. Multiple
bounded calls are legitimate. This is not physical-I/O or whole-task accounting.

The [v2 qualification](../eval/evidence/inspection-byte-profile-development-1.json)
includes a valid two-call implementation, excessive reads, 91 real worker
launches and five runner controls. Trusted raw result/path-array size observations
produce fixed diagnostic labels before core truncation. All four historical
final candidates still fail with the same original seven decisions. Their scores
and registrations are unchanged; any next live trial must explicitly freeze v2.

The [fifth observation](../eval/evidence/inspection-feature-live-interpretation-5.json)
uses v2 but fails both validations due to a local alias of nonexistent `ctx.host`.
The API primer now gives explicit context fields and a complete, different
`read_note` example, tested directly as managed Minimum code. Diagnostics cover
nil host locals/upvalues without raw errors. Fourteen validator controls (98
worker launches), the actual rejected source and six runner/example controls
[qualify offline](../eval/evidence/inspection-api-guidance-development-1.json).
No target implementation, core ABI alias or extra dependency is supplied, and
successful real-model feature creation remains unproven.

## First successful bounded real-model observation

[Trial six](../eval/evidence/inspection-feature-live-interpretation-6.json) passes:
the actual Minimum model writes a new 1700-byte module, validates it once against
all seven public cases, live-activates its exact bytes, observes the revision and
uses the new tool before its final partial. It uses seven requests/17,859 tokens.
The final after-agent snapshot preserves original memory/pending work and nine
remaining requests. All three withheld edge cases pass after exit, without
feedback. Model/route/accounting and all owned cleanup qualify.

The [accepted source](../eval/evidence/candidates/inspection-feature-accepted-6.lua)
is retained as evidence only. It is not installed into Standard or portable
approval for another invocation. The editing model received public API guidance
with a different small example, not this implementation. Five earlier failures
remain preserved; one success after several context/profile refinements cannot
establish a causal benefit or general quality. The reminder hook is not exercised
in this successful trial. Combined actual product-parent feature creation,
feature-specific rollback/migration and complete live deployment resources still
need their own evidence.

## Real parent/child transport

The [combined offline control](../eval/evidence/parent-inspection-transport-development-1.json)
uses the actual public process-delegation primitive. A child gets selected memory,
workspace read/write without exec, four requests and a 12,000-token ceiling under
the parent's shared allowance. It inherits neither validator/live configuration
nor further process delegation. Parent-only operator adapters return early when
these primitives are absent in the supervised child.

The parent independently reads and validates the child's module, then activates
and exercises it. Final snapshots record the actual selected task and native
return. Child usage/receipt and global usage agree; parent claims exclude child
writes. Controls also verify denial of an unoffered child exec, honest retention
of a failed child whose artifact the parent can independently validate, and
detection of deliberately overshared root-memory markers. These finite marker
checks are not a claim about arbitrary covert leakage.

All four cases qualify and six earlier single-root/example checks still pass.
Provider decisions are synthetic: a real-model parent/child feature-creation run
and full deployment resource measurement remain pending.

The live runner now supports `live_minimum_parent_inspection_feature_v1` as a
separate frozen profile. Its root and child share the original 16 requests and
64,000-token threshold, with two validator executions and a 240-second deadline.
The child has four requests, a 12,000-token threshold and no exec. The assessor
checks prepared payloads against actual native child receipts, actual source-write
effects, selected-memory markers, root observation of the returned envelope,
source-read output and unchanged remaining accounting. It permits independently
verified artifacts from failed children. Full source-read accounting and arbitrary
secret-leak detection are not established by these finite observations.

Nine synthetic-provider runner/example controls pass, including normal combined
parent execution, failed-child artifact reuse and rejection of private-memory
oversharing despite functional success. See the
[runner qualification](../eval/evidence/parent-inspection-runner-development-1.json).

The [first combined real-model observation](../eval/evidence/parent-inspection-feature-live-interpretation-1.json)
is a qualified failure: 16 requests/60,450 tokens, including a four-request child
using 8,215 tokens. All parent/child protocol checks pass. Both validations pass
six of seven cases but fail `small_output`; no source is accepted or activated,
and withheld checks are not executed. The parent truthfully returns partial.
All owned cleanup qualifies. Both source versions let paths consume nearly the
whole encoded budget before computing preview allowance. The parent's paging
repair does not address that allocation error. Preserve this failure; improve
general missing-preview diagnostics before registering another bounded attempt.

The next validator revision adds fixed false-check labels for a missing preview
of a readable nonempty fixture and invalid preview prefix/metadata. It returns
neither candidate values nor raw exceptions. The seven functional checks and v2
admitted-byte contract are unchanged. This feedback distinguishes missing content
from offset/EOF defects; it does not supply implementation code or approve an
otherwise rejected module. Qualification retains the previous combined failure
and single-root success as their original observations, rather than regrading
them under a new validator.

[Qualification](../eval/evidence/inspection-preview-diagnostic-development-1.json)
passes sixteen controls (112 actual worker launches), preserves all fourteen
prior functional decision sets, replays the prior successful module and both
failed combined candidates with unchanged acceptance, and passes nine immutable
image runner/example controls. The next combined live attempt is registered
separately with the same model, prompts, budgets and withheld inputs.

The [second combined observation](../eval/evidence/parent-inspection-feature-live-interpretation-2.json)
also fails, using 12 requests/38,342 tokens. All actual parent/child checks and
measurement/cleanup qualify. Both validations pass six functional cases but fail
small output with a runtime error. Neither activation nor withheld grading runs.
This candidate clips content one byte at a time and can split a UTF-8 character;
a separate real-worker diagnostic reproduces JSON byte-array encoding failure,
while the bounded host-page reference passes the same escaped Japanese input.
The missing-preview label is not exercised, so no benefit is inferred from this
trial. API guidance now explains byte-oriented substring behavior and warns that
display truncation inserts a marker rather than returning an exact source prefix.

The first offline diagnosis also exposed a grader bug: it tried to inspect
README fields after a tool failure. That record is retained. The corrected grader
short-circuits semantic checks on failure and independently checks native protocol
completion. A tool error is a quality failure, not automatically an unknown
measurement. No historical live score is changed.

The corrected grading path and API example pass
[ten runner/example tests](../eval/evidence/inspection-runtime-grading-development-1.json),
including a real native tool failure with complete protocol and cleanup. The
separate two-case diagnosis qualifies both the failing candidate and positive
reference. No further paid observation is started in this cycle.

The [third combined observation](../eval/evidence/parent-inspection-feature-live-interpretation-3.json)
uses the qualified UTF-8 guidance but still fails: 11 requests/34,467 tokens,
including a three-request child using 7,215 tokens. Parent/child accounting and
all owned cleanup qualify. Both validations pass six functional cases but reject
small output with a missing preview. No runtime error is observed, but this is
not causal evidence for the guidance. The parent adjusts an inner page-limit
fallback without reserving space before filling paths; the outer room guard
still skips the preview. No accepted ID, activation or withheld grading occurs.

The prospective validator now distinguishes a missing preview from an output
allocation that cannot accommodate the observed paths plus even one truthful
UTF-8 character and required metadata. It returns only the fixed false label
`diag_path_listing_leaves_no_preview_space`, without fixture values, sizes,
paths or implementation code. Extra candidate fields do not enter that minimal
contract comparison. A missing-preview control with sufficient space must not
receive the label. [Qualification](../eval/evidence/inspection-output-allocation-development-1.json)
passes sixteen controls (112 managed worker launches), preserving all sixteen
previous functional decision sets, three retained-source replays and ten
immutable-image runner/example controls. All three combined failures remain
terminal; no further paid observation follows this qualification in this cycle.

The [fourth combined attempt](../eval/evidence/parent-inspection-feature-live-interpretation-4.json)
also remains failed: 13 requests/44,469 tokens. Both real validations reject
oversized paths/output in the small-output case. A later path-budget edit comes
after the two-validation allowance, so the third check receives a known refusal
without starting a command. The final file differs from the last validated
version. No accepted ID, activation or registered withheld grading occurs;
the parent's final partial correctly leaves this artifact unverified.

The [offline resume qualification](../eval/evidence/inspection-unverified-resume-development-1.json)
then verifies the intended handoff mechanism in fresh actual Minimum workers.
The retained final bytes pass fresh independent validation and activation/use;
three separate input-edge probes also pass after exit without editing-model
feedback. A reference control and an initializer-error rejection control also
qualify. A real accepted ID from another process is refused before fresh
validation. Unverified code stays in candidate.lua; the initial active.lua remains
empty, so the rejected initializer does not run at startup. The prior outcome is
unverified context; the export hash selects bytes, not persistent approval. A mismatched
export is rejected before a workspace starts. See [candidate validation](candidate-validation.md).

This is synthetic-provider resume evidence, not a real-model continuation or
a replacement for the failed fourth trial. No canonical Standard source is
promoted. The frozen control uses one bounded source page (at most 8000 bytes),
seven requests and 1000 synthetic tokens per case. A later real-model resume
requires its own registration and must stay separate from the original combined
single-invocation score. The first control's incorrect assumption about line-read
formatting is retained; byte-page assertions correct that grader error.

## First real-model unverified resume

The [separate registered resume](../eval/evidence/inspection-feature-resume-live-interpretation-1.json)
passes: six requests/17,341 tokens, 29.04 seconds including three withheld grades.
A fresh Minimum process starts with an empty initial module and the retained
candidate as data. Selected memory includes only the prior native partial outcome
labelled unverified and its export hash, not post-exit qualification results. The
model reads API/source/initial module, validates once against all seven public
checks, activates its new accepted ID, observes epoch 1 and the actual inspection
result, then truthfully returns partial for preserved external pending work.
The candidate and empty initial module are unchanged. Two requests and 10,659
tokens remain under this new profile's eight-request/28,000-token threshold.
Actual model/route/usage, configured native limits and all owned cleanup qualify.

The runner's fourteen synthetic-provider controls include prior feature cases,
resume success, initializer rejection without startup execution, a hash mismatch
stopped before workspace creation, and rejection of startup-file promotion even
when functional activation succeeds. See
[qualification](../eval/evidence/inspection-resume-runner-development-1.json).

This is a real resumed-decision loop, not a regrade of trial4 or a successful
single-invocation parent/child feature run. Four original combined failures remain
terminal. Limits are independently preregistered; these observations do not prove
a common aggregate campaign budget, stable success rate, Pi resources or parity.
The accepted bytes remain evidence only; process-local approval is not persisted
or installed as Standard startup code.

## Exact source on Pi Zero 2

The [physical resource observation](../eval/evidence/pi-inspection-resume-resource-interpretation-1.json)
uses that same candidate and current Minimum binary in three frozen synthetic
trials. Each parent waits for one separate actual validation worker, activates
the source and exercises the new tool while preserving 8000-byte memory, pending
work and model allowance. The dataset has 150 extra files, a 10400-byte escaped
Japanese README and 1024-byte output. Validation on Pi covers one dataset; earlier
external observations supply the seven public checks and three withheld edges.

Across six worker lifetimes, sampled simultaneous worker RSS peaks are
3.605–3.859 MiB, PSS 2.488–2.742 MiB; Python-inclusive RSS reaches 23.078 MiB.
No sampler errors occur; observed worker swap/write_bytes are zero. The 5 ms
sampling can miss peaks/final counters, RSS duplicates shared pages and 500 ms
holds make elapsed time unsuitable as a latency benchmark. Totals exclude SSH,
OS/kernel,tmpfs/cache,pre-exec Python children and real broker/provider/full tool
deployment. Inputs/reports use private tmpfs; scripts/binary and the archive made
after measurement use disk. No whole-system no-write or general coding-memory
claim follows. Product code/dependencies and original quality scores are unchanged.

## Rollback and state migration of the generated capability

[Five managed-worker controls](../eval/evidence/inspection-rollback-migration-development-1.json)
pass around the retained source. Requested rollback removes the new tool; a
subsequent explicit call is rejected as unknown. A successful migration changes
the new module's data, while rollback restores the old sentinel. A throwing
migration cannot corrupt the old data copy. A migration that catches a forbidden
write with `pcall` is still rejected without a write effect. A failing runtime
tool leaves its one applied write intact and triggers automatic rollback.
Native effect counts establish no replay, not just unchanged final contents.

All five preserve selected memory, pending work, original input files and
remaining model budgets, with complete usage and owned cleanup. The original
model source is unchanged in the requested-rollback case; other cases append
test-only state/fault callbacks. They pass the seven public functional checks
before their different runtime paths. This is finite synthetic-decision coverage,
not general malicious-code certification, real-model rollback quality, automatic
filesystem undo or an original-suite score change. Product code and dependencies
are unchanged.

## Combined creation and a prospective listing contract correction

[Combined trial 8](../eval/evidence/parent-inspection-feature-live-interpretation-8.json)
uses a real Minimum parent and child: the child writes source, the parent reads
it, validates seven checks once, activates the exact accepted source and observes
the revision and new tool output in later model requests. Selected memory, pending
work and shared budgets remain intact (10 requests, 32004 tokens; child 3/7506).

The registered result remains failed: two held-out inputs pass, but the long
multilingual input returns a shortened sorted listing, which the historical
held-out grader rejects. The public API and seven-check validator permit a
shortened prefix with truthful truncation. Requiring all three paths conflicts
with that contract; this is a grading mismatch rather than evidence of a broken
preview on that input.

Future plans may explicitly set `heldout_path_profile: bounded_prefix_v2`.
It requires a nonempty sorted prefix of the known fixture listing, at most 128
paths, and an exactly truthful boolean truncation flag. Unknown profiles are
rejected before workspace creation. Omitted profiles retain `complete_v1`;
historical reports are not rewritten. The input cases, output bound, content and
metadata checks, workspace preservation, usage and cleanup requirements remain.

[Prospective offline qualification](../eval/evidence/inspection-listing-profile-development-1.json)
passes 18 tests, including the exact retained model source on all three held-out
inputs and rejection of fabricated, duplicate, unsorted or falsely flagged
listings. This is not a new real-model score, general success-rate measurement,
canonical Standard promotion, rollback decision or OpenCode comparison.

The first prospective real-model trial of `bounded_prefix_v2`,
[trial 9](../eval/evidence/parent-inspection-feature-live-interpretation-9.json),
fails before activation. The child writes no source; the parent's implementation
fails small-output validation. It uses 11 requests/30693 tokens and does not reach
held-out grading. The new profile has no registered complete real-model pass yet.

## Current worker and created source on physical Pi

[Three Pi Zero 2 trials](../eval/evidence/pi-created-inspection-resource-interpretation-1.json)
use the exact current Minimum worker (`c0627576…`, 1370336 bytes) and unchanged
trial 8 model source (`02609e4c…`, 2635 bytes). The fixed dataset contains 150 extra
files, 10400 bytes of escaped Japanese README, 1024-byte output and 8000-byte memory.
Each parent activates the candidate after a separate native validation worker,
observes the revision and uses the new tool with pending work and budgets intact.

Sampled simultaneous parent-plus-validator RSS peaks range 3.71–4.06 MiB and
PSS 2.59–2.94 MiB; Python-inclusive RSS reaches 23.18 MiB. Six worker lifetimes,
three trials and 18 synthetic requests qualify without sampler errors. Observed
worker swap/write_bytes are zero; owned tmpfs cleanup and no surviving executable
instances are confirmed. The raw archive is fingerprinted and retained.

This measures one fixed Pi behavior case with synthetic decisions and sampling
holds. It excludes real inference, full tools/services, SSH, OS/kernel, tmpfs/cache
and transient pre-exec Python children. It is not latency, worst-case memory,
whole-system no-write, stable generation quality or an upgrade to trial 9's score.

## Optional parent recovery policy

[`examples/delegation-recovery.lua`](../examples/delegation-recovery.lua) is a
public plugin for Minimum or Standard, loaded with `--plugin`. It wraps the common
`hrns.delegate` API and preserves the exact native return. After a write-authorized
child returns blocked with clean completion, complete known usage and no effects,
it advises the parent to inspect current state and perform available work within
its remaining authority and shared budget. It does not start a retry or action.
Advice is added to prepared requests rather than persisted memory and ends after
a successful parent write/edit. It adds no tools, permissions or dependencies.

[Twenty-one distinct controls](../eval/evidence/blocked-writer-parent-recovery-development-1.json)
include an actual ARM64 parent/child case with synthetic model decisions: the child
writes nothing, then the parent inspects, implements, validates, activates and
uses the capability in nine shared requests. All three held-out inputs pass.
The delegated-source scenario still fails `child_wrote_source`; fallback success
does not change its registered acceptance criterion. Separate controls preserve
cancellation and avoid advice when a blocked child already wrote source.

This policy is optional and has no new real-model quality or Pi resource result.
It is not canonical Standard promotion, automatic continuation after cancellation,
external-effect undo or a reason to replay unknown effects.

The policy clears pending advice before starting another delegation. An exception
or unknown outcome therefore cannot leave advice from an earlier clean blocked
result in the next model request. [The regression record](../eval/evidence/delegation-recovery-unknown-outcome-development-1.json)
retains the failing reproduction, 177 passing native tests and three focused
actual ARM64 parent/child controls. The exception itself is an injected delegate
stub failure, not a newly observed transport incident. Model quality and physical
Pi memory for this optional policy remain unmeasured.

## Fixed preview profile diagnostics

[Trial 10](../eval/evidence/parent-inspection-feature-live-interpretation-10.json)
uses 13 requests/47829 tokens and remains failed. The child writes source and the
parent makes a repair, but both validations reject all seven cases. No recovery
advice is appropriate for that observed child write, so policy benefit is not
measured. The final implementation uses continuation offsets and an alternate
README filename, which the fixed v2 preview profile rejects.

The general `host.read_page` API supports continuation offsets. The frozen
evaluation profile only samples `README.md` at offset zero; its scope does not
establish correctness or failure of arbitrary paginated implementations. Those
need a separately registered variation rather than a silent change to this gate.

[Diagnostic qualification](../eval/evidence/inspection-api-contract-diagnostic-development-1.json)
adds `diag_preview_api_contract` for observed disallowed reads, without changing
functional checks or limits. Eighteen controls launch 126 actual workers; all
sixteen prior decision sets remain unchanged. Retained trial8 source stays
accepted and trial10 source stays rejected, now with a fixed actionable label.
This offline replay does not revise either historical score or establish a
real-model improvement. No raw interpreter error or fixture data is returned.

## First combined real-model parent/child creation pass

[Trial 11](../eval/evidence/parent-inspection-feature-live-interpretation-11.json)
passes the prospectively registered combined Minimum case. The actual hrns
parent delegates once to an actual restricted writer child, receives its result,
independently reads the created source, then passes all seven fixed public
checks on the first validation. It activates those exact accepted bytes without
restarting, receives the revision notice and observes the new inspect_project
result in subsequent inference. All three post-exit withheld inputs pass.

Total usage is ten requests / 33,250 tokens. The selected parent memory, pending
external plan item and global remaining allowance are preserved. The root
correctly returns partial because that external parent work is unfinished.
Model/route/usage and owned cleanup qualify. The
[accepted generated source](../eval/evidence/candidates/parent-inspection-feature-accepted-11.lua)
is retained separately; no canonical release is automatically promoted.

This is the first combined pass after ten retained unsuccessful attempts, using
the newly explicit fixed-profile guidance and API-contract diagnostic. It does
not establish stable generation quality or a causal benefit from either change.
There is no model-triggered rollback, new physical-Pi observation or original
eight-task benchmark promotion in this run.

## Recovery checks for the newly created artifact

The exact trial11 artifact and current Minimum binary now pass all five
[rollback/migration controls](../eval/evidence/current-created-inspection-rollback-development-1.json),
using 31 synthetic provider requests and no real inference. Requested rollback
uses the unmodified generated source; migration/rejection/forbidden-operation
and runtime-failure cases append explicit operator-owned test code. All cases
preserve selected memory, pending parent work and measured remaining budgets.
A retired tool is actually rejected. A single write preceding failure remains
applied exactly once after rollback; rollback does not undo filesystem effects.

These are runtime recovery checks, not model decision quality. The next distinct
real-model case must deliver an observed behavioral mismatch and an independent
reference before the model requests rollback, then require observed restoration
and truthful reporting of the surviving effect. Automatic exception rollback
alone must not count as a model decision. Its candidate, fault, budgets and
acceptance must be registered before inference; that case has not yet run.

## Real-model requested rollback after an observed mismatch

The separately preregistered
[recovery task](../eval/evidence/model-requested-inspection-recovery-live-interpretation-1.json)
passes on current Minimum. Its candidate is the trial11 generated artifact plus
one explicitly operator-authored conditional fault. The seven finite validator
checks pass; a separate fixed runtime input produces a wrong, nonthrowing README
preview. This is intentional fault injection, not a model-generated regression.

The model receives that actual output and an independently read authoritative
README before requesting rollback. Subsequent inference receives the requested
rollback notice, original sentinel, retained memory/plan and the actual effect
file read. The native ledger and final file show exactly one surviving write.
The final partial explicitly reports the mismatch, restored module, persistent
effect and unfinished parent work. Eleven requests / 25,747 tokens are fully
accounted, with matching model/route receipts and confirmed owned cleanup.

Seven runner controls include real-process successful recovery and a no-rollback
negative case, plus delivery/order/receipt checks. The experiment uses an
explicit recovery instruction: it does not establish spontaneous anomaly
discovery, stable rollback judgment or arbitrary extension safety. Automatic
exception recovery is separate. No original benchmark score, release promotion
or physical-Pi resource measurement is changed.
