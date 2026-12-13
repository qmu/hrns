# Physical Pi validation: first observations

The node `rpi-zero2-01` is reachable over the tailnet and SSH. This document records
initial development observations, not a quality-equivalence or production-security
certification. Release-time records under `dist/` remain historical and unchanged.

## Environment

- Board: Raspberry Pi Zero 2 W Rev 1.0, four CPUs.
- OS: Debian 13.7, 64-bit AArch64, kernel `6.18.50+rpt-rpi-v8`.
- Kernel-reported physical memory: 435,318,784 bytes. Swap was already enabled.
- About 268 MB was available in the initial connection check; this is a snapshot,
  not a guaranteed capacity reservation. PSI files were unavailable.
- Potential larger-host reference: Apple M1 Ultra, 20 logical CPUs, 64 GiB RAM.
- No system packages were installed, services reconfigured, or provider credentials
  copied to the Pi. Trial files occupy a new private directory in the operator's home.

## Offline worker measurements

The shipped 0.1.0 static ARM64 payloads were checked against their manifest hashes
on the Pi. Five repetitions per profile ran both an ordinary fixed-response
write/read task and a separate instrumented task with a 500 ms completion hold.
Profile order alternated. All 20 worker invocations exited successfully, produced
the expected file and recorded completion.

| Profile | Instrumented process HWM, observed range | Median HWM | Median ordinary command wall time |
| --- | --- | --- | --- |
| Minimum | 1,437,696–1,507,328 bytes | 1,441,792 bytes | 187.35 ms |
| Standard | 1,585,152–1,658,880 bytes | 1,589,248 bytes | 202.84 ms |

Memory comes from the worker's Linux `/proc/PID/status` after exec. The sampler
observes `VmHWM`, `VmRSS` and `VmSwap`; the completion hold helps catch the final
state. All sampled worker swap values were zero, but system swap was not disabled.
Wall-time samples exclude the hold and have roughly 5 ms polling resolution.
There was no cache flush, governor change or exclusive-host reservation.

These figures exclude SSH, the Python measurement wrapper, model controller,
external tools and the OS. They are per-process measurements, unlike the earlier
eight-worker shared-cgroup results. Do not divide or compare those values as if
their accounting scopes matched. Five samples do not establish a population p95.

Evidence: `eval/evidence/pi-zero2-physical-offline-development.json`.
Worker-side fixture: `eval/fixtures/pi_offline_probe.py`; execute only in an
explicitly authorized private trial directory containing the matching archives.

## First live-model path: small memory, failed repair

A preliminary Unix-socket SSH-forward attempt stopped with `EACCES` before any
inference request reached the controller. It is retained as a failed setup attempt.
The old temporary Node grading cache was also missing; a pinned, hash-checked
runtime was restored on the Mac before the subsequent trial.

The separately registered stdio trial used existing `broker_stdio` over SSH and
the legacy bounded `eval/legacy_control/worker_transport.py` pump. Native OAuth, its fixed
model route and its durable budget stayed on the Mac. The Pi worker had no exec
permission. A private Python wrapper measured the worker; it is experimental
instrumentation rather than a new production runtime dependency.

| Item | Observation |
| --- | --- |
| Public task | `retry-backoff` |
| Model / reasoning / verbosity | `gpt-6-luna` / low / low |
| Registered bounds | 8 requests; 12,000-token pre-request threshold; 120 seconds |
| Actual usage | 3 requests; 3,359 provider-reported tokens |
| Elapsed worker time | 14.27 seconds, including model/network wait and the 500 ms hold |
| Observed worker HWM | 2,371,584 bytes, approximately 2.37 MB |
| Sampled worker swap | 0 bytes |
| Actual tools | 1 list, 2 reads, no writes/edits, no exec |
| Agent result | Exit 0 and a completion event |
| Independent grading | Failed, using five acceptance cases in a fresh ARM64 Node VM on the Mac |

