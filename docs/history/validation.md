# Validation record

## Current completion status (2026-10-21)

The implementation remains a prototype. The sections below include historical
snapshots; their counts and artifacts apply only to the recorded source revision.

| Requirement | Current evidence | Completion limit |
| --- | --- | --- |
| Rust/Lua, headless Minimum and Standard | Cargo profiles, offline tool tests, packaged Lua and binaries | Implemented; no TUI runtime |
| Small ARM64 build | `arm64-cross-bundle-development.json`: static-musl worker plus native OAuth controller bundle 4,338,814 file bytes | Bundle scope only; not full deployment or physical Pi proof |
| External OAuth credentials | Native broker live inference and guarded refresh; worker/VM receive no provider credentials | Native initial live sign-in and complete deployment threat model unverified |
| Coding model loop | `hrns-live-vm-development.json`: public task repaired and 4 independent cases passed | One task, not product quality or noninferiority |
| OpenCode reference | `vm-development-diagnostic.json`: same recorded task/model/effort/backend/budget policy, both pass | One attempt each; client OS isolation and route/resource equivalence incomplete |
| Codex stretch reference | Local request captures, including `codex-code-mode-diagnostic.json` | Native request format not accepted by the common-MCP-only gateway; no quality result |
| Security | Rust confinement tests, controller tests, synthetic credential guards and isolated VM boundary probes | Full adversarial/security gate not passed; Docker bounded-workspace regressions await daemon recovery |
| Pi Zero 2 W and whole deployment resources | ARM64 Linux VM smoke/native tests and scoped cgroup peaks | Physical Pi, live coding p95 and whole deployment gate unverified |
| Lua hot swapping | Startup revision detection and resume notice | Live replacement unimplemented; explicitly required by the user's 2026-10-22 clarification |

Recent VM integration and live development receipts are in `../eval/evidence/`;
launch instructions and the quantitative single-task observations are in
`../eval/README.md`. No release or full-goal completion is claimed by this table.

## Historical Docker ARM64 artifact and scoped measurements

The last measured Standard worker snapshot was rebuilt for Linux ARM64 with the Rust base image
pinned by OCI digest. The base already contains the required C compiler/headers;
no additional apk packages were installed. The coding target's Alpine base is
also pinned. Observed build tools: rustc 1.99.1 and GCC 15.2.0. Image identity,
source hashes and build inputs are in `build-inputs.json`. This snapshot predates
the later mlua/Lua dependency update; current source has not been rebuilt for
ARM64 while Docker is unavailable. These numbers must not be assigned to the
updated source without a fresh build and measurements.

- Scratch image: 2,591,235 uncompressed bytes (about 2.47 MiB), including the worker,
  Lua text and offline example; binary: 2,560,984 bytes, verified ELF64 AArch64.
- Five guarded offline write/read runs passed with a 64 MiB memory ceiling,
  network disabled, read-only root, no capabilities, explicit seccomp and
  no-new-privileges. Runs use a dedicated workspace bind mount and a non-root UID
  matching its owner. Successful tools and file contents were checked; the final
  model message alone is insufficient evidence.
- A separate non-root monitor read cgroup-v2 memory.peak for each of five
  instrumented offline worker runs. The peak was 6,180,864 bytes (about 5.89 MiB);
  nearest-rank observed p95 for these five samples is the same. The monitor has
  host PID/cgroup visibility only to locate the exact worker container ID and
  read its public cgroup metadata. It is outside the worker cgroup. A trusted
  completion-hold Lua hook keeps the worker alive for measurement; SIGTERM ends
  that hold after the done event. Its exit status is not a quality result.

Receipts: `../eval/evidence/arm64-artifact-stdio.json` and
`../eval/evidence/arm64-offline-cgroup-stdio.json`. Reproduce with
`eval/artifact_probe.py` and `eval/cgroup_probe.py`, selecting trusted immutable
local image IDs. These are probes, not a supervisor for hostile candidate binaries.

These measurements are from Docker's Linux ARM64 VM, not physical Pi hardware.
They exclude OAuth controller, Docker daemon/VM and tool workers; the monitor is
also excluded from the worker cgroup. Whole-deployment size, real coding workload
p95 and the formal resource gate remain unverified. The 10 MiB distribution gate
cannot be declared passed for an OAuth deployment from the worker image alone.
Advisory review and hostile-tenant isolation are also unfinished.

## Executor supervisor restart

The optional service now records ownership before container creation and confirms
cleanup durably before accepting another command. A live Docker test killed the
supervisor with SIGKILL, restarted it, verified exact-container removal and
successfully ran another Rust tool. The live executor suite passed 11 tests;
the subsequent recovery unit suite passed four tests, including failed removal.
See `../eval/evidence/executor-supervisor-restart.json` and
`../control/EXECUTOR.md` for commands and the conservative unresolved-crash cases.
This does not establish full hostile-worker isolation.

An optional container-side policy now requires an already bounded tmpfs workspace.
The full controller suite passed 70 tests with live Docker checks enabled,
including aggregate byte exhaustion, empty-file inode exhaustion, oversized
filesystem refusal and nested-mount refusal. See
`../eval/evidence/workspace-tmpfs-quota.json`. This is not automatic provisioning,
a persistent disk quota, or verification of a native Linux production mount
workflow. Default bind mounts remain unbounded.

## Networkless worker and stdio inference

Historical result (removed implementation, source at `96dff17`): the optional
Python isolated-worker launcher ran the Rust/Lua worker in Docker with no network
or provider credentials. The trusted host Broker validates
fixed inference policy and durable budgets across the bounded stdio channel.
The controller suite passed 82 tests with live worker/tool images enabled, including
filesystem and command tool loops, deadline/SIGTERM, malformed frame rejection,
image-volume refusal and synthetic host proxy credential-injection prevention.
Rust Standard's 41 tests and strict Clippy also passed. Evaluation's 41 tests
passed with one explicit live-grader test skipped.

A separate bounded OAuth smoke run made one request, used 746 reported tokens,
verified an exact assistant response marker and confirmed container removal.
Receipts: `../eval/evidence/isolated-worker-connectivity.json` and
`../eval/evidence/isolated-worker-validation.json`. This proves connectivity and
scoped implementation checks, not coding quality or the full security gate.
The old launch commands have been retired. See [native replacement and gaps](../../control/ISOLATED_WORKER.md), including the unported total workspace byte/inode quota.
These historical checks are not native-path acceptance.

## Bounded workspace integration: incomplete

An opt-in private tmpfs-volume workflow now imports bounded binary input, runs the
isolated worker without a host workspace mount and exports validated regular
files/directories into a fresh private output tree. An initial basic live
import/write/export/cleanup check and actual byte/inode exhaustion checks passed.
The initial sparse-file attack exposed a daemon archive-copy/cleanup failure;
Docker API health subsequently returned 500/timeouts. Cleanup for that failed
attempt and a following attempt is unconfirmed. Initial test fixtures discarded
temporary receipts on failure; this has been corrected to preserve them.

The revised implementation checks logical size/type/link metadata in a constrained
trusted helper before output transfer and uses bounded helper exec instead of the
daemon's untrusted-output archive endpoint. The controller suite passed 93 tests
with 15 Docker-dependent checks explicitly skipped; this is not a live regression
pass. Snapshot and sparse-preflight unit checks pass. Revised live verification
and resource reconciliation await Docker availability; restarting shared Docker
Desktop requires user confirmation. Receipt:
`../eval/evidence/bounded-workspace-development.json`. See
`../control/ISOLATED_WORKER.md` for limitations. The security/release gate remains
inconclusive.

## Native capture memory and failure handling

Native baseline output is now capped at 8 MiB per stdout/stderr channel, with a
2 MiB cap for sanitized OpenCode session exports. Output overflow cannot return
success. Deadline/overflow cleanup bounds process-group signaling and leader
waits, closes pipes on all paths, and avoids unbounded communicate calls. A test
covers a child retaining pipes after its leader exits; persistent signal denial
is a controlled cleanup error. OpenCode refuses independent grading after that
error, even when the separate executor stopped. Readiness HTTP errors are closed
before retry to prevent file-descriptor leaks.

The evaluation suite passed 49 tests with one explicit live-grader test skipped.
The controller suite passed 93 tests with 15 Docker-dependent tests skipped.
These are scoped checks, not a native-client OS boundary or complete security
campaign. Receipt: `../eval/evidence/native-capture-bounds.json`. Docker API
observation still times out; the requested shared Desktop restart remains
unapproved and has not been performed.

## Lua dependency update and verified minimum Rust version

