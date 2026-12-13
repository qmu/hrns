# Native Unix executor service

The Full binary can serve the existing framed `executor_socket` protocol for a
worker that is separately confined from Docker. The parent service uses the
native Docker executor, its crash journal and the same pinned local image rules.
It has no Python or inference dependency.

```sh
hrns executor-serve --socket /private/executor/exec.sock \
  --root /project --docker /usr/local/bin/docker \
  --image sha256:<installed-64-hex-ID> --wall 20 --memory-mib 128
```

Workspace selection refuses overlap with managed parent state (`.local/share/hrns-control`,
`.local/share/hrns-ui`, `.hrns`) under the effective user's home and invocation HOME.
This includes ancestors and descendants, symlink aliases, and locations where a managed
subdirectory has not been created yet. Select a separate project directory. The check
runs before service binding and before staging source; it creates no managed directories.
It protects these known locations from selection as task data, not arbitrary host process
access. A numeric UID without a passwd entry must supply HOME; neither identity source
being available is a refusal.

The pinned image must provide `/bin/busybox` and GNU `tar` on PATH. Workspace transfer uses
`tar --format=pax` in both directions; BusyBox tar alone cannot preserve nanosecond mtimes and is rejected.
Docker commands stage the selected workspace into a container tmpfs, run there,
validate the changed archive and write it back. The default per-command bounds
are 64 MiB and 4096 entries/inodes. An operator can select another bound with
`--workspace-quota-mib 64 --workspace-quota-inodes 4096`; both options are required
together. The task checks the mounted tmpfs limits before its command starts.
This bounds Docker command staging and its in-container workspace, not direct
host writes or the workspace's entire lifetime.
Archive hardlinks are accepted only when their target is an already imported
regular file in the same archive. They become independent regular files, and
their expanded bytes count against the quota. Symlinks, forward references and
private or escaping targets remain rejected; no host hardlink is created.
Regular files, including compiled binaries larger than 16 MiB, use the selected
aggregate workspace byte bound. Staging, hash checks and hardlink materialization
stream file contents rather than allocate a whole-file buffer. The aggregate
default remains 64 MiB. The parent can explicitly select up to 1024 MiB: the
source build plus Git metadata already exceeded the former 512 MiB ceiling.

The journal's stage path names one stable private holder directory. Archive
validation uses fresh contents, adopted beneath that holder before writeback;
replacing contents does not invalidate the journal's recovery location. Failed
archive imports leave the previous valid contents unchanged. Interrupted
writeback retains the holder and remains unknown: cleanup must not publish its
contents, clear the pending record or automatically replay the command. Old
records keep their original path/format; a missing old stage is not reconstructed.

The socket parent must be owned and private, outside the workspace. Only one
service may own a workspace. Startup resolves an unfinished native Docker intent
before publishing `Executor ready`; an unresolved cleanup refuses service.
Each connection carries exactly one 4-byte-length-prefixed JSON request with
`argv`, `timeout_secs` and `output_limit`. Unknown fields, duplicate JSON keys,
invalid bounds and extra data are rejected. A client disconnect or termination
stops the running command and triggers Docker cleanup. The service exits after a
disconnect; its caller must start a fresh instance for later work. A successful
response includes `cleanup_confirmed=true` and bounded stdout/stderr. A failure
returns a generic error without parent paths or Docker diagnostics.
The trusted service's stderr retains at most 32 diagnostic messages, each bounded
to 2048 bytes. Keep this log outside the worker-readable workspace.

Native Full JSON/TUI clients may request `"stream":true`. The service then sends
bounded `output` frames containing a channel and exact hexadecimal bytes, followed
by one `result` frame after cleanup. A missing or false `stream` field keeps the
original single-result protocol. Full clients using an executor socket require the
native service for this protocol; a legacy service that rejects the field fails
closed without a command replay. The TUI limits the transient preview to 16 KiB.

`eval/run_hrns.py --executor-backend docker` now selects this service and requires
`--native-executor` pointing to a Full binary. The legacy Python service remains
under the explicit `docker-external` condition, and the ARM64 VM condition remains
separate. The native service defaults to 512 MiB; the
Standard and sandboxed OpenCode development runners explicitly request 128 MiB.
The parent can explicitly select 16–2048 MiB; the default is unchanged. A source
build preflight exhausted 512 MiB, so development builds must register a suitable
ceiling separately from the small-command profile. A larger memory grant alone
does not prove builds can traverse the archive/writeback boundary.
An actual container cgroup control confirmed the 128 MiB limit. Other isolation
and runtime settings still differ, so historical comparisons cannot be relabeled
as equivalent. The native service currently has no evaluation checkpoint hook, so
the development runner requires `docker-external` or `arm64-vm` for its injected
kill-and-resume scenario.

