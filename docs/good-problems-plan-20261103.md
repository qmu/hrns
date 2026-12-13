# Good problems: cheap continuous comparison with Codex and Claude Code

Goal (2026-11-03): Full matches Codex / Claude Code as a harness and stays light.
Light means tokens, code size, speed and architecture.

Codex and Claude Code run on expensive models and consume subscription quota.
A full P4-style task on the hrns repository costs tens of minutes and millions of
tokens per job. The goal is a small set of **good problems**: short tasks where
harness performance clearly differs, cheap enough to rerun on every meaningful
hrns change against Codex and Claude Code.

## Arms

| Arm | Model route | Notes |
|---|---|---|
| Codex CLI 0.166 | ChatGPT subscription, its configured model | unchanged product |
| hrns Full | the same model through hrns's native ChatGPT OAuth broker | same-model parity with Codex |
| Claude Code 2.1 | Claude subscription | unchanged product; model differs |
| hrns / Pi / opencode | Cloudflare DeepSeek V4.1 Flash | cheap calibration only |

hrns does not use a Claude subscription token: Pi's Claude OAuth route
impersonates Claude Code (system prompt, `claude-cli` user agent), which hrns
will not do. hrns's ChatGPT route uses the official OAuth scopes and identifies
as itself.

## What makes a problem good

1. **Short.** A competent harness finishes in at most about 12 requests,
   60k tokens and 5 minutes. Small repositories only; no 360-test suites.
2. **Harness-sensitive, not knowledge-sensitive.** The model can do the work;
   the harness decides whether it happens. Target behaviours:
   - verify before finishing (a plausible fix passes the visible test but not
     the hidden edge case);
   - restraint (a diagnosis task where the right answer changes nothing);
   - precise multi-file edits (rename across code, tests and docs);
   - selective reading of a large file (tokens are measured);
   - recovering from a failing command (a missing setup step the README states);
   - finding one failure in long, noisy test output (truncation handling).
3. **Deterministic hidden grader**, calibrated on the Mac: the base must fail and
   a reference solution must pass, before any model run.
4. **Measured on every axis:** pass, requests, input/output tokens, wall time,
   and for hrns its binary size, Lua/Rust line count and idle memory.

## Selection loop (try and refine)

1. Write 8 to 10 candidates covering the behaviours above (existing
   `repair-compat` and `diagnose-restraint-no-change` are seeds).
2. Calibrate each grader (base fails, reference passes). Drop any that cannot be
   made deterministic.
3. Cheap discrimination round on DeepSeek: hrns, Pi and opencode, 2 runs each,
   cap 2 concurrent jobs. Keep a task when the arms differ in pass or by at least
   2x in tokens; drop all-pass/all-fail tasks or keep them only as smoke tests.
4. One expensive round: Codex, hrns on the same ChatGPT model, and Claude Code,
   1 run each on the kept tasks. A task all three pass trivially moves to the
   smoke set.
5. Freeze the suite (about 5 tasks) and its graders. From then on each hrns
   change reruns hrns on the frozen suite; Codex and Claude Code rerun when their
   versions change or weekly.

Every round is a registered, pushed plan; failures stay recorded; no task,
grader or budget changes retroactively. A task replaced during selection is a
new task id, not an edited one.

## Cost bounds

- Discrimination round: about 10 tasks x 3 arms x 2 runs on DeepSeek, below 3 USD.
- Expensive round: about 6 tasks x 3 arms x 1 run within subscription quota,
  with per-job limits of 30 requests, 200k tokens and 10 minutes.
- Frozen suite: about 5 tasks x 1 run per arm per comparison.

## Findings, 2026-11-03 (rounds 1-6)

Same model (gpt-6.1-sol, low effort, ChatGPT subscription) for Codex and hrns;
Claude Code on its own model.

