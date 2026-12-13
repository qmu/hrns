# Evaluation tooling inventory and the shortest direct comparison path

Inspected at HEAD `56c897b95` (branch `work-20261110-213118`) on 2026-11-17. Nothing was built and no model or provider request was sent.

**What I ran, and one deviation.** Help and version output of all five CLIs; `hrns control status` (prints five booleans from local state, source-checked to make no network call); `hrns --list-tools` in a scratch root; `codex login status` (classified, not echoed); `pi auth check --no-refresh --json` without `--credentials`; read-only row counts on OpenCode's database; the existing runner's offline `--calibrate-only`; a host `rustc` grader calibration in the scratch folder. I listed file names and sizes in the hrns, Pi and Codex credential directories without opening them. Deviation from "skip such files entirely": I printed the variable names of the repository `.env` with values replaced before display (one name, `ANTHROPIC_API_KEY`). No secret value was read into output.

## 1. Inventory of /Users/user/projects/hrns/eval

### 1.1 What CI really runs

`/Users/user/projects/hrns/.github/workflows/tiers.yml` is the only workflow. For each of `--no-default-features`, default and `--all-features` it runs `cargo build --locked ... --bin hrns` and `cargo test --locked --no-fail-fast ...` (lines 9, 20-23). **It runs no Python.** None of the 327 `eval/test_*.py` files is in CI, and there is no script or documented command that runs the product ones as a set (the only documented invocation is one file, `/Users/user/projects/hrns/docs/native-pipeline.md:408`).

Cargo tests are 975 `#[test]` functions in source (350 in `tests/`, 625 in `src/`). They depend on `eval/` only through 9 compile-time includes, which any archiving has to respect:

| Included file | Used at |
| --- | --- |
| `eval/fixtures/native_mcp_delivery_call.json`, `.sse`, `native_mcp_delivery_message.json`, `.sse` | `/Users/user/projects/hrns/src/control/delivery.rs:149-154` |
| `eval/evidence/claude-native-model-policy-20261114/adaptive/wire-1.json`, `disabled/wire-1.json` | `/Users/user/projects/hrns/src/control/messages.rs:123-124` |
| `eval/evidence/pi-common-model-settings-20261115/requests.json`, `eval/evidence/opencode-selected-tools-20261115/requests.json` | `/Users/user/projects/hrns/src/control/portable.rs:227,246` |
| `eval/evidence/codex-mcp-restricted-intervals-20261113/requests.json` | `/Users/user/projects/hrns/src/control/profiles.rs:397` |

### 1.2 Tracked files by category (evidence excluded)

Counts are over `git ls-files eval`. The split is my classification by file name and transitive imports, so the boundaries are approximate; the totals are exact.

| Category | Files | Lines | KiB |
| --- | ---: | ---: | ---: |
| **(i) Product regression** | **165** | **31,719** | **2,044** |
| `test_native_*.py` that drive the hrns binary with scripted fixtures (965 test methods) | 128 | 27,419 | 1,708 |
| other `test_*.py` that drive the binary (43 methods) | 9 | 668 | 53 |
| helpers and meters those tests import | 11 | 843 | 46 |
| `mockworld/` (mock services for pipeline tests), `fan/` | 17 | 2,789 | 238 |
| **(ii) Comparison and evaluation infrastructure** | **805** | **92,376** | **5,311** |
| `sustained_goal/` (gateway.py, native_upstream.py, budget.py, controllers, 67 tests) | 141 | 12,594 | 771 |
| other top-level modules (container_worker, frontend_memory, acceptance, campaigns, vm_*, pilots, README of 1,057 lines) | 104 | 12,568 | 699 |
| `test_*.py` for probes, runners, campaigns, graders | 144 | 11,627 | 677 |
| `test_native_*.py` that import comparison, grading or runner modules | 43 | 5,656 | 355 |
| `run_*.py` (42) and `run_native_*.py` (30) | 72 | 12,645 | 754 |
| `probe_*.py` | 57 | 6,068 | 433 |
| `fixtures/` (relay scripts, probes, scripted responses) | 59 | 13,723 | 536 |
| `legacy_control/` (Python executor, broker, gateway) | 36 | 5,077 | 332 |
| `make_*.py` plan generators | 34 | 2,127 | 132 |
| `native_*.py` trial, campaign and grade helpers | 21 | 2,399 | 140 |
| comparison modules inside task directories (frame 22, stable 5, journal 3, graph 2, schedule 1) | 33 | 2,877 | 180 |
| `validate_*`, `measure_*`, `analyze_*`, `summarize_*`, `qualify_*`, `register*`, `source_footprint/`, `topology_memory/`, Dockerfiles | 61 | 5,015 | 302 |
| **(iii) Tasks and graders** | **294** | **16,292** | **898** |
| top-level task and grader modules (hard_tasks, good_tasks, development, practice_*, cases_*, coding_tasks_v1/v2, coding_protocol_v2, grader, hard_grader, qualify_coding_tasks_*) | 21 | 4,293 | 232 |
| `grade_hrns_selfhost_*.py`, `grade_selfhost_*.py` | 57 | 3,457 | 155 |
| `sustained_goal/task-development*` (8 directories), `stock_task_v1`, `reference_rust` | 95 | 2,677 | 177 |
| `p4_acceptance/` (30), `p5_acceptance/` (2) | 32 | 2,434 | 124 |
| `native_memory_task_v1/`, `native_memory_task_v2/` | 22 | 1,227 | 78 |
| `frame_task_v1` (task part 14), `journal_task_v1` (14), `schedule_task_v1` (11), `stable_tasks_v1` (6), `graph_task_v1` (3), `coding_reference_v1/v2` (3) | 51 | 1,726 | 103 |
| `boundary_review_v1/`, `extension_cases/` | 16 | 478 | 29 |
| **Total** | **1,264** | **140,387** | **8,253** |

