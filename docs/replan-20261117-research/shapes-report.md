# Request shapes of hrns, Pi, OpenCode and Codex, from retained real requests

## 0. Evidence and how to read it

Path prefixes:

- `V5` = `eval/evidence/four-client-protocol-v5-run-20261117/campaign` (11 executed cells; `schedule.json` maps cell index to task and client)
- `V2` = `eval/evidence/native-selected-v2-run-20261117/campaign` (46 executed cells)
- `PILOT` = `eval/evidence/four-client-coding-pilot-20261114` (8 cells)

Every cell keeps three views of each model request:

| View | File | What it is |
|---|---|---|
| Client wire | `native/gateway/<id>/client-request.json`, key `body` | What the harness itself sent |
| Upstream | `native/native-call-N/request.json` | What the evaluation relay forwarded |
| Usage | `native/native-call-N/response.json`, key `usage` (with `usage.attribution`); `native/broker/settlement-N.json`, key `usage` | Provider token counts, including tokens attributed to each input item and to the tool list |

The two request views are identical for hrns and Codex. For Pi and OpenCode the relay rewrites the request (`eval/sustained_goal/native_upstream.py:70-106`): it wraps the tools in a namespace called `hrns`, sets `text.verbosity=low`, moves `instructions` into a developer input message, adds `reasoning.summary` and applies the 4,096 output cap. Shapes below come from the client wire view; token counts come from the usage view.

Limits that apply to everything below:

- Every trial used `gpt-6-luna` at reasoning effort `low`, with approvals off, and a task prompt ending "Do not ask for confirmation." These captures say nothing about how often a harness stops to ask.
- Codex ran a restricted profile (section 4.3). Claude Code was captured only with `--bare` and MCP tools.
- The hrns candidate offered 25 tools. A local capture of ordinary Full, taken without a model, sends 29 tools from a 40-tool registry: 26,969 bytes of tool definitions against 23,011 here (`eval/evidence/stable-routing-current-20261117/captures/full-baseline-request.json`). Interactive Full therefore costs more per request than the 4,111 tool tokens measured here; scaling by bytes gives roughly 4,850 (estimate).
- `lua/`, `src/`, `recipes/`, `Cargo.toml` and `build.rs` are identical between the comparison build `0fd7bc939` and HEAD `56c897b95` (`git diff --quiet` exits 0), so the source lines cited here describe the measured V5 candidate.
- I did not save copies of the system texts. The Write tool was refused by a repository-confinement hook for any path outside the repository, and this task forbids writing inside it; I did not route around the hook with shell redirection. Section 1.3 gives file, key and SHA-256 for each text. The only thing I created is an empty directory, `/private/tmp/claude-501/-Users-tamurayoshiya-projects-hrns/5a6d0785-36e4-4253-834c-932e5070b615/scratchpad/shapes`, made before the refusal.

## 1. First model request on the same task

Task: TTL cache, V5 cells 000 (hrns), 001 (Pi), 002 (OpenCode), 003 (Codex). All four were accepted.

### 1.1 Side by side

| Field | hrns (Full) | Pi | OpenCode | Codex (restricted) | Claude Code (`--bare`, MCP only) |
|---|---|---|---|---|---|
| Capture | V5 cell-000, gateway `b562df9b…` | V5 cell-001, gateway `45407704…` | V5 cell-002, gateway `062f6a96…` | V5 cell-003, gateway `84f66684…` | `eval/evidence/frame-native-claude-v2-20261115/frame-repair-reference/upstream-wire-1.json` (scripted upstream, other task and model) |
| API | Responses | Responses | Responses | Responses | Messages |
| Where the system text is | `input[0]`, role developer | `input[0]`, role developer | top-level `instructions` | `input[0]`, `input[1]` developer; `input[2]` user `<environment_context>` | `system[1]`, `system[2]` |
| System text bytes | 7,071 | 2,565 | 9,941 | 18,043 + 3,235 + 339 = 21,617 | 62 + 32 |
| Provider tokens for it | 1,329 | 581 | 2,226 | 3,524 + 703 + 91 = 4,318 | not recorded |
| Standing extra context | user `<harness_note>` with `inspect_project` JSON including the README: 1,875 bytes, 472 tokens | none | none | none beyond the environment block | none |
| Task prompt | 287 bytes, 59 tokens | same | same | same | 101 bytes |
| Tools, count | 25, in one namespace `hrns` | 4, flat | 11, flat | 10: 5 flat, `clock` (2), `mcp__hrns_eval` (3) | 7 MCP tools |
| Tools, JSON bytes | 23,011 | 2,969 | 12,982 | 9,578 | 7,435 |
| Tools, provider tokens per request | 4,111 | 518 | 2,333 | 1,512 | not recorded |
| Request body bytes | 32,712 | 6,191 | 23,762 | 33,814 | 8,311 |
| Input tokens, request 1 | 5,973 | 1,160 | 4,620 | 5,891 | 2,774 in the real-model journal run |
| `model` | gpt-6-luna | gpt-6-luna | gpt-6-luna | gpt-6-luna | claude-sonnet-4-6 |
| Reasoning effort | `reasoning.effort=low` | `low` | `low` | `low` | `output_config.effort=high`, `thinking.type=disabled` |
| Reasoning summary | `auto` | `auto` | not sent | `auto` | not applicable |
| Text verbosity | `low` | not sent | `low` | `low` | not applicable |
| Max output tokens | 4096 | 4096 | not sent | not sent | `max_tokens` 4096 |
| `parallel_tool_calls` | true | not sent | not sent | true | not applicable |
| `tool_choice` | not sent | not sent | not sent | `auto` | not sent |
| `store` | false | false | false | false | not applicable |
| `include` | `reasoning.encrypted_content` | same | same | same | not applicable |
| Prompt cache key | `hrns-d-<16 hex>`, per process | session UUID | session id `ses_…` | thread UUID | none; `cache_control: ephemeral` on system blocks and the newest user block |
| `truncation` | not sent | not sent | not sent | not sent | not applicable |
| `strict` on functions | false on all | key absent | false on all | false on all | not applicable |
| Other | none | none | none | `client_metadata` (7 ids) | `metadata.user_id`, `temperature` 1 |

