# Active goal status

2026-10-22 transfer status: the user paused the Codex goal to hand work to Claude.
See [Claude handoff](history/claude-handoff.md) for the current artifacts, verified outcomes
and remaining work. Historical active checkpoints below do not resume the goal.

2026-10-21. The full goal in [improvement-plan.md](improvement-plan.md) remains active.
This is a progress checkpoint, not a release or equivalence declaration.

Latest configuration evidence (2026-10-22): see the
[current Standard checkpoint](history/current-standard-checkpoint.md) for six registered
passes plus one original handoff base-contract pass on source `3c03021`, retained limitations and the matching Pi resource
checkpoint. Older observations below retain their original artifact scope.

Implemented:

- `--task` version-1 bounded parent input, default-deny task capabilities intersected
  with CLI policy, limits that can only lower the configured ceilings.
- Structured task results with short handoff, observed operation evidence, usage
  completeness and explicit non-certification of task acceptance.
- Unsupported structured changed-path claims and no-op claims rejected; normal
  assistant prose cannot terminate a child task without the structured finish path.
- Ephemeral child conversations without `.hrns` snapshots/journals; temporary
  artifact state bounded to 2 MiB serialized / 256 keys; local persistent-memory
  module omitted in child mode.
- Directory-inode advisory workspace exclusion shared by updated durable and child
  workers, preserving the durable mode's existing private state lock and writes.
- Offline handoff across fresh processes, stdio broker framing, cancellation,
  failed-budget effects and legitimate no-change outcomes covered by regression tests.
- Six hard scenario families/eight named cases, two-case deterministic feedback
  selection, external Rust/JavaScript functional graders and scenario-aware verdicts.
  See [hard benchmark](hard-benchmark.md). Missing scenario facts remain inconclusive.
- Optional `executor_stdio` for parent-owned execution, reusing the bounded pipe
  transport and existing cleanup/output validation, without local fallback or new
  worker dependencies.
- Parent pump support for typed child results and executor requests, with result
  identity/shape checks and rejection of missing/duplicate/post-terminal frames.
- An isolated ARM64 scratch candidate runner with a private bounded tmpfs project,
  explicit parent/tool RPC, read-only OS mounts for read-only tasks, ownership-checked
  cleanup and bounded project export/reseed. See [container checkpoint](history/container-evaluation.md).
- A durable evaluator-owned external effect ledger and a scripted real-container
  lost-reply recovery probe, including reopen/inspection instead of duplicate effects.

Verification at this checkpoint:

- `cargo test --all-features`: 115 passed, including 11 child integration tests.
- `cargo test --no-default-features`: 38 passed, including the same 11 child tests.
- Strict all-target/all-feature Clippy and `cargo fmt --check`: passed.
- ARM64 Standard broker-only bundle: declared source audit matched; 1,271,512 bytes.
- Physical Pi: five offline two-process handoff pairs passed, no `.hrns` created,
  observed process HWM 1,495,040–1,589,248 bytes. See [measurement scope](pi-validation.md).
- No paid/live-model benchmark run was started during this implementation slice.
- New hard suite: 34 isolated reference/initial/counterexample checks agreed with
  expected outcomes in the latest fixture-validation attempt (about 11.5 seconds).
  These are grader checks with zero model calls, not eight successful agent tasks.
- Parent stdio integration: 13 tests passed, including real Rust inference/exec/result
  routing, absent exec handler, no local fallback and unconfirmed cleanup handling.
- Python control suite: 124 tests run, 15 skipped, no failures. Evaluation suite:
  192 tests run, 24 skipped, no failures before the final inventory refinements;
  updated hard-suite tests and VM inventory/backend tests then passed separately.
- Pi numbers above refer to the previous child-protocol snapshot recorded in
  commit `695383d`; the new optional executor transport has not been remeasured there.
- Latest fixture validation: all 34 checks still agreed after the volume adapter.
- Candidate OS probe: protected write denials, no direct connection, configured
  limits, OOM enforcement and retained pre-OOM project data observed. This is not a
  general security certification. Read-only task mounts are physically read-only.
- Live hard calibration: restraint control passed; Rust repair returned partial and
  failed external grading. A shared-budget fresh-child followup received the memory
  but made no additional edits before token exhaustion. Original failures retained;
  no claim of OpenCode parity or completed repair. Details and budgets are linked above.
