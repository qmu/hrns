# Why hrns failed or overspent in real-model trials

## 0. Coverage, method, and one precondition the handoff omits

Runs read (all hrns request/response pairs, plus Pi on the same tasks):

| Tag | What the run tested | Directory | hrns trials |
| --- | --- | --- | --- |
| A | Four harnesses, original task wording, 46 trials | `eval/evidence/native-selected-v2-run-20261117` | 12: 6 accepted, 5 rejected, 1 inconclusive |
| B | Four harnesses, explicit protocol file in the workspace, 11 trials | `eval/evidence/four-client-protocol-v5-run-20261117` | 2: 1 accepted, 1 rejected |
| C | Default Full vs the concise-tool-description recipe | `eval/evidence/full-guidance-protocol-v2-run-20261117` | default 6 (5 accepted, 1 inconclusive); concise 6 (3 accepted, 3 rejected) |
| D | Default Full, the single 55-request trial | `eval/evidence/full-guidance-ab-v2-run-20261117` | 1 inconclusive |
| F | Default Full baseline of the on-demand-tool-detail A/B (outside the listed roots, added because it is one more default failure) | `eval/evidence/full-stable-protocol-v3-run-20261117` | 1 inconclusive |
| - | 11/14 four-harness pilot; 11/15 memory-recall trial | `four-client-coding-pilot-20261114`, `native-memory-summary-budget-run-20261115` | 2 accepted; 1 rejected |

Citations use `A/cell-NNN/...` for `<directory>/campaign/cell-NNN/native/...`. `native-call-N` is 0-based; the result of a tool call made in response N first appears in `native-call-(N+1)/request.json`.

Method: reconstructed each transcript, diffed every request against the previous one to detect history rewriting, classified every tool call and every round trip, and decomposed usage per request. Scripts are in the scratch directory, for example `/private/tmp/claude-501/-Users-tamurayoshiya-projects-hrns/5a6d0785-36e4-4253-834c-932e5070b615/scratchpad/failures/roundtrips.py` and `/private/tmp/claude-501/-Users-tamurayoshiya-projects-hrns/5a6d0785-36e4-4253-834c-932e5070b615/scratchpad/failures/decomp.py`.

Common settings: gpt-6-luna, reasoning effort low, verbosity low, 4,096 output tokens, 64 requests (`hrns.json` in each cell). Reasoning tokens were 0 on every hrns working request; only the two completed compaction requests reasoned (263 and 100 tokens).

**Precondition not stated in the handoff.** Every 11/17 hrns trial ran with a 49,152-byte conversation limit (`A/cell-004/candidate.stdout`, `context.limit`). `src/config.rs:611-620` gives Full 48 KiB when machine memory is 1 GiB or less, and the comparison driver starts the candidate container with 1024 MiB (`eval/run_coding_comparison_v1.py:148`). Consequences, all visible in transcripts:

- `lua/model.lua:24` starts rewriting older tool results when encoded history reaches min(25% of the limit, 24,576) = 12,288 bytes. The base history is already about 8.5 KB (7 KB system prompt plus orientation note), so roughly 3.7 KB of tool traffic triggers it.
- From then on every tool result over 1,024 bytes except the newest two is replaced by its first 384 and last 384 bytes (`lua/model.lua:58`, `:98-100`).
- Compaction fires near 49 KB: three times in D, once in F.
- On a workstation the limit would be 512 KiB, but the first rewriting pass still starts at 24,576 bytes. No measured trial ran in that mode.

## 1. Every rejected or failed hrns trial

Classes: (a) model reasoning/specification miss; (b) harness-induced; (c) contract mismatch with a functionally correct artifact; (d) infrastructure.

