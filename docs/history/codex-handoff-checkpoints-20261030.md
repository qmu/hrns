# Codex handoff: hrns Full to v1 (current)

This is the working entrypoint. The previous 7,606-line handoff is preserved
unchanged in [codex-handoff-history.md](codex-handoff-history.md); search it
for dated evidence instead of reading it end to end. User requirements are in
[product-requirements.md](../product-requirements.md), with original Claude Code
history paths and line references. [CLAUDE.md](../CLAUDE.md) and
[AGENTS.md](../../AGENTS.md) are active. User-facing communication is Japanese.

## Goal and operating rules

Deliver **Full v1** as an ordinary, human-usable coding-agent TUI and a native
always-on parent that generates, measures, improves, deploys and repairs small
purpose-specific Rust/Lua harnesses. The same product serves corpd through
headless `-p`. Minimum stays minimal; Standard is a capable headless level;
Full includes the TUI and Web workflow editor. Bundle Lua. Remove Python from
the **product runtime**, including the parent; Python may drive tests, build
and evaluation. Separate task tools such as Docker, Chromium, DuckDB and SSH
are explicit capabilities, not hidden core runtime dependencies.

Default execution is full access and auto approve within the invocation's
resource, credential and capability bounds. Do not introduce a mandatory human
confirmation wait, including in `-p`. An optional Lua interaction policy or
corpd may ask a person. Credentials stay in the trusted parent and never enter
child/model output or evidence. Never claim an unverified effect succeeded.

For real-model evaluation, register a frozen task, grader, model, source and
budget, **commit and push the plan before inference**, perform the registered
attempt once, and preserve failures and inconclusive outcomes. Do not retry or
regrade until passing. Keep Docker/Pi and unrelated processes untouched unless
a specific task requires them. Run Cargo test feature configurations
sequentially because they share `target/`.

## Operating summary

- Ordinary Full `inspect_project` follow-up to the failed `gLINE` trace now
  returns a bounded, SHA-256-bound source excerpt around the first named-symbol
  match when it fits the existing output allocation. Previously it returned
  the symbol's line number alongside a prefix from the start of a large file,
  requiring another source read. The excerpt's returned range is registered as
  hash-bound `read_many` coverage, so an immediate duplicate receives an
  already-read receipt. An actual Full TUI control verifies the excerpt and
  duplicate suppression; sequential Full (287 passed, 8 ignored) and Minimum
  (71 passed) binary suites, Full build and strict Clippy pass. This is an
  inspection efficiency change; a new registered model task is needed to
  measure its effect on self-development completion.

- A distinct, pushed one-shot real-model Full TUI self-development condition
  for in-view `gLINE` source navigation failed before editing. It spent six
  requests and 52,354 measured tokens on `inspect_project`, `search_many`,
  `read_many`, a broad clipped `exec` search and another `read_many`, then saved
  `partial`. Terminal restoration passed; no candidate existed, so the frozen
  grader was not run. Preserve
  `hrns-selfhost-source-goto-line-1-{plan,development,interpretation}.json` and
  the protected workspace; do not rerun or regrade this condition. Ordinary
  product follow-up adds `g` + line number within `/open`, retains the view on
  invalid/absent lines, and allows `g1` from a later page. The focused Rust and
  actual Full TUI controls, final Full build and strict Clippy pass. The first
  parallel Full suite had one unrelated ephemeral-storage test failure; its
  isolated run and the second full suite passed (287 passed, 8 ignored). The
  model outcome remains failed; this manual feature is not self-development
  success evidence.

- Repair continuation now rejects a stopped-step Lua snapshot whose current
  SHA-256 differs from the recorded pipeline report, both when a Web request
  is preflighted before writing its job snapshot and when the queue validates
  the repair origin before dispatch. The Rust queue control changes and
  restores the plugin bytes; the native Web control observes HTTP 409 with no
  job snapshot on mismatch, then successfully queues after restoration. The
  ordinary Full TUI automatic repair path still completes with intact bytes.
  Sequential Full (287 passed, 8 ignored) and Minimum (71 passed) binary tests,
  Full build and strict Clippy pass. This guards saved-source integrity; it
  does not establish that external effects are safe to replay.

- The automatic repair receipt now compares each retained Lua snapshot with
  its recorded SHA-256 before the follow-up model sees it. The bounded summary
  carries the expected digest and a point-in-time match flag for every plugin;
  the follow-up instruction requires a fresh hash comparison when reading the
  source and reconciliation on mismatch. A two-plugin Rust control detects a
  changed second snapshot, the actual Full TUI automatic repair route passes,
  and the Full binary suite (287 passed, 8 ignored), build and strict Clippy
  pass. This is evidence binding, not proof that a live model will judge an
  external effect correctly.

