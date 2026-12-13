# Native product migration

Read [product-requirements.md](../product-requirements.md) first. The sequence below
is a component migration inventory, not permission to postpone the usable Full
product indefinitely. Immediate acceptance priority is ordinary native TUI startup
with integrated authentication, conversation, tools, optional policy interaction, stop and resume.
The original Web workflow GUI and complete parent/pipeline requirements remain.

The user's 2026-10-26 requirement is product-wide: Rust with embedded Lua, ideally
no external runtime. Python is allowed for tests, evaluations and build helpers.
Historical evidence remains immutable; passing the old Python pipeline does not
prove the migrated product. The inventory below retains the migration history;
its old Python paths describe the sources that were replaced.

Current source/package audit (2026-10-28): all tracked Python sources are under
`eval/` or `scripts/`; the inspected macOS Full bundle contains no `.py` file.
The packaged native binary runs an ordinary TUI → queued parent → child pipeline
control with an empty product PATH. Its dynamic links are macOS system libraries.
This supports Python-free product runtime for that bundle, while platform-wide
packaging, separately declared task images, whole-topology resources and Full v1
acceptance remain separate gates. See
`eval/evidence/full-package-python-runtime-audit-offline-1.json`.

## Migration sequence and completion evidence

Browser/RPA integration now has a native Rust DevTools-pipe path with optional
`recipes/browser.lua`; see [behavior and limits](../native-browser.md). Actual Chromium
login/forms/PDF acquisition and a prepared six-step pipeline pass offline controls.
All six stages have since been generated, scored and deployed unchanged in a
registered live run (63 requests / 171,698 tokens), with independent artifact checks
and fixed replay. Extraction and database candidates failed round one and passed
round two. Evidence: `eval/evidence/native-all-generated-interpretation-1.json`.
This is one synthetic template and mock storage, not general generated-stage quality.

Native cloud transport now includes Drive multipart creation via
`recipes/drive_upload.lua` and parent-only S3 SigV4 via `recipes/s3_upload.lua`.
Both connect to scoped pipeline children and pass offline TLS protocol controls;
S3 also matches AWS's published signature vectors. Configuration and limitations:
[native-secrets.md](../native-secrets.md). Parent OAuth refresh/cache now supports Drive across scoped children, with no
resource replay on 401; native initial OAuth login is available through Full TUI
`/login` and `hrns control login`, with a synthetic loopback callback control.
Real-account login acceptance remains open. An optional private parent store now
persists rotated broker refresh tokens across process restarts; cross-host
credential coordination remains open.
Real cloud account acceptance, STS refresh, generated-stage
runtime repair and whole-product measurements remain open. No Python cloud service or SDK was introduced.

1. **Parent planning and policy** (`fleet/hrns_fleet.py`, `fleet/harness_builder.py`):
   move resource/authority selection and generation/revision policy into embedded
   Lua. Use existing Rust delegation and candidate validation. Prove actual hrns
   parent generation, scoring, retained best candidate and deployment, not only a
   standalone script asking a model for Lua.
2. **Child lifecycle and pipelines** (`fleet/pipeline.py`, `fleet/artifacts.py`,
   Docker/SSH launchers in `fleet/` and runtime paths under `control/`): Rust enforces
   isolation, deadlines, budgets, content-addressed bounded artifacts and cleanup;
   Lua chooses steps, memory, model and plugins. Exercise local, Docker and SSH
   backends and truthful partial/unknown results without Python in the runtime path.
3. **Always-on parent**: Lua wake/check-in policy; Rust durable state and exclusive
   lease with safe takeover. Test competing parents, crash, restart and interrupted
   effects. Keep per-wake bounds and do not infer completion from process exit.
4. **Secrets and inference** (`fleet/secret_broker.py`, `fleet/broker_route.py`,
   runtime `control/*.py`): reuse `src/control/` where implemented. Move remaining
   secret-store, HTTPS/mTLS, cookies, re-login and upload handling into native trusted
   code with existing TLS libraries. Test host restrictions, redirects, canary
   redaction and networkless children. Never put credentials in Lua/model input.
5. **UI** (`src/web.rs`, embedded `ui/index.html`): serve embedded assets and bounded session/approval/fleet
   operations from native code. No Python/Node web server. Verify browser flows and
   capability authentication; retain headless Minimum/Standard.
6. **Remove replaced product Python** and runtime references. Audit transitive
   imports, launchers and packaged files. Task-specific tools (browser, PDF, DuckDB,
   Docker, SSH) must be declared separately and cannot substitute for core runtime
   independence. Re-register the six-step fault/recovery/secret-leak experiment on
   native paths, compare cost/memory, and measure the complete parent topology and
   physical Pi children. Existing performance measurements do not transfer by name.

## Current progress

- New Cloudflare practice plans can use `cf_practice_native_v1` with a pinned
  `native_executor` absolute binary path and `native_executor_sha256`. The runner
  verifies the binary and its own source digest, starts `executor-serve` with
  the same pinned Docker image and 256 MiB memory setting, and records the
  executor identity in each result. Historical `cf_practice_v1` remains the
  Python executor condition; its reports are not relabeled or rerun. A real
  Docker command through the assembled native route and a changed-binary
  rejection passed offline. No Cloudflare inference or same-profile comparison
  has run under the new kind. Evidence:
  `eval/evidence/cf-native-executor-route-offline-1.json`.

- The native Unix executor service now accepts an explicitly configured,
  64-hex evaluation checkpoint capability. Its one-shot receipt is written to
  the private socket directory, and disconnect releases it without a Docker
  command. A wrong capability is rejected before Docker execution. The Standard
  development runner now selects this native service for its recovery condition
  when `--executor-backend docker` is used; the legacy `docker-external` service
  remains for explicitly selected historical conditions. Offline socket and
  runner controls, sequential three Cargo configurations and strict Clippy pass.
  This does not yet establish a real-model recovery result
  or equivalent workspace quota/profile behavior.
  A later actual Docker service control failed because `docker create` with a
  host bind mount stopped responding on this Docker Desktop instance, even when
  invoked directly outside hrns with a `/private/tmp` or `/Users` mount. A create
  without a bind mount succeeded. The native journal retained the uncertain
  `creating` state and stopped the service. Keep this failed observation separate
  from the passing socket-only checkpoint controls.

