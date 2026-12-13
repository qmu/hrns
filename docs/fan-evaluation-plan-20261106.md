# `hrns fan` evaluation plan (2026-11-06)

Frozen before any real-model run. Every failed or inconclusive run is kept, and there is no retry-until-pass.
The ChatGPT plan is paused and stays paused, so these runs use other routes.

## A. Offline scale on a Raspberry Pi Zero 2 W

Mock site and `fixture:1000` model, 1 s of site delay plus 1 s of model delay per job. The concurrency that counts is the
one the mock site reports, not what hrns reports. Pass: every job settled, peak equals the worker count, and 100 workers
finish in under 1/10 of the sequential estimate.

## B. 100 real URLs on one Raspberry Pi Zero 2 W

- Input: `eval/fan/urls-100.jsonl`, frozen after one no-model preflight from the device. Worker: `examples/fan/summarize.lua`.
- Topology: `hrns fan` on the Mac, 100 workers on `rpi-zero2-01`, one `claude -p` per model call on the Mac.
- Model: `claude-haiku-5-5`, no tools, 800 output tokens, 100 parallel calls.
- Bounds: one run, `--retries 1`, `--deadline 120`, at most 200 model calls.
- Pass, checked by `eval/grade_fan.py` from the files alone: 100 unique URLs in input order, all `ok`, schema valid,
  each summary contains Japanese and is distinct, `report.md` names every URL, elapsed at most 120 s,
  node peak workers 100, overlapping model calls at least 50, node swap 0.
- A failure is a result. A fix gets a new commit and a new, separately reported run; the earlier run stays.
- Limit of this measurement: model processes run on the Mac. It shows the device carries the workers, not the model.

### Second run (registered after the first failed)

Run 1 is kept as failed: 97 of 100 by 54 s, then two `claude -p` calls hung for about 110 s and one job used up its retry.
Run 2 changes only the failure handling, not the task, URLs, prompt, model or grader: `--model-timeout 50`, `--retries 2`,
a 15 s page timeout, and at most 300 model calls. Only `model_calls_at_most_200` is read as 300, and this is stated in the
report. There is at most one further run; it needs its own registered reason.

### Third run and real-model speedup

Reason for run 3: run 2 is a single sample. Run 3 repeats run 2's settings unchanged and is reported whatever it shows.
Speedup check: the first 10 URLs on the Zero 2 with the same worker and model, once with 1 worker and once with 10, one run each.

## C. hrns + DeepSeek V4.1 against Claude Code + Opus 5.5 subagents

Runner: `eval/compare_subagents.py`. Five different tasks at once on the Mac: `conventions`, `watch-mode`, `noisy-output`,
`large-file`, `multi-module`, with their existing hidden graders. Model is DeepSeek V4.1 **Flash**, the variant the Cloudflare
route serves. The hrns budget is 120 requests and 800k tokens per task; each repetition is cut off at 900 s. The first attempt read a stale token file, got HTTP 401 and ran no task; it is kept, and the runner now uses the `.env` key.
These tasks do
not use `hrns fan`: fan workers are not coding agents, so hrns runs as five ordinary Full processes.

- Arm 1: five concurrent hrns runs with DeepSeek V4.1.
- Arm 2: one `claude -p --model claude-opus-5-5` that dispatches five subagents, one per task.
- Same task text, same hidden graders, three repetitions per arm, order alternated.
- Speed: wall time until the last task ends, and the overlap actually observed.
- Energy: electricity is **not** measured, because `powermetrics` needs root. Reported proxies are CPU seconds and peak
  RSS of each arm's process tree on this machine, plus provider tokens. Provider-side energy is unknown, and tokens across
  different models are not an energy comparison. Only local compute is ranked.
- Quality: hidden-grader passes, with the diffs kept for reading.

## D. Real model at larger width

Route: Chat Completions on Cloudflare, DeepSeek V4.1 Flash, one run each, no retry of a failed run.