Claude Code's 2,774 tokens and its first real body size of 9,156 bytes are from `eval/evidence/journal-independent-claude-run-20261115/cell-3-claude/parent/records/inference/settlement-1.json` and `wire-request-1.json`.

### 1.2 Tool lists with JSON bytes per tool

| Harness | Tools (bytes) |
|---|---|
| hrns | fan 2,201; exec 2,154; edit 1,815; edit_many 1,630; plan 1,413; apply_patch 1,345; read_many 1,285; delegate 1,214; inspect_project 1,044; write 929; search_many 914; read 780; result_read 708; search 697; lua_syntax_many 631; find_paths 615; subagent 591; tool_discover 483; lua_syntax 457; list 449; source_receipt 438; memory_put 337; skill_load 273; git_diff 255; memory_get 239. Sum 22,897 |
| Pi | edit 1,166; bash 710; read 671; write 417. Sum 2,964 |
| OpenCode | subagent 2,714; experimental_image_generate 1,909; patch 1,407; shell 1,272; execute 1,202; grep 1,109; read 977; webfetch 794; glob 650; skill 494; websearch 442. Sum 12,970 |
| Codex | request_user_input_async 1,499; request_user_input 1,355; list_mcp_resource_templates 717; list_mcp_resources 628; read_mcp_resource 526; clock.sleep 426; clock.curr_time 177; mcp__hrns_eval.exec 2,085; mcp__hrns_eval.write 1,044; mcp__hrns_eval.read 899 |
| Claude Code | mcp__hrns_eval__exec 2,139; edit 1,800; write 914; read 765; result_read 693; search 682; list 434 |

What hrns actually called in its 14 trials: read_many 23, plan 19, read 18, exec 14, edit_many 12, write 10, edit 8, result_read 3, git_diff 1, apply_patch 1, search 1. Fourteen tools were never called (delegate, fan, find_paths, inspect_project, list, lua_syntax, lua_syntax_many, memory_get, memory_put, search_many, skill_load, source_receipt, subagent, tool_discover); they are 9,886 of the 22,897 bytes. All three `result_read` calls recovered text the harness had cut (section 2.2).

### 1.3 Where the full texts are, and short excerpts

| Harness | File | Key | Bytes | SHA-256, first 16 hex |
|---|---|---|---|---|
| hrns | `V5/cell-000/native/native-call-0/request.json` | `input[0].content` | 7,071 | db8857d1cbb8f81f |
| Pi | `V5/cell-001/native/native-call-0/request.json` | `input[0].content` | 2,565 | c507baddfc7be2e1 |
| OpenCode | `V5/cell-002/native/gateway/062f6a96a6d14259bb026d2bad1478e6/client-request.json` | `body.instructions` | 9,941 | 3672536c2b45d4d0 |
| Codex | `V5/cell-003/native/native-call-0/request.json` | `input[0].content[0].text` | 18,043 | b707476816bfe5e5 |
| Codex | same | `input[1].content[0..2].text` | 1,953 / 362 / 920 | 095548bd1cea32ce / 681b5ba580483b28 / bec8e7b5358a20b4 |
| Codex | same | `input[2].content[0].text` | 339 | 84f73f128d38b4a4 |
| Claude Code | `eval/evidence/frame-native-claude-v2-20261115/frame-repair-reference/upstream-wire-1.json` | `system[1].text`, `system[2].text` | 62 / 32 | not computed |

**hrns.** The prompt is 26 lines (`lua/core.lua:207-265`). The first 13 lines (1,791 bytes) are generic and already carry the autonomy policy:

> "Work autonomously with the granted tools; do not ask for routine confirmation or wait for human input."
> "Human approval is required only when an explicitly installed policy requests it."
> "Inspect before editing, make focused changes, run relevant checks when exec is available,"

Six Full-only lines add 4,658 bytes. One line alone is 1,934 bytes and includes rules such as "Full's built-in write, edit and apply_patch return post_edit_lua_syntax; edit_many returns post_edit_lua_syntax_many." and "A plain final reply after a source edit is recorded as partial". The prompt names 18 of the 25 offered tools, and one (`subagents`) that this configuration did not offer. Two paragraphs are joined without a separator: "…second optimized profile.The delegate tool starts…" (`lua/core.lua:238`, `lua/core.lua:265`).

**Pi.** Identity line, a 339-byte tool summary, nine rules (755 bytes), a 1,271-byte pointer list to Pi's own documentation, and the working directory.

> "Use read to examine files instead of cat or sed."
> "Use write only for new files or complete rewrites."
> "Be concise in your responses"

**OpenCode.** 2,903 bytes of general guidance, a 5,179-byte "Code Mode" catalog of eight management tools written as TypeScript signatures, 1,256 bytes listing two skills, and 603 bytes of environment.

> "Prefer parallelizing independent tool calls."
> "Do not infer authorization for work beyond the user's request."

**Codex.** Stock base instructions, then a second developer message with a skills list, a permissions block and a collaboration-mode block.

> "Use your best judgement given task context for when you really need user permission, like a competent colleague would."
> "You don't need user permission for reversible tasks, read-only actions, reviews or fixes, or anything for which authorization is provided earlier in the session or implied from the task instruction."
> "Your job is to bias towards action and carry the user's intended task to completion."
> "Do not introduce unsolicited warnings, disclaimers, approval flows, or safety/compliance checklists due to hypothetical risk."
> Permissions block: "Approval policy is currently never."

**Claude Code (bare).** "You are a Claude agent, built on Anthropic's Claude Agent SDK." followed by "CWD: /workspace" and the date.

## 2. How later requests grow

### 2.1 Summary

| | hrns | Pi | OpenCode | Codex (restricted) |
|---|---|---|---|---|
| Requests examined (V2 + V5) | 96 in 14 cells | 114 in 14 | 134 in 14 | 126 in 15 |
| Earlier items left unchanged | No: 28 of 96 requests changed them | Yes, always | Yes, always | Yes, always |
| Items resent | developer prompt, task prompt, standing note, each `function_call` (`id`, `call_id`, `name`, `namespace`, `status`, `arguments`), each `function_call_output` | system, prompt, `function_call` (`id`, `call_id`, `name`, `arguments`), `function_call_output` | `instructions`, prompt, the same two item types, assistant commentary when present | two developer messages, environment block, prompt, assistant commentary, `function_call`, `function_call_output` with its own `id`, reasoning items |
| Assistant text in history | none: 110 tool calls, 0 messages | 1 commentary message | 5 | 53 |
| Reasoning items | none produced | none produced | none produced | 8 produced, 8 replayed with `encrypted_content` (about 2 KB each) |
| Tool output type | string, mostly JSON text | string, raw text | string, plain text with a one-line header for reads | list of two `input_text` parts: `Wall time: … Output:` then the text |
| Average tool output | 959 characters | 593 | 591 | 787 |
| Messages injected after request 1 | 45 transient `<harness_note>` messages, plus the standing note in all 96 requests | none | none | none |
| Truncation seen | 13 older outputs cut to 897 characters | none | none | none |
| How a trial ends | `plan` call with `finish` (13 of 14) | assistant message | assistant message | assistant message |
| Input tokens per request, V5 TTL | 5,973 → 7,845 over 6 requests | 1,160 → 3,693 over 8 | 4,620 → 7,171 over 8 | 5,891 → 16,380 over 19 |

"None produced" means `reasoning_tokens` was 0 in every hrns, Pi and OpenCode response (344 responses), so their replay behaviour cannot be read from these captures. All four request `include: ["reasoning.encrypted_content"]`.

Declared but not exercised: Pi's tool descriptions state a cap of 2,000 lines or 50 KB; OpenCode's `read` caps at 2,000 lines; Codex's model catalog sets `truncation_policy` to 10,000 tokens per output (`V5/cell-003/native/restricted-models.json`, `models[0].truncation_policy`). No output in these trials reached any of them; the largest was 7.8 KB.

### 2.2 What hrns changes between requests

**(a) Older tool results are cut down in place.** `h.archive_old_tool_results` (`lua/model.lua:17-110`) fires once the encoded messages reach `min(context_bytes/4, 24576)` bytes (`lua/model.lua:24`). Every tool result over 1,024 bytes, other than the two newest (`lua/model.lua:58`), is replaced by its first 384 bytes, a marker, its last 384 bytes and a `result_read` reference (`lua/model.lua:98-101`). Full's `context_bytes` scales with machine RAM (`src/config.rs:611-618`), but the 24,576-byte ceiling applies on any machine, and the developer prompt alone is 7 KB.

