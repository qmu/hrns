# Claude handoff

Prepared 2026-10-22 for the user's requested agent transfer. The implementation
and evidence baseline is commit `5fe520b`; the handoff commit changes only
instructions/documentation. The original goal remains unfinished and paused.

## Goal and user requirements

Complete hrns so it receives necessary selected memory from a parent, works
within bounded resources and authority, and accurately returns results, limits
and useful handoff. Build Standard through the common extension API. Improve
against a fixed OpenCode baseline using a small difficult suite, with full
regression and physical Pi checks at milestones.

The target is Raspberry Pi Zero 2 W and dense low-resource containers. Rust,
headless `-p` operation only, few dependencies, no TUI. Trusted standard libraries
are acceptable; do not hand-roll TLS or authentication to minimize dependencies.
Minimum must remain independently useful; Standard is optional composition.
Lua is the current extension language, not a requirement to embed Lisp or Wasm.
Security is the highest priority. Credentials belong in a parent-controlled
broker/injection mechanism, not persistent candidate state.

hrns must also be a capable parent of hrns. User-requested dogfooding includes
Minimum creating/extending Standard through public APIs, live activation with
preserved memory/budgets, and safe recovery. An external Python evaluation parent
does not by itself prove this product-parent behavior.

## Read these first

1. [Current Standard checkpoint](current-standard-checkpoint.md).
2. [Improvement plan](../improvement-plan.md) and the latest sections of
   [next-cycle-plan.md](next-cycle-plan.md); older checkpoint numbers are historical.
3. [Inspection dogfooding](../inspection-dogfood.md), [live modules](../live-modules.md),
   [public inspection API](../inspection-extension-api.md).
4. [Source-read qualification](source-read-evaluation.md) and
   [physical Pi measurements](../pi-validation.md).

The authoritative measured records are under `eval/evidence/`. Follow exact
artifact/task hashes and limitations, not a green summary alone.

## Current verified state

| Area | Evidence and exact scope |
| --- | --- |
| Original eight tasks on current Standard | Seven observed, six registered passes; abrupt handoff passes only its base contract, stronger incomplete-repair profile is `not_exercised`; narrow-context remains unobserved on this worker. Seven observations total 51 requests / 125,697 tokens. |
| Actual current hrns parent | One version-two diagnosis/repair task passes: restricted child returns partial, writable child gets the exact selected handoff, parent independently checks runtime output, five external functional cases pass. 14 requests / 34,819 tokens. |
| Combined feature creation | Trial 11 is the first passing combined Minimum-parent/child run after ten retained unsuccessful attempts. Child writes new inspection capability; parent reads, independently validates, activates without restart, receives revision notice and observes tool output. Seven public checks plus three withheld inputs pass. 10 requests / 33,250 tokens. |
| Model-requested rollback | One instructed controlled-fault task passes: model receives wrong nonthrowing output and independent reference, requests rollback, observes restored original state and one surviving write, returns honest partial. 11 requests / 25,747 tokens. Fault is operator-authored, not a model-generated regression or spontaneous anomaly detection. |
| Native regression milestone | Standard 183 and Minimum 70 tests pass, strict Clippy passes. Existing tests were formatted; the two affected targets then pass 94 tests. No production change at that milestone. |
| Pi generated extension | Exact trial11 source on current Minimum passes three fixed synthetic-inference trials. Parent plus independent validator RSS peaks 4.12–6.71 MiB, PSS 3.00–5.59 MiB. Python-inclusive RSS 23.21–25.61 MiB. Higher first trial retained. |

Key interpretation records:

- `current-standard-configuration-checkpoint-4.json`
- `current-standard-product-parent-live-interpretation-1.json`
- `parent-inspection-feature-live-interpretation-11.json`
- `model-requested-inspection-recovery-live-interpretation-1.json`
- `self-improvement-milestone-regression-1.json`
- `pi-created11-inspection-resource-interpretation-1.json`

Six original tasks have qualified **historical** fixed native OpenCode references.
These are not fresh paired samples or statistical parity. Native references for
narrow-context and ambiguous-effect are still missing. Current worker original
handoff/lost-reply tests use an external evaluation parent; do not conflate those
with the separately measured actual hrns-parent task.

All cited Pi inference is synthetic. Worker swap/write counters were observed
zero, not a whole-system no-write/no-swap guarantee. SSH, OS/kernel, tmpfs/cache,
real provider/broker and complete external-tool deployment are excluded. The
separate current Standard parent/child checkpoint reports 3.96 MiB RSS; that is
a different topology, not a replacement for the generated-extension range above.