- D1: section B unchanged except the model and route: 100 real URLs, Zero 2, `--retries 2 --model-timeout 50 --deadline 120`, graded by `eval/grade_fan.py`.
- D2: 1000 workers on the Zero 2, mock pages hosted on the device, one real model call per worker (`eval/fixtures/fan_model_worker.lua`),
  at most 16 output tokens, `--retries 0 --deadline 300`. Reported as is, including provider rate limits. Not a claim about page quality.

D1 and D2 failed on provider HTTP 429, with about 20 calls getting through at once. They are kept. D3 and D4 repeat them once each with only `--model-parallel 16` changed (D4 with `--retries 0` and the 300 s deadline as before).

D3 and D4 also failed on HTTP 429 and are kept. D5: the D2 worker with `claude-haiku-5-5`, 1000 workers on the Zero 2, `--model-parallel 100 --model-timeout 60 --retries 1 --deadline 600`, at most 1100 model calls, one run. Pass: 1000/1000 and every answer contains its number.

## E. Five multi-turn tasks through five subagents

Direction from the user on 2026-11-06: leave 1000 workers in view, and look at lower width with tasks that need many agent turns.

Tasks: `repo-c1`, `repo-c2`, `repo-c3`, `repo-t1`, `repo-t2`, on hrns's own source with their frozen graders. Each sits in its own directory.
Baseline, one run per arm, 1800 s cut-off, no retry (`eval/compare_subagents.py --long`):

- `hrns-sub`: one hrns parent given all five, DeepSeek V4.1 Flash, using whatever subagent tools hrns has today. Those are sequential.
- `hrns`: five independent hrns processes, DeepSeek, 200 requests and 2M tokens each.
- `claude`: one Claude Code parent with Opus 5.5 subagents.

Changes to hrns follow the baseline and are measured in a new run. The baseline stays as recorded.

### E2. After adding `subagents`

The baseline showed hrns's existing children have no command execution, so its parent did the work alone. `subagents` starts one real hrns per directory at once. Run: `hrns-sub`, DeepSeek, same five tasks, one run, 1800 s cut-off. Only hrns changed. Opus is not rerun, because it costs the most and did not change.

### E3. Less rework

E2 passed 4/5. Its children ended within 18.8 min, then the parent reworked their results until the 30 min cut-off, and context of about 128 KB forced up to 8 compactions per child. E3 changes two things: the `subagents` description says to check once and not redo work, and the run uses `context_bytes` 262144 with 24M total tokens (4M per child). One run, DeepSeek only, 1800 s cut-off.

### E4. Fewer waits

E3 was 5/5 and its repeat 4/5, in 25-30 min. E4 adds a refusal of `sleep` of 30 s or more in `exec`, a stricter `subagents` description, and `command_timeout_secs` 900 in the run. Children also stop when the parent is gone. One run, DeepSeek only, 1800 s cut-off.

E4 passed 5/5 in 16.9 min; the `sleep` refusal never fired. Its first commit pushed with two broken tests, fixed next: the refusal is now above 30 s. E5 repeats E4 with Full's new default `command_timeout_secs` of 900 instead of a run setting. One run, DeepSeek only, 1800 s cut-off.

### E6. Checks built into `subagents`

E5 was 3/5 in 28.6 min, so E4 did not repeat. E6 has `subagents` run each task's check and send a failure back once. Budget is 44M tokens, the same 4M per child-round as before. Three runs, DeepSeek only, 1800 s cut-off each, all reported. The mean of these three is compared with the five earlier `subagents` runs (mean 4.2/5). Opus stays at one run unless the user approves more.

The first E6 attempt stopped at start on an invalid request limit of 2000 and called no model. It is kept under `long-subagents-6`. The run goes again in `long-subagents-6b` with 1000 requests per child and only tokens shared out.

E6b: 4/5, 5/5, 5/5 (mean 4.67), each cut off at 30 min, with child work ending at about 25 min. Every check was `cargo test ... | tail -40`, so its exit code was always 0 and the checks tested nothing; `t2` failed despite exit 0. E7 refuses pipes in a check and tells the parent to finish when all pass. One run, DeepSeek only, 1800 s cut-off.

## F. A loop of minutes

The user stopped the long runs on 2026-11-06: feedback of 30 min to 2 h is too slow. E7 was stopped unfinished. From here the working benchmark is five multi-turn tasks with fast graders and no Rust builds (`--mid`, 300 s cut-off, DeepSeek). Long runs are kept for rare confirmation only.