The actual Docker controls in `eval/test_native_executor_server.py` verify an
invalid request has no effect, a direct native receipt, a Standard worker tool
call through the socket, a sandboxed OpenCode MCP tool call, cleanup after client disconnect, and SIGKILL/restart
recovery of an owned running container before a fresh command. Socket removal is
checked after normal termination. An empty-auth whole-runner control confirms
native service selection and cleanup, while correctly recording the unavailable
model as a failure. This does not prove same-model quality or whole-workspace
lifetime quotas. Additional real Docker controls passed default and explicit
tmpfs bounds, a bounded partial effect after a failed over-limit write,
writeback and native executor service execution; see
`eval/evidence/native-docker-tmpfs-positive-offline-1.json`.

The human TUI's Git view is a separate parent-side observation. It resolves Git
outside the workspace, clears inherited environment, disables global/system
configuration, sets an empty protocol allowlist, and gives only the Git child a zero process
creation limit. This prevents repository clean filters from becoming parent-side
commands; `--no-ext-diff` and `--no-textconv` alone do not prevent clean filters.
A required filter can therefore make the observation unavailable. Root Git views
are refused because the process-count boundary is not enforced for root. These
limits do not stop the active coding worker or its explicit executor commands.

## Native local task commands

Without an executor transport, task commands enter a workspace boundary on
macOS or Linux. The parent Docker client remains a separate fixed-program control
path. Missing OS/kernel capabilities refuse before task code starts and require
an explicitly selected isolated executor. They do not fall back to unconfined
host execution. Host-root callers and set-id task programs are refused.

The current profile uses the OS `sandbox-exec -p` facility (deprecated in the
installed `man sandbox-exec`) and the OS dyld support profile. Its checked platform
is macOS14.8.9 arm64; support on other releases is unproven. Default-deny rules
permit task workspace and per-command temporary-home I/O, public system runtime
files, the selected executable, and specific Rust toolchain/registry read paths.
The selected invocation path is retained for multicall programs such as rustup;
authority is granted to the resolved executable. Known managed parent roots and
the workspace's `.hrns` remain denied, including under a toolchain read grant.

Task HOME/CARGO_HOME/TMPDIR are private temporary locations; parent Cargo config,
credentials and Cargo git-cache remotes are not imported. Cached registry source is linked
read-only. PATH is the invocation's path, so Rust commands need a usable public
Rust toolchain path. The environment is cleared except explicit runtime fields.
Direct network, Mach service access, hardlink creation and other-process
argument-buffer reads are not granted. Additional libraries outside the declared
read roots can make a task program unavailable; this does not widen authority.
Selected browser/broker/executor capabilities keep their existing parent routes.

`test_native_task_sandbox.py` verifies synthetic file/environment/socket/process
canaries, descendants, temporary cleanup and a minimal offline Rust build/run.
This does not certify whole-tree resource limits, temporary recovery after hard
kill, every custom private realm, all inherited descriptors or live coding quality.
Those gates remain in the Full v1 plan.

### Linux rootless task boundary

The Linux helper is a fresh copy of the running Rust executable, pinned through
`/proc/self/exe`, with a sealed memfd containing bounded public paths/argv. It
creates user, mount, network, IPC, UTS and PID namespaces without a privileged
helper or external `unshare`/mount runtime. UID0 inside the namespace maps to the
original unprivileged host user. It exposes only selected workspace data and
read-only public runtime/toolchain mounts; `.hrns` is hidden by a read-only empty
mount. The current native route requires that private directory to exist. Normal
persistent workspaces provide it; ephemeral roots without it still need an
explicit isolated executor. Do not make children persistent merely to bypass
this remaining compatibility gate.

Mount sources are opened before setup and reopened in the cloned mount namespace
with matching device/inode/type. An old-namespace O_PATH mount handle cannot be
used directly for this bind. Restrictive and atime mount flags are retained on
remount; readonly/noexec/nodev permissions are never relaxed. The new root and
proc are read-only, private scratch is a128MiB tmpfs, and inherited FD3+ are closed.
Capabilities (including the bounding set) are emptied, securebits locked, and
no-new-privileges set before task code. Seccomp blocks namespace changes, tracing,
parent-FD retrieval, sockets, hardlinks and related escape paths. clone3 returns
ENOSYS for libc fallback; inspectable clone flags refuse namespace/unknown flags
and incompatible syscall ABIs. These are not whole-workspace or global quotas.

