# Standing with current flagship harnesses

Status: design notes and measurements from 2026-11-06 and 2026-11-07. The question is what hrns must change to stand
beside Claude Code and Codex on the work people actually hand to subagents, while staying small. Numbers are from
`eval/evidence/fan-20261106` and the plan in [fan-evaluation-plan-20261106.md](fan-evaluation-plan-20261106.md). The same-model
comparison is frozen as the benchmark `fan-same-model-1` in [subagent-benchmark.md](subagent-benchmark.md), with its baseline.

## What was measured

Five independent coding tasks given at once to one parent, which must run them through five subagents. Two task
sets: short multi-turn tasks with fast graders, and hard tasks on hrns's own source with Rust builds. The only
comparison that separates the harness from the model is the one on the same model, Sonnet 5.5 through the `claude`
command.

| Short set, Sonnet 5.5 | Passed | Wall time | Peak memory | Local CPU |
| --- | --- | --- | --- | --- |
| Claude Code, two runs | 5/5 | 34-39 s | 368-511 MiB | 5-6 s |
| hrns before 2026-11-07 | 5/5 | 160 s | 439 MiB | 92 s |
| hrns now, `claude` command route, five runs | 5/5 | 44-55 s | 1.6-1.7 GiB | 80-104 s |
| hrns now, direct Anthropic API key, three runs | 5/5 | 49-61 s | 81-195 MiB | 3-4 s |
| hrns now, plus the round-trip prompt, six runs | 5/5 | 39-49 s, median 44 s | 77-180 MiB | 3-4 s |
| hrns now, the run ends from `subagents` when all children pass, three runs | 5/5 | 36-41 s, median 38 s | 86-178 MiB | 3-4 s |
| hrns final build, all sixteen runs | 5/5 | 34-57 s, median 38.0 s | 82-233 MiB | 2-4 s |
| Claude Code, all fourteen runs | 5/5 | 31-165 s, median 38.3 s; five runs took 155-165 s | 368-612 MiB | 4-11 s |
| hrns final build on the `claude` command route, same route as Claude Code | 5/5 | 45-49 s | 1.6 GiB | 82-100 s |
| hrns with one `claude` process per conversation, same route, three runs | 5/5 | 36-44 s, median 37 s | 2.0 GiB | 21-27 s |

| Hard set, Sonnet 5.5 | Passed | Wall time |
| --- | --- | --- |
| Claude Code, ten runs | 46/50 tasks, seven runs at 5/5 (one 3/5, two 4/5) | 6.1-18.9 min, median 12.0 min |
| hrns final build, ten runs | 47/50 tasks, seven runs at 5/5 (three 4/5) | 7.5-9.8 min, median 8.7 min |
| hrns before the final build, three runs in order of change | 3/5, 4/5, 4/5 | 5.4, 9.4, 10.7 min |

On these samples the current hrns build matches Claude Code on quality for both sets (short set 16/16 and 14/14 runs at 5/5; hard set
47/50 tasks against 46/50), finishes the short set in the same median time (Mann-Whitney p=0.82; the 95% interval for the difference in
medians is -118 to +3 s, so a median more than about 3 s slower than Claude Code's is ruled out) with none of Claude Code's 155-165 s
runs, finishes the hard set in less time, and uses a quarter of the memory and half the CPU. The hard set has ten runs per arm: neither arm is ahead on quality (hrns 47/50 tasks, Claude Code 46/50, seven runs at 5/5 each),
and every hrns run finished under Claude Code's median time. On the same route as Claude Code, the `claude`
command, hrns used to start a `claude` process for every model request where Claude Code is that process, and was 15-20% slower
and far heavier. The broker now keeps one `claude` process per conversation and sends only each turn's new tool results, which
brought the wall time to Claude Code's median and cut local CPU by four times. What remains on that route is memory: six
processes of about 300 MB against Claude Code's one process for everything. That is the shape of the route, not of hrns: Node heap options do not
lower a `claude` process below about 295 MB, so the memory on this route is the number of live conversations times that. It does
not exist on the direct API route.

On the DeepSeek route, where hrns calls the provider directly, the same tasks peaked at 85-212 MiB.

## What was wrong, and what changed

1. **Children could not run commands.** hrns's old child loops were read-only research helpers, so a parent given five
   tasks did them itself. `subagents` now starts one real hrns per directory, at once.
2. **The broker served one request at a time**, and children inherited the parent's socket, so five children's model
   calls ran in series. The broker now admits and settles under a lock and calls the provider outside it; a settlement
   replaces its own reservation instead of rewriting the total, so overlapping requests keep each other's usage.
3. **The parent reworked and reverified its children.** Its tools close once every child completed and no check failed, and
   the run then ends with the children's own reports instead of a model turn that restates them.
4. **A 180 s command limit** pushed long test runs into background jobs polled with `sleep`. Full allows 900 s, and a
   `sleep` of more than 30 s in a command is refused.
5. **Orphans.** A child stops when its parent is gone, even after SIGKILL.

## What remains, in order of what it would buy

1. **Time.** With a direct API route the memory and CPU gaps are gone and about 1.4× of time remains. On that route a
   child's clock equals its model time: the gap is the slowest child's number of turns (4-10, one tool call each) times the
   model's latency, plus the parent's first and last turns (about 7 s). Fewer, larger turns per child is the lever left.
   The `claude` command route keeps one process per conversation (about 300 MB each, ended after 120 s idle or when the
   broker stops), so a tree of six agents holds about 2 GB on that route where Claude Code holds one process.
2. **Hard-task quality.** With different models hrns passed 4/5 against Opus's 5/5. The same-model hard run is registered
   in the plan (section I). The failures seen were a check the parent did not request (so nothing sent the child back)
   and an unrelated test failing under five concurrent builds.
3. **Checks are optional.** A required check makes the parent inspect each directory first, which cost about 100 s.
   The current compromise is optional checks plus closing the parent's tools; whether to require them is an open choice.
4. **Hard tasks on hrns's own source, same model.** hrns 3/5 in 5.4 min against Claude Code 5/5 in 11.5 min (1.53 USD).
   Both hrns failures were children that changed nothing: inside hrns's sandbox, hard links and a nested sandbox are refused,
   so hrns's own test suite shows extra failures, and the model concluded the suite failed only because of the sandbox.
   Claude Code runs unsandboxed and saw only the real failure. The sandbox is right to refuse; the exec tool's note now
   says that failures with any other cause are real. With that, two reruns passed 4/5 in 9.4 and 10.7 min. One failure was
   a child that ran out of its token share right after an edit and never ran the build; the other passed its hidden test
   but broke an existing test in the module it edited, which it never ran. A child that edited Rust under `src/` and ran
   `cargo test` only with filters not naming that module is now asked once to run the module's tests before it reports.
   With that, one run passed 5/5 in 9.3 min. Claude Code's two runs were 5/5 in 11.5 min and 4/5 in 14.3 min; its one
   failure and an earlier hrns failure were the same load-sensitive test in a module neither had touched.
5. **1000 real model calls** from 1000 Zero 2 W workers now complete over the direct API route (1000/1000 in 118 s, node
   peak 10.9 MB) after connection pooling and bounded retries in the fan parent.

## What stays

A Lua loop in one small Rust binary, parent-held credentials, one budget for a whole tree, and children that are
ordinary hrns processes confined to their directories. None of the changes above added a dependency or a service.
