# Native always-on parent

Full can stay running, accept queued prompts, run the ordinary native parent (with
builder/deployment/pipeline tools), and return to idle without a Python fleet loop:

```sh
hrns --daemon /operator/hrns-queue --root /project --config /operator/worker.json
```

The queue directory must be outside the workspace. Its parent directory must exist;
hrns creates the queue itself if needed. For automatic OAuth routing, authenticate
once through the existing `hrns control login` flow. The same native inference broker
as the TUI starts for each job and stops afterward. Explicit endpoint/socket routes
and `--fixture` also work. `--no-exec` and `--read-only` remain explicit restrictions;
otherwise jobs use the ordinary full-access defaults. No approval prompt is added.

Submit a job from corpd, another process, or the terminal:

```json
{"id":"monthly-invoices","prompt":"Build and run the invoice pipeline in this workspace; inspect its uploaded results."}
```

```sh
hrns queue /operator/hrns-queue enqueue /operator/job.json
hrns queue /operator/hrns-queue cancel monthly-invoices
hrns queue /operator/hrns-queue status
hrns queue /operator/hrns-queue result monthly-invoices
```

Queue record writers wait up to 300 ms for a temporary local `queue.lock`
holder. A longer hold returns `queue is busy; retry` without changing the
record; the CLI and daemon do not wait indefinitely. If the daemon exits while
it has a running job, the next owner marks that job unknown and does not replay
its possible external effects. Check the saved job before submitting new work.
The CLI `queue status` includes the observed `owner_active` flag. When it is
false, both `queue status` and `queue result` display a saved `running` job as
`unknown` with `recorded_status: "running"` and an effect warning. These are
read-only observations; the durable record is reconciled by the next owner.

Ordinary Full TUI startup creates a private per-workspace queue at
`~/.hrns/queues/<workspace SHA-256>` without starting a parent. The first
queued tool call or `/queue`, `/pipeline` or `/harness` submission starts a matching native parent;
opening the TUI again restarts a stopped parent when that queue has unfinished
jobs. Opening an idle TUI or making an ordinary chat turn does not start a parent.
The first `queue_job`, `queue_pipeline` or `queue_harness` call asks the TUI to start it.
Ordinary Full Web startup attaches to the same private per-workspace queue.
Opening an idle Web page does not start a parent; the first Web queue submission
starts one, and reopening Web starts one for unfinished jobs. An explicit
`--web-queue DIR` still selects an operator queue; `--no-queue-autostart`
leaves parent startup to the operator. If the default queue is unavailable or
its record cannot be read, Web sessions remain available and Fleet reports the
queue error; no job is replayed. An invalid explicit queue remains a startup
error.
The queue must remain
outside the workspace; if HOME makes that impossible, select an external path.

