# Design note: elasticity (use spare memory for better results)

Status: proposal, 2026-10-23. Tier M was evaluated the same day (registered `worker_limits`
in the evaluation runners; worker binary unchanged). Results: repair-compat 2 pass / 1 fail
(9, 10, 8 requests vs 9 for tier S; tokens about the same), narrow-context 1 functional
accepted with v2 read gate pass (5 requests, 2,068 B read) / 2 fail (same compile error,
budget exhausted). The registered hypothesis (fewer requests, more tokens) is not supported
as a batch (`eval/evidence/repair-compat-tier-m-interpretation.json`,
`narrow-context-tier-m-interpretation.json`). Nothing else implemented. The goal stays the same: run many hrns
agents on a Raspberry Pi Zero 2 W, with a lightweight default.

## The question

If a host has memory to spare, can an agent use it to do better? The honest answer for
hrns is: only indirectly. Measured per-worker memory is about 2.3–2.8 MiB VmHWM
(`docs/pi-validation.md`, `pi-live-task-interpretation-1.json`), so a 512 MiB Pi is not
memory-bound by the workers. What limits task quality is the model request budget
(`docs/boost-mode-design.md`, Problem). Memory helps a task only when it saves requests.

## Where memory converts into requests saved

All limits below are already configurable and validated in `src/config.rs`
(`context_bytes` 4 KiB–512 KiB, `tool_output_bytes` ≤ context/2, `file_bytes` ≤ 4 MiB,
`lua_memory_bytes` 4–128 MiB). No Rust change is needed to express tiers.

1. Larger `tool_output_bytes` (Minimum/Standard default 8 KiB; Full default
   16 KiB, narrowed when an explicit context is smaller). Paginated reads, search results and
   command output are cut at this size (`src/runtime.rs` page/line/search limits,
   `lua/core.lua` output truncation). Tasks that read source spend several requests on
   pages; a larger page is fewer requests. Boost feature 4 is this lever.
2. Larger `context_bytes` (default 48 KiB). Compaction (`lua/model.lua`, `lua/compaction.lua`)
   starts when the encoded conversation exceeds it, and compaction loses detail that the
   model then re-reads. A larger envelope defers compaction.
3. Prefetch (boost feature 3): small files attached to the orientation note. This is
   memory spent at the start to avoid reads later; it conflicts with read-minimal tasks,
   so boost only.
4. More agents per host. This is the fleet lever and today the largest one: 2.3 MiB per
   worker leaves room for far more workers than CPU (4 × 1 GHz), the SSH session (24 MiB)
   and provider rate limits allow. Memory is not what caps the count.

Levers 1–2 raise tokens per request. They may lower request count and raise token
count at the same time; both are recorded by the evaluation harness. Whether the model
answers as well with a larger envelope is not known and must be measured, not assumed.

## Who decides (authority stays with the parent)

- A child never grows its own limits. The parent/controller selects a tier when it
  spawns the worker and passes it as config, the same path as `boost`. Children inherit
  the parent clone (`src/supervisor.rs`), so a tier propagates like the other options.
- A tier is frozen for the run and recorded in the evidence record. Changing a tier
  mid-run would break the frozen-budget rule in CLAUDE.md and make results incomparable.
  Growth happens only at spawn or at a parent handoff boundary, where a new record starts.
- The parent reads host headroom (`MemAvailable` from `/proc/meminfo` on Linux, or the
  equivalent on the Mac controller), subtracts a fixed OS reserve, and picks
  (worker count × tier) with hysteresis. `lua_memory_bytes` is a ceiling, not a
  reservation, so RSS stays small until a worker actually uses the room.

## Proposed tiers (all opt-in; S is today's default and does not change)

| Tier | context_bytes | tool_output_bytes | Expected use |
| --- | --- | --- | --- |
| S | 48 KiB | 8 KiB | Default; Pi fleet |
| M | 128 KiB | 32 KiB | Hard read-heavy tasks on a Pi with headroom |
| L | 256 KiB | 64 KiB | Mac or server controller; few agents |

Memory cost per worker is roughly a small multiple of `context_bytes` (encoded request,
conversation strings, page buffers). Even L is expected to add single-digit MiB; measure
it on the Pi before relying on the estimate.

## Evaluation (follow CLAUDE.md)

- Each tier is a versioned profile. Commit and push a preregistered plan before
  inference; keep tier records separate from default-configuration records.
- First batch: repair-compat and narrow-context under M, three runs each, with the
  default worker as the comparison already on record (eight-5). Report pass/fail,
  requests, tokens and auto-check counts. Hypothesis: fewer requests, more tokens.