| Run | Cell | Task (rep) | Verdict | Req | Tokens | Class | Evidence |
| --- | --- | --- | --- | ---: | ---: | --- | --- |
| A | 004 | frame-repair (1) | rejected, 104/105, protected file changed | 5 | 41,588 | (a) | Only mismatch `0001+1` (`frame-first-failure-analysis.json`); patched decoder.rs only, seed `u8::from_str_radix` untouched; appended its test to protected tests/public.rs (`native-call-3/response.json`). Friction: plan-only first request, README cut before first sight then `result_read` (`native-call-2`), `git_diff` in a non-git workspace returned 7,773 characters of usage text. |
| A | 017 | csv-record (1) | rejected, 137/139 | 10 | 75,018 | (a), not shared | `"\n"` and `"\r\n"` give ERR instead of `0:` (`csv-hrns-first-failure-analysis.json`); the terminator rule was in context when lib.rs was written (`native-call-4/request.json`). Pi and OpenCode passed this slot; hrns passed rep 2. Friction on 5 of 10 requests: `plan.items[1].status is required`, plan-only update, README re-read after a clipped first delivery, `old text not found at selected line (replacement #1, line 82)` (text was on line 81) plus the re-read. |
| A | 023 | frame-repair (2) | rejected, 104/105 | 12 | 99,953 | (a) | Same `+1` miss (`frame-second-repetition-analysis.json`; OpenCode and Codex too). Friction on 5 of 12: `read_many.ranges too many items` for 5 files, the 4,361-character read cut to 897 at request 3, next read_many all `already_read_to_eof` and empty, `repeat=true` re-read, no-op edit rejected. |
| A | 026 | journal-repair (2) | rejected, 125/130, protected file changed | 7 | 62,109 | (a), not shared | Canonical-integer rule not implemented (`+1`, `01`, `-0` accepted; `journal-hrns-second-failure-analysis.json`); only the two failing public tests were fixed; regression added to protected tests/public.rs yet reported as preserved (`neutral-facts.json` final_text). Friction: README cut after one turn then `result_read`; a 3-change edit_many rejected whole because one change was a no-op (`native-call-4/request.json`). |
| A | 042 | frame-repair (3) | rejected, 104/105, protected file changed | 7 | 52,426 | (a) | `+1` again (`frame-third-repetition-analysis.json`; OpenCode and Pi too). Friction: 5-range read_many error; clip at request 3 then repeat read. |
| A | 045 | journal-repair (3) | inconclusive | 9 | 80,531 | (d) | hrns-only loopback relay `/native-responses` request_error, candidate exit 1 (run README, `candidate.stderr`). Before that 4 of 9 requests were wasted: clipped README re-read, empty de-duplicated read, two edit_many batches rejected for a no-op member, `patch makes no change`. |
| B | 004 | frame-repair with protocol file (1) | rejected, 104/105 | 8 | 62,044 | (a) | `+1`; Pi and OpenCode also 104/105 in this slot; hrns and Pi left transport.rs identical to the seed (`protocol-v5-parser-audit-20261117/result.json`). Friction: plan-only request; new file via edit_many gave `old text cannot be empty`; after six reads a note told the model to make "the focused correction now" (`native-call-3/request.json`). |
| C | 001 | frame, concise arm (1) | rejected, 104/105 | 11 | 83,499 | (a) | `+1`. The single 6-file read (6,053 characters) was cut to 897 at request 3; three recovery requests followed (search_many, all-empty read_many, `result_read`); `write` with `create` gave `unknown argument: create`. |
| C | 009 | ttl-cache, concise arm (1) | rejected, 147/254, partial | 12 | 87,341 | (b) early finish | After `expected unified diff hunk header`, an at_line error and two failing runs of its own test, the model wrote "the task is incomplete" at request 12 of 64 (`native-call-11/response.json`); hrns recorded partial and stopped with 52 requests left. |
| C | 010 | frame, concise arm (2) | rejected, 104/105 | 8 | 53,075 | (a) | `+1`; `unknown argument: create`. |
| C | 011 | frame, default (2) | inconclusive, artifact 105/105 | 4 | 31,774 | (d) | Relay ECONNRESET before the finishing request (run README). Product correct; it would have been the cheapest passing frame run. |
| D | 000 | frame, default (1) | inconclusive, 104/105, protected file changed | 55 | 569,940 | (b) on top of (a); terminal event (d) | Harness-amplified loop on a wrong self-authored assertion; ended when the provider rejected the third compaction request (`native-call-54/error.json`). See section 4. |
| F | 000 | frame with protocol file, default (1) | inconclusive, artifact 105/105 | 29 | 277,172 | (d), with a (b) loop | Relay ECONNRESET. Before it: the same wrong assertion `run("000000") == ";"` failed 4 times, 7 tool errors in 28 calls, one compaction, one attempted partial finish that the newer gate deferred. |
| 11/15 | - | memory recall | rejected | 8 | 43,511 | (c) | Correct `answer.json`; the required `history_read` was never called (`conclusion.md`). |