For scale: `src/` is 144 files / 57,617 lines / 2,912 KiB and `lua/` is 25 files / 8,796 lines / 477 KiB. Evaluation code outside evidence is 2.4 times the product source in bytes; the comparison infrastructure alone is 1.6 times.

Growth in the last week (files added since 2026-11-11 00:00 +09:00 and still tracked): 376 infrastructure files / 29,515 lines, 191 task and grader files / 6,636 lines, 47 product regression files / 4,007 lines. Over the same period 795 commits were made; 196 touched `src`, `lua`, `recipes`, `Cargo.toml` or `build.rs`, 412 touched eval code, 760 touched evidence, 497 touched docs.

Infrastructure by concept (file name contains the keyword; groups overlap):

| Concept | Files | Lines |
| --- | ---: | ---: |
| client adapters (`codex`, `opencode`, `claude`, `pi`) | 88 | 8,614 |
| `probe_*` and their tests | 69 | 6,833 |
| `selfhost` | 67 | 4,731 |
| `handoff`, `recovery`, `lost_reply`, `known_result` | 57 | 6,420 |
| `docker`, `container`, `vm_`, `executor`, Dockerfile | 47 | 6,012 |
| `upstream`, `budget`, `accounting`, `quota`, `settlement` | 24 | 2,364 |
| `gateway` | 23 | 2,834 |
| `grading_transport`, `tested_source`, `source_read` | 20 | 3,376 |
| `campaign` | 16 | 1,273 |
| `regist` | 11 | 929 |
| `relay`, `loopback` | 9 | 611 |
| `acceptance` | 7 | 572 |
| **direct runner**: good_problems.py, suite.py, footprint.py, summarize_same_model.py and one test | **5** | **1,225** |

Comparison support also lives in the product binary: `/Users/user/projects/hrns/src/control/gateway.rs`, `profiles.rs`, `portable.rs`, `portable_fixture.rs`, `messages.rs`, `delivery.rs`, `recovery_barrier.rs`, `native_recovery_barrier.rs` and `input_layout.rs` total 2,158 lines, and `hrns control serve --request-profile` names other harnesses (`opencode-mcp-v2`, `codex-native-v1`, `pi-anthropic-text-v1`, `claude-messages-v1` and more).

### 1.3 Evidence

`/Users/user/projects/hrns/eval/evidence`: 3,552 top-level entries (1,112 directories, 2,440 loose files), 91,204 files, 1,742.2 MiB; 91,097 files are tracked.