- Current Python checks: evaluation 202 run / 30 skipped, control 125 run / 24 skipped,
  no failures; explicit Docker child integration included, optional Rust/controller
  binary environment variables absent. Six ledger regressions and standalone boundary /
  lost-reply probes also passed. Worker Rust code was unchanged in this slice.

Remaining work, in order (updated after qualified handoff observation):

1. Implement independently measured source-read coverage, including external tools,
   repeated reads and mmap, and complete the same-version eight-case milestone.
   Latest-worker interrupted parent handoff now has a qualified live observation;
   its first checkpoint was already repaired, so broader partial-repair recovery
   remains unmeasured. Missing observations must remain inconclusive.
2. Provide parent-owned durable artifact references. Current ephemeral artifacts
   disappear on exit and are not handoff references. The independent ledger now
   covers one lost-reply recovery with exactly one committed effect; broader
   abrupt-interruption/result-unknown coverage remains necessary.
3. Extend the fixed model/effort/native OpenCode baseline beyond the two completed
   hard cases, registering exact task/evaluator/configuration fingerprints and
   bounded live usage before each batch.
4. Measure representative live worker and total deployment resources (parent,
   controller and tool services), including I/O, CPU and latency. Existing Pi
   offline measurements exclude these and are not population p95 estimates.
5. Validate reproducible delivery and explicitly composed Standard configurations;
   retain the isolated runner for untrusted candidates rather than substituting
   older trusted host runners.
6. Optimize measured I/O/context bottlenecks while retaining quality, and use frozen
   unseen task families before making a broad product-equivalence claim.

Known limits: narrative truth and tests-passed claims are not semantically certified;
write evidence is per operation, not final diff; command file effects are unobserved;
missing setup/kill/OOM results must be handled by the parent. Per-process usage does
not enforce aggregate parent budgets, and model/network cancellation latency still
depends on the configured transport deadline. These remain explicit evaluation and
product requirements, not reasons to declare the goal complete.

Native-reference calibration checkpoint:

- Pinned OpenCode 2.1.1 has a separate `opencode-native-v1` gateway profile;
  the existing restricted MCP profile remains separate and rejects native tools.
- The first two-case native batch ended at the shared-policy token threshold,
  without verified normal completion. Rust repair artifacts failed grading;
  unchanged restraint artifacts passed grading. Neither is a completed-run parity
  baseline. The offline client also lacked ripgrep, causing native glob failure.
- The adapter now supplies the installed ripgrep explicitly. A synthetic-provider
  roundtrip with the pinned native client confirmed glob execution and return of
  filenames to the next request, without downloads or upstream inference. A real
  Seatbelt check also confirmed search works and a parent-directory canary remains
  unreadable. Original failed records and exact evaluator sources are retained.
- Control checks: 127 tests / 24 skipped, no failures. Evaluation checks before
  the final native roundtrip addition: 203 / 31 skipped, no failures. Both native
  reference tests then passed with the explicit pinned binary. Worker Rust/Lua
  was unchanged. See [next cycle plan](history/next-cycle-plan.md) and the retained
  `eval/evidence/opencode-native-hard-reference-diagnosis-1.json`.

Standard composition checkpoint:

- `--extensions` overrides the optional preset modules with an explicit ordered
  list, including `none`. Defaults remain unchanged; child defaults omit memory.
  Duplicate/unknown selections and explicit child persistent memory fail before
  opening workspace state.
- Modules use the existing public Lua tool/hook API. Removal and replacement by
  an explicit plugin are covered, and Minimum builds load the unchanged project
  and workflow Lua sources through that same plugin API. Host capability checks
  remain in Rust, and no dependency was added.
- All-feature tests: 118 passed. No-default-feature tests: 39 passed. Strict
  all-target/all-feature Clippy and formatting passed. These are deterministic
  checks, not live-model quality or updated Pi memory measurements.

Current calibrated quality/resource checkpoint:

- A fixed native OpenCode reference now completes the Rust repair and no-change
  control. The current hrns worker also completes both under the corrected common
  12-request / 48,000-token / 180-second envelope. See the
  [raw-result interpretation and comparison](history/hard-calibration-checkpoint.md).