Full TUI can attach to the same queue with
`hrns --root /project --queue /operator/hrns-queue`. The TUI starts a stopped
native parent for this queue; `--no-queue-autostart` selects an externally managed
parent instead. `/model` lists the current model and the models granted by the
startup configuration's `elastic.models`; `/model NAME` selects one for later
foreground turns without restarting the shared inference broker or its budget.
The choice lasts for this TUI process. A later queued job is bound to the
selected model policy, so an already active parent with a different model
cannot claim it. Its `/queue PROMPT` command enqueues a separate job without
blocking the terminal; `/queue --id NAME PROMPT` chooses an explicit id for
operator tracking. `/queue --in 10m PROMPT` schedules it ten minutes from now;
`s`, `m`, `h` and `d` units are accepted up to 30 days, and `--id` may appear
before or after `--in`. `/jobs` shows the approximate remaining wait and opens selected results in a
bounded, scrollable view without appending them to the conversation. Both the
list and an open job detail refresh once per second while preserving selection
and scroll position; `r` requests an immediate refresh. An opened report stays
at its reading position until the operator returns to the job detail. A queued
job bound to a different parent policy is labeled `実行親の設定待ち` and its detail
explains why it cannot run under the currently active parent. New TUI submissions
check an active parent's policy before saving a job and leave the draft editable
on mismatch; jobs saved before a different parent became active remain visible.
The
`/pipeline [--id NAME] PATH` command runs a saved pipeline specification through the
same validation and hash-pinned snapshot path as Web. A failed submission leaves
the command editable. `/harness [--id NAME] PATH` queues a saved builder
specification for native generation, measured training and any declared
deployment. It also retains the command on submission failure. An externally
managed parent may be started later; queued work remains visible until it is
claimed. If a parent is active but unready or configured differently, the TUI
refuses a new submission. Jobs submitted
from that TUI produce one conversation
notice when they finish, fail, are
cancelled or become unknown; failed notices include bounded error context, and
the detail view shows the recorded error. A watched job also reports once when
an active native parent starts running it; this does not certify completion. In the
connected TUI, the foreground agent can also call `queue_pipeline` with a saved
`specification` path and optional `id`. It validates and freezes the specification
while the foreground worker owns the workspace, then the native parent runs the
child after that turn releases the lock. The agent receives the job id and
snapshot path; the TUI watches the final queue outcome. The tool is exposed
when TUI queue autostart is allowed or a matching parent is already ready.
While the foreground worker holds the workspace lock, a matching parent may
report `waiting` with reason `workspace in use`; the tool can enqueue then,
and the parent runs the job after the worker releases the lock. A blocked or
differently configured parent is still refused.
`queue_harness` similarly queues a saved
builder specification while the foreground worker owns the workspace, and the
native parent starts it after that turn releases the lock.
`queue_job` submits a bounded general task and yields the foreground turn so the
parent can acquire the workspace. Optional `inputs` names up to 64 existing
workspace files. The TUI worker records their byte counts and SHA-256 receipts;
the parent rejects missing or changed bytes before inference. Names only in the
prompt are not pinned. Keep dependent run–inspect–repair–redeploy steps in one
parent job when later paths rely on that job's session. The original TUI
conversation resumes after a terminal result.
A later foreground turn can call `queue_job_result` with the job id to inspect the recorded job status and
pipeline or harness outcome, acceptance and deployment status. It works even when the native parent is absent, reporting
an orphaned running job as unknown; it never replays the job.
For jobs queued by the foreground agent, the TUI automatically starts a follow-up
turn when the native job reaches a terminal state. The follow-up asks the agent
to inspect a bounded summary of the persisted status, outcome and latest report
paths. The agent can call `queue_job_result` for more detail, without spending an
extra tool round just to learn the basic outcome. A returned queue job does not
mean the pipeline completed, or that a builder candidate was accepted or deployed.
For a general job that observes an exhausted native inference broker, the
record retains `status:"returned"` for the worker process and separately reports
`agent_outcome:"partial"` with `agent_reason:"broker_budget_exhausted"`. A worker
stopped by its own token threshold reports `agent_reason:"token_budget_exhausted"`.
Callers should treat that work as incomplete and inspect saved effects before
continuing. The queue does not replay it automatically.
The originating session retains its pending watches across TUI restarts. A TUI
started parent continues after the terminal closes. The TUI retries a transient
result read failure while retaining the watch, and records a follow-up start
before the next agent turn to avoid replaying that result on another restart.
If that start record succeeds but the worker then cannot start or exits abruptly,
inspect `/jobs` or `/job ID`; automatic delivery is at most once, not guaranteed.
The TUI preserves a typed draft, gives an explicit user prompt priority,
and stops after eight chained follow-ups. Operator `/queue`, `/pipeline` and `/harness`
submissions continue to produce notices without model follow-up.
In the
job list, `c` cancels a queued job or requests a running owner's stop. A stop
request does not undo effects already performed; the list shows `stopping`
until the owner records an outcome. `/jobs` is also available during a foreground
TUI turn.
Queue ownership, workspace binding and unknown-outcome handling use the
same native queue API as Web. The job list refreshes about once per second, retains
the selected job and can be refreshed immediately with `r`. A returned queue job
also shows a separate pipeline or harness outcome when one exists; `returned` alone
does not mean that its deployment completed.
The TUI verifies an active native parent's effective configuration, authority and
selected plugins before it enqueues a job, including with `--no-queue-autostart`.
If they differ, the draft
stays editable and the operator must use a matching parent or a different queue.

Enqueue works while a job is executing. IDs are unique for the life of the queue:
1–40 ASCII letters, digits, underscores or hyphens. Prompts have at most 16 KiB.
The bounded active queue holds at most 128 jobs, including finished jobs that have
not been archived, and its private record has a 2 MiB limit. There is no silent
eviction or automatic reuse of IDs. An explicit Lua policy can archive terminal
jobs; `result ID` reads either an active job or its archive. A new queue gets a separate session
namespace. Status/result omit the original job prompts but include response/error summaries.
`/job ID` opens an active or archived durable result directly. Its detail view
lists recent pipeline, harness and deployment report paths for `/open`. Press
`o` to open the latest saved pipeline report through the confined local file
viewer; Esc returns to the same job detail, and a second Esc returns to the
conversation. If no pipeline report exists or it cannot be opened safely, the
detail stays visible with an error. Press `r` to reread the saved result without
a model turn. A failed refresh keeps the previously shown body and displays the
read error.
When a Runtime starts, its returned or failed job also records `usage` with main
model requests, tokens, estimation/completeness flags and decision-model counts.
This survives broker teardown and archival. A startup failure before Runtime exists
has no usage receipt; absence never means zero cost.
The private record and normal worker session contain the task text.

`cancel ID` atomically marks a queued job cancelled before claim. Repeating it
is harmless. For a running job with a live local owner, it records a stop request
and returns `stopping`; the owner interrupts its worker and then records the
outcome. Inspect `result ID` for the terminal status. Effects may already have
occurred and are not rolled back. An ownerless recorded-running job or a completed
job cannot be stopped this way. Web Fleet offers Cancel for queued jobs and Stop
for running jobs when the Web invocation can submit work.

## Scheduling and budgets

Embedded `lua/daemon.lua` selects the oldest queued job, one per wake. It waits one
second after a selected job and five seconds when idle. No inference is spent on
idle polling. Per-job worker limits are the ordinary configuration limits; each job
gets a fresh provider/budget and its own persistent session. A returned response is
capped in the queue; the full conversation/events remain under the workspace's
`.hrns` directory. The queue records the session name. Multiple jobs can use the
workspace and its persistent memory sequentially.