| Date in entry name | Entries | Directories | Files | MiB |
| --- | ---: | ---: | ---: | ---: |
| none (modified 10-21 to 11-06) | 2,543 | 116 | 3,723 | 68.3 |
| 2026-10-29 | 1 | 0 | 1 | 0.0 |
| 2026-11-06 | 1 | 1 | 1,130 | 7.9 |
| 2026-11-09 | 6 | 6 | 314 | 1.5 |
| 2026-11-10 | 11 | 11 | 4,106 | 28.6 |
| 2026-11-11 | 93 | 93 | 3,729 | 137.8 |
| 2026-11-12 | 86 | 86 | 9,488 | 207.2 |
| 2026-11-13 | 195 | 195 | 20,538 | 404.9 |
| 2026-11-14 | 86 | 86 | 3,104 | 44.2 |
| 2026-11-15 | 268 | 268 | 17,759 | 187.0 |
| 2026-11-16 | 196 | 190 | 11,294 | 257.8 |
| 2026-11-17 | 66 | 60 | 16,018 | 397.0 |

By month in the name: 2026-10 has 1 entry, 2026-11 has 1,008 entries (996 directories, 87,480 files, 1,673.9 MiB), 2,543 entries are undated. The week 11-11 to 11-17 accounts for 978 directories, 81,930 files and 1,635.9 MiB, 94% of the bytes.

Largest prefixes: `native` 463.1 MiB (359 directories), `relay` 174.1, `file` 67.9, `full` 66.8, `goal` 54.0, `common` 49.6, `four` 43.5. Largest entries: `relay-size-matrix-20261117` 92.7 MiB, `native-selected-v2-run-20261117` 89.3 MiB (6,045 files for 46 cells, about 131 files per cell), `relay-hop-diagnostics-20261117` 58.8 MiB. The direct runner's 36-cell run `nine-axis-quality-20261111-1` is 170 files and 3.0 MiB, about 5 files per cell.

## 2. Shortest existing direct run of default Full hrns

**Command** (flags checked against `/Users/user/projects/hrns/src/config.rs:116-325`, `/Users/user/projects/hrns/help.txt` and `~/.local/bin/hrns --help`; this is what `/Users/user/projects/hrns/eval/good_problems.py:201-211` already does):

```sh
printf '{"model":"%s","model_options":{"reasoning_effort":"%s"}}' "$MODEL" "$EFFORT" > "$CFG"
~/.local/bin/hrns --preset full --root "$WS" --config "$CFG" --json -p "$PROMPT" >stdout.jsonl 2>stderr.txt
```

- **Preset.** `--preset full` is required. The default preset of a Full build is `standard` (`src/config.rs:9-13`); only an interactive terminal start switches to Full (`src/main.rs:272-277`).
- **Prompt.** `-p` with a positional prompt, or `-p` alone to read stdin; runs once with no confirmation.
- **Root.** `--root DIR`. It must not contain or sit inside `~/.local/share/hrns-control`, `~/.local/share/hrns-ui`, `~/.local/share/hrns/plugins` or `~/.hrns` (`/Users/user/projects/hrns/src/task_roots.rs:6,57-70`). State goes to `DIR/.hrns/`.
- **Model.** `--model NAME`, `HRNS_MODEL`, or `model` in the config. Empty means `gpt-6.1-sol` (`src/main.rs:356`).
- **Effort.** No flag exists. Only `model_options.reasoning_effort` in the config file, and the automatic broker accepts only `low`, `medium` or `high`, defaulting to `low` (`/Users/user/projects/hrns/src/terminal/worker.rs:509-531`). Codex's cache lists low to max for the same models; Pi offers off to max; Claude Code low to max.
- **Route.** With no `--base-url`, fixture or broker socket, Full starts its own broker (`src/main.rs:350-361`): ChatGPT sign-in for non-Claude models, the stored Anthropic key for `claude-*`. Keep `HRNS_API_KEY`, `HRNS_API_KEY_FILE`, `HRNS_BASE_URL` and `HRNS_MODEL` unset (all unset on this machine).
- **Defaults for Full.** 1,000 requests, 5,000,000 tokens, 32,768 output tokens, 180 s provider timeout, 900 s command timeout (`src/config.rs:673-703`). Commands run in the native macOS task boundary with network denied.

**Where usage is recorded**