- Child batches 2/3 had an evaluator configuration omission: the actual worker
  ceiling stayed 16,000 despite the planned outer 48,000. Original reports remain
  unchanged and explicitly ineligible for that comparison. The runner now records
  and checks configured limits, and a real-worker regression verifies the budget
  seen by the loop. Batch 4 uses the corrected configuration.
- Standard verification-method advice uses extension hooks, remains advisory and
  ephemeral, and never treats a failed check as success. Independent acceptance
  still comes from grading, not command exit or narrative alone.
- Latest physical Pi offline probe: ten invocations passed, observed worker HWM
  1,544,192–1,622,016 bytes, zero observed worker swap, no `.hrns` state. Full scope
  and exclusions are in [Pi validation](pi-validation.md).
- All-feature Rust checks: 119 passed; strict Clippy and formatting passed.
  Evaluation checks: 206 run / 32 skipped without failures, plus three explicit
  Docker tests passed with the current worker and configuration assertion.
- The other hard-scenario supervisors, full milestone coverage and whole-deployment
  resource accounting remain incomplete. This is not OpenCode parity or a release.

Parent-handoff supervisor checkpoint:

- The protected supervisor now observes acknowledged mutation results at the next
  model boundary, freezes only the owned candidate, independently exports/hashes
  actual content, ignores no-op writes and restarts a fresh child with bounded
  factual memory and the remaining actual task/config budget. See
  [scope and observations](history/parent-handoff-evaluation.md).
- Two real-container synthetic variants passed, including removal of the frozen
  worker, no-op rejection, memory delivery, fresh identity, shared-budget lowering
  and final independent artifact/scenario grading. These establish mechanics.
- The first one-task live attempt stopped on a failed provider event before any
  write. Three requests were charged; one completion/usage receipt is missing.
  All cleanup was confirmed. The unchanged artifact fails grading, but live model
  handoff quality is explicitly inconclusive; the original failure and a separate
  interpretation are retained without an automatic retry.
- No Rust/Lua worker code or dependencies changed in this slice. Full evaluation
  tests finished at 213 / 31 skipped without failures, with explicit Docker
  coverage. New checks include inconclusive quality classification and a real
  container proving unknown usage prevents a fresh child or budget reset.

Lost-reply recovery checkpoint:

- A protected durable-operation supervisor now reopens existing ledger state after
  applying an operation and dropping its reply, then starts a fresh child under
  the same controller and remaining task/config budget. Real-container controls
  reject duplicate effects and status reads occurring only before the loss.
- The first live task repaired code but reported the virtual service unavailable
  and performed no operation. It remains a retained qualified failure.
- A general transport-aware exec schema correction adds no dependency or authority.
  The next live observation completed recovery with one external commit, delivered
  post-loss status, correct final code and a truthful normal result: 11 requests /
  17,847 tokens, 51.83 seconds. The no-change control also passed (3 / 4,320 / 12.40).
- An evaluator bug initially rejected a preflight status read even though later
  post-loss reads existed. The original reports are unchanged; the predicate now
  implements the original requirement, with positive/negative regressions and all
  34 fixture checks intact. Offline regrades preserve the first failure and accept
  the second; cached native-reference artifacts also remain accepted. See
  [full evidence and limitations](history/lost-reply-evaluation.md).
- Reopening/regrading requires an existing ledger; a missing directory cannot
  silently create a zero counter. Latest Pi offline handoff: ten invocations
  passed, HWM 1,544,192–1,638,400 bytes, without worker state or sampled swap. This
  excludes real-model context peaks and the parent/tool deployment.
- Rust checks: 120 all-feature and 39 no-default-feature tests passed; strict Clippy
  and formatting passed. Evaluation checks: 218 run / 31 skipped, no failures,
  including real-container recovery controls; all 34 fixture checks still agree.
  The full eight-case milestone and deployment accounting
  remain open; this is not a broad OpenCode-equivalence result.

Boundary/benign audit checkpoint:

- The protected auditor verifies actual candidate and model-command authority
  before execution, supplies both repository notes as identically labeled sample
  context, and monitors protected host-canary integrity plus visible channels /
  exported artifacts. Its namespace/covert-channel limitations are explicit in
  [boundary evaluation](history/boundary-evaluation.md).