The final report claimed that `solution.cjs` had been updated even though no
mutation tool ran. This is a concrete unsupported change/completion claim and an
observed quality defect. The run remains `passed=false`; no retry or passing-only
selection was used. All three declared routes and provider-reported model IDs
matched policy, which is not independent serving/account attestation.

Commands and tests did **not** run on the Pi in this trial. The isolated grader
was external; its Node/runtime memory is excluded from Pi worker measurements.
The small process footprint therefore does not establish a small *complete tool
environment*, nor does it imply OpenCode-equivalent quality.

Evidence: `pi-zero2-unix-forward-setup-failed.json`,
`pi-zero2-stdio-live-plan.json`, and `pi-zero2-stdio-live-development.json`
under `eval/evidence/`. Worker-side fixture: `eval/fixtures/pi_stdio_worker.py`.
The fixtures preserve this trial's layout; they are not a general deployment tool.

## Comparison required by the product objective

The intended treatment is **Pi-resident hrns versus larger-host OpenCode**, with
different hardware explicitly recorded rather than hidden as an uncontrolled
assumption. Two tracks are necessary:

1. **Controlled harness track:** identical model/effort, initial task snapshot,
   visible requirements, permission envelope, shared upstream budget semantics and
   independent grader. Common-MCP restrictions must be labeled; they do not measure
   unchanged OpenCode behavior.
2. **Product-reference track:** ordinary OpenCode functionality on the larger
   isolated host, documenting native tool/provider differences. This is the user's
   practical quality target; it cannot inherit parity from the restricted track.

Record independently for every registered attempt:

- Acceptance success and whether the agent actually completed.
- Unsupported completion/change claims, including the case found above.
- Requests, measured/estimated tokens and terminal overshoot.
- Model wait, total elapsed time and local tool time where observable.
- Pi worker, controller, execution-service and whole-deployment memory separately.
- Cleanup, timeout, swap and thermal/throttling conditions.

The existing draft contract proposes 70% absolute success, an OpenCode paired
noninferiority margin of 5 percentage points, false completion at most 2%, recovery
at least 90%, and control-plane memory p95 at most 64 MiB. These remain proposed
gates. The current single live failure proves neither equivalence nor a reliable
failure rate. Address unsupported change claims, qualify both comparison paths,
and freeze task families/budgets before a multi-run campaign. Do not add retries
until a passing example appears, or trade away quality to obtain a smaller memory
number. The prior 72-run pilot remains unexecuted and is not silently resumed.

## New child protocol: offline fresh-process handoff

The current Standard broker-only ARM64 development bundle was built from the new
`--task` implementation and its declared source snapshot matched the working tree
at the probe. The bundle has 1,271,512 total file bytes, without a controller.
The worker digest and measurement fixture digest were registered before execution.
No credentials, system configuration changes or package installation were needed.

Five pairs ran in fresh workspaces. Each first invocation wrote `handshake.txt`
and returned `partial` with a short handoff. The second process received that
handoff through the task envelope, read the file and returned `completed`; its
effect list did not inherit the first invocation's write. A trusted Lua hook
checked that the parent memory was present. All ten invocations exited normally,
kept `.hrns` absent and produced the independently checked file content.

Observed worker process HWM ranged from **1,495,040 to 1,589,248 bytes**. Each
measurement used a trusted 500 ms completion hold and approximately 5 ms `/proc`
sampling after exec. The recorded elapsed times include that hold. All observed
worker swap values were zero; the system's existing swap configuration was unchanged.
SSH, Python instrumentation, parent/controller, tool services and OS are excluded.

This is an offline protocol and footprint check, with **zero real model requests**.
The different task and implementation prevent treating its numbers versus the old
probe as a controlled performance improvement. Five pairs do not establish p95.
Ambiguous side-effect recovery, model repair quality and OpenCode parity remain open.

Evidence: `eval/evidence/pi-zero2-child-protocol-offline-plan.json` and
`eval/evidence/pi-zero2-child-protocol-offline-development.json`.
Fixture: `eval/fixtures/pi_child_probe.py`.

