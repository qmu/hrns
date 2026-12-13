# Full TUI and everyday usability (label: tui)

## 0. How this was established

- **Read in full**: `src/terminal/*.rs` (5,454 non-test lines), `src/terminal.rs`, `src/terminal_frame.rs`, `src/main.rs`, `src/config.rs` (args, defaults, loader), `src/control/connections.rs`, `src/control/mod.rs`, `lua/statusline.lua`, `lua/model.lua`, `lua/project.lua`, `recipes/approval_gate.lua`, `src/task_sandbox.rs`, both handoff documents, `docs/tui-operations.md`, `docs/tui-design-20261104.md`, `docs/product-requirements.md`, `help.txt`, `QUICKSTART.md`, `site/guide/{tui,models,install}.md`, `site/reference/{cli,config}.md`. **Read in part**: `lua/core.lua`, `lua/workflow.lua`, `lua/flow.lua`, `src/runtime.rs`, `src/provider.rs`, `src/responses.rs`, `src/workspace.rs`, `src/control/{inference,server,anthropic}.rs`, `src/daemon/queue_store.rs`, `src/web.rs`, `eval/test_native_terminal.py` (harness plus account, exit, model, continue tests), test-name lists of the other TUI drivers and `src/terminal/tests.rs`.
- **Ran, offline only**: the installed release binary `~/.local/bin/hrns` (SHA-256 `5df31ba8…`, built 11-17 03:42; last `src`/`lua` commit `1d8cdd442` at 03:44) in a scratch HOME and workspace, through a pseudo-terminal, with `--fixture` for model turns. No provider request, no real account, no cargo. Competitor CLIs: `--version` / `--help` only.
- **Not run**: the pty test suite (it writes to `/tmp`), anything with real credentials.
- Statements are from code or those runs unless marked *inferred*.

## 1. Catalogue of TUI operations

Check legend: **PTY** = `eval/test_native_terminal.py:<line>` unless another file is named (real pty, but `--fixture` and synthetic accounts). **UNIT** = `src/terminal/tests.rs:<line>`.

Two facts qualify every "PTY" cell:
- The pty drivers are **not in CI** (`.github/workflows/tiers.yml` has no `eval/` reference). The two latest recorded validations ran 13 and 8 of the 162 methods (`eval/evidence/account-recovery-20261116/installed-pty.log`, `eval/evidence/default-account-model-20261117/installed-account-tests.log`).
- Every pty test forces `--session main` (`eval/test_native_terminal.py:79-81`), so the default session path is never exercised.

### 1a. Slash commands when idle (`IDLE_COMMANDS` `src/terminal/input.rs:143-148`, dispatcher `src/terminal/run.rs:1173-1374`)

