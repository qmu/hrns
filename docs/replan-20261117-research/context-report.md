# hrns default Full: context construction and token efficiency

Repo root `/Users/user/projects/hrns`. Evidence labels used below:

- **P5** = `eval/evidence/four-client-protocol-v5-run-20261117/campaign` (four-harness comparison with the explicit evaluation protocol; `schedule.json`: cell-000 hrns TTL, 001 Pi TTL, 002 OpenCode TTL, 003 Codex TTL, 004 hrns frame, 005 Pi frame, 006 OpenCode frame, 007 Codex frame).
- **S2** = `eval/evidence/native-selected-v2-run-20261117/campaign` (earlier repeated four-harness comparison, 46 trials, 12 of them hrns).
- **LONG** = `eval/evidence/full-guidance-ab-v2-run-20261117/campaign/cell-000` (default-Full arm of a description A/B; 55 requests).
- **SHORT** = `eval/evidence/full-guidance-protocol-v2-run-20261117/campaign` (default vs shortened tool descriptions).

`native-call-N` is request N+1. `input[i]` is the 0-based item in that request.

## 0. Method and what is verified

Each `response.json` carries `usage.attribution`: tokens per input item and for the `tools` request field. Function-call items are matched by provider id; items without ids (messages, tool outputs) are matched across requests by identical content and, for new items, by a minimum-cost assignment against a text-shape estimate. On every request of every trial the category sums plus 2 framing tokens equal `usage.input_tokens`. The method reproduces two repository numbers exactly: 57,554 tool tokens of 103,507 hrns input in the first eight P5 cells, and the 1.699 median hrns/Pi ratio on the six matched accepted pairs. Scripts: `/private/tmp/claude-501/-Users-tamurayoshiya-projects-hrns/5a6d0785-36e4-4253-834c-932e5070b615/scratchpad/context/budget.py`, `items.py`, `project.py`, `final_tables.py` in the same directory.

Everything in sections 1-4 is measured from captures or read from code unless tagged *(inference)*.

## 1. Per-request budgets of three hrns trials

Fixed per request in all three: tool block 23,011 bytes = 4,111 tokens (25 tools), system prompt 7,071 bytes = 1,329 tokens (7,040 bytes = 1,323 tokens in the S2 build). Reasoning tokens are 0 on every request. "Message bytes" is the harness's own `context.bytes` (limit 49,152 in every request).

### Trial A: TTL cache, P5 cell-000, accepted, 6 requests

| req | input | cached | tools | system | user | orientation note | transient notes | prior assistant | tool results | output | message bytes | notes B | assistant B | results B | output B |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 5973 | 0 | 4111 | 1329 | 59 | 472 | 0 | 0 | 0 | 43 | 9387 | 1875 | 0 | 0 | 116 |
| 2 | 6872 | 0 | 4111 | 1329 | 59 | 472 | 0 | 45 | 854 | 80 | 13324 | 1875 | 117 | 3105 | 353 |
| 3 | 7028 | 0 | 4111 | 1329 | 59 | 472 | 0 | 127 | 928 | 802 | 14945 | 1875 | 471 | 3444 | 2649 |
| 4 | 7446 | 0 | 4111 | 1329 | 59 | 472 | 165 | 931 | 377 | 194 | 19562 | 2673 | 3121 | 1273 | 448 |
| 5 | 7585 | 0 | 4111 | 1329 | 59 | 472 | 86 | 1127 | 399 | 29 | 20736 | 2286 | 3570 | 1324 | 59 |
| 6 | 7845 | 0 | 4111 | 1329 | 59 | 472 | 0 | 1158 | 714 | 203 | 21942 | 1875 | 3630 | 2307 | 959 |
| **sum** | **42749** | **0** | **24666** | **7974** | **354** | **2832** | **251** | **3388** | **3272** | **1351** | | 12459 | 10909 | 11453 | 4584 |

Shares of input: tools 57.7%, system 18.7%, orientation 6.6%, transient notes 0.6%, prior assistant 7.9%, tool results 7.7%, user 0.8%. Tool results fall from 928 to 377 tokens at request 4 because the read_many result was clipped in place.

### Trial B: frame repair, P5 cell-004, rejected (104 of 105 hidden cases), 8 requests

