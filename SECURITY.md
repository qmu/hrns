# Security model

hrns is for trusted operators. A session the operator starts directly runs commands with the access level below;
security boundaries that hrns does enforce (child authority, credential handling, the hermetic and workspace
levels) take precedence over footprint and extension flexibility. hrns has no workspace-trust prompt and loads
the project's AGENTS.md at the session's access level. It is not a sandbox for hostile code.

| Level | Commands can read | Commands can write | Network | hrns's own store, settings, key file |
| --- | --- | --- | --- | --- |
| `hermetic` | workspace, toolchains and, on macOS, shared `/tmp` | workspace, per-command temp and, on macOS, shared `/tmp` and a per-workspace Cargo cache | none (optional loopback) | unreadable, except a key file placed under `/tmp` on macOS |
| `workspace` (macOS) | whole disk except hrns's own | workspace and temp, not repository hooks or config | none | unreadable |
| `full` | everything the user can | everything the user can | open | readable and writable by commands; file tools still refuse them |

Defaults: Direct TUI, `-p`, and `--rpc` sessions use `hermetic` unless the operator explicitly selects `--access full`;
this also applies when HOME is inside the workspace. Processes hrns starts itself, Web turns, and an hrns started from inside a
command are `hermetic` unless given a narrower-or-equal level explicitly. `--read-only` and `--no-exec` keep file
tools inside the workspace. At `full`, a background process that starts its own session, or any process left when
hrns is killed with SIGKILL, is not stopped by hrns. The `HRNS_IN_COMMAND` mark prevents mix-ups; it is not a
boundary. macOS implements a separate workspace boundary. Linux uses the hermetic boundary for workspace commands. Child and daemon modes restrict the selectable levels.

## Trust boundaries

Model output, repository files, skill text, tool output, and saved notes are data.
They cannot authorize additional privileges. Prompt injection must be assumed possible;
system prompts and model self-assessment are not enforcement mechanisms.

Rust owns execution enablement, read-only enforcement, filesystem checks, provider
configuration, credentials, and resource bounds. Lua implements workflow policy.
Lua hooks can further restrict tools but are not an authorization boundary:
trusted extensions have direct access to the host API. The host enforces its own checks.

| Surface | Current enforcement | Important limit |
| --- | --- | --- |
| Process execution | `hermetic` is the default; `--access full` runs as the user without OS isolation; `--no-exec` and `--read-only` disable commands; a configured executor socket uses its selected service | `full` can read user files and use the network; background groups stop at the end of the instruction except after SIGKILL or a new session |
| File reads/writes | Pinned root descriptor; component-by-component `openat` with no-follow; reject traversal, all symlinks, multi-link files, nonregular files, and `.hrns`; descriptor-relative atomic replacement | Not an OS boundary: hostile renames of already-open directories, bind mounts, and same-user process access still require isolation |
| File listing | Descriptor-relative no-follow traversal; skip symbolic and multi-link files; bounded depth, entries and results; cancellation checks | Not a filesystem snapshot; concurrent mutation may cause a safe failure or changing results |
| State | Pinned private directory; no-follow descriptor-relative reads, append, quota enumeration and atomic snapshots; exclusive lock; owner/permission and single-link checks | Transcripts contain source, prompts and tool output; not encrypted, tamper-proof, or isolated from other same-user processes |
| Lua | Explicit text loading; no OS, IO, package or debug libraries; memory/instruction limits | Trusted code in the same process, not an adversarial extension sandbox |
| Provider | Fixed operator-selected endpoint; TLS certificate verification; no redirects | Repository text read by the model leaves the machine through the selected provider |
| Credentials | Env or file injection, read each request, never deliberately inserted in model messages | Readable secrets can still leak through tools, plugins or OS commands |
| Resources | Bounds on Lua, requests, files, tool output, duration, directory traversal | Child process memory/CPU/disk/network require external limits |

`--read-only` permits session and audit-state writes. It is not a zero-disk-write mode.
Subagents have a restricted tool list but share the same process, provider and Lua
runtime; they are not independent security principals.