- **Pass:** hrns equals Codex on all nine calibrated tasks (both pass eight and
  both fail noisy-output with identical code). noisy-output's failure is a model
  difference (an unstated scoped-package case), not a harness one. None of the
  nine separates the harnesses on pass, so they form the smoke set.
- **Tokens per task:** hrns 14k-62k (round 6), Codex 77k-116k, Claude Code
  103k-297k.
- **Wall time:** hrns 30.7 s mean (round 6), Codex 24.6 s, Claude Code ~14 s.
  97% of hrns time is model latency. hrns makes about as many model calls as
  Codex but each takes longer: Codex gets 90-97% of its input from the provider
  cache, hrns only a static ~3.2k tokens. Experiments with a flat tool list and
  a top-level `instructions` field did not change that; the remaining
  difference is provider-side cache routing on the official API route.
- **Footprint (this Mac):** hrns binary 7.1 MB vs Codex 269 MB vs Claude Code
  310 MB; resident memory at startup 2 MB vs 18 MB vs 32 MB.
- **Product fixes found by these rounds:** concurrent processes now share one
  ChatGPT sign-in; parallel tool calls and a stable prompt-cache key are sent;
  headless Full discovers specialized tools on demand; the inspect_project map
  is attached up front instead of costing a round trip; events carry elapsed ms.

Next: harder candidates that separate harnesses on pass on the same model
(long multi-step changes, recovery after a failing command, context pressure).

## Round 12 (hrns Full alone, long repo tasks x2, one job at a time)

| Task | Run 1 | Run 2 |
|---|---|---|
| c1 | fail, 967 s, 55 req, 1.14M tok | fail, 517 s, 34 req, 0.51M tok |
| c2 | fail, crashed after 10 s | pass at the 1800 s limit, 134 req, 3.1M tok |
| t2 | pass, 206 s, 11 req, 128k tok | pass, 252 s, 13 req, 153k tok |

- **t2:** stable now at 2/2 in about 4 minutes; round 11 missed it.
- **c1:** both runs broke the same existing daemon test and ended with an explicit
  `finish_status=partial` while budget remained, after a socket-path limit
  blocked their own new test. Codex kept working on c1 in round 8. Fixed: Full
  now asks once to continue after an explicit partial finish; a second partial
  finish is accepted as truthful.
- **c2 run 1:** a provider error body that could not be parsed ended the run
  ("provider error unreadable; not retried"). Fixed: such errors are classified by
  status, so transient statuses retry.
- **c2 run 2:** passed the grade, but the workspace was graded at the time
  limit, so the run never finished on its own.

## Round 14 (after round 12 fixes; round 13 never ran: binary lacked Full)

| Task | Run 1 | Run 2 |
|---|---|---|
| c1 | pass, 1537 s, 94 req, 2.0M tok | pass, 1683 s, 102 req, 2.1M tok |
| c2 | fail at the 1800 s limit, 123 req, 2.9M tok | pass when graded at the 1800 s limit, 109 req, 2.5M tok |

- c1 went from 0/2 to 2/2 after the one-time continuation, but takes ~11x Codex's 139 s.
- c2 run 1: the first exec came at 969 s. 60 read_many results clipped 199
  ranges at 16 KiB, and the same files were reread up to 27 times; 87% of
  requests carried one tool call. Fixed in bc2d3cb: Full's tool output scales
  with context (16-48 KiB).
- c2 run 2 overlapped with local cargo test runs (CPU contention); its timing is confounded.

## Round 15 (Full tool output 48 KiB on this Mac; c1/c2 x2, one job at a time)

| Task | Run 1 | Run 2 |
|---|---|---|
| c1 | pass, 1469 s, 64 req, 1.43M tok | pass at the 1800 s limit, 96 req, 2.09M tok |
| c2 | pass, 1790 s, 86 req, 1.96M tok | pass at the 1796 s limit, 123 req, 2.94M tok |

- 4/4 pass (round 14: 3/4); requests and tokens fell ~30% on the first runs,
  wall time barely moved.