| req | input | cached | tools | system | user | orientation note | transient notes | prior assistant | tool results | output | message bytes | notes B | assistant B | results B | output B |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 6094 | 0 | 4111 | 1329 | 59 | 593 | 0 | 0 | 0 | 52 | 10120 | 2558 | 0 | 0 | 54 |
| 2 | 6762 | 3968 | 4111 | 1329 | 59 | 593 | 0 | 54 | 614 | 83 | 13956 | 2558 | 56 | 2828 | 372 |
| 3 | 6924 | 5888 | 4111 | 1329 | 59 | 593 | 0 | 139 | 691 | 86 | 15634 | 2558 | 429 | 3186 | 119 |
| 4 | 7603 | 0 | 4111 | 1329 | 59 | 593 | 153 | 227 | 1129 | 419 | 19331 | 3327 | 552 | 4144 | 1319 |
| 5 | 7899 | 0 | 4111 | 1329 | 59 | 593 | 0 | 648 | 1157 | 148 | 21921 | 2558 | 1872 | 4205 | 390 |
| 6 | 8235 | 3968 | 4111 | 1329 | 59 | 593 | 165 | 798 | 1178 | 280 | 24120 | 3356 | 2263 | 4250 | 919 |
| 7 | 8475 | 0 | 4111 | 1329 | 59 | 593 | 86 | 1080 | 1215 | 29 | 26219 | 2969 | 3183 | 4348 | 59 |
| 8 | 8766 | 3968 | 4111 | 1329 | 59 | 593 | 0 | 1111 | 1561 | 189 | 27557 | 2558 | 3243 | 5459 | 890 |
| **sum** | **60758** | **17792** | **32888** | **10632** | **472** | **4744** | **404** | **4057** | **7545** | **1286** | | 22442 | 11598 | 28420 | 4122 |

Shares: tools 54.1%, system 17.5%, orientation 7.8%, transient 0.7%, assistant 6.7%, tool results 12.4%. Pi and OpenCode failed the same single hidden case with the full specification in view, so this rejection is not attributable to context handling.

### Trial C: frame repair repeat 2, S2 cell-023, rejected, 12 requests

| req | input | cached | tools | system | user | orientation note | transient notes | prior assistant | tool results | output | message bytes | notes B | assistant B | results B | output B |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 5800 | 3968 | 4111 | 1323 | 47 | 317 | 0 | 0 | 0 | 50 | 8613 | 1188 | 0 | 0 | 145 |
| 2 | 5881 | 0 | 4111 | 1323 | 47 | 317 | 0 | 52 | 29 | 76 | 9485 | 1188 | 146 | 66 | 157 |
| 3 | 7282 | 3968 | 4111 | 1323 | 47 | 317 | 0 | 130 | 1352 | 232 | 15557 | 1188 | 305 | 4715 | 668 |
| 4 | 7224 | 3968 | 4111 | 1323 | 47 | 317 | 165 | 364 | 895 | 38 | 16598 | 1986 | 974 | 3087 | 96 |
| 5 | 7248 | 3968 | 4111 | 1323 | 47 | 317 | 0 | 404 | 1044 | 50 | 17057 | 1188 | 1071 | 3594 | 138 |
| 6 | 8469 | 3968 | 4111 | 1323 | 47 | 317 | 0 | 456 | 2213 | 220 | 22204 | 1188 | 1210 | 7791 | 629 |
| 7 | 8797 | 0 | 4111 | 1323 | 47 | 317 | 86 | 678 | 2233 | 29 | 24523 | 1599 | 1840 | 7827 | 59 |
| 8 | 9230 | 3968 | 4111 | 1323 | 47 | 317 | 122 | 709 | 2599 | 33 | 26735 | 1862 | 1900 | 9129 | 69 |
| 9 | 9186 | 3968 | 4111 | 1323 | 47 | 317 | 0 | 744 | 2642 | 362 | 26841 | 1188 | 1970 | 9275 | 1298 |
| 10 | 9737 | 0 | 4111 | 1323 | 47 | 317 | 165 | 1108 | 2664 | 58 | 30854 | 1986 | 3269 | 9316 | 161 |
| 11 | 9748 | 3968 | 4111 | 1323 | 47 | 317 | 86 | 1168 | 2694 | 29 | 31376 | 1599 | 3431 | 9389 | 59 |
| 12 | 9986 | 3968 | 4111 | 1323 | 47 | 317 | 0 | 1199 | 2987 | 188 | 32546 | 1188 | 3491 | 10338 | 829 |
| **sum** | **98588** | **35712** | **49332** | **15876** | **564** | **3804** | **624** | **7012** | **21352** | **1365** | | 17348 | 19607 | 74527 | 4308 |

Shares: tools 50.0%, system 16.1%, orientation 3.9%, transient 0.6%, assistant 7.1%, tool results 21.7%. Four of the twelve requests produced only a refusal or recovery (requests 1, 4, 5, 8: 29,502 input tokens, 29.9% of the trial).

### The same picture over all trials

