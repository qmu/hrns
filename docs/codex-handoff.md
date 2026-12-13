# Codex handoff: hrns Full to v1 (current)

This is the working entrypoint. The previous 7,606-line handoff is preserved
unchanged in [codex-handoff-history.md](history/codex-handoff-history.md); search it
for dated evidence instead of reading it end to end. User requirements are in
[product-requirements.md](product-requirements.md), with original Claude Code
history paths and line references. [CLAUDE.md](../CLAUDE.md) and
[AGENTS.md](../AGENTS.md) are active. User-facing communication is Japanese.

## Goal and operating rules

Deliver **Full v1** as an ordinary, human-usable coding-agent TUI and a native
always-on parent that generates, measures, improves, deploys and repairs small
purpose-specific Rust/Lua harnesses. The same product serves corpd through
headless `-p`. Minimum stays minimal; Standard is a capable headless level;
Full includes the TUI and Web workflow editor. Bundle Lua. Remove Python from
the **product runtime**, including the parent; Python may drive tests, build
and evaluation. Separate task tools such as Docker, Chromium, DuckDB and SSH
are explicit capabilities, not hidden core runtime dependencies.

Default execution is full access and auto approve within the invocation's
resource, credential and capability bounds. Do not introduce a mandatory human
confirmation wait, including in `-p`. An optional Lua interaction policy or
corpd may ask a person. Credentials stay in the trusted parent and never enter
child/model output or evidence. Never claim an unverified effect succeeded.

For real-model evaluation, register a frozen task, grader, model, source and
budget, **commit and push the plan before inference**, perform the registered
attempt once, and preserve failures and inconclusive outcomes. Do not retry or
regrade until passing. Keep Docker/Pi and unrelated processes untouched unless
a specific task requires them. Run Cargo test feature configurations
sequentially because they share `target/`.

## Operating summary

**2026-10-31 transfer:** User requested a Claude Code handoff and termination.
The original goal is **paused, unachieved**. See [current Claude handoff](history/claude-handoff.md).
Historical checkpoints below describe the state at their commits, not permission
for Codex to resume after this explicit stop.

- **Full v1 remains open.** The product is a native human TUI plus headless
  `-p` for corpd, with bundled Lua and no Python product runtime. Default
  execution is auto approve within explicit resource, credential and capability
  bounds. See [product requirements](product-requirements.md) for the user's
  original concepts and the Claude Code history references.
- **Self-development is still unreliable.** The latest one-shot Full TUI task
  for in-view `gLINE` navigation spent 6 requests / 52,354 measured tokens on
  inspection and made no edit; `hrns-selfhost-source-goto-line-1-{plan,development,interpretation}.json`
  preserves it. The earlier `F` reverse-search condition spent 9 requests /
  90,096 tokens and also made no edit. Both ended `partial`; neither received a
  functional grade. Do not rerun or regrade either frozen condition. Earlier
  multi-Lua and decision-usage candidates passed isolated functional grades
  but ended `partial` in the ordinary TUI. None proves reliable self-development.
- **The ordinary Full coding loop works in offline process controls.** TUI
  conversation, source and diff browsing, local edits/exec, queued jobs,
  interruption and resume have actual PTY coverage. The source viewer now has
  `f/F` forward/reverse literal search with wrap and `g` line navigation.
  `inspect_project` returns bounded, hash-bound context near a matched symbol;
  `read_many` retains hash-bound coverage across compaction. A later distinct
  registered coding task must measure whether these changes improve actual
  model completion. Matched Codex/OpenCode quality remains unmeasured.
- **The parent can generate, measure and repair Lua harnesses in native offline
  workflows.** Actual TUI → queue → child controls cover model selection,
  explicit parent memory reaching the child request, measured revision and
  repair-chain continuation without another human prompt. The stopped step's
  retained Lua snapshots are listed and hash checked; Web preflight and queue
  dispatch refuse a changed snapshot. Unknown external effects remain blocked.
  These controls use scripted/local models and cannot prove live-model judgment
  or real account effects.
- **Web and external capabilities have working local controls.** Native Web
  workflow, browser and pipeline editors, queue status/recovery, and local
  Drive/S3/Pi preparations exist. The six-stage example is still synthetic;
  real account login, PDF extraction, durable external publication and injected
  faults need integrated acceptance. Credentials remain in the trusted parent.
- **Always-on redundancy is unfinished.** Authenticated coordinator RPC,
  provisioned local adoption and an opt-in profile-bound Runtime lease have
  native controls. Shared parent ownership, remote queue/worker dispatch,
  Pi/x86/Docker takeover, hard whole-workspace byte/inode quotas, global
  resource/cost gates and two-host fencing remain open. See
  [distributed owner design](distributed-owner-design.md).
- **Current checks and limits.** The latest host Full serial binary suite passed349 tests
  (8 ignored); the parallel run retained a recurring workspace-lock failure.
  Minimum passed86, Full build and strict Clippy passed, and
  focused native TUI/Web/queue controls passed for the recent changes. One
  ephemeral-storage test has failed in multiple parallel Full runs, with other
  isolated/serial runs passing; its cause is not established. The existing
  real-model failures must stay recorded. Do not infer Full v1 completion from
  these local gates.

## Original self-development checkpoint

At the original handoff checkpoint, `0f3bdef` made `inspect_project` return a
bounded excerpt around a discovered source symbol and record its exact
hash-bound range for `read_many`. An actual Full TUI control showed the method
body in the first inspection and suppressed an immediate duplicate read. The
previous edit (`a5caec6`) added in-view `gLINE` navigation by ordinary manual
development after the frozen self-development task failed. The repair-source
integrity guard is in `src/daemon.rs` and `src/web_pipeline.rs` (`5ac75f7`).

The most important next validation is a **new, independently registered**
realistic coding task on the current binary, with a matched budget and a
separate functional grader. Keep previous failed conditions unchanged. If it
still spends its grant on inspection, address the observed control path rather
than treating an offline tool test as model-quality evidence. In parallel,
advance the native parent toward the original real-account six-stage workflow
and cross-host ownership. Avoid another narrow UI feature as a substitute for
those acceptance paths.

Exact dated checkpoints through `0f3bdef` are preserved unchanged in
[codex-handoff-checkpoints-20261030.md](history/codex-handoff-checkpoints-20261030.md).
The older 7,606-line archive is
[codex-handoff-history.md](history/codex-handoff-history.md). Search these archives by
symbol or plan ID; do not read them end to end. Rust unit tests live beside
`src/`; native TUI/Web/queue/deployment controls live under
`eval/test_native_*.py`.

## Development and acceptance plan (2026-10-30)

The requested deeper design review and staged implementation contract are in
[Full v1 development plan](full-v1-development-plan-20261030.md).
It corrects the preliminary review: progress feedback and verified pending-tail
recovery already exist. Extend those paths rather than build competing ones.
Start with P0 (trace/runner audit and frozen acceptance preparation), then P1–P4
for single-host completion and recovery. P5–P7 retain real-account, cross-host,
whole-topology and comparison requirements; P4 is not Full v1 completion.
The document is a plan, not a registered inference run or evidence of product
acceptance. The latest inspected source is `d585e9f`; subsequent-to-`0f3bdef`
changes cover CLI help and terminal redraw/disconnect controls. No new test
results are claimed by this documentation update.

### Active implementation progress

Source `0abbb1b` adds an explicitly declared native S3 conditional-create pipeline
step. Rust binds a stable invocation to the private journal and allows at most
one PUT; a fresh signed read-back can recover that step and continue only the
pending suffix. It does not promote generic unknown children to completed.
Response-loss/restart and four refusal controls pass, with one PUT throughout;
host Full307/8ignored, Minimum75, Full bins build, strict Clippy and three existing
remote-gate controls pass. See `eval/evidence/native-pipeline-s3-development-1.json`.
Tests `234da2d` add an observed apply-before-response server barrier and kill the
actual parent with SIGKILL. Restart retains the running invocation, freshly reads
back the original operation, archives the original report and completes only the
pending suffix (one PUT/one GET). Both native controls and the generic unknown-child
barrier pass. Source `0abbb1b` also builds on the pinned offline Linux image and
passes both private observation unit controls; its owned container is removed.
Evidence: `native-pipeline-s3-parent-kill-development-1.json` and
`native-pipeline-s3-linux-development-2.json` under `eval/evidence/`. A wrong full
SHA caused the first Linux attempt to fail at git archive, before build; this
operator error is retained in the parent-kill report. These are local synthetic
development controls, not R2 model/service acceptance.
New S3 controls also expire the daemon's observed lease after remote apply:
the old owner accepts no late success, sends no GET or suffix and saves no verified
observation; a new parent then freshly reconciles and finishes with one PUT/one GET
in total. A near-full valid journal refuses before sending without evicting intents;
malformed JSON, invalid version and oversized records refuse before HTTP/report
changes. See `native-pipeline-s3-owner-journal-development-1.json` in `eval/evidence/`.
Web validation had missed native-effect capability detection and rejected these
specifications. It now exposes the configured broker catalog/journal identity to
the shared validator with an execution-refusing placeholder. A process control
saves and queues the step without HTTP, then executes it through the daemon with
zero model requests and exactly PUT/GET; a non-signing action is rejected before
save. New control1, existing Web pipeline10, host Full307/8ignored, Minimum75,
Full bins build and strict Clippy pass. See
`eval/evidence/native-pipeline-s3-web-development-1.json`. Browser form interaction
for this declaration remains untested. The TUI now uses a shared bounded read-back
hint for explicitly native S3 unknown/running rows with matching declared step,
journal and invocation identifiers. Report `r` queues the displayed hash-pinned
report; returned-job completion notifications include the same safe hint. A final
native step can be checked even with no pending suffix. Generic unknown children
receive no hint; Runtime resume remains the authority and verifies private intent,
ownership and fresh GET. Unknown queue jobs now also receive a hint only for an
explicitly native S3 operation, retaining `source_job_outcome_unknown:true`; this
does not resolve other effects or the source job. Full308/8ignored, Minimum75, Full
bins build, strict Clippy and native/legacy report-action PTY controls2 pass.
The first PTY run failed2 because an existing test waited for an obsolete Japanese
footer while production uses English; correction and original failure are retained
in `eval/evidence/native-pipeline-s3-tui-development-1.json`. These PTY reports are
synthetic inputs, not remote acceptance. A later integrated control uses actual
local S3 response loss, opens its retained report in a real TUI PTY, presses `r`,
verifies the queued report hash, starts the native daemon and completes only the
suffix with one PUT/one GET total, original-report archive and terminal restoration.
It checks workspace/PTY output for synthetic secrets. The control deliberately
uses `--no-queue-autostart` and starts the daemon itself. A subsequent ordinary
TUI autostart control covers notification→scripted agent→queued native read-back
and its completion notification. One initial task prompt produces exactly two
jobs and two automatic completion inputs. Matched operation completes the suffix;
conflicting operation leaves the original report unchanged and suffix pending.
Both use one PUT/one GET; the original failed job history remains failed even
after successful report recovery. No extra job or replay occurs. Both controls
pass, verify no synthetic-secret exposure and terminal restoration, and confirm
owned daemon termination. See `native-pipeline-s3-tui-autostart-development-1.json`.
These use session switching and bounded daemon pauses to synchronize fixture
changes/delivery; they do not measure real-model judgment or production service
behavior. Next return to the broader P1/P2 fault/retention matrix rather than
expand S3-only fixture coverage indefinitely.
Two initial control failures were test synchronization errors: confusing an
instruction with submission completion, then matching an old composer screen
before Esc completed. Both logs are retained. Final integration1, PTY2 and the
Full308/Minimum75/build/Clippy gates pass; see
`eval/evidence/native-pipeline-s3-tui-integrated-development-1.json`.
P2 audit found a delivery gap: `queue_pipeline_resume` was missing from both
the live tool-result watch fallback and saved-tool-result watch restoration.
They now share one queue-submission predicate including resume. If the separate
watch append is missing but the accepted tool result is durable, restart restores
the watch. A real TUI control submits a resume, removes only the separate watch,
lets the job return blocked, restarts through result-unavailable/worker-start
boundaries, receives it once, and verifies a third startup does not redeliver.
New resume and existing ordinary pipeline restart controls pass (1 each), as do
Full308/8ignored, Minimum75, Full bins build and strict Clippy. See
`eval/evidence/native-resume-watch-recovery-development-1.json`. The missing-watch
and worker-start faults are injected through retained records, not real ENOSPC
or a precisely timed kill. Retention limits, disk-full and remaining P1/P2
process fault gates stay open; source-build/model acceptance remains separate.
The next P2 audit found worker session loading did not validate retained followup
receipts/active IDs, unlike TUI restoration. A pre-fix control failed six cases:
five malformed states reached the scripted model; an over-capacity map hit only
the later delivery-capacity refusal. `h.load_state` now validates the receipt map
(IDs, digests, 256 bound) and active batch (1–16 distinct IDs with receipts) before
recovery or acceptance. Four process controls pass corruption refusal without
model/state changes, capacity preservation, changed/mixed-delivery refusal,
duplicate metadata and no-model redelivery, plus prior interrupted-followup recovery.
Host Full308/8ignored, Minimum75, both bins builds and strict Clippy pass. See
`eval/evidence/native-followup-receipt-integrity-development-1.json`.
One concurrent autostart regression timed out waiting for auto-recovery; its cause
is unresolved. Added diagnostics report queue states and owned daemon process state.
A subsequent standalone run passed; do not replace the timeout or call its cause
fixed. Capacity was seeded through a valid synthetic snapshot, not 256 real jobs.
The automatic recovery control now uses an actual local HTTP model endpoint with
a fixed response policy. It no longer suspends the daemon, switches sessions or
rewrites a shared fixture. Both matched/conflicting-operation controls pass while
Full308/8ignored runs concurrently: one original user task, two automatic result
inputs/jobs and one PUT/GET per case. Three durable root done events and normal
terminal shutdown replace brittle rendered exit-line waits. This removes the
old lease-suspension confound, but does not establish the old timeout's cause.
HTTP responder/test authoring failures (wire-tail system notes, JSON object shape,
rendered status and success-only exit-event assumptions) remain recorded in
`eval/evidence/native-autostart-local-http-development-1.json`. No real inference.
Two old failed-control orphan TUIs were identified by exact workspace/command and
terminated; both PIDs were confirmed absent. Terminal cleanup now accepts both
canonical and invocation root spellings inside its owned process group (the prior
`/tmp` vs `/private/tmp` mismatch skipped these children). Python compile passes;
this cleanup change has no dedicated forced-orphan process control yet.
Real Linux ENOSPC before followup acceptance is now exercised. Product source
`731fcbf` builds offline on the pinned Linux image; storage unit tests5 pass.
The existing Full-source process driver uses a separate owned, unprivileged,
network-none/read-only-root container with an 8 MiB workspace tmpfs and read-only
owned build cache. Filling only that tmpfs causes actual kernel ENOSPC; a new
delivery stops with snapshot/event-log hashes unchanged and no effect file.
After freeing its filler, acceptance and the declared write succeed; duplicate
delivery with an empty model fixture preserves the accepted snapshot. Container
removal is confirmed. Reports: `native-followup-storage-linux-build-development-1.json`
and `native-followup-enospc-development-1.json` under `eval/evidence/`.
This covers initial receipt-save failure only, not event append, post-send receipt,
rename/fsync crash boundaries or host disks. No product source changed for this
control. A second control now applies a local file effect, fills the same tmpfs
through bounded plugin writes, observes actual ENOSPC before the tool result can
be saved, frees only its padding and continues. The interrupted tool becomes
unknown; the effect marker stays applied exactly once. Report
`native-followup-enospc-development-2.json` passes with container cleanup confirmed.
A separate HTTPS control holds an applied POST response, fills the event log to
its 16 MiB ceiling, then releases it. The snapshot retains HTTP200 and the private
action journal retains http_response_received even though tool_end append fails.
Duplicate delivery uses no model and leaves state unchanged; --continue neither
replays POST nor invents an unknown tool result. New control1 and existing parent
SIGKILL unknown-effect control1 pass. See
`native-post-effect-storage-development-1.json`; its two authoring failures (wrong
result field and unsupported resume flag) are retained. Log capacity refusal is
not ENOSPC; file-effect ENOSPC does not cover private HTTPS journal fsync failure.
No product source changed for these controls. Rename/fsync interruption remains
open. Return to missing product gates, including whole-topology hard resource
bounds and authenticated ownership, rather than indefinitely expanding point-fault
controls. Publication/inference-cost blockers and Full v1 acceptance remain open.
P6 now has an initial parent-only `coordinator-rpc` stdio service boundary. A
private bounded registry maps distinct 32-byte node keys to workspace grants;
HMAC authenticates node/counter/operation, strict JSON rejects duplicate/extra
fields, and input has a 4096-byte/five-second bound. Replay counters are durably
consumed before lease mutation. All zero counters precede atomic readiness;
missing/corrupt used state is never reset. Service locks fail nonblocking; local
Coordinator locking stays unchanged. Seven native process controls, Full308/8ignored,
Minimum75, Full bins build and strict Clippy pass. Initial compile errors are
retained in `eval/evidence/native-coordinator-auth-development-1.json`.
This is not a deployed SSH service or cross-host takeover: host-key-pinned
forced-command/account provisioning, authenticated node workspace
bindings, daemon/queue/executor fencing and physical two-host fault acceptance
remain open. Private responses may contain grant tokens and must never enter a
model tool. See the explicit protocol/trust assumptions in distributed-owner-design.
Source `ddf5472` adds a parent-private SSH client with explicit one-time init,
durable issued counters/request digests before transport, fixed strict SSH argv,
cleared environment, bounded native transport and no retry. Client state binds
program/credential/pin/config fingerprints; changed, missing, corrupt or exhausted
state refuses before SSH. Lost acquire response leaves issued; fresh observe sees
the existing grant without replay. Reply service/node/counter/result shapes are
checked before returning a private grant. No model tool exposes this interface.
Wire v2 now authenticates a fixed service_id and returns it. An external private
seal beside the registry binds authority root and readiness, rejecting another
root or whole authority-tree loss while that seal survives. Earlier v1 evidence
remains tied to its source; it is not regraded. Losing all anchors still requires
consistent disaster recovery, not fresh bootstrap with old credentials.
Final native controls14 (service8/client6), host Full308/8ignored, Minimum75,
Full bins build and strict Clippy pass. Source builds on the pinned offline Linux
image; coordinator lease unit tests6 pass and owned container removal is confirmed.
See `native-coordinator-client-development-1.json` and
`native-coordinator-client-linux-development-1.json` in `eval/evidence/`.
Client controls use an explicit synthetic SSH program, not an actual handshake.
Next validate real SSH host pins/forced-command/account bounds using owned private
fixtures, then wire remote grants and authenticated job/node workspace bindings
without bypassing local queue publication guarantees. Runtime integration must
also reject client state/keys inside job workspaces. Parent hard-kill transport
cleanup, credential rotation and physical two-host fault acceptance stay open.
Do not enable takeover from this service/client boundary alone.
Actual loopback OpenSSH control now passes using an owned unprivileged daemon,
synthetic keys, separate config and fixed forced command. Host-pin mismatch,
node-key impersonation, arbitrary command/private-file reads and TCP forwarding
are refused; generation1/2 and stale-owner rejection pass. Both runs and final
test provenance are retained in native-coordinator-real-ssh-{development-1,
development-2,interpretation-1}.json. No existing SSH configuration changed.
This is one physical host, not daemon takeover. Source review of
Queue::update_with_guard and LeaseFence::with_current identifies the next
required product boundary: authority-owned queue revisions/claims/dispatch
intents with grant validation and durable publication in one transaction.
Remote check followed by independent local queue save is unsafe. Preserve the
2 MiB queue/32 KiB job limits using bounded hash-bound bulk transfer alongside
the strict 4 KiB control protocol. See distributed-owner-design for the ordered
integration gates; do not enable remote daemon operation before those gates.