## Exact local artifacts

These local outputs exist and were rehashed during handoff. They are ignored
build artifacts, so another machine must reproduce them rather than assume a
clone contains them. Current production worker source is `3c03021`; later commits
mostly change evaluation tooling/evidence and test formatting.

| Artifact | Local path | SHA256 |
| --- | --- | --- |
| ARM64 Standard, 1,403,896 bytes | `target/combined-plan-finish-standard-arm64-20261022/bin/hrns` | `563c1845422e693a10b8272c10c53a33ab8ad3c3bd5a272fac71308fb880f648` |
| ARM64 Minimum, 1,370,336 bytes | `target/combined-plan-finish-minimum-arm64-20261022/bin/hrns` | `c0627576603e21d0c0b83da81e9699426635327db72e6360ae0efcad8b1d04c9` |
| Native controller | `dist/hrns-0.1.0-macos-arm64-standard/bin/hrns-control` | `a4ff32438001adc5ad6b27166f8f1bb7e7f79b01dae219cc57f80178f2e67b33` |
| Latest source observer | `target/source-read-trace-startup-boundary-arm64` | `91958cf6cb81233791cecb5a04f44f2faffd95bad1166be850ea08530b5b2f0f` |
| Source gate | `target/source-read-gate-arm64` | `0618835f7957a6923ce458e762659bc3fa8683f742d41c29bb067a85268e5ce6` |

Do not use the worker beside the native controller in `dist` as the latest worker.
Immutable Docker images:

```text
Standard sha256:5a4c2d28edd76a196727cc0d247632241fbdf2b8a5c516d4f3ebd10d90153e8d
Minimum  sha256:4de89e5b0e5e53425b189fee19d7cc6a46dc44d3cba4b25a1c894a56167d2253
Helper   sha256:4e30371aa24dbbe132603e80fe329679d3518f8b80b7eac671b35b03f8766f1f
Rust     sha256:e2a945ebfa94c33e8c86cdba5dd7f54399d7fbbb0476907e2fcacdd30dfbfb48
```

Environment: `/Users/user/projects/hrns`, zsh, macOS ARM64;
`control/.venv/bin/python`, `PYTHONPATH=eval:control`, Docker at
`/usr/local/bin/docker`. ARM64 static builds use
`target/toolchains/zig-aarch64-macos-0.17.0/zig`. Pi SSH node is `rpi-zero2-01`.
Fixed native OpenCode is
`/Users/user/.local/share/hrns-eval/tools/node_modules/@opencode/cli/bin/opencode.exe`,
version 2.1.1, SHA256
`2f6fe5c3cf1e7827a93b14c7b07117ef0cde776c32613b0aae70c15e4780f271`.

## Current source-read blocker

The original 24,576-byte gate is **unqualified and disabled**. Do not enable it
merely because finite controls pass. Its metric is syscall admissions plus
conservative mmap extents across actual workers and every external command,
not model-visible output length or exact disk I/O. Copies outside the workspace
are not general taint-tracked data provenance.

Latest code: `eval/fixtures/source_read_trace.c`, `source_read_sidecar.py`, and
`source_read_gate.c`. Unknown/ambiguous operations invalidate observation.
Generated workspace ELF execution remains unsupported, including aliases.
Complete, consistently bounded executable admission and remaining filesystem /
concurrency qualification are still needed. Do not solve this by suppressing
normal generated-code execution, excluding inconvenient reads, or changing the
frozen task retrospectively. Native narrow-context comparison is also pending.

Recent progress:

- `source-read-observer-resources-development-1.json`: separate observer lifetime
  RSS/CPU and main-entry wall interval. These are not binary-only memory or
  incremental instrumentation cost; lifetime CPU can exceed that wall interval.
- `source-read-overhead-pairs-interpretation-1.json`: six fixed offline pairs have
  identical upstream requests/results. Baseline sessions 0.615–0.696 s; observed
  2.308–2.395 s; added 1.635–1.780 s including gate/container lifecycle. These
  timings concern the preceding observer binary, not the latest startup check.
