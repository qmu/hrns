# Historical evaluation Docker executor

Full now includes a native Rust Unix executor service for the same socket
protocol: [native executor service](../docs/native-executor-service.md). The
Python service below lives at `eval/legacy_executor_server.py` for legacy
external evaluation conditions. New
Standard development Docker runs use the native service by default; its Docker
resource profile differs from this historical service.

`executor.py` is a trusted host-side component, using Python's standard library.
Docker is an optional deployment dependency outside the Rust/Lua worker image.
Rust's execution tool can use the per-workspace Unix service. With an explicitly
configured `executor_socket`, `--allow-exec` sends commands there and never falls
back to local execution. Without that setting, `--allow-exec` still executes
locally and is suitable only for trusted workloads.

Start the independent service with its fixed workspace, image and limits:

```sh
python3 eval/legacy_executor_server.py --socket /private/controller/exec.sock \
  --docker /absolute/path/to/docker --image sha256:FULL_LOCAL_IMAGE_ID \
  --root /absolute/task/workspace --wall 30 --memory 128
```

The socket parent must already exist with private permissions and current-user
ownership, outside the workspace. Configure the worker explicitly:

```json
{"executor_socket":"/private/controller/exec.sock"}
```

Use that configuration with `--allow-exec`. Both execution and inference socket
paths stay out of Lua's public configuration. Requests can select command arguments
and lower limits; they cannot select a root, image, mounts, identity or network.
An unconfirmed cleanup poisons the service, preventing further command execution.

The optional `--checkpoint-nonce` switch is reserved for trusted evaluation hooks.
An exact, capability-bound request pauses once after a committed mutation; worker
disconnect releases it. It creates no container and does not expand command policy.
The capability and hook must stay outside the workspace and model input. This is
disabled in normal deployment. See `eval/recovery.py` for the evaluation protocol.

The executable and its reviewed policy files must reside outside the writable
workspace. The executor rejects a workspace containing its own source. Only an
immutable local image ID or repository digest is accepted, and pulling is disabled.
The reviewed image must contain `/bin/busybox` with the `timeout` applet and the
tools needed by the project. Image selection and tool installation are trusted
operator decisions.

```sh
python3 eval/legacy_control/executor.py --docker /absolute/path/to/docker \
  --image sha256:FULL_LOCAL_IMAGE_ID --root /absolute/task/workspace \
  --wall 30 -- sh -c 'run-project-tests'
```

The container gets a writable workspace bind mount and a small temporary `/tmp`.
An empty, inaccessible read-only mount masks `.hrns`. The state mount point must
be a real, private directory owned by the operator. No auth directory, inference
socket, Docker socket, provider environment, or other host mount is added. This
requires credentials and the inference socket to be located outside the workspace
in the first place. Files deliberately put in the workspace remain accessible.

Execution uses a non-root UID/GID, all Linux capabilities dropped,
`no-new-privileges`, a read-only root filesystem, no network, and limits on memory,
swap, CPU, process count, descriptors, temporary storage, output and time.
Docker CLI proxy defaults are explicitly cleared (upper/lower-case HTTP, HTTPS,
FTP, ALL and NO_PROXY), preventing automatic host proxy-credential injection.
A synthetic private Docker-config test verifies both injection without the
override and absence with it. The
workspace bind mount has no disk quota by default; the bounded tmpfs policy below
is required when aggregate workspace capacity must be enforced. Memory/CPU/PID limits are separate
tool-worker limits, not measurements of the small controller's footprint.

The host's Docker default seccomp was observed to be unconfined. Therefore the
executor explicitly supplies the vendored Moby profile, checks its pinned SHA-256,
and rejects changed policy. Source commit, file hashes and Apache-2.0 license are
under `vendor/moby-profiles`. Updating the profile requires review and an explicit
checksum change; it is never downloaded at runtime.

Docker's init process runs as PID 1 so the BusyBox timeout can terminate its child;
running the timeout as PID 1 would make its watchdog unable to enforce that kill.
`timeout -s KILL` inside the container provides a second time boundary. The host
also bounds collection and forcibly removes the named container in `finally`.
`cleanup_confirmed: false` means cleanup is unproven, never success. Normal
completion and timeout cleanup have dedicated live tests. Immediate cleanup after
the host supervisor itself is killed with SIGKILL is not implemented; the internal
deadline limits the running command but cannot remove the stopped container.
The independent Unix service supervises worker disconnects, including a SIGKILL
of the Rust process; this has a live integration test. SIGTERM/SIGINT of the service
also triggers cleanup. Restart after SIGKILL of the service reconciles its protected `active.json` receipt
and container as described below; ambiguous creation/removal states still require
operator reconciliation.
Daemon/kernel/runtime vulnerabilities and hostile host users remain
outside this container policy's protection.