Source `66e2d10` fixes pre-lock timestamps in acquire/try_acquire/renew/release:
server time is now sampled after taking the grant lock. A renewal waiting past
expiry must not revive that owner. Tests verify the clock runs under the held
lock and an actual public renew blocked through expiry refuses without changing
the deadline; the next owner receives generation2. Focused8, Full310/8ignored,
Minimum75, native RPC/client14, Full bins build and strict Clippy pass. The first
new test failed compilation due to a moved closure capture, corrected before
these gates; all logs are retained in native-coordinator-locked-clock-development-1.json.
This strengthens the existing local/service lease primitive; authoritative queue
transactions, two-host takeover and wall-clock rollback handling remain open.
Source `bda8743` adds parent-private authority snapshot CAS and queue_observe,
queue_read, queue_publication and queue_publish RPC operations. Grant validation,
expected revision and stable publication ID are checked under one lease lock;
snapshot/revision/receipt share one atomic replacement. The existing daemon still
uses local Queue. This is not claim/reservation/executor integration or takeover.
Control headers remain4 KiB; separately hash-bound canonical JSON bodies preserve
the2 MiB snapshot ceiling. Strict parsing retains duplicate-key/collection/depth
checks and the default control byte limit. The serialized durable wrapper is
also checked before save so added nesting cannot make a published record unreadable.
All granted empty queues precede version3 readiness; missing/corrupt used queue
state refuses, and old readiness/changed grant registries require explicit migration.
At256 receipts, publication refuses without dropping old identities; checkpoint/
archive protocol remains required for always-on use. Native service/client/queue24,
Full311/8ignored, Minimum75, Full bins build and strict Clippy pass. Actual owned
loopback OpenSSH passes the full2 MiB publish/read with hash verification and
cleanup confirmed. Pinned offline Linux Full build and coordinator unit tests8
also pass in31.025 seconds; the owned build container is removed. See
native-authority-queue-linux-development-1.json. Initial2 MiB controls failed against the old parser byte limit;
failures are retained, including accidental inherited duplicate tests before fixing
the test class. See native-authority-queue-development-1.json and
native-authority-queue-real-ssh-development-1.json. Continue with authenticated
job transitions, node/executor bindings and reservations, then physical two-host
fault acceptance; do not enable remote daemon from the blob storage API alone.
Source `291f7ec` introduces sticky authority_version1 queue snapshots using the
same validator as local Queue. Jobs start queued; fixed input/enqueue identity
cannot change, and a running claim fixes invocation hash, node/generation,
pid/epoch/session, request/token grants and start time. Current-owner completion
stores bounded response/error; failed/cancelled execution retains possible effects.
A takeover changes old running claims only to unknown and cannot alter their
private-evidence references or self-assert completion. Terminal/unknown jobs
cannot be removed, rewritten or replayed. Node path maps are immutable after
initial binding; a typed snapshot cannot downgrade to opaque storage, and opaque
history cannot silently become executable. This is structural publisher binding,
not yet authenticated physical path/source/binary/capability provisioning.
Local Queue decoding now honors its declared2 MiB write ceiling; an exact-limit
round trip and one-byte overflow refusal are tested. Whitespace-normalized source
comparison confirmed the extracted existing validation rules were unchanged.
The first parallel Full run had311 passes and one recurring storage workspace-lock
failure at immediate durable reopen after dropping ephemeral storage. Preserve
that failure; its cause is not proven. Final Full serial configuration passes312
(8 ignored), Minimum75, Full bins build and strict Clippy pass. Initial Clippy
nonminimal_bool is corrected, with its log retained. Final native aggregate33 (including nine distinct job controls) passes; pinned
offline Linux Full build and the exact2 MiB queue boundary test1 pass in29.903
seconds, with the owned container removed. See native-authority-jobs-development-1.json
and native-authority-jobs-linux-development-1.json; do not call the parallel
gate clean or infer daemon/physical takeover from these state-machine controls.
Next wire authenticated node/source/executor bindings and central reservation
accounting, then daemon dispatch/fences. Archive/checkpoint and authorized verified
followups remain necessary; the256-publication and128-live-job capacities fail
closed rather than discarding identity history.
Source `d3f5ca0` adds typed authority_version2 finite per-workspace reservation
ledgers using the existing daemon request-budget v2/token-budget v1 schemas.
Granted/refunded/reserved/settled totals are recomputed from all retained claims
and checked against parent-supplied counters before publication. New claims must
fit both finite ceilings; ceilings cannot increase or become unlimited. Lowering
retains already issued obligations. Unknown/failed/cancelled work keeps allowance;
returned native counters and complete non-estimated token usage can refund only
exact unused amounts. Terminal overshoot is durably recorded above the threshold,
then blocks new claims rather than hiding past spend. Receipts are structural
contracts on the private authenticated parent channel, not provider attestations;
actual adapter wiring must take them directly from native counters/usage, including
the complete invocation's child calls. No model/child report may mint a refund.
V1 typed history remains readable but is not writable or silently upgraded to a
fresh zero budget. Explicit migration/checkpoint remains open. Final host Full
serial312/8ignored, Minimum75, Full bins build, strict Clippy and native aggregate44
(including eleven new budget controls) pass. The first budget run's duplicate test
incorrectly compared transport counters as well as receipts; its failure is kept,
and the corrected check compares receipt and unchanged durable state. The prior
parallel Full workspace-lock failure remains open, not regraded by serial success.
Pinned offline Linux Full build and lease tests8 pass in30.769 seconds; owned
container cleanup is confirmed. This compiles the new ledger but does not run
its Python-driven process controls on Linux. See native-authority-budget-development-1.json
and native-authority-budget-linux-development-1.json for exact provenance.
This is a central per-workspace ledger API, not yet daemon/executor enforcement,
whole-account billing/currency limits, topology-wide resources or physical takeover.
Next bind node/source/binary/capability and budget policy to provisioning, wire
native settlement and dispatch/fences, then verify the physical fault matrix.
Source `14ba379` adds private registry v3 provisioned node/workspace profiles:
normalized absolute root, deployed runtime-source/binary/plugin/capability/action
SHA-256s and finite request/token policy ceilings. Bindings exactly match granted
scopes; all nodes sharing a workspace agree on policy. V3 queue reads/publications
must match the registered execution_bindings map and node paths; each retained
claim pins its owner's profile digest as immutable execution_binding_sha256.
A caller cannot raise snapshot ceilings above registered policy, use an opaque
blob or self-declare a weaker profile. Changed registry profiles/downgrades refuse
against sealed readiness, with no counter/state reset. V3 registry256 KiB and
readiness version4/512 KiB support >64 KiB configurations; legacy v2 keeps16 KiB
registry/readiness3. Native binding7 controls pass (large registry bootstrap/reopen,
legacy v2 size refusal, forged profiles/paths/budgets, missing/wrong claim digest,
registry change/downgrade and takeover preserving old binding). Existing aggregate50
passes; the additional v2-size test was added after its collection and is covered
by the final focused7. Full serial312/8ignored, Minimum75, Full bins build and
strict Clippy pass. See native-provisioned-binding-development-1.json for exact
source/test provenance. Pinned offline Linux Full build and lease tests8 pass in
30.196 seconds; owned container cleanup is confirmed. These compile the binding
code but do not run its Python controls on Linux. Prior parallel Full workspace-lock
failure remains open. This constrains authenticated declarations, not physical
attestation: local canonical path/file/source/plugin/capability/action manifests
and task inputs still need verification immediately before executor dispatch.
Daemon/executor/client-key workspace isolation and remote effect fences remain
unwired; registry v2 is insufficient for enabling physical remote execution.
Source `6f1d7ea` adds private client config v2 local_binding(workspace_id/profile).
Before initialization/every request, canonical declared workspace must match its
actual directory, state/workspace must be disjoint, and config/SSH executable/
identity/pins/node key/installed hrns file must resolve outside the job workspace.
The installed hrns file must be owned/trusted, executable, one-link, <=64 MiB and
match the profile binary SHA-256 under streaming size/mtime/ctime checks. This is
an installed-file preflight, not loaded-image/hardware attestation. Invalid
placement/digest refuses before state creation, counter spending or SSH. Request
workspace and publication/returned snapshot local profiles must match the checked
private binding; bad received profile stays issued rather than returned.
Native aggregate59 (including eight new local controls) passes; Full serial312/
8ignored, Minimum75, Full bins build and strict Clippy pass. The first seven new
tests stopped in fixture setup due to a missing helper alias; the log is retained,
helper restored, then seven passed and final eight passed with the full aggregate.
Positive v3-registry/client-v2 enqueue→claim→read uses an actual canonical temp
workspace, copied installed binary and explicit synthetic SSH/credentials. This
is one-host native preflight, not real SSH/physical takeover. See
native-local-binding-development-1.json for provenance. Pinned offline Linux Full
build and lease tests8 pass in30.22 seconds, with owned container cleanup confirmed.
These compile preflight but do not run the new Python controls on Linux.
Still required: actual runtime-source/plugin/capability/action manifests and active
configuration, task input hashes/restoration, workspace descriptor pinning through
dispatch, executor generation fences and native settlement/daemon connection.
Legacy client v1 remains unchanged and is insufficient for the physical path.
Prior parallel Full workspace-lock failure remains open.
Source `5de1738` adds declared-input preflight for private client-v2 owned
running publications with general bindings or typed pipeline/harness/repair starts.
One fresh authenticated queue_read distinguishes a queued→running claim from an
identical already-running invocation and must match expected revision. It consumes
an observation counter; changed/missing/symlink/hardlink inputs or typed snapshot/
nested-input hash mismatch refuse before the intended claim publication. Existing
running invocations can still publish stop/status after their own input writes.
This never authorizes another dispatch. General input hashing is shared with the
local daemon using the existing confined single-link receipt and schema bounds;
client reads are capped at4 MiB per file/snapshot. No completeness/restoration or
workflow semantic validity is inferred from matching declared hashes.
Focused new controls3 and final native aggregate63 pass, including the existing
real daemon control proving general-input refusal before model/write. Full serial312/
8ignored, Minimum75, Full bins build and strict Clippy pass. See
native-claim-input-development-1.json for exact source/test evidence. Pinned
offline Linux Full build and lease tests8 pass in29.047 seconds; owned container
cleanup is confirmed. These compile the preflight but do not run new Python
input controls on Linux.
Workspace descriptor lifetime ends after hashing; dispatch still needs its own
pinned descriptor and input revalidation, restored input sets, active runtime
manifests/capabilities, private recovery handoff, executor fences and daemon
connection. Prior parallel Full workspace-lock failure and Full v1 acceptance
remain open. No real inference or publication push was attempted.
Source `faf8c3c` retains the client-v2 workspace Confined descriptor through the
whole command and includes its device/inode pair in the private fingerprint.
A later CLI opening another directory at the same literal root cannot reuse old
state. Canonical path→descriptor identity is checked around init, invocation,
counter issue/transport and returned state. Declared input hashing uses this same
retained descriptor rather than reopening after the authenticated observation.
A new Full unit proves a pinned file view stays on the original directory after
path replacement, refuses the new path, then recognizes the restored original.
Three native controls cover inter-request replacement (no counter/SSH), a swap
while observation succeeds (issued read/no claim), and already-applied publication
followed by swap (issued/unknown until original-root restoration and fresh lookup;
authority revision remains2). Existing running/input-write/stop behavior remains
covered. Focused unit1, native aggregate66 (including three new process controls),
Full serial313/8ignored, Minimum75, Full bins build and strict Clippy pass.
Pinned offline Linux Full build and the new directory-identity unit1 pass in
30.004 seconds, with owned container cleanup confirmed. Python process controls
remain host-only. See native-workspace-pin-development-1.json and
native-workspace-pin-linux-development-1.json for exact provenance.
V1 fingerprint stays unchanged; old v2 fingerprints require explicit migration,
not counter reset. Device/inode is a local filesystem guard, not loaded-image or
hardware attestation or an eternal ID across recreated filesystems. Late change
may be detected after remote commit; preserve obligations/unknown status rather
than erase it. File contents are not frozen. The real executor must retain its
own descriptor across dispatch, revalidate inputs/configuration and enforce remote
generation fences; daemon/source manifest/physical acceptance remain open.
Prior parallel Full workspace-lock failure is still retained separately.
Source `9dc1aaf` adds private client config v3 local_binding.materials. Canonical
strict source/plugin manifests pin indexed package bytes (<=1024 names,4 MiB/file,
64 MiB/package,256 KiB manifest). Capability/action documents are canonical JSON
objects <=1 MiB matching profile hashes. Packages/documents stay outside mutable
workspace/state; private metadata satisfies owner/mode/link checks. Retained
confined package descriptors and verified readers refuse changed/missing/symlink/
hardlink members. Pre/post transport checks reread manifests/docs and package files;
package identities join private fingerprints, refusing identical-byte directory
replacement with old state. A material change after applied publication stays
issued/unknown; restored bytes permit a fresh lookup without another commit.
New material controls6 and final native aggregate72 pass. Full serial313/8ignored,
Minimum75, Full bins build and strict Clippy pass. Initial build's unused Read
import and Clippy's manual-range-pattern refusal are retained and corrected before
final gates. V1/v2 behavior remains covered; v3 is an explicit opt-in configuration,
not an automatic counter/fingerprint migration. See native-material-development-1.json
for source/test evidence. Pinned offline Linux Full build and verified-reader/copy
unit1 pass in27.192 seconds, with owned container cleanup confirmed. New material
process controls remain host-only.
This verifies indexed deployment files and JSON declarations, not complete source
selection, binary/build provenance or active engine adoption. Runtime source hash
here means canonical file-manifest hash, not raw archive hash. The installer must
bind it to build provenance; daemon must load indexed code via verified bytes and
compare actual native capability/action configuration/catalog with verified docs.
Physical dispatch must require v3 rather than falling back to v1/v2.
No model/provider inference, active account authorization, physical takeover or
remote daemon dispatch was enabled. Those and P7 topology/currency limits remain
open, as does the earlier parallel Full workspace-lock failure.
Source `cbfcee4` connects ordered external-plugin receipts to the actual Full
Runtime through parent-only Config.plugin_bindings. Exact selected count/order/
canonical paths and byte/hash receipts are verified before any Lua initializer;
all UTF-8 text bytes are retained and loaded directly, so an earlier initializer
cannot replace the later file and make Rust reopen unverified code. Existing
256 KiB/plugin bound and cancellation apply; at most256 receipt rows. Wrong later
pins refuse before earlier plugin writes or workspace state creation. Linked,
changed, reordered, extra/duplicate selection and malformed receipts refuse.
Null/unset keeps legacy lazy loading; non-Full config rejects this JSON option.
Lua/model/delegated-child Config.to_json omits the metadata. Trusted broker worker
JSON retains it via Config.broker_worker_json, with an actual reload roundtrip
unit proving preservation/nondisclosure. The first new unit failed compilation
by using Args::default (not implemented); parse_from corrected it before gates.
Native Runtime controls5 and final aggregate77 pass. Full serial314/8ignored,
Minimum75, Full bins build and strict Clippy pass. --list-tools/empty fixtures
exercise real initialization without model calls. See
native-runtime-plugin-pin-development-1.json for source/test provenance. Pinned
offline Linux Full build and parent-worker reload unit1 pass in27.868 seconds,
with owned container cleanup confirmed. New Runtime process controls remain
host-only.
This Runtime hook is not yet automatically derived from registered client-v3
Materials; active capability/action comparison and other Lua entrypoints/overrides
still require integration. The subsequent queued-initializer checkpoint below
closes the deferred local claim binding; source integrity is not authorization.
Actual broker auth/model inference and physical remote dispatch were not exercised.
Prior parallel Full workspace-lock failure remains open.
Source `48d0242` makes the daemon use Runtime::new_queued, which receives its actual queue claim
and optional local LeaseFence before construction. Checks run at entry, after
plugin receipt reads, before Lua initialization, and before constructor success;
all existing guarded host closures capture the seeded context. Pipeline/harness
record/intent callbacks are installed before Lua. Deferred binding remains only
in tests for legacy controls; there is no production post-init binding API.
The new unit queued_initializer_is_fenced_before_and_during_plugin_loading
compares four conditions: live initialization; grant released before startup;
grant released during an initializer; and unbound control. The mid-init case
uses a real local coordinator with no cancellation watcher, leaves the queue
claim live and checks the exact lease error. Write/exec effects after release
are absent; both occur in the unbound control. Empty fixtures prevent inference.
The test does not prove rollback or atomic check-to-effect fencing. Existing
delegated/remote execution gaps remain, along with physical two-host acceptance,
client-v3 Materials→actual Config/catalog adoption and whole-topology limits.
See native-runtime-initializer-fence-development-1.json for gates and provenance.
Host Full serial315/8ignored, Minimum75, final focused unit1, Full bins build
and strict Clippy pass. The native33 run had31 passes,1 failure and1 skip
(the Docker-image condition was not supplied). The failed two-crash budget
control expected one wake to acquire a still-live killed-owner grant; it now
observes the actual coordinator deadline and waits for natural expiry before
testing the unchanged budget condition. Source `a711315` contains this driver
fix and gives Linux libtest its required same-source normal executable helper.
The first Linux build passed but its unit failed in the unbound exec control
because that helper was omitted. Both original failures remain in evidence;
corrected focused runs and cleanup results are recorded separately.
The corrected host crash-budget case passes1. Linux reports1–3 all retain a
failed unit; builds succeed and owned containers are removed. After supplying
the helper, unbound exec still produces no marker. Source `962ba80` strengthens
that control to assert exit_code0 and retain stderr: Linux refuses rootless
task namespace creation with EPERM inside this pinned, capability-restricted
build container. Live/pre-released/mid-initializer lease conditions finish
before that last control fails, but the whole Linux unit is not a pass. Do not
weaken sandbox authority to improve this result; run the complete differential
on an authorized Linux host/executor with the required isolation capability.
Final host focused1, bins build and strict Clippy pass after this diagnostic
assertion. Full315/Minimum75 predate only test-assertion/driver strengthening;
the production Rust code is unchanged. Remote Material/config adoption and
physical/resource gates remain open; Full v1 and the active goal are unfinished.
Subsequent physical Linux check: source `9684dc4` was exported as an ordinary
Full binary and libtest from the same pinned offline build, then both SHA256s
were verified on rpi-zero2-01 before execution. Exact initializer differential
unit1 passed in1.67 seconds (59.297 seconds including transfers/cleanup). The
live, pre-released, mid-initializer release and positive unbound write/exec
conditions all ran on the real aarch64 host. Owned remote inputs/scratch were
removed after exit0; the export container was also removed. No packages,
services, swap/governor or real credentials were changed; no inference ran.
See native-runtime-initializer-fence-pi-control-1.{json,log} and its retained
driver, plus native-runtime-initializer-fence-linux-export-1.json. The export
itself is compilation-only, not a test pass. Prior restricted-container Linux
unit failures remain unchanged; this one physical unit supplies their missing
positive-exec differential without relaxing isolation. It does not establish
two-host ownership, whole-topology limits or Full v1 acceptance. Next product
work remains verified Materials→actual Runtime Config/plugin/catalog adoption.
Source `9bad9a3` connects the plugin portion to actual Runtime. Parent-only
Config.deployment_client is exactly {root,config}, both canonical absolute paths
to initialized private v3 client state/config. The existing local installed-file
profile and Materials validation run, readiness/fingerprint/current state must
match, workspace must be this job root, and issued transport state refuses.
No SSH request/counter is sent or spent. Only retained workspace/material
descriptors survive into initialization; the loaded transport credentials are
dropped before Lua. This is local code adoption, not remote grant authorization.
Selected plugins must be indexed in the verified package, with no duplicate
canonical member and <=256 members/256 KiB each. UTF-8 source strings are all
captured before Lua and loaded in selected order. All Materials and retained
workspace/package identity are rechecked before constructor success. A changed
package at that point rejects success; it does not roll back earlier effects.
The reference is omitted from Config.to_json (Lua/model/delegated child), but
trusted broker_worker_json retains it. Parent policy identity includes non-null
deployment_client and plugin_bindings, so changed private code policy cannot
reuse an earlier parent submission identity. Defaults keep their previous hash.
Other explicit receipt arrays, lua_dir and live-plugin override are refused in
this mode. Custom operator workflows remain refused; the exact bundled initial
workflow is allowed, including daemon auto-preparation. An initial actual daemon
test failed because the blanket flow override refusal stopped that automatic
default. The corrected seven-condition Runtime suite passes, including actual
daemon/worker reload, no disclosure/transport, selected order, bad later member,
unindexed/duplicate/wrong-root selection, old/missing/issued client and mutable
second-plugin barrier. The latter executes retained good bytes then refuses
constructor success when revalidation finds changed material.
Host Full serial316/8ignored, Minimum75, Full bins build and strict Clippy pass.
Initial native17 (six new plus11 existing material/receipt controls) passed;
subsequent actual daemon1 failed then corrected new suite7 passed. All original
logs are in native-runtime-deployment-development-1.json. Linux build/focused
policy-identity unit1 passed in29.095 seconds including build/container cleanup;
see native-runtime-deployment-linux-development-1.json. Process controls here
are host-only.
Source manifest completeness/build provenance/loaded-image identity, actual
capability/action catalog comparison, registered selection order/subset,
custom workflow/delegated adoption and remote dispatch remain open. In
particular hash-verified capability/action documents do not restrict actual
tools yet. Physical remote dispatch must not use this hook as a complete
adapter or fall back to v1/v2. No real inference, real account or physical
takeover was enabled; Full v1 and the active goal remain unfinished.
Source `90b9c43` adds startup policy comparison to that consumer. Capability
documents are exactly {version:1,native,plugins,tools}; native equals the actual
preset/extensions, read_only/allow_exec, executor and inference socket/stdio
fields, parent/artifact stdio, Docker/SSH policy, candidate validator path and
tool-only/image mode. Selected package-relative plugin members must match the
registered document's exact order/subset before storage or Lua initialization.
The actual post-initialization hrns.catalog() must equal the declared tools
before constructor success. Legacy arbitrary documents remain accepted only by
the byte-checking client; the Runtime consumer refuses them.
Action documents equal {version:1,policy_sha256,catalog}, using the loaded
broker's canonical configuration fingerprint and actual Broker.catalog(). No
configured broker means null fingerprint and empty actions. The fingerprint
covers private policy details absent from the public catalog but not secret
values. Comparison runs before plugin initialization and sends no HTTPS request.
Existing secret_broker schema/calibration functions are unchanged; only the
deployment identity getter was added. The reserved unknown-history task was
not repaired or attempted.
An admission Cell stays false through catalog/material/final queue checks;
native complete/decide, supervisor dispatch and candidate validation refuse
while initialization is unverified. The actual daemon fixture confirms normal
model processing works after the gate opens. Plain authorized initializer writes
still happen before a tools mismatch can reject constructor success; no rollback
or absence of all initializer effects is claimed.
Final native suite12 passes, Full serial316/8ignored, Minimum75, Full bins build
and strict Clippy pass. Initial native7 retained3 fixture failures because the
declared allow_exec was false although the product default is true. Corrected
native11 retained1 failure because an explicit retry list without login is an
invalid broker policy. A valid unused synthetic secret then changed the private
policy fingerprint without changing the public action catalog, and focused1
passed. Those failures are retained, followed by the final12 pass. No real
credential/model or network action was used. Linux build/catalog unit scope is
recorded in native-runtime-active-policy-development-1.json with paired report.
Pinned offline Linux Full build and existing catalog-discovery unit1 passed in
27.023 seconds with owned container removal confirmed. The new v3 process suite
remains host-only; no Linux v3 process or two-host acceptance is claimed.
The new comparison covers startup projection and catalog only. Later dynamic
registry/catalog/request-schema changes, numeric/provider/model-option and
whole-topology/currency bounds, target/loaded-image attestation, custom workflow,
delegated/remote adoption and two-host faults remain required. Do not enable
remote takeover from this local startup check. Goal/Full v1 remain open.
Source `d6d3c11` continues immutable tool contracts after initialization.
src/deployment_tools.rs validates admitted function definitions (<=1024), exact
schemas, duplicate-free subsets and forced function choices that are both
admitted and advertised. Capability document v2 adds initial_tools: tools equals
the full registered definitions at startup, initial_tools is an admitted subset
equal to the initial catalog. Version1 keeps its previous shape/startup meaning
and uses that tools set as its later allowance; no silent document expansion.
Native complete/decide recheck the current catalog; v2 checks actual registry
tables before and after catalog callbacks, rather than trusting hrns.schemas.
Complete checks an owned JSON request snapshot before Provider spends a call.
The claim is checked again after callbacks. A guarded reentry flag blocks nested
model calls from catalog hooks. Runtime.tools also validates after admission,
covering external tool-server metadata publication, not only native inference.
Bundled core calls native check_tool after before_tool hooks and immediately
before the selected run function. It checks the selected actual schema and v2
registry without another catalog callback in that dispatch gap. Direct native
authority remains separate; these schema checks do not attest Lua function
bodies or isolate hostile privileged Lua that replaces the dispatcher or calls
permitted native effects directly.
Eight new dynamic cases plus12 existing controls passed as native20. The final
post-catalog registry recheck was then added and all nine dynamic cases passed
on the final source: narrowing/reordering, registered tool reveal after a hidden
initial menu, request injection, duplicate schema, forced unknown choice,
before_request registry change, before_tool definition change, nested catalog
inference and mutation during catalog callback. A before_tool change makes no
target file and also blocks the next model request. All attempts are offline
fixtures with synthetic client keys, no SSH/provider/HTTPS calls.
Initial native17 retained1 assertion failure because the test expected normal
exit after dispatch rejection, but the next model correctly rejected the stale
registry. Corrected dynamic8 retained1 fixture-name failure (files is not a
registered Minimum tool); the test now checks reverse write/read order. Those
failures, native20 pass and final dynamic9 pass remain separately recorded in
native-runtime-dynamic-policy-development-1.json. Final Full serial316/8ignored,
Minimum75, Full bins build and strict Clippy pass. Pinned offline Linux Full
build/catalog-discovery unit1 passed in27.696 seconds with owned container
removal. New deployed process cases remain host-only.
Document clarification `59a9cf3` records a concrete remaining P7 concern: row
count alone does not bound Rust-side expansion of pathological/shared Lua
subtrees during serialization. Bounded conversion work/memory, provider/model
options, numeric/currency/global topology, custom workflow, independent remote/
delegated adoption and two-host faults remain open. No real inference or remote
takeover is enabled; Full v1/the goal remain unachieved.
Source `26e6c99` bounds generic Lua→JSON conversion with src/lua_json.rs.
Budget charges before Rust copying/expansion: depth64,65,536 traversal/entry
nodes and encoded JSON byte ceilings. Every occurrence of an aliased subtree
consumes budget; active cycles, executable/nonfinite data, non-array metatables
and sparse/mixed arrays refuse. Raw Lua string length is checked before UTF-8
scanning and copying; escape accounting matches compact JSON, including keys,
commas and numeric/null values. Dense integer arrays/tagged empty arrays retain
their shape. This bounds output/work rather than claiming exact heap/RSS bytes.
All generic Runtime JSON conversions, model snapshots, encode, artifact/queue/
repair inputs, save/event/delegate paths and trial/workflow/harness/fleet/daemon
policy encoders use this path. General cap8 MiB; Runtime encode cap is twice
max(file_bytes,context_bytes+64 KiB), capped8 MiB. Model input allows context+
64 KiB+8 KiB options headroom, before Provider's unchanged post-options checks.
Catalog/single-schema cap1 MiB; all registry rows share one aggregate budget.
Command and inspection argv parse raw Lua strings with128 entries/32 KiB before
copying, queued inputs64 entries/32 KiB. Trial fixtures are preflighted before
typed String duplication. Existing live migration copy bounds stay unchanged.
Three unit controls cover exact encoded-byte edges/Unicode/control escapes,
cycles/alias expansion/depth/nodes/executable/metatable refusal and raw string
vector entry/byte limits. Native aggregate24 (three new plus21 existing) passed;
after typed string hardening all four new native controls passed, including a
100,000-entry shared long-string argv refused before duplication and an ordinary
request succeeding afterwards. The shared registry/model/encode tests use tiny
Lua graphs whose expanded output would be huge; no old unbounded binary is run.
Full serial319/8ignored, Minimum78, Full bins build and strict Clippy pass. Source
and all original compiler/test findings are in native-bounded-lua-json-development-1.json:
missing LuaSerdeExt import; node test hit its smaller byte ceiling first; owned
trial Lua needed an explicit borrow; deprecated String alias replaced by LuaString.
Pinned offline Linux Full build and converter units3 passed in29.235 seconds,
with owned container cleanup confirmed. Actual Runtime amplification/vector
process controls remain host-only. No real model/credential/network action ran.
This closes these Lua→Rust expansion paths, not all P7 memory enforcement.
JSON text decode/node allocation, remaining typed/native buffers, numeric/
provider/model-option, whole-process/topology/currency and hard workspace quota
controls remain open, as do custom workflow, delegated/remote adoption and
two-host/real-account/real-model acceptance. Next concrete memory work is bounded
JSON text decoding before constructing its Rust tree. Full v1/goal remain open.
P7 audit confirms native task workspace is a writable bind (no hard aggregate
byte/inode quota), while Docker has separate bounded tmpfs/per-container controls.
Read-only Pi inspection found uid1000's current session cgroup readonly, but its
user@1000.service delegation has writable procs/subtree and enabled cpu/pids;
memory is not delegated there. No host settings changed. Existing delegation can
support scoped cpu/pids work; memory/storage and whole-topology gates remain open.
Tool help and both recipe books now document the explicit native step. Real
disk-full and all send/receipt boundaries, other capability owner-loss controls,
broader P1/P2 fault gates and P4–P7 remain open. Next audit those fault gates against
existing tests and implement missing product behavior; do not replace the whole
matrix with these S3 cases. No new inference or push was attempted; unchanged
publication and fee-basis blockers below remain.