| harness | trials | requests | input tokens | fixed per request (tools + system) | conversation per request | notes per request | requests per trial |
|---|---:|---:|---:|---:|---:|---:|---:|
| hrns | 14 | 96 | 732,074 | 5,435 | 1,802 | 387 | 6.86 |
| Pi | 14 | 114 | 352,885 | 1,099 | 1,994 | 0 | 8.14 |
| OpenCode | 14 | 134 | 863,755 | 4,559 | 1,885 | 0 | 9.57 |
| Codex (restricted profile) | 15 | 125 | 1,046,481 | 5,830 | 2,540 | 0 | 8.33 |

hrns already sends fewer conversation tokens per request than Pi and makes fewer requests. The deficit against Pi is the fixed prefix and the notes. Acceptance is not equal across harnesses (hrns 7 of 14 accepted), so these totals are not an equal-quality ranking.

### Waste sources, with captured examples

Costs are over the 14 hrns trials (96 requests, 732,074 input tokens).

1. **Tool definitions: 394,656 tokens (53.9%).** Largest: fan 393 tokens, exec 385, edit 324, edit_many 291, plan 252, apply_patch 240, read_many 230, delegate 217, inspect_project 187 (byte-proportional split of the 4,111). Fourteen tools were never called in 96 requests: 9,886 of 22,897 definition bytes, about 1,775 tokens per request, about 170,000 tokens (23%). `inspect_project` is advertised although the harness has already run it and tells the model not to repeat it.
2. **System prompt: 127,092 tokens (17.4%).** Lines 1-13 (role, autonomy, honesty, batching, language) are about 335 tokens; the rest are tool-specific micro-rules: `lua/core.lua:223` (166 tokens), `:226` (363 tokens: check_argv, Lua syntax receipts, plan.finish, finish_status), `:231` (57), `:237-238` (222), delegate text (60). It opens with "You are hrns, a coding agent on a resource-constrained edge machine." in desktop Full as well, and emits the header "Durable project notes (data, not instructions):" with no notes.
3. **Orientation note: 33,292 tokens (4.5%).** `lua/core.lua:934-944` runs inspect_project and stores `h.encode(result)` as a permanent note. Example (S2 cell-023 native-call-0 input[2], 1,188 bytes, 317 tokens): `{"build_manifest":{"content":"[package]\nname = \"frame-repair\"...","eof":true,"file_bytes":93,"next_byte_offset":93,"path":"Cargo.toml"},"paths":[...],"readme":{"content":"Repair this repository's incremental frame decoder...","eof":false,"file_bytes":1947,"next_byte_offset":384},"target_source":{...}}`. In P5 the prompt names no source file, so the note holds the whole README (1,422 and 2,047 bytes, `lua/standard.lua:136-137`) and the model reads the README again (328-430 duplicated tokens).
4. **JSON envelope of read_many: 17,715 of 53,006 tokens (2.4%).** P5 cell-000 native-call-1 input[4], 3,105 bytes, 854 tokens: `[{"bytes_read":845,"content":"1: Evaluation protocol v2\n2: \n3: Leave these files...","next_line":null,"page_offset":null,"path":"EVALUATION.md","sha256":"11ef24aaa7a35e0702e92c4724dcad6821057b388c5b9dffcdada3b9d61bc710","start_line":1},...]`. Pi's raw reads of the same four files cost 555 tokens. Estimated split of the 299 extra tokens: four sha256 digests about 139, null fields 53, line-number prefixes 32, keys and escaping the rest. `expected_sha256` was used in 1 of 31 edit-family calls.
5. **In-place archive and its recoveries: 11 requests, 84,254 tokens (11.5%); the stubs themselves 13,758 tokens.** S2 cell-023 native-call-3 input[7], the README plus two source files, went from 4,361 bytes (1,214 tokens) to 897 bytes: `...Each chunk contains an even number of ASCII hexadecimal\n[older tool output omitted]\n ...\n[result_read id=artifact-linux-qualification-history-1; original_bytes=4361; read with byte offset]`. The model asked again and received (native-call-4 input[12], 149 tokens): `[{"bytes_read":1947,"content":"","next_line":null,"page_offset":null,"path":"README.md","read_status":"already_read_to_eof","skipped_read_through":5,"start_line":6},...]`, then repeated with `"repeat":true` and received all 4,197 bytes again (1,169 tokens, carried for seven more requests).
6. **plan: 6 plan-only responses, 37,214 tokens (5.1%), plus arguments 2,827 and echoes 1,981.** P5 cell-000 native-call-2 input[5] (call, 82 tokens) and input[6] (result, 74 tokens) are the same three plan items twice.
7. **Schema and shape errors: 4 requests, 23,208 tokens (3.2%).** `{"error":"[string \"core\"]:172: read_many.ranges too many items"}` three times (limit was 4 in the S2 build; it is 8 now, `lua/tools.lua:997`), `{"error":"[string \"core\"]:159: plan.items[1].status is required"}` once. The Lua chunk position is noise for the model.
8. **Failed edits: 8 requests, 70,513 tokens (9.6%).** `{"error":"[string \"tools\"]:1309: old text cannot be empty"}` (creating a new file through edit_many, P5 cell-004 native-call-4 input[18]; its 421-token arguments stay in history), `replacement equals old text; no change made` (edit_many gives no index of the offending replacement), `patch makes no change`. S2 cell-045 spent three consecutive requests on this after the sources had been clipped.
9. **Verbose failures: git_diff in a non-git workspace returned 7,773 bytes** of git usage text (1,795 tokens, carried for three requests; S2 cell-004).
10. **Transient notes: 3,876 tokens (0.5%).** "Workspace change observed..." 1,845, "A source edit was observed..." 1,634, "A command returned a nonzero exit status..." 244, "Work progress: 6 inspection or command calls since the last direct write/edit in this turn..." 153 (fired after six plain file reads, P5 cell-004 native-call-3 input[17]).
11. **In-band advisories and receipts in results.** `test_review=Before changing an assertion or expected output, derive the expected behavior from the user requirements...` inside a failing check result (`lua/tools.lua:126-134`, about 85 tokens, carried); `"post_edit_lua_syntax_many":[]` in every edit_many result of a Rust project.