- Full's automatic repair follow-up now includes every recorded retained Lua
  plugin snapshot for the stopped step (up to the pipeline's four-plugin limit)
  instead of guessing only `plugin-1.lua`. It validates each snapshot path
  against the report's run, step and index, and asks the agent to inspect all
  listed sources before judging external effects. The focused Rust control,
  actual Full TUI → automatic repair → suffix process control, Full binary
  suite (287 passed, 8 ignored), Full build and strict Clippy pass. The first
  process-control attempt timed out in its five-second startup preflight; the
  same binary started in 0.15 seconds manually and the next process attempt
  passed. This still does not prove live-model repair judgment.

- Full now defers a would-be final reply once when the first source edit still
  lacks an observed check and the execution budget can support another model
  request. Previously this opportunity applied only to a later edit. The
  source gate still records an unchecked final as `partial`; no verification is
  invented. A focused Lua control and the Full binary suite (287 passed,
  8 ignored) passed. A real-model effect remains unmeasured.

- Ordinary Full TUI product work now supports `F` reverse literal search in
  `/open` source pages. Repeating the same query moves to the previous match
  and wraps from the first to the last; `f` continues forward. An independent
  actual Full PTY control checks both directions, wrap, no model turn and
  terminal restoration. The focused Rust check, Full binary suite (286 passed,
  8 ignored), Full build and strict Clippy pass. This is a manual follow-up to
  the failed frozen self-development task below, not model success evidence.

- A distinct, pushed one-shot actual Full TUI self-development condition for
  reverse source search (`Fneedle`) failed before editing: 9 model requests
  spent 90,096 measured tokens of the 100,000-token grant on repeated source
  and handoff inspection, then saved `partial`. Terminal restoration passed;
  no candidate existed, so the frozen grader was not run. Preserve
  `hrns-selfhost-reverse-source-find-1-{plan,development,interpretation}.json`
  and the protected workspace; do not rerun or regrade this condition. The
  trace shows compaction after the second `read_many` discarded hash-bound
  coverage, followed by a retransmission of already returned `FilePager::find`
  lines. Ordinary product follow-up now keeps bounded `read_many` coverage
  across compaction; changed file hashes still invalidate it, and `repeat=true`
  explicitly retrieves needed omitted content. The focused compaction control,
  sequential Full (286 passed, 8 ignored) and Minimum (71 passed) tests, Full
  build and strict Clippy pass. This change has no real-model success evidence.

- An actual Full PTY → always-on queue → measured Lua repair → repaired suffix
  control now proves that the automatic queue completion turn can submit a
  verified, safe repair plan, finish its suffix and deliver a final automatic
  follow-up without a second human prompt. The scripted model receives the
  saved stopped-step and training receipts; the first pipeline's completed
  prefix is not replayed. The
  companion changed-report control rejects the suffix before a child starts.
  Three related process controls pass together. The test now holds the
  foreground workspace while changing the report, rather than stopping a
  daemon that might hold locks, and stops only its own parent on cleanup.
  These are offline scripted-model controls, not proof of live-model judgment
  or safety for unknown external effects.

- A separately registered one-shot Full TUI self-development condition for
  `/open "a\\"b.rs":20` did not reach inference: staging the frozen source
  exceeded the runner's 45-second `git add` timeout. It made zero model
  requests, no candidate edit and received no functional grade. Preserve the
  plan, development and interpretation records and the protected source
  snapshot; do not rerun/regrade this condition. A separate setup preflight
  measured 81.55 seconds to stage and 0.83 seconds to commit the archive, so
  future distinct conditions use a 180-second bound. Ordinary product work
  now parses escaped quote/backslash in quoted `/open` paths without shell
  expansion; a focused Rust check, three actual Full PTY controls, Full build,
  all Full binary tests (286 passed, 8 ignored) and strict Clippy pass. This
  product change is not attributed to the unexercised model condition.

- Explicit `--queue-node-id` now pins that node's canonical local workspace
  path in the durable queue record and rejects a changed binding before a new
  grant or job claim. The map is bounded and validated on load. A focused Rust
  test and actual daemon process control pass, as do the sequential Full
  (286 passed, 8 ignored) and Minimum (71 passed) binary suites, Full build and
  strict Clippy. This is same-host preparation only; remote authentication,
  node-specific distributed mapping and two-host takeover remain open.

- An actual Full PTY → local HTTP model → `tool_discover` → `run_pipeline`
  control now exercises a model-selected parent tool, one native child on a
  separately selected model, explicit parent memory and the returned artifact.
  It confirms the specialized schema appears after discovery and the pipeline
  report completes. This is an offline local route; it does not verify live
  cloud-model choices or real account effects.

- Full's `/open` source viewer now wraps repeated `f` searches from the last
  match to the first, while an absent query still leaves the current view in
  place. The focused Rust test, actual Full PTY control and final Full build
  pass. This improves the human coding loop; it is not evidence of a successful
  real-model self-development task.

- Ordinary Full TUI model requests now show core coding tools plus
  `tool_discover`; eleven specialized harness-generation, deployment and
  pipeline-repair schemas are offered on demand by name/topic for the current
  TUI turn. An actual TUI → local HTTP model control captures three requests
  and confirms those schemas are absent initially, pipeline schemas appear
  after discovery, and they are absent again on the next turn. Headless Full
  and child workers retain their complete tool set,
  and discovery does not request approval. The current unfiltered Full catalog
  serializes those eleven schemas to 9,693 bytes per request; the new discovery
  schema adds a small fixed cost. A Lua control covers initial filtering,
  enabling and turn reset, and an actual TUI fixture calls discovery and
  verifies terminal restoration. Sequential all-feature binary tests pass 285
  (8 ignored), no-default tests pass 71, the all-feature build and strict
  Clippy pass. The effect on real-model token use and self-development success
  remains unmeasured; preserve the prior failed conditions unchanged.

- A distinct preregistered actual Full TUI self-development task for repeating
  a source-viewer `f` search failed before editing: 12 model requests consumed
  141,674 measured tokens of a 160,000-token grant on repeated inspection,
  search and archived-result reads. It saved `partial`, restored the terminal,
  and made no source change. The frozen independent grader was not run; do not
  retry or regrade this condition. Preserve
  `hrns-selfhost-file-find-next-1-{plan,development,interpretation}.json` and
  its protected work area. The trace showed that `inspect_project` returned
  `src/terminal.rs` and `eval/test_native_terminal.py` but matched the prompt's
  `FilePager::find` only as a generic type word. Ordinary development now
  locates `Type::method` as a Rust `fn method(` declaration; an actual TUI
  fixture failed on the old binary and passes after the change. Ordinary
  product work also makes a repeated `f` query advance to the next match,
  preserving the view on no match, and explains the gesture in `/help`. Focused
  Rust and actual TUI controls pass. Sequential all-feature binary tests pass
  284 (8 ignored), no-default tests pass 70, the final all-feature build and
  relevant actual TUI controls pass, and strict Clippy passes. This functional
  improvement does not change the registered failure or prove model
  self-development reliability.

- Ordinary follow-up to the quoted-path trace found that the earlier pre-edit
  budget warning threshold (three recent input contexts) did not fire before
  its edit: the worker still had about 55,000 tokens and its last measured
  input was about 10,000. Full now warns once when five recent-sized contexts
  would exhaust the remaining grant, preserves the repeated-source focus hint
  in that same notice, and advises checking before rereading already summarized
  handoff/requirements after an edit. Four focused Lua workflow controls pass;
  sequential all-feature binary tests pass 283 (8 ignored), no-default tests
  pass 70, the all-feature build succeeds, and strict Clippy passes. This is
  advisory behavior; a new registered model task is needed to measure adoption
  and completion effects.

- A new preregistered one-shot Full TUI self-development task asked the agent
  to support `/open " leading space.rs":20`. The baseline actual TUI grader
  failed on the frozen source. The model edited `src/terminal.rs`, ran four
  focused Rust tests, then honestly saved `partial`: it did not add/run the
  required actual TUI regression or verify a normal build. It consumed 10
  requests and 118,246 measured tokens of a 120,000-token grant. One separate
  grade copy built and passed the frozen actual-TUI grader, with terminal
  restoration and no model turn. The registered success gate failed because
  the agent's own TUI check and `completed` result were missing. Preserve
  `hrns-selfhost-open-quoted-path-1-{plan,development,grade,interpretation}.json`
  and both protected candidate/grade copies; do not retry or regrade this
  condition. The first inspection already exposed `eval/test_native_terminal.py`,
  so missing test discovery was not the remaining cause: after editing, the
  agent reread handoff/product documentation and searched the test file before
  running only Rust checks. Ordinary product integration added a persistent
  actual TUI regression and visible `/help` syntax for quoted paths. Sequential
  all-feature binary tests pass 283 (8 ignored), no-default tests pass 70,
  the two relevant actual TUI controls pass, and strict Clippy passes. This
  is a functional TUI improvement, not proof of reliable self-development.

- Full `inspect_project` now includes up to four existing test-file path hints
  whose filenames contain the first named source's stem, searching `tests/`
  and `eval/` with confined native path discovery. The hint is retained when
  an old inspection result is archived. The actual Full TUI named-source and
  archival controls pass, as does the oversized-listing discovery control
  with an explicit fixture token budget. This addresses the observed extra
  post-edit `find_paths` call in the failed self-development trace; it has not
  yet been measured in a new registered model run.

- The latest actual Full TUI self-development trace reached a source edit but
  spent its next request locating a test and exhausted its 80,000-token grant
  before verification. Its seven measured requests cost 75,376 tokens; the
  last two input contexts were about 15,000 tokens each. Full now warns before
  editing when three recent-sized contexts would consume the remaining budget,
  and suggests attaching a known focused check through `check_argv` to the
  edit or locating and running a check in one `exec` call. A Lua workflow
  control covers the trace-shaped threshold. Sequential all-feature binary
  tests pass 283 (8 ignored), no-default tests pass 70, and strict Clippy
  passes. This is an advisory improvement; a new registered model attempt is
  required to measure whether it helps.

- A distinct preregistered actual Full TUI self-development attempt for
  selecting and opening an untracked file in `/diff` reached one source edit,
  but ended `partial` at 7 requests / 75,376 measured tokens of an 80,000-token
  grant before any post-edit check. Its retained candidate built in a separate
  grade copy and passed the frozen actual-TUI functional grader once. The
  registered success gate therefore failed; preserve
  `hrns-selfhost-diff-untracked-open-1-{plan,development,grade,interpretation}.json`
  and both protected source/grade copies, and do not retry or regrade this
  condition. Ordinary review found the candidate encoded navigation as
  Git-looking text, which source content could mimic. The integrated version
  instead attaches private review locations to display lines and marks the
  untracked section independently of its text, including after log truncation.
  The actual main-tree TUI control opens the untracked source, returns to the
  diff, restores the terminal and sends no model prompt; a Rust control checks
  that Git-looking untracked content cannot forge a review target. Sequential
  all-feature binary tests pass 282 (8 ignored), no-default pass 69, and strict
  Clippy passes. This is product progress, not a successful model self-development
  run or a matched Codex/OpenCode comparison.

- The same failed colon-path trace showed `inspect_project` spending its second
  named-source slot on nonexistent `src/a.rs` from an example in the task
  prompt. Full now checks up to eight unique named source candidates with a
  confined 16-byte read, previews the first two readable paths, and reports up
  to two unavailable names separately. An actual Full TUI fixture with one
  missing example before a second real source failed before the change and
  passes after it; all nine project-inspection TUI controls pass. Sequential
  all-feature binary tests pass 281 (8 ignored), no-default pass 69, and strict
  Clippy passes. This avoids one observed wasted preview slot; real-model
  adoption and request savings remain unmeasured.

- The failed colon-path self-development trace also showed avoidable first-read
  drift: its prompt named `src/terminal.rs` and later `open_location`, but
  `inspect_project` returned a distant `relative` match because it searched
  early prose immediately after the path before a later named function. Full's
  bundled Lua inspection now searches declaration-shaped underscore symbols
  within 768 prompt bytes after the named path before generic prose words.
  An actual TUI fixture with a `relative` decoy failed on the old binary and
  now locates `fn open_location(` at line 801. All eight project-inspection TUI
  controls, sequential all-feature binary tests (281 pass, 8 ignored),
  no-default tests (69 pass), and strict Clippy pass. This is an offline
  location control; real-model request savings and self-development success
  remain unmeasured. The frozen failed condition is unchanged.

- A distinct preregistered actual Full TUI self-development attempt for opening
  colon-bearing source paths failed before editing. It spent two model requests
  and 17,742 measured tokens of a 70,000-token grant. The previous broker
  preflight compared serialized JSON bytes to remaining model tokens and
  refused the third request; Lua turned that refusal into a runtime error with
  no durable final event. Preserve `hrns-selfhost-open-colon-path-1-{plan,development,interpretation}.json`
  and its protected candidate. The frozen condition is failed and its grader
  was not run; do not retry or regrade it. Ordinary development replaced the
  byte-for-token admission rule with an explicit four-byte-per-token
  estimate and maps a mid-request broker budget refusal to saved `partial`.
  A Rust control covers the observed 70k/17,742 failure shape, and a native
  headless control covers the positive-status-then-refusal path. A separate
  actual Full TUI control verifies that the same mid-request refusal shows a
  saved `partial`, exits cleanly and restores the terminal. Ordinary
  development also fixed Full `/open` for `src/a:b.rs` while retaining `:30`
  jumps and invalid numeric suffix rejection. The actual TUI control failed on
  the old main tree and passes on the repaired main tree, including terminal
  restoration. These post-failure controls do not change the registered
  outcome or prove model self-development. Sequential all-feature binary tests
  pass 281 (8 ignored), no-default pass 69, strict Clippy, ten native headless
  and seven native broker controls pass.

- The failed Git-path self-development attempt crossed its registered 100,000
  token threshold in its last request because the native inference broker only
  checked usage before sending. The strict broker now estimates request tokens
  from serialized bytes against the remaining threshold and caps
  `max_output_tokens` to the remainder, or refuses a request with no input or
  output allowance before contacting the provider. A focused control checks
  the attempted request digest and that a refused request neither spends nor
  reaches the provider. Sequential all-feature binary tests pass 279 (8
  ignored), no-default pass 68, and strict Clippy passes. This is a
  approximate preflight, not a hard measured token or currency ceiling:
  provider overhead and unknown usage can still cross the threshold. The
  frozen failed attempt and its 103,247 measured tokens remain unchanged.
  A native Unix broker process control with a 32-token grant additionally
  verifies the refused request leaves no budget, route receipt or credentials;
  all seven native broker controls pass. This exercises the actual pre-auth
  boundary, still without a paid provider call.

- Full's pipeline report detail now places the recovery action at the report:
  `/pipeline --report REPORT_PATH` opens it directly, and `v` from a job opens
  the same summary. When an external effect is unverified and a suffix is
  pending, `r` queues only a hash-pinned read-back and suffix continuation.
  The action rejects a report changed after display. An actual Full TUI
  control verifies submission with the displayed SHA-256, no suffix replay
  before parent execution, stale-report rejection and terminal restoration;
  the existing typed `/pipeline --resume` control still passes. Sequential
  all-feature binary tests pass 278 (8 ignored), no-default pass 68, and strict
  Clippy passes. Real cloud accounts and real-model parent recovery remain open.

- Trace review of the failed Git-path self-development task found a specific
  source-loss path: `read_many` had returned `src/terminal.rs` twice before
  compaction, but the task prompt did not name that file, so Full's compaction
  supplied no named-source excerpt. Its summary told the model to reread the
  parser instead of editing. Preserve
  `hrns-selfhost-diff-special-path-1-trace-audit.json`. Full compaction now
  infers one code source from actual `read_many`/`inspect_project` results
  when the user names none, prioritizing task-symbol matches and repeated
  reads. In this inferred case, a short later header read does not displace a
  longer source range. The actual Full TUI archive-then-compact regression
  failed before the change and passes after it with no filename in the user
  prompt; the existing two-explicit-source control also passes. All-feature
  binary tests pass 278 (8 ignored), no-default pass 68, and strict Clippy
  passes. This explains and fixes one observed context loss; real-model
  savings and self-development success remain unmeasured.

- A new preregistered Full TUI self-development task for opening Git diff
  paths containing spaces or tabs failed. The sole real-model attempt spent
  10 requests and 103,247 measured tokens, exceeding its 100,000-token
  threshold in the final request. It only inspected source, ended `answered`
  with no diff and no check, and was not functionally graded. Preserve the
  `hrns-selfhost-diff-special-path-1-{plan,development,interpretation}.json`
  evidence and protected candidate; do not retry or regrade this condition.
  Ordinary development then fixed the path parser: remove Git's trailing tab
  separator before display sanitization, decode valid C-quoted paths, and
  continue using confined source opening. A separate actual Full TUI control
  opens line 30 for space and tab names, returns to diff review and restores
  the terminal. Focused Rust parsing, 278 all-feature binary tests (8 ignored),
  68 no-default binary tests and strict Clippy pass. A later main-tree probe
  found the frozen grade script could race when sending two Esc keys together;
  the registered candidate had no edits and was not graded. This main-tree
  control does not change its failed outcome or prove general self-development.

- Full compaction now retains a valid `read_many` complete-file SHA-256
  alongside a named source excerpt. The excerpt explicitly marks a precise
  line-range read as incomplete even when that requested range had no next
  page. This preserves the observed hash for a later guarded edit while
  keeping its pre-compaction, potentially stale status clear. A focused
  compaction control verifies the relevant hash survives, an unrelated later
  read does not replace it, and an edit invalidates the old excerpt. This is
  context retention, not evidence of model adoption or self-development
  success. Sequential all-feature and no-default Cargo suites and strict
  Clippy pass.
  An actual Full TUI session also archived the named source, exited, and was
  compacted in a separate native process; the saved summary retained the
  observed source hash and source symbol. This verifies persistence across
  the TUI and CLI boundary, still without measuring real-model use.

- The native Full TUI now offers `/pipeline --resume REPORT_PATH` for a saved
  failed report. Its report view explains that an unverified external effect
  must be read back before the pending suffix can run. Submission pins the
  report SHA-256; the queue parent checks that binding again. A real PTY
  control verified the queued job and absence of replay before start. Existing
  Web queue controls verified both matching readback and changed/missing Drive
  bytes. An offline fixed-model TUI-to-native-queue six-stage control passed
  with pinned Docker and synthetic S3/Drive services, including a returned
  fault repaired once. These controls do not establish real cloud-account
  operation or real-model self-development. Sequential Cargo suites passed
  (277 all-feature, 68 no-default) and strict Clippy passed. The first
  parallel all-feature run had one credential-redaction test failure; its
  targeted run and the complete serial all-feature suite passed. The cause of
  the parallel failure remains unconfirmed.

- Full's `/diff` review now opens source at a changed hunk with Enter. `n/p`
  selects among hunks even when the whole diff fits on screen; the selected
  hunk is highlighted, and Esc returns from the file pager to the diff. The
  source path still goes through the confined `/open` file reader. An actual
  Full PTY control navigates to a second hunk, opens line 30, returns to the
  review and restores the terminal. Sequential all-feature and no-default
  Cargo suites and strict Clippy pass. This improves human review; it does
  not establish real-model self-development success.

- The failed batched-Lua self-development trace compacted its conversation
  after request 6, then repeated source and test reads before a late rejected
  edit. Full's archive step had already replaced old `read_many` JSON with a
  result artifact reference, so the compaction source extractor could not
  decode the relevant source excerpt. It now reloads only artifacts recorded
  for that session's archived tool calls when preparing a named source excerpt.
  A focused archive-then-compact control retains the exact edit target in the
  summary input and compacted state. All-feature and no-default Cargo suites
  and strict Clippy pass. This fixes a demonstrated information-loss path;
  request savings and self-development success require a distinct registered
  model task and remain unmeasured.

- A distinct preregistered Full TUI self-development attempt for batched bundled
  Lua syntax checks ended `partial` with no source diff. It spent 13 requests and
  125,567 measured tokens, overshooting its 120,000-token threshold in the final
  request. The agent attempted one `edit_many` across Lua product files and a
  Python regression while asking `check_argv` to run a check that did not cover
  both languages; prewrite validation rejected the batch. Preserve
  `hrns-selfhost-lua-syntax-many-1-{plan,preflight,development,interpretation}.json`.
  This registered condition failed; do not rerun or regrade it. The feature was
  then implemented through ordinary development: Full's `lua_syntax_many`
  checks 1-8 distinct Lua paths with the bundled parser and isolates a bad
  file without hiding later receipts. The optional coding catalog exposes it.
  A frozen independent actual-TUI control passes against the integrated main
  tree; this does not change the registered outcome. Full now explains why a
  mixed-language `check_argv` batch is rejected and advises separate checks.
  Sequential all-feature Cargo tests passed 275 (8 ignored), no-default tests
  passed, and strict Clippy passed. Model adoption remains unmeasured.

- Full now records a failed `write`, `edit`, `edit_many` or `apply_patch` call even
  when no source bytes changed. A subsequent `plan.finish` cannot turn that
  failed attempt into `completed`; a later applied edit followed by the normal
  source check can recover. Failed target paths remain pending until those
  paths are edited successfully; an unrelated checked edit cannot clear them.
  Actual Full TUI controls cover the failed edit, the repaired checked edit,
  and an unrelated checked edit that must stay partial. The complete all-feature and no-default Cargo
  suites and strict Clippy passed. During the suite, an existing history
  archival test was corrected to expect the current behavior of retaining the
  two newest tool results; the focused test and complete suite passed.

- The same-call Full check path initially called native `exec` directly after
  an edit, bypassing optional Lua `before_tool` policies and leaving the TUI
  showing only the outer edit during a long command. It now invokes the normal
  policy hooks before the embedded command, revalidates a hook-modified argv,
  and emits nested `exec` start/result events for the TUI and tool history.
  A policy denial preserves the already applied edit but leaves verification
  failed and the final status `partial`. Actual Full TUI controls verify
  visible command events, a selected Lua policy denying embedded exec, and
  no command effect after denial. The check also requires `exec` in a scoped
  agent's tool allowance before the edit starts; a Lua-host control rejects
  such a disallowed check without changing source. This closes the policy and
  scoped-tool bypasses for the embedded check; real-model adoption remains
  unmeasured. All-feature Rust tests passed 275 (8 ignored), no-default passed
  68, and strict Clippy passed.

- Full's same-call `check_argv` now covers `write`, `edit_many` and
  `apply_patch` as well as `edit`. The shared prewrite validation accepts a
  direct check only for all edited source types. The check runs after every
  requested write succeeds; a partial multi-file result retains its applied
  and uncertain paths without running a check. Actual Full TUI controls cover
  all four edit tools, their completion status and a validation failure; a
  Lua-host fault control fails the second multi-file write and confirms zero
  check executions. All-feature Rust tests passed 275 (8 ignored), no-default
  passed 68, and strict Clippy passed. Model adoption and general completion
  reliability remain unmeasured.

- The latest failed Full self-development trace edited on request 14 of 16.
  It had about 12,000 tokens left afterward, below Full's final-report reserve,
  so request 15 offered no `exec`; the model had not batched a check with the
  edit. Full single-file `edit` now accepts optional `check_argv` and
  `check_timeout_secs` when execution is granted. It validates a direct known
  build/test command before writing, runs it only after a successful edit in
  the same tool call, returns its observed result, and feeds that result into
  the existing source-check/finish gate. An actual Full TUI control covers
  success to `completed`, nonzero check to `partial`, failed edit, and invalid
  command with no check execution. Large check output keeps exit metadata in
  the visible result and saves full bytes under a result artifact. Existing
  batched edit/exec controls still
  pass. All-feature Rust tests passed 274 (8 ignored), no-default passed 68,
  and strict Clippy passed. This removes a request boundary for a known check
  on one-file edits. Model adoption and end-to-end self-development success
  remain unmeasured; the extension to other edit tools is described above.

- A new preregistered Full TUI self-development task asked for complete-file
  SHA-256 on content-bearing `read_many` rows, bound to matching receipts
  before and after each read. Its sole real-model attempt edited Lua and an
  actual TUI test, but finished durable `partial` without building or testing
  after the final edit: registered success failed. It used 15 requests and
  145,634 measured tokens within its frozen limits. Preserve the
  `hrns-selfhost-read-many-receipt-1-{plan,preflight,development,grade,
  interpretation}.json` evidence; do not retry or regrade this condition.
  A protected candidate copy built once and passed the frozen independent
  actual-TUI grade once, which does not alter the registered outcome. The
  candidate feature was separately integrated through ordinary review: a
  content-bearing row carries a complete-file hash only when pre/post read
  receipts match; a mid-read change returns an error and is not cached as
  covered. Skipped and byte-page rows do not claim a hash. Tool descriptions
  connect the row hash to guarded edits. An actual TUI regression covers hash,
  skipped row and stale guarded edit; a Lua-host control injects a mid-read
  change. All-feature Rust tests passed 274 (8 ignored), no-default passed 68,
  and strict Clippy passed. Reliable self-development remains open.
  The retained trace made eight `read_many` calls and two edits, with the
  final edit after the last read and no `exec` call. The next improvement must
  change that sequence, then be measured on a different registered task; the
  frozen failure remains terminal.

- Full's source-read progress advice now counts a `read_many` source path only
  when the tool actually returned source content; an empty already-covered
  range no longer looks like another read. The unchanged-inspection feedback
  also covers `read_many`, `search_many` and `inspect_project`, requiring the
  repeated result to be visible in the current request before notifying the
  model. Lua controls and two actual Full TUI `read_many` controls pass;
  all-feature Rust tests passed 273 (8 ignored), no-default passed 68, and
  strict Clippy passed. This corrects the model's feedback on repeated reads;
  a distinct registered real-model task was run afterward as described above.

- The native parent now binds its policy identity to the exact selected Lua
  source loaded at startup and rechecks that file before each later job
  selection. A changed file stops the parent without claiming the next queued
  job. An actual daemon process control confirms the stop and queued result;
  all-feature Rust tests passed 272 (8 ignored), no-default passed 67, and
  strict Clippy passed. Already running effects retain their existing owner
  and unknown-outcome handling; this is not a distributed owner fence.

- The native parent's policy identity now includes the bounded contents of a
  selected `--daemon-policy` Lua file. Editing that file at the same path
  changes the identity used by Web submission and parent recovery; a missing
  file fails the check. A focused regression, all-feature Rust suite (272
  passed, 8 ignored), no-default suite (67 passed), and strict Clippy passed.
  This detects policy drift; it does not provide cross-host authentication or
  make an already running Lua policy reload automatically.

- Full's registered tool schemas measured about 25.8 KiB of compact JSON;
  the optional coding recipe's initial offer is about 15.5 KiB across 20
  tools. `--list-tools` previously displayed every registered tool even when
  this recipe would hide specialist schemas from the model. A read-only
  catalog hook now lets that recipe expose its actual initial offer through
  the CLI without invoking normal request hooks or changing dispatch
  authority. An ordinary native CLI control verifies `edit_many`, `exec` and
  `toolset` are listed while `run_pipeline` is initially hidden; the unfiltered
  Full list still contains it. All-feature Rust tests passed 271 (8 ignored)
  with one test thread, no-default passed 67, and strict Clippy passed.
  This fixes inspection of the initial catalog; it does not prove model cost
  or completion improvement.

- The line-selected `edit_many` trace exposed a compaction miss: the saved
  source note for `eval/test_native_terminal.py` favored a later short read
  of its imports over an earlier read containing the `edit_many` regression
  location. Full compaction now prefers the latest read containing a task
  symbol such as `edit_many` within each edit epoch. A later direct edit or
  command-declared observed path invalidates older source excerpts, including
  edits retained outside the compacted portion. A Lua control covers both
  task-relevant retention and stale excerpt removal. All-feature Rust tests
  passed 271 (8 ignored) with one test thread, no-default passed 67, and
  strict Clippy passed. This improves the retained evidence but has no new
  real-model cost or completion measurement; the frozen failed trial remains
  terminal.

- The line-selected `edit_many` real-model trace still spent two requests
  reading source after its first edit, then made its final edit with about
  22,453 measured tokens left before the request. Full's earlier verification
  warning threshold could miss that point and leave only a final-report
  request. The work-progress advisory now triggers within two recent input
  contexts plus 8,192 tokens and explicitly tells the agent to put a known
  focused `exec` immediately after an edit in the same response when needed.
  A Lua control covers the trace-shaped remaining allowance (22,453 tokens),
  including one-time request rebuild behavior. All-feature Rust tests passed
  270 (8 ignored) with one test thread, no-default passed 66, and strict
  Clippy passed. This is guidance, not an executed check or measured real-model
  improvement; do not rerun the frozen failed condition.

- A distinct preregistered Full TUI self-development task asked for
  line-selected `edit_many` replacements. Its single real-model attempt
  changed `lua/tools.lua` and added a TUI test, but ended durable `partial`
  without running checks after the final edit. The broker measured 13 requests
  and 132,262 tokens, over the frozen 130,000-token threshold. The registered
  outcome is failed; preserve the `hrns-selfhost-edit-many-line-{plan,
  preflight,development,grade,interpretation}-1.json` evidence and do not
  retry/regrade it. A separate copy of the protected candidate built once and
  passed the frozen independent actual-TUI functional grade once; that does
  not alter the registered outcome. The candidate feature is integrated
  through ordinary review: Full `edit_many` accepts per-change `at_line` for
  a repeated literal and prevalidates the entire batch before writes. Its
  candidate-authored TUI test had an invalid final fixture response; after
  correction, the actual TUI control passes selected, same-line ambiguous,
  absent-line and no-selector cases. All-feature Rust tests passed 270 (8
  ignored) with one test thread, no-default passed 66, and strict Clippy
  passed. Reliable self-development remains open.

- Full `edit_many` now passes each optional expected source SHA-256 through
  to the host write guard, in addition to its existing up-front validation.
  A deterministic Lua-host unit control changes the first file after both
  reads and verifies the guarded write is refused with no tool-applied file.
  All-feature Rust tests passed 270 (8 ignored) with one test thread,
  no-default passed 66, and strict Clippy passed. This narrows a stale-read
  window but is not compare-and-swap against unrelated writers that ignore
  the workspace lock. No new real-model attempt was run.

- Full now retains a failed direct source-check result after an edit, even
  when a valid bundled Lua syntax receipt had already cleared the syntax
  gate. An explicit finish stays `partial` until a later recognized direct
  check succeeds. An ordinary actual TUI control covers failure and recovery
  using fixed local command fixtures. The all-feature Rust suite passed 269
  tests with one test thread, the no-default suite passed 66, and strict
  Clippy passed. The first parallel all-feature run had one unrelated storage
  lock test failure; that test passed alone and the serial suite passed.

- Full can now put a known focused check immediately after a source edit in
  one model response. Its tool calls already run sequentially; the prompt now
  states this explicitly. If any source edit fails, subsequent exec calls in
  that response are answered as not executed, even if another edit succeeds.
  Ordinary actual TUI fixtures verify successful edit/check, failed
  edit/skipped check, and observed check followed by explicit completed
  status, including file effects and journal receipts. The
  all-feature Rust suite (269 passed, 8 ignored), no-default suite (66
  passed), and strict Clippy pass. This reduces a request boundary for the
  known-check case; no real-model cost or completion improvement has yet been
  measured, and Full v1 remains open.

- The guarded-edit Full trial shows one more concrete inspection miss: its
  prompt named `edit in lua/tools.lua`, but `inspect_project` required a
  seven-character task word and returned an `optional` prose match instead of
  the short `edit` tool declaration. Full now searches the declaration form
  of a short name immediately before a named source path, while preserving
  existing underscore-symbol and after-path hints. An ordinary actual TUI
  regression locates the `edit` declaration at line 801 despite an earlier
  `optional` decoy; all eight focused inspection controls pass. This is an
  offline discovery improvement, not a measured increase in model completion.

- A new preregistered Full TUI self-development attempt for guarded single-
  file `edit` made a real `lua/tools.lua` change and received a valid bundled
  Lua syntax receipt. It stopped `partial` without adding or running the
  requested actual TUI regression or build: registered success failed. The
  broker measured 13 requests / 116,356 tokens under the frozen 14-request /
  120,000-token thresholds. Its protected candidate built once in a separate
  grade copy and passed the frozen actual-TUI functional checks, but that does
  not change the failed self-development result. Preserve the
  `hrns-selfhost-edit-receipt-{plan,preflight,development,grade,
  interpretation}-1.json` evidence and do not retry or regrade the condition.
  The reviewed candidate is integrated through ordinary development: Full
  `edit` accepts an optional exact original-file SHA-256, checks it against
  the bytes read and passes it to the host's write guard. Full also offers a
  confined `source_receipt` tool in its normal coding catalog, so a model can
  obtain that hash without shell or another runtime. Actual TUI and Standard
  controls cover matching, stale, malformed and unguarded edits. The host's
  check is not a compare-and-swap against unrelated processes that ignore
  the workspace lock. Reliable end-to-end self-development remains open.

- The failed duplicate-range Full run spent almost all of its 56,122 measured
  tokens on repeated request input; its normal tool-call outputs were short.
  Full's existing tool-result archive previously waited for five results and
  32 KiB of state, so early broad inspections were sent again before archival.
  It now starts after three results when the state reaches 24 KiB, retaining
  the two newest results and saving older full bytes under `result_read` IDs.
  Archived `inspect_project` results keep their bounded source-line hints in
  the active context. Actual TUI controls verify original journal evidence,
  private artifact retention, a reduction of over 7 KiB for one old result,
  and retained target line 801. A source text containing a forged
  `result_read` marker no longer substitutes for a saved artifact. This is an
  offline context-cost improvement;
  a real-model cost or completion improvement has not been measured.

- The failed duplicate-range self-development trace began with a prompt of
  the form `read_many in lua/tools.lua`. `inspect_project` only searched task
  words after the filename, so it omitted the named symbol's line hint even
  though the source was long and explicitly named. Full now checks bounded
  underscore-style symbols immediately before the path first, then the
  existing after-path task words. An ordinary actual TUI regression locates
  `read_many` at line 801 in a long named source; all six focused inspection
  controls, 268 all-feature and 65 no-default Rust tests, and strict Clippy
  pass. No frozen failed condition was retried. Whether this gets a real
  model from inspection to editing remains unproved.

- A distinct preregistered Full TUI self-development task asked `read_many`
  to avoid returning an exact duplicate range twice in one call. Its sole
  real-model attempt inspected source, compacted once, then made no edit or
  check. It ended `answered` with an honest unfinished report: registered
  success failed. The broker measured 7 requests / 56,122 tokens within the
  frozen 10-request / 60,000-token threshold. No candidate existed, so the
  independent grade was not run; preserve the
  `hrns-selfhost-read-many-duplicate-{plan,preflight,development,
  interpretation}-1.json` evidence and do not retry or regrade it. Ordinary
  product development then added same-call duplicate coverage with a fresh
  file receipt before suppressing bytes. Two actual TUI controls cover exact
  duplicates, clipped ranges, explicit repeat, another file and terminal
  restoration. The separate offline functional control passes; 268
  all-feature and 65 no-default Rust tests plus strict Clippy pass. General
  self-development reliability remains unproved.

- The same failed Full trace exposed a second inspection loss at compaction:
  the machine-retained named-source excerpt clipped only from the end, so a
  later source symbol disappeared even after its exact range had been read.
  Compaction now retains the beginning and end of a long named-source read
  with an explicit omitted-middle marker. A Lua runtime regression verifies
  that the later target symbol reaches both the summarizer input and saved
  context; 268 all-feature and 65 no-default Rust tests plus strict Clippy
  pass. This preserves observed source context but does not prove a real
  model will make the next edit or finish self-development.

- The failed `search_many` self-development trace showed why Full spent its
  inspection budget without editing: `inspect_project` returned two long
  source prefixes but omitted both task-word line hints after its 16 KiB
  output allocation filled. Source previews now leave room for those hints.
  An ordinary actual TUI control with two long named sources, a long README
  and a build manifest returns both bounded line-numbered hints; five focused
  native inspection cases, 267 all-feature and 64 no-default Rust tests, and
  strict Clippy pass. This is an offline inspection fix, not evidence that a
  real model now completes the self-development task. The frozen failed
  condition remains terminal.

- A distinct preregistered Full TUI self-development task for explaining
  `search_many` truncation failed its sole attempt: the agent made nine
  inspection/command calls, one compaction, no edit or check, then saved an
  honest `answered` result saying work was unfinished. The automatic broker
  measured 11 requests / 119,748 tokens under the frozen 120,000 threshold,
  with the normal 32,768 per-response output ceiling and no broker error.
  No candidate existed, so the independent grade was not run. Preserve the
  `hrns-selfhost-search-truncation-{plan,preflight,development,
  interpretation}-1.json` evidence and protected source; do not retry or
  regrade this condition. The feature was then integrated through ordinary
  development: Full `search` and each successful `search_many` row now report
  `listing_truncated` separately from a result/output cap, while Standard's
  search result is unchanged. Actual Full TUI and Standard headless controls,
  267 all-feature and 64 no-default Rust tests, and strict Clippy pass. The
  inspection-to-edit transition remains unreliable.

- The Full budget-stop control now continues across the actual TUI session:
  a zero-budget local broker saves `partial` without any model request, the
  reopened TUI restores that status, and a newly granted broker allowance lets
  `/continue` consume one fixed model response and save `answered`. This is a
  local fixed-response control, not a real-model recovery. Invocation-local
  counters for output-length retries, discarded cut replies and oversized
  replies now reset on a new prompt or `/continue`; a pending source-check
  requirement remains intact across resume. The focused Lua control, 267
  all-feature and 64 no-default Rust tests, actual TUI control and strict
  Clippy pass. General self-development reliability is still unproved.

- When the native broker reports an exhausted request or token threshold at a
  Full turn boundary, the session now saves a model-independent `done` event
  with `status=partial` and `source=budget` before returning. It does not mark
  the session completed or make another model request. The TUI retains the
  partial status alongside the nonzero worker exit and restores it on reopen;
  headless/queue paths still report the broker budget stop. A real Full PTY
  control with a zero-budget Unix broker verifies the saved event, no model
  call and display. After a fresh broker grant, the same saved session reopens,
  `/continue` consumes one fixed model response and records `answered` after
  the earlier `partial`. All-feature 266 tests, no-default 63 tests and
  strict Clippy pass. This improves truthful handoff at a budget boundary; it
  does not create a hard cumulative token or filesystem quota.

- The latest failed Full trial's saved TUI showed a generic provider stream
  failure after its successful build. The protected broker scratch was removed
  by the evaluator, so that trial cannot distinguish a network fault from an
  SSE `response.incomplete`; do not relabel its cause or retry it. The broker
  now treats `response.incomplete` as a terminal nonretryable outcome. It
  discards partial tool items, records measured total usage when available,
  keeps an estimate otherwise, and labels a known `max_output_tokens` reason
  separately. An actual Full TUI fixture confirms the distinct exit text and
  absence of a final event; 266 all-feature and 63 no-default Rust tests plus
  strict Clippy pass. Future registered Full runs also retain only the broker's
  sanitized failure kind and request number before evaluator scratch cleanup;
  the previous trial's missing detail cannot be recovered. This improves
  failure accounting and diagnosis, not
  coding reliability or a strict cumulative cost cap.

- A new distinct preregistered Full TUI self-development task asked for
  `inspect_project` hints on the second explicitly named long source. Full
  edited `lua/standard.lua` and added an actual TUI regression, then ran a
  successful Cargo build. Its next provider stream failed without a retry, so
  no durable final event exists: registered success failed. The broker counted
  11 requests / 151,126 estimated tokens, above the frozen 120,000 pre-request
  threshold. The exact upstream fault is unknown. A separate retained grade
  copy built once and passed all six frozen actual-TUI functional checks;
  this does not turn the failed Full run into success. The reviewed candidate
  is integrated: `additional_matches` now gives bounded line-numbered task
  words for the second source. Five native inspection cases, 263 all-feature
  and 63 no-default Rust tests, and strict Clippy pass. Preserve the
  `hrns-selfhost-second-source-{plan,preflight,development,grade,
  interpretation}-1.json` evidence and protected candidate; do not retry or
  regrade this condition. Reliable self-development and a strict cumulative
  cost cap remain open.

- A preregistered one-attempt real-model transport smoke now confirms that
  ordinary Full TUI accepts the explicit Responses output field through its
  automatic broker: `gpt-6.1-sol` returned the exact short marker in one
  measured request / 1,792 tokens / 16.37 seconds. The saved broker policy
  records the parent-selected 4,096 generated-token ceiling, the durable
  result is `answered`, and the terminal restored without an approval wait.
  The generic self-development runner reports its source-edit checks false
  because this was a no-edit transport smoke; the separately registered
  transport gate passed. This does not establish coding reliability or a
  strict cumulative/currency cap. Preserve the three
  `hrns-full-output-live-smoke-{plan,development,interpretation}-1.json` files;
  do not retry this condition.

- Full's automatic Responses route now sends `max_output_tokens` and binds it
  to the trusted broker's output ceiling. Full defaults to 32,768 generated
  tokens per response, including reasoning; an explicit lower config passes
  through. Minimum/Standard retain their 2,048 default. The broker rejects a
  request above its parent-selected ceiling before provider delivery and
  requires the field on the strict route. Native TUI policy, Rust validation,
  Unix broker and HTTP gateway controls pass; the Unix process control verifies
  that a request above a parent-selected 1,024-token ceiling does not charge
  the budget, while a request at that ceiling reaches the empty-auth check.
  The ARM VM fixture sends the same strict request shape. This bounds each
  generated response; the cumulative input+output allowance still uses its
  pre-request threshold and can overshoot on a final request. No new live
  self-development success is implied.

- A second distinct preregistered Full TUI self-development task, improving
  `inspect_project` itself, also failed its sole attempt. The agent made 11
  inspection/command calls, one compaction, no edit or test, and ended truthful
  `answered`. It used 13 requests / 150,725 measured tokens, 725 above the
  frozen pre-request threshold. Its `search_many` for `target_source` under
  `eval` returned no matches with `truncated=true`: the bounded recursive
  listing entered `eval/evidence` before seeing the shallow native TUI test.
  No candidate existed, so the independent grade was not run. Preserve
  `hrns-selfhost-project-inspection-{plan,development,interpretation}-1.json`
  and its protected cache source; do not retry or regrade this condition.
  The native file listing now visits direct files before nested directories;
  an actual binary control finds the shallow TUI test despite 2,100 evidence
  files. General self-development reliability remains unproven.

- Full `inspect_project` now adds up to four bounded matching lines from a
  long source file explicitly named in the request. It searches a few task
  words immediately after that filename and gives line numbers for precise
  follow-up reads; short files keep their existing preview. A real Full TUI
  fixed-response control locates a relevant function at line 801 without
  broad rediscovery. The inspection-to-edit progress notice also now asks
  the agent to choose an edit, one exact missing range, or an honest partial
  result after repeatedly reading the same source. These changes address the
  observed failed self-development trace but have not yet improved a measured
  real-model outcome.

- A distinct preregistered Full TUI self-development condition for the
  pipeline recovery follow-up failed its sole inference attempt. The agent
  made nine inspection calls, one compaction, no edit or check, and ended
  truthful `answered`. It used 11 requests / 109,756 measured tokens, above
  the frozen 100,000-token threshold because the cap is enforced before a
  request. The terminal restored, the broker was automatic, and there was no
  approval wait. No candidate existed, so the independent native grade was
  not run. Preserve `hrns-selfhost-pipeline-recovery-{plan,development,
  interpretation}-1.json` and the protected cache source; do not retry or
  regrade this condition. The feature and its passing reference grade were
  integrated separately. This confirms Full's inspection-to-edit transition
  remains unreliable; measure changes with a distinct registered task.

- Queue completion follow-ups now include a bounded
  `pipeline_recovery_receipt` when a native pipeline stopped at a declared
  unverified effect with a pending suffix. It names only the report and step
  IDs, never remote URLs or credentials, and points the agent to
  `queue_pipeline_resume` after inspecting the cause. A failed or mixed step
  is not presented as a resumable suffix. The actual Web → parent → local
  Drive mismatch control confirms the saved follow-up contains this receipt.

- Native Web Fleet now exposes a typed pending-tail pipeline resume. The Web
  report preview supplies a SHA-256; queue submission freezes that report as
  an input binding, and the parent rechecks it before Lua reconciliation.
  Actual Web → queue → parent → Drive read-back controls show a previously
  mismatched remote object becoming verified and only the pending suffix
  child running. A still-mismatched object returns `blocked` with no suffix;
  a locally changed report fails before Runtime. The visible browser button
  was exercised in Chrome. These are local HTTPS/mock model controls, not
  real-account acceptance or reconciliation of undeclared effects.
  Full's `queue_pipeline_resume` tool now submits the same hash-pinned resume
  from an agent turn while the foreground owns the workspace. An actual Web
  agent → queue → parent → local Drive read-back control verifies that only
  the pending suffix runs after the remote bytes match.

- Full's `edit` now accepts an optional exact `at_line` for the primary and
  additional replacements. A repeated literal can be selected using the line
  returned by `read_many`; another match on that same line still fails. All
  replacements validate against the original file before one write. The
  actual-binary CLI control covers ambiguous, wrong-line, selected-line and
  same-line cases; all 111 all-feature CLI tests and strict Clippy pass. This
  directly addresses a failed edit in the registered self-development trace,
  but a new real-model condition must measure its practical benefit.

- Full's atomic `edit` now identifies the failing replacement number for an
  unchanged or missing literal. An ambiguous literal reports the two matching
  source lines and directs the agent to add unique context or use
  `apply_patch`; validation still writes nothing. This targets the two observed
  edit failures in the registered repair-receipt self-development run. Focused
  actual-binary CLI controls and strict all-feature Clippy pass. Its benefit
  to real-model completion remains unmeasured and needs a distinct task.

- A distinct, preregistered Full TUI self-development condition for repair
  report byte receipts failed its sole inference run. Plan 1 was rejected by
  preflight before inference because a copied CLAUDE.md digest was too short;
  preserved plan 2 passed preflight and used 12 requests / 140,247 measured
  tokens. Full inspected relevant code but both atomic `edit` attempts failed
  validation (one unchanged replacement, then a repeated literal), saved no
  source change or check, and ended truthful `answered`. No independent grade
  was run without a candidate. The terminal restored and broker was automatic.
  Preserve `hrns-selfhost-repair-report-hash-{plan-2,development-2,interpretation-2}.json`
  and its protected source; do not retry or regrade this condition. The source
  feature was already integrated separately. Improve edit error guidance and
  measure it only with a distinct preregistered task.

- The parent now records SHA-256 of both saved failure and accepted-training
  reports with each repair plan. Web/TUI submission and parent dispatch require
  the exact report bytes as well as kind/run identity; legacy path-only plans
  fail closed. Native TUI and Web controls change a report to another valid
  JSON object with the same identity after queueing and confirm the child never
  starts. The four targeted native repair controls pass, all-feature Rust
  tests pass 261/269 (eight ignored), no-default tests pass 62/62, and strict
  Clippy passes. This pins local evidence; it does not prove remote effects
  safe to repeat.

- The native Web editor → repair-origin queue submission → always-on parent
  path now has a dispatch-time mutation control as well. A saved repair source
  and plan are visible in Web, the Web API queues the recorded followup while
  the parent is stopped, then the source failure report changes. The resumed
  parent records the followup failed before a child output tree or pipeline
  report appears; Web shows that failure on both the followup and source job.
  The test uses a synthetic saved repair source and fixed fixture replies, so
  it does not establish Web model-generated revision or real external-effect
  reconciliation.

- A native Full TUI → repair-chain queue → accepted builder revision → saved
  suffix continuation control now stops the queue parent before the followup,
  changes the original failure report, then resumes it. The parent records a
  failed followup before a suffix report or output tree exists, and the TUI
  receives one saved-result followup. The unchanged-report success control
  also passes. Both use fixed fixture model replies; this validates the actual
  parent dispatch path, not live-model repair or Web submission.

- The always-on parent now rechecks a queued repair continuation's source
  outcome, saved failure/training reports, recorded plan bytes and pinned
  snapshot after acquiring the workspace for dispatch. If a report or plan
  changed during queue wait, it fails before child dispatch. The same check
  runs at submission. A focused mutation control passes; serial all-feature
  (261 passed, eight ignored) and no-default (62 passed) Rust suites plus
  strict all-feature Clippy pass. This closes a queue-wait gap, not external
  effect assessment or real-model repair acceptance.

- The TUI's automatic queue follow-up now marks a repair plan runnable only
  when the source job durably returned `plan_ready`. Previously a plan attached
  to a failed or unknown source could be advertised as ready even though the
  queue correctly rejected its submission. The focused TUI control and strict
  all-feature Clippy pass. This is a status-truth fix, not runtime effect
  reconciliation or a live repair acceptance.

- The six-stage local-cloud workflow now passes through actual native Web →
  queue parent → six children, using the four retained generated Lua sources
  and two prepared storage wrappers. The Web turn allocates five Drive IDs,
  freezes the S3/Drive effect declarations and queues the pipeline; the parent
  runs browser/mTLS/PDF → JSON → CSV → DuckDB → signed S3/OAuth Drive, and the
  Web agent consumes the saved queue result. A separate parent process then
  authenticates and reads back the cloud objects; independent SQL, schema,
  digest, ID and folder checks pass. Normal, first-PDF 503 and short portal
  session cases all pass. The installed Docker image was used for all 27
  native cloud module tests, with no skips. An initial all-module run stalled
  when the test held the queue parent stopped across the long Web preparation;
  preparing in a separate Web turn shortened that artificial stop, and the
  complete suite passed. This is fixed-response local mock evidence, not live
  model-generated repair, real account acceptance or cross-host takeover.

- Web pipeline read/save and `queue_pipeline` now validate declared S3/Drive
  effects against the configured parent broker's redacted action catalog.
  Previously the Web preflight Lua host had no broker capability and refused
  every effect-bearing queue submission even when the direct Full path worked.
  The validation-only host accepts only `list_actions`; it cannot send a
  network request. Actual Web → native queue parent → Minimum child controls
  now cover verified Drive continuation and changed remote bytes stopping the
  suffix, followed by the Web agent's saved-result follow-up. An ungranted
  Drive action is rejected in the Web editor. Credentials stay absent from
  Web events, reports and workspace content in these local HTTPS/OAuth tests.
  The 24 native cloud tests pass with three installed-image cases skipped;
  serial all-feature and no-default Cargo suites and strict Clippy pass.
  This remains same-host mock-cloud evidence, not real-account or cross-host
  takeover acceptance.
  A further queue control removes the Drive action after accepted submission
  while the daemon is stopped. The resumed parent revalidates current broker
  authority, records the job as failed before creating a pipeline report or
  dispatching a child, and the Web agent receives that saved result.

- The actual native Web → Full parent → two Minimum children path now has
  HTTPS/OAuth Drive-effect controls. A matching remote file is read back for
  bytes and metadata before the suffix runs; changed remote bytes leave the
  suffix pending with `effect_unverified`. The Web fleet view reflects both
  outcomes. The controls inspect Web events, reports and workspace files for
  exposed credentials. Both targeted native tests pass. These are fixed
  fixture replies and a local cloud mock, not model-generated revision, queue
  takeover, or real-account acceptance. The complete native cloud module
  passes 20 tests with three installed-image cases skipped in this environment.

- A distinct, preregistered Full TUI self-development task for bounded
  `search_many` results passed its sole run on an older source snapshot with
  an explicit target path. Full edited Lua and the CLI test, ran two focused
  tests after the final edit, inspected its diff, saved durable `completed`,
  and restored the terminal without an approval wait. It used 10 requests /
  91,630 measured tokens inside the frozen 12-request / 150,000-token bound.
  The independently frozen actual-binary CLI test passed once on a separate
  build of the retained candidate. Preserve
  `hrns-selfhost-search-cap-{plan,development,interpretation}-1.json` and its
  protected cache source/grade copy. The equivalent feature was already
  integrated by ordinary product work; the evaluated candidate was not merged.
  This one explicit-path success does not prove reliable general self-development
  or matched Codex/OpenCode quality; the earlier failed conditions stay failed.

- The independently registered scoped-CLAUDE Full self-development task failed
  its sole run. Full used 6 requests / 62,344 measured tokens and five
  inspection calls, made no edit or check, and saved `answered`. The ordinary
  terminal restored, its broker was automatic, and no approval wait occurred.
  No candidate existed, so the frozen actual-binary grade was not run. Preserve
  `hrns-selfhost-scoped-rules-{plan,development,interpretation}-1.json` and the
  protected cache source; do not retry or regrade this condition. A broad
  `search_many` produced about 16 KB of results early in the run. Full now
  returns at most 12 matches per search query by default, with explicit
  `truncated=true`; callers can request up to 64. The native CLI control covers
  the default, expansion and independent later queries. This has not yet been
  measured in a real-model run. The scoped-CLAUDE product feature itself was
  implemented and tested independently of the failed self-development attempt.
  Sequential all-feature and no-default Cargo suites and strict Clippy pass
  for the search limit change.

- A newly preregistered Full TUI self-development attempt for static-token
  Drive pipeline effects failed its sole run. The actual terminal restored and
  no approval wait occurred, but Full made five inspection calls (including
  three `read_many` calls), one compaction, no edit and no check, then saved
  `answered`. It used 7 requests / 58,848 measured tokens within its frozen
  12-request / 65,000-token envelope. No candidate existed, so the independent
  native HTTPS grade was not run. Preserve
  `hrns-selfhost-drive-static-effect-{plan,development,interpretation}-1.json`
  and its protected cache clone; do not retry or regrade this condition.
  This is another observed failure of Full self-development, not evidence that
  the static-token feature is unnecessary. Separately, ordinary product work
  added a Drive `external_effects.token` secret-name option. The parent requires
  the exact configured placeholder and origin, uses it for both media and
  metadata GETs without OAuth refresh, and leaves the token value in the
  broker. Native HTTPS tests cover valid static continuation and rejection of
  an ungranted name before child dispatch. All 23 cloud/Drive native tests
  (including the installed Docker six-stage cases), sequential all-feature
  and no-default Cargo suites, and strict Clippy pass. These ordinary tests do not change
  or regrade the failed frozen self-development result.

- Full now includes a root `CLAUDE.md` in its refreshed project-instruction
  context when root `AGENTS.md` explicitly references it. The read is capped
  at 3 KiB and marks omitted or unreadable content; Minimum and Standard keep
  their prior prompt budget. A Full actual-binary control confirms the rule is
  present on the first request and a changed file replaces stale instructions
  on resume. In the failed static-token trace, Full reread `CLAUDE.md` before
  and after compaction even though the file was only 2 KiB. This change
  removes that need in future runs; it has not yet improved a real-model score.
  The all-feature serial suite, no-default suite and strict Clippy passed after
  this change. A default-parallel all-feature run hit an isolated storage-lock
  test failure; that test passed in isolation and in the serial suite.
  A scoped `AGENTS.md` that references `CLAUDE.md` now also includes the file
  from its own subtree, with the same subtree label and shared bounded context
  budget. An actual Full-binary control verifies that edits replace stale
  scoped content on resume. This still needs a fresh real-model measurement.

- Full's `inspect_project` source preview now records the visible, hash-checked
  line prefix for `read_many` in the same session. A following read of that
  unchanged prefix reports it as already covered; `repeat=true` still returns
  the bytes, and a changed file hash invalidates coverage. An actual Full
  binary control exercises preview, skipped read and explicit repeat. The
  failed static-token attempt had previewed source before rereading it; this
  optimization has not yet been measured with a real model.

- Declared pipeline external-effect gates now cover Drive as well as S3.
  A Drive declaration freezes a pre-generated ID, expected name, sole parent
  folder, OAuth action and source input before children start. The parent
  authenticates, reads media SHA-256/bytes and metadata, and blocks the suffix
  unless all match. A later resume can refresh the parent token and recheck
  without reuploading. Native HTTPS/OAuth controls cover success, wrong name,
  wrong folder, changed bytes and recovery. The six-stage native cloud mock
  now binds five generated Drive IDs and the S3 key before starting children;
  all six declared effects were read back before pipeline completion. Its
  normal, flaky-PDF and expiring-portal-session cases pass with the installed
  Docker tool image, generated first four plugins and prepared storage plugins.
  This remains an opt-in declaration;
  real Google accounts and a general effect ledger are not verified.

- Native pipeline steps can now declare S3 `external_effects` bound to one
  declared input and exact object URL. The parent requires a signed GET with
  matching SHA-256 and byte count before dispatching the suffix; uncertainty
  records `effect_unverified` without replay. Resume rechecks completed
  declared effects before publishing a new owner checkpoint. Actual native
  HTTPS/SigV4 controls cover verified continuation, mismatched remote bytes
  blocking the pending suffix, and a changed object blocking resume while
  preserving the report. A non-signing action is rejected before child start.
  When a stopped `effect_unverified` row's saved local artifacts remain valid
  and the object later matches, resume promotes it and runs only the pending
  suffix; a native control observed two GETs and no PUT replay.
  This is opt-in S3 coverage and not a general effect ledger, real-account
  acceptance, or proof that undeclared effects are absent.

- The S3 upload recipe now has `s3_reconcile_upload`, a signed parent-broker
  GET that compares remote SHA-256 and byte count to a local source without
  replaying an uncertain PUT. Native HTTPS/SigV4 controls cover matching bytes,
  changed bytes and a missing key; only the single explicit PUT was sent.
  This and the Drive read-back tool are local recovery primitives, not yet
  a pipeline-level external-effect gate or real-account acceptance.

- The bundled Drive upload recipe now includes `drive_reconcile_upload` for
  a pre-generated ID. Parent-broker GETs compare remote media SHA-256 and
  byte count with the local source, then check ID, name and sole parent folder.
  A native HTTPS/OAuth mock control verifies a matching object, wrong name,
  missing ID and changed local source without additional uploads. This gives a concrete read-only
  recovery tool for an uncertain Drive create; it does not yet gate native
  pipeline suffix continuation, prove absent side effects or cover a real
  Google account. S3 and general external-effect reconciliation remain open.

- Full compaction now clears `read_many`'s prior coverage after discarding old
  conversation results. Otherwise a source range read before compaction could
  return an empty `already_read_through` response when the model needed the
  discarded bytes again. An actual Full binary test reads the same source
  before and after compaction and verifies the second call returns its body.
  Sequential all-feature, no-default and strict Clippy pass. This addresses
  one repeated-inspection cause; real-model self-development remains unmeasured.

- A new preregistered Full TUI self-development task for repair-report
  presence **failed** its sole attempt. Full made eight inspection calls over
  ten model requests, repeatedly reading the target source, but made no edit
  and saved `answered`. Measured usage was 90,567 tokens, 567 above its frozen
  90,000 threshold. The terminal restored and did not wait for approval. No
  candidate existed, so the independent grade was not run. Preserve
  `hrns-selfhost-report-presence-{plan,development,interpretation}-1.json` and
  its protected worktree; do not retry or regrade this condition. Wide source
  reads were clipped by Full's 8 KiB result allocation, which may have
  contributed but is not established as the sole cause. Ordinary development
  now gives Full 16 KiB per tool result so four source excerpts can be more
  useful; Minimum and Standard remain at 8 KiB. This change has not been
  measured in a new real-model task. An actual Full binary returned four
  source excerpts in a result above 8 KiB and within 16 KiB; sequential
  all-feature 261/8 ignored, no-default 62 and strict Clippy pass.
  Full's first `inspect_project` now previews up to two distinct source paths
  explicitly named in the request, within its existing result allocation.
  The second appears as `additional_source`; the earlier `target_source`
  remains intact. An actual Full TUI fixture confirmed both named files and
  retained the one-file and long-README behavior. Compaction now carries both
  named source excerpts in its summary input and saved summary, preferring
  a newer partial read over an earlier complete read of the same path. Fixed
  response actual-binary controls cover both stages and the earlier single
  source behavior. This addresses the failed trace's two named target files
  but has not been measured with a real model. Full's new 16 KiB default also
  narrows automatically to half of an explicitly smaller context when the
  caller did not set `tool_output_bytes`; an explicit oversized value still
  fails validation. The serial all-feature bin 261/8 ignored, CLI 109,
  no-default 62 and strict Clippy pass.

- A returned repair source with `plan_ready` now needs positive native queue
  evidence before a suffix followup: exactly matching, distinct failed-pipeline
  start intents and returned reports for its recorded plans. Missing, extra or
  duplicate intents and reports remain an unknown possible suffix start. The
  TUI and Web result share this native assessment, and Web hides the repair submission action
  when it is unknown. Focused queue and actual-process Web/TUI repair controls
  pass; serial all-feature 261/8 ignored, no-default 62 and strict Clippy
  pass. This blocks unsafe continuation; it does not reconcile remote effects.
  Chrome Web acceptance on a local native server also confirmed the saved
  source result hides “Queue recorded repair” and explains the unknown
  continuation when its start intent is missing; after restoring the matching
  intent, reopening the result shows the action. This was a synthetic saved
  queue record, not a live remote-effect reconciliation.
  The queue now also requires the saved failed-pipeline and training reports
  to be present in the confined workspace with matching kind and run identity.
  Web and TUI use this same result field; missing or identity-mismatched local reports
  suppress repair submission. Focused native and actual-process Web controls
  pass. Report availability does not prove an external effect absent.

- Full compaction now preserves a bounded read excerpt for the source path
  explicitly named in the latest user request. It selects an actual earlier
  `inspect_project` or `read_many` result, labels the bytes as untrusted and
  possibly stale, and puts them both in the compaction model input and the
  resulting conversation summary. This addresses the failed newline-task
  trace where compaction retained only lines 29–41 of `lua/patch.lua` and the
  worker reread source instead of editing. A fixed-response actual-binary
  control proves the named source suffix survives both stages within the
  context allocation. Serial all-feature 261/8 ignored plus 108 CLI,
  no-default 62 and strict Clippy pass. Real-model edit completion remains
  unmeasured; do not retry either failed frozen self-development condition.

- Full's system prompt now recognizes successful post-edit Lua syntax receipts
  from built-in editors and asks for a separate `lua_syntax` call only when the
  receipt is absent, invalid or unbound. Auto syntax results are bound to the
  bytes supplied to the write: a changed hash or source above the bounded
  512 KiB digest limit leaves the check pending. The mismatch control, actual
  Full TUI write/edit/patch controls, system-prompt smoke check, serial
  all-feature 261/8 ignored, no-default 62 and strict Clippy pass. This is
  syntax evidence only; relevant behavior checks and real-model validation
  remain open.

- A distinct preregistered Full TUI self-development attempt for unified-diff
  final-newline markers **failed** on its only run. It used 8 requests / 57,578
  measured tokens and returned truthful `answered` after six inspection calls,
  with no edit or check. TUI restoration, automatic broker, bounds and
  no-approval behavior passed. There was no candidate to build or grade;
  preserve `hrns-selfhost-patch-newline-{plan,development,interpretation}-1.json`
  and the protected workspace. Do not retry or regrade it. The named source
  preview ended at line 41, and later calls reread the same file and CLAUDE.md.

- Full `inspect_project` now gives an explicitly named source more of its
  8 KiB output allocation, shortening README and path previews when needed.
  An actual TUI control reads all 90 lines of a named source while keeping the
  output bounded; the prior small-source and manifest preview control passes.
  Full's bundled `apply_patch` now handles standard final-newline markers and
  rejects false or duplicate markers before writing. Actual-binary CLI cases
  cover newline addition/removal, no-final-newline replacement and rejection.
  Serial all-feature 260/8 ignored plus 107 CLI, no-default 62 and strict
  Clippy pass. These changes were made after the failed frozen attempt and do
  not change its outcome or establish real-model reliability.

- Full's built-in write, edit, edit_many and apply_patch now check Lua syntax
  immediately after successful writes with bundled Lua, returning a bounded
  result in the same tool response. Valid syntax clears the pending Lua syntax
  gate for those exact paths; invalid syntax leaves the edit and the truthful
  `partial` outcome in place. This saves a model request for routine syntax
  checks in Full, while behavior still requires a relevant check. Actual Full
  TUI controls cover valid and invalid patches and multi-file edits. One
  parallel all-feature unit run had an unrelated ephemeral-storage lock test
  failure; the isolated control and serial all-feature 260/8 ignored pass.
  No-default 62 and strict Clippy pass. Real-model gain remains unmeasured.

- Full `inspect_project` now includes a bounded root build-manifest preview
  (`Cargo.toml`, `package.json`, `pyproject.toml` or `go.mod`) after its README
  and user-named source preview when output space permits. This addresses the
  failed self-development trace's late Cargo.toml read without changing its
  frozen result. The actual Full TUI preview control, all-feature 260/8
  ignored, no-default 62 and strict Clippy pass. A real-model request reduction
  has not been measured.

- A new preregistered Full TUI self-development condition for non-prefix
  `read_many` reuse **failed** its end-to-end gate on its sole attempt. The
  isolated worker edited `lua/tools.lua`, but returned truthful `partial`
  without adding a regression or running a post-edit source check. It used
  9 requests / 65,600 measured tokens, 600 above the frozen 65,000 threshold;
  terminal restoration and no-approval behavior passed. The candidate built
  independently and passed the frozen actual-binary range grader once, but
  that does not change the failed overall result. Preserve plan/development/
  grade/interpretation `hrns-selfhost-middle-range-reuse-*-1.json` and the
  protected candidate worktree; do not retry or regrade this condition. The
  trace shows three pre-edit inspection calls and an unrelated Cargo.toml read
  after the edit. Better post-edit verification scheduling and a distinct
  registered quality comparison remain needed. Currency charges are unknown.

- Full's post-edit work-progress advice now names up to three exact pending
  Lua source paths and the bundled `lua_syntax` tool before the final-report
  reserve. This responds to the failed self-development trace's edit followed
  by an unrelated Cargo.toml read and no check; it is guidance, not an
  automatic check or completion proof. The focused Lua control, all-feature
  260/8 ignored, no-default 62 and strict Clippy pass. Real-model behavior
  under this change needs a distinct registered task.

- The real Chrome Web UI suite now passes 13/13 controls, including browser
  plan graph editing, workflow edit/save/execute/reload, queued pipeline and
  builder observation, queue conversation navigation and recorded usage. Its
  first run exposed two stale acceptance expectations: a plain reply is now
  truthfully `answered`, and usage moved from the queue status sentence to the
  Recorded usage card. The tests now assert those current behaviors; no
  product runtime dependency was added (Playwright was used only in a temporary
  evaluation environment). This is synthetic fixture and local Web evidence,
  not real cloud account or whole-product acceptance.

- The Web queue's parent recovery status now clears `parent_recovery_starting`
  as soon as the queue confirms an active owner, even if its helper thread has
  not yet returned. The 26 actual-process Web queue controls initially exposed
  the contradictory active+starting state after a parent crash; after the
  display fix, the two-crash case and full 26-case suite pass. All-feature
  260/8 ignored, no-default 62 and strict Clippy pass. The nine Web pipeline
  process controls also pass after aligning their saved repair source with
  `plan_ready`; the Web followup case now rejects a still-running source
  before snapshot publication, then runs the returned source's suffix in a
  real daemon. This is same-host recovery, not cross-host takeover.

- Full `read_many` now remembers up to 16 non-prefix line ranges per unchanged
  file in a session, in addition to its prior prefix cursor. A repeated
  middle-of-file range returns `already_read_through` without resending text;
  a changed SHA-256 causes a fresh read, and `repeat=true` still forces one.
  An actual Full binary fixed-response process check covers all three and
  earlier output-allocation cases. All-feature 260/8 ignored, no-default 62
  and strict Clippy pass. The resulting reduction in real-model requests or
  coding success is unmeasured.

- Queued Full native effect entrances now recheck the owner claim before
  returning success from write/create, delegation, artifact inspection,
  candidate checking, state save and event append, as `exec` already did.
  A stale owner can still have performed an effect; the returned status stays
  uncertain rather than certifying it. Existing pre-dispatch and in-flight
  exec owner-loss controls plus all-feature 260/8 ignored, no-default 62 and
  strict Clippy pass. The new narrow return windows and cross-host fencing
  remain unproved.

- Full's source-finish check no longer treats information-only command modes
  (`cargo test --help`, Cargo test listing, Pytest collection/help and similar
  flags) as evidence of checking edited bytes. An actual Full PTY edit →
  successful Cargo help → finish records `partial` with the edit retained;
  a Lua control also covers listing and collection. All-feature 260/8 ignored,
  no-default 62 and strict Clippy pass. Recognized ordinary check commands
  still provide only a check observation, not behavioral proof.

- A recorded repair suffix can now be submitted only after its source job
  returned with `repair_chain_outcome=plan_ready`. The native queue enforces
  this at publication, and Web rejects it before writing a new snapshot;
  running, failed, unknown and already completed sources cannot use a saved
  plan hash to start a second effect. Focused state transitions, all-feature
  260/8 ignored, no-default 62 and strict Clippy pass. This does not resolve
  external effect assessment for a legitimate `plan_ready` source.

- Current-source six-stage fixed-response replay now passes the synthetic
  mTLS portal → JSON → CSV → DuckDB → mock S3/Drive contract with independent
  database/PDF read-back, including five first-PDF 503 faults and a short-lived
  portal session. The latter initially stopped at `download` with no downstream
  artifacts. The parent broker now allows one reauthentication replay of an
  exact POST URL explicitly declared read-only by operator policy after a known
  authentication response; unlisted writes and unknown transport outcomes are
  not replayed. The existing mountless DuckDB grader avoids this host's known
  Docker bind hang; its first timed-out attempt is retained at
  `eval/evidence/native-cloud-current-source-offline-1.json`. These are offline
  fixed-source controls, not generated runtime revision or real cloud accounts.

- The typed repair chain now saves its specific failed confinement proof as
  `repair_effects_reason` when it returns an unrun suffix plan. The Full TUI
  job detail and Web queue result explain why automatic continuation paused;
  the model's bounded automatic follow-up also receives the code. An actual
  TUI → queue → failed repair fixture records `stopped_image`, and CLI/Web
  queue controls return the same saved field. This does not verify unknown
  external effects or authorize replay.

- The native queue now refuses new archive receipts above 4096 records or
  64 MiB of logical archive bytes, checking a selected batch before the first
  publication. Inode-count and byte-limit regressions leave the queue and
  earlier selected receipts untouched. This is an application-level archive
  bound; worker sessions, other private records and ordinary local `exec`
  still lack a hard aggregate filesystem quota.

- Full's source-finish gate now keeps Lua syntax verification separate from
  checks for other edited languages. After a Rust+Lua edit, `cargo check` alone
  leaves the result `partial`; bundled `lua_syntax` on the changed Lua path plus
  the Rust check permits an explicit `completed` finish in either check order.
  Actual Full TUI controls cover both orders and existing Lua-only cases.
  This verifies syntax and command observations, not runtime behavior.

- The native daemon now preflights every selected archive receipt before
  publishing any of them. A later oversized record can no longer leave an
  earlier archive visible while the queue transaction fails. A focused
  regression and all 36 daemon tests pass; strict all-feature Clippy passes.
  This does not impose an aggregate disk quota on archives.

- Full's first `inspect_project` now includes a bounded numbered preview of
  one source path explicitly named in the latest user request. Actual binary
  and ordinary TUI controls confirm the named Lua source is shown alongside
  README and paths, an unrelated source is not previewed, and an outside
  symlink is refused.
  This addresses the repeated search/read before reaching `lua/patch.lua` in
  the latest failed self-development trace. Sequential all-feature (257
  passed, 8 ignored) and no-default (62 passed) main-bin suites and strict
  Clippy including tests pass. Real-model reduction in requests or coding
  success remains unmeasured.

- A separate frozen Full TUI self-development task for creating a Lua file
  through `apply_patch` failed: 12 requests / 93,370 measured tokens, exceeding
  its 90,000-token pre-request threshold on the terminal request; no source
  edit, durable `answered`, no independent grade. Preserve
  `eval/evidence/hrns-selfhost-patch-create-interpretation-1.json`; do not
  retry or regrade it. Ordinary development then added `create=true` to the
  bundled patch tool with a native confined exclusive `linkat` publication.
  An existing target is never replaced by that path. Actual Full TUI, CLI and
  confined controls pass; sequential all-feature (257 passed, 8 ignored) and
  no-default (62 passed) main-bin suites and strict Clippy including tests
  pass. The first all-feature run had one intermittent queue lock test failure
  (`WouldBlock`); its focused run and the next full suite passed. This is not
  real-model self-development success. Docker tmpfs byte and inode exhaustion
  controls also passed on the local ARM64 Docker host; ordinary local exec and
  queue archive storage still lack hard aggregate quotas.

- Full `read_many` now remembers the numbered prefix returned for each file
  within a session. A matching bounded SHA-256 receipt advances overlapping
  requests to the first unread line or reports `already_read_through`; `repeat`
  explicitly rereads, and a file change invalidates the cursor. An actual
  binary fixture checks continuation, fully covered ranges, reread and edit
  invalidation. Sequential all-feature (256 passed, 8 ignored) and no-default
  (62 passed) main-bin suites and strict Clippy including tests pass. This
  directly removes duplicate result bytes seen in the latest failed Full
  self-development trace, but real-model request savings and coding success
  remain unmeasured.

- A new frozen real-model Full TUI task for exact JavaScript source-check paths
  ended without an edit: 11 requests / 84,761 measured tokens, durable
  `answered`, terminal restored, one broker, and no independent grade. The
  agent repeatedly read overlapping `lua/tools.lua` and handoff ranges before
  spending its budget; preserve
  `eval/evidence/hrns-selfhost-js-check-paths-interpretation-1.json` and do
  not retry or regrade this condition. Ordinary development now tracks each
  changed JavaScript path for direct `node --check`: an unrelated file or one
  of two changed files cannot clear the finish gate; all checked paths can.
  Actual Full PTY controls, sequential all-feature (256 passed, 8 ignored)
  and no-default (62 passed) main-bin suites, and strict Clippy pass. This
  repair has no new real-model success measurement.

- Full's source-finish gate now tracks known edited source extensions. A direct
  check for an unrelated language (for example, `node --check` after editing
  Rust) no longer clears the pending check or lets explicit finish claim
  `completed`. An ordinary Full PTY control confirms the saved `partial`
  result. Sequential all-feature (255 passed, 8 ignored) and no-default
  (61 passed) main-bin suites and strict Clippy pass. This is a conservative
  check-family filter; it does not prove behavioral coverage. Direct Node
  syntax checks additionally match edited JavaScript paths as noted above.

- At `bc08072`, current-source ARM64 musl Standard+HTTP and Full release
  binaries were built in a disposable Rust 1.89 Alpine container and tested on
  physical `rpi-zero2-01` with one fixed-response fresh-process handoff pair
  each. Both pairs passed; Standard worker VmHWM was 2,883,584–2,928,640
  bytes and Full was 4,583,424–4,689,920 bytes, with no sampled worker swap.
  The first Standard measurement failed because its transferred filename did
  not match the fixture's process-name filter; that failed attempt is retained
  alongside the corrected attempt in
  `eval/evidence/pi-current-standard-full-offline-1.json`. These measurements
  exclude parent, broker, TUI, SSH and model inference. The Full ARM64 release
  build took 26m11s in this cold container build; whole-topology Pi proof
  remains open.

- Full's existing progress advisory now also notices an observed workspace
  edit and, on the next model request, points the agent to a relevant build or
  check after its final edit. After an edit, it also warns once when measured
  remaining tokens approach the final-report reserve, before execution tools
  disappear. This uses observed tool edits, not a model completion claim. It
  is advisory: it neither runs a command nor certifies completion. A Lua
  control verifies the edit and budget notices, including request rebuilds;
  sequential all-feature (243 passed, 8 ignored) and no-default (54 passed)
  main-bin suites and strict Clippy pass. Full now also reports `partial` when
  an explicit finish follows a source edit without a successful direct source
  check after that edit. Failed checks and unrelated successful commands do
  not clear the guard. A recognized check is still only an observation, not
  proof of relevant behavioral coverage.
  The latest all-feature suite passed 244 tests (8 ignored), no-default passed
  55, and strict Clippy passed. An actual Full PTY fixture now checks that
  source edit → explicit finish displays and persists `partial` while retaining
  the edit. This does not prove that a successful command was relevant.
  Real-model self-development benefit
  has not been measured as an improvement. A new frozen Full self-host finish
  outcome task also failed: 11 requests / 85,312 measured tokens, no source
  edit, no grade, final prose said unfinished while the durable TUI status was
  `completed`. The registered 80,000-token pre-request threshold overshot on
  the terminal request. Full now records a plain interactive reply as
  `answered` (TUI: `応答完了`) unless the agent explicitly finishes a task;
  `partial`/`blocked`/`failed` still take precedence. This removes the false
  completed claim from a plain unfinished reply without guessing intent from
  prose. Actual Full PTY source-finish controls pass all six cases, including
  an unchecked explicit finish and a plain answer. Preserve
  `eval/evidence/hrns-selfhost-finish-guard-interpretation-1.json`; do not
  retry or regrade either failed self-host condition.
  An earlier seventh Full PTY control covered source edit → successful
  `/usr/bin/true` command → explicit finish and recorded `completed`. That
  permissive outcome was a defect; the current gate requires a recognized
  direct check. A current ordinary Full PTY control now verifies that the
  same successful no-op leaves the saved outcome `partial`.
  The retained trace shows repeated reads of `lua/tools.lua` before any edit.
  Full now gives one path-specific advisory after the same Rust/Lua source is
  read in multiple requests and an additional inspection call follows. The
  advisory leaves all tools available; a Lua control verifies delivery once.
  Sequential all-feature tests passed 245 (8 ignored), no-default passed 56,
  and strict Clippy passed. Its real-model effect is unmeasured.
  The same trace shows the first `read_many` clipped `lua/tools.lua` at line
  34, so the next read from line 35 was necessary. Full now weights Rust/Lua
  source twice as much as documentation in mixed `read_many` calls, preserving
  per-range cursors and bounded output. The actual binary offline control
  passes; real-model request savings remain unmeasured.

- Ordinary Full TUI and headless Full start a private native inference broker
  when needed; TUI/Web have native sessions, tools, queue status, stop/resume,
  and optional explicit policy interaction. No separately started broker is
  part of the normal acceptance path. The TUI can queue immediate or delayed
  work, and the agent's `queue_job` accepts a bounded `delay_seconds`.
- A native same-host parent runs durable queued jobs, typed pipelines and
  harness generation/revision. Local lease generations, claim checks, cautious
  unknown outcomes, input hashes, bounded artifacts and result receipts exist.
  The optional queue-lifetime `daemon_max_tokens` now reserves each root
  worker's full token threshold with its request grant, refunds only complete
  measured normal returns, retains uncertain grants and records terminal
  overshoot, including measured overshoot from a failed worker without refund.
  An actual daemon-process control keeps the next job queued after
  the allowance is used. This is a soft threshold grant, not a hard currency
  or whole-topology cost gate; independent child-provider usage and cross-host
  operation remain outside it. Decision-model total tokens now consume the
  shared worker threshold; input-only or missing usage is estimated, so a
  normal return cannot refund that reservation. TUI Jobs and Web queue status
  expose the ledger. Actual
  TUI/daemon and Web API controls show the saved ledger; a Chrome control
  verifies separate Fleet budget cards after rebuilding the embedded UI.
  Queued Full `host.exec` now rechecks its local owner grant after a command
  returns, before confirming the tool result; a generation-change control
  verifies that a command already started can have an unknown outcome after
  ownership loss. This is not an independent executor fence or cross-host
  takeover protocol. Full verification guidance for failed commands and
  successful static checks is now emitted once per command result, with a Lua
  control for repeated requests.
  The Web workflow, browser and pipeline editors are available. These pieces
  do not establish cross-host takeover or general coding reliability.
- A registered six-stage synthetic cloud contract generated, scored and
  deployed Lua for browser/mTLS/PDF → JSON → CSV → DuckDB/S3 and Drive. Fixed
  replay passed. The scenario uses a local portal and mock cloud protocols;
  it does not prove real AWS/Google account operation, arbitrary templates,
  runtime fault repair or whole-product quality. See
  `eval/evidence/native-cloud-generated-interpretation-1.json`.
- The audited macOS Full bundle contains no Python product source and ran an
  ordinary TUI → native parent → child pipeline with an empty product PATH.
  Other platforms, declared task images and complete Full acceptance remain
  separate. See `eval/evidence/full-package-python-runtime-audit-offline-1.json`
  and [native-product-migration.md](native-product-migration.md).
- Real-model Full self-development is **not reliable yet**. The latest frozen
  attempt on agent queue scheduling edited Rust/Lua/docs but ended `partial`;
  the independently built candidate failed on an undeclared `anyhow` import.
  It used 20 requests / 175,384 measured tokens. Preserve the candidate and
  failure at `eval/evidence/hrns-selfhost-agent-schedule-interpretation-1.json`;
  do not rerun or regrade that condition. The main-tree implementation was
  separately tested and is not derived from that failed candidate.
  A separate registered decision-usage task did edit and check `src/provider.rs`
  in ordinary Full TUI: 9 requests / 62,794 measured tokens, terminal restored,
  no approval wait. Its isolated candidate built with all features and passed
  the preregistered fixed-response grade once, but the durable final status was
  `partial`, so the registered self-development success gate failed. The
  candidate's code was reviewed and integrated separately; preserve
  `eval/evidence/hrns-selfhost-decision-usage-interpretation-1.json` and do not
  retry or regrade this condition. The integrated code counts the larger of
  reported total tokens and the input/output sum when both are present.

## Current checkpoint

The retained multi-Lua self-development trace used `python3 -c` to rewrite
source after several reads and then returned `partial` without a post-edit
check. Full now offers a bundled exact unified-diff `apply_patch` tool, included
in the compact coding catalog. It performs one guarded atomic file write
without Python, Git or shell. An ordinary Full PTY control with an empty PATH
passes patch → bundled Lua syntax check → explicit finish, and the optional
approval plugin guards the new tool. This is offline integration evidence;
model adoption and self-development reliability remain unmeasured. Sequential
all-feature and no-default Cargo suites, strict Clippy and bundle assembly
checks pass for the integrated change.

The interactive source-finish gate now rejects a successful no-op or opaque
shell command after a source edit. A direct recognized build/test command can
clear the gate, but its success still does not prove behavioral relevance.
Full now also provides a bundled `lua_syntax` check that compiles one confined
Lua file without executing it and returns its byte hash. Matching successful
checks for every known changed Lua path can clear the gate; an uncertain or
mixed source edit remains pending until a direct build/test check. Runtime
behavior still needs separate evidence. Ordinary Full PTY single- and
multi-file edit/check/finish controls pass without an external Lua installation.
The frozen multi-Lua Full self-development attempt made a candidate that built
independently and passed its frozen functional grade once. Its ordinary TUI
final status was `partial` after 11 requests / 83,975 measured tokens, so its
registered success gate failed. The candidate was reviewed and expanded to
preserve unchecked paths across separate edits before integration. Do not
retry or regrade that condition; see
`eval/evidence/hrns-selfhost-multi-lua-interpretation-1.json`.
The focused Lua control and an ordinary Full PTY no-op control pass. Sequential
all-feature and no-default Cargo suites pass. Custom check commands that the
gate cannot inspect remain `partial` until a recognized direct check is used;
broader verification semantics remain open.

An earlier registered Full TUI self-development attempt reached a source
edit and a successful no-default test, and its independently built candidate
passed the frozen functional grade. It still ended `partial`, so reliable
self-development and matched Codex/OpenCode quality remain unproved. The
candidate's decision-usage fix is integrated. The native queue now also keeps
the full grant after a failed worker and records any measured token overshoot;
an actual daemon process control shows a later job remaining queued. OpenCode
currently lists no authenticated integration on this machine, so a same-model
baseline has not run. No baseline should be inferred from that absence.

An actual ordinary Full TUI fixture now builds two purpose-specific Lua plugins,
queues a dependent pipeline, and checks its returned deployment model and parent
Provider route receipts for default and selected models. The pipeline carries
explicit parent memory. A separate ordinary TUI → queue → child control uses a
local HTTP response service to inspect the selected-model request and confirms
the exact `parent_memory` entry reached the child model input. This verifies
delivery in that offline local route, not a real cloud model's interpretation.
The TUI repair-chain control separately covers failed pipeline → measured Lua
revision → saved plan → explicitly queued suffix, without replaying unknown
effects. Joining all stages with live services and injected faults remains open.

Rust unit tests live beside `src/`; native TUI/Web/queue/deployment process
checks live under `eval/test_native_*.py`. `docs/native-daemon.md`,
`docs/native-pipeline.md`, `docs/lua-recipes.md`, `docs/distributed-owner-design.md`
and `docs/native-product-migration.md` hold the current interfaces and limits.
Search [historical evidence](codex-handoff-history.md) by symbol or plan ID
when an older decision matters. Historical plans 6 and 7 and the latest
self-development condition are terminal failures; do not rerun/regrade them.

## Remaining work, in order

1. **Make Full reliably usable to develop hrns itself.** Keep the ordinary
   TUI interaction, edit/exec/verification and truthful final state integrated.
   Address the observed repeated source-reading and unverified last edit; use
   new, independently registered coding tasks to measure improvement rather
   than reusing a frozen failed condition. Compare realistic same-model work
   with Codex and OpenCode under matched budgets.
2. **Finish the integrated parent workflow.** Exercise generated Lua, memory
   and model selection, measured revision, deployment and runtime fault repair
   through the real TUI/queue/Web path. Reconcile uncertain external effects
   before suffix continuation; keep credentials parent-only. Extend the
   six-stage example beyond the synthetic portal/storage to real accounts and
   injected faults without turning missing evidence into success.
3. **Complete always-on and redundant operation.** The local lease is not a
   cross-host coordinator. Implement an authenticated durable grant and
   node-specific workspace bindings before allowing Pi/x86/Docker takeover;
   fence new effects, preserve old-owner unknown outcomes, and verify two
   physical hosts. Complete hard byte/inode workspace quotas and global
   resource/cost gates. See [distributed-owner-design.md](../distributed-owner-design.md).
4. **Complete Web and optional interaction behavior.** The workflow and
   browser editors exist, but need broader integrated acceptance with live
   parent execution, status and recovery. Human attention strategy belongs in
   corpd or selected Lua plugins; if selected, track requested action through
   response, application and verification. Headless hrns returns its outcome.
5. **Prove the full product.** Audit Python-free packaging on all supported
   targets, physical Pi behavior, whole running topology (parent, broker,
   child, task tools), cost and memory, and realistic quality at the same
   model. Keep Full v1 open until these workflows pass with registered evidence.

## Historical evidence and validation

Use [codex-handoff-history.md](codex-handoff-history.md) for the exact dated
checkpoints, failed attempts and evidence paths. Prefer current source and
current tests over an old narrative. A typical local gate for relevant code is
focused native process controls, `cargo test --all-features --bin hrns`, then
`cargo test --no-default-features --bin hrns`, and
`cargo clippy --all-features --all-targets -- -D warnings`. Run the two Cargo
test configurations sequentially. Use broader gates only for the risk changed;
do not turn one narrow passing fixture into a Full v1 claim.
