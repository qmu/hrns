# Native SSH deployment

Full can deploy a declared-file child to an operator-configured SSH target using
`deploy_harness` or a pipeline step's `remote` name. The parent, launcher, worker,
model accounting and file transfer are Rust; no Python process is involved in
this path. OpenSSH (`ssh` and `scp`) is an explicit external deployment tool.
The target needs a compatible hrns executable built for its architecture; the
parent copies that executable for each invocation. Lua is embedded in it.

Example parent configuration (paths must be absolute and outside its workspace):

```json
{
  "ssh": {
    "pi": {
      "ssh": "/usr/bin/ssh",
      "scp": "/usr/bin/scp",
      "host": "rpi-zero2-01",
      "worker": "/absolute/path/to/aarch64-linux/hrns",
      "seconds": 60
    }
  }
}
```

The target is selected by `remote: "pi"` in a `deploy_harness` call or pipeline
step. Existing `preset`, `plugins`, `model`, memory, resource limits, inputs and
outputs apply. A child model must still be granted by the parent. SSH children
currently have no command execution or recursive delegation; do not select
`image` or `exec: true`. This matches the legacy fleet SSH worker's capability.
An explicit parent read-only restriction cannot be widened by remote deployment.
Target names are visible to Lua/tools; SSH settings and credentials are not sent
to children. The TUI forwards the operator configuration to its native parent.

The Rust parent makes a fresh private remote directory, copies the executable,
then transfers only the selected task/configuration, source snapshots and declared
inputs. Native `remote-file` uses descriptor-relative confinement, rejects links,
traversal and private state access, and preserves binary bytes. Existing scope
bounds apply: at most 16 files and 16 MiB per direction, additionally limited by
the parent's per-file bound; at most four plugins and 16 KiB of source. Output
collection must succeed for every declared output before local publication.
Pipeline dependencies retain the existing SHA-256 checks and natural-language
handoffs. The worker's configuration contains resource bounds, not model routes,
provider credentials or SSH settings. Its environment is cleared.

SSH uses batch mode, strict known-host checking, no agent/X11/port forwarding and
bounded operations. This adds no human confirmation stage. Configure SSH access
in the parent environment before invoking deployment. An unconfigured or changed
host key fails instead of waiting for input. Bootstrap/transfer operations have
separate finite bounds; `seconds` (1–3600) bounds the remote worker, not the whole
setup. The shared native supervisor validates task identity, terminal outcome,
exit status and usage against the parent Provider. SSH exit alone is not success.
For a queued parent, bootstrap, copy and transfer check that job's cancellation
flag before starting each transport and while it runs. The remote-run spawn and
local output publication also recheck it. Cleanup may still run after
cancellation. This stops new steps after observed owner loss; a remote effect
already sent remains uncertain, and this is not a cross-host lease or atomic
remote fence.

`remote_receipt` records worker reaping, deadline/cancellation and Linux worker-only
memory peaks (unavailable on platforms without `/proc`). It is included in pipeline
reports; Web reports label this backend `native-ssh`. These memory samples exclude
the launcher, SSH processes and parent. They are not whole-product memory figures.

The launcher holds a private ownership lock; artifact transfers and cleanup refuse
while it is active. Successful cleanup means the native remote cleanup command
removed the invocation directory. Failure or missing acknowledgement does not
certify cleanup and outputs are not published. A launched bundle cannot be replayed.
Linux kills the worker when its launcher dies; the worker also has a deadline.

## Restart and connection recovery

Before copying the executable, the parent writes and fsyncs a bootstrap ownership
record in `.hrns/native-ssh.record` in its original workspace. The acknowledged
remote allocation already contains a private random owner marker. The bootstrap
record binds that path/owner to the configured target, local SSH executable SHA-256,
remote UID and OS machine identifier. The identifier is read before allocation:
Linux uses `/etc/machine-id`; macOS uses `IOPlatformUUID` through `ioreg`. Missing
or malformed identifiers and other platforms currently fail before allocation.
The path uses standard shell utilities (`sh`, `id`, `uname`, `head`, `stat`, `rm`,
`mktemp`; macOS also `ioreg`/`awk`), not Python or an already-installed remote hrns.

Bootstrap recovery can remove a partial, non-executable binary without running it.
It checks the machine/UID, private directory permissions, and the owner file's
type, permissions, link count, length and token before removal. No task input or
child execution can occur while this bootstrap record is current. A late SCP write
does not recreate its removed parent directory; each invocation gets a fresh random path.
Before any task/configuration/input transfer, successful preparation atomically
replaces this record with the existing initialized-bundle format, bound to the
native per-user installation identity. Older initialized records remain readable.
The initialized bundle's native cleaner still checks its active ownership lease.
Do not clone machine identifiers between distinct hosts: bootstrap identity is not
hardware attestation, and duplicate IDs cannot distinguish cloned machines.

Only one pending SSH
operation is allowed in this sequential supervisor. The scoped temporary directory
is not the journal's home. Successful cleanup changes the record to `removed`.

Ordinary startup and the daemon's idle/between-job recovery barrier inspect pending
records while holding the original workspace lock, before model inference or a new
queue claim. Recovery requires matching configuration and SSH executable, then
checks the phase-specific remote identity and ownership. It removes a preparation
bundle or an inactive initialized bundle; an already absent bundle is accepted only
with the matching recorded identity. Interrupted work remains unknown, outputs are not recovered
or published, and the task is never replayed. Ordinary runtime recovery sets `host.ssh_recovery`,
adds the unknown-outcome instruction to the model context and emits `ssh_recovery`
for TUI/Web display. Daemon recovery is exposed in its queue/policy state instead.
These notices contain `effects="unknown"` and `automatic_replay=false`; they do not
request human confirmation.

A temporarily unavailable transport, active owner, missing configuration or identity
mismatch leaves the record pending. The daemon keeps jobs queued and checks again
on its existing bounded recovery interval; a restored connection allows automatic
progress. No confirmation prompt is introduced. Malformed journals do not authorize
remote commands or directory removal.

The remote binary initializes a private installation identity at
`/var/tmp/hrns-host-UID/.hrns/host.identity`. It contains a random identifier, not
credentials. Do not copy this installation state between distinct hosts. Losing or
changing it causes recovery to refuse an absence claim; an SSH alias alone does not
prove that a response came from the original machine. The small identity is retained
across invocations; this does not change system packages or services.

Still incomplete: allocation before its acknowledgement/local record can leave an
empty directory and owner marker. Binary copying, task input transfer and execution
have not begun in that window; these unrecorded allocations are not swept.
Distributed ownership, periodic remote coordination and
artifact/pipeline resume. The legacy Python fleet parent remains pending migration of its other uses;
this native route does not make Full v1 complete.
New local declared-file staging workspaces are now journaled and reclaimed after
remote cleanup; see [scoped scratch recovery](native-pipeline.md#scoped-scratch-recovery).