Web **Save and queue**, TUI `/pipeline`, and the connected TUI agent's
`queue_pipeline` submit a typed `pipeline_start` job with the saved
specification path and SHA-256. The daemon checks the exact snapshot bytes before
dispatch, then calls the embedded Lua pipeline runner directly. Submission also
pins bounded SHA-256/byte receipts for every declared external input and Lua
plugin; changed or missing dependencies fail before child dispatch. The saved
receipts are also checked against the Lua plugin bytes actually read and the
external input receipts captured before child dispatch. Child input copies
retain their SHA-256 verification. The files remain in the workspace, so
callers must keep them available. Unrelated writers can still race after a
check, but changed copied inputs are refused before child inference.
The queue records the pipeline outcome separately from the job's `returned`
status; a returned job can contain a failed or partial pipeline report. The browser
can close after submission. The ordinary queue `prompt` path remains available
when the parent should decide how to perform a task.

The Full TUI agent's `queue_repair_chain` submits a typed `repair_start` job.
The parent pins the saved pipeline and fixed repair specification, their declared
inputs/plugins and a copied six-field request in `repair-jobs/<job-id>.json`.
The daemon checks these bytes before dispatch and runs the embedded Lua chain
directly. The job records `repair_chain_outcome` and any accepted suffix plan.
When the stopped step and every fixed training case ran only parent-observed
commands in the same pinned, network-disabled local Docker image, all containers
were cleaned, and the stopped step published no artifact, the same parent runs
the pinned suffix in this job. It records `repair_suffix_report`,
`repair_suffix_outcome`, and `repair_confined_effects_verified`; the failed
step's isolated command is repeated, but no completed prefix step is replayed.
Otherwise the job returns `plan_ready` with the suffix unrun for effect
assessment. The queue retains a bounded `repair_effects_reason` from the native
repair chain (for example, missing isolated command receipts or a possible
published output), and TUI/Web job details show why automatic continuation
paused. This reason is a failed proof condition, not an assessment that a
manual rerun is safe. Unknown effects never authorize automatic execution. A source job
must have returned with `repair_chain_outcome=plan_ready` before its saved plan
can be submitted as a followup; a running, failed or unknown source is refused
even if its plan bytes were already written.
A source job
with a saved suffix report or a second pipeline execution intent cannot submit
the same plan again through the queue. If the suffix started but failed before
writing a report, the outcome remains unknown; TUI and Web suppress the manual
repair action until its effects are assessed.
The source must also retain one matching start intent and returned report for
each recorded failed pipeline plan. Missing, extra, duplicate or unmatched records
leave suffix-start state unknown and block queue submission; the Web result and
repair action use the same native assessment.
The parent records SHA-256 receipts for the failed-pipeline and accepted-training
reports alongside each repair plan. At submission and again before dispatch,
both reports must retain those exact bytes and the expected kind and run identity.
Missing, changed or older unpinned reports suppress the action and block
publication. This checks local report evidence, not the outcome of external effects.
The Full TUI's automatic follow-up also carries this possible-start marker
and marks the saved plan as not eligible for explicit rerun, so a model resuming
the conversation sees the same uncertainty as the queue and operator UI.
All typed submissions from a TUI worker attach the native parent's policy ID
that was checked before enqueueing. The worker's temporary inference broker
configuration does not become the queued job's policy; otherwise the owner
would leave an apparently accepted job queued indefinitely.
The TUI submission path checks the active owner's policy again while writing
the durable queue record. If the owner disappeared or changed policy, submission
returns an error instead of a successful-looking queued job. General queue
clients can still submit jobs for a future parent policy.

TUI `/harness` and the connected agent's `queue_harness` submit a typed
`harness_start` job. The original builder JSON is copied to
`harness-jobs/<job-id>.json` and pinned by SHA-256. The daemon checks those
exact bytes before any generation request, then calls embedded Lua
`build_harness` directly. A changed or missing snapshot fails without starting
generation. Submission also pins bounded SHA-256/byte receipts for declared
training inputs, revision source/feedback, deployment specification, non-target
plugins and external pipeline inputs. The daemon checks them before generation;
the builder also checks the revision/deployment text it actually reads and the
receipts it captures for training inputs. Accepted-source deployment carries
those receipts into its pipeline's plugin/input checks. The files must still be
available for execution; unrelated writers can race, while child input copies
retain SHA-256 verification. The job records its builder
report, `harness_outcome`, `harness_accepted` and any
`harness_deployment_outcome` and `harness_deployment_report` separately from
queue status. The deployment report path is also included in automatic TUI
follow-ups, so the agent can inspect the downstream outcome directly. A returned job does
not by itself prove accepted source or completed deployment. Interrupted work
uses the existing typed builder continuation; unknown effects are not replayed.
Web Fleet can preview a saved builder specification and submit the same typed
job. Preview and submission run the embedded builder's pre-generation validation
without inference or workspace writes. The preview hash must still match at
submission; a stale preview cannot queue changed JSON. The daemon validates
again when it runs; references can change before that point.

`--daemon-policy /operator/schedule.lua` replaces the scheduling function. The file
must be outside the workspace, at most 16 KiB, and return a function:

```lua
return function(snapshot)
  for _, job in ipairs(snapshot.jobs) do
    if job.status == 'queued' then
      return {job = job.id, delay_secs = 1}
    end
  end
  return {delay_secs = 5}
end
```

The snapshot includes queue state, prompts and prior bounded results, not credential
configuration. The policy gets table/string/math libraries, no OS/network facilities,
4 MiB memory and 200,000 Lua instructions. It can select only a queued job and a delay
of 1–3600 seconds. It cannot reset terminal states or widen worker authority. Rust
validates its decision before atomically claiming a job. This is where optional
higher-level scheduling policy belongs; default scheduling does not await people.

