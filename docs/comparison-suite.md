# Comparison suite

Current evaluation direction: [same-model four-harness and five-product efficiency review](token-efficiency-evaluation-v2-20261116.md). The suite/versions/cost estimates below are historical configuration records, not the current controlled comparison or permission to run them. The four-harness OpenAI comparison remains incomplete.

The recurring comparison of hrns with other harnesses. It replaces one-off rounds with one dated directory per
run, `eval/evidence/suite-YYYYMMDD/`, produced by `eval/suite.py`. The README table is copied from the latest
`summary.md`.

## What it runs

| Part | Arms | Measures | Wall time | Model cost |
| --- | --- | --- | --- | --- |
| footprint | hrns, Codex, Claude Code, opencode, Pi | executable or install size, `--version` time, idle UI memory | about 1 min | none |
| single | hrns Full vs Claude Code, Sonnet 5.5, effort low | nine graded single-agent tasks: pass, wall time, tokens, harness memory | about 10-15 min | about 1-2 USD |
| fan-short | hrns vs Claude Code, Sonnet 5.5 | five tasks through five subagents: pass, wall, process-tree memory, CPU | about 10 min | about 1-2 USD |
| fan-hard | same | five changes to hrns's own source, Cargo-graded | about 2 h | about 7 USD |
| fan-100 | `hrns fan` vs Claude Code (Sonnet 5.5); Codex on the GPT model | 100 pages fetched, stripped and summarized at once from a local server: correct, wall, peak concurrency, process-tree memory, CPU | about 20-35 min | about 5-15 USD plus ChatGPT plan quota |

Tiers: `cycle` runs footprint, single (one replicate) and fan-short (five replicates per arm), under 40 minutes
and a few USD, so it can repeat at every notable change. `release` adds a second single replicate and fan-hard
with five replicates per arm. Run it alone on the machine: concurrent Cargo builds disturb the graders.

`fan-100` is its own tier (`--tier fan100`), described in its section below.

## Procedure

```sh
cargo build --release --all-features
python3 eval/suite.py plan --tier cycle      # writes eval/evidence/suite-YYYYMMDD/{plan,single-plan}.json
git add eval/evidence/suite-YYYYMMDD && git commit && git push
python3 eval/suite.py run eval/evidence/suite-YYYYMMDD
```

`run` refuses when the plan is not the pushed one, the hrns binary hash changed, or a competitor version changed.
Every run is kept, failed ones included; no retries, and no task, grader, model or budget change after the plan.
Working copies under `~/Library/Caches/agent-worktrees/hrns/good-problems` are disposable once the result JSON
and patches exist.

## fan-100: 100 pages at once

`eval/fan100.py` serves 100 distinct pages (about 33 KB each, generated from a fixed seed) on 127.0.0.1 with 300 ms
latency. Each page hides three facts (subject name, founding year, main figure) among navigation, a style sheet,
scripts and an advertisement holding decoy numbers and an injected instruction. A job is correct when its summary
names all three; the grader is deterministic (`python3 eval/fan100.py selftest` checks it against oracle, wrong-fact and
empty summaries). The server counts concurrent page requests itself, so peak concurrency never comes from a harness.
Per arm: wall time, time of the last summary, peak RSS of the whole process tree sampled at 10 Hz (every descendant,
curl included), CPU seconds, peak process count, tokens or cost as reported, correct and completed jobs.

```sh
cargo build --release --all-features
python3 eval/suite.py plan --tier fan100 [--codex-model GPT_MODEL] [--name suite-YYYYMMDD-fan100]
git add eval/evidence/<name> && git commit && git push
python3 eval/suite.py run eval/evidence/<name>
```

Arms (default `hrns-fan,hrns-sub,claude`, plus `hrns-fan-gpt,hrns-sub-gpt,codex` with `--codex-model`;
`--fan100-arms` overrides):

| Arm | How it runs | Fetch and strip |
| --- | --- | --- |
| `hrns-fan` | `hrns fan --nodes local:100 --retries 0` with `eval/fan/fan100-worker.lua`, one model call per job | host `http.get` and `html_text` |
| `claude` | one `claude -p` parent asked for one subagent per job (`Task,Agent,Bash,Read,Write`; WebFetch and WebSearch disallowed, because WebFetch does not reach local plain HTTP and summarizes through another model) | `curl` and whatever the subagent writes in Bash |
| `codex` | one `codex exec` parent with `--enable multi_agent`, `agents.max_threads=100`, workspace-write sandbox with network access | `curl` in its shell |
| `hrns-sub`, `hrns-sub-gpt` | one hrns Full parent with the `subagents` tool, `max_subagents=128`, `exec_network: "loopback"` | `curl` in each child's sandboxed shell |
| `hrns-fan-gpt` | `hrns-fan` with `--model <GPT model>` through the ChatGPT plan sign-in | host `http.get` and `html_text` |
| `hrns-tool` | one hrns Full parent told only that each job directory's `task.txt` holds a job; free to choose its tools; `fan_http: "loopback"` so its `fan` tool may fetch | whatever the model chooses; through the `fan` tool, a worker the model writes |

