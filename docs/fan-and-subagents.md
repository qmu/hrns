# Fan or subagents: choosing, with thirty cases

hrns has two ways to do many things at once. This page says what each is for, how they combine, and checks thirty
concrete cases against what hrns can do today. Japanese: [fan-and-subagents.ja.md](fan-and-subagents.ja.md).

## The two mechanisms

**Fan** (`hrns fan`, and the `fan` tool for the model). A Lua worker handles one job. The worker decides the steps;
the model is called only where a step needs judgement (`model.complete`, `model.json`). Jobs run as coroutines in one
process per node, so a waiting job costs a coroutine and at most one socket, not a process. A worker can add jobs
while it runs: `fan.map(jobs)` waits for them and returns their records in order, `fan.spawn(jobs)` does not wait.
Jobs can carry a `role`, so one worker file holds a whole pipeline (a root that plans, a directory job that lists,
a file job that reads and asks). The fan-out is decided by what the jobs find, not fixed in advance.

What a worker can reach, and what bounds it:

| Operation | Default | Bound |
| --- | --- | --- |
| `fs.list`, `fs.read` | on | relative paths inside `--root`, symlinks resolved; `.git` and `.hrns` skipped in listings |
| `fs.write` | `--allow-write` (always on for the `fan` tool) | inside `--root` |
| `http.get`, `html_text` | `--http any` on the CLI; `fan_http` (default `none`) for the tool | `--http loopback` checks every resolved address |
| `model.complete`, `model.json` | on | `--max-model-calls`, `--max-tokens`; the tool passes the agent's remaining tokens |
| `fan.map`, `fan.spawn` | on | `--max-jobs` (default 10000; 1000 for the tool) |
| `proc.run` | `--allow-exec`, CLI only | `--exec-timeout`, 64 KiB of output each stream |
| `agent.run` | `--allow-agents` | `--agent-parallel`; each agent is a Full hrns in its own directory with its own sandbox; its stderr is kept under `agents/` |

A job waiting in `fan.map` lends its worker slot to the jobs it waits for, so nesting cannot deadlock even with one
slot. A retried job gets the same children back instead of new ones.

**Subagents** (the `subagents` tool). Each task is a full hrns agent in its own directory and process: it reads,
edits, runs commands and decides its own steps. It costs a process and a full agent loop per task, and every page or
file it reads stays in its context. It is for open-ended work where the steps are not known in advance.
All tasks are validated before launch. Cancellation and early-return cleanup signal all live children with SIGINT,
allow a shared two-second grace period for native foreground-command cleanup, then kill/reap remaining direct
children. This is not containment of arbitrary detached descendants or an OS-wide process-tree resource fence.

## How to choose

1. **Can the steps of one item be written down before starting?** Yes: fan. No: subagent.
2. **How much judgement does an item need?** One or a few model calls (classify, extract, summarize, score,
   translate, rewrite one file): fan. Investigate, try, run, fix: subagent.
3. **How many items?** Dozens to thousands of similar items: fan. A few heavy, different tasks: subagents.
4. **Mixed?** Combine. Fan over everything cheaply, then `agent.run` for the items that need an agent; or let an
   agent call the `fan` tool for the bulk part of its work.

## Thirty cases

Verification column: **real** means measured with a real model in a recorded run; **scripted** means the worker or
tool ran end to end in a test against a scripted model (every branch, real files, real HTTP, real hrns agents);
Subagent cases S2, S3 and S5-S10 run real hrns children in their own directories, driven by a scripted model through the
steps the case needs, and are judged by the case's check command.

### Fan

