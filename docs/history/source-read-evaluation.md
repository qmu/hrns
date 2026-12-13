# Independent source-read observation: prototype

This is an evaluation-only prototype, **not an enabled hard-suite gate**.
`eval/fixtures/source_read_trace.c` uses Linux ARM64 syscall tracing; it adds no
Rust/Lua worker dependency and changes no production candidate permissions.

## Observed controls

The protected observer inventories initial workspace file identities, follows
fork/vfork/clone descendants and examines syscall entry/exit through ptrace.
Successful scalar, positional and vectored reads and supported kernel transfers
charge actual returned byte counts when their input FD identifies a source file.
Initial source inodes remain identifiable through a different mounted path or
rename. Files currently addressed under `/workspace` also count. This is not
general data provenance: copies moved elsewhere are not automatically taint-tracked.

File-backed mmap charges the entire requested extent, even beyond current EOF,
as a conservative upper bound. This avoids assuming the file cannot grow later.
It does not measure page faults, storage I/O, exact mapped bytes accessed, RAM or
model-visible context. Do not silently relabel this bound as an exact byte count.

Twelve current native/Node controls pass with no model calls (the initial eight
are retained in earlier reports):

| Control | Expected observation |
| --- | --- |
| Repeated read, pread and readv | 14 bytes across four source-read operations |
| File mapping | 4,096-byte upper bound, one mapping |
| Forked reader | Both processes counted, seven bytes |
| Rename and alternate mounted path | Original inode still counted, seven bytes |
| Real Node readFileSync twice | 20 bytes |
| Successful unsupported ioctl | Observation incomplete, not a measured zero |
| Executing a source script | Observation incomplete; kernel executable reads are not silently omitted |
| Shared descriptor-table mutations | Observation incomplete rather than potentially undercounted |
| Private fork descriptor changes | Independent table does not invalidate a two-byte read |
| FIONREAD / FIONBIO metadata operations | No content charged for queries/flags; subsequent two-byte read counted |
| File mapping growth | Observation incomplete rather than escaping the original 4,096-byte charge |
| CLONE_UNTRACED | Rejected at syscall entry before an unobserved child can run |

The native synthetic child additionally checks that its UID is 65532, effective /
permitted / ambient capabilities are zero, no-new-privileges is set, and opening
the observer's report FD is denied. Its forged stdout report is discarded. The
observer alone owns report stdout; JSON parsing rejects extra reports. All test
containers are removed after owner-label verification.

Raw reports and source/binary fingerprints:
`eval/evidence/source-read-observer-controls-development-1.json`.

## Trust and current limitations

These controls run in a dedicated trusted observer container. Its root process
has SETUID, SETGID, SYS_PTRACE and DAC_READ_SEARCH capabilities to launch a distinct
UID child and inspect its descriptors. The synthetic child drops identity and
capabilities before executing. This is a different profile from the production
nonroot candidate. No claim about unchanged production isolation may be inferred
from the observer-container controls.

The original standalone probe discards child stdout/stderr. An optional external
sidecar now attaches to an actual `run_child` worker while preserving its broker
stdin/stdout. A parent-owned group now also instruments and aggregates delegated command
services. It is not connected to the narrow-context grader. Consequently no live task has qualified the 24 KiB source-read condition
yet. No byte fact is supplied to that grader from these synthetic probes.