Not a waste source: exec output. hrns `exit_code=0 timed_out=false truncated=false\nstdout:...` costs 315-346 tokens for cargo test, Pi's bash output 324-329.

## 2. Does anything change the early prefix and defeat caching?

**What hrns does (code).**

- Tool block: `h.schemas(allowed)` sorted by name on every request (`lua/core.lua:131-144`, `:642-645`). It changes when `tool_discover` enables parent tools (`lua/workflow.lua:563-574`) and when final-response filtering withholds tools (`lua/workflow.lua:24-52`). The provider renders tools first, so either change misses the cache from token 0. Neither occurred in the captures.
- System prompt: re-rendered before every request (`lua/project.lua:79-83`). Replaced in place when AGENTS.md text changes; when memory, skills or environment text changes a complete new copy is appended to history (`lua/core.lua:339-340`, confirmed by `tests/full.rs:102-116`). The second case keeps the prefix but costs about 1,330 tokens on every later request per change. Not exercised in the captures (memory_put never called).
- Notes: non-first system messages become `<harness_note>` user items at their position (`src/responses.rs:53-69`). Transient notes are appended to the request copy only, at the tail; the orientation note and budget notes stay in history. None of these disturbs the earlier prefix.
- In-place rewrite of earlier tool results by the archive (`lua/model.lua:98-101`) and by compaction. This is the one prefix mutation observed: in 13 of 14 trials, at request 3 or 4, the first or second tool result was rewritten.
- `prompt_cache_key` is per process, not per session (`src/responses.rs:30-37`).

**What the captures show.** Tool block and system prompt are byte-identical on every request of a trial and across trials of a campaign (hash check). Cached tokens across consecutive requests:

| trial | cached / input per request |
|---|---|
| hrns TTL (P5 000) | 0/5973 0/6872 0/7028 0/7446 0/7585 0/7845 |
| hrns frame (P5 004) | 0/6094 3968/6762 5888/6924 0/7603 0/7899 3968/8235 0/8475 3968/8766 |
| hrns frame repeat 2 (S2 023) | 3968/5800 0/5881 3968/7282 3968/7224 3968/7248 3968/8469 0/8797 3968/9230 3968/9186 0/9737 3968/9748 3968/9986 |

Requests 2 and 3 of the TTL trial only append to the previous request, yet nothing is cached. In the frame repeat the hit is 3,968 tokens whether or not hrns rewrote anything. So on this route the misses are not caused by hrns's mutations.

Same task, other harnesses:

| task | hrns | Pi | OpenCode | Codex |
|---|---|---|---|---|
| TTL (P5) | 0 / 42,749 (0%) | 0 / 19,146 (0%) | 0 / 46,188 (0%) | 22,656 / 205,654 (11.0%) |
| frame (P5) | 17,792 / 60,758 (29.3%) | 0 / 18,833 (0%) | 41,088 / 95,600 (43.0%) | 40,192 / 90,741 (44.3%) |
| frame repeat 2 (S2: 023, 020, 021, 022) | 35,712 / 98,588 (36.2%) | 2,560 / 22,200 (11.5%) | 17,920 / 30,105 (59.5%) | 9,728 / 51,531 (18.9%) |

Over the 46-trial campaign:

| harness | requests | cached share of input | static prefix share of input | no hit | hit within tools+system | hit beyond tools+system | hit at 90% or more of previous input |
|---|---:|---:|---:|---:|---:|---:|---:|
| hrns | 82 | 32.2% | 70.9% | 36 | 37 | 9 | 3 |
| Pi | 91 | 11.1% | 34.7% | 81 | 1 | 9 | 5 |
| OpenCode | 101 | 42.6% | 71.5% | 45 | 42 | 14 | 5 |
| Codex | 86 | 35.4% | 73.9% | 44 | 32 | 10 | 6 |

Reading: the cache on this route serves a cross-session static prefix about half the time and the conversation almost never, for every harness. A harness's cached share mostly reflects how large its static prefix is. hrns's hits are 3,968 tokens in 37 of 46 cases: they stop inside the 4,111-token tool block and never cover the system prompt, whereas OpenCode's usual hit (4,480 of a 4,559-token prefix) covers both. The cause is not determinable from the captures (open question 1). The response objects show a different `prompt_cache_key` on every call for every harness.

Consequences. On this route token savings must come from sending fewer tokens. On a route that honours conversation caching *(inference)*, the archive rewrite would re-bill everything after the rewritten item once per pass, tool_discover would re-bill the whole request, and a per-process key would cold-start every resumed session.

## 3. Compaction, truncation, pagination and whether limits are edge-sized

### Archive of old tool results (`lua/model.lua:17-117`)

- Runs for Standard and Full root sessions, before every main-agent request; off for Minimum, child tasks and native Anthropic history.
- First pass when `#h.encode(state.messages) >= min(context_bytes*0.25, 24576)`: 12,288 bytes at 48 KiB; 24,576 bytes at 128, 256 and 512 KiB. The 7 KB system prompt and the orientation note count toward it.
- Later passes when un-archived older results total `min(65536, context_bytes*0.25)`: 12,288 / 32,768 / 65,536 / 65,536 bytes.
- Every tool result over 1,024 bytes with two or more newer tool results becomes first 384 bytes + `[older tool output omitted]` + last 384 bytes + reference; the original is saved for `result_read`.
- Defect: "two newer results" counts tool messages. In a batch of three or more calls the first results are clipped before the model has seen them. Observed in S2 cell-004 and cell-017 and in LONG (the README each time, clipped to 897 bytes); all three trials failed, against 11 accepted of the other 18 default trials. This is an association in a small sample, not a demonstrated cause.
- `read_many` does not know about the clipping and answers a re-read with empty `already_read` rows (`lua/tools.lua:1020-1040`, `:1072`).
- Measured balance over 14 trials: saved 28,388 tokens (3.9%); caused 10-11 recovery requests (78,000-84,254 tokens, 10.6-11.5%).

### Compaction (`lua/compaction.lua:280-491`, triggers in `lua/model.lua`)

- Triggers: request messages above `context_limit()` (`:436-444`); once per run a budget compaction to at most 32,768 bytes when between a quarter and two thirds of `max_total_tokens` remain and messages are at least 24,576 bytes (`:404-422`); provider context error (`:525-532`); explicit `/compact`.
- `context_limit()` = min(context_bytes or a Lua target, max(32768, remaining_tokens*3/8)) (`:379-397`).
- Kept: system message; a model summary of at most limit/4 bytes (8,192 with recoverable history) plus optional source excerpt, history reference and a ledger of prior read calls; the latest user message verbatim; a tail of complete assistant/tool groups of at most limit/3 bytes.
- Summary request: no tools, transcript clipped to 65% of the limit, each tool result over 512 bytes excerpted to at most 2,048 bytes; up to two attempts; a model-free fallback if both fail.
- Cost and effect, measured: none in the 14 comparison trials (largest context 33,667 of 49,152 bytes). In LONG: two compactions at requests 23 and 40 (48,917 to 26,730 bytes and 50,749 to 26,194 bytes), 5,643 in + 987 out and 6,589 in + 782 out tokens, 14,001 tokens = 2.46% of the trial. Input per request fell only from 12,141 to 9,226 and from 12,972 to 9,664 because 5,440 tokens are fixed, and was back at the ceiling 15-16 requests later. After each compaction the model re-read sources with `repeat=true`. Over the trial 8 of 54 requests (80,114 tokens, 14.2%) were re-acquisition. The third summary request failed with `invalid_request_error` and ended the trial. There is no evidence that compaction helped and no A/B.
- With Anthropic native history the default is to stop with a partial outcome at the boundary, not to compact (`lua/compaction.lua:262-278`, `src/config.rs:576-577`).

### Tool-output truncation and read pagination