| # | Case | Shape | Worker | Verification |
| --- | --- | --- | --- | --- |
| F1 | Fetch, strip and summarize 100 URLs | one job per URL, one model call each | `eval/fan/fan100-worker.lua` | real (fan-100, `docs/comparison-suite.md`); scripted `test_f01` |
| F2 | Review every source file through several lenses | root → directory jobs → file × lens jobs, found by listing | `examples/fan/review-tree.lua` | scripted `test_f02` |
| F3 | Classify the lines of a large log | root batches lines, one call per batch | `examples/fan/cases/f03-classify.lua` | scripted `test_f03` |
| F4 | Crawl a site to a depth and summarize each page | one `fan.map` per level over links found; root keeps the visited set | `f04-crawl.lua` | scripted `test_f04` |
| F5 | Summarize a document too large for one call | map-reduce; levels added until one summary is left | `f05-map-reduce.lua` | scripted `test_f05` |
| F6 | Translate every Markdown file and write it beside the original | list, then one job per file with `fs.write` | `f06-translate.lua` | scripted `test_f06` |
| F7 | Generate hundreds of distinct test fixtures | one `model.json` per fixture, one file each | `f07-generate.lua` | scripted `test_f07` |
| F8 | Score candidates on several criteria and rank them | candidate × criterion jobs, ranking in the root | `f08-judge.lua` | scripted `test_f08` |
| F9 | Majority vote over parallel samples | the same question N times at once | `f09-vote.lua` | scripted `test_f09` |
| F10 | Check every link in the docs, no model | one HTTP job per distinct link | `f10-links.lua` | scripted `test_f10` |

### Subagents