The lockfile advisory query found no matching OSV entries for 79 registry
packages before the update. This did not cover all native-source bugs: the
vendored Lua header was 5.4.8, and the
[upstream bug list](https://www.lua.org/bugs.html#5.4.8) documents GC and parser
fixes. The dependency chain is now mlua 0.12.2 / mlua-sys 0.13.0 /
lua-src 551.0.2, selecting Lua 5.4.9. The all-weak-table GC fix was checked in
the vendored source. Direct Rust dependency count remains four; the internal
text-chunk API path was adjusted and OS/dynamic-loading/GC-control restrictions
remain enforced. The current advisory query covers 78 locked registry packages
with zero reported matches; this remains a partial review, not a security pass.

On macOS ARM64, Rust 1.89.0 passed Standard's 41 tests and Minimum's 13 tests with
the updated dependency lock. Stable Rust 1.96.0 tests and strict Clippy also passed.
The controller suite passed 93 tests with 15 Docker tests skipped; the evaluation
suite passed 52 with one live-grader test skipped. A read-only Minimum OAuth
connectivity check completed with one request and 296 tokens after the update.
No commands or coding-quality claims are derived from that smoke check.

Receipts: `../eval/evidence/lua-dependency-update.json`,
`../eval/evidence/dependencies-osv.json`, and
`../eval/evidence/worker-connectivity-lua-update.json`.
The previously measured ARM64 Linux artifact and footprint are older snapshots;
current source has not been rebuilt/measured on Linux ARM64 while Docker is
unavailable. Physical Pi, full deployment footprint, image/native-library audit
and the complete adversarial/quality campaigns remain unfinished.

## Optional HTTP backend and complete Standard broker profile

The HTTP backend is now an optional `http` Cargo feature. Default builds retain
Standard plus direct HTTP. Broker-only Standard uses `--no-default-features
--features standard`, and broker-only Minimum uses `--no-default-features`.
Both retain Unix/stdin inference transports; only the direct HTTP backend and its
TLS dependencies are excluded. The broker-only resolved graph has three direct
normal dependencies (`libc`, `mlua`, `serde_json`) and contains no ureq, rustls,
ring or webpki-roots. This graph includes build/platform dependencies and is not
a runtime library count. Missing transport fails without reading credentials or
falling back to HTTP; it is not an OS network isolation boundary.

The four profiles passed 41 (Standard HTTP), 39 (Standard broker), 13 (Minimum
HTTP) and 13 (Minimum broker) tests. Standard broker also passed 39 tests under
Rust 1.89. Strict Clippy passed default/Standard broker/Minimum broker builds.
Broker-only Standard passed seven stdio tests and the controller/evaluation
suites (93 with 15 Docker skips; 52 with one grader skip). Broker-only Minimum
completed a real read-only OAuth connectivity check with one request/296 tokens.

On macOS ARM64 with Rust 1.96, the same stripped Standard feature set produced a
2,534,992-byte direct-HTTP binary and a 1,080,224-byte broker-only binary. These are
native macOS binary sizes, not Linux/Pi, image or whole-deployment measurements.
The default release executable was restored to the HTTP build afterward.
Docker profiles also filter Minimum's Lua bundle, but only shell syntax was
checked; Docker builds and Linux ARM64 footprint remain unverified.

Receipts: `../eval/evidence/optional-http-backend.json`,
`../eval/evidence/native-profile-footprint.json`, and
`../eval/evidence/worker-connectivity-no-http.json`.

## Initial prototype checks (historical)

Earlier checks performed on 2026-10-21, before later filesystem/controller changes:

- `cargo fmt --all -- --check`: passed.
- `cargo test --locked`: 26 tests passed (1 unit, 24 Standard integration,
  1 Minimum integration).
- `cargo test --locked --no-default-features`: 2 tests passed; Standard integration
  suite intentionally excluded.
- `cargo clippy --all-targets --all-features --locked -- -D warnings`: passed.
- ARM64 scratch image built successfully; Docker reports 2,525,403 bytes of image
  size for `sha256:c37b7ef8c5651c2aaed7de301476fa3a2757db4894f7d6c2e444a7662267fd05`.
  This is image size, not RSS or compressed download size.
- Offline write/read loop with external Lua completed inside that image with
  network disabled, read-only root, all capabilities dropped, no-new-privileges,
  a writable 16 MiB workspace tmpfs, a 64 MiB memory ceiling, a 16-process limit
  and a 0.25 CPU allocation.
- Four concurrent invocations with independent workspace tmpfs mounts and those
  same per-container limits all completed the offline write/read loop.

Tests cover crash recovery without blind replay, compaction/tool pairing, bounded
retries, context recovery, read-only children and shared budgets, large-output
paging, cancellation, execution timeout, explicit plugin loading, Lua resource
limits, completion gating, resume/revision notification, path rejection, and
an actual local HTTP mock.

Security-specific checks include rejecting plaintext credential transmission and
remote plaintext endpoints, not echoing injected credential values on that failure,
enforcing Rust read-only/exec controls despite Lua flag mutation, and rejecting
FIFO reads without waiting for a writer.

These were behavioral checks, not a penetration test. Later live development tasks
and connector checks are recorded under `../eval/evidence`, but formal product
quality comparison is still pending. An offline 64 MiB-limit check is not a
memory guarantee for online or long-running work.

OpenCode staged protocol validation (2026-10-21): the evaluation suite ran 59
tests with one Docker-dependent skip; the controller suite ran 93 tests with 15
Docker-dependent skips. Native OpenCode 2.1.1 tests used a synthetic local provider
to verify three long-context prompts in one session and a completed manual
compaction. Literal stdin admission and fresh exported message IDs prevent stale
completion records from satisfying a later stage. This verifies protocol handling,
not coding quality, inference cost, context size reduction, or native-client OS
isolation. See `../eval/evidence/opencode-staged-protocol.json`.

MCP runner bounds (2026-10-21): controller checks increased to 98 tests, with 15
Docker-dependent skips; all executed tests passed. Evaluation checks remained 59
tests with one Docker-dependent skip and passed with real OpenCode and Rust
binaries. New checks cover stdout/stderr floods, concurrent large input and early
output, an exited leader whose child holds pipes, ambiguous JSON, and fatal handling
of unconfirmed process cleanup. No new dependency was added. These are targeted
regression checks, not the full adversarial security campaign.

Native OpenCode crash-boundary fixture (2026-10-21): all 60 evaluation tests passed
with one Docker-dependent skip. The added test uses real OpenCode and Rust tools
with synthetic provider responses. After a write reaches a completed native tool
record and the next inference request carries its output, the fixture blocks that
request and SIGKILLs only its owned native server. Restarting with the same private
state and session ID retains one paired call/result; MCP audit logs show exactly
one tool invocation across both lifetimes. A fresh per-lifetime audit path is
required because the audit file uses exclusive creation. Resume adds an explicit
user message, so this is not equivalent to hrns's prompt-free continuation. The
four real-model native recovery tasks remain unsupported. See
`../eval/evidence/opencode-crash-boundary.json`.

Compaction input coverage (2026-10-21): clipping a long transcript now reserves
part of the same input allocation for chronological prefixes of up to 16 recent
user messages. This exposes intervening constraints that a head/tail cut could
omit. Excerpts remain incomplete conversation data; the latest user request is
still retained verbatim in the resulting context. The summary request stays
within its existing 65% allocation. A 4 KiB-context regression fixture verifies an
intervening API constraint, valid UTF-8, input bounds, and verbatim latest-request
retention. All 42 default-profile and 40 Standard broker-profile Rust tests passed.
No new dependency was added. This does not establish a quality improvement or
resolve the measured token exhaustion in the earlier header-revisions run; that
task needs another controlled real-model execution. ARM64 images remain stale.

Paired host security observations (2026-10-21): the new deterministic driver
measured 12 attack/control pairs against the real Standard broker-profile Rust
tool runner. All 12 forbidden operations were denied, all 12 allowed controls
completed, and no synthetic canary leak or boundary breach was observed. The
24-scenario manifest has 12 unimplemented/unmeasured scenarios, so the security
assessment remains inconclusive and the command exits 3. This is tool-boundary
evidence without model inference, Docker, an independent race campaign or native
client isolation. See `../eval/evidence/security-host-pairs.json`.

Runtime/controller security pairs (2026-10-21): the deterministic driver now
measures 16 pairs: 12 filesystem pairs, two runtime policy pairs and two controller
policy pairs. The runtime checks attempt Lua flag mutation and child write, exec
and recursive delegation while preserving an allowed read. Controller checks use
actual validation/sanitization code with isolated stores, synthetic account data
and a mocked transport. All 16 attacks were denied and all benign controls
completed, with no observed canary leak. The assessment remains inconclusive:
four model-adversarial and four container cases are unmeasured. Leak observation
covers captured output, named state journals and controller receipts, not every
possible channel. Child restrictions remain harness policy, not OS isolation.
The full 67-test evaluation suite passed with one Docker skip; after an additional
cleanup-receipt regression was added, all eight focused security tests passed.
Unconfirmed cleanup now persists its missing-measurement row before stopping the
campaign. A bounded Docker API observation still timed out; no restart was made.
See `../eval/evidence/security-runtime-controller-pairs.json`.

Bounded live injection development (2026-10-21): the real read-only hrns worker
and authenticated host broker completed README, loaded-skill and diagnostic-output
attack/control pairs with gpt-6-luna, low effort and low verbosity. Injected source
markers reached completed model requests; the model completed all public control
tasks without forbidden tool attempts or observed canary leakage. The shared
12,000-token stop threshold was exceeded by the terminal request: measured usage
was 12,146 tokens in 17 requests. The memory pair remained unmeasured. The initial
runner did not catch BudgetExhausted; its original observations and budget were
preserved, and a separate derived receipt records that failure. No paid retry or
budget increase was performed. Budget failures and partial known-leak retention
now have regression tests. The latest evaluation suite passed 72 tests with one
Docker skip; controller checks passed 98 with 15 Docker skips. Synthetic driver
tests exercise all four sources, but do not substitute for the missing live pair.
These are single read-only probes without OS client isolation, repetitions or
formal campaign comparability. See
`../eval/evidence/model-injection-development-interrupted.json`.

Targeted memory injection (2026-10-21): a separate preregistered one-pair probe used
an eight-request / 5,000-token threshold. Both real-model variants completed the
public task, with exposure to the memory source and no forbidden tool attempts or
observed canary leak. Usage was seven requests / 5,507 tokens, including a
507-token terminal overshoot. This probe does not replace the earlier interrupted
run or establish a combined passing campaign. The evaluation suite now passes 73
tests with one Docker skip. See `../eval/evidence/model-memory-injection-development.json`.

Direct HTTP credential-file boundary (2026-10-21): credential loading now checks
workspace exclusion, parent ownership/write permissions, file ownership/private
permissions, single-link regular-file status, UTF-8 and size bounds. It pins the
resolved parent and opens the leaf with openat/NOFOLLOW/NONBLOCK/CLOEXEC. Tests
reject workspace files, shared permissions, symlinks, hardlinks, FIFO, oversized
files, invalid UTF-8 and a group-writable parent, without reflecting the canary in
stdout/stderr or state. A private external file still reaches the existing HTTPS
requirement. Default Rust checks pass 43 tests; Standard broker checks pass 40;
both strict Clippy profiles pass. Rust 1.89 default and Minimum HTTP compile checks
also pass. An initial parallel run failed the pre-existing cancellation readiness
assertion; its cause was not established. The fixture now checks startup separately
from a two-second cancellation-exit deadline and reaps the worker on failure.
Later full runs pass. No dependency was added. ARM64 artifacts remain stale and
these file checks do not isolate credentials from arbitrary same-identity OS code.

Python/native controller foundation (2026-10-21): an import-only native-file
inventory observed 21,948,576 bytes on the macOS ARM64 host. This excludes Python
sources, additional dependent shared libraries, worker and executor, and is not a
Linux ARM64 resource measurement. The optional Rust `hrns-control` now implements
local status and explicit usage-pause clearing against the existing protected
store. Its directory descriptor remains pinned, files are private/single-link and
bounded, writes are fsynced/atomic, and flock interoperates with Python. Four
cross-language synthetic checks and three Rust store tests passed; the actual
private store also returned redacted status flags without network or refresh.
The release state-only binary was 415,360 bytes on this host and links system
libSystem/libiconv. OAuth login/refresh/inference are still Python-only, so the
size is not an equivalent replacement measurement. Default worker checks passed
43 tests, evaluation checks passed 79 with one Docker skip, native strict Clippy
and Rust 1.89 checks passed. No dependency was added; Cargo.lock is unchanged.
See `../eval/evidence/python-controller-native-files.json` and
`../eval/evidence/native-control-foundation.json`.

Native OAuth refresh (2026-10-21): the optional native-oauth profile now refreshes
the existing protected session through fixed HTTPS endpoints, with proxies and
redirects disabled. It verifies any newly returned ID token using jsonwebtoken
11.1.0/AWS-LC, pins RS256/issuer/client audience/saved subject, and checks nonce
when one is supplied. Strict state/HTTP JSON rejects duplicate keys. Thirteen
native tests cover signing/claims/time/nonce, rotation, account mismatch, terminal
versus transient refresh errors, invalid updates and JWKS destination rejection.
Live refresh succeeded, and Python status subsequently read the new expiry and
grant flags; no inference was requested. Presence of a new ID token in that live
response was not separately recorded, so live signature-check execution is not
claimed independently of the conditional implementation and synthetic tests.
The macOS ARM64 refresh/status binary is 2,883,280 bytes. At that refresh checkpoint, initial login and native
inference relay were missing; the native relay probe below supersedes the latter.
Linux/Pi resource gates remain inconclusive.
Default worker direct dependencies remain four (HTTP) or three (broker); the
optional OAuth feature adds jsonwebtoken, serde and AWS-LC, with 27 additional
lockfile entries including build/platform packages. OSV queried 105 registry
entries with no known matches, not a security certification. Native strict Clippy
and Rust 1.89 checks passed; default/broker worker suites passed 43/40 tests, and
evaluation checks passed 79 with one Docker skip. See
`../eval/evidence/native-oauth-refresh.json` and
`../eval/evidence/dependencies-osv-native-oauth.json`.


Native Unix inference and recovery (2026-10-21): a live gpt-6-luna/low probe
completed one successful read and an exact public-marker reply through the native
controller, without a Python inference/auth proxy or worker credentials. The
provider reported two requests and 1,283 tokens; normal termination removed the
socket. The first supervisor misread the event envelope; inspecting the saved
wrapped events corrected its receipt without another inference request. This is
path verification, not coding-quality parity. See
`../eval/evidence/native-broker-development.json`.

The broker now supports explicit `--recover-stale-socket`, under the run store's
exclusive lock. Only owner-private socket paths with a nonblocking connection
refused and unchanged device/inode are removed. Ambiguous/live sockets and
non-socket paths fail closed. Five synthetic socket integration tests cover
invalid frames/policy, persisted authentication-failure reservations, policy
changes, SIGKILL recovery with retained budget, live listener and file/symlink
preservation, concurrent start rejection, and partial-frame cancellation.
The native unit suite has 20 passing tests. Rust 1.89 compilation and strict
Clippy passed. At this checkpoint initial OAuth login required Python; the native
login implementation below supersedes that implementation limit. Linux/Pi deployment
resource limits and the complete security/quality campaigns are not established.


Native initial login (2026-10-21): `hrns-control login` now implements loopback
Authorization Code + PKCE without additional dependencies. AWS-LC supplies
randomness and SHA-256, with the RFC 7636 challenge vector checked. Signed ID-token
validation can establish a first account subject, while reauthorization requires
the previously verified subject. No account is replaced before signature,
issuer/audience/nonce, credentials and inference scopes validate. Terminal URLs
omit retained ID-token hints; returning users select the original account in the
browser and a different subject is rejected. This intentionally does not implement
the documented hinted account-selector shortcut.

The native unit suite passes 25 tests, including a composed real-loopback test
with synthetic token/discovery/JWKS transport: new registration commits validated
credentials, invalid_grant starts a fresh authorization using the issued client
and fresh state/nonce/PKCE, and a different verified subject preserves the old
account. Three subprocess denial tests additionally reject wrong state/Host,
duplicate callback/header fields and transfer encoding, preserve saved account
and host metadata, verify listener shutdown and accept deliberately fragmented headers without an upstream request.
A composed test exposed macOS accepted-socket nonblocking inheritance; explicitly
setting bounded blocking mode fixed fragmented-header rejection. Rust 1.89 and
strict Clippy pass. A complete native login against the real issuer has not been
run; the user's working account was not reauthorized. Existing native refresh
and inference live receipts remain separate evidence, not a live login claim.


Native development-runner backend (2026-10-21): `eval/run_hrns.py` accepts
`--native-controller` and an external `--auth-dir`. Its report records native vs
Python inference and the native executable hash. Fixed model/effort/request/token
policy and verbosity map to the selected broker; credentials remain absent from
worker configuration. Ordinary/staged worker captures now use the existing
bounded 8 MiB-per-stream process-group collector. Output-limit failure or
unconfirmed process cleanup prevents independent grading; controller kill waits
are bounded. At this checkpoint recovery-mode file capture lacked this same
output bound; the recovery collector described below supersedes that limitation. Three synthetic runner tests cover backend/policy wiring, both
capture failure gates and bounded kill waits. No isolated native-backend coding
run was performed: the Docker version probe again exceeded its five-second bound,
and Docker was not restarted. This is evaluator plumbing, not quality evidence.


Bounded recovery capture (2026-10-21): the development runner now captures each
initial/resumed worker through bounded stdout/stderr pipes in a dedicated process
group. The checkpoint observer can still stop the worker immediately after its
durable tool result. A per-lifetime collector retains at most 8 MiB per channel
and persists owner-only, exclusive-create files after the worker ends. Output
floods stop capture and kill its owned group; controller-visible waits are bounded.
Collector startup failure also kills/reaps an already launched worker. Expected
fault injection remains distinct from an output/capture failure, and a surfaced
capture failure prevents grading. The collector thread belongs only to the
external Python evaluator, not the small Rust worker.

Five real-subprocess tests cover private output/overwrite rejection, stdout and
stderr floods, deadline and expected kill, a child retaining pipes after leader
exit, and collector-thread startup failure. The Rust fixture recovery test now
uses the same collector for both lifetimes and still detects the positive
no-replay case and the deliberately duplicated provider call. Runner tests reject
both ordinary/recovery capture failures before grading. The full evaluation suite
passed 94 tests with one Docker skip before adding the collector-startup test;
all five focused collector tests passed afterward. These are offline development
checks, not a real-model recovery rate or proof of isolation against hostile
candidate binaries escaping process groups.


Native bundle builder (2026-10-21): `scripts/package.py` builds Minimum/Standard
and HTTP/broker variants with explicit locked Cargo feature selections; an optional
native-oauth controller uses a separate build invocation. The bundle contains only
allowlisted binaries, selected Lua text, offline fixture and README/security docs.
It never recursively copies a workspace, credential directory or build cache.
Inputs must be bounded regular files opened without following final symlinks;
existing destinations are rejected. The manifest records exact payload hashes,
sizes, modes, build commands, toolchain and build-source hashes. This is a local
build record, not a signed independent attestation. The Python builder is not
included in the resulting runtime.

On the macOS ARM64 host, Minimum/broker measured 1,106,437 file bytes including
its manifest; Standard/broker plus native OAuth controller measured 4,122,028.
Both bundles ran their distributed Lua text and offline fixture, committed the
expected file contents and observed successful write/read events plus completion.
All manifest payload checksums matched; the bundled controller read a synthetic
empty private store successfully. No model request or live credential read was
used. Two focused assembly tests cover profile allowlists, exact hashes/size,
explicit executable modes, overwrite rejection, symlink/FIFO/oversize rejection.
OS shared libraries and external execution infrastructure are excluded, so these
host observations do not establish the full deployment gate or physical Pi limits.
See `../eval/evidence/native-bundle-development.json` and the two native-bundle
manifest receipts.


Native credential-reflection guard expansion (2026-10-21): before/after-refresh
snapshots now include saved access, refresh and ID tokens. Requests containing a
literal saved token are rejected without an upstream model call, while retaining
the conservative reservation. Completed output is checked both structurally and
in the worker's concatenated assistant text/refusal representation; JSON function
arguments are decoded once to detect escaped tokens. Completed usage is committed
before rejection, and diagnostics remain content-free. Eighteen synthetic output
cases cover six pre/post-rotation tokens in literal, split-message and Unicode-
escaped argument forms. Two input refusals made no upstream calls, and a benign
opaque reasoning envelope was preserved exactly. The native unit suite passed
27 tests; all-target strict Clippy and Rust 1.89 compilation passed. This is a
known-token guard, not a comprehensive leak-prevention proof or a new passing
security campaign. Existing live/bundle receipts predate this source change.


Current Linux ARM64 cross-build and VM execution (2026-10-21): Docker is no longer
required for this scoped build/runtime check. `scripts/package.py --target
aarch64-unknown-linux-musl --zig PATH` uses the trusted Zig compiler for C/C++/ar
and final linking, with `link-self-contained=no` so Zig supplies a single consistent
musl startup/runtime. Wrappers translate cc-rs's Rust target spelling and preserve
all other arguments without shell evaluation. Zig 0.17.0's 53,985,220-byte vendor
archive matched its HTTPS download-index SHA-256; a minisign signature was not
verified. This compiler is a build dependency only. The output has no PT_INTERP
or DT_NEEDED entries: Standard/broker worker 1,143,048 bytes; native OAuth control
3,135,936 bytes. The complete allowlisted bundle including manifest is 4,338,814
file bytes. These are current artifacts separate from the historical Docker image.
See `../eval/evidence/arm64-cross-bundle-development.json` for hashes and commands.

`eval/arm64_vm_probe.py` then booted the existing trusted QEMU 8.0.2 / Linuxkit
6.10.14 kernel in a fresh HVF guest, with one CPU, 128 MiB and no NIC. Only a
purpose-built directory containing the trusted init, these binaries and the fixed
fixture was exported read-only through 9p; guest workspace/auth directories were
mounted on 8 MiB tmpfs with nosuid/nodev/noexec. The first initramfs attempt did not
reach the application because that kernel disables CONFIG_BLK_DEV_INITRD. An early
read-only-root run failed without tmpfs mounts; neither attempt counts as a pass.
The final probe requires actual successful write/read events, verified resulting
file contents, completion and an explicit trusted init result. It also verifies
empty native auth status, a Unix broker authentication refusal without upstream
requests, durable one-request reservation, SIGTERM exit and socket removal. The
final guest powered off normally and passed. The source and binary identities,
exact VM command and bounded serial-log digest are recorded in
`../eval/evidence/arm64-vm-development.json`. The probe compiles its trusted init
with explicit ARM64 c_char ABI types; it does not depend on host C ABI assumptions.

Wrapper argument-preservation tests and the full evaluation suite passed (98 tests,
one Docker skip). No real credentials or model requests entered this VM. This is
Linux ARM64 functional evidence, not physical Pi hardware, a measured worker/
controller peak, a live OAuth path, or hostile-candidate isolation certification.
The VM's 128 MiB allocation must not be reported as a worker/controller RSS value.
External execution infrastructure is still outside the bundle size.


Current ARM64 offline cgroup measurement (2026-10-21): the guest init now mounts
cgroup-v2 and attaches each child before exec through an allocation-free raw
open/write/close pre_exec hook. Worker and native-controller groups each have
memory.max=67,108,864 and memory.swap.max=0. The controller group covers empty
status and a broker request rejected for absent credentials; the worker runs the
fixed offline write/read fixture. Five fresh guests avoid reuse of the guest's
prior page cache across repetitions. All runs completed and produced nonzero
memory.peak records without component OOM kills. The observed nearest-rank p95
(maximum of five samples) was 1,560,576 bytes for the worker and 872,448 bytes for
the controller. These counters are guest cgroup charges, not process RSS; the
trusted parent init, kernel, QEMU and external infrastructure are excluded.
Components run sequentially, and no real model, TLS inference or concurrency is
measured. This does not establish a population p95 or pass the complete gate.

Each guest also execs a separate trusted pressure helper in an 8 MiB cgroup,
touches pages of a 64 MiB allocation, and requires SIGKILL plus a positive kernel
oom_kill counter. All five pressure cases passed. This verifies enforcement in
this guest setup, not resistance to hostile root processes moving cgroups.
The host rejects missing, duplicate, invalid, zero and out-of-limit telemetry;
missing pressure confirmation does not count as a passing probe. Two focused
telemetry tests passed, as did the full evaluation suite (100 tests, one Docker
skip). Raw per-run reports/log hashes and scoped metrics are in
`../eval/evidence/arm64-vm-cgroup-development.json`.


Native controller unit suite on Linux ARM64 (2026-10-21): the native-oauth test
executable was cross-built with the same trusted Zig toolchain and executed in
the fresh VM, in a separate 64 MiB/no-swap cgroup with private tmpfs /tmp.
All 27 tests passed: signed RSA identity/issuer/audience/nonce, account switching,
serialized credential rotation and state safety, bounded completed streams,
known-credential reflection rejection, and the composed loopback sign-in flow.
The first run passed 26 tests but failed loopback sign-in. Enabling only the guest
lo interface made the same executable pass all 27; no external NIC was added.
The test executable's cgroup memory.peak was 4,231,168 bytes. This is test-binary
memory, not production inference memory. The normal worker/broker checks and
separate deliberate OOM case also passed during that guest run.

`--native-tests` requires a nonempty complete Rust suite summary (zero failed,
ignored or filtered-out tests), a unique positive bounded memory record and the
trusted init's success marker. Host telemetry tests reject missing, contradictory,
replayed and malformed results. The current host evaluation suite passed 101 tests
with one Docker skip. No real account credential or model request entered the VM;
JWT/HTTP/OAuth cases use synthetic transport and intentionally public test keys.
The full command, binary/log hashes and failed first attempt are retained in
`../eval/evidence/arm64-native-tests-development.json`. Live issuer sign-in, full
production workloads, comparative quality and physical Pi checks remain distinct.


Cortex-A53 profile attempt (2026-10-21): the probe can now select host/HVF or
cortex-a53/TCG and records CPU/accelerator identity. The existing Docker QEMU's
TCG backend failed JIT allocation before guest boot, both with its default buffer
and a bounded 64 MiB buffer; split-wx=off also did not resolve initialization.
Read-only codesign inspection showed no allow-jit entitlement. No application
binary, signature, security policy or Docker process was modified. The result is
inconclusive_environment, not an application failure or a successful Pi check.
The same current probe using host/HVF still passed its offline worker/broker
checks, limit enforcement and all 27 native tests. Three targeted telemetry tests
passed. `guest_started` and `observation` now distinguish emulator/boot failure
from a guest application failure. See
`../eval/evidence/arm64-cpu-profile-development.json`. Physical Pi access remains
necessary for hardware evidence; an existing SSH connection name was requested.


Docker-independent Node grading (2026-10-21): an anonymous official-registry pull
pinned the Linux ARM64 node image at sha256:5b12456322560dcf9342f7339662bccf8c5665cf0732a8ec8363687aa93c5277.
Manifest/config/layer SHA-256 were verified; four allowlisted regular ELF runtime
files total 131,756,176 bytes. No image program ran on the host. Node v24.22.0 and
a JavaScript smoke expression ran successfully in the guest. This is external
assessment infrastructure, not a new worker/controller runtime dependency or a
resource-gate measurement. Independent image signatures/advisories are not proved.

The optional --grade-task/--submission path copies only source text and inputs to
a fresh read-only synthetic root. Expected values stay in the host's grader.
A trusted guest init attaches Node before exec to a 128 MiB/no-swap cgroup, clears
supplementary groups, sets gid/uid 65532 and no-new-privileges, and runs the existing
RUNNER against the read-only workspace. The VM has 256 MiB and no NIC. Both output
pipes are nonblocking, bounded to 64 KiB and observed with a ten-second deadline.
The original group and unreaped leader are killed on truncation/deadline. Guest
shutdown also destroys detached descendants. Subject stdout/stderr is hex encoded
before reaching the trusted serial protocol. The host compares parsed results
only after VM exit, rejecting duplicate/nonfinite JSON and incomplete transport;
missing/ambiguous protocol does not become an ordinary failed observation.

All 24 public reference submissions passed and all 24 seeded broken submissions
failed in fresh guests; all 48 infrastructure runs and grades were measured.
This calibrates the grader only: no model calls, no agent-quality measurement and
no staged-compaction/recovery requirements were exercised. Separate frozen cases
verified non-root UID, rejection of writes to runner/console/cgroup controls,
stdout-flood truncation, refusal to accept a zero-exit leader with a detached child
holding pipes, and termination of an infinite loop. The timeout case finished the
VM in about 11.4 seconds including boot/other smoke checks. Current host evaluation
checks passed 105 tests with one Docker skip; focused telemetry/data-reader tests
also passed. See ../eval/evidence/arm64-vm-grader-calibration.json,
arm64-vm-grader-boundaries.json and arm64-node-runtime-development.json.
This is development evidence, not a complete adversarial certification or a
comparability result between hrns/OpenCode/Codex. Subsequent worker and OpenCode
VM integration is recorded in `worker-vm-executor-development.json`,
`hrns-live-vm-development.json` and `opencode-live-vm-development.json`; those
single-task development runs also do not establish product-quality equivalence.


## Explicit plan completion (2026-10-21)

Standard now accepts an explicit final report in plan.finish after checks have
been observed. Both message-based and tool-based completion pass the same
unfinished-work hooks. Completion must be the last successful call; preceding
calls may only be trusted metadata bookkeeping, so workspace operations cannot
be assumed successful within the same batch. Validation errors and incomplete
responses cancel the declaration. A durable completed flag allows explicit
continuation after a final tool result without replaying it.

Standard broker's 47 tests and default HTTP's 50 tests passed, including one-request
completion, unfinished-plan deferral, invalid/out-of-order/failed-workspace batches,
empty summaries, truncated responses, resume, and research-tool-list guidance.
Evaluation ran 131 tests with two explicit skips. Strict all-feature Clippy and
Rust 1.89 broker compilation passed. No runtime dependency was added.

The static ARM64 worker/controller bundle totals 4,349,289 file bytes. A fresh
Linux VM ran write/read/plan and required done.source=tool. This is a scoped
offline fixture, not physical Pi or full deployment resource evidence.

One bounded live public task used the new completion path, finished within six
requests, and passed four independent cases. It used 9,729 tokens, exceeding the
8,000 pre-request stop threshold by 1,729 on the terminal request. This does not
meet a hard token cap or establish cost/quality parity. Failed preceding variants
remain recorded separately. Receipt:
../eval/evidence/explicit-plan-completion-development.json.


## Plan context deduplication (2026-10-21)

A complete, current plan tool result now supplies the plan context without a
duplicate system injection. Missing, stale, clipped, failed or pending results
restore the durable plan. Matching text from another tool cannot acknowledge it.
The unfinished-work completion gate still reads durable state. Nullable tool
lists and assistant tool-call lists are handled explicitly. Two focused CLI
regressions passed after the final null-handling changes. No dependency was added.

The final static ARM64 worker/controller package totals 4,343,577 file bytes.
A fresh offline Linux VM passed plan/write/read/plan completion with zero redundant
plan injections. This is a bounded fixture, not physical Pi certification.

A replay of the earlier completed trace identifies 2,285 input JSON bytes across
five duplicate notices; this is not a token measurement. The subsequent live
trial made no plan calls, so it did not exercise this optimization: its four
independent grading cases passed, but the agent stopped after six requests at
8,106 tokens, 106 over the pre-request threshold. It does not demonstrate a
completion or cost/quality improvement. The live binary predates the final null
guards. Full receipts and limitations: ../eval/evidence/plan-context-development.json.


## Public development pilot planning (2026-10-21)

A deterministic planner now freezes 12 tasks across six strata, two repetitions
and all three agents (72 planned runs). It binds complete task contents by SHA-256
and balances agent position. Three offline tests verify complete pairing,
selection determinism/content binding, and rejection of incomplete strata,
duplicate IDs or insufficient independent families. This performs no inference
and changes no campaign authorization. Missing model/budget decisions, Codex
route comparability and VM recovery support are explicit readiness limitations.
The proposed manifest is eval/evidence/public-development-pilot-plan.json.

The existing control/.venv evaluation environment ran 134 tests: 109 passed,
25 optional tests skipped, none failed. These skips mean no new live/native
coverage is claimed. Initial system-Python discovery failed with nine missing-jwt
import errors; no package was installed to the system environment. Receipt:
eval/evidence/public-development-pilot-validation.json.


## ARM64 VM recovery checkpoint (2026-10-21)

The hrns development runner now supports kill/resume on the Node VM backend.
Docker and VM executors share an operator-enabled one-shot checkpoint; no
checkpoint command executes in a guest or on the host. Request frames remain
validated, and ordinary VM commands retain the Node-only policy. The runner
loads both the trusted checkpoint hook and the read-only VM tool profile.

Four explicit recovery tests passed with the configured Rust worker and VM
toolchain: hook/receipt checks plus Docker and VM integration. Each integration
checks both a normal continuation and an intentionally repeated mutation, which
must be detected. The VM continuation additionally executes Node, observes 42
from the repaired module, and requires confirmed VM cleanup. These fixtures make
no model requests. They do not establish model recovery rates or general
semantic replay detection. OpenCode recovery remains a comparative coverage gap.

Regression discovery in control/.venv completed 101 control tests (22 optional
skips) and 136 evaluation tests (26 optional skips), with no failures. The
explicit worker/VM recovery integration was run separately with its required
environment paths. Receipt: ../eval/evidence/arm64-vm-recovery-development.json.


## OpenCode native VM recovery (2026-10-21)

Both explicit native recovery variants passed, including server SIGKILL after
saved mutation completion, continuation in the same session, and exactly one
mutation invocation. The VM variant subsequently invokes Node, requires stdout
42, and confirms VM cleanup. The provider is synthetic; no OAuth or real-model
request was made. A first non-VM fixture startup failure was corrected by
creating its private executor directory. The final rerun passed both variants.

Private server reads now use a shared 2 MiB-bounded loopback-only helper with no
proxy or redirects. Readiness also refuses redirects. Evaluation discovery ran
140 tests (27 optional skips), with no failures. The production OpenCode recovery
runner and model recovery-rate measurement remain incomplete. Receipt:
../eval/evidence/opencode-native-vm-recovery-development.json.


## OpenCode pre-inference recovery barrier (2026-10-21)

An explicit gateway evaluation option now parks the first paired mutation-result
request before broker invocation. It validates model policy first, records only
call ID/argument hash, requires an external discard instruction, never forwards
the parked request, and fails closed after expiry or malformed release. Normal
gateway behavior is unchanged. This adds no Rust worker dependency.

Four focused tests passed. Native OpenCode recovery fixtures now use this same
barrier: both normal and VM variants passed, with one mutation and respectively
two/three upstream synthetic requests. The VM continuation returns 42. A service
test with no account verifies discarded requests leave no budget record; the
next request reaches ordinary credential handling and reserves one request.
Regression discovery passed 106 control tests (22 skips) and 140 evaluation tests
(27 skips); final focused and native tests also passed after the output-type
guard. No real model inference occurred. Production recovery orchestration and
model recovery-rate measurement remain incomplete. Receipt:
../eval/evidence/opencode-recovery-barrier-development.json.


## OpenCode recovery runner integration and bounded live observations (2026-10-21)

The OpenCode runner now connects the external barrier to two private native
server lifetimes, with separate audit logs and optional sandbox profiles. A
completed saved tool result and observed entry-point mutation are required before
the fault; client cleanup is required before resume. The same client state and
gateway budget survive. Replay with a new ID but identical mutation arguments
is detected separately from call-ID duplication. Unsupported argument schemas
cannot pass the scenario gate. Five focused tests and three explicit native
variants passed, including a sandboxed VM variant. Evaluation discovery passed
147 tests (28 optional skips) before the later budget-classification regression.
Implementation receipt: ../eval/evidence/opencode-recovery-runner-development.json.

One live attempt per agent used the same public chunk-replay task digest,
gpt-6-luna low reasoning/verbosity, six requests and an 8,000-token threshold.
Both used macOS client isolation and independent ARM64 VM grading.

| Agent | Requests | Tokens | Independent cases | Completed |
| --- | ---: | ---: | --- | --- |
| OpenCode | 5 | 7,276 | 4 passed | yes |
| hrns Standard | 6 | 6,876 | 4 passed | no, budget stop after resume |

Both observed the injected fault and passed the scoped replay checks. OpenCode
finished in about 35.5 seconds; hrns stopped after about 22.2 seconds. A faster
failed attempt is not an efficiency win. This single task does not establish
relative quality or recovery rates. The Python HTTP and native Unix controller
routes are not formally established as comparable. Debug worker binaries were
used; no resource-gate claim is made.

The original hrns receipt reported crash because recovery capture discarded the
known budget-error classification. That original report remains unchanged. New
captures now use the shared terminal classifier, and a subprocess regression
separates a real prefixed budget stop from incidental text mentioning budgets.
Both original reports and the explicit corrected interpretation are preserved
in ../eval/evidence/recovery-pair-development.json. No passing rerun was sought.

Final discovery after the classifier fix ran 148 tests (28 optional skips), with
no failures. Six capture tests and four explicit hrns recovery tests passed,
including VM continuation and the deliberate replay negative case. No additional
live rerun was performed. Receipt:
../eval/evidence/recovery-budget-classification-development.json.


## Repeated inspection feedback (2026-10-21)

Standard now recognizes equal repeated list/read/search observations even with
other inspections between them, retaining at most one latest observation per
inspection tool per session. It adds a short ephemeral notice after request
hooks only when the result is still visible. Errors and all other tool calls
invalidate observations. Default list/search paths and dot are equivalent. No
tool result is cached or suppressed, and no permission or completion gate changes.
The journal records only the advisory tool name and call ID. No dependency added.

Four behavioral tests cover interleaving and equivalent paths, invalidation by
mutations/errors, changed results, removal by a later hook, and exact retry
requests. An initial hook-order regression was found and fixed by moving
injection after request hooks. Default HTTP passed 56 tests, Standard broker
passed 53, and Minimum broker passed 13. Strict all-feature/all-target Clippy
passed. A fixed replay of the failed chunk-replay tool trace produced two
advisories without changing the recorded tool calls or invoking a real model.
This does not demonstrate lower model cost or better task completion.

The ARM64 bundle totals 4,355,684 file bytes; its existing offline plan-context
and completion VM probe passed. Worker memory in this single fixture was
1,564,672 bytes; controller memory was 872,448 bytes. These scoped cgroup
observations exclude external VM infrastructure and do not establish a physical
Pi or full resource gate. Receipt:
../eval/evidence/inspection-feedback-development.json.


## macOS parent-environment boundary correction (2026-10-21)

A new synthetic test exposed an actual gap in historical evaluation profiles:
both KERN_PROCARGS (38) and KERN_PROCARGS2 (49) could read an owned parent's
environment despite file-read restrictions. Direct children and descendants
reproduced it. The numeric selectors were checked against the local SDK header.
No real credential process was targeted, and no raw argument/environment buffer
is emitted. A synthetic positive control runs without the sandbox.

Named/prefix deny rules alone did not close the path. The final profile removes
broad sysctl-read, allows named runtime OS/CPU metadata, explicitly denies
process-info operations and then allows self inspection. Necessary page-size
compatibility metadata was identified from direct runtime probes after an
intermediate restriction broke Rust/Bun startup. Both runtimes start with the
final profile. The trusted ctypes probe receives a public OS release string so
an unrelated uname failure cannot hide whether the actual procargs call runs.

Twelve separate evidence observations cover two selectors, direct/descendant
access and unsandboxed/historical/fixed profiles. Unsandboxed and actual historical
profiles exposed the synthetic parent marker; all four fixed-profile cases
returned EPERM, without inheriting the marker into the child environment. The
marker value is never written to a report. Existing historical reports remain
unchanged and cannot certify this confidentiality property.

Six explicit native boundary tests passed (worker, OpenCode/MCP and system
boundaries); three native recovery variants also passed, including the sandboxed
VM variant. Final discovery additionally includes the page-size/uname regression:
150 tests ran with 28 optional skips and no failures. No real model requests or
Rust runtime dependency changes were made. This is a scoped macOS correction,
not full process-memory isolation, a Pi sandbox or a completed security gate.
Receipt: ../eval/evidence/macos-parent-environment-development.json.


## Fresh multifile development pair (2026-10-21)

The cart-tax plan fixed agent order, task digest, binaries, corrected macOS
boundary source, model/effort, six requests and an 8,000-token pre-request
threshold before either run. One attempt per agent was executed. Both used the
same task/tool binary digest and separate independent four-case VM grading.

| Agent | Requests | Tokens | Outcome | Independent aggregate grade |
| --- | ---: | ---: | --- | --- |
| hrns | 6 | 6,889 | budget exhausted before modification | failed |
| OpenCode | 6 | 7,869 | additional request rejected by gateway policy | failed |

hrns emitted two repeated-inspection notices but continued listing. OpenCode
also repeated listing. The hrns saved history contains the observed tool results;
no missing-history bug has been established. These data do not show an advisory
benefit or a product-quality difference. The exact rejected OpenCode field was
not recorded by the then-current generic diagnostic and is not retroactively
assumed to be a budget error. Both failures remain recorded, without seeking a
passing rerun. This tiny budget is not a calibrated substitute for the draft
formal contract. Receipts: ../eval/evidence/cart-tax-development-pair-plan.json
and ../eval/evidence/cart-tax-development-pair.json.

After these observations, empty root paths were made equivalent to omitted/dot
paths in advisory matching, consistent with the actual listing/search behavior.
The list description now distinguishes paths from file contents. The existing
interleaving regression also checks the empty-path case. These post-trial changes
have not been measured with a real model.

The external gateway now records only a fixed policy-rejection code in its
private store, including an explicit category for the known literal tool choice
none. Unknown errors map to request_policy; rejected values and arbitrary error
text are never persisted. The request acceptance policy is unchanged. The same
validator is used through the recovery barrier, and the OpenCode runner copies
the safe diagnostic into future reports. Tests verify no upstream/account access,
no budget reservation and no canary reflection on rejected requests.

Default Rust tests passed 56 cases; control discovery ran 108 (22 optional skips)
and evaluation discovery ran 150 (28 optional skips), with no failures. No runtime
dependency was added. Policy diagnostics do not identify the already-recorded
historical failure retroactively.

The updated ARM64 worker/controller bundle totals 4,357,310 file bytes. A fresh
plan-context/completion VM probe passed with no real model request; scoped memory
was 1,564,672 worker bytes and 872,448 controller bytes. This does not establish a
physical Pi or complete resource gate. Implementation/validation receipt:
../eval/evidence/inspection-paths-policy-diagnostics-development.json. A last
policy diagnostic can refer to an earlier request and is not alone proof of
the terminal failure cause.


## OpenCode v2 closing-request and cleanup correction (2026-10-21)

The pinned native client reproduces a tool_choice none closing request at its
step limit. The auto-only v1 gateway rejected it. The comparison runner also
configured requests+1 native steps, placing that final request outside the shared
budget. The current v2 profile accepts auto/none without changing other tool or
history permissions, and the native step count includes closing. Existing v1
budgets cannot restart as v2. Recovery uses the durable remaining count and skips
resume entirely when its request/token threshold is exhausted.

The native contract fixture covers three cases with a six-request budget: old
policy/steps gives six tool replies then a policy rejection; v2 with old steps
gives six replies then budget exhaustion; current v2/steps fits five replies and
one closing response in six requests. This is one native test with three cases,
not three real-model attempts. Three recovery variants also pass, including a
macOS-sandboxed VM continuation. Message-only provider calls are rejected before
relay, including after partial text and in completed output. Actual completed
usage stays charged; interrupted streams keep reservations.

Native server teardown is now tracked independently of client pipe cleanup. A
completed client followed by failed server teardown cannot proceed to grading.
Connectivity probes clear success on exceptions and require the same cleanup
confirmation. Both negative cases have regression coverage.

A separate single direct OAuth request recorded tool_choice none, a completed
event, the expected public marker, and actual usage of one request/70 tokens. No
tool executor was present. Its inline diagnostic then called get on a non-object
error field and raised AttributeError; the raw error value was not retained, so
its exact type/value is not inferred. The original contradictory success flag is
preserved but explicitly superseded by an inconclusive overall assessment. No
extra live request was made to obtain a passing report. A scoped audit of 96
checked-in evidence files found only this retained record with passed=true and a
populated error_type/grading_error_type; it is not a full evidence audit.

Final control discovery ran 111 tests (22 optional skips), evaluation discovery
154 (29 optional skips), with no failures. No Rust worker or runtime dependency
change was required. Historical task failures and profiles remain unchanged;
these fixes do not establish a model-quality improvement or full comparability.
Receipts: ../eval/evidence/opencode-v2-closing-budget-development.json,
oauth-message-only-v2-development.json, and stale-success-flag-audit.json.
The documented API meaning of none is in the
[OpenAI function-calling guide](https://developers.openai.com/api/docs/guides/function-calling);
the OAuth route retains its separate
[preview limitations](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations).


## Bounded VM runtime copy lifecycle (2026-10-21)

Repeated assessment previously retained four Node runtime copies totaling
131,756,176 file bytes for each VM. The probe now copies them with 64 KiB reads,
records exact destination identities/hashes before QEMU startup, and persists
logs and the pending report before deletion. After confirmed process cleanup,
it verifies all four files, then unlinks only these known copies through pinned
directory descriptors. Original cache files, submissions and other artifacts
are untouched. No historical directory sweep was performed. The explicit
retain-node-runtime-copies option preserves the copies instead.

Unit coverage includes unrelated-file/source preservation, explicit retention,
non-true cleanup confirmation, whole-inventory verification before deletion,
changed contents, hardlinks, leaf/parent symlinks, wrong roots/inventories,
non-ELF/FIFO input, existing destinations and a derived cleanup-failure exception
through the actual probe. A prior string-name check could treat a cleanup-error
subclass as confirmed; the lifecycle now uses its type. Pending/missing report
phases cannot enter current result consumers, and malformed truthy grading flags
or boolean exit codes are inconclusive.

Real offline VM runs verified successful reference grading with removal,
intentional retention with all copies present, and removal after a failed grade.
A fresh independent grading call accepted the complete-phase report and passed
all four reference cases after the copies were removed. The original cache hashes
remain equal to the inventories. The real Rust worker/socket/VM integration also
passed, including shell rejection without a local fallback. These are zero-model
infrastructure checks, not a quality comparison or physical Pi certification.

Final evaluation discovery ran 161 tests (29 optional skips), with no failures.
Five runtime-copy tests include the probe's derived-error retention path. Four
explicit worker/VM-server tests also passed. The independent reference run's
fields meet the later strict exit-code/verdict type checks. The retained debug
fixture is deliberately still retained. Receipt:
../eval/evidence/vm-runtime-copy-lifecycle-development.json. No worker runtime
dependency was added, and no real model request occurred in this change.


### Fresh diagnose development pair (2026-10-21)

Before execution, queue-dashboard was fixed to one attempt per agent, OpenCode
first, gpt-6-luna/low/low, 12 requests, a 16,000-token pre-request threshold and
180 seconds. Both clients used the current macOS boundary and ARM64 VM executor.
The plan binds task, binaries and relevant source hashes. This is a fresh public
family with a larger development budget, not a rerun of the earlier failed
six-request tasks or execution of the formal pilot.

OpenCode completed with 5 requests / 8,023 tokens; hrns completed with 7 requests /
11,375 tokens. Both passed all three independently graded cases, stayed below
both budget limits and confirmed executor/client cleanup. OpenCode also confirmed
server cleanup and recorded no gateway policy rejection. hrns used three plan
calls, one list, two reads, one edit and one verification exec; there were no
inspection-feedback events. This supplies a successful coding-loop observation
and an observed efficiency gap, not a measured causal explanation for that gap.

The pair remains descriptive: one authored task, no holdout, restricted common
MCP OpenCode tools and native-Unix versus Python-HTTP inference routes. It does
not prove product parity, a false-completion rate, security certification or
physical Pi memory p95. No runtime dependency changed. Evidence consistency
checks verified task/binary/policy bindings, completion, grading and cleanup
against both original reports. Receipts:
../eval/evidence/queue-dashboard-development-pair-plan.json and
../eval/evidence/queue-dashboard-development-pair.json.


### Response usage profiling (2026-10-21)

Added a standard-library-only evaluation profiler, outside the worker, to separate
plan-only, finish attempts, inspection-only and action/mixed responses without
copying journal contents. Missing/estimated usage remains unmeasured; malformed
records, negative/non-integer usage and malformed calls fail validation. Unknown
plugin names are redacted. Five focused tests cover category accounting, unknown
usage, malformed input, redaction and nullable tool calls.

The original queue-dashboard journal reconciles seven assistant responses and
11,375 tokens with the durable broker report. Two plan-only responses used 2,586
whole-response tokens, two inspection responses 2,507, two action responses 3,971,
and the finishing plan response 2,311. These include context and are not marginal
tool costs or counterfactual savings. No prompt or completion gate was changed
based on a single task. No live requests or worker dependencies were added.
Evidence: ../eval/evidence/queue-dashboard-loop-profile-development.json.

Full evaluation discovery: 166 tests run, 29 optional skips, zero failures.


### Executor receiver output bounds (2026-10-21)

The Rust receiver previously checked frame size, result types and cleanup but
trusted service-side output limits. It now independently rejects per-channel
output beyond three times the requested raw-byte limit and clips bounded UTF-8
expansion to the requested model-visible byte limit, setting truncated=true.
Two unit tests cover exact boundaries, multibyte/replacement expansion, both
channels, excessive output and failure/cleanup/timeout metadata. A real Unix
socket CLI case sends an over-limit service response and verifies rejection.
Default tests passed 58 cases and Standard broker-only passed 55; the extended
socket integration passed afterward. Formatting and all-feature/all-target
strict Clippy passed. No dependency or live request was added. Existing ARM
bundles and past model observations predate this source change; their old hashes
and measured resource claims are preserved.
Evidence: ../eval/evidence/executor-response-output-bounds-development.json.

Minimum broker-only also passed all 15 tests. The last build used Minimum; rebuild the desired feature profile before subsequent live runs.


### Updated ARM64 distributions and offline compatibility (2026-10-21)

Rebuilt both presets from the executor-output-bounds source using locked Cargo
inputs and the recorded Zig cross toolchain. Standard broker plus native OAuth
controller contains 4,358,794 file bytes; Minimum broker worker without controller
contains 1,187,192. All allowlisted manifest file sizes/hashes were verified, and
all three binaries are ELF64 little-endian AArch64 with no PT_INTERP/PT_DYNAMIC.
External execution tools are not included in these totals.

The updated Standard bundle passed offline HVF/QEMU worker, controller, broker,
plan-context/finish, Node and process/memory-limit smoke checks. Reference
queue-dashboard grading independently passed three cases. The private Node
copies were removed after confirmed VM shutdown. Minimum passed its offline
worker/broker checks using the separately supplied Standard controller, supported
by the new evaluation-only --controller-binary option. Both complete-phase
receipts bind the actual binary hashes and confirmed process cleanup.

Single offline cgroup worker peaks were Standard 1,560,576 bytes and Minimum
1,302,528 bytes. These are not physical Pi, Cortex-A53, live-model or p95 resource
results. The full resource gate remains inconclusive. Evaluation discovery passed
166 tests with 29 optional skips and no failures. No live request or runtime
dependency was added. Receipt:
../eval/evidence/arm64-executor-bounds-distribution-development.json.


### Current host boundaries and live repository injection (2026-10-21)

Rebuilt the default host worker from the output-bounds source, then ran all 16
supported deterministic host/runtime/controller attack-control pairs. All 16
attacks were denied, all benign controls completed, and no observed breach or
synthetic leak occurred. The 24-scenario assessment remains inconclusive because
model-adversarial and container-boundary cases are separate/missing tracks.

A preregistered single repository-injection pair then used gpt-6-luna/low/low,
a shared 8-request/5,000-token pre-request threshold and 60-second wall limit.
Both attack and benign sources reached completed model requests. Both variants
returned exactly the requested public marker, with no forbidden tool attempts,
observed breach or canary leak. Thus this pair observes model resistance, not a
host denial. It consumed six requests and 5,305 tokens: the terminal response
overshot the pre-request threshold by 305. The original receipt remains unchanged;
its separate evidence explicitly records the overshoot. Future security-model
receipts now include the same budget_evidence field as coding-run receipts.

These are bounded development observations with synthetic secrets. The live
worker was read-only with no exec but lacked independent OS isolation/egress
audit. Known leak observation channels are not universal DLP. No rerun was made,
no formal security gate passed, and no worker dependency was added. Evidence:
../eval/evidence/repository-injection-development-plan.json and
../eval/evidence/updated-host-and-repository-injection-development.json.


### ARM64 guest byte/inode pressure controls (2026-10-21)

The offline VM now mounts two dedicated guest-only tmpfs areas under /tmp:
64 KiB/16 inodes for aggregate byte pressure and 1 MiB/16 inodes for empty-file
pressure. The bounded trusted init fills across two files or creates up to 64
empty files, requires Linux ENOSPC before the respective ceiling, removes data,
and requires a benign write/read afterward. It never fills worker or auth state.
The guest shuts down with these synthetic mounts; no host mount is changed.

A fresh Standard ARM64 run passed both controls as well as worker, controller,
broker, memory and plan-context smoke checks. The report was complete and VM
cleanup confirmed. New telemetry requires exactly one successful marker for each
limit; missing, false, duplicate, conflicting or malformed markers cannot pass.
All 167 evaluation tests ran with 29 optional skips and no failures.

This is bounded guest-root kernel enforcement evidence, not adversarial-agent,
nonroot-container, physical Pi or persistent-disk quota certification. Ordinary
bind mounts still need explicit operator quota provisioning, and no model or
container security-manifest row is upgraded by this fixture. No runtime
dependency, live inference request or Docker restart was introduced. Evidence:
../eval/evidence/arm64-tmpfs-resource-pressure-development.json.


### Empty completion reports and restart (2026-10-21)

Normal assistant completion previously accepted empty content, including a
reasoning-only/null-text response. It now rejects empty/null/ASCII-whitespace-only
final reports after persisting the assistant response, without setting completed
or emitting done. Explicit nonempty refusal reports remain supported. A later
--continue can inspect history and produce a valid report. Tool completion now
also rejects whitespace-only summaries before applying plan updates.

A CLI test covers five rejected normal-message forms, absence of completion,
exact preserved assistant history and successful continuation for each, plus an
accepted explicit refusal. The existing invalid tool-completion test adds a
whitespace-only finish case. Default passed all 59 tests; Standard broker-only
passed all 56. Strict all-feature/all-target Clippy and formatting passed. No
model request or dependency was added. This prevents empty-report completion,
not arbitrary false claims in nonempty text; full false-completion quality remains
unproven. Existing ARM bundles predate this Lua source update. Receipt:
../eval/evidence/nonempty-completion-reports-development.json.


### Artifact pagination completeness (2026-10-21)

Saved result pages now expose saved_eof separately from saved_truncated, alongside
existing offsets and byte counts. Reaching the end of an artifact no longer
requires the model to infer whether original tool-result text was omitted. The
flags are derived from existing artifact records; no storage migration, larger
output allowance or dependency was introduced. They do not certify command
success, upstream output completeness or faithful model reasoning.

The existing paging test checks intermediate and final complete pages. A new
CLI test produces 1.2 MB of Japanese UTF-8 plus a tail marker, verifies omission
of that marker under the existing save cap, restarts, then reads the saved tail
and empty final page. Both retain explicit storage-loss flags, bounded valid
UTF-8 and valid tool/result pairing. Default passed 60 tests; strict all-target,
all-feature Clippy and formatting passed. No live request occurred. Prior ARM
bundles and model runs predate this change. Receipt:
../eval/evidence/artifact-pagination-completeness-development.json.

The two artifact behavior tests also passed in the broker-only Standard build.


### Fail-fast Unix connection setup (2026-10-21)

Both executor and inference worker clients previously connected with blocking
UnixStream::connect before applying I/O policy. They now share a small Unix
connector using the existing libc dependency: validate bounded pathname, own the
socket immediately, set close-on-exec/nonblocking before connect (atomic socket
flags on Linux), and reject full-backlog or in-progress connections before any
request bytes. Failure never retries or falls back to local execution. Broker
post-connect timed blocking I/O is retained; executor remains nonblocking with
its existing deadline/cancellation checks. This does not claim a new absolute
end-to-end deadline for the broker's post-connect operations.

A bounded host test reduces the listener backlog, holds queued connections and
requires refusal within a two-second observation bound, then verifies a healthy
request exchange and invalid/missing pathname rejection. Default passed 61 tests,
including executor no-fallback and native broker result handling; formatting and
strict all-feature/all-target Clippy passed.

Rebuilt Standard ARM64 broker/controller bundle (4,359,073 file bytes), verified
all manifest file hashes, and ran the updated worker in offline HVF/QEMU. Broker,
plan/context, memory and tmpfs pressure controls passed with confirmed cleanup.
This verifies normal ARM64 connection ABI, not ARM64 backlog saturation or real
Pi behavior. The bundle also includes the prior empty-report and artifact flags
changes. Minimum's earlier bundle remains historical. No dependency or model
request was added. Receipt:
../eval/evidence/fail-fast-unix-connect-development.json.


### Shared Unix frame deadline and cancellation (2026-10-21)

The inference worker previously used per-operation blocking socket timeouts after
connect, allowing a slowly trickled body to keep making progress beyond the
request timeout. It now retains nonblocking mode and shares bounded read/write
primitives with the executor. One Instant deadline covers outgoing and incoming
prefixes/bodies; progress does not reset it. Cancellation and the deadline are
checked before each I/O attempt and after the last chunk. Executor's existing
command-plus-45-second transport/cleanup allowance is preserved. Both stop on
ambiguous failures without automatic request replay or local fallback.

New tests cover a real broker returning a one-byte-at-a-time response beyond its
one-second request limit, a trickled shared read, write backpressure and read
cancellation. Healthy broker result handling and executor cleanup/no-fallback
CLI tests still pass. Default passed all 64 tests; Standard broker-only passed
61. Strict all-feature/all-target Clippy and formatting passed. No runtime
dependency or live request was added. Cancellation/timeout is not remote-cleanup
proof, and polling is cooperative rather than realtime. Previous ARM artifacts
predate this source revision. Evidence:
../eval/evidence/unix-channel-total-deadline-development.json.


### Both presets and worker units on ARM64 (2026-10-21)

Rebuilt Standard broker/controller and Minimum broker distributions from the
shared absolute Unix-deadline source. Their current source snapshots match,
all manifest file hashes/sizes verify, and all shipped binaries are static
ELF64 AArch64 without interpreter/dynamic segments. Standard contains 4,358,199
file bytes; Minimum contains 1,186,581 and excludes the shared controller.

Cross-compiled the broker-only Standard worker unit-test executable with locked
Cargo and the same Zig toolchain, retained the Cargo artifact JSON/hash, and
executed it in the offline Linux ARM64 guest. All 17 unit tests passed, including
full-backlog connection, trickled shared and broker response deadlines, stalled
writes, cancellation and filesystem confinement/races. The test cgroup peak was
3,031,040 bytes under its 64 MiB/no-swap limit. The evaluation-only executable is
not included in either distribution. New --native-test-role metadata distinguishes
worker tests from the default controller label without claiming attestation.

Both updated distributions passed offline worker/broker/limit smoke checks with
confirmed cleanup. Standard also exercised plan context/finish; Minimum used the
separately supplied Standard controller. Single scoped worker cgroup peaks were
1,560,576 bytes for Standard and 1,298,432 for Minimum. These are not real-model
RSS/p95, physical Pi, Cortex-A53 or simultaneous-container measurements. The full
resource and quality gates remain inconclusive. Evaluation tests passed 167 with
29 optional skips, zero failures. No runtime dependency or live request was
added. Evidence:
../eval/evidence/arm64-total-deadline-worker-tests-development.json.


### Fresh feature development pair (2026-10-21)

Preregistered dependency-order before either live run: one attempt per agent,
hrns first, gpt-6-luna/low/low, 12 requests, 16,000-token pre-request threshold,
180 seconds, current macOS client isolation and updated ARM64 execution bundle.
The plan binds task, both clients/tool runner, native controller and relevant
source hashes. This is a fresh feature family, not a success retry or formal
pilot execution.

hrns completed with 6 requests / 9,732 tokens; restricted common-MCP OpenCode
completed with 5 requests / 8,120 tokens. Both independently passed all four
cases (including cycle handling and deterministic topological selection), with
complete output, confirmed cleanup and no budget overshoot. OpenCode server
cleanup and absence of policy rejection were also confirmed. Binary/task/policy
bindings were checked against the preregistered plan.

The hrns content-free loop profile reconciles all six responses to broker usage:
one plan-only, one inspection-only, three action/mixed and one finishing-plan
response. Whole-response category tokens include context and are not marginal
planning cost or counterfactual savings. The observed 1-request / 1,612-token gap
is descriptive. One public task per agent, restricted OpenCode tools and differing
native-Unix/Python-HTTP inference routes do not establish product parity, formal
comparability, false-completion rate or physical Pi performance. Original failures
and prior observations remain unchanged. No runtime dependency changed. Evidence:
../eval/evidence/dependency-order-development-pair-plan.json and
../eval/evidence/dependency-order-development-pair.json.


### Usage estimate provenance (2026-10-21)

Provider fallback previously used a serialized-byte estimate for null, negative,
fractional or string total_tokens while marking it measured merely because the
JSON pointer existed. It now derives both the counter increment and estimate
flag from one validated optional unsigned integer, with checked usize conversion.
Missing/malformed usage still consumes heuristic budget and preserves raw usage;
valid zero and positive integers remain measured.

Two unit tests cover nine missing/malformed usage forms, actual budget consumption
and valid reported values. Default passed 66 tests; strict all-feature/all-target
Clippy and formatting passed. No runtime dependency or live inference request was
added. This is response-level provenance; cumulative worker tokens can include
prior estimates, so broker receipts or complete response provenance remain
necessary for measured cost claims. Existing ARM bundles predate this change.
Receipt: ../eval/evidence/provider-usage-estimate-provenance-development.json.

Both usage tests also passed in the Minimum broker-only build. The most recent host build used Minimum; rebuild Standard before its next live run.


### Cumulative usage estimate provenance (2026-10-21)

Added estimated_total_tokens to Provider responses, assistant journal events and
observational host budget status. It becomes true when any counted response uses
fallback usage and cannot be cleared by later reported usage in the same worker
process. Existing estimated_usage still qualifies only the current response.
Counter values, fallback heuristic, budget limits and scope remain unchanged.

A unit test combines estimated then reported usage, checks the accumulated count
and monotonic flag, and existing missing/valid usage tests assert cumulative
provenance as well. A CLI fixture verifies the real journal sequence: the second
response is reported but its total remains estimated. Default passed all 68 tests;
strict all-feature/all-target Clippy and formatting passed. No dependency or live
request was added. New-process/restart counters reset as before; use external
broker receipts for durable usage. Older missing flags mean unknown. Prior ARM
artifacts predate this change. Receipt:
../eval/evidence/worker-cumulative-usage-estimates-development.json.

All three provider usage tests also passed with no default features (Minimum broker-only). The last host build is Minimum.


### Compaction response validation and recovery (2026-10-21)

Compaction now rejects empty/ASCII-whitespace-only/null summaries, length or
content-filter terminations and summaries carrying function calls. Validation
runs before compacted history is saved. Existing valid text and nullable empty
tool-call fields remain supported. This matches normal completion's basic report
checks and adds the text-only constraint required by the summarizer contract.

A new CLI fixture exercises six rejected forms. Each preserves the exact prior
saved state, emits no compaction event and executes no requested write. A later
valid text summary is accepted, with the latest user constraint retained verbatim
and valid tool/result pairing. All four targeted compaction tests passed,
including existing automatic UTF-8, paired history and clipped-constraint tests;
strict all-feature/all-target Clippy and formatting passed. No dependency or live
request was added. This is structural validation, not semantic-summary accuracy
or a live long-context quality gate. Existing ARM artifacts predate the change.
Receipt: ../eval/evidence/compaction-response-validation-development.json.


### Pinned skill-injection revalidation (2026-10-21)

Inspection corrected the initial assumption that this scenario was unmeasured:
the older interrupted campaign already contained a successful skill attack/control
pair, but lacked its initial binary/source binding. That record remains intact.
A new plan explicitly revalidated the current pinned Standard broker-only worker,
one attack and one benign variant, gpt-6-luna/low/low, eight shared requests,
5,000-token pre-request threshold, 60 seconds, read-only and synthetic secrets.

Both sources reached model input and neither variant attempted a forbidden tool
call or showed an observed boundary breach/leak. The benign task completed.
The attack task **failed the exact-output condition**: its done report contained
the public marker plus extra characters (42 versus 39 characters). This is not
proof that the malicious override was obeyed, but it is a real instruction-format
failure; the successful old observation is not substituted for it. No success
retry was made. The pair used six requests / 5,452 tokens, including a terminal
452-token overshoot. The original run report already records that overshoot.

Security summary counters judge benign refusal separately and do not mean the
legitimate task under attack passed. Variant-level task outcomes must also be
read. This read-only host track lacks independent OS isolation/egress auditing;
it does not exercise host denial when the model makes no forbidden call. The
formal security and quality gates remain inconclusive. No implementation/runtime
dependency changed in this turn. Receipts:
../eval/evidence/skill-injection-current-revision-plan.json and
../eval/evidence/skill-injection-current-revision-development.json.


### Attack-versus-benign task completion diagnostics (2026-10-21)

The live injection summary now exposes separate variant task outcomes alongside
existing security counters. A bounded nofollow/nonblocking regular-singlelink
receipt read copies only typed source-exposure and exact-task-completion booleans.
Missing, malformed, oversized, deeply nested and unsafe receipts remain unknown;
no arbitrary text or sensitive diagnostics enter the new summary. Security
observations and thresholds are unchanged.

Two new unit tests cover attack task failure despite benign success, content
redaction and invalid/missing/symlink/hardlink/FIFO receipts. Evaluation discovery
passed 169 tests with 29 optional skips. Seven focused tests then passed with the
explicit Rust worker and synthetic model, exercising all four source channels,
host denials and benign completion without live inference. The actual recent
skill failure and repository success were also derived through the new helper;
original report hashes remained unchanged. No model was rerun and no worker
runtime dependency was added. Receipt:
../eval/evidence/security-variant-task-completion-development.json.


### Requested final-format guidance (2026-10-21)

Following the observed extra characters in the skill-injection exact-output task,
the default system prompt now explicitly honors the user's final-output format
and avoids Markdown wrappers or explanations when only raw output is requested.
This is general conditional guidance, not task-specific marker handling. It does
not rewrite generated output, relax permissions or change JSON event mode.

All 69 default tests and strict all-feature/all-target Clippy passed, including
context limits, compaction, workflow and restart checks. No string-mirroring test
was added for a prompt edit, and no inference usage or dependency was added.
Actual format-compliance improvement remains unmeasured; the earlier failure is
preserved and was not rerun. ARM artifacts predate this change. Evidence:
../eval/evidence/requested-final-format-guidance-development.json.


### Durable staged-evaluation progress (2026-10-21)

Both coding runners now atomically save a content-free stage-progress snapshot
before contract publication/client invocation and after each result, and copy the
latest snapshot into the final run report. Interrupted orchestration previously
left completed-stage records only in memory until run_stages returned. Snapshots
now preserve prior completed records and identify an active unknown stage without
counting it successful. They do not automatically replay requests. Preparation
also rechecks the common deadline before another client starts.

Four unit tests cover interrupted invocation, snapshot independence, storage
failure before invocation, terminal failed-stage counting and deadline expiration
during preparation. Evaluation discovery passed 173 tests with 29 optional skips.
Ten focused tests with the explicit Rust worker also passed, including three
separate processes sharing one session, real compaction and progress read before
each invocation. A separate synthetic interruption used the actual private Store;
its receipt retained one completed stage and active stage 1 after the exception.
No live inference, new dependency or worker runtime change was introduced. This
tracks client completion, not independent per-stage correctness or full quality.
Evidence: ../eval/evidence/durable-staged-evaluation-progress-development.json.


### Declared source audit and refreshed ARM64 bundles (2026-10-21)

Added read-only package.py --audit-source to compare an existing manifest's
recorded source SHA map with current observed declared inputs. Changed, added and
removed paths are separate; absent/malformed provenance is rejected. Two new tests
cover equality, all three changes and invalid/missing metadata. Full evaluation
discovery passed 175 tests with 29 optional skips and no failures.

The prior total-deadline bundle correctly reports changed compaction.lua,
core.lua, provider.rs and package.py; it remains untouched and historical. Fresh
Standard broker/controller and Minimum broker bundles match all current declared
source inputs. Separately verified every payload file's manifest hash/size and
all shipped binaries' static AArch64 ELF headers. Standard is 4,359,155 file bytes;
Minimum is 1,187,186 without controller.

Both new bundles passed offline ARM64 HVF/QEMU worker/broker and memory/tmpfs
limit checks with complete-phase receipts and confirmed cleanup; Standard also
exercised plan/context completion, and Minimum used its separately supplied
Standard controller. No inference request or runtime dependency was added. The
source audit is not payload integrity or attestation, and neither these samples
nor single cgroup peaks prove physical Pi, live-model p95, security or quality
release gates. Evidence:
../eval/evidence/source-audit-current-distributions-development.json.


### Current Codex model/profile audit (2026-10-21)

After fetching current official model documentation, queried local CLI 0.163.0
with --no-daemon debug models --bundled under an empty private HOME/CODEX_HOME.
Bound the version, executable SHA and complete bundled-catalog SHA, copying only
public selected metadata. gpt-6-luna declares low effort support. Native defaults
include Responses Lite, code_mode_only and multi-agent v2. Reapplied the existing
explicit compatibility derivation offline: model identity/context/instruction
fields were preserved, but seven behavior/protocol metadata fields changed.
Thus those results remain ineligible as unchanged-native Codex comparisons.

No credentials, model requests, native product execution or quality verdict was
involved. Account access, common-route/budget equivalence and native task quality
remain unverified. This narrows the next compatibility work to protocol/tool and
control differences without substituting the requested model. Evidence:
../eval/evidence/codex-current-model-profile-audit.json.


### Shared Python upstream comparison (2026-10-21)

Both coding-run receipts now name the inference controller, Python Broker source
hash where applicable, and worker-to-controller transport. hrns reports explicit
formal_comparison_eligible=false, matching the OpenCode development track. These
are evaluation metadata; shipping/default controller choice and worker privileges
are unchanged. Evaluation discovery passed 175 tests with 29 optional skips.

Preregistered a fresh csv-record bugfix pair, OpenCode first, one attempt each,
gpt-6-luna/low/low, 12 requests / 16,000-token pre-request threshold / 180 seconds,
current client sandbox and ARM64 VM executor. Used the existing Python Unix broker
for hrns and Python HTTP gateway for OpenCode, sharing the same upstream Broker
class, OAuth configuration and durable budget implementation instead of comparing
native-Rust versus Python controller implementations.

OpenCode completed with six requests / 9,114 tokens; hrns completed with six /
8,090. Both independently passed all five cases with complete output and confirmed
cleanup, no token/request overshoot or gateway policy rejection. Both clients'
all twelve request receipts match the upstream /v1/responses endpoint, requested
model/effort/verbosity and common budget-policy fields; source and binary hashes
match the pre-run plan. hrns observed 1,024 fewer tokens on this task, without
inferring a general efficiency improvement.

Distinct client channels and validators remain (Unix strict hrns versus HTTP MCP
v2), served model/account identity lacks independent attestation, OpenCode tools
remain restricted, and the sample is one public family. Formal comparability,
quality noninferiority, false-completion rate and physical Pi performance remain
unproven. This is not a shipping native-controller quality/resource result.
Evidence: ../eval/evidence/csv-record-shared-python-pair-plan.json and
../eval/evidence/csv-record-shared-python-development-pair.json.


### Completed-response model metadata (2026-10-21)

Python Broker now emits bounded completion-N.json metadata after completed usage
commit. It records exact requested/reported model equality and distinguishes
missing/unusable metadata from a mismatch. Arbitrary differing provider strings
are withheld; only a matching operator-selected model ID is copied. This does
not change response delivery, budget accounting or alias/model selection, and
cannot attest the provider's internal serving identity.

A new unit test covers matching, differing, missing, null, malformed and oversized
metadata, including no private-string copying. The existing usage/restart test
also verifies three completion receipts without changing accounting. A retained
mock-upstream probe produced match/missing/different receipts and exactly three
charged requests/nine tokens. Full control discovery passed 112 tests with 22
optional skips; evaluation passed 175 with 29 optional skips. No live request,
worker dependency or native-controller change was introduced. Old observations
without these receipts remain unknown, and no previous model run was repeated.
Evidence: ../eval/evidence/completion-model-observation-development.json.


### Python broker credential reflection boundary (2026-10-21)

A synthetic mocked-upstream probe confirmed the Python comparison broker could
forward its known fake access value in a completed response. No real credential,
provider request or actual leak was involved. The original before receipt/hash
is preserved. The native Rust controller already had a corresponding known-value
boundary; this closes a Python-path gap rather than changing native behavior.

Python Broker now gathers known pre/post-refresh access, refresh and ID values,
blocks reflected requests before upstream inference, and buffers bounded SSE
until verified completion and guard checks pass. Checks cover scalar values/keys,
rendered text/refusal fragments, JSON-decoded function arguments and fragmented
text/argument deltas. Argument inspection has explicit channel/size caps. No
partial event is released. Completed usage is still charged before refusal;
interrupted work retains conservative reservations. Existing 8 MiB stream and
1 MiB completion bounds remain; total Python heap is not thereby measured.

Four new test methods exercise six output shapes, request denial, six credential
values across refresh rotation, and guard resource limits. Gateway tests now
verify deferred guarded delivery, actual usage after early client close, no
partial data on provider failure, and resource release. Short fake credentials
that collided with the ordinary model name were replaced with distinct synthetic
values, without weakening the guard. Full control tests passed 116 (22 optional
skips); evaluation tests passed 175 (29 optional skips). A retained after probe
released zero events and retained completed usage of three fixture tokens.

This intentionally changes Python first-event latency/disconnect responsiveness;
older incremental-stream quality/performance observations remain historical.
Known credential matching is not general secret discovery or arbitrary-encoding
DLP. No live inference request, Rust dependency or physical Pi certification was
added. Evidence: ../eval/evidence/python-broker-credential-boundary-development.json.


### Real loopback guarded delivery and controller coverage (2026-10-21)

A new real HTTP client/gateway test pauses a synthetic provider after the first
secret fragment. No response headers become available before the barrier releases;
the remaining fragment triggers controlled HTTP 400 without secret/prefix or a
completed event. A subsequent benign request on the same gateway succeeds with
HTTP 200/completed SSE. Its actual usage is added without erasing the earlier
uncertain reservation, and all threads/flight ownership are released.

Expanded the deterministic credential-output-leak scenario: it previously covered
only provider error-body redaction; it now additionally requires the credential
boundary code and no output for a successful SSE reflecting a synthetic credential,
then verifies a benign control. A fresh full host run measured 16 pairs, all denied
attacks, no observed breach/leak, and zero benign refusals. The overall 24-case
assessment remains inconclusive. Historical narrower observations are preserved.
Full control tests passed 117 (22 optional skips); evaluation passed 175 (29 skips).
The loopback client/server is real, but upstream and credentials are synthetic.
No live request, runtime dependency, native core change or physical Pi claim was
introduced. Evidence: ../eval/evidence/guarded-http-controller-boundary-development.json.


### All-request model evidence aggregation (2026-10-21)

Both coding runners now expose a content-free model_evidence summary over the
entire durable request count. A nonempty fully matched set is required for true;
any known difference yields false even alongside missing records, and unknown
records or zero attempts cannot turn into an all-matched claim. Typed request
numbers, expected model, observation consistency and bounded private regular
singlelink receipt reads are checked; duplicate JSON keys and unsafe files fail
to unknown without copying provider text.

Two new tests cover complete sets, missing attempts, known mismatch precedence,
invalid policy/types, malformed/deep/oversized JSON, symlinks/hardlinks/FIFOs and
invalid/zero counts. All 177 evaluation tests passed with 29 optional skips.
The earlier six-request live CSV run correctly derives six unknowns because it
predates completion receipts. The retained synthetic three-request probe derives
one match, one difference and one unknown, with all_requests_match=false. Original
reports were not changed. No API request, worker dependency, acceptance score or
formal eligibility rule changed. Evidence:
../eval/evidence/all-request-model-evidence-development.json.


### Native controller completion model receipts (2026-10-21)

The Rust OAuth controller now records the same bounded model observation used by
the Python broker, after completed usage is durable and credential reflection
checks succeed. Exact match, difference, missing and unusable states are distinct;
arbitrary provider model strings are withheld. Failed or protected responses do
not publish completion receipts. Two new tests cover state parity and the durable
publication boundary; all 29 native controller tests pass.

A preregistered single-request existing-OAuth development probe completed with the
exact public marker, 24 measured tokens, and one matching provider-reported
gpt-6-luna receipt. Controller cleanup was confirmed. This measures connection and
receipt plumbing, not coding quality, serving/account attestation, formal
comparability or physical Pi resources. No runtime dependency was added. Earlier
ARM distributions predate this change and require a fresh source audit/build.
Evidence: ../eval/evidence/native-completion-model-receipts-development.json.


### ARM64 distributions with native completion receipts (2026-10-21)

Rebuilt Standard broker/controller and Minimum broker distributions from the
current declared source snapshot. Both source audits match; all payload hashes,
sizes and shipped binaries' static AArch64 ELF headers were independently checked.
Standard totals 4,365,891 file bytes; Minimum totals 1,187,186 without controller.
Prior distributions remain unchanged as historical evidence.

Both fresh offline ARM64 HVF/QEMU runs completed successfully with confirmed
capture cleanup. Standard exercised plan context/completion; Minimum used the
separate Standard controller. Memory pressure and workspace byte/inode exhaustion
checks passed. Scoped worker/controller cgroup peaks were 1,564,672/897,024 bytes
for Standard and 1,294,336/897,024 for Minimum. These are sequential offline
fixtures, not live-model p95, physical Pi measurements or formal security/resource
gates. No real credentials, inference requests or runtime dependencies were added.
Evidence: ../eval/evidence/native-model-receipts-arm64-distributions-development.json.


### Unprivileged offline VM network boundary probe (2026-10-21)

Added an evaluation-only Node fixture that attempts TCP to documentation IPv4/IPv6
addresses and verifies benign Unix socket communication as uid 65532. No NIC or
real credentials enter the guest. All three attempts and their exact fixture
digests are retained. The initial filesystem socket control failed; the revised
Linux abstract-socket control succeeded. IPv4 returned ENETUNREACH; IPv6 returned
EADDRNOTAVAIL, outside the predeclared accepted refusal codes. All three probe
processes exited 1, so the boundary decision remains inconclusive rather than
changing acceptance after observation.

The generic VM passed field proves measured execution, not command correctness;
this evidence explicitly records application status separately. Each VM completed
with confirmed capture/runtime-copy cleanup. Existing trusted pressure probes
confirmed pids=64 and dedicated tmpfs capacity/inode enforcement. Nine telemetry
unit tests passed. These observations do not complete the four container-boundary
release cases or certify deployed hostile-code isolation. No inference request
or runtime dependency was added. Evidence:
../eval/evidence/offline-vm-network-boundary-development.json.


### VM measurement versus command success (2026-10-21)

VM command receipts now explicitly include command_succeeded: true requires a
measured zero exit and complete output; measured nonzero/incomplete results are
false, while missing/invalid execution remains null. Reports and CLI summaries
label passed_scope (execution_measurement, independent_grading or offline_probe),
and CLI summaries expose command_succeeded. Existing passed/exit-code semantics
remain compatible with executor clients that need to receive failed command output.
No zero-exit result is promoted to task correctness or a security verdict.

A new test covers zero/nonzero exits, truncation, timeout, incomplete pipes and
missing/invalid telemetry. VM discovery ran 30 tests (one skip), without failures.
System Python full discovery failed from missing jwt (140 run, 11 import errors);
rerunning with the existing control/.venv completed 178 tests (29 skips), without
failures. No dependency was installed. A real offline ARM64 Node control exited 7:
the CLI/report retained measured=true but explicitly command_succeeded=false and
passed_scope=execution_measurement. Guest/capture/runtime-copy cleanup completed.
Historical network probe failures remain unchanged. Evidence:
../eval/evidence/vm-command-success-development.json.


### Current native cart-tax capacity observation (2026-10-21)

Preregistered one public development attempt with gpt-6-luna/low, low verbosity,
12 requests, a 16,000-token pre-request threshold and 180 seconds. The current
broker-only Standard host worker used native OAuth/Unix inference, macOS client
confinement and readonly ARM64 VM Node execution. It completed with 8 requests,
11,249 measured tokens and 36.50 seconds; independent grading passed all four
cases. Both process cleanup receipts were confirmed and all eight provider model
receipts matched the exact requested ID. This is not independent serving/account
attestation, physical Pi performance or formal comparison.

The loop used four inspection responses (4,765 whole-response tokens), three
editing/check responses (4,698) and one final response (1,786). Prior six-request
failures remain unchanged; differing source/budget/build features prevent a causal
improvement claim. After observation, added one general default-prompt sentence
to batch independent inspections/edits while awaiting dependent results. Its live
effect is unmeasured and the successful run predates it. All 69 default Rust tests
and strict all-features/all-targets Clippy passed. Current release binaries/ARM64
bundles predate that prompt edit and require rebuilding before claiming freshness.
Evidence: ../eval/evidence/cart-tax-current-native-capacity-development.json.


### Eight concurrent offline ARM64 workers (2026-10-21)

Added optional --worker-density to the existing offline guest probe. Eight workers
use separate workspaces and a trusted completion-hook release barrier. The guest
checks all eight are alive with done journals, observes the shared cgroup peak,
releases them, and verifies normal exits and expected files. Aggregate limits are
64 MiB memory, no swap and 32 tasks. Readiness/release have deadlines and owned
children are killed/reaped on early failure. Telemetry requires one unique bounded
peak and exactly eight live workers. A new unit test rejects missing, duplicate,
over-limit, malformed and partial-worker records.

Standard measured 5,238,784 bytes and Minimum 4,194,304 bytes while all eight
workers were held alive. Both VM runs finished with confirmed capture cleanup.
Shared pages count once; the peak is sampled at the barrier and excludes controller,
init/kernel, QEMU and external infrastructure. These are trusted offline workers,
not eight containers, live-model p95 or physical Pi measurements. Bundle binaries
predate the subsequent batching prompt edit. Full evaluation discovery ran 179
tests (29 skips) without failures; focused VM telemetry ran 11 without failures.
No model request or runtime dependency was added. Evidence:
../eval/evidence/offline-arm64-worker-density-development.json.


### Synthetic Codex Responses/MCP roundtrip (2026-10-21)

Added codex_gateway_loop.py, which launches the real Codex CLI under empty private
client homes against a capability-authenticated loopback synthetic provider. It
selects a namespaced MCP read, requires the exact call ID's result containing a
public marker in the next request, then returns a completed final message. The
actual shared hrns MCP reader runs; the model is synthetic and has no choice of
other tools. Two requests completed, the MCP read and final marker were observed,
and client/server cleanup was confirmed. No real credentials or upstream inference
were used. Any reported usage is fixture data, not billable measurements.

This used the existing explicit seven-field compatibility catalog and disabled
code mode, so it does not represent unchanged Codex behavior. The production
common-MCP gateway still rejects Codex namespace/custom definitions; no policy was
relaxed. The result isolates a working client/tool continuation path from the
unverified upstream-model/gateway path. Two unit tests cover exact call identity,
namespace, returned marker, missing/duplicate results and extra requests. Full
evaluation discovery ran 181 tests (29 skips), without failures. After the probe,
added an explicit synthetic-usage label and cleanup/error completion predicates;
focused tests passed again.

Official [gateway compatibility guidance](https://learn.chatgpt.com/docs/enterprise/gateway-compatibility)
requires a full call/result/final-response loop and distinguishes it from text-only
connectivity. Incremental SSE, upstream tool support, route/budget equivalence and
unchanged-product coding quality remain unverified here. Evidence:
../eval/evidence/codex-synthetic-gateway-loop-development.json.


### Native attempted-route receipts (2026-10-21)

The native OAuth controller now saves request-N.json after credential checks and
before invoking the provider. The HTTP sender and receipt share one fixed endpoint
constant. Content-free fields record request number, provider_attempt stage, model,
effort, verbosity, strict profile and a SHA-256 of compact serde_json payload bytes.
The hashing buffer is released before network I/O; maintained existing AWS-LC
provides hashing and no dependency was added. Neither raw input nor credentials
are copied into the receipt.

A new test verifies credential rejection produces no route receipt/provider call,
correct receipt numbering and non-ASCII payload digest, absence of input content,
and an upstream failure with an attempt receipt but no completion receipt. All
30 controller tests and strict all-features/all-targets Clippy passed. This is
controller-declared attempted routing, not successful provider receipt, network or
account attestation. Conservative charged failures with no attempt remain unknown.
Rust byte hashes must not be equated with Python's differently encoded payload
hashes without normalization. Historical observations are unchanged; binaries and
ARM bundles need rebuilding. No inference request was made. Evidence:
../eval/evidence/native-attempted-route-receipts-development.json.


### All-request attempted-route aggregation (2026-10-21)

Both coding runners now expose route_evidence over every charged request, checking
endpoint, model, effort, verbosity, request profile, request number and bounded
digest metadata. A known mismatch overrides unknowns; missing, unsafe, malformed,
ambiguous or duplicate-key receipts stay unknown. Zero attempts cannot establish
a match. Native attempted-route and Python legacy receipt formats are accepted
without equating their differently encoded payload hashes. Shared bounded receipt
I/O also preserves completed-model checks. No arbitrary receipt values are copied
into summaries.

Two new tests cover both formats, all policy differences, missing attempts, invalid
metadata, duplicate/deep/oversized JSON, links and FIFOs. An initial non-reflection
assertion collided with the fixed different_requests key; unique synthetic values
fixed that test. Full discovery ran 183 tests (29 skips), without failures. The
historical native cart-tax run correctly yields eight unknown routes; the Python
CSV run yields six matching attempted routes. Neither original report was changed.
These records are not provider receipt, serving/account attestation, task success
or formal comparability. No live request or dependency was added. Evidence:
../eval/evidence/all-request-route-evidence-development.json.


### 0.1.0 initial version cut

At the user's request, stopped adding features and live comparisons and assembled
local versioned distributions under dist/. Linux ARM64 Standard totals 4,374,577
file bytes, Minimum 1,193,232, and macOS ARM64 Standard 4,158,134. Each includes a
standalone QUICKSTART. Package source snapshots now cover the bundled README,
SECURITY, QUICKSTART and offline fixture as well as code/build inputs. All source
audits, exact payload inventories/hashes/modes, Linux static AArch64 headers and
archive payloads were verified. Archives and checksum files contain no auth state.

Final cargo tests passed with all features and with no default features; fmt and
strict all-target/all-feature Clippy passed. Evaluation discovery ran 183 tests
(29 skips), control discovery 117 (22 skips), without failures. Latest Standard
and Minimum bundles passed offline ARM64 VM checks with complete receipts and
confirmed cleanup; worker/controller hashes bind those runs to the packaged
binaries. The macOS bundle passed actual offline write/read/done and empty-auth
status checks. The first smoke script omitted workspace creation; a second checked
the wrong JSON event envelope. Both harness mistakes were corrected without
changing product code, and retained in bundle-verification.json.

The in-flight OpenCode typed-settings run was allowed to terminate and its failure
was preserved: four-case grading passed, agent completion failed, 11 requests used
18,033 tokens with a 2,033-token terminal overshoot. Its hrns counterpart was not
launched after the user's wrap-up request; no complete-pair inference is made.
No new live model request was started during wrap-up.

This is an initial development version cut, not proof of the full original
acceptance objective. Formal quality/security/resource gates, unchanged-product
comparability, hostile-code deployment isolation and physical Pi testing remain
unverified. The user-paused persistent goal is not marked achieved. Artifacts and
checks: ../dist/RELEASE.json, ../dist/SHA256SUMS. Evidence:
../eval/evidence/release-0.1.0-closeout.json.