- Pi: `eval/run_pi_live.py` with S and M, reporting worker VmHWM and the number of
  concurrent workers that fit under the OS reserve.
- Preserve every failed or inconclusive result. A tier that passes only by raising
  tokens past the registered `max_total_tokens` is not a pass.

## Not in scope

- Dynamic in-flight growth, memory ballooning or swap use. The Pi guidance forbids
  changing swap or governor for measurements, and in-flight changes defeat frozen budgets.
- Bigger model context as a substitute for parent-selected memory. Parent-selected memory
  remains the way a child learns about the project.

## Resource level (implemented 2026-10-23, commit 336912a)

The dial is config `resource_level` 0..3 (`boost: true` is level 1). Each level adds
bounded local work; level 0 is the unchanged default.

| Level | Adds | Cost |
| --- | --- | --- |
| 0 | nothing | Pi worker VmHWM 2.42 MiB (plan 4) |
| 1 | auto-check after edits (30 s / 2 KiB), partial_reminder, completion_review | local exec; 1–3 more model requests for review rounds |
| 2 | small-file prefetch on the first request (≤ 2 KiB/file, 8 KiB total) | +340 KiB VmHWM on the Pi (plan 5) |
| 3 | prefetch ≤ 4 KiB/file, 24 KiB total; auto-check note 8 KiB | not yet measured |

Results (`eval/evidence/resource-level-1-interpretation.json`,
`pi-live-task-interpretation-4-5.json`):
- Mac containers, worker 776e76af: levels 1 and 2 are 12/12 (diagnose twins 8/8 pass,
  narrow-context 4/4 functional accepted). Level 0 on the same worker passed the diagnose
  twins 2/2 in this batch; pooled level-0 record today is diagnose-repair 1/2,
  narrow-context 2/4 accepted.
- Pi Zero 2 W, no exec: level 0 stopped after 2 requests with no edit (grader fail);
  level 2 made the graded-correct repair in 4 requests, as an honest partial.
- Byte tiers alone (tier M, 128 KiB / 32 KiB) did not help; the dial therefore spends
  resources on checks, reviews and prefetch rather than on page size.

### Paired controls (same day, `resource-level-controls-1-interpretation.json`)

The control batch reversed the earlier reading. On the same worker, level 0 was
3/3 accepted on narrow-context and 2/3 strict pass on the Pi, while level 2 was 3/3 on
narrow-context and 0/3 strict pass on the Pi (two grader-correct honest partials at 9
requests, one protocol error). Resource use rises with the level (Pi VmHWM 2.54–2.67 MiB
at level 0, 2.89–3.84 MiB at level 2; requests 3 vs 4–9); quality does not. The default
already saturates the frozen suite, so **no quality improvement over the default is
established**. The dial is kept as an opt-in structure; a gain can only be shown on tasks
the default fails repeatedly, and the suite has none today.

### repair-compat paired batch (`repair-compat-level-interpretation.json`)

Same worker, interleaved runs: level 0 2/4, level 1 3/4, level 2 2/4. Pooled over three
worker versions: default 4/9, reviews-on (level 1 and its predecessors) 9/10, prefetch 2/4.

**Decision.** The dial has one proven step. Level 1 is the elasticity setting to use when
a host has exec and headroom: it spends local exec and 1–3 review requests and raises the
pass rate on the task the default fails most. Levels 2–3 (prefetch) stay opt-in and
experimental: they raise requests and memory without a measured gain, and two of four
runs exhausted the budget. The registered level-2 criteria were not met and are recorded.
Lowering from 1 to 0 returns to the lightweight default with the lower pass rate.

### Extended to eight runs per level (plans 5–8, margin rule registered at ec0622f)

| Level | repair-compat pass | median requests |
| --- | --- | --- |
| 0 | 3/8 | 7.5 |
| 1 | 7/8 | 10.5 |
| 2 | 2/4 | 11.5 |

Level 1 beats level 0 by 4 of 8, meeting the registered rule (≥ 3). Level 0 failed by
stopping early (three partials at 5–8 requests) or exhausting the budget (two). The dial's
proven step is 0 ↔ 1; level 2 stays experimental.

## The measure: working set vs context memory (2026-10-24)

The earlier dial (reviews, prefetch) never touched memory: no run had exceeded the 48 KiB
envelope (largest request 27 KiB). The `spec-registry` family (`eval/hard_tasks.py`)
makes the working set explicit: K specs of 2 KiB each must all be held to write one
module, graded in isolation. Memory levels: context 24/48/96/192 KiB with
`max_tool_calls` = context / 4 KiB (a new config; excess calls in one response are
answered with an error instead of stopping the worker, commit 13945dd).

