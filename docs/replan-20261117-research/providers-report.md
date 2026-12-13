# hrns: providers, model and effort selection, request parameters, caching

Repository root: `/Users/user/projects/hrns` (branch `work-20261110-213118`, HEAD `56c897b95`). Citations are repo-relative. **[V]** means verified by reading code or parsing evidence; **[I]** means inferred.

## 0. Method and caveats

- Read-only: no cargo, no model or provider request, no credential file opened.
- Campaign A is `eval/evidence/four-client-protocol-v5-run-20261117` (11 cells, 109 settled requests). Campaign B is `eval/evidence/native-selected-v2-run-20261117` (46 cells, 360 requests), used as a larger supplement.
- Five conditions shape what the captures can show [V]:
  1. `native-call-N/request.json` is the body after the evaluation gateway rewrote it for Pi and OpenCode (`eval/sustained_goal/native_upstream.py:19-106`). The untouched client bodies are in `cell-NNN/native/gateway/<id>/client-request.json`; I use those for "what the client sent". Codex is a validated passthrough (`eval/sustained_goal/codex_common_upstream.py:47-56`).
  2. "Codex" is a restricted common-MCP profile with its shell tool disabled (`cell-003/native/launch.json`), not stock Codex.
  3. All clients were pinned to `gpt-6-luna`, effort `low`, verbosity `low`. All 109 responses report `reasoning_tokens: 0`, so nothing here tests medium or higher effort.
  4. hrns ran in a 1 GiB container (`eval/run_coding_comparison_v1.py:148`), which selects its 48 KiB edge context (`src/config.rs:611-620`), not the 512 KiB a workstation gets. Pi was given `contextWindow: 1050000`.
  5. The provider returned a different `prompt_cache_key` on every response for every client (109 of 109 in A, 360 of 360 in B). Cache-hit rates are therefore noisy for all four.

## 1. Providers and wire APIs