## G. Parent closed after children

The user asked me to decide. When every child completed and no check failed, the parent's tools now close and it can only report. Runs: `--mid` hrns three times, Opus two more on `--mid`, and `--long` hrns once. Opus is not repeated on `--long`, at about 7 USD a run. All results are reported.

## H. Same model, both harnesses

Goal from the user on 2026-11-07: design and build what hrns needs to stand with current flagship harnesses. Comparing different models cannot separate harness from model, so `--same-model claude-sonnet-5-5` runs both on one model through the `claude` command, `--mid`, one run per arm, 300 s cut-off. The route spawns one `claude -p` per hrns request, and that cost is part of this hrns measurement.

## I. Hard tasks on the same model

Short tasks on Sonnet 5.5 showed equal quality and a 1.3× time gap. The hard set has only been compared across different models. One run per arm of `--long --same-model claude-sonnet-5-5`, 1800 s cut-off, both reported.

### D6. 1000 real calls on the direct API route

D5 reached 909/1000 through `claude -p`. D6 is the same worker and jobs with `claude-haiku-5-5` through the stored Anthropic key, `--model-parallel 100 --model-timeout 60 --retries 1 --deadline 600`, with the fan parent's new 429/5xx waits. One run. Pass: 1000/1000 with every answer containing its number.

The first D6 attempt (`haiku-api-1000`) made no model call: the mock site on the device was never started, because the `pkill` pattern matched the remote shell that was about to start it. It is kept; the run goes again as `haiku-api-1000b`.

D6b: 756/1000 in 78.4 s, every answer right, 244 jobs failed on `No route to host` from the Mac to the API with a fresh TLS connection per call (1476 calls). D7 repeats it with one pooled connection agent in the fan parent and retries on transient I/O errors. One run, same settings.

### I2. Hard tasks, same model, after the sandbox note change

In section I both hrns failures were children that blamed every test failure on the sandbox. The exec tool's sandbox note now says that failures with any other cause are real and must be worked on. One hrns run of `--long --same-model claude-sonnet-5-5`, now over the direct API route (section I used the `claude` command), 1800 s cut-off. The Claude Code arm is not rerun.

I2: 4/5 in 9.4 min; `t1` and `t2` passed, `c2` left the build broken after its child spent its token share (about 0.9M of a 10M parent budget split over two rounds) on an edit with no check after it. I3 repeats I2 with the parent budget at 44M, as the DeepSeek runs had, and each child's answer bounded to 1800 bytes in the `subagents` result. One run.

I3: 4/5 in 10.7 min; `c2` passed, `c1` failed only the full suite while its hidden test passed.

### I4. Second Claude Code run on the hard set

hrns has three same-model hard runs (3/5, 4/5, 4/5); Claude Code has one (5/5). One more Claude Code run, same settings, so the 5/5 rests on more than one sample. About 1.5 USD.

### I5. Module tests before finishing

I3's `c1` child passed its hidden test and broke an existing test in `src/daemon.rs`, which it never ran. A child that edited Rust under `src/` and ran `cargo test` only with filters not naming the module is now asked once, before finishing, to run that module's tests. One hrns run of the hard set, same settings as I3.

I4: Claude Code 4/5 in 14.3 min; `c1` passed its hidden test and failed the full suite, as hrns did in I3.

I5: 5/5 in 9.3 min. The module-test rule fired in `c1` (src/daemon, src/runtime) and `c2`; the other children were deferred by the existing check gate.

## J. Fewer round trips

On the API route a child's time is its turn count times model latency, and children averaged about one tool call per turn. The system prompt now says every response is one round trip and names what to send together. Three runs of the short set, hrns only, same model, same settings as same-14..16; compared on wall time and requests per child.

J: 39.2, 40.6, 49.2 s, 5/5 each; children still made about one tool call per request, so the gain is not shown to come from batching. K: one more hrns run of the hard set with this build, to see whether I5's 5/5 repeats.

K: 5/5 in 8.0 min.

## L. More samples on the same model

