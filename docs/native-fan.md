# Fan-out and fan-in: `hrns fan`

Run one small Lua worker per job, across this machine and any machine reachable over SSH, and get back one checked record
per job.

```sh
hrns fan --worker examples/fan/summarize.lua --jobs urls.jsonl \
  --nodes rpi-zero2-01:100,local:50 --node-binary ./hrns-linux-arm64 \
  --model claude-haiku-5-5 --deadline 120 --retries 2 --model-timeout 50 --out run-1
```

The output directory must be new. It receives `results.jsonl` (one record per job, in input order), `model-calls.jsonl`
(timing and tokens, no prompts), `summary.json` and `report.md`. The exit status is non-zero unless every job passed.

## A worker

A worker file returns a table: `run` handles one job, `schema` checks its result, and `reduce` writes the report from all
records, failures included.

```lua
return {
  schema = { type = "object", required = { "title" } },
  run = function(job)
    local page = http.get(job.url, { max_bytes = 256 * 1024, timeout_ms = 15000 })
    local title, text = html_text(page.body, 12000)
    return { title = title, summary = model.complete { prompt = text } }
  end,
  reduce = function(results) return #results .. " jobs" end,
}
```

Workers have `http.get`, `model.complete`, `model.json`, `sleep`, `html_text`, `json.encode` and `json.decode`, plus Lua's
table, string, math, utf8 and coroutine libraries. They have no environment, and no files or processes of their own.
`schema` supports `type`, `required`, `properties`, `items`, `enum`, `minLength` and `maxLength`.

### Dynamic fan-out, roles and host operations

Without `--jobs`, one root job gets `--args` (default `{}`) and plans the fan-out itself. Any job can add jobs:
`fan.map(jobs)` waits and returns their records `{id, ok, output, error}` in order; `fan.spawn(jobs)` returns their ids
at once. A job with `role = "name"` runs `roles.name` instead of `run`, and is checked by `schemas.name` if given.
A job waiting in `fan.map` lends its slot to the jobs it waits for, so nesting cannot deadlock; a retried job gets the
same children back. Every added job is in `results.jsonl` with its `parent`.