- `h.execute` (`lua/core.lua:477-502`): a result above `tool_output_bytes` is saved (up to 1 MiB) and clipped; exec keeps head and tail around `[middle omitted; final exec output follows]`, others keep a prefix and a `result_read` reference.
- `read` (`lua/tools.lua:928-950`): numbered lines `N: text` from line 1 up to `tool_output_bytes - 128` bytes, then `[next_line=N; unread suffix not validated]`; a first line that does not fit becomes a byte page of at most `min(65536, tool_output_bytes - 128)`. The 8 KiB preview is an opt-in recipe (`recipes/read_preview.lua`).
- `read_many` (`:995-1188`): up to 8 ranges sharing one `tool_output_bytes` budget, at least 256 bytes per row, `.rs` and `.lua` rows weighted double, a second pass expands clipped rows, sha256 per content row, dedup against earlier reads.
- Edit check output: `(tool_output_bytes - 512)/8`, 1,984 bytes at 16 KiB (`:411-412`). `result_read` page: `tool_output_bytes/2`. `list` 2,000 paths, `find_paths` 64 paths, `search_many` 12 matches per query by default. Files above `file_bytes` (1 MiB) cannot be read.

### Defaults by tier (`src/config.rs:568-589`, `:611-620`, `:645-647`, `:665-703`)

| setting | Minimum | Standard | Full |
|---|---|---|---|
| context_bytes | 48 KiB | 48 KiB | by RAM: 48 KiB up to 1 GiB, 128 KiB up to 4 GiB or unknown, 256 KiB up to 16 GiB, 512 KiB above |
| tool_output_bytes | 8 KiB | 8 KiB | clamp(context/8, 16 KiB, 48 KiB): 16 / 16 / 32 / 48 KiB |
| max_output_tokens | 2,048 | 2,048 | 32,768 |
| max_total_tokens | 100,000 | 2,000,000 | 5,000,000 |
| max_requests / max_turns | 40 / 24 | 200 / 200 | 1000 / 1000 |
| compaction, archive, plan, notes | none | yes | yes |
| system prompt cap (context/3) | 16 KiB | 16 KiB | 16 / 42.7 / 85.3 / 170.7 KiB |
| reply and prompt cap (context/2) | 24 KiB | 24 KiB | 24 / 64 / 128 / 256 KiB |
| archive first pass | n/a | 12,288 B | 12,288 B at 48 KiB, else 24,576 B |
| compaction retained tail (limit/3) | n/a | 16 KiB | 16 / 42.7 / 85.3 / 170.7 KiB |

Hard ceiling: context_bytes 512 KiB, tool_output_bytes at most context/2 (`:1137-1141`).

### Are the limits edge-sized?

- Context is chosen by RAM, not by the model's window. `context_bytes` counts the JSON of `state.messages` including provider item metadata: 5.5-6.1 bytes per message token in the captures. So 48 KiB is about 8-9k message tokens, about 13k tokens per request with the tool block (largest observed request: 13,082). 256 KiB is roughly 45k and 512 KiB roughly 90k message tokens *(inference from the measured ratio)*.
- The comparison ran hrns on the smallest allocation: `eval/run_coding_comparison_v1.py:148-149` gives every candidate a 1,024 MiB container and tells the frontends `context_window=1050000`; `src/config.rs:614` maps 1 GiB or less to 48 KiB. One mebibyte more would have selected 128 KiB. Every acceptance and token number for "default Full" in both campaigns therefore describes the edge profile.
- Constants that stay edge-sized on any machine: the archive's first pass at 24,576 bytes and its 768-byte stubs; "keep the two newest results"; the budget compaction target of 32,768 bytes; 2,048-byte excerpts in the summary input; the 4,096-byte caps on AGENTS.md and the orientation note. On a workstation the first archive pass still happens after two or three ordinary file reads *(inference)*.
- At 48 KiB the system prompt cap of 16,384 bytes can be reached once AGENTS.md (4,096), CLAUDE.md (3,072), nested AGENTS.md (8,192) and memory notes (context/8) are present; `h.truncate` cuts the end, where memory and skills sit (`lua/core.lua:296-304`). Not reached in the captures.
- Higher reasoning effort *(inference)*: encrypted reasoning items are kept in `state.messages` and count toward the byte budget; no capture above effort low exists.

## 4. Projection

Assumptions: number of requests and conversation content unchanged. (a) tool block min(actual, 600) tokens and system prompt min(actual, 400) tokens. (b1) transient notes removed; (b2) all harness notes removed, including the orientation note (in reality the model would then need a listing; Pi spends one request on `ls`/`find` in most trials). (c) JSON envelopes replaced by plain text: read_many rows become `== path` plus raw content, plan result becomes `plan updated`, write and edit results become one line (check output kept, advisory dropped), errors lose the Lua position; archived stubs and results that are already text are unchanged; tokens are the provider-measured tokens of each item scaled by a text-shape estimate of the rewritten text. The estimate gives 0.615-0.63 for read_many; the provider-measured ratio against Pi's raw reads of the same files is 0.650-0.679, so (c) is about 5% of read_many tokens optimistic. No behavioural response of the model is modelled.