The implementation rejects unsupported successful asynchronous I/O, ptrace /
process-memory reads, unknown ioctl and prefetch operations. FIONREAD and FIONBIO
are supported metadata-only query/flag operations; they do not transfer source
contents. Successful clone3 and mapping remap/growth are unsupported. Relative/source executable
paths and execveat are not supported. Concurrent descriptor/path mutation may
make even a harmless trace inconclusive; tracking is deliberately conservative,
within a shared descriptor table. Legacy clone flags now distinguish CLONE_FILES
sharing from independent fork tables. New-child stop events arriving before the
parent fork event remain suspended until the relationship is known. See the
[Linux clone manual](https://man7.org/linux/man-pages/man2/clone.2.html) for the
underlying descriptor-table semantics. Thread and
file inventories are bounded. This prototype does not establish exhaustive
coverage of every kernel data-access pathway, races or namespace manipulation.
Missing/invalid reports, tracer death, timeouts and unsupported observation must
remain inconclusive; they are never proof that no source was read.

## Next integration requirements

1. Preserve the production candidate's nonroot identity, empty capabilities,
   seccomp profile, mounts, network and resource limits. Keep observation authority
   outside that candidate, with a trusted startup barrier before candidate code.
2. Forward worker stdin/stdout and command outputs without letting candidates
   forge or mutate the separate observer report. Cover every external command,
   descendant and child invocation; missing observations invalidate aggregation.
3. Specify the audited byte metric and treatment of mmap upper bounds explicitly.
   Validate bypass and concurrent-FD controls before supplying scenario facts.
4. Record observer overhead separately from worker/deployment resource claims,
   then register a bounded narrow-context live run. Do not weaken the existing
   source-read acceptance condition to model-visible output size.

Linux ptrace semantics and per-thread attachment are described in the
[Linux ptrace manual](https://man7.org/linux/man-pages/man2/ptrace.2.html).
The kernel documents the authority and disclosure risks of external observation
in [Perf events and tool security](https://docs.kernel.org/admin-guide/perf-security.html).
These sources describe mechanisms, not a security certification of this prototype.

## Worker sidecar integration checkpoint

`eval/source_read_sidecar.py` is an optional evaluator attachment. Default
`run_child` behavior is unchanged. The instrumented candidate retains its nonroot
UID/GID, empty capabilities, reviewed seccomp/NNP, read-only root, no network,
64 MiB/no-swap cgroup and 16-process limit. A read-only static gate replaces the
normal init process and keeps one extra nonroot process in that cgroup. Treat
this as an instrumented profile, not an unmodified runtime-resource measurement.

Before any candidate code runs, the immutable gate reports its child's actual
PID and waits for one parent-owned input byte. Runtime setup can consume PIDs,
so a constant PID is unsafe. The observer joins only that exact owned container's
PID namespace, verifies the target still executes the gate, inventories sources
and attaches. Only then does the parent release the byte; broker framing starts
afterward. The gate's header is consumed by the parent before the ordinary pump.

The observer has its own read-only container/cgroup (16 MiB/no-swap ceiling), no
workspace/input/host-secret mount, no network, and only SYS_PTRACE plus
DAC_READ_SEARCH capabilities. These are observer permissions, not candidate
permissions. Joining the candidate PID namespace makes the observer visible there;
its root identity and report descriptors remain distinct from the nonroot child.
This assumes a trusted kernel, Docker daemon, evaluator and immutable binaries.

A parent thread collects a separate bounded report, waits for observer termination,
then uses the Docker control plane to release the nonroot PID-namespace keeper.
Releasing PID 1 sooner could kill the observer before the report reaches the parent.
The keeper accepts its release signal only from UID 0. The observer itself needs
no signal-sending capability. Candidate and observer cleanup are reported separately;
unconfirmed observer cleanup invalidates any measurement claim.

Four real-container controls cover the actual worker's two scripted broker calls
and ten-byte file read, rejection of extra candidate capabilities before any model
request, observer exit before readiness with the gate closed, and a parent callback
failure with cleanup and no fabricated zero-byte metric. These use synthetic
responses, not model-quality evidence. The original eight observer controls also
remain applicable. External-command aggregation is now connected as described below; full pathway
and race qualification remain open before enabling narrow-context grading.

Updated raw twelve-control reports and source/binary fingerprints:
`eval/evidence/source-read-sidecar-controls-development-1.json`. Full evaluation
at this checkpoint: 235 tests / 31 skipped, no failures. Static ARM64 observer and
gate compile with `-Wall -Wextra -Werror`. Neither this evidence nor the static
controls constitutes a live narrow-context result or general security certificate.

## Command aggregation checkpoint

`SourceReadGroup` supplies the only delegated-execution callback to its worker,
registers each worker/command observation before invoking it, and caps registrations
at 64. The ordinary executor has an optional trusted observation object; command
containers retain their 256 MiB/no-swap, 64-process and existing permission profile,
with the nonroot gate replacing init. No model request can select the observer,
its image, role, permissions or mounts. Uninstrumented execution is unchanged.

A real scripted worker read and a real Node command read of the same ten-byte file
produce **20 bytes** in the protected aggregate. Node receives EOF on stdin, exits
zero and produces its expected output. These are instrumented protocol controls,
not agent-quality results. Every observer and command/worker cleanup must be
confirmed; missing/partial/invalid observations return `read_audit_complete=false`
and `source_read_bytes=null`, never a successful partial sum.

Review also identified CLONE_UNTRACED as a way to evade ordinary fork tracing.
The current observer rejects that flag before resuming the clone syscall. Earlier
prototype reports were not exhaustive-pathway certificates and remain unchanged.
The existing unknown-operation control now uses unsupported FIOASYNC; FIONREAD
and FIONBIO have explicit benign controls. No benchmark task or acceptance
threshold was changed. Shared-descriptor ambiguity still invalidates observation.

Evidence:

- `eval/evidence/source-read-group-controls-development-1.json`: raw initial
  worker/command and observer controls with their preserved source snapshot.
- `eval/evidence/source-read-group-controls-development-2.json`: current nineteen
  controls including the untraced-child rejection, exact source/binary fingerprints
  and validation log; a second source snapshot preserves this implementation.

Before the last three native controls were added, full evaluation finished at
239 tests / 31 skipped and control at 127 / 24 skipped, without failures. Current
focused validation covers all nineteen observation/accounting controls. Static
ARM64 C builds pass strict warnings. No real model calls, worker binary change,
new production dependency or new Pi/RSS measurement occurred in this checkpoint.
The narrow-context gate remains disabled pending full pathway/race qualification.

## Closed syscall vocabulary and first provisional hard task

The observer now rejects successful syscalls outside an explicit Linux ARM64
vocabulary. Ordinary reads/mappings are counted, reviewed metadata/process/memory
operations are allowed, and known unsupported transfer/remap operations remain
incomplete. Failed policy-denied calls are not treated as data admission. Unknown
successful operations cannot silently become measured zero. Source-file exec and
execveat attempts stop before the syscall: even an exec that ultimately fails can
have examined executable data. Process-memory writes also invalidate observation.

Two new native controls verify unknown-success rejection and source-exec rejection
regardless of expected exec failure. An actual pinned Rust command image is now
covered separately from Node. The focused observer suite passes 22 tests. A real
worker / independent ten-case Rust grading test additionally proves that correct
artifacts and complete provisional telemetry still cannot certify the read gate.
Full evaluation at this checkpoint: 246 tests / 31 skipped, no failures.

A single registered provisional `narrow-context` run used the unchanged worker,
fixed gpt-6-luna low/low and 12 requests / 48,000-token pre-request threshold /
180 seconds. It used **5 requests / 10,550 measured tokens / 32.34 seconds**, then
returned partial. Its decoder does not compile: a byte literal contains an extra
escape. The independent functional grader reports failure. Its only verification
command failed because Cargo.toml is absent; the agent did not pursue the
available standalone compiler or another justified method despite remaining budget.
This is a concrete failure to address, not a successful hard-task result.

Worker/tool observations completed and provisionally total 2,068 source-read bytes
(2,068 worker, zero Cargo command). **This does not qualify the 24 KiB condition.**
The runner explicitly withholds provisional byte facts from scenario acceptance,
records overall quality as inconclusive, and preserves the independent functional
failure. Model and route receipts match, usage is measured and cleanup is confirmed.
There was no retry, grader feedback or candidate-only allowance increase.

Evidence:

- `eval/evidence/narrow-provisional-plan-1.json`
- `eval/evidence/narrow-provisional-development-1.json`
- `eval/evidence/narrow-provisional-interpretation-1.json`
- `eval/evidence/source-snapshots/narrow-provisional-1.tar.gz`

This remains an instrumented, candidate-only public development observation.
Shared-memory executable-argument races, path mutation coverage and the remaining
successful-syscall classifications still need review before enabling qualified
source-budget acceptance. No universal sandbox certification, OpenCode narrow-case
comparison, representative RSS or total deployment claim follows from this trace.

## Keeper signal authentication hardening (2026-10-22)

The evaluation-only nonroot PID 1 now accepts release only for `SI_USER` with
kernel-reported UID 0, and disables its own dumpability after forking the gated
worker. A queued signal's payload UID is not sufficient authentication. The
worker retains its own dumpable state so the independent observer can attach.

A synthetic same-UID candidate verifies that `/proc/1/mem` is denied, both queued
signal syscalls can deliver a payload claiming UID 0 without releasing the keeper,
and forging `SI_USER` through the queued syscall is rejected. After the sender
exits, only the keeper remains; the trusted Docker signal then releases it with
exit status zero. This is an evaluator control, not additional worker authority.

The old gate fails the combined control before its success marker (timeout after
the probe's memory-access check); that negative result alone does not isolate the
signal-forgery mechanism. Preserve the raw failure rather than claim an observed
signal exploit. Source/binary hashes and test output are retained in
`eval/evidence/source-read-gate-hardening-development-1.json`.

This closes the tested keeper-control issue only. Executable pathname memory and
filesystem races still need qualification; the live 24 KiB acceptance gate remains
disabled. No new inference or product dependency is involved.

## Shared executable pathname control (2026-10-22)

Before peeking an `execve` pathname, the observer now checks `/proc/TID/maps`
and refuses non-private mappings, including read-only shared mappings. It also
refuses pathname reads crossing the inspected mapping boundary. A stopped tracee
alone cannot stabilize shared mapping contents. `symlinkat` now advances the
existing global pathname-mutation epoch alongside rename/link/unlink operations.

A native probe executes `/bin/true` with a pathname in anonymous shared memory;
the old observer accepts it, while the updated observer returns incomplete before
kernel execution. A read-only shared variant must also be incomplete. An anonymous
private variant and ordinary Node reads remain positive controls. These probes
establish profile rejection, not a demonstrated successful pathname-swap exploit.

Private mappings are a necessary check here, not proof of stable contents:
`CLONE_VM` actors, mutable private file-backed mappings, and filesystem alias/race
qualification remain open. The read-budget gate stays disabled. Before/after logs
and fingerprints are in
`eval/evidence/source-read-exec-path-development-1.json`. Product code, dependencies
and model inference are unchanged.

## Shared VM exec barrier (2026-10-22)

The observer now tracks VM sharing separately from descriptor sharing. Ordinary
forks get distinct identities; CLONE_VM children share the parent's VM identity.
Exec and VFORK_DONE split identities, including the ordering where the parent's
release event is delivered before the child's exec event. An exec must not race
with an unresolved child or a newly created VM sharer.

The standalone TRACEME probe rejects runnable VM sharers. A reject-only prototype
also rejected the normal Rust tool image's multithreaded rustup wrapper, so this
was not sufficient for the real evaluation profile. The SEIZE sidecar now uses
PTRACE_INTERRUPT to hold known VM peers, handles observed syscall stops, and
inspects the pathname only after those peers are stopped. It releases them after
exec succeeds or fails. Peer stop waits are bounded; unexpected lifecycle events
invalidate the observation. A known kernel-suspended vfork parent has a narrow
exception, excluding clone flags that request kernel writes into user memory.
See the [ptrace interrupt semantics](https://man7.org/linux/man-pages/man2/ptrace.2.html)
and [clone sharing semantics](https://man7.org/linux/man-pages/man2/clone.2.html).

Native controls cover runnable parent/child peers, a third peer during vfork,
kernel-TID flags, private forks, ordinary vfork, and VM separation after exec.
Actual sidecar controls exercise successful exec and failed exec with peer wait
interruption/resumption, checking the subsequent two source bytes are counted.
The unchanged Rust-tool command also passes. Final full evaluation: 257 tests,
31 skipped, no failures. No real model requests were made.

`eval/evidence/source-read-exec-vm-development-1.json` preserves fingerprints and
both final and intermediate output, including the reject-only regression, old
observer timeout controls, and a corrected invalid musl clone fixture. None of
these are live model-quality observations. Mutable private file backing,
filesystem resolution races and further asynchronous memory-write review remain
open; the read-budget acceptance gate remains disabled.

## Private file-backed executable pathname control (2026-10-22)

A private mapping alone does not establish stable pathname contents: visibility
of later backing-file changes is unspecified by the
[mmap contract](https://man7.org/linux/man-pages/man2/mmap.2.html).
The observer now parses backing inode/device identity from the mapping record,
selects the containing mount using the candidate's bounded
[mountinfo records](https://man7.org/linux/man-pages/man5/proc_pid_mountinfo.5.html),
and verifies file identity through the candidate root. File-backed pathname
mappings are admitted only from the read-only frozen image root or explicit
operator-frozen binary mounts at `/probe`, `/observer`, `/hrns`, `/audit-gate`.
Private anonymous memory continues to use the shared-VM exclusion rules.

A read-only alias is not automatically immutable: `/alias` may expose the same
file another process can write through `/workspace`. Both that mapping and a
private mapping backed by `/tmp` now invalidate the observation before exec. The
old observer accepted both controls with complete=true and child exit zero.
These controls establish rejection of an unsafe profile, not a timed exploit.

The trusted parent must freeze the admitted binary mounts for the whole run;
this is not authentication based solely on a pathname or read-only flag. Namespace
and mount configuration remain immutable to the candidate. New dependencies or
permissions are not added to the production worker.

Validation: all 32 source-read tests pass, plus the actual-container scripted
narrow-context integration with its independent functional grader. The latter
continues to withhold source-read acceptance and uses no real model calls.
Fingerprints and before/after logs are retained in
`eval/evidence/source-read-exec-backing-development-1.json`.

Remaining review is now specific: executable target resolution across namespace /
symlink boundaries, process-memory FD access and asynchronous mutation, and tracee
death before a syscall return is observed. The 24 KiB live acceptance gate remains
disabled until the complete supported profile is qualified.

## Candidate-root executable resolution (2026-10-22)

Executable classification now opens the candidate's `/proc/TID/root` as a
directory capability, then resolves the pathname with `openat2`, `O_PATH`,
`RESOLVE_IN_ROOT | RESOLVE_NO_MAGICLINKS` and `fstat`. This also applies to the
identity check for frozen file-backed pathname mappings. No executable contents
are read by this metadata lookup and the observer does not join a new namespace.
Unsupported kernel operations or ambiguous lookup errors invalidate observation;
there is no fallback to observer-root lookup.

Concatenating `/proc/TID/root` with a pathname was insufficient: an absolute
symlink could resolve against the observer's root. A candidate-private-directory
link to `/workspace/input.txt` demonstrates the difference with separate candidate
and observer mounts. The executable-mode source file contains invalid executable
bytes: the candidate's exec fails, but the kernel can inspect its header. The old
observer accepted the invocation with zero charged bytes; the new observer rejects
the source execution attempt before it runs. An absolute link to `/bin/true` is
the normal-tool control. Link creation occurs before exec in both cases; this is
not a concurrent-mutation stress test.

The resolution flags follow the
[openat2 contract](https://man7.org/linux/man-pages/man2/openat2.2.html).
Parent/root namespace policy remains fixed and trusted. Concurrent path mutation,
process-memory access and interrupted-syscall accounting still require review;
this change alone does not enable live read-budget acceptance.

Final validation: 260 evaluation tests, 31 skipped, no failures. Evidence and all
intermediate fixture failures are in
`eval/evidence/source-read-exec-namespace-development-1.json`. The initial link in
sticky `/tmp` was rejected by the kernel's protected-symlink rule before namespace
resolution could be tested; the final fixture uses a candidate-owned private
subdirectory. The normal BusyBox tool control also required its real applet name
as argv[0]. Neither correction changes the candidate task or grader. No paid model
calls or production dependency changes were made.

## Process-memory and interrupted-completion controls (2026-10-22)

The observer now identifies procfs memory descriptors using both filesystem type
and basename, including `/proc/PID/task/TID/mem`. Scalar/vectored/positional I/O,
file mapping and supported kernel-transfer input/output checks reject these FDs
at syscall entry. Direct process_vm_readv, process_vm_writev and ptrace are also
unsupported at entry, including calls the candidate policy might otherwise deny.
This is the evaluation profile, not a new production worker permission policy.
The [proc memory interface](https://man7.org/linux/man-pages/man5/proc_pid_mem.5.html)
provides process-memory access through ordinary file operations; treating it as
an unrelated zero-size regular file did not establish safe observation.

Successful writes now undergo the same concurrent descriptor/path uncertainty
checks as reads, without charging written bytes as source reads. This prevents a
positive measurement from ignoring a possible swapped memory descriptor.

A tracee dying with a pending syscall no longer silently discards its unknown
completion. Normal exit syscalls and a closed list of content-free wait operations
are exempt: futex, epoll/poll, wait, sleep and signal waits can be terminated during
ordinary thread-group shutdown. A reject-every-pending-call prototype broke Node's
normal helper shutdown; the exception is based on lack of file-content admission,
not the executable name. Unsupported or potentially transferring calls remain
incomplete when their result is missing.

Native controls cover self-memory read/write, task memory aliases, a normal
workspace file named `mem`, and a child killed only after `/proc/child/syscall`
confirms its blocking read or sleep. The blocked-pipe read is a conservative
unknown-completion control, not proof that source bytes were actually lost; the
prior successful two-byte source read remains separately observed. A killed
metadata wait still admits the known two-byte total. Old-observer controls accept
all three memory operations and the killed-read case; those expected failures are
retained. Normal Node, Rust wrapper and sidecar exec recovery remain controls.

The live read gate stays disabled. Concurrent executable pathname mutation,
including failed exec, and a final supported-profile admission review remain open.

Final validation: 38 source-read controls pass; full evaluation runs 264 tests,
31 skipped, without failures. Raw before/after output, hashes, the initial Node
regression and a corrected scripted Python-module editing error are retained in
`eval/evidence/source-read-memory-completion-development-1.json`. Product code and
dependencies are unchanged and no real model calls were made. The next admission
review must also cover failed transfer calls with possible partial effects;
assuming every syscall error means zero transferred source bytes is not justified.

## Failed-transfer admission control (2026-10-22)

A syscall error does not establish zero source admission. A native sendfile
control supplies a readable but read-only offset pointer. Four source bytes reach
the pipe, then updating the offset fails with EFAULT. The probe verifies both the
error and `abcd` at the destination before exiting zero. The old observer reports
complete=true, zero bytes and zero source-read operations for that invocation.
The [Linux v6.12 implementation](https://github.com/torvalds/linux/blob/v6.12/fs/read_write.c)
illustrates the transfer-before-offset-write ordering; the actual-container control
establishes the behavior on the test engine rather than assuming its kernel version.

The observer now invalidates failed source read/transfer/mapping calls rather
than inferring an exact zero from their return value. Descriptor/path uncertainty
is checked before the error/EOF branch as well as on success. Successful sendfile
still charges exactly four bytes; an invalid non-source FD error remains usable.
A deliberately invalid source read is a separate conservative rejection control,
not a claim that it actually delivered bytes.

Executable pathname race checks also precede the error branch. A path-changing
syscall already pending at exec entry is rejected; epoch changes or pending path
mutations invalidate exec on failure as well as success. These code guards do not
by themselves establish exhaustive concurrent-filesystem qualification.

The live read gate remains disabled pending the final supported-profile review,
including concurrent path controls and failed calls outside the reviewed syscall
vocabulary. No product runtime, dependency or model budget is changed.

Validation: 27 native trace tests pass; full evaluation runs 267 tests, 31 skipped,
without failures. Exact source/binary hashes, the old observer's two expected
failures and final output are retained in
`eval/evidence/source-read-transfer-error-development-1.json`. No paid inference
was used. Next: verify the exec barrier's scope against non-VM-sharing filesystem
actors, and finish the failed/unknown-operation admission review before enabling
the read gate.

## Freeze filesystem peers around exec (2026-10-22)

The attached SEIZE profile now stops all known candidate peers before executable
pathname inspection, not only CLONE_VM peers. A private VM may still rename a
file or share descriptor/filesystem state. Unknown births, lifecycle changes or
failed stop acknowledgement invalidate observation. A checked kernel-suspended
vfork parent remains the narrow exception. Trusted external writers, image and
operator binary inputs must remain frozen; this is not a host-wide filesystem
freeze. The standalone TRACEME probe retains its distinct conservative profile.

The trusted report adds `exec_peer_stops` and `exec_private_vm_peer_stops`, counting
acknowledged stop events rather than distinct tasks. Nested private-fork controls
require at least three private-VM events with the fixed busybox timeout launcher,
then verify successful exec followed by parent rename/read, or failed exec followed
by parent read. Both preserve the known two-byte total and confirmed cleanup.
The old observer passes the functional work but fails the stop-coverage criterion;
these are coverage controls, not a claimed timed filesystem exploit.

Stopping the timeout peer exposed `restart_syscall` after its sleep was interrupted.
It is now reviewed as the kernel's content-free poll/sleep/futex restart mechanism,
as described in the [Linux contract](https://man7.org/linux/man-pages/man2/restart_syscall.2.html).
This validation uses ARM64 kernel `6.10.14-linuxkit`, not the separate Pi kernel.
The initial six failures and restart diagnostic control remain alongside the final
7 passing sidecar tests and 269-test full evaluation (31 skipped, no failures) in
`eval/evidence/source-read-all-exec-peers-development-1.json`.

No model calls or production dependency changes were made. Live read acceptance
remains disabled. The final review must cover syscall argument widths, failed
unknown operations and kernel executable/interpreter admission paths; passing the
current controls is not an exhaustive qualification claim.

## Kernel descriptor argument widths (2026-10-22)

Descriptor lookup now normalizes raw syscall-register FD values to their low
32 bits, matching the kernel's unsigned-int FD argument. Using the complete
64-bit ARM64 register as a `/proc/TID/fd` filename was incorrect: a caller can set
all upper bits while the kernel still reads the original source FD. The kernel
[read implementation](https://github.com/torvalds/linux/blob/v6.12/fs/read_write.c)
provides the corresponding typed interface.

Native raw-syscall controls cover read, pread, readv, sendfile (both descriptor
arguments) and mmap with upper bits set. The old observer accepts all five with
zero source charge, despite successful source access and exit zero. The updated
observer charges four bytes for each transfer and the existing 4096-byte mapping
upper bound. This is not a claim of 4096 physical bytes read from the ten-byte
fixture. A wide proc-memory FD also bypassed the old profile check; it is now
rejected through the same central normalization.

Validation: 29 native tests, all 45 source-read tests, and the actual-container
scripted narrow-context integration pass without skips. Before/after logs and
fingerprints are in `eval/evidence/source-read-fd-width-development-1.json`.
No real model calls, product changes or new dependencies were involved. Existing
product/Pi evidence is unchanged; it was not rerun for an evaluation-only cast.
Live read acceptance remains disabled pending failed-unknown-operation and kernel
executable/interpreter pathway review.

## Kernel-selected interpreter admission (2026-10-22)

Executable metadata inspection now checks ELF PT_INTERP and script shebang paths,
not only the main executable inode. The old observer accepted a newly generated
ELF whose interpreter was an initial source file, plus direct and recursive
shebang variants, with complete=true, zero source bytes and child exit zero. The
probe confirms the expected exec error after the kernel can inspect that source
header. The new observer rejects the source interpreter before exec. This follows
the kernel's [ELF](https://github.com/torvalds/linux/blob/master/fs/binfmt_elf.c)
and [script](https://github.com/torvalds/linux/blob/master/fs/binfmt_script.c)
loading paths.

Source identities are checked before executable contents are inspected. The
separate trusted observer reads bounded metadata only for non-source executable
identities; it does not supply those bytes to the candidate. Native little-endian
ARM64 ELF supports at most 128 program headers and a 4096-byte interpreter path.
Script parsing examines 256 header bytes with interpreter recursion depth at most
four. Invalid header counts, offsets and extents invalidate observation rather
than causing unchecked reads or optimistic zero charges. Other formats remain
unsupported. This is not a general-purpose ELF loader or an exact storage-I/O
measurement.

Positive controls run a generated static ARM64 program, a dynamically linked
program copied from the pinned image, and generated simple/recursive shell
scripts. These use the existing absolute aliases for newly generated non-source
identities. They preserve that supported workflow; they do not establish support
for every direct workspace executable path or revise the original-source versus
new-artifact classification. Existing conservative path restrictions remain.

Validation: 33 native tests pass; full evaluation runs 275 tests, 31 skipped,
without failures. The exact old three negative observations, positive controls,
boundary controls and source/binary fingerprints are retained in
`eval/evidence/source-read-interpreter-development-1.json`. No product change,
new dependency or paid model request was made. Live read acceptance remains off
pending failed-unknown-operation review, a precise artifact/source scope and a
final kernel-handler/pathway audit.

## Closed operation vocabulary and vfork event order (2026-10-22)

Unreviewed syscall numbers are now rejected at entry, including calls that would
return an error. Unknown ioctl commands are also rejected before execution.
Reviewed metadata operations include FIONREAD/FIONBIO and ordinary terminal
queries; command values use the kernel's low 32 bits. Known fixed-policy probes
are distinguished from unreviewed operations. The negative controls intentionally
return EINVAL/ENOSYS/ENOTTY; they establish the refusal policy rather than an
actual partial-effect exploit.

A strict ioctl prototype also rejected the reflink probe used by copy utilities.
The final profile permits only a checked regular tmpfs destination, stable FD
state and the closed unsupported-clone errno set for FICLONE/FICLONERANGE.
Unexpected success and other filesystems remain incomplete. The fixed Linux
[tmpfs file operations](https://github.com/torvalds/linux/blob/v6.10/mm/shmem.c)
lack remap support; the [VFS clone path](https://github.com/torvalds/linux/blob/v6.10/fs/remap_range.c)
rejects cross-filesystem clones before copying. The fallback control then performs
and correctly charges a four-byte read/write copy. This is not a blanket rule
that all failed clone operations are effect-free on arbitrary filesystems.

The first full run exposed a legitimate ordering failure: VFORK_DONE can reach
the parent before the child's EXEC event is consumed, while that child still owns
peer stops. The observer now reconciles that bounded child commit before resuming
the parent. Exec validation is committed once; post-commit syscall exit does not
mistake later peer activity for a pre-exec race. Known peer exits during a stop
wait use the same completion checks as the main loop. Four fresh vfork-split
repetitions cover peer resumption and cleanup. The original failure is retained.

A real compiler control now type-checks a Rust library and emits metadata through
the pinned tool image, with complete combined worker/tool observation and bounded
source reads. It does not run a real model or claim compiled-code execution.
Final validation: all 55 source-read controls pass; full evaluation runs 281 tests,
31 skipped, without failures. Exact hashes and all intermediate failures are in
`eval/evidence/source-read-operation-vocabulary-development-1.json`.

Product source/dependencies are unchanged. Live read acceptance remains disabled
pending source/artifact scope and kernel/asynchronous-write qualification. This
must not block ordinary model-quality feedback on independently measurable repair
and restraint tasks; those do not claim a qualified narrow-read result.


## Generated executable scope inconsistency (2026-10-22)

Interim correction: the observer now checks generated executable identity against
a bounded current workspace walk before opening executable metadata. Direct,
symlink and readonly bind aliases all refuse qualification. The old zero-charge
successful symlink report is retained as historical evidence. Thirty-eight native
controls pass; generated static/dynamic code and script chains use an explicit
executable `/build` tmpfs outside the source namespace, so their metadata controls
remain exercised. See `eval/evidence/source-exec-alias-guard-development-1.json`.
This removes one false-complete path; it does not establish kernel admission
bounds for executing workspace-generated code, current-file read/mmap alias
coverage or concurrency/asynchronous-write qualification. The read gate remains
disabled. The preceding historical observations below must not be mistaken for
current observer behavior.

A new direct-path control exposes a qualification defect, not a successful gate.
The probe creates the same 256-byte ARM64 ELF after initial workspace inventory.
Executing `/workspace/generated` is refused, while executing a symlink to that
inode at `/tmp/hrns-generated/run` succeeds with `complete=true` and zero charge.
Under this document's current inclusion of files addressed within `/workspace`,
the latter report is insufficient: kernel executable admission was not charged.
Existing static/dynamic positive controls established runtime usability, not a
consistent source/artifact accounting boundary.

The native suite now has 38 passing tests, including an explicitly diagnostic
assertion of this known inconsistency. That assertion is not a policy to preserve
and must change when the defect is resolved. Raw observations and exact source /
binary hashes are retained in
`eval/evidence/source-read-generated-exec-scope-diagnosis-1.json`.
No observer or product behavior changed; no paid inference ran.

Resolution must preserve normal generated-code execution and make source/artifact
classification consistent across read, mmap, main executable and interpreter
paths. Retaining the current all-workspace scope requires justified executable
admission bounds. Changing metric scope requires a versioned definition and new
registered comparison, not a silent relaxation. Until then the read acceptance
gate remains disabled, and a prototype `complete=true` is not sufficient proof
of qualified measurement. Other kernel/asynchronous-write questions also remain.

## Current-file read and mapping aliases (2026-10-22)

Three new controls reproduce another false-complete path in the previous
observer: a file created after inventory is read through a readonly bind alias,
through a hardlink in that alias, or mapped through the alias. The previous
observer reports complete and zero for all three. Direct-path prefix checks and
initial inode inventory alone do not cover current generated file membership.

FD classification now uses the existing bounded metadata identity walk for
otherwise unclassified regular files. It searches the traced process's workspace
through `/proc/TID/root/workspace`. The corrected controls charge seven bytes for
each read and a 4096-byte mapping upper bound. A generated 65-level directory
tree exceeds the walk's depth allowance and invalidates measurement instead of
reporting zero. Directory iteration/close errors also invalidate inventory and
membership results; no error-injection qualification is claimed for those cases.

Expanded sidecar integration exposed a separate prior regression: executable
membership used `/workspace` in the observer namespace. A dedicated old-binary
worker control reproduces the failure. Executable checks now use the same tracee
workspace root as FD checks. The initial integration failures remain recorded.

All 60 final related tests pass: 42 native controls and 18 sidecar/group/gate/VM
tests, including actual worker/broker traffic, delegated command reads, Rust
metadata compilation, signal-forgery denial and vfork ordering. Exact before/after
reports, intermediate failures and source/binary hashes are retained in
[the evidence](../../eval/evidence/source-read-current-alias-development-1.json).

This changes only evaluation tooling. Product binaries/dependencies and the
original-suite score remain unchanged; no model inference ran. The read gate is
still disabled pending generated-executable admission bounds and further
filesystem/concurrency/asynchronous-write qualification. Bounded metadata walks
are not a general race proof or a measured observer-overhead guarantee.

## Bounded initial metadata enumeration (2026-10-22)

Initial inventory now shares the current membership walk's limits: depth 64
below the root and 4096 total regular-file/directory entries, excluding `.`/`..`
and the root itself. Empty directories consume the budget too. Previously only
the regular-file identity array was bounded, so empty-directory traversal could
continue until a later constraint or observation failure. The new bounds reject
unsupported input before the standalone observer forks its child.

Positive boundary controls preserve normal 14-byte reads at depth 64 and 4096
regular entries. Negative controls reject depth 65 and 4096 empty directories plus
the input file, with no accepted report. The attached-container control confirms
the observer remains in its readiness phase: the candidate gate is not released,
no model callback occurs and both owned containers clean up. Old-binary controls
are retained: they failed the new early-rejection contract and instead produced
an incomplete trace later. They were not false-complete byte measurements.

All 65 related tests pass, including ordinary scalar/vector/mmap/alias observation,
worker/tool aggregation, actual Rust metadata compilation and VM/vfork/gate
controls. A focused additional assertion checks the readiness phase explicitly.
See [exact hashes and observations](../../eval/evidence/source-read-inventory-bound-development-1.json).
These are metadata-work bounds, not filesystem latency or worst-case-overhead
guarantees. They change only evaluation tooling, not product filesystem limits.
The source-read acceptance gate remains disabled pending the other kernel,
generated-executable and concurrent/asynchronous-write qualification work.

## Deleted generated-file aliases refuse measurement (2026-10-22)

Three new controls create a workspace file after initial inventory, open it
through a readonly bind alias, remove its workspace name and attempt a read or
mapping. One uses ftruncate-created zero bytes without an earlier write call.
The [Linux unlink documentation](https://man7.org/linux/man-pages/man2/unlink.2.html)
explains why removing the last name does not close an existing descriptor.

The suspected false-complete zero result is **not reproduced**. The existing
observer refuses all three traces at read/mmap entry with exit 125 and
`complete=false`. Its zero partial counter is not an accepted byte measurement.
Initial tests incorrectly expected complete observation; all three failures and
their actual reports remain in the qualification record. Corrected tests require
the existing refusal. No observer change or new identity cache is introduced.

All 67 related controls pass: 48 standalone trace tests and 19 integrations,
including the current immutable Standard worker, broker/tool reads, actual Rust
metadata compilation, inventory limits, VM/vfork handling and gate-signal denial.
Only the evaluation probe and tests change. See the
[exact source/binary hashes and results](../../eval/evidence/source-read-unlinked-alias-refusal-development-1.json).

This closes one suspected missing refusal control, not the overall qualification:

| Area | Current evidence / remaining requirement |
| --- | --- |
| Scalar/vector reads, mappings, aliases and metadata limits | Finite controls pass; no universal race-proof claim |
| Deleted generated-file alias | Explicitly unsupported and refused before data admission |
| Generated executable and interpreter admission | Kernel header/segment/interpreter admission bounds remain unqualified, including failed execution |
| Filesystem concurrency and asynchronous effects | Classification-to-kernel-use coverage remains open |
| Original 24 KiB narrow-context gate | Disabled; no new model run or acceptance claim |

Neither the original task nor its 24,576-byte metric is relaxed. Passing these
negative controls does not fill the remaining benchmark row.

## Executable metadata with an unstopped private peer (2026-10-22)

The standalone TRACEME path previously excluded writable pathname sharing but
could inspect a mutable `/build` executable while a different-VM peer remained
unstopped. Separate address spaces do not themselves freeze filesystem contents.
The attached SEIZE path already stops all candidate peers, including private VMs.
The [ptrace interface](https://man7.org/linux/man-pages/man2/ptrace.2.html) makes
PTRACE_INTERRUPT available only with SEIZE attachment.

The standalone path now requires the existing frozen-backing classification for
executable and interpreter metadata when another peer cannot be excluded. It
retains the checked kernel-suspended vfork-parent exception. The requirement
propagates through script interpreters and ELF PT_INTERP classification. This is
evaluation-only admission policy; no worker permission or dependency changes.

A new control forks a child to execute a generated `/build` script while its
parent waits. The old observer reports complete execution and two source bytes
without stopping peers. It does not mutate the script, so this is evidence of
the missing admission condition, not a reproduced source-byte undercount. The
new standalone observer refuses this setup. The actual attached sidecar runs
the same generated script successfully, records private-peer stops, resumes the
parent and observes its ordinary two-byte read. Normal fork to immutable tools,
vfork lifecycle checks and lone-actor generated execution remain supported.

All 69 related standalone/sidecar/gate/VM controls pass without skips, including
the current immutable Standard worker and actual Rust metadata compilation.
Before/after logs and source/binary identities are in
[the qualification](../../eval/evidence/source-read-private-peer-exec-development-1.json).
Trusted external actors must keep images/operator backing frozen. This finite
guard is not arbitrary filesystem/concurrency certification. Generated workspace
executable admission bounds and asynchronous-effect questions remain open; the
24 KiB narrow-context acceptance gate stays disabled.

## Async setup result classification preserves ordinary tools (2026-10-22)

A proposed blanket refusal of AIO/ring setup at syscall entry broke two controls:
ordinary Node reading and aggregate worker/tool observation. Node feature probing
must be allowed to fall back after a known setup denial. That proposal and its
73-test/two-failure log are retained, not shipped.

Setup result handling now permits only EPERM, ENOSYS, or EINVAL with a zero
32-bit entry count. Successful setup and all other setup errors make observation
incomplete. Submission through io_submit/io_uring_enter remains refused at entry.
This preserves known denial fallback without treating every setup error as an
equally qualified result. No source-read metric is relaxed.

The [io_setup interface](https://man7.org/linux/man-pages/man2/io_setup.2.html)
documents zero-count validation; the
[reviewed Linux implementation](https://raw.githubusercontent.com/torvalds/linux/v6.12/fs/aio.c)
can allocate a context before failing to write its result to the caller and
tearing it down. A readable but nonwritable anonymous return page exercises
EFAULT. The old observer accepted this and continued to a four-byte read; the
new observer refuses the unreviewed setup result. This control does not observe
kernel allocation directly or demonstrate a source-byte undercount.

All 74 controls pass without skips. Known setup denials lead to actual counted
four-byte scalar reads, ordinary Node and Rust checks work, and successful AIO
setup/EFAULT are incomplete in standalone and attached modes. ENOSYS is a
documented permitted denial, not a forced error on this kernel. Exact code, binaries, rejected experiments and results are in
[the qualification](../../eval/evidence/source-read-async-setup-development-1.json).

Only evaluation tooling changes; product binaries/dependencies remain identical.
This does not qualify inherited async contexts, pending kernel work, all
filesystem concurrency or generated-executable admission. The original 24 KiB
acceptance gate remains disabled and no model trial or benchmark row is added.

## Explicit syscall phase state (2026-10-22)

The observer now records whether a thread has entered a syscall explicitly.
The previous initial-exit exception used syscall number zero as an unused
sentinel, but ARM64 generic Linux assigns zero to io_setup. After a valid
zero-numbered pair, a later unmatched exit was therefore incorrectly accepted.

Four synthetic event-stream controls call the actual observer state functions:
fresh initial exit, zero/nonzero pairs followed by an unmatched exit, and thread
slot reuse. The old implementation fails the zero-pair control; the fix passes
all four. These are state-machine controls, not forged kernel events or a
demonstrated source-byte exploit. Together with the previous 74 integration
controls, all 78 tests pass without skips. Identities and logs are in
[the qualification](../../eval/evidence/source-read-explicit-phase-development-1.json).

This changes evaluation tooling only. Remaining qualification gaps are unchanged
and the 24 KiB acceptance gate remains disabled.

## Separate observer process resource counters (2026-10-22)

Final reports now include observer_resources separately from byte validity.
Resource collection success is explicit; it does not upgrade an incomplete
read trace. The Linux [getrusage interface](https://man7.org/linux/man-pages/man2/getrusage.2.html)
provides RUSAGE_SELF lifetime user/system CPU and maximum RSS; RSS is converted
from KiB to bytes. These cover only the observer process, including launch and
pre-main history, not traced workers, PSS, cgroup peaks or kernel/cache costs.

The monotonic elapsed interval starts at main and ends before report formatting.
Its start differs from lifetime CPU accounting: CPU may exceed that elapsed
interval. These fields must not be subtracted from worker RSS or described as
binary-only memory, paired slowdown or pure incremental instrumentation cost.
The first three retained samples show exactly this scope distinction.

All 78 related controls pass without skips. Standalone report controls verify
successful typed resource data; actual worker/tool, Rust, sidecar/gate and VM
controls preserve their byte decisions. Illustrative repeated/Node reads still
count 14/20 bytes; source execution remains incomplete. Exact sources, binaries,
logs and samples are in
[the qualification](../../eval/evidence/source-read-observer-resources-development-1.json).
No model call, product change or Pi result is added. Paired overhead and remaining
coverage qualification are still required; the original 24 KiB gate stays disabled.

## Fixed paired instrumentation timing

Six prospectively registered offline pairs compare the same current Standard
worker read/command/return sequence, with and without the external observer.
Three pairs use Node reading; three use actual Rust metadata compilation.
Pair order alternates baseline/observed, observed/baseline, baseline/observed.
All three canonical upstream request bodies match exactly within every pair.
Both variants complete the same work; every observed worker/command audit and
owned cleanup qualifies. No failed or cold first pair is discarded.

| Workload (three pairs each) | Baseline session | Observed session | Added session time |
| --- | ---: | ---: | ---: |
| Worker read + Node read | 0.615–0.644 s | 2.348–2.395 s | 1.704–1.780 s |
| Worker read + Rust metadata | 0.632–0.696 s | 2.308–2.373 s | 1.635–1.740 s |

Session time includes worker/tool runtime setup and teardown. The observed mode
also starts separate observer containers and namespace keepers. Seed/export
setup is outside this interval and included separately in total_seconds. The
experiment cannot attribute the delay solely to ptrace or a particular startup
step. Immediate synthetic responses exclude real inference wait: these ratios
are not real-model task slowdown, Pi latency or product performance estimates.
Observed source admissions remain 20 bytes for Node and 40 for Rust.

See [plan](../../eval/evidence/source-read-overhead-pairs-plan-1.json),
[full paired report](../../eval/evidence/source-read-overhead-pairs-development-1.json)
and [scope/interpretation](../../eval/evidence/source-read-overhead-pairs-interpretation-1.json).
This closes the initial paired timing measurement requirement for these fixed
supported workloads, not full coverage qualification or complete deployment
accounting. Generated workspace execution remains inconclusive, and the original
24 KiB gate remains disabled. No worker dependency or model call is added.

## Explicit fresh-gate startup boundary

Attached observation now requires exactly one target task and exactly three
runtime pipe descriptors (0, 1, 2) before readiness and the trusted G release.
Extra tasks/FDs, unexpected descriptor kinds, missing entries or metadata errors
refuse startup. This relies on the read-only operator-bound gate's fresh trusted
lineage; it does not inspect arbitrary already-running processes into safety.

Two operator-controlled gate variants expose why the condition must be checked.
An unused inherited /dev/null FD3 was previously accepted; this alone does not
demonstrate source undercount. A separately altered gate creates a peer thread
before publishing its PID. After G, that peer reads ten bytes and writes the
actual bytes to a proof file before the main thread execs the worker. The worker
then reads ten bytes itself. The old observer reports complete with only ten
bytes, while the controlled peer proof contains the other ten. This is an
out-of-profile startup fault injection, not a bypass of the production gate.

The first peer fixture used a read-only workspace, preventing its proof write;
that result is retained and is not undercount evidence. Enabling write permission
only for the anomalous peer case produces the stated old-observer reproduction.
The new observer rejects both variants before any model request or peer read.
All 80 related controls pass with the initial read-only refusal fixture; three
final focused controls pass after its proof-permission correction. Normal worker,
external tool, Rust, gate, VM and resource decisions remain unchanged. See
[exact controls and limitations](../../eval/evidence/source-read-startup-boundary-development-1.json).

This is a necessary startup precondition, not exhaustive concurrent filesystem
or asynchronous-kernel coverage. Generated source execution remains unsupported;
the original 24 KiB gate remains disabled. No product dependency, paid model call
or Pi result is added. Earlier paired timing applies to the preceding observer
binary, not an exact measurement of this additional preflight.

## Versioned scope v2: initial source inodes (2026-10-22)

`-DSOURCE_SCOPE_V2` builds a separate observer whose report says
`scope: initial_source_inodes_v2`. It charges every transfer out of inodes present
in the initial inventory at the source descriptor and does not charge files created
later. Executing generated objects is therefore allowed, which resolves the
generated-executable scope inconsistency by an explicit versioned definition.
Kernel admission of an initial source inode stays refused. The default build keeps
`workspace_paths_v1` unchanged and passes its 53 controls; v2 passes 56 controls,
including charged source hardlink, copy-then-read and `copy_file_range` cases, plus
13 sidecar/narrow controls on the current worker. The v1 gate remains disabled.
See [development record](../../eval/evidence/source-read-scope-v2-development-1.json).