| Command | Effect | Code | Automated check |
|---|---|---|---|
| `/help` | key and command help lines | run.rs:1235-1238, 1376-1401 | PTY 2379 (one phrase) |
| `/status` | one line: queue parent, jobs, session, state, "モデル累計", per-turn limits, exec modes | run.rs:1240-1246; session.rs:370-393 | PTY 2988, 3017; UNIT 294 |
| `/usage`, `/cost` | aliases of `/status` (idle only) | run.rs:1233-1234 | none |
| `/plan` | saved plan overlay | run.rs:1247-1253; session.rs:437-468 | PTY 575, 614 |
| `/memory …` | memory map, source, summary, search (needs `recoverable_compaction`) | run.rs:1254-1264; session.rs:492-550 | PTY `eval/test_native_history_search.py:155`; UNIT 1584, 1605 |
| `/model` | picker of configured models | run.rs:1265-1272, 866-887; render.rs:140-164 | PTY 4665, 2809 |
| `/model N\|NAME` | switch to an allowed model, save `~/.hrns/tui-model` | run.rs:1273-1288, 7-18 | PTY 4665, 4693; persistence: none |
| `/open PATH[:LINE]` | file pager (`n/p`, `f/F`, `g`) | views.rs:613-622, 377-524; run.rs:695-811 | PTY 2251-2423; UNIT 107-213 |
| `/find TEXT` | workspace literal search | search.rs:85-115 | PTY `eval/test_native_workspace_find.py:20`; UNIT 1483 |
| `/search TEXT` | search this session's events | search.rs:117-167 | PTY 5209; UNIT 1451 |
| `/tools` | tool history, Enter shows result | run.rs:1299-1305; views.rs:640-673 | PTY 4534, 4995 |
| `/jobs`, `/job ID` | queue jobs (`r`, `c`, Enter) | run.rs:1306-1315, 918-962; views.rs:571-587 | PTY 4727, 4749, 5851; UNIT 24, 93 |
| `/queue …`, `/queue-note` | submit a daemon job or goal note | run.rs:1324-1332; queue.rs:206-344 | PTY 2008, 3197, 4473; `eval/test_native_daemon.py:279`; UNIT 4, 1639 |
| `/pipeline …`, `/harness …` | submit pipeline or harness jobs | run.rs:1316-1323, 1403-1538 | PTY 3233, 3307, 4107, 4147 |
| `/new`, `/clear` | fresh timestamp session | run.rs:1345-1352 | none |
| `/resume`, `/sessions` | session picker | run.rs:1292-1298, 889-916; views.rs:764-780 | PTY 4798 (`/sessions` only) |
| `/session NAME` | open or create a named session | run.rs:1353-1368 | PTY 592, 3759 |
| `/compact` | worker started with `--compact` | run.rs:1372; worker.rs:247-253, 303-304 | PTY `eval/test_native_history_search.py:62,120,166` (opt-in config) |
| `/copy` | last answer to `pbcopy` | run.rs:1196-1206, 38-43 | none |
| `/export [path]` | write transcript lines to a file | run.rs:1207-1216 | none |
| `!command` | user's own shell command in the real terminal | run.rs:1184-1195 | none |
| `/exec on\|off` | toggle command execution for later turns | run.rs:1333-1344 | PTY 3027 (`off` only) |
| `/approve CODE`, `/deny CODE` | send `APPROVE/DENY code` for the opt-in approval plugin | run.rs:1540-1546; worker.rs:205-211 | none in TUI (headless `tests/full.rs:446`; Web `eval/test_native_web.py:508`) |
| `/accounts`, `/login` | connection panel | run.rs:1369-1371; connections.rs:20-108 | PTY 2733-2885 (synthetic) |
| `/logout` | sign out current connection, keep identity | run.rs:1217-1226 | PTY 2858 |
| `/quit`, `/exit`, `exit` | leave | input.rs:385; run.rs:1077, 1181-1183 | PTY 2830, 2906, 2920; UNIT 1698 |
| `/init`, `/review` | Lua prompt commands (`h.command`) | lua/project.lua:85-88; lua/core.lua:104-118; input.rs:154-183 | catalogue only `tests/cli.rs:5661`; TUI use: none |
| unknown `/x` | refused locally, not sent to the model | run.rs:1227-1232 | PTY 2707-2708 |

While a turn runs (`RUNNING_COMMANDS` input.rs:149-152, `busy_command` run.rs:1088-1170): `/help`, `/status`, `/plan`, `/open`, `/find`, `/search`, `/tools`, `/jobs`, `/job`, `/queue`, `/queue-note`. Any other slash command is refused (run.rs:1160-1163). Plain text plus Enter stops the turn and resends the text as a new prompt (run.rs:1164-1169, delivered at 427-430; PTY 5031).

### 1b. Keys and input (`composer_event` run.rs:982-1085, `handle_event` 668-693)