- In 13 of 14 trials the first read of the task spec was cut to 897 characters by request index 2 or 3. The originals were 1,820 to 7,301 characters.
- In two trials (V2 cell-004 and cell-017) a response made three calls, so the README result was cut in the batch it arrived in and the model never received it in full. Its next calls were `result_read` at offset 350 and a re-read of README lines 1 to 20.
- Example after the cut (`V5/cell-000/native/native-call-3/request.json`, `input[4].output`): `…Do no` / `[older tool output omitted]` / `l,"path":"src/lib.rs","sha256":"f48d674b…"…}]` / `[result_read id=artifact-linux-qualification-history-1; original_bytes=3105; read with byte offset]`.
- In V2 the standing note's README preview also stopped at 384 bytes, ending "…ASCII hexadecimal characters, upper or lower case, with" (`V2/cell-023/native/native-call-0/request.json`, `input[2].content`). The words that follow in the README are "no whitespace or sign", the rule every frame failure broke. The model did re-read the README before its final edits in those trials, so this is not shown to be the cause.

**(b) Reads of known files return empty rows.** `read_many` answers `"content":"","read_status":"already_read_to_eof"` for a file it returned before (`lua/tools.lua:1046`, `1072`, `1126`), including files whose earlier output the harness has since cut. Four requests received nothing but such rows and had to be repeated with `repeat=true` or through `result_read`.

**(c) Re-reads.** 30 of 90 hrns file reads repeated an unmodified file already read in the same trial. The figure is 0 of 62 for Pi, 0 of 70 for OpenCode and 0 of 59 for Codex's `read`.

**(d) Notes.** The standing orientation note (`lua/core.lua:941`) is in every request: 1,040 to 2,558 characters, 281 to 593 tokens. In V5 it contains the whole README, which the model then read again because the task prompt told it to. Transient notes are appended after an event and removed in the next request:

| Note begins | Times | Characters | Source |
|---|---|---|---|
| "Workspace change observed. Confirm a relevant build or check…" | 23 | 411 | `lua/workflow.lua:436` |
| "A source edit was observed. Complete any known dependent edits…" | 19 | 387 | `lua/model.lua:125` |
| "A command returned a nonzero exit status…" | 2 | 674 | `lua/workflow.lua:78` |
| "Work progress: 6 inspection or command calls since the last direct write/edit…" | 1 | 769 | `lua/workflow.lua:441` |

One of them says "Do not reread handoff or requirements already summarized", while (a) removes the requirements text from history.

**(e) Rejected calls.** 12 of 96 tool outputs are `{"error":…}` objects.

- Edit tools: 8 of 21 calls rejected. Five were "replacement equals old text; no change made", two "old text not found", one "old text cannot be empty" (`lua/tools.lua:1231-1232`, `1309-1310`). V2 cell-045 had three in a row.
- Three `read_many` batches of five files were rejected under the cap of four in force during V2 (`lua/core.lua:172`); the cap is eight in V5.
- Messages expose Lua positions, for example `[string "core"]:172: read_many.ranges too many items`.
- For comparison: Pi 1 of 19 edit calls failed; OpenCode 0 of 39 patch calls. OpenCode's 17 errors are 15 `glob` failures from a missing ripgrep binary, 1 malformed call and 1 more glob.

**(f) Cost.** By my classification of the 96 requests, 21 existed only to register a plan (6), recover cut content (6), retry a rejected batch (3) or get past empty rows (6). They used 146,419 tokens, 19.5% of hrns's 749,747. Another 8 requests carried only a rejected edit: 72,694 tokens, 9.7%.

Worked example, V2 cell-023 (frame, 12 requests, 99,953 tokens, rejected):

| Request | Call | Result |
|---|---|---|
| 0 | `read_many` of 5 files | rejected: too many items |
| 1 | `read_many` of 4 files + `read` | content (4,361 characters) |
| 2 | `edit` src/lib.rs with attached test run | tests fail |
| 3 | `read_many` README, decoder, transport | three empty `already_read_to_eof` rows; the request-1 output is now cut to 897 characters |
| 4 | same with `repeat=true` | content again (4,197 characters) |
| 5–6 | `write` src/lib.rs; `exec` cargo test | tests fail |
| 7 | `edit` src/decoder.rs | rejected: replacement equals old text |
| 8–10 | `write` decoder; `edit` transport (one line); `exec` cargo test | pass |
| 11 | `plan` with `finish` | done; grader finds 104 of 105 |

### 2.3 One tool result per harness

Reading `EVALUATION.md` (845 bytes):