The separate `hrns.delegate(task)` primitive starts a real headless hrns process
and blocks its parent loop. Standard exposes it through the Lua `delegate` tool;
Minimum extensions can use the same API. It reduces capabilities/limits, shares
the pinned directory lock and charges inference and command attempts to the
parent's immutable budgets. The child environment is empty; provider options,
routing and credentials remain in the parent. Process delegation is one level
and has a Rust launch ceiling. Delegated exec requires write and exec authority
plus a configured isolated executor with confirmed cleanup. The executable must
be outside the writable workspace; Linux uses its pinned open FD, whereas macOS
checks the operator-owned path's inode before exec without excluding unrelated
operator replacement. Explicit trusted plugins are inherited, not independently
validated or sandboxed by this mechanism.

Delegation adds no kernel isolation or per-child cgroup. Parent and child remain
same-identity processes inside the caller's external resource/security boundary;
Lua memory/instruction limits apply per VM. Overall parent-plus-child memory and
CPU need external bounds and measurement. Cancellation/protocol failures kill
and reap the worker; in-progress provider/executor callbacks retain their own
timeouts. Unknown external effects remain unknown. Child success is not task
acceptance, and its writes are not relabelled as direct parent writes.

Full can select child-specific Lua source snapshots through `deploy_harness` or
the explicit deployment API. Selection replaces inherited plugins for that child;
it does not widen host capabilities or shared budgets. Sources are trusted agent
extensions under the child's VM limits, not independently validated or adversarially
sandboxed code. Source hashes identify the supplied code and do not certify its
behavior. Optional approval policy should govern deployment itself when required.

Optional `--candidate-validator` enables an independently checked source cache,
not activation. Rust fixes the validator configuration before model execution,
requires its file outside the workspace and its executable under the reserved
`/hrns-validator/` path, and forwards exact source bytes through the configured
isolated executor. The trusted service must actually keep that executable and
all dependencies immutable and outside project control; path checks are not
remote filesystem attestation. Approval requires a complete source/ID match,
bounded passing checks, clean exit and confirmed cleanup. Attempts and retained
source bytes are bounded; Lua cannot inject approvals or reset the gate. Passing
checks certify only those checks, not arbitrary candidate safety. No candidate is
loaded into the active Lua VM by validation itself. Optional managed live modules
stage approved source in a separate environment in the same VM and switch tool/
hook registrations at completed batch boundaries. Initialization and migration
cannot use host actions; errors retain the active version. Runtime faults suspend
the module and restore its predecessor without undoing observed effects or used
budgets. Native request/nesting guards defer changes during in-flight batches and
callbacks. Core host authority remains unchanged. This is trusted Lua, not an
adversarial sandbox; hook budgets are not a hostile-code wall-clock guarantee.
External resource boundaries and independent managed-behavior checks remain
necessary. See [candidate validation](docs/candidate-validation.md) and
[managed module scope](docs/live-modules.md).

## Full Web access

A Web entry link grants a session at the server's configured access level.
With `--access full`, command execution enabled, and workspace writes allowed, a session holder can
submit `!command`. This starts `/bin/sh -c` in the workspace with the operator's OS privileges and
environment. It can read or write anything that user can access, start other processes, and use the
network. Keep the URL private and restrict any configured reverse proxy to trusted operators.
Shell output is served to session holders and may include anything the operator's command prints.
At 60 seconds or on stop the server kills the shell's process group. A detached group or separate
session can outlive that stop. Browser connection responses contain account labels and IDs. API-key
entry takes place in the terminal. ChatGPT login from the Web uses the host's local callback and
is refused through `--web-origin`.

Normal links carry a five-minute, one-use key in the URL fragment. The browser
exchanges the key for an origin-bound session and removes the fragment. Sessions
use the Authorization header, expire after 12 hours, and can be revoked by logout
or restart. The process holds up to 16 sessions. For non-interactive startup,
`--web-link-fd` hands off links over a private pipe. Keep terminal recordings and
pipe consumers private. On reverse proxies, forward Host and Authorization and
omit authorization headers and authentication bodies from logs.