- **Prompt cache:** every request after the first hit exactly 3200 cached
  tokens (c2 run 1: 13.8% of input cached; run 2: 14.7%). The first system
  message is ~3200 tokens; the per-request budget line and other harness notes
  are sent as developer items, which the provider folds in ahead of the tools
  and the conversation. Codex sends only user items after its instructions and
  caches 90-97%.
- **Sandbox:** inside hrns's macOS task boundary, five of the repository's own
  tests fail (unix-socket bind, signals to own children, process info, hard
  links); outside they pass. Codex's seatbelt base policy allows signal and
  process-info for the same sandbox and AF_UNIX sockets. c1 run 1 spent 12
  focused test runs (20-30 s each) on failures it could not fix.

## Round 16 and cache probes (2026-11-03)

Round 16 (nine smoke tasks x2 with tagged harness notes and the widened
boundary): 16/18 pass as in round 6; mean wall 35.6 s (round 6: 30.6 s,
three concurrent jobs both times). Cached tokens stayed at exactly 3200 per
request, so the tagged-notes change did not touch the cause.

Direct probes (4-request Full runs through the broker, wire bodies dumped and
diffed): consecutive request bodies are prefix-identical (tools and all items
except the trailing note), `prompt_cache_key` is constant and sent. Yet the
per-conversation prefix is almost never served from cache: cached is 3200
(sometimes 0, rarely the full previous input). Neither `session_id` /
`conversation_id` headers, nor connection reuse, nor a `ChatGPT-Account-ID`
header changed that. Routing on the Sign-in-with-ChatGPT route
(api.openai.com, scope `chatgpt.tokens.use.direct`) is not sticky per
conversation; only a prefix shared by every hrns request is served. The Codex
backend (chatgpt.com/backend-api/codex/responses) rejects the SIWC token with
HTTP 401; Codex and Pi reach it with Codex's own OAuth client.

Why this is the main wall-time lever: Codex's c1 in round 8 consumed 946k input
tokens in 139 s, which is only possible with ~95% cache hits. hrns's c1 in
round 15 processed 1.43M uncached input tokens in 1469 s.

Codex's round-8 c1 transcript also shows it ran no whole test suite at all
(19 commands: searches, three focused test runs, two builds, git diff). hrns
ran both feature configurations twice (~150 s) because its prompt and the
repository's AGENTS.md ask for it.

## Round 17 result (c1/c2 ×2, widened task boundary)

1/4 passed; recorded as is, no regrade.

| run | stop | wall s | requests | tokens | grade |
|---|---|---|---|---|---|
| c1 #1 | timeout | 1800 | 117 | 2.23M | fail (hidden test, full suite) |
| c2 #1 | timeout | 1800 | 106 | 2.44M | fail (full suite) |
| c1 #2 | finished | 1599 | 84 | 1.92M | pass |
| c2 #2 | exit 1 | 1049 | 48 | 1.06M | fail (build) |

Confound: during c1 #1 and c2 #1 I was building hrns-control (cargo) on the
same Mac, so both timeouts carry CPU contention; this does not turn them into
successes. Round 15 (4/4, same tasks) remains the comparison point; the widened
boundary is not shown to help. The dominant cost is still uncached input
(~2M tokens/run), which the Codex-route cache work targets.

## Round 18 result (stream retry, stderr kept, no build contention)

3/4 graded pass; recorded as is.

| run | stop | wall s | requests | tokens | grade |
|---|---|---|---|---|---|
| c1 #1 | finished | 1409 | 68 | 1.66M | pass |
| c2 #1 | timeout | 1800 | 119 | 2.62M | fail |
| c1 #2 | finished | 954 | 67 | 1.37M | pass |
| c2 #2 | timeout | 1800 | 105 | 2.41M | pass (workspace graded after the kill) |