| Key | Action | Code | Check |
|---|---|---|---|
| Enter | submit | run.rs:1077-1079 | PTY (many) |
| Ctrl+J | newline | run.rs:1068 | PTY 4840 |
| Alt+Enter, Shift+Enter | newline | run.rs:1069 | Alt: PTY 5180. Shift: none |
| Esc | stop the worker, cancel a pending redirect | run.rs:999-1007 | PTY 5825, 5143 |
| Ctrl+C | stop worker / discard draft / quit when empty, also from any overlay | run.rs:669-683 | PTY `eval/test_native_tui_composer.py:19`, 5851 |
| Ctrl+D | forward delete / discard / quit when empty and idle | run.rs:1036-1041 | PTY composer:114 |
| Up, Down, Ctrl+P/N | cursor in multi-line text, else prompt recall (100 entries, rebuilt from the journal) | run.rs:1025-1031; input.rs:242-294 | PTY 5060, composer:89; UNIT 1165, 1219 |
| Arrows, Ctrl+Arrows, Home/End, Ctrl+A/E | cursor movement | run.rs:1042-1045, 1064-1067 | PTY composer:151, 5190; UNIT 398-441 |
| Backspace, Delete, Ctrl+W/U/K, Ctrl+Y | delete, kill, yank | run.rs:1032-1035, 1046-1049 | PTY composer:184; UNIT 441-508 |
| Ctrl+G | edit the draft in `$VISUAL`/`$EDITOR`/`vi` | run.rs:1050-1063 | none |
| Tab | `@path` completion via `git ls-files`, else slash completion | run.rs:1018-1024; input.rs:186-240 | slash: PTY 3039, UNIT 62. `@`: UNIT 365 only |
| PgUp/PgDn, wheel | scroll transcript | run.rs:989-997, 1008-1017; screen.rs:14 | PTY 4818, 4856; UNIT 1247 |
| Bracketed paste | insert up to 16,384 bytes | run.rs:984-988; input.rs:13-24 | PTY 4827, 5178; UNIT 556 |
| `hrns "prompt"` | auto-submit at start | run.rs:267-268, 315-316 | PTY 5716 |

### 1c. Overlays and status displays

| Display | Content | Code | Check |
|---|---|---|---|
| Model / session / connection pickers | Up/Down, Enter, Esc | render.rs:140-164; run.rs:866-916; connections.rs:69-108 | PTY 4665, 4798, 2733 |
| Usage-pause panel | 2 choices plus composer | render.rs:165-178; run.rs:841-864 | PTY 2660, 2733 |
| Jobs, job detail, pipeline summary, file pager, search results, tools, plan, memory | read-only views | render.rs:19-139; views.rs | PTY as in 1a |
| Status line (Lua) | `⏸ \| root (branch) \| model effort \| C:n% W:n%`; fields symbol, running, status, root, branch, session, model, effort, context_remaining, weekly_remaining, width; override `~/.config/hrns/statusline.lua` | render.rs:194-253; statusline.rs:82-113; lua/statusline.lua:1-39 | PTY composer:44, 69; UNIT statusline.rs:125-163 |
| Activity row | spinner, 考えています/作業しています, elapsed, 直近 tok/s, 残り N 回, esc で中断 | render.rs:274-300 | PTY 3058 |
| Context line after a final answer | `コンテキスト 残り N%（usedK / limitK）` | tool_display.rs:197-201; worker.rs:134, 222 | UNIT 1238 |
| Tool rows | start row, result row, grouped reads, `編集 path (+A −R)`, exec exit and telling line | tool_display.rs:42-253 | PTY 5238, 5081; UNIT 356, 1508-1546 |
| Worker exit line, restored status | reason and "続きは新しいコメントを送信" | tool_display.rs:272-289; session.rs:331-341 | PTY 2460-2537, 648; UNIT 333 |
| Transcript on exit | log lines printed to the normal scrollback | run.rs:1568-1581 | none |

## 2. Comparison with Codex CLI and Claude Code

Competitor cells marked **H** come from the installed `--help` (codex-cli 0.169.0, Claude Code 2.1.326). Cells marked **K** are product knowledge or the repo's own source-reading note `docs/tui-design-20261104.md:21-29`, not re-verified here.

