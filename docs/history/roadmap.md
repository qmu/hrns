# Roadmap: bounded child worker

Status: design proposal, 2026-10-21. This document does not authorize or resume a
live evaluation campaign. Existing release payloads and evidence remain historical.

The concrete fast-feedback benchmark and staged implementation plan are in
[improvement-plan.md](../improvement-plan.md), including a proposed future `/goal`
objective. The harder six-scenario suite is planned, not yet executed.

## Product boundary

hrns is a headless child worker invoked with `-p` by another harness. The parent
owns the task lifecycle, long-term memory, retry decisions and aggregate budgets.
The child owns a bounded local model/tool loop and returns an honest, useful result,
including partial progress or inability to proceed. A single invocation can use
multiple model/tool turns; it is not restricted to one inference request.

The default child must not require a resident service, a local conversation database,
a persistent memory subsystem or autonomous cross-invocation retries. Standard is
a curated set of extensions using the same supported interfaces as user extensions.
Optional standalone persistence must not dictate the default child architecture.

## Current position

Rust confinement, resource limits, Lua extensions, headless invocation and external
inference transport already exist. The broker-only worker has three direct Cargo
dependencies. Current sessions nevertheless open workspace-local `.hrns` storage,
save snapshots and journal events, and implement local continuation and memory.
These are migration inputs, not the desired mandatory worker footprint.

Physical Pi measurements found approximately 1.59–1.66 MB Standard worker HWM in
the offline probe and 2.37 MB in one live repair attempt. These exclude controller,
tools and OS. That live attempt failed grading and claimed an edit without making
one. Small memory usage is established only for those observations; useful repair
quality and OpenCode equivalence are not established. See [Pi evidence](../pi-validation.md).

## Invocation and handoff contract

Proposed interfaces below are design targets, not implemented CLI flags.

An invocation receives a bounded, versioned task envelope: task and invocation IDs,
objective and acceptance conditions, workspace identity/revision, selected context,
artifact references, allowed capabilities and remaining budgets. Parent-supplied
memory is task data, not permission to override Rust policy. Do not replay the
entire ancestor transcript or grant capabilities based on a model-generated note.

Return a machine-readable final envelope independently of narrative text:

- `status`: `completed`, `partial`, `blocked`, `failed`, or `cancelled`.
- `reason_code`: stable reason such as verification unavailable, budget exhausted,
  permission denied or provider failure.
- Actual effects and verification observations, including unknown outcomes.
- A bounded handoff: useful findings, unresolved issues and suggested next action.
- Usage, stop reason and references to retained artifacts.

Exit status distinguishes execution/protocol failure; the envelope distinguishes
task outcomes. `completed` means the worker claims completion, not independent
acceptance. The parent owns acceptance and any subsequent invocation. Final output
must have reserved size and time budgets. If the process is killed before output,
the parent records an interrupted attempt with unknown effects rather than
inventing a checkpoint or blindly repeating mutations.

Use separate framing/channels for inference transport and parent-facing results:
existing `broker_stdio` already uses stdin/stdout. A new task-envelope protocol must
not collide with it. Secrets stay in the external broker and out of handoff notes.

## State and effects

Default execution keeps only bounded active context in RAM and emits bounded
results. Parent-managed artifacts hold large outputs and explicit checkpoints;
the worker reads ranges on demand. This is not a promise of zero RAM or zero disk:
editing a project produces disk writes, and tmpfs consumes memory.

Separate workspace changes, temporary artifacts, task memory and durable control
state. No automatic full-workspace load, transcript replay, or in-memory mirror.
Put durable budget accounting and cross-run state in the parent/controller.
Initially retain the existing durable mode as an explicit compatibility path;
do not obtain lower I/O by quietly disabling its durability guarantees.

For operations whose result can become unknown after interruption, use invocation
and operation IDs plus evidence. IDs alone do not make arbitrary shell commands
idempotent. The parent must inspect effects or use a transactional executor before
retrying. Preserve a per-workspace concurrency guard, including in ephemeral mode.
A parent claiming exclusivity is not sufficient enforcement against another writer.

Rust retains confinement, capability checks, bounded transport and storage, usage
limits, cancellation and factual effect records. Lua can select tools, prompts,
planning, compaction and task policies. Extensions cannot relax host restrictions.
Loaded Lua is trusted policy code within one process, not an isolation boundary.

