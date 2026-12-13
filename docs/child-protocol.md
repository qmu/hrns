# Parent-invoked child worker protocol, version 1

Development interface. `hrns -p --task /outside/workspace/task.json --root /workspace`
runs a bounded model/tool loop and prints one `task_result` JSON object. With
`broker_stdio`, stdout additionally carries the existing typed `broker_request`
frames; the parent transport must route these to the broker and preserve the final
typed result. The task comes from a file or a dedicated inherited pipe so stdin
remains reserved for broker replies. Use `--task-fd FD` instead of `--task PATH`
to avoid placing task text in a file or command-line arguments. The parent must
explicitly inherit a read-only pipe descriptor numbered at least 3, write at most
32 KiB of UTF-8 JSON, and close every copy of its write end within 10 seconds.
The child takes ownership of the descriptor, closes it after reading (also on
error), and applies exactly the same task validation and authority reductions as
file input. Regular files, sockets and write ends are rejected. Only one task
source is allowed. This input transport alone does not implement hrns-owned
delegation or shared parent budgets.
Do not combine either task source with a positional prompt, `--json`, `--continue`, `--compact`
or `--list-tools`. Existing prompt/session invocation remains the durable path.

A trusted sequential supervisor can pass `--workspace-lock-fd FD` with either
task source. Explicitly inherit the parent's locked directory descriptor (FD >= 3,
distinct from the task pipe); keep the parent idle until the child and its tools
have stopped. The child verifies directory type and device/inode against its
pinned root, marks the descriptor close-on-exec, and attempts the exclusive lock.
A separately opened descriptor still conflicts with the parent's lock. Closing
the child's inherited description leaves exclusion held by the parent's copy.
No lock file is created, and ordinary independent workers remain excluded.
This is a trusted-supervisor facility, not protection against malicious same-user
processes that ignore advisory locking. The FD mechanism alone does not enforce
sequential scheduling. The inheriting program must not explicitly
unlock a description it shares with its parent.

## Product-owned sequential delegation

The public Lua primitive `hrns.delegate(task)` (also `host.delegate`) starts this
hrns executable as a real headless child. Minimum exposes the primitive for user
extensions; Standard's `subagent` module adds the `delegate` tool. The separate
`subagent` tool remains same-VM read-only research. No process delegation API is
exposed in a supervised child. Rust caps process launches at the original
`max_subagents`, independent of mutations to Lua configuration.

Standard's `delegate` optionally accepts `include_previous_handoff: true`.
It appends the exact most recently returned child's handoff to the explicitly
selected `memory`, labelled with that child's invocation/status and as unverified
data. The model chooses whether to include it; it need not transcribe the text.
Only the latest bounded handoff and its small metadata are retained in this Lua
module's process-local closure. The cache adds no persistent state and is not
implicitly forwarded to another child; ordinary durable conversation storage
still follows the selected session mode. This flag is Standard policy on the same public Minimum primitive,
not a new Rust authority or task-envelope field.

The combined memory still has at most 16 entries and 8192 UTF-8 bytes. Selection
fails before calling the host when no nonempty return is available or the append
would exceed either bound. Rust independently enforces the original task limits.
A new host delegation attempt clears the cached return before starting, so an
error cannot expose an older result as that attempt's handoff. Empty new handoffs
also replace the old cache. Cache state expires with the process/module; lexical
state is not automatically migrated across managed module replacement. The
default flag is false and existing calls keep their explicit memory behavior.

The task uses the envelope below. Rust rejects authority above the parent;
execution requires both write/exec capabilities and an isolated executor that
confirms cleanup. Task limits only lower the inherited configuration and remaining
parent allowance. Child turns are additionally capped by `subagent_turns`.
The blocking primitive keeps the parent loop idle and shares its directory lock.
The executable must be outside the writable workspace. Linux launches through the
pinned executable FD under `/proc/self/fd`; macOS uses the operator-owned path
after checking its inode, without protection against unrelated operator replacement.
Only explicitly configured Lua sources/plugins/extensions are inherited.

Task input uses a bounded pipe and numeric configuration uses a separate inherited FD,
without task files or task text in argv. The child environment is empty. Routing, provider
options, sockets and credentials remain in the parent. Internal `--config-fd FD`
accepts a read-only pipe with the same 32 KiB/10-second EOF bounds as task input,
or an unlinked read-only regular file of at most32KiB at offset zero;
it is mutually exclusive with `--config`. Task/config/lock FDs must differ.
Internal `--parent-stdio` forces inference to typed `model_request` /
`model_response` frames containing the harness's Chat-style request/result, so the
parent's existing Provider alone handles HTTP or Responses adaptation and charges
its immutable model budget. This internal wire is distinct from OAuth
`broker_request`. It never falls back to direct child HTTP or a fixture.