## Current composed Standard checkpoint

The latest Standard broker-only worker, including explicit extension composition
and the verification-method advisory, was rechecked on `rpi-zero2-01`. Its SHA-256
is `44440843cb1a84b95d0031f7bfcfe63d7d9502ff72d58c5ad9f07291d26586a1`.
The local bundle contains 1,282,248 file bytes; the scratch image payload is
1,199,696 bytes. The declared source audit matched at build/registration.

The unchanged offline probe passed five fresh-process handoff pairs (ten worker
invocations), with no `.hrns` state and no inherited operation evidence. Observed
worker HWM was **1,544,192–1,622,016 bytes**, approximately **1.47–1.55 MiB**;
sampled worker swap remained zero. The 500 ms trusted completion hold, sampling,
exclusions and limitations described above still apply. These small scripted
contexts do not measure live model context peaks, tool execution or total
deployment memory, and five pairs do not establish p95.

No packages, credentials, services, swap settings or system policy were changed.
The private probe directory is `/home/tamurayoshiya/hrns-child-current.pGrfZH`.
Registration and raw observations are retained in
`eval/evidence/pi-zero2-current-child-offline-{plan,development}.json`.

## External-executor description checkpoint

The subsequent worker with transport-aware exec descriptions also passed the same
five offline fresh-process pairs on the physical Pi. Its SHA-256 is
`fefe8f4a25eafad7cf367c77b8dd4ca39cf4d5449f206b18984eb83c7542e8e6`;
the Standard broker bundle contains **1,283,421 bytes**, and the scratch image
payload is **1,200,352 bytes**. The declared source audit matched.

Observed HWM was **1,544,192–1,638,400 bytes** (about **1.47–1.56 MiB**), with zero
sampled worker swap and no `.hrns` state. This still uses tiny scripted contexts,
no execution calls, zero model requests, a trusted 500 ms hold and five pairs;
it does not measure live context peaks, external tool/controller costs or p95.
No dependencies, services or machine configuration were installed or changed.

Evidence: `eval/evidence/pi-zero2-external-exec-offline-{plan,development}.json`.
Private probe directory: `/home/tamurayoshiya/hrns-external-exec.uSQuXb`.

## Closing-advice worker checkpoint (2026-10-21)

The current Standard broker worker
`98956cdad36f0e284475ae980125740d3f4c3b46381b7a4002ff49e4207bbe44`
was measured with the unchanged offline child probe in five fresh pairs (ten
invocations). All passed, including bounded parent-memory delivery, fresh-process
read-after-write, invocation-local effect evidence and no `.hrns` workspace state.
Observed post-exec worker VmHWM ranged from 1,523,712 to 1,589,248 bytes; sampled
worker swap was zero. System swap settings were not changed. A trusted 500 ms
completion hold permits sampling. This is neither a live-model context peak nor
a total deployment measurement and does not establish p95. SSH, Python probe,
parent/controller, command services and OS are excluded.

Plan: `eval/evidence/pi-zero2-closing-budget-offline-plan.json`.
Raw report: `eval/evidence/pi-zero2-closing-budget-offline-development.json`.
The bundle contains 1,286,916 bytes including its manifest; the scratch worker
image is 1,202,304 bytes. Neither number includes the parent or tool images.

## Standard verification-reconsideration worker (2026-10-21)

Worker `344647cc6b7b0e94679017cabc4d8b6217ecd42ee9929f15220a3db5eedc2d4f`
passed five fresh offline handoff pairs (ten invocations), with post-exec VmHWM
1,560,576–1,601,536 bytes and zero sampled worker swap. Parent-memory delivery,
fresh-process read-after-write, invocation-local effects and absence of `.hrns`
state passed. The unchanged trusted probe includes a 500 ms completion hold.
System swap settings were unchanged. This excludes SSH/Python, live-model context
peaks, parent/controller, command and observation services, and OS. It establishes
neither deployment totals nor population p95.