| Route | Selected when | Auth | Files |
| --- | --- | --- | --- |
| A. OpenAI Responses, ChatGPT-plan OAuth (default login) to `api.openai.com/v1/responses` | Full default; model not starting with `claude-` | OAuth access token from `account.json`, refreshed in the broker | `src/provider.rs:438-452`, `src/responses.rs:39-203`, `src/control/inference.rs:339-424`, `src/control/stream.rs:94-215`, `src/control/login.rs:198-360` |
| B. Same, Codex-client login to `chatgpt.com/backend-api/codex/responses` | `HRNS_LOGIN_ROUTE=codex` at login | Same token plus `chatgpt-account-id` | `src/control/inference.rs:16,20-33,366-374` |
| C. Anthropic Messages | `claude-*` model and a stored API key | `x-api-key`, `anthropic-version: 2023-06-01` | `src/control/anthropic.rs:121-318`, `src/control/anthropic/history.rs`, `src/control/inference.rs:454-485` |
| D. Claude Code CLI subprocess | `claude-*` with no stored key, or the `claude-code` connection | None in hrns (the user's `claude` login) | `src/control/anthropic.rs:320-577` |
| E. OpenAI-compatible Chat Completions | `--base-url`, `HRNS_BASE_URL` or config `base_url`; all non-Full builds | `HRNS_API_KEY` or `HRNS_API_KEY_FILE` as Bearer | `src/http_provider.rs:22-96,231-280` |
| F. Other | decision endpoint, parent or broker stdio for children, fixture, `hrns fan` in-process | per route | `src/provider.rs:231-296,418-441`, `src/fan/parent.rs:789-893` |

Not supported: OpenAI Responses with a platform API key, Anthropic OAuth, Bedrock, Vertex, Azure, Gemini native. `src/control/` also holds 2,072 lines of request profiles that route other harnesses through hrns for evaluation.

Behaviour per route [V unless marked]:

| | A and B: Responses | C: Anthropic | D: `claude` CLI | E: Chat Completions |
| --- | --- | --- | --- | --- |
| Streaming | Upstream SSE; broker buffers to `response.completed`; one reply to the worker; no deltas to the TUI | Upstream SSE; buffered to `message_stop` | stream-json; waits for the `result` event | `stream:false`, 1 MiB cap |
| Tool format | One `namespace` "hrns" holding all functions, `strict:false` (`src/responses.rs:97-116`) | `name`, `description`, `input_schema`; `tool_use` and `tool_result` | Emulated through a JSON-schema output `{text, tool_calls}` | Chat `tools` and `tool_calls` |
| Parallel calls | `parallel_tool_calls:true`; 64 accepted, 16 executed, one after another | Provider default; results merged into one user message (`anthropic.rs:142-145`) | Whatever the schema returns | Provider default |
| Reasoning | `include:[reasoning.encrypted_content]`, `store:false`; raw output items replayed verbatim (`responses.rs:77-78,195`) | thinking and redacted_thinking blocks with signatures stored, bound to a prefix hash, replayed unchanged; any prefix change is a hard error | Not visible | None; assistant message echoed as returned [I: provider-private fields are echoed too] |
| Effort | `reasoning:{effort}` | `output_config:{effort}` for low to max; `thinking` only if the parent config sets it | `--effort` | Whatever `model_options` contains, merged verbatim |
| Usage | `total_tokens` charged to worker and broker budgets; cached tokens counted at full weight | input plus cache read plus cache write; total only if all counters are present | From the CLI result | `total_tokens`, or a byte estimate |
| Caching | Per-process `prompt_cache_key`; no breakpoints unless `recipes/responses_cache.lua` is loaded | Up to four `cache_control: ephemeral` breakpoints, 5-minute lifetime, always on | Handled by Claude Code | None; `x-session-affinity` for Workers AI |

### Is caching effective by default?

Partly, and less than for OpenCode and Codex.

| Client | A: input | A: cached | A: share | B: input | B: cached | B: share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| hrns | 103,507 | 17,792 | 17.2% | 628,567 | 202,240 | 32.2% |
| Pi | 64,672 | 3,584 | 5.5% | 288,213 | 32,000 | 11.1% |
| OpenCode | 220,026 | 95,744 | 43.5% | 643,729 | 274,432 | 42.6% |
| Codex | 367,623 | 104,576 | 28.4% | 678,858 | 240,256 | 35.4% |

Per cell in A: hrns 0.0% (ttl) and 29.3% (frame); Pi 0%, 0%, 13.4%; OpenCode 0%, 43.0%, 69.9%; Codex 11.0%, 44.3%, 58.6%. Source: `campaign/cell-*/native/broker/settlement-*.json`, cross-checked against `native-call-*/response.json`.

Three hrns-specific findings [V]:

- **History is rewritten.** hrns is the only client whose next request does not begin with the previous one: 7 of 12 continuation requests in A, 21 of 70 in B. The other three: 0 of 330. Two mechanisms cause it:
  - `h.archive_old_tool_results` (`lua/model.lua:17-117`) replaces older tool results over 1,024 bytes with a 384-byte head and tail once history reaches min(context/4, 24,576) bytes. In cell-000 it cut the initial 3,105-byte read of the task files at the fourth request; in cell-004 it cut the 1,962-byte README.
  - Transient `<harness_note>` items are sent once and dropped from the next request (`lua/model.lua:198-210`, `lua/workflow.lua:369-512`).
- **Hits stay shallow.** A hit that reaches past the first prompt happened on 2 of 96 hrns requests, against 10 of 114 for Pi, 23 of 134 for OpenCode and 16 of 125 for Codex. hrns's good-looking 32% in B is mostly its large fixed prefix being cached.
- **The key is per process.** `hrns-<pid>-<nanos>` (`src/responses.rs:30-37`) changes every TUI turn because each turn is a new worker. The others send one key per session.

The evidence does not show whether the provider honours a client key at all on this account route (caveat 5), and three of four hrns hits stopped at 3,968 tokens, inside its 4,111-token tool block; I could not explain that.

## 2. Choosing the model and the effort today

| Mechanism | Model | Effort |
| --- | --- | --- |
| CLI flag | `--model NAME` (`help.txt:50`), any id | none |
| Environment | `HRNS_MODEL`, `HRNS_BASE_URL` | none |
| Config file | `model`, `elastic.models`; only with `--config FILE`, no default path | `model_options.reasoning_effort`, `verbosity`, `reasoning_summary`; `elastic.efforts` |
| TUI | `/model`, `/model N`, `/model NAME` from the allowed list; `/accounts` switches the connection and its model | none; the status line shows it |
| Persisted | `~/.hrns/tui-model` and `selected-connection.json` | nothing |
| Lua | `h.resources.set` or `once{model=}` inside granted ceilings | `h.resources.set` or `once{reasoning_effort=}`; three recipes use it |
| Built-in default | `gpt-6.1-sol`, hardcoded in 7 places | `low`, and verbosity `low` |

- **Model list source:** not live. It is the current model plus config `elastic.models` of the same provider family, at most 8 (`src/terminal/run.rs:168-176`). In a default install `/model` shows one entry.
- **Effort levels:** the default level accepts only low, medium, high (`src/control/inference.rs:1356`, `src/terminal/worker.rs:522`). Extra grants are arbitrary strings. The Anthropic mapping accepts low, medium, high, xhigh, max (`src/control/anthropic.rs:109`).
- **Mid-session change:** the model can change between prompts within the allowed list. Effort cannot be changed by the user without restarting with another config file. Lua can change it per request, but that state lives in the per-turn worker [I].

Gaps:

1. Effort has no flag, environment variable, command or persistence.
2. The default is silently `low`, for Claude as well (`output_config.effort: low`). Codex's catalog default for the same model is `medium`.
3. `xhigh`, `max` and `minimal` cannot be a session default.
4. `/model` cannot take a free-form id and has no live list.
5. The saved `/model` choice is shadowed by the connection's model at startup (`src/terminal/run.rs:161-181`), and `HRNS_MODEL` loses to it as well.
6. The provider is inferred from the `claude-` prefix; there is no explicit provider selection and no OpenAI API-key route for Responses.
7. Anthropic history is bound to its model, so switching model mid-conversation fails until a new conversation or an explicit memory transition.
8. Higher effort runs into a 175 s end-to-end request timeout (300 s maximum) and a 32,768 output-token ceiling; an output-limit stop aborts the turn (`src/control/inference.rs:1155-1169`, `lua/model.lua:520-554`).

## 3. Inference path in an ordinary Full TUI session

Processes on plain `hrns` [V]:

1. `hrns`, the TUI parent.
2. A short-lived `hrns --preset full --list-commands` at startup (`src/terminal/input.rs:166-177`; a code comment puts it at about 0.4 s).
3. Per prompt, a broker: `hrns control serve --run-dir … --parent-pid … --model … --models … --efforts … --effort low --verbosity low --max-requests 1000 --max-tokens 5000000 --max-output-tokens 32768 --timeout 175 --budget-dir …` (`src/terminal/worker.rs:546-584`). It is restarted for every new task.
4. Per turn, a worker: `hrns --preset full -p --json --session … --config worker.json -- PROMPT` (`src/terminal/worker.rs:240-306`).
5. A queue daemon only when a queue is explicit or jobs are pending. With the Claude Code connection the broker also spawns `claude` processes.

The socket is `<tmp>/hrns-terminal-<pid>-<nanos>/broker/inference.sock`; on this machine that falls back to `/tmp/.hrns-501/…` because the default temp path is too long for a Unix socket.

Every model request is relayed through the broker. The exceptions are an explicit base URL, a fixture, and `hrns fan`. Per request:

1. Lua calls `host.complete`; the worker converts chat-shaped messages to a Responses body.
2. The worker opens a new socket connection and sends one frame.
3. The broker validates the body against a frozen policy, opens the auth store, and writes `budget.json` and `request-N.json`.
4. The broker opens a new HTTPS connection (a new agent per request) and collects the whole SSE stream.
5. The broker writes `input-layout-N`, `budget`, `settlement-N` and `completion-N`, then returns one frame.
6. Around this the worker makes 7 `budget_status` round trips, each its own connection.

Costs:

- **Latency:** provider time dominates. In campaign A the median was 1.6 s to headers and 4.2 s in total per hrns request, and hrns had the lowest wall time per task (51.5 s and 64.0 s). The relay adds [I, from the sleep constants] roughly 0.1 to 0.2 s per request in polling, one TLS handshake, and 12 fsync calls; the fsyncs will cost more on an SD card. Per prompt there is also a broker restart and a worker start.
- **No streaming:** the user sees nothing until the whole response is in. In A the median first token arrived at 2.2 s but the response completed at 4.2 s, and the slowest took 16.7 s.
- **Complexity:** `src/control/` is 10,074 lines. The policy is frozen per broker, so any model or effort change means a new broker and a new budget grant.
- **Bugs found:** budget-grant directories are never pruned and cap a workspace+session at 128 prompts (`src/terminal/worker.rs:476,481`) [likely, not reproduced]; 11 leftover `hrns-terminal-*` directories were in `/tmp/.hrns-501`.

Minimum viable path that keeps "credentials stay in the parent":

- One long-lived parent (the TUI, or the headless root) hosts the provider on a thread and talks to the worker over an inherited socket pair with streamed frames.
- One worker per session through the existing `--rpc` loop (`src/main.rs:480-522`), which also keeps the cache key and Lua state stable across turns.
- Budget status travels inside each completion reply. Receipts go to one append-only journal.
- `hrns control serve` stays for explicit external-broker and sandboxed-child deployments.

The TUI parent already opens `account.json` to label accounts (`src/control/connections.rs:66-96`), so this adds no new reader of the credential store.

Credential locations (values not read):

| Location | Content | Readers |
| --- | --- | --- |
| `~/.local/share/hrns-control/auth/` | `account.json` (ChatGPT OAuth), `anthropic.json` (API key), `selected-connection.json`, `connections.json`, `inference-pause.json`, `host.json` | control commands, the broker, the TUI parent for account labels, the fan parent, and the evaluation script `eval/sustained_goal/probe_clients.py:106-107` |
| `~/.local/share/hrns-control/connections/<id>/` | Same layout per extra account; `claude-code/` holds no credential | same |
| `HRNS_API_KEY`, `HRNS_API_KEY_FILE` | Bearer for Chat Completions and decision calls | the worker itself, per request (`src/http_provider.rs:231-255`) |
| `~/.hrns/tui-model`, `~/.hrns/budget-grants/` | Not credentials | the TUI |

## 4. Request parameters, field by field

"Raw" columns are from `gateway/<id>/client-request.json` in campaign A.

| Field | hrns default Full (code) | hrns in A (raw) | Pi 1.3.0 (raw) | OpenCode 2.2.6 (raw) | Codex 0.167.1, common-MCP (raw) |
| --- | --- | --- | --- | --- | --- |
| System prompt | First `developer` item; `instructions` on route B | developer, 7,129 B, 1,329 tok | developer, 2,634 B, 581 tok | `instructions`, 9,941 chars, 2,226 tok | two developer items, 3,524 and 703 tok |
| Tools | 29 functions, 26,967 B (stable-routing capture) | 25 in one namespace, 23,011 B, 4,111 tok | 4 flat, 2,969 B, 518 tok | 11 flat, 12,976 B, 2,333 tok | 10 (5 flat, 2 namespaces), 9,578 B, 1,512 tok |
| `strict` | false | false | absent | false | false |
| `tool_choice` | not sent | not sent | not sent | not sent | `auto` |
| `parallel_tool_calls` | true | true | not sent | not sent | true |
| `reasoning` | `{effort: low}` | `{effort: low, summary: auto}` | `{effort: low, summary: auto}` | `{effort: low}` | `{effort: low, summary: auto}` |
| `text` | `{verbosity: low}` | `{verbosity: low}` | not sent | `{verbosity: low}` | `{verbosity: low}` |
| `max_output_tokens` | 32,768 (removed on route B) | 4,096 | 4,096 (from the evaluation's model file) | not sent | not sent |
| `store`, `stream`, `include` | false, true, `[reasoning.encrypted_content]` | same | same | same | same |
| temperature, top_p, truncation, service tier | not sent | not sent | not sent | not sent | not sent |
| `prompt_cache_key` | per worker process | per process | session UUID | `ses_…` session id | thread UUID |
| Cache breakpoints | none | none | none | none | none |
| `client_metadata` | none | none | none | none | 7 keys |
| History | rewritten, transient notes | rewritten | append-only | append-only | append-only |
| First-request input | not measured | 5,973 to 6,094 tok | 1,160 | 4,620 | 5,891 |

The provider echoed the same effective values for all four: temperature 1.0, top_p 0.98, tool choice auto, parallel true, truncation disabled, service tier default, cache retention 24h.

Other routes, from code: Anthropic sends `model`, `max_tokens` 32,768, `stream:true`, `output_config:{effort: low}`, `system`, `tools`, `messages`, and no `thinking`, sampling or beta fields. Chat Completions sends only `model`, `messages`, `tools`, `max_tokens` (2,048 on Minimum and Standard) and `stream:false`, with later system notes left as `system` messages mid-conversation.

Differences that plausibly matter, in order:

1. **Fixed overhead per request:** 5,440 tokens for hrns (tools plus system) against 1,099 for Pi, 4,559 for OpenCode, 5,739 for Codex. On the two tasks both ran, hrns used 103,507 input tokens over 14 requests and Pi 37,979 over 15. Swapping in Pi-sized tools and system prompt removes 60,774 of them by arithmetic on the measured attribution, leaving 42,733. That is not a prediction, since behaviour would change.
2. **History rewriting:** the model loses file content it read, and the prefix stops being reusable.
3. **Effort:** `low` by default against Codex's `medium`. No evidence yet on which is better for hrns.
4. **Output cap and timeout:** 32,768 tokens and 175 s end to end, against no cap sent by Codex or OpenCode.
5. **Cache key scope:** per turn against per session.
6. **Benchmark context:** 48 KiB for hrns in the campaigns.

Not differences: `store`, `stream`, `include`, parallel tool calls, verbosity.

## 5. Recommendations

Ordered by value for effort; details are in the structured list.

1. Session-stable cache key (S).
2. Append-only history by default; archive only as part of compaction or as an opt-in for small contexts (M, needs one bounded A/B).
3. `--effort`, `HRNS_EFFORT`, `/effort`, persisted, with levels low to max plus `default` (M).
4. Stop pinning `low`; default to the provider default or `medium`, decided by one bounded A/B (S after 3).
5. `/model` with free-form ids, `provider/model`, live lists where an endpoint exists, one persisted config file, one place for the built-in default (M).
6. Idle-based stream timeouts, no 32,768 cap on OpenAI output, output-limit as a recoverable event (M).
7. Budget status inside completion replies, one broker per session, connection reuse, one receipt journal (M).
8. Streamed deltas to the TUI and one worker per session; end state is the provider in the long-lived parent (L).
9. Prune budget grants and temp directories (S).
10. OpenAI API-key route for Responses (M).
11. Anthropic alignment: capability-checked thinking modes, explicit refusal handling, effort changes at turn boundaries (S to M).
12. Chat Completions hygiene for compatible endpoints (S).
13. Report uncached input plus output next to total tokens, and add a fixture test that request N+1 starts with request N (S).

Request defaults to adopt from the harnesses that were accepted most often (Pi and OpenCode, 9 of 10 each in the first 40 trials of B): one cache key per session, append-only history, no low output cap, effort chosen by the user with the model's default otherwise. Keep what already matches: `store:false`, `stream:true`, `include:[reasoning.encrypted_content]`, `parallel_tool_calls:true`, verbosity `low`.

Scratch scripts are in `/private/tmp/claude-501/-Users-tamurayoshiya-projects-hrns/5a6d0785-36e4-4253-834c-932e5070b615/scratchpad/providers/`; nothing in the repository was changed.