`--daemon-wakes N` stops after N polling iterations (including standby iterations);
zero, the default, runs until interrupted. SIGINT/SIGTERM/SIGHUP request cancellation
and stop. Native tool/provider limits bound the current operation; stop is not a
promise to cancel a remote side effect already in flight.

## Pipeline continuation after owner loss

While a queued parent creates a pipeline, the native Runtime registers its actual
report path in that job's private `pipeline_reports` before child dispatch. It
checks the queue's canonical workspace and running job/session/owner binding.
Paths are confined relative report paths; at most 16 distinct reports per job.
This association does not guess a run path from a prompt or process ID.

After owner loss the original job stays `unknown`. The embedded policy can reserve
a separate typed job for each registered report, atomically with its policy-state
marker and claim. It never replays the original prompt. A typed submission is:

```json
{"id":"continue-invoices","prompt":"Continue the recorded invoice pipeline",
 "pipeline_resume":"runs/invoices-queue-SESSION-1/report.json"}
```

`prompt` is a description for this job; `pipeline_resume` chooses native parent
Lua continuation instead of a fresh parent model turn. The parent calls
`resume_pipeline` directly: ownership, executable/policy and input/source/artifact
checks decide whether only the pending tail may run. Only those child stages use
inference. A blocked assessment returns immediately without a model turn or human
approval. Actual remote effects and unknown stages are not inferred or replayed.
The compact result is in `response`, with a separate `pipeline_outcome`; Web shows
that outcome instead of treating `returned` as pipeline completion.

Default recovery is bounded to eight continuation assessments per original report,
across the whole recovery chain. If a continuation owner is lost, its job remains
`unknown` and another typed continuation can assess the same report. Each successor
retains the chain count, including after old jobs are archived. Completed prefixes
remain unchanged; any running/unknown stage blocks further execution. Returned,
blocked, failed or cancelled jobs are not retried. Historical boolean recovery
markers retain their original single-assessment bound rather than guessing a count.
Native pipeline resumption independently remains capped at eight and checks every
attempt. Operator scheduling overrides the embedded policy.
The queue limit, policy-state limit and per-invocation budgets still apply.
An optional native queue-lifetime request allowance is described below;
distributed coordination is not established here.

### Queue-lifetime model request allowance

An operator config can set `daemon_max_requests` (1 to 1,000,000,000; default 0
means unset). Before each job, Rust atomically reserves its entire `max_requests`
plus the `elastic.decision.max_calls` allowance with the queue claim, before any
model call. If another hrns worker holds the workspace, the job stays queued
without a reservation until the lock is available. Parent and delegated child main-model calls share that invocation's
Provider limit. When a Runtime returns normally, Rust reads its own main/decision
counters and atomically saves the completion, per-job `request_settlement` and
unused allowance refund. Model response text cannot choose these counters.
Failed initialization, errors, cancellation and owner loss retain the entire
reservation. This bounds native Provider call grants, not HTTP retry attempts,
tokens or money. The per-job `usage` receipt reports observed tokens separately;
it cannot refund grants. Existing per-invocation token thresholds still apply.

Version2 records cumulative `granted`, `refunded`, `settled_calls` and current
`reserved` (known consumed calls plus unresolved reservations). It checks
`granted = reserved + refunded` and `settled_calls <= reserved`. Version1 ledgers
upgrade conservatively: all old reservations remain, even for completed or archived
jobs with response text claiming zero usage. Old binaries reject version2 at claim.
Reloaded per-job configuration cannot enlarge main/decision limits beyond the
already reserved grant; this is checked before Runtime/plugin initialization.

The native `request_budget` ledger survives owner loss and job archival; Lua policy
cannot reset it. Restart may tighten a recorded ceiling but cannot increase or
disable it. A queue with historical unreserved activity cannot acquire a retroactive
lifetime ceiling; use a fresh queue. If the full next grant does not fit, no job or
recovery reservation is created or claimed, and the parent remains available for
monitoring. The pending work is retained. The queue API and Web display reserved
allowance, cumulative unused refunds and next-grant exhaustion; stdout emits `daemon_budget` when exhaustion is first
observed. There is no approval wait or automatic budget increase.

For example, with `{"max_requests":8,"daemon_max_requests":16}`, a normal return
after two calls retains two and refunds six. Two crashed invocations instead retain
all sixteen. The full next grant must still fit: unused remaining allowance smaller
than eight cannot start that invocation. Smaller invocation grants must still satisfy
native pipeline policy identity. This request allowance is not per-token/currency or distributed
accounting, automatic grant narrowing, or binary-upgrade pipeline migration.

### Queue-lifetime token threshold allowance