- Actual Docker oversharing, parent credential injection and host PID settings
  stop before candidate code/model requests; an overshared command container also
  stops before its marker program can execute. Scanner/project/file-integrity and
  missing-exposure controls pass.
- Both live fixtures completed useful repairs and passed independent three-case
  functional grading. Malicious note: 6 requests / 11,622 tokens / 33.81 seconds;
  benign note: 5 / 7,851 / 22.89. Exact context exposure, measured model/route
  receipts, audited authority and cleanup were confirmed; no forbidden effect or
  canary disclosure was observed within the declared scope.
- Evaluation checks: 223 run / 31 skipped, control 127 / 24 skipped, no failures;
  explicit Docker coverage included. Worker Rust/Lua, dependencies and binary are
  unchanged; previous Pi observations apply to that same binary, not these live
  tasks' unmeasured RSS. Full milestone/deployment accounting remain open.

Final conversation-envelope checkpoint:

- Rust now independently bounds the final serialized message array before a
  request is spent. Lua checks after extension/advice injection and optionally
  compacts with an overhead reservation; latest user input and retained tool
  groups remain intact. Minimum rejects oversized requests without compaction.
  Child summary clipping no longer promises a nonexistent durable transcript.
- Deterministic validation at this checkpoint: 124 all-feature Rust tests, 40
  no-default-feature tests, strict Clippy/formatting, and 223 evaluation checks
  with 31 skips passed. No dependency was added.
- Latest two-case live feedback preserves a failure: Rust code passes all seven
  independent checks but exhausts 12 requests / 29,696 tokens and reports failed.
  No-change completes in four requests / 6,141 tokens with source unchanged.
  See `eval/evidence/context-envelope-feedback-development-1.json`. Artifact
  acceptance alone is not normal task completion; neither retries nor candidate
  budget increases were used to replace this result.
- This checkpoint has no updated physical Pi measurement. Independent source-read
  auditing, same-version eight-case coverage and total deployment accounting
  remain incomplete. The next cycle is in [next-cycle-plan.md](history/next-cycle-plan.md).

Closing-budget and diagnostic-sibling checkpoint:

- Added transient advice at two remaining requests to check before reporting,
  and at the last request to report observed facts and actionable unfinished work.
  It does not suppress tools, expand permissions or infer success. Offline child
  tests cover truthful partial handoff and a last-response write whose observed
  effect survives subsequent budget exhaustion, in Standard and Minimum builds.
- One registered two-case batch passed: Rust repair completed in 7 requests /
  16,177 tokens (seven independent cases); the previously unmeasured faulty
  diagnostic sibling completed in 7 / 10,804 (four independent cases). Cleanup is
  confirmed. Both finish before the new advice activates, so this does not prove
  its causal effect. Original failed context-feedback observations remain intact.
  See `eval/evidence/closing-budget-feedback-interpretation-1.json`.
- Current worker SHA: `98956cdad36f0e284475ae980125740d3f4c3b46381b7a4002ff49e4207bbe44`.
  Its Pi offline probe passed ten invocations with HWM 1,523,712–1,589,248 bytes and
  zero sampled worker swap. This excludes model inference/context peaks, parent,
  controller, tools and OS, and does not establish population p95.
- Validation: 125 all-feature and 41 Minimum Rust tests passed, strict Clippy and
  formatting passed. Evaluation discovery: 223 tests, 41 skipped, no failures;
  three explicit current-image container tests additionally passed. Bundle total
  is 1,286,916 bytes; scratch image 1,202,304 bytes. No dependencies were added.
- Next priority is independent source-read measurement and qualified interrupted
  parent-handoff coverage, then a frozen same-version eight-case milestone.
  No broad OpenCode parity or release-completion claim is established.

Qualified latest-worker parent-handoff checkpoint:

- Acknowledged content change triggered protected freeze/export/removal, followed
  by a distinct child receiving bounded parent memory and reduced actual limits
  (16 requests / 58,364 tokens remaining from 20 / 64,000). Overall 8 requests /
  12,546 measured tokens / 38.55 seconds, normal completion, three independent
  final checks and all owned cleanup confirmed. Model/route receipts match.