| trial | hrns actual input | (a) | (b1) | (b2) | (c) | (a)+(b2)+(c) | Pi actual input, same task | hrns / Pi output |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A: TTL, 6 requests | 42,749 | 16,109 (-62.3%) | 42,498 (-0.6%) | 39,666 (-7.2%) | 41,759 (-2.3%) | 12,036 (-71.8%) | 19,146 (8 requests, accepted) | 1,351 / 1,442 |
| B: frame, 8 requests | 60,758 | 25,238 (-58.5%) | 60,354 (-0.7%) | 55,610 (-8.5%) | 60,142 (-1.0%) | 19,474 (-67.9%) | 18,833 (7 requests, rejected) | 1,286 / 1,174 |
| C: frame repeat 2, 12 requests | 98,588 | 45,380 (-54.0%) | 97,964 (-0.6%) | 94,160 (-4.5%) | 93,053 (-5.6%) | 35,417 (-64.1%) | 22,200 (8 requests, rejected) | 1,365 / 1,318 |

Per request, actual to (a)+(b2)+(c):

| req | A actual | A projected | Pi A | B actual | B projected | Pi B | C actual | C projected | Pi C |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 5973 | 1061 | 1160 | 6094 | 1061 | 1160 | 5800 | 1049 | 1148 |
| 2 | 6872 | 1632 | 1733 | 6762 | 1729 | 1489 | 5881 | 1112 | 1440 |
| 3 | 7028 | 1716 | 1996 | 6924 | 1816 | 2148 | 7282 | 2107 | 2605 |
| 4 | 7446 | 2288 | 2055 | 7603 | 2342 | 2806 | 7224 | 2154 | 2738 |
| 5 | 7585 | 2497 | 2121 | 7899 | 2772 | 3471 | 7248 | 2220 | 3121 |
| 6 | 7845 | 2843 | 3047 | 8235 | 2934 | 3701 | 8469 | 3080 | 3425 |
| 7 | | | 3341 | 8475 | 3221 | 4058 | 8797 | 3313 | 3694 |
| 8 | | | 3693 | 8766 | 3598 | | 9230 | 3710 | 4029 |
| 9 | | | | | | | 9186 | 3772 | |
| 10 | | | | | | | 9737 | 4148 | |
| 11 | | | | | | | 9748 | 4215 | |
| 12 | | | | | | | 9986 | 4539 | |

Trial C stays above Pi after the projection because it used 12 requests against Pi's 8; four of its requests were harness-induced refusals or recoveries (section 1).

The six pairs where both hrns and Pi were accepted (S2), total tokens including output:

| pair | hrns req | Pi req | hrns actual | Pi actual | ratio | hrns (a) | ratio | hrns (a)+(b2) | ratio | hrns (a)+(b2)+(c) | ratio |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| TTL r1 | 5 | 5 | 34,583 | 12,315 | 2.808 | 12,413 | 1.008 | 10,843 | 0.880 | 10,184 | 0.827 |
| journal r1 | 7 | 10 | 56,437 | 41,280 | 1.367 | 25,399 | 0.615 | 22,763 | 0.551 | 21,627 | 0.524 |
| graph r1 | 5 | 7 | 34,338 | 18,048 | 1.903 | 12,168 | 0.674 | 10,588 | 0.587 | 10,073 | 0.558 |
| graph r2 | 4 | 7 | 27,858 | 18,629 | 1.495 | 10,122 | 0.543 | 8,825 | 0.474 | 8,538 | 0.458 |
| CSV r2 | 7 | 6 | 50,107 | 13,810 | 3.628 | 19,069 | 1.381 | 16,716 | 1.210 | 15,918 | 1.153 |
| TTL r2 | 4 | 10 | 28,655 | 30,706 | 0.933 | 10,919 | 0.356 | 9,630 | 0.314 | 9,176 | 0.299 |
| **median ratio** | | | | | **1.699** | | **0.645** | | **0.569** | | **0.541** |
| **sum** | | | 231,978 | 134,788 | 1.721 | 90,090 | 0.668 | 79,365 | 0.589 | 75,516 | 0.560 |

The decisive term is (a). (b1) is negligible, (b2) and (c) are single-digit percentages.

## 5. Changes ranked by tokens saved per unit of effort

Savings are against the 14 hrns trials (732,074 input tokens, 96 requests) unless stated.