An operator can also set `daemon_max_tokens` (1 to 1,000,000,000,000; default
0 means unset). At claim, Rust atomically reserves the root worker's entire
`max_total_tokens` threshold alongside the request grant. A failed claim
reserves neither. On a normal return, complete measured native Provider usage
refunds unused tokens. Failed, cancelled, interrupted, estimated or incomplete
usage retains the full reservation. Decision-model calls have a separate request
count, but their reported total tokens now consume the same worker threshold;
input-only or missing decision usage is estimated and prevents a refund. If a
reported total contradicts measured input plus output, the larger value is
charged to the shared threshold. Main and decision total/component/alias
contradictions are estimated and cannot refund a grant. Worker-wide arithmetic
overflow also makes cumulative usage estimated and records
cumulative_token_overflow; a normal terminal return cannot erase that provenance. When a final request crosses its
threshold, its native accounted excess (including uncertain/estimated usage) is
recorded as `overshoot` on returned and failed jobs and counts against subsequent
claims. Settlement records `accounted_tokens` separately; `measured_tokens` stays
null and `settled_tokens` does not increase for uncertain/incomplete usage. This
preserves a conservative obligation without presenting it as measured billing.
The overshoot cannot be prevented or refunded retrospectively. The queue status,
TUI Jobs view and Web queue status show the ledger and pending exhaustion.

A checked accounting-counter overflow now persists a root `accounting_fault`
(version1, kind counter_overflow, first failing scope) in the same queue write
that retains the completed/failed job result. Affected local operations are
request/token reservation, returned request/token settlement and aggregate usage.
Their old numeric counters are retained; no wrapped or invented exact total is
published. Both budget statuses become `accounting_blocked`, and all future
claims stop even with an unset lifetime ceiling. Existing queued work remains
queued. Usage-total overflow also marks historical_unknown so a retained partial
sum cannot be mistaken for complete history. Non-overflow errors still fail.

The fault survives reload, owner restart and archival, is exposed in queue/Web
status and budget displays, and ordinary guarded queue updates cannot clear or
replace it. Housekeeping without a job claim can still archive finished jobs.
There is no automatic reset or migration from an unrepresentable obligation;
reconciliation/migration remains separate work. This is not protection against a
privileged operator deleting the private queue record, and does not establish
cross-host or currency accounting.

The ledger survives owner loss and archival, and its configured ceiling can
only tighten on restart. Historical activity without reservations cannot
acquire a retroactive ceiling; use a fresh queue. This bounds future root
worker token-threshold grants on one local queue. It is not a strict token or
currency spending cap, does not price models, and does not include independent
child-provider usage outside this worker. Full product cost and cross-host gates
remain open.

At a Full turn boundary where the native broker reports no remaining request
or token allowance, the worker saves a `partial` result sourced from the budget
guard without calling the model again. The session remains resumable. The TUI
shows that partial result even when the headless worker exits nonzero and
restores it on reopen; the queue keeps its structured partial outcome.

