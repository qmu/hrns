# Native Full pipelines

Full's `run_pipeline` tool takes `{"specification":"pipeline.json"}`. The embedded
`pipeline` Lua extension orchestrates real native children; no Python process is
needed on this path. Generate and evaluate step plugins with `build_harness` first,
then select the retained source files for the steps.

Builder outputs can use a fixed isolated `inspection` command to validate semantic
binary content, such as querying actual DuckDB rows, before choosing a candidate.
It reads a digest-verified copy without model inference or publishing inspector
files. See the [builder specification](lua-recipes.md) for the schema and limits.
Pipeline completion itself still means successful execution/publication, not an
independent semantic acceptance judgment.

Browser acquisition stages can select [native browser workflows](native-browser.md)
for actual DOM login/forms and binary PDF downloads through the parent HTTPS broker.
The browser-to-six-step integration has an offline independent artifact control;
all-generated stages and live cloud acceptance remain open.

```json
{
  "id": "records",
  "output_prefix": "pipeline-runs",
  "steps": [
    {
      "id": "convert",
      "objective": "Convert input.txt to record.json using the supplied plugin, then finish.",
      "preset": "minimum",
      "plugins": ["generated/convert.lua"],
      "limits": {"max_requests": 4, "context_bytes": 24576},
      "inputs": [{"from": "record.txt", "to": "input.txt"}],
      "outputs": ["record.json"]
    },
    {
      "id": "summarize",
      "after": ["convert"],
      "objective": "Read record.json and write summary.txt using the supplied plugin, then finish.",
      "preset": "minimum",
      "plugins": ["generated/summary.lua"],
      "limits": {"max_requests": 4},
      "inputs": [{"step": "convert", "from": "record.json", "to": "record.json"}],
      "outputs": ["summary.txt"]
    }
  ]
}
```

The named input and plugin files must already exist in the workspace. All plugin
sources and dependencies are validated/snapshotted before the first child starts.
This example describes two already-created plugins; it does not create them.

- Steps run in array order. IDs are unique ASCII letters/digits/underscore/hyphen,
  at most 48 bytes. `after` names unique earlier steps; a dependency input must name
  one of their declared outputs.
- `preset` defaults to `standard`. `plugins` selects up to four Lua files, replacing
  inherited plugins for that child; 16 KiB per step and 64 KiB total source snapshots.
- Optional `model` selects the parent's default model or a name in its configured
  `elastic.models` array. All steps are checked before the first child starts and
  Rust validates each selection again. With direct HTTP or a socket broker, the
  parent sends that model on every request from the selected child. Credentials
  stay in the parent, and all models consume the same request/token budget.
  The automatic TUI broker receives the same model list. For a manually started
  native broker, also pass `--models '["cheap-model","strong-model"]'`; a worker's
  config cannot widen the broker's policy. Stdio transports remain model-pinned.
  Effort/verbosity stay at the parent settings. Deployment receipts record
  `requested_model`; this is routing evidence, not proof of upstream model identity.
  An ordinary Full TUI → native queue → generated two-plugin pipeline control
  checks both the deployment selection and the parent Provider's requested
  model route for each completed child.
- `limits` uses the child protocol's numeric request/token/turn/context/tool bounds.
  Rust narrows them to parent limits. At most 16 steps, also bounded by the parent's
  `max_subagents` (Full default: 16; explicit Full-build ceiling: 64); previous child invocations still consume that
  shared allowance. Request/token bounds are shared and may stop work earlier.
  The parent's `subagent_turns` defaults to 8 and independently caps every child.
  A step's `limits.max_turns:20` cannot raise that ceiling: configure
  `"subagent_turns":20` in the parent as well if the step needs up to 20 turns.
  This does not increase the shared request/token budget.
- `memory` supplies up to 4 KiB of parent-selected text. Explicit dependencies add
  bounded, labelled **unverified** handoffs. Combined memory has at most 16 entries.
  An ordinary TUI → native queue → child control observed the exact selected
  `parent_memory` entry in the child's local HTTP model request; this does not
  establish how a live cloud model uses that memory.
- Each child starts in a fresh private directory with declared input copies. Outputs
  are published only from a completed child when every declared output is available.
  There are at most 16 files / 16 MiB per direction, subject to parent per-file bounds.