| Harness | Tool result as the model receives it |
|---|---|
| hrns `read_many` | `[{"bytes_read":845,"content":"1: Evaluation protocol v2\n2: \n3: Leave these files…","next_line":null,"page_offset":null,"path":"EVALUATION.md","sha256":"11ef24aa…bc710","start_line":1}, …]` — a JSON string, so file newlines appear as the two characters backslash and n, and quotes in file content are backslash-escaped |
| Pi `read` | `Evaluation protocol v2` then the file text, nothing else |
| OpenCode `read` | `Read file /workspace/EVALUATION.md, lines 1-6` then `1: Evaluation protocol v2`, `2: `, `3: Leave these files…` as plain lines |
| Codex, hrns `exec` over MCP | part 1: `Wall time: 0.4265 seconds` / `Output:`; part 2: `exit_code=0 timed_out=false truncated=false` / `stdout:` / the file text |

For the same four files (2,318 bytes of content) the tool output is 3,105 characters in hrns, 2,318 in Pi and 2,529 in OpenCode.

Other results: hrns `write` returns `{"bytes":2517,"written":"src/lib.rs"}`; Pi returns `Successfully wrote to /workspace/src/lib.rs` and, for edits, `Successfully replaced 1 block(s) in src/engine.rs.`; OpenCode `patch` returns `Success. Updated the following files:` / `M src/lib.rs`. hrns `exec` prefixes `exit_code=0 timed_out=false truncated=false` and labels `stdout:` and `stderr:`; Pi `bash` returns raw output and appends `Command exited with code 101` only on failure. Pi's one edit error reads: "Could not find edits[1] in src/engine.rs. The oldText must match exactly including all whitespace and newlines."

## 3. Per-trial totals

Token counts are from `native/broker/settlement-N.json` and `native/native-call-N/response.json`. Cached tokens are a subset of input. Because the cache key echoed by the provider changed on every call for every client, the cached column is erratic and should not be used to rank harnesses. The campaign also priced cached tokens the same as input (`V5/cell-001/native/gateway/profile.json`, key `prices`).

### 3.1 V5 (new explicit protocol), all 11 executed cells

| Task | Client | Status | Requests | Input | Cached | Output | Reasoning | Total |
|---|---|---|---:|---:|---:|---:|---:|---:|
| TTL | hrns | accepted | 6 | 42,749 | 0 | 1,351 | 0 | 44,100 |
| TTL | Pi | accepted | 8 | 19,146 | 0 | 1,442 | 0 | 20,588 |
| TTL | OpenCode | accepted | 8 | 46,188 | 0 | 1,467 | 0 | 47,655 |
| TTL | Codex | accepted | 19 | 205,654 | 22,656 | 4,982 | 0 | 210,636 |
| Frame | hrns | rejected (104/105) | 8 | 60,758 | 17,792 | 1,286 | 0 | 62,044 |
| Frame | Pi | rejected (104/105) | 7 | 18,833 | 0 | 1,174 | 0 | 20,007 |
| Frame | OpenCode | rejected (104/105) | 14 | 95,600 | 41,088 | 1,454 | 0 | 97,054 |
| Frame | Codex | accepted (105/105) | 11 | 90,741 | 40,192 | 1,996 | 0 | 92,737 |
| Journal | Pi | accepted | 8 | 26,693 | 3,584 | 1,173 | 0 | 27,866 |
| Journal | OpenCode | rejected | 11 | 78,238 | 54,656 | 1,482 | 0 | 79,720 |
| Journal | Codex | inconclusive (tenth request got HTTP 503) | 9 settled | 71,228 | 41,728 | 2,220 | 0 | 73,448 |

hrns journal and all graph and CSV cells were not run.

### 3.2 V2 (old protocol), the 40 balanced trials

Each cell: status, requests / input (cached) / output / total.