c1 is clearly better than round 17 (two passes, fewer requests and tokens).
c2 is the remaining problem: c2 #1's kept stderr shows exploration-heavy work
(45 read_many, 16 exec, only targeted tests), not repeated whole suites. c2 #2
passed the grader but did not finish within the wall limit, so it is not a
clean finish. Uncached input (~1.4–2.6M tokens/run) is still the main cost.

Round 18 c2 #1 trace: 119 requests at roughly 6–10 s each account for most of
the 1800 s; the new stream retry fired once and saved the run, but that stream
first stalled for 176 s before failing. The per-request model latency (no
cache) is the binding cost on c2, not tool time.

## Round 20 result (Codex route + append-only prompt)

4/4 pass, all finished inside the wall limit; cached input 78-83%.

| run | wall s | requests | tokens | grade |
|---|---|---|---|---|
| c1 #1 | 838 | 36 | 0.76M | pass |
| c2 #1 | 1259 | 44 | 1.21M | pass |
| c1 #2 | 618 | 45 | 1.03M | pass |
| c2 #2 | 582 | 29 | 0.69M | pass |

Against round 18 (same tasks): c2 went from two 1800 s timeouts to 1259/582 s
finishes; c1 from 1409/954 s to 838/618 s. Still far from Codex (c1 139 s, c2
255 s in round 8). c1 #1 profile: model 556 s, tools 277 s; per-request
latency is bimodal (3-10 s or 24-46 s) with tiny outputs and cached inputs, so
the next lead is provider-side latency spikes, not prompt size.

## Round 21 result (c1 latency diagnostic)

c1 passed in 597 s with 44 requests and 0.99M tokens. The round-20 spikes did not
recur: every request took 2.2-13.5 s at the provider (time to headers 0.6-3.1 s),
and only 23 s in total fell outside the provider. Wall time split: model 215 s,
tools 377 s. The tool time is Cargo. The targeted test was run six times at
27-38 s each (an incremental test build), plus two whole-suite runs of 60 s each.
The round-20 24-46 s turns therefore look like transient provider latency, not
the harness. The remaining gap to Codex (139 s) is the edit-test loop: the same
failing targeted test was rebuilt and rerun six times.

## Round 22 result (hrns vs Codex, same model)

| task | hrns | Codex |
|---|---|---|
| c1 | 433 s, 30 requests, 0.58M tokens, pass | 252 s, 1.64M input tokens, pass |
| c2 | 861 s, 39 requests, 0.99M tokens, pass | 262 s, 1.33M input tokens, pass |

hrns now uses fewer tokens than Codex on both tasks, but is 1.7x (c1) and 3.3x
(c2) slower. c2 profile: model 278 s, tools 739 s. Tool time went to
self-imposed verification: a 165 s script that rebuilt a baseline copy from
`git archive` to compare against, a 163 s whole suite with `--test-threads=1`,
and several ~30 s post-edit checks. Codex ran 26 commands with only targeted
tests (5 cargo invocations) and passed the same grader. The next lever is
verification proportionality in hrns's guidance.

## Round 23 result (proportional verification)

3/4 graded pass.

| run | wall s | requests | tokens | grade |
|---|---|---|---|---|
| c1 #1 | 453 | 38 | 0.88M | pass |
| c2 #1 | 148 | 14 | 0.23M | pass |
| c1 #2 | 342 | 25 | 0.52M | fail |
| c2 #2 | 220 | 20 | 0.36M | pass |

c2 is now at or below Codex's round-22 time (262 s), in fewer tokens.