Unit tests require no Docker. Explicit live tests use an already installed pinned
image and touch only temporary workspaces and unique `hrns-exec-*` containers:

```sh
HRNS_DOCKER_TEST_IMAGE=sha256:FULL_LOCAL_IMAGE_ID \
HRNS_DOCKER_TEST_BINARY=/absolute/path/to/docker \
  uv run --project eval/legacy_control --locked python -m unittest discover \
    -s eval/legacy_control -p 'test_executor.py'
```

The live checks inspect process capability/seccomp/privilege status, state/socket
visibility, root filesystem protection, workspace writes, network denial, output
retention and deadline cleanup. They are part of implementation validation, not
the full adversarial suite or the three-agent quality evaluation.

To include Rust-to-container integration and abrupt worker death:

```sh
cargo build --locked
HRNS_DOCKER_TEST_IMAGE=sha256:FULL_LOCAL_IMAGE_ID \
HRNS_DOCKER_TEST_BINARY=/absolute/path/to/docker \
HRNS_TEST_BINARY=/absolute/path/to/hrns \
  uv run --project eval/legacy_control --locked python -m unittest discover \
    -s eval/legacy_control -p 'test_executor_service.py'
```

## Restart after a supervisor crash

The Unix service records an owned container name and a random 256-bit owner label
in private, atomically replaced, file-and-directory-fsynced `active.json` before
issuing Docker create. Cleanup success is recorded durably before another command
can run. On restart, while holding the service lock, the service inspects only the
recorded container and requires the exact owner label before force-removing it.
It never enumerates or sweeps containers by a broad name prefix. Only after this
reconciliation does it replace its owned stale Unix socket and accept work.
A live integration test kills the supervisor with SIGKILL while a tool runs,
restarts it, verifies removal, and runs another Rust tool through the service.

Recovery fails closed when Docker is unavailable, labels differ, removal fails,
or the record is unsafe/legacy. A missing container with a pending record is also
ambiguous: the old supervisor may have died during create. The service does not
clear that record or accept new work based on absence alone. An operator must
establish that no create request remains in flight and reconcile the exact
record before restarting; do not delete pending records just to bypass this
check. A crash after removal but before recording success has the same conservative
behavior. There is no automatic external watchdog to restart a dead supervisor;
container-side execution timeout remains independent of it. Full candidate-worker
isolation remains unfinished. The optional bounded workspace policy follows.


## Capacity-bounded workspaces

Both `executor.py` and `eval/legacy_executor_server.py` accept `--workspace-mib N` and
`--workspace-inodes N` together. These flags **require an already provisioned
bounded tmpfs**, rather than estimating usage or imposing a per-file limit.
Immediately before each model command, a fixed BusyBox guard inspects mountinfo
and statfs inside the container. It requires tmpfs, total filesystem capacity at
most the byte limit, a finite inode total at most the inode limit, and no nested
workspace mounts other than the fixed read-only `.hrns` mask. Failed validation
exits 125 before the model command runs. The model cannot change these settings.
The kernel enforces aggregate bytes and inode consumption during the command;
empty-file floods and concurrent writes share the same finite filesystem.

For a native Linux deployment, an operator can provision a dedicated tmpfs using
standard mount tooling, with the actual worker UID/GID and an empty mount point:

```sh
sudo mount -t tmpfs -o size=16m,nr_inodes=4096,mode=0700,uid=1000,gid=1000 \
  hrns-workspace /absolute/task/workspace
python3 eval/legacy_executor_server.py --socket /private/controller/exec.sock \
  --docker /absolute/path/to/docker --image sha256:FULL_LOCAL_IMAGE_ID \
  --root /absolute/task/workspace --workspace-mib 16 --workspace-inodes 4096
```

This service does not invoke sudo, provision mounts or silently substitute a
filesystem. tmpfs uses memory and is volatile; an operator must arrange bounded
input loading and trusted persistence outside the untrusted execution boundary.
Host file tools must use the same bounded filesystem to share its aggregate limit.
Ordinary Docker Desktop bind mounts generally fail this policy. Tests provision
small tmpfs fixtures inside Docker's Linux daemon and verify aggregate ENOSPC,
inode exhaustion, oversized limits, ordinary bind refusal and nested-mount
refusal. Those fixtures prove the guard/kernel behavior, not an end-to-end
production mount/persistence workflow. Persistent disk-backed filesystem quotas
and automatic bounded workspace provisioning are not implemented.