Totals over 14 non-accepted trials: (a) 8 (six are the shared `+1` miss), (b) 2, (c) 1, (d) 3. Default Full alone (10 trials): (a) 6, (b) 1, (d) 3.

What this does and does not show:

- The `+1` miss is model-level. Across all 22 frame trials: default hrns failed 5 of 8, Pi 2 of 4, OpenCode 3 of 4, Codex 2 of 4. Passing depends on whether the model happened to revisit transport.rs (10 of 14 failing artifacts left it at the seed).
- The requirement text was in the request at edit time in the failing trials, so clipping did not hide the missed rule.
- The acceptance gap is not established: 6/10 vs 9/10 gives Fisher p=0.30; functional 7/13 vs 12/14 gives p=0.10. hrns passed both tasks it uniquely failed (csv, journal) in the other repetition.
- Not observed in any trial: budget-note pressure before 16 requests remained, exec refusals, truncated output at first delivery, responses cut by the output cap, verification-gate loops.

## 2. Tool-call friction

### Calls by tool

| Scope | Requests | Calls | By name |
| --- | ---: | ---: | --- |
| hrns default, four-harness tasks (A+B, 14 trials) | 96 | 110 | read_many 23, plan 19, read 18, exec 14, edit_many 12, write 10, edit 8, result_read 3, git_diff 1, apply_patch 1, search 1 |
| hrns default, all 21 trials (A+B+C default+D) | 190 | 209 | exec 38, read_many 37, edit 34, plan 29, read 25, write 21, edit_many 15, result_read 5, git_diff 2, apply_patch 2, search 1 |
| hrns, all 27 trials incl. concise arm | 252 | 279 | exec 45, read_many 44, plan 40, edit 39, read 37, write 37, edit_many 17, result_read 6, source_receipt 5, git_diff 3, apply_patch 3, search 2, search_many 1 |
| Pi, same tasks (A+B, 14 trials) | 114 | 145 | read 62, bash 43, write 21, edit 19 |

Never called by the model in any trial: inspect_project (the harness pre-runs it), lua_syntax, lua_syntax_many, tool_discover, history_*, delegate, fan, subagent, memory_*, skill_load, find_paths (once in F), list.

### Ceremony vs work

| Scope | Work | Ceremony | Recovery |
| --- | ---: | ---: | ---: |
| hrns default A+B (110 calls) | 85 (77.3%) | 19 (17.3%): plan.finish 13, plan 6 | 6 (5.5%): result_read 3, repeat reads 3 |
| hrns default, 21 trials (209) | 167 (79.9%) | 29 (13.9%): plan.finish 18, plan 11 | 13 (6.2%) |
| hrns, 27 trials (279) | 220 (78.9%) | 45 (16.1%): plan.finish 23, plan 17, source_receipt 5 | 14 (5.0%) |
| Pi (145) | 145 (100%) | 0 | 0 |

### Errors returned to the model (31 across the five runs: 20 default arm, 11 concise arm)

| Family | Count | Text returned (verbatim core) | Where |
| --- | ---: | --- | --- |
| No-op replacement | 8 | `replacement equals old text; no change made` (edit adds `(replacement #1). Remove it or supply different replacement text.`); `patch makes no change` | A/023, A/026, A/045 x3, D, F x2 |
| Schema or argument validation | 11 | `read_many.ranges too many items` x3; `plan.items[1].status is required`; `unknown argument: create` x5 (concise); `edit_many requires 2..8 changes`; `empty search query` | A/011, A/023, A/042, A/017, C concise, F |
| Match or anchor | 5 | `old text not found at selected line (replacement #1, line 82)` x2; `old text not found in src/engine.rs`; `old text cannot be empty` x2 | A/017, C/009, A/011, B/004, F |
| Hash guard | 4 | `expected_sha256 mismatch in src/engine.rs` x2; `runtime error: expected_sha256 mismatch` followed by a Lua stack traceback; `expected_sha256 must be exactly 64 lowercase hex characters` | C concise, F |
| Patch format | 3 | `expected unified diff hunk header`; `invalid patch hunk line ... "*** End Patch"`; `patch hunk line count mismatch in hunk 1: declared old=7 new=7; actual old=4 new=4` | C/009, F |

Every message is prefixed with Lua internals such as `[string "tools"]:1265:`. Refusals: none.