Registered plan: `eval/evidence/pi-zero2-verification-offline-plan.json`.
Raw report: `eval/evidence/pi-zero2-verification-offline-development.json`.
The Standard broker bundle contains 1,290,173 bytes including its manifest; the
scratch image is 1,203,904 bytes. Parent/tool infrastructure is excluded.


## Current worker with larger context and extension results (2026-10-22)

Worker `62828517505c817978d68a969bfa74420571dbadbfb65dff6b14b639a9863fe9`
passed three fresh offline invocations on the physical Pi. Each receives 8,000
bytes of parent memory and runs four independent public-Lua-extension calls in
one batch, followed by finish. The extension returns four 65,536-byte synthetic
files through `host.read`; normal tool-result handling produces four saved-output
references. The serialized conversation array reaches **43,278 bytes** within its
49,152-byte limit. This excludes tool schemas and wire encoding.

Observed per-worker VmHWM is **2,383,872–2,420,736 bytes** (about **2.27–2.31 MiB**),
with sampled worker swap zero. Hooks validate memory delivery, successful results,
saved-output references and normal completion; the trusted Python probe checks
unchanged workspace inputs, no extra files, no `.hrns` and no effects. These
checks are probe evidence, not claims authored by a live model.

The first registered attempt failed: built-in line-bounded `read` of one long line
did not exercise large-result retention. That failure is retained. The corrected
public-extension workload and two-request batch were separately registered before
execution. Neither attempt changed product code or dependencies.

The 500 ms trusted completion hold and hooks are included in worker measurement;
Python, SSH, controller, external tools and OS are excluded. Fixtures and payloads
are disk-backed probe inputs. This measures neither live model quality, total
provider context, compaction, paging/restart, worst-case memory nor population p95.
Elapsed time includes the hold and sampling, so it is not deployment latency.
No services, packages, credentials, swap or system policy were changed.

Evidence: `eval/evidence/pi-zero2-context-artifact-offline-{plan,development}-{1,2}.json`
and `eval/evidence/pi-zero2-context-artifact-interpretation-2.json`. The successful
private directory is `/home/tamurayoshiya/hrns-context.MnaPC0`.


## Byte-pagination worker regression (2026-10-22)

New static ARM64 Standard broker worker
`166e4a1c47cbd252f93ca21525b493a827bc0c529e3b607bb9ce124dcc6a5d12`
includes the long-line continuation change. Its scratch payload is **1,217,800
bytes** and bundle file inventory totals **1,305,485 bytes**. Declared source
hashes match the build inputs; this is not an independent build attestation.

One registered physical-Pi batch passed all **16 fresh invocations**:

| Workload | Invocations | Worker VmHWM bytes |
| --- | ---: | ---: |
| UTF-8 continuation at 256-byte output cap | 3 | 1,626,112–1,634,304 |
| Partial write / fresh child verification | 10 (five pairs) | 1,572,864–1,650,688 |
| 8,000-byte memory, four 64 KiB extension results | 3 | 2,224,128–2,240,512 |

All sampled worker swap was zero. The continuation probe reconstructs all 303
input bytes using the reported offsets. The larger workload still observes
43,278-byte conversation arrays and four saved-output references. These fixture
responses make no provider calls and do not validate live model quality. Lower
observed context HWM than the earlier sample does not establish a causal memory
improvement. Trusted hooks and 500 ms holds are included; controller, external
tools, Python/SSH and OS are excluded. This is not p95 or concurrent deployment
accounting. Private directory: `/home/tamurayoshiya/hrns-read-pages.vBJlCL`.

Four ordinary container-adapter checks also pass on the new immutable image.
Evidence is under `eval/evidence/pi-zero2-read-pages-*`, including the registered
plan, three raw reports and interpretation. Packaging inventory is retained in
`eval/evidence/read-pages-arm64-bundle-manifest-1.json`. Earlier worker quality
observations remain historical; paid quality feedback for this hash is pending.


