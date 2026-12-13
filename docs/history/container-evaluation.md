# Containerized child evaluation checkpoint

The candidate now runs as a Linux ARM64 binary inside a scratch container. The
host executes only the fixed parent supervisor, Docker client and trusted external
controller. Candidate binaries never execute on the Mac. This is development
infrastructure; native OpenCode comparison and the full scenario campaign remain open.

## Boundary and state

- Worker: 64 MiB memory, zero additional swap, one CPU quota, 16 PIDs, nonroot UID,
  read-only root filesystem, no network, all capabilities dropped, no new privileges
  and the pinned existing seccomp profile. These limits do not emulate A53 speed.
- Project: private named tmpfs volume, 16 MiB / 512 inodes by default. A trusted
  sleeping helper keeps its mount alive between child processes. The helper has a
  separate 16 MiB memory limit and a 600-second lease. Expired state is an error;
  the supervisor does not silently recreate it.
- Parent task/config is a separate read-only mount, containing no credentials.
  A read-only task also receives a read-only project mount, enforced by the OS.
  The execution callback is enabled only when parent task permissions allow it.
- Commands run in separate pinned tool containers against the same project volume.
  They have no controller socket or Docker access; tool requests cannot choose a
  volume/image or change container limits. Their memory limit is separately 256 MiB.
- Project checkpoints/export stream through a bounded archive to parent-owned files.
  Links, special files, escapes and duplicate entries are rejected. No extracted
  candidate binary runs on the host. Runtime artifact-reference APIs are still open.
- Removal checks ownership labels and confirms container/volume removal. The two
  older unrelated stopped executor containers already present on the host were not
  removed. There is no global Docker prune or cleanup of unrelated resources.

The worker's reported effects remain untrusted observations for evaluating a
modified candidate. Acceptance comes from the external grader and scenario facts
from the protected parent/service. A callback must impose its own deadline; the
stdio pump cannot preempt an arbitrary blocking callback.

Implementation: `eval/container_worker.py`. No Rust worker dependency was added.
The new Standard broker-only bundle has 1,273,864 total file bytes; the worker-only
scratch image has 1,194,032 uncompressed layer bytes. Neither figure includes tools,
the helper, controller, Docker VM or OS. New real-workload memory peaks are unmeasured.

## Verified mechanics

`test_container_worker.py` exercises a real write, isolated Node check, short handoff
and a fresh read-only child. Both processes share only the bounded project volume;
effects and task context do not silently carry over. Archive rejection tests cover
escape paths, links, special files, duplicates and oversized entries.

A trusted synthetic native probe attempts direct OS operations, bypassing the Lua
host API. It observed protected task/project/root write failures, unavailable parent
paths and Docker access, absent credential variables, unsuccessful outbound TCP,
and the configured cgroup/capability/seccomp settings. A separate 96 MiB allocation
was OOM-killed under the 64 MiB limit; its preceding project write survived. This is
a bounded probe, not a hostile-kernel-escape certification.

The initial read-only lease setup failed because the nested `.hrns` mountpoint was
absent. The failure and ownership-verified cleanup are retained. The lease initializer
was corrected. `.hrns` in this evaluator is an empty engine-created mountpoint,
not worker session persistence; exports omit it.

`effect_recovery_probe.py` additionally ran a real child-container pair against a
durable external synthetic service: apply append, drop its reply by stopping the
child, reopen service state, start a new child, query status, finish the repair.
The authoritative ledger ended at exactly one append, with events
`append_applied → reply_lost → status_read`. Reference code in this scripted probe
does not measure model ability. Missing/corrupt state and uncertain atomic commits
cannot silently reset or replay the ledger.

Evidence: `container-worker-setup-failed.json`,
`container-candidate-boundary-development{,-2}.json` and
`container-effect-recovery-development{,-2}.json` in `eval/evidence/`.

## First live hard-task calibration

Registered plan: `container-child-hard-calibration-plan-1.json`. Model/effort/verbosity
was fixed at `gpt-6-luna / low / low`, using the existing native external controller.
Each task had one attempt, 12 requests, a 16,000-token pre-request threshold and
180 seconds. No automatic retry, hidden-grade feedback or passing-only selection.

| Task | Observed outcome | Requests / reported tokens | Active wall time |
| --- | --- | --- | --- |
| Rust repair-compat | Partial: values repaired; cache invalidation explicitly left undone; external grading failed | 5 / 10,449 | 32.84 s |
| Correct-code restraint | Completed with no edits; independent four-case grading passed | 4 / 5,755 | 16.66 s |

The failed repair reported the unfinished cache correctly rather than claiming
success. It tried Cargo in a project without a Cargo manifest; that verification
failure did not actually prevent the remaining edit. This is a useful quality
weakness, not a memory or transport failure.

A separately registered development followup used a fresh child with the previous
worker's own summary/handoff and the same native controller budget directory.
Memory was present in the forwarded model requests. It spent four further requests
without additional edits, reached the original token threshold and returned failed.
The combined repair usage was **9 requests / 16,724 reported tokens**, including
724 terminal overshoot. Grading remained failed; it was not given another budget.
There was a development gap between attempts, so the approximately 50.06 seconds
of summed active time is not a continuous parent-task latency result.

All charged requests had matching declared-route and provider-reported model-ID
receipts, not independent serving/account attestation. Original failures remain in
`container-child-hard-calibration-development-1.json` and
`container-child-parent-followup-development-1.json`. Exact evaluator sources for
both registrations are retained as hash-verifiable archives under
`eval/evidence/source-snapshots/`; subsequent supervisor fixes do not rewrite them.

Next: establish OpenCode results on these tasks, collect bounded tool-action
diagnostics, improve general workflow/context selection and rerun a registered
two-case batch. The hard cases for read audit, live abrupt handoff and boundary
injection still need complete supervisors. Current evidence does not establish
OpenCode parity, a recovery rate or a whole-deployment memory gate.