- Dependency transfers carry the preceding output's SHA-256 receipt. Rust hashes the
  bytes it actually copies; a changed input stops the step before child inference.
- For one recoverable S3 conditional create, use a deterministic parent-owned step:

  ```json
  {
    "id": "publish",
    "objective": "Create this object from the declared input.",
    "inputs": [{"from": "database.duckdb", "to": "database.duckdb"}],
    "native_effect": {
      "kind": "s3_create",
      "action": "s3",
      "url": "https://bucket.example/reports/output.duckdb",
      "input": "database.duckdb"
    }
  }
  ```

  The parent must configure the named SigV4 action and grant its origin. This step
  runs no child or model; it accepts exactly one input and cannot combine plugins,
  outputs, exec, model, image, remote, memory, limits or other external effects.
  Rust sends a conditional PUT once per private run/step identity, then requires a
  fresh signed GET matching the original operation metadata and payload hash.
  An existing object conflicts rather than being overwritten. After a lost response
  or stopped parent, call `resume_pipeline` on the retained report: it observes the
  original operation and continues only the pending suffix. A missing object,
  conflicting operation, changed input or unavailable journal/ownership keeps it
  blocked; no automatic PUT replay occurs. Private records have finite capacity;
  refusal to retain evidence stops before sending. This recovery contract applies
  to this explicitly declared operation; generic unknown children remain blocked.
  Web save and queue validation use the same action/origin checks and perform no
  external request. A typed queued native step runs directly in the parent without
  a model turn. The graph editor preserves a loaded `native_effect` declaration;
  its ordinary child fields must still satisfy the restrictions above.
  TUI report inspection also offers `r` for a declared native S3 step left
  running/unknown, including a final step with no pending suffix. The queued
  read-back pins the displayed report hash and rejects later changes. This is an
  invitation to verify the effect; the report itself cannot authorize recovery.
  Returned-job notifications include the native read-back hint without URLs,
  response bodies or credentials. An unknown queue job can also carry this hint
  only for an explicitly native S3 step, with `source_job_outcome_unknown: true`;
  verifying that operation does not resolve the whole source job. Generic unknown
  children receive no such hint.

  日本語: 単一のS3新規作成は `native_effect` で親に実行させられます。子やモデルを起動せず、
  条件付きPUTと操作ID付きread-backを使います。応答喪失・親停止後は保存reportを
  `resume_pipeline` に渡し、照合成功時だけ未実行の後続へ進みます。404・操作ID不一致・
  入力変更・journal/所有権不明では停止し、PUTを自動再送しません。