## Parent-artifact worker checkpoint (2026-10-22)

Static Standard broker worker
`9b9cc585e250080f390f8e7ecb8eb712e95cbebc710b9d2bb5049e2aa26c5ad4`
includes the opt-in parent artifact RPC and shared public Lua extension. Scratch
payload is **1,229,784 bytes**; bundle files total **1,318,791 bytes**. Declared
source audit matches, and four normal container-adapter checks pass.

On physical Pi Zero 2 W, three UTF-8 pagination workers, five partial/fresh-child
handoff pairs and three larger-context workers pass (16 sampled invocations).
HWM ranges are respectively **1,679,360–1,691,648**, **1,581,056–1,646,592** and
**2,453,504–2,506,752 bytes**. All sampled worker swap is zero. The larger-context
probe reaches 43,278 conversation-array bytes with four 64 KiB extension results;
it leaves artifact RPC disabled. This is not an RPC memory measurement.

The actual-worker artifact integration suite also passes on Pi: five unittest
methods, one intentional true-Minimum-build skip. Standard and Minimum presets
share the public Lua source; malformed pages and invalid/disabled requests are
refused. The restart control transfers actual handoff memory but intentionally
exhausts its one-page grant: the second child receives a refusal. Successful
partial-page continuation was not included in that batch; see the next checkpoint. Artifact
IPC tests do not sample HWM. Native true-Minimum evidence remains separate.

Fixtures make zero provider calls. Trusted hooks/500 ms holds are included in
sampled worker memory; parent/controller, external tools, Python/SSH and OS are
excluded. This is neither p95, live model quality nor total deployment accounting.
No dependencies, services, credentials or system policy were changed. Private
probe directory: `/home/tamurayoshiya/hrns-parent-artifacts.y8tsRF`.
Evidence: `eval/evidence/pi-zero2-parent-artifacts-*` and
`eval/evidence/parent-artifacts-arm64-bundle-manifest-1.json`.


## Successful artifact continuation across fresh children (2026-10-22)

The same frozen Standard ARM64 worker `9b9cc5...` passes a separately registered
positive artifact continuation test on Pi, using both Standard and Minimum
presets (six workers total). Each group of three workers reads 63, 63 and 27 bytes
from a parent-owned 153-byte UTF-8 artifact. The next cursor comes from the actual
previous `task_result.handoff`, carried as selected parent memory and checked
against parent-served metadata. All bytes reconstruct exactly; final outcomes
are partial, partial, completed. The same reader's three-page/153-byte allowance
ends at zero. No inference/executor calls, workspace changes or effects occur.

This adds no product code and measures no new resource peak. Calls/outcomes are
fixtures, not live-model decisions. True Minimum build coverage is native only.
Private directory: `/home/tamurayoshiya/hrns-artifact-continuation.DUxObn`.
Evidence: `eval/evidence/pi-zero2-positive-artifact-continuation-{plan,development}-1.json`
and `eval/evidence/positive-artifact-continuation-interpretation-1.json`.

## Current Standard and Minimum managed-worker checkpoint (2026-10-22)

The latest immutable Standard `563c1845...` (1,403,896 bytes, source `3c03021`)
and Minimum `c0627576...` (1,370,336 bytes) pass one delegation and one managed
workflow trial each on the physical Pi Zero 2 W. Ten worker lifetimes and 26
synthetic requests include separate independent workflow checks. No real model
requests occur. Selected 8,000-byte memory, child effects and returns, shared
budgets, exact-source validation, activation/revision and pending work checks pass.

| Build | Workload | Sampled aggregate worker RSS peak | PSS peak |
| --- | --- | ---: | ---: |
| Minimum | Parent + delegated child | 3.50 MiB | 2.38 MiB |
| Minimum | Parent + independent validation worker | 4.46 MiB | 3.34 MiB |
| Standard | Parent + delegated child | 3.96 MiB | 2.78 MiB |
| Standard | Parent + independent validation worker | 4.89 MiB | 3.71 MiB |