| # | Case | Why not a fan | Verification |
| --- | --- | --- | --- |
| S1 | Five independent small coding tasks, each in its own repository | each needs reading, editing and running checks | real: comparison suite, five subagents, short set (`docs/subagent-benchmark.md`) |
| S2 | The same migration in services that are each built differently | the steps differ per service | scripted `test_s02` |
| S3 | Find why a test fails intermittently | reproduce, form and test hypotheses | scripted `test_s03` |
| S4 | Five multi-file changes to one large codebase (hrns's own source), split by area | each needs design and edits across files, graded by its test suite | real: comparison suite, five subagents, hard set (release tier) |
| S5 | Upgrade a dependency package by package and fix what breaks | build, read errors, edit, rebuild | scripted `test_s05` |
| S6 | Test competing hypotheses with experiment code | write and run code, read results | scripted `test_s06` |
| S7 | Write each subproject's README by running it | run, observe, write | scripted `test_s07` |
| S8 | Speed up several hot spots | measure, change, measure again | scripted `test_s08` |
| S9 | Prove or refute suspected security issues | build a reproduction for each | scripted `test_s09` |
| S10 | Implement one task three ways and compare | each way is open-ended work | scripted `test_s10` |

### Combinations

| # | Case | Direction | Where | Verification |
| --- | --- | --- | --- | --- |
| C1 | Triage every file with one call, give only flagged files to agents | fan → agents | `c01-triage-then-fix.lua` | scripted `test_c01` |
| C2 | An agent maps a large tree with the fan mid-task, then decides | agent → fan | `fan` tool | scripted `test_c02_c06`; real: fan-100 `hrns-tool` arm |
| C3 | Run every test package at once; agents fix only the failing ones | fan (`proc.run`) → agents | `c03-tests-then-fix.lua`, CLI | scripted `test_c03` |
| C4 | Each subagent uses the fan inside its own service | subagents → fan | `fan` tool in each child | scripted `test_c04` |
| C5 | Many ideas at once, scored at once; agents prototype the best few | fan → fan → agents | `c05-ideas-then-prototype.lua` | scripted `test_c05` |
| C6 | An agent fans out, reads the results, fans out again on what it learned | agent → fan, repeated | `fan` tool | scripted `test_c02_c06` |
| C7 | A large mechanical migration; files the model calls unsafe go to agents | fan → agents | `c07-rewrite-then-escalate.lua` | scripted `test_c07` |
| C8 | Map the repository with the fan, then subagents implement the parts | agent → fan → subagents | `fan` then `subagents` | scripted `test_c08` |
| C9 | Extract facts, verify each against its source, investigate failures | fan stages → agents | `c09-pipeline.lua` | scripted `test_c09` |
| C10 | Extract a field from many sources; agents check the ones that disagree | fan → agents | `c10-crawl-then-investigate.lua` | scripted `test_c10` |

Tests: `eval/test_native_fan_cases.py` (F1–F10, C1, C3, C5, C7, C9, C10), `eval/test_native_fan_tool.py` (C2, C4,
C6, C8 and the tool's limits), `eval/test_native_subagent_cases.py` (S2, S3, S5-S10), `eval/test_native_fan_dynamic.py` (roles, `fan.map`/`fan.spawn`, bounds, file
confinement, `agent.run`).

## Real-model run of the cases (2026-11-10)

`eval/cases_real.py` gave 28 cases (all but S1 and S4) to hrns Full on Sonnet 5.5 as plain tasks, with no worker,
steps or mechanism named, one run each (`eval/evidence/cases-real-20261110/plan-2.json`, results in `run-2/`).
The first registered run is void: its binary lacked Full and no model was called; it is kept in `run/`.

- **27 of 28 passed**, each in 8-31 s and 35k-124k parent tokens.
- **F9 failed**: the agent sampled 3 times instead of the 9 asked, though its answer (9) was right.
- **Mechanism chosen:** the `fan` tool in F1, F4 (twice), F7, F9 and C10 (twice); `subagents` in C4. In the other
  21 cases the agent did the work directly with its own tools. At these sizes (at most 150 files, 20 pages) that
  was enough and fast, so these runs show the cases are solvable and that the agent reaches for the fan on fetch,
  generate and sample work. They do not show that it picks the fan or subagents when the size or the task would
  require it; that needs larger case sizes.

## Real-model run of larger cases (2026-11-10)

`eval/cases_large.py` sized eight cases past what one agent can read into its own context, then ran them the same
way (Sonnet 5.5, plain tasks, one run each; `eval/evidence/cases-large-20261110/`).

| Case | Size | Result | Mechanism | Time |
| --- | --- | --- | --- | --- |
| L1 | summarize 300 pages | pass, 300/300 | fan | 70 s |
| L2 | label 1200 messages by meaning | pass, 1200/1200 | direct | 47 s |
| L3 | translate 120 files | pass, 120/120 | fan ×2 | 59 s |
| L4 | generate 300 distinct tickets | pass, 300/300 | fan ×4 | 200 s |
| L5 | summarize a 2 MB document, 12 decisions | pass, 12/12 | direct | 20 s |
| L6 | finish 12 stubs among 400 files | recorded fail: grader bug (relative path); manual check passes all 12 | direct | 21 s |
| L7 | debug six packages | pass, 6/6 | subagents | 13 s |
| L8 | founding year from 200 pages, find 5 outliers | pass, 5/5 | fan ×4 | 19 s |

At this size the agent chose the fan for every fetch, translate and generate case and subagents for the separate
debugging tasks. It stayed direct where a program it wrote could do the job without per-item judgement (L2's
messages turned out separable by wording; L5's decisions could be found by search; L6's stubs by grep).

Run 2 (`plan-2.json`, `run-2/`): the grader now resolves its output path. L6 passed (12/12, direct, 24 s). L9, 1000
reviews labelled recommend, avoid or mixed, where every label uses the same words and only the sentence structure
decides, passed 1000/1000 in 47 s: the agent wrote a worker and fanned out 40 jobs of 25 reviews, one model call
each (3.6 s inside the fan, 43k fan tokens).

## What the fan still does not do

- Workers share no state. A crawl keeps its visited set in the job that drives the levels (F4).
- `--resume` covers static job lists only; a run that added jobs is refused rather than resumed wrongly.
- Workers started by the `fan` tool cannot run commands; use the CLI with `--allow-exec` for C3.
- Fan token limits are pre-call thresholds; already-started parallel calls can overshoot them.

The host checks the live parent budget before starting each fan, refuses a spent request/token allowance,
and caps that run's model calls at the parent's remaining requests. Direct fan model requests and tokens are
charged back to the parent through the Rust controller's stdout receipt, not workspace files. Later fans and
parent calls consume the reduced allowance. Retries consume request slots too. Missing receipts, unreported
usage, retries with unknown spend, and `agent.run` descendants retain the grant as estimated spend; they do not
refund unknown usage. Whole-tree broker coordination and measured accounting for `agent.run` remain open.
Parent per-call telemetry excludes the fan; `fan_requests` and `fan_tokens` identify that part of the total.