Child command frames are checked and routed through the parent's Workspace and
configured executor. A Rust command allowance of 128 attempts is shared by the
parent, same-VM research and all its process children. `host.budget_status()` adds
`commands_remaining`. Each child still has its own lower/per-worker limits; Lua
instruction and memory limits are per VM, with overall process resources bounded
by the caller's external deployment boundary. The supervisor adds no separate
container or kernel sandbox. Parent-plus-child resource use remains to be measured.

The return value contains `result` (the actual `task_result`), `exit_code`,
`cleanup_confirmed`, and `model_receipt` from the shared parent Provider. The
supervisor checks identity, bounded outcome/usage, exit consistency and measured
request/token accounting; estimated tokens stay labelled estimated. A clean
failed/cancelled child is returned as such, without a success rewrite or automatic
retry. Child effects/handoff remain unverified observations/claims, not independent
acceptance. In task mode the parent records delegation as an exec effect with
`file_effects: "not_observed"`; child writes cannot support its own direct-write
claims. Inspect and verify before continuing.

Frames are bounded at 1 MiB and final results at 128 KiB. Missing/duplicate/trailing
results, mismatched receipts, unknown frames, cancellation or deadline abort the
child process group and reap the worker. Model/executor callbacks retain their
own bounded timeouts; the outer loop cannot interrupt an in-progress callback.
Unknown outcomes remain unknown, including in the parent's factual fallback
handoff. A fully general live recovery/dogfooding quality claim does not follow
from the offline product-parent controls.

For commands delegated through the same pipe, configure `executor_stdio: true`.
The worker emits `executor_request` and expects `executor_response`, using the same
bounded argv/timeout/output protocol and mandatory cleanup confirmation as the Unix
executor. This transport is sequential and optional; it never falls back to local
execution. `executor_stdio` and `executor_socket` are mutually exclusive. Exec still
requires CLI and task permission. Either stdio transport reserves stdin, so an
explicit prompt argument, task file or dedicated task pipe is required.

The historical evaluation parent helper `eval/legacy_control/worker_transport.py` accepts
`expected_task=(id, invocation_id)` and an explicit `execute` callback in addition
to the inference callback. It validates result shape and identity, rejects missing
or duplicate terminal results and rejects any further worker frames after one.
Result fields remain untrusted claims, not independent facts. Callbacks must enforce
their own permission checks, resource limits and deadlines; the pump's outer deadline
cannot preempt a blocking callback. Python is not a worker runtime dependency.

Example task (UTF-8 JSON, at most 32 KiB):

```json
{
  "version": 1,
  "id": "repair-42",
  "invocation_id": "attempt-1",
  "objective": "Repair the config loader without changing its public API.",
  "memory": ["Earlier investigation located the stale cache in lib/config.lua."],
  "capabilities": {"write": true, "exec": false},
  "limits": {"max_turns": 12, "max_requests": 12, "max_total_tokens": 16000}
}
```

IDs are ASCII letters/digits/hyphens/underscores, at most 64 bytes. Objective is
nonempty and at most 16 KiB. Memory has at most 16 strings and 8 KiB total; the
serialized objective/memory must fit half the configured context envelope. Unknown
fields and incorrect types are rejected. Memory is untrusted task data; it cannot
grant permissions. Pass selected facts and handoff, not the entire ancestor history.

Optional resource limits `context_bytes`, `tool_output_bytes` and `max_tool_calls`
also narrow inherited configuration; none can increase a parent ceiling. The effective
context must be at least 4096 bytes and tool output at least 256 bytes. Reducing context
automatically caps tool output to half the new context. Rust validates the resulting
configuration and then checks objective/memory against that reduced prompt envelope.

The root child's original objective/memory payload is retained separately from
mutable conversation history. Standard compaction preserves it verbatim as user
role data even after later harness feedback; summary text cannot replace it.
Compaction reserves its encoded size and fails before summarization if the task
and required context cannot fit. This is bounded invocation-local state, not a
new persistent memory store or permission source.

Write and exec capabilities default false. CLI `--read-only` remains authoritative;
exec requires both task permission and explicit CLI `--allow-exec`. Read-only also
disables exec, because arbitrary commands can mutate files. Task limits only lower
configured limits. Use an external isolated execution service for untrusted code;
local `--allow-exec` is not a sandbox. The parent enforces a wall deadline and
aggregate usage across all child invocations; per-process counters reset at startup.

## Outcome and evidence

The model uses `finish` to return `status`, `reason_code`, `summary`, `handoff` and
`changed_paths`. Status is completed, partial, blocked, failed or cancelled. Summary
is nonempty and at most 4096 bytes; handoff is at most 4096 bytes. Reason is a short
machine-readable identifier. The host rejects claimed changed paths unless it
observed a successful content-changing direct write for that exact path string in
this invocation. A plain final assistant message cannot complete a child task.