The plan goal remains active. P0 has acceptance classification, progress-feedback
observations and the effect-entry audit; campaign integration and frozen acceptance
snapshots remain open. P1 retains scalar progress across resume, binds edited-file
receipts to direct/embedded checks and Lua syntax, detects later source changes,
and has process restart/compaction controls. It is not independently accepted.
P2 now passes typed delivery metadata, persists/deduplicates receipt with session,
restores hop limits, and reconnects native TUI task budget grants across restarts
and session switches. The broker supports separate durable `--budget-dir` storage.
An accepted interrupted task can auto-resume once per TUI/session startup using
saved state and its existing grant. Recorded user stop, budget terminal stop and
8-hop exhaustion suppress recovery; external unverified brokers cannot auto-resume.
The SIGKILL process control verifies one applied effect and an unknown tool result
without replay. These are scripted controls, not live-model or real-account proof.
P0 acceptance freezing, remaining P1/P2 fault/retention gates and P3–P7 remain open.
Do not launch a frozen model run without its separate committed/pushed plan.
P3 has native HTTPS action receipts, bounded unknown-operation history and stable
journal/operation IDs; reconciliation and integrated acceptance remain open.
P0 isolated offline source-build preflight found a real Cargo hardlink archive
incompatibility. It now materializes bounded prior regular-file targets without
creating host links; symlinks remain refused. Explicit Docker memory can reach
2048 MiB (default remains 512). Preflight-8's complete source passed offline check;
build writeback was refused. Preflight-9 identified the 25.4 MB compiled binary
exceeding an internal 16 MiB file limit. Docker staging now streams files within
the existing aggregate bound (default64 MiB, explicit max1024 MiB), including
verified hardlink copies without whole-file allocation. The explicit workspace
ceiling is now 1024 MiB (default remains64): Git metadata took the original build
over512 MiB. Full302 passed (8 ignored), Minimum74, host Full bins built.
Preflight-11 passed Git-inclusive build; preflight-12 passed six relevant Rust tests
under1024 MiB workspace/2048 MiB memory/600 seconds. Independent fresh-source build
also passed; its binary hash matches the previously graded baseline.
All those preflight/grader handles are terminal. The container grader has
per-case unprivileged identities and synthetic accept/reject/output-forgery
controls. The real Linux binary baseline accepted the two valid journals and
failed to reject five malformed ones, as expected for the unfixed public task.
The runner now observes candidate changes through a private initial Git copy,
not candidate-controlled config. Its13 tests pass, including callback and actual
Docker controls; candidate source snapshot controls also pass. TUI Git observations
cannot spawn clean filters: host controls pass, and Linux compilation plus all three
Git observation controls pass on the Git-equipped pinned image. The first Linux
test failed because the earlier image lacked Git; its failure is preserved. Root Git views and required filters may be
unavailable rather than execute repository callbacks.
Parent Docker control now uses a fixed-program client rather than a task Workspace;
normal control, transfers and browser attach share the same cleared environment
builder. Nine real native executor controls and three native TUI execution controls
pass after this separation. This does not sandbox task host execution.
Task root selection now refuses overlap with managed auth/control/UI roots under
both effective-user home and invocation HOME, including canonical symlink aliases
and missing managed descendants. CLI/TUI/Runtime/Storage and Docker staging check
before creating state or copying source. Selection controls3 and existing native
executor/TUI controls11 pass. This check does not restrict host subprocess access.
**The cross-platform credential gate remains open.** The original unconfined
same-user0600 synthetic-file leak is preserved. Local task exec now applies a
macOS workspace profile; four native controls pass file/IPC/process-environment
refusal, descendants, cleanup and a minimal offline Rust build/run. Nineteen native
combined controls and Full302/Minimum74/strict Clippy pass. Linux rootless
native execution now passes five Pi controls in both Full and Minimum on kernel
6.18.50+rpt-rpi-v8 aarch64. Private files/state/env/injected FD, socket denial,
zero capabilities/NNP, detached timeout and worker hard-kill cleanup are verified.
Linux Minimum build/tests75 and Full build/filter-control1 pass. Current host
Full302/Minimum74/native19/strict Clippy pass. Linux requires an existing private
.hrns anchor; no-state ephemeral/scoped native exec compatibility remains open.
Linux Full unit exec now selects a normal helper only in cfg(test); production
still self-execs. Final split-environment results are recorded below. Complete private-realm/FD coverage,
other platforms and whole-tree resource/recovery gates remain open. The separate source72dc679 Linux
Full build and root-selection tests2 passed in550.031 seconds; that report predates
the new task backend and does not certify it. No real credentials were read.
**Publication currently unavailable:** commit66f6f7e and subsequent Linux work
(including source8b6fdac) are local only. SSH push failed publickey, logged-in gh's HTTPS
credential route returned invalid username/token, and connected GitHub get_repo
returned404 for qmu/hrns. Last confirmed upstream head is72dc679. User was asked
to restore authentication/access or provide a moved URL. Keep all local commits;
do not repeatedly retry unchanged authentication. Independent local development
can continue. Any real-model plan still requires a successful commit/push first.
Native parent OAuth refresh succeeded, but the inference fee basis is pending
user clarification before cost registration. No model inference has started for
this calibration. Do not fix the reserved schema task by hand before its attempt.
See the log for preserved failures and metadata corrections.