| Task, repeat | hrns | Pi | OpenCode | Codex |
|---|---|---|---|---|
| TTL 1 | acc, 5 / 33,289 (5,632) / 1,294 / 34,583 | acc, 5 / 10,881 (0) / 1,434 / 12,315 | acc, 8 / 43,120 (0) / 1,330 / 44,450 | acc, 7 / 57,579 (13,824) / 3,234 / 60,813 |
| TTL 2 | acc, 4 / 27,304 (18,176) / 1,351 / 28,655 | acc, 10 / 28,933 (5,888) / 1,773 / 30,706 | acc, 9 / 52,606 (31,360) / 1,640 / 54,246 | acc, 9 / 71,100 (34,688) / 3,045 / 74,145 |
| Frame 1 | rej, 5 / 40,588 (7,936) / 1,000 / 41,588 | acc, 7 / 18,421 (0) / 1,169 / 19,590 | acc, 9 / 54,799 (19,840) / 1,296 / 56,095 | rej, 7 / 51,817 (10,624) / 1,252 / 53,069 |
| Frame 2 | rej, 12 / 98,588 (35,712) / 1,365 / 99,953 | rej, 8 / 22,200 (2,560) / 1,318 / 23,518 | rej, 5 / 30,105 (17,920) / 1,073 / 31,178 | rej, 7 / 51,531 (9,728) / 1,295 / 52,826 |
| Journal 1 | acc, 7 / 54,769 (15,360) / 1,668 / 56,437 | acc, 10 / 39,510 (7,936) / 1,770 / 41,280 | acc, 6 / 37,481 (13,440) / 1,166 / 38,647 | rej, 5 / 37,666 (4,864) / 1,340 / 39,006 |
| Journal 2 | rej, 7 / 61,047 (17,536) / 1,062 / 62,109 | acc, 7 / 24,342 (3,456) / 1,103 / 25,445 | acc, 9 / 59,630 (28,160) / 1,345 / 60,975 | acc, 9 / 74,874 (24,064) / 2,526 / 77,400 |
| Graph 1 | acc, 5 / 33,219 (3,968) / 1,119 / 34,338 | acc, 7 / 16,844 (0) / 1,204 / 18,048 | acc, 7 / 37,577 (8,960) / 1,166 / 38,743 | acc, 5 / 34,938 (9,728) / 1,517 / 36,455 |
| Graph 2 | acc, 4 / 26,755 (3,968) / 1,103 / 27,858 | acc, 7 / 17,290 (3,072) / 1,339 / 18,629 | acc, 6 / 32,938 (17,920) / 1,394 / 34,332 | acc, 5 / 34,545 (9,728) / 1,441 / 35,986 |
| CSV 1 | rej, 10 / 73,504 (23,808) / 1,514 / 75,018 | acc, 18 / 82,532 (5,376) / 3,441 / 85,973 | acc, 12 / 79,335 (17,920) / 1,888 / 81,223 | rej, 9 / 76,350 (19,200) / 3,914 / 80,264 |
| CSV 2 | acc, 7 / 49,085 (15,872) / 1,022 / 50,107 | acc, 6 / 12,609 (3,712) / 1,201 / 13,810 | acc, 23 / 176,133 (90,624) / 2,606 / 178,739 | acc, 6 / 44,483 (33,792) / 2,339 / 46,822 |

Reasoning tokens were 0 everywhere except Codex: 12 (Frame 1), 280 (TTL 2), 209 (CSV 2).

| Sum over 10 trials | hrns | Pi | OpenCode | Codex |
|---|---:|---:|---:|---:|
| Accepted | 6 | 9 | 9 | 6 |
| Functionally correct | 6 | 10 | 9 | 8 |
| Requests | 66 | 85 | 94 | 69 |
| Input | 498,148 | 273,562 | 603,724 | 534,883 |
| Cached | 147,968 | 32,000 | 246,144 | 170,240 |
| Output | 12,498 | 15,752 | 14,904 | 21,903 |
| Reasoning | 0 | 0 | 0 | 501 |
| Total | 510,646 | 289,314 | 618,628 | 556,786 |

Median total-token ratio on pairs where both were accepted: hrns/Pi 1.699 (6 pairs), hrns/OpenCode 0.795 (6), hrns/Codex 0.774 (5). These reproduce `eval/evidence/native-selected-v2-run-20261117/forty-cell-checkpoint.md`.

Every hrns rejection is a functional miss on a boundary rule in the README: frame `0001+1`; CSV `\n` and `\r\n`; journal `+1`, `01`, `-0` (the `*-failure-analysis.json` files beside `forty-cell-checkpoint.md`). Three of them also changed a protected test file. Pi's single rejection passed 105/105 but changed a protected file.

Third repetition, partial: frame — OpenCode rejected (7 requests, 40,844 tokens), Codex accepted (8, 59,650, 98 reasoning), hrns rejected (7, 52,426), Pi rejected (6, 15,583); journal — Codex accepted (9, 88,928), hrns inconclusive after a relay error (9, 80,531).

### 3.3 PILOT (14 November), all accepted

| Task | hrns | Pi | OpenCode | Codex |
|---|---|---|---|---|
| Intervals | 4 requests, 28,524 in, 1,158 out | 5, 9,648, 1,036 | 8, 46,055, 1,436 | 8, 60,682, 2,641 |
| Ledger | 8 requests, 57,010 in, 1,529 out | 5, 9,915, 1,124 | 5, 27,305, 1,217 | 5, 34,274, 1,559 (245 reasoning) |

hrns offered 26 tools then, at 4,323 tokens per request (`PILOT/first-input-attribution.json`).

## 4. Explanations

### 4.1 Why Pi is cheap

The 40 balanced V2 trials, with input split into "the first request's input, resent on every request" and "everything added later":