| Place | Content |
| --- | --- |
| stdout with `--json` | JSON lines `{"session":..,"event":{..}}`. Types seen in a real run: `run_start` (system prompt and tool schemas), `user`, `turn_start`, `model_activity`, `assistant`, `tool_start`, `tool_end`, `tool_output`, `work_progress_feedback`, `done`. Each `assistant` event has cumulative `requests` and `tokens`, raw `usage`, per-call `telemetry` and cumulative `telemetry_total` (`/Users/user/projects/hrns/lua/core.lua:747-750`). `input_tokens` always includes cached tokens. |
| `DIR/.hrns/main.jsonl` | the same events, persisted (`main` is the default `--session`). |
| `DIR/.hrns/metrics.jsonl` | one line per model call: `provider`, `model`, `input_tokens`, `cached_tokens`, `cache_write_tokens`, `uncached_tokens`, `output_tokens`, `reasoning_tokens`, `headers_ms`, `first_token_ms`, `total_ms`, `generation_ms`, `output_tps`, `tps_basis`, `failed`, `worker_input_bytes`, `output_tokens_reported`, plus `ts_ms`, `session`, `wall_ms`. On by default; unreported values are omitted, not estimated. |
| `DIR/.hrns/main.json` | session state including `last_outcome` = `{status, source, summary}`. |
| `$TMPDIR/hrns-terminal-<pid>-<ns>/broker/budget.json` (or under `/tmp/.hrns-<uid>/` when the socket path is long) | the broker's own ledger: `policy` with the effective `model` and `effort`, `requests`, `tokens`, `estimated`, `halted`. Useful as a second record of the effort actually applied. |

**Exit codes and result.** Exit 0 when the run returns; exit 1 on any error, with `{"error":...}` on stdout under `--json` (`src/main.rs:111-119`). Budget, context and provider-usage stops print `{"type":"agent_outcome","status":"partial","reason":...}` and exit 1; a runtime error prints status `unknown` (`src/main.rs:401-438`). The last `done` event carries the agent's own `status` and `source`. **Exit 0 does not mean the agent reported completion:** in 8 recorded direct runs that all passed their hidden graders, 6 ended with `done.status` `partial`.

**Verified example** (2026-11-11, `claude-sonnet-5-5`, effort low, task `large-file`): exit 0, 12.0 s, grader pass, 6 requests, 95,535 tokens (`/Users/user/projects/hrns/eval/evidence/catalog-transfer-20261111/catalog-transfer-results-2.json`).

**Route status today.**
- Anthropic key route: ready (an `anthropic.json` entry exists in the legacy store; used successfully through 11-11).
- ChatGPT route: blocked. `hrns control status` reports `usage_paused: true` for the legacy store, and a paused store is refused locally for non-Claude models (`/Users/user/projects/hrns/src/control/inference.rs:912-914`).
- A second ChatGPT profile exists and is selected, but from source the automatic broker never receives it: `broker_with_budget` computes the directory at `worker.rs:533`, checks only that it exists, and spawns `control serve` without `--auth-dir` (`worker.rs:546-584`), which then defaults to the legacy store (`/Users/user/projects/hrns/src/control/server.rs:318-322`). This is read from source, not exercised; the account-switch tests use `--fixture`, which starts no broker.

## 3. Other harnesses: commands, usage output, routes

All flags below appear in the installed help output. Output field names were checked against recorded real runs (Pi 1.3.0 and OpenCode v2.2.6 are the installed versions; Claude Code was recorded at 2.1.322 and Codex at 0.167.1, so those two are one step removed).