### P7 JSON decode construction bounds (2026-10-31)

Sources `63d7b9f` and `becb3fa` add allocation-free JSON text preflight before
native tree construction: depth64,65,536 charged nodes and existing byte limits
(global maximum8 MiB). Quoted strings and escapes are skipped without copying;
serde still validates syntax and UTF-8. Duplicate Runtime keys retain last-wins
semantics, but every occurrence consumes budget. The strict control parser keeps
its duplicate-key and per-collection limits.

Runtime/trial/validator decoders, provider and executor replies, broker/socket
replies, task/config/fixture input and storage/coordinator records use preflight.
Storage/event/control writers check serialized shape before publication; local
queue records use their strict reader before replacement and before archive
receipts. Authority queue wrappers already had the whole-record check. Rejected
writes preserve the readable prior state. Remaining direct TUI/report/history
readers and typed/native/library allocations still need audit.

Host Full serial323/8ignored, Minimum81, control52, Standard and native-control
builds, Full bins and strict Clippy passed. Native28 covers codec10 plus RPC/queue18;
after local queue hardening native13 covers codec10 and daemon policy/queue3.
The final archive-side-effect assertion passed separately after the323-test run,
followed by final Full build and Clippy. Loopback HTTP tests make one synthetic
request each, with no retry or real inference. Pinned offline Linux Full build
and preflight unit1 passed with owned-container cleanup confirmed. Linux did not
run the Runtime process controls. Evidence: native-bounded-json-decode-development-1.json
and native-bounded-json-decode-linux-development-1.json.

These are per-decode work/tree bounds, not exact RSS or aggregate topology limits.
Provider/model-option binding, global currency/resource enforcement, hard workspace
quotas, remote adoption and physical/two-host/real-account/live-model acceptance
remain open. GitHub push authentication and inference fee basis remain unresolved;
no real-model evaluation is authorized until the frozen plan is committed and
successfully pushed and its cost gate is settled. Full v1/the goal remain open.


### P7 display, history and worker decode follow-up (2026-10-31)

Source `9c26c3e` connects the common JSON preflight to TUI report/recovery
hints, saved session/history/search/tool details, run-state/usage/watch recovery,
nested tool receipts and live stdout, Web event paging and delegated worker
frames. Existing byte/frame/page limits remain. Optional display readers skip
invalid events; strict watch/state readers refuse them. Web counts refused trees
as malformed and advances offsets so later ordinary events remain readable.

A new unit uses an externally modified sub-byte-limit log to verify the wide
record is skipped, later valid history remains, strict watch restoration refuses,
and pipeline summary refuses. Full serial324/8ignored, Minimum81, Full bins,
strict Clippy and actual PTY4 pass. Original Web suite22 had21 passes/1failure:
the existing no-flow test expected completed for ordinary text although core.lua
explicitly emits answered without an explicit finish. The expectation was
corrected to preserve that truthful distinction; focused corrected test plus
new actual HTTP paging/refusal test both pass. The original failed result stays
in native-json-surfaces-development-1.json. No frozen model evaluation changed,
no real inference ran, and no Linux/Pi/two-host process scope is claimed here.

Per-record construction is bounded; aggregate page/session/topology allocations,
remaining JSON/typed/native/library paths, provider/model options, hard workspace
quotas and physical/live acceptance remain open. The original Full v1 goal stays
active and unachieved. Next audit should distinguish native-generated/typed/test
JSON parsers from external readers, then close provider option/capability binding
and whole-topology enforcement; do not infer completion from these local gates.


### P7 native model request authority (2026-10-31)

Source `14bfc78` closes a direct-HTTP merge gap: Config model_options can no
longer override checked tool_choice, inject legacy functions/function_call,
add n/best_of multiplicity or an alternate max_output_tokens limit. Existing
model/messages/tools/stream/max_tokens/max_completion_tokens exclusions remain.
Provider refuses raw model/stream/output/effort controls, n/best_of and legacy
tool controls on every route, before request counters or fixture consumption.
Routing/output/effort changes must use the existing validated options ceilings;
ordinary configured provider options remain available.

Two new units cover each refused field, zero budget/fixture consumption and a
subsequent ordinary call. Actual loopback HTTP3 covers startup option refusal,
raw Lua hook injection refusal with zero wire requests, and one allowed options
request whose selected model/output/temperature/stream fields are inspected.
No real model or credentials are used. Full serial326/8ignored passed before
the last alternate output-key exclusion; Minimum83 includes that exclusion.
Final Full bins build, focused config unit1, strict Clippy and loopback HTTP3
pass on final source. The initial strict Clippy failed field-reassign-with-default
in the new test; fixed with a struct initializer. Original failure retained in
native-model-request-authority-development-1.json, without suppressing the lint.

This closes these request override paths; it does not bind provider/model/effort/
numeric ceilings into the deployed capability document, enforce global currency,
or validate physical/two-host/live-account/live-model acceptance. Those gates,
hard whole-workspace quotas and aggregate resource bounds remain open. The
complete original goal remains active and unachieved.


### P7 version3 deployment execution-policy binding (2026-10-31)

Source `90ee6b0` adds capability document v3: v2 registry/initial-menu semantics
plus required execution policy. It exactly matches Config.to_json(), raw
inference model/base_url/max_tokens_parameter/model_options/elastic, daemon
request/token grants and a digest of the private parent artifact grant. Existing
native fields still bind transport switches/endpoints. Comparison runs before
storage/Lua initialization; changes in either direction require matching new
enrollment. V1/v2 retain their narrower contracts and are insufficient for
future physical dispatch; the future adapter must require v3 or stronger.
V3 rejects local fixtures including list-tools because later catalog callbacks
can invoke inference. Offline list-tools without a fixture remains supported.

Initial native5 passed; the missing-execution test was then strengthened to
actually enroll the malformed document (rather than only tamper its hash).
Compatibility22 (that focused case plus old Runtime/dynamic cases) passed.
Full serial326/8ignored and Minimum83 passed before the final fixture guard
hardening/range style fix. Final Full bins build, strict Clippy and native5 pass
on final production source. Additional current-test controls2 prove one actual
loopback synthetic request reaches the bound model/output limit and both normal
inference/list-tools reject local fixtures. No real model/account credentials
or coordinator transport are used. Initial Clippy and intermediate final Clippy
both failed manual_range_patterns; corrected the version pattern to1..=3, with
both original diagnostics retained in native-deployment-execution-development-1.json.

This proves startup policy identity and existing tool-registry continuity, not
hard enforcement of every Lua threshold, provider model/usage attestation,
pricing, aggregate OS/cgroup limits, parent enrollment usability, independent
remote adoption, or physical/two-host/real-account/live-model acceptance. Those
requirements remain open; Full v1/the complete original goal remain unachieved.


### P7 decision-route authority and native budget scopes (2026-10-31)