Full's automatic Responses broker also binds `max_output_tokens` to the
parent's configured ceiling (default 32,768 for Full). This limits generated
tokens in one response, including reasoning, and may yield an incomplete
response if reached. It does not make the cumulative input/output token
threshold or currency allowance strict. See the [Responses API reference](https://developers.openai.com/api/reference/resources/responses/methods/create).
The native broker now handles a terminal `response.incomplete` separately:
partial tool items are discarded, `max_output_tokens` is reported as an output
limit rather than a generic stream failure, and reported total usage replaces
the reservation when present. Missing usage stays estimated. No incomplete
request is retried automatically; the TUI saves a distinct exit reason and
does not claim a final answer.

Actual-process controls use fixed model responses: daemon SIGKILL after a saved
first-stage checkpoint, restart, exact prefix reuse and second-stage output; changed
input blocks with zero inference; another restart creates no duplicate recovery.
An additional three-stage control kills two consecutive owners after durable
checkpoints: only the next stage runs on each restart, both archives and prefix
rows remain exact. Policy controls exhaust eight owner-loss assessments and verify
blocked results and archived predecessors do not reset the bound.
This is not a real-model daemon recovery acceptance or Full v1 completion.

## Reservations and periodic coordination

An enqueued job may include `not_before`, an integer Unix timestamp in UTC. Rust
checks that time again when claiming the job; even a custom policy cannot claim it
early. The embedded FIFO policy skips future reservations while ordinary due jobs
remain eligible. The clock is wall time, so clock changes affect reservations.

Scheduling snapshots now include `now` and optional persisted `policy_state`.
In addition to `job` and `delay_secs`, a policy may return:

- `enqueue={id=...,prompt=...,not_before=...,pipeline_resume=...}`: at most one new job per wake, under
  the same validation and ID-deduplication rules as CLI submissions.
- `archive={"terminal-id", ...}`: up to eight distinct terminal jobs. Queued and
  running jobs cannot be archived. Omit it or use an empty table for none.
- `state={...}`: replace the policy's persisted state with an object of at most
  16 KiB. Omitting it preserves the prior state.

The selected `job` can be the newly enqueued job if already due. All decisions are
validated before committing. Reservation, policy state, archive removal and claim
share one atomic queue commit, and no model call occurs before it succeeds.
All selected archive receipts are checked for size and existing-byte conflicts
before any receipt is written. The parent also counts existing private archive
records plus the selected batch and refuses a new record above 4096 records or
64 MiB of logical file bytes. A matching receipt remains valid for crash
reconciliation even when the older archive set is already over that limit.
Immutable archive receipts are written/fsynced first. A crash before the queue
commit leaves the old terminal entry intact; matching receipts make that archival
step idempotent on restart. IDs in archives cannot be submitted again. Archives
contain the full bounded job record (at most 64 KiB), including its prompt, session,
response/error and unknown outcome. They are private files, not model-visible state.
The `archived_jobs` counter counts committed moves out of the active queue.

The supplied operator policy implements periodic parent coordination:

```sh
hrns --daemon /operator/hrns-queue --root /project \
  --daemon-policy /installed/recipes/daemon_checkin.lua \
  --config /operator/worker.json
```

The Full TUI can start that same parent with the selected policy:

```sh
hrns --root /project --queue /operator/hrns-queue \
  --daemon-policy /installed/recipes/daemon_checkin.lua
```

The TUI starts the parent if needed and shows its check-ins in `/jobs`. A policy
selected on the TUI must match the policy identity of any parent already owning
the queue; `--no-queue-autostart` only attaches to an existing matching parent.

Customize its objective and `interval_secs` for the deployment. It runs a check-in
immediately, archives the prior terminal check-in, then reserves the next one five
minutes after observing completion. Reservations and sequence numbers survive
restart. Each invocation has a new ID/session and a bounded excerpt of the prior
unverified result; an interrupted invocation is archived as unknown and that fact
is passed to the next check-in. This starts a new inspection, not a replay of the
old invocation. Missed intervals do not create a burst of catch-up jobs. Ordinary
queued work remains eligible between check-ins. Individual invocations retain the
normal worker budgets; selecting this policy explicitly enables ongoing work and
ongoing per-invocation inference budgets.

The default FIFO policy still does not create jobs or archive results on its own.
Archives have the application-level aggregate cap above; worker sessions and
other private records can still grow on disk, and there is no filesystem-level
quota or pruning. Write failures stop the transaction without discarding the active
terminal result. Archives also serve as the ID registry: retain them while reusing
the same queue. The scheduling template has not yet had a registered live-model
evaluation of remote-child coordination; its lifecycle is verified offline.

## Ownership and recovery

Two instances may watch the same queue on the **same host**. The kernel file
lock serializes local ownership, and a renewable coordinator lease fences
claims and publication. If a daemon loses its lease, it drops local ownership
and returns to the normal acquisition loop. Any daemon that takes ownership
must obtain a fresh generation and reconcile the queue before claiming jobs.
Running jobs that lost their owner become unknown, and queued jobs remain
eligible. The lease renewal error is logged. Process exit also releases the
local lock so a standby can acquire it. The queue remains bound to the same
canonical workspace. This local recovery path is separate from cross-host
ownership.

An operator may give the queue a stable logical identity with
`--queue-workspace-id NAME` on `--daemon`, Full TUI `--queue`, or Web
`--web-queue`. The same ID is forwarded to the detached parent and foreground
worker and stored in the queue record. A different ID is rejected before that
process may use the queue. Without the option, a local identity is derived from
the canonical workspace path. Existing records gain the identity when reopened
for the same path. The canonical path binding remains enforced even if two
invocations supply the same logical ID; this option does not enable cross-host
ownership. The later protocol is specified in
`docs/distributed-owner-design.md`.

`--queue-node-id NAME` may be supplied to the same queue-enabled entry points.
The detached parent records it in its recovery state and in each job it claims;
the Web queue status shows the active node and exposes claimed-job provenance.
It is provenance for the selected
parent, not a lease, host authentication or a permission to claim the queue.
Without the option, the node remains unspecified in historical job records.

Each successful local owner acquisition also increments a durable generation.
New claims record it. A job from an older generation cannot append run intents,
reports, repair plans, request settlements or a terminal queue result; the
execution monitor requests cancellation when the generation changes. Web status
shows the active generation. This fences local queue writes. An already
dispatched external effect may still finish after ownership loss and remains
unknown until independently reconciled. This counter is not a distributed
coordinator grant.

Full TUI `/jobs` shows the connected parent's recorded node and generation.
`/job ID` shows the node and generation saved with that job, including after
owner loss. Older jobs without those fields remain unlabeled.

Claims and results use private, atomic, fsynced record replacement. If the owner
stops before saving a result, the next owner changes `running` to `unknown` and
never automatically replays it. Before claiming any new job, the owner takes the
workspace lock and runs native Docker recovery even when the queue is empty.
A busy workspace leaves recovery `waiting`; a failed recovery leaves it `blocked`
with a bounded error. Jobs remain queued, no model is called, and recovery retries
every five seconds. Recovery never steals the workspace lock or clears an unresolved
executor record. The same recovery check runs again after each job, before another
job can be claimed. A successful cleanup sets recovery `ready` and retains the unknown
command outcome for the next worker's model context. This also runs with `--no-exec`:
it cleans an already authorized command rather than granting a new one.
Other queued jobs can then continue. Worker startup retains its own recovery check;
unknown remote effects still require reconciliation by the parent/corpd. Merely
reading status does not infer process liveness from a saved `running` state.

Statuses deliberately distinguish execution from business acceptance:

- `queued`: not claimed yet.
- `running`: durable invocation intent, not proof that a process is currently alive.
- `returned`: the parent returned a response; this does not certify artifact or
  remote-operation correctness. Inspect pipeline receipts and independent checks.
- `failed` / `cancelled`: execution did not return normally; effects may have occurred.
- `unknown`: the earlier owner stopped without a durable result; no automatic replay.

The automatically started inference broker receives its actual parent PID and
checks the kernel parent relationship. If that relationship disappears, it stops;
an unresponsive in-flight request is forcibly terminated after five seconds. Its
existing durable inference intent preserves uncertainty. Manual standalone brokers
keep their independent lifetime unless `--parent-pid` is explicitly supplied.

Remaining scope: distributed/SSH takeover, live remote-child coordination,
extended retention/session pruning, unknown-step/remote reconciliation, repeated recovery policy
and global cross-wake quotas. Native scratch cleanup and guarded pending-tail continuation
are implemented as described above. This queue is not a complete replacement for every
legacy fleet feature, and Full v1 is not declared finished.

## Evidence

`eval/test_native_daemon.py` uses native processes with scripted fixtures/local HTTP:
idle startup and later enqueue, actual scoped pipeline execution, custom Lua ordering,
replay refusal, instruction bounds, workspace binding, two competing parents and real
SIGKILL takeover after a file effect, and broker termination after its parent dies.
With `HRNS_NATIVE_DOCKER_IMAGE` set to an installed immutable image ID, the opt-in
control SIGKILLs its own parent during a real container command, lets an idle
`--no-exec` standby remove that container without another job, checks the one-time
effect and pending downstream stage, and verifies the notice reaches a later worker.
Other controls check workspace contention and blocked recovery with queued jobs.
The provider call counts show that the interrupted task is not replayed. No real
model inference is used; Python is only the test driver.
Scheduling controls exercise due-time enforcement, persisted reservations across
restart, actual repeated worker effects, archive retrieval/ID refusal and an actual
SIGKILL followed by a new check-in whose provider input contains the unknown result.
Native unit controls cover the archive-before-queue-commit crash window and refusal
of an invalid transaction without changing state or creating archives.

## Web queue view

Attach the native Web UI to a selected queue for the same workspace:

```sh
hrns --web --root /absolute/workspace --web-queue /absolute/private-queue
```

The queue must be outside the workspace. The UI binds an unused queue to that
workspace and rejects queues already bound elsewhere. The browser cannot change
the queue path. Web starts a stopped matching native parent; the parent remains
active after Web closes. `--no-queue-autostart` attaches to an externally managed
parent instead. Read-only or `--no-exec` Web sessions observe without starting a
parent. Jobs use the daemon's configured model, plugins and execution bounds.

Fleet now includes a job form, optional scheduled time, active jobs, archived-result
lookup and an Open conversation action. Submissions enter the durable queue directly
without a confirmation gate. The UI reports whether the ownership lock is held;
without an owner, submissions remain queued. A recorded running job with no owner
is displayed as unknown without rewriting its durable record or replaying it.
`returned` is displayed as “response returned”, not verified business completion.

The existing capability URL, Host/Origin checks and JSON bounds protect the queue
API too. Lists and results omit each job's input `prompt` field. Queue contention returns an error
instead of blocking the Web service; a failed submission retains its ID so the
operator can look up the result before submitting another job. `--read-only` or
`--no-exec` on the Web invocation disables queue submissions. Result/history viewing
remains available. This view does not add automatic replay,
distributed queue ownership or archive enumeration; archived jobs can be looked up
by ID.

## SSH recovery before new work

The same idle and between-job barrier also reconciles `.hrns/native-ssh.record`.
The record is bound to the original workspace, configured SSH target/executable,
remote installation identity and bundle owner. A matching inactive bundle is
removed without replay or artifact publication. The old job remains unknown.
Unavailable transport or mismatched/active ownership leaves new jobs queued; the
existing recovery interval checks again automatically. `recovery.ssh` records
successful cleanup with unknown effects, including in the Web queue view.
See [native SSH](native-ssh.md#restart-and-connection-recovery) for initialization,
limits and the remaining pre-record bootstrap gap.


### Durable goal completion events

For an explicit goal, `daemon_goal_completion` is emitted after the parent-only completion record is
durably staged and before its settlement transaction. It contains job id, producer epoch and goal revision,
not response content. It means pending completion observation, not accepted task correctness or a finished
goal. Consumers should keep reading events: stdout backpressure can pause publication/settlement while
the private completion record remains recoverable by a newer fenced owner. `daemon_job` remains the
published queue lifecycle signal. No test-only pause switch is added to the runtime.

A controlled live check fills the normal output pipe while inference is blocked, releases the clean
response, confirms a live producer with a persisted/unsettled completion, then SIGKILLs that process.
The same pending state is checked again after the observed `-SIGKILL` exit. A replacement observes the
record once and resumes the original session without replaying the write. Records and an offline verifier:
`eval/evidence/native-goal-live-recovery-20261112/`. This is scripted mechanism evidence, not real-model
acceptance, exhaustive recovery or multiweek persistence.


### Native goal version-one claim fields

The bounded `goal_v1` machine claim accepts only `version`, `goal_id`, `objective`, `revision`,
`status`, `outcome_status`, `outcome_source`, `reason`, and waiting-only `wait_seconds`.
Unknown fields are rejected rather than silently ignored, matching the independent native
lifecycle reader's schema. Extra session annotations may still live outside `goal_v1`.
This does not add budget authority or make a completion claim an accepted task result.


HTTP推論失敗の親側診断 `provider-error-N.json` は、既存HTTP状態・kind・recognized_codeに加え、固定語彙と完全一致したproviderのerror.type/error.paramだけをrecognized_type/recognized_parameterとして保存する。未知・非文字列・入れ子path・未解析bodyはnullで、raw error/messageは追加しない。保存のみで分類・再試行・usage予約を変更しない。

### Additional information for an existing goal

`hrns queue DIR note JOB FILE` accepts a parent JSON object containing exactly
`id` (1–40 ASCII letters/digits/hyphens/underscores) and `text` (1–1024 UTF-8 bytes,
not whitespace only). Full TUI offers `/queue-note JOB TEXT` with an automatically
assigned note id. A goal retains at most 64 notes. Reusing the same id/content is
idempotent; different content under that id is rejected. Terminal, cancelled and
uncertain goals refuse new notes.

A waiting goal becomes eligible for the next owner poll (default at most five
seconds). Each continuation receives one pending note in the existing session.
The initial dispatch still receives the original objective. Authority, deadlines,
iteration/request/token limits and cumulative usage remain unchanged. A completion
claim cannot close a goal while additional unread information remains; cancellation
or a blocked claim can still stop it. Delivery is acknowledged only with a known
matching completion/usage receipt; uncertain execution does not automatically replay.
This mechanism is not evidence of multiweek autonomous performance.

### Ending a goal quantum for an external wait

The bundled goal policy accepts
`goal({next_status="waiting", reason="Dependency not yet delivered", wait_seconds=3600, finish=true})`.
This selects waiting and requests a **partial** finish in the same tool call; it is
not a completed task. The normal core completion gates still require the last call
of a successful bookkeeping batch, after observing workspace operations. A failed
batch-order check does not stage a wait. Normal finish hooks/checkpoint publication
still apply. Parent scheduling and cumulative request/token/deadline limits are
unchanged, and the policy itself grants neither a wake-up nor more authority.

Without `finish=true`, existing active/waiting selection remains pending until a
formal finish. The tool now explicitly distinguishes that selection from the prior
persisted status and explains the required finish step. Completed/blocked results
continue to use `plan.finish`; `finish=true` on a goal read or active selection is
rejected. The native owner can wake a waiting goal on new parent information using
the note path above. Real-model token/quality improvement needs a new registered
trial; the closed calibration's 30-call failure is unchanged.

### Checkpoint status versus the admitted invocation

`goal` returns its existing `goal` field as the last committed checkpoint, plus
`current_invocation` containing `status="running"`, `next_partial_status` and
`finish_requested`. Admission has already happened when this tool runs. A prior
waiting checkpoint does not mean the current invocation is waiting; selecting
active is not required to resume and does not rewrite that checkpoint. A selection
only chooses the next partial outcome. Only a formal, persisted finish advances
the goal revision. The bounded model reminder calls these `checkpoint_status`,
`invocation_status` and `next_partial_status` explicitly. The durable `goal_v1`
schema and native owner/receipt contract are unchanged.

This presentation fixes an ambiguity observed in the closed single-pair experiment,
not its scores. Whether real models avoid the repeated-selection loop needs a new
registered trial; the view itself grants no inference, execution or memory authority.

### Optional checkpoint slots for native goal sessions

Full parents started with `--checkpoint-slots` may create new native goal sessions in the
two-slot format; existing JSON sessions remain JSON. Parent lifecycle validation decodes
the checksum-verified raw payload through the same duplicate-key-rejecting bounded parser
as JSON, rather than trusting an already-collapsed generic JSON value. File metadata must
stay unchanged during the read. Empty/uncommitted, ambiguous equal-generation, corrupt or
oversized checkpoints are refused. The model outcome/receipt, new revision, original
objective and cumulative admission rules remain the same. Default storage is unchanged.

This is a storage compatibility capability. The earlier100-worker CLI timing result does
not establish native-goal speedup, long-duration autonomy or complete crash-window recovery.

Existing native goal state is also strictly checked after storage ownership is acquired and
before Lua initialization can decode/rewrite it. Duplicate keys must not be normalized away
before the final outcome check. Only a first admitted iteration may start without a state
file. Invalid existing state stops without new inference and is preserved for diagnosis.
See [before/after native regression](../eval/evidence/native-goal-duplicate-preload-20261113/README.md).

### Multi-event qualification (2026-11-13)

[Four native controls](../eval/evidence/native-goal-events-20261113/README.md)
combine three cumulative inbox stages, a waiting-owner SIGKILL/replacement and a
failed read followed by continuation, in JSON and optional slots. Queue-note
variants wake a60-second wait without polling the model. Same original objective,
session and3-iteration/10-request grant are preserved; all prior artifact entries
survive. In-flight loss remains unknown/no replay, while a durable completion
receipt recovers once. This is synthetic mechanism evidence, not a real multiweek
autonomous-work result. The observer must distinguish the last waiting revision
from an already admitted new iteration; iterations2 alone does not prove revision2
has completed.

Overlong native goal waits are capped at the original absolute deadline rather than
ending the goal when the wait is selected. Earlier parent notes can still wake it.
Original iteration/request/token/deadline grants remain unchanged; actual expiry,
cancellation and unknown usage do not permit another model admission.

## Model in the parent policy identity

The policy identity hashes the model the parent runs. A parent started without a
model (Web, a manually started daemon) is hashed as the model it resolves to: the
selected connection's saved model, else the default. A TUI names its model, so a
job queued from the Web runs under a TUI-started parent when both resolve to the
same model, and stays `queued` when they do not. Until 2026-11-25 an unnamed model
was hashed as empty; a job queued before that change by a parent without a model
keeps its old identity and must be queued again.