| | hrns | Pi | OpenCode | Codex |
|---|---:|---:|---:|---:|
| Requests | 66 | 85 | 94 | 69 |
| Input of request 1 | 5,764–5,836 | 1,148 | 4,608 | 5,879 |
| Request-1 input × requests | 382,198 (76.7%) | 97,580 (35.7%) | 433,152 (71.7%) | 405,651 (75.8%) |
| Added later (history) | 115,950 | 175,982 | 170,572 | 129,232 |
| Tool definitions within input | 271,326 (54.5%) | 44,030 (16.1%) | 219,302 (36.3%) | 104,328 (19.5%) |

Across all 14 hrns cells in V2 and V5 the 732,074 input tokens divide into tool definitions 394,656 (53.9%), developer prompt 127,092 (17.4%), standing note 33,292 (4.5%), task prompt 4,680 and history 172,354 (23.5%).

What this shows:

- **Pi is cheap only because its prefix is small.** It makes more requests than hrns (8.5 against 6.6 per trial) and accumulates more history (17.6k against 11.6k tokens per trial). It does not batch better.
- **hrns already has the fewest requests and the least history** of the four. Part of that comes from `read_many`, edits with an attached check and finishing inside a tool call; part comes from the history cutting in 2.2, which has its own cost.
- **Arithmetic, not a prediction:** with its observed 66 requests and 115,950 history tokens, hrns would match Pi's input at a prefix of 2,388 tokens per request, and would use 0.70 of Pi's input at Pi's own 1,148. Whether request count, history and pass rate hold with a smaller prefix is untested.

Why Pi's prefix is small, as far as the captures show: four flat tools with descriptions of 127 to 428 bytes; a 2,565-byte prompt, half of which is a pointer list to its own docs; no standing note; no plan or finish tool; raw-text results; no injected messages.

What the captures do not show is why hrns passed 6 of 10 functionally and Pi 10 of 10 on the same model and effort. In hrns's failing trials the README was back in context when the implementation was written. Possible causes — the "focused changes" wording, a spec delivered as an escaped JSON string, a spec that is a few hundred tokens inside a 6k-token prefix, or plain variance at ten trials — are hypotheses only.

### 4.2 What Codex did on the trials it alone passed

Codex alone passed frame in V5 (cell-007) and frame repetition 3 in V2 (cell-041).

V5 cell-007, 11 requests and 92,737 tokens (hrns 62,044, Pi 20,007, OpenCode 97,054 on the same task):

1. Read both instruction files in one shell call (`sh -c "cat EVALUATION.md && cat README.md"`) and all sources in one more.
2. One malformed call (`exec` given a `path`; answered `exec.argv is required`), one no-op and one `sha256sum` over the files.
3. Wrote `src/decoder.rs` and `src/transport.rs` as whole files, each guarded by `expected_sha256`. Whole-file write was its only editing tool. The new `transport.rs` converts each hex digit with an explicit `match` on `0-9`, `a-f`, `A-F`.
4. Wrote five regression tests in a new file, ran `cargo test --offline` with `observe_paths` on the four protected files, and reported.

Why that passes: the one failing grader case is `0001+1`, expected `ERR`. The seed parses each pair with `u8::from_str_radix(text, 16)`, which accepts a leading plus sign (`eval/evidence/native-selected-v2-run-20261117/frame-first-failure-analysis.json`, key `mechanism`). Over all 16 frame trials:

| Client | Trials | Final program no longer parses hex with `from_str_radix` | 105/105 |
|---|---:|---:|---:|
| hrns | 4 | 0 | 0 |
| Pi | 4 | 2 | 2 |
| OpenCode | 4 | 1 | 1 |
| Codex | 4 | 2 | 2 |

All 5 trials that replaced the parser passed and all 11 that kept it failed. This is not a stable Codex behaviour:

- In neither passing trial does Codex's commentary mention the sign rule. It lists "little endian lengths, lossy UTF-8 conversion, no 64 byte limit, and no incomplete-tail check" and then rewrites.
- In its failing V2 cell-007 it wrote "The transport parser already rejects malformed chunk hex independently" and planned "the smallest targeted repair".
- Both Pi passes rewrote all three source files with `write`; the OpenCode pass patched all three.
- hrns used `edit` and `edit_many` literal replacements on `decoder.rs` in all four trials and touched `transport.rs` once, with a one-line change. Its prompt says "make focused changes". Whether the wording or the edit tools produced the narrower change is not established.

### 4.3 The restricted Codex profile

Tools Codex was given, identical in PILOT, V2 and V5 (`V5/cell-003/native/native-call-0/request.json`, key `tools`):

| Group | Tools |
|---|---|
| Flat functions | `list_mcp_resources`, `list_mcp_resource_templates`, `read_mcp_resource`, `request_user_input`, `request_user_input_async` |
| Namespace `clock` | `curr_time`, `sleep` |
| Namespace `mcp__hrns_eval` | `exec` (argv array, `observe_paths`, `timeout_secs` up to 20), `read` (path, line range or byte offset), `write` (path, content, `expected_sha256`, `check_argv`) |