Every arm gets the same summary rule. The agent arms also get the fetch-and-write instruction for each job; the
`hrns-fan` worker does those two steps in the host, which is the point of the comparison, so its model sees only the rule
and the stripped text. hrns-fan's model call has no reasoning-effort setting; Claude Code and Codex run at effort low.
Codex reports usage from the parent's event stream only. One run per arm, 15 minutes each, no retries.

Dry runs with a fixture model (`eval/evidence/fan100-dryrun-20261110`, Mac, one run each), `hrns fan` side only:

| Server latency, fixture model time | Wall time | Peak at the server | Process-tree memory | CPU |
| --- | --- | --- | --- | --- |
| 0 ms, 0 ms | 0.7 s | 69 | 17.5 MiB | 0.1 s |
| 300 ms, 2 s | 3.0 s | 100 | 17.3 MiB | 0.1 s |
| 1 s, 5 s | 11.7 s (all model calls ended at 6.0 s) | 100 | 18.5 MiB | 0.2 s |

After group commit of the settle journal (`after-group-commit/` in the same directory), the same cases took 0.1 s, 2.5 s
and 6.2 s: the last job settled within 20 ms of the last model reply, against 0.5 s, 0.5 s and 5.4 s before.

Found while building it, all fixed on the same branch:

- `hrns fan` syncs `settled.jsonl` to disk once per settled job while holding the fan state lock, so 100 jobs settled
  one after another: 0.5 s in two runs, 5.4 s in the third. Now group-committed by a journal thread.
- hrns Full's macOS command sandbox denies TCP, loopback included (checked with the same profile under
  `sandbox-exec`: curl exit 7), and Full has no fetch tool, so `hrns-sub` children could not fetch the pages. Now opt-in
  `exec_network: "loopback"` allows localhost only on macOS. Linux runs each command in its own network namespace, so
  the setting has no effect there.
- `subagents` accepts at most 64 tasks per call (`max_subagents` is capped at 64 in Full), and one call blocks until all
  its children end, so 100 jobs needed two rounds. The cap is now 128; each child's answer shown to the parent shrinks
  so all answers together stay within 64 KiB.
- `hrns fan` routes `claude-*`, `fixture:MS` and Chat Completions only; the ChatGPT plan route is missing, so hrns
  could not be paired with Codex on the same GPT model. `gpt-*` now uses the Codex endpoint and stored sign-in Full
  uses (tested against a mock endpoint only).

Estimates for one run per arm, before the plan: `hrns-fan` about 10-30 s and well under 1 USD (about 2,000 characters, roughly 600 input and 150
output tokens per page); Claude Code 5-15 min depending on how many subagents it runs at once, roughly 5-15 USD
(about 50-100k mostly cached input tokens per subagent); Codex 5-15 min on plan quota.

## Why these parts, and what was left out

Chosen from every earlier comparison (records in `eval/evidence/`):

- **Kept: footprint.** Zero cost and separates the harnesses by one to two orders of magnitude. It was measured
  by hand before (2026-11-04); now it is scripted and includes opencode and Pi.
- **Kept: single (good-problems smoke set).** Rounds 1-38 showed pass rates tie between hrns, Codex and Claude
  Code, but tokens per task differ several-fold; that and harness memory are the signal. Calibrated tasks with
  hidden graders, minutes per arm.
- **Kept: fan-short and fan-hard (`fan-same-model-1`).** The frozen subagent benchmark
  ([subagent-benchmark.md](subagent-benchmark.md)). Short set separates memory and CPU; only the hard set
  separated wall time, which is why it runs at releases rather than every cycle.
- **Dropped: cross-model fan** (DeepSeek vs Opus): model and harness confounded.
- **Dropped for now: Codex same-model arm, L2 practice matrix, frontend-memory**: they need the ChatGPT plan,
  which is paused. Codex stays in the footprint part.
- **Dropped for now: bench-fanout with Pi and opencode** (the only comparison that separated pass rates, hrns
  8/10, opencode 5/10, Pi 4/10 on 2026-11-03): it ran on DeepSeek through a Cloudflare key that is gone, on
  remote Linux hosts, with a regrade step. Porting it to an Anthropic model is the main gap.
- **Out of scope:** OpenCode checkpoint and cart-tax pair (comparability never established), cache probe
  (never ran, route gone), selfhost graders (one arm; regression, not comparison), Raspberry Pi fan scale (no
  competitor arm; see [native-fan.md](native-fan.md)).

## Limits

New bounded quality campaigns can set `campaign_reported_token_threshold` with `concurrency: 1`.
The runner admits jobs sequentially, counts reported parent input+output (hrns: reported total tokens),
stops admitting jobs at that threshold, and stops on missing usage. The last job can overshoot; this is
a reported-token threshold, not a hard billing cap or proof that competitors report every descendant.
Unexercised jobs and stop reasons stay in the report. Such plans pin the binary, versions and runner/task/grader
source hashes. `--preflight-only` checks a pushed plan without model calls. Older plans keep their original rules.

One Mac, one model, public tasks that were written and tuned during development; not a holdout. Single-replicate
cycle results are noisy on wall time: read pass, tokens and memory, and compare wall time only with the fan
interval. Claude Code reports cost in USD; hrns reports requests and tokens. Idle memory is the UI sitting in an
empty git repository for six seconds and may include a first-run or trust prompt.