The parent also serves operations that stay on the parent's machine: `fs.list(path, {recursive})`, `fs.read(path)`,
`fs.write(path, text)` (relative to `--root`, symlinks resolved; writes need `--allow-write`), `proc.run(argv, {dir,
timeout_s})` (`--allow-exec`), and `agent.run{dir, objective}` (`--allow-agents`: a Full hrns in that directory, at most
`--agent-parallel` at once, its stderr kept under `agents/`). Pending agent calls share a queue;
the parent assigns threads to active calls, and drops queued calls if their node is lost or the run expires.
Each active parent-side call drains its own subprocess pipes. The returned command tails are
bounded to 64 KiB per stream and the agent answer to 16 KiB, with an omission notice when needed.
Agent stderr still goes to its per-agent log file. New logs use exclusive creation with
owner-only requested permissions and unique attempt/process/time names. Resume never
reopens an old numeric attempt log for writing; always follow the returned `stderr_file`
path instead of constructing `agents/N.stderr`. Existing logs and result references stay intact. Child usage is observed from complete assistant records appended after
launch in its private workspace journal. An unavailable or untrusted journal yields null counters.
The current invocation exposes these observations under `agent_usage_observed` in its
summary. It includes attempted child launches, observed exits, and how many children
reported each counter. Totals are null if none reported. The existing `requests` and
`tokens` fields cover direct fan model calls. An agent intent or a resumed run sets
`usage_complete` to false. The child observation does not settle the parent's grant. After the direct child exits, the parent reads
available pipe output and closes the descriptors, even if a descendant still holds a write end.
`--agent-start-interval-ms N` (0–60,000, default 0) spaces admission at the parent. This can spread
filesystem startup load while keeping the configured concurrency ceiling. The fan deadline includes
the admission wait. The child's execution timeout starts after spawn.
When the fan observes its whole-run deadline, it also signals active parent-owned operations to stop.
Active proc.run process groups are killed/reaped; native Full children receive SIGINT with up to two seconds
of cleanup grace before forced direct-child termination. Receipts distinguish `cancelled` (parent stop) from
`timed_out` (the operation's own timeout); either excludes a child from successful-exit observations. Completed
prior effects are not rolled back, expired jobs remain failed, and cancellation never proves zero effects.
Queued model requests/retries must still own the current job/attempt/node, and cannot acquire another request
after the parent is stopped. `requests` counts native admissions; `model_calls` counts operation-log entries,
including rejected calls with requests0. Already admitted provider requests keep their existing transport
timeout and accounting; unknown usage is never released by this stop flag. The existing node shutdown/statistics
grace remains separate. This is cooperative cancellation, not an exact wall-clock/OS fence or cancellation of
all direct node HTTP and detached descendants.
When an `agent.run` child reaches that timeout, the parent sends SIGINT and permits up to two additional
seconds for the native frontend to clean up its foreground command groups, then force-kills/reaps the direct
child. `timed_out` stays true even if cooperative cleanup exits normally. Callers must inspect this field and
`exit_code`; a worker returning the receipt is not proof its task succeeded. Detached descendants and commands
owned by an unresponsive frontend are not contained by this cooperative mechanism. `proc.run` is a separate
command path and does not gain the native-agent cleanup handler. It instead starts a dedicated process group:
on timeout or I/O failure, the parent kills that group; on normal leader exit it kills remaining group members
before reaping the leader. Commands cannot intentionally leave ordinary background group members running after
return. The parent observes exit using waitid/WNOWAIT before cleanup so the group ID still belongs to its
unreaped child. Output tail bounds and timeout receipts remain unchanged. This does not catch descendants that
leave the group, nor run when the parent itself is killed.
`--http any|loopback|none` limits `http.get`;
`--max-jobs` bounds jobs; `--max-model-calls` and `--max-tokens` bound direct fan model calls.
An explicit zero in either model budget also refuses `agent.run` before child launch or effect intent.
`agent.run` prepares one immutable configuration input lazily before its first child,
then shares that read-only, unlinked file across the fan's children. Positional reads
preserve the shared open-file cursor; each child still parses its own configuration
and keeps independent conversation/budget state. Only successful preparation is cached:
a later job can recover local preparation I/O without rereading a worker-edited config.
No per-child config serialization, temporary file or sender thread is needed after
publication. No named configuration remains when a child starts.
`agent.run` snapshots its selected child config once before jobs run, including a
failed snapshot (no re-read after a worker edits that file). Omitted max_subagents
becomes0: the Full child can code/execute and use pure Lua fans, but cannot implicitly
start further managed agents. An explicit parent --agent-config delegation count
is retained and bound into resume identity. This is a per-level grant, not a new
whole-tree process/RAM bound. Non-broker child settings are also delivered over the
bounded native config FD. Brokered children keep the original forced route/model
and parent-selected Responses settings; credentials are stripped as before.
Positive limits are not yet shared with agent descendants; their independent configuration and
observed usage do not make these limits a whole-tree spending cap. `model.complete{model = ...}` picks another model for
one call. The model can run a fan itself through the `fan` tool (Full), which allows files but never commands.
When to use a fan, subagents or both, with thirty checked cases: [fan-and-subagents.md](fan-and-subagents.md).

## Design

- **A worker is a coroutine, not a thread or process.** One poll loop drives all of a node's workers. A waiting worker holds
  a coroutine and at most one socket. Name resolution is the one blocking call, so four small threads handle it.
- **A node is one binary over SSH stdio.** `--node-binary` copies it once, named by its hash. It opens no port, and the
  worker source travels in the first message. When the parent goes away, stdin closes and the node exits.
- **Model calls and credentials stay on the parent.** The node sends a prompt and receives text. `--model-parallel` bounds
  the load on the provider.
- **Jobs are pulled.** A node gets a new job when a worker finishes, so a faster machine does more.
- **Settled results are group-committed.** A journal thread appends and syncs every result settled since its last
  write in one batch, outside the fan's lock, and only then counts them. A result is on disk before the run treats it as
  settled, as before, but 100 settlements no longer wait for 100 syncs one after another (0.5-5.4 s before, under 20 ms
  after, in the fan-100 dry runs).
- **Every job settles exactly once.** Only the attempt and node currently holding a job can settle it. A failure or lost
  node requeues it while retries remain and the job has no recorded parent effect intent. Before an authorized
  `fs.write`, `proc.run` or `agent.run`, the parent waits for its intent to be synced in the same journal.
  The deadline settles whatever is left. An affected failure reports `effects_may_have_occurred`.

Size: a node-only build (`--no-default-features --features fan`) is 2.86 MB static ARM64. Full grew by about 250 KB.

## Measurements

Raspberry Pi Zero 2 W: 416 MiB of RAM, and a per-user process limit of 728 that rules out one thread per worker at this
scale. Records are in `eval/evidence/fan-20261106`, and the plan is [fan-evaluation-plan-20261106.md](fan-evaluation-plan-20261106.md).

With a mock site and a fixture model (1 s + 1 s per job), the peak is counted by the mock site, not by hrns:

| Workers | Jobs | Wall time | Peak at the site | Node peak memory |
| --- | --- | --- | --- | --- |
| 1 | 10 | 21.8 s | 1 | 2.3 MB |
| 100 | 100 | 3.5 s (62× the estimated 218 s for 100 jobs in sequence) | 100 | 3.3 MB |
| 1000 | 1000 | 5.2 s | 1000 | 14.9 MB |
| 1000 + 1000 on a second device (Raspberry Pi 5) | 2000 | 5.4 s | 1000 each | 13.9 MB, 15.2 MB |

The 1000-worker runs host the mock site on the same device, because a Mac mock reset connections at its listen queue of 128.

100 real URLs on one Zero 2 W, with TLS from the device and `claude-haiku-5-5` on the Mac:

| Run | Result | Wall time | Node peak memory | Swap | Model calls | Tokens |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | **Failed**, 97/100; two model calls hung for about 110 s | 120 s, deadline | 14.7 MB | 0 | 102 | 644k |
| 2 | Passed, 100/100; one bad model reply recovered on retry | 52.1 s | 14.0 MB | 0 | 101 | 637k |
| 3 | Passed, 100/100; same settings as run 2 | 49.3 s | 14.4 MB | 0 | 102 | not copied here |

With the real model, 10 URLs took 66.0 s with 1 worker and 9.9 s with 10 workers, 6.7 times faster (one run each).

In run 2, model calls peaked at 68 overlapping, because each `claude -p` starts a process on the Mac; that, not
the device, set the 52 s. The grader checks structure, Japanese text and distinctness, not whether a summary is accurate.
The device carries the workers; the model runs elsewhere.

DeepSeek V4.1 Flash on Cloudflare, Zero 2 W, four runs, all **failed** on provider HTTP 429:

| Run | Passed | Wall time | Node peak memory |
| --- | --- | --- | --- |
| 100 URLs, 100 model calls at once | 25/100 | 33.1 s | 12.9 MB |
| 100 URLs, 16 at once | 0/100 | 43.3 s | 14.7 MB |
| 1000 workers, 1000 at once | 20/1000 | 108.2 s | 10.7 MB |
| 1000 workers, 16 at once | 45/1000 | 122.8 s | 10.8 MB |

Every worker did send its call, and the mock site saw 1000 at once. Lowering concurrency did not help, so the limit looks like a
provider rate or quota rather than concurrency; the cause is not confirmed. 
With a stored Anthropic API key, 1000 workers on the Zero 2 and 100 model calls at once over the direct Messages route, the run
**passed 1000/1000 in 118 s**: every answer right, 1010 calls (10 transient failures retried), node peak 10.9 MB, median call 0.95 s.
A run before connection pooling reached 756/1000 with `No route to host` from the Mac, at a median of 6.8 s per call over fresh TLS
connections. Through `claude -p` instead of the API, an earlier run failed at 909/1000 in 474 s: 91 jobs hit
the 60 s model timeout twice. All 909 answers were correct, the node peaked at 12.8 MB, and the run made 1322 model calls, over the 1100 the plan
allowed because `hrns fan` has no call limit. **1000 successful real-model calls have been shown once, on the direct API route.**
`hrns fan` now waits 2, 4, 8 and 16 s and retries on 429 and 5xx before failing a call; that was added after these runs and is unmeasured.

## hrns + DeepSeek against Claude Code + Opus subagents

Five different tasks at once, three runs per arm, same hidden graders (`eval/compare_subagents.py`). Hrns ran as five Full
processes, not through `hrns fan`. Electricity was not measured.

| | hrns + DeepSeek V4.1 Flash | Claude Code + Opus 5.5 subagents |
| --- | --- | --- |
| Wall time, each run | 43.8, 73.5, 84.9 s | 89.0, 98.6, 98.9 s |
| Tasks passed | 15/15 | 12/15 (`noisy-output` failed every run) |
| Local CPU, each run | 3.0, 4.9, 7.9 s | 7.0, 7.7, 7.9 s |
| Peak memory of the process tree | 76-147 MiB | 386-439 MiB |
| Tokens across the five tasks | 288k-436k | 757k-921k |
| Reported cost | not collected | 1.13-1.31 USD |

Three runs on short tasks. Different models and different token prices mean this does not separate harness from model.

## Five multi-turn tasks through five subagents

The five tasks (`repo-c1`, `c2`, `c3`, `t1`, `t2`) are real changes to hrns's own source, with frozen hidden graders, on one Mac with 20 CPUs. Records are
in `eval/evidence/fan-20261106/long-*`. Each row is one run. The Claude Code parent ended while it said one subagent was still running; its work still passed.

| Setup | Passed | Wall time | Local CPU | Reported cost |
| --- | --- | --- | --- | --- |
| Claude Code + Opus 5.5 subagents | 5/5 | 21.8 min | 3320 s | 6.85 USD |
| hrns parent, old sequential children, DeepSeek Flash | 3/5 | 22.5 min | 1483 s | not collected |
| Five separate hrns, DeepSeek Flash | 3/5 | 16.1 min | 2535 s | not collected |
| hrns `subagents`, context about 128 KB | 4/5 | 30 min, cut off | 3414 s | not collected |
| hrns `subagents`, 256 KB context, no redo instruction | 5/5 | 30 min, cut off | 2681 s | not collected |
| Same settings, repeated | 4/5 (`t2` full suite failed) | 25.5 min | 3089 s | not collected |
| `subagents`, 900 s exec timeout, stricter check instruction | 5/5 | 16.9 min | 2110 s | not collected |
| `subagents` with built-in checks, three runs (the checks were blind, see the plan) | 4/5, 5/5, 5/5 | 30 min, cut off, each | 4074-5316 s | not collected |
| `subagents`, parent's tools closed after children | 4/5 | 20.5 min | 2740 s | not collected |
| `subagents`, parent starts children first | 4/5 | 19.4 min | 2698 s | not collected |
| `subagents`, E4 settings, new exec default | 3/5 | 28.6 min | 3181 s | not collected |

What changed the result:

- The old children could not run commands, so the parent did all the work alone. `subagents` starts one real hrns per directory.
- The small context caused up to 8 compactions per child. At 256 KB it was at most 3.
- A parent reworked its children's results until the cut-off. The tool now says to check once.

A 180 s exec limit pushed long test runs into background jobs polled with `sleep`; Full's limit is now 900 s. Whether the 256 KB setting mattered is unclear, because Full's own default on this Mac should already be larger, though compaction was seen near 128 KB. Results still vary widely between runs of nearly the same setup: 5/5 in 16.9 min, then 3/5 in 28.6 min. The 16.9 min run cannot be treated as typical, and no single change is shown to have caused it.
Historical runs below preceded the current parent-loss watchdog. Current Full/fan owner-loss behavior is qualified separately in [native interruption controls](../eval/evidence/native-scoped-fan-interrupt-final-20261115/README.md); arbitrary descendant cleanup is still not proved.

### A loop of minutes

The long runs above are too slow to improve against, so the working benchmark is now `eval/compare_subagents.py --mid`: five multi-turn tasks with fast graders and no Rust builds.
The first runs found three wastes: a child kept verifying for 270 s after a correct answer, the parent read every task for about 100 s before starting children, and the parent reworked results.
`subagents` now tells the parent to start children first, `check` is optional, and a child that keeps running commands after its last edit is told to finish.
Results of each run are in `eval/evidence/fan-20261106/mid-*`.

### Same model, both harnesses

The settings, the final rows and the rules for a repeat are frozen as the benchmark `fan-same-model-1` in
[subagent-benchmark.md](subagent-benchmark.md). Different models cannot separate the harness from the model, so `--same-model claude-sonnet-5-5` runs both through the `claude` command on the short set.
The first hrns run took 160 s against Claude Code's 38.8 s, both 5/5. The cause was in hrns: the parent's inference broker serves one request at a time, and
every child inherited the parent's `broker_socket`, so five children's model calls ran in series. Children now start their own broker. Runs are in
`eval/evidence/fan-20261106/same-*`.

| Same model, short set | Passed | Wall time | Peak memory | Local CPU |
| --- | --- | --- | --- | --- |
| Claude Code, two runs | 5/5, 5/5 | 34.2 s, 38.8 s | 368-511 MiB | 4.6-6.3 s |
| hrns `subagents`, before the broker fix | 5/5 | 160.0 s | 439 MiB | 92 s |
| hrns `subagents`, own broker per child, three runs | 5/5 ×3 | 46.3, 49.8, 55.2 s | 1.6-1.7 GiB | 80-104 s |

| hrns `subagents`, one concurrent broker shared by the tree, two runs | 5/5, 5/5 | 44.1 s, 51.0 s | 1.6 GiB | 88-90 s |

The broker now serves connections concurrently: budget admission and settlement hold a lock, the provider call does not, and a
settlement replaces its own reservation rather than rewriting the total, so overlapping requests keep each other's usage. Children share
the parent's broker and budget again, as they did before the fix, now without queuing.

| hrns `subagents`, direct Anthropic API route (stored key), three runs | 5/5 ×3 | 48.7, 53.5, 60.7 s | 81-195 MiB | 3.4-3.9 s |
| hrns `subagents`, API route, prompt says each response is one round trip, six runs | 5/5 ×6 | 39-49 s, median 44 s | 77-180 MiB | 2.9-3.6 s |
| hrns `subagents`, plus ending the run from the tool when all children pass, three runs | 5/5 ×3 | 36.3, 37.8, 40.5 s | 86-178 MiB | 2.7-3.5 s |
| Claude Code, all four runs | 5/5 ×4 | 34, 39, 41, 161 s, median 40 s | 368-511 MiB | 4.6-9.2 s |
| hrns final build on the `claude` command route, the same route as Claude Code, three runs | 5/5 ×3 | 45.3, 49.0, 49.4 s | 1.56-1.66 GiB | 82-100 s |
| hrns with one `claude` process per conversation, same route, three runs | 5/5 ×3 | 36.5, 37.1, 44.2 s | 1.96-1.98 GiB | 20.5-26.9 s |
| hrns final build, API route, five more runs | 5/5 ×5 | 33.7-42.9 s, median 37.6 s | 83-216 MiB | 2.3-3.4 s |
| Claude Code, five more runs | 5/5 ×5 | 35.7, 36.3, 37.9, 154.7, 159.5 s | 439-612 MiB | 4.9-10.1 s |
| hrns final build, API route, last five runs | 5/5 ×5 | 35.9-40.8 s | 83-233 MiB | 2.8-3.3 s |
| Claude Code, last five runs | 5/5 ×5 | 31.1, 32.7, 35.4, 156.0, 165.3 s | 368-511 MiB | 4.4-10.5 s |
| All runs of the final build (16) against all Claude Code runs (14), `eval/summarize_same_model.py` | all 5/5 | medians 38.0 s and 38.3 s, p=0.82, difference of medians -118 to +3 s | 82-233 against 368-612 MiB | 2.3-4.3 against 4.4-10.5 s |

With an Anthropic API key stored by `hrns control login-anthropic`, the broker speaks to the Messages API directly: no `claude` process per
request. Memory and CPU then fall below Claude Code's; the time gap of about 1.4× remains. Two defects on that route were found and fixed
by this measurement: a stored key was blocked by the ChatGPT plan pause, and hrns's namespaced tool list reached the API as one tool
named `hrns`. On this route a child's clock matches its model time, so what remains is the slowest child's turn count (4-10 turns of
1-7 s) and the parent's first and last turns (about 7 s).

On the `claude` command route hrns used to start a `claude -p` process for every request, about 10 s and 300 MB each, and re-send the whole
transcript. The broker now keeps one `claude` process per conversation in stream-json mode and sends only each turn's new tool results and
notes; a request is matched to its session by what identifies its items (call ids, prompts, assistant text), since hrns shortens old tool
outputs in place and adds transient notes. That brought the route to Claude Code's median time and cut local CPU four times. The memory
on that route is now six long-lived processes (the parent's and five children's conversations) against Claude Code's one process for
everything; idle sessions end after 120 s and all end when the broker stops. On the direct HTTP route (DeepSeek), hrns peaked at
85-212 MiB on the same tasks.

### Hard tasks on the same model

| Hard set, Sonnet 5.5 | Passed | Wall time | Local CPU |
| --- | --- | --- | --- |
| Claude Code, two runs (`claude` command, 1.53 and 1.21 USD) | 5/5, then 4/5 (`c1` full suite failed) | 11.5, 14.3 min | 3390, 2320 s |
| hrns `subagents`, `claude` command route | 3/5 (`t1`, `t2`: children changed nothing, blaming the sandbox) | 5.4 min | 1563 s |
| hrns `subagents`, API route, sandbox note names real failures | 4/5 (`c2` left the build broken) | 9.4 min | 2008 s |
| hrns `subagents`, API route, 44M parent budget, bounded answers | 4/5 (`c1` full suite failed; hidden test passed) | 10.7 min | 2014 s |
| hrns `subagents`, API route, plus the edited-module test rule | 5/5 | 9.3 min | 2244 s |
| Same build plus the round-trip prompt, two repeats | 5/5, 5/5 | 8.0, 7.8 min | 2062, 2170 s |
| Claude Code, third run | 4/5 (`t2`) | 6.1 min | 1966 s |
| hrns final build, two more runs | 4/5 (`c2`: the task's own test failed), 5/5 | 7.5, 9.8 min | 1958, 2177 s |
| Claude Code, two more runs | 5/5, 5/5 | 12.4, 9.8 min | 2477, 2864 s |
| hrns final build, five more runs | 5/5, 5/5, 4/5 (`c2`, load-sensitive test), 5/5, 4/5 (`c3`, broke an existing patch test) | 8.1, 9.1, 9.8, 8.3, 9.5 min | 1828-2480 s |
| Claude Code, five more runs | 5/5, 3/5 (`t1`, `t2`), 5/5, 5/5, 5/5 | 18.9, 14.0, 16.2, 11.1, 7.4 min | 1692-3441 s |
| Ten runs per arm of the final build | hrns 47/50 tasks, Claude Code 46/50; seven runs at 5/5 each | hrns 7.5-9.8 min (median 8.7), Claude Code 6.1-18.9 min (median 12.0) | |

`c1` full-suite failures need reading: the test `deployment_publication::tests::uncertain_commit_reconciles_without_republication_and_tampering_never_passes`
failed Claude Code's second run and an earlier hrns run while neither touched that module, and five graders run their suites at once on this Mac, so
it looks load-sensitive. hrns's third run instead broke `daemon::tests::guarded_queue_update_serializes_grant_changes_with_publication`, a test of
the module it edited: a real regression.

## Limits

- Model routes are `claude-*` (stored Anthropic key, else the `claude` command), `gpt-*` through the ChatGPT plan sign-in
  on the Codex endpoint Full uses (unless `HRNS_BASE_URL` names a Chat Completions server), Chat Completions servers, and
  `fixture:MS`. The `gpt-*` route refreshes the access token once per run and is tested only against a mock endpoint.
- Workers on a node share one Lua VM. A runaway worker stops at an instruction limit, but they share a memory limit and can
  see each other's globals. Worker files are trusted code, and the node's network access is not sandboxed beyond
  `--http`.
- A retried job runs again from the start, so a worker must be safe to repeat.
- A node runs on one core. Each settled job is appended to `settled.jsonl` as it settles; after a parent crash,
  `hrns fan ... --resume` with the same `--out`, jobs and worker runs jobs that never settled and have no durable
  parent effect intent. An intent without a settlement becomes a failed result with `effects_may_have_occurred`.
  A run-directory lock serializes resume. Older journals can resume with parent effects disabled. Node HTTP and model
  calls are outside this parent-effect mechanism.
- The parent's model calls run as threads bounded by `--model-parallel`; on the `claude` route each is a separate process.
- 1000 real TLS connections from the device and more than two devices have not been measured.

### 2026-11-11 local admission diagnostic

The current Full binary was exercised without a model, with 1000 Lua HTTP jobs per cell.
Windows 1/10/100 passed all jobs in 53.162/5.573/0.908 s. Window 1000 failed 318 jobs with connection resets.
A separately fixed diagnostic used a 500 ms receiver delay and an independent Python asyncio client:
one listener failed for both Python (233/1000) and hrns (188/1000); ten listeners passed 1000/1000 for both,
with a receiver-observed peak of 1000 requests. Hrns took 0.974 s in the ten-listener cell.
The Mac reports somaxconn=128. This supports the known per-listener admission limitation, without proving
an exact OS-internal cause. `--http-start-batch N` (1–1000) optionally admits up to N new HTTP
connections per node at intervals of at least 10 ms, after DNS and scope checks. The HTTP deadline
continues during this queue, including on redirects. Address fallback stays inside the connection.
The node must acknowledge the requested setting before receiving jobs. Use a node window compatible with endpoint capacity; --model-parallel does not
limit HTTP fetches. This is not a complete-agent or repeated-reliability benchmark.
Original failures and all diagnostic cells: `eval/evidence/fan-scaling-20261111/` and
`eval/evidence/fan-admission-diagnostic-20261111/`. No model retries or system changes were made.


## Shared native inference broker (socket route)

`--broker-socket /absolute/path.sock` routes both direct `model.complete` calls and
`agent.run` children through the selected parent broker. A Full agent whose config
already selects `broker_socket` forwards it automatically when invoking its fan tool.
No parent broker is created implicitly by this option. Other existing routes keep
their behavior. The broker's admission ledger supplies the aggregate limit; fan's
own positive `--max-model-calls`/`--max-tokens` still cover direct calls, not a separate
child subwallet. Set the intended global cap at the parent broker. Local client
thresholds and a broker's global grant are distinct.

Children use the fan's selected model and broker socket, overriding conflicting
agent-config model/socket/stdio routes. Explicit api_key/api_key_file config entries
are removed; parent auth stores are not copied. The bounded config snapshot is sent
through an inherited read-only pipe and consumed before the child starts its normal
Full workflow. The existing config pipe is also accepted for Full headless `-p`;
it remains unavailable in ordinary TUI/RPC/Web/daemon modes. It confers the same
operator-selected configuration authority as a config file, not supervised task mode.
Missing/failed/invalid broker replies fail without falling back to independent login,
HTTP or a different model. Direct broker RPC errors are not internally retried; the existing job retry option remains separate.

The socket path hash is included in new broker-backed resume identity. This does
not prove the same ledger survived at that path across restart. Usage receipts
remain direct-only with `usage_complete=false` when agent effects occurred; do not
settle the total from child-writable session counters. This implementation shares
routing and the selected broker's aggregate ceiling, not per-fan suballocation,
all-model broker support or a whole-tree efficiency result.

The selected native broker's token allowance remains its existing pre-request
threshold, which can overshoot on the last admitted response. Sharing routing
does not turn it into a strict token escrow or currency wallet.


### 2026-11-13 current I/O curve

A [fresh bounded curve](../eval/evidence/fan-io-curve-20261113/README.md) completes
1000/1000 exact Lua HTTP jobs at windows1/10/100/1000, receiver-observed peaks
1/10/100/1000, outer times105.617/11.069/1.617/0.642 seconds. The receiver uses ten
listeners and100ms per response. Separate single-listener trials with
`--http-start-batch32` both hold1000 requests pending before responding and complete
all jobs. Independent receiver qualification and empty model-call logs are retained.
This establishes actual1000-way local Lua I/O overlap, not full-agent/model reasoning
parallelism. Sampled RSS includes evaluator/receiver/observer; one curve observation
per window is descriptive. Default HTTP admission and authority remain unchanged.

### 2026-11-15 Full-child operation windows

[Supplied-response operation controls](../eval/evidence/fan-agent-operations-controls-20261115/README.md)
now run the same16 native Full children at local node/agent windows1/4/16.
All16 inputs remain intact, independent sorted outputs match, paired read/exec/plan
receipts and native completion qualify at every window. Observed model-workflow
overlap peaks1/4/16; single invocation times9.370/3.788/2.083s are descriptive only.
This is actual child file/command/lifecycle integration with supplied responses,
not model quality, simultaneous provider reasoning, aggregate financial settlement
or100/1000-agent performance. Native child accounting remains usage_complete=false.
Initial observer/event-name failure and stronger negative gates are retained.
Matched real serial/small-parallel accepted work remains required before scaling.

[Fresh process-tree resource measurements](../eval/evidence/fan-agent-resources-controls-20261115/README.md)
keep16/16 native operations accepted at each window. Sampled summed product RSS
is41.2/96.0/349.1MiB at windows1/4/16; evaluation topology including Python receiver/
observer is103.4/160.4/417.1MiB. These sums double-count shared mappings and may miss
short peaks; they are not hard physical-memory limits,100/1000-way extrapolations
or whole interactive product measurements. Raw PID/PPID/RSS samples and independent
arithmetic/tree audits are retained. Product code and aggregate usage rules are unchanged.

[Actual memory-policy parent integration](../eval/evidence/fan-memory-native-controls-20261115/README.md)
confirms four child operations at the selected two-child window, but not accepted
parent continuation: fan reports child accounting incomplete, and the parent
returns unknown before its next inference. Both main and decision calls now stop
explicitly on fan uncertainty even with numeric headroom from a smaller subgrant.
No child-writable aggregate or shared-broker counter delta releases the retained
grant. See [the unfinished native scope requirements](native-fan-accounting-gap-20261115.md).


For a brokered Full fan, the native host transfers its selected Responses settings
and output ceiling to both direct fan calls and Full children. Standalone callers
can pass `--broker-options '{"max_output_tokens":32,"model_options":{"reasoning_effort":"low"}}'`
with `--broker-socket`. The broker still validates its own frozen policy; this
option grants no additional authority. Unsupported fields fail, worker output
requests above the selected ceiling fail, and resume binds the selected options.


The common low-level process-child API now enforces the original native child
count, read-only/no-exec/task restrictions and owner readiness before launch. Lua
config edits do not expand that grant. Child settings come from a bounded native
configuration projection, preserving the loaded model/socket/HTTP route even when
the parent was configured through an FD. The original config pathname is not
re-read, and parent Docker/artifact/deployment/secret authority is not copied.
Parents whose required execution transport is a socket, stdio or an owned
execution environment, or whose inference transport is stdio do not offer this API; it cannot silently switch those
operations to local execution/sign-in or reuse a parent executor without a child scope. Inference sockets remain selected. See
[actual delegation controls](../eval/evidence/native-fan-leaf-final-20261116/README.md).

A leaf/unshareable-executor invocation advertises `allow_agents` as false-only as well as enforcing it natively. Pure Lua fan workers remain available within their original file/model permissions.