| Operation | Codex CLI | Claude Code | hrns | hrns evidence |
|---|---|---|---|---|
| Model switch | `-m` (H), `/model` (K) | `--model` (H), `/model` (K) | **partial**: `--model`, `HRNS_MODEL`, `/model` limited to the configured list; one entry without a config; no free-text name | config.rs:98, 233; run.rs:167-181, 1265-1288; pty screen |
| Reasoning effort | `-c model_reasoning_effort=…` (H), picker (K) | `--effort low..max` (H), `/effort` (K) | **missing**: config file only, low\|medium\|high, default low | worker.rs:519-528; inference.rs:1356; pty `/effort` refused |
| Approval / permission mode | `-a on-request\|never`, `-s read-only\|workspace-write\|danger-full-access` (H) | `--permission-mode` with 6 modes (H) | **partial**: no prompts by default (required); `--read-only`, `--no-exec`, `/exec on\|off`; one fixed command sandbox; opt-in approval plugin | config.rs:275-277; run.rs:1333-1344; task_sandbox.rs:74-193; approval_gate.lua |
| Interrupt | Esc (K) | Esc (K) | **present** | worker.rs:15-39; PTY 5825 |
| Steer or queue while running | Enter steers, Tab queues (K); `codex queue` (H) | Enter queues (K) | **partial**: Enter stops the turn and resends; no queue-for-later | run.rs:1164-1169, 427-430 |
| Resume / continue | `resume [--last]`, `fork` (H) | `-c`, `-r`, `--fork-session` (H) | **partial**: `--continue`, `--session`, `/resume`; two bugs (section 6); names only; no fork | session.rs:471-481; views.rs:764-780 |
| New session | `/new` (K) | `/clear` (K) | **present** (no test) | run.rs:227-244, 1345-1352 |
| Compact | `/compact` (K) | `/compact` (K) | **present**; pty-tested only with opt-in config | worker.rs:247-253 |
| Status, tokens, context | `/status`, "% context left" (K) | `/context`, `/usage`, `/status` (K) | **partial**: `C:`/`W:` meters, `/status`; no per-turn or session totals; mislabelled counter | session.rs:343-393; render.rs:238-240 |
| Diff / undo | `/diff`, `apply` (H), Esc Esc (K) | `/diff`, `/rewind` (K) | **missing**: `/diff` removed 11-16 on the user's request; no undo; edit rows show `(+A −R)` | run.rs:1227-1232; tool_display.rs:122-151 |
| File mention | `@` picker (K) | `@` picker (K) | **partial**: `@part` + Tab, git repositories only, list printed in the transcript | input.rs:186-211 |
| Image paste | `-i` (H), paste (K) | paste (K) | **missing** | provider.rs:479-481 |
| Multi-line input | Ctrl+J, Shift+Enter (K) | Shift+Enter, `\`+Enter (K) | **present**: Ctrl+J, Alt+Enter, paste, Ctrl+G; Shift+Enter depends on the terminal | run.rs:1068-1069 |
| Input history | Up (K) | Up, Ctrl+R (K) | **present**, no search | input.rs:242-284 |
| Copy | `/copy` (K) | `/copy` (K) | **partial**: `pbcopy` only; native selection; `/export` | run.rs:38-43, 1196-1216 |
| Exit | `/quit`, Ctrl+C twice (K) | `/exit`, Ctrl+D (K) | **present**: `exit`, `/quit`, `/exit`, Ctrl+C or Ctrl+D on empty input | input.rs:385 |
| Config persistence | `~/.codex/config.toml`, profiles (H) | settings files, `--settings` (H) | **missing**: no default config file; only model, connection, status-line script and plugin lock persist | config.rs:704-711; run.rs:7-18 |
| Login / account switch | `login`, `logout` (H) | `auth` (H), `/login` (K) | **partial**: `/accounts` panel, several ChatGPT accounts, API key, Claude Code client; real flows unverified | connections.rs; control/connections.rs |
| MCP management | `mcp` (H) | `mcp` (H) | **missing** as a client; `hrns mcp` only serves hrns tools | site/ops/mcp.md:1-10 |
| Background tasks | `agents` (H) | `agents` (H), Ctrl+B (K) | **partial**: `/queue`, `/jobs` through a detached daemon; no background shell | queue.rs; run.rs:918-962 |
| Headless with JSON | `exec --json`, `-o`, `--output-schema` (H) | `-p --output-format json\|stream-json` (H) | **partial**: `-p`, stdin, `--json` JSONL, `--rpc`; no final result object; 41 KB first line; Lua traceback on failure | main.rs:401-438, 484-522; offline run |

Also from `--help`: pi 1.3.0 has `--model`, `--thinking off|minimal|low|medium|high|xhigh|max`, `--list-models`; opencode 2.2.6 has `-m provider/model#variant` and `opencode models`. hrns is the only one of the five with no effort flag.

## 3. Problems the user reported on 11-16

History: `385ca61e1` 15:09 (partial outcome on usage stop), `9226fcc8e` 16:41 (continue by comment, local pause), `897409cf8` 17:13 (offered a model switch, later called wrong), `89d9ab6c1` 19:30 (real account connections, hardcoded list removed), `c29819315` 11-17 00:12 (empty model after account switch). The installed binary (03:42) contains all of them.