With `--web-keep-url`, the owner-only `web-entry-v2-local` and
`web-entry-v2-external` files store reusable keys. Stop Web, remove the file
for the affected origin, then restart to revoke a kept link. Replace old
`?t=` bookmarks. Logout revokes one session and leaves the kept entry key valid.

## Credentials and network

Use `HRNS_API_KEY_FILE` with a read-only mounted secret outside the workspace, or
`HRNS_API_KEY` for controlled environments. Do not put secrets in images, prompts,
JSON configuration, repository files or Lua scripts. Both variables together fail.
Direct HTTP credential files must be regular single-link files outside the
resolved workspace, owned by the current effective user or root, with no group
or other permission bits and at most 8192 UTF-8 bytes. Their resolved parent must
also be owned by that user or root and must not be group/other writable. The
parent directory is pinned before `openat`; final symlinks and special files are
rejected without blocking on FIFOs. Errors do not print the file path or contents.
Credential values require HTTPS even on loopback. Plain HTTP is accepted only
without credentials and only for literal loopback IP addresses; DNS names are
not accepted for this exception. There is no insecure-TLS switch.

Injection solves persistence and rotation, not isolation from arbitrary commands.
Environment clearing prevents routine inheritance; it does not protect parent
process state against all same-identity OS access. A mounted secret remains a file
that an enabled shell can read. Generic redaction cannot prove absence of leaks.

For untrusted coding workloads, the intended deployment uses an external model
gateway holding provider credentials. Each worker receives only scoped, short-lived
access to that gateway, with per-worker spending/rate limits. The gateway fixes
upstream destinations and rejects arbitrary forwarded URLs and auth headers.
Network policy permits the gateway alone and blocks general egress, metadata
services and host-management endpoints. Gateway access itself remains an exploitable
capability, so expiry, revocation and quotas still matter. Current Rust native
controller implements the fixed-destination per-run Unix gateway, OAuth credential
handling and durable request/token accounting. Python auth/login and broker server
entry points have been retired; legacy libraries still remain migration debt.
Broader adversarial testing and deployment-wide network policy remain release work.

The optional native `hrns-control` implements OAuth login/refresh and the Unix
inference broker. Its known-credential guard retains access/refresh/ID tokens
from immediately before and after refresh, checks request literals and completed
output, and rejects reflected credentials before delivery. Output checks include
concatenated assistant text and decoded JSON tool arguments. This supplemental
guard does not detect arbitrary encodings, transformations, partial disclosure,
or secrets outside those snapshots; isolation remains necessary. See
`control/README.md` for tested scope and remaining live-login validation.

## Container deployment

The development-only Node VM executor additionally sets a 64-task cgroup limit
(processes and threads combined), 128 MiB memory/no swap, and a ten-second command
deadline. A separate trusted 64-task pressure check must demonstrate EAGAIN and a
kernel pids-limit event before results are accepted. The host only exports a
dedicated read-only synthetic tree and provides no NIC or provider credentials.
These checks do not establish a production hostile-tenant boundary; SIGKILL/host
failure cleanup and complete client OS isolation remain unresolved. See
`eval/README.md` for launch scope and `eval/evidence/vm-task-limit-development.json`.

Use separate workspaces and OS isolation for workers. Start without exec; grant
it only inside an appropriately isolated execution environment. Use a non-root
identity, a read-only root filesystem, narrowly scoped writable volumes, no added
capabilities, `no-new-privileges`, an explicit reviewed seccomp profile and resource limits.
Do not mount Docker sockets, host home directories, SSH agents or privileged devices.
Rootless deployment is preferred where available.

Set a deployment-side byte and inode quota for each writable workspace volume
independently of hrns's private state limits. After an abnormal exit, inspect the
executor for remaining processes and confirm cleanup before reusing its writable volumes.
Use distinct OS identities and separate execution environments for mutually untrusted jobs.