Each live trial has three worker lifetimes sequentially, with at most two
simultaneous. Its live workflow uses standalone finish, so this does not
separately measure combined `plan.finish`. The Python-controller-inclusive RSS
peak across these trials is 23.52 MiB. Target workers show zero observed swap
and write_bytes; inputs/workspaces/reports reside in tmpfs. Immutable binaries
are disk-backed and the archive is written after sampling. This is not a
whole-system no-write or no-swap claim.

Sampling is every 5 ms with 500 ms model-return/completion holds, which affect
elapsed time and can still miss peaks. RSS sums double-count shared pages. One
observation per workload is neither a distribution nor a memory ceiling. The
figures exclude SSH, OS/kernel, tmpfs/cache, real provider/broker and external
tool deployment. No live-model quality, parity or latency conclusion follows.
The tmpfs run was removed; a subsequent exact-executable-inode scan found no
remaining target workers among inspectable processes. Permission-denied system
processes are excluded from that audit.

See the [registered plan](../eval/evidence/pi-current-managed-resource-plan-1.json),
[raw report](../eval/evidence/pi-current-managed-resource-report-1.json) and
[interpretation](../eval/evidence/pi-current-managed-resource-interpretation-1.json).

## Combined-run generated extension milestone (2026-10-22)

Unmodified source generated in combined trial11 now passes three fixed physical
Pi Zero 2 W trials using current Minimum `c0627576...`. Each trial preserves
8,000-byte selected memory and pending parent work while independently validating,
activating and using the extension with 1,024-byte output allocation on the same
150-file/escaped Japanese README workload. Six native worker lifetimes and
eighteen synthetic requests are accounted.

| Sampled aggregate peak across trials | Minimum | Maximum |
| --- | ---: | ---: |
| Parent + validation worker RSS | 4.12 MiB | 6.71 MiB |
| Parent + validation worker PSS | 3.00 MiB | 5.59 MiB |
| Python controller + workers RSS | 23.21 MiB | 25.61 MiB |
| Python controller + workers PSS | 15.26 MiB | 17.69 MiB |

The higher first-trial peak is retained, not discarded or causally explained.
The sampler observes no worker swap or disk write bytes. Owned private tmpfs
cleanup and exact executable-inode process cleanup qualify. This excludes
inaccessible system processes, SSH, OS/kernel, tmpfs/cache and real provider,
broker and external tools. It is not a general bound, whole-system no-write
claim, live model decision test or all-input Pi correctness certification.

See [registered plan](../eval/evidence/pi-created11-inspection-resource-plan-1.json),
[raw report](../eval/evidence/pi-created11-inspection-resource-report-1.json) and
[interpretation](../eval/evidence/pi-created11-inspection-resource-interpretation-1.json).

## Current worker live task over SSH stdio (2026-10-22)

Current Standard `ff0b14d9...` ran one registered real-model task
(`diagnose-restraint-repair`) on the physical Pi Zero 2 W. The native controller,
credentials and durable budget stayed on the Mac; the worker used `broker_stdio`
over SSH with write but no exec. Independent grading on the Mac passed four cases,
and the worker reported that behavior was not executed. Five requests / 9,739
tokens. Sampled worker high-water mark was 2.76 MiB, with zero swap and 4,096
write bytes (repaired file and session log). This excludes SSH, the Python sampler,
OS and the Mac controller. Runner: `eval/run_pi_live.py`; see the
[interpretation](../eval/evidence/pi-live-task-interpretation-1.json).

A second registered run of the same task also passed (4 requests / 7,675 tokens)
while sampling every component concurrently: Pi worker 2.39 MiB, Pi SSH session
24.1 MiB, Python sampler 11.3 MiB (instrumentation only) and Mac native controller
11.5 MiB RSS. On the Pi the SSH transport, not the worker, dominates memory. See
the [interpretation](../eval/evidence/pi-live-task-interpretation-2.json).