c1 #2 finished honestly as `partial`. Its new regression test could not bind a
Unix socket because the task boundary denied every `/tmp/hrns-*` path, and the
test (like hrns's own controller) uses that prefix. Under the grader the same
test failed on a private-directory check. The boundary now denies only the
`hrns-*` directories that already exist when the task starts (the parent's);
directories the task creates stay usable. c1 still runs 14 Cargo invocations
against Codex's 9; six came from `check_argv` on every edit, so the guidance
now asks for it only on the last edit of a batch.

## Round 24 result

4/4 pass: c1 561 s and 302 s (best so far), c2 1027 s and 479 s. The
check_argv guidance had no visible effect (still 6 per-edit checks on c1 #1).
c2 #1 took 97 requests: 606 s model, 681 s tools, 29 edits and 23 execs.
Run-to-run spread on one task is now 2-5x (c2: 148-1027 s across rounds 23-24).
Single runs cannot rank changes; later rounds need more replicates or a paired
design. Median over rounds 23-24: c1 ~400 s, c2 ~350 s. Codex round 22 was
c1 252 s, c2 262 s (one run each).

## Round 25 result (hrns vs Codex, 3 replicates, binary 2604860d)

| arm | task | rep1 | rep2 | rep3 | median | pass |
|---|---|---|---|---|---|---|
| hrns | c1 | 324.1 FAIL (full_suite) | 401.6 | 335.1 | 335.1 s | 2/3 |
| Codex | c1 | 212.3 | 205.5 | 222.6 | 212.3 s | 3/3 |
| hrns | c2 | 293.3 | 173.5 | 243.5 | 243.5 s | 3/3 |
| Codex | c2 | 224.8 | 226.2 | 325.8 | 226.2 s | 3/3 |

- c2: hrns median within 8% of Codex (fastest single run of the round is hrns, 173.5 s).
- c1: hrns 1.58x slower; 38-55 requests vs Codex's single long turn. Next lever: fewer iterations on c1.
- c1 rep1 failure stays a failure: the grader's full suite failed on
  `deployment_publication::tests::uncertain_commit_reconciles_without_republication_and_tampering_never_passes`
  (in_progress vs applied). The agent declared completion without running the full suite and said so.
  Possibly flaky under load; not regraded.
- Tokens: hrns 0.38-1.18M total vs Codex 1.29-1.58M input.

Round 25 c1 diagnosis (hrns rep2 401.6 s vs Codex rep2 205.5 s):
- Per-action pace is similar (hrns 55 calls ≈ 7.3 s each; Codex 32 items ≈ 6.4 s each). Tool time is small; model turns dominate.
- The extra hrns turns were spent making the new regression test actually run under the task boundary
  (socket path, workspace lock, executor wiring: 9 targeted test runs). Codex stopped when its test could not
  create a Unix socket and reported the test unverified, but still passed the hidden grader.
- So the c1 gap is mostly persistence, not harness overhead. Lever: let the model see sooner that the
  boundary forbids something (clear denial messages), rather than prompting it to give up.

## Round 26 result (hrns only, short task TMPDIR, binary see plan)

| task | rep1 | rep2 | rep3 | median | pass | Codex r25 median |
|---|---|---|---|---|---|---|
| c1 | 326.8 | 210.5 | 292.7 | 292.7 s | 3/3 | 212.3 s |
| c2 | 207.2 | 170.1 FAIL | 342.9 | 207.2 s | 2/3 | 226.2 s |

- c1 median 335.1 → 292.7 s (1.38x Codex, was 1.58x); requests 23-35 (was 38-55); tokens 0.45-0.71M.
  No SUN_LEN errors. Remaining c1 turns hit macOS refusing a nested sandbox (`sandbox_apply: Operation
  not permitted`) when the task's own tests start host.exec; Codex hits the same wall.
- c2 median 207.2 s is below Codex's 226.2 s.
- c2 rep2 stays a failure: the agent reported `partial` itself; its new test compares a non-canonical
  path and fails where /var is a symlink (grader TMPDIR /var/folders/...). Not regraded.
- Lightness: hrns Full executable 7.1 MB vs Codex native 269 MB; hrns source ~48.7k lines (Rust+Lua).

## Round 27 result (hrns only, nested-sandbox note)

| task | rep1 | rep2 | rep3 | median | pass | r26 median | Codex r25 median |
|---|---|---|---|---|---|---|---|
| c1 | 174.3 | 171.1 | 160.8 | 171.1 s | 3/3 | 292.7 s | 212.3 s |
| c2 | 288.6 | 300.0 | 213.3 | 288.6 s | 3/3 | 207.2 s | 226.2 s |

- 6/6 pass. c1 is now faster than Codex (0.81x) with 20-26 requests and 0.39-0.50M tokens.
- c2 regressed (0.89x → 1.28x Codex). The note fired 4-6 times per c2 run; on c2 the nested refusal comes
  from the task's own integration tests, and the note did not stop repeated attempts. Next: inspect c2 runs.

## Round 28 result (c2 only, hrns vs Codex interleaved, 4 replicates, round-27 binary)

| arm | rep1 | rep2 | rep3 | rep4 | median | pass |
|---|---|---|---|---|---|---|
| hrns | 503.8 | 268.4 | 469.3 | 160.8 | 368.9 s | 4/4 |
| Codex | 245.9 | 322.3 | 202.5 | 216.2 | 231.1 s | 4/4 |

- hrns c2 is 1.6x slower by median with 3x spread; tokens 0.37-1.61M vs Codex 1.21-2.43M input.
- Cause found in rep1 (60 requests): after the agent chose `partial` (124 s), the one-time continue
  message said "A tool or environment limit is not a reason to stop: work around it". That contradicts the
  nested-sandbox note; the agent then tried a Linux cross target, zig, Docker and reruns for 380 s.
  Fix: the continue message now says sandbox-refused checks are not to be worked around.

## Round 29 result (c2, hrns only, partial-continue fix)

| rep1 | rep2 | rep3 | rep4 | median | pass | Codex r28 median |
|---|---|---|---|---|---|---|
| 237.8 | 296.0 | 245.0 FAIL | 182.2 FAIL | 241.4 s | 2/4 | 231.1 s |

- Speed is near parity (1.04x) and the spread shrank (182-296 s vs 161-504 s); no cross-target/Docker chases.
- Both failures (and round 26 c2 rep2) are the same defect in the agent's new test: it compares a
  non-canonical path with a canonical one, which fails in the grader's /var/folders TMPDIR. Inside the
  task boundary TMPDIR was already canonical (/private/tmp/...), so the agent's own run could not see it.
  Fix: commands now get the uncanonical /tmp/... spelling as TMPDIR, like a normal macOS shell.
  Failures stand; not regraded.

## Round 30 result (c2, hrns only, uncanonical TMPDIR)

| rep1 | rep2 | rep3 | rep4 | median | pass | Codex r28 median |
|---|---|---|---|---|---|---|
| 485.9 | 251.1 FAIL | 147.0 | 294.7 | 272.9 s | 3/4 | 231.1 s (4/4) |

- No canonicalization failures this round.
- rep2 failure: the agent added an end-to-end test it could not run (nested sandbox), reported it unverified,
  and the grader's full suite ran it and it failed. Fix: the nested-sandbox note now says a test that cannot
  run here is unchecked code, to prefer tests that run without a nested command, and to keep such a test only
  if it follows an existing passing one. Not regraded.

## Round 31 and round 32 results (neither is a finished head-to-head)

Round 31: a session restart stopped it after 4 of 12 runs. hrns c1 183.1 s pass, Codex c1 207.9 s FAIL,
hrns c2 294.8 s pass, Codex c2 435.9 s pass.

Round 32: the ChatGPT usage limit ended the round (Codex reports reset at 2026-11-07 12:34).

| run | hrns | Codex |
|---|---|---|
| c1 rep1 | 280.3 s pass | 208.5 s pass |
| c2 rep1 | 299.1 s pass | 173.9 s, graded pass, but stopped by the limit mid-run |
| all rep2 and rep3 | 2.7-3.2 s, HTTP 429 | 5.2-6.9 s, usage limit |

- The eight rep2/rep3 rows are `failed_environment`, not harness comparisons: no work was done.
  The result file records them as failed grades; they are kept and not rerun under this plan.
- Codex c2 rep1 is not a clean sample: its turn ended on the limit and its usage reads 0.
- Runner defect: it kept starting runs after the limit. It should stop at the first usage pause, as the plan's
  stop rule says.

## Lightness measurement (2026-11-04, no inference)

| | hrns Full | Codex 0.166.0 | Claude Code 2.1.316 |
|---|---|---|---|
| Executable | 7.2 MB | 269 MB | 320 MB |
| Idle TUI RSS, 6 s after start, 3 runs | 5.4-6.3 MB | 66.5-67.7 MB | 225.7-228.5 MB |
| `--version` wall | 0.00 s | 0.02-0.04 s | 0.01 s |

Limits: idle only, not under work. Codex and Claude Code may be sitting on a first-run trust prompt in the new
directory. Only the pane's process tree is counted (one process each); a detached daemon or the hrns broker,
which starts on the first request, is not. hrns source: 42k lines Rust, 7k lines Lua; competitors not counted.
Peak memory during a task is not yet measured.

## Rounds 33-36 (2026-11-04): first same-model Claude comparison

Claude Sonnet 5.5, low effort, Claude subscription. hrns reaches it through the user's `claude` command, one
model turn at a time, keeping its own loop and tools. Round 33 found a route defect: 7 of 9 hrns runs gave up after
trying to call tools directly (2/9 vs Claude Code 9/9). It stands as recorded. Round 34 never ran. Round 35 reran the
nine tasks on hrns after the prompt fix: 8/9. Round 36 results: `eval/evidence/good-problems-36-result.json`.

## Rounds 37 and 38: Standard on Sonnet 5.5 low

Round 37 (own defaults, one run each): short tasks 8/9 (`noisy-output` failed). c1 failed one daemon test in the hidden
full suite (225 s); the cause is not established. c2 failed at the 24-turn default and left a build error (386 s, 0.96M tokens).
Round 38 (200 turns, 200 requests, 2M tokens, three runs each): c1 3/3 at 468, 406, 216 s; c2 3/3 at 620, 409, 363 s,
using 0.77M-1.68M tokens. Slower than Full in round 36 (c1 150 s, c2 202 s medians); the cause is not investigated.
Both results are kept; round 37 is not regraded.

## Prompt cache and latency changes (2026-11-05, no model run)

What changed:

- Every route now records input, cached and cache-write tokens, and headers, first-token and total milliseconds. They are in
  the result JSON `usage.telemetry`, the journal's `assistant` events and `eval/good_problems.py` usage. A value nobody
  reported is absent or null, never zero. The Chat Completions route does not stream, so it has no first-token time.
- The budget note stays in history once sent, and a new one is sent only when the request band (powers of two), the
  token band (quarters of the budget) or its guidance changes. Its counts can therefore be older than the current
  request, and the note says so. Without compaction (Minimum) it stays transient near the context limit.
- On the Anthropic API route, a harness note at the tail no longer holds the only message breakpoint.
- `x-session-affinity` goes on the Chat Completions route to `api.cloudflare.com` `/ai/` URLs, or wherever the
  `session_affinity` config option says. Its value is the process cache key.

Left as it was: failed-command, static-check, inspection, work-progress and edit advice stay out of history, because tests
state that on purpose. A request carrying one still loses reuse of the tail after that point.

Unmeasured: all of it. No change here has a measured effect on hit rate, latency, cost or task results. The registered
probe, `eval/evidence/cache-probe-1-plan.json` (driver `eval/cache_probe.py`), has not run. It covers one model on Workers
AI and says nothing about Codex. The Workers AI page shows the affinity header on `/ai/run/` and does not name the
OpenAI-compatible `/ai/v1/` path used here.