Source `ba31546` rejects chat tools/tool_choice, legacy functions/function_call,
stream, n/best_of, output/effort overrides and options on the separate decision
route before consuming a decision call, tokens or fixture response. The model
still must resolve through the parent's native decision endpoint grant. Existing
state/questions/application data and measured/estimated usage settlement remain.
A new unit exercises all13 reserved keys including null, then a valid call.

Actual Lua/native process controls check all13 refusals preserve the allowance
and next response, and that changing host.config cannot enlarge native request
or token budgets. Native aggregate8 (new2 plus existing daemon settlement5 and
overshoot1) passed, then the additional token-threshold control1 passed. Full
serial327/8ignored, Minimum84, Full bins build and strict Clippy pass on final
production source. Focused decision units5 pass. No failures occurred in these
checks; evidence is native-decision-authority-development-1.json. No real model,
account credentials or external decision endpoint was contacted; fixtures only.

The initial tool-limit audit distinguished Lua max_turns/per-response
max_tool_calls policy from native provider/command/Lua allocator/instruction
bounds. Their config pin is not a hard native quota on arbitrary selected Lua.
This checkpoint does not change that meaning or establish whole-topology/currency
limits. Main-model receipt accounting still needs audit for contradictory total/
component usage. Global OS/cgroup/workspace quotas, parent enrollment and remote
adoption, physical two-host and real-account/live-model acceptance remain open;
the full original goal stays active and unachieved.


### P7 conservative main-model usage and uncertain obligations (2026-10-31)

Source `c8e6101` charges ordinary completion usage at the maximum reported total/
input-output lower bound, supporting both input_tokens/output_tokens and Chat
prompt_tokens/completion_tokens. Complete consistent pairs can supply measured
usage without total_tokens. Alias/total contradictions, invalid counts or counter
conversion/sum overflow mark the receipt estimated, disable measured-input
reserve and withhold measured queue refunds. Missing complete counts keep the
byte heuristic, floored by known components. Cached/reasoning detail subsets are
not double counted. Raw provider usage is retained unchanged.

Local queue settlement now extends a native accounted overshoot even when usage
is estimated/incomplete. It records accounted_tokens separately, leaves measured_tokens
null and does not add uncertain counts to settled_tokens. Smaller uncertain
usage never refunds the reservation. A unit covers one-shot settlement and these
ledger invariants; actual daemon controls prove retained4000/5000 obligations,
zero refunds, pending next job and persistence after restart. Actual loopback
HTTP controls prove contradictory Chat usage stops a second request and consistent
component-only usage produces a measured input reserve. No real model/account
credentials are used. Decision usage rules are unchanged by this checkpoint.

Focused Provider15, initial Full328/8ignored, Minimum85 passed. After local queue
follow-up, final Full329/8ignored, Full bins build, strict Clippy and native9
(new4 plus daemon settlement5) passed. Earlier native8 and all logs are retained
in native-completion-usage-development-1.json; no check failures occurred. Feature
configurations ran sequentially. No Linux/Pi physical process scope is claimed.

This is conservative per-worker/local-queue accounting, not independent usage/
price attestation or a hard token/currency cap. The last call may overshoot and
unknown calls may have unreported cost. Counter-overflow recovery/exhaustion
latching across owner restarts still needs an explicit audit, alongside decision
receipt consistency, aggregate OS/cgroup/workspace quotas, remote adoption and
physical/two-host/real-account/live-model acceptance. The full original goal
remains active and unachieved.


### P7 durable accounting overflow stop (2026-10-31)

Source `e672ca3` persists a root accounting_fault on local request/token
reservation, request/token settlement or cumulative usage-counter overflow.
Counter copies publish only after checked arithmetic succeeds; overflow retains
old counters and the job's terminal result/usage, then blocks every later local
claim even when lifetime limits are unset. First fault scope is retained, budget
statuses become accounting_blocked, and usage-total overflow marks history
unknown. Non-overflow errors still propagate. Existing malformed fault records
refuse; guarded updates cannot remove/replace a saved fault. Archival keeps the
fault and can still perform housekeeping without claiming a job.

Two new unit controls cover settlement plus usage overflow, reservation overflow,
reload, no-wrap counters, non-overflow error propagation and immutable stopping
state. The initial focused run failed the attempted-null replacement assertion:
ordinary update lacked monotonic fault protection. Added the guarded-update
check; fixed focused3 (new2 plus existing unrelated overflow control) passed.
The original failure stays in native-accounting-fault-development-1.json.
Actual native10 (new overflow1 plus prior completion4/settlement5) passed; the new
control retains a huge native usage result, archives it, restarts twice and
verifies the pending worker initializer never runs. Full serial331/8ignored and
strict Clippy passed. After the final history-unknown flag/stronger assertion,
focused unit1, Full bins build, strict Clippy and actual overflow1 pass. Web script
syntax passes node --check; no new browser rendering claim. Full-only files
changed; the unchanged Minimum path was not rerun (last85).

This closes these local queue overflow-admission paths, not worker saturation
provenance, explicit reconciliation/migration of unrepresentable obligations,
privileged deletion/all-anchor loss, distributed accounting or currency limits.
Decision receipt consistency, aggregate OS/cgroup/workspace quotas, remote
adoption and physical/two-host/real-account/live-model acceptance remain open.
The original complete goal stays active and unachieved.


### P7 worker cumulative-overflow provenance and decision consistency (2026-10-31)

Source `8482c9a` checks cumulative additions for normal completion and decision
usage. On native-width overflow counters retain the maximum, cumulative
estimated provenance becomes sticky, measured-input reserve clears and a new
cumulative_token_overflow field appears on native host responses/budget/worker
usage. A valid individual receipt can remain estimated_usage=false while its
cumulative estimate flag is true. These flags do not attest provider billing.

Decision receipts now share the normal total/component/alias consistency logic,
including uncertain/malformed/overflow qualification. Their previous input-only
lower-bound estimate remains. Contradictory totals keep the conservative charge
but no longer qualify a measured refund. Development unit expectations changed
accordingly; no frozen task, grader or evaluation artifact was changed.

Provider16, Full serial332/8ignored, Minimum86, Full bins and strict Clippy pass.
Actual native12 (new decision2, strengthened overflow1, prior completion4 and
settlement5) pass: normal terminal decision return retains its token reservation,
pending work remains queued after restart, and huge combined usage persists its
estimated/overflow provenance through archival and fault-blocked restart. After
adding input/output detail to the cumulative unit fixture, focused unit1, final
Full build and strict Clippy pass. Production logic is unchanged from the broad
runs. All logs are in native-worker-token-overflow-development-1.json; no test or
compiler failures occurred. Controls use synthetic fixtures/owned loopback only;
no real provider, credentials, Pi or distributed scope is claimed.

This closes these worker cumulative-counter and decision-refund provenance paths,
not exact billing, global price/resource limits or all Lua metadata propagation.
Higher-level Lua decision logs still need qualification propagation audit. Native
width conversion, external receipt trust, explicit overflow reconciliation,
OS/cgroup/workspace quotas, remote adoption and physical/two-host/real-account/
live-model acceptance remain open. Full v1/the original complete goal remain
active and unachieved.


### P7 Lua decision and saved-event usage provenance (2026-10-31)

Source `48079d1` carries estimated_usage, estimated_total_tokens and
cumulative_token_overflow into bounded Lua decision logs and persisted assistant,
length_retry, cut_reply_discarded and oversized_reply_discarded events. Missing
qualifiers remain absent/unknown, never synthesized as false. Chat decision
records identify tokens_scope=worker_process; Clef identifies decision_call and
retains its separate native decision_tokens subtotal. Only scalar usage metadata
is copied; raw reply bodies are not added to the decision log. Existing bounded
log length and actual native budget enforcement are unchanged.

Actual native6 passes: chat estimate followed by measured main reply, contradictory
Clef receipt and normal main reply, cumulative overflow on saved assistant event,
and length discard, length retry and oversized discard qualification. Each reads
the saved JSON/event data, not only process exit. Full serial332/8ignored,
Minimum86, Full bins build and strict Clippy pass on final source. No failures
occurred. Logs/source hashes are in native-lua-usage-provenance-development-1.json.
Fixtures only; no real provider/account, browser rendering, Pi or two-host scope
is claimed. No frozen task/grader or original evaluation artifact changed.

A source audit also found that research h.agent adds response.tokens while native
complete returns a worker-cumulative value (lua/model.lua returns it unchanged).
This may prematurely consume a research child's soft token allowance, including
parent spend; it needs an actual process control and a scoped per-call/delta
contract before alteration. The native shared worker threshold remains separate.
Global OS/cgroup/currency/workspace quotas, explicit overflow reconciliation,
remote adoption and physical/two-host/real-account/live-model acceptance remain
open. Full v1/the complete original goal remain active and unachieved.


### P0/P7 research child token-interval accounting (2026-10-31)

Source `f70a0c2` fixes a reproduced parent/research integration bug: h.agent
added response.tokens even though native complete returns worker-cumulative
usage. On prior source289a694 / binary af4232d00a7a7b4c9c843a0e530b0e0734958542ae530c6e869696b62b2bbb86,
the new offline regression control observed child_requests1/child_tokens108 and
parent_requests4 instead of child3/24 and parent2. The first failed run remains
in native-research-token-scope-development-1.json, not regraded as success.

Provider budget_status now exposes worker_tokens independently of a broker's
remaining balance. Research samples its starting native counter, then checks the
interval delta at each loop boundary. This excludes prior parent/child spend and
includes accounted compaction/retry/decision-hook calls during that interval.
Missing/inexact/overflowed/below-baseline counters refuse instead of inventing a
scope. The stop event labels worker_process_delta and retains the start counter
and estimate/overflow qualifiers. It remains a Lua pre-request threshold with
possible last-call overshoot, not a new hard currency/resource grant. Native
shared worker request/token thresholds are unchanged.

Focused unit1 passed with a nonzero parent baseline. Native3 passed: corrected
3-call child, child decision-hook usage included, and native shared threshold
still denies the next request. Additional actual second-child1 passed: baselines
100 and129, each child24, final worker154. Full serial332/8ignored, Minimum86,
Full bins build and strict Clippy pass. Test driver added only the fourth case
after the first native3; it passed separately on unchanged production source.
No real model/credentials or frozen quality task/grader changed. No Pi/two-host
scope or improvement on the original failed live self-development tasks is
claimed. Those need distinct registered evaluation after push/cost gates clear.

Explicit overflow reconciliation, external usage/price trust, global OS/cgroup/
workspace/currency limits, remote independent adoption and physical/two-host/
real-account/live-model acceptance remain open. Full v1/the complete original
goal remain active and unachieved.


### P0/P7 research workflow on physical Pi (2026-10-31)

Committed source26b0e3d (product research fix f70a0c2) built offline in the pinned
Linux image: Full binary and focused research unit1 pass in29.593s, with owned
container cleanup confirmed. Immutable binary44305bdaa194221c5ccf95952e2e18b741889a15195af124ba5b2babb068bfe9
then ran the unchanged four native research controls on rpi-zero2-01/aarch64.
Driver9ac9efc checks the control sources against the build commit and verifies
the transferred binary hash. Python remains in the trusted local test parent;
Pi runs the native Full-built binary with minimum preset + subagent extension,
synthetic fixture inputs, cleared environment, nice10 and owned45s timeout.
No credentials/agent were forwarded or copied into test payloads.

All4 pass in12.497s test time /44.238s total: child24 excludes parent100,
decision-hook usage is included (child16), second child starts at129 and final
worker154, and the shared native threshold refuses the next request (expected
native exit1). Saved parent/child event data are retained in the Pi report.
The owned /var/tmp directory is removed and absence confirmed. No Pi packages,
services, cgroup delegation, swap or governor changes occurred. No real model,
account or coordinator transport ran. This checkpoint adds validation evidence,
not a new product implementation or a whole Pi Full-suite result.

An initial build command used a mistyped source SHA and failed at git archive
before Docker/test execution. Corrected to git-reported full SHA; original log
is retained and its owned empty invalid archive removed. Evidence:
native-research-token-scope-{linux,pi}-development-1.json and
native-research-token-scope-pi-interpretation-1.json.

This proves one physical host's sequential scripted research workflow, not
cross-host grant/fence takeover, TUI/Web acceptance, real-model quality or hard
whole-topology memory/currency/workspace quotas. Earlier Pi Git-dependent
failures remain unmodified. Parent enrollment usability, independent remote
adoption and physical fault/real-account/live-model gates remain open. Full v1/
the complete original goal remain active and unachieved.


### P6 native deployment enrollment document producer (2026-10-31)

Source `63423a2` adds Full --deployment-snapshot PLUGIN_ROOT. The parent mode
prints a native_deployment_snapshot_v1 bundle with actual v3 capabilities,
action identity and selected-plugin manifest. Config.deployment_native is shared
with the consumer instead of duplicating its policy schema. Runtime supplies the
actual registered definitions and initial public catalog. Each material artifact
and the combined3 MiB envelope must satisfy native JSON/structural bounds before
output. The stdout envelope is not itself a registered material file; separate
artifacts still require canonical compact private publication and registration.

Selected plugin strings are retained through a confined package descriptor before
initializers run and rechecked before output. Duplicate/overlapping selections,
fixtures, execution modes, existing code bindings and Lua/custom-flow overrides
refuse. Inference, supervisor dispatch and candidate gates remain closed through
export, including catalog callbacks; ordinary authorized initializer effects
remain possible and are not rolled back. No authority registry/client/grant or
remote takeover is created by printing metadata. A stable explicit inference
route is required for an actual runnable deployment, not an ephemeral auto broker.

Initial native4 and then compatibility32 (producer5 plus old Runtime12/execution6/
dynamic9) pass. Full serial332/8ignored, Minimum86, Full bins and strict Clippy
pass before the last combined-envelope preflight. After that final production
change, build/strict Clippy/producer5 pass; stronger guard fixtures and an actual
candidate configuration with an absent executor then pass all producer6. Native
controls enroll generated documents and adopt them without handwritten execution
projection, refuse changed config/source drift before output, retain old later
plugin bytes, bind a synthetic parent action identity without its policy path,
and prove native complete/decide/delegate/candidate calls hit the closed gate.
All logs/source hashes are in native-deployment-snapshot-development-1.json;
no test/compiler failures occurred. No real model/account credentials or real
coordinator transport ran. No Pi/physical producer validation is claimed here.

This closes manual duplication for these enrollment documents, not the complete
parent publication/provisioning workflow, source completeness/build attestation,
independent remote adoption, hard topology resource/currency/workspace quotas or
the physical two-host/fault/real-account/live-model acceptance. The complete
original Full v1 goal remains active and unachieved.


### P6 immutable private material publication (2026-10-31)

Sources33385c9/e1bdd3f add --deployment-output ABSOLUTE_PRIVATE_PARENT/GENERATION
to the existing snapshot producer. Destination privacy/canonical path/overlap/
nonexistence is checked before initializers, with the parent descriptor retained.
Canonical capabilities/actions/plugin-manifest plus a path/hash publication receipt
are written0600 under an owned0700 sibling stage. Files and stage sync precede
source/parent/cancellation checks and an exclusive directory rename; parent sync
precedes success. No existing generation is replaced. Before-commit failure
cleans only the owned stage; after-rename errors preserve the generation and
report unknown outcome. SIGKILL/power-loss reconciliation remains separate work.
The receipt supplies private material declarations and digests directly to the
existing client/profile; it is not registration or a grant.