| Working set | M0 24 KiB | M1 48 KiB | M2 96 KiB | M3 192 KiB |
| --- | --- | --- | --- | --- |
| K6, 12 KiB | fail (partial, 7 req) | pass (4) | pass (5) | pass (5) |
| K12, 24 KiB | fail (12 req) | pass (5) | pass (5) | pass (5) |
| K24, 48 KiB | fail (12 req) | fail (tokens, 10 req) | artifact correct, tokens exhausted (5) | same |

(`working-set-suite-2-interpretation.json`; suite 1 with the fixed 16-call cap is
`working-set-suite-1-interpretation.json`.)

- Capacity ≈ (context − 14 KiB fixed overhead) / working-set bytes. Below it compaction
  discards the reads and the run churns; above it the pass costs no extra requests.
- Memory converts into tokens: a request carrying a 48 KiB working set is 75–79 KiB
  (≈19k tokens), so the fixed 48k-token threshold stops K24 even at M2/M3. Context and
  token budget must be raised together; that is the cost side of the dial.
- Pi Zero 2 W, K12 (plans 14–17): VmHWM 4.16 MiB at M0 (failing, 12 requests of churn),
  3.33 / 3.33 / 3.19 MiB at M1 / M2 / M3. The context limit is a ceiling, not a
  reservation; real memory follows the bytes actually held. Base worker ≈ 2.5 MiB.
- Planning rule (measured points only): a worker holding W KiB of working set needs about
  2.5 MiB + 35 × W KiB of RSS on the Pi (24 KiB → 3.3 MiB). The 48 KiB point is not yet
  measured on the Pi.



## Distance to native frontends at the same model (2026-10-24)

Registered plans `frontend-memory-compare-plan-1..5.json`; interpretation
`frontend-memory-compare-interpretation-1.json`. Same model (gpt-6-luna, low/low),
same tasks (spec-registry-12/24), same 12-request ceiling, same Docker arm64 host,
same pid-namespace memory sampler (VmHWM of pid 1, sampled peak of summed VmRSS).
Native OpenCode 2.1.1 and Codex 0.163.0 run through the private gateway with
their own pass-through profiles (`opencode-native-v1`, new `codex-native-v1`).

| Cell | Outcome | Requests / tokens | Main VmHWM | Tree RSS peak |
| --- | --- | ---: | ---: | ---: |
| hrns M1, K12, 48k | pass | 5 / 33,290 | 0.36 MiB (supervisor) | 4.5 MiB |
| hrns M3, K12, 48k | pass | 7 / 52,702 | 0.36 MiB | 4.3 MiB |
| OpenCode, K12, 48k | unfinished at threshold, artifact pass | 9 / 52,650 | 101 MiB | 438 MiB |
| OpenCode, K12, 200k | pass | 8 / 54,576 | 102 MiB | 450 MiB |
| Codex, K12, 48k | pass | 6 / 57,951 | 276 MiB | 302 MiB |
| Codex, K12, 200k | pass | 7 / 73,438 | 271 MiB | 295 MiB |
| hrns M3, K24, 48k | pass | 5 / 55,280 | 0.36 MiB | 8.3 MiB |
| OpenCode, K24, 48k | unfinished at threshold, artifact pass | 9 / 48,337 | 100 MiB | 446 MiB |
| Codex, K24, 48k | unfinished at threshold, artifact fail | 5 / 57,722 | 265 MiB | 265 MiB |

Reading: on this task family the outcome at the hrns memory level equals the
native tools' outcome, at 25-100x less resident memory. The native memory is the
runtime, not the task; hrns memory is the working set plus 2.5-3 MiB. Codex's
own prompt costs about 10k tokens per request, OpenCode about 6k, hrns 7-10k;
under the frozen 48k threshold the natives' extra tool-call requests are what
push them past the threshold. Three harness defects (socket path, Codex metadata
bound, Codex custom_tool_call stream items) are retained in developments 1-4 and
corrected in the interpretation; no cell was rerun after a quality failure.

Pi twins (plans 18-20, worker 077e0047, same envelope, write but no exec): all pass,
no swap. Worker VmHWM: M1-K12 3.47 MiB (5 req / 36,619 tok), M3-K12 3.37 MiB
(4 / 22,623), M3-K24 4.01 MiB (4 / 37,140). Record:
`frontend-memory-compare-pi-twins-interpretation-1.json`. At 3.4-4.0 MiB per worker
the Pi's available memory (about 260 MiB) holds roughly 60 hrns workers, where one
OpenCode or Codex process (100-280 MiB main, up to 450 MiB tree) fills it.