Rates: default hrns 12 of 110 calls (10.9%) on the four-harness tasks; concise arm 11 of 70 (15.7%); F 7 of 28 (25%); Pi 1 of 145 (0.7%; `Could not find edits[1] in src/engine.rs`).

Other friction that is not an error:

- Empty de-duplicated reads: 19 read_many results carried `already_read` rows with empty content (6 entirely empty).
- Tool results cut on first delivery: 3 trials.
- `git_diff` usage dump in a non-git workspace: 3 trials.
- The orientation note duplicated work: in 27 of 27 trials the model read README.md itself anyway (2 to 4 times in 8 trials).

### Round trips

| | hrns default A+B (96 req, 749,747 tok) | Pi A+B (114 req, 373,358 tok) |
| --- | --- | --- |
| Work | 56 (58.3%) | 99 (86.8%) |
| Finish (plan.finish or final message) | 13 (13.5%) | 14 (12.3%) |
| Tool error only | 12 (12.5%), 96,120 tok | 1 (0.9%), 3,922 tok |
| Context recovery only | 10 (10.4%), 76,314 tok | 0 |
| Plan update only | 5 (5.2%), 31,860 tok | 0 |
| Non-productive total | 27 (28.1%), 204,294 tok (27.2%) | 1 (0.9%) |

Concise arm: 62 requests, 20 non-productive (32%). D: 55 requests with 7 recovery-only, 3 compaction, 1 error-only, 1 plan-only. F: 29 requests with 7 error-only (69,885 tokens).

Balanced first 40 trials of A (10 per harness):

| Harness | Accepted | Requests per trial | Calls per request | Tokens per request | Tokens per trial |
| --- | ---: | ---: | ---: | ---: | ---: |
| hrns | 6 | 6.6 | 1.12 | 7,737 | 51,065 |
| Pi | 9 | 8.5 | 1.24 | 3,404 | 28,931 |
| OpenCode | 9 | 9.4 | 1.16 | 6,581 | 61,863 |
| Codex (restricted MCP profile) | 6 | 6.9 | 1.30 | 8,069 | 55,679 |

hrns makes 22% fewer round trips than Pi and pays 2.27 times as much for each. Without its 18 non-productive requests in these 10 trials it would have made 48 against Pi's 85.

Clipping is a net loss: in the 14 default A+B trials it removed an estimated 28k tokens (3.8%) from later requests, while the recovery round trips it and read de-duplication caused cost 76,314 (10.2%).

## 3. Where the token difference to Pi comes from

Seven matched accepted pairs (six in A, one in B). P is first-request input (tools / system prompt / other).

| Pair | hrns N, P | hrns growth, output, total | Pi N, P | Pi growth, output, total | Ratio |
| --- | --- | --- | --- | --- | ---: |
| ttl-cache 1 | 5, 5,764 (4,111/1,323/330) | 4,469, 1,294, 34,583 | 5, 1,148 (518/581/49) | 5,141, 1,434, 12,315 | 2.81 |
| journal 1 | 7, 5,836 | 13,917, 1,668, 56,437 | 10, 1,148 | 28,030, 1,770, 41,280 | 1.37 |
| graph 1 | 5, 5,766 | 4,389, 1,119, 34,338 | 7, 1,148 | 8,808, 1,204, 18,048 | 1.90 |
| graph 2 | 4, 5,766 | 3,691, 1,103, 27,858 | 7, 1,148 | 9,254, 1,339, 18,629 | 1.50 |
| csv 2 | 7, 5,772 | 8,681, 1,022, 50,107 | 6, 1,148 | 5,721, 1,201, 13,810 | 3.63 |
| ttl-cache 2 | 4, 5,764 | 4,248, 1,351, 28,655 | 10, 1,148 | 17,453, 1,773, 30,706 | 0.93 |
| ttl-cache, protocol file | 6, 5,973 (4,111/1,329/533) | 6,911, 1,351, 44,100 | 8, 1,160 | 9,866, 1,442, 20,588 | 2.14 |
| Sum | 38 requests | 46,306, 8,908, 276,078 | 53 requests | 84,273, 10,163, 155,376 | 1.78 |

Decomposition of the 120,702-token difference:

- Fixed prefix times requests: +159,924 (tool definitions +128,764, system prompt +19,517, orientation note and user text +11,643).
- History growth: -37,967 (hrns grows less).
- Output: -1,255 (hrns writes less).

