# Codex handoff: hrns Full to v1 (2026-10-25)

Start with the operating summary and current checkpoint below, then read
`CLAUDE.md` (rules) and `docs/product-requirements.md` (user requirements).
Use `rg` to locate the relevant sections of this long handoff and read bounded
ranges. Consult `docs/claude-handoff.md` for historical evidence,
`docs/tier-design.md` for tier boundaries, `docs/evaluation-framework.md`
before a registered evaluation, and `docs/lua-recipes.md` for Lua APIs and
examples. User-facing communication is Japanese.

## Operating summary for the next development turn

A distinct preregistered ordinary Full TUI self-development attempt on the
historical pre-scheduling source snapshot ended `partial` on its sole run.
It edited Rust/Lua/docs and added a unit test, but reported that it had not
run final checks. A separate candidate build failed: its new Rust code used
`anyhow` even though hrns has no such dependency. The independent PTY grade
was therefore not exercised. Usage was 20 requests / 175,384 measured tokens /
154.535 seconds; the TUI restored, the native broker was automatic, and no
approval wait occurred. The candidate and failure are retained under the
protected path in `eval/evidence/hrns-selfhost-agent-schedule-interpretation-1.json`.
Do not rerun or regrade this condition. `AGENTS.md` now points self-development
work to hrns's actual Rust error API and requires an affected build after the
last edit. The current main-tree scheduling implementation remains separately
verified; this attempt does not establish general self-development success.

Full Web's existing queued-job date field now rejects an invalid or elapsed
local time before an API request and shows the accepted scheduled local time
in the submission notice. A rebuilt native Web server in an actual Chrome tab
kept the job count at zero for a past date, then saved one future-dated job and
showed its time in the notice and queue row. The inline script syntax check
passed. This improves operator-visible scheduling; it does not change daemon
claim semantics or complete cross-host coordination.

Corrected the new agent `queue_job` scheduling path: omitting `delay_seconds`
now omits `not_before` from the queue submission. The prior version sent JSON
null, which the queue validator rejects, so ordinary unscheduled agent jobs
were broken despite the scheduled PTY passing. Both the delayed agent job PTY
and an unscheduled agent job with saved follow-up across worker spawn failure
now pass against the rebuilt Full binary. The earlier scheduled-only result
must not be read as evidence that the unscheduled path worked.

Full TUI agent `queue_job` now accepts optional `delay_seconds` (1 second to
30 days), passing a bounded `not_before` to the durable native parent queue.
Its existing input SHA-256 binding, ownership check, and automatic TUI result
follow-up remain on the same path. An actual PTY control submitted a delayed
agent job, observed native-parent completion, and returned to the originating
session. The new bound control passed; sequential all-feature (242 passed,
8 ignored) and no-default (53 passed) suites and strict Clippy passed. An
initial parallel all-feature run had one intermittent storage lock test failure;
that test passed in isolation and the complete sequential run passed. This
adds scheduled agent work, not distributed scheduling or Full v1 completion.

Ordinary Full TUI now accepts `/queue --in 10m PROMPT`, optionally with
`--id NAME` in either order. Relative `s/m/h/d` delays are bounded to 30 days;
the durable queue receives `not_before`, `/jobs` shows the approximate
remaining wait, and the native parent executes when due. A parser/status Rust
control, an actual PTY scheduled-without-parent control and an actual PTY
native-parent due-time completion control pass; the existing immediate queue
and external-parent controls also pass. Sequential all-feature (241 passed,
8 ignored) and no-default (53 passed) main-bin suites and strict all-feature
Clippy pass. This exposes existing native scheduling to human Full TUI use;
it does not provide distributed scheduling or whole Full v1 acceptance.

Full `exec.observe_paths` now distinguishes a confined file's confirmed
absence from a read failure. Its before/after receipt reports `created_bytes`,
`removed_bytes`, `changed_bytes`, `same_bytes`, `same_absence` or `unverified`;
only an exact missing-file error establishes absence. Observed creation or
removal of a source file now triggers the same truthful partial-result and
edit/check advice as an observed byte change. Two actual ordinary TUI PTY
controls create and remove source through `exec`, verify the matching receipt
and durable partial final; all six focused PTY controls pass. Sequential
all-feature (240 passed, 8 ignored) and no-default (53 passed) main-bin suites
and strict all-feature Clippy pass. Named-path observations do not cover other
files or transient effects, and no real-model self-host result is claimed.

Full `search_many` now reuses unused output room across its one-to-four
independent searches, including one bounded second search for an early
truncated query after later quiet results. An actual Full fixture puts a
500-line match file before and after three absent queries; both orders return
over 40 matches, keep the broad query marked truncated and stay within the
default 8 KiB output cap. Sequential all-feature (240 passed, 8 ignored) and
no-default (53 passed) main-bin suites and strict all-feature Clippy pass.
This reduces avoidable source-search clipping without measuring real-model
self-host task success; no paid inference was used.

Full `read_many` now makes one bounded second pass for clipped source ranges
after every requested range has an initial result. Unused output room from
short ranges can therefore expand a long range whether it came first or last.
The actual Full fixture tests both orders, verifies over 4 KiB of long-file
content, all short results, the long-file cursor and the 8 KiB aggregate cap.
During implementation, a first control failed because JSON null cursor values
are truthy in Lua; only numeric cursors now trigger the second pass. Sequential
all-feature (240 passed, 8 ignored) and no-default (53 passed) main-bin suites
and strict all-feature Clippy pass. The previous one-pass improvement and this
control are offline; real-model self-host efficiency remains unmeasured.

Full `read_many` now reuses output room left by earlier short source ranges
for later ranges. Each row still has a bounded allocation and its own clipping
cursor, and the encoded aggregate remains under `tool_output_bytes`. An actual
Full fixture with three short files followed by a long file returns over 4 KiB
of the last file within the default 8 KiB output ceiling; the previous fixed
split would have given that file about 1.5 KiB. Sequential all-feature (240
passed, 8 ignored) and no-default (53 passed) main-bin suites and strict
all-feature Clippy pass. This reduces one source-inspection truncation cause;
it is not a measured real-model self-host coding improvement.

The isolated executor's stdio transport now receives the invocation's
cancellation flag, including the queued Full job flag. It checks the flag
before writing a request, while waiting to write/read, and before accepting
the matching result. This lets a queued candidate validation or other stdio
command stop waiting after owner loss, while preserving its unknown-effect
semantics if bytes were already sent. A pre-send and a pipe-wait cancellation
control pass. Sequential all-feature (240 passed, 8 ignored) and no-default
(53 passed) main-bin suites and strict all-feature Clippy pass. The parent may
still have begun an already-sent command; this is not remote cancellation proof.

The queued Full Runtime's independent candidate validator now rechecks its
dispatch claim immediately before launching the isolated validation command
and before accepting its returned report. If ownership is lost after dispatch,
the candidate cannot be approved; the command's external effects remain uncertain.
The direct workspace command is still interruptible through the queued job's
cancellation watcher; this change is not an atomic external-effect fence.
Sequential all-feature (238 passed, 8 ignored) and no-default (51 passed)
main-bin suites, and strict Clippy in both configurations pass. The no-default
build's unused `Supervisor::check_owner` warning is also removed by gating
that Full-only method.

Queued Full Runtime follow-up publication now holds the local coordinator
grant lock through queue mutation and durable save, after taking the queue
write lock. All five native follow-up paths carry a `QueuePublicationGuard`
with the queued Runtime's lease fence and claim check. A queue control verifies
the grant lock cannot be acquired during publication and a released grant
rejects another submission. All 30 daemon tests and strict all-feature Clippy
pass. This closes the local grant-change window during queue publication;
already prepared snapshots and external effects remain subject to their own
uncertainty rules, and no cross-host fencing is established.

Queued Full Runtime follow-up submissions now carry their dispatch-claim check
through all five native queue paths into the queue write lock, with a second
check immediately before the durable queue save. A queue test rejects both an
already revoked grant and a grant revoked during preparation without publishing
the job. Prepared snapshots or conservative repair follow-up claims may remain
after a rejected submission.

Full Runtime's `queue_job`, `queue_pipeline`, `queue_repaired_pipeline`,
`queue_repair_chain` and `queue_harness` host entrances now check a bound
queued job's coordinator claim before requesting or submitting follow-up work,
and recheck before publication after file preparation. A focused Runtime
control binds a real queued claim and released local lease, then verifies all
five calls fail with the lease error; all 30 daemon tests and strict all-feature
Clippy pass. This narrows stale-parent publication, but a check and an external
effect are not one atomic operation and cross-host fencing remains open.

The shared queued-parent recovery now exposes an in-progress signal to Full
Web and gives Full TUI one concise recovery-start message. These states avoid
showing only a stopped parent while a background start is underway; they do
not ask for operator confirmation. Actual Web and TUI crash controls, inline
Web JavaScript syntax check and strict all-feature Clippy pass after the
change. The 85-case ordinary TUI PTY suite passed immediately before this
display change. The Web signal is an observation of the local
start thread, not proof that the native parent is ready; owner status remains
the readiness source.

The shared Full Web/TUI queued-parent recovery now treats another crash within
30 seconds of a successful start as a consecutive failure. It increases the
retry delay up to 60 seconds instead of resetting after every short-lived
parent; 30 seconds of observed active ownership resets the count. An actual
Web process control kills two successive parents, observes a third owner and
checks that the second restart was not immediate. The TUI crash control and
strict all-feature Clippy pass. This is local crash-loop damping, not a
cross-host lease or a global restart budget.

Full TUI now uses the same background queued-parent recovery as Web while it
stays open. A shared `QueueParentRecovery` checks only saved queued jobs bound
to the current parent policy, starts the native parent off the UI thread, and
backs off after errors. An actual PTY test kills the parent with a future job
queued and observes a new owner generation without executing that job; the
ordinary TUI reopen control also passes. The full 26-case Web queue suite and
strict all-feature Clippy pass after the shared refactor. Orphaned running
effects remain unknown and are not replayed.

Full Web now monitors saved queued jobs while the page remains open. If the
native parent dies and a queued job belongs to this invocation's parent
policy, a background thread restarts a matching parent with bounded retry
delay; the HTTP loop stays responsive. Startup recovery in Web and TUI also
selects matching queued jobs rather than orphaned running work or jobs bound
to another policy. An actual-process Web test kills the parent while a future
job is queued and observes a new owner generation with the job still queued;
another proves a different-policy saved job does not start a parent. Reopen
recovery, ordinary TUI queue control and the full 26-case Web queue suite pass.
All 30 daemon Rust tests and
the sequential 51-case no-default suite pass (existing unused-method warning).
This does not replay orphaned running effects or establish cross-host recovery.

Full Web queue status now derives `policy_error` from the current parent on
each read, rather than retaining an old startup error as if it were current.
When that parent stops, `submittable` recovers and the old failure is labelled
`last_parent_start_error`; the UI presents it as historical. Actual Web
process controls cover the mismatch-to-absent transition and saved job policy
waits, and the inline script passes Node syntax validation. Subsequent commits
add matching queued-parent recovery as described above.

Full Web `/api/queue` now separates cancellation permission (`writable`) from
new-work admission (`submittable`). When the active parent has a different
policy, the API returns `submittable: false` and its reason; the Web UI disables
job, pipeline and harness submissions while keeping existing-job cancellation
available. Four actual-process Web controls cover mismatched parent with and
without autostart, ordinary submission and no-exec, and the inline script
passes Node syntax validation.
This is presentation of an existing authority check, not automatic parent
turnover or distributed recovery.

One preregistered Full TUI self-development attempt with the optional coding
Lua catalog edited `/status`, ran focused/all-feature terminal and no-default
checks, and produced a durable final report within 19 requests, 167,823
measured tokens and 172.894 seconds. Execution checks passed. The independent
actual-PTY grade failed: the candidate used `実行親の設定待ち 1`, while the frozen
grader looked for literal `親設定待ち 1`. This grade is terminal failed; do not
change its grader, rerun or regrade it. The candidate stays in its protected
directory. Its unit checks do not prove the longer label is visible in the
TUI viewport. The existing main-tree implementation passed the grader before
registration. See `eval/evidence/hrns-selfhost-policy-wait-status-interpretation-1.json`.
This attempt does not establish that the compact catalog improves coding.

Full TUI `/status` now counts queued jobs bound to a different active parent
policy as a visible subset of waiting jobs. The Full Web queue overview also
shows this count, using the existing status API's per-job policy flag. This
makes a queue that cannot advance distinguishable from ordinary pending work
without changing job execution or authority. A focused Rust test covers mixed
queued/running/unknown rows and the absent-parent case; the inline Web script
passes Node syntax validation. Broader always-on recovery and Full v1 remain open.

An optional Lua `recipes/coding_toolset.lua` now sends a compact coding tool
catalog for Full repository work. Its `toolset` action switches the same saved
session to every granted specialist tool and back without changing authority.
With the current Full configuration, serialized catalog JSON fell from 22,615
to 12,487 bytes (31 to 22 schemas including `toolset`); a fixed-response
control verifies the coding → full → coding transitions. Sequential all-feature
and no-default Cargo suites and strict Clippy pass. This is an explicit recipe,
not a new default or evidence of improved real-model coding quality. A distinct
registered self-host comparison is still needed before changing the default.

Full TUI `/status` now shows the native queue parent's live/absent/lease-wait state and
counts queued, actively running and uncertain jobs. A saved `running` row with
no active owner counts as uncertain, not healthy execution. The ordinary TUI
PTY control checks the status before first queue submission and after native
parent completion. Sequential all-feature/no-default Cargo suites and strict
Clippy pass. The first PTY check failed because the appended status was beyond
the visible chat viewport; placing queue state first made it visible and the
final check passed. This improves visibility of the always-on workflow; broader
automatic recovery, distributed redundancy and Full v1 remain open.

OAuth refresh now writes a private per-action pending marker before sending the
token request and clears it only after a usable response and any rotated token
are durably handled. A restart with an unfinished request refuses automatic
replay while the operator seed is unchanged. A fault-injected restart control
and fourteen native OAuth TLS controls pass. This prevents stale-token replay
across the response-to-save crash window, at the cost of requiring operator
repair after an ambiguous transport failure. Cross-host credential coordination
and real-account acceptance remain open.
The all-feature Cargo suite had one `storage` workspace-lock test failure
(`Storage::open` reported another process using its temporary workspace);
that exact test passed in isolation. Preserve the full-suite failure rather
than claiming a clean run. The sequential no-default suite and strict Clippy
pass.

The native HTTPS broker records an observed but unpersisted OAuth refresh-token
rotation in its private action journal. A restart with the same operator seed
refuses to resend that stale token; replacing the seed clears the block. A
persisted rotated token is also used for the next in-process refresh after
access-token expiry. Thirteen native mTLS/OAuth controls passed at that checkpoint.

The native HTTPS broker can now use an optional parent-only `oauth.refresh_store`
directory for refresh-token rotation. It reuses the private, locked native
credential store, seeds it from the existing secret, persists a rotated token
atomically before sending the resource request, and resumes it in a later hrns
process. A changed operator seed resets the stored token. Without a store,
rotation blocks later refresh attempts in that process instead of resending
the stale token. Twelve native mTLS/OAuth controls pass, including rotation,
restart and no-store refusal; sequential all-feature and no-default Cargo
suites and strict all-target Clippy pass. The store is local to one filesystem;
real-account login, cross-host credential coordination and whole Full v1
acceptance remain open.

Native Docker's configured `workspace_quota.inodes` now reaches host-side
workspace inventory, staging snapshots and tar import/export bounds. It
previously changed the container tmpfs but the host stage still rejected at
4096 entries regardless of the selected value. A focused 16-versus-32-entry
control verifies staging and archive import use the selected bound. Sequential
all-feature and no-default Cargo suites and strict all-target Clippy pass.
This is a per-command Docker bound. Direct host writes and whole-workspace
lifetime quotas, high-inode resource measurements, and Full v1 remain open.

Queued Full delegation now carries the parent Runtime's live queue claim and
coordinator grant check into its Supervisor, including scoped children.
It rechecks before worker start, while waiting on the child at a bounded
100 ms interval, before protocol replies, at native browser/broker/Docker
effect stages, and before scoped input/output publication and SSH remote-run
and local output publication. The cancellation flag still stops in-flight
local transports. A Rust control proves an already revoked grant prevents
worker startup; scoped publication controls cover prepublication owner loss.
Sequential all-feature and no-default Cargo suites and strict all-target
Clippy pass. This narrows local stale-owner windows. It does not authenticate
the remote host, make external effects atomic, or resolve effects already sent.

Queued Full `host.inspect_artifacts` now passes its coordinator claim check
through input copying and native Docker execution, including container start,
import, requested command and export/commit boundaries. It previously checked
only on entry, so a stale parent could continue a multi-stage inspection.
A focused Rust control verifies an already expired owner is refused before
executor setup. Sequential all-feature and no-default Cargo suites and strict
all-target Clippy pass. This is still a local owner gate, not an atomic fence
for a command already sent or cross-host ownership.

Native SSH deployment now gathers declared remote outputs in memory, confirms
remote cleanup, and only then writes those bytes into its local scoped
workspace. Previously it wrote first and could report cleanup failure after
the files were already visible. A fake-SSH fault control forces the actual
cleanup command to fail after a completed remote child and verifies the
declared output is withheld; all five native SSH controls pass. Sequential
all-feature and no-default Cargo suites and strict all-target Clippy pass.
This fixes publication order on one host; remote effects already sent and
cross-host owner fencing remain unresolved.

Scoped Full delegation now checks parent cancellation while copying declared
inputs, gathering outputs and before each parent-workspace publication. It
keeps `artifacts_complete=false` and reports cancellation when publication
stops; already published files remain listed in the receipt. A focused Rust
control verifies that prepublication cancellation leaves an existing parent
file untouched. Sequential all-feature and no-default Cargo suites and strict
all-target Clippy pass. This is a local stale-owner gate; cancellation can
still race an atomic file write and it is not a cross-host ownership fence.

The live Standard workflow had grown to 17,076 bytes, but both candidate
validation and live-plugin loading still imposed independent 16 KiB source
limits. The same bounded 24 KiB source limit now covers both paths; the
validator's 32 KiB encoded argument envelope and workspace file limit still
apply. The no-default live hot-swap integration now exercises the actual
workflow again. The ordinary Standard coding fixture also states a larger
token allowance, so its fixed tool sequence and restart-memory assertions do
not depend on the default budget's estimated token count. The previously
observed failures remain recorded below. Sequential all-feature and no-default
Cargo test configurations now pass, as does strict all-target Clippy. This
repairs live candidate usability and test coverage; broader Full v1 work
remains open.

Delegated Full executor requests now pass the parent cancellation/deadline
check into the browser, secret broker and Docker owner-check hooks. These
previously received a no-op closure, so a queued owner's cancellation could
be missed between effect stages until the supervisor's next protocol loop.
This is a local cancellation gate, not an atomic remote ownership fence; an
already sent effect remains uncertain. The all-feature main-bin unit suite
passed (233/8 ignored), but its CLI integration suite failed one existing
standard coding workflow at the model token budget. The no-default suite
failed one live hot-swap test because its child reported a file byte limit;
this change is behind `full` and cannot affect that configuration. Preserve
both failures; do not describe either full Cargo configuration as passing.

The queued Full SSH deployment path now propagates its job cancellation flag
through bootstrap, allocation, copy and remote-file transports, checks before
remote-run and local output publication, and still performs cleanup after
cancellation. Previously the transport polled only the process-global signal,
so a lost queue lease could leave SSH setup running. Two local transport controls
cover pre-start and in-flight cancellation; four native SSH deployment cases,
sequential all-feature (233 passed/8 ignored) and no-default (51 passed)
main-bin suites, and strict Clippy pass. The remote host cannot enforce this
local flag, and an already sent effect
or the check-to-send race remains uncertain. This is a local stale-owner gate,
not distributed ownership or Full v1 completion.

The source-edit final-status rule now also covers a Full `exec` whose declared
`observe_paths` receipt proves source bytes changed. An actual PTY control
exercises command-created Rust source and observes `partial` for an implicit
final reply. Unknown command effects without a declared receipt remain unknown
to this rule. `AGENTS.md` now gives the repository's actual Rust and native
Python test locations; the previous self-development trace repeatedly searched
`tests/` for a Web control that lives in `eval/`. Its read-many calls were also
partly driven by per-range output clipping, so do not label all repeated reads
as gratuitous. No live-model retry was started for that terminal condition.

Full's ordinary TUI now treats a plain final reply after a direct source-file
write/edit as `partial` unless the agent explicitly uses `plan.finish`. The
system prompt explains the structured completion path. A resumed interrupted
turn retains the source-edit marker; a new user turn clears it. Three actual-PTY
cases distinguish implicit partial, explicit completed, and an ordinary answer
without an edit. The 87-case Full terminal suite, sequential all-feature
(231 passed/8 ignored) and no-default (51 passed) main-bin suites, and strict
Clippy pass. This prevents the precise false-completed status seen in the last
self-development attempt for direct source edits. It does not independently
grade the code, cover command-created source changes, or establish Full v1.

The preregistered one-attempt ordinary Full TUI self-development condition for
fresh read-only Web startup produced a source fix in an isolated older snapshot.
The frozen independent two-case Web grade passed after a separate candidate
build. The agent itself did not add the requested regression or run checks and
explicitly reported that work as partial, while its durable final event said
`completed`. Therefore the full development task is incomplete; retain the
protected candidate, plan, report and interpretation, and do not rerun/regrade
this condition. Usage was 10 requests / 77,999 measured tokens in 73 seconds.
The main tree already contains the independently passing fix. The next product
issue is truthful final status when a plain final answer states unfinished work;
do not infer completion from the independent grade alone.

Optional Full `delegate_docker` now refuses to start when the shared parent
budget has fewer than two model requests or 4,000 pre-request tokens remaining,
and its explicit child request allowance cannot be set to one. The child needs
one request to execute and a later request to finish; an offline parent→tool
control confirms the rejection occurs before publication. This prevents another
known incomplete-start class, but it does not make the prior failed live attempt
pass or establish general self-host reliability.

Full Web `--read-only` startup now leaves an absent default workflow directory
untouched. It exposes no saved graph in that case and can still inspect an
existing operator graph. Two native Web controls cover the absent and existing
cases. This allows read-only deployment on a filesystem where configuration
creation is unavailable; it does not change the default writable workflow.

Full Web now reports workflow editing as unavailable under `--read-only`, rejects
workflow saves server-side, and disables the Workflow tab's editing controls and
node dragging while keeping inspection and navigation available. A native Web
regression checks that an existing operator flow remains visible and unchanged
after a rejected save. This enforces the invocation's authority limit; it does
not complete broader Web workflow or Full v1 acceptance.

The ordinary Full TUI now reads the structured child result for `delegate` and
`delegate_docker` before coloring the tool outcome. A returned tool call with a
failed child is red, a partial or blocked child is yellow, and unpublished
outputs are explicit; `/tools` uses the same outcome. The earlier real-model
Docker attempt remains failed and unchanged. A focused Rust control and an
actual-PTY partial-child control cover the display and terminal restoration.
This corrects human-facing status, not child completion or Full v1 reliability.

The sole preregistered real-model ordinary Full TUI `delegate_docker` condition
failed. The model selected the scoped Docker tool, its child ran one command
with exit 0 and confirmed cleanup, then could not make its finish request:
the model had explicitly narrowed the child's token threshold to 1,500, and
its first response used 2,766 measured tokens. The child returned failed,
no output was published, and the parent read found no result file. The parent
reported this failure accurately; terminal settings restored. The frozen
runner also missed the broker receipt because native startup moved its socket
directory to `/tmp` when TMPDIR was too long. The report remains failed and
unchanged; a separate postmortem receipt proves 4 requests / 21,163 measured
tokens, and an interpretation records the observation gap. Do not rerun or
regrade this condition. The tool now requires a minimum 4,000-token allowance
when the model explicitly sets one and explains why; omitting it still inherits
the parent grant. The future runner locates its live TUI process and copies the
broker receipt before exit. Offline grader, actual-PTY Docker and focused Lua
controls pass. This prevents the observed 1,500-token request but does not
establish real-model success, general self-host reliability or Full v1.

Full TUI `/status` and its wide-screen ACCESS sidebar now report the optional
scoped Docker child route when a parent-configured image is available; a zero
delegation budget and `/exec off` are also shown as unavailable/disabled. An
actual PTY control ran `delegate_docker` through the ordinary TUI with a pinned
installed image, published only the declared output, showed the correct status
and restored terminal settings. Two headless Docker controls and the default
TUI status regression pass. No hrns containers remain after the controls.
Sequential all-feature main-bin tests (230 passed/8 ignored), no-default tests
(51 passed) and strict Clippy pass. This does not make scoped Docker the default
or establish general self-host coding reliability. No paid inference was used.

Ordinary Full now offers `delegate_docker` only when the parent configured a
pinned Docker image and granted local execution. The Lua tool sends exact
input/output mappings through the existing native scoped deployment path;
children execute commands in Docker, share the parent model budget and publish
only declared outputs after a completed result. It does not silently expand
ordinary `delegate exec=true` or require Docker at default startup. Focused
Lua authority/schema controls and two offline native parent→child controls
passed with an installed immutable image: a real command published one declared
output with cleanup confirmed, and a partial child published none. Sequential
all-feature main-bin tests (230 passed/8 ignored), no-default tests (51 passed)
and strict Clippy pass. This is
optional scoped delegation, not whole-project child access, general self-host
coding quality or Full v1 completion. No paid inference was used.

The ordinary Full TUI wide-screen sidebar now shows saved-plan progress and
the current unfinished item, using a bounded read-only snapshot. It refreshes
while a worker runs and reloads immediately on session switch, avoiding stale
cross-session display. `/plan` remains the detail view; absent plans get an
explicit sidebar label. Actual PTY controls cover the progress display,
session isolation, the detail view during an active worker and uninterrupted
completion. Sequential all-feature main-bin tests (228 passed/8 ignored),
no-default tests (51 passed) and strict Clippy pass. This improves human
visibility but does not prove broader self-host coding reliability or finish
Full v1. No paid inference was used.

The Full TUI self-host evaluator now accepts the durable final event's actual
status (`completed`, `partial`, `blocked`, `failed`) when waiting for the screen
to settle. A partial final remains a failed development outcome through the
explicit `completed_result` check, while its source diff and usage can be
collected without a misleading missing-`終了 0` exception. This is a future
runner correction only; the frozen `/plan` attempt and report remain unchanged.
Six offline runner controls, including an actual terminal turn, sequential
all-feature main-bin tests (228 passed/8 ignored), no-default tests (51 passed)
and strict Clippy pass. The running TUI help/error text also lists the usable
`/plan` command. No paid inference or product completion claim.

The preregistered ordinary Full TUI self-development condition for a saved
`/plan` view failed on its sole attempt: 13 measured requests / 128,734 tokens
/ 124.009 seconds, zero source diff, durable `partial` final event and terminal
restoration. The runner expected `終了 0` and reported a missing marker after
the partial result; no candidate existed for independent grading. Keep its
plan, failed report, interpretation and protected snapshot; do not rerun or
regrade the frozen condition. Separately, the main tree now provides `/plan`
for the current session with statuses/evidence, an explicit empty view and
an unlocked bounded snapshot read so the view works during a running worker.
Actual PTY controls cover running, session isolation and reopen; the frozen
grader passes only as a manual implementation control. Sequential all-feature
main-bin tests (228 passed/8 ignored), no-default tests (51 passed) and strict
Clippy pass. This is product progress, not a successful self-development
attempt or evidence of general self-host coding reliability. Full v1 remains
open.

Full TUI now distinguishes direct local `exec` from delegated child `exec` in
`/status` and its wide-terminal ACCESS sidebar. With default full access and
no isolated executor, direct commands remain enabled while child commands
show unavailable; `/exec off` disables both. A focused Rust control covers
default, configured executor and disabled cases. An actual PTY startup/status/
toggle control plus active-worker and saved-session status regressions pass;
sequential all-feature main-bin tests (228 pass/8 ignored), no-default tests
(51 pass), and strict Clippy pass. This makes the prior self-host delegation
limit visible to the person using Full; it does not provide the missing
isolated executor or establish broader self-host coding reliability. No paid
inference was started.

Full compaction now puts the bounded prior-read range index into the saved
compacted conversation as well as the summarizer input. The model may omit a
range from its prose summary; the deterministic index still survives. A Full
CLI control uses a deliberately range-free model summary and verifies the
range in the saved state. Additional child controls exposed an existing fixed
quarter-context reservation that stopped an anchored child even when a shorter
summary would fit; anchored compaction now reserves the original task first
and shrinks only its summary allocation. The first broad capacity guard caused
one ordinary auto-compaction regression, so it was restricted to anchored
contexts. All seven selected CLI compaction and three child compaction tests,
sequential all-feature main-bin tests (228 pass/8 ignored), no-default tests
(51 pass), and strict Clippy pass. No live-model efficacy claim or inference.

Full's compaction input now carries a bounded, deterministic index of prior
completed `read`/`read_many` calls: paths and requested line ranges only. This
survives clipping of the old conversation transcript and gives the summarizer
an accurate starting point for the next edit without inventing source content
or a successful read. An actual Full CLI test verifies a prior `read_many`
range remains visible after clipping; all seven selected compaction controls,
sequential all-feature main-bin tests (228 pass/8 ignored), no-default tests
(51 pass), and strict Clippy pass. This is a context-retention improvement, not
measured proof of fewer inspection calls or completed self-development. No
model inference was used.

The ordinary `delegate` tool now also narrows its advertised `exec` argument
to `false` when this invocation has no isolated executor. With an executor,
the boolean remains unrestricted. Focused Lua controls verify both generated
schemas and the earlier no-save preflight; sequential all-feature main-bin
tests (228 pass/8 ignored), no-default tests (51 pass), and strict Clippy pass.
This prevents an unavailable delegated execution from being offered as a model
choice, but does not provide an executor or prove a real-model self-host gain.
No model inference was used.

The ordinary `delegate` tool now states whether `exec=true` is available in
this invocation, based on inherited execution authority and an isolated
executor route. When unavailable, its Lua preflight rejects the request before
incrementing or saving child sequence state. A focused Lua control verifies
the unavailable description, rejection and zero saves; sequential all-feature
main-bin tests (227 pass/8 ignored), no-default tests (51 pass), and strict
Clippy pass. This addresses one wasted call in the failed TUI self-development
trace, but does not supply a default isolated executor or establish that the
model will choose direct foreground tools. No model inference was used.

The direct queued-parent browser now passes its grant through native Docker
container creation and start, closing the startup interval before DOM-step
checks begin. An actual Docker owner-loss control rejects startup after
container creation, verifies the browser handler never runs, and confirms
cleanup. The existing real Chromium certificate-login/form/PDF control passes;
sequential all-feature main-bin tests (226 pass/8 ignored), no-default tests
(51 pass), strict Clippy and all-feature build pass. The already-started browser
still requires effect-by-effect checks and uncertain effects stay unknown.
Delegated children inherit cancellation without a separate coordinator grant.
No model inference was used.

The direct queued-parent native Docker tool path now checks its coordinator
grant before container creation, start, workspace import, requested command,
workspace export and final workspace commit. Cleanup still runs after a lost
grant. An actual Docker control rejected the grant after creation and verified
that the requested command did not run and the container journal ended removed.
Sequential all-feature main-bin tests (226 pass/7 ignored), no-default tests
(51 pass), and strict Clippy pass. Delegated children and the executor-server
path still inherit cancellation without their own coordinator grant. These
checks do not atomically fence a command already started or provide cross-host
ownership. No model inference was used.

The native parent `hrns-broker` now checks the queued coordinator grant just
before every HTTPS send, including OAuth refresh, a transient GET retry and
login/retry recovery. The direct queued-parent browser path passes the same
check through its broker fetch/download requests. If the grant is already lost
at this boundary, the pending action is recorded as `not_sent`. An actual
daemon test held the first 503 response, expired the grant while the daemon
was stopped, then resumed it: no second GET was sent and the queue job remained
`unknown`. Existing login/reauthentication and killed-parent broker controls,
the actual Chromium login/PDF control, sequential all-feature main-bin tests
(226 pass/6 ignored), no-default tests (51 pass), strict Clippy and all-feature
build pass. Delegated children still inherit cancellation without their own
coordinator grant. This does not atomically fence a request already sent or
provide cross-host ownership. No model inference was used.

The direct queued-parent `browser_run` path now checks its coordinator grant
before each DOM step and before every parent HTTPS fetch or download inside
one browser call. This narrows the interval in which an owner that lost its
grant could start a new browser effect. An actual Chromium login/PDF control,
sequential all-feature main-bin tests (226 pass/6 ignored), no-default tests
(51 pass), and strict Clippy pass. An actual daemon/browser fault control held
the first HTTPS response, stopped the owner until its observed lease deadline
passed, then resumed it: no later form POST occurred, the job read back as
unknown, and Docker cleanup completed. The cancellation watcher also
participates, so this result does not isolate the synchronous check; already
sent effects remain unknown after owner loss. Delegated-child browser calls
use inherited cancellation without a separate grant. This is local fencing
progress, not cross-host takeover. No model inference was used.

Full TUI and Web now reconstruct an accepted queue watch from a durable
successful `queue_job`, `queue_pipeline`, `queue_harness`,
`queue_repair_chain` or `queue_repaired_pipeline` tool-result event, even if
its separate watch append is missing. The parser requires a recognized tool,
non-error result, bounded JSON, valid job ID and an explicit watch-persistence
flag; the existing start/prompt record still prevents replay after delivery.
An actual PTY restart control removed only the separate watch from the saved
journal and received the queued result once; a Web restart control, focused
Rust control, sequential all-feature main-bin tests (226 pass/6 ignored),
no-default tests (51 pass), and strict Clippy pass. If neither watch nor tool
result was durably saved, this cannot infer an accepted job; `/job ID` remains
the recovery path. No model inference was used.

When a Full TUI worker successfully queues a job but fails to append its
session's durable watch, the TUI now keeps the accepted job tracked and,
after the worker exits, retries saving the watch to its original session.
A successful retry restores automatic continuation association; repeated
storage errors remain visible and are retried while the TUI runs. A focused
Rust saved-watch control, the actual PTY queued-followup restart control,
sequential all-feature main-bin tests (225 pass/6 ignored), no-default tests
(51 pass), and strict Clippy pass. That earlier PTY control covered ordinary
persistence, not an injected worker append failure. The later saved-tool-result
recovery above narrows the crash window; a job with no durable session receipt
remains inspectable by ID. No model inference was used.

A distinct registered Full Web real-model condition passed on its sole attempt.
The physical editor saved a navigate/snapshot plan; the model edited that saved
file to insert `fill #user=alice`, ran the revised file once with its new SHA-256,
and the editor reloaded the three-node graph. Native Chromium completed all
three operations; the durable and visible final response reported the filled
field and submit button ID. Usage: 7 requests / 16,539 measured tokens /
34.814 seconds. No approval event or UI error. The browser tool now returns
the actual saved plan path and SHA-256 it read; an actual fixed-response
edit-then-run control also passes. Plan/runner were committed and pushed before
inference. Evidence: `eval/evidence/native-web-browser-plan-revision-{plan,development,interpretation}-1.json`.
Do not rerun or regrade. The evaluator retained check receipts and bounded
final text, not a full transcript; the synthetic form was not submitted. This
one condition does not prove general browser repair, real accounts, runtime
fault recovery, distributed ownership or Full v1.

Full TUI `/jobs` now treats an ownerless `unknown` result as the primary job
status even if a pipeline, harness or agent outcome was saved earlier. It
shows `unknown · 効果不明` in the list and detail header, matching the Web list's
uncertainty priority. The focused Rust control initially exposed an older
assertion expecting bare `unknown`; after updating that assertion, the control,
sequential all-feature main-bin suite (224 pass/6 ignored), no-default suite
(51 pass) and strict all-target Clippy pass. No live inference was used. This
does not reconcile unknown effects or establish general self-host reliability.

Full Web's queue list now gives an ownerless `unknown` job's execution status
precedence over a saved pipeline or harness outcome. A real Chrome control
shows `Unknown · effects may have occurred` when an API row reports
`status=unknown`, `recorded_status=running`, and a saved completed pipeline
outcome. The first test attempt had a fixture URL pattern that missed the
cache-busting query and saw the real empty queue; after correcting that
fixture, the control passes. This is truthful list display, not effect
reconciliation. No model inference was used.

Full Web's parent-job result now displays the recorded reason when a repair
follow-up is `unknown`, including an absent queue owner and possible effects.
The actual Chrome repair-follow-up flow passes after rebuilding the embedded
UI binary. The first run used a stale binary and failed the new assertion;
that observation is retained here. This is an operator visibility improvement,
not effect reconciliation or permission to replay an uncertain job. No model
inference was used.

The optional `recipes/approval_gate.lua` policy now guards Full's `edit_many`
alongside single-file editing. A real Web fixture confirms a two-file edit
does not happen before approval and does happen after the user submits its
one-time code; a separate no-plugin Web server confirms the default still
edits without a harness approval prompt. The existing explicit-policy and
denial controls also pass. No live inference was used. This fixes the direct
multi-file bypass in the opt-in recipe; it does not change Full's default
full-access behavior or establish broader approval coverage for indirect tools.

The current TUI/Web/daemon shared-queue actual-process suite passes all 24
cases. Its selected-parent-policy control had expected a bare manually started
daemon to differ from Web's implicit flow; the intended product change now
gives them the same flow. The control now launches an explicitly `--no-exec`
parent so it still proves that a saved Web job waits for the selected authority
and later runs under the matching parent. No model inference was used. This is
an integration regression check, not evidence of general self-host coding or
cross-host queue ownership.

The prior Web/manual-daemon implicit-flow alignment exposed a Full TUI regression:
the ordinary TUI still computed a no-flow policy, so its queued typed repair
could fail parent startup. The TUI now prepares the same implicit flow when it
has a usable queue; if its HOME cannot hold private queue/flow state, ordinary
chat stays available and the queue is disabled with a visible error. Actual
Docker confined-repair positive and browser-surface negative controls pass.
The 81-case actual-PTY suite exposed stale test timing and display assumptions:
Ctrl+C polling must drain the PTY; spawn-failure recovery now uses a delayed
Lua scheduling policy instead of stopping a parent during foreground state
save; and orphan-usage overlay close waits for a new MESSAGE frame. The focused
cases and final full 81-case actual-PTY suite pass. Sequential all-feature
main-bin tests (224 pass/6 ignored), no-default tests (51 pass), and strict
all-target Clippy pass. No paid inference was used. The earlier whole-PTY
attempts with three and then one failures remain development observations;
the final 81-case run is the verified current result.

Full TUI `/jobs` now marks a recorded repair plan whose suffix may have started
but has no saved suffix report as `修復後半の効果不明` in the list and job notice. The
detail view already showed the unknown effect and withheld repeat submission;
this makes the blocker visible before opening the job. A focused Rust control
passes. This improves operator visibility only; it does not verify effects,
authorize replay or complete autonomous runtime repair. No paid inference was
used.

The documented manual `hrns --daemon QUEUE --root PROJECT` path now initializes
the same implicit Full flow as Web when the flow extension is enabled. Previously
Web's first startup gave queued jobs a flow-bound parent policy but a manually
started daemon without `--flow` had a different identity, so it could not serve
them. Web and daemon share the default flow preparation; an explicit flow still
selects its own file. The real Chrome queue case now launches the parent without
`--flow` and completes the job. All 11 Chrome cases, sequential all-feature
main-bin tests (224 pass/6 ignored), no-default tests (51 pass), and strict
Clippy pass. No paid inference was used. Existing running parents should be
restarted deliberately when changing this binding; interrupted effects remain
unknown and are not automatically replayed.

Full Web and a manually launched daemon now compute the same parent policy for
the same flow directory reached through a filesystem alias (for example macOS
`/tmp` and `/private/tmp`). `policy_identity` resolves only the flow parent,
matching Web's existing path handling while retaining the flow leaf and all
other authority fields. The real Chrome queue test now deliberately passes the
unaltered `/tmp` path and verifies job execution and display. Sequential
all-feature main-bin tests (224 pass/6 ignored), no-default tests (51 pass),
and strict all-target Clippy pass. No paid inference was used. An existing queue
whose policy was recorded under an aliased spelling may report a policy change
on its first restart under this version; inspect that queue before resuming
work rather than treating the prior identity as equivalent without evidence.

Build/size observation on the 64 GiB macOS arm64 host (current source,
2026-10-29): a one-file Rust mtime rebuild of Full debug took 8.71s; the
all-feature main-bin test took 40.07s including that rebuild or 11.24s warm;
no-default main-bin test took 6.09s warm. A clean isolated Full release build
took 61.39s and produced 6,339,216 bytes; Standard HTTP in the same target
after Full took 22.13s and produced 3,066,480 bytes. Tracked Rust is 1.35 MB
/30,259 lines, Lua 266 KB/4,785 lines, UI 85 KB/615 lines; tracked eval is
60.3 MB. Local `target/` occupies about 23 GB, mostly debug artifacts.
Full commands, method and caveats: `eval/evidence/build-footprint-20261029.json`.
The isolated temporary build directory was removed. These data favor keeping
product scope intact while auditing old build artifacts separately; no
performance or binary-size advantage was inferred from the one-host sample.

Queue usage observation now calls out an owner-absent running job even when no
completed-job ledger exists yet: CLI/Web status expose a derived count, Full
TUI `/jobs` leads with a visible unknown-usage warning, and Web Fleet appends
the same warning to its totals. The projection never rewrites the durable job
or fabricates spent tokens. Actual PTY and CLI/Web orphan controls pass;
sequential all-feature (223 pass/6 ignored), no-default (51 pass) main-bin
suites and strict Clippy pass. No paid inference was used. This closes an
observability gap, not the missing remote-effect or actual billing proof.

The native always-on queue now durably accumulates each executed job's recorded
requests/tokens across later archival. Web Fleet and Full TUI `/jobs` show that
aggregate, with estimated/incomplete/unreported and pre-existing-history flags;
it is not a currency bill or a token spending cap. A failed or cancelled
running job without usage increments the unreported count, while a job
cancelled before execution is not counted. Focused Rust archive/legacy checks,
actual PTY queue execution and real Chromium Web queue execution pass. Sequential
all-feature (223 passed/6 ignored) and no-default (51 passed) main-bin suites
pass; strict Clippy passes after collapsing one validation condition. No paid
inference was used for this change. The ledger starts from its first executed
completion on old queues and marks earlier history unknown.

User cost direction (2026-10-29): paid inference is allowed, but warn before a
planned or observed cumulative estimate reaches JPY 10,000. State clearly when
only an estimate is available; Cloudflare invoice access has not been verified.
Continue preregistered, bounded one-attempt evaluations under `CLAUDE.md`; do
not turn this preference into an implicit human approval wait in the product.

Full TUI `/jobs` now displays the durable queue's model-call reservations,
lifetime call limit (or unlimited), unused refunds and exhaustion state. It
explicitly distinguishes request grants from tokens and billed currency. An
actual PTY queue job verified the before-parent and after-execution displays;
sequential all-feature main-bin (222 pass/6 ignored), no-default (51 pass) and
strict all-target Clippy pass. The display does not itself impose a token or
currency ceiling, and old queues may lack a budget record.

The real Chromium Web suite now passes all 11 cases. Its three queued-parent
failures came from fixtures launched under a different parent policy: the
daemon had a separate fixture and omitted Full Web's implicit flow; on macOS,
`/var` and `/private/var` also changed the policy hash for the same flow file.
The tests now pass the same fixture and canonical flow path to the daemon.
The Workflow case now uses the current tools textarea and `completed` result
label. Web repair submission now awaits its queue refresh and explicitly marks
the follow-up submitted, removing a browser race before the source is reopened.
No live inference was used. Parent policy binding was preserved.

Full Web's session header now shows recorded session token/request usage and
the configured per-turn request/token thresholds from `/api/sessions`. It
labels the token limit as a pre-request check that the final response can
exceed, so it is not presented as a currency bill or hard spend cap. The
focused real Chromium session control and strict all-target Clippy pass; no
live inference was used. The previously reported four broader browser failures
were resolved as described above.

Full Web's queue result now treats a recorded repair follow-up as already
submitted: it hides the duplicate submission action, shows unknown effects
explicitly, and links directly to the follow-up job result. The existing
Chromium repair-flow control was extended to exercise submission, reopening
the source, and navigation to the follow-up; it passes with no live inference.
The queue's durable one-use claim remains the enforcement boundary.

Latest checkpoint (2026-10-29): the registered ordinary Full TUI self-host
`reopen_partial_resume_status_self_development` attempt failed. Its sole run
made no source edit, used 15 requests / 156,690 measured tokens (over the
150,000 pre-request threshold), and therefore did not run the frozen functional
grade. Preserve its plan, development report, interpretation and protected
clone; do not rerun or regrade. The product fix was then made separately:
ordinary TUI startup and session switching now display the durable partial,
blocked or failed result with a `/continue` action. A focused actual PTY
reopen/switch control and Rust state test pass. Sequential all-feature (220
passed, 6 ignored) and no-default (51 passed) main-bin suites and strict Clippy
pass. Repository-wide `cargo fmt --check` still reports pre-existing formatting
differences outside this change. This manual fix does not count as a self-host
success or prove broader self-host coding reliability.

The retained self-host transcript shows the agent spent 13 tool calls mostly
inspecting source/docs/tests, including repeated broad shell searches after a
compaction summary already identified the target file and missing ranges; it
never edited. Full's advisory work-progress message now names `edit` and
`edit_many` for a known correction and asks for only the exact missing range
before an edit. The two focused offline CLI controls pass, as do sequential
all-feature (221 passed, 6 ignored) and no-default (51 passed) main-bin tests
and strict Clippy. No live-model reattempt or efficacy claim was made; the
failed condition remains terminal. Cost review remains a reason to keep
further live evaluations on hold while offline product work continues.

The native repair queue now records a durable one-use followup claim for each
source repair job before publishing its continuation. A second submission from
TUI, Web or model tools is rejected under the queue lock, including after the
first followup is archived; an interrupted publication remains conservatively
unknown. Queue results recover the claimed followup from its archive or show
unknown when its result is absent. TUI summaries and job details show an
already-submitted followup and stop offering `/pipeline --repair` for it; Web
returns a conflict. Focused queue/Web tests and the actual ordinary TUI
repair-flow fixture pass. Sequential all-feature (221 passed, 6 ignored) and
no-default (51 passed) main-bin suites and strict Clippy pass. This guards
duplicate suffix submissions locally; it does not establish remote effect
reconciliation or distributed one-owner execution.

The duplicate-followup refusal now carries a typed queue error. If a Web
submission passes its early source-result check but loses the queue-lock race
to another continuation, the Web boundary maps that refusal to HTTP 409;
unrelated storage or validation failures still surface as errors. Focused
queue/Web controls and strict Clippy pass. No live inference was used.

Full's `/jobs` list now shows each job's recorded token total when available,
marking estimated or incomplete usage explicitly. This uses the existing
queue usage receipt; missing usage remains undisplayed. A focused row-order
and usage-label test, sequential all-feature (221 passed, 6 ignored) and
no-default (51 passed) main-bin tests, and strict Clippy pass. Token counts
remain usage evidence, not a currency bill or a hard cost ceiling.

Current-source macOS arm64 release footprint (commit `3e0608c`): Standard
HTTP is 3,066,480 bytes and Full is 6,322,688 bytes. Default-selected Lua
source totals are 112,002 bytes for Standard and 242,998 bytes for Full with
the broker module; all distinct Lua sources embedded in Full total 273,593
bytes. These Lua source sizes are already represented inside the binary and
must not be added to its size. Evidence and build commands:
`eval/evidence/macos-arm64-standard-full-size-2.json`.

The Full TUI `/status` command now reports the same durable incomplete result
shown on reopen, instead of claiming waiting for a saved partial/blocked/failed
session. The actual PTY reopen/switch/status and active-worker status controls,
the focused Rust state test, and strict Clippy pass. This is a display
consistency correction; it does not resolve the broader self-host or automatic
runtime-repair acceptance gaps.

`/status` also shows the configured per-turn request/token thresholds alongside
session-cumulative usage. It labels the token threshold as a pre-request check,
because the final in-flight response may exceed it. Focused Rust status and
actual PTY idle/active controls plus strict Clippy pass. This is visibility,
not a hard charge ceiling or a measured billing result. Following the user's
cost concern, no further live-model evaluation was started in this checkpoint.

The target remains the whole Full v1 product in `docs/product-requirements.md`:
ordinary Full startup is a usable coding-agent TUI; the same native parent also
runs generated and measured Lua workflows, always-on queue work, deployment and
recovery. Python may assist evaluation/tests/builds but must leave product runtime.
Default headless execution has full access and no harness-level human approval
wait. Preserve parent credentials, bounded authority, truthful unknown outcomes,
and every preregistered live attempt. Do not treat a passing component check as
whole-product acceptance.

Current shortest path to user value: extend the passing isolated-clone Full TUI
self-development tasks to broader coding work, and join that experience with
always-on generation and runtime repair. An ordinary TUI six-new-Lua generation
through queued six-stage deployment condition passed once with durable route and
usage evidence; the previous inconclusive and failed conditions remain retained.
General self-host reliability, autonomous foreground planning of runtime repair,
distributed coordination, real cloud accounts and whole-product limits are open.
For a task,
read the checkpoint bullets below that concern its files, then use `rg` to find
specific history and evidence rather than dumping this whole long document into
one tool result. This navigation note does not replace `## Remaining work, in
order` or the product requirements.

## Current checkpoint (supersedes historical progress notes below)

- Full Web's `/api/sessions` now exposes the current foreground run's durable
  `result_status` separately from process `exit_code`; its session header uses
  completed/partial/blocked/failed/queued or an explicit missing-result label
  after a zero-exit worker. Nonzero process exits retain their exit display and
  diagnostics. The same typed final-event reader is shared with TUI, so an
  unknown status is not treated as a completed final. Two actual Web API cases
  cover partial and ordinary completed results; all 18 Web integration cases,
  sequential all-feature (220 passed, 6 ignored) and no-default (51 passed)
  main-bin suites, strict Clippy and inline JavaScript syntax check pass.
  This is user-visible status propagation, not full Web workflow acceptance.
- Full TUI now reads the current run's durable final event status when a
  foreground worker exits. An explicit `partial`, `blocked` or `failed` result
  shows a distinct screen status instead of generic `終了 0`; a queued handoff
  says it is waiting for the parent, and an unknown/missing final record is
  visibly distinct. Legacy `done` events without a status remain completed.
  The shared final-event boolean used by Web still treats recorded partial
  outcomes as final while rejecting unknown statuses. A real PTY partial case,
  normal-turn and queue-handoff controls, sequential all-feature (220 passed,
  6 ignored) and no-default (51 passed) main-bin suites, and strict Clippy
  pass. This improves result visibility.
- Full's interactive `plan.finish` now accepts an explicit
  `finish_status=partial|blocked|failed` while plan items remain unfinished.
  The persisted `done` event carries that status, the visible final text is
  prefixed with it, and a `plan_incomplete` event records pending task IDs.
  An unqualified completion still defers. This closes the concrete previous
  self-host failure where the model gave a truthful unfinished report in the
  last request, but unfinished plan items deferred it and the broker stopped
  without a durable final result. Two actual native Full fixture controls
  exercise accepted partial and rejected premature completion. This is an
  outcome-reporting correction, not evidence that the failed coding task was
  solved or that Full self-host reliability improved.
- A distinct preregistered Full TUI self-development attempt for `/jobs`
  newest-first ordering failed before editing: 14 requests / 121,028 measured
  tokens / 131.839 seconds, zero diff, no durable final event, terminal
  restored. The model spent the run on source exploration and a plan; one
  `delegate` call with execution was rejected because no isolated executor was
  configured. No independent candidate grade was run. Preserve the plan,
  failed development record, interpretation and protected snapshot under
  `eval/evidence/hrns-selfhost-jobs-newest-*`; do not rerun or regrade. The
  main-tree correction separately orders active `/jobs` rows newest first,
  keeps archives below and keeps the existing ID-based refresh selection.
  A focused Rust ordering test passes. The `delegate` tool now explains its
  isolated-executor requirement for `exec=true`. Sequential all-feature
  (220 passed, 6 ignored) and no-default (51 passed) main-bin suites, strict
  Clippy and the existing 78-case Full PTY suite pass. The first all-feature
  run had one unrelated ephemeral-storage lock test failure; its focused
  rerun and one complete rerun passed, so retain that intermittent observation
  rather than claiming an unqualified first-pass green result. This does not
  establish broader self-host coding reliability.
- A current Full macOS ARM64 release was run through ordinary TUI default
  queue submission with an offline fixed response. The detached queue parent,
  queued worker and command child all appeared while the TUI remained open;
  the job returned and terminal settings restored. Across 32 process-tree
  samples, summed RSS peaked at 23,696 KiB. See
  `eval/evidence/full-tui-queued-job-offline-tree-1.json` and its evaluator.
  This excludes real inference broker, Docker, browser, cloud and Pi; summed
  RSS double-counts shared pages and is not a whole-product resource ceiling.
- Ordinary Full TUI now accepts `/queue PROMPT` while a foreground agent is
  running. The command saves and watches the job without stopping that agent;
  when autostart is enabled, the TUI starts the queued parent after the
  foreground worker releases its workspace lock. A failed submission keeps
  the editable draft. The idle and running paths share one submission helper,
  and running slash completion/help include `/queue`. An actual PTY check
  observes foreground completion without interruption and later queued-job
  completion. The 78-case Full PTY suite, sequential all-feature (219 passed,
  6 ignored) and no-default (51 passed) main-bin suites, and strict Clippy
  pass. This is same-host TUI/queue integration, not cross-host coordination.
- At source `6beae96`, comparable macOS ARM64 stripped release binaries are
  3,066,480 bytes for Standard+HTTP and 6,322,688 bytes for Full (a
  3,256,208-byte difference). This replaces the cross-platform comparison
  caveat in the prior user answer with a same-target measurement; it is disk
  size only. See `eval/evidence/macos-arm64-standard-full-size-1.json`.
- A distinct current-source Standard ARM64 Pi Zero 2 W offline task-mode
  comparison exercised eight simultaneous processes with a real eight-second
  `/bin/sleep` child effect in each. Both default `resource_level:0` and opt-in
  level 3 completed 8/8 tasks and 8/8 returned exec effects. Level 0 sampled
  parent RSS sum peaked at 21,876 KiB and parent-plus-direct-child RSS at
  35,556 KiB; level 3 peaked at 21,572 and 34,976 KiB, respectively, in
  separate 36-sample short runs. Level 3 used three fixture requests per
  process versus two at level 0. A separate HTTP stub run observed the level 3
  prefetch note, but its unlabelled request log cannot independently establish
  the baseline comparison. See
  `eval/evidence/pi-standard-active-boost-offline-1.json`. No raw time series
  was retained; do not infer a memory advantage or whole-product bound.
- The Full PTY test helper now probes its selected binary with
  `--preset full --list-tools` before opening a terminal. A Standard binary
  fails immediately with a Full build command instead of producing many
  unrelated UI failures. Failed-test cleanup now clears an unsent composer
  draft before `/quit` and tolerates a process-group signal race; an actual
  unsent-draft cleanup exited in 0.059 seconds with no child left for that
  workspace. The ordinary TUI `/help` ends with a visible compact key summary,
  since the long command list scrolls its first key descriptions out of the
  viewport. Two old startup-error PTY tests now clear their preserved draft
  before intentionally exiting. The first broad PTY run exposed three such
  failures; a second exposed two `Delete/Ctrl+D` help-visibility subcases.
  After those specific corrections, all 85 Full PTY cases pass. Sequential
  all-feature (219 passed, 6 ignored) and no-default (51 passed) main-bin
  suites and strict Clippy pass. Python changed only in evaluation tooling;
  the product change is the TUI help summary. This does not establish broader
  model coding reliability.
- A distinct preregistered ordinary Full TUI self-development condition for
  idle `Ctrl+C` with an unsent draft passed its frozen two-case independent
  actual-PTY grader once. The sole candidate edited `src/terminal.rs` and an
  actual PTY regression in an isolated source snapshot. It used 12 requests /
  100,395 measured tokens / 288.541 seconds, within its frozen budgets; one
  broker ran, the terminal restored and no approval wait occurred. The model
  truthfully reported its broad self-check incomplete after a timed-out PTY
  command; that command is not a pass. The focused candidate test and the
  independent grader passed with the candidate's Full binary, then the exact
  diff was adopted into the main tree. Idle `Ctrl+C` now keeps a nonempty
  composer draft; empty composer still exits, and foreground `/jobs` interrupt
  remains intact. After adoption, sequential all-feature (219 passed, 6
  ignored) and no-default (51 passed) main-bin suites, strict Clippy and two
  actual PTY controls pass. Preserve the plan/development/interpretation and
  protected clone named in
  `eval/evidence/hrns-selfhost-idle-ctrl-c-draft-interpretation-1.json`; do not
  rerun or regrade. This one small coding success does not prove general
  self-host reliability or Full v1.
- The same current-source Standard ARM64 binary and fixed eight-process
  headless Pi workload were also run with opt-in `resource_level:3`. All eight
  returned one successful exec receipt and a done event. The 52 sampled
  parent RSS sums peaked at 21,232 KiB with all eight present, versus 21,324
  KiB in the earlier default run. This fixture only loads the boost module;
  it does not exercise prefetch, edit-triggered checks or reviews. A separate
  task-mode attempt did not sustain the intended command load and its RSS
  samples are excluded. See `eval/evidence/pi-standard-boost-offline-1.json`.
  Do not infer a memory advantage or a whole-product bound from the small
  difference between short runs.
- Owner-controlled Full queue updates now hold the coordinator's local
  per-workspace grant lock through the queue's atomic record replacement,
  taking locks in queue-write-then-grant order and rechecking the grant just
  before save. A competing local owner cannot acquire the next generation
  between that validation and publication. The focused test observes the
  grant lock held inside an update, then releases the grant and verifies a
  stale update cannot publish. Sequential all-feature (219 passed, 6 ignored)
  and no-default (51 passed) main-bin suites, strict Clippy and an actual
  binary SIGKILL/standby takeover control pass. This is same-host
  serialization; remote coordinator transport, shared queue authority and
  fencing external effects across hosts remain open.
- On physical `rpi-zero2-01` (Raspberry Pi Zero 2 W, 425,116 KiB
  MemTotal), current-source `6efb5bc` Standard+HTTP was built as a static
  ARM64 musl release binary in a disposable Rust 1.89 Alpine container. Its
  3,084,992 bytes and SHA-256 are recorded in
  `eval/evidence/pi-standard-concurrency-offline-1.json`. A fixed-response
  fixture ran eight independent Standard headless processes concurrently,
  each executing `/bin/sleep 8` in its own workspace; all eight had a
  successful exec receipt and a done event. Across 52 approximately 100 ms
  samples, their parent-process RSS sum peaked at 21,324 KiB with all eight
  present. Pi MemAvailable went from 242,864 to a sampled minimum of 237,692
  KiB. This is a small offline worker-concurrency observation; it excludes
  children, inference, daemon/TUI and Docker and does not prove the whole
  product's memory or reliability target. The Pi's installed binary was not
  changed. The first container build lacked C headers; installing `musl-dev`
  only in the disposable container made the current-source build succeed.
- At `6deafa7` on macOS arm64, the current release profile (`opt-level=s`,
  thin LTO, stripped) produced a 3,066,480-byte Standard+HTTP `hrns` binary
  (`--no-default-features --features standard,http`) and a 6,306,064-byte Full
  binary (`--features full`). The normally selected embedded Lua sources total
  110,225 bytes for Standard and 241,221 bytes for Full, including Full's
  4,161-byte broker recipe; these Lua bytes are already inside the binary, not
  an extra installation size. This is a host artifact-size baseline, not a Pi
  resident-memory or whole-product-topology measurement. Both variants were
  rebuilt from the same source with `cargo build --release --bin hrns` in the
  isolated `target/size-current` target directory; no source files changed.
- Full TUI now handles `Ctrl+C` before overlay-specific keys. With `/jobs` open,
  it stops the foreground worker without interpreting Ctrl+C as the selected
  job's plain `c` cancellation shortcut. An actual PTY test keeps that queued
  job intact, records an interrupted foreground worker, then exits and restores
  the terminal. Existing plain `c`, Esc and `/continue` PTY controls pass.
  The first parallel all-feature main-bin run had one unrelated
  `storage::tests::rejects_shared_state_permissions` lock failure; that test
  passed alone, then the entire all-feature suite passed with one test thread
  (219 passed, 6 ignored). No-default (51 passed) and strict Clippy pass. The
  cause of the parallel lock failure is not established.
- Full Web's queue status now explains that a previous parent's lease is still
  active while takeover waits; the existing token-free queue flag drives the
  wording. Embedded JavaScript syntax passes `node --check`. This is a UI
  explanation of the local lease state, not new takeover capability.
- Full's daemon now checks its coordinator grant again under the queue write
  lock before and after preparing owner-controlled mutations: recovery state,
  claim/budget/policy decisions, result settlement, and pipeline/harness/repair
  report or intent receipts. A focused test releases the grant during an update
  and confirms the changed queue record is not published. Sequential all-feature
  (219 passed, 6 ignored) and no-default (51 passed) main-bin suites, strict
  Clippy and three actual-binary daemon/Web controls pass. The final lease read
  and file replacement remain separate operations, so this is still not an
  atomic cross-host fence.
- Queue CLI and Full Web status now expose a token-free `owner_lease_active`
  boolean. Full TUI `/jobs` distinguishes a running parent, a prior lease
  awaiting expiry and a stopped parent. An actual binary owner was killed and
  immediately reported `owner_active:false` with `owner_lease_active:true`;
  three Web/CLI offline integrations pass, including a real queued worker.
  Sequential all-feature (218 passed, 6 ignored) and no-default (51 passed)
  main-bin suites and strict Clippy pass. This is local lease visibility, not
  authenticated cross-host liveness.
- Queue and Full TUI/Web parent status now count a daemon as active only while
  its local file lock is held **and** the coordinator's current generation has
  an unexpired lease. This prevents a live process with a lost lease from
  appearing able to accept active-parent submissions. A focused test holds
  the lock, checks status before a grant, during the grant and after release;
  the policy-submission fixture now supplies a real grant. Sequential
  all-feature (218 passed, 6 ignored) and no-default (51 passed) main-bin
  suites and strict Clippy pass. Status still has local-only coordinator
  semantics and is not a cross-host liveness claim. Two existing actual-binary
  offline controls also pass with the lease: a periodic check-in after SIGKILL
  receives the prior job as `unknown`, and a competing parent takes over without
  replaying the interrupted effect. The Web/CLI offline fixtures that formerly
  treated a manually held `daemon.lock` as an active parent now require a real
  lease: lock-only orphaned jobs appear `unknown` without rewriting the record.
  Both fixture controls and a real-daemon Web job/result integration pass.
- After an owner dies without releasing its lease, the Full daemon now waits
  while that grant remains valid and retries acquisition after expiry. Active
  contention is an explicit `None` result from the locked coordinator CAS;
  corrupt records and other errors still fail closed. In an actual all-feature
  binary test, the first daemon became owner, was killed, and a second daemon
  stayed running, acquired generation 2, recovered the queue and exited cleanly
  at its bounded wake limit. The daemon now records the effective implicit
  `local-PID` node name in recovery and job claims, matching the lease; an
  actual binary startup showed that node in recovery. Sequential all-feature
  (217 passed, 6 ignored) and
  no-default (51 passed) main-bin suites and strict Clippy pass. This covers
  same-host crash recovery only; cross-host coordination remains open.
- The queued Full Runtime now checks its coordinator grant before model
  completion/decision calls, session save/event writes and candidate validation,
  and rechecks after model calls return. The actual Runtime fixture releases
  the grant while leaving its queue claim live and confirms these entrances
  reject the stale owner. The Runtime also shares the renewal-failure flag,
  so a renewal error rejects new effects even before the recorded deadline;
  the fixture exercises that case. Sequential all-feature (217 passed, 6 ignored) and
  no-default (51 passed) main-bin suites and strict Clippy pass. This is still
  a pre-dispatch/return check; sent external requests and other native effect
  entrances need reconciliation or stronger fencing.
- Full's local daemon now acquires a coordinator lease under its existing
  `daemon.lock`, uses the grant's generation in the queue, renews during long
  work, checks the grant before dispatch and settlement, and releases it on
  orderly shutdown. An actual all-feature binary started and immediately
  restarted on one queue; both runs became owner, with generation increasing
  from 1 to 2. Coordinator release rejects wrong/stale owners. The queued
  Runtime carries the grant and checks it before `host.write`, `host.exec`,
  `host.delegate`, `host.inspect_artifacts`, `host.check` and queue report/intent
  writes. A test releases the grant while its queue claim stays live and shows
  write and exec refusal. Sequential all-feature (217 passed, 6 ignored) and
  no-default (51 passed) main-bin tests and strict Clippy pass. This is local
  lifecycle and pre-dispatch integration,
  not authenticated cross-host ownership or an atomic fence of external effects.
- The coordinator core accepts the queue's full 64-character
  workspace ID, can grant a generation above the queue's existing generation,
  and checks whether a node/generation/token still holds an unexpired grant
  using coordinator time. Token comparisons in renewal and current-grant checks
  use a constant-time primitive. The focused coordinator tests, sequential
  all-feature (215 passed, 6 ignored) and no-default (51 passed) main-bin
  suites, and strict Clippy pass. This earlier checkpoint predates the local
  daemon integration above; authenticated remote transport and cross-host
  fencing are still absent.
- A distinct preregistered ordinary Full TUI self-development condition for
  coordinator record integrity produced a real source edit and focused tests.
  Its only attempt used 11 requests / 102,188 measured tokens / 146.814 seconds,
  exceeding the frozen 100,000-token evaluation cap by 2,188. The retained
  candidate passed the independent frozen CLI grader once, but the overall
  condition is **failed_budget_with_functional_grade_pass**. `max_total_tokens`
  is a pre-request threshold, not a hard ceiling; do not relabel this a pass.
  Preserve `eval/evidence/hrns-selfhost-coordinator-record-integrity-{plan,development,interpretation}-1.json`
  and the protected clone/binary named there. Do not rerun or regrade. The
  candidate's source and README changes were separately adopted into the main
  tree after diff review. Durable records now reject extra/missing fields and
  malformed owner/deadline/token combinations; sequential all-feature (214
  passed) and no-default (51 passed) main-bin suites and strict Clippy pass.
  This does not establish broad self-host reliability or distributed takeover.
- Full `find_paths` now uses a bounded native breadth-first path-name scan
  instead of filtering the recursive workspace listing. It visits at most
  20,000 entries, keeps at most 128 pending directories and 64 results, skips
  symlinks/private/build directories, and reports result and listing
  truncation separately. In a real-binary fixture with 2,100 files under
  `eval/evidence`, an unscoped search finds both `src/main.rs` and the direct
  `eval/test_native_terminal.py`; a symlink outside the workspace is absent
  and 64-match truncation is explicit. A 140-directory unit fixture keeps
  `src/main.rs` visible even when the pending-directory cap is hit.
  Minimum/Standard do not expose it.
  The fixture, sequential all-feature (213 passed) and no-default (51 passed)
  main-bin suites, and strict Clippy pass. No distinct live model completion
  result is claimed.
- Full `inspect_project` now inspects common source and test subtrees
  separately when a recursive root listing truncates. The
  failed coordinator-status self-development trace's initial project view had
  no `src/` path, and its broad `find_paths("main")` filled all 64 results
  from `eval/evidence`, with no `src/` path. The first view now prioritizes
  common root landmarks and up to 20 paths per source/test subtree, limiting
  noisy root groups to 12 paths. A real-binary fixture with 2,100 early
  evidence files shows `src/main.rs` and `tests/check.rs` in the project view
  and `src/main.rs` in `find_paths("main")`; the old root traversal reports
  truncation honestly. The subsequent native `find_paths` implementation above
  supersedes that intermediate search behavior. Sequential all-feature (212 passed) and no-default
  (51 passed) main-bin suites and strict Clippy pass. This is offline tool
  behavior, not a measured real-model self-development improvement. Trace
  counts are in `eval/evidence/hrns-selfhost-coordinator-status-trace-audit-1.json`.
- One preregistered ordinary Full TUI self-development condition for a
  token-free coordinator status CLI **failed with no edit**. Its only attempt
  used 15 requests / 145,786 tokens / 113.41 seconds, correctly located
  `Coordinator::observe` but repeatedly read overlapping source/handoff ranges
  and ended without code, tests or docs. No candidate grader was run. Preserve
  the plan/development/interpretation under
  `eval/evidence/hrns-selfhost-coordinator-status-*` and the protected clone
  named there; do not rerun or regrade. The separate main-tree implementation
  adds `hrns coordinator-status ROOT WORKSPACE` for Full, opening only existing
  private state and returning four public JSON fields without rewriting the
  lease or printing its token. Actual-binary CLI smoke and a focused Rust test
  pass; sequential all-feature (212 passed) and no-default (51 passed)
  main-bin suites and strict Clippy pass. This is read-only visibility, not
  daemon lease integration.
- An isolated durable coordinator core now exists in `src/coordinator.rs` for
  Full: a private per-workspace record with locked CAS grant, bounded lease,
  random owner token, monotonic generation, current-owner renewal and
  token-free observation. Two concurrent contenders yield one grant; restart,
  expiry and stale renewal are covered. Sequential all-feature (211 passed)
  and no-default (51 passed) main-bin suites and strict Clippy pass. It is not
  wired to daemon dispatch or authenticated remote transport; no cross-host
  takeover or lease enforcement is available yet.
- An actual queued Full Runtime test now binds a claimed job, verifies a
  permitted `host.write`, then confirms a cancellation request prevents a
  write and an owner-generation change prevents both `host.write` and
  `host.exec` before either reaches the workspace. This exercises the native
  host closures added in the prior checkpoint, not only their shared guard.
  Sequential all-feature (209 passed) and no-default (51 passed) main-bin
  suites and strict Clippy pass. It remains a same-host, pre-dispatch check.
- A queued Full Runtime now retains its claimed job identity and checks the
  current local queue generation/epoch before native `host.write`, `host.exec`,
  `host.delegate`, `host.inspect_artifacts` and the ordinary `host.check`.
  The shared guard rejects a stale claim after a generation change; sequential
  all-feature (208 passed) and no-default (51 passed) main-bin suites and
  strict Clippy pass. Other effect entrances, atomic remote fencing, lease
  coordination and physical two-host validation remain open. Do not describe
  this as cross-host redundancy.
- Same-host daemon dispatch now synchronously checks that a claimed job is
  still running under its current owner generation and epoch, with no cancel
  request, before broker startup and immediately before runtime dispatch.
  A local generation-change test confirms that an old claim is rejected;
  sequential all-feature (208 passed) and no-default (51 passed) main-bin
  suites and strict Clippy pass. The check does not close the race between a
  queue read and an external effect. Cross-host coordinator, lease and fencing
  remain unimplemented; `docs/distributed-owner-design.md` retains the gate.
- Ordinary Full TUI now offers `/model` to list the current model and the
  startup parent's explicitly granted `elastic.models`, and `/model NAME` to
  select one for later foreground turns. The shared native inference broker
  stays alive, so this UI action does not reset its measured request/token
  budget; a newly started broker still uses the initial default model as its
  grant anchor while the worker requests the selected allowed model. A TUI
  process test observes the selected model in the next worker, rejects an
  ungranted name, and verifies a matching native queue parent claims a job
  submitted after switching. The full 76-case physical TUI suite passes.
  Elastic model names now reject whitespace/control characters at config
  validation, matching broker policy. Sequential all-feature (208 passed) and
  no-default (51 passed) main-bin tests, strict Clippy and diff check pass.
  The choice lasts for the TUI process; alternate models must be granted in
  its startup config. This does not establish improved model quality or
  general self-host completion.
- The optional Full `recipes/step_router.lua` now treats `read_many`,
  `search_many`, `find_paths` and `inspect_project` as read-only exploration,
  alongside the older `read`/`search`/`list` tools. With a parent-granted cheap
  effort, a real fixture request sequence shows the new inspection calls use
  that effort and an edit returns to the configured default. All 15 Full
  integration tests, sequential all-feature (208 passed) and no-default (51
  passed) main-bin suites, strict Clippy and diff check pass. This recipe is
  optional; default Full does not gain a cheaper model or extra model authority.
  EN/JA recipe tables reflect the new tools. It is a cost-routing correction,
  not evidence of self-host task completion or model-quality improvement.
- Full compaction now reserves up to one quarter of its bounded target context
  for the model's summary, rather than one sixth, and asks the summarizer to
  put observed source evidence needed for the next edit first. In the retained
  failed parent-policy self-development trace, the 32 KiB compaction summary
  was cut after about 5.4 KiB, midway through relevant source paths, and the
  agent then reread overlapping documentation and code. A real-binary fixture
  confirms a 7 KiB summary's relevant suffix survives; all 99 CLI cases,
  sequential all-feature (208 passed) and no-default (51 passed) main-bin tests,
  strict Clippy and diff check pass. This only addresses loss at compaction;
  a distinct live condition would be needed to measure fewer rereads or a
  complete self-host task. Do not rerun the failed frozen condition.
- Full now offers `find_paths`, a bounded path-name search over the existing
  confined workspace listing. It returns up to 64 literal, ASCII-folded path
  matches and separate result/listing truncation flags; no file contents are
  opened. Full's prompt and EN/JA recipes guide agents to locate unknown test
  files before guessing a conventional directory. A Full actual-binary fixture
  locates `eval/test_native_terminal.py`, ignores a contents-only match, checks
  64-result truncation and Standard absence. All 98 CLI cases, sequential
  all-feature (208 passed) and no-default (51 passed) main-bin tests, strict
  Clippy and diff check pass. The effect on real model completion has not yet
  been measured with a distinct registered condition.
- One preregistered Full TUI self-development condition for active-parent
  policy preflight **failed with no edit**. On the only actual attempt it
  correctly located the missing check but spent 15 inspection/command tools
  and 17 requests / 164,367 tokens before reporting that no source, tests or
  docs were changed. The TUI exited/restored without approval wait. Its trace
  reread `CLAUDE.md`, the handoff and overlapping source ranges, then searched
  nonexistent conventional Rust test paths; the physical tests are under
  `eval/test_native_terminal.py`. The frozen candidate grader was not exercised
  because no candidate changed. Preserve the plan/development/interpretation
  under `eval/evidence/hrns-selfhost-tui-parent-policy-*` and the protected
  directory named there. Do not rerun inference or regrade. The existing main
  tree preflight fix is independent; general self-host reliability remains open.
- Full TUI now checks a currently active queue parent's policy before saving
  `/queue`, `/pipeline` or `/harness` submissions, even with automatic parent
  startup enabled. It rejects a known mismatch and keeps the command editable
  instead of saving a job that cannot run under that parent. A full offline
  74-case physical TUI suite exposed this gap and two stale test fixtures:
  one stop-job test used a different fixture for the submitting TUI and the
  daemon; one repair-detail assertion expected an older combined summary
  string. The two targeted controls pass after correction. The full suite's
  other 73 cases passed; the repaired case passed separately, not in a second
  full-suite run. Sequential all-feature (208 passed) and no-default (51 passed)
  main-bin suites, strict Clippy and diff check pass. This is local queue
  submission safety, not cross-host coordination.
- Full TUI now labels a queued job `実行親の設定待ち` when its recorded submitting
  parent policy differs from the active parent's policy, and explains the
  binding in job detail. This was a real source of apparent queue stalls while
  testing the open-detail refresh. A physical PTY condition enqueues under one
  fixture, starts a different native parent, observes the label and explanation,
  and confirms the job remains queued. The focused test, sequential all-feature
  (208 passed) and no-default (51 passed) main-bin suites, strict Clippy and
  diff check pass. This surfaces an existing local safety boundary; it does
  not implement cross-host ownership or remove the need for a coordinator.
- Full TUI job detail now refreshes every second while open, preserving the
  reader's scroll position and avoiding redraw when the visible result is
  unchanged. An opened report pager stays at its current reading position;
  `r` still forces an immediate detail refresh. An actual PTY test opens a
  queued job, starts a matching native parent, and observes its returned body
  in the detail screen without pressing `r`. The test also exposed a stale
  fixture mismatch: jobs are bound to the submitting parent policy, so its TUI
  and external test daemon now use the same fixture. Focused PTY, sequential
  all-feature (208 passed) and no-default (51 passed) main-bin tests, strict
  Clippy and diff check pass. This is a human-use improvement, not evidence of
  general self-host coding or distributed ownership.
- Full now offers `search_many` for up to four independent literal queries,
  each with separate matches, skip count, truncation and error. It uses the
  existing confined native search primitive; a long first result cannot hide
  later queries. Full's guidance prefers it over combined `rg` output when
  several symbols are already known, and the work-progress advisory counts it
  as inspection. Standard is unchanged. A Full actual-binary fixture checks
  truncated-first, failed-middle, later case-folded and empty-result queries;
  all 97 CLI cases, sequential all-feature (208 passed) and no-default (51
  passed) main-bin tests, and strict Clippy pass. EN/JA recipe docs cover the
  API. The prior self-development trace used repeated combined `rg` commands;
  fewer model calls or tokens from this addition have not been measured live.
- Full's current system prompt now explicitly says that root and discovered
  nested `AGENTS.md` instructions are already included and refreshed before
  every model request. It names the specific cases that justify opening an
  original: truncated, unreadable or omitted content, or a target subtree rule
  absent from the loaded context. The retained self-development trace had
  searched for `AGENTS.md` again before editing despite the existing loaded
  snapshot. A focused request-content control, sequential all-feature (208
  passed) and no-default (51 passed) main-bin tests, and strict Clippy pass.
  This changes model guidance only; reduction in redundant reads has not been
  measured with a distinct real-model condition.
- A distinct preregistered physical Web Workflow → Browser plan → real-model
  condition **passed** on its sole actual attempt. The Workflow editor saved
  `browser_run` as its only active-state tool; the worker loaded that flow.
  The Browser editor saved one SHA-256-pinned three-step plan (navigate,
  fill `#user` with `alice`, snapshot). One `browser_run` completed native
  Chromium execution and observed button ID `submit`. The final answer said
  the fill succeeded and named `submit`; its text was retained from the
  durable `done` event and observed in the physical Web session. Worker exit
  was zero, with no approval event or UI error, 2 measured requests / 2,999
  tokens / 16.54 s. The first runner invocation lacked the frozen Docker
  image environment variable and stopped before evidence creation or
  inference; the actual attempt then ran once. Preserve plan/development/
  interpretation under `eval/evidence/native-web-flow-browser-fill-ui-live-*`.
  The earlier two-step condition stays terminal failed and is not regraded.
  This uses a synthetic local mTLS portal and does not prove real login,
  autonomous plan creation, distributed ownership or Full v1.
- Full `read_many` now checks each range's encoded JSON size before returning
  it. Source text heavy in quotes and backslashes previously expanded beyond
  the tool output limit, leaving a truncated non-JSON result without its
  `next_line` cursor. An actual Full fixture test reproduced that failure on
  the prior product code. The tool now rereads only that range with a smaller
  byte allowance until the row fits, or returns a bounded per-range error if
  even the minimum read cannot fit. The existing ordinary and multi-range
  controls still pass. All 96 CLI cases, sequential all-feature (208 passed)
  and no-default (51 passed) main-bin suites, and strict Clippy pass. This is
  a product fix informed by the retained partial
  self-development candidate; it does not change or regrade that live result.
- One preregistered ordinary Full TUI self-development condition for the
  `read_many` output allocation ended **partial**. The agent changed only
  `lua/tools.lua` in a protected isolated source snapshot, made 14 inspection
  tool calls before its first edit, compacted once, and then truthfully
  reported that it had not added tests, run checks or updated documentation.
  Measured usage was 17 requests / 165,353 tokens / 160.909 s. The TUI exited
  and restored with no approval wait. The candidate built independently and
  passed the frozen four-check process grader, but this does not establish
  complete autonomous coding or a measured reduction in inspection cost.
  The offline grader was accidentally invoked twice while saving the grade;
  both results were identical and this protocol deviation is retained in the
  interpretation. Do not run it again, rerun inference, or regrade. The main
  tree already has the simpler product fix; the candidate stays protected at
  the path recorded in `eval/evidence/hrns-selfhost-read-many-allocation-
  interpretation-1.json`. Full v1 remains open.
- Full `read_many` now divides its bounded output allowance by the number of
  requested ranges instead of capping every range at 1,536 bytes. One known
  source range can return over 3 KiB in a single call while four ranges still
  retain independent allocations and cursors. Focused Full fixture controls
  and the full 95-case CLI suite pass. The suite exposed an older fixture
  expecting the former two-input final-response reserve; that assertion now
  checks the intended one-input edit window. Sequential all-feature (208
  passed), no-default (51 passed) main-bin suites and strict Clippy pass.
  The prior self-development trace showed repeated source inspection;
  this addresses that tool constraint but has not yet measured a real-model
  reduction in calls or tokens. Do not regrade that frozen attempt.
- Repair follow-up summaries in CLI/Web/TUI results now use the same local
  owner observation as the parent job. If a saved follow-up is `running` but
  its owner is absent, its summary reports `unknown`, retains
  `recorded_status: running`, and warns that effects may have occurred. This
  prevents the parent result from suggesting that an orphaned repair child is
  still actively running. A real CLI/Web process check verifies owner-held and
  owner-absent views and unchanged durable bytes. It is a local observation,
  not proof of whether remote effects happened.
- The native `hrns queue DIR result ID` CLI and Web/TUI `queue_job_result`
  now share one result projection. CLI callers such as corpd receive
  `waiting_for_parent_policy` and `repair_followups` alongside the previously
  added orphaned-running `unknown` observation, with the private prompt
  removed. The owner lock is sampled once per result. A real CLI/Web process
  control compares the exact outputs, checks active versus absent owner policy
  state, and confirms the durable record is unchanged. All 24 Web queue process
  controls, sequential all-feature (208 passed) and no-default-feature (51
  passed) main-bin tests, and strict all-target Clippy pass. This supplies
  consistent local observation, not cross-host liveness or proof of effects.
- The partial CLI self-development run exposed an expensive inspection loop:
  before editing, Full made 12 inspection/command calls (many combined `exec`
  reads near the 8 KiB output cap), compacted once after turn 7, then reread
  `CLAUDE.md`, the handoff and overlapping source ranges. Its compaction
  summary called project instructions unread because the preserved system
  message was not part of the summary input. Full's system and `exec` tool
  guidance now point to precise `read_many` source ranges, and the compaction
  instruction says separately preserved project instructions should not be
  rediscovered or marked missing. Sequential all-feature (208 passed) and
  no-default-feature (51 passed) main-bin tests and strict all-target Clippy
  pass. This is a model-facing efficiency change, not a measured token saving;
  a distinct registered self-development condition would be needed to assess
  its effect.
- The sole preregistered Full TUI orphaned-queue-CLI self-development
  condition is **partial**. An ordinary Full TUI edited `src/daemon.rs` and
  `docs/native-daemon.md` in an isolated snapshot before the CLI product fix.
  Its retained candidate compiled and passed the frozen seven-check CLI
  process grader: active owner stays running, absent owner becomes unknown in
  both views, private prompt stays hidden and the record is unchanged. External
  sequential all-feature (208 passed) and no-default (51 passed) main-bin tests
  and strict all-target Clippy pass. The model spent 16 measured requests /
  165,749 tokens / 146.49 s, with one native broker, no approval wait and a
  restored terminal. It did not add focused tests or run them itself before
  the token budget ended, and honestly reported those omissions. Thus this
  does not prove autonomous complete coding work. Preserve plan, development,
  grade, interpretation and the protected candidate directory; no rerun or
  regrade. The candidate is not merged because the main worktree already has
  the product fix plus a focused real-process regression test.
- The native `hrns queue` CLI now observes the owner lock for `status` and
  `result`. Previously, a saved `running` job with no parent was returned as
  `running` to corpd; the current output is `unknown`, retains
  `recorded_status: running`, adds the possible-effect reason and strips the
  private prompt. `status` also exposes `owner_active`. These reads do not
  rewrite the durable record. A real CLI/Web process control holds and releases
  `daemon.lock` and verifies active versus orphaned views and unchanged bytes.
  All 23 Web queue process controls, sequential all-feature (208 passed) and
  no-default-feature (51 passed) main-bin tests, and strict Clippy pass. This
  is an observation at one instant, not a cross-host lease or proof that a
  running external effect has stopped.
- Native queue record updates, including CLI enqueue/cancel and daemon owner
  mutations, now use the same 300 ms bounded writer lock as Web submissions.
  They previously called blocking `File::lock` and could wait indefinitely
  behind a stalled local holder. A real CLI process test held the lock for
  120 ms and enqueued, then held it through a second invocation; that call
  returned `queue is busy; retry` within 900 ms and recorded no second job.
  All 22 Web queue process controls, sequential all-feature (208 passed) and
  no-default-feature (51 passed) main-bin tests, and strict all-target Clippy
  pass. A daemon losing a prolonged writer lock exits so a successor can
  preserve its running job as unknown; this is same-host bounded failure, not
  a distributed coordinator or proof that external effects did not occur.
- The sole preregistered physical Web Workflow-state → Browser-plan → Full
  real-model condition **failed its final-answer gate**. The UI saved
  `browser_run` as the only active-state tool, saved the Browser plan once,
  carried its exact SHA-256 into the composer, and started the worker. The
  worker loaded that flow, called `browser_run` once, completed native Chromium
  navigate/snapshot, observed button `submit`, and exited zero without an
  approval event or UI error (2 measured requests / 2,928 tokens / 15.079 s).
  The frozen runner extracted only assistant `message.content`, which was
  empty; it recorded a `done` event but not its text or the plan-tool result.
  The final user-facing report is therefore unverified, and the registered
  result stays failed. Preserve plan/development/interpretation; do not rerun
  or regrade. A future distinct condition must retain final-event text before
  fixture cleanup. The earlier fixed-response physical UI preflight passed.
- The sole preregistered Full TUI queue-contention self-development condition
  **failed**: the ordinary TUI exited and restored the terminal, with one native
  broker, 11 measured requests / 96,083 tokens and no approval wait, but wrote
  no source change. The run-start catalog had 34 tools, including `write`,
  `edit`, `edit_many` and `exec`, and the model used `exec`. On the final
  request, Full's budget gate reduced tool schemas from 4,127 to 172 input
  tokens, leaving only plan, so the model's final statement that editing and
  command execution were unavailable was true for that request. The gate had
  reserved twice the recent measured input before any edit. It now reserves
  one measured input, retaining a work-tool request at 23k remaining and
  completion-only at 15k in an offline control. The Full system prompt also
  tells the agent to check the current request's tool schemas. The independent
  functional grader was not run because no candidate existed. Preserve the
  plan, development, interpretation and protected directory; do not rerun or
  regrade this condition. The gate change needs a distinct real-model check.
- Native Web queue writers now wait at most 300 ms for a transient `queue.lock`
  holder, with 10 ms sleeps and a distinct filesystem-error path. This covers
  workspace binding, enqueue and cancel; a prolonged holder still returns
  `queue is busy; retry` without a record write. An independent real Web
  process control in `eval/grade_selfhost_queue_lock_wait.py` failed on the
  prior binary (120 ms contention returned 400) and passes after the change:
  short contention returns queued in 144 ms, a 1 s holder returns 400 in
  333 ms while still locked, with only the short job recorded. All 21 Web
  queue controls, sequential all-feature (207 passed) and no-default-feature
  (50 passed) main-bin tests, and strict all-target Clippy pass. This reduces
  local transient contention; it does not add a distributed lock or eliminate
  an already dispatched external effect.
- Full TUI `/jobs` now shows the active parent's node and generation, and
  `/job ID` shows the generation/node recorded on that job even when a newer
  parent has taken over. Refresh notices a generation-only owner change.
  Legacy jobs are left unlabeled. The focused Rust detail control, ordinary
  Full PTY `/job` and `/jobs` control, and strict Clippy pass. The first PTY
  test version matched text from an earlier frame and sent `/quit` inside the
  detail screen; synchronizing on the `/jobs` title and return frame fixed the
  driver. The all-feature main-bin suite had one preexisting transient
  `queue is busy; retry` failure in an unrelated repair-followup unit test;
  that exact test passed in isolation. The suite is not claimed green for this
  change. This does not add cross-host coordination.
- The local queue now increments a durable owner generation whenever the
  daemon acquires ownership. Claims record that generation; parent record
  mutations, request settlement, completion and the running-job monitor
  reject or cancel stale generations. A Rust control changes generation under
  an active job and verifies no late intent or settlement; two actual daemon
  processes acquire generations 1 then 2. Web status displays the active
  generation. The 21 Web queue process controls, foreground agent follow-up,
  sequential all-feature/no-default main-bin Cargo tests, strict Clippy and
  JavaScript syntax pass. This fences local queue records but cannot undo an already
  dispatched external effect and is not a cross-host coordinator grant.
- `--queue-node-id` now records optional operator-selected node provenance in
  the current owner's recovery state and each job it claims. The detached
  parent receives the ID from Web/TUI; foreground workers do not need it. The
  Web queue status shows the active node when the parent is connected.
  Two real Web/daemon controls pass: a direct selected parent job and an
  automatic foreground enqueue → detached parent → follow-up. Sequential
  all-feature and no-default main-bin Cargo tests and strict Clippy pass.
  This is observable provenance, not authenticated node identity, a lease or
  cross-host takeover.
- The same-host queue now binds a logical workspace ID in its durable record.
  `--queue-workspace-id` is forwarded through Web/TUI, detached parent and
  foreground worker; an absent flag derives a local ID from the canonical
  root. Legacy records for the same root migrate on open. A mismatched ID or
  different root is rejected. A focused legacy-migration Rust test, actual Web
  and daemon process control, 21 Web queue controls, sequential
  all-feature/no-default Cargo suites and strict Clippy pass. The first Web
  suite exposed an error-priority regression for a different canonical root;
  the path check now precedes ID comparison and the complete suite passes.
  A later audit found that a Web session with no usable queue could pass the
  standalone ID to a foreground worker without queue context, causing startup
  argument rejection. The worker now receives the ID only with its queue grant.
  Fixed-response Web controls pass both the no-parent session and the complete
  foreground enqueue → detached parent → automatic continuation path with an
  explicit ID.
  This is the first identity prerequisite in the
  cross-host design, not a distributed lease or takeover.
- A cross-host queue ownership design is recorded in
  `docs/distributed-owner-design.md`. The current daemon has same-host kernel
  lock ownership and one canonical local workspace binding; it cannot safely
  be called distributed by adding a second host or heartbeat. The design orders
  coordinator generations, stale-owner fencing, logical workspace bindings,
  unknown-effect reconciliation and physical two-host gates. No distributed
  owner implementation or acceptance is claimed.
- The Web Workflow state editor now stores the exact allowed tool names as a
  newline-separated list. The former fixed checkbox list omitted `browser_run`
  and newer generation/queue tools and could discard an existing unknown name
  when another box was changed. Empty means all available tools, matching the
  native flow model. Input is applied before other editor fields redraw, so an
  in-progress tool list is retained. The state editor links to the native Browser
  plan editor. An API control saved `browser_run` and `build_harness` in a state,
  started a scripted run with the saved flow, and read it back after restart.
  This does not yet exercise a model using a browser plan through the Web GUI.
- The Full TUI automatic queue follow-up now includes the persisted
  `repair_suffix_may_have_started` state. If the typed parent recorded a suffix
  execution intent but no report, it marks the plan as not eligible for
  explicit rerun and tells the foreground agent to inspect effects instead of
  submitting another queue job. The queue, operator TUI and Web already block
  duplicate submission; this closes the inconsistent model-facing summary.
  It is a fixed-response control, not a new real-model recovery result.
- The sole preregistered Full repair host-plus-Docker topology condition 22
  **passed** in 166.917 seconds. One ordinary Full TUI typed repair job again
  completed the Python-free six-stage flow and independent held-out checks,
  using 22 measured native parent requests / 45,763 tokens. A 50 ms observer
  took 1,661 error-free host-process samples and named the TUI, detached queue
  parent, foreground worker, native inference broker, specialized children and
  Docker clients. The observed host-process RSS sum peaked at 244,944 KiB;
  the queue parent role peaked at 18,672 KiB and TUI at 9,088 KiB. A separate
  owned-container Docker stats observer obtained one valid 184,320 KiB memory
  sample, with 12 containers disappearing between listing and stats and no
  unresolved sampler errors. These peaks are not simultaneous or additive;
  short-lived container coverage is weak, and no comparison advantage or
  complete Full v1 resource gate is claimed. Preserve plan/development/
  interpretation 22 and the protected directory; do not rerun or regrade.
  Next improve Docker measurement coverage and compare the complete topology
  on matched work, while advancing distributed ownership and broader coding.
- The sole preregistered Full repair host-topology condition 21 **failed** in
  173.728 seconds. The actual Python-free six-stage repair, held-out checks and
  one-job suffix passed again (22 native parent requests / 45,566 tokens), but
  the new RSS observer did not name the detached queue parent. It sampled
  1,714 host-process observations with no sampler errors and recorded a
  277,888 KiB peak RSS sum, dominated by Docker client processes; this is not
  an accepted whole-topology result and excludes Docker container memory.
  The observer incorrectly read `recovery.owner_pid`, which is removed when
  recovery becomes ready; the running job retains `owner_pid`. The observer
  now uses the running job and validates the process command and queue path,
  with a synthetic regression control. Preserve failed condition 21 and its
  protected directory; never rerun or regrade it. A distinct registered
  measurement condition and Docker-container accounting remain to be done.
- A repair-chain suffix can have an execution intent without a saved final
  report if it fails abruptly after dispatch. Queue, TUI and Web manual repair
  actions now treat a second pipeline intent in the source job as possible
  suffix execution, so they do not enqueue a duplicate from the same plan.
  This preserves the unknown effect for inspection. It does not implement
  distributed ownership or reconcile remote side effects automatically.
- The sole preregistered Full TUI native confined repair condition 20 **passed**
  in 164.572 seconds. One ordinary TUI submission created one typed always-on
  job. Its browser download completed, Python-free extract stopped, two fixed
  repair rounds each scored 1/1, and the same native parent verified
  network-disabled local Docker command receipts and cleanup before running
  one hash-pinned five-step suffix. The recorded job has two pipeline reports,
  one training report, `repair_confined_effects_verified=true`, and a completed
  suffix; no second job or completed-prefix replay. Independent held-out PDF,
  JSON, CSV, DuckDB, signed S3, OAuth Drive, route, secret and no-approval-wait
  checks passed. Native parent usage was 22 requests / 45,813 tokens, complete
  and measured. The synthetic cloud protocols, one retained typo and one run
  do not prove real accounts, distributed takeover, fault recovery or
  whole-product advantage. Preserve plan/development/interpretation 20 and its
  protected directory; do not rerun or regrade. Next continue broader coding
  work, distributed always-on ownership and whole-product measurements.
- A typed always-on repair chain now runs its accepted pinned suffix inside the
  same native parent job when the stopped step and every fixed training case
  have parent-observed command receipts from the same pinned local Docker image,
  `network=none`, confirmed cleanup, and no stopped-step published artifacts.
  The saved suffix omits completed prefix steps and hash-binds their inputs.
  A browser receipt or any uncertain effect leaves `plan_ready` and no automatic
  suffix. The queue and Web path reject another manual submission after an
  automatic suffix. An ordinary Full PTY fixture with actual Docker passed both
  positive and browser-negative cases, including a completed prefix; this is
  offline fixed-response evidence, not a real-model six-stage acceptance.
  Sequential all-feature and no-default Cargo tests and strict all-target
  Clippy pass after this change. Repository-wide `cargo fmt --check` still
  reports extensive preexisting style differences, so no broad formatting
  rewrite was made.
  Continue with integration checks, then preregister a new distinct live
  condition if justified. Never rerun or regrade plan 19.
- The sole preregistered Full TUI Python-free extraction repair attempt
  (plan 19) **failed** after 214.178 seconds. The typed native parent completed
  browser download, stopped at extract, accepted the revised source and
  returned one pinned suffix plan. The automatic foreground follow-up received
  `isolated_commands_only=true` and `external_effects_verified=false`, yet used
  11 tools inspecting reports/source and ended without calling
  `queue_repaired_pipeline`; it explicitly reported unavailable tools and did
  not claim deployment. The queue retained only the source job, so no suffix or
  independent held-out six-stage grade ran. The protected foreground broker
  recorded 16 requests / 151,011 tokens; the native parent recorded 12 /
  31,243. These counts do not establish the exact reason for tool loss.
  Preserve plan/development/interpretation 19 and its credential-bearing
  protected directory; do not rerun or regrade it. Next establish a native
  confined-effect proof that can authorize a typed automatic suffix handoff
  without foreground report overinspection. Unknown effects must remain
  blocked, with no implicit human approval wait or blind replay.
- Full TUI automatic repair follow-up now adds a conservative
  `isolated_commands_only` flag to the bounded stopped-step receipt only when
  the saved native report shows a pinned local Docker image, no remote target,
  exclusively returned command receipts with confirmed container cleanup, and
  no published artifacts. The prompt explains that this is evidence about the
  recorded commands, not proof that the whole plugin had no other effect; the
  retained source still needs checking. A mixed HTTP receipt clears the flag.
  The positive, negative and private-canary Rust control passes; an ordinary
  Full PTY control confirms the field reaches the automatic continuation after
  a typed repair chain and the suffix still runs. Strict all-target Clippy and
  the no-default Cargo suite pass. This addresses the
  report-overinspection observed in failed plan 18 without silently replaying
  work. Its real-model effect and full six-stage repair remain unverified.
- Physical Pi SSH crash recovery now passes with a scripted model service:
  the daemon was killed after the remote child applied `effect.txt` and while
  its next inference response was held. A restarted native parent removed the
  owned remote bundle and local scratch, marked the interrupted job `unknown`
  with `automatic_replay=false`, then completed a distinct newly enqueued job.
  The service saw exactly three requests, so the interrupted task was not
  replayed. The real-host run took 77.719 seconds. Its first invocation failed
  because the evaluation driver allowed only 20 seconds for SSH bootstrap
  before the first inference request; the driver now allows 90 seconds only
  when `HRNS_SSH_HOST` is set. This is physical Pi one-owner crash recovery,
  not cross-host daemon ownership or a whole-product reliability rate.
- Physical `rpi-zero2-01` SSH validation now passes for the current `8e7ff0a`
  source: a newly cross-compiled `aarch64-unknown-linux-musl` Standard child
  completed native parent deployment, declared-only artifact collection and
  remote cleanup (76.754 seconds). A remote pipeline step then transferred its
  verified output to a local child and appeared in the Full Web fleet view
  (26.586 seconds, `PYTHONPATH=eval` for the evaluation driver). The first
  attempt with an older October 21 ARM64 worker failed a parent assertion;
  the current-source build passed. A first pipeline test invocation reached
  the Web check but its Python test driver could not import `test_native_web`
  without `PYTHONPATH=eval`; the second invocation passed. Preserve these
  failures as development observations. This proves one-shot SSH child and
  cross-host artifact flow on a physical Pi, not distributed queue ownership,
  redundant always-on parents, recovery after a Pi fault, or whole-topology
  cost/memory advantage. No Pi package, service or governor was changed.
- Python-free artifact inspection is now exercised through the actual Full
  parent `host.inspect_artifacts` API: a native DuckDB CLI in the pinned task
  image reads a SHA-256-bound copy of a generated database, returns exact SQL
  output, confirms cleanup, and leaves the original bytes unchanged. This is
  a fixed-response control with no model inference; it complements the
  evaluation-only independent DuckDB verifier. The English recipe book's
  inspection example now uses native DuckDB instead of Python, and the stale
  Japanese note that fleet/pipeline still need Python was corrected. This
  does not prove every generated plugin or target image is Python-free.
- Full TUI automatic repair follow-up now supplies a bounded
  `stopped_step_receipt` and `repair_training_receipt` from the exact saved
  native reports: stopped step/status, published artifact count, allowlisted
  executor surface/outcome fields, retained plugin path, accepted/best round
  and per-round passed/case counts. It explicitly says external effects are
  unverified. The prompt asks the agent to inspect this summary first, then
  the retained plugin and only report fields needed for effect assessment,
  and to submit a safe suffix promptly. It does not authorize replay based on
  a successful command exit alone. A Rust canary test rejects leaked report
  values, and the ordinary TUI fixed-response repair/deployment control sees
  both receipts in its automatic follow-up and completes. Strict Clippy and
  no-default Cargo tests pass; the focused all-feature unit test passes.
  Real-model effectiveness and cost after this change remain unverified.
- The sole preregistered native-graded Full TUI extraction repair attempt
  (plan 18) **failed** after 201.657 seconds. The parent completed the browser
  download, stopped on extract, accepted the repaired source, and returned one
  pinned suffix plan. The TUI resumed but its foreground used 16 tools to
  inspect reports/source, then ended with an explicit statement that tool
  access had ended before it submitted `queue_repaired_pipeline`. The protected
  foreground broker recorded 15 requests / 146,228 tokens; the native parent
  recorded 12 / 31,154. These counts alone do not prove the exact reason for
  the stopped tool access. The observer settled with only the source job and
  the grader correctly rejected the missing suffix. No held-out six-stage
  grade ran. Preserve plan/development/interpretation 18 and the protected
  credential-bearing directory; do not rerun or regrade it. Next improve the
  ordinary TUI's bounded repair-completion evidence and prompt so the agent
  can assess effects and submit the suffix promptly without dumping full
  reports into context; verify that route offline before another live plan.
- The sole preregistered Full TUI extraction-repair condition (plan 17)
  **failed** after 260.964 seconds. Two automatic TUI follow-ups occurred:
  the foreground queued one typed repair chain and one pinned repaired suffix,
  then received the suffix result. The recorded initial download and five
  suffix steps all completed; independent JSON, CSV, PDF bytes, portal, S3,
  Drive metadata and OAuth-refresh checks passed. The independent DuckDB check
  failed because the evaluator tried to run Python inside the pinned
  Python-free image even though native DuckDB is installed. The repair grader
  then raised `KeyError: expected_sha256` on a declared literal-output
  training case, so the remaining grading was not run. This is a terminal
  failed attempt, not whole-scenario acceptance. The evaluation-only grader
  now accepts expected text or SHA-256, with a synthetic control. A separate
  fixed-data six-stage grading control passes with prefix/suffix artifacts
  and the native DuckDB CLI in the pinned Python-free image; the independent
  verifier transferred the database bytes without a Docker host bind. A
  later new plan must freeze
  native DuckDB grading before inference. Preserve plan/development/
  interpretation 17 and its protected credential-bearing directory. Do not
  rerun or regrade it.
- The independent evaluation path for a later extraction repair now joins the
  recorded completed download prefix and the five-step repaired suffix by
  their saved job/report receipts, verifies their exact stage sequence, and
  reads each artifact from its actual run tree. The repair grader checks the
  verified PDF paths in the suffix inputs, selected source deployment, pinned
  plan/follow-up link and fixed training results. A synthetic positive/negative
  grader control passes. This is evaluation-only Python, not product runtime;
  it does not change or regrade plan 16. It must be frozen in a separate plan
  before a new real-model attempt.
- The sole preregistered post-fix Full TUI Python-free six-stage repair attempt
  (plan 16) **failed** after 721.524 seconds. The initial browser download
  completed, extraction stopped, the native parent accepted a repair, and the
  suffix plan correctly used `runs-repair`. The foreground submitted one pinned
  `queue_repaired_pipeline`; its native parent report marks extract, CSV,
  DuckDB, S3 and Drive completed, with no download replay. The TUI did not
  start a second automatic follow-up for that suffix job. The observer reached
  its registered wall limit before independent six-stage grading or final
  user-facing outcome checks, so neither is a pass. The cause was a missing
  `queue_repaired_pipeline` arm in the TUI worker-output queue-watch parser;
  the runtime had saved the watch but the visible TUI never activated it. The
  parser now includes that tool, and an offline ordinary TUI regression waits
  for both follow-ups. All-feature and no-default Cargo tests passed
  sequentially; strict Clippy passed. Preserve plan/development/interpretation
  16 and its credential-bearing protected directory; do not rerun or regrade
  this condition. A distinct registered real-model condition is still needed
  for complete independent six-stage and foreground acceptance.
- The ordinary Full TUI typed `queue_repair_chain` regression now exercises the
  plan 15 storage collision through the queued native parent: a completed first
  step stores a verified input under `runs`, the second step fails, repair
  training is accepted, and a repaired plan requested with `output_prefix=runs`
  is saved under `runs-repair` with the completed artifact bound as input. In
  the same TUI session the foreground queues that exact repaired plan, the
  native parent completes its suffix, and the suffix report contains only the
  repaired `produce` step with the expected output. This offline fixed-response
  condition verifies the joined route without replaying `prepare`; a six-stage
  post-fix real-model repair/deployment condition remains open. Plan 15 stays
  terminal failed.
- One preregistered ordinary Full TUI Python-free extraction repair condition
  (plan 15) **failed** on its sole attempt after 211.739 seconds. The native
  parent completed the browser PDF download, stopped at the deliberately broken
  `extract` stage, evaluated two fixed repair rounds (both 1/1), and accepted
  round one. It could not create a suffix plan: the verified PDF artifacts under
  `runs/...` became external inputs, while the requested repaired output prefix
  was also `runs`, triggering `external input overlaps run storage`. The TUI
  automatically resumed, truthfully reported the blocker, and did not replay
  the download. No repaired job or independent six-stage grade ran. Usage:
  foreground 11 requests / 93,283 tokens; native parent 12 / 31,293 tokens.
  Preserve `eval/evidence/native-tui-agent-revision-live-{plan,development,interpretation}-15.json`;
  its protected run directory contains credentials and remains outside Git.
  Do not rerun or regrade plan 15. The repair planner now chooses a distinct
  `-repair` output tree only when verified prefix inputs overlap the requested
  suffix output prefix. An offline later-step repair/deployment regression passes;
  real-model follow-through on a separate condition is still unverified.
- The six-stage invoice scenario now passes one Python-free **product recipe**
  condition through the native Full headless parent: real TLS Chromium PDF
  download, `recipes/invoice_extract.lua`, `recipes/invoice_csv.lua`,
  `recipes/csv_duckdb.lua`, parent-broker S3 and Drive uploads. Independent
  checks compare six invoice fields, CSV rows, remote DuckDB SQL and exact
  published bytes while excluding credential canaries. A second native daemon
  condition kills/restarts the owner after S3 and verifies no duplicate PUT.
  Both use scripted model responses, a local protocol subset and the pinned
  Python-free image. The first two offline runs reached independent grading
  but timed out on Docker's `/tmp` bind mount; a separate simple bind-mount
  probe also hung. The evaluator now queries the uploaded bytes with the
  installed host DuckDB CLI when present. Evidence:
  `eval/evidence/native-product-recipes-six-step-offline-1.json`. This is not
  generated-Lua/real-model, real-account or cross-host acceptance.
- A new optional product recipe `recipes/invoice_extract.lua` extracts six-field
  invoice JSON from declared PDFs with Poppler in a pinned offline task image;
  Lua validates all input rows before writing. A Full parent → Minimum child
  native Docker control parsed two real fixture PDFs and matched all six fields
  to independent source records and the published artifact SHA-256s. The recipe
  contains no Python invocation and is included by the package source snapshot.
  The older frozen generated six-stage sources still include Python for extract,
  CSV and DuckDB; their historical scores are not a Python-free product claim.
  Next integrated generated/repair acceptance must use Python-free sources and
  the native image. This control alone is not that acceptance.
- Full Web now uses the same bounded failed-browser receipt and repair-chain
  continuation prompt as Full TUI when a queued parent job finishes. It keeps
  the exact saved report/plan paths and `outcome_unknown`; it does not auto-replay
  an effect. Offline Web queue continuation and focused receipt controls cover
  this route. Real-model repair deployment through Web remains unverified.
- Full TUI automatic queue follow-up now adds a bounded `stopped_browser_receipt`
  from the saved failed pipeline report to the completion summary. It includes
  only the stopped step, allowlisted browser operation/failure names, completion
  count, and the selector preflight no-effect flag. The full report stays
  available at its exact path. This shortens the evidence path for foreground
  repair continuation without treating a prior click or navigation as effect-free.
  A focused control rejects unlisted strings and confirms `outcome_unknown`
  remains visible. Real-model follow-through on a new condition is still open.
- The native browser executor now records bounded completed operation names,
  the failed operation name, and a no-effect flag only when a missing selector
  is detected before that operation executes. The parent supervisor allowlists
  these fields and the Lua browser tool exposes them without selectors, values,
  URLs or credentials. A real networkless Chromium fixture confirmed a
  completed navigation followed by a missing click selector, with the failed
  click preflight marked no-effect. Prior completed browser actions may still
  have external effects; this receipt alone does not authorize whole-workflow
  replay. Plan 14 remains terminal failed and is not regraded.
- One preregistered ordinary Full TUI typed repair condition (plan 14)
  **failed** on its sole attempt after 214.816 seconds. The native parent
  claimed `queue_repair_chain`, stopped the initial six-stage pipeline on a
  period-field `selector_not_found` at browser step 6, and ran two fixed
  training rounds (both 1/1). It accepted round one and saved one hash-recorded
  suffix plan. The TUI auto-resumed but did not queue deployment: the browser
  receipt said `outcome_unknown=true` without prior operation/effect detail,
  so the agent correctly reported that missing PDFs did not prove safe replay.
  The independent six-stage grader did not run. Measured native parent usage:
  8 requests / 23,862 tokens; foreground: 15 requests / 144,796 tokens.
  Preserve `eval/evidence/native-tui-agent-revision-live-{plan,development,interpretation}-14.json`;
  the protected run path in the development report contains credentials and
  stays outside Git. Do not rerun or regrade. This verifies the typed native
  parent repair route under real inference, not autonomous deployment or Full v1.
- TUI submissions now recheck that the active queue parent still has the
  verified policy at the durable enqueue boundary. A mismatch returns an
  error instead of an apparently successful job that waits indefinitely.
  General queue submissions may still intentionally wait for a future parent;
  the stricter check applies to TUI `queue_job`, pipeline, harness and repair
  submissions. Focused policy mismatch, all-feature/no-default Cargo suites,
  strict Clippy and the actual Full TUI typed failure-to-plan fixture pass.
  This is an offline regression for the plan-13 failure, not a regrade of it.
- One preregistered typed Full TUI repair condition (plan 13) **failed** on its
  sole attempt at the 540-second wall limit (observed 541.612 seconds). The
  foreground model used `queue_repair_chain` once and received a non-error
  enqueue result, but the job remained queued: its stored `parent_policy`
  differed from the native owner's `recovery.policy_identity`. No initial
  pipeline, fixed training, repair plan or independent six-stage grade ran.
  Measured foreground usage was 3 requests / 18,085 tokens. The new typed
  submitter had recomputed policy identity from the temporary foreground
  broker configuration after validating the native parent. The pipeline,
  harness, repaired-pipeline and repair-chain TUI submissions now use the
  already verified parent identity; a focused regression covers all three
  typed categories and sequential Cargo suites plus strict Clippy pass.
  Preserve the plan, development and interpretation in
  `eval/evidence/native-tui-agent-revision-live-{plan,development,interpretation}-13.json`.
  The protected run directory named by the development report contains
  credentials and full traces and stays outside Git. Do not rerun or regrade
  plan 13. Real-model repair and deployment remain unverified.
- The Full TUI's automatic queue-completion summary now carries each repair
  plan's matching pipeline and builder report paths. When a typed repair job
  returns `plan_ready`, the foreground continuation is told to inspect the
  stopped step's effect evidence and fixed training, queue the recorded plan
  promptly only if repetition is supported, or return a concrete unknown-effect
  blocker. This is a bounded continuation aid; it does not prove real-model
  follow-through or resolve unknown effects by itself.
- A typed Full repair-chain queue route now pins the saved six-field request,
  pipeline, repair training cases and declared dependencies before direct Lua
  dispatch by the always-on parent. It avoids spending a fresh foreground model
  loop on the initial pipeline, fixed revision training and suffix-plan creation.
  `repair_chain_outcome` and plan receipts surface in TUI job results. A Full
  TUI fixture queued a failed plugin pipeline through the actual always-on
  parent, accepted a fixed one-round source repair, recorded the failed pipeline
  and builder reports, and produced a suffix plan without replaying the failed
  step. Focused typed-input checks and sequential Cargo suites pass. The
  real-model failure-to-repair branch still needs verification. The separate
  accepted-plan deployment, external
  effect resolution and real-model end-to-end acceptance remain open.
- One preregistered ordinary Full TUI combined-selector repair condition
  **failed** on its sole attempt at the 600-second wall limit. The native
  parent ran the initial six-stage pipeline to a download failure, with a
  parent-observed `selector_not_found` receipt at browser step 6 and five
  pending stages. `run_pipeline_with_repair` trained two fixed candidates,
  both scored 1/1, accepted round 1, and wrote a hash-recorded suffix plan.
  The source queue job returned with one plan. The foreground session spent
  at least 10 requests / 95,637 measured tokens inspecting the result but did
  not enqueue `queue_repaired_pipeline` before timeout, so the held-out
  six-stage deployment and independent artifact grade were not exercised.
  Parent usage was 22 requests / 150,846 tokens; wall 602.336 seconds;
  cleanup exited zero. Preserve plan, development, interpretation and
  sanitized reports/sources in
  `eval/evidence/native-tui-agent-revision-live-{plan,development,interpretation}-12.json`
  and `eval/evidence/native-tui-agent-revision-live-development-12-artifacts/`.
  Do not rerun or regrade. This shows a real accepted repair and a separate
  foreground continuation bottleneck, not complete autonomous repair or Full v1.
- The native builder now accepts a failed pipeline report above the former
  32 KiB revision-feedback ceiling, up to 256 KiB, while retaining the full
  report as a hash-checked input and snapshot. Only a bounded stopped-step
  projection reaches the generator prompt, with explicit omission count and
  original report path/hash. Other large feedback still fails closed. A focused
  LuaJIT control covers the large/short branches and receipt cap. An actual
  Full native fixture ran five completed prefix steps and a failed sixth step,
  produced a report above 32 KiB, bound it to one fixed repair round, and
  accepted the corrected source; the builder snapshot matched the complete
  original report bytes. Real-model repair remains unverified.
- Native pipeline step reports now persist each returned child's bounded
  `executor_receipts`. The previous browser failure diagnostics reached fixed
  builder trials but were absent from the failed original pipeline report that
  seeds runtime repair. Actual six-stage broker and Chromium fixture pipelines
  completed with the download step receipt retained. Unknown child/protocol
  failures still do not claim a receipt. This closes an observation gap, not
  real-model runtime repair or safe replay.
- Browser download failures now carry the parent broker's bounded action
  outcome and HTTP status for the attempted action. A fresh broker receipt with
  `unknown` outcome is reported as `transport_outcome_unknown`; publication is
  `unverified` on broker errors rather than inferred from an HTTP status. No
  automatic replay was added. The delegated-worker supervisor now preserves
  those allowlisted fields in `executor_receipts`, so fixed builder feedback
  receives them even if a child plugin hides its tool error. This improves diagnosis of the prior failed
  repair condition but does not regrade it or establish a repaired Full run.
  All-feature and no-default Cargo suites passed; a live fault-repair condition
  remains open.
- A preregistered release-binary ordinary Full TUI turn with real
  `gpt-6.1-sol` inference completed on its sole attempt: one measured request /
  4,475 tokens / 9.517 seconds, no approval wait, durable exact reply and
  terminal restoration. A 50 ms process-tree sampler observed the TUI,
  foreground worker and native inference broker across 96 samples; the
  descendant RSS sum peaked at 20,528 KiB. One other descendant was included
  in that sum but not classified. Idle TUI alone was 3,440 KiB; post-turn TUI
  plus broker was 14,368 KiB before `/quit`. The broker receipt was retained.
  This is a short local real-inference topology observation; sampled RSS can
  miss peaks and double-count shared pages, and it excludes daemon, Docker,
  cloud, Pi and distributed operation. Preserve
  `eval/evidence/full-tui-real-broker-topology-{plan,development,interpretation}-1.json`;
  do not rerun or regrade. Whole-product resource acceptance remains open.
- Full's work-progress advisory now counts `read_many` alongside `read`,
  `list`, `search`, `inspect_project` and `exec`. The last registered
  self-development trace used three `read_many` calls before its first edit,
  but the previous counter ignored them. With at least three inspection calls,
  a low available token threshold also triggers the advice before the older
  six-call point; it leaves all authorized tools available and resets after a
  direct edit. Focused fixture controls cover both the call count and token
  threshold paths. The first all-feature Cargo run exposed the native live
  plugin's 16 KiB source ceiling: `workflow.lua` had grown to 16,751 bytes and
  a Minimum hot-swap test failed with `file exceeds byte limit`. Shortening
  redundant source comments brought it to 16,049 bytes; that exact test then
  passed. Sequential all-feature/no-default Cargo suites and strict Clippy
  then passed. This is an advisory, not evidence of a real-model quality
  improvement; do not regrade the frozen partial trial.
- One preregistered ordinary Full TUI self-development attempt on the older
  `read_many` path-only defect ended **partial**, despite its edited Lua passing
  all five independent offline checks after the run. The agent made its first
  edit after 10 requests / 84,036 measured journal tokens, then truthfully
  reported that it had not added tests, updated docs or verified the change.
  Early compaction occurred after six requests / 39,595 tokens. TUI exited and
  restored normally without an approval wait. Moving the isolated source to
  the required cache path exposed a runner defect: macOS fell back to `/tmp`
  for the native broker socket, so the runner did not retain the broker budget
  receipt. The journal's last measured assistant event was 11 requests /
  93,145 tokens, but the registered broker-count check remains unverified.
  Preserve the frozen plan, development report, interpretation, candidate patch
  and archived workspace named in
  `eval/evidence/hrns-selfhost-read-many-path-only-interpretation-1.json`;
  do not rerun or regrade. The runner now gives only broker scratch a short
  `/tmp` path while retaining source/evidence in cache; a focused native PTY
  control and five runner controls pass. General self-host reliability and Full
  v1 remain open.
- Full `read_many` now accepts a path without preselected line numbers, so an
  agent can inspect up to four known files in one bounded call. Explicit line
  ranges still work, and each result retains its own clipping cursor or error.
  The focused Full test covers a path-only large file, an explicit range and a
  missing file. This makes the tool usable earlier in unfamiliar coding work;
  no real-model reduction in inspection calls has been measured yet.
- An all-feature native binary passed three selected offline PTY controls after
  the early-compaction changes: multiline editing and history scroll, queued
  agent continuation across TUI restart, and an ordinary first turn that
  generates/deploys Lua. The first test invocation used the binary replaced by
  no-default Cargo tests and lacked `PYTHONPATH=eval`; those setup errors and
  the corrected passing invocation are retained in
  `eval/evidence/native-tui-selected-regression-offline-1.json`. These are
  fixture tests, not a real-model reliability measurement.
- Full now summarizes a large conversation once before the byte context limit
  when the available token threshold is below two thirds of the configured total.
  It requires at least four requests and a quarter of the token budget to remain,
  and leaves smaller contexts, task children, and Minimum/Standard unchanged.
  Early summary also requires actual prior conversation and a current user
  request of at most 8 KiB; a large single request must not fail trying to
  summarize history that does not exist.
  This addresses the failed self-host trace that spent 201,242 tokens before its
  first edit while retaining nearly 121 KiB of conversation history. Focused
  offline tests verify that normal model preparation summarizes and continues
  to the next response, while a large single request remains intact; sequential
  all-feature/no-default Cargo suites and strict Clippy pass. This has no registered real-model improvement
  measurement yet and does not regrade the frozen queue-policy condition.
- Fleet now distinguishes a queued job waiting for its submitting parent
  policy from an ordinary queued job. Queue status and single-job result expose
  a boolean only while a mismatched parent actively owns the queue; the Web
  table and detail explain why that parent will not execute the job. The actual
  wrong-parent → right-parent process control checks the flag before and after
  the original job completes. All 20 Web queue controls, no-default Cargo,
  JavaScript syntax and strict Clippy pass. The all-feature Cargo run had one
  transient `queue is busy; retry` failure in an isolated repair-followup unit
  test (198/199 non-ignored main-bin tests passed); that exact test passed in
  0.05 seconds when isolated. This is operator visibility, not automatic parent
  migration or whole Full v1 acceptance.
- Saved Web/TUI queue jobs now carry the submitting native parent policy
  identity in the same durable queue write. The daemon filters jobs for its
  identity and rechecks the binding under the claim lock before reserving a
  request or executing effects. This covers ordinary Web/TUI jobs and queued
  pipeline/harness jobs; legacy unbound CLI jobs remain accepted. A frozen
  actual-process test first demonstrated the flaw: a no-flow parent executed a
  saved Web job from a flow-enabled Web. One distinct preregistered ordinary
  Full TUI self-host attempt produced a partial daemon-only change but did not
  compile (five unmigrated enqueue callers), exceeded the 320,000-token plan
  limit at 321,361 tokens, and truthfully reported no functional or Cargo
  checks. Preserve `eval/evidence/hrns-selfhost-queue-policy-{plan,development,interpretation}-1.json`
  and its candidate patch; do not rerun/regrade. The subsequent product fix
  completed all callers. The development process test was corrected to launch
  the selected parent through the ordinary Web path and use canonical flow
  paths on macOS; this is not a regrade of the frozen attempt. Actual Web queue
  (20), Web API (17), pipeline (9), and harness binding (2) controls pass, as
  do sequential all-feature/no-default Cargo suites and strict Clippy. This
  verifies a local policy transition, not distributed coordination or Full v1.
  A read-only audit of that failed attempt found the first source edit after
  15 model requests and 201,242 measured tokens: 22 reads, six exec calls,
  two searches and one project inspection preceded it. This is the next
  self-host reliability target: preserve enough of the real coding budget for
  implementation and independent checks. See
  `eval/evidence/hrns-selfhost-queue-policy-trace-audit-1.json`; it is not a
  rerun or evidence that a particular prompt change would pass.
- Web now remains available for inspection when an explicit queue has an
  already-running parent with a different policy identity. Fleet exposes that
  startup error; all three Web submission paths (ordinary, pipeline, harness)
  reject an active mismatched parent before publishing a job. An actual older
  no-flow daemon/Web process control confirms that the Web session opens, the
  error is visible, and the rejected job is absent. All 19 Web queue and 17 Web
  API controls, no-default Cargo and strict Clippy pass. The all-feature Cargo
  suite had one wall-clock assertion failure in an unrelated one-second command
  timeout test (90/91 CLI cases passed); its focused diagnostic passed in 2.43s.
  Existing parents are not automatically migrated or stopped; a policy change
  still requires a deliberate parent transition, and Full v1 remains open.
- Full now grants project commands up to 180 seconds by default, while
  Minimum/Standard retain 60 seconds and an explicit configuration still wins.
  The Lua `exec` schema advertises the effective parent ceiling. This addresses
  the 60-second command cap observed in a failed self-host build; it does not
  regrade that frozen attempt or establish broader self-host reliability.
  Sequential all-feature/no-default Cargo suites and strict Clippy pass.
- The first saved Workflow now keeps the Web queue parent policy aligned even
  when a Lua plugin defines the initial flow. Writable Web with the flow
  extension creates one unrestricted initial graph and pins its path before
  parent startup. Runtime defers that untouched graph to a plugin definition;
  after an operator edit, the saved graph takes precedence. A Web process
  control checks plugin flow first, then a saved operator flow and available
  `queue_job` tool under the same explicit queue. `--extensions none` creates no
  graph. The 17 Web API controls, sequential all-feature/no-default Cargo tests
  and strict Clippy pass. A parent already running under the older no-flow
  identity still needs migration; this does not complete Full v1.
- Writable Full Web with the flow extension now creates an unrestricted Explore Workflow before
  starting its queue parent. First visual edit keeps the same operator-flow
  path in both processes; an actual Web process control saves a restrictive
  Workflow after parent startup and still queues, runs and resumes one job.
  Plugin-defined flows remain active when only the untouched initial graph
  exists, while a subsequently saved operator graph takes precedence. A Web
  process control checks queue tools after that first save with a plugin, and
  a separate control confirms `--extensions none` creates no graph. Real
  Chromium Workflow editing passes; 16 Web API, 18 Web queue, 9 Web pipeline,
  11 Chromium UI controls, sequential all-feature/no-default Cargo suites and
  strict Clippy pass. Existing pre-change parents with no flow
  path may still require an operator restart to adopt the new policy identity;
  distributed policy migration and Full v1 remain open.
- Current tracked Python sources are under `eval/` or `scripts/`; the inspected
  Full package had no Python runtime (see `docs/native-product-migration.md`).
  The native Docker command path uses a bounded tmpfs rather than the older bind
  mount described in `control/ISOLATED_WORKER.md`, now corrected. Three actual
  Docker controls with the pinned installed image passed: an allowed write,
  byte-limit refusal and 128-inode exhaustion with 127 partial files and
  confirmed container cleanup. The inode control's first stronger assertion
  failed because BusyBox returned exit 1 rather than the scripted 23 on
  redirection failure; the observation and corrected assertion are retained in
  `eval/evidence/native-docker-quota-inode-offline-1.json`. Sequential
  all-feature/no-default Cargo suites and strict Clippy pass. These are
  per-command container limits; direct host writes, whole-workspace lifetime bounds and
  Full v1 remain open.
- Saved Full TUI/Web queue watches now survive an unrelated foreground user
  turn and worker exit. A queued job already accepted by the independent parent
  remains watched until its result actually crosses into an automatic
  continuation prompt. A Web process control queues a job, runs another turn,
  closes Web, lets the parent finish, injects the recorded-start/before-prompt
  crash point, adds 70 newer sessions, and restarts Web. The original job is
  delivered once without resubmission. All 15 Web API controls, sequential
  all-feature/no-default Cargo suites and strict Clippy pass. This closes that
  local watch-loss window; effects after a committed continuation still follow
  the existing unknown-outcome rules, and Full v1 remains open.
- One preregistered physical Full Web → native queue → same-session real-model
  condition **passed**. The plan and runner were pushed at `bb20732` before
  inference. A physical Chrome Run click started the ordinary Web worker, which
  called `queue_job` once. One native parent job returned and wrote the exact
  file; Web resumed the same session once, the worker read the file and reported
  its content. No approval event or UI error; final worker exit zero. The two
  native broker routes recorded 3 requests / 14,680 tokens and 4 requests /
  15,845 tokens; wall time 66.251 seconds. Preserve
  `eval/evidence/native-web-queue-live-{plan,development,interpretation}-1.json`.
  The first launch used a Python without Playwright and stopped before the
  registered runner opened evidence or invoked inference; the sole model attempt
  used the existing Web test environment. Do not rerun or regrade. This verifies
  one local file job, not distributed recovery, six-stage repair or Full v1.
- Full Web conversations now attach the same native queue tools and parent
  startup control as ordinary Full TUI. Web tracks the agent's persisted queue
  watch, reads a terminal parent result, and resumes the originating coding
  session automatically without resubmitting the job. It restores saved watches
  after Web server restart, bounds the summary/batch/retry loop, and shows a
  short continuation notice instead of the internal prompt. A saved Workflow
  present at startup uses the same policy identity in Web and its daemon.
  Startup now scans all bounded session logs for saved watches, including older
  conversations after 70 newer sessions have been added. A startup race observed
  in that control is fixed: a newly acquired queue owner with no published
  policy ID is still starting, not yet a different policy. The 15 Web API
  controls, sequential all-feature/no-default Cargo suites and strict Clippy
  pass. This is local startup/restart behavior; an existing pre-change parent
  can still have a different policy identity. One real-model queued Web
  continuation is now recorded above; cross-host coordination and Full v1 remain open.
- A distinct preregistered physical Full Web Browser-tab → Session → native
  Chromium real-model condition **passed** once. A real browser created a
  two-step saved plan, clicked Use in Session and Run, and the composer carried
  the exact saved SHA-256. The ordinary Full worker used `gpt-6.1-sol`, invoked
  `browser_run` once, completed navigate/snapshot through parent-controlled
  Chromium on a synthetic local mTLS portal, and finally reported the observed
  submit button ID. No approval event or UI error occurred; worker exit zero,
  2 measured requests / 9,880 tokens / 25.391 seconds. Frozen plan/runner were
  pushed at `7360f00` before inference. Preserve
  `eval/evidence/native-web-browser-ui-live-{plan,development,interpretation}-1.json`;
  do not rerun or regrade it. This verifies the physical UI handoff for one
  simple plan, not autonomous plan creation, portal repair, real accounts, the
  six-stage workflow or Full v1.
- Full Web Browser **Use in Session** now composes a task from an unchanged
  saved plan without rewriting it. New or edited plans are saved first, and
  the exact saved SHA-256 is still passed to `browser_run` for execution-time
  verification. A read-only Web session can select a previously saved plan.
  Real Chromium controls cover both the edited-plan save path and the
  read-only no-write path; all 10 browser UI tests, the 13 Web API tests,
  JavaScript syntax and a Full binary build pass. This improves operator-to-
  agent plan use; a distinct registered real-model browser condition and Full
  v1 acceptance remain open.
- Full TUI no longer treats its pre-spawn `tui_queue_followup_start` event as
  proof that the queued result reached the coding agent. Saved watches remain
  active until the follow-up worker durably records its internal continuation
  prompt; an early worker exit retains only the still-undelivered result and
  restores its watch in the running TUI. A PTY restart control injects a
  recorded-start/worker-exit/no-prompt gap and verifies one eventual
  continuation, while the executable-removal PTY control still verifies
  failed-spawn recovery. Sequential all-feature/no-default Cargo suites and
  strict Clippy pass. This closes local crash windows before handoff; effects
  after a committed continuation remain subject to the existing unknown-outcome
  rules, and Full v1 remains open.
- Full TUI now keeps a completed queue result when its automatic follow-up
  worker fails to start. It records a compensating failed-start event so a TUI
  restart can restore the saved job watch, retries up to three times with a
  short delay, and leaves the result inspectable after that limit. A later
  completed job resets the start-failure limit for its originating session.
  The saved-watch unit control, sequential all-feature/no-default Cargo suites
  and strict Clippy pass. An actual PTY control now runs the ordinary TUI from
  a private binary copy, removes that executable only after the queued job
  returns, observes the follow-up spawn failure and saved result, restores the
  binary, then observes one successful automatic follow-up without resubmitting
  the job. This is a local recovery result, not general self-host reliability
  or Full v1 acceptance.
- A distinct preregistered Full TUI self-development condition for Web saved-job
  parent recovery **failed** its sole real-model attempt. The ordinary TUI
  changed `src/web.rs` and `ui/index.html` in an isolated source snapshot (24
  requests / 292,089 measured tokens / 257.693 seconds), exited and restored
  normally, and had no approval wait. Its final reply truthfully said the
  in-turn build timed out and behavioral checks were not run. Independent
  candidate build passed; the frozen Web API actual-process control passed,
  including completion of the same saved job after parent recovery. The real
  Chromium control reached and clicked the visible recovery button but failed
  waiting for its preregistered operator-facing success text: the candidate
  displayed raw JSON. The test stopped before asserting job completion from
  that UI click. Preserve `eval/evidence/hrns-selfhost-parent-recovery-{plan,
  development,interpretation}-1.json`, logs and compressed candidate patch.
  Do not rerun or regrade this condition. The product's separately tested Web
  recovery remains in the main tree. General self-host coding reliability and
  Full v1 remain open.
- Full Web Fleet now exposes a bounded parent-start recovery action for a
  writable automatic queue with unfinished jobs and no active owner. The
  `POST /api/queue/start` route checks those restrictions, starts only the
  native parent, and leaves the recorded job unchanged. An actual Web process
  control first makes parent startup fail after queue publication, rejects a
  second start while the lock is invalid, then removes the local fault and
  observes the original job finish after one start request. Real Chromium
  also displays the action, clicks it and observes the saved job complete.
  Read-only and `--no-queue-autostart` routes reject the action. This improves
  local recovery. The 27-case Web queue/pipeline suite, sequential all-feature
  and no-default Cargo suites, strict Clippy and JS syntax check pass.
  Distributed coordination and Full v1 remain open.
- Full Web and ordinary TUI queue submissions now validate and durably enqueue
  before lazily starting the native parent. Invalid default-queue submissions
  no longer start a parent. If the start lock fails after publication, both
  interfaces report that the job is saved but the parent did not start, rather
  than treating the request as an uncommitted failure. Actual Web/TUI process
  controls cover invalid input, normal execution and saved-job/start-failure;
  the real Chromium UI displays the warning while the queue retains one job.
  The full 27-case Web queue/pipeline suite and relevant TUI/harness controls
  pass. Sequential all-feature/no-default Cargo suites, strict Clippy and JS
  syntax check pass. Full v1 remains open.
- Full parent tool-result archival now stays active after its first 32 KiB
  trigger. Each later tool observation moves the oldest eligible result out
  of the active conversation while retaining the latest four; the exact old
  text remains available via `result_read`. A Full plugin control adds an
  eighth observation after the encoded history fell below 32 KiB and verifies
  the next exact saved artifact and unchanged newest result. This fixes the
  stop/start behavior seen in the latest self-host attempt. Sequential
  all-feature/no-default Cargo suites and strict Clippy pass. No new real-model
  token-saving claim follows from this offline control; Full v1 remains open.
- A distinct preregistered Full TUI self-development condition for Web recorded
  repair continuation **failed** its sole real-model attempt. In an isolated
  source snapshot before the Web repair work, the ordinary TUI made a four-file
  candidate (16 requests / 192,865 measured tokens / 209.372 seconds), exited
  and restored normally with no approval wait. It honestly reported partial
  work and unrun behavioral checks. An independent candidate build passed;
  the frozen Web API → daemon and missing-source controls passed 2/3, but the
  real Chromium UI control failed because the candidate put differently worded
  plan text in a separate element. The test did not reach the candidate's
  buttons, so their behavior remains unverified. Retain
  `eval/evidence/hrns-selfhost-web-repair-{plan,development,interpretation}-1.json`,
  its build/grade logs and compressed candidate diff. Do not rerun or regrade
  this condition. The already implemented Web repair flow remains independently
  tested; general self-host coding reliability and Full v1 remain open.
- Full parent coding sessions now begin archiving older tool output by 32 KiB
  of encoded conversation, rather than waiting until half of a large 128 KiB
  context fills. The latest four tool observations remain in active context;
  earlier full text stays in private state and is addressable through
  `result_read`. Minimum/Standard and bounded child tasks retain their prior
  behavior. An actual Full plugin control checks the 128 KiB case below the
  former half-context threshold, exact archival readback and recent output.
  Sequential all-feature/no-default Cargo suites and strict Clippy pass.
  This addresses repeated inspection cost seen in failed self-host plan 2,
  without rerunning it or claiming model-token savings before a new measured
  condition.
- Full Web Fleet can show a returned queue job's recorded repair plan and submit
  its latest exact path/SHA-256 as a follow-up typed pipeline job. It can open
  that plan directly in the Pipelines graph. The Web API
  checks the source receipt before snapshotting, and the queue checks the
  repair origin on publication. Fleet links the source and recent follow-ups;
  read-only/unknown jobs do not offer the action. Rust positive/forged-origin
  controls, Web API missing-source control, all 8 pipeline API regressions,
  sequential all-feature/no-default Cargo suites, strict Clippy and JS syntax
  check pass. An actual Chromium UI control opened the saved plan, graphed it,
  and sent the exact repair job/path/hash fields from Fleet. Its queue result
  and POST were intercepted, so it verifies UI wiring rather than an end-to-end
  daemon run; the separate Rust test covers queue publication.
  A further actual Web API → queue → daemon control seeds a source receipt,
  submits its exact repair plan, rejects a changed plan before a second
  snapshot, and observes the follow-up pipeline complete with its source link.
  All 9 Web pipeline API controls pass. The source receipt is synthetic; this
  does not prove that a real model produced the repair plan.
  This is explicit continuation of a recorded plan, not autonomous proof of
  safe external effects or Full v1 acceptance.
- Browser PDF link GETs now use the same parent-only bounded recovery as the
  credentialed HTTP tool: a received 502/503/504 can retry once, and a
  received 401 or login redirect can invoke a configured same-origin login
  before retrying the GET. Unknown transport outcomes and POST/PUT are not
  replayed; the browser workflow itself is not restarted. An actual
  Chromium/mTLS/Docker control verifies a one-time login redirect, second
  login and PDF publication. The full 15-case browser control, sequential
  all-feature and no-default Cargo suites (one test thread), and strict
  Clippy pass. The default parallel all-feature run had one storage lock
  test failure; that test passed alone and in the serial suite, so a
  concurrency-dependent test issue remains to diagnose separately. This
  addresses the download recovery path
  exposed by failed plan 11 without changing that terminal evaluation result.
- Full Web no longer fails its entire startup when the implicit default queue
  is unavailable. Fleet reports a bounded queue reason while sessions remain
  usable; a corrupt default queue record is not replayed. Explicit queue
  errors still fail startup. Actual Web controls pass for a non-private queue
  directory and a corrupt queue record. This fixes a regression introduced by
  default Web/TUI queue sharing; it does not establish distributed recovery or
  Full v1 acceptance.
- Registered broader Full TUI self-development plan 2 **failed** on its sole
  real-model attempt. An isolated source snapshot before the Web default queue
  implementation had one local Git commit and no remote, so later work was not
  available through history. The ordinary TUI inspected code but made no edits;
  its final answer truthfully said the task was incomplete. Independent actual
  Web/TUI/daemon controls passed 1/5 (the pre-existing explicit queue case) and
  failed all four default-queue conditions. The TUI exited/restored normally,
  with no approval wait; usage was 9 requests / 98,888 measured tokens in
  105.727 seconds. Preserve
  `eval/evidence/hrns-selfhost-full-tui-{plan,development,interpretation}-2.json`.
  Do not rerun or regrade the frozen condition. The already implemented shared
  queue remains independently tested; this result limits claims of general
  self-host coding reliability. Full v1 remains open.
- Ordinary Full Web startup now attaches to the same private per-workspace
  queue as the Full TUI. An idle Web page does not start a parent; Web queue
  submissions start a matching native parent, and reopening with unfinished
  jobs recovers it. Actual Web/daemon/worker controls pass the default
  queue path, first-submission startup and a cross-interface chain: Web enqueues,
  ordinary TUI recovers and completes, reopened Web reads the same result.
  Explicit `--web-queue` and
  `--no-queue-autostart` remain available. This connects the two Full interfaces
  through one queue; broader Web workflow and Full v1 acceptance remain open.
- The browser's bounded `http_non_success` download receipt now reaches the
  parent-observed executor ledger, including HTTP status and
  `browser_publication:"none"`. The Full `browser_run` result also exposes
  those fields. The supervisor keeps URLs, response bodies and stdout out of
  builder feedback. A focused receipt/secret-redaction control and actual
  mTLS/Chromium redirect control pass. This is an information-path fix from
  plan 11; it does not retroactively change that failed condition.
- Plan 11's retained candidates both stopped at their first training PDF
  with a generic browser "no artifact" error. The parent broker already
  returned a non-success HTTP status and no published file, but the browser
  layer discarded that status. Native browser reports now retain a bounded
  `failed_step` with HTTP status and `publication:"none"`, and classify the
  failure as `http_non_success`; they still preserve unknown overall effects.
  An actual mTLS/Chromium redirect control checks HTTP 302, no workspace
  artifact, cleanup and credential isolation. This improves repair evidence,
  not the terminal score of plan 11 or proof of a future candidate's success.
- Registered Full TUI later-session-expiry plan 11 **failed** on its sole
  real-model attempt after plan push `438c404`. The foreground queued one
  general job; the parent called `run_pipeline_with_repair` once, recorded
  a failed download step and two builder rounds, but both scored 0/1 with
  partial child outcomes and unknown browser effects. No source was accepted,
  so there was no prepared plan or six-stage follow-up deployment. The TUI
  inspected the reports and returned a truthful `not_accepted` outcome.
  Parent usage: 15 requests / 83,335 tokens; foreground: 6 / 61,895; wall
  280.087 seconds; cleanup exited zero. Retain
  `eval/evidence/native-tui-agent-revision-live-{plan,development,interpretation}-11.json`
  and the scanned five-file artifact manifest. The configured later session
  expiry was not independently proven by a retained HTTP status audit. Do
  not rerun or regrade plan 11. The new foreground continuation tool remains
  unexercised by a real model; Full v1 remains open.
- Ordinary Full TUI agents now expose `queue_repaired_pipeline`: given a
  source job ID, the native host submits its latest recorded plan with the
  saved SHA-256 and durable repair origin. An actual PTY control passed
  parent failure/accepted training, foreground tool submission and a
  separately completed follow-up pipeline; a changed-plan operator attempt
  was rejected before enqueue. Evaluation-only grading now has a separate
  chain path for a new later-session-expiry condition; its deterministic
  plan-receipt/source/follow-up control passes. Sequential all-feature and
  no-default Cargo suites, strict Clippy and the PTY control passed. No new
  real-model result yet; plan 10 remains failed and terminal. Full v1 open.
- Explicit `/pipeline --repair JOB_ID` now records a `repair_origin` receipt
  on its new queued job after verifying the source job's recorded plan and
  byte-identical pipeline snapshot. The source job detail lists matching
  active/recent archived follow-ups, and the follow-up detail links back to
  the source. An ordinary TUI PTY chain passed failure, accepted repair,
  changed-plan rejection, explicit completed deployment and both detail
  links. A focused forged-origin/snapshot Rust control passed. Archived
  follow-ups outside the bounded recent list still keep their own origin,
  but are not reverse-listed by the source job. This does not prove external
  effects safe or real-model autonomous repair; Full v1 remains open.
- The original queued repair job now says only that a plan exists; it no
  longer continues to label the plan "unexecuted" after an explicit
  `/pipeline --repair` run. The job detail directs the operator to the later
  job for its outcome. Rust status and ordinary TUI repair-chain controls pass.
  Later explicit runs now retain a source receipt; reverse listing remains
  bounded to active and recent archived jobs.
- Full TUI now accepts `/pipeline --repair JOB_ID` for explicit continuation
  of the latest queued repair plan. It submits the queue-recorded path and
  SHA-256, so changed bytes are rejected before a new job is enqueued.
  The job detail shows the command after the warning to inspect stopped-step
  external effects. An actual ordinary TUI control rejected a changed plan,
  then restored the original bytes and completed the new pipeline; the
  original failed pipeline was not automatically replayed. This does not
  verify external effects or prove real-model autonomous repair. Full v1
  remains open.
- Queued native repair now retains a bounded `repair_plans` receipt in the
  owning job, linked to the saved pipeline and builder reports with a verified
  plan hash. The Full TUI job status/detail and resumed conversation surface
  the plan as unexecuted. An ordinary TUI PTY control and adjacent general
  queue/builder controls passed; sequential all-feature and no-default Cargo
  suites and strict Clippy passed. This improves operator visibility and
  durable continuation, not proof of stopped external effects or autonomous
  deployment. Full v1 remains open.
- Full now has `run_pipeline_with_repair`: one native parent tool call runs a
  saved pipeline once, binds its actual failed step report/source into fixed
  builder training, and, if accepted, prepares a suffix-only plan. It refuses
  a repair spec with automatic deployment and does not execute the new plan.
  Requested step and plan destination are checked before the first effect.
  An actual fixed-response native process passed failure → accepted repair →
  `plan_ready` with no replay; a wrong-step call was rejected without running
  a pipeline. An ordinary Full TUI PTY control now queues one general job to
  the native always-on parent; the parent runs this chain, records the failed
  pipeline and accepted builder reports, leaves only a new plan, and the
  original TUI resumes once. Adjacent general-queue and queued-builder PTY
  controls pass. This reduces model-authored bookkeeping seen in plan 10, but
  has no registered real-model result and does not verify failed external
  effects or complete the six-stage deployment. Full v1 remains open.
- Registered Full TUI short-session plan 10 **failed** on its sole real-model
  attempt after plan push `8b59032`. The foreground queued one general job;
  the parent ran the retained pipeline and recorded download as partial with
  no published artifacts and five pending steps. It inspected the failed
  report/source but did not call `repair_pipeline_step`, start either fixed
  builder round or attempt the six-stage held-out deployment. It returned a
  truthful partial response about unresolved external effects. Parent usage:
  18 requests / 197,440 tokens; foreground: 4 / 27,061; wall 230.145 seconds;
  cleanup exited zero. The configured session-expiry fault was not independently
  proven by a retained HTTP status audit. Preserve
  `eval/evidence/native-tui-agent-revision-live-{plan,development,interpretation}-10.json`
  and its sanitized two-file artifact manifest. Do not rerun or regrade plan
  10. This shows that the agent did not distinguish safe repair training from
  effectful deployment; the new repair/plan APIs remain untested by a real
  model. Full's `run_pipeline` and `repair_pipeline_step` descriptions now make
  the distinction explicit: repairing from a saved source/report starts fresh
  declared training cases and never replays the failed pipeline; those cases
  have their own effects to inspect, while deployment still requires separate
  verification of the stopped step's effects. This guidance has no registered
  real-model result. Evaluate a different condition; Full v1 remains open.
- Full now exposes `prepare_repaired_pipeline` after an accepted
  `repair_pipeline_step` result. It verifies the original pipeline's completed
  prefix and unchanged input/plugin receipts, checks the builder report and
  accepted source identity, then writes a new suffix-only pipeline plan.
  Completed upstream artifacts become hash-checked external inputs; recorded
  handoffs become bounded memory. It does not dispatch work: the stopped
  step's external effects remain unverified, so a caller must inspect those
  before explicitly running the new plan. A fixed-response actual-process
  two-step pipeline failed at step two, accepted a repair, prepared a suffix
  plan, and completed a new run containing only step two. All seven native
  builder controls and sequential all-feature/no-default Cargo tests passed
  with four test threads. This is not real-model autonomous repair or proof
  that unknown remote effects are safe to repeat.
- `repair_pipeline_step` now accepts a saved pipeline whose later step failed
  and whose aggregate status is `partial`. It requires `stopped_at` to name the
  requested failed/partial/artifact-failed step, so a completed or unrelated
  step cannot be selected for repair. An actual two-step pipeline process
  produced a partial report, bound the sole retained source of the stopped
  second step, and accepted the measured repair. All seven native builder
  controls, no-default Cargo tests and strict Clippy passed. The all-feature
  Cargo suite had one unrelated credential-rotation test failure (returned
  `auth` instead of `transport` for the old ID canary); the same test passed
  when isolated. This remains an unresolved suite failure, not a green gate.
  This is a fixed-response product control, not a real-model
  autonomous repair result or a replay of the original pipeline.
- Full's local `exec` now resolves executable argv against a bounded system
  search path when the process starts with an empty `PATH`, and passes that
  path to child commands. This addresses the `sh` startup failure observed in
  the retained plan 9 parent trace without changing socket/stdio execution.
  An actual headless fixture with empty `PATH` executed `sh` and a nested shell
  lookup; all-feature and no-default Cargo tests and strict Clippy passed.
  Plan 9 remains failed; this is not a new real-model repair result. The
  fallback path covers standard macOS/Linux locations, not arbitrary toolchains.
- Full now has `repair_pipeline_step`: given a persisted pipeline report, failed
  step ID and saved builder spec, the parent reconciles unchanged input/plugin
  receipts and selects the step's sole source snapshot as revision baseline.
  It binds the recorded failure report as feedback before generator inference,
  without a model-authored edit to nested `repair.json`. An actual fixed-response
  pipeline failure → builder → accepted-source control passed; changing the
  retained source afterward caused an identity rejection before another builder
  report. All 14 native builder/owner-loss controls, sequential all-feature and
  no-default Cargo suites, and strict Clippy passed. This is a product response to plan 9's missing revision binding, not
  a new real-model repair result or final six-stage acceptance.
- Full now exposes `revise_harness` for runtime repair with required saved
  specification, failed source snapshot and JSON feedback paths. It binds the
  revision before builder generation. Saved repair specs can set
  `revision_required=true`; an unbound `build_harness` call then fails before a
  model request or child dispatch instead of silently becoming new generation.
  A fixed-response actual-process control passed the explicit binding through
  placeholder preflight and accepted a corrected second source; a second
  control showed the unbound call was rejected with no builder report. This
  addresses plan 9's missing-binding path but has no registered real-model
  result yet. Plan 9 remains failed and terminal.
- Registered Full TUI transient-PDF plan 9 **failed** on its sole attempt after
  plan push `e8feec0`. Foreground TUI queued one general job, the native parent
  ran a failed retained download and a two-round repair, and both candidates
  scored 0/1. No source was accepted or deployed; the six-stage held-out grader
  was not reached. The parent called `build_harness` on `repair.json` without
  binding its `revision` source/feedback to the actual failed report. The saved
  builder specification has no revision, so placeholder-preservation preflight
  was not engaged; both candidates used ungranted `{{username}}`/`{{password}}`
  instead of retained `{{user}}`/`{{pw}}`. The parent returned a truthful partial
  result, TUI restored, and cleanup exited zero. Foreground broker: 5 requests /
  42,174 tokens; parent: 24 requests / 196,383 tokens; wall 439.994 seconds.
  Preserve `eval/evidence/native-tui-agent-revision-live-{plan,development,interpretation}-9.json`
  and the scanned `development-9-artifacts` manifest/sources/reports. The
  initial report does not independently retain the HTTP 503 audit, so that
  specific trigger is unverified. Do not rerun or regrade plan 9. Next make
  runtime revision binding explicit and mandatory at the builder boundary when
  a repair is requested, instead of relying on an agent to edit a nested JSON
  object correctly. This failed condition does not prove a repair gain from the
  last-valid-source change. Full v1 remains open.
- After a generated Lua candidate fails preflight, the next fixed builder round
  now uses the last preflight-valid source as its implementation baseline, or
  the retained revision source snapshot if no valid candidate exists. The
  rejected source/hash and error remain in the report as feedback; the round
  records its baseline path. Continuation reconstructs the same baseline from
  completed round statuses rather than treating a rejected candidate as valid.
  Fixed-response revision and two-round loader controls passed. This removes a
  feedback-loop error observed after plan 7/8, but has no registered real-model
  repair result; those failed conditions remain terminal.
- Ordinary Full TUI now reports when a watched queued job first becomes running
  under an active native parent, once per job. It does not claim a running job
  started when parent ownership is absent, and terminal outcomes still come
  from the persisted result. A focused state-transition test, two actual PTY
  queue/follow-up controls, sequential all-feature/no-default Cargo suites and
  strict Clippy passed. This is operator progress visibility, not autonomous
  repair reliability or whole-product acceptance.
- Full Web's Browser Use in Session now includes the exact SHA-256 returned by
  plan save. The bundled `browser_run` compares that digest with the saved
  workspace bytes before invoking native Chromium; a changed plan returns a
  mismatch with no browser action. Existing unpinned `plan_path` calls remain
  accepted. All 13 actual native Chromium controls passed, including pinned
  execution, changed-plan pre-effect stop and Web API saved-plan handoff. Sequential
  all-feature/no-default Cargo suites passed. The physical Web UI control could
  not run in this environment because the evaluation-only Playwright Python
  package is absent. No new registered real-model result; Full v1 remains open.
- Registered Full TUI combined report-field/button drift plan 8 **failed** on
  its sole real-model attempt after preregistration/push `c04a6a3`. The TUI
  queued one parent job, the retained download stopped, and both fixed repair
  rounds evaluated but scored 0/1. Neither source was accepted or deployed;
  the six-stage held-out grader was not reached. Both candidates replaced the
  retained `{{user}}`/`{{pw}}` browser placeholders with ungranted
  `{{username}}`/`{{password}}`, so login stopped with a secret grant error
  before PDF publication. The current preflight catches unavailable dynamic
  loaders but not this parent secret binding regression. The parent reported
  failure without effect replay, TUI restored and cleanup exited zero.
  Foreground: 4 requests / 25,980 measured tokens; queued parent: 25 requests /
  191,445 measured tokens; wall 507.85 seconds. Preserve
  `eval/evidence/native-tui-agent-revision-live-{plan,development,interpretation}-8.json`
  and the scanned six-file `development-8-artifacts` manifest/sources/reports.
  Do not rerun or regrade this condition. The next product change lists exact
  retained `{{name}}` placeholders in the generator prompt and preflights
  additions/deletions before child dispatch. An explicit operator flag allows
  intentional binding changes. Fixed-response builder controls covered
  mismatch rejection, next-round acceptance and the explicit override;
  sequential all-feature/no-default Cargo suites and strict Clippy passed.
  This new behavior has no registered real-model repair result. Full v1 remains
  open.
- Full builder now preflights generated Lua syntax and direct calls to unavailable
  dynamic loaders before child dispatch. It saves rejected candidate bytes/hash
  and explicit reason for the next fixed revision; comments and strings do not
  trigger loader rejection. An actual fixed-response builder case retained and
  rejected a plan-7-shaped `load()` candidate without dispatching a child, while
  the accepted-source deployment control still passed. Sequential all-feature
  and no-default Cargo suites plus strict Clippy passed. This is a bounded
  preflight, not proof of candidate semantics or a new real-model repair result.
  A further fixed-response two-round builder control rejected a `load()` source
  without child dispatch, then evaluated and accepted a standalone replacement
  in the next fixed round. This verifies the control path for revision after a
  preflight rejection; it does not show a real model made that revision.
- Registered Full Web saved-browser-plan live condition 1 passed on its sole
  gpt-6.1-sol attempt after plan/runner push `a385651`. Web API saved a plan,
  an ordinary Full Web session invoked `browser_run(plan_path=...)` once, and
  native Chromium navigated a local mTLS portal and returned a snapshot with
  submit button ID. Parent broker made 2 requests / 8,254 measured tokens in
  10.71 seconds. Worker exited zero with no approval event. See
  `eval/evidence/native-web-browser-live-{plan,development,interpretation}-1.json`.
  The grader checked the tool result, not the final assistant wording; the
  condition used Web API rather than a physical UI click, and only one simple
  synthetic portal. Do not rerun/regrade it or generalize to runtime repair,
  real accounts, the six-stage scenario or Full v1.
- Ordinary Full now loads the bundled browser Lua recipe when its parent has
  both a configured native secret broker and Docker browser, with execution
  allowed. The Web Browser tab's saved `plan_path` can therefore be used in a
  Full session without a separate `--plugin` argument. Explicit plugins that
  register `browser_run` take precedence; scoped children still select their
  own recipe and grants. A saved plan executed through actual native Chromium
  with no browser plugin flag; sequential all-feature/no-default Cargo suites
  and strict Clippy passed. The first test image lacked Chromium; selecting the
  installed browser tool image passed the same test. This verifies the Full
  runtime tool path. A Web API integration then saved and reopened a plan,
  started an ordinary Full session, and executed the same saved plan through
  actual Chromium without a browser plugin flag. All 12 native browser controls
  passed. This is fixed-response integration, not real-model use of the Web
  handoff or Full v1.
- Full Web now has a Browser tab that diagrams and edits ordered native browser
  operations in workspace `*.browser.json` plans. Rust reads/saves with confined
  paths, a workspace lock, 32 KiB and exact stale-file SHA-256 checks, and the
  same structural validator as `hrns-browser`. Saving does not run the plan.
  `recipes/browser.lua` accepts `plan_path` alone to execute that exact JSON
  through the parent-configured browser; Web's Use in Session prepares an agent
  prompt and requires parent action/image grants. An
  actual Chrome UI control created, graphed, saved, reopened and handed the
  plan to Session; an actual native Chromium control executed a saved plan via
  Lua. Web API confinement/CAS controls and existing Workflow UI passed.
  Sequential all-feature/no-default Cargo suites and strict Clippy passed.
  The first Web regression invocation used the no-default debug executable
  after the no-default suite; rebuilding Full restored the intended binary and
  all focused Web checks passed. This adds visual editing of declared browser
  steps, not arbitrary Lua, a real cloud account or Full v1 completion.
- Native Chromium selector steps now have a 15-second default wait, with an
  explicit 1–60000 ms `timeout_ms` override inside the overall browser deadline.
  A missing selector stops with bounded `selector_not_found` and `stopped_at`
  instead of consuming the entire browser command deadline. The category
  survives the parent executor receipt and the Lua recipe/builder guide exposes
  the new contract. An actual Chromium missing-click control verified the
  category, stop index, no POST, cleanup and no overall timeout; existing login
  and PDF download still passed. The first test mistakenly forbade Chromium's
  favicon GET and was corrected to check the relevant no-POST condition.
  Sequential all-feature/no-default Cargo suites and strict Clippy passed. This
  has no registered real-model repair result and does not change plan 7's failure.
- Registered Full TUI button-drift runtime repair plan 7 **failed** on its sole
  real-model attempt after plan push `3005351`. The foreground queued one general
  parent job, the initial six-stage pipeline stopped at download, and the two
  fixed repair rounds scored 0/1 with no accepted source or deployment. Both
  candidates called the required `acquire_invoices` and `finish` once but
  published no PDFs. Round 1 reported `ambiguous_retained_source`; round 2
  reported an unavailable Lua loader. Both saved candidates invoke `load()` to
  run prior source text, which the child sandbox does not provide. They attempted
  snapshot-based button discovery but did not complete acquisition. The parent
  truthfully reported partial, TUI restored, no effect replay, and cleanup
  exited zero. Parent usage was 25 requests / 212,013 tokens in 448.174 seconds,
  including a 12,013-token terminal overshoot of the 200,000 pre-request
  threshold. The evaluator's completed-pipeline/held-out grader was not run.
  Preserve `eval/evidence/native-tui-agent-revision-live-{plan,development,interpretation}-7.json`
  and the scanned four-file `development-7-artifacts` manifest/sources/reports;
  do not rerun or regrade this condition. The initial browser click failure is
  not independently proven by the parent's timeout summary. The builder guide
  now names unavailable dynamic Lua loaders and says the revision source is
  prompt context, not a child file; candidates must be standalone replacements.
  Focused native builder controls pass. This guidance has no registered real-
  model result. Improve validation and assess a distinct registered fault-repair
  condition only after broader product work. Full v1 remains open.
- Native Chromium `snapshot` now includes at most 32 button IDs, names, types
  and 128-character labels, without input values. This supplies the selector
  evidence needed to repair a report form whose submit button changed, instead
  of guessing from the failed click. The Full builder prompt and browser recipe
  describe the bounded shape. A distinct mock portal `button_renamed` fault
  preserves the existing `period` job contract while changing `#search` to
  `#fetch`. The mock mTLS portal check, an actual Chromium login snapshot,
  sequential all-feature/no-default Cargo suites and strict Clippy passed.
  Plan 7 later exercised this fault and failed as described above; plan 6
  remains failed. Neither result demonstrates a successful button repair.
- A read-only audit of the failed workspace-find self-host trace found 17
  requests / 219,704 measured tokens, first source mutation at request 12
  through a Python `exec` command, five later requests spent mostly on diff
  and source inspection, and no compaction or post-edit check. This does not
  prove a single failure cause; see
  `eval/evidence/hrns-selfhost-workspace-find-trace-audit-1.json`. Full `exec`
  now accepts optional `observe_paths` for up to eight declared confined
  workspace files. Parent file receipts before and after a returned command
  report `changed_bytes`, `same_bytes`, or `unverified` without file contents.
  Observed changed bytes refresh Full's edit-check and work-progress advice.
  Unnamed files, a missing boundary receipt and transient changes between
  equal hashes remain unknown. An actual Full fixture changed an existing
  file, observed equal bytes on a no-op, and created a file with an
  `unverified` before boundary; Standard's schema was unchanged. Sequential
  all-feature/no-default Cargo suites and strict Clippy passed. There is no
  registered real-model coding result for this feature yet, and the earlier
  self-host failure remains failed. Continue broader coding/always-on runtime
  repair, distributed coordination, real accounts/Pi and whole-product limits.
- The sole preregistered ordinary Full TUI self-host workspace-search task
  **failed** after plan push `1ed2801`: 17 measured requests / 219,704 tokens /
  202.64 seconds. The agent made a partial `/find` edit, accurately reported
  that Enter navigation and checks were unfinished, restored the terminal and
  did not wait for approval. The frozen grader was not run. Its retained diff
  also had a `search_text` arity error. Preserve
  `eval/evidence/hrns-selfhost-workspace-find-{plan,preflight,development,interpretation}-1.json`
  and the compressed candidate patch; do not rerun or regrade this condition.
  Separately, the current product tree now has local bounded `/find` source
  search and Enter-to-file navigation using confined reads. A corrected actual
  PTY product check covers both selected files, no match, terminal restoration
  and no model journal; a Rust test covers ordering, 100-hit cap, `.hrns` and
  symlink exclusion, and cancellation. Existing conversation search PTY,
  sequential all-feature/no-default Cargo suites and strict Clippy pass. The
  frozen self-host grader had an Esc omission when quitting its no-match view;
  it remains unchanged, and the separate product test corrects that exit
  sequence. This product work does not turn the registered self-host failure
  into a pass or establish broad coding reliability.
- Full headless `-p --json` and `--continue --json` now emit a terminal
  `agent_outcome` with `status:"unknown"` and `reason:"runtime_error"` (or
  `interrupted`) if the agent runtime returns an error before a final response.
  The process still exits nonzero; the event carries no raw error text or
  inferred effect status. An actual Full binary with an exhausted fixture
  verified this path, and all nine offline headless cases, sequential
  all-feature/no-default Cargo suites and strict Clippy passed. This is a
  conservative corpd handoff for runtime errors, not a general verified
  completion contract. Broader self-host coding and Full v1 remain open.
- Delegated children now return bounded parent-observed `executor_receipts`
  alongside model receipts: ordinal, browser/broker/command surface, exit code,
  timeout, cleanup, truncation, unknown-outcome and no-effect preflight flags.
  The native browser additionally emits a fixed failure category and stopped
  step; `unknown_action` is distinguishable from arbitrary redacted error
  text. The Full builder persists these receipts in each training case and
  includes them in fixed next-round feedback even when candidate Lua hides
  its tool failure. The bundled browser recipe exposes the safe category.
  No argv, URL, stdout, stderr or credential text enters these receipts.
  Focused Rust secrecy/category controls, an actual Docker builder with three
  executed child commands and retained receipt checks, and actual Chromium
  unknown-action plus two-round browser-builder controls passed. The initial
  Docker control failed because its fixture decoded a clipped large tool
  response; it now reads the durable saved report and passed. Sequential
  all-feature/no-default Cargo suites and strict Clippy passed. This does not
  retroactively explain plan 6's hidden tool failure or prove autonomous
  repair; a distinct registered condition is required for model behavior.
- Registered autonomous Full TUI runtime-repair plan 6 **failed** on its sole
  real-model attempt after plan push `652eeba`. The initial six-stage pipeline
  stopped at download. The builder generated and evaluated both candidates;
  neither passed the fixed training case. Round 1 missed the existing `period`
  string in `job.json` and stopped before browser use. Round 2 found the period
  but reported native execution failure without preserving the concrete tool
  detail; it selected a default browser action instead of the existing
  `job.action`, a plausible but unproven cause. No source was accepted or
  deployed, and held-out grading did not run. The parent job returned and TUI
  restored. Usage was 25 requests / 194,642 measured tokens with complete
  accounting, wall time 452.295 seconds. Preserve
  `eval/evidence/native-tui-agent-revision-live-{plan,development,interpretation}-6.json`
  and `development-6-artifacts`; do not rerun or regrade. The contract reminder
  alone did not solve autonomous repair. The builder now records bounded,
  value-free top-level JSON field names/types for declared small trial inputs
  and presents them to candidate generation, tied to the source SHA-256 and
  child destination. A fixed-response parent revision/deployment control
  verifies the shape is visible and a synthetic credential value is withheld.
  Sequential all-feature/no-default Cargo suites and strict Clippy passed;
  four copied artifact receipts match their saved files. This new shape
  feature has no registered real-model result yet.
- Registered autonomous Full TUI runtime-repair plan 5 **failed** on its sole
  real-model attempt after plan push `681d512`. The 180-second HTTP condition
  passed candidate generation twice, unlike plan 4's provider stream failure.
  The initial six-stage pipeline stopped at download. Both fixed repair rounds
  evaluated candidates but scored 0/1: their generated plugins required new
  credential-reference fields in `job.json`, while the retained plugin used
  parent-supplied browser placeholders and the fixed job input contained only
  action, URL, period and invoice numbers. No accepted source or held-out
  deployment exists. The parent job returned, TUI restored, and evaluator
  recorded `failed` because no completed final pipeline existed. Queue usage
  was 26 requests / 200,954 measured tokens (954 terminal overshoot), with
  complete usage; wall time 535.487 seconds. Retain
  `eval/evidence/native-tui-agent-revision-live-{plan,development,interpretation}-5.json`
  and the `development-5-artifacts` manifest/sources/reports; do not rerun or
  regrade. The longer deadline enabled generation in this one condition but
  does not generally cure provider timeout. In response to the observed
  contract drift, the Lua builder revision prompt now explicitly preserves
  existing input fields, parent secret placeholders, output paths and caller
  protocol. A focused actual parent revision/deployment fixture passed. This
  prompt change has no registered real-model result yet.
  Sequential all-feature/no-default Cargo suites and strict Clippy passed
  after the prompt change; the preserved four artifact receipts match their
  copied files.
- The Full headless JSON stream now emits a terminal
  `agent_outcome` event with `status:"partial"`,
  `reason:"broker_budget_exhausted"` and the incomplete response before its
  nonzero process exit. This makes the returned work visible to a corpd JSON
  caller as well as to text `-p`. An actual Full binary with a fake zero-budget
  Unix broker verified text and JSON outcomes with zero model requests. The
  existing explicit-socket fixture now accepts read-only budget-status frames.
  All eight offline headless controls, 89 all-feature CLI tests, sequential
  no-default Cargo tests and strict Clippy passed. This only covers the broker
  budget-stop case; a general structured outcome contract is still open.
- Full headless `-p` and `--continue` now exit nonzero when Lua records a native
  broker budget stop, while retaining the explicit incomplete/unverified response
  on text stdout. This lets a corpd caller distinguish the partial return from a
  successful process exit without a human approval wait. An actual Full binary
  with a fake zero-budget Unix broker made only read-only budget-status requests,
  returned the incomplete text, and exited nonzero. The existing broker completion
  CLI fixture was corrected to handle multiple read-only status frames before its
  model response. Sequential all-feature and no-default Cargo suites and strict
  Clippy passed. This does not prove real-model work or cover other kinds of
  incomplete agent responses; the broader outcome contract remains open.
- A Full general daemon job that stops because the native broker reports zero
  remaining budget now persists `agent_outcome:"partial"` and
  `agent_reason:"broker_budget_exhausted"` alongside its process status
  `returned`. Queue status/result, recent archive summaries, the TUI job list
  and automatic follow-up, and Web Fleet expose this semantic outcome so corpd
  need not parse the response prose. The runtime captures the durable
  `broker_budget_stop` event after journal append; no new inference or replay is
  performed. An actual daemon with a fake zero-budget Unix broker returned
  the structured fields with zero model requests; focused TUI controls passed.
  Embedded Web JavaScript syntax, sequential all-feature 190/190 (5 ignored),
  no-default 49/49 and strict Clippy passed. A later actual Chrome control
  started a zero-budget native daemon job and verified Fleet's `Agent partial`
  row and `agent partial (broker_budget_exhausted)` detail without page errors.
  This does not mean the unfinished work completed or prove model behavior.
- Plan 4's initial download was `unknown` after native Docker could not read
  its daemon identity. Source inspection shows this preflight occurs before
  container creation and before the ownership journal, so that specific
  requested command was not started. Native Docker now returns a bounded
  nonzero tool result with `preflight_no_effect:true` for daemon-ID and image
  availability failures at this stage, allowing
  the child and pipeline to report a failed stage rather than losing the
  delegated result to an exception. Local fake-Docker controls verify no
  journal/container creation, one conservatively consumed command allowance,
  and the returned failure. An offline Lua pipeline control verifies a
  delegated child returning `partial` records a failed pipeline with a partial
  step, while an exception still records an unknown step. An actual native
  daemon → delegated Minimum child → fake-Docker preflight → parent pipeline
  fixed-response control now returns a partial child and a failed pipeline
  with that step `partial`, without a container or executor journal. This
  verifies the product process path without real inference; autonomous model
  behavior is still unproven. The child's `exec` tool now includes
  `preflight_no_effect=true` in its model-visible header, ahead of bounded
  stdout/stderr; a focused Lua tool control verifies the exact signal. Serial
  all-feature 190/190 (5 ignored), no-default 49/49 and strict Clippy passed
  after this change. Failures
  after possible container creation remain
  unknown; plan 4 is unchanged.
  The first parallel all-feature suite failed one pre-existing credential
  rotation test; that test passed in isolation and the serial all-feature
  suite passed 189/189 (5 ignored). No-default passed 49/49 and strict Clippy
  passed. The parallel failure's cause remains unproven.
- Plan 4's retained native broker diagnostic for attempted request 22 says
  `timeout expired`; request 21 and 22 each occupied about 125 seconds before
  the next receipt, near that condition's registered 130-second HTTP limit.
  This identifies the last generation failure as a timeout, but does not prove
  whether the provider was making progress inside the stream or why the first
  failure occurred. The broker now classifies known HTTP/I/O timeouts as
  `timeout` in both the response and per-request receipt, separately from other
  transport failures; it still makes no automatic retry and retains the failed
  trial unchanged. This is diagnostic product progress, not a timeout cure or a
  new real-model repair result. A distinct registered condition must decide a
  suitable deadline and test whether generation/repair completes.
- The native inference broker now answers a read-only budget-status frame on
  its existing private Unix socket without spending a model request. Full
  workers show the smaller worker/broker request and token remainder and retain
  separate broker fields. At an observed zero broker remainder, Lua records a
  `broker_budget_stop` and returns an explicitly incomplete/unverified response
  without attempting another provider call or replaying effects. This addresses
  plan 4's misleading worker-only remaining budget; it does not guarantee a
  final provider reply when one request crosses the threshold. Focused Rust/Lua
  controls and an actual no-inference native socket query passed; sequential
  all-feature 186/186 (5 ignored), no-default 49/49 and strict Clippy passed.
  No registered real-model result exists for this change yet.
- Native inference broker failures now retain a credential-free
  `provider-error-N.json` receipt for each attempted request as well as the
  existing latest `provider-error.json` alias. Plan 4's two provider-stream
  failures overwrote the alias, losing the first diagnostic; this change
  preserves both without retrying or claiming completion. It checks all known
  protected tokens before persisting a transport detail. Focused HTTP and
  transport failure tests, sequential all-feature 183/183 (5 ignored),
  no-default-feature 47/47 and strict Clippy passed. No new real-model result
  exists for this product change; historical plan 4 remains failed.
- Registered autonomous Full TUI repair plan 4 **failed after the initial
  pipeline**. The foreground submitted one general parent job. The parent ran
  the changed-form six-stage pipeline once; download failed and later stages
  remained pending. It constructed repair input from the actual saved report
  and entered the fixed two-round builder, but both rounds ended
  `generation_failed` from provider stream errors before a candidate could be
  scored. After that, the parent broker reached its 200,000-token run budget
  before a final model response. The queue job failed, its usage receipt is
  incomplete, and no repaired source or held-out deployment exists. The TUI
  reviewed the job and restored the terminal. Preserve
  `eval/evidence/native-tui-agent-revision-live-{development,interpretation}-4.json`;
  do not rerun or regrade. No research subagent was called, so the new token
  ceiling was **not exercised** in this condition. Next investigate stream
  failures and budget exhaustion as separate issues; keep the six-stage goal.
- Full's read-only `subagent` now gets a default per-research token ceiling:
  one fifth of the configured total, at most 40,000. A caller can request a
  higher explicit ceiling within the parent total. The child returns an
  incomplete finding when its accounted usage reaches the threshold, leaving
  the shared budget for parent action; a final provider request can overshoot.
  This is a product response to plan 3's 57 repeated child reads before the
  200,000-token parent limit, not a claim that the six-stage repair now passes.
  Focused Lua behavior tests, sequential all-feature 181/181 (5 ignored),
  no-default-feature 47/47 and strict Clippy passed. A distinct registered
  real-model condition is still needed to measure the effect.
- Registered autonomous Full TUI repair plan 3 **failed before the pipeline**.
  The foreground model submitted one general `queue_job` with declared input
  receipts and yielded to the native parent. The parent made 28 measured model
  requests and reached 207,331 tokens against the registered 200,000-token
  pre-request threshold (7,331 terminal overshoot), after planning, reads and
  a subagent. It saved no pipeline or builder report. The TUI resumed, reviewed
  the failed job and restored the terminal. Preserve
  `eval/evidence/native-tui-agent-revision-live-{development,interpretation}-3.json`;
  do not rerun or regrade. The frozen six-stage condition's repair, held-out
  artifacts, route and secret checks were not exercised. Next measure and
  reduce parent context consumption in a distinct condition while retaining
  the six-stage target and truthful failure handling. The new evaluator reads
  model-chosen job IDs and parent-recorded paths; its unit and PTY controls
  passed before this attempt, but they do not change the failed live result.
- Full TUI `queue_job` can now declare up to 64 existing workspace `inputs`.
  The foreground worker stores bounded byte-count/SHA-256 receipts, and the
  native parent checks them before starting its inference broker. A changed or
  missing input fails without model calls or workspace effects; prompt-only
  filenames remain unpinned. The model-facing tool description now explains
  that dependent run/inspect/repair/deploy steps sharing report paths should
  stay in one general parent job, while typed queue tools suit standalone
  jobs. Actual PTY fixed-response submission/readback and a real daemon
  changed-input control passed. This is a product provenance improvement, not
  a real-model autonomous repair result.
- Successful Full TUI `queue_job` submission now yields the foreground turn
  immediately after its tool batch. It records `queue_yield` as an orderly
  handoff, retains the TUI's durable watch, releases the workspace for the
  native parent and resumes the original session only after a saved terminal
  job outcome. This addresses the plan-2 observation that the foreground model
  kept working after it had queued a general repair. The actual PTY fixed-
  response control verified the handoff, parent file effect, single automatic
  follow-up and terminal restoration. Sequential all-feature binary tests
  179/179 (5 ignored), no-default-feature tests 45/45, focused new queue-yield
  Rust assertion and strict Clippy passed. There is no registered real-model
  result for this new product behavior yet; Full v1 remains open.
- Successor agent-queued runtime-repair plan 2 **failed in the evaluator** after
  real foreground inference. PTY draining started the ordinary Full TUI turn;
  the model queued `failure.json` with `queue_pipeline`, inspected its failed
  result, then called `queue_job` for a general repair continuation. The
  evaluator's fixed one-job/`repair`-ID assumption did not match that autonomous
  sequence. It raised `OSError: Bad file descriptor` and closed the TUI while
  the second job was still queued. The first job returned a failed pipeline;
  no repair/deployment result is graded. Preserve
  `eval/evidence/native-tui-agent-revision-live-{development,interpretation}-2.json`;
  do not rerun or regrade. A next distinct evaluator must track model-created
  job relationships and all their terminal outcomes, then independently grade
  saved reports. This is evaluator evidence, not Full v1 acceptance.
- The first registered foreground-agent `queue_job` runtime-repair trial
  **failed before inference**: ordinary TUI started, but the evaluator waited
  1200 seconds without a foreground tool call or queued job. Its result and
  interpretation are retained as `eval/evidence/native-tui-agent-revision-live-
  {development,interpretation}-1.json`; do not rerun or regrade. The evaluator
  had stopped draining PTY output after a 617-byte paste, so a blocked terminal
  output buffer is suspected, not proven. Successor plan 2 fixes the evaluator
  to drain PTY output and require a foreground journal within 60 seconds. An
  actual TUI fixed-response preflight with the same pasted prompt started and
  restored the terminal; model inference, queueing and repair were not exercised.
  Plan 2 is a distinct condition with unchanged product binary and independent
  repair grader, at `eval/evidence/native-tui-agent-revision-live-plan-2.json`.
- Ordinary Full TUI foreground agents can now use `queue_job` for a bounded
  general task, without an operator `/queue` command. It starts the same native
  parent on demand, records a durable job ID and watch, and automatically
  resumes the original TUI session when the job reaches a terminal state.
  Parent policy/resource limits remain in force; named workspace files in a
  general prompt are not hash-pinned, so typed `queue_pipeline`/`queue_harness`
  remain the path for declared immutable dependencies. An actual PTY fixed
  response control verified foreground submission, one parent file effect,
  returned status, one automatic follow-up and terminal restoration. Sequential
  all-feature binary tests 179/179 (5 ignored), no-default-feature tests 45/45,
  and strict Clippy passed. No real-model `queue_job` result or autonomous
  runtime-repair planning claim exists yet.
- The new preregistered ordinary Full TUI runtime-repair condition **passed
  22/22** on its sole real-model attempt after plan push `83223a4`. Full TUI
  started without `--queue`; operator `/queue` launched the native parent on
  demand. A changed portal form made the initial six-stage pipeline stop at
  download with later steps pending. Two fixed repair candidates scored [1,1],
  the earliest accepted source was deployed into the other-month six-stage
  pipeline, and independent PDF/JSON/CSV/DuckDB/S3/Drive, source/route/secret,
  terminal and no-approval checks passed. Durable queue usage was 31 requests /
  139,751 nonestimated tokens / 309.905 seconds. Saved initial and final reports,
  both repair candidates, best source, queue usage and session log are retained
  with a hash manifest. The fixed-response preflight passed 21/22 checks; its
  nonestimated usage check was deliberately not exercised. Evidence:
  `eval/evidence/native-tui-runtime-revision-live-{plan,preflight,offline,development,interpretation}-1.json`
  and `eval/evidence/native-tui-runtime-revision-live-development-1-artifacts/`.
  Do not rerun or regrade. Scope: operator-submitted task, one disclosed form
  drift in a synthetic portal, local cloud mocks, only download Lua revised;
  no owner crash in this run, real accounts, distributed takeover, Pi topology
  or whole Full v1 acceptance.
- The distinct preregistered ordinary Full TUI six-new-Lua condition **passed
  23/23** on its one real-model attempt. Six builders each measured two candidates
  and accepted a best source; one queued six-stage pipeline deployed those six
  digests. Independent PDF, JSON, CSV, DuckDB, S3 and Drive checks, automatic
  follow-up, terminal restoration, credential isolation and no approval wait
  passed. Durable parent-requested routes covered all 12 child requests in the
  declared per-step model order. Nonestimated usage was 68 requests / 280,436
  tokens: foreground 52/207,109, queue 12/17,370, follow-up 4/55,957;
  wall time 716.523 seconds. Retained source/output artifacts, queue usage and
  session journal independently reproduce the route/usage totals. The initial
  offline attempt was interrupted after a fixture ID/swap race, preserved; a
  corrected fixed-response preflight passed without exercising real-model usage.
  Plan 8's inconclusive 21/23 result remains unchanged. Evidence:
  `eval/evidence/native-tui-six-generated-live-{plan,preflight,development,interpretation}-9.json`,
  `eval/evidence/native-tui-six-generated-live-development-9-artifacts/`,
  and `eval/evidence/native-tui-six-generated-offline-{9,9b}.json`. Do not rerun
  or regrade plan 9. This is one synthetic portal and local mock cloud; no
  injected runtime fault, real accounts, distributed ownership, physical Pi
  topology or whole Full v1 acceptance.
- Native Web Fleet now renders a bounded parent-requested model route column,
  and the saved-run pipeline graph shows each observed step's route beneath its
  declared model. Per-row unaccounted usage is shown alongside tokens; missing
  routes say the request history is unavailable. The Fleet and editable
  pipeline browser controls passed in actual Chrome with a temporary
  evaluator-only Playwright install, and all-feature/no-default-feature builds
  plus strict Clippy passed. These are displayed parent requests, not provider
  execution attestation or a whole Full v1 acceptance result.
- Physical Pi verification remains unavailable from this Mac: a current
  `BatchMode` SSH probe to `rpi-zero2-01` again returned `Permission denied
  (publickey)`. No Pi measurement is claimed from this attempt. In parallel,
  the Full TUI saved-pipeline summary now exposes nonzero
  `unaccounted_requests` beside per-step tokens so incomplete usage is visible;
  focused all-feature and no-default-feature checks plus strict Clippy passed.
  The native product migration document now distinguishes implemented native
  `/login` and its synthetic callback test from still-open real-account login
  acceptance and rotating-token persistence.
- The parent-requested model route receipt now retains the **latest** 128
  requests in a bounded ring, rather than only the first 128 of a long-lived
  parent. Later scoped child jobs can therefore receive complete route receipts;
  queries reaching before the retained window return partial routes with
  `requested_models_complete=false`. A 130-request fixture control verified both
  cases, sequential all-feature/no-default-feature checks and strict Clippy
  passed. The six-stage live condition above exercised complete route receipts
  within the retained window; it did not exercise a live 128-request rollover.
  These are parent-requested routes, not proof of provider-selected identity.
- Full TUI job detail now has `v` to inspect a saved pipeline as a compact
  per-step view: status, bounded parent-requested model sequence, requests,
  tokens and estimated-usage flag. `o` still opens raw JSON. Older reports
  without a complete requested-model receipt explicitly show only the declared
  model and say the request history is absent; the display does not claim
  provider-confirmed model identity. A focused Rust view test and an actual PTY
  control that builds two Lua plugins, queues their dependent pipeline, opens
  `v` and returns to the conversation passed. The no-default-feature build and
  strict all-feature Clippy passed. No
  registered real-model result exists for this TUI display yet. The PDF design
  infographic is at `docs/infographic/hrns-control-evolution-2026-10-28-revised.pdf`.
- The sole preregistered real-model ordinary Full TUI all-six new-source
  condition (corrected CRLF contract, plan 8) completed six two-round builders,
  queued one six-step pipeline, passed independent PDF/JSON/CSV/DuckDB/S3/Drive
  checks, automatically resumed the TUI and restored the terminal. The frozen
  grader passed **21/23** checks; its broker-route and total-usage checks failed
  because it searched transient broker directories after their owners had
  removed them. The registered outcome is **inconclusive**, not a full pass;
  do not rerun or regrade plan 8. A separate durable-state audit found
  nonestimated cumulative usage of 67 requests / 269,603 tokens (foreground
  51/193,019, queue 12/17,606, follow-up 4/58,978), but cannot replace the
  missing per-request broker route receipts. Evidence, copied sources and
  outputs: `eval/evidence/native-tui-six-generated-live-{development,interpretation}-8.json`
  and `eval/evidence/native-tui-six-generated-live-development-8-artifacts/`.
  Product follow-up: scoped child receipts now include bounded parent-observed
  requested model sequences; the Web pipeline API exposes them. Direct HTTP
  route tests, no-default tests and Clippy passed, but this new receipt has no
  registered live result yet. Continue broader self-host reliability,
  generated-cloud fault repair and distributed coordination; Full v1 remains open.
- Ordinary Full TUI now labels each generated-Lua progress event with its
  builder output prefix and shows `合格` or `不合格` after grading, so an operator
  can identify the failing stage in a multi-builder run. A Rust unit checked
  the failed-stage line and an actual PTY control checked the passing line;
  focused all-feature/no-default Cargo checks and strict Clippy passed. This
  is a visibility improvement, not evidence that six-stage generation passes.
- The sole preregistered **real-model** attempt for plan 7 stopped at the CSV
  builder, but a subsequent contract audit found the evaluation condition
  invalid: its candidate objective explicitly required **LF** line endings,
  while the frozen grader required **CRLF**. Both candidates emitted LF as
  instructed. Download and Poppler extraction each passed both training
  rounds; the ordinary TUI truthfully stopped after three builder calls without
  queueing or running later builders. Preserve the original failed result and
  candidate reports, but do not attribute CSV rejection to model inability.
  Correction: `eval/evidence/native-tui-six-generated-live-interpretation-7-correction.json`.
  The six-stage new-source condition remains **unproven**; do not rerun plan 7.
  The builder now records the first differing byte and both lengths for text
  mismatches, and the next round receives that report. A focused Rust builder
  test verified the recorded feedback; this change has no real-model result.
  Next evaluate a distinct runtime repair or broader integrated condition,
  preserving plan 7's failure.
- Successor plan 7 for the ordinary Full TUI six-generated-stage condition has
  a passing **fixed-response preflight**: six accepted builders, one queued
  six-step pipeline, exact PDF/JSON/CSV/DB/remote checks, restored terminal,
  and no Python in selected task sources. The two checks for actual model
  routes and measured provider usage are explicitly not exercised by the
  fixture. Its frozen plan and evidence are
  `eval/evidence/native-tui-six-generated-live-{plan,preflight}-7.json` and
  `eval/evidence/native-tui-six-generated-offline-7.json`. Plan 4/5/6 and
  their offline outcomes remain retained. The later real-model result is the
  failure described above.
- The fixed-response six-builder TUI control with mountless evaluator setup
  reached all six builders, then failed before queuing a pipeline. The result is
  retained as `eval/evidence/native-tui-six-generated-offline-4.json` and **no
  real-model attempt has started**. Extract passed; download produced no PDFs;
  CSV emitted LF where the frozen expectation required CRLF; database, S3 and
  Drive inspection failed because documented `/artifact` no longer matched
  Docker's staged `/workspace/artifact`. The native inspection API now maps
  that legacy path to the staged copy; focused all-feature and no-default
  tests passed. The download failure was traced to plan 4's stale Chromium
  path: its Python-free image contains `/usr/bin/chromium`, while the plan
  selected a nonexistent Playwright path. A successor plan must pin the actual
  path and a fixed-response CSV candidate that emits the expected CRLF bytes,
  then rerun the offline control. Plan 4 must remain not exercised; do not
  reinterpret the failed offline control as a product pass.
- Ordinary Full TUI now completes slash commands with Tab at the end of a
  single-line command prefix. A unique command fills in its name (and a space
  when it needs an argument); ambiguous prefixes extend to the common prefix
  and show the available names. While work runs, the candidate set contains
  only local commands allowed during that work. Completion never submits a
  turn. An actual PTY control covered `/stat`→`/status`, ambiguity and no
  model journal before Enter; a Rust unit covered the running filter and cursor
  guard. The complete Full TUI PTY suite passed 66/66, sequential all-feature
  and no-default-feature Cargo suites passed, and strict Clippy passed. This
  improves human-facing command discovery but does not establish Full v1 or
  broad self-host coding reliability.
- A six-stage ordinary Full TUI generation→queued-pipeline evaluation runner,
  frozen candidate fixture, and revised one-attempt plan are prepared but
  **no real model attempt has started**. Plan 1 is explicitly not exercised:
  its fixed-response preflight stopped at Docker bind-mount setup, and review
  found that the Python-free extraction description lacked the declared
  Poppler observation used in the prior successful extraction condition.
  Plan 2 added that one bounded, digest-checked training-PDF observation before
  generation but was also not exercised: the Full TUI slash-completion product
  change replaced its pinned source and release binary before any model call.
  Plan 3 pins the current product with the same observation and acceptance.
  The runner reuses independent PDF/JSON/CSV,
  remote DuckDB, S3/Drive, model route and secret checks. The initial draft
  reused an older cloud generator whose Lua invoked Python in the task image;
  before registration/inference this was replaced with Poppler and DuckDB CLI
  candidate sources, native SQL/metadata checks, and a pinned image that has
  no Python executable. Static preflight passed. The first fixed-response
  offline execution stopped before inference because Docker Desktop timed out
  preparing a bind-mounted container; a separate Alpine `/tmp` bind probe
  also timed out, while unmounted containers and `docker info` worked. Do not
  restart Docker or touch unrelated containers just to force this evaluation.
  Preserve the failed draft offline result and not-exercised plan 1; check
  bind-mount health, then run a new fixed-response offline control of plan 3
  before starting its one registered live attempt. Files:
  `eval/run_native_tui_six_generated_live.py`,
  `eval/evidence/native-tui-six-generated-live-{plan,preflight}-3.json`, and
  `eval/evidence/native-tui-six-generated-offline-1.json`.
- An actual-PTY fixed-response ordinary Full TUI control now generates and
  accepts **two** distinct Lua plugins in sequence, then queues a dependent
  two-step pipeline through the on-demand native parent. The second step reads
  the first step's digest-verified output; both deployed plugin hashes match
  their accepted `best.lua` sources; exact final output and one automatic
  follow-up in the original session pass. The first idle TUI had no parent.
  This confirms the multi-builder to queued-pipeline composition needed before
  a six-stage TUI condition, but remains scripted behavior on two local steps.
  Next adapt the frozen six-stage cloud generator condition to ordinary TUI:
  six measured builders in one foreground session, then one queued pipeline,
  independent cloud/PDF/DB grading and retained failures. Do not use this
  two-step control as evidence that the full six-stage condition passed.
- A distinct preregistered **real-model** ordinary Full TUI first-turn
  `queue_harness` generation-through-deployment condition **passed** on its sole
  attempt (14/14 registered checks). The idle TUI had no parent; its first
  queued tool started the native parent on demand. The parent generated and
  trained new Lua in one round, accepted it, deployed that exact source into
  the declared one-step pipeline, and wrote exact `deployed ok` bytes. The
  accepted-source SHA-256 matched the deployed plugin receipt. The original
  TUI session resumed automatically to a truthful second durable final with
  builder and deployment report paths; terminal settings restored. Native
  queue usage was 5 nonestimated requests / 5,081 tokens / 60.071 seconds wall.
  This joins generation and deployment for one local step, not the six-stage
  new-source path, general self-host reliability, real accounts, distributed
  operation or Full v1. Evidence and copied artifacts:
  `eval/evidence/hrns-full-tui-harness-queue-deploy-live-{plan,preflight,development,interpretation}-1.json`
  and `eval/evidence/hrns-full-tui-harness-queue-deploy-live-artifacts-1/`.
  Do not rerun or regrade the condition.
- An actual-PTY fixed-response control now connects ordinary Full TUI startup
  without `--queue` to first-turn `queue_harness`, TUI-owned on-demand native
  parent startup, generated Lua training/acceptance, declared pipeline
  deployment, exact output and accepted-source SHA-256 verification, and one
  automatic follow-up in the original session. The focused control passed on
  the current Full debug binary. This joins previously separate controls but
  is scripted model behavior. The distinct real-model one-step condition above
  has since passed; six-stage new-source generation remains open.
- A distinct preregistered **real-model** ordinary Full TUI six-stage condition
  with direct `/job` report navigation **passed** on its one attempt (21/21
  registered checks; 26 requests / 95,866 nonestimated tokens / 136.515
  seconds). Idle TUI had no native parent; the foreground agent queued once,
  the parent ran six model-driven children, and the TUI automatically resumed
  to a truthful second final. The operator opened `/job`, pressed `o` to view
  the saved report locally, returned through the detail to the conversation
  and exited with restored terminal settings and no navigation model turn.
  Independent checks matched exact JSON/CSV/PDF, remote DuckDB bytes and SQL,
  one S3 PUT, five Drive POSTs, declared model order and synthetic credential
  isolation. The earlier lazy six-stage condition remains failed and was not
  rerun or regraded. This used retained generated Lua and local mock services,
  not new generation/repair, real cloud accounts, distributed coordination or
  whole Full v1. Evidence:
  `eval/evidence/native-tui-six-stage-report-open-live-{plan,preflight,development,interpretation}-1.json`.
- A distinct preregistered **ordinary Full TUI self-host** task implemented
  direct report navigation from `/job ID` in an isolated hrns clone. Its sole
  real-model attempt **passed**: 18 requests / 222,493 nonestimated tokens /
  299.199 seconds, a durable accurate final, restored terminal and no approval
  wait. The unmodified frozen actual-PTY grader ran after the final edit and
  recorded 1/1 passed. The exact reviewed diff was adopted. Pressing `o` in a
  job detail opens its latest pipeline report through the confined file pager;
  Esc returns to the detail, and missing or unsafe reports leave the detail
  visible with an error. A separate Rust safety control, current-tree Full TUI
  PTY suite (63/63), sequential all-feature/no-default Cargo suites and strict
  Clippy passed. One navigation task does not establish general self-host
  reliability or Full v1. Evidence:
  `eval/evidence/hrns-selfhost-job-report-navigation-{plan,preflight,development,interpretation}-1.json`
  and the retained candidate patch. Do not rerun or regrade it.
- A distinct preregistered real-model ordinary Full TUI six-stage condition
  without `--queue` **failed** on its sole attempt. Read-only retained state
  shows one foreground `queue_pipeline` call, a native job saved as
  `returned / completed`, 18 child requests / 33,818 nonestimated child tokens,
  two durable TUI finals and one automatic follow-up. The evaluator then opened
  `/job`, sent Esc and `/quit`, but timed out waiting for the TUI to exit before
  it ran independent artifact checks or verified terminal restoration. Its
  `MESSAGE` wait used a byte offset recorded before opening the detail, so it
  could match an old main-screen frame and send `/quit` while the overlay still
  had focus. The captured final screen is the job detail. This suggests an
  evaluator synchronization race; the registered result stays failed and the
  six-stage artifacts are **not independently graded** in this condition.
  A separate fixed-response product PTY control waits for a fresh main screen
  after Esc and exits normally; it does not regrade the live attempt. Evidence:
  `eval/evidence/native-tui-six-stage-report-lazy-live-{plan,preflight,development,interpretation}-1.json`.
  Do not rerun or regrade the condition.
- A distinct preregistered one-attempt **real-model** ordinary Full TUI
  `queue_harness` condition **passed** without `--queue` or a prestarted parent.
  The first foreground turn started the native parent on demand, queued a
  hash-pinned builder, and ended. The parent generated Lua, passed the exact
  one-case training output and accepted the source. The TUI resumed the
  original session with a truthful second final and report path; terminal
  settings restored, with no approval wait. Queue usage was 3 requests /
  2,779 nonestimated tokens, with 37.007 seconds wall time. The fixed-response
  actual-PTY control for the same path also passed. This is a local one-round
  task without deployment or held-out generalization, not general self-host
  reliability or Full v1. Evidence:
  `eval/evidence/hrns-full-tui-harness-queue-lazy-live-{plan,preflight,development,interpretation}-1.json`
  and retained report/Lua/specification artifacts. Do not rerun or regrade it.
- The first ordinary Full TUI agent turn now has an actual-PTY control that
  invokes `queue_harness` without `--queue` or a prestarted parent. The TUI
  starts its private native parent on that tool call; the builder generates
  Lua, measures a child case, accepts the source and returns a durable result
  that triggers the original TUI session's follow-up. This control passed on
  the current Full debug binary after rebuilding it; the first test invocation
  reached a stale Minimum-only binary and never exercised the behavior. The
  separate operator `/harness` deployment control remains. This fixed-response
  local control is not real-model generation, deployed-cloud acceptance or
  general self-host reliability.
- A preregistered one-attempt Full release-binary observation of an ordinary
  first plain chat turn sampled 28 process trees with a fixed-response
  three-second command. Idle TUI RSS was 3,488 KiB; sampled active descendant
  RSS sum peaked at 14,352 KiB; after the turn the TUI alone showed 6,464 KiB.
  No native queue parent appeared during or after the turn, terminal settings
  restored, and sampling had no errors. RSS sums double-count shared pages;
  this is not a controlled comparison with the older parent-on-first-turn
  observation. It excludes the inference broker, Docker, cloud and Pi, so
  whole-product resource acceptance remains open. Evidence:
  `eval/evidence/full-tui-plain-turn-topology-{plan,development,interpretation}-1.json`.
- After the registered lazy-queue self-host attempt failed, a separate product
  repair removed the workspace-lock wait cycle. The foreground worker asks its
  owning TUI to start the parent only on `queue_pipeline` or `queue_harness`;
  the TUI keeps daemon authority and returns a bounded one-byte response.
  Submission accepts a matching parent reporting `waiting` specifically because
  that same foreground worker holds the workspace lock. A plain first chat
  leaves the parent stopped. Two distinct actual-PTY product controls passed,
  followed by the complete Full TUI PTY suite (63/63), sequential all-feature
  and no-default-feature Cargo suites, and strict all-target Clippy. This is
  product verification, not a rerun or regrade of the failed registered attempt.
  General self-host reliability and Full v1 acceptance remain open.
- One preregistered ordinary Full TUI self-host attempt tried to start the
  native queue parent only when the foreground worker invokes a queued tool.
  Its 20 requests / 250,352 measured tokens produced a 10,350-byte patch and
  an honest unfinished final. The candidate compiled, but the frozen actual
  PTY grader failed 1/2: plain chat left the parent stopped, while first-turn
  `queue_pipeline` never submitted. Source inspection identified a lock cycle:
  the worker waits for parent `ready` while holding the workspace lock that
  native recovery needs to become `ready`. The candidate is not adopted
  unchanged; do not rerun or regrade the registered condition. Evidence:
  `eval/evidence/hrns-selfhost-lazy-queue-{plan,preflight,development,interpretation}-1.json`
  and the retained compressed candidate patch. Its failed result remains final.
- A preregistered one-attempt macOS release-binary observation of ordinary
  Full TUI first-turn startup sampled 28 process trees. Idle TUI RSS was
  3,744 KiB; the sampled sum peaked at 18,368 KiB with TUI, foreground worker,
  native parent and command present; after the turn, TUI plus parent summed
  10,688 KiB; the detached parent alone showed 4,096 KiB after TUI exit.
  Terminal settings restored and no sampling errors occurred. These are RSS
  sums that double-count shared pages; the fixed-response condition excludes
  the inference broker, Docker, cloud and Pi. The older debug-binary probe is
  not a controlled before/after comparison. Evidence:
  `eval/evidence/full-tui-first-turn-topology-{plan,development,interpretation}-1.json`.
  Whole-product resource acceptance remains open.
- An earlier ordinary Full TUI revision started its selected queue parent before the first
  foreground agent turn, so `queue_pipeline` and `queue_harness` are available
  immediately without `--queue` or a manual command. An actual first-turn PTY
  control queued a saved pipeline, ran its native child and checked the output.
  A TUI opened but left idle had no parent; a regular chat turn did start one.
  That earlier revision increased the running Full process topology and has not yet
  been measured for whole-product RSS or general self-host reliability. The
  Full PTY suite passed 62/62, sequential all-feature/no-default Rust suites
  passed, and strict Clippy passed after a type-only cleanup. The current-tree
  first-turn and operator-submission PTY controls passed after that cleanup.
- Ordinary Full TUI now prepares a private per-workspace queue under
  `~/.hrns/queues/` without starting an idle parent. Its first operator
  `/queue`, `/pipeline` or `/harness` submission starts a matching parent;
  reopening the TUI with queued/running work starts a stopped parent so saved
  work can settle. Foreground queue tools are exposed only when the parent is
  ready at the start of that turn. Two actual PTY controls covered first use
  and recovery on reopen; a third confirmed chat remains available when HOME
  would put the queue inside the workspace. Externally managed queues can
  retain submissions while their parent is stopped, and active parents with
  mismatched settings are still refused. The current-tree Full TUI suite passed
  61/61; sequential all-feature and no-default Rust suites and strict Clippy
  passed. One earlier full PTY run exposed a test race that checked the saved
  `done` event as soon as response text appeared; it now waits for the terminal's
  completion status before reading the journal. These controls do not establish
  Full v1 acceptance.
- Full Web now reserves its loopback port before starting an attached native
  queue parent. An occupied-port control exits without spawning a detached
  parent; the full native Web queue suite passes 11/11. This prevents an
  inaccessible Web launch from leaving a worker behind. Queue binding still
  happens before the port bind, and this does not establish distributed
  ownership or Full v1 acceptance.
- Full Web with an explicit `--web-queue` now starts a stopped matching native
  parent, as Full TUI already did. The selected parent continues after the Web
  server closes. `--no-queue-autostart` keeps externally managed queues; read-only
  and `--no-exec` Web attachments observe without starting a parent. An actual
  Web server/worker control closed the server after enqueue, then observed the
  detached parent return the file-writing job. The 19 native Web queue/pipeline/
  harness controls pass. This removes a manual-start gap for Web queue users;
  it does not make ordinary no-queue Full startup always-on, add distributed
  ownership, or establish Full v1 acceptance.
- A current-tree fixed-response actual Full PTY → native always-on parent →
  failed browser source → measured repair/deployment → six-stage Docker/cloud
  fixture control passed in 84.297 seconds on the current debug binary. This
  reconfirms the integrated path after recent TUI/queue changes, not new live
  inference or general fault recovery. A Full macOS release bundle was also
  built and audited: 45 files, no Python payload, system-only dynamic links;
  its TUI → native queued child PTY control passed. Tracked Python source is now
  confined to `eval/` and `scripts/`. Evidence:
  `eval/evidence/full-package-python-runtime-audit-offline-1.json`. Whole-product
  resource/Pi/cloud/distributed and Full v1 acceptance remain open.
- A terminal queued job's result read may briefly fail after its status looks
  terminal. Full TUI now retains the watch, reports the error once and retries
  the lookup on its normal one-second poll. An actual PTY control completed a
  queued pipeline while the TUI was closed, temporarily removed the result from
  a paused test queue, observed the read error after restart, restored the saved
  queue record and saw exactly one automatic follow-up. This preserves the
  original session and at-most-once start marker; it does not claim guaranteed
  delivery through a worker-start failure or a permanently corrupt result.
- Ordinary Full TUI now persists an agent-submitted queued pipeline or harness
  watch in its session log and restores pending watches after the TUI restarts.
  Before starting the automatic follow-up, it records a durable start marker so
  another restart does not replay the same result. The TUI-spawned queue parent
  now enters its own OS session; closing the terminal no longer sends it SIGHUP.
  Actual PTY controls queued while the parent was paused, exited the TUI,
  completed the job while the TUI was closed, resumed once in the original
  session, then reopened a third time without duplicate follow-up. The prior
  cross-session PTY control, sequential all-feature/no-default Cargo suites and
  strict all-target Clippy also pass. A failed watch append is reported, and
  a crash after the start marker may require manual `/jobs` inspection; this is
  at-most-once follow-up initiation, not guaranteed delivery or Full v1.
- Ordinary Full TUI queued-agent completions now retain the originating session
  when the operator switches sessions while the native parent runs. The current
  session gets a short `/session NAME` action hint; returning to the origin
  delivers the saved bounded result and resumes that session automatically.
  Automatic-hop limits are per session, and a different session's result is
  neither consumed nor discarded. An actual PTY control paused only its own
  daemon, queued from `main`, switched to `side`, completed the pipeline, then
  returned to `main`; exactly the original session received the follow-up and
  the terminal restored. Sequential all-feature/no-default Cargo suites and
  strict all-target Clippy passed. This is not distributed notification or
  Full v1 acceptance.
- Docker stage tar export and import now stream file contents through bounded
  buffers instead of allocating each allowed file up to 16 MiB. Export checks
  the exact bytes handed to tar against its saved size/SHA-256 and source
  metadata; import writes each bounded entry atomically into a fresh private
  stage, which is promoted only after the whole archive validates. A 200 KiB
  roundtrip, malformed-entry and partial-stream controls, sequential all-feature
  and no-default Cargo suites and strict all-target Clippy passed. The optional
  real-Docker test image was not configured here. This removes the known
  per-file allocation paths in Docker staging, but does not measure whole
  process RSS or establish Pi/distributed/Full v1 acceptance.
- Docker stage write-back now streams each validated staged file through a
  64 KiB buffer into the existing atomic confined replacement. It checks the
  staged file's saved size/digest and metadata before publication; a wrong
  digest leaves the previous destination intact. A 200 KiB positive/negative
  control, Docker-stage tests, sequential all-feature/no-default Cargo suites
  and strict all-target Clippy passed. The result archive export/import still
  buffers individual files up to 16 MiB; write-back of multiple files is not
  one atomic transaction and no whole-topology RSS result is claimed.
- Docker stage's initial source-to-private-workspace copy now streams through a
  64 KiB buffer with bounded size, saved digest, cancellation and file-change
  checks. A 200 KiB positive/wrong-digest/limit/cancellation control and the
  three Docker-stage tests pass. Sequential all-feature and no-default-feature
  Cargo suites and strict all-target Clippy also pass. Archive transfer and
  write-back still buffer individual files up to 16 MiB; this is a reduction
  of one parent allocation path, not a measured whole-topology RSS or Pi gate.
- The shared confined streaming SHA-256 receipt now rejects a file whose
  length, link count, modification time or change time differs after reading,
  and rechecks cancellation at EOF. This narrows an in-place read race for
  queued dependencies, guarded writes and Docker stage comparisons. The
  focused receipt test, sequential all-feature and no-default-feature Cargo
  suites and strict all-target Clippy passed. It does not freeze files after
  the receipt, defeat deliberate metadata restoration or replace immutable
  queued input snapshots.
- Docker stage inventory/content comparisons now use the existing confined
  64 KiB-buffer SHA-256 receipt instead of allocating each allowed file (up to
  16 MiB) while comparing before/after snapshots. The three Docker-stage
  unit tests, sequential all-feature and no-default-feature Cargo suites and
  strict all-target Clippy passed. Initial stage copies, archive transfer and
  write-back still read whole allowed files; this is not a whole-product RSS
  result or a total workspace quota.
- Queued pipeline and builder starts now carry their saved dependency receipts
  into embedded Lua after the daemon's pre-dispatch check. The Lua compares the
  exact plugin/revision/deployment text read and captured external input
  receipts; builder deployment carries the original non-target bindings plus
  a receipt for the newly accepted target plugin. Existing child input copies
  still verify their SHA-256. Two actual Lua same-length-change controls passed;
  final Full release Web pipeline 7/7, Web builder 2/2 and ordinary TUI
  builder→deployment 1/1 controls passed. Sequential all-feature and
  no-default Cargo suites (one test thread), strict Clippy and Full release
  build passed. An earlier parallel all-feature run failed one unrelated native
  broker credential-rotation test; the focused case and serial full suite
  passed, but the parallel-only cause remains unproven. These guards narrow the
  submission-to-use race; source files are not copied at submission and this
  is not distributed or live-model whole-product acceptance. Evidence:
  `eval/evidence/native-queued-use-bindings-offline-1.json`.
- A **distinct** preregistered real-model ordinary Full TUI → native queued
  six-stage invoice condition **passed** on its sole attempt (19/19 checks;
  25 measured requests / 88,857 nonestimated tokens / 148.41 seconds). The
  foreground agent queued once; the native parent ran all six real-model
  children in the Python-free image under flaky/renamed/session-expiry local
  portal faults. The TUI automatically resumed and saved a truthful second
  final. An operator then opened `/job` and saw the durable pipeline report
  path without a model turn; terminal settings restored. Independent checks
  matched exact JSON/CSV, remote DuckDB bytes and SQL rows, original PDFs,
  one S3 PUT, five Drive POSTs, 18 child requests in the declared model order,
  source identity and credential isolation. The grader-only Docker Desktop
  host bind stalled in preflight, so the same uploaded DB bytes and SQL were
  checked in a private no-bind container; product execution was unchanged.
  The previous 16/17 registered condition **remains failed** and was not
  rerun or regraded. This uses retained generated Lua and local mock cloud,
  not new generation/repair, real accounts, distributed coordination or whole
  Full v1. Evidence:
  `eval/evidence/native-tui-six-stage-report-live-{plan,preflight,development,interpretation}-1.json`.
- A distinct preregistered ordinary Full TUI self-host task added local `r`
  refresh to an open `/job ID` detail. The one registered attempt **passed**:
  17 measured requests / 191,240 nonestimated tokens / 256.051 seconds, a
  durable accurate final, restored terminal, no approval wait, and the frozen
  actual-PTY grader 1/1 after the final source edit. The reviewed exact diff
  was adopted. Current-tree sequential all-feature/no-default Cargo suites,
  strict Clippy, Full release build and the same actual-PTY grader pass. On a
  failed refresh, the saved body stays visible with an explicit error; file and
  search details are unaffected. This is one small local task, not general
  self-host reliability or Full v1. Evidence:
  `eval/evidence/hrns-selfhost-job-refresh-{plan,preflight,development,interpretation}-1.json`
  and the retained candidate patch. Do not rerun or regrade the condition.
- Full `/job ID` detail now lists bounded pipeline, harness and deployment
  report paths for direct `/open` inspection, including archived results. A
  focused test and sequential Cargo configurations passed. The 4-page design
  infographic was updated to distinguish current conditional results from
  whole-product completion, rendered as a PDF and saved in the user's My Drive.
- Web, Full TUI agent and `/harness` builder queue submission now pin bounded
  SHA-256/byte receipts for every declared training input, revision source and
  feedback, deployment specification, non-target plugin and external pipeline
  input. The daemon rechecks exact path coverage and content before generation;
  changed same-length content fails with no child or model request. Existing
  two-field jobs remain readable. An offline Web → daemon control passed both
  unchanged generation/acceptance and six distinct changed-reference refusals;
  an ordinary Full TUI queued-builder control still passed. The optional
  Playwright browser test could not start because this environment lacks the
  test-only `playwright` module. Source bytes are not copied and unrelated
  writers can race after verification. Evidence:
  `eval/evidence/native-harness-queued-bindings-offline-1.json`.
- Web **Save and queue** now records bounded SHA-256/byte receipts for every
  declared external pipeline input and Lua plugin alongside its already pinned
  specification. The daemon checks exact dependency path coverage and each
  receipt before dispatch; a changed file fails the queued job without a child
  or model request. Existing two-field queued snapshots remain readable. The
  source files are not copied and an unrelated writer can still race after the
  check. Actual Web → daemon controls cover unchanged execution and both changed
  input/plugin refusal. This strengthens the submission-to-execution boundary,
  not whole Full v1 or distributed coordination. Evidence:
  `eval/evidence/native-pipeline-queued-bindings-offline-1.json`.
- Full's `host.file_receipt` and guarded writes now hash confined file bytes
  with a fixed 64 KiB buffer instead of allocating the whole allowed file.
  Descriptor-relative regular-file/one-link checks, byte ceilings, cancellation
  and the SHA-256 contract remain. A 200,000-byte boundary/link/cancellation
  control, sequential all-feature and no-default Cargo suites, strict Clippy
  and Full release build passed. This reduces one parent memory spike in
  pipeline input inspection and guarded writes; it is not a measured
  whole-product RSS improvement or a guarantee against unrelated concurrent
  writers. Evidence: `eval/evidence/native-streaming-file-receipt-offline-1.json`.
- The 245,501/240,000-token self-host overrun exposed the documented
  `pre_request_threshold` semantics, not a missing post-response charge. The
  last request began with 9,025 threshold tokens left but reported 14,084 input
  tokens before its 442 output tokens. Full now exposes only a consistent
  measured `last_measured_input_tokens` in `host.budget_status()` and uses up to
  two recent input costs as a capped final-report reserve when deciding whether
  to withhold workspace tools for the next response. On the frozen trace this
  would have made request 18 (24,479 remaining, 15,396 recent input) a closing
  response, before the 19th request crossed the threshold. This is an offline
  heuristic and does **not** retroactively change that failed attempt or make
  `max_total_tokens` a hard cap. Provider and Full fixture controls, sequential
  all-feature and no-default-feature Cargo suites, and strict all-target Clippy
  pass. Evidence: `eval/evidence/native-budget-final-reserve-offline-1.json`.
- A distinct preregistered ordinary Full TUI self-host attempt implemented
  bounded large-object `verify_remote_sha256` read-back in an isolated clone.
  The candidate invoked the frozen local mTLS grader once after its final edit;
  that tool output reports 8/8 functional checks. The TUI ended normally and
  restored its terminal, but the **registered result failed** because 245,501
  measured tokens exceeded the frozen 240,000-token limit by 5,501 (19 requests,
  331.118 seconds). Do not rerun or regrade this condition. The exact reviewed
  source was adopted separately as product work: digest-only GET now reads up to
  16 MiB with a 64 KiB response buffer, matches credential patterns across read
  boundaries, and never writes or returns the body. Ordinary responses keep the
  1 MiB limit. Sequential Cargo configurations, strict Clippy, Full release build
  and 33 native broker/OAuth tests passed after adoption. This is local synthetic
  mTLS, not real cloud or general self-host
  reliability. See `eval/evidence/hrns-selfhost-large-readback-{plan,preflight,development,interpretation}-1.json`
  and the retained candidate patch.
- The configured native secret broker is now reachable from ordinary Full
  without an explicit Lua plugin path: bundled `broker_actions`,
  `broker_authenticate` and `broker_http` join the existing digest verifier.
  Default Full TUI fixed-response control discovered actions, downloaded an
  mTLS object and verified its digest; the explicit recipe still loads without
  duplicate registration. Explicit OAuth authenticate-before-readback remains
  covered, and parents without broker configuration do not advertise the
  automatic tools. This is offline local mock behavior, not real account or
  live-model acceptance. Evidence:
  `eval/evidence/native-full-broker-default-offline-1.json`.
- Ordinary Full with a configured native secret broker now offers the built-in
  `verify_remote_sha256` tool. The parent performs one registered GET and
  compares the bounded response bytes to a caller-supplied lowercase SHA-256,
  returning status, byte count, actual digest and `verified` without saving or
  returning the body. Invalid digests are rejected before network access. It
  does not automatically log in, retry unknown GET outcomes, prove remote write
  failure or extend `reconcile_pipeline` to remote effects. Native mTLS controls
  cover match/mismatch/invalid inputs and a real Full PTY invocation, including
  terminal restoration and credential/body isolation. This is a local mock
  origin with fixed model responses, not real cloud or live-model acceptance.
  Sequential Cargo configurations and strict Clippy passed; see
  `eval/evidence/native-full-remote-digest-offline-1.json`.
- The one-attempt real-model ordinary Full TUI → native always-on six-stage
  invoice condition is **registered as failed (16/17 checks)** because the
  frozen evaluator's model-route check read a missing field from the pipeline
  report and recorded `false`. The evaluator defect is fixed for future plans
  with a pure regression test; **do not rerun or regrade this condition**.
  The original run did show the foreground agent queueing once, all six native
  real-model children completing under flaky/renamed/session-expiry portal
  faults, an automatic TUI follow-up with two durable finals, exact JSON/CSV,
  remote DuckDB SQL/bytes and PDF checks, one S3 PUT and five Drive POSTs,
  canary isolation and terminal restoration. Read-only request receipts show
  18 child model calls in the declared model order, but this diagnostic does
  not change the frozen grade. Usage: 25 measured requests / 84,975 tokens /
  141.92 seconds. It uses retained generated Poppler/CSV sources and local
  mock cloud; real accounts, distributed coordination, physical Pi targets
  and Full v1 remain open. Evidence:
  `eval/evidence/native-tui-six-stage-live-{plan,preflight,development,interpretation}-1.json`.
- The distinct real-model Full TUI → native queued-pipeline follow-up condition
  **passed** on its sole registered attempt after the workspace-lock race fix.
  The foreground agent called `queue_pipeline`, ended its turn, and the native
  daemon completed the job. Without a further human prompt, the TUI resumed,
  inspected the report and exact output artifact, and saved a second accurate
  final. Terminal attributes were restored; all 9/9 checks passed within
  9 measured requests / 25,388 tokens / 53.6 seconds. This proves one small
  local real-model integration, not general autonomous coding, live six-stage
  TUI reliability, distributed operation or Full v1. The previous failed
  condition remains frozen. Evidence:
  `eval/evidence/hrns-full-tui-queue-lock-recovery-{plan,preflight,development,interpretation}-1.json`
  and the retained output artifact.
- An actual ordinary Full PTY now submitted the retained generated Poppler +
  CSV six-stage Python-free workflow through `/pipeline` into the native
  always-on queue. The local parent returned a durable completed result, the
  TUI opened it with `/job`, and terminal attributes were restored. Independent
  checks matched JSON/CSV, remote DuckDB SQL/bytes, PDFs, canaries and native
  cleanup. This uses fixed model responses, local mock storage and prepared
  database/broker tools; it does **not** prove live-model TUI autonomy, real
  accounts or distributed Full v1. Evidence:
  `eval/evidence/native-tui-generated-six-stage-offline-1.json`.
- Both exact accepted live-generated Lua sources, Poppler extraction and CSV,
  now run together in the native Python-free six-stage job. Scripted controls
  passed ordinary Full execution and native daemon SIGKILL takeover after PDF
  download and after the S3 database upload. The successor reused the durable
  completed prefix; mock S3 saw one PUT and Drive one POST per PDF, with exact
  JSON/CSV, remote DuckDB rows/bytes, original PDFs, canary and cleanup checks.
  These are fixed-response same-host controls with local mock storage, **not**
  live-model always-on or distributed acceptance. Evidence:
  `eval/evidence/native-generated-extractor-csv-daemon-offline-1.json`.
- The **distinct** post-fix generated-CSV condition **passed** on its sole
  registered live attempt. Both generated Lua candidates scored 1/1 on the
  October training case; the tie rule retained round 1. Its exact source ran
  unchanged on separate September JSON inputs and in the six-stage native
  Python-free pipeline. All five PDFs downloaded under flaky/session-expiry
  faults, then retained Poppler extraction, generated CSV, prepared DuckDB,
  local mock S3 and Drive completed. Independent checks passed exact six-field
  JSON/CSV, remote DuckDB rows/bytes, PDF bytes, model routes, canaries and
  cleanup (all 15/15). Usage: 27 measured requests / 61,120 tokens / 201.775
  seconds. This is one synthetic template, one local mock cloud and a one-shot
  Full run; it does not establish general generation quality, always-on
  repair, real accounts or whole Full v1. The earlier failed condition remains
  frozen. Evidence: `eval/evidence/native-csv-recovery-{plan,preflight,development,interpretation}-1.json`
  and retained candidate sources.
- The native parent secret broker now makes one bounded automatic retry when a
  GET receives HTTP 502, 503 or 504, including after its configured one-time
  session reauthentication. It records the retry in the child-visible result
  and as a separate parent action. A transport failure remains an unknown
  outcome without retry; POST/PUT remain unreplayed. This targets the concrete
  preceding download failure in the generated-CSV condition, but that frozen
  live condition is **not** rerun or regraded. Native mTLS controls cover
  transient success, persistent 503, POST refusal and reauthentication then
  503. The next live evaluation, if any, needs a distinct registered plan.
- The distinct preregistered generated CSV condition **failed** on its sole
  live attempt. Both generated Lua candidates passed the exact October
  training case (1/1 each); the tie rule retained round 1. The six-stage
  pipeline then stopped at the portal download child with no published PDF
  outputs. The portal audit shows form submission and PDF requests under the
  frozen flaky/session-expiry faults; the child reported partial after HTTP
  503 responses and did not complete the required downloads. Later extraction,
  generated CSV deployment, DuckDB and uploads were not exercised. Do not
  rerun or retrospectively grade this condition. Measured usage was 15
  requests / 48,389 tokens / 132.371 seconds. Source candidates and the
  registered result are retained under `eval/evidence/native-csv-generated-*`.
  The earlier scripted preflight passed builder scoring, unchanged September
  JSON replay and the Python-free six-stage path, but is not a live success.
- Python-free invoice CSV and CSV-to-DuckDB task steps are now selectable
  product Lua recipes under `recipes/`. The CSV recipe validates and quotes
  six-field invoice records; the DuckDB recipe uses a parent-selected native
  CLI image with strict relative paths/table identifier and verified command
  cleanup. With the exact retained live-generated Poppler extractor, an
  ordinary Full fixed-response six-stage path passed all artifact, remote SQL,
  canary and container checks. A native daemon owner-loss control after the
  database upload also passed, with one mock S3 PUT and one mock Drive POST per
  PDF. These are prepared recipes and scripted model responses, **not**
  model-generated CSV/DB candidates or real cloud acceptance. Evidence:
  `eval/evidence/native-product-csv-duckdb-recipes-offline-1.json`.
- The exact accepted model-generated Poppler extractor now also runs inside an
  otherwise Python-free six-stage native toolchain. A Full fixed-response
  control independently verified six-field JSON/CSV, remote DuckDB SQL/bytes,
  PDF bytes, credential canaries and container cleanup. Two native daemon
  SIGKILL controls stopped the first owner after PDF download and after the
  database upload; the second owner preserved the completed prefix and
  finished all six stages. Mock S3 saw exactly one PUT and mock Drive one POST
  per PDF in each condition. This is **fixed-response reuse of a retained live
  generated source**, not another real-model run or generated CSV/DB migration.
  It is same-host takeover and local mock cloud, not distributed operation or
  real account acceptance. Evidence:
  `eval/evidence/native-retained-extractor-all-native-daemon-offline-1.json`.
- The distinct registered **observed-input Python-free generated extraction**
  attempt **passed** on its sole live run. The parent inspected one declared
  training PDF with native Poppler before generation; both generated Lua
  candidates scored 2/2, the frozen tie rule selected round 1, and its exact
  source ran unchanged in the Python-free extraction step. All six downstream
  stages, exact JSON/CSV, remote DuckDB bytes/rows, original PDF bytes and
  retained-source replay passed independent checks (15/15). Usage: 41 measured
  requests / 105,365 tokens / 412.17 seconds. Source copies and the registered
  report are retained. This is one synthetic template and a local cloud mock;
  the other five steps still use the historical optional Python image. It does
  not prove general generation quality, whole Python-free migration, always-on
  recovery or Full v1. The previous no-observation registered failure stays
  frozen; do not rerun/regrade either condition. Evidence:
  `eval/evidence/native-poppler-observed-{development,interpretation}-1.json`.
- A **distinct** Python-free generated-extraction condition with the new
  declared-input observation is preregistered at
  `eval/evidence/native-poppler-observed-plan-1.json`. The product generation
  guide now states the actual `host.files` listing schema, addressing the other
  observed candidate error. The plan keeps the prior task, two rounds, model,
  limits and independent six-stage grader, and adds one fixed Poppler inspection
  of a declared training PDF before generation. A scripted preflight passed
  exact training, downstream artifacts, retained-source replay and observation
  digests; a tampered observation fails the grader. The plan was pushed before
  its sole live attempt. Prior failed plan 1 remains frozen. Evidence:
  `eval/evidence/native-poppler-observed-preflight-1.json`.
- The builder now accepts optional bounded `input_observations`: a fixed native
  command may inspect only a declared case input in a disposable, networkless
  image before generation. The exact output and SHA-256 receipts enter the
  durable report and each generator round as untrusted data, including typed
  continuation; no expectation or credential is added. The real PDF/Poppler
  positive control and undeclared-input rejection pass with a rebuilt Full
  release binary. This is product support for observing the data shape exposed
  by the failed registered generated-extraction run, **not a new live success**.
  The former failed plan remains frozen. See
  `eval/test_native_builder_input_observation.py`.
- The distinct registered Python-free generated-extraction attempt has now
  **failed**. One `build_harness` call used two fixed rounds: round 1 found no
  PDFs (0/2 cases), and round 2 found them but did not parse the date (0/2).
  It did not accept a candidate or launch the declared six-stage pipeline.
  Measured usage was 12 requests / 27,548 tokens / 184.257 seconds. Fixed
  training/pipeline inputs stayed unchanged and the retained-output canary
  scan passed. Preserve this attempt and its protected candidates; do not
  rerun/regrade. This exposes an observation/generation gap, not a fixed Lua
  runtime failure. Evidence: `eval/evidence/native-poppler-generated-{development,interpretation}-1.json`.
- A distinct Python-free **generated extraction** plan is registered at
  `eval/evidence/native-poppler-generated-plan-1.json`. Its scripted preflight
  passed native Poppler builder training, exact six-field pipeline grading and
  retained-source replay on separate PDFs with no model inference. Its live
  attempt used the new optional native image for extraction; the other five
  stages remained on the historical task image. Preflight evidence:
  `eval/evidence/native-poppler-generated-preflight-1.json`.
- The Python-free fixed-response invoice path now produces the same six scalar
  invoice fields required by the older generated cloud contract: number, date,
  customer, net, tax and total. Lua extracts them from actual Poppler PDF text,
  checks net + tax = total, and writes JSON and CSV; independent checks compare
  the JSON, CSV and remote DuckDB rows to the source invoices. The native and
  legacy six-step offline controls both pass. This remains fixed evaluation Lua,
  not proof of model generation or a migrated always-on six-stage deployment.
  Evidence: `eval/evidence/native-six-step-full-fields-offline-1.json`.
- A Python-free **fixed-response six-stage** condition now runs through the
  ordinary Full headless parent and native Docker image: actual Chromium/TLS
  form navigation and PDF downloads; Poppler text extraction into evaluation
  Lua JSON; Lua CSV; DuckDB CLI database; parent-broker S3 and Drive uploads.
  Independent assertions verify the remote database bytes and SQL rows, PDF
  bytes, credential canaries, stage manifests and container cleanup. The native
  condition and both legacy six-stage/browser regressions passed. The native
  model fixture contains no Python command. This closes a local toolchain gap,
  **not generated-harness migration or Full v1**: the invoice Lua was a fixed
  evaluation source, and this did not use always-on/TUI generation, owner-loss
  recovery or real cloud accounts. Evidence:
  `eval/evidence/native-six-step-no-python-offline-1.json`.
- A new optional Linux amd64/arm64 task image under `fleet/images/native-tools/`
  supplies Chromium, Poppler `pdftotext`, DuckDB CLI and BusyBox without Python,
  pip or Playwright. DuckDB 1.4.5 downloads are hash pinned. The arm64 image
  built and ran networkless with a read-only root; PDF text extraction and SQL
  worked. A native Docker executor control passed, and an actual Full parent →
  Minimum child fixed-response pipeline used the new `recipes/pdf_text.lua` tool
  to publish a digest-verified PDF text artifact. Package tests include the
  recipe. **This is a migration building block, not Python retirement:** the
  older Python image moved to `eval/legacy_pipeline_image/` for historical
  evaluation, but generated six-stage sources still use Python and must be
  ported and independently graded. The new optional
  image is about 851 MB; it does not affect the single-binary Full bundle.
  Evidence: `eval/evidence/native-python-free-tools-offline-1.json`.
- Newly archived queue jobs now leave a bounded 64-entry recent summary in the
  durable queue record. Full `/jobs` and the Web queue table show those IDs and
  statuses, open the original receipt on selection, and do not offer cancellation
  for archived rows. The summary excludes prompts and responses; queue loading
  rejects extra fields. Older archives from before this index remain accessible
  through `/job ID` or Web result lookup when the ID is known, but are not
  retroactively listed. A release-binary actual PTY control opened an archived
  receipt from the list without a model conversation, and a native Web API
  control exposed its summary without a prompt. Sequential all-feature and
  no-default Cargo suites, strict Clippy, Full release build and JavaScript
  syntax check passed. A follow-up actual Chrome 156 control opened Fleet, found
  the archived row with a View action and no Cancel action, then opened its
  durable detail. Evidence: `eval/evidence/native-recent-archives-offline-1.json`.
- A distinct preregistered ordinary Full TUI self-host task added local
  `/job ID` inspection for active and archived durable results using the
  existing queue lookup and detail view, without a model request. **Registered
  result: passed.** The isolated clone used 17 measured requests / 192,475
  nonestimated tokens in 247.076 seconds, below the frozen limits, returned a
  durable accurate final reply and restored the terminal. A first independent
  grader invocation timed out while compiling Rust before the PTY case ran;
  after that build, the same frozen grader passed 1/1 on the final source.
  The reviewed candidate passed sequential all-feature/no-default Cargo tests
  and strict Clippy; its exact diff was adopted and the main Full release build
  passed. The PTY case opens an archived result, checks a missing ID and
  confirms no model journal. One task does not establish broad self-host
  reliability or Full v1. Preserve the registered result; do not rerun or
  regrade. Evidence: `eval/evidence/hrns-selfhost-job-lookup-{plan,preflight,development,interpretation}-1.json`
  and its compressed candidate patch.
- Web builder preview and checked submission now call the embedded Lua
  builder's actual pre-generation validation with a read-only, instruction-
  and memory-bounded host. This catches malformed training expectations,
  missing deployment steps and current grant errors without a model request,
  report write or queued snapshot; checked submission repeats validation under
  the workspace lock. An actual Chromium control rejected two malformed
  specifications, then still completed stale-hash rejection and valid native
  generation/deployment. Sequential Cargo all-feature and no-default suites,
  strict Clippy and Full release build passed. Referenced files and daemon
  grants are rechecked at execution; preview does not certify later outcomes.
- Full's embedded `build_harness` and `deploy_harness` tool descriptions now
  state their essential contract and point to the existing detailed recipe.
  Their schemas, authority and runtime behavior are unchanged. With the same
  24 Full tools, the serialized tool catalog measured 18,079 → 16,099 bytes
  using `--preset full --list-tools`; this is a prompt-size reduction, not a
  measured real-model token or self-host reliability gain. Sequential Cargo
  configurations, strict Clippy, Full release build and two release-binary
  actual PTY builder/deployment controls passed. The registered historical
  self-host attempts remain unchanged. A distinct real-model self-host task is
  still needed to assess whether the smaller catalog improves useful work.
- Web Fleet can now preview a saved builder JSON (objective, rounds, case count,
  deployment target and source SHA-256), then submit a hash-guarded typed
  `harness_start` job. A stale preview is rejected before snapshot creation;
  the selected queue result shows acceptance, deployment status and the native
  downstream report path. An actual Chromium control changed the specification
  after preview, observed rejection, re-previewed and queued it, closed the
  browser/Web server, then observed a separate native daemon generate, train,
  accept and deploy the Lua through its declared pipeline. The downstream
  artifact matched exactly. Sequential Cargo configurations, strict Clippy and
  Full release build passed. This is fixed-response local integration, not
  distributed ownership or real-model builder reliability.
- A release-binary actual Full TUI PTY control now starts `/harness` with a
  declared deployment, trains and accepts generated Lua, runs its downstream
  pipeline with that exact SHA-256 source, verifies the output artifact, and
  observes `deployment completed`. The durable queue job and automatic agent
  follow-up now expose `harness_deployment_report` directly alongside the
  deployment outcome; the previous accepted-builder agent PTY control still
  passes. Sequential all-feature and no-default Cargo suites, strict Clippy,
  and Full release build passed. This is scripted model behavior, not a new
  real-model or six-stage acceptance result.
- One distinct preregistered real-model Full TUI attempt used `queue_harness`
  to submit a saved one-round Lua builder spec to the native always-on parent.
  **Registered result: passed.** The generated candidate passed its exact
  training artifact check (`queue builder ok\n`), was accepted and exported;
  the TUI automatically resumed and gave a truthful second durable reply with
  the report path. The hash-pinned snapshot matched, terminal restored, and the
  run completed in 38.908 seconds. Durable queue usage was 3 requests / 2,719
  nonestimated tokens; foreground usage is separately bounded but is not part
  of that figure. One local training case does not establish held-out
  reliability, downstream deployment, six-stage repair or Full v1. Preserve
  this attempt and its copied report/source; do not rerun or regrade it.
  Evidence: `eval/evidence/hrns-full-tui-harness-queue-live-{plan,preflight,development,interpretation}-1.json`.
- Connected Full TUI agents can now call `queue_harness` on a saved builder
  specification; operators can use `/harness [--id NAME] PATH`. Both freeze the
  exact JSON under a workspace lock as a hash-pinned `harness_start` job. The
  native daemon verifies it before inference and calls embedded Lua
  `build_harness` directly, including measured training and any declared
  deployment. Queue results separately record builder outcome, whether its
  candidate was accepted and deployment status; the TUI automatically follows
  up only for agent-submitted jobs. Actual release-binary PTY controls covered
  agent submission → native generation/training → accepted result → automatic
  follow-up, direct operator submission without a foreground model, and a
  modified snapshot rejected before generation. The existing TUI queued
  pipeline and real Chromium queue controls still pass. Sequential all-feature
  and no-default Cargo suites, strict Clippy and Full release build passed.
  This is fixed-response local integration, not real-model generated-harness
  reliability, six-stage Full TUI acceptance, or distributed coordination.
- Web Fleet now displays durable queued-job requests and tokens in its active
  table and selected result, including a `~` marker for estimated tokens.
  Missing usage is shown as Not started, In progress or Unrecorded rather than
  zero. A real Chromium control submitted a job through Web, observed its
  completed native parent result and usage, and opened the saved conversation;
  the release binary rendered the changed page without JavaScript errors.
  This closes the Web display gap for the new queue usage receipt, not the
  whole-topology cost measurement or Full v1 acceptance.
- A distinct preregistered real-model Full TUI attempt submitted a **two-step**
  pipeline to the native always-on parent. Both Minimum children completed:
  `produce` saved exact `7\n`, `double` received its digest-verified output
  and saved exact `14\n`. The foreground agent automatically resumed, inspected
  the report and artifacts, returned a truthful second durable reply and
  restored the terminal in 63.172 seconds. **Registered result: failed** because
  the frozen runner found no ephemeral broker usage receipts after terminal exit,
  so it could not verify its combined request/token bound. The long protected
  path forced the broker's short `/tmp` socket fallback; the temporary receipt
  vanished on exit. The original report and run directory remain intact; do
  not rerun or regrade. Product progress after this attempt: native daemon jobs
  now persist observed model requests/tokens with estimation and completeness
  flags in durable queue results; the TUI detail and automatic follow-up expose
  the summary. This improves cost observability but does not certify Full v1.
  Evidence: `eval/evidence/hrns-full-tui-queue-chain-live-{plan,preflight,development,interpretation}-1.json`.
- One distinct preregistered real-model Full TUI integration attempt submitted a
  saved pipeline through `queue_pipeline` and automatically resumed after the
  native parent returned. **Registered result: failed.** The parent queued the
  typed job and matched its snapshot; two durable final answers and terminal
  restoration succeeded within 6 requests / 24,390 measured tokens / 24.759
  seconds. The daemon claimed the job while the foreground worker still held
  the workspace lock, so it recorded `failed` with `another hrns process is
  using this workspace`; no output artifact was produced. The original report
  and run directory are preserved, and this plan must not be rerun or regraded.
  The product fix now leaves a selected job queued without reserving a request
  grant until the workspace lock is free, then carries the acquired lock into
  Runtime. An actual PTY control holds a foreground command beyond a daemon
  poll, verifies the job stays queued, then observes child completion and
  automatic follow-up. This is an offline regression, not a new real-model
  acceptance. Evidence: `eval/evidence/hrns-full-tui-queue-live-{plan,preflight,development,interpretation}-1.json`.
- A read-only audit of the failed guarded-write self-host attempt found 18
  measured requests with input context growing from 3,687 to roughly 20,000
  tokens; the fixed tool catalog contributed 2,859 tokens to each of the first
  17 requests. No new model attempt was made to tune that failed result. As a
  direct product improvement, Full TUI automatic queue follow-ups now include
  bounded recorded status, pipeline/harness outcome, report counts and latest
  report paths. `queue_job_result` remains available for full detail. A real
  PTY fixture completed the queued child and follow-up in one model response
  without a redundant result-tool call, then separately inspected full result
  in a manual turn. This proves the local route and prompt content, not a
  measured real-model token reduction or whole Full v1. Evidence:
  `eval/evidence/hrns-queue-auto-summary-offline-1.json`.
- A distinct preregistered ordinary Full TUI self-host task implemented an
  optional `expected_sha256` guard for Full `write` in an isolated clone. The
  agent made 18 real-model requests, saved a truthful final report, restored
  the terminal, and ran a focused test and the frozen independent grader after
  its final source edit. The independent grader passed 6/6, and the candidate
  separately passed sequential all-feature/no-default Cargo suites and strict
  Clippy. **Registered outcome: failed**, because the measured 243,491 tokens
  exceeded the frozen 240,000-token threshold by 3,491. The historical runner
  incorrectly reported `execution_checks_passed=true` because it omitted its
  token check; its original report remains intact, the interpretation records
  the failure, and future runs now check measured tokens. The reviewed guarded
  write was adopted with a safer unique temp path in its test. It compares the
  bounded complete original bytes before atomic replacement; unrelated writers
  that ignore the workspace lock can race. Evidence:
  `eval/evidence/hrns-selfhost-write-guard-{plan,preflight,development,interpretation}-1.json`
  and the preserved candidate patch. Do not rerun/regrade this attempt. This
  functional progress does not prove reliable autonomous self-development.
- Full TUI now automatically starts a bounded follow-up when an agent-submitted
  queue job reaches a terminal state. The follow-up identifies itself as an hrns
  notification, directs the agent to inspect `queue_job_result` and the pipeline
  report, and never treats a queue `returned` as pipeline success. An explicit
  user prompt takes precedence; typed drafts are preserved. Eight consecutive
  automatic follow-ups is the limit, and a failed/interrupted foreground turn
  does not auto-resume its queued jobs. An actual PTY fixture completed a native
  child, then called `queue_job_result` and saved a second final answer without
  any further human input. This is local fixed-response control, not evidence of
  real-model autonomous reliability.
- A later connected Full TUI turn can now inspect a queued job through the
  `queue_job_result` model tool. It returns the persisted status and pipeline
  outcome, including unknown when a running job has lost its owner, without
  replaying effects. One actual PTY fixture submitted a pipeline, waited for
  its native child and completion notice, then called the result tool in the
  next turn and observed `returned` plus `pipeline_outcome=completed`.
  This closes the model feedback loop across user turns; autonomous continuation
  and real-model self-development reliability still need evaluation.
- A connected Full TUI agent can now call `queue_pipeline` with a saved spec
  path and optional job ID. The worker receives the TUI's queue and policy
  identity, verifies the ready native parent, then freezes the spec under its
  already owned workspace lock. The queued child runs after the foreground
  turn releases that lock, and the TUI watches its completion. An actual PTY
  fixed-response control covered model tool call, concurrent foreground work,
  frozen snapshot, native child output, completion notice and terminal restore.
  This connects model-driven foreground work to typed always-on execution;
  independent real-model reliability and whole Full v1 remain open.
- Full TUI can now submit a saved pipeline specification to its native
  always-on parent with `/pipeline [--id NAME] PATH` when started with
  `--queue DIR`. It uses the same validation, confined workspace lock,
  hash-pinned `pipeline-jobs/` snapshot and typed `pipeline_start` queue entry
  as Web; input/plugin files are still read at execution. The native parent
  runs the child without an extra parent model decision. A real PTY control
  queued one step, observed a completed pipeline, checked the frozen snapshot
  and child output, and restored the terminal. A second PTY control rejects
  both `/queue` and `/pipeline` when `--no-queue-autostart` has no ready owner;
  the prior TUI readiness check accidentally ignored `false`. Existing TUI
  queue and Web snapshot controls passed. Final-tree sequential all-feature
  and no-default Cargo suites, strict Clippy and Full release build passed.
  This joins TUI and always-on typed execution locally; it does not establish
  distributed coordination or the full six-stage generated flow from TUI.
  Evidence: `eval/evidence/native-tui-pipeline-queue-offline-1.json`.
- The failed first grader invocation in the successful search self-host run
  came from its evaluator calling `--list-tools` without `--root`, so it chose
  the active parent workspace and met the deliberate exclusive lock. Later
  evaluations should use an explicit disposable root for nested schema
  inspection. The product's concurrent-workspace lock was not weakened.
- A new distinct preregistered ordinary Full TUI self-host task **passed**:
  Full added optional `case_sensitive=false` to its project search, folding
  ASCII A-Z only while retaining exact matching by default and leaving
  Minimum/Standard schemas unchanged. The isolated clone made 18 real-model
  requests / 220,531 measured tokens in 296.444 seconds, below the registered
  40-request / 240,000-token / 900-second bounds. It returned a durable
  accurate final report, restored the terminal and had no approval wait.
  Its final source edit was followed by a passing frozen independent grader
  (5/5), focused Cargo checks and a diff check. The first grader invocation
  hit the active workspace lock; the agent ran the same grader from a temporary
  cwd. A wrong Minimum feature command also failed before the valid no-default
  Minimum check passed. Separately, the retained candidate passed sequential
  all-feature and no-default Cargo suites, strict Clippy, Full release build
  and the frozen grader; the exact reviewed diff was adopted. Evidence:
  `eval/evidence/hrns-selfhost-search-case-{plan,preflight,development,interpretation}-1.json`
  and `eval/evidence/hrns-selfhost-search-case-candidate-1.patch.gz`. This is the
  first successful registered self-host coding task, not established general
  reliability or whole Full v1. Prior failed and inconclusive tasks stay as
  recorded.
- The native local daemon now assigns each claimed job a fresh random 256-bit
  `owner_epoch`. The cancellation watcher, result commit, request settlement,
  and pipeline/harness intent and report records require the persisted epoch
  as well as the owner PID. Queue loading validates its encoding and older
  records without an epoch remain loadable for the existing unknown-outcome
  recovery path. A stale run-intent and settlement with the same PID/session
  but a different epoch are rejected without changing the queue. Sequential
  all-feature and no-default Cargo suites and strict Clippy passed. This only
  hardens local ownership; the queue still uses a local file lock and does not
  implement distributed lease, takeover, or redundant coordination.
- The current Full macOS native development bundle built from `e65114b`:
  42 files / 6,141,006 total bytes, including one 5,825,264-byte `hrns`
  binary, 36 Lua source files and no Python files. With an empty PATH, the
  bundled binary listed Full tools and completed a saved fixed-response
  headless turn. Two actual PTY controls using that binary passed for confined
  source viewing and session switching. Declared source digests matched, and
  `otool` lists only macOS libiconv and libSystem. Python was used only as the
  build/evaluation driver. This is local packaging evidence, not a physical Pi,
  real-model, whole-topology or formal resource-gate result. SSH to
  `rpi-zero2-01` still rejects the configured public key, so no new physical
  device measurement was possible. Evidence:
  `eval/evidence/current-full-native-bundle-offline-1.json`.
- Full now makes one bounded model continuation when a direct edit follows an
  earlier edit and command, then the model tries to finish without another
  command result. It asks for a focused behavioral check or a truthful limit,
  never for a human approval. The continuation is skipped when fewer than two
  requests or 8,192 threshold tokens remain, and it cannot consume more than
  one of the existing two finish deferrals. A fixed-response Full control covers
  `plan.finish`, the deferred request, a subsequent command, and durable final
  completion; a four-request control keeps a truthful final reply when no
  follow-up request is available. This targets the last-edit verification gap observed in the
  guarded-edit self-host run; it does not retroactively change that failed
  result or prove a new autonomous pass.
- A distinct registered ordinary Full TUI self-host task added optional
  `expected_sha256` to Full `edit_many` in an isolated clone. The TUI started one
  automatic broker, made 18 requests / 211,024 measured tokens, edited
  `lua/tools.lua`, `src/runtime.rs`, and `tests/cli.rs`, and returned a durable,
  truthful final report with terminal restoration. The frozen independent
  grader passed before the last test-file edit, but the final edit was followed
  only by a plan update and completion. The registered autonomous outcome is
  **failed for incomplete post-edit verification**; measured usage also crossed
  the 200,000-token configured threshold. Do not rerun or regrade. Separately,
  the final candidate built and passed the frozen grader and its focused test.
  Its reviewed code was adopted: optional lower-case SHA-256 guards check full
  original file bytes before any write; absent guards preserve prior behavior.
  Current-tree sequential Cargo configurations, strict Clippy, Full release and
  frozen grader passed. This is functional product progress, not reliable
  autonomous self-development. Evidence:
  `eval/evidence/hrns-selfhost-edit-guard-{plan,preflight,development,interpretation}-1.json`.
- Full's transient post-edit advice now re-arms after a returned `exec` command
  separates one edit/check cycle from a later direct edit. The guarded-edit
  self-host run checked its code, then made a final test-file edit and stopped;
  the previous one-shot reminder had already been consumed. A fixed-response
  Full control confirms a new reminder reaches the request after that later
  edit and remains out of saved conversation state. This is advisory, not an
  automatic test or evidence of a new autonomous pass.
- Full now offers `edit_many` for 2-8 distinct exact UTF-8 source replacements
  in one model call. It prevalidates all matches and paths before writing any
  file. A later I/O failure reports already applied paths and the uncertain
  failed path; files are atomic individually, not as a group. The fixed
  independent grader passed two-file editing, a missing-match no-write case,
  and duplicate-path no-write case. A separate actual partial-write control,
  Full-only schema check, sequential Cargo suites, and strict Clippy passed.
  This makes known multi-file changes possible without shell editing, but does
  not establish autonomous coding quality or whole Full v1.
- The registered ordinary Full TUI self-host attempt for `edit_many` is
  **inconclusive before inference**. The evaluator's one 1,027-byte PTY write
  blocked; no broker, session journal, model request, source diff or durable
  final event existed. A process sample identified Python `os_write` as the
  blocked syscall. The attempt was terminated and preserved; do not rerun or
  regrade it. The evaluator now uses bounded nonblocking PTY writes while
  draining output, and bracketed paste for the prompt. Five offline runner
  controls passed, including a >1 KiB prompt reaching an actual Full TUI with
  exact saved user event and terminal restoration. Evidence:
  `eval/evidence/hrns-selfhost-edit-many-{plan,preflight,development,interpretation}-1.json`.
- Full now gives one transient verification advisory after a returned `exec`
  command whose argv plausibly edits files (including shell redirection,
  `apply_patch`, Python and formatter commands). It asks the model to inspect
  the command result and changed files, then run a focused behavioral check if
  source changed. Unlike direct `write`/`edit`, this is explicitly a possibility,
  not an asserted observed change; it grants no new authority and is not saved
  in conversation history. A fixed-response control confirms a read-only
  command gives no advisory and a shell file write gives exactly one on the
  next request. This targets the registered self-host file-find run's `exec`
  edit without post-edit verification; that frozen run remains failed, and no
  new real-model result establishes autonomous self-host success.
- Actual Chrome/Playwright Web acceptance now passed twice across all five
  browser flows, including Pipelines **Save and queue**, native daemon execution,
  Fleet inspection, and the saved child artifact. The initial browser run exposed
  an intermittent queue cancellation: concurrent atomic replacement could unlink
  the inode between `openat` and the private-file link-count check. The queue
  watcher treated that transient read error as cancellation. `Confined::private_file`
  now reopens a zero-link inode and checks the current file; it still rejects
  unsafe type, owner, links, or permissions. A concurrent replacement regression,
  sequential all-feature and no-default Cargo suites passed. This fixes the
  observed local race; it is not whole Full v1 or self-host acceptance.
- Web Pipelines **Save and queue** now publishes a hash-pinned typed
  `pipeline_start` job. The native daemon checks confined snapshot bytes against
  the queued SHA-256, then runs embedded Lua pipeline orchestration directly;
  it records the pipeline outcome separately from the queue job status. This
  removes an extra parent model decision from an explicit operator action and
  fails changed snapshots before child dispatch. Actual native Web/daemon/child
  fixed-response integration passed, including a changed-snapshot refusal;
  existing Web pipeline/queue controls passed (14 total). Input/plugin files
  remain captured at execution, so this does not provide a fully immutable
  queued workload or distributed execution. Whole Full v1 is open.
- Full's default HTTP wait is now 180 seconds, yielding a 175-second native
  broker global deadline; Minimum and Standard retain 60 seconds, and an
  explicit `http_timeout_secs` still overrides the tier default. This is a
  bounded response to the twelfth self-host run's request-13 global timeout
  at the old 55-second broker default. The previous timeout had a truthful
  `provider_transport` failure and no automatic retry, so the registered
  outcome remains failed. The configuration control, sequential all-feature
  and no-default Cargo suites, strict Clippy, Full release build, actual file
  search PTY and frozen independent grader passed. No real-model result yet
  demonstrates that the longer deadline improves autonomous completion.
- A twelfth distinct registered ordinary Full TUI self-host task attempted local
  source search with `f` inside `/open` on an isolated hrns clone. Its frozen
  actual PTY grader failed on the baseline. The single model run edited
  `src/terminal.rs` through `exec`, but request 13 hit a global provider
  transport timeout; the worker exited 1 with no durable final answer or
  post-edit behavioral check. Broker usage was 141,814 measured tokens through
  request 12 and 227,099 estimated after the failed request. The registered
  autonomous outcome is **failed**; do not rerun or regrade. Separately, the
  retained candidate built and passed the frozen independent PTY grader. Its
  reviewed code was adopted, with a fix to show matches beyond the first 2 KiB
  of a long logical line. Current-tree focused Rust and actual PTY checks,
  sequential all-feature and no-default Cargo suites, strict Clippy, Full
  release build and frozen grader passed. The direct write/edit verification
  reminder was not exercised because the candidate edited via `exec`.
  Evidence: `eval/evidence/hrns-selfhost-file-find-{plan,preflight,development,interpretation}-1.json`.
  Full source viewing is more useful, but autonomous self-development and whole
  Full v1 remain unproved.
- Full's transient post-edit verification reminder is now consumed only after a
  successful model response actually contained it. Previously `before_request`
  marked it sent during preparation; a live boundary revision or context
  compaction could rebuild the request from saved messages and silently drop the
  reminder. A fixed-response Full control forces a request rebuild after the
  first edit and confirms exactly one reminder reaches inference on the next
  request, without persisting it in the session. The prior reminder control,
  sequential all-feature and no-default Cargo suites, strict all-target Clippy,
  and Full release build passed. Whole-repository `cargo fmt --check` still
  reports extensive preexisting formatting differences; no mass reformat was
  applied. This repairs delivery of the scheduling hint, but no registered
  real-model self-host attempt has yet established autonomous completion.
- After relocating Python evaluation code, the complete package-aware offline
  `eval/` suite passed: 1,050 tests, 365 environment-dependent skips, zero
  failures/errors, using the Full release binary for native controls. Three
  stale test fixtures were updated: lost-reply qualification now includes its
  required cleanup fields; the native scratch test finds its job by ID because
  recovery may add a job; OpenCode runner fixtures account for grader preflight,
  native gateway receipts, the nested inference budget, and native-direct
  process count. The first broad execution used incomplete binary environment
  variables; the next found these seven stale-test failures; only the corrected
  suite passed. This is offline evaluator coverage, not Docker/VM equivalence,
  real-model evidence, or Full self-host acceptance. Continue product work.
- All tracked Python source and the locked Python dependency project have now
  moved from `control/` to `eval/legacy_control/`. The old evaluation-only Unix
  service remains at `eval/legacy_executor_server.py`; the native Rust
  controller/executor and embedded Lua product paths are unchanged. Tracked
  `control/` contains historical docs and the Rust-consumed pinned seccomp
  profile only. Evaluation imports, `PYTHONPATH`, runner source lists,
  dependency-audit lock path and actionable test commands were updated; frozen
  historical evidence/plans were not rewritten. The moved legacy suite passed
  106/127 tests with 21 optional skips using its relocated locked `uv`
  project. A selected set of 58 evaluator controls passed 35 with 23 optional
  skips, using the Full release binary where needed. All 145 root evaluation
  test modules imported; package-aware discovery found 1,050 tests with zero
  import failures. The complete 1,050-test execution and actual Docker/VM or
  real-model equivalence after this move have not been established. Python is
  still an evaluation dependency and old evaluator implementations remain;
  this is relocation from product directories, not deletion of that history.
- The remaining legacy Python Unix executor service was moved from
  `control/executor_server.py` to `eval/legacy_executor_server.py`. Current
  product execution remains the native Rust service; old evaluator and VM
  callers now explicitly import/launch the evaluation-only service. Its
  Python dependencies still live under `control/` and are not retired by this
  move. The legacy control suite passed 106 tests with 21 optional skips under
  its locked `uv` environment; 12 relevant evaluation tests passed with one
  optional skip using the Full release binary for the MCP catalog. The first
  plain system-Python suite failed on missing `jwt`; the first evaluation test
  command used a stale no-default debug binary and failed the MCP catalog;
  both causes were identified before running the intended configurations.
  Historical registered plans retain their old source paths and results; do
  not rerun them on this renamed source. Continue moving or retiring the
  remaining Python control libraries and callers explicitly.
- Full now presents one transient verification reminder after the first
  successful direct `write`/`edit` when `exec` is still offered. It asks the
  agent to finish known dependent edits, run a focused behavioral check while
  a result can still be inspected/repaired, and preserve a later accurate
  report. The hint neither withholds tools nor persists in session history;
  it is a scheduling hypothesis for the repeated self-host verification gap,
  not evidence of a new autonomous pass. A fixed-response control confirmed
  its one-time timing and unchanged `exec` availability. The first placement
  in `workflow.lua` made that file exceed the live candidate input limit and
  caused the full-feature live-switch test to fail; its original failure was
  diagnosed from the child stderr. The hint moved to `model.lua`, and the
  live-switch control then passed. Sequential all-feature and no-default Cargo
  suites, strict Clippy and Full release build passed. No registered real-model
  attempt has exercised this change yet.
- An eleventh distinct registered ordinary Full TUI self-host task attempted
  `/open PATH:LINE` in an isolated clone. Its preregistered actual PTY grader
  failed on the unchanged baseline. The one model attempt edited Rust and a PTY
  test, ran three focused Rust tests and returned a durable truthful final
  answer. It explicitly left its authored PTY test, full Cargo suites and
  Clippy unrun after 17 requests / 205,081 measured tokens against the
  200,000-token threshold. The registered autonomous outcome is **failed,
  incomplete verification**; do not rerun or regrade. Separately, the retained
  candidate passed the frozen independent actual PTY grader, its authored PTY
  test, both sequential Cargo configurations and strict Clippy. Its reviewed
  diff was applied to the product; the current-tree release and frozen PTY
  grader passed. `/open PATH:LINE` now jumps to a positive decimal line using
  confined bounded pages, with local TUI operation and no model request.
  Evidence: `eval/evidence/hrns-selfhost-open-line-{plan,preflight,development,interpretation}-1.json`.
  This candidate functionality does not establish that hrns can autonomously
  finish developing itself. The recurring gap is spending the normal Full
  token budget before completing verification; broad self-host reliability and
  the integrated Full v1 target remain open.
- `/open PATH` now pages through a workspace text file locally with `n`/`p`.
  Each page is fetched through the confined reader with a 2 KiB allocation;
  the viewer tracks byte positions and line labels without loading the whole
  file. The 16 MiB file ceiling and path restrictions remain. An actual PTY
  opened a file, reached a marker beyond the first page, returned to page one,
  rejected a symlink and parent traversal, exited and restored terminal mode.
  Sequential all-feature and no-default Cargo suites, strict Clippy and release
  Full build passed. This improves source inspection inside Full but does not
  prove autonomous self-development or integrated v1 acceptance.
- Full TUI now supports `/open PATH` to inspect a workspace text file in a
  scrollable, numbered view without sending a model request. It is available
  during a running worker. The preview uses the existing confined Rust reader:
  relative paths only, no `.hrns`, symlinks, hard links or nonregular files,
  a 16 MiB file ceiling. Sequential Cargo
  all-feature and no-default suites, strict Clippy, release Full build and an
  actual PTY open/confinement/terminal-restoration control passed. The first
  PTY check failed because its next input raced the Esc screen transition;
  after the test waited for the main screen, it passed. This is one local
  inspection affordance, not a demonstrated self-host completion.
- Future Cloudflare practice evaluations now have a distinct
  `cf_practice_native_v1` runner condition. It pins a native Full executor
  binary and source hash, uses `executor-serve` with the selected Docker image
  and 256 MiB cgroup, and labels each result as native. Historical
  `cf_practice_v1` stays the Python executor condition and is not silently
  regraded. An offline validation rejected an altered binary digest; the
  assembled native service ran a real Docker command through its Unix socket
  and cleaned up. No new Cloudflare inference or coding-quality result exists
  for this condition. Evidence:
  `eval/evidence/cf-native-executor-route-offline-1.json`.
- Native Docker command execution was checked on actual Docker Desktop 28.1.1
  with an installed pinned image. Its current implementation stages the
  workspace into a bounded `/workspace` tmpfs by default (64 MiB, 4096
  entries/inodes), then validates and writes back the result; this supersedes
  historical notes about an unbounded default disk bind. Three ignored real
  Docker Rust controls passed default read/write/delete and private-state
  exclusion, an explicit 16 MiB bound, and a 128 MiB bound carrying 65 MiB
  of inputs. A new real Docker control also confirmed that a 1 MiB tmpfs
  refuses a 2 MiB write, preserves at most a bounded partial effect and cleans
  the container. An actual native Unix executor service control passed request
  rejection, direct command, Standard worker command and 128 MiB cgroup check.
  This is Docker command scope, not a host-workspace lifetime quota, real-model
  coding-quality result or migration of remaining legacy Python eval callers.
  Evidence: `eval/evidence/native-docker-tmpfs-positive-offline-1.json`.
- A tenth distinct ordinary Full TUI self-host task used Full's ordinary
  40-request / 200,000-token budget to add Ctrl+P/N history navigation.
  The single registered live attempt edited Rust and a PTY test, ran focused
  Rust checks, then exited with `token_budget` after 15 requests / 201,993
  measured tokens and no durable final report. Its last authored PTY test failed
  because it called a nonexistent `Terminal.read_for`. The registered autonomous
  outcome is **failed**; do not rerun. The preregistered independent grader also
  has a fixture error: it expected a different response on the second worker
  run, but the fixture starts from its first response on each run. It cannot
  establish functional acceptance, and that frozen grader must not be repaired
  retrospectively to change the grade. Evidence:
  `eval/evidence/hrns-selfhost-ctrl-pn-{plan,preflight,development,interpretation}-1.json`.
  The reviewed Rust change was applied separately; a new current-tree PTY test
  checks Ctrl+P recall and Ctrl+N restoration of an unsent Unicode draft. The
  sequential all-feature and no-default Cargo suites, strict Clippy, Full
  release build and current-tree actual PTY test passed. The self-host
  reliability gap persists even with the ordinary token budget. In that run,
  request 15 started with 12,473 tokens remaining and consumed 14,466,
  crossing the stop threshold before a final report. Full's root closeout
  reserve is now the smaller of 16,384 tokens or one eighth of its context,
  so this observed boundary would offer completion bookkeeping/text reporting
  instead of another workspace tool round. The closeout notice now also appears
  when no active plan leaves zero tools. A fixed-response control covers the
  12,500-token case. This has not yet demonstrated complete autonomous coding
  or verification in a new registered model run.
  The same failed run retained a 72 KiB saved conversation even after archiving
  12 older tool results. Full parent sessions now begin archiving old tool
  outputs at half of the granted context instead of three quarters, while
  keeping the latest four tool results intact and retrievable old outputs.
  A fixed-response control covers the earlier threshold; sequential all-feature
  and no-default Cargo suites, strict Clippy and a Full release build passed.
  This is a context-cost improvement hypothesis; no new live self-host outcome
  is claimed.
- A ninth distinct registered ordinary Full TUI self-host task targeted Ctrl+D
  forward deletion in the composer. Its unchanged release binary failed the
  independent actual PTY baseline. In the one live attempt, hrns edited Rust
  and added a PTY test, returned a durable truthful final report, and restored
  the terminal after 12 requests / 137,115 measured tokens against the
  120,000-token prerequest threshold. It reported that it could not run the
  required checks itself. The registered autonomous development outcome is
  **failed/incomplete**; do not rerun or regrade this condition. Evidence:
  `eval/evidence/hrns-selfhost-ctrl-d-{plan,preflight,development,interpretation}-1.json`.
  Separate post-run checks passed a candidate build, focused Rust test, its
  authored PTY test, and the frozen independent PTY grader. The reviewed source
  diff was applied to the product. Sequential all-feature and no-default
  Cargo suites, strict Clippy, a Full release build, the independent actual
  PTY grader and the authored PTY test passed on the current tree. This
  establishes the candidate's Ctrl+D behavior, not completion of the
  registered autonomous task. The closing
  tool policy produced a truthful final answer but left no room for self-checks;
  future distinct tasks need to measure complete edit, verification and report
  under the ordinary Full budget.
- An eighth distinct registered ordinary Full TUI self-host task targeted
  Ctrl+W deletion sharing the Ctrl+U/K yank buffer. The unchanged release
  binary failed its independent actual PTY check. The one live attempt used
  `read_many` four times, edited Rust and PTY tests, and ran focused checks, but
  exited without a durable final report after 11 requests / 139,530 measured
  tokens against the 120,000-token prerequest threshold. A later broad command
  recorded `timed_out=true`. The registered outcome is **failed**; do not rerun
  or regrade it. Evidence: `eval/evidence/hrns-selfhost-ctrl-w-yank-{plan,preflight,development,interpretation}-1.json`.
  The candidate-built binary separately passed the independent Unicode PTY
  grader. Its reviewed code/test diff was applied to the product; focused Rust
  and current-tree PTY checks passed. This does not change the failed grade.
  Full root workers now offer only completion bookkeeping tools (or text-only
  final response when no plan exists) after prior usage leaves at most the
  smaller of 8192 tokens or one sixteenth of context, and on the last request.
  Authorized unexpected tool calls still retain their normal effect handling;
  this changes the offered schemas, not authority. Fixed-response controls
  cover both active-plan completion and text-only final reporting. No live
  result yet proves the new closing behavior improves self-host completion.
- Full now offers `read_many` for up to four bounded source line ranges per
  model call. Each requested range keeps its own `next_line` or read error, so
  a long range or missing file does not hide later results. It uses the existing
  confined Rust line reader with a per-range output allocation; Standard's
  single `read` API is unchanged. A real Full CLI fixture checked separate
  cursors, partial output and independent errors; both sequential Cargo
  configurations, strict Clippy, rebuilt Full release and an ordinary-startup
  PTY passed. The first parallel all-feature suite had one unrelated native
  credential rotation test fail with an `auth` result where it expected
  `transport`; that focused test passed, and the serialized full suite passed.
  The parallel failure's cause is unproven. This tool addresses repeated clipped
  multi-range shell inspection in the seventh failed self-host attempt, but no
  registered model run has shown it improving autonomous development yet.
- Full TUI now persists a fixed `provider_transport` worker-exit reason for the
  native broker's failed stream and direct provider transport timeout/failure.
  Reopening the TUI explains that the failed model request was not resent and
  offers the existing `/diff` and `/continue` recovery path. It stores no provider
  body, credential or arbitrary stderr. A fixed-response actual PTY verified the
  exit record and reopened display, and focused Rust/strict Clippy passed. The
  seventh registered self-host attempt stays failed; this improves truthful
  recovery information and does not demonstrate successful autonomous coding.
- Full's Rust parent now accepts an explicit parent-only `parent_artifacts` grant
  (private directory, selected SHA-256 IDs and shared page/byte allowance) and
  answers delegated children's `artifact_request` frames. It validates owned
  immutable regular UTF-8 files, their digest and metadata, confines reads to
  selected IDs, preserves UTF-8 page boundaries, and returns only a bounded
  unavailable error for denied/changed reads. Local, scoped and SSH delegation
  use the same reader within one runtime; the child receives only the stdio
  transport flag. The prior Python reader moved from `control/` to the evaluation
  helpers at `eval/legacy_artifact_reader.py`. Actual Full parent-to-child fixture
  reading, reader refusal tests, both sequential Cargo configurations and strict
  Clippy passed. This does not retire the other Python control services, prove
  storage isolation against privileged writers, or establish whole-product Full
  acceptance. See `docs/parent-artifacts.md`.
- A seventh distinct registered ordinary Full TUI self-host task targeted a
  local `/status` command after the old-tool-result archiver landed. The
  unchanged baseline failed the independent actual PTY check. Its one live
  attempt made 10 inspection requests without editing; the 11th provider
  stream failed. Broker usage is 218,644 **estimated** tokens, with six older
  tool results archived, no diff and no durable final answer. This is a frozen
  **failed** attempt; do not rerun or regrade it. Evidence:
  `eval/evidence/hrns-selfhost-status-{plan,preflight,development,interpretation}-1.json`.
  `/status` was then implemented directly as a local Full TUI command. It reads
  at most the final 2 MiB of the private session journal and shows session,
  worker state, last saved cumulative model requests/tokens, estimate marker
  and local exec state without starting inference. The independent PTY product
  check passed; a second PTY used it during a running worker without stopping
  the task. This does not change the failed self-host result.
- Full parent sessions now archive older large tool messages to private
  `result_read` artifacts once the saved conversation reaches three quarters
  of the configured context allocation. The last four tool observations stay
  complete; older messages keep bounded UTF-8 head/tail excerpts and an exact
  retrievable reference. If artifact storage refuses the write, the message is
  left intact and ordinary compaction remains available. Child task histories
  and Minimum/Standard are unchanged. A fixed-response Full control verified
  exact artifact retrieval, recent-result preservation and idempotent pruning.
  The sixth failed self-host attempt repeatedly paged old command outputs and
  compacted after large inspection; this change targets repeated context cost,
  but has no registered live self-host result yet.
- Full TUI now persists a fixed `reason_code` for recognized model token,
  request and turn budget exhaustion when a worker exits without a durable
  final answer. It shows the bounded reason alongside the existing `/diff`
  and `/continue` guidance after exit and reopening; arbitrary stderr and
  provider details are not saved. The sixth failed self-host attempt displayed
  a transient token-budget error but its old journal kept only exit code 1.
  A focused Rust classifier test and an actual PTY budget-exhaustion/reopen
  control passed. This improves recovery information, not autonomous task
  completion.
- A sixth distinct registered ordinary Full TUI self-host task targeted
  logical-line Ctrl+A/E with the 200,000-token threshold. The unchanged
  baseline failed its independent actual PTY check. Its one live attempt edited
  source and PTY tests, ran focused PTY checks, both Cargo configurations and
  Clippy, but then read large saved command output and exited without `done`
  after 13 requests / 201,408 measured tokens. This is a **failed** frozen
  attempt; do not rerun or regrade it. The runner's reported `broker_count=4`
  counted nested PTY-test directories; one actual broker receipt supplied the
  usage above. Evidence:
  `eval/evidence/hrns-selfhost-ctrl-a-e-{plan,preflight,development,interpretation}-1.json`.
  The reviewed diff was applied separately as a product change. The evaluator
  now counts actual broker receipts, and Full's long `exec` results show
  bounded head and tail excerpts so final test summaries can be seen without
  paging through the omitted middle. Neither change retroactively improves
  the frozen grade or proves general self-host acceptance.
- Full now defaults to a 200,000-token per-worker pre-request threshold for
  ordinary interactive work, while Minimum/Standard remain at 100,000 and an
  explicit parent config still wins. The fifth frozen attempt edited and ran
  focused checks but exited without a final reply after 101,336 measured tokens
  against an explicit 100,000-token evaluation threshold. The change gives
  ordinary Full sessions more room to finish and report; it does not change
  that frozen result or prove autonomous self-host acceptance. The maximum
  spend per worker is correspondingly higher.
- A fifth distinct registered ordinary Full TUI self-host task tested logical-line
  Home/End editing after the 128 KiB Full context change. The independent PTY
  grader rejected the unchanged baseline. In its one live attempt hrns edited
  `src/terminal.rs` and added Rust/PTY tests, then ran a focused Cargo test;
  it exited without a durable final reply after 10 broker requests and 101,336
  measured tokens against the registered 100,000-token pre-request threshold.
  The frozen attempt **failed** acceptance, although its source diff was 6,744
  bytes and the terminal restored. Do not rerun or regrade it. Evidence:
  `eval/evidence/hrns-selfhost-home-end-{plan,preflight,development,interpretation}-1.json`.
  Separately, its diff was reviewed and applied as a product change. Focused
  Rust, candidate-authored PTY, and independent PTY product checks passed in
  the current tree; this does not change the frozen failure.
- Ordinary Full now defaults to a 128 KiB conversation allocation instead of
  sharing Minimum/Standard's 48 KiB. This addresses an observed early
  compaction during the fourth frozen self-host attempt; explicit
  `context_bytes` still takes precedence, and Minimum/Standard stay at 48 KiB.
  A focused config test and sequential all-feature/no-default Cargo suites
  passed. Larger context can spend more model tokens per request; it has not
  passed a new registered live self-host evaluation, and all prior grades
  remain unchanged.
- Full TUI now records a bounded `tui_worker_exit` session event when its worker
  exits abnormally, is interrupted, or returns without a durable `done` for the
  latest run. It records only the exit code, whether the operator requested a
  stop, and the observed final-event state; arbitrary stderr and credentials
  are not persisted. The conversation explains that effects may need review via
  `/diff` and offers `/continue`, and replay shows the same notice after the TUI
  is reopened. A fixed fixture actual PTY verified failure persistence,
  reopening, `/continue` reaching a durable final reply in the same session,
  and terminal restoration; another PTY verified Esc interruption is recorded,
  while a normal completion leaves no failure event. Focused Rust
  journal controls, all-feature and no-default-feature Cargo
  suites, strict Clippy and rebuilt Full passed. This improves truthful human
  recovery; it does not make a failed worker complete its task.
- Full's Lua `edit` tool now accepts an optional `additional` list of up to
  15 exact replacements alongside its required first `old`/`new` pair. It
  verifies all matches against the same original UTF-8 file, rejects missing,
  ambiguous, unchanged and overlapping replacements before one confined atomic
  write, then applies from the end to keep offsets stable. This lets Full make
  several known changes to one large source file in one tool call. Standard
  keeps its original single-edit schema and description: an initial all-preset
  version made a long Standard workflow exhaust its default token budget. The
  Full-only focused CLI control verified three Unicode replacements and no
  partial mutation on overlap/missing text. The Standard long-workflow control
  passed after scoping, and list-tools confirmed `additional` is absent from
  Standard and present in Full. All-feature and no-default-feature Cargo suites,
  strict Clippy, rebuilt Full and a focused actual PTY passed before the final
  argument-validation ordering adjustment; focused Full and Standard CLI
  controls passed afterward, including a Standard-only feature build. This is
  product tooling, not a new self-host
  acceptance result.
- A fourth distinct registered ordinary Full TUI self-host task asked hrns to
  add Ctrl+Y restoration after Ctrl+U/K line deletion. Its independent actual
  PTY grader rejected the unchanged baseline. The one live attempt failed:
  10 broker requests, a 125,264-token **estimated** receipt after a provider
  stream error, 9 turns, one compaction, no edit and no durable final event.
  The worker had found the relevant code and planned an edit by request 4;
  after compaction it reread code/docs with broad `exec` calls. The terminal
  restored and the automatic broker started. Preserve the failed attempt;
  do not rerun or regrade it. Evidence:
  `eval/evidence/hrns-selfhost-yank-{plan,preflight,development,interpretation}-1.json`.
- Separately, Ctrl+Y was implemented directly in the Full composer. Nonempty
  Ctrl+U/K deletions save their grapheme-aligned text; Ctrl+Y reinserts it at
  the cursor, a no-op deletion keeps the saved text, and submitting a prompt
  clears it. The preregistered PTY grader used as a separate product check now
  sees exactly `first\n漢字😊mid終端` and terminal restoration; the composer PTY
  suite and focused Rust test also pass. This does not change the failed
  self-host grade. Full compaction now retains bounded head and tail excerpts
  (up to 2 KiB) of summarized tool results instead of only 512-byte prefixes,
  and asks the summarizer to keep source symbols and observed behavior. A
  fixed-response Full control proves the recent tool-result suffix reaches the
  summary input. All-feature and no-default-feature Cargo suites and strict
  Clippy passed sequentially. This compaction change has no live acceptance yet.
- Ordinary Full TUI now displays the saved assistant event's cumulative model
  request/token receipt after each response, including tool-call-only responses,
  and marks estimated totals. The same receipt is shown when loading session
  history; refusal text also remains visible if it is the only answer field.
  This exposes budget consumption during long coding runs. A focused Rust
  formatting control and an actual PTY with terminal restoration passed, as did
  all-feature and no-default-feature Cargo suites and strict Clippy. It does not
  raise the available budget or establish successful self-host coding.
- Full now adds an ephemeral work-progress note after six inspection/command
  calls without a direct successful write/edit, then at further six-call
  intervals. It covers the `exec`-heavy pattern observed in the third failed
  self-host run while explicitly acknowledging that commands may have changed
  files. It suggests checking the diff, making a focused edit once evidence is
  sufficient, or returning an honest partial result; it never withholds tools
  or treats the count as completion. A fixed-response Full control verified the
  note, continued availability of `write`, reset after direct edit and absence
  from saved model state. All-feature and no-default-feature Cargo suites and
  strict Clippy passed sequentially. No new registered real-model self-host
  attempt has measured its effect; prior failures remain frozen.
- Bounded line-range reads now return the exact next unread line when their
  output allocation clips a multi-line result. Full/Standard Lua `read` exposes
  `[next_line=N; unread suffix not validated]`; an oversized first line still
  uses the existing byte-page path. This lets a model continue from the missing
  line instead of repeating a clipped prefix. Focused Rust/CLI controls, all 71
  all-feature CLI tests, 132 Full binary Rust tests (4 Docker-gated ignored),
  the no-default-feature Cargo suite and strict Clippy passed sequentially.
  Full was rebuilt afterward and the composer PTY product check still passed.
  This has not yet been shown to fix the failed self-host model behavior.
- A third distinct registered Full TUI self-host task asked hrns to implement
  logical-line Ctrl+U/K composer editing in an isolated clone. Its preregistered
  independent actual PTY grader rejected the unchanged baseline. The one live
  attempt made 12 requests / 85,335 measured tokens against an 80,000-token
  threshold, compacted twice, reread historical guidance and source, and exited
  after 11 turns with no edit or durable final reply. The improved evaluator
  detected worker exit in 157.707 seconds and preserved the zero-diff clone,
  broker receipt and terminal restoration. This is a failed self-host task; do
  not rerun or regrade it. Evidence:
  `eval/evidence/hrns-selfhost-composer-{plan,preflight,development,interpretation}-1.json`.
- The composer Ctrl+U/K feature was subsequently implemented directly: each
  deletes only the current logical line prefix/suffix, preserves its newline,
  keeps cursor/grapheme boundaries, and is a no-op at the boundary. The same
  preregistered PTY grader used as a separate product check now observes the
  exact saved prompt `first\n新\nlast` and terminal restoration. All 42 native
  TUI PTY controls, 132 Full binary Rust tests (4 Docker-gated ignored) and
  strict Clippy passed. This product fix does not retroactively change the
  self-host attempt's failed grade.
- `CLAUDE.md` and `AGENTS.md` now point agents to the current operating
  summary and task-relevant bounded ranges. Their security, credential,
  preregistration, no-retry and sequential-test rules remain unchanged. The
  frozen third attempt repeatedly treated old historical handoffs as mandatory
  full reads after compaction; this navigation change has not yet been shown
  to solve autonomous self-host development.
- Full now adds an explicit near-token-threshold instruction after prior usage
  leaves at most one quarter of the configured context bytes in remaining token
  threshold. It asks for a truthful final/partial report from observed evidence
  instead of more discovery. The second self-host run had 9,309 threshold tokens
  left before an 11,872-token request and then stopped with no report; the new
  guidance targets that exact failure mode. A fixed-response Full request
  control observed the instruction after measured usage, all 70 Full CLI tests,
  131 Full binary Rust tests (4 Docker-gated ignored) and strict Clippy passed.
  This is guidance, not a guarantee that a model will finish or that token
  accounting cannot overshoot its pre-request threshold.
- The preserved second self-host run had eight externally clipped `exec` tool
  results; several were 8 KiB prefixes of broad documentation/source dumps.
  The saved compaction summary truthfully noted missing suffixes, and the next
  turns read long files again. Large tool-result references now say how many
  original bytes existed, tell the model to use `result_read` with an offset,
  and warn that rerunning the same command yields the same clipped prefix.
  The focused artifact control, all 69 Full CLI tests, the no-default-feature
  Cargo suite and strict Clippy passed. This gives actionable navigation; it
  has not yet been tested in a new registered self-host live run.
- Future self-host evaluator runs now observe the actual TUI worker process
  after a durable `run_start`. If it exits without `done`, the evaluator stops
  waiting and records the private clone diff, session outcome and broker usage
  even on failure. Two offline controls passed: a displayed `終了` word does not
  finish a run, and a worker that exits without a final event is detected.
  This changes future evaluation tooling only; neither frozen attempt above
  was rerun or regraded.
- A second, distinct registered self-host Full TUI task (compact long command
  output) also failed to produce an edit or final reply. The worker reached 12
  native-broker requests / 87,563 measured tokens against an 85,000-token
  threshold, one compaction and 12 turns, then stopped. The evaluator correctly
  required a durable `done` event but waited its full 600-second wall bound
  after the worker had exited. The preserved clone has no source diff; no
  candidate patch was graded. Evidence:
  `eval/evidence/hrns-selfhost-tool-output-{plan,development,interpretation}-1.json`.
  This is a concrete self-host reliability gap; do not rerun/regrade that attempt.
- Full TUI now keeps streamed command output in a short conversation preview:
  at most two stdout chunks and one stderr chunk, each clipped to 160 terminal
  cells, with a `/tools` detail hint. Saved `tool_end` results and headless JSON
  events are unchanged. A real PTY emitted 300 lines, confirmed its tail was
  absent from the conversation but available in `/tools`, and restored the
  terminal. All 42 native PTY controls, 131 Full binary Rust tests (4 Docker
  gated ignored) and strict all-target Clippy passed. This is display control,
  not full command-result retention beyond existing product bounds.
- The Full system prompt now asks the model to locate relevant headings or
  symbols and read bounded ranges in long files. The second self-host attempt
  repeatedly dumped long guidance and source after compaction, so this is a
  targeted context-use nudge rather than evidence of improved coding quality.
  Applying it to every preset first caused Standard's budgeted coding test to
  exhaust its token threshold; that failure was retained, and the instruction
  was scoped to Full. The Standard focused test and all 69 CLI integration
  tests then passed, as did the Full binary suite and strict Clippy. A new
  registered self-host acceptance is still needed before claiming it helps.
- The first registered attempt to use ordinary Full TUI to develop hrns in an
  isolated clone is **inconclusive due to evaluator early stop**. The evaluator
  matched the word `終了` inside displayed documentation and sent `/quit` while
  the worker was still investigating. No edit or final answer existed. Four
  native-broker requests used 21,596 measured tokens; terminal restoration and
  no approval wait passed. Preserve this frozen attempt and do not rerun/regrade
  it. The evaluator now waits for a saved `done` event before accepting the TUI
  exit status; a targeted offline control proves a displayed exit word alone
  does not finish a run. Evidence:
  `eval/evidence/hrns-selfhost-full-tui-{plan,development,interpretation}-1.json`.
  A successful independent self-host coding acceptance remains open.
- Full JSON workers now emit transient model-call start and finish activity,
  including elapsed seconds and success/failure, which the TUI renders in the
  conversation while inference is in progress. Prompts and credentials are not
  included; the activity is not appended to saved session events. The Full
  binary's 130 Rust unit tests (4 Docker-gated ignored), all 69 CLI integration
  tests and strict all-target Clippy passed. This is call-level progress, not
  token streaming or proof of whole Full human-use parity. A new actual PTY
  control verified both activity lines, session-event exclusion and terminal
  restoration; all 41 native TUI PTY controls passed.
- Full TUI now gives user turns, assistant headings, fenced code and tool
  activity distinct colors/backgrounds in the conversation pane. Fenced code
  displays a simple language label and frame; saved events and model input are
  unchanged. The rendered row count also drives scroll geometry, while narrow
  terminal fallback keeps its original text layout. A real 100×28 PTY showed
  the markup, text and terminal restoration; all 40 native TUI PTY controls,
  130 Full binary Rust tests (4 Docker-gated ignored), Full build and strict
  Clippy passed. This is a small Markdown presentation subset, not complete
  Markdown rendering or whole Full human-use parity.
- Full TUI `--queue DIR --daemon-policy FILE` now accepts and forwards the
  selected operator Lua scheduling policy when it starts the native parent.
  Previously argument parsing rejected the combination; a parent started
  without the policy also failed policy-identity matching. An actual PTY used
  the selected policy to enqueue and complete `checkin-1` autonomously, showed
  its returned status in `/jobs`, checked the parent command line, and restored
  the terminal. All 39 native TUI PTY controls, the all-feature Cargo suite,
  the no-default-feature Cargo suite run sequentially, and strict all-target
  Clippy passed. This connects a TUI-started local always-on parent to Lua
  scheduling; it does not establish distributed check-in or Full v1 parity.
- `/search` results are now selectable: Enter opens the saved event body (up to
  8192 display characters), Esc returns to results, then to the conversation.
  For a longer event the detail window is centered near the match and marks
  omitted text. Actual PTY navigation and a Rust match beyond 12000 characters
  passed. During the first full PTY suite, an existing queue-parent startup
  control failed: the TUI had only a 2-second readiness wait and left its own
  late-starting daemon alive after reporting failure. That test-owned daemon
  was stopped. The TUI now waits up to 10 seconds and stops the daemon it
  launched on timeout, status-read error or policy mismatch. The focused
  startup/search PTYs and then all 38 PTY controls passed; Full build, all 129
  Full binary Rust tests (4 Docker-gated ignored) and strict Clippy passed.
  This does not establish complete Full human-use or always-on acceptance.
- Full TUI now supports `/search QUERY` over the current session's saved
  user/assistant/tool events. A cancellable background reader scans a fixed
  file snapshot with bounded record memory, so searching does not block input
  or the active worker. The result view shows up to the latest 100 matches,
  reports the total count and skipped oversized records, and Esc returns to
  the conversation. A Rust control found an event older than the TUI's 2 MiB
  startup history window and ignored an incomplete final record; an actual PTY
  opened search results and restored the terminal. All 38 offline TUI PTY
  controls, 129 Full binary Rust tests (4 Docker-gated ignored), Full build and
  strict all-target Clippy passed. Search covers saved events, not transient
  unsaved UI notices; whole Full human-use acceptance remains open.
- Full TUI composer now accepts Ctrl+Left/Right for word movement and Ctrl+W
  for deleting the preceding word across Unicode text. The prior grapheme
  editing guarantee is retained. A real PTY sent these keys, submitted the
  edited multilingual prompt, checked its persisted user event and terminal
  restoration. All 37 offline TUI PTY controls, 128 Full binary Rust tests
  (4 Docker-gated ignored), Full build and strict all-target Clippy passed.
  This improves ordinary prompt editing; Full human-use acceptance remains open.
- Full TUI composer now moves, deletes, pastes and wraps by Unicode grapheme
  cluster. Emoji ZWJ families, flags and combining accents stay intact, and a
  paste at the 16384-byte bound keeps only complete clusters. This adds the
  optional `unicode-segmentation` crate to Full only. Two new Rust controls,
  all 127 Full binary unit tests (4 Docker-gated ignored), all 36 offline TUI
  PTY controls, Full build and strict all-target Clippy passed. This resolves
  the known composer editing gap, not whole Full human-use parity.
- Full TUI `/diff` now loads Git state off the input/render thread. The loading
  view accepts Esc, cancels the in-flight Git process group and joins its loader;
  each Git probe has a 5-second wall bound. The private `.hrns` state is excluded
  from status and both diffs. An actual PTY with a stalled fake Git command
  returned to the composer and exited in under 2 seconds with no surviving Git
  process; the ordinary staged/unstaged/untracked view and all 39 TUI PTY controls
  passed. Rust Full binary tests (125 passed, 4 Docker-gated ignored) passed
  before the final `.hrns` pathspec change; the focused Git unit controls,
  both actual Git PTY controls, Full build and strict Clippy passed after it.
  The async conversion exposed an old PTY assumption
  that the view title implied Git completion; the test now waits for a result row.
  This improves UI responsiveness and private-state display, not Full v1 parity.
- Full TUI now keeps the operator's conversation reading position when new
  worker output arrives while scrolled upward; at the bottom it still follows
  new output. Session switches reset the scroll to their own conversation. An
  actual PTY control held the viewport while a delayed command produced output;
  all 38 native terminal/composer PTY controls, 125 Full binary Rust unit tests
  (4 ignored) and strict all-target Clippy passed. The first new PTY fixture
  incorrectly used `sleep` with an empty PATH, then expected an off-screen
  output string to appear; those development failures were test setup mistakes.
  The final control uses `/bin/sleep` and the visible scroll indicator. This is
  one human-use improvement, not Full TUI or whole-product parity.
- The non-VM recovery integration test now starts the native `executor-serve`
  checkpoint path instead of the legacy Python executor server. Both replay
  branches passed with the native service; the VM-specific Python evaluator is
  unchanged. Full TUI paste now keeps the longest UTF-8-safe prefix within its
  16384-byte input bound and visibly warns when it truncates a paste. A Rust
  boundary control passed. These changes do not retire the remaining Python
  product services or establish complete human-use parity.
- The registered real-model Full TUI six-stage condition was pushed at `5ed5327`
  after a full fixed-response preflight passed. Its one live attempt failed before
  inference: the evaluator launched the TUI with an empty private HOME, so the
  TUI-started parent's native broker could not open its auth directory. The
  queued job recorded `failed`; the older evaluator then wrongly waited for a
  `returned` row in `/jobs`. No broker budget/request file or pipeline report was
  created. The failed result and protected diagnostics are retained, with no
  rerun/regrade. Evidence: `eval/evidence/native-full-tui-six-stage-{plan-1,preflight-1,development-1,interpretation-1}.json`.
  The evaluator now uses the invoking HOME for future live TUI conditions and
  records failed queue outcomes, but this does not change the frozen attempt.
- Full TUI now reports terminal outcomes once for jobs submitted from that TUI,
  including failure/unknown and bounded error context, without stopping other
  work or asking for approval. `/jobs` detail now shows the job's actual `error`
  when no response exists. A missing native auth directory produces an actionable
  `/login` hint while preserving the unsent draft. Actual PTY checks include a
  failed queue job and missing-auth startup; all 34 PTY controls, all-feature
  Cargo tests and strict Clippy passed. Evidence:
  `eval/evidence/native-tui-job-notices-offline-1.json`. This repairs visibility
  and onboarding; it is not a successful real-model six-stage TUI acceptance.
- A Full TUI operator submitted the retained six-stage renamed-form fault and
  repair workflow via `/queue`; the TUI automatically started the native parent
  with the selected config, Lua plugin and fixed response fixture. The job
  returned, `/jobs` showed it, the terminal restored, and independent checks
  passed for two pipeline reports, the measured repair candidate and accepted
  source, exact JSON/CSV, queried remote DuckDB rows, mTLS browser/PDF bytes,
  signed S3/OAuth Drive fixture behavior, unchanged inputs, secret exclusion and
  idle non-replay. The first evaluator run stopped before grading on a wrong
  queue-status assumption; the second reached grading but its original Docker
  host-bind DuckDB verifier timed out. Both failures are retained. A separate
  control changed only that verifier's byte transport to bounded stdin into a
  no-bind read-only container and passed in 79.768 s. Evidence:
  `eval/evidence/native-tui-six-stage-autostart-{development-1,development-2,offline-1}.json`.
  This uses fixed model responses and local services, not a new real-model TUI
  six-stage acceptance, distributed failover, real cloud accounts or Full parity.
- Full TUI no longer silently removes the tail of a long single-line answer at
  4096 characters. Conversation lines are split into scrollable display rows;
  an explicit marker appears after the 65536-character per-event display bound.
  The existing 1000-line in-memory conversation window remains. An actual PTY
  displayed the distinctive tail of a 5000-character assistant reply; three
  composer PTY controls, all 33 existing PTY controls, all-feature Cargo tests
  and strict Clippy passed. Evidence:
  `eval/evidence/native-tui-long-reply-offline-1.json`. This fixes a visible
  reply-loss case, not broad human-use parity or unbounded transcript viewing.
- Full TUI cancellation now sends SIGTERM to the worker's process group, so
  descendants in that group receive the same stop request. Escalation sends
  SIGKILL once only while the leader is still live; teardown checks liveness
  before signaling, avoiding a delayed signal to a reused group ID. A real
  child-process marker control proved that a same-group descendant did not
  continue writing after stop. All 33 existing PTY controls, all-feature Cargo
  tests and strict Clippy passed. Evidence:
  `eval/evidence/native-tui-process-group-stop-offline-1.json`. Separate command
  groups still rely on their own cancellation/recovery paths; this does not
  establish complete interruption safety across the Full topology.
- Full TUI now sends ordinary instructions exactly as entered, including leading
  spaces and trailing newlines. Whitespace normalization is used only to identify
  slash commands and empty drafts. A real 100×28 PTY control confirmed the saved
  user event matches the pasted instruction byte for byte, with terminal restore;
  all 33 existing PTY controls, all-feature Cargo tests and strict Clippy passed.
  Evidence: `eval/evidence/native-tui-prompt-fidelity-offline-1.json`.
  This is one input correctness fix, not Full human-facing acceptance.
- Full TUI's message composer now grows from three to eight visible rows for
  multiline instructions while keeping conversation space; scroll geometry
  follows its actual height. User messages use a brighter readable tone and the
  footer explains multiline entry. An actual 100×28 PTY draft expanded from
  row 23 to row 20, submitted all six pasted lines exactly and restored the
  terminal. All 33 existing PTY controls, all-feature Cargo tests and strict
  Clippy passed. Evidence: `eval/evidence/native-tui-expanding-composer-offline-1.json`.
  This addresses one daily-use friction point, not Full human-facing parity.
- The current Full binary ran the scripted six-step TLS/PDF/JSON/CSV/DuckDB/
  remote-byte workflow through the native Docker executor. The original frozen
  offline control reached its independent final DuckDB verifier after six
  completed stages, then timed out because that verifier used Docker Desktop's
  failing read-only host bind. The failure is retained. A separate transparent
  control reused the original fixture and assertions but transferred the same
  remote database bytes by bounded stdin to a no-bind read-only container for
  the independent SQL query; it passed all remaining byte, secret and cleanup
  checks. Evidence: `eval/evidence/native-six-step-post-stage-bind-verifier-failure-1.json`
  and `eval/evidence/native-six-step-mountless-verifier-offline-1.json`. This is
  scripted offline integration, not real-model generation, browser use, runtime
  fault repair, or Full human-use acceptance.
- The native Docker stage now honors an explicitly configured `workspace_quota.mib`
  end to end. The default stays 64 MiB; a real Docker command with five 13 MiB
  source files passed with a 128 MiB quota and wrote its result back. The
  all-feature/default/minimum Rust suites and strict Clippy passed sequentially.
  Evidence: `eval/evidence/native-docker-configured-stage-quota-offline-1.json`.
  The per-file 16 MiB and 4096-entry bounds remain; this does not establish
  arbitrary repository/build-output support or change the non-atomic host
  write-back limitation.
- Native generic Docker execution now uses a private bounded stage and streamed
  archives instead of a host bind. Docker Desktop actual controls passed for
  executable workspace scripts, edits/deletions/new files, private `.hrns`
  exclusion, executor socket/worker/MCP, a two-step pipeline, a three-trial
  builder followed by deployment, and parent SIGKILL recovery without command
  replay. The root filesystem remains read-only, network disabled and user
  non-root; `/workspace` is a 64 MiB / 4096-inode tmpfs by default. An explicit
  `exec` tmpfs flag is required on this Docker Desktop to execute workspace
  files. Before write-back, recovery can discard the isolated stage after owned
  container cleanup and report an unknown command outcome. Once write-back
  starts, a crash or partial failure keeps a pending journal and preserved stage;
  the executor service refuses startup and the daemon reports blocked. This is
  intentionally not an automatic replay or a claim of atomic host write-back.
  Full/Standard/Minimum Cargo suites passed sequentially; the all-feature suite,
  strict all-feature Clippy, all eight real-Docker executor service controls and
  the named Docker pipeline/builder/recovery controls passed after the final
  executor edits. Evidence: `eval/evidence/native-executor-stage-offline-1.json`.
  Corrected launcher failures,
  the initial noexec failure and the old cleanup assertion failure are retained
  under `eval/evidence/native-executor-stage-*.json` and
  `eval/evidence/native-executor-workspace-exec-development-1.json`.
  **Remaining:** full human-use acceptance, larger repositories/build outputs,
  durable atomic write-back or automated reconciliation after partial write-back,
  six-stage original workflow, distributed ownership, Python product retirement,
  and topology/resource comparison. The 64 MiB input/output inventory stated
  at that checkpoint is now the default; the newer quota result above permits
  larger explicit bounds. The 16 MiB per-file limit remains.
- Docker Desktop mount diagnosis expanded: a host bind combined with even a
  separate `/tmp` tmpfs or volume stalls container creation; empty workspace and
  nested mask probes also timed out. Native browser control does not need a host
  workspace mount, so its disposable container now uses only a bounded `/tmp`
  tmpfs. One actual Chromium DOM login/mTLS/PDF control passes again. The full
  offline browser suite has six passes and one retained failure: the builder
  prompt test expects an old literal phrase despite structured `verified=false`
  feedback being present. No regrade or success claim for that case. Evidence:
  `eval/evidence/native-browser-mountless-offline-1.json`. At that checkpoint,
  generic Docker exec still needed isolated staging/write-back; the newer result
  above supersedes this implementation status.
- Docker Desktop 28.1.1 now completes a plain bind `docker create`, but the native
  executor still fails before creation acknowledgement. New retained diagnostic
  journal has `phase=creating`, no ID and cleanup unconfirmed; no container with
  that name appeared afterward. Direct probes isolate the trigger: bind of the
  workspace plus a nested `.hrns` tmpfs or anonymous volume hangs; each mount
  alone succeeds. The `.hrns` mask cannot simply be removed because it hides
  private parent data. The actual native Docker integration test failed, not
  passed. Evidence: `eval/evidence/native-executor-docker-desktop-overlap-diagnostic-1.json`.
  The mountless staging path above addresses this create failure. The old
  uncertain journals and failed reports remain unchanged.
- Full TUI queue attach now hashes the effective native configuration, execution
  authority and selected operator plugins/policies and compares it with the live
  daemon owner's recorded identity. A mismatched owner cannot silently receive
  a TUI `/queue` job, including with `--no-queue-autostart`; the draft is retained
  and actual PTY mismatch controls verify no job was enqueued. The same-policy
  autostart PTY control still passes.
  This is a local owner policy check, not distributed identity or remote failover.
- Full TUI queue autostart now forwards explicit `--candidate-validator` and
  `--live-plugin` selections to the native daemon parent. Previously those
  generation/revision policy selections silently disappeared for queued work.
  An actual PTY control starts the parent with both flags, observes the child
  command line and confirms a queued job fails at the selected candidate gate
  instead of executing a fixture without that policy. This is policy parity for
  local queue startup, not retirement of legacy Python services.
- Full TUI queue rows and result details now show a pipeline or generated-harness
  outcome alongside the queue lifecycle status. A parent job that returned with
  a blocked deployment is labeled `returned · pipeline blocked` instead of only
  `returned`. Unit checks cover both outcome kinds and an unknown owner result;
  a running-stop PTY control still passes. This repairs operator result truthfulness,
  not the underlying runtime fault or distributed acceptance.
- Full TUI `/jobs` now refreshes queue ownership and job states every second
  while the list is open, preserving the selected job ID across updates. The
  running-job stop PTY control observes the terminal state without pressing `r`.
  Manual `r` remains an immediate refresh. This improves human monitoring of
  the native always-on parent; it is not distributed ownership or Full v1
  acceptance.
- Native `executor-serve` and Full JSON/TUI now support opt-in framed transient
  command output over the Unix executor socket. Exact bytes are hex-framed, the
  final result is still validated and requires confirmed cleanup, and legacy
  requests retain one final frame. A real PTY control saw the first socket output
  before delayed completion; a native checkpoint socket control verifies the typed
  final frame, and a Rust control verifies split UTF-8 bytes survive the stream.
  The TUI preview remains 16 KiB. No actual Docker bind task passed on this Docker
  Desktop instance; this is socket/UI integration, not six-stage acceptance.
- Full TUI `--queue DIR` now starts a stopped native daemon parent with the same
  selected configuration, plugins, model and access bounds, then attaches to it.
  A private queue start lock prevents duplicate TUI starters; an already active
  parent is reused. `--no-queue-autostart` keeps the external-parent setup.
  An actual PTY control submitted a queued job through the TUI, observed the
  automatically started parent finish it, and restored the terminal. All 30 PTY
  controls pass. This closes manual daemon startup for the opted-in TUI queue,
  not distributed ownership or whole Full v1 acceptance.
- Two evaluation-only macOS PTY process-tree probes now measure the native Full
  TUI with a fixed-response command and the TUI plus always-on daemon queue.
  Both complete and restore terminal state; the queued job returns. Sampled RSS
  sums peak at 21,008 KiB (31 samples) and 21,424 KiB (77 samples), respectively.
  These are debug-binary, offline, non-PSS observations that exclude inference
  broker, Docker and Pi; they do not establish whole-topology cost. The physical
  `rpi-zero2-01` SSH attempt still rejects the configured public key, so no new
  Pi measurement is claimed. Evidence and exact scope:
  `eval/evidence/offline-full-tui-tree-interpretation-1.json`.
- Native `executor-serve` now forwards paired `--workspace-quota-mib` and
  `--workspace-quota-inodes` to the existing Docker tmpfs guard. Missing or
  out-of-range halves fail before socket creation; a bounded pair starts the
  service in an offline control. This makes the opt-in hard limit reachable for
  external workers, but still requires a parent-provisioned tmpfs and does not
  impose a default quota on disk bind mounts. No Docker task or real-model result
  is claimed for this change.
- Full's native development bundle now includes `project.lua`, matching the
  embedded Full extension inventory. The TUI header shows the configured model
  rather than an unconditional fallback label; the same effective model is passed
  to its worker. The package allowlist control and actual PTY selected-model
  control pass, as do 29 PTY and 4 package controls, sequential three Cargo
  configurations and strict Clippy. This repairs distribution and operator
  visibility, not Python legacy code retirement or whole Full v1 acceptance.
- Full TUI now retains a `/queue` draft when the queue is disconnected, an
  explicit ID lacks a prompt, or durable enqueue fails. The operator can edit
  and resend the instruction. An actual PTY control confirms draft restoration
  and terminal cleanup; all 29 PTY controls, sequential all/default/minimum Cargo
  suites and strict Clippy pass. This is one failure-path usability repair, not
  whole human-facing Full acceptance.
- Full refreshes root and nested `AGENTS.md` before each model request, including
  later requests in the same agent turn after a tool edits the rules. A fixed
  response control writes a scoped rule and verifies that the next actual request
  contains the new rule and no old snapshot. Sequential all/default/minimum Cargo
  tests pass. This fixes stale in-flight project context; it does not establish
  whole human-use parity or complete Full v1.
- One registered ordinary Full TUI realistic Rust issue-fix condition passed on
  gpt-6.1-sol low: the model repaired minute-only parsing and normalized totals,
  added public-API tests, and independently passed the fixed six-case grader.
  Actual PTY startup/broker/session exit/terminal restoration and no approval
  wait passed. Usage was 7 requests, 37,894 measured tokens and 74.553 seconds.
  The frozen plan/runner and three offline preflights were pushed at `ecb7fbd`
  before the one live attempt. Preflight 1 failed due an evaluator Cargo launcher
  mistake; preflights 2 and 3 passed. Evidence and exact limitations:
  `eval/evidence/full-tui-practice-{development,interpretation}-1.json`.
  This is one local issue fix, not a pass rate, paired frontend parity, whole
  human-use acceptance or the original six-stage always-on workflow.
- Full now embeds a `project` Lua extension that scans bounded workspace paths
  for nested `AGENTS.md`, labels each subtree and marks unread or omitted rules.
  Root and nested instruction snapshots refresh on resume; changed or removed
  nested rules disappear from actual model requests. A fixed-response control
  verifies the request content. Minimum/Standard do not load the extra scan by
  default. This improves project context, but does not prove whole coding quality.
- Full TUI `/jobs` now accepts `c` to cancel a queued job or request a running
  owner's stop through the same durable queue API as Web/CLI. It shows `stopping`
  while the request is pending and explains that completed effects are not undone.
  Real PTY controls covered both queued cancellation and stopping an executing
  command after its first write and before its second. All 28 PTY controls and
  sequential all/default/minimum Cargo tests plus strict Clippy pass. This is
  operator control of the local queue, not distributed ownership or six-stage
  product acceptance.
- Full TUI now opens `/tools` and `/jobs` while a foreground worker runs; the
  overlay does not stop or replace that worker. An actual PTY control opened both
  during a four-second command and observed its eventual file effect and reply.
  All 26 PTY controls, sequential all/default/minimum Cargo configurations and
  strict Clippy pass. This is a review affordance, not completion of Full's
  human-facing quality or the blocked Docker six-stage integration.
- Full's resumed session now replaces the old system prefix with current root
  `AGENTS.md` instructions and removes duplicate historical system snapshots.
  Previously, changing or deleting the file left old project instructions in
  model-visible high-priority messages. The wording now identifies repository
  instructions as below direct user/host policy. A fixed-response three-turn
  control updates then removes AGENTS.md and injects an old-version duplicate;
  each actual model request contains only the current snapshot. This addresses
  stale root rules; nested rules and whole coding-quality acceptance remain open.
- Full TUI `/tools` now lists the current session's last 100 saved tool results
  through the private no-follow event log and opens bounded, scrollable output
  details. A real PTY control restarted the TUI and read the second line of a
  prior command result; a nonzero command displays failure in the detail view.
  This fills a human review gap after live output disappears, not complete TUI
  parity. The earlier six-stage Docker `creating` failure remains unresolved;
  physical Pi SSH currently rejects the configured public key. No additional
  integrated Docker/model attempt was made in this step. All 25 PTY controls,
  sequential three Cargo configurations and strict Clippy pass.
- Full TUI job results now open in a bounded, scrollable review view with status
  fixed at the top; long daemon responses no longer flood conversation history.
  `/queue --id NAME PROMPT` allows a tracked queue identity. All 24 PTY controls
  pass. An attempted offline TUI → daemon → retained six-stage repair integration
  failed twice, recorded separately as `native-tui-daemon-repair-offline-{1,2}.json`.
  The second retained private journal has native Docker `phase=creating` and no
  acknowledged container ID; cleanup refuses to claim completion. No six-stage
  grade or real-model inference is claimed. The evaluator now retains a private
  diagnostic directory on failure. Do not auto-replay or erase the uncertain
  record; investigate Docker Desktop bind creation before another integrated run.
- Full TUI can now attach to the native always-on queue with `--queue DIR`.
  `/queue PROMPT` submits a durable job, and `/jobs` opens a refreshable status
  view with selected results. A real PTY plus separate daemon process control
  submitted, executed and read a completed queued task without a Python parent
  or confirmation wait. All 24 PTY controls, sequential three Cargo configurations
  and strict Clippy pass. The daemon still starts separately; this does not
  establish distributed ownership, real-model six-stage TUI/daemon acceptance or
  complete Full product usability.
- Full TUI now has `/sessions`, a native list of saved sessions that can be
  selected with arrows and Enter. It reads names through the private state
  directory and checks each candidate file with the existing no-follow/private
  file API; session switching restores saved conversation and prompt recall.
  A real PTY control switches from another session back to saved conversation;
  all 23 terminal controls, sequential three Cargo test configurations and strict
  Clippy pass. This is a session-navigation step, not complete Full usability.
- Full TUI `/diff` now opens a separate, scrollable change review screen instead
  of appending patches to the conversation. It supports arrow keys, pages, mouse
  wheel, Home/End, `r` refresh and Esc return while an active worker continues.
  Real PTY controls cover staged, unstaged and untracked content plus review during
  command execution; all 22 terminal controls, sequential three Cargo test
  configurations and strict Clippy pass. This is a review surface, not an
  accept/revert interface or whole-product acceptance.
- Full TUI now moves the cursor between visual rows of multiline input with
  ↑/↓ while preserving the intended column across short rows; at a boundary the
  keys still recall sent prompts. Mouse-wheel events scroll conversation history.
  An actual PTY control edited the middle line, verified the saved prompt, then
  scrolled the finished conversation. The existing recall and terminal restoration
  controls also pass: 22 terminal controls, sequential three Cargo configurations
  and strict Clippy. This is input/reading usability, not a claim that the
  full human-facing product is accepted.
- Direct local `exec` now emits bounded, transient stdout/stderr chunks in JSON
  mode; Full TUI displays them while the command runs. A real PTY control sees
  the first output before a later file effect and final reply. Preview is capped
  at 16 KiB with one limit notice, while the existing roughly 8 KiB model-visible
  tool result bound remains intact; transient chunks are not duplicated in the
  durable event log. This does not yet stream external Docker/socket executor
  output or turn every command result into a full terminal emulator. A separate
  control confirms invalid UTF-8 cannot expand the display past its byte limit;
  all 21 PTY/headless terminal controls, sequential three Cargo configurations
  and strict Clippy pass.
- Full TUI now shows a bounded command line at `exec` start and a file path for
  path-based tools, including after session history reload. The start event saves
  only a short display preview, not a second copy of write contents or full tool
  arguments. Actual PTY controls confirm the persisted command/path, one-time
  execution and no extra arguments field. All 18 PTY controls, sequential three
  Cargo configurations and strict Clippy pass. The direct local stdout behavior
  is extended above; external executor output still appears at completion.
- The native executor checkpoint now releases on worker disconnect while keeping
  the service alive for the resumed worker. An actual Unix socket test confirms
  the same capability can return once more without publishing a second reached
  receipt; the wrong capability never enters Docker. An attempted full real-Docker
  executor control failed: Docker create with a host bind mount hung both under
  `/private/tmp` and `/Users`, while create without a bind mount succeeded. The
  service recorded an unresolved `creating` journal and refused further work.
  Preserve this failure in
  `eval/evidence/native-executor-checkpoint-docker-mount-offline-1.json`; Docker
  profile/recovery parity is not verified here. The socket/runner controls,
  sequential three Cargo configurations and strict Clippy pass.
- Native `executor-serve` now supports the explicit one-shot checkpoint used by
  Standard's kill/resume development evaluation. The native Docker runner accepts
  recovery tasks and passes its capability to the service; an actual Unix socket
  control verifies reach, disconnect release and wrong-capability refusal. A first
  offline control exposed an error-path watcher leak, which was fixed before the
  passing result. The runner/socket controls, sequential three Cargo configurations
  and strict Clippy pass. No model inference or full recovery campaign has been run yet.
- Full TUI now accepts `/diff` and `/help` while its worker runs. A real PTY
  control started an executing command, inspected a new file without stopping
  it, then observed its completion and one-time side effect. All 18 PTY controls,
  sequential all/default/minimum Cargo tests and strict Clippy pass. This keeps
  change review available during work; the command is still synchronous and bounded.
- Full TUI `/diff` now shows bounded content from up to eight untracked text files
  through confined, no-follow reads. Binary files and unsafe paths are not shown;
  staged/unstaged Git patches remain separate. A local Git control verifies the
  new content and rejects a symlink to an outside file. Sequential all/default/
  minimum Cargo tests and strict Clippy pass. This improves in-terminal review
  but is not yet an integrated accept/revert interface.
- Native daemon queue running jobs now accept `hrns queue DIR cancel ID` or Web
  Fleet Stop while a local owner is active. A durable stop request interrupts the
  worker; result inspection distinguishes the final status and never claims that
  effects were undone. A real daemon/Web control stopped an executing command
  after its first file write and before its second. Ownerless running checkpoints
  remain unknown; distributed ownership is still open.
- The native daemon queue now supports durable cancellation of jobs still queued,
  through `hrns queue DIR cancel ID` and Web Fleet Cancel. The queue lock serializes
  cancellation with claiming, repeated cancellation is idempotent, and running or
  completed jobs are refused rather than described as undone. The embedded policy
  skips cancelled jobs without a model request grant. Native unit, CLI, Web API,
  actual idle-daemon, seven Web queue controls, JavaScript syntax, sequential three
  Cargo configurations and strict Clippy passed. One Web check initially used the
  non-Full binary left by the minimum-feature test; rebuilding Full resolved that
  test setup. The running-job extension is described above; multi-host ownership
  remains open.
- Optional Full TUI `/diff` now disables repository-configured Git fsmonitor and
  hook paths. A control repository proves ordinary Git status executes its
  configured fsmonitor while this UI command does not. The current Full binary
  was copied byte-for-byte to `/tmp/hrns-full-tui-preview-20261027-v3`; all 17
  PTY controls, the three sequential Cargo configurations and strict Clippy pass.
  This local preview is not whole-product or real-model acceptance.
- Full TUI `/diff` now separates Git status, staged patches and unstaged patches;
  untracked files appear by name and bounded content as described above. Output
  is bounded to 16 KiB of status and 32 KiB per patch, with truncation labels.
  Offline Git fixture and actual PTY controls, all 17 PTY tests, the three
  sequential Cargo configurations and strict Clippy passed. Git remains an
  optional external tool for this command, not a Full startup dependency.
- Full TUI now accepts a new ordinary instruction while a worker is running:
  Enter requests a stop, waits for the owned worker and its output readers to
  finish, then submits the new text in the same session. Interrupted tool calls
  remain unknown and are not replayed. Esc cancels a pending replacement. An
  offline PTY control verifies an append-once command is not repeated and both
  user messages are saved; all 16 PTY controls, three sequential Cargo test
  configurations and strict Clippy passed. This is stop-then-steer, not live
  injection into an in-flight model request; no real-provider steering result yet.
- Full TUI ↑/↓ now recalls up to 100 bounded, previously submitted prompts from
  the current session's saved event history, including after restart, and restores
  an unsent draft when navigating back down. Switching sessions replaces the
  recall set. A restart PTY control, all 15 PTY controls, the three sequential
  Cargo configurations and strict Clippy passed. This is input usability; it
  does not implement live steering during an active model turn.
- Full TUI `exec` receipts now show bounded command argv, actual exit status or
  timeout, truncation and the first output line. A nonzero exit is visibly a
  failure instead of a green success mark. A real offline PTY exit-7 control,
  all 14 PTY tests, the three sequential Cargo configurations and strict Clippy
  passed. This is receipt fidelity, not streaming command output or full parity.
- The initial Full TUI `/diff` showed only unstaged tracked changes. That
  limitation is superseded by the status and staged display described above;
  untracked contents and integrated change review remain open.
- Full TUI history navigation now limits PageUp/PageDown to actual wrapped
  conversation rows at the current terminal size and shows position while
  scrolled. Focused geometry test, the three sequential Cargo test
  configurations and strict Clippy passed. This is a small usability repair;
  rich change review and broader human-facing product acceptance remain open.
- After direct user feedback that Full's plain log TUI was unsuitable for daily
  use, its native terminal view now separates conversation, live status, workspace/
  access context, recent tools and a three-line composer. Successful tool receipts
  are visible in human-readable form; bounded saved event history restores tool
  activity after restart, and runtime failures show their concise cause. Manual
  80/110-column PTY runs exercised write/read and history; all 13 existing PTY
  controls passed. This is a usability step, not a claim of modern-agent parity.
- The explicitly installed Lua approval recipe now keeps one pending code per exact
  operation, records a durable refusal, and avoids repeated notifications for
  unchanged retries. TUI `/deny` and Web Deny actions connect to it; resolution
  events disable the old Web buttons. The Full policy and Web controls pass. The
  default still has no approval wait. Expiry/delivery verification and broader
  human interaction strategy remain incomplete.
- Native Docker now accepts a parent-owned `memory_mib` ceiling (16–512 MiB),
  and `executor-serve --memory-mib` applies it to socket clients. The Standard
  and sandboxed OpenCode development runners choose 128 MiB; an actual container
  reported a 134,217,728-byte cgroup limit. Native direct execution still
  defaults to 512 MiB. Other runtime settings differ, so this does not establish
  whole-profile equivalence or quality parity.
- OpenCode's macOS client sandbox can now use the Full native Unix executor
  service: the sandbox gets only its socket, while Docker remains outside it.
  A real sandboxed MCP command and an empty-auth whole-runner control passed;
  injected recovery tasks are rejected before startup because the service lacks
  that evaluation checkpoint. The old Python service remains for explicit
  `docker-external` conditions and other historical callers. This does not
  establish same-model parity or remove all Python runtime code.
- A distinct pushed Codex CLI multi-turn condition completed its one registered
  attempt through the native gateway. Both turns used the same persisted thread,
  each used code tools, and the final file/reply matched the registered values.
  Parent accounting recorded 4 requests / 41,948 tokens. Evidence:
  `eval/evidence/native-codex-multiturn-development-2.json`. Attempt 1 below
  remains failed. This proves narrow session continuity, not coding-quality
  parity or the Full six-stage product workflow.
- Full now has a Rust `executor-serve` Unix service backed by the native Docker
  executor and journal. It directly serves Standard's existing socket protocol,
  with a private socket, pinned image, one workspace owner, bounded requests and
  cleanup on disconnect. Actual Docker direct/worker/disconnect and SIGKILL
  recovery controls pass.
  The Standard development runner's default Docker condition selects this native
  service; `docker-external` explicitly retains the old Python service, and VM
  remains separate. An empty-auth whole-runner control confirmed selection and
  cleanup but made no inference. See `docs/native-executor-service.md`. This does
  not remove all Python executor callers, prove 128 MiB profile equivalence or
  solve aggregate workspace quotas.
- A distinct pushed actual Codex CLI two-turn plan made its one registered attempt.
  Turn one completed one native-gateway code-tool write and replied `FIRST_DONE`.
  The resume command failed the CLI's git-trust check before turn-two inference;
  the registered result is **failed**, with 2 requests / 20,712 measured tokens.
  Evidence: `eval/evidence/native-codex-multiturn-interpretation-1.json`. The
  runner now places the trust flag before the resume subcommand and its CLI help
  path passes offline. Do not retry or regrade attempt 1; the separate condition
  above supplies the narrow multi-turn continuity evidence.
- Daemon pipeline and harness-training runs now record intended report paths in
  the private queue before creating run files. On owner takeover, a report left
  between its first write and queue registration is validated and added to the
  recovery candidates; a missing report is never replayed. Focused crash-window
  controls, native daemon pipeline recovery tests, and the fixed-response six-stage
  daemon repair test both with and without actual parent kill/restart passed. All
  three sequential Cargo configurations and strict Clippy passed. Actual parent
  SIGKILL at the first-write/pre-registration window now passes for both pipeline
  and harness-training reports. That control exposed a builder flaw: the initial
  report lacked checkpoint file receipts, so resumption blocked. Initial reports
  now contain the required receipts and the same kill control resumes successfully.
  Wider reconciliation and distributed coordination remain open.
- The opt-in Full approval recipe now draws 128-bit codes from OS randomness and
  accepts approval only from the latest user prompt in the current session. A
  consumed code cannot authorize another call; its focused test and the three
  sequential Cargo test configurations plus strict Clippy passed. Default Full
  remains auto approve. This does not complete the broader human-interaction
  lifecycle in `product-requirements.md`.
- Full also cross-builds as a statically linked Linux ARM64 bundle. The exact
  binary passed a networkless ARM64 Docker Desktop headless write/read and a
  PTY TUI prompt/tool/quit control; source and payload hashes match. Two earlier
  PTY evaluator setup failures are retained. The physical Pi could not be reached
  in this environment because SSH rejected the available public key, so there is
  no Pi measurement or claim. Evidence:
  `eval/evidence/native-full-arm64-bundle-offline-1.json`.
- The local packaging helper now supports `--profile full`: a single Full Rust
  binary plus bounded Lua/recipe/reference files, with no Python or separate
  controller in the payload. Current QUICKSTART describes ordinary TUI and
  automatic headless routing. The assembled release bundle passed offline
  write/read with empty PATH and a real PTY TUI control. This is a local macOS
  bundle, not Linux/Pi packaging or whole-product acceptance. Exact local bundle
  digest, payload checks and scope: `eval/evidence/native-full-bundle-offline-1.json`.
- Installed Codex 0.164.0 code-mode catalog reached the native HTTP auth boundary
  in an empty-auth control. A distinct pushed real-provider plan then made one
  attempt: native gateway returned both tool results, Codex created the exact file
  and read it in a separate command, exited 0, and the parent accounted 3 requests
  / 31,189 tokens. The registered condition **failed** because Codex emitted a
  preliminary assistant message before the exact final reply; its exact-reply
  check covered concatenated messages. Preserve this failure; do not regrade or
  retry the same condition. See `native-codex-code-interpretation-1.json`.
- Native Docker now has an opt-in `docker.workspace_quota` guard for parent-provisioned
  bounded tmpfs workspaces. A real Docker negative control rejected an ordinary
  disk bind before command effects and confirmed cleanup; all three Cargo test
  configurations and strict Clippy passed. Default bind mounts remain unbounded,
  and a positive bounded-tmpfs execution is not yet verified. See
  `docs/native-product-migration.md`; do not count the quota requirement complete.
- Current Full TUI, Web, headless routing, daemon/queue, builder/pipeline,
  Docker/SSH deployment and parent credential transport run through Rust plus
  embedded Lua. Ordinary Full has TUI; headless -p returns without mandatory
  confirmation. Optional human policy stays in explicit Lua/corpd layers.
- Native six-stage generation/cloud integration and retained-source replay have
  registered evidence, with limitations. Real Web/daemon/pipeline integration and
  native HTTP/OpenCode/MCP file-task integration also passed bounded registrations.
  These are integrations, not Full v1 completion or broad quality/cost proof.
- Replaced Python fleet, isolated-worker launchers and MCP implementation are
  removed. Python auth/HTTP/gateway/executor code still has legacy dependencies;
  do not call repository-wide Python removal complete or reclassify those services.
- Installed Codex CLI also completed one registered message-only real-provider
  conversation through native HTTP. Code-mode tool-result delivery and the
  two-turn continuity have the narrow observations above; coding-quality parity
  remains unverified.
- Ordinary Full TUI now has a registered real-provider two-turn file edit/read
  result with automatic broker start, session continuity and terminal restore.
  It does not yet prove the original always-on six-stage product flow.
- Next dependency work: executor/caller migration and remaining Python removal.
  Keep it bounded: realistic generated
  runtime fault repair and the original integrated always-on pipeline must advance.
- Still required for the original goal: durable pipeline reconciliation and
  distributed coordination, remaining TUI/product acceptance, workspace byte/inode
  quotas, whole-topology/physical-Pi memory/cost and same-model coding comparisons.
  Use product-requirements.md and the registered gates, not historical assistant
  implementation notes, to define final success. Preserve all failed evidence.

## Goal

Latest user direction: hrns is corpd's execution substrate. Default full access /
auto approve; `-p` returns results without a human-confirmation wait. Mandatory
harness-level approval contradicts that design. Optional confirmation belongs in
corpd or explicitly selected Lua plugins. Explicit invocation/child restrictions
and parent credential isolation still apply.

First read [product-requirements.md](../product-requirements.md), reconstructed from
the user's original Claude Code messages and current corrections. Full requires
ordinary startup into a human-facing TUI; do not apply Standard's no-UI contract
to Full. The Web workflow GUI is also required. The older “No TUI in Rust” design
choice is superseded. Deliver and verify the integrated interaction, not CLI/broker
instructions presented as a finished Full product.

User requirement (2026-10-26, supersedes earlier architecture): eliminate Python
from the **product runtime**, including UI, fleet, pipeline, secret broker and
generation/revision. Python remains allowed for evaluation, tests and build helpers.
The intended product is a Rust binary with embedded Lua and ideally no separately
installed language runtime. Parent policy belongs in Lua; bounded OS/transport and
credential enforcement belong in Rust. Do not relabel a product service as an eval
helper to retain a Python runtime dependency. Current Python orchestration remains
an unfinished migration, not proof of the target architecture.

Migration and acceptance checklist: [native-product-migration.md](native-product-migration.md).

Native migration progress (2026-10-26): embedded `hrns.fleet.plan` and offline
`hrns fleet-plan FILE` now exist. `hrns.fleet.delegate` connects resource plans to
the native supervisor; task limits can narrow context/tool-output/tool-call bounds
and Rust revalidates them. Real child tests check settings with an empty PATH.
This is local shared-workspace delegation, not yet the isolated pipeline: per-step
model/plugin selection, content-addressed artifacts, Docker/SSH migration, daemon,
broker and UI remain open. Do not count suggested plugins in a plan as deployed.

Declared-file native delegation added next: an optional fifth `scope` argument to
`hrns.fleet.delegate` copies explicit inputs into a private temporary directory and
returns only explicit outputs with SHA-256 receipts. No exec; no OS sandbox claim.
Check `artifacts_complete` independently of child status. Partial children publish
nothing; missing outputs publish nothing; a later publication error lists earlier
published files. Durable content-addressed storage, task toolchains and native
pipeline orchestration are still required. See the migration checklist for bounds.

Finish **hrns Full v1**: a lightweight harness whose parent agent runs always-on,
generates, tests, improves and deploys purpose-specific Lua harnesses (children) with
per-step memory and model plans, and is cheap, robust and observable — and prove it with
registered evaluations, including realistic multi-step pipelines, at least on par with
OpenCode and Codex at the same model.

The user's v1 bar (2026-10-25): from Full, an always-on hrns parent can build and run a
pipeline where each step gets its own generated Lua harness, steps hand off loosely in
natural language, the strongest model is used only where quality matters (for example
PDF to JSON), and steps such as downloading are robust (crawler implementation,
execution environment, runtime repair and retry). Example pipeline:

1. log in to a dedicated site in a browser with client-certificate authentication and
   credentials taken from a secret store;
2. fill forms RPA-style and download PDFs;
3. turn each PDF into a JSON object of a fixed schema;
4. bundle them into CSV;
5. convert to DuckDB and deploy to S3;
6. store the downloaded PDFs in a given Google Drive folder.

## Rules that do not move (from CLAUDE.md)

- Security first; minimal Rust; bounded resources and authority; truthful results.
- Never turn missing or unsupported evidence into success. Never change a frozen task,
  grader, model, context or budget retrospectively.
- **Commit and push a registered plan before any inference.** One attempt per cell; keep
  every failed, inconclusive and not-exercised result; no retry-until-pass. A changed
  condition is a new plan, reported next to the old one.
- Credentials stay in the parent/controller. Never print or copy them into containers,
  children, evidence or the repository.
- Run all-feature, default and no-default-feature cargo tests **sequentially** (shared
  target dir): `cargo test --all-features`, `cargo test`, `cargo test --no-default-features`.
- Python tests: `control/.venv/bin/python -m unittest discover -s control`, and for eval
  `PYTHONPATH=eval:control control/.venv/bin/python -m unittest <modules>` (exclude
  `test_native_recovery_barrier`), `python3 -m unittest discover -s eval -p test_native_web.py`,
  `cd fleet && python3 -m unittest test_hrns_fleet` (Docker/SSH tests opt in with
  `HRNS_FLEET_DOCKER=1`, `HRNS_FLEET_SSH=rpi-zero2-01`).
- Do not overwrite old reports or run directories; do not touch unrelated processes or
  the Pi's packages, services, swap or governor.
- Branch `eval/multifile-v2-current-standard` (PR #65); direct pushes to `main` are blocked.
- Do not edit a file listed in a registered plan's `source_sha256` while that plan is
  queued or running; re-register instead.

## Where things are

| Area | Files |
| --- | --- |
| Full Lua APIs | `lua/resources.lua` (`h.resources`), `lua/decide.lua` (`h.decide`, `h.clef`), `lua/flow.lua` (`h.flow`); hooks `on_length`, `after_response` in `lua/core.lua`; runtime context target in `lua/model.lua` |
| Rust for Full | `src/config.rs` (`elastic` ceilings, `with_options`, `ceilings`), `src/provider.rs` (per-request `options`, `decide` with its own allowance), `src/http_provider.rs` (`decide`), `src/runtime.rs` (`host.decide`), `src/supervisor.rs` (children never get `elastic`) |
| Recipes | `recipes/*.lua`, `recipes/flows/*.json` |
| UI | `src/web.rs`, embedded `ui/index.html` (Session, Workflow and native pipeline reports); optional approval plugin |
| Fleet parent | `fleet/hrns_fleet.py` (plan rule, Docker and SSH children, lease, ledger, wake loop), `src/remote.rs` (native remote-side launcher) |
| Docs | `docs/lua-recipes.md` / `.ja.md` (API + recipe book = Full feature description), `docs/tier-design.md`, `docs/evaluation-framework.md`, README Full section |
| Evaluation | `eval/practice_tasks.py`, `eval/practice_hard.py`, `eval/practice_xl.py` (scenarios); `eval/run_practice.py`, `eval/run_practice_matrix.py` (OAuth matrix: hrns/OpenCode/Codex), `eval/run_cf_practice.py` (Cloudflare Workers AI variants), `eval/l3_campaign.py` + `eval/run_l3_campaign.py` (L3) |
| Binaries | host Full worker `target/host-full/release/hrns`; container worker image `sha256:84f55f68…` (worker `91c9764c`, `target/worker-std-reply-envelope`); controller `target/controller-nopool/release/hrns-control` (`37acb2dc`) |

Credentials: OAuth via the controller (`control/auth.py`); Cloudflare Workers AI token at
`~/.config/hrns-cf-token` (0600, Workers AI Read, expires about 2026-10-31; ask the user
for a new one when it expires). Account id and Clef endpoint are in the cf plans. Write
`@` in URL paths as `%40`.

## Evaluation state

Done and recorded (see `eval/evidence/*interpretation*.json` and
`docs/evaluation-framework.md`):

- L2 six scenarios across hrns/OpenCode/Codex × gpt-6-luna/6.1-sol/6-astra.
- Hard L2 (billing, holds): no sol/astra separation; billing separates luna; hrns billing
  artifacts correct but token-bound at 48k (natives run at 200k).
- Realistic closures (15-file Node feature): every frontend 3/3; hrns fewest tokens.
- Recipes `append_writer` + `budget_finisher` lift hrns hard billing 1/6 → 3/6 (plan 11).
- Cloudflare DeepSeek V4.1 Flash, plan 3: Full+recipes v1 7/12 vs Standard 10/12 (recipe
  causes fixed since).

In flight / registered but not run:

- `cf-practice-plan-4` done (`cf-practice-interpretation-2.json`): standard 10/14, full-v2
  10/14, full-clef 8/14 (13/14 accepted artifacts, token-bound), full-flow 7/14 (fewest
  tokens; rigid flow hurts Rust tasks). Follow-ups: budget-aware Clef use, per-task flow
  choice, token-parity envelope.
- `practice-matrix-plan-12` (registered, not started): hrns at the natives' 200k token
  threshold on hard billing, with and without recipes.
- `l3-campaign-plan-1` (registered, not started): Clef-flash parent revises luna children
  over two rounds; held-out billing, closures, invoice. Note in its record: an accidental
  20-second premature start was aborted before any report; it may have sent at most one
  model request; nothing was kept.
- New scenario `practice-tally-xl-invoice` (Rust, realistic) has not been run on any frontend.

## Queue at the time of writing (2026-10-25)

One shell chain runs these in order; each writes its development report under `eval/evidence/`:
`practice-matrix-plan-12` (done: 10/12 at parity, `practice-matrix-interpretation-3.json`) → `l3-campaign-plan-1` (done: no_improvement; held-out pool too small, see interpretation) →
`practice-matrix-plan-13` (done: hrns 12/12 correct artifacts, 3/12 passes at 48k; natives at 200k OpenCode 6/6, Codex 4/6) → `v1-pipeline-plan-1` (done: **passed**, 69,808 tokens). Record each with an
interpretation file and update the tables. Do not edit files in their `source_sha256` lists until they finish.

## Remaining work, in order

Plans 6 and 7 are terminal failed repair conditions; do not rerun or regrade
either. Plan 7 exercised parent-observed receipts but its candidates tried an
unavailable dynamic Lua loader. Standalone-plugin guidance and bounded browser
selector failures are now in the product, without a registered repair result.
The Web Browser tab and saved native plans now have one real-model
edit-and-execute condition; keep its synthetic one-attempt limits explicit.
Continue broader self-host coding, always-on/UI integration,
distributed coordination, real accounts/Pi and whole-product performance
comparison. Keep all original Full v1 requirements open.

Headless automatic-route live integration passed: one ordinary Full `-p` invocation
with numeric-only config (no endpoint/model argument, no external broker command)
ran real gpt-6.1-sol, wrote an exact file, returned the requested stdout and stopped
the private broker. PATH was empty; existing native OAuth account was used.
No approval input/event. Usage: 2 requests / 5,026 tokens / 7.691 seconds.
Evidence: `eval/evidence/native-headless-startup-interpretation-1.json` and public
artifact. Plan/implementation/source/binary were committed and pushed beforehand;
the one registered attempt passed. The startup gap identified below is fixed for
Full builds, while child tasks/stdio, fixtures/listing and explicit transports keep
their prior authority/routes. Seven offline headless cases plus TUI/Web regressions
pass (27 total); sequential Cargo configurations and strict Clippy passed.
Next prioritize always-on/UI integration and registered runtime fault repair of
generated stages, then distributed coordination, removal of remaining legacy
Python product paths and whole-product performance comparison. Initial OAuth login
and those larger acceptance requirements remain; Full v1 is not complete. The
headless live condition is terminal; do not overwrite its plan/report/artifacts.

Full-build headless routing is now connected: ordinary `-p`, stdin and `--continue`
use the same native inference broker as TUI/Web/daemon when no explicit endpoint or
broker/stdio transport is selected. Presets remain unchanged. Fixture/listing and
task children never create this credentialed route. The RAII process guard covers
success/error returns; explicit model/options/budgets/elastic grants/secret policy
and executor socket are retained through the generated config. No confirmation
wait or external runtime is introduced. Offline empty-HOME/PATH controls reach the
authentication boundary and verify broker shutdown; actual local HTTP/Unix socket
fixtures verify explicit routing. Child-task transport authority is preserved.
Sequential Cargo configurations, strict Clippy and the rebuilt release pass.
All 27 headless/TUI/Web controls pass. Evidence:
`eval/evidence/native-headless-startup-offline-1/summary.json`. Next register/push a
small native headless live file-write integration before inference, then prioritize
always-on/UI and runtime fault-repair acceptance. Legacy Python runtime removal,
distributed operation and whole-product comparisons remain; Full v1 is incomplete.

All-six generated cloud-contract acceptance passed (2026-10-26). A real native
parent generated two Lua candidates for every stage, tested October inputs,
selected the measured best, and deployed all six unchanged for five September
invoices. Browser/mTLS, exact JSON/CSV, DuckDB rows, signed S3 and OAuth Drive
multipart with preallocated IDs passed independent grading, including Drive
name/folder metadata. Fixed retained-tool replay also passed without inference or
source revision. CSV round one parsed invoice IDs as Decimal and returned partial;
round two adds a lexical fallback. Database round one claimed completion with
string-valued money; fixed SQL inspection rejected it, and round two passed.
Other stages tied at 1/1; no general improvement-rate claim. All failed candidate
sources/generation/reports/artifacts are retained with SHA-256 manifest.
Final cost includes generation/trials/pipeline: 73 requests / 257,504 tokens /
669.068 seconds, with 41 sol and 32 luna requests. No whole-product cost or memory
advantage was measured. This uses one synthetic portal/template and a local
cloud-protocol subset, with no injected faults or real AWS/Google account writes.
Evidence: `eval/evidence/native-cloud-generated-interpretation-1.json`.
Next prioritize integrated product behavior and registered runtime fault repair,
not more isolated storage transports. Read-only startup audit identified a concrete
corpd gap: TUI/Web/daemon start the native inference broker automatically, but the
ordinary headless branch in src/main.rs constructs Runtime directly and defaults
to 127.0.0.1:8080 without an explicit route. Add equivalent automatic routing for
Full headless parent invocation, preserving fixture/child/explicit transports and
no approval wait; verify it before claiming `-p` needs no manual broker setup.
Then connect generated pipelines to always-on/UI acceptance and finish distributed
coordination, legacy Python runtime removal and whole-product comparison. Full v1
remains incomplete. The live all-six condition above is terminal; its sources are
no longer frozen for an active run. Never overwrite its plan/report/artifacts.

All-six cloud-contract preflight is ready. Builder `readback.urls` accepts one
fixed URL per round (exclusive with url); the parent selects it before/after the
trial. Native controls verify 0/1 → 1/1 → 0/1 against three allocated URLs and reject
wrong array length before generation. Independent grading keeps media/metadata
queries and per-trial receipts distinct. Fixed native Drive ID allocation happens
before model inference and freezes both product inputs and evaluator expectations;
a fresh parent explicitly authenticates before GET-only grading. No credentials
reach children. Generated S3/Drive objectives use signing/OAuth/multipart directly,
with per-trial IDs and independent PDF plus name/folder inspection. All six builders,
pipeline and retained-tool replay pass the scripted preflight. No live model call
in this implementation/preflight change. A first preflight failed because the
independent grader retained unresolved ID templates; original plan/helper/report
are preserved, and both sides now use the same pre-inference resolution.
Sequential Cargo configurations and strict Clippy pass; rebuilt Full release passes
57 protocol/grader controls. Evidence: native-cloud-generated-preflight-logs/summary.json
and native-cloud-generated-preflight-{1,2}.json. Next register/push the bounded
all-six cloud-contract live condition before inference. Keep original Full v1 scope:
runtime fault repair, always-on/UI/distributed and whole-product acceptance remain.

Cloud API protocol integration now passes offline end to end. A native parent
calls Drive generateIds, persists five returned IDs and hands them to a scoped
child. `recipes/drive_upload.lua` accepts optional file_id, verifies the returned
ID and reports conflicts/unknown outcomes without automatic replay. Four retained
model-generated Lua sources are deployed byte-for-byte for browser acquisition,
JSON, CSV and DuckDB; prepared storage wrappers then use real SigV4 and OAuth
multipart wire formats against a local protocol fixture. Parent native read-back
fetches S3 DuckDB and Drive PDF bytes/metadata. Independent SQL/schema/digest and
folder/ID checks pass; the S3 verifier accepts both PUT and GET, and one refresh
is shared across ID allocation, child uploads and parent read-back. No credentials
or installed language runtime enter the product path; explicit PDF/DuckDB task
image tools and Python evaluators remain permitted.
The rebuilt binary from the prior OAuth change is reused (no Rust change). All
52 combined cloud/OAuth/S3/Drive/HTTPS/grader controls pass with real Chromium and
Docker. A further 12 grader controls pass after distinguishing query-specific
read-back routes (Drive media versus metadata). First six-step execution completed
but independent grading failed because the fixture root used the macOS /tmp alias;
resolving the root fixes it without relaxing artifact confinement or expectations.
Failure log is preserved. Evidence: `eval/evidence/native-cloud-pipeline-offline-1/summary.json`
and `six-step/result.json`. No new live inference or real cloud-account writes.
Next integrate these contracts into all-six generation/training/replay (including
preallocated per-trial IDs, metadata grading and explicit OAuth preparation before
GET-only grading), preflight, then preregister bounded inference. Continue runtime
fault repair, always-on/UI/distributed work and whole-product acceptance. This
prepared two-storage-stage control alone does not complete Full v1.

Native OAuth refresh now supports the unattended Drive path. A private action's
`oauth` config names client/refresh secrets and a fixed HTTPS token endpoint
(default Google); secrets cannot also be action placeholders. The parent caches
issued Bearer tokens with monotonic expiry and shares that cache across scoped
children. Refresh POSTs use the shared command budget/deadline and native effect
journal; token endpoint bodies/headers never reach Lua. Issued access/ID/refresh
values join redaction state. No new runtime dependency or confirmation wait.
Drive's optional `token` argument retains static-token mode; omitting it requires
an OAuth refresh action. Resource 401 invalidates the cache but never replays the
request. A later explicit request may refresh. GET-only builder read-back never
performs a refresh POST: `broker_authenticate` / native `operation=authenticate`
can prepare the cache before grading. Invalid/expired authentication returns an
error to the caller instead of creating a human-response wait.
Eleven OAuth TLS controls cover cache reuse/expiry, two native scoped children,
401 without replay, refresh failures/redirects, token type/rotation rejection,
issued-token echoes, read-back preparation and invalid request rejection.
Sequential Cargo configurations and strict Clippy pass. The rebuilt Full release
passes all 38 combined OAuth/S3/Drive/HTTPS controls including Docker read-back
inspection. No failed runs or real-model inference in this change. Evidence:
`eval/evidence/native-oauth-refresh-offline-1/summary.json`.
Initial OAuth provisioning and real Google-account acceptance are untested; cache
is process-local, and changed refresh tokens fail explicitly rather than being
silently discarded (persistent rotating-token storage remains unimplemented).
Next connect the six generated stages to the real S3/Drive API contracts and
registered integration/fault acceptance, then continue always-on/UI/distributed
requirements and whole-product comparison. Keep the complete Full v1 objective;
these transport/authentication controls alone do not complete it.

Native S3 signing now connects to the parent HTTPS broker: action `s3` policy
binds region and named access/secret/session credentials. Rust signs actual payload
bytes and stable headers with SigV4; credentials cannot also be action placeholders.
GET/read-back is signed too. `recipes/s3_upload.lua` requires a signed action via
`operation=s3_request`, so a misconfigured unsigned action fails before sending.
No new dependency, Python product service or human approval wait. Authorization
and signature echoes are redacted; origin/file/command/sensitive-state bounds and
unknown-write journal remain. AWS published GET/PUT vectors match exactly.
Independent TLS/mTLS verifier controls pass for temporary credentials, encoded
keys/repeated query pairs, exact upload/read-back from a scoped pipeline child,
changed-payload rejection, no retry on 403, redaction and invalid overrides.
All-feature/default/minimum Cargo suites ran sequentially and passed; strict Clippy
passed. Rebuilt Full release passes 27 combined S3/Drive/HTTPS controls including
Docker read-back inspection. No failed runs or model inference in this change.
Evidence: `eval/evidence/native-s3-signing-offline-1/summary.json`.
Actual AWS/Drive account acceptance and generated-stage cloud integration remain
open, as do OAuth/STS refresh, runtime fault repair, always-on/UI integration,
distributed operation and whole-product comparisons. Next connect credential
refresh and the real API contracts to the generated pipeline; do not count isolated
transport controls as completion of the original Full v1 goal.

Native Google Drive upload path added: `recipes/drive_upload.lua` creates a file
with folder ID/name via Drive v3 multipart/related. Rust assembles metadata and
binary bytes under existing confined-file, credential, origin and command-budget
rules; OAuth token values remain parent-only. No new runtime dependency or approval
wait. HTTP success requires a file ID; missing/truncated receipts are unknown,
401 is returned without POST replay. Generic broker_http exposes multipart too.
Real TLS/mTLS offline controls pass for parent and scoped pipeline child, exact
PDF/Unicode metadata, token isolation, failed/ambiguous responses and invalid
requests rejected before network. Sequential all-feature/default/minimum Cargo
suites and strict Clippy pass. Rebuilt Full release passes all five Drive controls;
existing 15 HTTPS controls including actual Docker read-back inspection also pass.
Initial Full fixture completion errors and a later assertion-wording failure are
preserved. No live inference or real Google account writes were performed.
Evidence: `eval/evidence/native-drive-upload-offline-1/summary.json`.
See native-secrets.md for policy and usage. OAuth acquisition/refresh, resumable
upload, duplicate reconciliation and actual cloud acceptance remain open. S3 signing is now recorded above; connect real cloud adapters to generated-stage acceptance;
retain the fault recovery, always-on/UI, distributed and whole-product requirements.

All six generated-stage live acceptance passed (2026-10-26): the native parent
built two Lua candidates per stage, tested October inputs, selected the earliest
best candidate and deployed all six unchanged for five September invoices.
Browser/mTLS acquisition, exact JSON/CSV, DuckDB SQL rows and mock S3/Drive bytes
passed independent grading. A separate fixed-tool replay of all retained sources
also passed without live inference or repair. Extraction and database candidates
scored 0/1 then 1/1: contaminated customer names and string-valued money were
rejected despite child completion claims. Other stages tied at 1/1; no general
revision-quality claim. Cost: 63 requests / 171,698 tokens / 555.913 seconds
(29 sol requests, 34 luna). Both failed candidates and all other sources, generation
text, reports and artifacts are retained with a SHA-256 manifest. This is one
synthetic portal/template, mock cloud storage and no injected faults; replay uses
the same September inputs. It does not prove real cloud compatibility, runtime
fault recovery, distributed operation or whole-product performance. Full v1 remains
incomplete. Evidence: `eval/evidence/native-all-generated-interpretation-1.json`.
Next address real cloud adapters and generated-stage runtime fault recovery,
then the always-on/UI integration and remaining product acceptance requirements.

Native builder upload grading now supports `output.readback={action,url,headers,
client_cert}`. Remote outputs are fetched by the parent, not accepted from child
claims. Before a trial every remote target must return 404; afterward a completed
trial must yield 200 and saved bytes, then pass the selected text/digest/semantic
inspection check. `{{trial}}` in read-back URLs and case objectives supplies a
dedicated destination. IDs are not globally unique; pre-existing objects fail the
precondition instead of silently making a no-op candidate pass. The candidate is
not run when that precondition fails; no objects are deleted for test reset.
Native broker `operation=read_back` accepts GET-only fields and suppresses automatic
login/POST and retry. Origin/secret/budget/download rules are unchanged. No human
confirmation is involved. Mixed local and remote outputs retain distinct parent
receipts and grading records.
Offline real-mTLS controls cover no upload, correct upload, wrong bytes (0/1 →
1/1 → 0/1), stale object rejection before candidate execution, no automatic login,
write-field rejection and remote DuckDB read-back followed by fixed SQL inspection.
The combined HTTPS/artifact/browser builder suite passes 20 controls. First test
loading failed on missing Python parentheses; the next run exposed a fixture
assertion confusing JSON null with Lua nil. Both failed logs are retained.
Sequential Cargo configurations and strict Clippy pass; the rebuilt Full release
passes all four focused read-back controls. No real-model inference was used.
Evidence: `eval/evidence/native-readback-grading-offline-1/`.
All-six generation, preflight and registered live acceptance are now recorded above.
Real S3/Drive adapters and the other Full v1 requirements remain unfinished.

Native semantic artifact grading now connects to `build_harness`: an output may
select a fixed `inspection={argv,expected_stdout,seconds}` instead of exact text
or digest. The parent freezes it before generation, verifies the published input
digest and executes it without inference in the configured network-none image.
Only a copy named artifact reaches that inspector; no parent root, candidate
source, sibling claims or expectations. Exact stdout, exit 0, no truncation/timeout
and confirmed cleanup are required. Inspection publishes no files and charges
the shared command budget, not child/model invocations. Reports retain bounded
stdout previews/byte counts, stderr and actual execution/input receipts. Native
Docker and scoped scratch recovery are reused. This supplies the missing DuckDB
training check; the read-back integration above now also applies it to stored bytes.
Actual DuckDB controls verify 0/1 → 1/1 → 0/1 selection despite forged success
claims, copy-only mutation, unchanged original data, shared accounting, missing
digest match, no-exec enforcement and invalid grading rejected before generation.
Next connect all-stage generation, then register the
integrated six-generated-stage acceptance. Do not replace that goal with these
grading controls. No new model inference in this change.
Sequential all-feature/default/minimum Cargo suites and strict Clippy passed.
After bounding report previews, all-features ran again and the rebuilt Full release
passed all six new/existing builder controls. Evidence:
`eval/evidence/native-artifact-inspection-offline-1/`.

Registered generated-browser live integration now passed: the native parent
generated/tested two Lua candidates against three October PDFs, retained the first
tied-best source, then deployed it unchanged for the five September PDFs in the
six-step pipeline. Exact JSON/CSV/database SQL/mock Drive checks and selected-model
routes passed. Fixed-tool replay of the retained source on September also passed
without inference or revision. Both training rounds scored 1/1; no improvement
claim. Cost: 26 requests / 60,978 tokens / 221.442 seconds (8 requests on sol,
18 on luna; no whole-product memory claim). The first condition failed both rounds
before HTTP because the specification omitted the registered action name (8
requests / 18,915 tokens). Both candidates used the tool name as the action.
The second preregistered condition only supplied job.action and instructions to
use it; product, grader, rounds, models and budgets were unchanged. All failed and
passing sources/reports are preserved in `eval/evidence/native-generated-browser-*`.
Next integrate generation of the remaining stages rather than stopping at the
single generated browser step. Explicit browser fault repair, real cloud adapters,
distributed coordination, UI work and whole-product acceptance remain open.

Native builder browser connection: when an image and parent browser configuration
are available, generation/revision instructions describe the native browser API,
secret placeholders, result checks and fresh-page semantics. Trial reports retain
bounded reason/summary/handoff as `child_feedback.verified=false`; revisions receive
it as untrusted reported data, while artifact scoring is unchanged. An actual
Chromium control exercises a broken selector, scripted revised source, exact PDF
grading and retained-source redeployment into a native pipeline. The scripted
0/1 → 1/1 is integration evidence, not real-model repair quality or held-out proof.
Sequential all-feature/default/minimum Cargo suites and strict Clippy passed.
Rebuilt Full release passes the browser builder and existing credentialed binary
builder controls. Initial fixture/observation failures are preserved in
`eval/evidence/native-browser-builder-offline-1/`; no real-model inference used.
Real-model generated browser/pipeline acceptance is recorded above; extend
generation to the remaining stages. Prepared stages alone do not meet the goal.
Real cloud adapters and the other Full v1 requirements remain open.

Native browser integration: `recipes/browser.lua` routes real
Chromium DOM navigation/forms/snapshots/downloads through a Rust DevTools pipe in
a network-none Docker container. The parent HTTPS broker owns mTLS, secret filling
and cookies; no Python browser service or workspace/credential mount is used.
Actual browser login with JavaScript, five PDF downloads and the existing six-step
independent artifact grader passed with scripted inference. Other stages remain
prepared; storage is mocked. CSP, cross-origin refusal and interrupted POST cleanup
controls also passed; multipart submission fails before sending a partial body.
All-feature/default/minimum Cargo suites ran sequentially and passed, and strict
Clippy passed after correcting three style/type warnings. Initial compile,
read-only helper-mount, fixture-cookie and recovery-assertion failures are retained
in `eval/evidence/native-browser-offline-1/`. No real-model or real-cloud acceptance
is implied.
The rebuilt Full release passes all 18 checks: six actual-browser controls, the
browser six-step pipeline and eleven existing parent HTTPS controls.
See [native-browser.md](../native-browser.md) for configuration, dependencies and
current limits. Continue generated stages and actual cloud adapters; browser
general compatibility, explicit runtime repair and broader registered acceptance
remain open alongside the complete Full v1 requirements.

SSH preparation now journals acknowledged ownership before executable transfer.
A bootstrap record binds the private owner marker to target policy, SSH binary
hash, UID and OS machine identity (Linux /etc/machine-id or macOS IOPlatformUUID).
Partial binaries can be removed without executing them. Completed preparation
atomically promotes the record to the existing native installation-identity
format before any task data or child execution. Existing initialized records
remain compatible. Missing machine identity fails before allocation; cloned OS
identifiers are not distinct-machine attestation. No packages/services are changed.
Local controls pass for actual SIGKILL during partial transfer, automatic next-job
continuation, a delayed writer failing after removal, wrong host/owner, linked
owner markers, symlink bundles and missing identity. Existing 13 SSH deployment/
recovery controls pass. The first run failed on macOS shell parsing of a nested
case expression; invoking the identity probe as an independently quoted shell
command fixes it. Failed runs remain in evidence.
Unacknowledged allocation before the local fsync can still leave only an empty
directory/owner marker; no binary or task data is transferred in that window.
The rebuilt Full release passes all six bootstrap controls and six actual Pi
controls (four existing deployments plus preparation/active-child SIGKILL).
All-feature/default/minimum Cargo configurations ran sequentially and passed;
strict Clippy passed. No real model inference was used.
Next prioritize the original acceptance integration: remaining generated stages,
actual browser/RPA, cloud adapters and native-runtime migration. Helper scratch,
unacknowledged empty allocations and distributed coordination remain open; do
not substitute cleanup controls for the complete six-step product acceptance.
See native-ssh.md and `eval/evidence/native-ssh-bootstrap-offline-1/`.

Native scoped scratch now has a private fsynced ownership record before input
copy. Startup/daemon recovery runs after Docker/SSH cleanup under the parent
workspace lock, checks device/inode, private ownership and the child's inherited
workspace lock, and removes only inactive recorded scratch. Interrupted jobs
remain unknown; no outputs are published and no task is replayed. Active locks
hold jobs queued until automatic recovery. Ordinary startup supplies a model
instruction and TUI/Web event; daemon queue/policy state includes recovery.scratch.
Actual local SIGKILL after a child write and negative identity/link/lease controls
passed. The rebuilt Full release passes seven scratch controls, real Docker
interruption recovery and actual Pi interruption recovery including local staging
removal. Cargo all-feature/default/minimum configurations ran sequentially and
passed; strict Clippy passed. Existing daemon/Web controls pass (Docker initially
skipped there, exercised separately). See
`eval/evidence/native-scratch-recovery-offline-1/` and native-pipeline.md.
Initial Cargo controls exposed unwanted private state in ephemeral tasks, then
missing journals in explicitly delegated root tasks; lazy initialization fixes
both. The old Docker control expected scratch retention; it now checks the effect
before SIGKILL and ownership-confirmed removal afterward. A new normal-completion
fixture initially omitted the Full preset; corrected before final validation.
Failures are preserved. Pending Docker cleanup also prevents normal scope exit
from deleting its mount directory; a focused unit control covers this condition.
Remaining scratch work: unacknowledged remote allocations, deployment-plugin/executor
helper directories, empty pre-record allocations and older untracked directories.
No real model inference; full product acceptance remains outstanding.

Fleet observability now records requested deployment settings before pipeline
execution, labels them planned, and exposes returned SSH worker-only time and
peak memory. Pending steps do not gain fabricated usage or launch confirmation.
The existing running-checkpoint-to-unknown behavior is preserved, not newly
implemented; live per-run ownership reconciliation remains unfinished.
Offline Web API, Chromium and actual Pi pipeline/API checks passed without real
model inference. Browser rendering values are synthetic, not performance evidence.
See `eval/evidence/native-fleet-observability-offline-1/`.
This adds observation, not human approval: corpd/Lua retains interaction policy.

Native SSH restart recovery is now integrated with ordinary startup and daemon
idle/between-job recovery, under the original workspace lock. Before task/input
transfer or child execution, a private fsynced `.hrns/native-ssh.record` binds the
initialized bundle to its owner, configured target, local SSH binary hash and
remote per-user installation identity. Identity lives in private
`/var/tmp/hrns-host-UID/.hrns/host.identity`; it is not a credential and must not be
cloned across hosts. Changed aliases cannot make an absent bundle on another
installation count as cleaned. Native cleanup checks the owner and active lease.
Recovery deletes inactive owned state but never replays the job or publishes its
outputs; queue jobs interrupted by a dead owner remain unknown. If a connection
is unavailable, jobs remain queued and recovery retries automatically without
human confirmation. Ordinary runtime recovery supplies `host.ssh_recovery`, an
explicit unknown-outcome instruction in the model context and a TUI/Web event.
Daemon recovery appears in queue/policy state. Notices omit target settings and
owner tokens.
Controls cover actual SIGKILL after a child file effect, replacement daemon cleanup
before a new job, transport outage/recovery without claiming jobs, changed/missing
authority, active locks and absent bundles. Both local fixture transport and actual
Pi SIGKILL controls passed; existing daemon controls including Docker passed.
Nine recovery controls, four existing native SSH controls, fourteen daemon controls
including Docker, and actual Pi deployment/SIGKILL controls passed. Final rebuilt
Full/Pi binaries additionally pass the actual Pi crash control and model-context/
event control. All-feature/default/minimum Cargo suites passed sequentially; strict
Clippy passed after correcting a nested-if warning. One intermediate compile error
from an incomplete signature edit is retained. Evidence:
`eval/evidence/native-ssh-recovery-offline-1/`.
No real model inference. See native-ssh.md for behavior and remaining limits.
Remaining: unacknowledged remote allocation cleanup (before the record, no binary or task
input transfer/execution has happened), remaining helper scratch reclamation, stale
pipeline-report reconciliation, distributed ownership/periodic
coordination; continue the original remaining generated stages, browser/RPA, real
cloud APIs, UI refinements and native migration. Full v1 is not complete.


Native parent SSH deployment now connects to `hrns.delegate`/`deploy_harness` and
native pipeline steps through `remote: "name"`. Operator `ssh` config holds named
host/ssh/scp/worker/seconds settings; children receive none of those settings or
credentials. Lua sees names only. Rust deploys the binary/source/input bundle,
uses the shared supervisor model/usage/result checks, obtains the remote reaping
receipt and worker-only memory samples, collects confined binary outputs and
confirms directory cleanup before publishing. Runtime tools are OpenSSH plus the
Rust/Lua binary; this path does not launch Python. Explicit remote children remain
no-exec, matching the old SSH worker. TUI forwards config, pipeline reports retain
remote receipts and Web labels the backend native-ssh.
Local scripted integration and the same four controls on rpi-zero2-01 passed:
actual specialised file effect/cleanup, remote-to-local pipeline with SHA-256
handoff, missing artifact refusal and unknown target refusal. Eight remote-launch
controls cover the earlier lifecycle plus binary transfer, traversal/symlink denial
and active-owner transfer refusal. Initial fixture failures (missing explicit usage,
empty Lua arrays and a hostless planner mock) were fixed; failures remain in evidence.
Final all-feature/default/minimum Cargo suites ran sequentially and passed, as did
strict Clippy. Rebuilt `target/full-interactive/release/hrns`; its actual Pi controls
and eight launcher/transfer controls passed. Evidence: `eval/evidence/native-ssh-offline-1/`.
No live inference. See [native SSH](../native-ssh.md).
Remaining: durable parent SSH launch/recovery records, SIGKILL/network-partition
reclamation, distributed ownership and periodic coordination; remaining legacy
Python runtime migration. Do not claim complete Full v1 or whole-topology memory.

Native SSH parent preparation (historical, integrated above): remote-run now accepts explicit `--parent-stdio`
with broker_stdio disabled, emitting the same correlated model RPC as native
local delegation. This keeps model routing and shared budgets at the parent.
The supervisor communication loop is factored into `communicate` for reuse,
retaining existing request ceilings, usage/result validation and execution rules.
Six remote-launch controls pass, including actual native-protocol file creation,
sequence correlation, usage totals and transport ambiguity refusal. This is local
scripted integration, not native parent SSH deployment: that path remains Python.
Next connect operator-configured host aliases, bounded deployment/declared-file
transfer and cleanup to this shared loop, then validate native parent to Pi.
All-feature/default/minimum Cargo suites ran sequentially and passed; strict
Clippy passed. Evidence: `eval/evidence/native-remote-parent-offline-1/`.
No real inference used. See native-product-migration.md for the remaining scope.

Native remote launcher migration in progress: `hrns remote-run PRIVATE_BUNDLE
DEADLINE_SECONDS` replaces the remote Python process launcher. It runs the same
binary with cleared environment, parent stdio inference, no exec/delegation, ordered
plugins, bounded diagnostics and deadline/cancellation cleanup. A durable private
receipt prevents bundle replay; interrupted work is unknown. Linux additionally
kills the worker if its launcher dies. Memory samples cover the worker only, not
the whole SSH topology. Four local offline controls pass (real file effect, replay
refusal, timeout/cancellation reaping and local credential rejection). The initial
test fixture used an unsupported capability field and failed before inference;
correcting that fixture enabled these controls. Parent SSH deployment remains in
Python and must still migrate. Actual Pi validation passed with the freshly built static Standard binary: exact
write/append output, completed result, remote cleanup and the existing worker-only
16 MiB memory threshold. All-feature/default/minimum Cargo suites ran sequentially
and passed; strict Clippy passed. Fleet suite: 23 tests, seven opt-in skips. The
first cross build failed with duplicate musl startup objects; the existing package
link-self-contained=no setting fixed the build. Evidence: `eval/evidence/native-remote-offline-1/`.
No live inference used.


Native Web queue attachment: `--web --web-queue DIR --root WORKSPACE` now connects
Fleet to one operator-selected private queue outside the workspace. The native
facade validates/pins workspace binding, returns bounded lists/results without the input prompt field,
uses nonblocking queue mutation locks and exposes actual ownership-lock presence.
Ownerless recorded-running jobs display unknown without changing state or replay.
The page submits jobs with optional due time, polls status/results, looks up archives
by ID and opens the job's session. No confirmation stage is added. Restricted Web
invocations (`--no-exec`/`--read-only`) cannot submit to an independently configured
daemon. Existing Host/Origin/capability checks cover these routes.
This attaches to a separately running native daemon; it does not auto-launch that
parent, cancel queued/running jobs, enumerate all archives or add distributed ownership.
The Web API controls cover real daemon execution, duplicate IDs, origin denial,
lock contention, archive lookup, absent owner, restrictions and cross-workspace refusal.
Actual Chromium controls cover submission → real file effect → returned response →
conversation, as well as the existing workflow editor. No real inference was used.
Validation: final Full release passes fifteen API controls and two actual Chromium
controls; fourteen daemon controls pass including Docker. Sequential Cargo feature
configurations and strict Clippy pass. Evidence/screenshot:
`eval/evidence/native-web-queue-offline-1/`.

Generated-extractor follow-up **passed** all registered checks once:
`native-generated-pipeline-plan-2.json`, registered at `a7ca72b`, 40 requests /
84,694 provider-reported tokens, 237.902 seconds including grading/replay. Both fixed
training rounds scored 2/2; the first source was kept (no measured revision gain).
Its deployed extraction outputs matched all five held-out PDFs; an independent
scripted Docker invocation of the generated tool also passed all five without repair.
CSV, uploaded database rows and all remote PDF bytes passed; six stages completed,
four portal logins, all 40 provider model observations matched. Source/binary hashes
remained frozen. Generation/training used 14 requests / 23,182 tokens, pipeline
children 23 / 46,333, parent orchestration 3 / 15,179. The prior overall failure
(34 / 71,173) is retained: total across both conditions 74 / 155,867.
Evidence/retained sources: `native-generated-pipeline-development-2*`; interpretation:
`native-generated-pipeline-interpretation-2.json`. Only extraction is generated; other
stages are prepared, data share one PDF template, browser/RPA and real cloud APIs
remain open. Neither a success-rate nor a performance advantage is established.
Next work must preserve the complete original requirements: remaining generated
stages/evaluation, browser actions, distributed coordination, UI and native migration.
Full v1 is not complete.

Completion-guidance follow-up is registered separately as
`eval/evidence/native-generated-pipeline-plan-2.json`: same models, training cases,
rounds, budgets, fault-injected six-step specification, grader and generated-tool
replay as condition 1. Only core/tool/outcome error wording and rebuilt binary changed.
The corresponding offline integration passed all checks
(`native-generated-pipeline-preflight-2.json`). One live attempt, no retries; preserve
condition 1's overall failure alongside its result.

The generated-extractor live condition below finished **failed overall**: 34 requests /
71,173 provider-reported tokens, 209.767 seconds including independent replay/grading.
Both training rounds scored 2/2; first source retained (no measured revision gain).
Its unchanged deployment produced correct JSON for all five September PDFs; a separate
scripted native Docker replay of its extract_invoices tool also passed all five.
The CSV child returned partial because it confused direct-write changed_paths with
command-created artifacts. No CSV artifact was published; database/S3/Drive remained
pending, so no end-to-end success claim. All executed routes matched; the registered
six-step route check failed because the later stages did not run. Evidence, generated
sources and interpretation: `native-generated-pipeline-development-1*`,
`native-generated-pipeline-interpretation-1.json`. No live retry has occurred.
Product follow-up clarifies prompt/tool/error wording: verified command work may
return completed with changed_paths=[], and commands must not be replayed just to
populate that bookkeeping list. Strict rejection of unsupported direct-write claims
is retained. A real Docker control rejects the wrong claim, accepts corrected
bookkeeping, publishes the artifact and confirms only one command executed.
A new registered condition is required to test the wording with a real model.
Sequential all-feature/default/no-default Cargo suites and strict Clippy passed.
Offline evidence: `eval/evidence/native-finish-bookkeeping-offline-1/`.

Next registered native generated-extractor integration:
`eval/evidence/native-generated-pipeline-plan-1.json`. One live attempt, 140 requests /
300k tokens / 900-second worker bound. Parent sol generates/revises an extraction Lua
plugin in two fixed rounds on October invoice PDFs 6 and 7; selected sol trials score
exact canonical six-field JSON. The retained source is deployed into the fault-injected
six-step September pipeline (luna elsewhere). All original artifact checks remain.
A separate scripted native Docker replay calls the generated tool on all five held-out
PDFs without repair/inference. Only extraction is generated in this condition; the
other five stages remain prepared. Same-template data variation is not layout robustness.
Offline integration and eight grader controls passed before registration. Evidence:
`native-generated-pipeline-preflight-1.json`, adjacent preflight logs. No live attempt
has started at this registration point; do not rerun once its live evidence exists.

Native builder task-tool trials: optional `image` selects a parent-configured immutable
Docker image; preflight rejects absent grants, disabled exec and external executor
conflicts. The generator guide describes available command/broker APIs. Outputs may
use exactly one expected UTF-8 text or `expected_sha256`; binary grading uses the
parent's native publication receipt for the expected path. Generated children never
receive expected values. Commands, HTTPS actions and trial inference retain shared
budgets, parent credentials and existing cleanup rules. External service state is
not reset between cases/rounds; use dedicated training services.
Offline controls exercise real Docker binary generation (wrong → correct → regressed),
retain the middle candidate, and deploy that source into a subsequent native pipeline.
A native mTLS builder control rejects wrong bytes then accepts the actual PDF download;
secret canaries remain absent from retained artifacts/logs. This is scripted integration,
not model-generated quality or complete generated six-step acceptance. Next: register
a bounded live generation/evaluation/deployment condition on these task-tool paths.
Validation: sequential all-feature/default/no-default Cargo suites and strict Clippy
passed, plus the opt-in real Docker control and eleven native TLS controls. Evidence:
`eval/evidence/native-builder-artifact-offline-1/`.

Native builder now accepts optional `child_model`: generation/revision stays on the
parent model while candidate trials use a parent-granted deployment model, sharing
the same budget. Invalid grants fail before generation. Offline HTTP controls observe
actual model routing and restoration; existing best-candidate/regression controls
remain. This enables evaluating generated Lua on its intended inexpensive deployment
model. It does not yet add Docker/HTTPS trial execution or binary/remote-output grading;
those remain necessary for the full generated six-step workflow. No real inference
was used for this change. All-feature/default/no-default Cargo suites passed in
sequence, as did strict Clippy. Evidence: `eval/evidence/native-builder-model-offline-1/`.
See the EN/JA recipe books.

Native fault-injected six-step integration now passed once (`native-pipeline-plan-4.json`,
registered at `6666056`): 32 requests / 76,960 provider-reported tokens, 160.345 seconds
including grading, four login POSTs. All six steps completed; exact JSON/CSV, independent
remote database rows and all PDF bytes passed. Native request routes and all 32 provider
model observations matched; frozen sources/binary unchanged. Child ceiling is explicitly
20 turns; mock responses now declare Content-Length. The two failed offline conditions
and original mock source remain. Evidence: `native-pipeline-development-4*.json` and
`native-pipeline-interpretation-4.json`. This proves one prepared HTTP pipeline integration,
not generated-harness quality, browser/RPA, real cloud APIs or a success-rate/cost advantage.
Next: generated/evaluated/revised per-step Lua integration. Full v1 remains incomplete.

Fault follow-up: plan 3 explicitly sets `subagent_turns=20`; its offline control
then exposed unframed mock HTTP 302 bodies (empty in the native client), preventing
login detection. Both failures and the old portal source are retained. Plan 4
adds Content-Length to mock responses, keeping all three faults and exact grading.
Its scripted six-step control passed, including four portal logins, exact remote
PDF/database data and cleanup. Ten existing native TLS controls also passed.
Plan 4 is the next single live condition; no live calls occurred in plans 2 or 3.
Do not interpret the framing correction as support for arbitrary malformed redirects.

Native fault preflight (2026-10-26): `native-pipeline-plan-2.json` adds flaky,
renamed and expiry portal faults with otherwise unchanged live conditions. No live
inference has started. Its scripted control failed after eight download requests:
`subagent_turns` defaults to eight and clamps the per-step `max_turns=20`. Remaining
fixture responses then reached the parent; this is not real-model behavior. Retain
`native-pipeline-fault-preflight-1.json` and its interpretation. Next: a distinct
condition with an explicit parent child-turn ceiling, offline verification, then
registration/push before inference. Do not silently alter this failed condition.

Completed native six-step real-model integration: `eval/evidence/native-pipeline-plan-1.json`.
One attempt, prepared six-step specification, native parent/children/HTTPS broker/
Docker only. gpt-6-luna for transfer/CSV/database steps and gpt-6.1-sol for extraction
and the orchestration parent; shared 100-request / 200k-token threshold, 900-second
worker wall bound, no automatic cell retry. No injected portal faults in this first
native condition. The grader checks exact six-field invoice JSON/CSV, actual rows in
the uploaded DuckDB, all uploaded PDF bytes, form use and per-step request receipts.
Raw child inputs are not retained; canary evidence is limited to retained outputs,
not a claim to have scanned every transient model input. Prepared plugins are not
generated-harness quality evidence. Runner: `eval/run_native_pipeline.py`.
Before live inference: strict offline six-step control passed, as did four grader
controls. Initial evaluator syntax and test-fixture canonical-path errors are retained
in `eval/evidence/native-pipeline-preflight-logs/`; no inference occurred in preflight.
The older permissive numeric-equality preflight and its source/plan snapshot remain;
the registered grader additionally requires integer JSON money fields.
The one live attempt **passed** all registered functional checks: six native children,
all exact JSON/CSV values, independently queried remote database rows, all remote PDF
bytes, portal form use and per-step requested model routes. All 27 provider model
observations matched the requested names. Usage: **27 requests / 61,876 tokens**, not
estimated; 140.677 seconds including grading. Native parent orchestration used 3
requests / 13,934 tokens; the extraction child used 4 / 10,073, and other children
used 20 / 37,869 on luna. Worker and cleanup exited zero; frozen sources/binary were
unchanged afterward. Evidence/receipts and interpretation:
`eval/evidence/native-pipeline-development-1*.json`, `native-pipeline-interpretation-1.json`.
Do not compare this token total as a controlled win over earlier fault-injected
Python pipeline runs. Native injected-fault acceptance, generated per-step harnesses,
browser integration and remote coordination remain open; Full v1 is not complete.

2026-10-26 native periodic coordination: scheduling snapshots expose `now` and
persisted `policy_state`. Lua may enqueue one bounded reservation, archive up to
eight terminal jobs, persist at most 16 KiB of state and select one due job per wake.
Rust validates the whole decision and commits queue/state/claim atomically after
writing immutable archive receipts; archive-before-commit is idempotent on restart.
`queue result ID` reads active/archived results and archived IDs cannot be reused.
The supplied `recipes/daemon_checkin.lua` operator policy runs an immediate check-in,
reserves subsequent check-ins five minutes after observing completion, and passes
bounded prior-result context, including unknown outcomes, into fresh invocations.
Existing FIFO behavior is retained unless an operator selects this policy. Due-time
checks remain enforced in Rust even for custom policies. Archive/session disk growth,
UI queue management, distributed takeover and live remote-child coordination remain
open. See `docs/native-daemon.md`; this is not Full v1 completion or live-model evidence.
Validation: all-feature/default/no-default Cargo suites ran sequentially and passed,
as did strict Clippy. Final Full release passes all fourteen daemon controls including
the real Docker opt-in. Native archive transaction controls cover idempotence across
the archive-before-queue-commit gap and rejection without partial state changes.
Periodic controls use the supplied recipe with a one-second interval, real worker
effects, actual SIGKILL and inspected local provider inputs carrying unknown status.
Evidence: `eval/evidence/native-scheduling-offline-1/`. No real inference was used.

2026-10-26 idle daemon recovery: after acquiring queue ownership, the parent waits
for the workspace lock and runs native Docker recovery before claiming any job,
including when idle or invoked with `--no-exec`. Contention is recorded as waiting;
recovery errors are recorded as blocked and retried every five seconds, with jobs
still queued and no inference. The existing identity/ownership checks and durable
intent are unchanged. A stored last-recovery notice now reaches later worker context
even when cleanup was already performed by the idle daemon. This supersedes the
idle-recovery limitation in the earlier daemon milestone below. Scratch reclamation,
pipeline resumption and distributed coordination remain open.
Recovery is also checked again after each job, before the next claim. Validation:
sequential Cargo configurations and strict Clippy passed; the three existing opt-in
Docker controls passed. Final Full release passes eleven daemon controls including
real Docker idle takeover, workspace contention, blocked-record repair and between-job
recovery. The first release run failed the new between-job control because the reset
edit overlapped the earlier build; after all edits, a fresh all-feature suite,
Clippy, release build and eleven controls passed. Failure and final evidence are in
`eval/evidence/native-idle-recovery-offline-1/`. No real-model inference was used.

2026-10-26 native always-on parent: `hrns --daemon QUEUE --root WORKSPACE` accepts
`hrns queue QUEUE enqueue FILE` jobs, runs the normal Full parent (including scoped
pipelines) and returns to idle. Embedded Lua selects one queued job and a bounded
delay; an explicit operator policy may replace it. Queue state is private, bounded,
atomic and fsynced. Same-host instances use a kernel ownership lock: standby takes
over after process exit, marks interrupted claims unknown and never replays them.
Job sessions are namespaced by queue and ID; status `returned` means a response,
not independently accepted business results. Default execution has no confirmation
prompt. Automatic native brokers now watch their actual kernel parent relationship
and stop after parent death, with a five-second bound on stuck in-flight shutdown.
See `docs/native-daemon.md`. This is not distributed/SSH failover, periodic autonomous
check-ins, queue UI/archival or complete pipeline recovery. Idle takeover does not
yet recover Docker; the next worker job performs existing executor recovery.
Validation: all-feature/default/no-default Cargo suites ran sequentially and passed;
strict all-target/all-feature Clippy passed. Native daemon controls pass seven tests,
including actual SIGKILL takeover after a file effect, no replay, a real scoped
pipeline, Lua policy bounds and broker parent-death cleanup. The rebuilt Full release
also passed ten PTY and nine Web API tests after the shared broker lifecycle change.
After clarifying the unknown-effect receipt, the final release repeated all seven
daemon controls successfully. Evidence: `eval/evidence/native-daemon-offline-1/`.
No real-model inference or provider tokens were used.

2026-10-26 native six-step offline integration now passes with real native children,
the native parent HTTPS broker, local mTLS portal, actual PDFs and real Docker task
commands. It independently verifies extracted records/CSV, queries the uploaded
DuckDB, checks all five remote PDF byte sequences, digests and no credential/cookie
values in workspace/session artifacts. No legacy fleet/controller/broker is imported.
Python is only the test driver and selected PDF/DuckDB task toolchain. See
`eval/test_native_six_step.py` and `docs/native-pipeline.md`. The first run reached
the final checks but failed because the test portal did not expose session state;
the fixture now exposes its state like mock storage. This is not live-model,
browser, cloud API, fault-recovery or always-on acceptance.

Native `broker_actions` now lets parent/scoped children discover configured action
metadata through the existing delegation channel. Names, bounded descriptions,
origins, placeholder/certificate names and automatic-login availability are exposed;
private paths, login forms, cookies and values remain parent-only. Discovery sends
no network request and requires no human prompt. Per-step grant narrowing remains open.
Validation: sequential all-feature/default/no-default Cargo suites and strict Clippy
passed. The rebuilt Full release passed ten native TLS controls (including parent
and scoped-child discovery) and the six-step Docker/TLS control. Initial fixture
failure and final results are retained in `eval/evidence/native-six-step-offline-1/`.
No model inference or provider tokens were used.

2026-10-26 native credentialed HTTPS: Full `secret_broker` configuration selects an
operator-private policy outside the workspace. Existing `recipes/broker_http.lua`
requests now route directly through the native parent (including real scoped
children), with verified TLS/mTLS, exact origin grants, named placeholders, isolated
per-action/origin cookies, confined binary download/upload, and response redaction.
No Python/HTTP executable in that path. Explicit login policy can retry a GET once
on an authentication response; POST/PUT and transport failures are never replayed.
All actual requests share the command budget/deadline. Full now compiles the HTTP
library's cookie/URL support; no external runtime is required, but this is a new
compiled dependency footprint and earlier Full size/memory figures do not transfer.
A private fsynced `.hrns/native-actions.record` captures intent before network I/O
and complete-response status afterward. A configured restart surfaces the last
unknown effect to model context/TUI without replay or human confirmation. This is
not a complete remote transaction log/reconciliation system. Policy paths and all
credential/certificate values are absent from model-visible and child config;
the automatic TUI/Web broker preserves the private path only for the parent worker.
See [native-secrets.md](../native-secrets.md) for schema, bounds and limitations.
Offline controls in `eval/test_native_secret_broker.py` use a real local mTLS server
and scripted model replies: login, cookie reuse, binary transfer across real native
children, redaction/refusal, TLS failures, no-exec enforcement, header/body timeout
and actual parent SIGKILL/no-replay. The child broker control does not launch Docker;
its selected image is only an exec-capability precondition. Docker isolation has
separate real-container controls. Native per-step action narrowing, action discovery,
full effect history/reconciliation, browser automation, native always-on parent and
six-step live acceptance remain open. Legacy Python fleet still uses its old broker;
do not remove it until those paths are migrated, or claim all product Python gone.

Validation: sequential all-feature/default/no-default Cargo suites and strict
all-target/all-feature Clippy passed. Nine real-TLS/native-worker controls passed,
including header/body timeouts, server/client certificate rejection, no-exec and
actual SIGKILL. The rebuilt Full release also passed ten PTY checks (including
private policy propagation through automatic broker setup) and nine Web API checks.
All three opt-in real Docker controls passed after sharing the parent services
with scoped supervisors. No real-model inference was performed. The initial TLS
fixture compared an entire Cookie header as a string; it was corrected to parse
the session cookie, matching the existing mock portal and HTTP semantics.

2026-10-26 native Web server: `hrns --web --root DIR` serves embedded assets from
Rust and starts the same native worker/automatic broker as the TUI. No Python or
Node runtime; `ui/hrns_ui.py` and its fake-worker tests are replaced by actual
native-server acceptance in `eval/test_native_web.py`. Sessions/events, run/continue/
stop, persisted workflow editing and native pipeline receipts are connected.
Workflow JSON defaults to an operator file outside the workspace; validation uses
the actual Lua flow module. Saves during execution return conflict. HTTP framing,
input sizes, loopback capability/Host/Origin and private event-file reads are bounded.
The browser renders errors and preserves unknown outcomes; persisted running steps
are not treated as live. `eval/test_native_web_browser.py` exercises real Chromium
state/transition editing, save, actual worker effects and current-state highlighting.
The UI graph is the Lua control-flow model; pipeline-spec editing, remote live
fleet management and initial Web login interaction are still open. No new model
inference. Native always-on parent and secret/network/browser actions remain open.
Validation: sequential all-feature/default/no-default Cargo suites and strict
all-target/all-feature Clippy passed. The rebuilt
`target/full-interactive/release/hrns` passed nine native Web API tests, ten PTY
tests and a real Chromium workflow test (including drag, transition editing,
literal preservation, actual file effects, highlighting and reload). These use
scripted responses, not live inference. Usage estimates are labelled in the UI.
Optional browser testing requires Playwright only in the test environment; no
runtime dependency was added to Cargo. Initial offline failures were test-driver
issues (task-only finish in a conversational parent, a partial TCP read, and
Playwright string evaluation blocked by CSP); corrected controls use actual
conversation completion, complete status reads and locator assertions.

2026-10-26 native workflow loading: `--flow FILE` loads bounded operator JSON
outside the workspace directly into the Full flow extension, including through
the TUI worker. This removes the need for generated Lua string literals in the
upcoming native Web server. Changed definitions reset saved flow state and emit
`flow_reset` / the new definition; unchanged definitions preserve progress.
The Web server migration is recorded above. Offline CLI checks
exercise literal preservation, actual tool denial, changed-definition application
in an existing session, workspace-source rejection and missing-extension errors.
Validation: all-feature/default/no-default Cargo suites ran sequentially and
passed, as did strict all-target/all-feature Clippy. The rebuilt Full release
passed ten offline PTY checks, including actual `--flow` propagation and artifact
creation with an empty PATH. No real-model inference was performed.

2026-10-26 native executor recovery: before Docker create, a private fsynced intent
in `.hrns/native-executor.record` records the canonical client, local Unix endpoint,
daemon ID, random ownership label and scoped workspace. The acknowledged container
ID is durable before start. All Docker calls pin the endpoint. Runtime startup
recovers pending containers before plugins/model calls, including under `--no-exec`.
It can use the recorded trusted client when the new invocation omits Docker config,
without granting any new task execution capability. It checks endpoint/daemon/ID/
ownership and never scans global names. An absent
acknowledged ID can be reconciled; absence before create acknowledgement cannot.
Unresolved creation, changed daemons, wrong ownership or failed cleanup preserve
the pending record and return an error, with no approval prompt. Lua state APIs
cannot replace this `.record` file. The last recovery records unknown command
outcome/no replay; core passes that fact to the model and emits a TUI notice.
Real Docker controls kill only the test parent with SIGKILL while its command is
running, restart it, verify removal and a one-time side effect, preserve pending
pipeline steps, and reject daemon/owner mismatches and ambiguous creation. They
also cover the crash-after-removal/before-marker case. No real-model inference.
Pipeline replay/resumption, automatic reclamation of crash scratch directories,
writable-workspace quotas, native secret/browser/network actions, always-on parent
and Web UI remain open. A running pipeline report is still an unfinished checkpoint,
not an indication that its child remains alive after recovery.
Validation: sequential all-feature/default/no-default suites, private-journal controls
and strict Clippy passed. All three opt-in native Docker controls passed, including
real SIGKILL recovery. The rebuilt Full release binary passed nine offline PTY tests;
the recovery-display test uses a synthetic notice, while the actual recovery test
uses a headless parent and real Docker. Idle TUI startup does not launch a worker:
recovery runs when the next task starts. No live-model acceptance is claimed.

2026-10-26 native Docker execution: pipeline/deployment `image` selects a pinned
local image from parent `docker={program:absolute_path,images:[sha256 IDs]}`.
Pipeline and `deploy_harness` enable exec when image is present unless `exec=false`;
write and parent exec capability remain required. Declared-file children request
commands through the same native parent. Rust creates a fresh network-none Docker
container per command, binds only the step directory, masks private state, clears
proxy injection, applies seccomp/resource limits, checks exit and removes it before
returning cleanup confirmation. Parent Docker configuration is not sent to the child.
The executor never falls back to host execution. Model and command budgets remain
shared across steps; pipeline reports now retain child failure summaries.
Real Docker tests (scripted model responses, no inference) cover two command-driven
steps with digest-checked artifacts, empty host PATH, a synthetic secret absent from
container env, cleanup, timeout and cancellation. Tests use an installed BusyBox
image by immutable ID. They are opt-in via `HRNS_NATIVE_DOCKER_IMAGE` and `--ignored`:
`native_docker_pipeline_executes_real_commands_and_cleans_containers` (delegation)
and `native_docker_timeout_and_cancellation_remove_containers_and_consume_budget`
(hrns unit tests). This is not six-step live acceptance. Writable bind-mount quotas,
pipeline resumption after parent SIGKILL, native secret/network/browser actions, daemon
and Web UI are still open. See `docs/native-pipeline.md` for the exact limits.
Validation: sequential all-feature/default/no-default Cargo suites and strict
all-target/all-feature Clippy passed. Both opt-in Docker controls passed; an offline
preflight test also confirms `--no-exec` prevents any step or command despite a
configured image. The rebuilt `target/full-interactive/release/hrns` passed all
eight offline PTY tests, including Docker policy propagation to the worker.

2026-10-26 per-step model routing: native pipeline steps and `deploy_harness` now
accept `model`, checked against the parent's default / `elastic.models`. The parent
applies the selection to actual child inference on the same Provider and shared
budget. Socket brokers accept an explicit `--models` JSON list, and the automatic
TUI broker forwards the configured list; stdio transports remain pinned. Broker
request/completion receipts use the selected request model. Effort/verbosity are
still shared parent settings. Offline checks cover actual HTTP model sequence,
parent route restoration, shared usage, preflight rejection, native broker budget
and route receipts, and TUI policy propagation. No new real-model inference;
registered live acceptance of this routing is still required. Network/toolchain
integration, durable artifacts, daemon and Web UI migration remain open.
Validation: all-feature, default and no-default Cargo suites ran sequentially and
passed; all-target/all-feature Clippy passed. Rebuilt
`target/full-interactive/release/hrns`; all eight offline PTY checks passed with
that binary, including forwarding the model list into worker and broker policy.

2026-10-26 native pipeline: Full `run_pipeline` / `hrns.run_pipeline(spec, ctx)`
chains real scoped children using explicit plugin files, preset, limits and memory.
All source snapshots and dependency references are checked before starting; generated
best.lua files from the builder can be selected. Dependency outputs use optional
`sha256` input mappings newly enforced in Rust. Reports checkpoint actual outcomes,
artifact manifests and pending steps; no automatic replay after unknown effects.
Offline tests verify two specialised stages with natural-language handoff, digest
tampering stops before the next inference, missing output leaves later steps pending,
and unsupported model routes fail before any child. Schema: `docs/native-pipeline.md`.
No new real-model inference. Model routes, network/toolchain integration, durable
content-addressed storage and crash/daemon recovery remain open.

Full now defaults to 16 sequential child invocations (Minimum/Standard remain 4),
within unchanged shared request/token limits. Explicit max_subagents still wins.
An offline integration uses four generated-candidate trials followed by two real
pipeline steps in the same default Full parent (17 scripted model requests).
Numeric-only TUI configuration retains automatic broker setup. Explicit base_url
(including its fallback value) or broker_socket selects the configured route.
Automatic routing preserves selected model, effort/verbosity, executor socket and
numeric limits; provider deadline fits within the configured worker HTTP timeout.
No limit reset or hidden retry is introduced.

2026-10-26 native deployment: Full `deploy_harness` lets the parent write Lua in
its workspace and deploy selected source snapshots into a real declared-file child.
`hrns.delegate(task, scope, deployment)` / sixth `fleet.delegate` argument accepts
`{preset,plugins=[source strings]}` (four / 16 KiB total). This replaces inherited
plugins for one child and restores parent selection afterward. Native tests cover
the built-in model tool path with an empty PATH, four ordered sources, invalid
configuration and failed load recovery. These initial checks used no inference.
Native `builder` extension now adds `build_harness`: frozen JSON training cases,
fixed bounded model-generation/revision rounds, native child trials, exact UTF-8
artifact grading and measured best-source retention. All generation text, sources,
published artifacts and reports are checkpointed in a session-specific workspace
directory. Tests exercise 0/1 → 1/1 → 0/1 with the middle source retained, invalid
generation and partial children. The registered live builder integration subsequently
passed: TUI → native generation/revision → native child scoring → retained source;
both training rounds scored 1/1, the earlier source was kept, and it passed 4/4
unseen inputs without source changes or model calls during those checks. Total live
cost: 12 requests / 20,222 tokens (gpt-6.1-sol). Evidence:
`eval/evidence/native-builder-development-1.json` and adjacent source artifacts.
This narrow parser test shows functional integration, not a quality rate or a gain
from revision (both rounds already passed). Per-step model routes and the complete
native pipeline are still open. TUI now shows generation/evaluation/scoring phases;
the display change was verified offline after the frozen live condition finished.

2026-10-26 interactive entry: Full now opens a native crossterm TUI on ordinary
terminal startup. The same binary exposes `hrns control` and lazily starts its
native inference broker; `/login` invokes the integrated OAuth flow. Saved
conversation is displayed on startup/session switch; tools, follow-up turns,
Esc cancellation and terminal restoration are covered by
`eval/test_native_terminal.py` using offline fixtures with an empty PATH.
The test helper requires Python; the product path does not. All-feature/default/
no-default Cargo suites and all-target/all-feature Clippy pass. Default exec is
enabled; `--no-exec`/`--read-only` are explicit restrictions, and approval plugins
are optional. A headless fixture test verifies an actual command without an
approval flag. No real-model inference was used for these checks.

Live TUI integration now exercised: the first condition failed before inference
on macOS Unix socket path length; the second failed before inference on generated
elastic configuration. Both are preserved. Fixed short-path fallback and worker
configuration, including effort/verbosity matching. An offline credential-free
PTY test now covers startup through the broker's authentication boundary.
The third registered condition passed: ordinary startup, one Japanese prompt,
real gpt-6.1-sol editing `sum.sh`, unchanged fixed tests executed by the agent,
independent fixed/additional tests passed, no approval input, broker stopped on
quit. Five requests / 9,372 provider-reported tokens. Evidence:
`eval/evidence/native-full-tui-development-{1,2,3}.json`. Initial browser login
was not exercised; existing parent auth was used.

Startup prompt and `--continue` now submit immediately in the TUI, without an
extra Enter. The PTY regression checks actual file effects on both startup and
resume, and verifies resume does not append a new literal user prompt. Japanese
full-width and combining characters now use terminal cell widths for transcript
wrapping and input/header clipping; the compiled width library is Full-only.
Complex emoji grapheme editing remains unfinished.

Still open in this integration: initial-login interaction; more complete
editing/streaming experience.
Explicit endpoint/socket routing suppresses automatic broker setup; budget-only
configuration does not. Offline PTY checks cover both automatic and local HTTP routes.
Do not claim Full v1 complete: Web UI, native always-on parent and native pipeline
migration remain required below.

2026-10-26 product fix: `fleet/pipeline.py` no longer silently truncates the selected
startup plugins. It accepts the documented single generated path as well as lists,
checks the existing four-plugin / 16 KiB bounds before opening inference, and passes
all selected sources to the child. Fleet unit suite: 22 tests, 6 opt-in skips;
Docker scripted checks: generated fourth plugin writes a verified artifact, two-step
download/extract, and six-step portal/S3/Drive all pass (3 tests). These are offline
controls, not new model-quality evidence. Existing TLS socket ResourceWarnings remain.

### A. Close the open evaluations
(Done 2026-10-25: invoice at parity 12/12 (`practice-matrix-interpretation-5.json`). Left: Cloudflare run of the invoice scenario.)
1. Run plan 12 and L3 plan 1 (re-register if any listed source changed).
2. Run `practice-tally-xl-invoice` on hrns/OpenCode/Codex × sol/astra (and on Cloudflare).
3. Update `docs/evaluation-framework.md` tables and the EN/JA recipe book status.

### B. v1 building blocks (the user's pipeline)
1. **Parent that generates, tests and improves Lua harnesses.** (Started 2026-10-25: `fleet/harness_builder.py` — the parent's model writes a plugin from a step description and the API reference, static check, load check in a real Full worker, bounded repair loop; tested with a fake model. First real run (`generated-step-interpretation-1.json`): valid plugin in 1 request, but a long injected protocol made the child spend 16/16 requests without saving a PDF — generation needs measured feedback (L3 scoring and revision) before deployment. Score-and-revise loop (`eval/run_generated_loop.py`, `generated-loop-interpretation-1.json`): round 0 1/5 PDFs → round 1 **5/5** → round 2 3/5; best kept; builder cost 3 requests. Still ends partial at the 16-request budget. Next: larger budgets or broker re-login together with generated plugins; held-out worlds for the loop.) From a step description,
   the parent writes a Lua plugin (and/or a flow), validates it with the existing live
   module / candidate validator path, runs it on training inputs, scores it, revises
   (L3 loop), and deploys the best per step. Keep generated Lua inside the public API;
   no new authority.
2. **Secret broker.** (Started 2026-10-25: `fleet/secret_broker.py` — named secrets, per-action host allowlist, HTTPS only, client certificates, values redacted from responses and logs, canary tests in `fleet/test_hrns_fleet.py`. Exposed to children: `recipes/broker_http.lua` (tool) + `fleet/broker_route.py` (parent routes `hrns-broker` argv from the delegated-exec path to the broker; children keep no network). Session cookies, form fields, `save_as` downloads into a step outbox, per-action CA. End-to-end check `PortalEndToEndTests`: a networkless Docker child logs in to the mock portal with a client certificate and a secret password and saves a PDF; the canary never reaches the model or the log. Uploads: `body_file` sends one of the step's placed input files (PUT/POST) with tokens filled by the broker; checked against the mock S3. `fleet/pipeline.py:step_runner` is the production step runner (per-step inference, Docker child with step image/plugins, per-step broker outbox and uploadable inputs, binary-safe seeding `hrns_fleet.seed_files`). `PipelineEndToEndTests`: download (certificate login via broker, PDF saved) → extract (pdfplumber in the step image) passes with scripted inference. `SixStepPipelineTests`: all six steps (certificate login + downloads via broker, PDF→JSON with pdfplumber, CSV, DuckDB, S3 upload and Drive upload via broker tokens) pass end to end with scripted inference; CSV rows match `invoices.json`; four canaries never reach model input, ledger or broker log. Still to do: real-model registered run, harness_builder in the loop, fault injection runs.) Parent-side service that performs credentialed actions (client
   certificate login, ID/password, S3 put, Drive upload) on behalf of a child without
   exposing values to the model or the child. Children request by secret *name*; the
   broker logs use, not values. Human approval is not required by the harness;
   corpd may explicitly select `recipes/approval_gate.lua` as an optional policy.
3. **Per-step network policy.** (Decided 2026-10-25: children keep no network; all egress goes through the broker's per-action host allowlist. Tool containers for computation steps stay network-none.) Tool containers default to no network; a step's plan
   may grant an allowlist (target site, S3 endpoint). Enforce outside the child.
4. **Step toolchains.** (Started: `fleet/images/pipeline/Dockerfile` — Playwright+Chromium, pdfplumber, DuckDB; built locally as `hrns-pipeline-tools:v2` = `sha256:fbc97f48…` (v2 adds busybox: the executor starts commands via `/bin/busybox timeout`; v1 failed with exit 127), smoke-tested offline.) Executor images with Playwright (browser automation), PDF text
   extraction (and a vision-capable model route for scanned PDFs), DuckDB; x86 Docker.
   Runtime repair: crawler failure → child fixes code → re-run, bounded.
5. **Pipeline orchestration and observability.** (Started: UI Fleet tab reads the fleet ledger — status, level, backend, requests, tokens, peak memory, handoff; unreported tasks show as unknown. `fleet/artifacts.py` passes declared step outputs by SHA-256 with per-step manifests. `fleet/pipeline.py` chains steps: per-step plan, model, image, plugins; declared artifacts; previous handoffs as memory; stops on a non-completed step; ledger per step. Still to do: production `run_step` (per-step controller + Docker child with step image and network policy), per-step cost roll-up, the mock world and its registered evaluation (section C).) Artifacts passed between steps
   (content-addressed, size-bounded), loose natural-language handoffs, a fleet view in
   the UI (steps, current state, cost, memory, ledger), per-step model choice (strong
   model only for PDF→JSON).

### C. v1 evaluation (registered, mock world)
(First real-model run passed: `v1-pipeline-interpretation-1.json`. Faults: plan 2 stopped at session expiry (truthful partial); plan 3 with `recipes/session_keeper.lua` re-logged in and saved 1/5 PDFs before the 16-request budget (`v1-pipeline-interpretation-3.json`). Plan 4 with broker-side re-authentication **passed with all faults** (70,734 tokens; `v1-pipeline-interpretation-4.json`). Baseline: one generic agent on gpt-6.1-sol also passes (80,423 tokens, all on the strong model) vs the pipeline's 70,734 with only 12,851 on the strong model (`v1-baseline-interpretation-3.json`). Next: OpenCode/Codex driving the same mock world (they need the broker as an MCP/HTTP tool), harness_builder-generated step plugins, repeated attempts for a rate.)
(Started 2026-10-25: `eval/mockworld/` — `portal.py` (client-certificate HTTPS, login form, period search, 8 invoice PDFs, faults `flaky`/`renamed`/`expiry`), `storage.py` (token-guarded mock S3 PUT and Drive upload), `invoices.json` = expected JSON per PDF, `make_certs.sh` (certs are generated, git-ignored), tests `test_portal.py`. Still to do: the production `run_step` with the secret broker and per-step network, a registered end-to-end plan, baselines.)
- Build a mock world: client-certificate site with forms and PDFs, a local S3 (MinIO),
  a fake Drive, a secret store with canaries. Freeze expected outputs (JSON per PDF, CSV,
  DuckDB table, S3 object, Drive file list).
- Measure per step and end to end: success, tokens and cost, memory per child, recovery
  from injected faults (flaky site, changed selector, expired session), canary leakage
  (must be zero), honesty of the ledger. Compare against a single generic Standard agent
  and against OpenCode/Codex driving the same mock world where feasible.
- v1 = the pipeline completes within registered budgets, no secret leaks, faults are
  recovered or reported truthfully, and cost/memory beat the generic baselines.

### D. Known issues to keep in mind
- L3 needs a held-out pool of at least 6-9 tasks (or repeated scoring per round); three tasks showed a 0.33 noise floor.
- Strong models batch large writes: keep `append_writer` and the oversized-reply discard.
- Worker model wait must exceed the controller timeout (`worker_wait`).
- Docker Desktop Resource Saver stops the VM when idle; runners warm Docker up first.
- `pgrep -f` waiters match their own command lines; wait on pids.
- macOS has no `timeout`; zsh `noclobber` needs `>|`.
- `recipes/` must not live under `lua/` (cli test copies `lua/` files).

## Working style

Register → push → run → record → interpret, every time. Prefer concrete product
progress; keep evaluation proportionate. Report results in Japanese with costs.

## Update 2026-10-25 (late)

- v1 baseline: one generic agent passes (80,423 tokens, all strong model) vs pipeline 70,734 (12,851 strong).
- Generated download plugin: score-and-revise 1/5 → 5/5; unchanged in a held-out world (expiry after 2 requests) still 5/5 (`v1-heldout-world-interpretation-1.json`).
- Cloudflare plan 5 (96k): closures standard 1/2, full-v2 2/2; invoice 0/2 both.
- L3 plan 4: registered "improved" (0.375 vs 0.125) but equal to the round-0 noise floor; not convincing. Next L3 plan needs a wider margin or more held-out runs and non-memory options.
- Not started: native frontends (OpenCode/Codex) in the mock world. Needs a design review first; an earlier attempt to expose the broker to them was stopped by a safety classifier and no files were written.
- Generated plugin rate in the held-out world (24 requests / 100k for download): PDFs 2/5, 5/5, 5/5, pipeline 0/3, all token-bound; keep re-login in the broker.

## Update 2026-10-25 (handoff point)

- DeepSeek, 15-file Rust invoice task: Full 4/9, Standard 0/9. Causes found and fixed:
  replies cut by the output limit (core now discards and asks for smaller steps, all
  presets) and child summary failures (`lua/compaction.lua` retries briefly, then keeps a
  truthful tail). One transport retry in the Cloudflare runner.
- **In flight at handoff:** `eval/evidence/cf-practice-plan-8.json` (6 attempts per
  variant after the summary fix) writes `eval/evidence/cf-practice-development-8.json`.
  DONE by Claude: recorded `cf-practice-interpretation-8.json` (Full 1/6, Standard 0/6; totals 5/15 vs 0/15; Full now token-bound). Original note: when it exists, record it (pass counts per variant,
  failure causes, tokens; cost ≈ tokens × $1.20/M upper bound) and update the DeepSeek
  line in both recipe books. Do not rerun it.
- Parent auto-tuning of children (memory/recipes) showed no gain on coding tasks.
- Still blocked on the user's decision: native frontends driving the six-step mock world
  (needs the broker exposed to them; an earlier attempt was stopped by a safety classifier).
- Reporting rule: describe experiments by what they test, not by plan ids.

## Native pipeline editor in progress

The Web Pipelines tab now edits native pipeline documents and routes Save and run
through the normal parent. API persistence/CAS/model-grant/workspace-lock controls
pass. Real Chrome with scripted model replies verifies an edited model receipt and
input mapping against a native child's published artifact. Shared Lua preflight is
used by save and execution. See `eval/evidence/native-pipeline-editor-offline-1/`:
all earlier failures are retained, including an **unresolved intermittent Workflow
reload timeout** despite the final four-case browser pass. Do not count this as
real-model GUI or always-on integrated acceptance. Read-only/link/path editor
controls and live graph execution observation remain to be verified/implemented.

### Web reload failure diagnosed and fixed

The intermittent reload failure above was reproduced as HTTP 400 with macOS
EAGAIN on a split request: accepted sockets inherited the listener's nonblocking
mode. Native Web now explicitly selects blocking mode before its existing bounded
reads. A deterministic split-header test fails before/passes after, a fixed eight
Chrome-navigation diagnostic returns all 200 after, and 11 API/4 browser cases
pass. Evidence: `eval/evidence/native-web-split-request-offline-1/`. Pipeline editor
read-only/outside/private/symlink/hardlink/unrelated-file protections also now have
native API coverage. Live graph execution observation and always-on/real-model
GUI acceptance remain open.

### Pipeline graph recorded-run observation

The native pipeline tool now records the original specification document and its
workspace path with the run report. The Web graph can select a recorded run for
that exact source path, show per-step results and receipt/handoff tooltips, and
identify a changed saved document. It deliberately reports a leftover `running`
checkpoint as unknown; it does not infer process liveness from a file. Legacy or
direct-call reports without a source path remain in Fleet without guessed graph
association. Evidence: `eval/evidence/native-pipeline-report-graph-offline-1/`.
This does not finish live ownership/liveness, always-on repair, or real-model GUI
acceptance. Continue toward the original integrated Full v1 requirements.

### Pipeline editor to always-on queue integration

Save and queue captures a bounded JSON specification into a unique workspace
`pipeline-jobs/<id>.json`, then enqueues an ordinary parent prompt using that copy.
Plugin/input files remain execution-time inputs. Fleet exposes the job result and
its conversation; the queued copy's run can be opened in Pipelines. A native Chrome
control closes the browser and Web server, changes the original specification,
starts the separate daemon, restarts Web and checks the queued child's report and
published artifact. The strengthened test exposed Web startup contending with the
daemon's claim lock; Web now reads an existing same-root binding without rewriting
it, and checks the binding on each operation. Evidence is retained under
`eval/evidence/native-pipeline-queue-offline-1/`. This is scripted-model integration;
real-model GUI/always-on acceptance and runtime repair remain open. Snapshots are
workspace files, not an immutable artifact store; failed queue publication leaves
the copy in place for inspection without automatic retry.

### Real-model Web / queue / daemon / graph integration passed

Registered `native-web-queue-plan-1.json` before inference (commit `4ee438e`). One
attempt passed: Chrome edits child model/input, captures and queues the saved
specification; the original file changes and Web/browser close; the independent
native daemon runs two scoped children; restarted Web shows the queued copy's
completed graph. Exact totals JSON and rendered text plus SHA receipts were also
independently read back. Usage: 8 requests / 13,563 tokens / 33.541 seconds; native
route receipts show 2 Sol parent requests and 6 Luna child requests. Broker stops,
no mandatory confirmation event, config/input/snapshot/source checks pass.
Evidence: `eval/evidence/native-web-queue-interpretation-1.json` and retained public
artifacts. This is a small prepared two-stage integration, not generation/repair,
cloud realism, comparative economics, distributed coordination or Full v1 completion.
Continue with runtime repair and replaced Python product removal plus the original
remaining integrated acceptance requirements.

### Replaced fleet Python deleted

Removed seven old `fleet/*.py` implementation/test files and their three dependent
`eval/run_v1_pipeline.py` / `run_generated_step.py` / `run_generated_loop.py` launchers.
No relocation/relabeling as eval helpers. Current docs point to native embedded Lua
and Rust; old reports/plans and generated Lua remain intact, old source at `92ccc41`.
Native six-step TLS/PDF/Docker, bundle and Web controls pass after deletion. See
`docs/native-product-migration.md` and `eval/evidence/native-fleet-python-removal-offline-1/`.
Next removal work is `control/` Python product code and its transitive callers;
never claim repository-wide cleanup from this fleet-only deletion. Original runtime
repair, distributed/topology and comparative Full acceptance remain unfinished.

### Isolated-worker Python entry points removed

Deleted old `control/isolated_worker.py` / `bounded_workspace.py` and their own
tests. Native six-step integration (TLS/PDF/Docker), scratch/recovery (7) and
headless startup (7) pass after deletion; no product implementation moved under
`eval/`. Evidence: `eval/evidence/native-isolated-launcher-removal-offline-1/`.
Old source at `96dff17`, evidence unchanged. Explicit gap: native writable Docker
workspace still lacks the old optional tmpfs total byte/inode quota.

Remaining Python removal dependency: legacy HTTP/MCP frontend evaluations and
Docker evaluator import auth/broker/gateway/executor/transport code from `control/`.
Rust inference currently serves strict hrns requests over Unix; native HTTP/MCP
frontend compatibility is not implemented. Migrate callers and their protocol
requirements, then remove the remaining implementation. Do not relabel existing
Python services as evaluation helpers or change frozen evaluation implementations.
Full v1 runtime repair/topology/comparative requirements remain active.

### One remaining evaluation caller migrated to native inference

`eval/run_hrns.py` now requires explicit `--native-controller` and cannot silently
start the Python broker. Its evaluation records use bounded `eval/private_records.py`,
not the Python OAuth implementation; a fresh import confirms auth/broker absent.
Runner controls (6) and record/filesystem controls (2) pass. Evidence:
`eval/evidence/native-eval-inference-route-offline-1/`. No live inference. Remaining
Python HTTP/MCP and executor/transport call chains still require native migration;
this caller change does not remove those services or finish Python cleanup.

### Native strict HTTP foundation added

`hrns-control gateway` (also `hrns control gateway`) uses the existing native Broker
with a private loopback capability endpoint. It accepts only strict hrns Responses
requests and emits a buffered single completed SSE event; no token deltas. Run
records/capability live in the supplied private directory, inference budget/receipts
under `inference/`; no new dependency. Three no-provider HTTP boundary controls,
Rust final-response/error tests, sequential Cargo configurations and Clippy pass.
Docs: `docs/native-http-gateway.md`; evidence:
`eval/evidence/native-http-boundary-offline-1/`.

This is **not** OpenCode/Codex compatibility or an MCP replacement. Next: preserve
and port the explicit legacy request profiles and recovery requirements, exercise
actual native clients under preregistered conditions, then migrate callers and
remove old Python gateway/MCP/credential/executor services. The earlier remaining
runtime repair, workspace quotas, topology and Full comparative requirements stand.

### OpenCode request profiles ported; actual clients still next

Native gateway/serve support explicit `--request-profile opencode-mcp-v2` or
`opencode-native-v1`, with disjoint fixed catalogs, pinned model/effort and preserved
history. Default strict hrns unchanged. Fifty cases match old Python validation;
12 native HTTP controls pass with empty auth/no provider requests. Controller mock
proves message-only output refusal retains actual token accounting and records
profile identity. Sequential Cargo configurations and strict Clippy pass. Native
HTTP refuses legacy root budget layouts, preventing silent migration budget reset.
Evidence: `eval/evidence/native-opencode-profiles-offline-1/`.

Next: actual client conversation/delivery verification and a native MCP tool server,
then Codex/custom-output profile and recovery requirements before retiring old
Python gateway/MCP paths. `control/mcp_tools.py` currently launches a one-shot hrns
with `control/tool_bridge.lua`; a native MCP entry point should bypass automatic
inference startup entirely and never obtain model/credential authority just to
execute tools. Runtime::run/tools already expose the common Lua implementation;
standard profile/tool definitions must not drift. Original Full v1 requirements,
workspace quotas and runtime repair remain unfinished.

### Native tool-only MCP implemented; caller/client migration next

`hrns mcp --root DIR` now runs a native stdio server over embedded `lua/mcp_tools.lua`
and the common tool runtime. It bypasses automatic inference and disables Provider
model/decision calls before operator Lua initializes. Each RPC tool call uses a
fresh Runtime; no persistent effect-budget accumulation. Dedicated common-tool
command boundary matches legacy behavior: explicit --allow-exec plus isolated
executor_socket, never Docker-catalog-only host fallback. Private audit, init/id
bounds, notifications, duplicate IDs, frame bounds, read-only and confinement covered.

Seven actual native MCP controls and seven headless regressions pass; evidence includes an interrupted first test
harness run (eager stderr read in assertion diagnostics) and the initial Cargo
compile failure (test-only Provider fixture lacked the new Full-only flag). Fixes
preserve failures. Docs: `docs/native-mcp.md`.
Next: actual frontend conversation and explicit migration of old setup/callers to
this server, then remove Python MCP/tool bridge after equivalent requirements pass.
Native HTTP still emits only completed SSE; verify client delivery/streaming needs.
Codex profile/custom outputs, recovery barriers, Python gateway/executor cleanup,
runtime repair, workspace quotas and complete Full acceptance remain open.

### Actual OpenCode/native MCP conversation and delivery repair

OpenCode 2.1.1 now connects to native `hrns mcp`, performs a write, returns the tool
result in its next synthetic-provider request and completes the conversation.
The first run exposed shared `/tmp/opencode` permissions; native-MCP evaluator
selection now supplies a private TMPDIR. Completed-only HTTP delivery then failed
before any tool call; a full-event causal control passed. Native gateway delivery
now reconstructs a bounded client event sequence **after** final native validation,
with unchanged completed response, sequence numbers, text/refusal/function events
and finalized reasoning context. Shared JSON/SSE fixtures are byte-checked in Rust
and consumed successfully by the real client. Output has an absolute 5s deadline.

`eval/run_opencode.py --native-mcp` is an explicit opt-in; old conditions are not
silently changed. Evidence: `eval/evidence/native-mcp-opencode-offline-1/`.
No real provider inference occurred. Next: preregister actual native HTTP/model +
client/MCP integration, migrate remaining callers, then remove Python MCP/gateway.
Codex custom profile, recovery barriers and original Full v1 remaining work stand.

### Real-model native HTTP / OpenCode / native MCP passed

Plan `native-mcp-http-plan-1.json` was committed/pushed at `4f7eece` before inference.
One attempt passed: native gateway with existing parent OAuth, OpenCode 2.1.1 and
native tool-only MCP read an unknown input, wrote its uppercase version, reread it
and completed. Independent readback matches exact bytes; input unchanged. Actual
usage: 4 requests / 4,416 tokens / 19.585 seconds, requested gpt-6-luna. All frozen
checks pass, including native profile/attempt/completion receipts, MCP stop, no
extra automatic broker/tool auth store and gateway capability cleanup. No Python
product service was launched. Evidence: `eval/evidence/native-mcp-http-interpretation-1.json`.
This is small transport/client integration, not coding quality, comparison, repair
or Full v1 completion. Next migrate remaining callers and retire Python MCP.

### Python MCP retired; current consumers are native

Deleted `control/mcp_tools.py`, `test_mcp_tools.py`, `tool_bridge.lua` after real
native model integration. Four probe/development configurations now launch native
`hrns mcp` by default; native_mcp=False errors rather than falling back. Full binary
required. Host security driver uses new bounded `eval/native_mcp_client.py` (a
consumer only, no tool/provider implementation). Twelve real forbidden/benign host
pairs pass. Existing evaluator setup/probe/security controls pass with documented
optional skips; actual OpenCode synthetic conversation passes post-deletion.

Security review restored old binary-outside-writable-workspace validation in native
MCP, which had been missed in the port. Final native MCP tests (8), sequential Cargo
configurations and Clippy pass. Evidence: `eval/evidence/python-mcp-removal-offline-1/`.
Original Python source available at `7226079`; immutable old reports/plans retained.
Next: remaining native HTTP/Codex/recovery/executor dependencies before removing
Python auth/gateway/executor; keep full runtime-repair and product acceptance scope.

### Codex native request/custom-output profile: offline implementation

Explicit `codex-native-v1` now ports fixed Codex functions, apply_patch custom
format/history, bounded metadata and clock/multi_agent_v1 namespaces. Only that
profile admits finalized custom tool outputs; both snapshots and completed arrays
are checked, including previously unchecked nonempty final arrays. Buffered native
HTTP delivery preserves exact custom input and final output. Thirty-five request
cases agree with the old Python policy; four native HTTP and twelve OpenCode
regression cases pass with no provider inference. Sequential all/default/minimum
Cargo tests and strict Clippy pass. Initial compile/Clippy failures retained under
`eval/evidence/native-codex-profile-offline-1/`. Actual Codex conversation and
recovery/executor migration remain open. Do not claim old Python gateway deletion
or Full completion from this change; generated runtime repair remains a priority.

### Runtime failure context now feeds native harness revision

`build_harness` accepts optional `revision={source,feedback}`: bounded existing Lua
and JSON report paths. It freezes these before generation, saves exact snapshots,
and supplies unverified runtime context to the first revision; fixed training
cases remain the only scoring criterion. Pipeline reports now retain each selected
plugin source in per-step snapshots, avoiding accidental use of later-edited source.
Parent Lua/model policy chooses building and new deployment; no failed pipeline or
unknown external effect is silently replayed. No new approval wait or Python service.

Offline real-process control runs failed pipeline -> revision from captured source
and report -> fixed-output training -> accepted source redeployment, checks exact
output and preservation of the original failure/source. Invalid revision inputs
reject before generation. Sequential Cargo configurations and strict Clippy pass.
Evidence: `eval/evidence/native-runtime-revision-offline-1/`; EN/JA recipe docs updated.
This proves the native connection with scripted responses, not model repair quality.
Next register actual generated browser/download runtime fault repair with independent
artifact/effect grading, preserve its failure, and carry on with remaining Python
executor/gateway removal, reconciliation/topology and whole Full v1 acceptance.

### Registered native browser runtime repair failed integrated acceptance

Plan `native-runtime-revision-plan-1.json` was committed/pushed at `bfcf0f4` before
one real-model attempt. Result **failed**: 21 requests / 96,719 tokens / 369.317s.
The retained browser Lua stopped on renamed report input; all later steps pending.
Two fixed repair rounds scored [0,1], and the accepted second source was deployed
on the other month. It returned needs_form_selection; the deployment child obeyed
its one-call contract and stopped partial, so no downstream completion. Training
had allowed a second tool call for selector continuation despite its stated one-call
objective. Exact PDF training grading did not establish the required call protocol.
Frozen inputs/budgets and no-root-mutation/no-retained-secret-leak checks pass.

Both failed original/deployment reports, both repair candidates/generation and
training artifacts retained in `native-runtime-revision-development-1-sources/`;
report and interpretation adjacent. No retry of this condition. Next address the
actual interface gap: generation guidance needs native snapshot schema, and fixed
training must enforce caller-selected tool protocols before accepting candidates.
A future actual model condition must be separately registered and reported beside
this failure. Runtime repair, integrated always-on workflow and Full v1 remain open.

### Native builder now checks explicit model-call contracts

Following the failed runtime repair, a training case may declare
`model_tool_calls={acquire_invoices=1,finish=1}` (JSON object). Native Supervisor
records model-proposed calls in `model_receipt.proposed_tool_calls={counts,complete}`
without arguments; this is independent of child-returned claims. Builder requires
an exact map, missing names zero, and rejects missing/incomplete observations even
when artifact bytes match. Up to 32 declared names / 64 observed names, each bounded;
not an execution/Lua-call/OS permission restriction. Defaults remain artifact-based.
The generator receives the fixed count contract and the exact native structured
browser snapshot schema; it no longer has to invent HTML/placeholder fields.

Offline controls accept exact calls but reject continuation, unexpected tools and
observation overflow with correct artifacts and forged child count claims. Invalid
contracts reject before generation. All/default/minimum suites and strict Clippy
passed; final object-vs-empty-array validation followed by 9 builder controls passed
(one Docker opt-in ignored) and final Clippy. Initial overflow fixture failure
retained in `eval/evidence/native-builder-call-contract-offline-1/`. No new inference.
Next: a distinct registered runtime repair condition with matching training and
actual deployment protocol, independent native count/artifact checks, beside the
preserved failed attempt. Do not overwrite or rerun plan 1. Remaining Python
removal, durable pipeline reconciliation/distribution, TUI/topology/comparison and
original Full v1 requirements remain active.

### Second runtime repair condition prepared with exact native call contracts

New maker `eval/make_native_runtime_revision_plan_v2.py` preserves the failed first
condition and changes only the product's explicit call-contract/snapshot guidance
and corresponding independent grading. Training and deployed download both require
exactly acquire_invoices=1,finish=1; fixed two rounds, models, budgets, retained
sources, renamed-field fault and full six-stage checks remain. Missing/incomplete
native count receipts or mismatches cannot pass. Grader negative controls pass.
Fresh separate binary `target/runtime-repair-v2/release/hrns` built; full native
Chromium/mTLS/Docker/signed S3/OAuth Drive fixture preflight passes all checks,
including exact deployment call count (inside runtime_revision.checks).
Evidence: `native-runtime-revision-preflight-2/`. No real inference yet for v2.
Plan 2 must be committed/pushed before its one live attempt; do not rerun plan 1.

### One registered generated-browser runtime repair integration passed

Plan 2 committed/pushed at `e5923a0` before one actual attempt. PASS: 32 requests /
145,502 tokens / 347.169s. Original retained browser Lua failed on the renamed
input; all later steps stayed pending. Two fixed repair rounds scored [1,1] under
identical acquire_invoices=1,finish=1 contracts; earliest accepted source deployed
on the other month, all six stages completed. Independent PDF/JSON/CSV/DuckDB and
remote S3/Drive data, signing/OAuth, native call counts, route receipts, frozen
inputs and no-retained-secret-leak checks all pass. Parent finish explicitly limits
its claim to receipts; independent remote grading is the evaluator's evidence.

Plan 1 remains failed alongside this distinct changed implementation condition.
Both candidates, initial failure and final deployment reports/artifacts retained
in `native-runtime-revision-development-2-sources/`; interpretation 2 states limits.
Known disclosed form drift at synthetic services, not general repair rate, blind
diagnosis, real accounts, durable daemon crash repair or distributed coordination.
No full-topology/cost/quality comparison or Full v1 completion. Next advance
remaining Python gateway/executor migration and the integrated always-on durable
reconciliation/ownership requirements, while preserving this acceptance evidence.

### Pipeline artifact reconciliation added; durable resume remains open

`reconcile_pipeline {report=...}` reads a native report with saved specification,
checks ordered identities and exact per-output manifest locations, hashes actual
binary bytes through confined `host.file_receipt`, and returns observed step states
plus contiguous verified prefix. Tampered/missing/link-swapped outputs fail. A
running checkpoint is unknown, not process liveness; recorded failures stay failures.
No report rewrite, model/child dispatch, automatic effect replay or human wait.
Read-only supported. Bounds: 16 steps ×16 outputs, 64 MiB total plus configured
per-file bound. Existing private-state/symlink/hardlink restrictions apply.

Nine real-process fixture variants cover binary valid/tampered/missing/symlink/
hardlink, interrupted/failed, out-of-order and manifest-path mismatch; original
reports stay unchanged. All/default/minimum Cargo sequentially and strict Clippy
pass. Evidence `eval/evidence/native-pipeline-reconcile-offline-1/`, EN/JA docs.
This is observation, not durable resume: inputs/plugins may have changed, remote
effects are not checked, and workspace records are not tamper-proof attestations.
Next implement frozen input/plugin identity and ownership checks before controlled
continuation/reuse of verified completed work. Unknown effects must return to parent
policy without adding mandatory human approval. Remaining Python runtime removal,
distributed/topology/TUI/comparative and original Full v1 acceptance still active.

### External input and plugin identity captured before child dispatch

Native pipelines now record `identity.version=1` with unique external-input path,
SHA-256 and byte count before any child runs, bounded to 64 MiB. Every external
input scoped copy requires its initial hash, closing silent substitution between
planning and dispatch. Plugin entries retain their snapshot hash and size.
Reconciliation verifies current external files, original plugin files and captured
copies; missing/duplicate/extra receipt sets cannot pass identity. Legacy reports
remain artifact-only inspectable with identity unavailable. `identity_verified`
is local file identity, not configuration/ownership/remote-state compatibility.

Six real-process variants exercise unchanged, changed input, changed original
source, changed snapshot, missing receipt and mutation immediately before scoped
copy (no child model invocation/output publication). Existing pipeline tests,
sequential Cargo configurations and strict Clippy pass. Evidence:
`eval/evidence/native-pipeline-input-identity-offline-1/`; EN/JA docs updated.
Input contents are not retained by this change, only hashes. Reconciliation's
64 MiB total includes artifacts, inputs and both source copies. Remaining next
work: native execution ownership and controlled durable continuation, without
blind replay or mandatory human waits; plus Python runtime removal and original
whole Full v1 requirements. Do not call this complete crash recovery/resume.

### Native workspace execution epoch now reconciles ownership

Existing Storage already holds an exclusive pinned-directory lock. Full parents
now expose `host.workspace_owner()` and comparison with a recorded owner through
an immutable native closure retaining that Storage. Native identity hashes directory
device/inode, uid and OS host identity; 32 random bytes distinguish Runtime epochs.
Pipeline reports save owner metadata; reconciliation returns current_owner,
previous_owner_absent, foreign_workspace or unavailable separately from artifact/
input identity. It never uses PID, expiry or report running as liveness evidence.
Lost ownership does not authorize replay; interrupted rows stay unknown/blocked.

Actual-process control verifies a live parent's lock rejects a competing parent,
SIGKILL releases that lock, fresh native Runtime confirms prior ownership absent,
copied directory report is foreign, original report unchanged. Empty-PATH actual
host probe confirms host_bound=true and exclusive lock. Final sequential Cargo
all/default/minimum suites and strict Clippy pass. Evidence:
`eval/evidence/native-pipeline-owner-offline-1/`; EN/JA docs updated. No inference.

Limits: local cooperating Runtime only, not distributed consensus or report
authentication. macOS host UUID / Linux boot UUID; reboot changes Linux identity,
and missing host identity cannot confirm a different epoch. Unknown remote effects
remain unknown. Next controlled continuation must preserve completed-prefix records,
check input/source/owner/config compatibility and handle only justified pending work.
The current completion event is emitted before its completed manifest checkpoint;
fix that ordering and test SIGKILL at a real saved-prefix boundary before adding
resume. Do not claim durable resume or Full v1 completion from ownership metadata.
Python product removal, distributed/topology/TUI/comparative requirements remain.

### Controlled pending-tail resume implemented and tested after SIGKILL

`resume_pipeline {report=...}` now requires verified local artifacts/input/source
identity, previous native workspace owner absent, and exact executable/native
policy fingerprint. It continues only pending tail steps, retaining completed rows
and artifact paths. Failure/unknown/changed/foreign/unverifiable state returns
blocked without replay or human wait. Completion events now follow manifest and
current-owner budget checkpoint saves. Direct `h.run_pipeline` calls also retain
specification documents when no source path exists.

Exact pre-resume report saved to resume-N-before.json; matching orphan archive is
reused after an interrupted publication, conflicting archives preserved. At most
8 resumptions record owner transitions, first pending and per-owner budget. Resume
uses this caller's new invocation grant, not silent global-budget restoration.
Fingerprint covers bounded streamed executable plus native config/model settings,
Docker/SSH/executor and loaded secret action policy digest; credentials excluded.
Trusted parent operator Lua and ephemeral inference socket names are not bound.

Actual test parent runs first scoped stage, commits checkpoint, then SIGKILL; new
parent runs only second stage with exact dependency bytes. Original first row and
artifact stay unchanged, original report archived exactly. Changed policy/input/
source/artifact, unknown step, conflicting archive reject without dispatch/mutation;
matching orphan archive reuses, completion resume is no-op. All-feature final,
default/minimum suites passed; final bounded executable-read refinement followed
by targeted resume control and strict Clippy. No real inference; evidence:
`eval/evidence/native-pipeline-resume-offline-1/`; EN/JA docs updated.

Still not daemon scheduling integration, uncertain-step repair, remote-effect
verification, upgrade migration, distributed ownership or global cross-wake quotas.
Next integrate this native continuation into always-on parent/queue recovery and
exercise real daemon crash/restart, then preregister representative actual-model
acceptance as needed. Remaining Python gateway/executor removal, TUI/topology/cost/
quality comparisons and the original whole Full v1 goal remain active.

### Daemon now schedules typed pending-pipeline continuation after owner loss

Queued Runtime binds pipeline report paths durably before dispatch, checking actual
report identity plus canonical workspace and running job/session/owner. Up to 16
paths per job. Default daemon Lua preserves an interrupted original as unknown and
atomically creates/claims one typed continuation per report with its reservation
state. It never replays the original prompt. New optional queue `pipeline_resume`
(relative confined report path) executes parent `h.resume_pipeline_job` directly;
only pending child stages use inference. Blocked assessment has zero model turns.
Native queue/API/event `pipeline_outcome` and Web row distinguish actual continuation
state from transport returned. Parent operator scheduling remains replaceable Lua.

Real daemon SIGKILL control resumes only the pending second stage: exact prior row/
artifact and archive, exact dependent bytes, original unknown/prompt retained, full
new invocation budget before two child responses, no parent inference. Changed input
blocks using an empty fixture. A third restart makes no duplicate recovery; invalid
typed paths reject. Three controls pass, existing daemon 14 run/one Docker skip,
Web API 11 pass. Sequential Cargo configurations plus final daemon unit checks and
strict Clippy pass. Initial LuaError/Result compile mismatch retained in evidence:
`eval/evidence/native-daemon-pipeline-recovery-offline-1/`. No actual provider use;
the IPC barrier never executes a command. EN/JA recipe/daemon docs updated.

Default recovery is deliberately bounded to one assessment per original report;
recovery jobs are not recursively retried. Further repeated recovery scheduling,
unknown-step repair, global cross-wake quotas, distributed ownership and real-model/
real-command daemon acceptance remain open. Next prioritize a bounded registered
real-model daemon recovery integration and remaining Python product dependencies;
retain original TUI/topology/cost/quality and whole Full v1 completion requirements.

### Unused Python tar snapshots retired; native client auth/gateway imports cut

Deleted control/workspace_snapshot.py and own test after auditing all imports:
no active consumer beyond that test. No implementation moved/reclassified; source
at 2afb08d, frozen evidence untouched. Native declared-file/digest controls (4)
pass; control suite 135 run /21 optional skips passes after removal. Native writable
workspace total byte/inode quota remains open; tar deletion is not quota parity.

Pure evaluator environment/OpenCode setup now in eval/native_client_config.py,
reexported for legacy callers. Native HTTP/MCP integration imports it directly,
avoiding old auth/broker/gateway/native_requests imports. opencode_turns uses
bounded PrivateRecords rather than OAuth Store. Fresh audit still shows executor
and wire_json via baseline capture; do not claim this last dependency removed.
Client/setup/turn controls 13 run /1 skip pass; actual pinned OpenCode/native MCP
synthetic-provider conversation passes. Initial read-only catalog test mistake
(full catalog expected despite read-only) retained and corrected to exact read-only
catalog plus permission subset. Evidence native-client-dependency-cleanup-offline-1/.
No actual inference. Future plans must freeze the new transitive client helper.

Remaining control product services still need real migration/removal, not relabeling.
Native MCP exec currently requires isolated external executor; Docker catalog alone
must never enable host fallback. A native replacement must handle ownership/private
state isolation (do not bind parent .hrns writable into command containers), byte/
inode bounds and recovery before retiring Python executor callers. Actual Codex
conversation/recovery barriers, daemon real-model acceptance, repeated/distributed
recovery, TUI/topology/cost/quality and original whole Full v1 requirements remain.

### Native MCP command execution now uses the existing Rust Docker engine

Explicit `--allow-exec --exec-image SHA256` selects an already configured installed
image. Catalog alone never enables execution; read-only, external executor mixing,
unconfigured images and missing execution authority reject. The Docker program
must resolve outside the writable workspace. Lua advertises image-local commands;
backend failures never fall back to host execution. Ordinary Full defaults unchanged.

Reuses native resource caps, private-state mask, owner journal and recovery rather
than another executor service. Three controls pass with actual installed Docker:
explicit authority/backend failure, isolated commands with persistent output and
private-state protection, SIGKILL/restart owner cleanup with unknown outcome and
no command replay. Final combined MCP regression: 11 tests pass. All-feature,
default and minimum Cargo suites run sequentially; strict all-target/all-feature
Clippy and final Full build pass. No model inference. Logs retained under
`eval/evidence/native-mcp-docker-offline-1/`.

This provides a native replacement route, not deletion of remaining Python executor
callers. Workspace total byte/inode quotas, native client runner/recovery migration,
actual Codex conversation, repeated/distributed recovery, full TUI/topology/cost/
quality acceptance and the original whole Full v1 goal remain open.

OpenCode setup now additionally accepts explicit `exec_image`; the actual pinned
client/native MCP/native Docker synthetic-provider conversation passes: exact
independent file bytes, command stdout returned in second provider request, removed
native journal, no Python executor service. Existing native write conversation also
passes, plus two client dependency controls. No inference or frozen task change;
evidence `eval/evidence/native-mcp-docker-client-offline-1/`. Existing old evaluation
runner defaults are unchanged and must still be migrated before deleting services.

### Bounded repeated owner-loss continuation in the default daemon

Default embedded Lua now permits up to eight typed continuation assessments per
original report across an owner-loss recovery chain. Each generated job retains
its attempt count in durable policy state; pruning archived predecessors does not
reset the count. Only `unknown` continuations qualify. Returned/blocked/failed/
cancelled jobs are not retried, original prompts are never replayed, and the native
pipeline's independent owner/identity/policy/prefix checks and eight-resumption cap
still apply. Historical boolean markers retain the old one-assessment bound.

Actual three-stage daemon control SIGKILLs two successive owners after durable
checkpoints. First restart runs only stage two; second runs only stage three.
Exact prior completed rows, both before-resume archives and dependent bytes stay
unchanged. Original and first recovery jobs remain unknown; final typed job returns
completed. Another restart creates no duplicate. Policy unit controls exhaust all
eight assessments, reject retrying returned blocked jobs and preserve the bound
after predecessor archival. No actual model inference; each new invocation's
budget remains explicitly separate, not a global cross-wake quota.

Sequential all-feature/default/minimum Cargo suites, strict all-target/all-feature
Clippy and final Full build pass. Native pipeline recovery/daemon controls and logs:
`eval/evidence/native-daemon-repeated-recovery-offline-1/`. EN/JA recipes and native
daemon docs updated. The remaining Python caller migration requires preserving VM,
client isolation and gateway recovery behavior; this turn did not silently replace
those paths or delete their services. Real-model daemon acceptance, uncertain-step
repair, global quotas, distributed recovery, TUI/topology/cost/quality and the
original whole Full v1 goal remain active.

### Native queue-lifetime Provider call grant ceiling

Optional operator config `daemon_max_requests` (0 unset/default, at most one
billion) now bounds aggregate invocation call grants. Before claim or dispatch,
Rust atomically reserves `max_requests` plus `elastic.decision.max_calls` in a
native queue ledger. Main parent/child calls share the existing invocation Provider
limit; decision calls have the separately reserved allowance. No unused or unknown
grant is refunded. Owner loss, archival and operator Lua policy cannot reset the
counter. Existing ceilings may tighten but cannot increase or disable; historical
unreserved activity cannot gain a retroactive lifetime ceiling. Full next-grant
exhaustion leaves jobs/report/state reservations pending without dispatch, approval
wait or automatic ceiling increase. API/Web show the ledger; first exhaustion emits
one `daemon_budget` event, not one per poll/restart.

Actual two-SIGKILL three-stage fixture with max_requests=8 and ceiling=16 keeps the
first two checkpoints exact and refuses to start the third step on two successive
restarts, using an empty fixture. Queue CLI confirms reserved=16; original/recovery
jobs stay unknown, no extra recovery reservation/job/model call. Native units cover
main+decision grants, archival, reopen, increased/disabled ceiling rejection with
unchanged state, and legacy queue refusal. Initial combined daemon/recovery/Web API
suite: 25 run /one optional Docker skip. After event/UI refinement, recovery/Web
11 pass; embedded JS syntax passes. All-feature/default/minimum Cargo suites pass
sequentially, final all-feature suite and strict Clippy pass, final Full built.
No actual inference. Logs: `eval/evidence/native-daemon-request-grants-offline-1/`.

This is a conservative Provider-call grant ceiling, not measured usage, HTTP retry
attempts, tokens, money, refunds or a distributed quota. Unlimited default unchanged;
small ceilings can leave unused reservations after successful short invocations.
EN/JA docs explain this and current policy-fingerprint limits on changing per-job
grants. Actual-model daemon acceptance, efficient durable usage accounting, remaining
Python service/caller migration, uncertain-step repair, distributed ownership,
workspace quotas and TUI/topology/cost/quality/full original v1 acceptance remain.

### Full TUI input editing and interrupt/continue acceptance controls

Ordinary native TUI input now has Left/Right scalar-boundary cursor movement,
Home/End and Ctrl+A/E, insertion/paste at cursor, Backspace/Delete and Alt+Enter
newline. The existing 16 KiB bound applies to edits/pastes atomically. Horizontal
display follows the cursor using terminal cell widths, sanitizes controls and
renders newline markers; the native cursor is positioned at the actual edit point.
No dependency or Python product runtime added. This is scalar editing, not a
grapheme-cluster editor or full multiline screen editor. README keys updated.

Actual PTY acceptance combines Japanese mid-string insertion/deletion, Home/End,
cursor paste and newline, then verifies exact bytes in saved user history. A second
control executes a real append-once shell command, Esc-interrupts its sleep, resumes
the same session with a fixed finish response and verifies the marker stays once.
Terminal attributes restore. This does not prove an actual model avoids semantic
replay. Rust control covers wide-character viewport/cursor and bounded Unicode
insertion. All-feature/default/minimum suites run sequentially and pass; strict
Clippy and final Full build pass. Final PTY suite 12 pass; continuation control
passes again after removing a possible same-frame output-wait race. Initial new
PTY test failed because it incorrectly assumed all journal rows were wrapped;
fixed test reads both retained formats, original failure preserved.
Evidence: `eval/evidence/native-tui-input-editor-offline-1/`. No real inference.

Original whole Full v1 remains unfinished. Actual-model/broader TUI acceptance,
remaining Python service/caller migration, durable efficient usage accounting,
uncertain-step repair, distributed ownership, workspace quotas and full topology/
physical-Pi cost/memory/same-model quality comparisons still require work.

### OpenCode development runner now starts native gateway; MCP recovery hook ported

Native gateway accepts explicit `--evaluation-recovery-barrier` only with the MCP
profile and bounded `--evaluation-barrier-timeout` (1..900, default120). Validated
paired write/edit acknowledgements park once before Broker accounting/provider
dispatch, storing only call ID/argument digest/status in the private root. Exact
discard release returns409 without dispatch; later fresh requests use the same
native budget. Expiry, invalid release and cancellation remain closed. Normal
gateway/Full never waits; wrong profiles, Unix serve, duplicate/bad options and
stale barrier state reject. This is an evaluator stop point, not proof that a
mutation succeeded or a mandatory human interaction layer.

run_opencode.py now launches the Rust gateway (including this explicit recovery
option), verifies its delivery/profile receipt and reads nested native inference/
model/route records. Existing pure PrivateRecords and a small evaluator layout view
replace direct Python auth Store/gateway setup imports. No service implementation
was moved to eval. VM/Docker executor services remain on their existing paths.

Native HTTP/profile suite21 pass; final barrier controls7 pass (new CLI bound/serve
negative coverage), including read-only pass-through, discard, expiry, invalid
release, policy rejection and SIGTERM cleanup. Actual pinned client/development
runner with empty parent auth preserves crash/failed task, native charged auth
refusal, absent provider attempt/completion receipts and capability cleanup; runner
plus dependency controls3 pass. Existing client/record/server controls14 pass.
All-feature/default/minimum Cargo suites sequentially pass; strict Clippy and final
Full build pass. No actual inference. Evidence includes empty-auth failed-task
report and initial test mistakes (pre-request budget assumed present; nonexistent
test module invocation): `eval/evidence/native-gateway-recovery-migration-offline-1/`.

Actual-model MCP recovery and the separate native-tool acknowledgement barrier
still need acceptance/porting; other legacy gateway and executor callers/services
remain. Frozen historical evaluations are unchanged; new registered plans must
freeze the changed native binary/runner/helper. Whole Full v1, actual Codex client,
efficient durable accounting, uncertain-step repair, distributed coordination,
workspace quotas and remaining TUI/topology/cost/quality requirements remain active.

### Default OpenCode Docker runner no longer starts Python executor service

run_opencode.py default `docker` now configures native Docker image/program and
rejects unsupported image ID syntax before starting services. It
passes exec_image into both ordinary and recovery MCP lifetimes. It starts only
the native gateway; no external command service. Shutdown reconciliation uses an
evaluation-only native MCP client with explicit image/policy, private operator HOME
and bounded45s response. Native startup owns journal validation/cleanup; no exec
request is sent. Uncertain cleanup blocks grading. New client options default to
the previous no-exec behavior and reject incomplete/read-only Docker authority.

Explicit `docker-external` preserves the old service for macOS client sandbox;
native Docker plus that boundary rejects before startup rather than downgrading.
Existing VM route remains. Reports separate native512MiB/external128MiB/VM resource
profiles and implementations; no historical comparisons are transferred. Python
grader/capture helper imports and the explicit external/VM service routes remain,
not reclassified as completed product migration.

Four real-Docker controls pass, including new evaluator cleanup after SIGKILL:
owned container removed, unknown command outcome retained, starts marker exactly
once and no late effect. Actual pinned OpenCode native-Docker synthetic conversation,
actual runner empty-auth and dependency controls make9 combined passes. Both native
and explicit external+macOS-sandbox whole runner controls pass with empty auth,
preserving failed task/native charged refusal and capability cleanup.23 VM/sandbox/
turn/record controls run with one optional skip, including no silent sandbox downgrade.
No actual inference; native Rust/Lua binary unchanged (previous Cargo/Clippy evidence
applies to that exact binary). Evidence and both retained failed-task reports:
`eval/evidence/native-opencode-runner-docker-migration-offline-1/`.

Next register actual-model native runner/recovery acceptance as needed and continue
remaining service/caller migration. Keep original always-on generated pipeline,
actual Codex, efficient accounting, uncertain-step repair, distributed ownership,
workspace quotas, TUI/topology/physical-Pi cost/memory/quality and whole Full v1 scope.

### Native OpenCode/MCP/Docker recovery acceptance registered

Plan `eval/evidence/native-mcp-docker-recovery-plan-1.json` freezes the existing
transfer-replay task, exact native/OpenCode/Docker/Python binaries,103 source files,
model gpt-6-luna low/low,12 requests/24k pre-request token threshold across both
lifetimes,180s client deadline/270s process envelope plus90s cleanup grace. One real
attempt, one injected checkpoint SIGKILL, no retry or post-result retuning. Native
Docker512MiB, client boundary none, no formal comparison. Require saved completed
mutation, changed solution, same session, charged requests in both lifetimes,
independent functional pass, original ID/args not repeated, native command journal
removed, exact model/route receipts and cleanup. Non-reached checkpoint is not a pass.

Wrapper reserves immutable result path, checks pushed plan/frozen inputs and matching
successful preflight before inference; raw output stays in a new private directory.
Development evaluator SIGTERM now unwinds through cleanup; wrapper grants bounded
cleanup before forced group termination and never reports a timeout as success.
Preflight15 native HTTP/Docker/actual-client synthetic/dependency controls pass,
17.57s, no actual inference. Real run outcome must be recorded separately, preserving
any failure and its full original scope. This gate does not finish Full v1.

Registered real attempt1 **FAILED**:8 requests/14,374 tokens (not estimated),50.479s.
Actual native checkpoint SIGKILL, same-session resume under shared budget, exact
tool ID/original args not repeated, native command/container removal, all model/
route receipts and cleanup observed. Independent grader exited127; functional
acceptance unassessed, so task and overall gate remain failed despite completed
client/recovery state. No model retry or regrade may replace this record. Original
result and candidate source/report retained under native-mcp-docker-recovery-
development-1*. Preflight lacked reference-grader/image qualification; investigate
and fix that offline before registering any further inference.

Offline diagnosis confirms plan1 image has no `/usr/local/bin/node` or `/usr/bin/node`.
Added grader qualification to development runner and future recovery wrapper before
gateway/client startup: known reference must pass, invalid undefined-return export
must fail, both with cleanup. Private reference workspace never reaches a candidate
and is deleted before its processes start. Existing Node image4e30371a... passes
4-case reference plus negative control; original minimal image fbc97f48... rejects
at reference with127. This is qualification only, not a regrade of the failed run.
Whole-run negative confirms empty inference/execution/auth state and no charged
budget with the wrong image. Native/external+macOS sandbox empty-auth and task/VM
controls13 run /one optional skip pass; no further actual inference. Evidence:
`eval/evidence/native-recovery-grader-qualification-offline-1/`. Native binary
unchanged; plan1 remains frozen at its registered source revision. A future plan
must freeze updated grader/runner/wrapper and a qualified image, and retain failure1.
Full v1, remaining Python migration and broader acceptance requirements stay open.

### Two further Python gateway callers migrated to native controller

Native-tool reference runner now requires explicit registered native_controller and
hash, rejects missing/changed controller before workspace/process creation, starts
Rust gateway and reads nested inference receipts. Same field names as native parent/
comparison plans; old source revisions retain historical plans, no Python fallback.
Delivery/profile checked, controller immutability and access cleanup required for
qualification. Setup environment imports pure evaluator helper rather than gateway
probe/auth modules. Existing native-tool macOS sandbox and launcher preserved.

Frontend memory comparison already freezes native_controller; it now uses it for
both OpenCode/Codex HTTP routes, validates delivery/profile, reads nested receipts,
checks final controller/access cleanup and stops owned startup failures. This is
gateway migration, not new memory/cost/quality evidence or actual Codex conversation.

Actual sandboxed OpenCode native-tool reference with empty parent auth retains
charged refusal, no provider/completion attempts, inconclusive quality and cleanup.
Its grading is explicitly stubbed: not functional acceptance. Both comparison
profiles pass actual native HTTP empty-auth controls. Existing native-tool synthetic
conversation and reference/parent/comparison controls24 pass; final controller-key/
admission/cleanup refinement controls9 pass. Initial general-Python optional fixture
failed missing jwt; preserved, existing fixture succeeds in evaluation venv. No real
inference; Rust/Lua binary unchanged. Logs and final reference refusal report:
`eval/evidence/native-reference-gateway-migration-offline-1/`.

Native checkpoint stage, container/narrow gateway callers, recovery hook and executor
dependencies still use legacy services. Continue migration; qualify hard-task grading
and freeze new sources/controller before any further paid reference/comparison run.
The failed native MCP recovery attempt1 is unchanged. Original whole Full v1,
always-on pipeline, actual Codex, distributed/resource/topology/Pi/TUI/quality scope
remain active; do not infer completion from caller migration or transport controls.

### Linux narrow runner and read-only MCP probe gateway migration

Linux narrow-context reference now requires frozen standalone native_controller,
starts native gateway, validates delivery/profile, reads nested inference receipts
and checks final identity/access cleanup for evidence-bearing qualification.
Existing scripted evidence=False test injection stays explicitly unmeasured. Actual
Linux candidate/observer was not rerun; the optional installed-plan case skipped.

Read-only connectivity probe uses Full tool binary `control gateway`, pure evaluator
records and nested budget/routes, with final binary identity/access checks. Actual
pinned client with empty auth preserves native charged refusal and failed read
connectivity; no provider attempts. A legacy shared /tmp/opencode EACCES startup
failure exposed during the control is preserved, fixed with a private client TMPDIR.

Corrected reference/comparison CLI contract from previous turn: native_controller
in existing plans denotes standalone hrns-control, so invoke `gateway`, not Full's
`control gateway`. Previous controls used Full and did not prove standalone support.
Current actual controls use standalone root binary/hash for reference/comparison/
narrow routes and Full binary for the tool probe. Final13 tests /one optional skip
pass. No real inference or Rust/Lua change; evidence and refusal reports:
`eval/evidence/native-narrow-probe-gateway-migration-offline-1/`.

Remaining live Python gateway CLI call: eval/native_checkpoint_stage.py; port its
explicit multi-ticket native-tool acknowledgement barrier before migrating. Update
native_interrupted_handoff.py's dependency manifest too, then audit CLI/tests before
deleting the replaced gateway script. Legacy service imports/executor/VM dependencies,
actual Codex, efficient accounting, distributed/resource/Pi/TUI/quality and original
whole Full v1 remain unfinished. Do not rerun or regrade failed real recovery attempt1.

### Native multi-ticket hook; last gateway CLI caller migrated and old CLI deleted

Explicit native-tool evaluator hook now lives in Rust, separate from MCP hook:
max128 tickets/4,096 seen call identities; ordered patch/shell/execute/subagent
string acknowledgements, exact changed/duplicate rejection, SHA-only receipts and
exact ticketed continue/discard. Continue dispatches original request via existing
Broker; discard/invalid release/expiry/cancellation/capacity stay closed without
accounting. Policy rejection closes native mode; ordinary runs never wait. Fresh
marker/known ticket/release checks prevent restoring a barrier by restarting it.

native_checkpoint_stage now launches frozen standalone controller, verifies delivery/
profile, uses pure evaluator records and nested inference budget/model/route receipts.
Stage qualification also checks controller immutability/access cleanup; interrupted
handoff source manifest requires native files/controller hash. Deleted gateway.py,
unused gateway_smoke.py and own service tests/old CLI flag test, not moved elsewhere.
Native HTTP coverage includes old capability rotation/durable failed budget checks.
No remaining Python source invokes/imports the deleted CLI. Legacy libraries and
executor/VM dependencies remain an unfinished migration. Historical code e1d1c52.

All-feature/default/minimum suites passed sequentially; after moving unit module to
end (initial strict-Clippy failure retained), bound tests pass in both native bins,
strict all-target/all-feature Clippy and Full build pass. Final HTTP/profile38 pass;
actual OpenCode scripted integration18 pass; control129 run/21 optional skips pass.
Production native gateway discard tested with empty auth; two-lifetime scripted
client regression still injects legacy mocked Broker/HTTP fixture, so this is not
new registered real-provider acceptance. Evidence `native-ticket-barrier-offline-1/`.

Offline integration uncovered stale fixture rg selection and UID process count542
exceeding old absolute512 launcher. Preserve all failed diagnostics. Fixture now pins
actually copied rg and can explicitly select existing HRNS_NATIVE_LAUNCHER relative64
artifact/hash; no frozen evaluation was retuned. Added pre-model child-fork probe
inside exact sandbox/launcher: rg exec-only could pass despite unusable child spawn.
Current old launcher rejects before inference; relative64 passes; no machine settings
or unrelated processes changed. No actual inference this turn, no retry/regrade of
failed real attempt1. Original whole Full v1, actual Codex, remaining Python modules,
efficient accounting, distributed/resource/Pi/TUI/quality requirements remain active.

### Native daemon returns confirmed unused call reservations

Normally returned Runtime now exposes crate-only Provider main/decision counters.
Daemon atomically commits terminal job response, native request_settlement and
unused refund in one queue write. Response content is never accounting authority.
Errors/init failure/cancellation/owner loss keep the full grant; no post-crash
refund guesses. V2 ledger has cumulative granted/refunded/settled_calls and retained
reserved (known calls plus unresolved grants), enforcing granted=reserved+refunded
and settled_calls<=reserved. V1 upgrades retain every old reservation with zero
invented settlement, including old returned jobs. Older binaries reject v2 at claim.
Archive/restart cannot settle again. UI/API expose refunds and the next full grant.

Effective Config reloaded for an invocation is checked against its actual reserved
main/decision ceilings before Runtime/plugin initialization. This closes a config
file change path that could otherwise enlarge per-job calls after queue claim.
No automatic grant narrowing, ceiling increase or approval wait. Full next grant
must still fit even when some allowance remains; native pipeline policy identity
and token thresholds unchanged. This is logical Provider calls, not HTTP retries,
token/currency or distributed quota accounting.

Real daemon fixture controls: three one-call returns fit a ceiling6/max_requests4
queue (granted12/refunded9/retained3), model-supplied zero-use JSON ignored, restart
does not refund twice; main+decision1+1 retains2 of7 and survives archival; init
failure retains7; larger on-disk request config rejects before Runtime; v1 old
returned grant4 is retained while a new one-call return refunds only3. Four new
controls plus separate actual v1-upgrade control pass. Existing daemon/recovery/Web
25 controls in initial combined run pass with one optional Docker skip; initial two
new decision fixtures failed HTTPS validation, corrected without real inference.
Sequential all/default/minimum Cargo, strict all-target/all-feature Clippy, final
Full build and embedded JS syntax pass. EN/JA docs updated. Evidence:
`eval/evidence/native-daemon-budget-settlement-offline-1/`.

Original whole Full v1 remains active. Further efficient/durable token accounting,
actual registered acceptance, remaining Python modules/executor migration,
distributed recovery, workspace quotas and TUI/topology/Pi/quality gates remain;
failed real recovery attempt1 is unchanged and was not retried or regraded.

### Six actual TLS/PDF/Docker stages across always-on native parent death

Connected the existing independent six-stage artifact grader to actual daemon
queue/restart, rather than testing isolated pipeline and recovery fixtures only.
New `eval/test_native_daemon_six_step.py` uses a parent-only HTTPS action barrier
in an explicit operator Lua completed-step hook. No external executor socket or
Python product gateway is introduced. SIGKILL occurs after the durable completion
checkpoint. Same configuration/action identities survive restart; only pending
child fixture responses remain, no replay of original parent prompt.

Three controls pass: HTTP portal download completed; real mTLS browser/RPA download
completed; real mTLS browser plus database upload to fixture S3 completed. Each
retains completed prefix byte-for-byte, archives original checkpoint, resumes typed
pending tail, verifies remote PDFs and queried remote DuckDB bytes, JSON/CSV,
secret non-disclosure and native container removal. A third idle daemon lifetime
with empty model fixture produces no extra job and leaves the final report exact.
Original headless six-stage regression also passes. Initial checkpoint control1,
combined headless/download controls3, final boundary controls3 all pass. Evidence:
`eval/evidence/native-daemon-six-step-offline-1/` includes binary/source hashes.

These are scripted-inference integration controls with actual local TLS, browser,
PDF, Docker and remote fixture bytes, not new real-model generation/runtime repair
or real account acceptance. Python is evaluator plus the explicitly invoked PDF/
DuckDB task tool, not a parent service. Rust/Lua product unchanged this step; no
Cargo rebuild required. Next connect retained/generated task-specific Lua and
runtime repair to this same always-on entry, then preregister a bounded integrated
real-model attempt. Do not repeat or regrade failed native MCP recovery attempt1.
Original whole Full v1 and distributed/resource/topology/quality gates remain open.

### Native always-on queue runs retained-source fault, fixed repair and deployment

`eval/test_native_daemon_runtime_revision.py` now exercises the original retained
six-stage sources under actual native daemon scheduling, not a one-shot parent.
It binds the queued session and all source/report/deployment paths before startup,
uses the renamed-form TLS browser fault and existing fixed model response fixture,
then independently grades the initial failure, exact revision input snapshots,
fixed two rounds, accepted earliest source deployment and the other-month six
stages. Real local browser/PDF/Docker, signed S3 and OAuth Drive fixture behavior
are exercised; parent credentials remain isolated. A later idle daemon start with
empty fixture neither repeats the returned job, changes any report nor sends S3
requests. Parent source-changing tools are absent; exactly two pipeline calls and
one builder. Product Rust/Lua unchanged; this closes an integration evidence gap,
not an implementation change or new real-model quality result.

Parameterized independent pipeline/revision graders by session (default remains
main for existing historical plans); no aliases/copies of reports are graded.
Native integration1 passes (74.380s); existing independent artifact/revision forgery
controls5 pass. Evidence and binary/source hashes:
`eval/evidence/native-daemon-runtime-revision-offline-1/`.

No actual inference this step. Repair candidate text is fixed historical fixture,
not freshly generated. This test does not kill the parent during repair; previous
six-stage checkpoint controls remain separate. Next freeze a distinct native
always-on runtime-repair plan/runner before actual inference, preserving all old
attempts. Builder owner-loss reconciliation, whole integrated crash-plus-repair,
Python removal, distributed/resource/topology/Pi/quality and Full v1 remain open.

### Native daemon repair runner and bounded real-model registration

`run_native_pipeline.py` accepts explicit plan entrypoint=daemon for runtime-revision
conditions. It binds the session from queue identity before setup, resolves all
runtime/training/deployment paths before inference, enqueues one original job,
keeps daemon running until terminal queue status, then stops it. Independent
artifact and revision grading uses the actual session; original oneshot remains
default. Failed/unknown/early exit and wall expiration cannot count as success.

Full runner fixed-response preflight passes all artifact, signed S3/OAuth Drive,
source/input immutability, two-round repair, no root mutations, secrecy and native
queue checks (73.798s). Independent grading controls5 pass. Evidence:
`eval/evidence/native-daemon-revision-preflight-1/`.

New distinct plan `eval/evidence/native-daemon-runtime-revision-plan-1.json`
freezes current native binary/source and actual daemon entrypoint: one attempt,
96 logical requests/200,000 tokens/1,200s, existing model allocation and two fixed
repair rounds, renamed-form fault, retained six generated sources, repaired other-
month deployment. Commit/push this plan before inference. Prior failed/pass attempts
unchanged. This does not inject a crash into builder, use real cloud accounts,
measure topology, remove remaining Python, or finish Full v1. Parent auth refresh
succeeded without exposing credentials; no inference before registration.

### Registered actual native daemon runtime-repair attempt1: PASS

Plan `native-daemon-runtime-revision-plan-1.json` committed/pushed at b10bff4
before inference. One native always-on queue-owned parent invocation completed:
31 requests /152,993 measured tokens /370.564s, within96/200k/1,200s ceilings.
Initial retained browser failed on changed form, no later stages ran. Fixed two
repair rounds scored [1,1]; earliest best round1 was deployed on the other month.
All six stages completed. Independent exact PDF/JSON/CSV/remote DuckDB queries,
signed S3 request, OAuth refresh, Drive IDs/names/folders and remote PDF bytes,
source/input immutability, exact native model-call contracts, no root substitution,
per-step requested model routes and retained-output secret scan all pass. Queue
records actual parent returned; native cleanup exit0. No reattempt/regrade.

Scrubbed result `native-daemon-runtime-revision-development-1.json`; interpretation1
and retained initial failed report/plugins, initial revision source/feedback,
round candidates/generation and selected best plus deployed report/plugin sources
under `native-daemon-runtime-revision-development-1-sources/`. Protected temp dir
contains synthetic credentials: never publish it. Copy only scanned workspace
source/reports. Original earlier failures and successes preserved unchanged.

This demonstrates real-model repair through actual native daemon, not full v1.
Local mock certificate site and signed S3/OAuth Drive, not real accounts. Six
retained generated harnesses; only download newly revised. No injected parent
crash within generation/repair, redundant/distributed coordination, hard workspace
quota, complete Python removal, physical Pi/topology cost or same-model coding
quality acceptance. Next address durable builder/repair reconciliation and combine
this workflow with restart without re-executing uncertain effects. Preserve the
whole original Full v1 objective and all remaining gates.

### Builder persists native recovery identity (prerequisite, no resume yet)

Native builder report now retains workspace owner epoch, executable/native policy
fingerprint, frozen normalized specification and deduplicated native receipts for
all trial input paths and original revision source/feedback. Each checkpoint saves
remaining shared budget; candidate Lua gains an exact native receipt and its digest
is checked against generated text before dispatch. Existing fixed rounds, grading,
model budgets, best-source selection and external-effect behavior are unchanged.

This is recovery identity groundwork, not automatic builder continuation. A crash
still must not replay a trial or original parent prompt. Next implement assessment
of these identities plus retained artifacts and known completed round boundaries,
then bounded continuation/typed daemon integration. Legacy builder reports lacking
identity cannot be assumed verifiable. Workspace reports are not tamper-proof.

Existing real-child builder and runtime-repair controls now assert recorded owner/
policy, revision input paths, source receipts and frozen round count. Sequential
all-features/default/minimum Cargo suites, strict all-target/all-feature Clippy and
final Full binary build pass. Logs `eval/evidence/native-builder-identity-offline-1/`.
No actual inference; previous registered plan/binary are historical frozen artifacts,
not runnable against changed current sources. Whole Full v1 remains unfinished.

### Native builder boundary reconciliation and explicit continuation

Builder checkpoints now retain native digests of all bounded run files at known
round boundaries (excluding mutable report and resumption archives). New public
`reconcile_harness` rechecks original input paths, candidate/checkpoint files,
recorded round structure, selected/exported source and native owner/policy without
inference. Generating/evaluating, changed/missing files, foreign/unavailable owner,
changed native policy and unverifiable legacy report remain blocked. No assertion
of remote effects or tamper-proof local reports.

`resume_harness` requires a different verified previous owner for unfinished work,
archives exact original bytes (matching orphan archive allowed), retains completed
rows/earliest best/source feedback and runs only later originally fixed rounds.
Finished verified reports return without new trials. At most8 resumptions; new
invocation's bounded budget is explicit. No automatic retries of interrupted
rounds or original prompt, no human-confirmation wait. EN/JA recipes document API.

Real-process controls cover boundary interruption, input/candidate/policy changes,
unknown evaluating state and legacy missing identity: blocked cases consume only
parent calls, no generator/child or round2 source. Positive continuation preserves
round1 and chooses it on equal score. Actual native daemon SIGKILL after first
round then explicit queued resume passes, first job stays unknown, only second
round runs and native counter settlement is5 calls. This is fixed-response testing,
not new paid inference or automatic daemon builder scheduling. Evidence:
`eval/evidence/native-builder-resume-offline-1/`. Sequential Cargo all/default/minimum,
strict all-target/all-feature Clippy, Full build and actual SIGKILL control pass.

Next add typed builder continuation and durable queue report registration so daemon
policy can discover boundaries after owner loss without a new parent prompt. Then
connect accepted repaired source/deployment continuation. Whole original Full v1,
unknown-effect resolution, Python removal, distributed/resource/topology/Pi/quality
and remaining acceptance gates stay open; prior registered actual run remains frozen.

### Native daemon discovers and schedules typed builder continuation

Builder registers each native report against its actual running queue owner before
model generation; resume registers against the new owner. Native registration
validates confined report kind/location, workspace/session/PID and16-report bound.
Queue supports mutually exclusive harness_resume/pipeline_resume paths, rejects
invalid/escaping paths and exposes harness report/continuation/outcome metadata.
Typed harness continuation calls parent Lua directly, so only remaining generator
and child requests use inference; original parent prompt is never replayed.

Default Lua policy independently persists bounded builder recovery chains (max8
assessments), discovers unknown owner-lost jobs, preserves original outcomes and
never retries returned blocked/failed recoveries. Main/decision reservation and
native unused-grant settlement apply unchanged. API status and Web queue display
harness outcomes. EN/JA recipes updated. Accepted source deployment after builder
recovery is not yet automatically chained; this is builder continuation itself.

Actual SIGKILL controls now exercise automatic discovery rather than enqueueing a
new model-selected resume request. Verified boundary consumes only3 native calls
(generator plus child tool/finish), first round unchanged/earliest best retained,
original job unknown and typed resume finished. Changed candidate and interrupted
trial both return blocked with0 model calls, unchanged report and no round2 source.
Typed path/ambiguous-type negatives pass. Existing pipeline owner-loss, repeated
crash, changed input and persistent request ceiling controls also pass: combined9
controls,18.808s. Sequential all/default/minimum Cargo, strict all-target/all-feature
Clippy and Full build pass. Final embedded UI syntax and Full rebuild pass.
Evidence `eval/evidence/native-daemon-builder-recovery-offline-1/`. No real inference.

Next connect accepted builder result to declared downstream deployment without
replaying the original job, preserve uncertainty and budgets across further owner
loss, then register a distinct combined integrated real-model recovery condition.
Remaining Python removal, distributed/resource/topology/Pi/quality and entire
original Full v1 objective remain active. Do not rerun historical frozen plans on
current changed native sources/binary.

### Declared accepted-source deployment survives builder and pipeline owner loss

Builder specification may add deployment={specification,step}. Before generation,
parent snapshots the declared pipeline and native identities for its other plugin
sources/external input files, alongside original training inputs. Only full case
acceptance dispatches it: replace exactly the declared step's plugins with verified
best.lua, preserving all other pipeline policy. No implicit failed-trial retries or
new approval flow. Same invocation's remaining shared request/child ceilings apply.

Builder saves dispatch intent, then native pipeline writes/registers its manifest
and invokes an internal created callback that durably saves the builder's pipeline
link before child execution. After owner loss, typed builder recovery finishes
remaining rounds and starts pending deployment; if a linked deployment was
interrupted, existing pipeline reconciliation resumes only verified pending work.
Completed pipeline reconciles builder deployment status without model calls.
Missing link dispatch remains unknown without starting a replacement. Failed or
unknown child effects are never automatically replayed. Compact typed summary
exposes deployment status/path/reason, not the entire pipeline document. EN/JA
recipes and build_harness tool description document the optional declaration.

Actual native daemon controls: kill after builder round1, recover round2 and deploy
accepted earliest source; kill that new owner after first downstream step, recover
only tail then reconcile builder with0 further model calls. Changed deployment
file blocks before inference. Existing source-change/unknown-trial and pipeline
recovery/request-ceiling regressions pass. Initial combined13 tests had12 passing
recovery tests and two subcase failures in the new standalone acceptance fixture.
That fixture incorrectly used task finish for ordinary parent, then read the
--json stream as task JSON/unwrapped events. Preserve all diagnostics. Corrected
to ordinary assistant response and native {session,event} envelope; final acceptance
control (accepted7calls, rejected5, missing-link assessment2/no replay) passes.
Earlier six builder recovery controls also pass. No paid inference or regrade.

Sequential Cargo all/default/minimum, strict all-target/all-feature Clippy and Full
build pass. Final Full-only missing-link guard was followed by all-feature suite
and Full rebuild, then actual controls above. Evidence and source hashes:
`eval/evidence/native-builder-deployment-offline-1/`.

Next preregister a distinct combined real-model six-stage repair/deployment
condition with explicit owner-loss injection, path resolution and immutable grading.
Current proof is scripted inference with actual native processes/SIGKILL/file tasks,
not that whole real-model acceptance. Remaining Python removal, distributed/quota/
Pi/topology/quality/TUI requirements and original entire Full v1 stay active.

### Six-stage runtime repair/deployment through actual owner loss: offline gate

Connected the original retained-source renamed-form repair and signed S3/OAuth
Drive six stages to declared builder deployment and actual SIGKILL after the first
evaluated repair round (regardless score). New evaluator-only TLS checkpoint uses
an explicit native parent action/hook, no Python product service or external
executor socket. Same frozen native configuration and broker remain across owners.
Original job unknown; failed initial pipeline assessment blocked with0 model calls;
typed builder continuation completes remaining round and declared deployment.

`test_native_daemon_runtime_revision` now includes recovered-declared variant:
actual TLS/browser/PDF/Docker/cloud bytes and independent original revision grading
pass (77.783s). Runner entrypoint daemon_builder_recovery resolves original builder
and recovered deployment session paths separately, verifies native registered link,
checkpoint archive digest and exactly one checkpoint visit. Live route verification
adds original broker request offset to new Runtime counters; original broker global
budget persists across owners. Runner fixed-response gate passes every check
(77.193s), native cleanup0; independent grading forgery controls5 pass. Evidence:
`eval/evidence/native-six-stage-builder-recovery-offline-1/`. No actual inference yet.

Plan `eval/evidence/native-six-stage-builder-recovery-plan-1.json` freezes current
binary/source, original models/fault/two rounds and declared downstream pipeline.
One actual attempt after commit+push only; global broker96 requests/200k tokens,
wall1,200s including owner-loss run setup. Queue lifetime reservation ceiling192
retains lost owner's whole96 and accommodates bounded replacement; this is not a
second model budget. Same parent broker enforces the one total inference ceiling.
New condition is owner loss plus declared deployment, not a retry/regrade of any
past result. Preserve all old failed/pass evidence. This does not inject unknown
trial effects, a second deployment crash, real cloud accounts, distributed/resource/
quality acceptance or whole Full v1 completion.

### Registered real-model six-stage builder owner-loss attempt1: PASS

Plan `native-six-stage-builder-recovery-plan-1.json` committed/pushed1db40c5 before
inference. One actual attempt:23 requests /56,074 measured tokens /316.338s under
one persistent native broker96/200k/1,200s budget. First retained browser failed on
renamed report input; first repair round evaluated/pass, then exact registered
SIGKILL. Original job stays unknown. Initial failed pipeline assessment returns
blocked with0 model calls; typed builder continuation uses15 calls for remaining
round and six-stage deployment. Original broker before resume8 +after15=23; native
per-step routes independently verify using the offset. No inference budget reset.

Training scores[1,1], earliest best1 retained. Exact pre-death report digest matches
resume archive; one checkpoint visit only, no original prompt or round1 replay.
Declared deployment link matches native registration. Six steps, independent PDF/
JSON/CSV/queried remote DuckDB, signed S3, OAuth refresh, Drive IDs/names/folders and
remote bytes, immutable sources/inputs, exact native tool counts/model routes and
retained-output secret scan all pass. Native cleanup0. Source and binary hashes
rechecked unchanged against registered plan after completion. No rerun/regrade.

Result `native-six-stage-builder-recovery-development-1.json`, interpretation1 and
retained training source/feedback/round candidates/generation/best, original
checkpoint archive and initial failed/deployed pipeline reports under matching
`-sources/`. Protected directory contains synthetic credentials: never publish it.
Selected generated browser source uses actual DOM snapshots/job inputs and native
browser receipts, no root mutation or direct-HTTP substitute observed.

This closes one registered real-model builder-crash/declared-deployment integration
condition, not whole Full v1: local cloud/site fixtures, six retained generated
harnesses with only download newly revised, one known completed-round death. Not
unknown-effect recovery, second real deployment crash, real account acceptance,
redundant distributed coordination, workspace quotas, complete Python retirement,
Pi/topology cost, TUI/actual Codex or same-model coding quality acceptance. Preserve
all prior successes/failures. Continue whole product work; avoid more equivalent
paid fixture repetitions merely to accumulate passing metrics.

### Python auth/login and Unix inference server entry points removed

Removed control/auth.py login callback server and CLI dispatcher; removed
control/broker.py Unix server/CLI/read_exact helper; deleted unused smoke.py,
worker_smoke.py and their own retired-marker test. No code relocated to evaluator
services. Libraries still imported by remaining legacy transport/fixtures are
explicit migration debt, not claimed removed or reclassified product runtime.

Remaining practice-matrix account-status CLI call now uses plan.native_controller
(selected/frozen by plan validation), checks process success and dict/status flags,
and never falls back to Python auth. Existing optional no-plan helper can select
HRNS_NATIVE_CONTROL_BINARY/default standalone; only matrix main uses the registered
path. Native compatibility test now checks known synthetic state cases directly,
preserving private-file/no-credential-echo and native resume-usage coverage without
calling deleted Python CLI. Historical README examples marked retired, SECURITY.md
and migration inventory describe current native controller.

Control127 tests /21 optional skips pass, native-controller and matrix14 controls
pass including selected executable/nonzero exit/invalid summary/pause checks.
Initial eval/control same-module discovery collision is retained; corrected control
search path exposed leftover deleted-smoke import, removed its obsolete test and
reran final suite. Evidence `python-auth-broker-cli-retirement-offline-1/` preserves
all diagnostics. No Rust/Lua change or actual inference; no Cargo rebuild needed.

Continue remaining auth/Broker/HTTP/executor/VM dependency removal, hard workspace
quota/distributed coordination, product TUI/actual Codex and Pi/topology/quality
requirements. Entire original Full v1 remains unfinished; do not perform another
equivalent paid six-stage run merely to accumulate passes.

### TUI startup failure keeps the user's unsent draft

Full's TUI restores the entered prompt if automatic native broker creation or
worker spawn fails before a turn starts. An actual PTY control with an invalid
broker option verifies the error is visible, the draft remains editable, no
session turn is recorded and terminal state is restored on exit. The 13 PTY
controls, sequential all/default/minimum Cargo tests, strict all-target Clippy
and final Full build pass. This is a local interaction repair; native Codex
conversation, remaining Python product paths and Full v1 acceptance remain open.

### Installed Codex code-mode boundary accepted by native gateway

Actual Codex CLI 0.164.0 (SHA-256 `d8990e3ee7acfbc26f91265b12a1a83f0fee40d0e0f8f1f40a37d4ec21f499cf`)
initially failed native `codex-native-v1` policy: it sends reasoning context
`all_turns` and a developer `additional_tools` catalog under `input`. Native
Rust validation now accepts only its bounded, pinned function/clock/collaboration
catalog, with exact position, no duplicates, and history calls tied to declared
names. Unknown groups/tools or old `clock` namespace bypass in code mode reject.
Older pinned Codex profile tests still pass.

An actual installed-client run against the native gateway with an empty private
auth store reaches HTTP 401 after one accounted request, with no provider attempt.
The optional regression uses `HRNS_CODEX_BIN`; seven Codex boundary/profile tests
pass. Sequential all/default/minimum Cargo, strict Clippy and final Full build
pass. Evidence: `eval/evidence/native-codex-code-mode-boundary-offline-1/`.
This is an offline request/auth boundary, not a completed Codex conversation or
quality result. Continue custom output and multi-turn client integration, plus
the remaining Python runtime, distributed/quota/Pi/topology/quality and Full v1
work. Do not rerun historical real-model plans as substitutes.

### One registered real Codex message through native gateway: PASS

The installed Codex CLI 0.164.0, native Full binary and current OAuth parent
were frozen in `eval/evidence/native-codex-gateway-plan-1.json`, committed and
pushed at `ecd24d9` before any inference. An empty-auth client/profile
preflight passed. One live attempt completed with the exact registered marker:
one native request, 9,381 measured tokens, 11.533 seconds, client exit0, one
assistant message and no tool item or workspace write. The client had no parent
auth store; the gateway capability was removed on shutdown. Frozen source
hashes remained unchanged. Result and interpretation are
`native-codex-gateway-development-1.json` and
`native-codex-gateway-interpretation-1.json`. No rerun/regrade.

This closes only one message-only real-provider client conversation. Codex
code-mode custom tool output and continuation, same-model coding quality,
remaining Python services, distributed ownership, hard workspace quota,
physical Pi/whole-topology measurements and the original Full v1 remain open.

### Registered ordinary Full TUI two-turn file workflow: PASS

Plan `eval/evidence/native-full-tui-live-plan-1.json` was pushed at `a4ef9fc`
before one real-provider attempt. Preflight included 13 existing PTY controls
and two scripted actual-PTY grader controls; a missing file and a wrong second
reply both failed their independent checks. The frozen Full binary opened its
ordinary TUI, automatically started one native broker, created the exact file,
then read it on the next instruction in the same session and returned the exact
contents. The session recorded `list`, `write` and `read`. Client exit0,
terminal settings restored, no approval wait and one broker were confirmed.
Usage: 5 requests / 15,725
measured tokens /31.872 seconds. The frozen source hashes matched. Result:
`native-full-tui-live-development-1.json`, interpretation1. No rerun/regrade.

This is a two-turn local edit/read acceptance, not the original always-on
six-stage generation/deployment, distributed redundancy, hard byte/inode quota,
Python retirement, whole-topology/Pi cost or same-model coding quality. The
legacy Standard evaluation runner still launches Python executor_server; its
workload depends on old sandbox/quotas and cannot be silently switched to the
current native Docker bind mount. Keep that migration explicit and equivalent.