Standard adds bounded planning, search, context selection, verification policy and
handoff helpers through the public extension interface. Long-term memory and
cross-invocation orchestration remain parent responsibilities; hrns itself must
also be usable in that parent role. Wasm and extra interpreters remain optional. The user's
2026-10-22 clarification adds hrns-owned delegation, hot swapping and dogfooding
to the requested completion scope; see the current next-cycle plan. Prior
optional/deferred descriptions do not exclude those requirements anymore.

## Delivery milestones

| Stage | Deliverable | Exit condition |
| --- | --- | --- |
| 1. Honest worker result | Versioned result/handoff contract; regression for the Pi unsupported-edit case; explicit partial/blocked outcomes | Claimed effects checked against invocation-local observations; legitimate no-change tasks supported; successful edit distinguished from actual diff and passing verification |
| 2. Parent-managed lifecycle | Bounded task/context input; ephemeral state backend; parent checkpoint/artifact interface; explicit durable compatibility mode | Fresh `-p` resumes from parent-selected memory without mandatory `.hrns`; cancellation, killed child, lost result and ambiguous mutation exercised; budgets aggregate across children |
| 3. Bounded data path | Lazy file/range reads, bounded output retention and context; instrumentation for state bytes, writes, fsyncs and serialization | Long output and long tasks stay within declared limits; unnecessary repeated persistence falls; no weakening of secret filtering or durability in durable mode |
| 4. Minimum / Standard composition | Documented extension interface and deterministic explicit composition; Standard built on it | Standard features can be removed or replaced without core patches; extension configuration cannot increase authority; existing useful workflows remain functional |
| 5. Container development loop | Reproducible ARM64 Linux resource profiles, deterministic regressions and parent/child recovery fixtures | Same fixtures pass in container and Pi smoke checks; full memory accounting and CPU calibration recorded; no quality claim based on resource caps alone |
| 6. Quality and release | Frozen paired task suite, unchanged native OpenCode reference, bounded whole-parent-loop evaluation, Pi release check | Preregistered quality/security/resource gates met; failures and retries retained; clean install and handoff documented |

Stages 1 and 2 establish the product contract before major optimization. Resource
instrumentation starts early; stage 3 changes are chosen from its measurements.
Do not implement a general storage framework or plugin package manager first.

## Development and acceptance

Use containers for ordinary development after the engine is available; do not
restart or install infrastructure as part of this planning change. On this Mac,
containers need an ARM64 Linux VM. Matching architecture, memory limits and CPU
quota does not reproduce Cortex-A53 speed, SD latency or Pi thermals. Calibrate
local CPU/I/O probes against the Pi and use the Pi at milestone/release boundaries.

Maintain three accounting scopes: worker alone, constrained deployment including
its local execution services, and parent/controller infrastructure. Report all;
externalizing costs must not make them disappear. Initial worker test limit:
64 MiB with swap disabled at its cgroup, a proposed test envelope rather than a
measured requirement. Whole-Pi-like VM/container capacity must leave documented
space for the kernel and included tools; do not assign all physical RAM to workers.
Track cold/warm behavior and multi-worker shared-page accounting separately.

Quality has two units: one child invocation, and one bounded parent task containing
all child attempts. Report acceptance, unsupported claims, recovery, requests,
tokens, wall/local CPU time and I/O for both. Unlimited parent retries cannot
rescue a quality score. Aggregate budgets and retry limits must be frozen before
comparison, with identical task snapshots/model effort where controllable.

Keep both a controlled harness comparison and ordinary native OpenCode on the
larger host. A restricted common-tool comparison cannot establish native product
equivalence. Existing draft contract thresholds remain proposals; adapt its units
to parent tasks before freezing a campaign, without silently weakening thresholds.
Codex remains a stretch reference. Independent grading, security policy and held-out
tests must remain outside the improving worker's write authority.

The initial implementation slice was stages 1–2: truthful bounded results,
parent-owned handoff and optional local persistence. The completion scope now also
includes hrns acting as the parent and improving Standard through its own public
extension interface.

## Self-improvement and dogfooding acceptance