Shares of each harness's own total: hrns fixed prefix 80.0% (tools 56.6%, system prompt 18.2%, note 5.2%), growth 16.8%, output 3.2%. Pi fixed 39.2%, growth 54.2%, output 6.5%.

Counterfactual arithmetic on these numbers (not a measurement; changing tools changes behaviour):

- Pi-sized prefix at hrns's own 38 requests: 98,838 tokens, 0.64 of Pi.
- Break-even prefix: 2,636 tokens per request at 38 requests; 3,339 once the 8 non-productive requests in these trials are gone.
- Removing only the non-productive requests: 220,359 tokens, still 1.42 of Pi.

The 11/14 pilot shows the same shape: hrns 4 requests at 6,119 against Pi 5 at 1,148 (29,682 vs 10,684 tokens).

Tool-definition bytes (25 tools, 23,820): descriptions 56%, parameter schemas 34%. The 14 tools never called in 21 default trials are 43% (about 1,775 tokens per request). read, edit, write and exec alone are 5,881 bytes (about 1,015 tokens); exec's description is 1,714 characters and edit has 8 parameters. Pi's four tools total 3,072 bytes with 2 to 3 parameters each.

Caching does not explain the measured gap: reported cached tokens are erratic for all harnesses through this gateway (A: hrns 32% of input, Pi 11%, OpenCode 43%, Codex 35%) and the campaigns count cached input as input. Structurally hrns is the only harness whose history is not append-only (54 of 82 consecutive request pairs; the others 100%), because transient notes are dropped and tool results rewritten.

## 4. The 55-request default-Full failure (D)

Sequence (`D/cell-000/native-call-N`):

1. Response 0 batches read README, read_many of four files and plan. In request 1 the README arrives already cut to 897 characters, so response 1 is a `result_read`.
2. Response 3 edits the protected tests/public.rs and adds `assert_eq!(run("000000"), ";")`. Three bytes are one empty frame plus a dangling byte; the specification requires ERR.
3. Requests 5, 7, 10, 14 and 18 each return the same failure (`empty_frames_and_invalid_utf8`, `tests/public.rs:10:5`, left "ERR", right ";"). Between them the model makes 8 implementation edits, six as one-line edits in separate requests of about 11k input tokens each. It first touches the assertion in response 19, replacing it with two more wrong expectations.
4. Request 16: history rewriting cuts 7 earlier results, including all four failure outputs present.
5. Request 22: first compaction, built from the already-cut transcript. The summary says the remaining README text was clipped and unknown, and that failure detail is clipped/unknown. This reasoning-enabled request is also the first to notice that the `000000` expectation looks wrong.
6. Requests 23-38: re-reads, more edits, a compile error (E0425) from removing half of its own change, four more failures on another wrong expectation.
7. Request 39: second compaction. Requests 40-53: file rewrites and the expectation flips `;` to `;;` (correct), back to `;` after request 46 cut the failure output that had shown `left: ";;"`, then `;;` again. A new wrong assertion fails at line 12.
8. Request 54: third compaction request; the provider returns invalid_request_error and the trial ends inconclusive. Cause unknown.

Totals: 23 edit calls (tests/public.rs 8, src/transport.rs 10, src/decoder.rs 4, src/lib.rs 1 no-op), 2 writes, 1 apply_patch, 15 failing commands, 9 read_many, 3 compactions, 20 clipping events.

Answers:

- **Were failure outputs visible and clear?** Yes on delivery: all 15 arrived complete (`truncated=false`, 550 to 2,024 characters, with test name, file:line and left/right). The wrapper is light (`exit_code=101 timed_out=false truncated=false`, then stdout and stderr).
- **Were they later hidden?** Yes. Any result followed by two more tool results is cut to head and tail. For a cargo test failure that keeps the passing unit-test summary and the trailing "error: test failed" and drops the assertion lines. Eleven failure outputs were cut this way, each saving only 244 to 1,126 characters. On the first failure the 384-byte head was consumed by the `test_review=` boilerplate, so even the failing test name was lost.
- **What allowed the loop?**
  - No repeated-failure detection: the same test failed in 14 of 15 runs with no escalation.
  - Evidence of earlier attempts was removed by clipping and compaction, so the model re-derived, and flipped, the same expectation.
  - The 48 KiB limit forced compaction every 17 requests or so.
  - Nothing discourages one-line edits per request.
  - No protected-path concept stopped the edit of tests/public.rs.