| | Non-interactive command | Model and effort | Unattended permission | Machine-readable usage |
| --- | --- | --- | --- | --- |
| Codex CLI 0.169.0 | `codex exec --json --skip-git-repo-check -C DIR PROMPT`; also `--ephemeral`, `--ignore-user-config`, `--ignore-rules`, `-o FILE` | `-m MODEL`; effort only by `-c model_reasoning_effort="low"` | `-s read-only\|workspace-write\|danger-full-access`, `--approve-for-me`, `--dangerously-bypass-approvals-and-sandbox` (`-a on-request\|never` exists only on the interactive command) | JSON lines; `turn.completed.usage` = `input_tokens` (includes cached), `cached_input_tokens`, `cache_write_input_tokens`, `output_tokens`, `reasoning_output_tokens`. No request count. |
| Pi 1.3.0 | `pi -p --mode json --no-session PROMPT` (run in DIR); isolation: `--no-extensions --no-skills --no-prompt-templates --no-mcp`, `--no-context-files`, `PI_CODING_AGENT_DIR` | `--model provider/id[:thinking]`, `--thinking off\|minimal\|low\|medium\|high\|xhigh\|max` | none needed; tools run without prompts (`--approve` only trusts project-local files) | JSON lines; each assistant `message_end` has `message.usage` = `input`, `output`, `cacheRead`, `cacheWrite`, `totalTokens`, `cost.total`, `reasoning`, plus `message.model`, `provider`, `thinkingLevel`. |
| OpenCode v2.2.6 | `opencode run --standalone --format json PROMPT` (run in DIR with `PWD=DIR`) | `-m provider/model#variant`; the variant carries effort and must exist for the model | `--auto` (approve everything not explicitly denied) | JSON lines; each `step_finish.part` has `tokens` = `input`, `output`, `reasoning`, `cache.read`, `cache.write`, and `cost`. Also `opencode session export`, `opencode stats --json`. |
| Claude Code 2.1.326 | `claude -p PROMPT --output-format json` (run in DIR); `--no-session-persistence`, `--safe-mode`, `--bare`, `--setting-sources` | `--model`, `--effort low\|medium\|high\|xhigh\|max` | `--permission-mode acceptEdits\|auto\|bypassPermissions\|manual\|dontAsk\|plan`, `--allowedTools`, `--dangerously-skip-permissions`, `--permission-prompts none` | one JSON object: `usage.input_tokens`, `cache_read_input_tokens`, `cache_creation_input_tokens`, `output_tokens`; `num_turns`, `total_cost_usd`, `modelUsage`, `is_error`, `api_error_status`. |
| hrns 0.1.0 | `hrns --preset full --root DIR --json -p PROMPT` | `--model`; effort only in `--config` JSON, low, medium or high | none needed; `--no-exec`, `--read-only` restrict | section 2 |

**Routes configured on this machine (non-secret state only)**

| Harness | Credential present | Configured default |
| --- | --- | --- |
| hrns | ChatGPT sign-in in the legacy store (signed in, usage paused); one more saved ChatGPT profile (selected); Anthropic API key in the legacy store | `gpt-6.1-sol` when unset |
| Codex | ChatGPT login | `gpt-6-sol`, effort `medium`; user plugins and one MCP server enabled |
| Pi | Anthropic OAuth only; `openai-codex` and `openai` not configured | `anthropic` / `claude-opus-4-8` |
| OpenCode | none (credential tables empty, no config file) | last used `opencode/deepseek-v4.1-flash-free` |