The end-to-end target starts with Minimum and an explicit bounded task. An hrns
parent selects memory and delegates to another hrns where useful, authors a Lua
extension using the public API, submits the exact candidate bytes to an external
validator, activates the accepted revision at a model-loop boundary, observes the
new revision and tool behavior, and returns an honest result with remaining work.
Standard grows through these extensions rather than feature-specific Rust edits.

Validation and permission policy remain outside the improving extension's write
authority. Model requests, tokens, time and validation attempts have aggregate
limits across children and retries. Failed or unverified candidates are retained
as data, never automatically loaded. A fresh invocation must validate retained
source again; an acceptance identifier from another process grants no authority.
Rollback restores extension registration and supported state, but does not undo
external effects. Effects must be inspected before a retry.

Acceptance requires the complete bounded loop, not only isolated API tests:

- A real-model hrns parent creates and activates a useful extension from Minimum,
  then uses it in the same run with the revision visible to subsequent model input.
- The loop exercises failed validation, interrupted work with selected-memory
  resume, and rollback without repeating an external effect.
- External held-out checks and fixed native OpenCode comparisons measure task
  quality independently; the improving agent cannot edit its grading criteria.
- The deployed parent, children and local services are measured on the Pi,
  alongside worker-only memory, with all exclusions explicit.

Current evidence demonstrates real-model activation after a fresh resume, native
parent/child delegation, and deterministic rollback/migration controls. Ten
combined trials retain failed registered outcomes; a stable complete creation
loop and real-model rollback decisions are still open. See the versioned evidence
under `eval/evidence/inspection-feature-resume-live-interpretation-1.json` and
`eval/evidence/inspection-rollback-migration-development-1.json`. These component
results do not establish general autonomous self-improvement or OpenCode parity.
The fifth combined trial retained correct parent/child accounting but failed the
small-output preview requirement after one validation; the attempted repair
made no content change. Effective validation allowance reporting is qualified,
but has not established a model-quality benefit. Its preregistered result is
`eval/evidence/parent-inspection-feature-live-interpretation-5.json`.
The sixth trial used the qualified unchanged-edit worker and made a real repair,
but both validations still rejected output allocation. The guard was not
exercised. Prospective public guidance now explicitly requires space for both
a path and a readable preview, rather than treating the maximum path count as
an allocation target; see
`eval/evidence/parent-inspection-feature-live-interpretation-6.json`.
The seventh trial stopped before producing source: the child treated unavailable
validation as blocking authorized implementation, and the parent returned partial
with ten requests left. Roles are now explicit in the public task guidance, and
the system prompt distinguishes implementation authority from verification
availability. Model benefit from these later changes is not yet measured. See
`eval/evidence/parent-inspection-feature-live-interpretation-7.json`.
The eighth trial creates, validates (7/7), activates and uses a generated tool
within one parent task (10 requests, 32004 tokens). Its registered held-out grader
rejects a shortened listing despite the public contract permitting it. That
outcome remains failed. A separate prospective `bounded_prefix_v2` profile aligns
listing checks with the documented sorted prefix and truthful truncation contract;
the retained model source passes all three offline held-out inputs under that
profile. This offline result does not establish a registered live pass. See
`eval/evidence/parent-inspection-feature-live-interpretation-8.json` and
`eval/evidence/inspection-listing-profile-development-1.json`.
The ninth trial registers the corrected profile prospectively but stops before
activation: the child produces no source and the parent's fallback fails the
small-output check. Stable creation quality remains open. Separately, the exact
trial8 source with the current worker passes three fixed Pi resource trials;
sampled parent-plus-validator RSS peaks range 3.71–4.06 MiB, with Python-inclusive
RSS up to 23.18 MiB. This excludes real inference and full deployment services.
See `eval/evidence/parent-inspection-feature-live-interpretation-9.json` and
`eval/evidence/pi-created-inspection-resource-interpretation-1.json`.
Trial10 includes the optional parent recovery policy, but the child writes source
so that policy is not exercised. Both validations reject all seven cases; the
final source uses calls outside the fixed preview profile (continuation offsets
and an alternate README filename). A new fixed diagnostic exposes this previously
silent API-contract rejection without changing any functional decision. The
profile's narrower scope is now explicit, and does not restrict the general host
API. See `eval/evidence/parent-inspection-feature-live-interpretation-10.json` and
`eval/evidence/inspection-api-contract-diagnostic-development-1.json`.