- **Did hints push the wrong way?** Partly.
  - The one-time `test_review=` hint (`lua/tools.lua:125-134`) says to fix the implementation unless an existing test contradicts the requirements; the system prompt says not to weaken assertions or rewrite expected outputs (`lua/core.lua:237`). The model then changed the implementation 8 times before its own assertion.
  - The nonzero-exit note was repeated verbatim in 13 requests, the two post-edit notes in 15 and 25 requests, and budget notes from request 48: 60,033 note characters, none specific to the situation.
  - The compaction instruction forbids broad rereads of already inspected documentation while its own summary declares that documentation unknown.
- **Was the later wording fix enough?** The advisory was reworded in commit 3263329cc to mention self-added assertions. Trial F ran with the new wording and still looped on the same wrong assertion (4 failures, 29 requests), and its compaction summary recorded the wrong expectation as fact.

## 5. Five harness changes with the strongest evidence

1. **Cut the fixed prefix: a default surface of 4 to 6 simple tools and a system prompt of about 1.5 KB.**
   - Evidence: the prefix is 80% of hrns tokens on matched accepted tasks and more than the whole gap to Pi; 14 of 25 sent tools were never called.
   - The concise-description trial shows what not to do: shorter text for the same complex tools cut 4,111 to 2,918 tokens per request but raised errors (15.7% of calls) and requests, and lost 2 of 5 tasks. The cut has to come from fewer tools and fewer parameters.
   - Target: first-request input of 1,500 tokens or less; 2,636 is break-even with Pi.
2. **Make history append-only and size it by the model window, not machine memory.** Stop cutting recent tool results, stop returning empty de-duplicated reads, compact only near the model limit.
   - Evidence: specification cut in 26 of 27 trials; 10.4% recovery-only round trips; net token loss; D and F degenerated through clip, compaction and re-read cycles; history is append-only in only 66% of request pairs.
   - This is the change most likely to turn the two long failures into ordinary runs. Those two cost 847,112 tokens, 35.6% of hrns spend on 11/17.
3. **One forgiving edit tool and clean error text.** Skip no-op items instead of rejecting the batch, fall back to a unique match when a line hint is wrong, allow one change and file creation, drop hash guards from the default, strip Lua prefixes and tracebacks.
   - Evidence: 12.5% of default round trips were error-only (25% in F); 8 of 20 default errors were no-op rejections; Pi's two-parameter edit tool failed once in 40 edit and write calls.
4. **Remove ceremony round trips and standing notes.** Plan becomes opt-in, a plain final message is a normal finish, the pre-run orientation note and per-edit notes go, `git_diff` either works outside git or is not offered.
   - Evidence: 5.2% plan-only round trips; the orientation note costs 281 to 533 tokens on every request while the model re-reads README in 27 of 27 trials; 1,843 note characters per request on average.
5. **Break repeated-failure loops and keep going while the last check fails.** After the same failing test repeats, send one specific message with the assertion line and whether the agent wrote it in this session, optionally raising reasoning effort for that request (`recipes/effort_escalation.lua` exists as opt-in). Keep the latest failing output intact. When the model stops with a failing check and budget left, ask once to continue; today this exists only for an explicit partial finish (`lua/workflow.lua:262`).
   - Evidence: D (5 identical failures before the assertion was touched; the only reasoning-enabled request spotted the problem), F, and the stop at request 12 of 64 in C/009.

Not a harness change but needed for any re-measurement: the hrns-only loopback relay ended or disturbed 4 of 28 hrns trials (two with 105/105 artifacts), and the 1 GiB container put hrns in its edge context profile in every trial.

## 6. Limits of this review

- Small, public, single-crate tasks; one model at low effort with zero reasoning tokens. Nothing here says how the harnesses compare at higher effort or on larger repositories.
- Binaries differ slightly between runs (25 of 36 tools in all of them; a 4-range read_many limit in A, 8 afterwards). The clipping, de-duplication, notes and edit validation described here are present at HEAD (`lua/model.lua`, `lua/tools.lua`, `lua/workflow.lua`).
- Round-trip classes follow my own rules (a request is non-productive only if every call in it was an error, a recovery or a plan update); the token saving from clipping is an estimate at 3.9 characters per token.
- OpenCode and Codex transcripts were not read call by call.