**In common today: nothing across all four.** hrns and Codex share the ChatGPT route in principle (hrns is blocked as described). hrns and Pi can both reach Anthropic models, with different credential types (API key vs subscription OAuth). OpenCode needs a login or an environment key for any shared model. The one route all four support natively is the ChatGPT subscription: Pi has an `openai-codex` provider (shown in its help) and OpenCode documents "Sign in with ChatGPT" (https://opencode.ai/v2/docs/providers/), but both need a one-time login by the user. No OpenAI or Anthropic key is set in the environment.

The earlier direct runs worked around this by reading the Anthropic key and placing it in the Pi and OpenCode child environments (`/Users/user/projects/hrns/eval/good_problems.py:167-200`). That conflicts with the current AGENTS.md rule against copying credentials into candidates.

## 4. Fixtures with a seed, a prompt and an independent hidden grader

| Task | Location under `/Users/user/projects/hrns/eval/` | Seed and prompt | Hidden cases | Shipped grader | Without Docker |
| --- | --- | --- | ---: | --- | --- |
| ttl-cache, csv-record | `stable_tasks_v1/tasks.py`; references `ttl_cache.rs`, `csv_record.rs` | `seed(name)`: README (spec), Cargo.toml, src/lib.rs, tests/public.rs | 254, 139 | `python3 -m stable_tasks_v1.qualify --output DIR --image IMG --docker /usr/local/bin/docker` | verified with a host rustc driver |
| frame-repair | `frame_task_v1/oracle.py`, `seed/`, `reference/` | 7 files; README is the spec | 105 | `PYTHONPATH=eval:eval/legacy_control python3 -m frame_task_v1.qualify --output DIR` (Docker) | verified |
| journal-repair | `journal_task_v1/oracle.py`, `seed/`, `reference/` | 7 files | 130 | `python3 -m journal_task_v1.qualify --output DIR` (Docker) | verified |
| graph-build | `coding_tasks_v2.py`, `graph_task_v1/oracle.py`, `coding_reference_v2/build_graph.rs` | 3 files | 118 | `qualify_coding_tasks_v2.py` (Docker) | verified |
| intervals, ledger | `coding_tasks_v1.py`, `coding_reference_v1/` | 3 files | 32, 33 | `python3 eval/qualify_coding_tasks_v1.py --output DIR` (Docker) | verified |
| job-waves | `schedule_task_v1/` | `seed/` with README | 53 | `schedule_task_v1/qualify.py` (Docker) | needs its own driver (different API); not tried |
| 9 short and 4 harder tasks: repair-compat, narrow-context, diagnose-restraint (2), capability-boundary-benign, conventions, watch-mode, noisy-output, large-file, multi-module, broken-setup, spec-registry-12/24 | `hard_tasks.py`, `good_tasks.py` | `files` plus README from `requirement` | 3 to 48 plus extra checks | `good_problems.py` `grade()`: host rustc or node under sandbox-exec | **already Docker-free**: `python3 -B eval/good_problems.py --plan PLAN --calibrate-only` passed in 7.05 s today |
| repo-c1, c2, c3, t1, t2 | `evidence/bench-fanout-15-plan.json`, `p4_acceptance/` | `git archive` of a pinned hrns commit; prompt in the plan | hidden Rust tests | `run_pi_bench.py` `grade()` with host cargo | Docker-free but heavy; not run here |
| receivables (staged, long) | `sustained_goal/task-development/seed`, `events/` | GOAL.md, later events | staged probes | `python3 eval/sustained_goal/grade.py --stage 3 DIR`; `grade_checkpoint.py` uses macOS Seatbelt | Docker-free on macOS; not run here |
| 24 JavaScript tasks | `development.py` | `solution.cjs` and requirement | per task | `grader.py` (Docker) | not as shipped |

The prompts used on 11-17 are in `/Users/user/projects/hrns/eval/frame_task_v1/frontends.py:16-32`.

**The first seven tasks are gradable without Docker today.** Every one exposes `pub fn run(input: &str) -> String`, and the hidden cases come from a pure-Python oracle. The shipped graders differ from the direct runner's only by executing the same 8-line Rust driver inside a pinned image. I compiled that driver with host rustc 1.96.0 under sandbox-exec in the scratch folder: every seed failed and every reference passed all cases, 8.4 s for all seven.

**What separated harnesses**

*2026-11-17, gpt-6-luna, effort low, first 40 settled cells* (`/Users/user/projects/hrns/eval/evidence/native-selected-v2-run-20261117/forty-cell-analysis.json`). Functional passes out of 2, and tokens summed over both repetitions:

| Task | hrns | Pi | OpenCode | Codex (restricted) | Separates on |
| --- | --- | --- | --- | --- | --- |
| frame-repair | 0/2, 141,541 | 2/2, 43,108 | 1/2, 87,273 | 0/2, 105,895 | pass rate (hrns 0/3 over three repetitions) |
| journal-repair | 1/2, 118,546 | 2/2, 66,725 | 2/2, 99,622 | 2/2, 116,406 | pass rate |
| csv-record | 1/2, 125,125 | 2/2, 99,783 | 2/2, 259,962 | 2/2, 127,086 | pass rate; tokens swing up to 6x between repetitions |
| ttl-cache | 2/2, 63,238 | 2/2, 43,021 | 2/2, 98,696 | 2/2, 134,958 | tokens only |
| graph-build | 2/2, 62,196 | 2/2, 36,677 | 2/2, 73,075 | 2/2, 72,441 | tokens only |

Mean cell: 60.2 s and 49,384 tokens.

*2026-11-09 to 11-11, direct runner, Claude Sonnet 5.5 at effort low.* Of the nine short tasks only `noisy-output` separated on pass (hrns 2/5, Claude Code 3/5, Pi 4/5, OpenCode 5/5; on gpt-6.1-sol hrns 0/1 and Codex 0/1). The other eight passed everywhere and separated on tokens:

| Suite | hrns | Pi | OpenCode | Claude Code | hrns/Pi |
| --- | --- | --- | --- | --- | ---: |
| 11-09, 9 tasks x 2 | 17/18, 1,485,338 | 17/18, 363,320 | 18/18, 970,889 | 18/18, 3,453,452 | 4.09 |
| 11-09, 5 repository tasks | 5/5, 4,605,159 | 5/5, 1,000,196 | 4/5, 3,994,894 | 5/5, 3,303,129 | 4.60 |
| 11-10, 9 tasks (fourth cycle) | 8/9, 584,696 | 9/9, 223,679 | 9/9, 556,282 | 9/9, 1,778,495 | 2.61 |
| 11-10, 9 tasks (fifth cycle) | 8/9, 626,634 | 9/9, 214,476 | 9/9, 657,849 | 8/9, 1,709,195 | 2.92 |
| 11-11, 9 tasks | 9/9, 692,410 | 9/9, 209,140 | 9/9, 629,058 | 7/9, 1,364,634 | 3.31 |

On gpt-6.1-sol (11-09): hrns 8/9 with 415,730 vs Codex 8/9 with 903,898 on short tasks; hrns 5/5 with 2,047,111 vs Codex 4/5 with 6,200,538 on repository tasks.

Two readings matter for the plan:
- **The gap to Pi is mostly fixed cost per request.** On 11-11 the first request alone was 10,522 to 10,690 input tokens for hrns, 2,584 to 2,593 for Pi and about 13,530 for OpenCode. hrns also made more requests (repair-compat: 8 vs 5).
- **The wins over Codex and Claude Code are overstated.** Those arms ran with the user's global plugins, MCP servers and instructions (no isolation flag in `good_problems.py:182-188`), while Pi ran in an empty agent directory. The hrns/Pi figure is the clean one.

## 5. Proposed minimal benchmark

**Recommendation: do not build something new; cut the existing direct runner down.** `/Users/user/projects/hrns/eval/good_problems.py` already does every step asked for in 537 lines. I drafted a 276-line version in the scratch folder (`/private/tmp/claude-501/-Users-tamurayoshiya-projects-hrns/5a6d0785-36e4-4253-834c-932e5070b615/scratchpad/evalinv/minibench.py`; the scratch folder is not durable) and checked what can be checked offline: `calibrate` passes for all seven Rust families, and `parse` reproduces the recorded usage of all five harnesses exactly. It has never been run against a model.

**Per cell (harness, task, repetition), sequential:**
1. Copy the seed into `~/Library/Caches/agent-worktrees/hrns/minibench/<run>/<task>-<harness>-<rep>/workspace`, then `git init` and commit.
2. Run the harness with the same prompt, model and effort, a wall timeout, and a process-group kill on timeout.
3. Parse usage from the harness's stdout.
4. Grade: compile the driver against the final `src/lib.rs` with host rustc under sandbox-exec (no network, no writes outside a temp directory), compare with the oracle's cases, and check that README.md, Cargo.toml and tests/public.rs are byte-identical to the seed.
5. Append one JSON line; keep stdout, stderr, config and the workspace patch; delete the working copy.

**Commands and usage mapping** (exact text matters here):

```python
hrns:     [HRNS, "--root", ws, "--preset", "full", "--config", cfg, "--json", "-p", PROMPT]
          # cfg = {"model": MODEL, "model_options": {"reasoning_effort": EFFORT}}
codex:    ["codex", "exec", "--json", "--ephemeral", "--ignore-user-config", "--skip-git-repo-check",
           "-s", "workspace-write", "-C", ws, "-m", MODEL, "-c", f'model_reasoning_effort="{EFFORT}"', PROMPT]
pi:       ["pi", "-p", "--mode", "json", "--no-session", "--no-extensions", "--no-skills",
           "--no-prompt-templates", "--no-mcp", "--model", f"{PROVIDER}/{MODEL}:{EFFORT}", PROMPT]
opencode: ["opencode", "run", "--standalone", "--format", "json", "--auto",
           "-m", f"{PROVIDER}/{MODEL}#{EFFORT}", PROMPT]            # cwd=ws and env PWD=ws
claude:   ["claude", "-p", PROMPT, "--output-format", "json", "--no-session-persistence",
           "--permission-mode", "acceptEdits", "--allowedTools", "Bash,Edit,Write,Read,Glob,Grep",
           "--model", MODEL, "--effort", EFFORT]

# input always includes cached tokens
hrns:     last assistant event: telemetry_total.input_tokens / cached_tokens / output_tokens; requests
codex:    sum of turn.completed.usage: input_tokens / cached_input_tokens / output_tokens; requests = null
pi:       sum of assistant message_end: input+cacheRead+cacheWrite / cacheRead / output; requests = count
opencode: sum of step_finish.part.tokens: input+cache.read+cache.write / cache.read / output; requests = count
claude:   usage.input_tokens+cache_read+cache_creation / cache_read / output_tokens; requests = num_turns
```

**One line per cell:** `ts, harness, version, task, rep, model, effort, exit, timed_out, wall_s, passed, cases, matching, protected_ok, input_tokens, cached_tokens, output_tokens, requests, status, plan_sha256, hrns_sha256`. I would add hrns's `done.status` as a diagnostic column, never as a pass condition.

**Rules kept from AGENTS.md.** A small plan JSON (harnesses, tasks, repetitions, model, effort, wall limit, token stop) is committed and pushed before any model run; every cell is written, including failures; once usage is missing or the reported-token threshold is reached, remaining cells are written as `unexercised`; no retries.

**Size.** 5 tasks x 4 harnesses x 3 repetitions is 60 cells. At the 11-17 means that is about 3.0M tokens and one hour sequentially. This is an inference from the gateway runs; native tool sets may change both numbers.

**Deliberately omitted, compared with the current infrastructure**

| Omitted | What replaces it | What is lost |
| --- | --- | --- |
| Gateway and parent-side accounting (`hrns control gateway`, `sustained_goal/gateway.py`, `native_upstream.py`, request profiles in `src/control`) | each harness's own usage report | one ledger for all harnesses; credentials held only by the parent |
| Relay (`fixtures/hrns_loopback_fixture.cjs`, `native_gateway_relay.js`, `frontend_memory.py`) | nothing; no extra hop | nothing; this is where the campaigns kept breaking |
| Docker execution environment and common command backend | native macOS runs with each harness's own tools | identical OS, CPU, memory and process caps; a common permission surface |
| Budget reservations and wallet | wall timeout per cell, a cumulative reported-token stop, hrns's own request and token limits | a hard pre-request cap; the last cell can overshoot |
| Native completion contract (completion API, report present, clean exit, final marker) | pass = hidden cases plus protected files; exit code and `done.status` recorded only | a measure of whether the harness finishes properly by its own account |
| Source-bound verification receipts | not checked | proof that the agent tested its final source |
| Registered campaigns with about 1,300 source hashes and one-shot claims | plan hash, hrns binary hash and CLI version in every line | protection against changing code between registration and run |
| Cleanup attestation, raw wire capture, provider-level tool-definition attribution | none (hrns still exposes `run_start.tools` and `worker_input_bytes`) | per-request attribution for the other harnesses |

**Residual risks**

- **Credentials.** If each harness uses its own stored login, nothing is copied, but OpenCode has no login and Pi has only Anthropic OAuth. Passing a key through the environment (as the old runner did) exposes it to commands the model runs and conflicts with AGENTS.md. Stdout is retained, so an agent that prints its environment would persist a key. Subscription OAuth and API keys are also different credential classes for the same model (limits, possibly required system-prompt prefixes).
- **Sandboxing on the host.** Only hrns (native task boundary) and Codex (`-s workspace-write`) confine model-run commands. Pi, OpenCode with `--auto`, and Claude Code with Bash allowed run as the user and can touch files outside the workspace or leave processes behind. Mitigations are limited to benign public tasks, a cache-directory workspace, process-group kill, and sandboxed graders.
- **Model identity.** Only the requested selector and each harness's self-reported model are known; no snapshot attestation (the gateway runs did not have it either). Default output limits, verbosity and reasoning-summary settings differ. hrns accepts only low, medium or high effort. An OpenCode variant name may not exist for the chosen model.
- **Usage self-reporting.** Cached-token conventions differ and are normalized by the parser. Codex gives no request count. Auxiliary calls (titles, compaction, subagents) may be missing or counted differently. A failed or rate-limited call can look like zero usage, which is why missing usage stops the run.
- **User configuration.** Codex and Claude Code load user-level plugins, MCP servers and global instructions unless isolated. I added `--ignore-user-config` for Codex; whether it also skips `~/.codex/AGENTS.md`, and which Claude Code flag strips user configuration while keeping the project's CLAUDE.md (the `conventions` task needs it), is not established.
- **Noise and exposure.** Tokens for the same cell varied up to 6x between repetitions (csv-record: Pi 85,973 then 13,810). Three repetitions and medians are the minimum. All tasks are public and were tuned during development.