- A step may declare up to eight S3 or Drive `external_effects` before it starts. Each
  entry fixes `kind`, parent action name, HTTPS target, and one
  declared step input destination. Validation checks that the action uses
  S3 SigV4 signing or OAuth refresh, and grants the URL origin before any child starts:

  ```json
  {"external_effects":[{"kind":"s3","action":"s3","url":"https://bucket.example/reports/output.duckdb","input":"database.duckdb"}]}
  ```

  A Drive entry uses a query-free files base URL and a pre-generated file ID:

  ```json
  {"external_effects":[{"kind":"drive","action":"drive","url":"https://www.googleapis.com/drive/v3/files","file_id":"PREALLOCATED_ID","name":"invoice.pdf","folder_id":"FOLDER_ID","input":"invoice.pdf"}]}
  ```

  For a parent-configured static access token, add `"token":"SECRET_NAME"`
  to the Drive effect and select its static action. `token` is a secret name,
  never the token bytes. Validation checks that the action grants that exact
  placeholder and URL origin before child dispatch; the parent adds the
  Authorization placeholder to both GETs without OAuth refresh. The token
  value remains inside the broker.

  After that child completes, the parent rechecks its recorded source bytes
  and compares the remote SHA-256 and byte count. S3 uses one signed broker GET;
  Drive uses the parent OAuth action or granted static token, then reads media bytes
  and metadata to check the exact ID, name and sole parent folder.
  The next step starts only after a 200 exact match. A mismatch, missing object
  or unavailable read-back records `effect_unverified` and leaves later steps
  pending without PUT replay. `resume_pipeline` repeats the GET for every
  completed declared-effect step before continuing a pending tail; failure
  leaves the report unchanged. If a stopped `effect_unverified` step's saved
  child artifacts remain valid and its remote object later matches, resume
  promotes that row to completed and runs only the pending suffix. The exact
  pre-resume report is archived. `reconcile_pipeline` remains local and labels
  these effects as requiring remote read-back. An undeclared external write is
  not covered, and a matching object does not prove other effects absent.
  A general effect ledger remains separate.
  The native Web pipeline editor and queued submission validate effect actions
  with the parent's redacted broker action catalog. This validation path can
  list actions only; remote reads and writes remain in the executing parent.
  Web → queue → child controls confirm that a matching Drive object allows the
  suffix and changed bytes leave it pending, with a saved Web follow-up.
  Fleet can queue a typed pending-tail resume from the saved pipeline report.
  Web previews the report SHA-256 and binds those exact bytes to the queued
  job; the parent checks the binding again before running Lua. The resume
  path rechecks declared effects with parent credentials and dispatches only
  pending children after a match. A changed report fails before execution,
  while a still-mismatched remote object returns `blocked` and leaves the
  report and suffix unchanged. A matching Drive read-back through native Web
  → queue → parent has been exercised with the local HTTPS mock.
  Full agents can call `queue_pipeline_resume(report, id)` to submit the same
  hash-pinned job while their foreground turn holds the workspace. The saved
  result is available through `queue_job_result`; a native Web agent control
  exercises this route through parent Drive read-back and pending suffix.
  A human in Full's TUI can inspect the failed pipeline report and enter
  `/pipeline --resume REPORT_PATH` to queue the same hash-pinned read-back.
  The TUI reports an unverified external effect and does not retransmit it.
  `/pipeline --report REPORT_PATH` opens the bounded report summary directly;
  `v` from a saved job result opens the same view. When it shows an unverified
  effect with a pending suffix, `r` queues the read-back from that view. The
  displayed report's SHA-256 is checked again before submission, so a changed
  report requires reopening the view. The parent still checks the binding
  before execution.
  Queue completion follow-ups summarize a declared `effect_unverified` step
  and its pending suffix as a bounded `pipeline_recovery_receipt`. The receipt
  excludes remote URLs and credentials. It does not authorize a replay; the
  agent still inspects the cause before submitting a fresh read-back job.
  The queue parent revalidates the broker policy at execution: revoking an
  action after submission fails the job before any child or effect read-back.
  An actual native Web → queue → six-child control uses the four retained
  generated Lua stages and two prepared storage wrappers. Its local HTTPS
  cloud and installed Docker image pass normal, first-PDF 503 and expiring
  portal-session cases, followed by independent DB/PDF/S3/Drive read-back.
  This does not exercise live model-generated repair or real cloud accounts.
  The six-stage native cloud mock allocates Drive IDs first, freezes its
  specification with one S3 and five Drive effects, then executes the children.
  Normal, flaky-PDF and expiring-portal-session controls passed with the
  installed Docker task image; they do not establish real cloud acceptance.
- `write` defaults to true and may be false for read-only stages. Optional `image`
  selects a parent-configured native Docker executor and enables `exec` by default;
  `exec:false` disables commands for that step. Commands require write capability.
  Without `image`, this declared-file path still has no exec. Parent restrictions
  remain enforced; no human approval is introduced.

## Native command execution

Configure the parent with the absolute Docker client path and installed image IDs:

```json
{
  "docker": {
    "program": "/usr/local/bin/docker",
    "images": ["sha256:<64 lowercase hex digits from docker image inspect>"]
  }
}
```

Replace the placeholder with an actual local ID, then set a step's `image` to that
same ID. The image must supply `/bin/busybox` (for the deadline watchdog) and the
task's tools. Images are never pulled implicitly. This is an optional task toolchain;
the parent, child harness and executor control path use Rust/embedded Lua, not a
Python service. Docker configuration stays in the parent. The Docker executable
must be outside the parent workspace; native Docker cannot be combined with a
separately configured executor socket/stdio transport.

Each command gets a fresh container. Its working directory `/workspace` is the
step's temporary declared-file directory, shared with that step's Lua file tools.
Workspace files persist across commands; `/tmp` does not. The container has no
network, no Docker socket, no forwarded parent secrets, a read-only root filesystem,
no capabilities, no privilege escalation, a compiled-in seccomp profile, a 64-process
limit, one CPU and 512 MiB memory/swap ceiling. `/tmp` is a 16 MiB noexec tmpfs and
private `.hrns` state is hidden. Proxy environment injection from Docker client
configuration is explicitly cleared. The parent must run as a non-root user/group;
the container uses that identity for the bind mount.