Short set: hrns three more runs, Claude Code two more. Hard set: one more run each. Same settings as J, I5 and I4. All reported, none retried.

L: hrns short 45.2, 42.9, 45.0 s (5/5 each); Claude Code short 40.8 and 160.9 s (5/5 each); hard set Claude Code 4/5 (`t2`) in 6.1 min, hrns 5/5 in 7.8 min.

## M. No closing turn

When every child completed and no check failed, `subagents` now ends the run with the children's reports instead of a model turn that restates them. Three short-set runs, same settings as L.

M: 40.5, 36.3, 37.8 s, 5/5 each, one parent request per run.

## N. Like for like: hrns on the `claude` command route

Claude Code ran through its own command while hrns ran on the direct API. For a same-route comparison, the stored key is set aside for the duration of three short-set runs of the final build, then restored. Same settings as M.

N: 49.0, 45.3, 49.4 s, 5/5 each, 1.56-1.66 GiB, CPU 82-100 s; the key file was restored.

## O. One `claude` process per conversation

On the command route hrns started a `claude` process for every model request, so every turn paid the process start and re-sent the whole transcript uncached. A probe (`eval/stream_probe.py`, Haiku) showed one process in `--input-format stream-json` answers turn after turn with structured output and a growing cache read, at about 0.7 s start and 300 MB. The broker now keeps one process per conversation: a request whose items extend what a session has seen, by tool results and user notes only, sends just that tail; anything else starts a new session. Idle sessions end after 120 s; at most 16 are kept.

Three short-set runs on the command route, key set aside as in N, same settings, release build of this change. Expected: wall time at or under Claude Code's median (about 40 s) and CPU well under N's 82-100 s; memory stays about five processes' worth because five children run at once. Then the three short-set runs on the direct API route (as M) to confirm nothing changed there.

O, first build: 63.5, 41.1, 40.8 s, 5/5 each, but 4.3-4.9 GiB. Sessions were matched by exact item equality, and hrns rewrites earlier items between requests: old tool outputs are shortened in place once the transcript passes 24 KiB, and budget or progress notes come and go. After the third turn every request started a new process while the old ones sat idle. The eval's CPU figure (2.5-3.8 s) was undercounted too, because the idle processes were never waited on. Kept in `route-session-1`.

### O2. Matching by what identifies an item

A session now matches by anchors: call ids for tool calls and results, text for user prompts and assistant messages; harness notes and the fixed system text identify nothing. The broker ends its sessions when it stops, so their CPU is accounted. Same three runs as O.

O2: 44.2, 37.1, 36.5 s (median 37.1 s), 5/5 each, 1.96 GiB, CPU 20.5-26.9 s; six `claude` processes (parent and five children) for the whole run, none left afterwards, key file restored. Against N on the same route: wall time 45-49 s → 37-44 s, CPU 82-100 s → 21-27 s. Memory is six processes instead of the one-per-request churn, so the peak rose from 1.6 to 2.0 GiB; Claude Code's 368-511 MiB is one process for everything, which this route cannot reach. The direct API route check (three runs, `api-after-sessions-1`) is below.

### O3. Can a `claude` process be made smaller

The probe with `NODE_OPTIONS` set to `--max-old-space-size=96`, `--jitless`, and `--max-semi-space-size=1 --max-old-space-size=96` (Haiku, three turns): 293-297 MB resident in every case, the same as with no options. The footprint is the bundle itself, not heap growth, so the memory on this route is the number of conversations alive times about 300 MB and nothing in hrns changes it.

O2, API route: 37.9, 38.4, 56.5 s, 5/5 each, 87-124 MiB, CPU 3.0-4.3 s. The third run's slowest child took 56 s on its own turns; the route's code did not change in O or O2, and the figures sit within M's and L's spread.

## P. More samples on both sets, final build

Every cell so far has 3-6 runs. With the build of O2 (installed as the local `hrns`): short set, five more runs per arm, arms alternating (`--arm hrns-sub --arm claude --reps 5`), hrns on the direct API route, Claude Code through its command, Sonnet 5.5 both. Hard set, two more runs per arm the same way (`--long`). All reported, none retried, none regraded. Expected: the medians of M and L hold (hrns short about 38 s, Claude Code about 40 s; hard set both mostly 5/5, hrns under 10 min).