- A native Unix executor service now connects the existing Standard client socket
  protocol to parent-owned Rust Docker execution. `eval/run_hrns.py` defaults to
  this service for its Docker backend; the old Python service is explicit as
  `docker-external`. Actual direct/worker/disconnect Docker controls and an
  empty-auth whole-runner control passed. See
  [native executor service](../native-executor-service.md). Remaining Python callers,
  evaluation checkpoint behavior, profile equivalence and hard quotas remain.

- Native daemon pipeline and harness-training starts now persist intended report
  paths before run files are written. Owner takeover validates any completed
  report left before queue registration and makes it eligible for the existing
  reconciliation policy. A missing report is retained as an unknown start, with
  no replay. Actual parent SIGKILL between first report write and queue registration
  passes for both paths. The builder's first report now includes file receipts so
  that this boundary can be validated and resumed. Focused state controls and
  actual six-stage daemon repair/restart tests also pass.

- SSH preparation now records ownership before executable copying. Recovery uses
  the recorded machine/UID and private owner marker to remove partial binaries
  without running them; completed preparation promotes to native ownership before
  task data transfer. Allocation before its acknowledgement/local record can still
  leave an empty directory/marker. See [native SSH](../native-ssh.md).

- Native scoped scratch now records ownership before input copy and reclaims
  interrupted local staging after executor/remote recovery, without publishing
  outputs or replaying jobs. Actual SIGKILL and active-lock controls exercise
  automatic daemon continuation. Plugin/executor helper temp directories and
  pre-record empty allocations remain untracked. See
  [scratch recovery](../native-pipeline.md#scoped-scratch-recovery).

- Native SSH recovery now journals ownership before task input transfer/execution,
  validates target/executable and remote installation identity on restart, and
  reclaims inactive owned bundles before new work. Actual Pi SIGKILL after a file
  effect returns the interrupted queue job as unknown and permits only the next
  fresh job after cleanup. Outage controls keep jobs queued until reconnection;
  no task replay or confirmation dialog is added. Empty allocations before the
  bootstrap journal, stale pipeline-report reconciliation and distributed coordination
  remain. See [native SSH recovery](../native-ssh.md#restart-and-connection-recovery).

- Native parent SSH is now connected: named operator targets, deployed Rust binary
  and Lua sources, confined binary input/output transfer, shared parent inference
  accounting, terminal validation, remote receipts and acknowledged cleanup.
  `deploy_harness` and pipeline steps select `remote`; TUI configuration and Web
  backend labels are connected. Actual Pi controls include a remote-to-local
  pipeline with SHA-256 handoff. This replaces the Python path for these invocations,
  not all legacy fleet uses. Crash journals/reclamation and distributed coordination
  remain. See [native SSH](../native-ssh.md). The preparation entry below is historical.

- Remote execution migration: `src/remote.rs` replaces `fleet/remote_worker.py`.
  A fresh static Standard binary passed actual Pi SSH write/append, result and
  cleanup checks (`native-remote-offline-1`). Worker-only memory stayed below the
  existing 16 MiB test ceiling; whole-topology memory is not measured here.
  `remote-run ... --parent-stdio` now supports the native supervisor's model RPC,
  keeping routing and shared accounting in the parent instead of translating
  through the legacy Responses broker. Broker and native-parent modes are mutually
  exclusive. The local supervisor's pipe loop is extracted for reuse; actual SSH
  setup is **not yet connected** to it. Next: operator-configured remote aliases,
  bounded deployment and declared-file transfer, connect the same loop to SSH,
  then test native parent → Pi → validated artifact with shared budgets and cleanup.
  Do not accept arbitrary model-supplied host/shell commands, transfer credentials,
  equate SSH exit with task completion, or delete the remaining Python parent
  before the native path replaces its use cases. Distributed ownership/recovery
  and periodic remote coordination remain part of Full v1.

- Native Web UI now attaches to an operator-selected daemon queue using
  `--web-queue DIR`. Fleet includes submission/scheduling, owner presence, job
  status, active/archived result lookup and session navigation. Real daemon/worker
  API controls and actual Chromium interaction passed with scripted inference.
  Queue paths remain outside the workspace, workspace binding is rechecked, and
  ownerless running checkpoints display unknown without replay. Automatic daemon
  launch, job cancellation, archive enumeration and distributed management remain
  open. See [native daemon](../native-daemon.md#web-queue-view).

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

- A registered live generated-extractor integration now exercised two native
  generation/training rounds (both 2/2, earlier source kept), deployment of that
  source into the six-step pipeline and independent scripted replay on five unseen
  PDFs. Both extraction paths produced exact JSON. The **overall run failed** at
  CSV: the child returned partial after confusing command-created outputs with
  direct-write bookkeeping; no CSV publication or later cloud stages occurred.
  Usage was 34 requests / 71,173 tokens. See
  `eval/evidence/native-generated-pipeline-interpretation-1.json`. Completion guidance
  now explicitly permits verified command work with an empty direct-write list,
  without relaxing artifact or change-claim verification. This
  is not complete generated six-step acceptance or evidence of revision improvement.

- Native `build_harness` now supports parent-configured task images and SHA-256
  output expectations, so candidate trials can use actual Docker tools and the
  native HTTPS broker with binary artifacts. Real Docker controls retain the best
  binary-producing candidate after regression and deploy it into a subsequent
  pipeline. Native mTLS controls exercise candidate download scoring and secret
  isolation. Generation is scripted in these controls; live generated six-step
  acceptance and independent semantic/remote-effect training graders remain open.
  See `eval/evidence/native-builder-artifact-offline-1/`.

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

- Registered native six-step live integration passed once with the prepared pipeline:
  27 requests / 61,876 provider-reported tokens. All five six-field JSON records/CSV
  rows, uploaded database rows and every uploaded PDF byte sequence matched the fixed
  mock world. Native request receipts verified per-step routes (luna except extraction
  and the orchestration parent on sol); all provider model observations matched.
  This does not establish generated-harness quality, injected-fault recovery, browser
  automation or a performance advantage over differently configured legacy runs.
  See `eval/evidence/native-pipeline-interpretation-1.json`.

- Native `--daemon DIR` now runs queued prompts through the ordinary Full parent,
  including real scoped pipelines, with embedded Lua scheduling and a durable queue.
  Same-host competing parents use kernel ownership and retain interrupted jobs as
  unknown without replay. Native automatic brokers stop when their actual parent
  dies. This is local redundancy, not distributed/SSH takeover. Lua policies can now
  reserve due-time jobs, persist scheduling state and archive terminal results in
  the same queue transaction; `recipes/daemon_checkin.lua` supplies periodic check-ins
  with prior unknown-outcome context after a crash. Live remote-child coordination,
  queue UI and archive/session pruning remain open. Idle ownership takeover now waits for
  the workspace lock and recovers pending Docker execution before claiming any job;
  failed recovery keeps jobs queued and records its reason for bounded polling. See
  [native daemon](../native-daemon.md).

- Six native steps now pass an offline end-to-end control: certificate portal/form,
  five PDF downloads, PDF-to-JSON, CSV, DuckDB, mock S3 upload and mock Drive upload.
  Actual Rust children/broker and Docker commands are connected; independent checks
  query the remote database and compare every PDF. Model responses are scripted;
  browser automation and native fault-injected live acceptance remain open; the
  prepared live baseline is recorded above.
  The `broker_actions` recipe tool also discovers native action metadata without
  secrets, private paths, network requests or confirmation prompts.

- Full now routes named credentialed HTTPS actions through a native parent broker,
  including actual scoped-child calls. Verified TLS/mTLS, action/origin cookie jars,
  bounded downloads/uploads, one configured login/GET retry, no POST/PUT replay and
  private unknown-effect recovery are exercised with a local TLS fixture and real
  worker processes. See [native secrets](../native-secrets.md). Per-step action grants,
  full reconciliation, cloud-specific signing and native fault-injected acceptance remain
  open; the old Python broker is still used by the legacy fleet runner.

- Native `hrns --web` replaces the Python UI server with embedded HTML/JS, actual
  native worker/broker processes, session events and run/continue/stop. Workflow
  edits use shared Lua validation and atomic operator-file saves outside the
  workspace; native pipeline receipts populate Fleet without a Python ledger.
  API and real-browser controls use scripted inference and empty product PATH.
  Python remains only in the UI test drivers. Pipeline-spec editing, always-on/
  remote fleet management and initial browser login are not claimed complete.

- Native `run_pipeline` now chains ordered scoped children with selected source
  snapshots/presets, memory/limits, explicit dependencies and artifact manifests.
  Rust verifies dependency input SHA-256 before copying. Reports retain running,
  completed, failed/partial/unknown and pending steps without automatic replay.
  Offline real-child tests cover two-step transfer/handoff, tampering, missing
  outputs and ungranted model routing. Steps can select the parent model or one in
  `elastic.models`, through direct HTTP or the native socket broker with a shared
  budget. The automatic TUI broker forwards that list; offline HTTP checks observe
  distinct step models and restoration of the parent route. Live routing acceptance
  remains open. See [native schema](../native-pipeline.md).
  Native Docker command execution now connects those steps to parent-configured
  local image IDs. The Rust parent creates a fresh network-none container per
  command, binds the step directory, retains shared command accounting and checks
  exit/cleanup. Real Docker controls exercise two command-driven steps and artifact
  transfer with an empty host PATH, parent-secret exclusion, timeout, cancellation
  and removal. Those executor controls use no model inference. Native browser actions,
  total writable-workspace quotas and pipeline resumption remain open; credentialed
  HTTPS and the prepared six-step live baseline are recorded above.
  Native executor recovery now journals create/start intent with fsync, pins a local
  Docker endpoint, checks daemon/container/owner identity and removes an interrupted
  container on startup before inference. Real SIGKILL controls verify cleanup without
  replay or later-step advancement, mismatched ownership/daemon refusal, and truthful
  handling of absent acknowledged versus unacknowledged creations. Scratch-directory
  reclamation and the full always-on recovery lifecycle are not yet complete.

- Full now accepts child-specific Lua source snapshots and presets (four sources,
  16 KiB total). `deploy_harness` connects workspace-generated Lua to a real
  declared-file child. Offline tests cover parent write → specialised child →
  published output with an empty PATH, ordered sources, rejected invalid options,
  and recovery after failed plugin load. Source hashes identify code, not quality.
  Native `build_harness` now generates/revises sources through the parent's model,
  scores fixed text-output training cases with real children, checkpoints all
  outcomes, and retains the measured best candidate. Offline controls cover a
  regression after improvement, generation failure and partial children. A registered
  real-model parser generation passed both training rounds and 4/4 unseen inputs
  (12 requests / 20,222 tokens). This is one narrow integration, not a quality rate
  or measured benefit from revision. Durable pipelines remain open. The existing
  Python fleet/pipeline files still remain pending the remaining feature migration
  and removal; the native prepared end-to-end baseline now passes.

- `lua/fleet.lua` supplies `hrns.fleet.plan(target, purpose, clones, working_set_kib)`
  to Full. `hrns fleet-plan FILE` runs the same embedded policy without inference,
  credentials, project state or external executables. Input is a bounded JSON object
  containing `target`, `purpose` and optional `clones` / `working_set_kib`.
- Existing M0–M3 resource planning is preserved. Invalid resource values fail;
  the plan itself grants no execution authority. Deployment must enforce it.
- `hrns.fleet.delegate(envelope, target, purpose, working_set_kib)` connects the
  embedded planner to the native sequential supervisor. It narrows requested
  `context_bytes`, `tool_output_bytes` and `max_tool_calls`; Rust independently
  clamps them to parent ceilings, revalidates configuration and checks the prompt
  against the reduced context. A smaller context also reduces the tool-output
  ceiling to half of that context. Purpose/target checks never grant capabilities
  that the envelope omitted. Model and startup modules are currently inherited;
  this API does not yet apply the plan's suggested preset/plugins or create isolated
  step artifact stores. It uses the supervisor's existing shared workspace.
- Optional fifth argument `scope={inputs={{from=...,to=...}},outputs={...}}` now
  runs the local child in a fresh private directory. Only declared input files are
  copied in; declared outputs are published back only after a completed child and
  successful collection of every output. Each published file has byte count and
  SHA-256 in `artifacts`; consumers must check `artifacts_complete`, not just the
  child's reported status. A publication failure retains the original child result
  and lists any files already published. Partial children publish no files.
  Transfers are binary-safe, bounded to 16 files per direction, the parent's
  per-file bound and 16 MiB total per direction. Paths reject symlinks/hardlinks,
  traversal and private state via descriptor-relative access. Exec requires an
  explicitly selected parent-configured native Docker image; directory separation
  alone is not an OS sandbox. Temporary directories have best-effort cleanup, not durable
  storage. SHA-256 uses a compiled Full-only library, no external executable.
  Durable content-addressed blobs/manifests and pipeline orchestration remain open.
- Declared-file verification: all-feature/default/no-default Cargo suites run
  sequentially and pass; strict Clippy passes. Real native child controls cover
  private input visibility, binary pass-through, known SHA-256, exclusion of scratch
  files, missing output and partial-result publication refusal. Mapping controls
  reject escaping/private/overlapping paths and excessive file counts. The SHA-256
  dependency is Full-only; Minimum's normal dependency tree does not include it.
  These checks use scripted inference and make no model-quality or memory claim.
- Native delegation verification: sequential all-feature/default/no-default Cargo
  suites and strict Clippy pass. Focused planner/delegation tests pass (13 total),
  including actual subprocess configuration under empty PATH, stricter parent
  ceilings, malformed resource bounds, reduced prompt capacity and rejected purpose/
  target authority. No live inference was used.
- Planning tests launch the executable with an empty environment and empty PATH.
  The other migration items are still open, and the Python fleet is not yet removed.
- Verification on 2026-10-26: sequential all-feature/default/no-default suites passed
  (212/171/86 tests). The later Full API integration test plus planner checks passed
  (13 focused tests). Strict Clippy initially found two existing test-style warnings;
  replacing `&PathBuf` with `&Path` and initializing the test config directly resolved
  them. No new dependency, real-model request or performance claim is introduced.

Example input:

```json
{"target":{"mem_available_mib":180,"exec":false},"purpose":"fix","clones":4,"working_set_kib":24}
```

```sh
cargo build --features full
target/debug/hrns fleet-plan plan.json
```

## Replaced Python fleet removed

The old Python fleet implementation has been deleted, together with its own tests
and the three superseded evaluation launchers that imported it. It was not moved
under eval or retained as a hidden product service. Historical source is available
at Git commit `92ccc41`; frozen reports/plans and generated Lua remain unchanged.

| Removed implementation | Current product path |
| --- | --- |
| `fleet/hrns_fleet.py` | `lua/fleet.lua`, `src/scoped.rs`, `src/ssh_deployment.rs`, `src/daemon.rs` |
| `fleet/pipeline.py`, `fleet/artifacts.py` | `lua/pipeline.lua`, scoped SHA-checked declared-file handoffs |
| `fleet/harness_builder.py` | `lua/builder.lua`, native candidate trials |
| `fleet/secret_broker.py`, `fleet/broker_route.py` | `src/secret_broker.rs`, native HTTPS/OAuth/S3 and controller routing |

Removed dependent launchers: `eval/run_v1_pipeline.py`, `run_generated_step.py`,
`run_generated_loop.py`; current native pipeline/generated/cloud evaluation helpers
replace those execution paths. The earlier measurements above remain historical;
file removal does not make those measurements proof of native equivalence.

After deletion, native six-step TLS/PDF/Docker integration passes with an installed
immutable task image; bundle and Web controls pass. Evidence:
`eval/evidence/native-fleet-python-removal-offline-1/`.

Still open: Python product implementations under `control/`, comprehensive native
runtime fault/repair and secret-leak acceptance, distributed ownership, durable
pipeline reconciliation, real cloud accounts, complete topology/Pi memory and
same-model comparative acceptance. This removes one replaced product subsystem;
it does not finish the migration or Full v1. The optional task image's Python
PDF/DuckDB tools are separately declared task tools, not a fleet service.

### Retired isolated-worker Python launchers removed

`control/isolated_worker.py`, `bounded_workspace.py` and their two dedicated test
modules are now deleted, without relocating their implementation under eval.
Current native pipeline execution does not import or start them. After deletion,
the native TLS/PDF/Docker six-step control, seven scratch/recovery controls and
seven native headless controls pass. Evidence:
`eval/evidence/native-isolated-launcher-removal-offline-1/`; historical source at
`96dff17`. `control/ISOLATED_WORKER.md` now describes the native paths and limits.

The native Docker executor stages writable task commands into a container tmpfs,
validates the result archive and writes changes back. It defaults to a 64 MiB,
4096-entry/inode per-command bound. Optional parent configuration
`docker.workspace_quota` selects `mib` (1–512) and `inodes` (16–1048576).
The selected inode bound now also applies to host-side staging inventory and
archive import/export; the default remains 4096. Large explicit bounds may
require substantial parent memory and archive space and have not been profiled.
The command verifies `/workspace` is a tmpfs within those limits before task
effects; an invalid mount exits 125. The read-only browser tool is separate.
Real Docker controls passed default and explicit 16/128 and 128/4096 bounds,
including a 65 MiB input, writeback, private-state exclusion and native Unix
executor service use. A 1 MiB tmpfs refused a 2 MiB write with a nonzero exit,
kept its partial writeback within the limit and confirmed container cleanup.
An additional actual Docker control with 128 configured inodes refused the
128th file, returned a full-filesystem error, wrote back 127 files and confirmed
container cleanup. The first assertion expected shell exit 23, but BusyBox
terminated on redirection failure with exit 1; the control now checks the
observed error and file count. See
`eval/evidence/native-docker-quota-inode-offline-1.json`.
Evidence: `eval/evidence/native-docker-tmpfs-positive-offline-1.json`.
These bounds cover Docker command staging and container execution; direct host
writes and whole-workspace lifetime quotas remain open.
Docker stage before/after inventory comparisons, initial source copies, tar
export/import and atomic per-file write-back now stream individual file contents
through bounded buffers. The archive and staged workspace remain bounded by the
configured quota. This removes the known 16 MiB per-file parent allocations in
the Docker stage path, but does not prove a bounded whole-product memory peak.
Python auth/broker/gateway/executor/MCP code
still has legacy evaluation callers; migrate those call chains before deleting
that remaining product implementation. Existing evaluations and model-quality
comparisons must not silently change implementation under frozen plans.

### Development runner native inference dependency

`eval/run_hrns.py` no longer has an optional Python broker route: an explicit
`--native-controller` is required before work starts. It also no longer imports
the Python OAuth `Store` merely to handle evaluation JSON. A bounded evaluation-only
record helper handles those local records without authentication/provider code.
Six runner controls and two record/filesystem controls pass; a fresh import loads
neither `auth` nor `broker`. Evidence:
`eval/evidence/native-eval-inference-route-offline-1/`.
This migrates a transitive caller toward removing the remaining controller; HTTP/MCP
compatibility and evaluator executor/transport dependencies still remain. Frozen
Python-controller experiments retain their original source revision and evidence.

### Native strict HTTP boundary implemented

`hrns-control gateway` now serves the existing strict native broker contract over
private loopback HTTP, with capability authentication, bounded input/deadline,
shared native policy/accounting, private receipts and orderly access-file cleanup.
Responses are buffered and delivered as one completed SSE event. No Python service
or new Rust dependency. See [native HTTP gateway](../native-http-gateway.md).

Three actual-server boundary controls pass with empty auth/PATH and no provider
request; Rust completed-response serialization, sequential Cargo configurations
and strict Clippy pass. Evidence: `eval/evidence/native-http-boundary-offline-1/`.
This endpoint does **not** implement OpenCode/Codex request catalogs, MCP, token
streaming or recovery barriers. Those protocol/caller migrations, real-client
integration and registered comparisons still precede old gateway/MCP removal.

### Explicit OpenCode request validation ported

Native gateway/Unix `serve` now accept explicit `opencode-mcp-v2` and
`opencode-native-v1` profiles; strict hrns remains the default. Fifty shared policy
cases match the old validators, twelve actual-server controls pass with empty auth
and no provider request, and controller output/budget controls pass. Message-only
requests reject provider tool completions while retaining actual token usage.
Profile identity is persisted and reflected in attempt receipts. Old root-level
budget layouts are rejected rather than silently starting a new nested budget.
Sequential Cargo configurations and strict Clippy pass. Evidence:
`eval/evidence/native-opencode-profiles-offline-1/`.

This is request validation, not completed client compatibility: actual OpenCode
conversation/tool completion, native MCP serving, Codex custom profiles, streaming
requirements and recovery barriers remain. Keep those separate from this result.

### Native tool-only MCP server added

`hrns mcp` exposes the common Rust/Lua tools over bounded stdio JSON-RPC. Its entry
point bypasses inference startup; Rust disables model/decision calls before Lua
plugin initialization. Read-only/confined-file rules and explicit isolated-executor
requirements remain. Notifications and duplicate IDs never execute again; no
mandatory confirmation or Python product service. See [native MCP](../native-mcp.md).

Seven actual-server controls pass with private HOME, empty PATH and no provider
credentials. They cover file effects, read-only/path rejection, protocol/frames,
model denial during initialization, audit content and independent executor routing.
Evidence: `eval/evidence/native-mcp-tools-offline-1/`. Actual frontend conversation,
legacy caller migration, durable replay semantics and Python MCP deletion remain
unfinished. The new Rust tool-only provider flag is Full-only; Minimum/Standard
ordinary inference behavior is retained.

### Actual OpenCode/native MCP and native event compatibility control

Pinned OpenCode 2.1.1 completes a local synthetic-provider conversation through
native MCP: initialization/catalog, write, returned call result and verified client
completion. Completed-only SSE delivery failed before a tool call; full-event
control passed. Native HTTP now reconstructs client events from the already
validated final response, within 8 MiB and item/part bounds and a total output
deadline. Shared JSON/SSE fixtures match Rust serialization byte for byte and the
actual client consumes those exact bytes successfully. Actual captured request
shapes also pass the native profile with empty auth and no provider attempts.
Evidence: `eval/evidence/native-mcp-opencode-offline-1/`.

Explicit evaluator `--native-mcp` selects this server without silently modifying
historical conditions. Real-provider native HTTP/client integration, remaining
caller migration and old Python deletion remain separate required work.

### Python MCP removed and callers migrated

After registered real native HTTP/OpenCode/MCP integration passed at `4f7eece`,
removed `control/mcp_tools.py`, its own tests and `control/tool_bridge.lua`.
OpenCode/Codex/gateway probes and the development runner now launch native
`hrns mcp` with a Full binary. Old default Python fallback is gone; the compatibility
flag remains accepted. Historical conditions require their original Git revision.
The security evaluator now consumes native MCP rather than implementing a service.

Review restored the old trusted-binary-outside-workspace constraint in native MCP;
that dedicated interface must not permit workspace edits to replace its executable.
Ordinary Full defaults are unchanged. Final native MCP controls (8), host
attack/benign pairs (12), actual OpenCode synthetic conversation, sequential Cargo
configurations and Clippy pass. Evidence: `eval/evidence/python-mcp-removal-offline-1/`.
No Python implementation relocated as an eval helper. The real-model result remains
bound to its frozen pre-cleanup revision; post-cleanup checks are offline.

Still open: remaining Python auth/HTTP/gateway/executor call chains, Codex native
profiles/custom outputs, recovery barriers, runtime repair, workspace quotas and
original complete-product/topology/comparative acceptance.

### Installed Codex code-mode request reaches the native auth boundary

Codex CLI 0.164.0 sends `reasoning.context=all_turns` and places its current
tool catalog in an `additional_tools` developer input item. The native
`codex-native-v1` profile now accepts this exact form with bounded, named
`functions`, `clock` and `collaboration` tools. It rejects unknown groups,
names, duplicate or late catalogs and unregistered history calls before auth.
The earlier Codex request shape remains accepted. No client tool catalog is
inferred from an untrusted request.

The installed client against the actual native gateway, using a private empty
auth store, passed policy validation and stopped at HTTP 401. One request was
accounted; no provider request receipt was written. The first local observation
before the policy change was a policy rejection and remains recorded separately.
Seven offline controls pass, including the installed client and negative
catalog tests; sequential Cargo configurations and strict Clippy pass. Evidence:
`eval/evidence/native-codex-code-mode-boundary-offline-1/`. This proves the
request/auth boundary only. A completed Codex conversation, custom-tool output
delivery, real provider integration and same-model coding quality remain open.

### Registered actual Codex conversation through native gateway

Plan `eval/evidence/native-codex-gateway-plan-1.json` was committed and pushed at
`ecd24d9` before inference. After the empty-auth preflight passed, one installed
Codex CLI 0.164.0 attempt used the native `codex-native-v1` gateway and the
parent's OAuth account. The client completed and returned the exact registered
marker. Native accounting recorded one real request, 9,381 tokens and 11.533
seconds. Only an assistant message was observed; the workspace stayed empty,
the client had no parent credential store and the gateway capability was removed.
Source hashes still matched the frozen plan. Result and interpretation:
`eval/evidence/native-codex-gateway-development-1.json` and
`eval/evidence/native-codex-gateway-interpretation-1.json`.

This verifies one short message-only real-provider conversation. Codex tool
execution/result return, multi-turn continuation, coding-quality comparison and
the complete Full product remain unverified. The registered condition is terminal;
do not rerun it with changed code or grade.

### Ordinary Full TUI real edit and same-session read

Plan `eval/evidence/native-full-tui-live-plan-1.json` was pushed at `a4ef9fc`
before one real-provider attempt. Fifteen offline PTY controls qualified the
terminal and the independent file/session/reply grader, including missing-file
and wrong-reply failures. Ordinary Full TUI started its native inference broker
without an external command, wrote the exact requested file and read it on the
next turn in the same session. The session recorded `list`, `write` and `read`;
the second assistant reply matched the file bytes. Terminal settings were
restored, no approval wait occurred and one broker served the two turns.
Native usage was 5 requests / 15,725 tokens / 31.872 seconds. Result:
`eval/evidence/native-full-tui-live-development-1.json`; interpretation1.

This is a small local product workflow, not the original six-stage always-on
generation/deployment, complete Python retirement or whole-topology acceptance.

### Unused tar snapshots removed; native client adapters stop importing old auth/gateway

Deleted `control/workspace_snapshot.py` and its own tests after a caller audit;
no implementation relocation and no active consumer removed. Native pipeline
artifact/digest controls still pass. This does not close the native bind-mount
byte/inode quota gap or remove the other control services.

Pure evaluation client configuration now lives in `eval/native_client_config.py`.
It was already evaluator code, not a relocated service. Current native HTTP/MCP
integration imports it directly, avoiding old run_opencode/gateway_probe imports
that loaded Python auth/broker/gateway validators. Native turn output records use
existing bounded `PrivateRecords`, not OAuth Store. Actual OpenCode/native MCP
conversation passes after refactor. Remaining dependency: baseline capture still
imports `control.executor.collect` and wire JSON; old development runners still
launch Python HTTP/executor paths. Do not claim the entire chain is native yet.

### Native MCP Docker route and actual client command conversation

Explicit MCP `--exec-image` now reuses the Rust Docker executor instead of requiring
an external Python executor. Selection requires `--allow-exec`, an allowed installed
image and trusted Docker program; incompatible/read-only configuration rejects.
Private parent state is masked; backend failure has no host fallback. Actual Docker
controls cover persistence, isolation and owner-loss cleanup without command replay.
All Cargo feature configurations and strict Clippy pass; combined MCP controls 11
pass. See `eval/evidence/native-mcp-docker-offline-1/`.

The evaluator OpenCode setup helper accepts explicit `exec_image`. Actual pinned
OpenCode/native MCP/native Docker conversation passes using a local synthetic
provider, observes command stdout and independently verified file bytes, with the
native journal confirming removal. Existing native write conversation also passes;
no model provider or Python executor service is used in these controls. Evidence:
`eval/evidence/native-mcp-docker-client-offline-1/`. This does not migrate old runner
executor callers, impose total workspace byte/inode quotas, establish actual-model
quality or complete Python service removal.

### OpenCode development runner gateway migrated to native Rust

`eval/run_opencode.py` now starts `hrns control gateway`, checks its native delivery/
profile receipt, and reads nested native inference/model/route records. Run records
use the existing pure evaluator `PrivateRecords`, rather than importing the Python
auth service. A small evaluator layout view keeps root access/recovery files separate
from nested native inference receipts; no product service was moved into eval.

Native gateway has an explicit bounded MCP recovery rendezvous: validate request,
park an acknowledged write/edit before any inference accounting, discard once on
an exact private evaluator release, and permit later fresh requests under the same
budget. Expiry/invalid release/cancellation never dispatch the parked request.
Normal gateway has no wait. Other profiles/Unix serve reject the evaluation flag.
Actual HTTP/profile controls 21 pass, actual pinned client/development runner with
empty auth plus dependency controls 3 pass. The runner retains failed task outcome,
native charged auth refusal, no attempt/completion receipts and capability removal.
Sequential Cargo configurations and strict Clippy pass. No actual inference.
Evidence: `eval/evidence/native-gateway-recovery-migration-offline-1/`.

Actual-model MCP recovery, the separate native-tool barrier, other legacy gateway
callers and Docker/VM executor services remain. Frozen evaluations keep original
sources; new plans must freeze this new runner/helper/native binary. Do not claim
the migrated runner's empty-auth control proves successful recovery or comparison.

### Default OpenCode Docker execution now uses native MCP directly

The public development runner's default `--executor-backend docker` selects the
explicit native MCP image route. It requires an installed local `sha256:` image ID
before starting services, writes the trusted Docker program/image policy,
passes `--exec-image` in both ordinary and recovery lifetimes, and starts no Python
executor service. At shutdown, an unresolved native journal is reconciled through
native MCP startup without an exec request; cleanup uncertainty prevents grading.
The evaluator Python only forwards native protocol and reads bounded receipts.

For `--client-boundary macos-seatbelt`, the runner now starts Full's native Unix
executor outside the client sandbox and grants the client only its socket. A real
sandboxed MCP tool call reached Docker and confirmed cleanup. The native socket
route rejects injected kill-and-resume tasks before startup because it lacks the
evaluation checkpoint hook. `docker-external` explicitly retains the old Python
service for historical external conditions; the existing `arm64-vm` route remains.
This is an interim dependency, not Python service deletion. The native socket
runner now selects 128 MiB; native direct execution retains 512 MiB, and the old
external service uses 128 MiB. A container cgroup control verified the native
socket limit, but other runtime settings differ. Historical results/plans are
not transferred.
The grader/capture utilities also still import Python executor helpers; this change
removes the default candidate service, not all Python imports in the evaluator.

Real-container controls verify owner-loss cleanup through the evaluator helper,
no command replay and private-state masking. Actual pinned OpenCode synthetic
conversation executes through native Docker; the actual whole runner with empty
auth confirms native policy/configuration and retained refusal/cleanup. Nine combined
controls pass, both actual native/external+sandbox runner configurations pass, and
23 VM/sandbox/turn/record controls run with one optional skip. No real inference;
native Rust/Lua binary unchanged. Evidence:
`eval/evidence/native-opencode-runner-docker-migration-offline-1/`.

### First registered native recovery attempt failed independent grading

Plan native-mcp-docker-recovery-plan-1 ran once:8 requests/14,374 measured tokens,
50.479s. Native gateway/MCP/Docker, checkpoint SIGKILL, same-session restoration,
shared budget, original call/args not repeated, model/route receipts and cleanup
were observed. Independent grader exited127 because the chosen minimal image had
no Node runtime. Overall acceptance remains **failed**; functional quality is
unassessed. The task was not regraded and the model was not rerun. Original result,
source and report remain under native-mcp-docker-recovery-development-1*.

Development runner and registered recovery wrapper now qualify their actual grader
before starting inference: execute known reference in a separate private workspace,
then require a deliberately invalid implementation to fail with confirmed cleanup.
Reference files are removed before candidate processes start and are never copied
into candidate state. The minimal image fails this gate; the existing pinned Node
image passes both controls. Whole-run negative control confirms no gateway, auth
store access, command service or charged request when grading runtime is absent.
Native/external+sandbox empty-auth and task/VM controls13 run with one optional skip.
No further model inference; evidence `native-recovery-grader-qualification-offline-1/`.
Historical frozen plan/results remain unchanged; any future attempt needs a new
registered source/image plan and must retain this failure.

### Native-tool reference and frontend-memory runners use Rust gateway

`run_native_reference.py` now requires registered `native_controller` and
`native_controller_sha256` before workspace/process creation, starts that native
gateway with the existing OpenCode native profile, validates its delivery receipt
and reads budget/model/route receipts under `gateway/inference/`. Controller change
or leftover capability makes qualification inconclusive. The setup helper imports
pure evaluator environment setup directly. Old plans require their original source
revision; there is no Python gateway fallback.

`run_frontend_memory_compare.py` likewise uses its already frozen native controller
for both OpenCode/Codex profiles and nested receipts. Startup failures stop the
owned process; comparison qualification also requires unchanged controller and
removed capability. No comparison measurement or Codex client conversation is
claimed by this migration.

Actual sandboxed OpenCode reference with empty auth confirms native charged refusal,
cleanup and preserved inconclusive quality; grading is deliberately stubbed for this
transport control. Direct native gateway controls cover both frontend profiles with
empty auth and no provider attempts. Existing synthetic native-tool conversation,
sandbox, reference and parent/comparison controls24 pass; final admission/identity/
gateway/comparison controls9 pass. Initial optional fixture test lacked PyJWT under
general Python; failure retained, existing fixture passes in evaluation venv.
No real inference; native binary unchanged. Evidence:
`eval/evidence/native-reference-gateway-migration-offline-1/`.

Checkpoint/native-tool recovery, narrow/container gateway callers and legacy executor
dependencies remain. Hard-task grader qualification and fresh source/controller
registration are required before future paid reference/comparison evaluation.

### Linux narrow reference and read-only connectivity probe migrated

`run_native_narrow_linux.py` now freezes the standalone native controller, checks
native delivery/profile, reads nested budget/model/route receipts and requires final
controller identity/capability cleanup for measured acceptance. Container source-read
observer and grading contracts remain unchanged. The actual Linux candidate was not
rerun; only its parent gateway path was exercised with empty auth.

`gateway_client_probe.py` now uses its Full tool binary's `control gateway` command,
pure evaluator records and nested native route receipts. A private client TMPDIR
fixes startup failure on an inaccessible shared `/tmp/opencode`; the failure is
retained. Actual pinned OpenCode read-only probe with empty auth records charged
native refusal, cleanup and failed connectivity, never a successful read claim.

Also corrected the preceding planned reference/comparison callers to invoke
`native_controller gateway`: that field denotes standalone `hrns-control`, as in
existing native-worker plans. The preceding controls had used Full `hrns control
gateway` instead; they proved that interface only. Current controls use the actual
standalone artifact and frozen hash, without filename-based guessing or fallback.
Final13 controls run with one optional Linux-candidate skip. No real inference;
Rust/Lua binaries unchanged. Logs and refusal reports:
`eval/evidence/native-narrow-probe-gateway-migration-offline-1/`.

The remaining live Python gateway CLI caller is native_checkpoint_stage.py, which
requires the native-tool acknowledgement recovery hook before migration. Its live
dependency manifest also needs updating. Other legacy service imports/executor
callers remain; this is not complete Python deletion or Full v1 acceptance.

### Native acknowledgement hook and Python gateway CLI retirement

Rust gateway now implements explicit multi-ticket native-tool evaluation hook:
128 tickets/4,096 tracked acknowledgements, exact argument/output identity checks,
hashed private receipts, continue through the same Broker or discard before
accounting. Policy/duplicate/changed history, invalid release, expiry, cancellation
and capacity remain closed. Normal Full/gateway never waits. The checkpoint stage
now uses frozen standalone controller, nested inference receipts and controller/
capability qualification; its registered source manifest names the native code.

Removed control/gateway.py, its unused smoke helper and own service test module,
plus the obsolete Python entry-point flag test. No implementation relocated. Native
controls replace the CLI checks, including capability rotation/restart budget and
rejection of duplicate owners. Legacy auth/Broker/HTTP processor/executor libraries
remain dependencies of other code/fixtures; do not call all Python removal complete.

Native HTTP/profile controls38 pass; actual-client scripted integration18 pass;
remaining control suite129 run/21 optional skips passes. Sequential Cargo all/default/
minimum pass, bound controls pass in both native binaries, final strict Clippy and
Full build pass. Initial Clippy test-module ordering failure and integration failures
are retained. A stale fixture search-binary pin and absolute512 UID-process launcher
were exposed. The offline fixture pins current rg and explicitly selects existing
relative-NPROC64 launcher; no frozen live plan/budget/result was changed. Added actual
child-spawn preflight before model requests: exec-only probes had hidden exhausted
UID-wide limits. Old absolute launcher currently fails before inference; explicit
relative launcher passes. No real inference or retry/regrade of failed attempt1.
Evidence: `eval/evidence/native-ticket-barrier-offline-1/`.

### Python auth/login and Unix broker CLI retirement

Removed the unused Python login callback server, auth command dispatcher, Unix
broker server/CLI and exact-marker smoke/worker-smoke entry points. No replacement
Python service was introduced. Current authentication/status/pause and inference
transport use native Rust. Practice-matrix account admission now runs the selected
registered native controller, checks exit status and summary shape, and has no
Python fallback. Historical plan sources require their original revision.

Legacy auth/Broker primitives remain imported by other libraries/fixtures; executor,
VM and other legacy transport dependencies remain unfinished removal. Retirement
of these entry points does not mean all Python product code is gone. Native
synthetic-state status/pause/private-file interoperability controls remain; removed
smoke test covered only its now-deleted marker helper. Control127 tests /21 optional
skips and native/matrix14 controls pass. Initial discovery-path collision and stale
deleted-smoke import failures are retained under
`eval/evidence/python-auth-broker-cli-retirement-offline-1/`. No real inference.

### Codex persisted-session attempt remains failed

The preregistered installed Codex two-turn attempt completed its first code-tool
write through the native gateway. The second client process refused to resume in
the non-repository evaluation workspace before inference because its trust flag
was not effective at that command position. Its registered result remains failed;
no multi-turn continuity is established. The runner's resume command now places
the flag before the subcommand, and the installed CLI accepts its help path offline.
Any subsequent actual-model attempt needs a new pushed plan and separate evidence.
See `eval/evidence/native-codex-multiturn-interpretation-1.json`.

### Optional pipeline tool image without Python

`fleet/images/native-tools/` now builds a Linux amd64/arm64 image with Chromium,
Poppler PDF text extraction, DuckDB CLI and BusyBox. DuckDB 1.4.5 is pinned by
SHA-256. The image has no Python, pip or Playwright. The optional
`recipes/pdf_text.lua` tool calls `pdftotext` through the native Docker executor.
One actual Full parent → Minimum child pipeline published digest-verified text
from the retained invoice PDF; a separate networkless, read-only Docker control
queried DuckDB. Evidence: `eval/evidence/native-python-free-tools-offline-1.json`.

The old Python image moved from `fleet/images/pipeline/` to
`eval/legacy_pipeline_image/` for historical evaluation. Previously generated
PDF/SQL steps remain tied to it. Migration is unfinished until new generated
sources and grading use native tools and the whole six-stage flow passes its
independent checks. The new image is optional task tooling; it does not change
the single-binary Full package size or imply zero dependencies for every task.

A separate fixed-response six-stage control now uses that image for real local
TLS/browser/PDF, evaluation Lua transformations, DuckDB CLI, and native parent
S3/Drive broker actions. It independently checks remote DB rows and bytes,
PDFs, credential non-disclosure and cleanup. The legacy six-stage and browser
conditions still pass. This verifies a Python-free toolchain for the example;
the transformation Lua is a fixed evaluation fixture, so generated-harness
acceptance and always-on fault recovery remain open. Evidence:
`eval/evidence/native-six-step-no-python-offline-1.json`.