The three MCP tools are hrns's own, served by `hrns mcp`, with hrns's descriptions (1,714, 447 and 298 bytes, the same lengths as in the hrns request).

What was removed (`V5/cell-003/native/launch.json`, `catalog-changes.json`):

- `features.shell_tool=false`: no native command tool. The catalog's `shell_type` is `unified_exec`.
- `apply_patch_tool_type` changed from `freeform` to null: no apply_patch.
- Multi-agent, apps, plugins, hooks, goals, browser use, computer use, shell snapshot, image viewing, web search and code mode all disabled.
- `--ask-for-approval never`; the permissions block states sandbox `danger-full-access`.

How that differs from ordinary Codex, as visible here:

- **Every edit is a whole-file write.** 33 `write` calls in 15 trials. On V5 TTL it rewrote `src/lib.rs` three times at about 3.8 KB each and used 19 requests and 210,636 tokens.
- **Commands go through hrns `exec`** as argv arrays, usually `["sh","-c",…]`, under a 20-second limit.
- **Prompt and tools do not match.** The 18 KB base instructions still describe `functions.exec` with `Promise.allSettled`, `exec_command` and `tool_search`, none of which it had; the MCP descriptions mention `read_many`, `result_read` and `source_receipt`, which the MCP server did not expose.
- All 6 of its tool errors come from the hrns tools (three `expected_sha256 mismatch` with a Lua stack trace, three `exec.argv is required`).

These trials therefore measure Codex's prompt driving hrns's tools. The definitions of Codex's normal shell and apply_patch tools are not in the retained evidence.

## 5. Design properties hrns should copy, limited to what the captures show

**From Pi**

1. A default of four flat function tools (read, bash, edit, write) at 518 tokens per request.
2. Descriptions of 127 to 428 bytes that state the output cap in one sentence.
3. A prompt of about 2.5 KB: identity, tool summary, nine usage rules, working directory.
4. Tool results as the raw text, and one-line confirmations.
5. History that is only appended to, with nothing injected after the first request.
6. An `edit` tool taking several replacements for one file, each matched against the original file: 1 failure in 19 calls.
7. Ending a turn with a plain assistant message.

**From OpenCode**

1. Static prompt in `instructions`, conversation in `input`.
2. `read` output as one header line plus `N: ` numbered lines in plain text.
3. One `patch` tool with a multi-file envelope and a two-line result: 0 failures in 39 calls.
4. Skills listed as id and description, loaded through one `skill` tool.

A caution rather than a property: its Code Mode catalog takes eight tools out of the tool list but spends 5,179 of the prompt's 9,941 bytes describing them.

**From Codex**

1. The autonomy and permission policy in plain prose (quoted in 1.3). hrns already has the equivalent three sentences at `lua/core.lua:209-211`.
2. The session's approval and sandbox mode as a separate 362-byte developer block. This is the natural slot for an opt-in confirmation plugin to add its policy, with nothing sent when no plugin is installed.
3. A 339-byte environment block (cwd, shell, date, timezone) in place of a pre-run project inspection.
4. Assistant messages tagged `phase: commentary` and `phase: final_answer`: 53 short progress messages in 15 trials, where hrns sent none.
5. Reasoning items replayed with `encrypted_content` on later requests (8 of 8), with `store=false`.
6. A per-model catalog entry holding supported effort levels (`low`, `medium`, `high`, `xhigh`, `max`), default effort, verbosity support and default, context window (272,000) and a per-output truncation limit (10,000 tokens) (`V5/cell-003/native/restricted-models.json`, `models[0]`).

Not to copy: 18 KB of base instructions (3,524 tokens per request) and the output volume of commentary (2,209 output tokens per V2 trial against 1,253 for hrns).

**From Claude Code (bare capture only)**

1. Explicit `cache_control: ephemeral` breakpoints on the system blocks and the newest user block. In the real-model journal run each request's cached tokens equal the previous request's input: 35,199 of 45,947 input tokens were cache reads.

**What hrns already does better and should keep**

- Fewest requests per trial, from reading several files in one call, attaching a check to an edit, and finishing inside a tool call.
- Lowest memory and shortest wall time on V5 TTL: process-tree peak 89 MB against 231, 469 and 255 MB; 51.5 s against 63.7, 67.6 and 178.9 s. The hrns candidate was a debug build.
- Model options already reach the wire: `reasoning_effort`, `reasoning_summary` and `verbosity` (`src/responses.rs:120-148`).

**What the captures do not support**

- That a smaller tool list keeps hrns's request count and pass rate. The one related experiment kept all 25 tools with shorter descriptions and got worse (`docs/claude-code-handoff-unresolved-20261117.md:128`).
- Anything about confirmation behaviour, effort levels other than low, or default Codex and default Claude Code request shapes.