| rank | change | measured saving | effort | quality risk |
|---:|---|---|---|---|
| 1 | Remove the 14 never-called tool schemas from the default request; load them only through opt-in plugins or profiles chosen at session start | about 1,775 tokens per request, about 170,000 (23%) | S | Low on these tasks (0 calls in 96 requests and in the 55-request trial). Unknown for large repositories, where list/find_paths/search_many may matter |
| 2 | System prompt to 400 tokens or fewer: keep the first 13 lines, drop tool-specific rules, drop the edge-machine wording for Full | about 924 tokens per request, 88,700 (12.1%) | S | Medium-low. The rules were added for specific failures; must be re-measured for acceptance |
| 3 | Take the in-place archive out of default Full and stop empty already_read rows (at minimum: never clip results of the latest batch; return content when the earlier copy is no longer in context) | removes 10-11 recovery requests (78,000-84,000, about 11%) and gives back 28,388 of archive savings: net about 50,000-56,000 (7%); fixes clipping before first view | S | Low for quality. Long sessions grow faster and reach compaction sooner at small contexts, so pair with rank 9 |
| 4 | Orientation note reduced to the path list (about 80 tokens); no README, manifest or source previews | about 267 tokens per request, 25,600 (3.5%) | S | Low to medium. The note saves one discovery request; the previews are re-read anyway |
| 5 | Error hygiene and forgiving edits: no Lua positions in errors, skip no-op replacements and name the failing one, allow file creation, cap git_diff failure output | at most 12 requests, 93,700 (12.8%), part of which is model error | S-M | Low |
| 6 | Minimal core tool surface with simple schemas (read, write, edit, exec, optionally search) at 600 tokens or fewer; plan, read_many, edit_many, apply_patch, result_read, git_diff become plugins | a further 1,736 tokens per request, 166,700 (22.8%) beyond rank 1 | M-L | Medium to high. Shortening descriptions while keeping the 25-tool surface raised requests 26 to 42 and cut acceptance 5/5 to 3/5 with errors such as `unknown argument: create` and `expected_sha256 mismatch` (SHORT). Pi reaches 9/10 with four simple tools on the same model, so simplify schemas, not only prose, and A/B on at least ten trials |
| 7 | plan as an opt-in plugin; a plain final message counts as completion | 6 plan-only requests 37,214 + arguments and echoes 4,808: about 42,000 (5.7%) | M | Medium. plan.finish is today's explicit completion path and graders check native completion (`lua/core.lua:534-535`) |
| 8 | Plain-text tool results (read_many, plan, write, edit, errors) | 23,116 (3.2%) | M | Low for the model; medium in code because compaction ledger, progress tracking and read coverage parse the JSON rows |
| 9 | Context policy by tokens and model window instead of RAM; explicit edge profile for the Raspberry Pi boards; session-stable prompt_cache_key; append-only history and a tool list fixed at session start | not measurable on the evaluation route (conversation caching absent for all harnesses); prevents the 48 KiB profile from being measured as default Full | M | Low |
| 10 | Transient notes moved to an opt-in plugin | 3,876 (0.5%) | S | Low to medium (they push verification; Pi works without them) |

Ranks 1, 2 and 6 together are projection (a): 5,440 to 1,000 fixed tokens per request, 425,700 tokens (58.2%) at unchanged behaviour. Suggested order: rank 3 first because it is a correctness defect, then ranks 1, 2 and 4 (cheap, static), measure, then rank 6.

## Appendix: where a request is assembled

1. `h.run` (`lua/core.lua:889-949`): load state, refresh project instructions, append the user message, on the first prompt run inspect_project and store the note, call `h.agent`.
2. `h.agent` (`lua/core.lua:604-887`): per turn `request = {messages = state.messages}`, `request.tools = h.schemas(allowed)`, then `before_request` hooks in load order: edit notice (`lua/model.lua:198-210`), nonzero-exit and static-check notes (`lua/workflow.lua:64-131`), plan re-injection (`:212-241`), parent-tool filter (`:563-574`), project refresh (`lua/project.lua:79-83`), memory projection (`lua/memory.lua:163`), resources options, flow, plugins.
3. `h.model` (`lua/model.lua:492-556`) calls `prepare` (`:424-452`): archive, budget compaction, `with_budget` (inspection and work-progress notes, final-response tool filtering, budget note), size check against `context_limit()`, compaction if needed; then `request_ready` hooks and `host.complete`.
4. `src/responses.rs:40-152`: first system message becomes the developer item, later system messages become `<harness_note>` user items, tools become one namespace `hrns`, `prompt_cache_key` per process, effort and verbosity from `model_options`. `src/control/anthropic.rs:118-186` places cache breakpoints on system, last tool, last block and the last non-note block.
5. `h.fit`, `h.fit_pair` and `h.preview` (`lua/core.lua:53-93`) are extension helpers with no caller in `lua/` or `recipes/`; they do not shape default requests.