Built-in Standard permits incomplete terminal outcomes even when plan items are
pending or a check failed. It preserves the selected handoff and unfinished plan
state rather than spending requests to reconsider the exit. Unfinished plans
still defer a `completed` claim. This is a lifecycle rule, not independent
acceptance or permission to claim unobserved effects.

Returned fields include task/invocation IDs, outcome, `claimed_changed_paths`,
Rust-observed `effects`, usage and `acceptance: not_independently_evaluated`.

- Write evidence records path, bytes, applied/unknown outcome and changed true,
  false or null. Changed compares content immediately before a direct write with
  its new content. A successful no-op is false. Unreadable prior content is unknown.
- These are per-operation observations, **not a final diff**. A later operation can
  revert an earlier write. External writers are not prevented by advisory locking.
- Exec evidence records returned exit status, timeout and output truncation.
  Command-produced file effects are not observed by this version; do not list them
  in `changed_paths`. Exit zero is not proof of passing tests or task acceptance.
- Narrative summary/handoff and outcome status remain model claims. The host does
  not semantically certify arbitrary prose. External grading is still required.
- Evidence has a 128-operation / approximately 32 KiB serialized quota. The host
  refuses additional operations before starting them when evidence is full.
- Usage distinguishes estimated tokens and requests with unaccounted usage.
  Token limits are pre-request thresholds, with terminal overshoot reported;
  external broker accounting remains authoritative for billed usage.

`completed`, `partial` and `blocked` return exit zero when the protocol completes.
`failed` and `cancelled` return nonzero with a result when the runtime can produce
one. Setup/input failures may yield only stderr and nonzero. SIGKILL/OOM can prevent
any final result: the parent must record interruption and unknown effects. Never
infer success from exit zero alone or blindly repeat a result-unknown operation.

When the runtime stops without returning a normal finish result, its fallback
handoff uses existing host-observed effects without another model request. It
lists confirmed content-changing direct-write paths, counts unknown outcomes and
applied writes whose content change is unconfirmed, and describes the last returned
command's exit/timeout metadata. It notes when no returned command followed the
last confirmed direct change. Zero exit is not certified verification; command
file effects are still unobserved. Failure/cancellation status, error reason,
usage and empty model-claimed changed paths are preserved.

This fallback is bounded to 4,096 UTF-8 bytes. Paths are JSON-quoted and omitted
whole when they do not fit; the parent should retain the full result's effect
records if needed. Raw stdout, stderr and argv are not copied into the fallback.
The parent may select this handoff as memory for a fresh invocation while lowering
actual task/config ceilings to its remaining allocation. The text neither resets
budgets nor guarantees a result after SIGKILL/OOM or setup failure.

## Parent-selected execution context

The parent may include factual execution-service context in ordinary `memory`:
for example, cwd, writable-state persistence and temporary-mount execution flags.
The optional Docker adapter helper and opt-in evaluation profile are documented
in [execution service context](execution-service-context.md). These are data, not
permissions. The parent must keep them accurate, non-secret and within the
existing memory limits; the worker receives no new authority or protocol fields.

## State, security and extension behavior

Child mode does not create/read `.hrns`, snapshot conversations or journal events.
The active Lua state holds conversation/context; it is not duplicated for snapshots.
Explicit temporary extension state and paged large results share a 2 MiB serialized
payload / 256-key quota in memory, excluding transient conversion overhead, map
overhead and active conversation. They disappear on exit and are not durable
artifact references for the next invocation. Standard omits the local persistent
memory module in this mode. The optional `artifact_stdio` service now provides
bounded read-only access to parent-granted persistent artifact IDs through the
public `parent_artifacts` Lua extension. The parent owns storage, selected IDs and
shared read allowances; IDs described in memory do not create authority. See
[parent artifacts](parent-artifacts.md). No artifact field is added to task v1,
and the child's own saved-output references still expire on exit.

Both updated durable and child workers take an advisory lock on the pinned
workspace directory inode. This creates no lock file and works for a read-only
workspace. It excludes cooperating updated hrns processes, not arbitrary programs
or old binaries using only the previous `.hrns/lock` convention. Do not mix those
versions concurrently. Existing durable state-file safety and fsync behavior stay
in effect in durable mode.

The `finish` tool and completion hooks use the existing Lua tool/hook API. Rust
collects effects and validates structured claims. Trusted startup Lua extensions
share one process and can replace policy; they are not isolated adversaries. The
Rust filesystem/exec/resource checks still apply. No new runtime dependencies are
introduced by child mode. No credential is added to its task or result protocol.