Host unit4 cover private canonical bytes, late source/cancel failure after all
four stage files exist, a competing empty destination, and replaced parent.
Native10 (publication4 + snapshot6) pass and published files adopt without
rewriting. Added actual private-parent700 replacement/control1 preserves old
files, restores the test's namespace and re-adopts the prior generation. Final
publication5 pass on final product source. Full serial336/8ignored, Minimum86
passed before the last output-path reserve bound and Linux-only binding fix;
after those changes Full builds, focused4, strict Clippy and native controls pass.
Initial unused-import and test-driver unclosed-file warnings are retained; both
were corrected. No host test failures occurred.

Pinned Linux attempt1 failed at static-musl link: libc declared renameat2 but its
wrapper symbol was unavailable. Tests did NOT start, despite the old report's
misleading tests_executed=true field (it reflected scheduling). The raw report is
preserved. Fixed Linux to call kernel SYS_renameat2 with the same NOREPLACE flag;
no replacing fallback or isolation change. The build driver now separates
scheduled from observed test execution. Attempt2 on sourcee1bdd3f builds Full and
passes all4 actual Linux publication controls in31.762s, owned container cleanup
confirmed. Both reports/logs plus native-deployment-publication-development-1.json
retain the full sequence and warnings. No real models/account credentials,
coordinator transport, Pi or service/package settings are used/changed here.

This supplies atomic private generation publication, not complete native-parent
provisioning, crash/power-loss acceptance, source/build attestation, independent
remote adoption, global resource/currency/workspace quotas or two-host/real-account/
live-model acceptance. Existing failed quality/Pi evidence remains unchanged.
The complete original Full v1 goal remains active and unachieved.

### P6 reconciliation of uncertain private publication (2026-10-31)

Sources9710f1b/517ebde add Full `hrns deployment-status GENERATION` and a
private durable `.hrns-publication-GENERATION.json` intent. Before initializers,
exclusive creation reserves the operation name, the parent syncs, and an exclusive
flock remains held for the invocation. Before rename, the same locked inode
records/syncs the intended receipt. Existing intent refuses another invocation
even when its generation is absent; failures do not erase the reservation.
Status bypasses Runtime/Lua/broker/transport and reports in_progress, applied,
not_applied, conflict or unknown for material_publication only. Applied requires
the exact intended receipt, fixed paths and all canonical private single-link
files/digests. Unsafe/missing/malformed records remain unknown. An untracked old
generation remains usable by the consumer but is unknown to status.

Unit6 cover post-rename injected failure/preserved generation, live lock,
read-only reconciliation, changed bytes, unsafe mode/symlink, torn/semantically
invalid intent, failed prepared operation and refusal to replay. Native9 pass,
including a real blocked initializer, SIGKILL/reaped process, lock release,
initializer failure, retained initializer workspace writes, existing v3 adoption
and unchanged files/mtimes during status. Initial native8 preceded the SIGKILL
case; both native9 runs pass. Source review found and corrected an invalid
receipt/absent-generation branch before final validation; its new test requires
unknown, not not_applied. No frozen evaluation was changed.

Initial host Full/Minimum executions accidentally overlapped about1.47s. Both
passed, but those runs are preserved as a procedure error, not the sequential
gate. After both ended, Full338/8ignored and then Minimum86 pass sequentially.
These broad suites precede the final receipt-validation/path-bound correction;
after it, focused unit6, Full build, strict Clippy and native9 pass. Pinned Linux
Full build/unit6 pass on both committed versions, with owned container cleanup
confirmed; final source517ebde includes the strengthened intent validation.
Evidence: native-deployment-reconciliation-development-1.json and paired
native-deployment-reconciliation-linux-development-{1,2}.json/log. Existing Linux
warnings are retained. No real model/account credentials, Pi or physical
coordinator transport ran. No package/service/resource setting was changed.

This establishes current local intended material visibility, not historical or
power-loss attestation, initializer rollback, authority enrollment, remote
adoption, whole-topology/currency/workspace quotas or physical two-host/live-model/
real-account acceptance. No automatic retry, intent deletion or stage GC was
added. Next integration remains native parent provisioning/registration and
independent adoption with generation/resource gates. Existing failed quality/Pi
results and push-authentication/inference-fee blockers remain unchanged. Full v1/
the complete original goal stays active and unachieved.

### P6 checked local enrollment binding producer (2026-10-31)

Sourceb1f6ce5 adds Full `hrns deployment-binding PRIVATE_SPEC`. A bounded private
spec selects canonical disjoint workspace/state roots, workspace ID, finite
request/token ceilings and the existing four material declarations. The command
uses the existing material consumer to derive digests and verify canonical
private source/plugin manifests, every indexed member and capabilities/actions.
The installed executable uses a shared bounded owner/mode/single-link streamed
hash guard, now also checking its named inode. Final material/root/executable
checks precede a compact native_deployment_binding_v1 containing the exact
local_binding/profile accepted by existing v3 clients and registry pins.
No credential fields, model/Lua startup, transport, state reset, registration or
grant are added to preparation. Existing readiness still refuses changed policy.

Native7 pass: generated binding feeds registry/client initialization and actual
Runtime adoption without manually supplied hashes; preparation preserves existing
client/material bytes and mtimes; source/plugin drift, unsafe/noncanonical JSON,
invalid ceilings, overlap/alias, unsafe/FIFO spec and attempted policy reset
refuse. A subsequently added authority control1 passes on unchanged production
logic: synthetic authenticated acquire/enqueue/claim/read carries the generated
profile and execution-binding digest through the existing authority. Existing
local-client compatibility14 pass. These are single-host synthetic-key controls,
not physical remote authorization or autonomous parent deployment acceptance.

Full338/8ignored then Minimum86 pass sequentially on the final production logic.
After adding two helper security units, unit2, Full build and strict Clippy pass.
Pinned Linux Full build and those actual unit2 pass in28.23s; owned container
cleanup confirmed, existing compiler/deprecation warnings retained. Linux did
not run the complete native binding CLI workflow. Evidence/source hashes/logs:
native-deployment-binding-development-1.json and paired
native-deployment-binding-linux-development-1.json/log. No check failures or
feature-configuration overlap occurred. No real model/account credentials, Pi,
service/package/resource changes or frozen task/grader changes occurred.

This removes handwritten local digest/profile construction, not the remaining
trusted-parent registration/TUI/queue/recovery integration, runtime-source
completeness/source-to-binary attestation, independent remote policy/generation
adoption, whole-topology/currency/workspace quotas or physical two-host/live-model/
real-account acceptance. Those remain required by the original plan. Existing
push-authentication/inference-fee gates and failed quality/Pi evidence are
unchanged. Full v1/the complete original goal remains active and unachieved.

### P6 Full parent observes private deployment publications (2026-10-31)

Sourcecb712de adds parent_deployments: a parent-only map of1–16 aliases to
canonical private generation paths outside the workspace. It pins each private
parent directory before initializers. Bundled builder exposes deployment_status
by alias; ordinary Full TUI discovers it with tool_discover, while headless/queue
parents retain direct complete menus. The tool returns fresh material_publication
outcome and automatic_replay:false, never private paths/material bodies. Errors
for replaced/unsafe parents are generic. Checks bracket observation with the
existing queue cancellation/generation/lease fence. It performs no writes,
registration, initialization, dispatch, suffix resume or operation replay.

Public Lua/model/delegated-child Config JSON omits the map; trusted foreground/
broker-worker reload retains it, explicit child config rejects it. A configured
map adds parent_deployments_sha256 to immutable v3 execution policy; unconfigured
legacy profiles keep their old shape. Actual producer→client→Runtime control1
accepts the unchanged grant and refuses a changed alias mapping before storage/
initializers. Metadata visibility is not authority enrollment or a live worker.

Native5 pass, including ordinary PTY/terminal restoration, headless use, queue
restart with fresh conflict after tampering, invalid/no grant, and private parent
replacement without leaking its path. Original native5 had3 passes/2 errors:
tests incorrectly expected TUI-only tool_discover in headless/daemon parents.
Corrected fixtures preserve existing direct menus; original errors remain saved.
Full341/8ignored then Minimum86 pass sequentially. Afterwards strengthened
owner units2 and private-config unit1 pass, followed by Full build/strict Clippy.
The config unit first failed to compile because its new test used PathBuf instead
of TaskInput; corrected test only, original E0308 retained. Linux Full build and
observer unit1 pass in28.585s, cleanup confirmed; existing warnings retained.
Linux TUI/queue process behavior was not tested. Evidence: native-parent-deployment-
development-1.json plus paired native-parent-deployment-linux-development-1.json/log.
No real model/account credentials/remote transport, Pi, package/service/resource
settings or frozen evaluation conditions changed.

This integrates local publication observation into normal Full parent tool events,
not private registry/client provisioning or typed deployment recovery. Applied
is only intended material bytes observed; not_applied does not prove initializer
rollback or allow replay. General unknown jobs still stop. Independent remote
policy/generation adoption, hard topology/currency/workspace quotas, physical
2-host faults and real-model/real-account acceptance remain open. Existing push/
fee gates and failed quality/Pi evidence are unchanged. Full v1/the complete
original goal remains active and unachieved.

### P6 parent initializes a pinned local client once (2026-10-31)

Source3d562d4 extends parent_deployments with an explicit object grant:
{generation,client:{root,config,sha256}}. String entries remain read-only. The
private v3 config digest is part of the existing immutable parent grant hash;
root/config references and contents are pinned before initializers. Setup checks
the publication's intended receipt, exact material paths/digests, source/plugin
members and installed binary through the existing v3 client verifier. Credentials
stay in Rust; no SSH/RPC is sent. Only explicitly granted names reach Lua/tools.

initialize_deployment_client first reserves/syncs a private generation-scoped
external attempt, binding client/config fingerprints and state-root identity.
Only the fresh attempt may call existing guarded local initialization; later
calls observe, even after all client .hrns state disappears. Existing counters
are never overwritten. A present issued request returns transport_unknown.
deployment_client_status never creates a record/state. Results carry only alias,
local_client_readiness scope, outcome and automatic_replay:false. Init is denied
by read-only/no-exec and snapshot/adoption verification gates; queue owner,
cancellation, roots/config/materials and attempt inode are rechecked through
initialization and before return. No implicit readiness repair, grant, dispatch
or general unknown-job continuation is enabled.

Final native11 pass: ordinary PTY, headless, restarted queued parent, unchanged
state/mtimes on repeat, client-state loss, issued counter7, real client-lock
competition, config drift, unverified generation, direct native read-only/no-exec
refusal and snapshot initializer/catalog refusal. One case initializes via the
parent tool, then uses that actual client for generated v3 Runtime/Lua adoption.
Legacy parent6 pass. Original final native10 had9 passes/1 failure: the added
gate test expected an internal error rather than the intentionally generic
path-free API error. Corrected test expectation only; focused gate1 and full11
pass. Original failure remains. Early provisional native7/native9 and unit2 logs
are also retained, without treating them as proof of the later final API.

Full343/8ignored then Minimum86 pass sequentially; Full precedes the final
snapshot gate/Full-only sync annotation. After those changes, Full build/strict
Clippy, native11 and compatibility6 pass. Linux Full build plus actual enrollment
unit2 pass in48.319s, owned cleanup confirmed and existing warnings retained.
Units cover counter/unknown transport/state loss and injected owner loss after
initial state but before readiness. No Linux TUI/daemon, power-loss or physical
cross-host acceptance is claimed. Evidence: native-parent-enrollment-development-
1.json plus paired native-parent-enrollment-linux-development-1.json/log.
No real model/account credentials, Pi, service/package/resource settings or
frozen task/grader conditions changed.

This supplies a local provisioning step, not private authority registry editing,
rotation or typed remote deployment recovery. The external attempt protects
subsequent state loss while it survives; it cannot prove history before first
tracking or after loss of every external anchor. Local ready is not registered,
authorized or running. Registry integration, independent remote generation/policy
adoption, hard topology/currency/workspace quotas, physical two-host faults and
real-model/real-account acceptance remain required. Existing failed quality/Pi
evidence and push/fee gates are unchanged. Full v1/the complete original goal
remains active and unachieved.

### P6 parent bootstraps a pinned local authority registry (2026-10-31)

Source2b0e32b adds an optional authority:{root,registry,sha256} to the existing
parent deployment enrollment grant. Root/registry references, raw registry SHA,
private ownership and directory identities are pinned; storage/registry cannot
overlap workspace, client state/config, generation or immutable source/plugins.
The selected tracked-ready client's service/key/workspace/profile must agree.
A shared Registry loader preserves authenticated RPC's strict v2/v3 shapes,
unique keys, membership bounds and finite consistent policies; parent setup
requires v3. No keys/private paths reach tools or delegated-child configuration.

initialize_deployment_authority uses the existing external-seal bootstrap with
owner/cancellation/config/root checks before mutation phases and return. It
creates local readiness/counters/initial queues only. Pre-ready zero/unused
bootstrap may finish; initialized or used counters are never reset. The
read-only deployment_authority_status validates exact seal/readiness, all
counters and workspace queue/profile bindings. Missing state remains refused.
Replies expose alias and local_authority_readiness only, not leases, routing or
worker health. Read-only/no-exec and snapshot/adoption catalog gates refuse init.

Native10 pass on final source: ordinary PTY, restarted queue parent, actual
synthetic authenticated client acceptance after bootstrap, counter1 retention,
missing counter, all-authority-state loss with retained external seal, wrong
profile/shared-key refusal, read-only/no-exec, snapshot/catalog gate and registry
placement in deployed source. Existing enrollment11 and RPC/binding15 pass.
Authority unit2 inject owner loss after zero counter creation, then finish unused
bootstrap without rewriting it; later used/missing counters and state loss are
not reset. First validator extraction failed two E0308 ownership/Result checks;
fixed before process tests. First strict Clippy rejected eight helper arguments;
passed the validated Registry instead, without lint suppression. Both failures
and all initial/final successful logs are retained.

Full345/8ignored then Minimum86 pass sequentially. Full precedes the final
protected-registry-location check/readability edits; after those, Full build,
strict Clippy, native10/client11 and Linux unit2 pass. Pinned Linux build/tests
finish in74.492s, owned cleanup confirmed; existing warnings retained. Linux
TUI/daemon/physical remote behavior was not measured. Evidence: native-parent-
authority-development-1.json and paired native-parent-authority-linux-development-
1.json/log. No real models/account credentials, Pi, package/service/resource
settings or frozen evaluation conditions changed.

This bootstraps already prepared local registry storage; it does not edit its
membership, rotate policy, acquire a lease, send a parent RPC or dispatch workers.
Ready is not global authority uniqueness, remote adoption, client-counter
alignment or routing attestation. Registry generation/migration, typed recovery,
independent node fencing, hard topology/currency/workspace quotas, physical
2-host faults and real-model/real-account acceptance remain required. History
before bootstrap/all external-anchor loss is unresolved. Existing failed quality/
Pi evidence and push/fee gates are unchanged. Full v1/the original complete goal
remains active and unachieved.

### P6 parent derives a registry from pinned binding artifacts (2026-10-31)

The authority grant now accepts blueprint:{path,sha256} instead of registry
sha256. Native deployment-binding output supplies exact workspace profiles;
the parent derives canonical v3 membership and validates it with the same strict
Registry decoder as authenticated RPC before publication. Limits:1–16 nodes,
1–16 bindings per node,16385 bytes/artifact,4MiB total artifacts,256KiB each for
blueprint/output. Duplicate scopes, shared keys, input SHA drift and protected
path overlaps refuse. Inputs retain hashes/lengths rather than full bodies or
one open descriptor each; authority root/output parent retain directory identity
checks. Other nodes' material paths are declarations, not remote attestation.