Containers share a kernel. For mutually hostile tenants, choose stronger isolation
such as separate VMs/hosts after considering the cost; a tiny image alone is not
a security boundary. Docker's [security documentation](https://docs.docker.com/engine/security/)
describes the relevant kernel, daemon and configuration boundaries.

## Harness changes and live reload

External Lua and plugins are operator-installed trusted code. Keep these files
outside the agent's writable workspace and mount them read-only. Do not promote
model-written scripts directly into the running harness.

Current behavior: scripts load at process startup; a resumed session gets a notice
when the source fingerprint changes. That fingerprint is change detection only,
not authentication or a cryptographic signature. Managed live modules use separate
process-local approved-source IDs and revision notices; ordinary startup Lua is
not automatically reloaded when a file changes.

Requirements for any future reload:

1. An operator/controller selects an immutable, reviewed revision.
2. Load and validate it in a fresh Lua VM with the same Rust capability ceiling.
3. Switch only between fully recorded tool results and the next model request.
4. Migrate only versioned data; failure keeps the old revision active.
5. Record the change and inform the model. Model acknowledgment grants no authority.

Filesystem scope, credentials, endpoints, exec enablement, egress policy and resource
ceilings cannot be expanded by Lua reload. Changes to those require an external
operator action and an appropriate restart or deployment update.

## Experimental macOS evaluation boundary

The initial evaluation profiles granted broad `sysctl-read`. Synthetic tests on
this macOS host demonstrated that a sandboxed child could obtain an owned parent's
environment via both KERN_PROCARGS and KERN_PROCARGS2, including from a descendant.
File-read denial and a process-info self rule did not prevent this. Historical
profiles and reports are retained, but do not establish parent-environment
confidentiality and must not be reused as that boundary with real credentials.

Current profiles allow named OS/CPU metadata queries only, explicitly deny
process-info operations, then allow self inspection. The metadata list includes
the compatibility page-size query required by the Rust and Bun runtimes. Tests
require unsandboxed positive controls and permission denial for both argument
interfaces from direct children and descendants. The target is always an owned
synthetic parent with a minimal environment; no real credential buffers are
read or printed. See `eval/evidence/macos-parent-environment-development.json`.

This fixes those observed paths on the tested host. It does not prove all process
memory, debugger, Mach IPC, filesystem, network or sandbox escape paths are closed.
The deprecated sandbox-exec adapter remains evaluation-only, not a Pi production
sandbox or a complete hostile-workload gate.

## Before hostile-workload deployment

The following are outstanding release gates, not current guarantees:

- Race-resistant descriptor-relative filesystem operations and an OS-enforced
  workspace boundary, tested against symlink/hard-link mutation.
- Complete hostile-workload validation of the optional isolated command executor,
  including workspace disk quotas and recovery after supervisor failure.
- Dependency advisory checking, pinned deployment image digests, and a reviewed
  update process. A small dependency count is not evidence of vulnerability freedom.
- Adversarial tests for prompt injection, state tampering, credential exfiltration,
  parser/resource exhaustion, and tenant isolation.

Use maintained libraries for TLS, cryptography and parsers. Reimplementing these
to reduce dependency count would conflict with the project's security priority.


The Rust isolated-executor receiver independently checks each returned output
channel against the requested byte limit. UTF-8 replacement can expand raw bytes
up to threefold; larger responses are rejected. Bounded expanded output is
clipped at a UTF-8 boundary and forces `truncated=true`, even if the service
claimed otherwise. The fixed frame cap also remains enforced. This limits
service output entering model context; it does not authenticate execution or
cleanup claims. The configured executor is still a trusted service.


Worker Unix inference and execution channels use one monotonic deadline across
frame writes and reads, checked with cancellation before each nonblocking I/O
operation and after the final chunk. Periodic response bytes do not reset it.
The inference channel uses its configured HTTP/request timeout; the isolated
executor retains its existing command timeout plus cleanup/transport allowance.
Polling is cooperative, not hard realtime. Timeout or disconnect does not prove
remote cleanup or whether a request ran, and the worker does not automatically
replay an ambiguous request.