P short: hrns 33.7, 37.4, 37.6, 38.8, 42.9 s (median 37.6 s), 5/5 each, 83-216 MiB, CPU 2.3-3.4 s; Claude Code 35.7, 36.3, 37.9, 154.7, 159.5 s (median 37.9 s), 5/5 each, 439-612 MiB, CPU 4.9-10.1 s. With M and L: hrns final build 8 runs 33.7-42.9 s, Claude Code 9 runs 34-161 s of which three took 155-161 s.

P hard: hrns 4/5 in 7.5 min (`repo-c2`: the task's own test in `tests/cli.rs` failed while the grader's behaviour checks passed), then 5/5 in 9.8 min; Claude Code 5/5 in 12.4 min and 5/5 in 9.8 min. Peak memory on the hard set is the five concurrent Cargo builds on both arms (3.1-4.9 GiB). Hard set totals for the build with the module-test rule: hrns 5/5, 5/5, 5/5, 4/5, 5/5 in 9.3, 8.0, 7.8, 7.5, 9.8 min; Claude Code 5/5, 4/5, 4/5, 5/5, 5/5 in 11.5, 14.3, 6.1, 12.4, 9.8 min.

## Q. Short set to about fifteen runs per arm, and what the sample can tell

Five more short-set runs per arm, same settings as P. Then a plain statistical summary over every short-set run of the final build and every Claude Code run: medians, a two-sided Mann-Whitney test on wall time, and the smallest difference in median wall time the sample could have detected. The hard set stays at five runs per arm: at 24/25 against 23/25 tasks no difference is detectable, and each further pair costs about 25 minutes.

Q: hrns 38.1, 37.8, 38.6, 35.9, 40.8 s, 5/5 each; Claude Code 165.3, 156.0, 35.4, 31.1, 32.7 s, 5/5 each. Summary over every short-set run of the final build (`eval/summarize_same_model.py`, output in `same-model-summary.txt`): hrns 16 runs, all 5/5, 33.7-56.5 s, median 38.0 s, 82-233 MiB, CPU 2.3-4.3 s; Claude Code 14 runs, all 5/5, 31.1-165.3 s, median 38.3 s, 368-612 MiB, CPU 4.4-10.5 s. Mann-Whitney two-sided p=0.82 on wall time; the bootstrap 95% interval for hrns's median minus Claude Code's is -118 to +3 s, so the sample rules out hrns being more than about 3 s slower at the median and cannot rule out it being faster. Five of Claude Code's 14 runs took 155-165 s; none of hrns's 16 took over 57 s.

## R. Hard set to ten runs per arm

Five more hard-set runs per arm, alternating, same settings as P (`--long --arm hrns-sub --arm claude --reps 5`), final build. All reported, none retried, none regraded. Expected: both arms mostly 5/5, hrns under 10 min, Claude Code 6-15 min; the question is whether ten runs per arm separate the arms on tasks passed, and the summary says so either way.

R: hrns 5/5 8.1, 5/5 9.1, 4/5 9.8, 5/5 8.3, 4/5 9.5 min; Claude Code 5/5 18.9, 3/5 14.0, 5/5 16.2, 5/5 11.1, 5/5 7.4 min. The hrns failures: `repo-c2` lost the load-sensitive `deployment_publication` test in a module the child did not touch (the same test that failed a Claude Code run and an earlier hrns run), and `repo-c3` broke `bundled_patch_creates_new_file_from_pure_insertion`, an existing test of the Lua patch code the child edited, which is a real regression the Rust-module rule does not cover. Claude Code's 3/5 run failed `repo-t1` (changes outside the task, full and minimum suites failing) and `repo-t2` (full suite). Ten runs per arm of the final build: hrns 47/50 tasks, seven runs at 5/5, 7.5-9.8 min, median 8.7 min; Claude Code 46/50 tasks, seven runs at 5/5, 6.1-18.9 min, median 12.0 min. Ten runs do not separate the arms on tasks passed; they do on time, where every hrns run finished under Claude Code's median.