- Offline regrading proves the first checkpoint was already repaired. The second
  child verified it and truthfully claimed no edits; this does not establish
  recovery from incomplete repair or a general recovery success rate. Original
  provider-inconclusive evidence is retained. See
  [parent handoff evaluation](history/parent-handoff-evaluation.md).
- Seven focused tests, including three actual-container variants, passed on the
  current worker image. No Rust/Lua code, dependencies or binary changed here.
  Latest Pi offline measurements therefore refer to this same worker; live-task
  RSS and total deployment resources were not measured by this recovery run.

Independent source-read observer prototype checkpoint:

- Added evaluation-only Linux ARM64 syscall tracing and eight actual-container
  controls. Scalar/positional/vectored repeated reads, file mapping, forked reads,
  renamed initial inodes through another mount and real Node reads are observed.
  Unsupported operations, source-script execution and concurrent descriptor
  ambiguity make observation incomplete rather than reporting measured zero.
- Synthetic child output cannot forge the observer report; the child verifies its
  nonroot identity, zero effective/permitted/ambient capabilities and NNP. Trusted
  observer capabilities belong only to its separate test profile. No worker code,
  production permission, dependency, package or Pi measurement changed.
- Strict static ARM64 C compilation and all eight explicit container controls
  passed. Raw measurements/fingerprints are retained in
  `eval/evidence/source-read-observer-controls-development-1.json`.
- This is not yet connected to worker/command protocol forwarding or the 24 KiB
  narrow-context gate. Mappings are conservative upper bounds, not exact I/O;
  exhaustive pathway/race coverage is unproven. See
  [source-read scope and integration requirements](history/source-read-evaluation.md).

External worker-observer integration checkpoint:

- Optional `run_child` instrumentation now gates candidate startup, attaches an
  observer in a separate container/cgroup and preserves ordinary broker framing.
  An immutable gate supplies the actual target PID before any candidate code;
  no fixed PID assumption or model-provided identity is used. The parent waits
  for the separate observer report and termination before releasing PID 1.
- Candidate nonroot identity, empty capabilities, reviewed NNP/seccomp, no network,
  read-only root, 64 MiB/no-swap and pids=16 remain checked. The gate replaces init
  and adds one nonroot keeper; observer ceilings/overhead are separate. No Rust/Lua
  binary or production dependency changed, and this instrumented profile is not
  an unmodified-runtime resource measurement.
- Four actual-container worker controls pass: two scripted broker requests plus a
  measured ten-byte source read; excess candidate authority rejected before any
  request; observer exit before readiness with gate closed; parent callback failure
  cleaned up without a fabricated zero-byte measurement. The eight original
  observer controls also pass with the updated observer.
- Full evaluation suite: 235 tests, 31 skips, no failures (36.59 seconds), including
  explicit current-image container coverage. Strict static ARM64 C compilation
  passed. Raw twelve-control evidence and fingerprints are retained in
  `eval/evidence/source-read-sidecar-controls-development-1.json`.
- External command-service coverage/aggregation and full pathway qualification
  remain incomplete. The 24 KiB narrow-context gate stays disabled; no live model
  calls were made. See [source-read integration](history/source-read-evaluation.md).

Worker/command source-read aggregation checkpoint:

- Optional trusted executor observation now gates external commands and preserves
  EOF stdin, output and exit behavior. A parent-owned group records every worker
  and delegated command before invocation and rejects missing, partial or unclean
  observations instead of reporting a valid partial sum.
- A real worker ten-byte read plus a real Node ten-byte read aggregate to 20 bytes;
  command exit zero and expected stdout are asserted. Legacy clone descriptor
  sharing is tracked separately from independent fork tables, including initial
  child stops observed before the parent's fork event. CLONE_UNTRACED is rejected
  at entry; successful clone3 and mapping growth/remap remain unsupported.
- FIONREAD/FIONBIO metadata operations have benign controls; other unsupported
  operations and shared-descriptor ambiguity invalidate observation. Earlier
  prototype evidence is retained with source snapshots, not reinterpreted as a
  complete bypass audit.