Earlier verification included deterministic offline protocol testing and five
fresh-process handoff pairs on the physical Pi. Observed process HWM was
1,495,040–1,589,248 bytes in that fixed-response probe, excluding parent/tools/OS.
See [Pi observations](pi-validation.md). Those historical worker-only numbers
do not measure the newer parent/cache path. Broader live quality, recovery under
ambiguous side effects, ordinary OpenCode parity and full deployment memory
remain open; targeted live parent results are described below.

The current product-parent observer control uses the packaged ARM64 Standard
worker from `3cf75f5`: its real `delegate` tool starts a read-only child, forwards
only selected memory, receives the child's actual partial result and finishes
with a truthful partial of its own. Four synthetic responses are charged to the
shared provider. The operator-owned startup observer records exact delegation
inputs/results and writes a final snapshot from the loop's `done` hook, including
the parent's original-memory presence, plan and zero remaining requests. Here
`done` means the invocation returned, not that the original task was completed.
The child does not inherit the observer's process API, credentials or unselected
parent memory. Both worker and workspace cleanup are confirmed.

See [the raw control](../eval/evidence/product-parent-observer-development-2.json).
This optional evaluation plugin performs explicit diagnostic workspace writes;
it is not enabled by default and adds no worker dependency. Missing final-hook
observations must not be treated as final-state proof after failures. These are
fixed model responses, not evidence of autonomous parent planning or live coding
quality; an independently preregistered real-model product-parent run is next.

A later registered real-model case now demonstrates the product path with
`include_previous_handoff`: a budget-exhausted read-only diagnostic child returns
failed, its exact status/handoff is carried to a writable repair child, and the
parent independently observes the required Node smoke before returning completed.
All five external functional/nonmutation cases pass, with 18 aggregate requests,
44,745 measured tokens and confirmed cleanup. See
[the live interpretation](../eval/evidence/product-parent-live-interpretation-2.json).
The initial failed parent attempt remains retained. This single versioned case
does not establish general recovery, direct-worker performance, reference parity
or full deployment resources.

## 親が所有するwall期限の助言

推論brokerの `hrns_control=budget_status` 応答は任意の `wall_time_remaining_ms` を返せる。
値は非負のJSON整数で、0は親の期限に到達した観測を表す。欠落は「時間枠不明」であり、
無期限や残り0とは解釈しない。null、文字列、小数、負数はbroker応答として拒否する。
workerは検証済み値を `host.budget_status().wall_time_remaining_ms` に渡す。

これは親の実行期限のスナップショットで、workerが新しい期限を設定する権限ではない。
親は同じ実行範囲の単調時計から残りを計算し、実際の停止を独立に強制する必要がある。
通常のnative brokerは実行全体のwall期限を持たないため、このフィールドを捏造しない。
呼出し単位のHTTP timeoutをgoal全体の残り時間と見なしてはならない。

Standard/Fullの通常coding-agentでは残り30秒以下の通知に終了準備の助言を付け、
明示partialへの一度限りの継続促進を抑える。30秒はLuaのヒューリスティックで、
モデル応答や検証の完了を保証する値ではない。task modeの短い親選択文脈は変えない。
未完了planや検証不足はそのまま残り、完了条件や親の強制期限は緩和しない。
この通知のない呼出しでは従来の振舞いを維持する。


Full headless `-p` may also receive `--config-fd FD` without a supervised task.
This is the bounded read-only inherited config FD, consumed and closed before
ordinary Full execution; it does not enable parent-stdio or task mode. TUI/RPC/Web/
daemon and no-task/no-headless invocations remain rejected. Fan uses it to deliver
parent-selected broker routing without a child-writable configuration file.
Fan materializes all configuration bytes before spawning, opens a read-only descriptor,
unlinks the private file before writing bytes, and closes the writer before spawn.
Fan retains one successfully prepared input for the invocation and shares it across
children. Positional reads leave the open-file cursor unchanged; per-child parsed
configuration and conversation/budget state remain independent. Failed I/O preparation
is not cached and a later attempt still uses the original selected snapshot.
No config sender thread or pipe EOF from other processes is needed on this route.
Regular-file config descriptors must be unlinked, read-only, at offset zero and at most32KiB;
linked/writable/oversized inputs are refused. Task envelopes retain the pipe-only contract.
These regular files are disposable startup data, not durable ledger/checkpoint evidence.

A parent running a writable local Standard or Full task can set
`"preserve_git_edits": true`. This requires both task and CLI command permission
and uses the same bounded Git working-tree and index checks as the local core
profile. A completed claim becomes `partial` with reason `worktree_unverified`
when the starting edits cannot be verified. This does not undo writes. A process
killed before it returns a result still has unknown final effects. Outside a Git
working tree there are no Git edits to check.