A trusted PID1 stays separate from task exec. Parent-death guards and a race-check
pipe connect it to the worker; its exit terminates the owned PID namespace,
including detached sessions. See the primary Linux documentation for
[user namespaces](https://man7.org/linux/man-pages/man7/user_namespaces.7.html),
[PID namespace init](https://man7.org/linux/man-pages/man7/pid_namespaces.7.html),
[parent-death signals](https://man7.org/linux/man-pages/man2/PR_SET_PDEATHSIG.2const.html)
and [seccomp](https://man7.org/linux/man-pages/man2/seccomp.2.html).

Full and Minimum each passed five native controls on `rpi-zero2-01`, Linux
6.18.50+rpt-rpi-v8 aarch64: synthetic private files/state/FD/environment, actual
reachable Unix socket refusal, sealed-spec validation, detached timeout cleanup
and worker hard-kill cleanup. Linux Minimum built and passed75 Rust tests; Linux
Full built and passed the filter argument/ABI control. The full Linux Rust unit
suite and other architectures/kernels remain unverified. All prior failing
controls are retained in `native-linux-task-boundary-development-interpretation-1.json`.

The offline development builder uses only an owned Docker volume and public
source tar input because host bind creation timed out on this Desktop setup.
The cache `hrns-native-linux-task-backend-cache-v1` is intentionally retained;
only its labelled per-run containers are removed. This build helper is an eval
Python driver, not a product runtime dependency.

## Optional parent phase timings

Set `HRNS_EXECUTOR_TIMING=1` on the trusted executor service to emit one JSON timing record per native
Docker transaction to its private stderr. The default is off. Records contain fixed phase names and
microsecond durations only, without argv, paths or output; they are not added to worker tool results.
Phases cover preparation, preflight, container creation/start, input export/upload, command execution,
output download/validation, owned removal, workspace commit, finalization and cleanup. Browser sessions
are identified separately. `transaction_completed` describes transport/writeback cleanup, not task correctness.
Failures can end partway through a phase and retain an incomplete transaction record. Timings include the
checks/bookkeeping inside each phase and do not isolate kernel CPU time. They never skip validation,
extend a command allowance or resolve an uncertain writeback.

On AArch64, the optional Standard/Full SHA dependency enables sha2's runtime-detected CPU backend with software
fallback. Existing digest checks are unchanged. The fixed native fixture measured a 34.5% reduction in warm
workspace round-trip time across two counterbalanced cells per binary; this is a scoped diagnostic, not agent
throughput or other-hardware proof. Output validation remains a separate measurable cost.

## Workspace modification times

Docker staging preserves file and directory modification times, including nanoseconds, across the private
snapshot, PAX tar transfer, validated import and host writeback. This includes metadata-only changes to
empty build-cache marker files. Directory timestamps are restored after writing children. Source conflict
checks include mtime, so an external touch also prevents writeback. Archive timestamps must be valid,
representable signed Unix times; malformed or duplicate PAX mtime fields reject the import atomically.
Timestamp mutation uses the same descriptor-relative, no-follow, single-link regular-file checks as modes.
This corrects the former zero-mtime transfer that could make Cargo execute an obsolete binary after edits.
The original failure and the model-free regression are retained separately; old model trials are not regraded.

## Optional parent command receipts

Add both `--record-dir /private/executor/commands-run-1 --record-limit 100` to retain
validated application requests and actual native results. The directory must be new,
absolute, under an owned private parent outside the workspace. Defaults do not record.
The limit is explicit (1..1000); each receipt is bounded to 2 MiB, plus atomic-write
scratch overhead. Select storage limits appropriate to the parent.

`command-000001.json` first records `stage=attempt_recorded` before execution. It is
not proof that a command started or finished. After a native result is observed it
records `stage=native_result_observed`, the exact result, requested argv, effective
wall/output/image/memory/quota policy, start time and elapsed time. Streaming previews
are not separately retained; the final bounded stdout/stderr are. This does not assert
result delivery, command success, goal acceptance or the truth of an agent's log.

A full or failed recorder refuses later application commands before execution;
existing record directories are never reused. Oversized/write-failed final records
leave the original attempted receipt, so incomplete evidence cannot become success.
Malformed requests are rejected before admission. The private evaluation-checkpoint
control RPC is excluded entirely because its argv contains a parent capability nonce.
Keep raw command/output receipts outside client authority; they may contain task data.


### Failed Docker creation diagnostics

If Docker create returns a failure/timeout or an invalid container-ID acknowledgement, the
parent retains `.hrns/native-executor.create.record` beside the ordinary intent journal.
It is the latest failed-create observation for the named container, not the current command
result or recovery authority. The private file is at most4096 bytes and includes exit code,
timeout/output-truncation flags and UTF-8-safe stdout/stderr prefixes of at most256 bytes each.
`prefix_truncated` distinguishes prefix capture from complete output. If the command runner
returns no result, status is `runner_error_no_result` with null result/output fields; raw Rust
error text, argv, environment and credential files are not copied. Normal successful creates
write no extra diagnostic file. An earlier failure file may remain; associate it by container.

A cleanup error may still be the returned tool error; this sidecar preserves the preceding
creation observation independently of disposable command scratch. The existing8192-byte intent
journal format/bound and ownership checks are unchanged. A sidecar with exit0 can describe an
invalid acknowledgement and does not prove successful creation or cleanup. Missing/pending
intent remains unresolved; neither absence inspection nor this diagnostic authorizes replay,
journal clearance or a success claim. The old failed comparison has no recoverable create
result and is not retroactively repaired by this feature.