Local traces of the user's sessions: all 7 timestamped sessions in the repo's `.hrns` end with `tui_worker_exit` code 1 and contain no assistant event. Leftover broker logs show three starts that served 0 requests, one usage-limited first request, and two `invalid broker policy` failures at 23:59.

### 3a. Account recovery when a connection is unusable
Current code:
- A worker that ends with the usage-limit text is classified `provider_usage_limit` (worker.rs:63-74) and opens a panel with "接続アカウントを切り替える・接続し直す" and "会話に戻る" (run.rs:383, 417, 841-864; render.rs:165-178).
- The connection panel lists saved ChatGPT accounts, saved Anthropic API connections, and a Claude Code identity only if `claude auth status --json` reports signed in, followed by add, re-login and back rows (connections.rs:20-33).
- Choosing an account stops the broker, saves `selected-connection.json` and automatically sends a fixed Japanese user message to continue (connections.rs:42-68, 106).
- A new comment tries the paused connection once per broker run (worker.rs:379, 581-583; inference.rs:538-540, 913-920).

Gaps found by reading:
1. Only the usage-limit class opens the panel. Authentication failures are plain English lines (`provider credentials unavailable; check sign-in`, inference.rs:972-979; `connection requires sign-in`, control/connections.rs:38, 41).
2. Switching to another provider is refused without a configured model for it (connections.rs:51-54). With no config file an Anthropic API connection cannot be selected, and the TUI has no way to type a model name.
3. `claude auth status --json` blocks the UI thread for up to 3 s (connections.rs:6-18).
4. Nothing at startup or on the status line says which account is in use or that none is signed in.
5. The session keeps encrypted reasoning items in history (`src/responses.rs:13, 109`) and nothing strips them on an account switch. Whether another account accepts them is unknown.

Missing real-terminal acceptance: everything on real accounts. Tests use synthetic profiles, a fake `claude` script and fixtures (PTY 2733-2904). The add-account, re-login, Claude re-login and add-API-key rows have no test at all. `eval/evidence/account-recovery-20261116/README.md` states that no real sign-in, sign-out, account switch or inference was performed.

### 3b. Continuing by an ordinary comment
Current code:
- Any non-slash text starts a turn in the same session (run.rs:1372, 1540-1565).
- Unfinished tool calls from an interrupted turn are closed with "interrupted; execution status unknown" before the next request (lua/core.lua:392-413).
- Status and exit lines tell the user to send a comment (session.rs:331-341; tool_display.rs:288).
- `/continue` and `/diff` are refused (PTY 2698-2714; UNIT 1684; confirmed in the offline pty run).

Missing or wrong:
- The default path (timestamp session, `--continue` to the latest) has no test, and `--continue` can open the wrong file (section 6, B1).
- A conversation stops accepting prompts after 128 (B3).
- No check with a real interrupted model stream.
- `QUICKSTART.md:46-48` still documents `/diff`.

### 3c. `exit`
Current code: `exit` (any case), `/quit`, `/exit` leave from idle, from a running turn and from the usage panel (input.rs:385; run.rs:1077, 859). The connection panel accepts only the letters of "exit" (connections.rs:72-78). Offline pty: `exit` at idle ended in 50 ms with status 0 and no leftover process.

Missing: in the model, session, jobs, tools, search and file views typed text is ignored, so `exit` needs Esc first (run.rs:684-691). A one-word message "exit" can no longer be sent to the model. No test checks the terminal state after exit beyond termios equality.

### 3d. Model list not from stale hardcoded values
Current code: the hardcoded inventory is gone. The picker shows the startup model plus `elastic.models` from `--config`, same provider family, max 8, under the title "設定済みモデル（利用可否未確認）" (run.rs:167-174; render.rs:143). No catalogue is fetched.

What remains hardcoded: the default `gpt-6.1-sol` at 7 sites, and provider detection by the `claude-` prefix (run.rs:22, 27, 157; worker.rs:379).

Missing real-terminal acceptance:
- Whether `gpt-6.1-sol` is valid for the user's account today.
- A model switch in the middle of a real conversation.
- Persistence across restart (B6).
- What the user sees for an invalid model id.

## 4. What a plain `hrns` start does

Measured with the installed binary, scratch HOME, empty workspace:

| Item | Result |
|---|---|
| `hrns --version` | 5 ms |
| First full frame | 15-37 ms warm, 117 ms first run; `--continue` 19-43 ms (one 400 ms outlier) |
| Idle | CPU time 0:00.02 before and after 5 s; RSS about 7.7 MB |
| Processes | one child: `hrns --preset full --list-commands --root R`, 42-58 ms (run.rs:245-250) |
| Sockets, network, model catalogue | none |
| Project inspection | none at start |
| Files written in the workspace | `.hrns/lock`, `.hrns/witness.jsonl` |
| Files written in HOME | `~/.hrns/queues/<sha>/.hrns/{queue.record,daemon.lock,queue.lock}`, `~/.local/share/hrns-control/auth/lock`, `~/.local/share/hrns-ui/<sha>/flow.json` |
| Exit | 50 ms, status 0, no leftover process |

Startup is not the problem. The cost sits in each prompt:

1. **New worker process per prompt**, with the prompt in argv (worker.rs:240-242, 306). Offline fixture turn: 0.55-0.66 s in the TUI, 0.12-0.28 s headless.
2. **New broker per prompt** on the real route: the old `hrns control serve` is stopped and a new one started with a new grant directory (worker.rs:369-392, 546-604). Scratch directories are never removed (11 in `/tmp/.hrns-501`). Hard cap of 128 prompts per conversation (worker.rs:473-481).
3. **33 tool definitions, 29,553 bytes, in every request** of the default TUI, against 26 and 23,970 bytes headless. The extra 7 are queue tools (5,576 bytes) from the default queue attach (run.rs:182-189; worker.rs:394-417). They are not in the discoverable set (lua/workflow.lua:519-525). *Inferred*: roughly 0.8-1.0k tokens per request, using the handoff's ratio of about 4.1k tokens for the definitions.
4. **46.6 KB `run_start` per turn** in the journal (system prompt 7,071 bytes plus all 44 registered schemas). History restore reads only the last 2 MiB (session.rs:213-217) and state readers refuse journals above 16 MiB (session.rs:306-308).
5. **First prompt of a session**: the worker runs `inspect_project` itself and adds a system message of up to 4,096 bytes (lua/core.lua:934-944). Before every model request Full re-reads `AGENTS.md` and walks the workspace file list for nested ones (lua/project.lua:5-83).
6. **`prompt_cache_key` changes every turn** because it is built from pid and start time (responses.rs:30-37). *Inferred, unmeasured*: provider cache reuse across user turns is likely reduced.
7. Idle loop: 100 ms poll, queue status read every 2 s (queue.rs:49-56), hangup thread every 100 ms. CPU cost measured as zero.

Side observation: 642 of the 5,454 TUI lines mention queue, job, pipeline, harness or goal features; 22 of the 51 fields of `struct Tui` are queue or job state (run.rs:51-103).

## 5. Smallest change set for model, effort, optional approval, and per-turn usage

**S1. Effort (small).**
- `src/config.rs`: add `--effort LEVEL` and `HRNS_EFFORT` next to `--model` (:233), applied after the config file like the model (:912-914).
- `src/terminal/input.rs:143-148` and `src/terminal/run.rs` beside `/model` (:1265-1288): `/effort [LEVEL]` with the existing picker. Because the grant policy already carries `model_options` (worker.rs:371) and each prompt starts a new broker, the change applies at the next prompt with no further plumbing.
- `src/terminal/worker.rs:519-528` and `src/control/inference.rs:1356`: accept each route's full set instead of low|medium|high (the Anthropic path already accepts xhigh and max, `src/control/anthropic.rs:109`). Keep the existing no-silent-downgrade rule.
- The status line already shows effort (render.rs:198-199).

**S2. Model (small to medium).**
- `/model NAME` accepts any id of the current provider family: set `broker_model`, `config.model`, `args.model` and rebuild `allowed_models` exactly as `connections.rs:60-66` does.
- One persistence path: fix the precedence in run.rs:160-181 so a `/model` choice survives restart.
- One constant (or a first-run choice) instead of 7 literals of `gpt-6.1-sol`. Add `-m`.
- The picker shows current, configured and recently used ids. No built-in inventory.