The existing initialize_deployment_authority tool exclusively renames a synced
0600 temporary file into an absent output, then bootstraps existing storage.
Conflicting files/directories are preserved. Precommit failures clean only the
owned temporary inode; post-rename failure preserves published bytes and reports
unknown. A killed writer may leave a private temporary file; no automatic GC is
claimed. Status/read-only/no-exec cannot publish. An exact missing registry can
be restored from unchanged pins without resetting used counters or external seal.
This is immutable metadata restoration, not unknown RPC replay or policy rotation.

An accompanying queue audit found parent_deployments missing from policy identity.
The complete private map now contributes when configured, and dispatch rejects
an effective map different from the parent-start snapshot before constructing the
Runtime. Nested blueprint SHA changes alter identity. This closes the deployment
grant reload gap; it is not an audit claim about every other private grant field.

Source4217b66: final native blueprint11 and legacy authority10 pass, including
ordinary PTY, queued restart and live daemon grant-widening refusal before any
Runtime/private state. Final Full348/8ignored and Minimum86 pass sequentially;
final Full build and strict Clippy pass. Earlier RPC/binding15 passed after the
shared Registry decoder extraction and before later deployment-map/path/input-pin
edits. Initial strict Clippy and new-test E0277 failures are retained, followed
by fixes without suppressed lint or Debug exposure. Pinned Linux Full build and
regular-file publication unit2 pass in35.249s; owned cleanup confirmed. Existing
Linux warnings remain; Linux TUI/daemon/physical behavior was not measured.
Evidence: native-registry-blueprint-development-1.json and paired native-registry-
blueprint-linux-development-1.json/log. No actual account credentials, Pi,
packages/services/resource settings or frozen evaluations changed.

Generation closes manual profile copying in local initial provisioning. Registry
migration/key rotation, typed recovery, independent remote adoption/two physical
hosts, aggregate topology/storage/currency hard limits and real-model/account
acceptance remain open. Push authentication and fee-basis gates are unchanged;
no inference was run. P0–P7 and all original acceptance conditions remain intact.
The original Full v1 goal remains active and unachieved.

### P6 provisioned grant reaches the ordinary native Runtime (2026-10-31)

A private deployment_client may now contain the existing parent enrollment object
{generation,client,authority}, rather than only legacy {root,config}. Full startup
loads the pinned client/generation and authority with the provisioning validators.
It requires verified publication, tracked ready client and ready authority with
exact service/key/workspace/profile agreement, then follows existing native
source/binary/plugin/capability/action/execution checks. Grant checks run before
indexed plugin code and again at final catalog acceptance. No model-selected
path or new remote bootstrap mechanism is introduced. Legacy clients stay valid.

Adoption observes only: it never writes initialization state, recreates a missing
registry, resets a counter or sends coordinator RPC. Untracked/issued client,
missing registry/counter/seal, changed config SHA and mutated indexed code refuse
before plugin initialization. The new RuntimeGrant retains private references
but no loaded transport keys, and is dropped at the end of startup; this is not
continuous authority monitoring or lease-based runtime fencing. Runtime code and
resource policy remain bound by the existing native capability/execution checks.

Dispatch also pins deployment_client against the parent-start configuration,
complementing the prior parent_deployments check. A live change must restart the
parent; the existing policy identity already included deployment_client. This
check precedes constructing the Runtime and publishing its session log.

Source72b46a8: final native9 plus strengthened used-counter control1 pass.
Ordinary -p sends one request to its bound scripted HTTP provider and returns its
actual response; private client/registry references are absent from that request.
Actual synthetic coordinator observe first advances counters1; subsequent runtime
adoption preserves all private state/mtime and sends zero new coordinator calls.
Missing/untracked/issued/config/material failure cases refuse before initializer.
A live daemon config change fails before Runtime/session creation. Legacy native
Runtime12 passes. Initial native8 also passed. An added overbroad privacy assertion
failed on the public initialize_deployment_client tool name in session history;
corrected it to inspect the private field and exact paths, and retained failure.

Broad Full348/8ignored passed before the final deployment_client live-config
comparison. After that source edit, Full build, native9+1, Minimum86 and strict
Clippy pass; Full and Minimum test configurations ran sequentially. No second
broad Full run is claimed. Linux Full build and existing enrollment/bootstrap
unit4 pass in98.09s with owned cleanup confirmed; existing warnings retained.
New adoption process controls were macOS-only; no Linux integration/physical
remote claim. Evidence: native-grant-adoption-development-1.json and paired
native-grant-adoption-linux-development-1.json/log. No real models/account
credentials, Pi, package/service/resource settings or frozen evaluations used.

This closes local provisioned-startup integration, not parent worker dispatch,
remote adoption, registry/key migration, two physical hosts or hard aggregate
resource/cost gates. Real-model C/R and real-account acceptance remain unmeasured;
push authentication/fee-basis gates and all earlier failures remain unchanged.
No frozen conditions or original P0–P7 acceptance requirements changed. The
original Full v1 goal remains active and unachieved.

### P6 adopted bindings reach ongoing native effect gates (2026-10-31)

Full Runtime now retains its adopted RuntimeDeployment in the same native
context as the existing queue claim. Existing guarded write/create/exec,
delegation, artifact, persistence/event, main/decision model, candidate and queue
publication entrances check the deployment as well as local owner/claim. Model
responses are checked before returning to Lua. Ordinary run checks at entry and
return. First binding failure latches invalidity for this Runtime invocation;
Lua's instruction hook observes the latch. No transport keys are retained in
this context. Checks reload private state in the trusted native parent only.

The first implementation repeated complete material/binary/readiness scans at
every gate. All four new process tests hit their15s runtime timeout; retained as
failed development evidence, not acceptance. A bounded invalidation cache now
requires initial full validation and a stable before/after canonical input set
and metadata. Device/inode, uid/mode, nlink, size, mtime and ctime nanoseconds,
private root/parent identities, generation/client/authority anchors, state files,
blueprint inputs, key/transport paths, executable and indexed package files are
watched. At most4096 paths and512 entries per private state directory. Unchanged
metadata skips full byte scans; changes revalidate the full grant/materials.
No failed check refreshes the cache. This relies on trustworthy local stat/ctime
semantics; it is not a general filesystem/hardware attestation mechanism.

Source6d78426: final native4 pass, covering issued client/counter loss during
scripted HTTP model requests, same-size/mtime-preserving indexed code change,
and write/exec/delegate refusal after run_start. No invalid provider response was
accepted; missing/used state was retained and zero new coordinator calls occurred.
Positive counter1 adoption1 also passes. Legacy Runtime11/12 passed; the remaining
fixture expected the second retained initializer's write after source drift.
Updated its non-frozen contract to require earlier fencing (only first write,
no unverified write, explicit invalidation); focused1 passes, original fail kept.

Both initial and cached broad Full runs passed348/8ignored. The second precedes
the final input-set stability check; after that, Full build, native4+positive1,
Minimum86 and strict Clippy pass. Cargo test configurations were sequential.
Pinned Linux Full build and existing authority counter/state-loss unit2 pass in
79.899s, owned cleanup confirmed; existing warnings retained. New
native cache/effect/provider process controls were macOS-only. Evidence:
native-live-binding-development-1.json and paired native-live-binding-linux-
development-1.json/log. No actual model/account credentials, Pi or package/service/
resource settings used. Initial timeouts were not independently profiled; cache
and instruction-hook changes were introduced together.

These checks stop new guarded effects/response acceptance after observed local
binding loss; they do not poll between gates or atomically fence an external
send. Already issued effects remain possible/unknown, and are never replayed by
this mechanism. Restoring files is specified not to clear a latched invocation;
the exact restore-after-observed-failure sequence has not received a separate
black-box fault control. CPU/I/O cost on Pi and whole topology is unmeasured. Concurrent busy/issued
client activity currently fails closed; a future authenticated lease/RPC adapter
must coordinate its own in-flight transport state explicitly.
Authenticated lease renewal, remote adoption/dispatch, two physical hosts,
registry migration, aggregate hard quotas and real-model/account acceptance
remain open. Push authentication/fee-basis gates remain unchanged. P0–P7 and
the original Full v1 goal remain active and unachieved.

### P6 opt-in authenticated Runtime lease (2026-10-31)

Full parents may declare private deployment_lease:{lease_ms,minimum_generation}
with a provisioned {generation,client,authority}. The policy is pinned in v3
execution identity, hidden from model/child configuration and retained by trusted
worker reload. Queue policy identity/dispatch pin includes it. Snapshot generation
does not acquire; policy mismatch, catalog-only, read-only/no-exec and tool-server
adoption refuse before acquisition. Duration is1000–60000ms, generation floor u64.

Before Lua starts, native code acquires through the existing authenticated client.
Acquire/renew requests carry profile_sha256; the authority must have registry v3
and a matching principal/workspace profile before lease mutation. Unbound legacy
RPC remains a separate compatible control/storage API, not execution attestation.
Generation/token stay in native memory and never enter model-tool output.

Native gates renew at half the conservative local interval. Time begins before
request preparation and includes transport/material verification. macOS uses
CLOCK_MONOTONIC and Linux CLOCK_BOOTTIME so sleep advances it; clock failure or
regression refuses. The existing local claim/fence callback is checked in request
preflight, under the client counter lock before intent and again before send.
Own RPC is serialized outside the deployment recheck; returned client state is
then revalidated. The counter lock refuses issued state before incrementing it.
Expiry cannot be rescued by renew or another acquire in the same invocation.
Response/transport failure retains issued state and restart does not replay it.

Initial sourcefa4e869 passes fixed-binary native8: actual authenticated
acquire/renew, generation floor8 from7, private token, wrong profile, catalog and
policy mismatch refusal, expiry with no late request, acquire/renew response loss
and restart with no replay. Final source6ad2201 adds local owner callback at the
counter/send boundaries; fixed-binary acquire/renew2 and RPC/binding15 pass.
Final Full build, Full349/8ignored, then Minimum86 and strict Clippy pass. The
fixed host binary hashes and exact ordering are in the evidence; no full native8
rerun after the final callback wiring is claimed.

Initial fixture chmod errors, wrong private-record filename, normal-renew35s
timeout, an overstrict expiry RPC-count expectation and the private-reload unit's
earlier error-message expectation remain recorded. Repeated full RPC preparation
was reduced without relaxing pinned identity checks; runtime issued state is
also refused under its counter lock. Test interval remains35s. Expiry now checks
zero additional RPC after provider-entry baseline, allowing valid earlier renew.
Final source Linux Full build plus actual clock/expiry/regression unit1 pass in
34.801s, owned cleanup confirmed. The earlier source build/unit1 also passed in
35.133s. Linux native lease/provider processes, actual SSH and physical sleep/
clock faults were not measured. Evidence: native-runtime-lease-development-1.json
and native-runtime-lease-linux-development-{1,2}.json/log. No real models/account
credentials, Pi, package/service/resource settings or frozen evaluations changed.

No background renewal, destructor RPC or automatic release exists. Remote ownership
can remain occupied until server deadline after local/init failure. A long already
issued provider/exec operation can complete after expiry but its response is
refused; this is not atomic external fencing. Local authority readiness/storage
is still required; a remote node cannot yet adopt from only its own key and an
authenticated service acknowledgement. Shared parent ownership across jobs,
remote queue/worker dispatch, physical suspend/clock-rate/partition testing and
two-host takeover remain required. Lease-specific queue-owner-loss timing during
RPC has not received a new process fault control; existing local queue fencing
controls and callback wiring are not substituted for that gate. Hard aggregate
resource/currency/storage bounds and real C/R/account acceptance remain open.
Push authentication and fee-basis gates are unchanged. No original P0–P7 scope
or frozen evaluation changed; Full v1/the original goal remains active/unachieved.

### P6 service-bound adoption without a local authority copy (2026-10-31)

Sourceb75f25f lets deployment_client use {generation,client} only when the private
execution-bound deployment_lease policy is enabled. RuntimeGrant retains own
tracked enrollment/publication/material checks but omits local authority files,
registry and other-node keys. Capability/execution validation precedes acquire;
authenticated profile_sha256 acceptance by the service produces the required
in-memory owner proof before indexed Lua bytes are returned. Native gates require
that proof and its validity; no omitted/null-authority or absent-policy fallback.
Existing local authority-backed and legacy client references retain their contract.

Native7 pass: valid service acquisition/renewal, wrong remote profile before any
initializer, policy omission, untracked client, catalog-only and lost-response
restart without replay. Service fixture has separate registry/state and synthetic
node keys; the worker grant has no authority reference and its canonical other-
node key file is absent. This is same-user/same-host process/configuration proof,
not OS isolation or two physical workers. Legacy local used-counter adoption1
passes. Full349/8ignored then Minimum86 run sequentially; Full build and strict
Clippy pass. Pinned Linux Full build/clock unit1 passes in33.596s, owned cleanup
confirmed. Linux adoption process integration was not measured.

The bounded real-SSH plan815bf9d was committed before one invocation. Existing
pinned alias SSH/uname succeeded (aarch64), but the explicit disk-identity/pin
preflight stopped in0.101s before fixture creation, native RPC or remote namespace.
The frozen result remains passed:false; no alternate identity, rerun or grader
change. Driver did not retain a sanitized SSH exit/stderr classification and
combines transport/auth and unexpected architecture output under one error;
root cause is unproven. Do not label it agent-only auth or a bad key/pin. Native
real-SSH adoption is not_exercised, not acceptance. No Pi account/key/service/
package/swap/governor settings changed; no remote temporary namespace was created.
Owned public pins and private connection references remain in the reported private
controller directory for diagnosis; reflected temporary binary was hash-checked
and removed. No private identity bytes entered model/evidence or were copied.

Evidence: native-remote-adoption-development-1.json, paired native-remote-adoption-
linux-development-1.json/log, and native-remote-adoption-real-ssh-{plan,development}-1.json.
The next physical step must establish the exact native SSH mode under a separate
diagnosed condition, preserving this failed registered attempt. Shared parent
ownership, local-owner-loss timing during RPC, actual remote queue/worker dispatch,
two-worker takeover, whole-topology hard limits, real C/R/account acceptance and
push-auth/fee-basis gates remain open. No original P0–P7/frozen model condition
changed; Full v1/the original complete goal remains active and unachieved.

## Remaining work, in order

1. **Make Full reliably usable to develop hrns itself.** Keep the ordinary
   TUI interaction, edit/exec/verification and truthful final state integrated.
   Address the observed repeated source-reading and unverified last edit; use
   new, independently registered coding tasks to measure improvement rather
   than reusing a frozen failed condition. Compare realistic same-model work
   with Codex and OpenCode under matched budgets.
2. **Finish the integrated parent workflow.** Exercise generated Lua, memory
   and model selection, measured revision, deployment and runtime fault repair
   through the real TUI/queue/Web path. Reconcile uncertain external effects
   before suffix continuation; keep credentials parent-only. Extend the
   six-stage example beyond the synthetic portal/storage to real accounts and
   injected faults without turning missing evidence into success.
3. **Complete always-on and redundant operation.** The local lease is not a
   cross-host coordinator. Connect the existing authenticated durable grant and
   node-specific workspace bindings to remote parent/worker dispatch before
   allowing Pi/x86/Docker takeover;
   fence new effects, preserve old-owner unknown outcomes, and verify two
   physical hosts. Complete hard byte/inode workspace quotas and global
   resource/cost gates. See [distributed-owner-design.md](distributed-owner-design.md).
4. **Complete Web and optional interaction behavior.** The workflow and
   browser editors exist, but need broader integrated acceptance with live
   parent execution, status and recovery. Human attention strategy belongs in
   corpd or selected Lua plugins; if selected, track requested action through
   response, application and verification. Headless hrns returns its outcome.