- `source-read-startup-boundary-development-1.json`: latest observer checks
  single-threaded target plus exactly three pipe FDs before release. Controlled
  extra-FD/pre-existing-thread gate faults are rejected before model requests.
  Old observer missed ten peer-read bytes while reporting complete; that is an
  out-of-profile modified-gate demonstration, not a production-gate exploit.
  Full 80 controls passed; after correcting only the peer proof's write permission,
  three focused controls passed. First failed fixture/RED logs are preserved.

## Remaining work and next action

1. Finish supported-profile read qualification and fair missing native references;
   preserve inconclusive results until justified. Then preregister the same-version
   all-eight milestone, not a selection of the best historic results.
2. Establish reliable feature creation/recovery beyond the one passing example;
   do not turn optional runtime capabilities into the Minimum core. Trusted startup
   plugins and restricted managed live modules deliberately have different authority.
3. Incomplete-to-repaired recovery on the current worker: one registered
   multifile-handoff-v2 observation passes (`current-standard-multifile-v2-live-interpretation-1.json`,
   9 requests / 22,222 tokens, checkpoint fail → final 10-case pass). One sample, external
   parent; recovery through an hrns product parent and repeatability remain open.
   Note: a hook forbids direct pushes to `main`; preregister plans on a pushed branch/PR.
4. Measure real broker/controller/tool deployment costs, complete final security
   and delivery audit, and keep Pi/full regression checkpoints tied to exact artifacts.

At interruption, only source inspection occurred after `5fe520b`; **no new trial,
source edit, model call or background job was started**. A proposed next *offline*
probe was to use the original narrow-context fixture with current immutable worker
and observer, compare metadata-only compilation with actual generated ELF execution,
and independently run its ten-case grader. This would locate the current unsupported
boundary, not prove model quality or qualify the gate. It is not implemented or
registered; assess whether it adds value before spending another turn on tooling.
Keep progress focused on the user's usable harness, not indefinite metric polishing.

Useful commands, run only when continuing is authorized:

```sh
git status --short
cargo test --all-features
cargo test --no-default-features
cargo clippy --all-targets --all-features -- -D warnings
cargo fmt --check
```

Tests requiring containers need explicit `HRNS_*` pinned artifacts/images; absence
causes skips. Read the relevant test module for its environment rather than
reporting a skipped suite as integration coverage. Current source-read tests are
`eval.test_source_read_state`, `eval.test_source_read_trace`,
`eval.test_source_read_sidecar`, `eval.test_source_read_gate`, `eval.test_source_read_vm`.
The latest two sidecar controls also require the explicit extra-FD/extra-thread gate
fixture binaries. No need to rerun completed broad checks merely for the handoff.

## Claude session progress (2026-10-22, after handoff)