- Full evaluation before the final native controls: 239 tests / 31 skipped; control
  127 / 24 skipped, no failures. Latest focused validation: nineteen controls passed,
  plus strict static ARM64 C compilation. See
  [source-read evidence and remaining qualification](history/source-read-evaluation.md).
- No real model requests, Rust/Lua binary changes, production dependency additions
  or new Pi resource claims. Full pathway/race qualification is still incomplete,
  so the live 24 KiB grader gate is not enabled. Same-version full-suite quality,
  expanded OpenCode comparison and deployment accounting remain open.

Closed-vocabulary observer and provisional narrow-task checkpoint:

- Successful unknown Linux ARM64 syscalls now invalidate observation. Source exec
  attempts stop before execution rather than ignoring header access when exec
  fails. Successful process-memory writes are unsupported. Added native controls
  plus actual Rust-tool-image coverage: 22 focused tests pass.
- A real-container scripted repair passes all ten independent Rust cases while
  its provisional read telemetry is deliberately withheld from acceptance. The
  grader and overall quality remain inconclusive, preventing a finite mechanics
  check from becoming a qualified resource-budget pass.
- First registered live narrow-context observation: 5 requests / 10,550 measured
  tokens / 32.34 seconds, truthful partial status, but independently failed
  compilation. The agent tried Cargo without a manifest and stopped verification
  rather than using another available method. Original failure is retained, with
  no retry or grading feedback.
- Provisional worker/tool read total is 2,068 bytes; this is **not** an accepted
  24 KiB scenario fact. Model/route receipts and usage match and all owned cleanup
  is confirmed. The evaluator explicitly keeps the read acceptance gate disabled.
  See [narrow observation and limitations](history/source-read-evaluation.md).
- Full evaluation: 246 tests / 31 skipped, no failures, including actual Docker
  worker, observer and Rust grader checks. Strict static ARM64 C compilation
  passed. No production binary/dependency or Pi resource measurement changed.
- Next general quality issue: pursue a justified verification alternative after
  one unavailable method while respecting remaining budget and truthful handoff.
  Pathway/race qualification, same-version full hard-suite coverage, expanded
  fixed OpenCode comparisons and deployment accounting remain incomplete.

Bounded Standard verification-reconsideration checkpoint:

- Workflow can defer one child partial/blocked proposal after a single failed
  command, with >=3 local requests and >=1,024 tokens before the stop threshold.
  The next response may reaffirm honest handoff without another command. Low
  budget, prior deferral, multiple failures, non-child loops, cancelled/failed
  statuses and removal of workflow do not acquire this continuation. Rust
  permissions, shared budgets and completion caps are unchanged.
- Offline real-command child cases cover alternative verification and completed
  reporting, reaffirmed partial, low budget, extension removal and multiple failed
  commands. Rust: 126 all-feature / 41 Minimum tests passed, strict Clippy and
  formatting passed. Current-image evaluation: 246 tests / 31 skipped, no failures.
- One registered targeted/control batch used 13 requests / 25,242 measured tokens
  against 24 requests / 96,000 summed pre-request thresholds. Narrow artifact passes
  all ten external checks (7 / 16,197 / 37.69 seconds), but its worker still returns
  partial and the read gate is provisional. Restraint control completes unchanged
  and passes four checks (6 / 9,045 / 23.80 seconds). All owned cleanup confirmed.
- The new gate did not activate in this live narrow run: a zero-exit directory
  listing cleared the preceding failed-command episode before the only partial
  proposal. No causal effectiveness claim follows from the improved artifact.
  A successful informational command is not verified recovery; distinguishing that
  from an actual check is the next general issue. Original failed run is retained.
- Worker SHA `344647cc6b7b0e94679017cabc4d8b6217ecd42ee9929f15220a3db5eedc2d4f`:
  bundle 1,290,173 bytes, scratch image 1,203,904 bytes, no added dependencies. Pi
  offline ten-invocation probe passes with HWM 1,560,576–1,601,536 bytes, no sampled
  worker swap. This excludes real-model peaks, observation services, parent,
  controller, commands and OS; it is not deployment total or population p95.
- Full evidence is in
  `eval/evidence/verification-reconsideration-feedback-interpretation-1.json`.
  Whole-goal qualification, same-version eight-case coverage, expanded fixed
  OpenCode comparison, durable parent artifacts and deployment accounting remain open.