5. **Prove the full product.** Audit Python-free packaging on all supported
   targets, physical Pi behavior, whole running topology (parent, broker,
   child, task tools), cost and memory, and realistic quality at the same
   model. Keep Full v1 open until these workflows pass with registered evidence.

## Historical evidence and validation

Use [codex-handoff-history.md](history/codex-handoff-history.md) for the exact dated
checkpoints, failed attempts and evidence paths. Prefer current source and
current tests over an old narrative. A typical local gate for relevant code is
focused native process controls, `cargo test --all-features --bin hrns`, then
`cargo test --no-default-features --bin hrns`, and
`cargo clippy --all-features --all-targets -- -D warnings`. Run the two Cargo
test configurations sequentially. Use broader gates only for the risk changed;
do not turn one narrow passing fixture into a Full v1 claim.


Latest Linux evidence: `native-linux-task-boundary-development-interpretation-1.json`.
Pi inputs retained at `/tmp/hrns-native-task-control-iXqOaSk2`; source archives and
immutable binaries are in `~/Library/Caches/agent-worktrees/hrns/native-linux-task-backend/`.
Owned Docker cache volume `hrns-native-linux-task-backend-cache-v1` is retained for
continued builds. No Pi packages, swap, services or governor were changed. Prior
bind timeouts, missing musl constant and two failing Pi conditions remain recorded.
Do not treat these offline controls as live-model acceptance. Linux Full libtest uses an explicit normal helper in test builds. Before adding
no-state native exec, retain ephemeral child semantics and audit the direct --task
entry separately from already executor-restricted delegation.

Late Docker creation recovery: two original timed-out host-bind create requests
later appeared as `created`, never-started objects. Exact names/image and the
builder ownership label were checked before removing only those objects; see
`native-linux-build-late-create-cleanup-1.json`. The tmp probe
`hrns-native-bind-probe-96778386ba7c40bc8325bb1dd592a92a` was still absent. Recheck
that exact name at a later checkpoint; do not turn one404 into proof of no late
creation or retry the old request. Build cache volume remains intentionally kept.

Design re-audit (2026-10-31): plan §3.1 records the current dependency order and
separate implementation/control/acceptance gates. scoped.rs already refuses local
scoped exec without an explicit deployed image; deployed executor_request uses
Docker before Workspace native exec. Do not label the no-state native limitation
as a demonstrated scoped regression or create persistent child state to fix it.
Audit other ephemeral entry points separately. Linux libtest/normal-helper coverage
is the next bounded development gate. Exact late-create probe recheck was absent
at this checkpoint; future late creation is still not ruled out.

Linux helper development source a455c8b: production still pins /proc/self/exe.
Only cfg(test) accepts HRNS_TEST_NATIVE_EXECUTABLE, an executable regular non-setid
normal hrns binary outside the writable test workspace. The Linux builder can
export a libtest artifact without executing it in Docker; tests_executed=false
distinguishes compilation from suite success. Full normal/libtest builds and
Minimum75 pass; host Full bins build and strict Clippy pass. Pi Full unit suite
is run sequentially with explicit normal helper, nice10, timeout600, and
owned disk-backed /var/tmp scratch; no packages/services/swap/governor changes.
Git is absent on Pi, so Git-dependent results cannot be claimed successful.
Direct --task Runtime uses ephemeral Storage; native no-state exec remains a
separate unsupported path. Normal delegation already requires an isolated
executor, and scoped delegation additionally requires deployed_image for exec.

Final helper evidence: native-linux-normal-helper-development-interpretation-1.json.
Pi control1: 298pass/5fail/8ignore (CWD fixture, sparse tar fixture, missing Git3).
After test-only portability fixes, Pi control2: 300pass/3fail/8ignore in157.25s;
all remaining failures are absent Git. Normal binary c8fb705a; libtest b8d2e0a7.
Missing Git3 all pass in the pinned Linux image with owned executable test scratch.
Its first noexec positive-control failure is preserved. 303 distinct active test
names have split-environment success evidence; this is NOT a single-environment
green Full suite, and 8 Docker-required tests are ignored. Latest Minimum75, host
affected build/focused2/strict Clippy pass. Both Pi run directories and owned build
containers removed; immutable build caches retained. No real-model inference or
package/service/swap/governor changes. Next product gates are no-state native task
compatibility and P3 reconciliation; N1 dispatch needs no isolation bypass.

P3 delegated broker observation source b1a2153: Supervisor projects the parent's
native_action_observation_v1 into executor_receipts[].action_receipt, validating
32-hex journal ID, 64-hex policy fingerprint, ordered sequence/operation IDs,
transport outcome/status and automatic_replay=false. It never copies response
bodies or arbitrary extra fields. Native pipeline now marks a step unknown when
a delegated receipt is unknown, even after child completed/artifact publication;
its suffix stays pending and resume cannot replay the step. A real synthetic
mTLS control applies POST once, loses response, accepts a child completion claim,
restarts the parent and attempts resume: one effect, unchanged unknown report,
no suffix. Healthy child transfer preserves the same journal's operation ranges.
Host Full303/8ignore, Minimum75, strict Clippy pass. Initial native group had
2pass/1fail because the healthy upload was incorrectly expected HTTP200 instead
of its actual201; fixed fixture plus healthy/read-back/resume controls4 pass.
Linux Full build and receipt controls3 pass. First module filter matched zero
tests and only proves compilation; preserved as unexercised, not a unit pass.
Builder now rejects zero-match explicit filters. This does not resolve unknown
remote effects or bind a killed child invocation's missing result to a pipeline
row. N2 no-state native task still open; preserving .hrns protection takes
precedence over skipping the mask. Reserved journal-schema calibration remains
unattempted and its validator has not been fixed manually.

Latest Linux Minimum76 passes; all owned build containers removed. Joined evidence: eval/evidence/native-broker-delegated-receipt-development-1.json.

Historical unknown-receipt gate source bc02e9b: fresh pipeline execution and
reconcile_pipeline share a bounded receipt check. A legacy completed/effect_unverified
step with an unknown parent execution receipt cannot enter the verified prefix.
Even report.status=completed cannot bypass this through resume's early return.
Synthetic native controls retain the source report unchanged, block the suffix,
and keep the POST count one after restart. Receipt arrays are bounded to128 and
malformed array entries refuse. Missing receipts remain supported for legacy
non-exec reports; absence is not remote-effect proof. The previous pinned binary
reports pending rather than blocked on the same legacy receipt (negative control);
the initial baseline hit fixture exhaustion due to unexpected suffix dispatch and
is preserved separately. Fixed native group3 and final direct control1 pass;
Full303/8ignore, Minimum75, Full bins build and strict Clippy pass. Joined evidence:
eval/evidence/native-pipeline-historical-unknown-development-1.json. Unknown
resolution/ledger, killed-invocation linkage, no-state native and P4-P7 remain open.

Pre-dispatch delegated broker identity source95cb261 (+ fixture837da13): pipeline
persists row.invocation_id=SHA256(run:step:resume_count) before running save/dispatch.
Parent Broker::execute_delegated binds validated task/invocation IDs to the private
current HTTP intent before send, also for OAuth refresh, and clears the transient
scope on return/error. A real synthetic mTLS POST barrier/SIGKILL control observes
the saved running report and journal before kill; after restart the same context
is in secret_recovery/last_unknown, resume leaves the report unchanged, effect
count stays one, and an unrelated parent GET has no delegation context. Native4
pass. First Full run302pass/1fail/8ignore exposed a minimal Lua unit fixture missing
the new text_sha256 host dependency; real SHA256 was added to that fixture. Final
Full303/8ignore, Minimum75, Full bins build and strict Clippy pass. Linux Full
receipt controls3/build pass. This binds the killed-current-request case, NOT a
complete archived operation ledger: compact older unknown rows, browser/other
executor surfaces and remote application reconciliation remain open. The reserved
unknown-history schema validator/writer have not been manually fixed.

Invocation-context final evidence: native-broker-invocation-context-development-1.json.
Linux Minimum76 passes. Native group4 tested product95cb261 binarybcce64d7; after
the unit-fixture edit/rebuild, final binarye3c12beb independently passes the real
SIGKILL context control1. Keep these artifact identities distinct. All owned build
containers removed; public immutable artifacts retained. No new inference.

Delegated browser scope source65521fb: Broker::with_delegation now covers both
ordinary delegated broker calls and browser::execute, restoring previous scope
on Result success/error. Every HTTP intent issued during the browser call,
including refresh, carries the validated task/invocation IDs. Real Chromium+mTLS
controls3 pass: delegated login POST barrier/SIGKILL with saved running report
and matching private intent/recovery context; direct browser SIGKILL recovery;
normal DOM login/form/PDF. Delegated resume leaves original report unchanged,
login POST count one, and confirms container removal. Ordinary broker SIGKILL
regression1 also passes. Host Full303/8ignore, Minimum75, build/strict Clippy pass.
No new inference. Other executor surfaces, complete old-operation context history,
returned browser operation-range receipts and remote unknown reconciliation remain
open. A pre-existing created/nonrunning container hrns-native-12549-hrns-step-ktcHX1
(id3fd5611c, created2026-10-26) was observed in final global label listing; no
retained record matched its owner nonce, so it was not removed. Current tests
confirm removal of their own exact journal IDs; do not claim global absence.

Joined browser context evidence: native-browser-invocation-context-development-1.json.

Returned browser operation ranges source95bc975: Broker::observation_since shares
the existing broker receipt format with the delegated browser wrapper. Parent
executor_receipt projects the same bounded metadata on broker/browser surfaces;
command stdout cannot supply it. Native Chromium candidate failure/revision and
retained-source pipeline deployment verify contiguous operation ranges across
both rounds and deployed child, same private journal identity/final sequence,
and no credential/body inclusion. Prior pinned browser binary returns null and
fails the new assertion (retained negative control). Native3 including browser
SIGKILL and normal broker transfer pass; Full303/8ignore, Minimum75, Full bins
build and strict Clippy pass. The range names intents, not proof each was sent
or applied; the last transport outcome does not summarize all prior outcomes.
Old unresolved-summary context archival, remote operation ledger reconciliation
and other executor references remain open. No new inference. Joined evidence:
native-browser-operation-range-development-1.json. Current tests remove their own
exact container IDs; the previously unattributed created object was not altered.

Unknown delegation history source8a863b4: new optional unknown_delegations list
retains sequence/task/invocation alongside unchanged compact unknown_operations.
It is bounded32 and shares the existing8KiB atomic private journal ceiling.
Load validates membership in retained unknown sequences, ordering/uniqueness,
exact fields and IDs. Writer deduplicates, refuses identity conflict/full capacity,
and never evicts unresolved entries or infers missing legacy IDs. Recovery shows
all retained mappings, not just last_unknown. Two real synthetic mTLS pipeline
timeouts, a successful parent GET and restart preserve both distinct invocation
IDs. A corrupt mapping refuses before a new HTTP read and leaves bytes unchanged.
Native group3 and final extended control1 pass; Full304/8ignore, Minimum75, build/
strict Clippy pass. Linux Full build/history-bound control1 passes. The reserved
validate_unknown_history/retain_unknown functions were not edited. This does not
resolve remote outcomes or reconstruct already-lost legacy metadata.

Unknown-delegation final Linux Minimum76 passes; owned build containers removed.
Joined evidence: native-unknown-delegation-history-development-1.json. No inference.

Conditional S3 create/read-back sourcecaa054e: explicit s3_create signs parent-owned
If-None-Match:* and x-amz-meta-hrns-operation=<journal>:<sequence>. File-only PUT,
no OAuth/copy/query-subresource/root target, no caller metadata/precondition override.
Private pre-send write_intent binds target/payload hashes and byte count. New
s3_reconcile_create/s3_read_back first match a retained current/last_unknown typed
intent by action/operation/target/payload; then compare signed GET bytes and metadata.
Matching evidence is observed_applied, foreign metadata conflict, missing/unavailable
evidence unknown. No journal resolution, pipeline auto-resume or write retry.
Independent stdlib SigV4+mTLS fixture applies PUT then drops response: native final5
pass for observation, explicit duplicate412/no overwrite, no spoof/copy/query/
foreign-action traffic, conflict/deletion404 and no replay. Ordinary upload/query/
read-back/pipeline regressions pass. Full304/8ignore, Minimum75, Full bins build/
strict Clippy pass. Earlier draft controls3/5 also pass and are preserved separately.
AWS protocol assumptions are linked in native-secrets.md; local fixture is NOT
real-account acceptance. Complete typed intent history, durable resolution and
unknown-step continuation remain open. Reserved compact schema functions unchanged.

Conditional-S3 final Linux Full signing2/build and Minimum76 pass. Joined evidence:
native-s3-conditional-create-development-1.json. All owned build containers removed.
Final sourcecaa054e and binary20fd7cd9 are the private-intent-bound condition; draft
controls are changing-source development evidence, not frozen model acceptance.

Typed write-intent history productaa1ea6d, migration controlba8761a: immutable
write_intents entries retain sequence/action/target+payload hashes/bytes/delegation
before HTTP send, independent of current/last_unknown. Shared s3_read_back matches
the retained list. Startup migrates available legacy typed entries without
inventing missing data. Validation rejects bad hashes, unknown fields, ordering,
sequence, identity conflicts and bounds. Candidate journal is checked before
assigning to parent state; capacity errors leave prior journal and intents intact.
New native control: two lost PUT responses, later known create and GET, restart,
then all three older operations verified without new PUT. A valid near-full8KiB
journal refuses the next create before HTTP and preserves exact journal bytes.
Extended legacy-current-only migration control passes. Native initial3/final2/
migration1 pass. Full305/8ignore, Minimum75, Full bins build pass. First Clippy
nonminimal_bool failure retained; equivalent is_none_or expression fixes it and
final strict Clippy passes. Linux build/retention control1 passes. This is bounded
intent retention, not durable resolution or resolved-entry reclamation; the
shared8KiB limit may be reached before32 rows. Reserved compact-schema functions
unchanged. No inference or real cloud account claim.

Write-intent retention final evidence: native-write-intent-history-development-1.json.
Linux retention1/build and Minimum76 pass. Delegated browser SIGKILL regression1
also passes after the shared HTTP journal change. All owned build containers
removed; older unattributed object untouched. No new inference/account changes.

Private write observations sourceeac0a38: Rust s3_read_back derives matching-byte/
metadata state and commits latest per-operation evidence to a separate private
native-action-observations.record before returning verified=true. It binds main
journal ID, retained intent, observer sequence and policy fingerprint; validates
exact fields, hashes/bytes and state, refuses stale/cross-journal evidence. File
8KiB/32 cap; commit failure publishes no new verified result or in-memory cache.
Historical s3_operation_status is networkless, fresh=false/policy_matches and
replay=false; delegated read-back/status checks recorded invocation context.
Native3 and final extended1 pass: success survives restart, caller verified flag
refused/no file/network change, later foreign metadata/404 replaces old success
with conflict/unknown, cache reflects negative updates, foreign journal identity
refuses before HTTP without rewriting bytes. Full307/8ignore, Minimum75, build/
strict Clippy pass. Unknown transport history is not cleared; this is durable
point observation, not pipeline auto-resume or complete remote transaction proof.
No new model inference/account claim; reserved compact schema unchanged.

Private observation final Linux build/tests2 and Minimum76 pass; owned build
containers removed. Joined evidence: native-write-observation-development-1.json.
No real-model inference/account operation.