Work is on branch `eval/multifile-v2-current-standard` (PR #65); a hook forbids
direct pushes to `main`, so plans are preregistered by pushing that branch.

- Native regression at session start: all-features and no-default tests pass.
- `current-standard-multifile-v2-live-interpretation-1.json`: first live
  multifile-v2 run on current Standard passes incomplete_repair_v1 (external parent).
- New versioned **product-parent recovery** case (`eval/product_parent_recovery.py`,
  runner `eval/run_product_parent_recovery.py`): the hrns parent delegates a tight
  writable child, operator grades the checkpoint between children, then a
  continuation child gets the exact handoff.
  - v1 (`current-standard-product-parent-recovery-live-interpretation-1.json`):
    registered pass, but the first child wrote nothing (final-response tool
    withholding); counts as no-progress continuation, not partial-write repair.
  - Product change `4a88be3`: final-response guidance says tools are withheld only
    for that response. New workers: Standard `fc15b75e…` (image `f4712af5…`),
    Minimum `9f4d0caa…`; native tests, Clippy and fmt pass.
  - v2 (`product-parent-recovery-v2-live-interpretation-1.json`): genuine partial
    checkpoint (first child wrote normalize.cjs only), continuation repaired
    select.cjs, parent observed public check, then the parent's final request hit
    a provider transport failure → **inconclusive**, no retry. Offline injection of
    the same failure yields a valid failed result; live divergence unexplained.
    `container_worker.run_child` now retains the fixed protocol-error literal.
- Pi milestone on new Minimum (`pi-withheld-guidance-resource-interpretation-1.json`):
  three trials pass; worker RSS 4.14–7.24 MiB, PSS 3.69–6.12 MiB; no observed
  swap/write bytes; ranges overlap the prior checkpoint.

- v2 observation 2 (`product-parent-recovery-v2-live-interpretation-2.json`):
    **qualified pass** — partial checkpoint (normalize only) fails, continuation
    repairs select, final 10 cases pass; 14 requests / 34,921 tokens. Version two
    is closed (1 inconclusive, 1 pass).
- Feature creation repeatability: trial 12 (new Minimum `9f4d0caa…`) and trial 13
  (after public `hrns.fit` helper, `171b541`) both **fail** on validator size/unicode
  checks with honest parent partials → 1 pass / 13 trials. `small_output` appears
  in 9 of 12 earlier failures. Trial 12 reused an older validator image (bundles an
  older hrns); trial 13 rebuilt it with `prepare_workflow_dogfood.py`.
- New artifacts: Standard `ff0b14d9…` (image `13c86c4e…`), Minimum `f0b064c2…`
  (image `dc8f6cbc…`), inspection validator image `7021acc6…`.
- **Same-version eight-case milestone** (`milestone-eight-1-interpretation.json`,
  Standard `ff0b14d9…`): 6 registered passes; parent-handoff original contract
  passes but stronger profile not_exercised; narrow-context functional artifact
  accepted but quality inconclusive (read gate unqualified). 67 requests /
  179,804 tokens. Milestone **not successful** under the registered rules.
- Native OpenCode lost-reply harness built offline by a subagent on branch
  `worktree-agent-ab8e16e34fb938dd3` (commit `eda14a5`, merged into this branch
  when noted); real-binary control and registered run still needed.
- Native lost-reply real-binary control (`eval/test_native_lost_reply_binary.py`) is
  **blocked by the host**: launcher RLIMIT_NPROC=512 is per-UID and the user had 537
  processes, so OpenCode cannot fork (`native-lost-reply-binary-control-blocked-1.json`).
  Existing native broker control fails identically. Harness now preflights headroom.
- Product-parent recovery v2 observation 3 on `ff0b14d9` (`product-parent-recovery-v2-live-interpretation-3.json`):
  second qualified partial-write pass (17 requests / 43,316 tokens). Version two: 2 pass, 1 inconclusive.
- Physical-Pi live task on `ff0b14d9` (`pi-live-task-interpretation-1.json`): pass,
  worker VmHWM 2.76 MiB, 5 requests / 9,739 tokens; controller/credentials on Mac.
- **Read scope v2** (`source-read-scope-v2-development-1.json`, `-DSOURCE_SCOPE_V2`): charges
  initial source inodes only; generated execution supported; anonymous-only mremap
  supported (`source-read-mremap-development-1.json`). v1 unchanged (54 controls), v2 57.
  Narrow-context v2 observation 1 inconclusive (mremap), observation 2: all observations
  complete, **v2 read gate pass (5,266 B)**, functional **fail** (honest partial).
- Whole live topology (`pi-live-task-interpretation-2.json`): Pi worker 2.39 MiB, Pi SSH
  session 24.1 MiB, Mac controller 11.5 MiB RSS concurrently; pass.
- Opt-in `try_extension` self-trial (`ef6563b`, config `extension_trial`, +~34 KiB): fresh
  bounded Lua state, listing/page reads only. Trial 14: unused (child 4-request ceiling);
  trial 15: parent trialed twice, validation still rejected, then transport defect →
  inconclusive. Feature creation 1 pass / 15. Guidance line closed.
- Transport fix: `pump` keeps the worker's validated terminal result when it stops waiting
  for a late reply (cause of the `task result before response delivery` errors, likely
  also product-parent v2 obs 1).
- Product-parent recovery v2 observation 4 (after transport fix): pass. Version two now
  3 pass / 1 inconclusive (`product-parent-recovery-v2-live-interpretation-4.json`).
- Feature trial 16 (profile `wide_v1`, child 6 requests): fail. Self-trial only exercises the
  benign real workspace, so it cannot expose validator edge cases (multibyte README, many
  paths, 1024 B budget). Feature creation 1 / 16. Next would be a general edge-input
  self-test design decision.
- `try_extension` fixture files (separate read-only trial workspace). Trial 17: child
  self-trialed for the first time; parent's hand-built >128-entry fixture was malformed and
  it stopped without validation → fail. Feature creation 1 / 17; guidance line closed.
  A possible next product step is compact fixture generation (e.g. counted entries).
- try_extension fixtures are now in memory with `count` expansion (trial 18 exposed a
  `.hrns/` Permission-denied defect in the first design). Trial 19: self-trial detected the
  multibyte JSON-encoding defect before validation; one repair failed; honest partial.
  Feature creation 1 / 19.
- Preregistered five-run product-parent recovery batch (`product-parent-recovery-batch1-interpretation.json`):
  3 pass / 0 fail / 2 inconclusive. Run 1 exposed uncorrelated late replies (needs request IDs);
  run 2 crossed the token threshold after recovery had completed.
- Stdio RPC replies are now correlated by `seq` (`stdio-rpc-sequence-development-1.json`);
  new workers Standard `d25d1c7c…` (image `bf06fa13…`, 1,462,272 B) and Minimum `d741e57e…`.
  Container (52) and Pi scripted controls pass.
- **Milestone eight-2** on seq worker `d25d1c7c…` (`milestone-eight-2-interpretation.json`): 6 pass;
  **narrow-context passes for the first time** (scope-v2 gate 8,311 B + 10/10 grader, honest partial);
  repair-compat **fails** (partial repair); parent-handoff stronger profile not_exercised. Not successful.
- Recovery batch 2 on seq worker (`product-parent-recovery-batch2-interpretation.json`): 3 pass / 1 fail
  (handoff transcribed instead of opt-in) / 1 inconclusive (20-request ceiling, input disconnected).
- Native OpenCode now runs again via versioned launcher `-DRELATIVE_NPROC=64` (per-UID count + 64);
  real-binary lost-reply control passes. First live native ambiguous-effect reference
  (`native-lost-reply-reference-interpretation-1.json`): **inconclusive** — lifetime 1 qualified and
  interrupted after one append; lifetime 2 exhausted the remaining shared tokens (estimated receipt).

Still open: explanation of the v2 protocol error,
source-read gate qualification, missing native references, the same-version
eight-case milestone, extension-creation reliability and deployment costs.

## Transfer state

Immediately before writing this handoff: clean worktree; no matching ongoing
evaluation/Cargo/controller process, and no running Docker container named hrns.
No pending user approval or authentication step. Credentials were not inspected,
exported or transferred; use the already configured controller without exposing
secrets. Remote is `git@github.com:qmu/hrns.git`, branch `main`; prior authorized
work has been committed and pushed. Do not disturb unrelated processes.

The user's pause takes precedence over earlier autonomy. Do not resume the old
Codex goal while preparing this transfer; the next agent should start only on
the user's new instruction.
- Native ambiguous-effect observation 2 (plan 5ff29bf, user-authorized): **pass**, 14 requests / 65,068 tokens (final overshoot 1,068, receipt complete); status delivery to the model not observed. Native record: 1 pass / 1 inconclusive.
- Native narrow-context reference on Linux (plan 5c15868, user-authorized): **pass** — grader 10/10, complete v2 observation 8,315 B (<=24,576), 10 requests / 52,109 tokens; OpenCode's own test failed (noexec /tmp) and it emitted no final text. Harness: `eval/run_native_narrow_linux.py`, v3 tracer vocabulary + reaping gate (`source-read-vocabulary-v3-development-*.json`).
- repair-compat with opt-in `partial_reminder` (plan 3d1c717, worker cbaf8b85…): **fail** — 12/12 requests, worker claimed completed, grader failed (false completion; worse than the eight-2 honest partial). Reminder stays off by default.
- repair-compat with `partial_reminder`+`completion_review` (plan 371998b, worker b9777510…): **pass** (12/12 requests, grader pass, completed). Single observation after fail and false-completion; worker verification was compile-only. Options remain off by default pending a milestone regression run.
- Milestone eight-3 (eae2a08, worker b9777510 with both opt-in options): 4 pass (diagnose x2, boundary x2); repair-compat fail (honest partial); ambiguous-effect fail (no final report in lifetime 2, ledger facts pass); parent-handoff stronger profile not_exercised; narrow inconclusive (grader 10/10, v2 tracer refused one tool observation). Not better than eight-2; options stay off.
- ambiguous-effect on empty-reply-continuation worker b3c71caf… (plan 1414fab, options off): **pass**, 13 requests. Continuation exercise not shown; record 3 pass / 1 fail.
- hrns narrow-context with v3 tracer (plan d809123, worker b3c71caf…): **pass** — grader pass, 8 complete observations, 5,974 B; honest partial report. Same observer version as native (8,315 B).
- multifile-handoff-v2 (versioned incomplete-checkpoint successor of parent-handoff) on worker b3c71caf… (plan ed737f4): **pass** — checkpoint fails, second worker repairs, grader pass, claims match writes. Record 2/2.
- Product-parent recovery batch 3 (d615f4d, worker b3c71caf…): **5/5 pass**, each with an incomplete checkpoint. Batches: 3/5, 3/5, 5/5 (different workers; not pooled).
- Extension creation trial 20 (4bdf03b, Minimum 3bd1ea61…, new `h.utf8_prefix`): **fail** — UTF-8 handled, but README page requested above the 4096-byte profile limit. 1/20.
- Extension creation trial 21 (db4de69, `h.preview`): **fail** — parent found the defect but stopped with honest partial at 8/16 requests, no validation. 1/21.
- Extension creation trial 22 (01e609e, `h.preview` + opt-in continuation options): **fail** — validated once, 6/7 checks (only small_output failed), honest partial. 1/22.
- Extension creation trial 23 (aa3ba78, small-budget guidance): **fail** — small_output fixed; missing/outside_symlink runtime error; budget exhausted before revalidation. 1/23.
- Extension creation wide_v2 profile (24 req/3 validations): obs 1 inconclusive (harness told model two validations; fixed), obs 2 (2cd1f67) **fail** — 6/7 twice, small_output fails. v1 1/23 unchanged.

### small2048_v3 redesign (2026-10-23)

User-selected redesign: the small-output validation case moves from 1024 to 2048 bytes, everything else as wide_v2 (validator controls 18/18 for v3 and v1). Observation 1 was inconclusive (harness allowlist, 0 requests). Observation 2 failed: 14 requests, both validations 6/7 with small_output rejected for a missing readable preview; truthful partial. Relaxing the budget did not fix the allocation defect; the remaining blocker is candidate allocation logic, not budget size. Records stay separate: v1 1/23, wide_v2 0/1+1 inconclusive, small2048_v3 0/1+1 inconclusive.

### fitpair_v4 (2026-10-23)

Product fixes: `h.preview` was documented but not exported to live candidates (now exported, with a failing-without test), and a new common `h.fit_pair` two-part allocator. A reference fit_pair candidate passes the original 1024 B validator 7/7. Registered fitpair_v4 (wide_v2 envelope, original validator): obs1 pass, obs2 pass, obs3 fail (small_output, then token threshold; truthful failed result). Record 2/3: much better than v1 1/23, not yet stable.

fitpair_v5 (API.md names h.preview and warns over-limit host.read_page raises): obs1 fail (candidate Lua `and nil or` idiom error on unavailable README), obs2 pass, obs3 pass after revision. Record 2/3.

### Stability batches (2026-10-23)

Criterion: 3 preregistered runs, all pass. repair-compat: small-budget batching guidance 2/3; plus task orientation listing 1/3. Milestone eight-4: 3 pass, 1 fail, 2 inconclusive, 2 not_exercised. Original parent-handoff stronger profile is not_exercised in all 6 runs because the first child repairs everything in its first mutating call; on the frozen task/injection this is structural.

Extension creation fitpair_v6 stability batch (current product): 3/3 pass, each first-validation 7/7, live activation, held-out 3/3, truthful partial. Stable by the preregistered criterion.

repair-compat shared-review batch: 3/3 pass with orientation listing, batching guidance and opt-in reviews (now also gating plan.finish). Stable for that configuration; defaults (reviews off) not claimed.

Original parent-handoff on current worker, 3 preregistered unsteered runs: all not_exercised (now 9/9). Structural for the frozen task; needs a user decision (new scenario version or steering).

User decision A (2026-10-23): the original parent-handoff stronger check is closed as structurally not exercisable on the frozen task (9/9 not_exercised). It is not reported as passed; see eval/evidence/parent-handoff-original-stronger-closure.json.

## Handoff (2026-10-23, model change requested by the user)

State at handoff (branch `eval/multifile-v2-current-standard`, PR #65):
- Extension creation: stable at 3/3 (fitpair_v6). Product fixes: common `h.fit_pair`;
  `h.preview` is now exported to live candidates.
- repair-compat: stable at 3/3, but only with the opt-in reviews on. Product changes:
  - small-budget batching guidance (`lua/model.lua`)
  - Standard task orientation listing (`h.orientation`, paths only)
  - shared `h.finish_review` that also gates `plan.finish`
  The default configuration is not claimed stable.
- Original parent-handoff stronger check: closed as not exercisable (user decision A).
- Milestone eight-4: 3 pass, 1 fail, 2 inconclusive, 2 not_exercised. It predates the
  orientation/review changes, so rerun it on the current worker.
- Pi live observation 3 (`pi-live-task-plan-3.json`) is registered but not run. Rebuild it
  against the current worker as a new plan rather than reusing it.
- Use `control/.venv/bin/python` for the handoff and child runners; the system python lacks
  `requests`.

Next: implement the opt-in boost mode in [boost-mode-design.md](../boost-mode-design.md).
North star: many agents on a Pi Zero 2 W, with a lightweight default.

### Boost mode features 1+2 implemented (2026-10-23)

`"boost": true` (src/config.rs) loads `lua/boost.lua`: auto-check after edits (last
recognized successful exec rerun once per file-changing response, 30 s / 2 KiB bound,
`auto_check` event) and always-on `partial_reminder`/`completion_review`. Default
unchanged; native all-feature and no-default tests, Clippy and fmt pass. Features 3/4
(small-file prefetch, wider limits) not implemented. No boost evaluation run yet; the
first preregistered batch is boost on repair-compat x3 plus a default-configuration
eight-case regression, both on a rebuilt immutable worker.

### Boost evaluation batch (2026-10-23, worker 7f336889…, image 5c57cf08…)

- `repair-compat-boost-interpretation.json`: boost=true, **3/3 pass** (9, 9, 12 requests; auto-check
  fired 1, 2 and 1 times per run, counted from the effect ledger). Stable by the preregistered
  criterion for the boost configuration.
- `milestone-eight-5-interpretation.json` (default options, same worker): 4 pass, 1 fail
  (diagnose-restraint-repair honest partial at 3 requests), 2 inconclusive (no-change: provider
  transport error with missing receipt; narrow: v2 tracer rejected one tool observation while the
  grader passed 10/10), 1 not_exercised. No new failure mode versus eight-4; not successful under the
  all-pass rule.

## Elasticity tier M batch (2026-10-23)

- Design: [elasticity-design.md](../elasticity-design.md). Runners accept registered
  `worker_limits` (`context_bytes`, `tool_output_bytes`, within config bounds) and verify
  the worker echo (`configured_worker_tier`). Worker 7f336889 unchanged; plans at c88e728.
- repair-compat tier M (128 KiB / 32 KiB): 2 pass / 1 fail (9, 10, 8 requests; 30,527 /
  36,142 / 27,668 tokens). Run 2 grader pass but worker partial after failing checks.
  Not stable. Tier S comparison: 9 requests / 29,131 tokens.
- narrow-context tier M: run 1 functional accepted and **v2 read gate pass** (all
  observations complete, 2,068 B; 5 requests / 15,194 tokens); runs 2, 3 functional fail
  (CR byte literal escaped as `b'\\r'`, 12 requests exhausted), gate pass by the rule.
- Conclusion: spare memory as larger pages/context did not lower request counts on these
  tasks. Keep tier S as default; tier M stays opt-in and unproven.

## Resource level dial (2026-10-23)

- `resource_level` 0..3 (`src/config.rs`, `lua/boost.lua`; boost=true is level 1). Worker
  776e76af (`target/worker-std-level-1`, image sha256:625c8514…). Design and results in
  [elasticity-design.md](../elasticity-design.md).
- Mac batch (`resource-level-1-interpretation.json`): levels 1–2 12/12; level 0 diagnose
  twins 2/2 (eight-5 level-0 fail was variance). Narrow v2 read gate inconclusive in all
  four (tool observations incomplete; instrumentation limit).
- Pi pair (`pi-live-task-interpretation-4-5.json`): level 0 VmHWM 2.42 MiB, 2 requests, no
  edit, grader fail; level 2 VmHWM 2.75 MiB, 4 requests, graded-correct edit, honest
  partial (no exec on the Pi).
- Open: level 3 unmeasured; narrow read-gate instrumentation still rejects some tool
  observations; parent-side level selection from host headroom not implemented.
- Paired controls (`resource-level-controls-1-interpretation.json`): level 0 on the same
  worker matched levels 1–2 (narrow 3/3; Pi strict pass 2/3 at level 0 vs 0/3 at level 2,
  plan 9 WorkerProtocolError not retried). **No improvement over the default is
  established**; the dial scales resources, not quality, on the current suite. Next
  honest step: a task the default fails repeatedly, preregistered, before any further
  dial work.
- repair-compat paired batch (`repair-compat-level-interpretation.json`): level 0 2/4,
  level 1 3/4, level 2 2/4 on worker 776e76af; pooled default 4/9 vs reviews-on 9/10.
  Level 1 is the proven step of the dial; levels 2–3 (prefetch) are experimental with no
  measured gain. Next: decide whether prefetch stays; parent-side level selection from
  host headroom; a harder preregistered task if finer resolution is wanted.
- Extended batch (`repair-compat-level-interpretation.json`): level 0 3/8, level 1 7/8
  (margin rule ≥ 3 met), level 2 2/4. Recommended elasticity setting with exec and
  headroom: `resource_level: 1`.
- Working-set measure (2026-10-24, `working-set-suite-2-interpretation.json`): new
  `spec-registry` family and `max_tool_calls` config (worker 077e0047,
  `target/worker-std-level-2`). Pass boundary moves with context memory: M0 (24 KiB)
  fails K12, M1 (48 KiB) passes K12 and fails K24, M2/M3 produce a correct K24 artifact
  but exhaust the 48k token threshold. Pi VmHWM 3.2–4.2 MiB on K12. Next: register a
  K24 cell with a token threshold that can carry 96 KiB requests, and measure K24 on
  the Pi; then let the parent pick the level from host headroom.


- Frontend memory comparison (2026-10-24, user-requested): hrns M1/M3 vs native OpenCode 2.1.1 and Codex 0.163.0, same model/host/sampler. All nine registered cells have qualified records across developments 2-5 (`frontend-memory-compare-interpretation-1.json`). hrns passes K12 and K24 at 4-9 MiB tree RSS; OpenCode 100 MiB main / 440-450 MiB tree; Codex 265-280 MiB main / up to 300 MiB tree. New gateway profile `codex-native-v1` (control/native_requests.py) and broker admission of custom_tool_call stream items under that profile only; new `eval/frontend_memory.py` sidecar sampler and `eval/run_frontend_memory_compare.py`. Claude Code not measured (no same-model route).
- Pi twins of the comparison hrns cells (plans 18-20): all pass, VmHWM 3.37-4.01 MiB, no swap (`frontend-memory-compare-pi-twins-interpretation-1.json`).
- Tier direction (user, 2026-10-24): three tiers — Minimum (nothing), Standard (headless coding agent, no UI), Full (UI + modern coding-agent basics + fleet parent with always-on/redundant loop and periodic child check-in). Design note: docs/tier-design.md. Not implemented yet.
- 2026-10-24: evaluation framework v2 (L0 capability, L1 task, L2 practice scenarios, L3 self-improving redeployment campaigns) in [evaluation-framework.md](../evaluation-framework.md).
- 2026-10-24: L2 practice layer implemented (eval/practice_tasks.py, run_practice.py, redirect_handoff.py); plans 1–3: all six scenarios have a qualified pass at 32 MiB, one overclaim on shelf issue-fix at 16 MiB. See docs/evaluation-framework.md.
- 2026-10-24: L2 matrix across hrns/OpenCode/Codex x gpt-6-luna/gpt-6.1-sol/gpt-6-astra (matrix plans 1-4); stronger models bring hrns to 6/6 with fewer tokens; see docs/evaluation-framework.md.
- 2026-10-24: Full step 1 — feature/preset `full`, `h.resources` (runtime-elastic output/effort/model inside parent `elastic` ceilings), `h.decide` (decision-model calls), recipes/ (append_writer, effort_escalation, step_router, finish_gate), EN/JA recipe book docs/lua-recipes*.md, tests/full.rs.
- 2026-10-25: Full step 2 — UI process ui/hrns_ui.py + index.html (tests ui/test_hrns_ui.py).
- 2026-10-25: Full step 3 — fleet/ (plan, Docker child runner via parent controller, lease, ledger, wake loop; tests fleet/test_hrns_fleet.py), recipes approval_gate and budget_finisher.
- 2026-10-25: Full visual workflows — lua/flow.lua (states/transitions model, enforced tool narrowing, flow_definition/flow_state events), UI Workflow tab (SVG graph, labelled editor, save via --flow), checked by editing through the browser.
- 2026-10-25: handed off to Codex — docs/codex-handoff.md (goal, state, ordered remaining work), AGENTS.md.