**S3. One user settings file (medium).**
- `~/.config/hrns/config.json` in the existing `--config` schema, read by `Config::load` (config.rs:704-711) only for interactive TUI starts without `--config`/`--config-fd` (same condition as main.rs:273-275), so registered evaluations and children stay hermetic.
- Written by `/model`, `/effort`, `/approval`. It replaces `~/.hrns/tui-model`.

**S4. Optional approval policy (medium; large with a blocking ask).**
- Keep the default at no approval, as `docs/product-requirements.md:29-39` requires.
- Embed `recipes/approval_gate.lua` and select it by name: `--approval gate`, settings key, `/approval [off|gate]`. Workers already receive plugins per turn (worker.rs:279-281).
- Add `approval`, `exec` and `read_only` to the status-line fields (render.rs:238-240) and document them in `lua/statusline.lua:1-5`.
- TUI: on `approval_needed` (worker.rs:205-211) show a y/n choice that sends the existing `APPROVE/DENY <code>` prompt (run.rs:1540-1546). No protocol change, and the user never types the 32-hex code.
- Later, separate step: a blocking `host.ask` over the worker's stdin pipe (the TUI already opens one for queue control, worker.rs:312-341) so one approval costs no extra model request. Headless returns "no approver" at once and never waits.
- Add a pty test with fixture plus plugin (none exists).
- Dependency outside the TUI: approval only matters if there is something wider to approve. Today the command sandbox cannot be widened at all (section 6, B9).

**S5. Per-turn token usage (small).**
- `src/terminal/tool_display.rs:197-201`: extend the line already printed after each final answer with input, cached, output and request count from `telemetry_total`.
- `src/terminal/session.rs:343-393`: compute a real conversation total by summing the last assistant event of each run, and label "このターン" and "会話累計" separately.
- `src/terminal/render.rs:238-240`: pass `turn_tokens`, `turn_cached_tokens`, `session_tokens` to the status-line script.
- `src/main.rs:412-415`: with `--json`, print one final result object with usage and session name.

## 6. Defects found while answering (highest impact first)

| # | Defect | Evidence | How established |
|---|---|---|---|
| B9 | Model-run commands have no network, an empty HOME and 9 environment variables, with no way to widen; `git commit` fails with "Author identity unknown". Recorded requirement: "Default to full access / auto approve" (`docs/product-requirements.md:29`). | task_sandbox.rs:74-193; workspace.rs:144-207 | offline probe |
| B10 | Default TUI sends 7 queue tools (5,576 bytes) in every request | section 4 | offline measurement |
| B3 | 128 prompts per conversation, then refusal | worker.rs:473-481; UNIT 1015 | code and unit test |
| B1 | `--continue` opens "metrics" after a failed headless run | session.rs:471-481 | offline run |
| B2 | `/resume` lists `metrics`, `witness` and other non-session files | views.rs:764-780 | offline pty |
| B5 | `/status` "モデル累計" is the last turn only | session.rs:343-393 | offline pty |
| B4 | Broker scratch directories and grant directories accumulate | worker.rs:421-460 | 11 leftover directories |
| B11 | `prompt_cache_key` per process | responses.rs:30-37 | code |
| B12 | 46.6 KB `run_start` per turn in the journal and in `--json` output | lua/core.lua:946 | offline measurement |
| B6 | `/model` choice not remembered once a connection has a saved model | run.rs:160-181 | code (likely) |
| B15 | Auth failure does not lead to the accounts panel; cross-provider switch refused without a configured model | section 3a | code |
| B7 | Shift+Enter documented but not enabled by any keyboard protocol request | run.rs:1069; Cargo.toml:38 | code (likely) |
| B14 | Headless provider failure prints a Lua stack traceback | offline run | observed |
| B13 | pty tests outside CI; one test likely stale (`eval/test_native_terminal.py:5125`) | tiers.yml; run.rs:161-166 | code (likely) |
| B8 | Stale texts: `/exec on` says "OS隔離はありません" (run.rs:1338); `QUICKSTART.md:46-48` documents `/diff`; `site/guide/tui.md:46, 58` | files | read |
| B16 | Transcript capped at 1,000 lines, so `/export` and the exit transcript are partial | tool_display.rs:33, 38 | code |
| B17 | `/copy` works on macOS only | run.rs:38-43 | code |