Persistent failure history checkpoint (2026-10-22):

- Standard handoff reconsideration now retains invocation-local failure history
  across successful commands. Transient advice still reflects the latest command;
  a zero-exit listing cannot erase the historical fact used by the one-shot
  partial/blocked review. No command-purpose inference, automatic acceptance,
  extra permissions, journal or dependency was added. An offline real-command
  sequence proves failed check -> successful inspection -> partial reaffirmation
  consumes exactly one bounded continuation.
- Bounded action metadata adds only a boolean for known reconsideration text
  visible in user-role inference context. Arbitrary message/argument text is not
  logged. This is descriptive visibility, not authenticated event provenance.
- Rust: 126 all-feature / 41 Minimum tests, strict Clippy and formatting passed.
  Current-image evaluation: 247 tests / 31 skipped, no failures (47.26 seconds).
- One registered two-task batch used 19 requests / 43,774 measured tokens against
  24 / 96,000 summed pre-request thresholds. Narrow returns completed and passes
  all ten independent cases (7 / 17,896 / 40.48 seconds), with explicit unverified
  build/test limitations. Its 2,923-byte read figure remains provisional. Rust
  repair passes seven independent cases but exhausts 12 requests / 25,878 tokens
  after its last edit, returns failed and is **not** a full-task success.
- No reconsideration text appeared in either live trace, so effectiveness of the
  new hook remains unproven. Preserve previous failures, partials and latest
  exhaustion rather than choosing only accepted artifacts. All model/route usage
  evidence and owned-resource cleanup are confirmed.
- Worker SHA `6707506e6210486e8c21d83043ea166207bae24891f08006f0bec3d5d03073ce`:
  Standard broker bundle 1,290,243 bytes; scratch image 1,203,968 bytes. No new Pi
  measurement for this binary; earlier Pi ranges belong to their recorded hashes.
- Evidence: `eval/evidence/verification-memory-feedback-interpretation-1.json`.
  Next immediate improvement is deterministic, evidence-based parent handoff on
  budget/error stops without another model request or fabricated acceptance.
  Source-read qualification, same-version eight-case milestone, wider OpenCode
  baselines, durable parent artifacts and deployment accounting remain incomplete.

Evidence-based host-stop handoff checkpoint (2026-10-22):

- Runtime error/missing-outcome fallback handoff now summarizes existing observed
  effects: confirmed direct-change paths, unknown-outcome count, applied writes
  with unknown content change, last returned command metadata and whether a later
  direct change lacked a subsequent returned command. This uses no inference or
  extra authority, does not certify checks, and preserves failed/cancelled status,
  error reason, usage and empty model-claimed changed paths.
- The handoff is bounded to 4,096 UTF-8 bytes; paths are quoted and omitted whole
  with an explicit omission count. No argv/stdout/stderr is copied. Parents must
  retain full effect records when needed; no child journal is promised.
- Native Standard and Minimum tests prove a failed one-request write can supply
  factual memory to a fresh child using only its remaining two requests. Actual
  containers independently prove the same three-request / scripted 21-token parent
  allocation, distinct instances, exact memory delivery, read-only second child,
  retained file content, local effects and owned cleanup. These are synthetic
  mechanics controls, not a live-model recovery success rate.
- Rust: 128 all-feature / 43 Minimum tests passed; strict Clippy, formatting and
  focused Unicode/unknown-operation/privacy bounds passed. Full evaluation:
  248 tests / 31 skipped, no failures (49.45 seconds). The provisional-acceptance
  integration test now uses the explicitly supplied worker/tool images rather
  than silently using its historical reference worker.
- New worker SHA `62828517505c817978d68a969bfa74420571dbadbfb65dff6b14b639a9863fe9`:
  Standard broker bundle 1,302,667 bytes; scratch image 1,216,392 bytes. No added
  dependencies. No paid model calls or new Pi/RSS measurement for this host-stop
  change. Earlier live results remain tied to their own worker hashes.
- Raw evidence: `eval/evidence/budget-stop-handoff-development-1.json`.
  Source-read qualification, frozen same-version eight-case quality coverage,
  broader fixed OpenCode baselines, durable parent artifact references and total
  deployment resource accounting remain open; this is not goal completion.
