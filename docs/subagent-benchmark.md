# Subagent fan-out benchmark `fan-same-model-1`

A fixed comparison of hrns against Claude Code on the work people hand to subagents: one parent is given five
independent coding tasks at once and must finish them through five subagents. Both harnesses drive the same model,
so the difference measured is the harness. This page freezes the definition and the baseline of 2026-11-07, so a
later build is compared against the same tasks, graders, settings and numbers. Design notes are in
[flagship-parity-design.md](flagship-parity-design.md); the run-by-run record is in
[fan-evaluation-plan-20261106.md](fan-evaluation-plan-20261106.md) and [native-fan.md](native-fan.md).

## Definition

| | |
| --- | --- |
| Driver | `eval/compare_subagents.py` (arms `hrns-sub` and `claude`, alternating order each repetition, no retry) |
| Tasks and graders | `eval/good_problems.py`. Short set: `conventions`, `watch-mode`, `noisy-output`, `large-file`, `multi-module` (independent small repositories, hidden graders in seconds; 900 s limit per run). Hard set (`--long`): `repo-c1`, `repo-c2`, `repo-c3`, `repo-t1`, `repo-t2` (multi-turn changes to hrns's own source, graded by hidden tests and Cargo suites; 1800 s limit) |
| Parent prompt | The same text for both arms (`parent_prompt`): one subagent per directory, in parallel, no questions, stop when all five return |
| Model | `claude-sonnet-5-5` on both arms (`--same-model claude-sonnet-5-5`) |
| Claude Code arm | `claude -p … --model claude-sonnet-5-5 --permission-mode acceptEdits --allowedTools Task,Bash,Edit,Write,Read,Glob,Grep --setting-sources ""`, one process for the parent and its subagents |
| hrns arm | `hrns --preset full --allow-exec -p …` with `max_subagents 5`, `context_bytes 262144`, `max_requests 1000`, `max_total_tokens 44000000`; the parent's `subagents` tool starts one hrns per directory. Direct Anthropic API route when a key is stored by `hrns control login-anthropic`; otherwise the `claude` command route with one `claude` process per conversation |
| Measures | Tasks passed (graders only; nothing is regraded), wall time of the run, peak RSS of the whole process tree sampled once a second, local CPU seconds of all children, provider usage where the arm reports it |
| Summary | `eval/summarize_same_model.py`: medians, two-sided Mann-Whitney U on wall time, bootstrap 95% interval for the difference in median wall time |
| Machine | Apple M1 Ultra, 20 cores, 64 GiB, macOS 14.8.9; nothing else running on purpose, but the five graders' Cargo suites on the hard set run at once and are load-sensitive |

## Baseline, 2026-11-07

hrns at commit `aca07548` (the build installed as the local `hrns`), Claude Code 2.1.319, Sonnet 5.5 on both arms, hrns on the
direct API route. Every run of that build is counted; every Claude Code run on the same tasks and model is counted. Rows are in
`eval/evidence/fan-20261106/benchmark-baseline.json` (every run with its directory) and `benchmark-baseline.txt`.

| Short set | Runs | Tasks | Wall time | Peak memory | Local CPU |
| --- | --- | --- | --- | --- | --- |
| hrns | 16, all 5/5 | 80/80 | 33.7-56.5 s, median 38.0 s | 82-233 MiB | 2.3-4.3 s |
| Claude Code | 14, all 5/5 | 70/70 | 31.1-165.3 s, median 38.3 s; 5 runs over 150 s | 368-612 MiB | 4.4-10.5 s |

Wall time: Mann-Whitney p=0.82; the 95% interval for hrns's median minus Claude Code's is -118 to +3 s.

| Hard set | Runs | Tasks | Wall time | Peak memory | Local CPU |
| --- | --- | --- | --- | --- | --- |
| hrns | 10, seven 5/5, three 4/5 | 47/50 | 7.5-9.8 min, median 8.7 min | 3.4-5.1 GiB | 1828-2480 s |
| Claude Code | 10, seven 5/5, two 4/5, one 3/5 | 46/50 | 6.1-18.9 min, median 11.9 min; 2 runs over 15 min | 2.5-4.4 GiB | 1692-3441 s |

Wall time: Mann-Whitney p=0.023; the 95% interval for hrns's median minus Claude Code's is -371 to -28 s. Peak memory and
CPU on the hard set are the five concurrent Cargo builds and test suites on both arms, not the harnesses. The hrns failures were
`repo-c2` twice (once the task's own test, once a load-sensitive test in a module the child did not touch) and `repo-c3` once (an
existing test of the Lua patch code the child edited: a real regression); Claude Code's were `repo-t1` and `repo-t2` in one run.

Same route as Claude Code, for reference (three runs each, short set, same build): hrns through the `claude` command with one
process per conversation finished in 36.5-44.2 s (median 37.1 s) at 1.96-1.98 GiB and 20.5-26.9 s CPU. The memory on that route
is six `claude` processes of about 295 MB (parent plus five children) against Claude Code's one; Node heap options do not lower
a `claude` process, so that gap belongs to the route and is not part of this benchmark's pass criteria.

## Reading the result

- **Quality** is tasks passed, with the per-task graders as the only judge. On this baseline the arms are level (80/80 and 70/70;
  47/50 and 46/50).
- **Time** is the run's wall clock. The short set cannot show a difference of medians smaller than a few seconds; the hard set
  separated the arms at p=0.023 with ten runs each.
- **Footprint** is peak tree RSS and local CPU. On the API route hrns holds under a quarter of Claude Code's memory and half its
  CPU on the short set. On the hard set both are dominated by the tasks' builds.
- A difference inside the bootstrap interval is noise at this sample size. Five runs per arm (one `--reps 5` invocation) is the
  smallest batch worth registering; the baseline needed sixteen and fourteen runs on the short set to narrow the interval to a few
  seconds on the slow side.

## Running it again

Register a bounded plan (which set, how many repetitions, which build) and push it before starting; keep every run, including
failed and timed-out ones; do not change the tasks, graders, prompt, model or budgets in `eval/compare_subagents.py` and
`eval/good_problems.py` for a comparable result. Each short-set pair costs about two minutes and each hard-set pair about
25 minutes of wall time plus the provider's charge for the Claude Code arm (1.2-1.5 USD per hard-set run at the baseline).

```sh
cargo build --release
python3 eval/compare_subagents.py --out eval/evidence/<run-dir> --same-model claude-sonnet-5-5 --arm hrns-sub --arm claude --reps 5
python3 eval/compare_subagents.py --out eval/evidence/<run-dir>-hard --long --same-model claude-sonnet-5-5 --arm hrns-sub --arm claude --reps 5
python3 eval/summarize_same_model.py --set short --hrns <run-dir> --claude <run-dir> --json eval/evidence/<run-dir>/summary.json
python3 eval/summarize_same_model.py --set hard --hrns <run-dir>-hard --claude <run-dir>-hard --json eval/evidence/<run-dir>-hard/summary.json
```

`--hrns` and `--claude` take directories under `eval/evidence`; without them the script reports the baseline. A new build is
compared against `benchmark-baseline.json` on the same three measures, and a Claude Code upgrade is a new Claude Code arm, run
in the same batch, not a new baseline for hrns alone. The baseline is not rewritten; a later record is a new section here with
its date, commits and versions.

## Limits

- One machine, one model, one Claude Code version. Nothing here is a statement about other models or about Opus.
- Ten tasks in two sets, all written for this comparison and public in the repository; they are not a holdout.
- Claude Code's wall time has a slow mode (five of fourteen short-set runs took 155-165 s, two of ten hard-set runs over 15 min)
  whose cause was not investigated; medians and intervals are reported so it is not hidden and not over-read.
- The `claude` command route is measured for reference only; its memory is the number of live conversations times one `claude`
  process.