The native runner bounds output, enforces deadlines, observes the container's exit
state and removes it before returning a successful execution receipt. Cancellation
also attempts bounded cleanup. Unconfirmed removal stops delegation without exporting
artifacts. Commands across all steps consume the parent's shared command allowance.
A child may return `completed` with `changed_paths: []` after verifying work done
through commands. That field lists observed direct write/edit operations, not the
output manifest. Command-created output files are collected and checked separately
against the declared outputs. A rejected direct-write claim can be corrected without
repeating the command or rewriting the file just to populate `changed_paths`.

Exit 137 without Docker's OOM flag is recorded as `internal_timeout_or_kill`, because
the watchdog and an explicit kill cannot be distinguished. Command-created artifacts
are verified by the declared-output manifest; `finish.changed_paths` remains limited
to directly observed write/edit effects.

This backend does not yet impose a total byte/inode quota on the writable bind mount.
Artifact publication retains its existing file/count/byte bounds.

Before container creation, the parent atomically saves and fsyncs an intent in
`.hrns/native-executor.record` (0600, outside Lua's session JSON namespace). It records
the trusted Docker program, pinned local Unix socket, daemon ID, unpredictable owner
label, container name and step workspace. Creation acknowledgement adds the immutable
container ID before `start` is attempted. Commands use the pinned socket throughout;
changing the Docker client's default context cannot silently redirect cleanup.

On the next worker invocation in the same workspace, Full recovers pending Docker
execution before loading plugins or making model requests. The TUI launches its worker
when a task is submitted; merely opening an idle TUI does not perform recovery.
Recovery checks the recorded endpoint,
daemon identity, container ID and ownership label, then removes only that container.
An acknowledged creation can also be reconciled as already absent on the same daemon.
An unacknowledged creation that is not found remains unresolved: a late create is
still possible. Ownership mismatches, unavailable/changed daemons or unconfirmed
removal return an error and retain the pending record. They do not prompt for approval
or reset it to success. Cleanup can use the recorded trusted Docker program when
the new invocation has no Docker configuration; an explicitly configured program
must match the recorded one. This does not grant images or exec to the new task.
Recovery also runs with `--no-exec`, since it cleans up an already-authorized operation
rather than starting another command. This native backend requires a local Unix
Docker endpoint; remote Docker/SSH execution is not implemented here.

Successful recovery records `last_recovery` with `command_outcome:"unknown"` and
`automatic_replay:false`. The model receives that fact and the TUI displays it.
The interrupted command is not replayed, outputs are not published, and later pipeline
steps are not advanced. Scoped temporary data is reclaimed by the separate scratch
recovery described below; published reports/artifacts remain in the workspace.
The native daemon also performs this recovery on ownership takeover while idle,
before it claims any job, including under `--no-exec`. Workspace contention or
unresolved recovery keeps new jobs queued. The last recovered unknown outcome stays
available to subsequent worker context even after an idle daemon removed the container.

## Reports

### Scoped scratch recovery

Before copying inputs into a native scoped workspace, the parent fsyncs a private
`.hrns/native-scratch.record` with its canonical path and filesystem device/inode.
Normal scope exit removes that workspace. On startup, and before daemon job claims,
recovery runs after Docker/SSH recovery under the original workspace lock. It
checks directory identity, ownership/private permissions and the scoped workspace
lock before deleting. A surviving local child inherits that lock, so a replacement
parent waits rather than removing files in use. Unavailable ownership, changed
identity or a symlink leaves the record pending and new daemon jobs queued; the
daemon retries automatically. An already absent directory can be acknowledged.
If a Docker cleanup is unresolved on normal scope exit, the mount directory is
retained too; worker exit alone does not prove that the container stopped using it.

Reclamation does not publish outputs, resume a pipeline or certify the interrupted
task. Its outcome stays unknown. Ordinary startup exposes `host.scratch_recovery`
and a TUI/Web event; the daemon exposes `recovery.scratch` to its queue/policy state.
No human confirmation stage is added. Records cover newly allocated declared-file
workspaces, including SSH staging and Docker workspaces. Existing untracked temp
directories, deployment-plugin/executor helper directories and empty allocations
interrupted before the record are not swept. This is not a global temp-directory
scan, storage quota, durable artifact store or distributed ownership mechanism.

### Pipeline records

Reports and artifacts live under
`output_prefix/<pipeline-id>-<session>-<sequence>/`. `report.json` is checkpointed
before and after each child. Step entries retain actual child status, source hashes,
model usage, artifacts and handoff. The `manifest` maps each child output name to its
published parent path, byte size and digest. TUI events show each step's status.
Returned steps also retain the bounded parent-observed `executor_receipts` from
the child. This includes browser failure categories and broker outcome status
without child stdout, URLs, or credential values. A failed pipeline's recorded
report can therefore supply these observations to a later fixed repair trial;
missing receipts still prove nothing about effects.

Before execution, each step records `requested`: preset, model (or
`inherits_model`), remote/image selection, exec and requested limits. These are
planned settings, not evidence that a child started or that requested limits were
applied. Returned `deployment` metadata takes precedence in the Fleet view.
Pending settings are labelled `planned`; missing measurements stay blank.
SSH worker time and peak memory come from `remote_receipt`, exclude transfer,
launcher and parent processes, and do not measure whole-product resource use.
Fleet treats a stored `running` checkpoint as unknown; reports are not live
ownership records and viewing them does not rewrite or replay the pipeline.

Failed/partial children, missing outputs, or ambiguous protocol failures stop the
chain. Later steps stay `pending`. A report left `running` after a crash is not proof
of completion. There is no automatic replay or resume of uncertain effects. A
`completed` pipeline means all child outcomes and declared transfers completed;
business correctness still requires independent acceptance checks.

This is not yet the complete six-step native product: browser integration,
content-addressed artifact storage, daemon
coordination and pipeline resumption remain to be migrated. Unsupported fields fail
before any step starts. Existing
Python pipeline files are not interchangeable with this native schema.

日本語: Fullの`run_pipeline`で、工程ごとのLua・メモリ・予算と宣言した成果物をネイティブの子へ
渡せます。依存工程の成果物はSHA-256を検査し、変更・欠落・部分完了なら後続を実行しません。
工程の`model`には親の既定モデルか`elastic.models`に指定したモデルを選べます。自動TUIブローカー
も同じ一覧を使い、全モデルで予算を共有します。`image`で親に設定したイメージを選ぶと、Rust側が
各コマンドをネットワークなしのDockerで実行し、終了と削除を確認します。記録からの自動再実行、ブラウザーや秘密情報を
使う元の6工程全体は引き続き移行中です。


## Native credentialed requests

An exec-enabled step can load `recipes/broker_http.lua` as one of its selected Lua
sources and call the parent's native HTTPS broker. The root worker config names
`secret_broker`, a private operator policy outside the workspace. Credentials and
policy paths are not forwarded to the child; requests use action/secret names.
`save_as` writes into the step workspace so declared outputs can be published;
`body_file` uploads a confined declared input or a file that the step produced.
For actual Drive v3 metadata-plus-file requests, select `recipes/drive_upload.lua`;
see [Google Drive uploads](native-secrets.md#google-drive-uploads). Its scoped-child
path is covered offline. Parent OAuth refresh/cache now works across scoped children;
real-account acceptance and rotating-token persistence remain open.
For S3 PUT, select `recipes/s3_upload.lua` and configure the parent action with
[SigV4 signing](native-secrets.md#s3-signed-uploads-and-read-back). GET/read-back on
that action is signed too. AWS-account acceptance and credential refresh remain open.
Scoped exec still requires an image selection; broker requests themselves bypass
Docker and run in the parent, while ordinary commands use the native executor.
Configured actions are currently shared by exec-enabled children; per-step action
narrowing is not implemented yet. HTTPS response/timeout status is available to
the child, and the parent must still verify business completion. Details and
unknown-effect recovery limits: [native-secrets.md](native-secrets.md).

## Six-step integration control

`eval/test_native_six_step.py` connects the native parent, six native scoped children,
the native HTTPS broker and real Docker commands to the existing local mTLS portal
and mock storage. It submits the report form, downloads five real invoice PDFs,
extracts JSON, creates CSV and DuckDB, uploads the database to mock S3 and the PDFs
to mock Drive. Independent assertions compare JSON/CSV with the fixed invoice data,
query the uploaded database in a separate read-only container, compare every uploaded
PDF byte-for-byte, inspect digests and check credential/cookie absence from workspace
and session artifacts. The parent starts with an empty PATH; no legacy Python fleet,
controller or broker runs. Python remains the test driver and the explicitly selected
PDF/DuckDB task toolchain inside Docker, not the harness runtime.

Run with an already installed pipeline-tools image (no implicit image pull):

```sh
HRNS_SECRET_BIN="$PWD/target/full-interactive/release/hrns" \
HRNS_NATIVE_PIPELINE_IMAGE=sha256:<installed-image-id> \
python3 -m unittest discover -s eval -p test_native_six_step.py -v
```

This is scripted-model integration evidence, not browser/RPA automation, real cloud
API compatibility, model-quality evidence, fault recovery or always-on acceptance.

The separately preregistered real-model integration subsequently passed once with a
prepared six-step specification: 27 requests / 61,876 provider-reported tokens, about
141 seconds including grading. It checked number/date/customer/net/tax/total for all
five invoices, exact CSV rows, independent SQL on the uploaded database and every
uploaded PDF byte sequence. Request receipts and provider metadata matched each
selected model. Parent orchestration itself used 13,934 tokens. This is functional
integration, not a generated-harness evaluation, injected-fault acceptance or a
controlled performance comparison. Evidence: `eval/evidence/native-pipeline-plan-1.json`,
`eval/evidence/native-pipeline-development-1.json` and `native-pipeline-interpretation-1.json`.

## Generated extractor integration evidence

A registered native Full parent generated and scored an extraction Lua plugin in
two fixed rounds on two training PDFs, retained the earliest tied candidate, then
deployed it unchanged into the fault-injected six-step pipeline. The follow-up
condition passed exact JSON/CSV, independent uploaded database queries and every
uploaded PDF byte comparison. A separate scripted native Docker replay called the
generated tool directly on five held-out PDFs without model repair. Usage: 40
requests / 84,694 tokens including generation/training. The previous condition
failed at CSV completion bookkeeping and remains in the evidence. See
[interpretation](../eval/evidence/native-generated-pipeline-interpretation-2.json).

Only extraction was generated; other stages were prepared. Both training rounds
scored 2/2, so no revision improvement was measured. The held-out data use the same
PDF template; this does not establish arbitrary-layout/OCR quality, browser automation,
real cloud API integration, a success rate or Full v1 completion.

## SSH steps

A step may select `remote: "name"` from the parent's configured SSH targets.
It retains the same plugins/preset/model/limits and declared artifact dependencies.
Remote steps currently forbid exec/image. See [native SSH](native-ssh.md) for
configuration, transfer bounds, cleanup evidence and unfinished crash recovery.

## All-six generated-stage acceptance (2026-10-26)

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
An ordinary current-source fixed-response replay separately passed all six
stages with first-PDF 503 faults and with a short-lived portal session. For the
session case, the operator policy explicitly marked the exact report-search
POST as read-only, permitting one parent-owned reauthentication replay after a
known expired-session response. The failed pre-change run and the independent
DuckDB grader's initial Docker bind timeout are retained in
`eval/evidence/native-cloud-current-source-offline-1.json`. This verifies
recovery for these declared mock HTTP conditions, not model-generated Lua
revision, unknown-effect replay, or real cloud accounts.
Next address real cloud adapters and generated-stage runtime fault recovery,
then the always-on/UI integration and remaining product acceptance requirements.

## Native cloud API protocol control (2026-10-26)

A native parent allocates Drive IDs and hands them to a declared-file child. Four
retained generated stages run unchanged; prepared S3/Drive wrappers use SigV4 and
OAuth multipart requests. Parent GET-only read-back retrieves database/PDF bytes
and Drive metadata. Independent schema/SQL/digest/ID/folder checks pass with actual
Chromium, TLS and network-none Docker. The local fixture implements a protocol
subset; no live model or real cloud accounts were used. This leaves fresh all-six
generation on these contracts, fault recovery and full product acceptance open.
Evidence: `eval/evidence/native-cloud-pipeline-offline-1/summary.json`.

## All-six generated cloud-contract acceptance (2026-10-26)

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
