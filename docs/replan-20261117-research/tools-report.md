# hrns tool surface: findings for the re-plan

All paths are relative to `/Users/user/projects/hrns`. Byte counts are UTF-8 bytes; "total" for a tool is the canonical JSON (sorted keys, compact separators) of its whole `{type, function{name, description, parameters}}` entry.

**How the numbers were produced**
- Registry and first-request sizes come from `eval/evidence/stable-routing-current-20261117/captures/*.json`.
- Usage, error and overhead figures come from a scan of every `eval/evidence/**/native-call-*/{request,response}.json`: 1,510 call directories, 211 sessions.
- hrns sessions were identified by a developer message starting "You are hrns": 89 found, 87 with tool results, 874 tool results in total.
- Those sessions span the 11/12 to 11/17 binaries, mostly `gpt-6-luna` at low effort, on small Rust tasks. Absence of search or subagent use is therefore partly task-driven.
- Anything labelled **Inference** or **Projection** is my reasoning, not a measurement.

---

## 1. Every tool in the Full (40) and Standard (28) registries

Standard is rows 1-29 without `fan`. Standard byte values differ from Full by at most 2 bytes (timeout maxima). "Sent" is the Full first request. Tier is M (Minimum), S (Standard), F (Full). "Use" is calls / errors in the 87 real sessions.

| # | Tool | Registered | Purpose | Desc | Params | Total | Sent | Tier | Host functions | Category | Use |
|---|---|---|---|---:|---:|---:|---|---|---|---|---|
| 1 | read | lua/tools.lua:928 | Read a text file by line range or byte page | 447 | 254 | 778 | yes | M S F | read_lines, read_page | core file/exec | 77 / 1 |
| 2 | write | lua/tools.lua:1198 | Atomic create or replace (S/F add sha guard, check_argv) | 298 | 552 | 928 | yes | M S F | write, text_sha256, lua_syntax, exec | core file/exec | 88 / 8 |
| 3 | edit | lua/tools.lua:1222 | Literal replacement(s) in one file | 965 | 772 | 1,814 | yes | M (single old/new) S F | read, write, text_sha256 | core file/exec | 144 / 39 |
| 4 | exec | lua/tools.lua:1443 | Run argv in the sandboxed workspace | 1,611 | 363 | 2,051 | yes | M S F | exec, file_receipt, read | core file/exec | 141 / 6 |
| 5 | read_many | lua/tools.lua:998 | 1-8 files or ranges as JSON rows, cross-call dedup, sha256 | 821 | 380 | 1,283 | yes | S F | file_receipt, read_lines | read variant | 202 / 9 |
| 6 | result_read | lua/tools.lua:1603 | Page a stored oversized or archived result | 410 | 212 | 706 | yes | M S F | load | diagnostics | 15 / 0 |
| 7 | source_receipt | lua/tools.lua:953 | Byte count and SHA-256 for guards | 227 | 122 | 436 | yes | S F | file_receipt | receipts | 7 / 0 |
| 8 | lua_syntax | lua/tools.lua:959 | Compile one Lua file without running it | 250 | 122 | 455 | yes | S F | lua_syntax | diagnostics | 0 |
| 9 | lua_syntax_many | lua/tools.lua:965 | Same for 1-8 files | 366 | 175 | 629 | yes | S F | lua_syntax | diagnostics | 0 |
| 10 | list | lua/standard.lua:10 | Recursive listing, 2,000-path cap | 270 | 100 | 447 | yes | S F | files | search | 5 / 0 |
| 11 | inspect_project | lua/standard.lua:33 | Workspace map, README and named-source preview | 878 | 76 | 1,042 | yes | S F | files, read_page, read_lines, file_receipt, find_paths, search_file | search | 4 / 0 |
| 12 | find_paths | lua/standard.lua:357 | Filename fragment search | 365 | 165 | 613 | yes | S F | find_paths (Full-only host fn) | search | 1 / 0 |
| 13 | search | lua/standard.lua:413 | Literal text search over the listing | 367 | 249 | 695 | yes | S F | files, search_file | search | 5 / 1 |
| 14 | search_many | lua/standard.lua:421 | 1-4 literal queries in one call | 423 | 405 | 912 | yes | S F | files, search_file | search | 3 / 0 |
| 15 | git_diff | lua/standard.lua:502 | `git diff` without helpers | 69 | 103 | 253 | yes | S F | exec | diagnostics | 3 / 0 |
| 16 | edit_many | lua/tools.lua:1294 | 2-8 replacements across files | 902 | 645 | 1,629 | yes | S F | read, write, text_sha256 | edit variant | 60 / 30 |
| 17 | apply_patch | lua/patch.lua:102 | Strict unified-diff hunks for one file | 893 | 366 | 1,344 | yes | S F | read, write, create_new (Full-only), text_sha256 | edit variant | 8 / 8 |
| 18 | plan | lua/workflow.lua:155 | Plan tracking plus the explicit finish channel | 765 | 569 | 1,411 | yes | S F | save, task_outcome | planning | 52 / 3 (+83 final finish calls) |
| 19 | subagent | lua/subagent.lua:240 | In-process read-only research child | 341 | 167 | 589 | yes | S F | complete, budget_status, save | research | 0 |
| 20 | subagents | lua/subagent.lua:52 | Parallel full agents, one per directory | 517 | 542 | 1,141 | yes | S F | run_children, exec | parallel | 0 (not offered in real runs) |
| 21 | delegate | lua/subagent.lua:7 | One bounded child process with chosen memory | 751 | 425 | 1,257 | yes | S F | delegate | parallel | 0 |
| 22 | fan | lua/subagent.lua:134 | Model-written Lua worker over many jobs | 1,421 | 687 | 2,184 | yes | F | run_fan, budget_status | parallel | 1 / 0 |
| 23 | memory_get | lua/memory.lua:15 | Read durable notes | 55 | 99 | 237 | yes | S F | load | memory | 0 |
| 24 | memory_put | lua/memory.lua:26 | Store a durable note | 82 | 170 | 335 | yes | S F | load, save | memory | 0 |
| 25 | history_read | lua/memory.lua:41 | Read pre-compaction originals | 794 | 281 | 1,160 | yes | S F, only with recoverable_compaction | history_read | history | not offered |
| 26 | history_map | lua/memory.lua:53 | Page the summary hierarchy | 495 | 231 | 810 | yes | same | history_map | history | not offered |
| 27 | history_search | lua/memory.lua:65 | Literal search in retained originals | 667 | 294 | 1,048 | yes | same | history_search | history | not offered |
| 28 | skill_load | lua/standard.lua:492 | Read `.skills/<name>/SKILL.md` | 67 | 121 | 271 | yes | S F | read | other | 0 |
| 29 | tool_discover | lua/workflow.lua:535 | Reveal Full parent tools | 272 | 123 | 481 | yes | S F | save | other | 0 |
| 30 | build_harness | lua/builder.lua:861 | Generate a specialised Lua child | 491 | 140 | 717 | no | F | delegate, read, write, record_harness | parent | – |
| 31 | revise_harness | lua/builder.lua:866 | Repair a retained Lua child | 507 | 248 | 842 | no | F | same | parent | – |
| 32 | reconcile_harness | lua/builder.lua:854 | Verify builder files | 188 | 126 | 404 | no | F | read, file_receipt | parent | – |
| 33 | resume_harness | lua/builder.lua:857 | Continue builder rounds | 308 | 126 | 521 | no | F | delegate, read, write | parent | – |
| 34 | repair_pipeline_step | lua/builder.lua:904 | Repair one failed pipeline step | 721 | 258 | 1,072 | no | F | delegate, read, pipeline_policy | parent | – |
| 35 | prepare_repaired_pipeline | lua/builder.lua:991 | Write a suffix-only pipeline plan | 399 | 435 | 932 | no | F | read, write, record_repair_plan | parent | – |
| 36 | run_pipeline_with_repair | lua/builder.lua:999 | Pipeline plus one repair chain | 536 | 471 | 1,104 | no | F | delegate, read, write | parent | – |
| 37 | deploy_harness | lua/fleet.lua:83 | Run one child with saved plugins | 471 | 1,082 | 1,640 | no | F | read, delegate, remote_targets | parent | – |
| 38 | run_pipeline | lua/pipeline.lua:736 | Run an ordered native pipeline | 1,062 | 140 | 1,289 | no | F | delegate, read, pipeline_policy, record_pipeline, pipeline_s3_effect | parent | – |
| 39 | resume_pipeline | lua/pipeline.lua:709 | Continue a pipeline's pending tail | 547 | 126 | 761 | no | F | same | parent | – |
| 40 | reconcile_pipeline | lua/pipeline.lua:713 | Recheck pipeline artifacts | 410 | 126 | 627 | no | F | read, file_receipt | parent | – |

Totals: 36,848 bytes over 40 entries (36,889 as an array); 26,939 over the 29 sent (26,969 as an array).

**Where the 26,969 sent bytes go (Full)**

| Category | Tools | Bytes | Share |
|---|---:|---:|---:|
| core file/exec | 4 | 5,571 | 20.7% |
| parallel, fan, delegate | 3 | 4,582 | 17.0% |
| search | 5 | 3,709 | 13.8% |
| memory and history | 5 | 3,590 | 13.3% |
| edit variants | 2 | 2,973 | 11.0% |
| diagnostics and receipts | 5 | 2,479 | 9.2% |
| planning | 1 | 1,411 | 5.2% |
| read_many | 1 | 1,283 | 4.8% |
| skill_load, tool_discover | 2 | 752 | 2.8% |
| subagent | 1 | 589 | 2.2% |
| parent tools (not sent) | 11 | 9,909 | – |

**What the capture is and is not**
- The capture used `--allow-exec`, `recoverable_compaction=true` and `context_bytes=262144` (`capture.py:23-27`). `recoverable_compaction` defaults to false (`src/config.rs:576`, `src/runtime.rs:631`), so a default Full has no `history_*` tools.
- The real 11/17 comparison requests carried **25 tools in 23,011 bytes**: the 29 minus `history_*` and `subagents`. The "4.1k tokens per request" figure belongs to this 25-tool request (57,554 / 14 = 4,111).
- Ratio from that pair: 5.6 bytes per token.

**Tools that exist but are not in the captured registries** (about 27 more names): `finish` (tools.lua:890, task mode), `try_extension` (1632), `check_candidate` (standard.lua:3), `artifact_read` (parent_artifacts.lua:6), `delegate_docker` (subagent.lua:186), `tool_lookup` and `tool_call` (tool_routing.lua:41, 47), five deployment tools (builder.lua:4-28), `queue_repair_chain`, `queue_harness` (builder.lua:1136, 1150), `verify_remote_sha256` and five `queue_*` tools (pipeline.lua:718-768), three live tools (live.lua:265-269), three broker tools (recipes/broker_http.lua), `browser_run`, `goal`, and the recipe tools `toolset`, `tool_help`, `append`.

**Usage concentration in the 87 real sessions (816 built-in calls)**
- read, read_many, write, edit, edit_many, apply_patch and exec: 720 calls, 88.2%.
- plan: 52 calls, 6.4%.
- Everything else: 44 calls, 5.4%.
- Never called, yet in every request: delegate, subagent, lua_syntax, lua_syntax_many, memory_get, memory_put, skill_load, tool_discover. Together 4,225 bytes, 18.4% of the 25-tool catalog.
- Adding the tools called 8 times or fewer (apply_patch, source_receipt, list, search, inspect_project, search_many, git_diff, fan, find_paths): 12,183 bytes, 52.9% of the catalog, served 37 calls (4.5%), of which the 8 apply_patch calls all failed.

---

## 2. Overlap by group, and exec in detail

### Reading and finding: keep `read`

| Tool | What is lost if it becomes opt-in |
|---|---|
| read_many | One-call multi-file reads, the per-row sha256 used by the guards, and cross-call dedup. The same model issues parallel `read` calls when no batch tool exists (Pi: 20 multi-read responses; Codex-MCP: 14). The dedup is a net cost today (see section 5). |
| result_read | Paging of clipped results. It is the only way to reach stored output, because artifacts live under `.hrns`, which tools cannot read. 15 calls, mostly re-reading results that the archive had just stubbed. |
| search, search_many | Literal search without a shell. `search` walks `host.files`, which stops at 2,000 paths (`src/confined.rs:214`), so it is incomplete on large repositories where `rg` through exec is not. The real loss is in `--no-exec` or read-only deployments. |
| find_paths | A bounded breadth-first filename search. Needs a Full-only host function. 1 call. |
| list | Listing with build and cache directories excluded. 5 calls. |
| git_diff | Nothing beyond `exec ["git","diff"]`. As implemented it returns the raw exec table; all 3 real calls returned 7,773 bytes of git usage text in non-git workspaces. |
| inspect_project | Little: the harness already runs it once per new session and injects the result (`lua/core.lua:934-944`), so the tool was called only 4 times. |

### Editing: keep `write` and `edit`

| Tool | What is lost if it becomes opt-in |
|---|---|
| edit_many | Validated multi-file batches. 21 of 60 calls touched a single file, which `edit` already covers. Error rate 50%. |
| apply_patch | Diff-style edits. In practice nothing: 8 of 8 calls failed. |
| source_receipt | Only the hash needed for `expected_sha256`. |
| lua_syntax, lua_syntax_many | Explicit Lua syntax checks, relevant to hrns self-hosting only. 0 calls; write and edit already return a post-edit Lua check for `.lua` paths. |

### plan
- Lost: the persisted plan, the "Current work plan" re-injection (`lua/workflow.lua:212-241`), the unfinished-plan gate, and **the only explicit completion channel**.
- That last point is a hard coupling. After any source edit the outcome is forced to `partial` unless `plan.finish` set `state.finish_explicit` (`lua/tools.lua:856-867`, `lua/workflow.lua:192-200`). Removing `plan` from the default without changing that gate makes every editing session end `[partial]`.
- Cost today: 27 plan-only requests without finish (3.0% of requests, 210,443 input tokens) and 83 `plan.finish` responses.

### subagent, subagents, delegate, fan
- Four different mechanisms: in-process read-only research, process children per directory, one child with chosen memory, and a Lua worker pool.
- 5,171 bytes of definitions plus about 900 bytes of prompt; one real call in total (`fan`, in a fan test).
- Lost if opt-in: parallelism in default sessions. This is the product's fleet feature, so it belongs in a module the operator turns on.

### history_*, memory_*, skill_load, tool_discover
- `history_*` (3,018 bytes) only exists with `recoverable_compaction`. If that flag is on they must be offered, because the summary text points at `history_read` (`lua/compaction.lua:349`).
- `memory_get` duplicates the notes already injected into the prompt (`lua/memory.lua:5-13`). Lost: model-written durable notes via `memory_put`. 0 calls.
- `skill_load` is exactly `read .skills/<name>/SKILL.md` (`lua/standard.lua:495-498`). Nothing is lost.
- `tool_discover` is dead in Standard (no parent tools exist there) and unused in Full (0 calls). Nothing is lost once parent tools are their own module.

### exec, precisely

| Aspect | Behaviour | Source |
|---|---|---|
| Command form | `argv`: array of strings, at most 128 items and 32,768 bytes. Resolved on PATH and executed directly, no shell | `src/workspace.rs:149-154, 186-199`; `src/runtime.rs:491` |
| Pipes, redirection, `&&`, globs, `cd` | Only through `["sh","-c","..."]` | `lua/tools.lua:1388` |
| Working directory | Always the workspace root; no parameter | `src/task_sandbox.rs:186` |
| Environment | Cleared. HOME and TMPDIR are a fresh per-command directory removed afterwards; CARGO_HOME persists per workspace; RUSTUP_HOME, LANG, LC_ALL, TERM and PATH pass through. No parameter | `src/task_sandbox.rs:93-109, 186-191`; `src/workspace.rs:186-201` |
| stdin | `/dev/null`; no parameter | `src/workspace.rs:217` |
| Sandbox | macOS `sandbox-exec`: writes only to the workspace, per-command temp, cargo home and `/private/tmp`; `.hrns` denied; no network except optional loopback. Linux: user, mount, net, ipc, pid and uts namespaces | `src/task_sandbox.rs:129-182`; `src/task_sandbox_linux.rs:353` |
| Timeout | Default `command_timeout_secs`: 60 s, or 900 s in Full. `timeout_secs` clamped to 1..that value. On expiry the process group is SIGKILLed and the result says `timed_out=true`, `exit_code=-1` | `src/config.rs:584, 702`; `src/workspace.rs:204-206, 240-244`; `lua/tools.lua:1574` |
| Capture limit | First 512 KiB of stdout and of stderr separately; more sets `truncated=true` | `src/runtime.rs:1504`; `src/workspace.rs:285-310` |
| Result text | `exit_code=N timed_out=B truncated=B`, optional note lines (`rust_test_check`, `observed_paths`, `sandbox_note`, `test_review`, `fixture_note`, `baseline_comparison`), then `stdout:` and `stderr:` sections | `lua/tools.lua:1574-1590` |
| Model-facing clipping | Over `tool_output_bytes` (8 KiB default; 16-48 KiB in Full) the full text is stored and the model sees head, a "middle omitted" marker, tail, and a `result_read` id with offsets: roughly half head, half tail. Other tools keep the head only. The header can still say `truncated=false` | `lua/core.lua:478-502`; `src/config.rs:580, 645-647` |
| Background processes | Not possible. The command's process group is SIGKILLed when it returns, so `cmd &` children die | `src/workspace.rs:221, 248` |
| Long waits | An `sh -c` script containing `sleep N` with N over 30 is refused before it runs | `lua/tools.lua:1448-1451` |
| Exit status | Non-zero exit is a normal result, not a tool error. Tool errors arise only from host failures | `lua/tools.lua:1574-1590` |
| Batch rule | After a failed edit in the same response, a later exec is skipped | `lua/core.lua:813-815` |
| Command budget | 128 host commands per process; the TUI starts one worker per prompt, so 128 per user turn, embedded `check_argv` runs and `git_diff` included | `src/task.rs:13`; `src/workspace.rs:155-158`; `src/terminal/worker.rs:240-248` |

How the model uses it: 141 native calls, of which 126 were `cargo test`, 11 `cargo run`, and one used `sh -c`. `timeout_secs` was set on all 141; `observe_paths` on 21. Through the Codex-MCP profile, which has only exec, read and write, 36 of 79 exec calls were `sh -c` wrapped with no shape errors.

---

## 3. What decides the tools in a request

### Mechanics, in order
1. **Module loading.** `core`, `model` and `tools` always load. Other built-in modules load only if named by `selected_extensions()` (`src/runtime.rs:1146-1213`, `src/config.rs:434-458`).
   - Default for `standard`: memory, compaction, subagent, standard, workflow, parent_artifacts, project, patch, tool_routing.
   - `full` adds: resources, decide, flow, fleet, broker, builder, pipeline.
   - `--extensions a,b` or `--extensions none` replaces the whole list (`src/config.rs:187-231`). There is no additive form and no config-file key.
   - Then `boost.lua` (resource level 1 or more), locked plugins, `--plugin` files, the browser recipe, `--flow`.
2. **Registration guards inside modules.** `host.coding_agent` (true unless `--preset minimum`, `src/runtime.rs:232`), `host.read_only`, `host.allow_exec` (default true, `src/config.rs:100`), `host.task_mode`, `host.preset == 'full'`, and config values: `max_subagents`, `tool_output_bytes` (at least 1,024 for inspect_project, read_many, find_paths; 4,096 for search_many), `recoverable_compaction`, `extension_trial`, `docker.images`, the secret broker, parent deployment and queue grants.
3. **Per-agent allow-list.** `h.schemas(allowed)` emits every registered tool that passes `allowed`, sorted by name (`lua/core.lua:131-144`).
   - Root agent: `allowed = nil` (`core.lua:948`).
   - Research subagent: read, list, search, memory_get, skill_load, result_read (`lua/subagent.lua:237-239`).
   - MCP adapter: list, read, write, edit, search, exec, result_read (`lua/mcp_tools.lua:3`).
4. **`before_request` hooks** then edit `request.tools` (`core.lua:645`):
   - `workflow.lua:563-574` hides the parent tools until `tool_discover` records them; skipped when `h.config.stable_tool_interface` is set or `state.coding_toolset == "full"`.
   - `flow.lua:137-146` keeps the current flow state's `tools` plus finish, plan and result_read.
   - `workflow.lua:24-52` (`h.return_tools`), on the reserved final response, keeps only `finish_bookkeeping` tools.
   - Recipes add their own filters.
5. **Execution.** `h.execute` checks that the tool exists and is in `allowed`, validates arguments strictly, runs `before_tool` hooks and `host.check_tool` (`core.lua:434-503`). It does **not** check the request's tool list, so a hidden tool is still callable.
6. `--list-tools` uses `h.catalog()` and the `catalog` hooks, not the request hooks, so it shows more than a request sends (`core.lua:148-152`).

The "config keys" the recipes use (`lean_coding_catalog`, `deferred_coordination_catalog`, `compact_read_many`, `stable_tool_interface`, `concise_tool_descriptions`, `compact_parameter_docs`, `read_preview_bytes`) are Lua-side flags set by the recipes themselves, not config-file keys.

### The pruning recipes

| Recipe | Removes | Keeps |
|---|---|---|
| coding_toolset.lua | Everything outside its `coding` set | inspect_project, find_paths, search, read, skill_load, write, edit, exec, plan, finish, goal, lua_syntax_many, fan, subagents, plus a new `toolset` tool that reveals others by name, fragment or `scope=full` |
| coding_lean.lua (after toolset) | Narrows further | read, read_many, search, write, edit, exec, plan, finish, toolset, lua_syntax_many; reveals edit_many after a multi-file read_many |
| coding_deferred.lua (after toolset) | Only fan, delegate, subagent, subagents | Every other definition |
| coding_stable_tools.lua (load last) | All but its direct list, from the request only | read, read_many, search, write, edit, exec, plan, finish, subagents, tool_discover, plus `tool_lookup` and `tool_call` whose `name` enums list every latent tool |
| coding_range_reads.lua | Nothing | Makes read_many visible in the compact catalog |
| coding_shared_reads.lua | Nothing | Routes ranged `read` through read_many; adds `repeat` to read |
| concise_tool_descriptions.lua | Long descriptions of 15 tools | All tools and schemas; adds `tool_help` to fetch the originals |
| compact_parameter_docs.lua | Parameter `description` strings when at least 512 bytes are removable | Structure; originals through `tool_help` |

### Measured effects

| Recipe | Static effect | Real-model result | Evidence |
|---|---|---|---|
| coding_toolset | Full schemas 22,569 to 13,092 bytes; 26 to 13 tools; tool attribution 4,257 to 2,591 tokens | Sonnet 5.5 pairs: 247,860 to 174,886 tokens (−29.44%) and 160,662 to 110,696 (−31.10%). gpt-6-luna A/B: 1/2 accepted in each arm, no equally accepted pair | catalog-efficiency-20261111/README.md; catalog-transfer-20261111/README.md; coding-catalog-ab-v2-20261113/conclusion.md |
| coding_lean | 13 tools / 14,037 bytes to 9 / 10,282 | Default accepted 2/2, lean 1/2; the accepted pair used +4.00% tokens (97,097 to 100,976) with 14 vs 10 requests | lean-catalog-ab-20261113/conclusion.md |
| coding_deferred | Full 24,019 to 19,699 bytes (−17.99%) | Comparison invalid after a transport failure; ratios withheld | deferred-catalog-ab-20261113/README.md |
| coding_stable_tools | Full request 35,219 to 20,752 bytes; catalog 26,969 to 12,492 | Candidate arm never ran (1 of 20 cells executed) | stable-routing-current-20261117/captures/result.json; full-stable-protocol-v3-run-20261117/README.md |
| concise descriptions | Full 24,000 to 17,439 bytes; per-call tool tokens 4,111 to 2,918 | 11/14: one accepted pair at −15.78%. 11/17: baseline 5/5 accepted with 289,943 tokens, concise 3/5 with 408,389 (+40.85%), calls 26 to 42 | concise-descriptions-ab-registration-20261114/run-1/README.md; full-guidance-protocol-v2-run-20261117/README.md |
| compact_parameter_docs | Full 17,749 to 16,787 bytes; four-request bodies −2.66%; forced on a read-only profile +0.92% | None | compact-parameter-docs-final-20261115/README.md |
| range and shared reads | – | 245,233 vs 248,048 tokens, then 244,233; all three artifacts failed | repo-c2-range-reads-20261111/README.md; repo-c2-shared-reads-20261111/README.md |

Two observations of mine on those results:
- In the concise arm the edit-family error rate was 11 of 24 calls (45.8%) against 7 of 32 (21.9%) in default-Full sessions of the latest runs. The schemas kept every optional guard while the text explaining them shrank.
- Every recipe filters or rewords at request time. None changes the schemas of the core tools, the 7,071-byte prompt, or the hooks that keep advising hidden tools (for example `lua/workflow.lua:419-448` names edit_many, apply_patch, lua_syntax and check_argv).

**Inference:** shortening the text is not the lever; removing tools and parameters is.

### Smallest change to a default core of at most five tools

**What exists already**
- The Minimum preset registers exactly `read, write, edit, exec, result_read`: about 3,198 bytes when rebuilt from the source strings, against Pi's 3,057.
- Standard and Full get from five to 25-40 through two things only: the `host.coding_agent` branches in `lua/tools.lua`, and the default extension list.

**The change, as five edits**
1. `src/config.rs:443-453`: default extensions for `standard` and `full` become the modules that register no tools: `compaction`, `project`, and for Full `resources`, `decide`, `flow`. `memory, subagent, standard, workflow, parent_artifacts, patch, tool_routing, fleet, broker, builder, pipeline` stay selectable by name. Add an additive selector (a flag or a config key), because today's `--extensions` replaces the list.
2. `lua/tools.lua`: introduce one switch, for example `local extended = host.coding_agent and host.extended_tools`, and use it instead of `host.coding_agent` at the eight schema and registration sites (lines 338, 952, 995, 1193, 1210, 1293, 1410, 1598). Set `host.extended_tools` in `src/runtime.rs:228-246` from a new extension name such as `coding_extras` (add it at `src/config.rs:198-215` and `src/runtime.rs:1164-1191`). Behaviour hooks keep using `host.coding_agent`.
3. `lua/tools.lua:856-867` and `lua/core.lua:517-547`: when `h.tools.plan` is absent, a final reply after an edit whose check was observed must not be forced to `partial`.
4. `lua/core.lua:223-226`: emit those three paragraphs (886 + 359 + 1,935 bytes) only when the tools they name are registered, or let each module contribute its own paragraph.
5. Trim the five definitions (section 4).

**Why registration and not a request filter**
- It removes the definitions, the prompt text and the advisory hooks together.
- It keeps the tool block byte-stable for the whole session.
- It leaves no helper tool in the catalog (`toolset` 400-odd bytes; `tool_lookup` + `tool_call` + `tool_discover` 2,379 bytes in the stable capture).

**Sizes**

| Catalog | Tools | Bytes |
|---|---:|---:|
| Today, real comparison request | 25 | 23,011 |
| Today, Full capture | 29 | 26,969 |
| Stable routing | 11 | 12,492 |
| `--extensions none` on Standard or Full today (tools.lua alone) | 10 | 10,720 |
| Core five with today's extended definitions | 5 | 6,283 |
| Minimum preset's five | 5 | about 3,198 |
| Draft lean five (section 4) | 5 | 2,125 |
| Pi | 4 | 3,057 |

**Projection, not measured:** at 5.6 bytes per token the draft saves about 3,730 tokens per request. With an unchanged call sequence, the TTL cell would go from 44,100 to about 21,700 tokens (Pi 20,588) and the frame cell from 62,044 to about 32,200 (Pi 20,007).

**Which fifth tool**
- `result_read` is the smallest change, because clipped results reference it (`lua/core.lua:478-496`).
- The alternatives are `search` (useful when exec is off) or none.

**A no-rebuild way to test first:** plugins load last and a `policy` plugin may replace anything (`src/runtime.rs:1226-1244, 1320-1338`). One recipe can delete non-core entries from `h.tools`, replace the five definitions and wrap `h.system_prompt`. It cannot cleanly remove the already-registered partial-outcome hook, so step 3 still needs a source edit.

**Blast radius seen in the tree:** 15 files in `tests/` and 327 `eval/test_*.py` files; each non-core tool name appears in at most 9 of the latter.

---

## 4. Core tool shapes against what models are trained on

### Reference shapes
- **From the evidence** (same campaign, same model):
  - Pi `read {path, offset, limit}`, `bash {command, timeout}`, `edit {path, edits:[{oldText, newText}]}`, `write {path, content}`.
  - OpenCode `patch {patchText}` with the `*** Begin Patch` / `*** Update File:` envelope, `shell {command, workdir, timeout, background}`.
- **From the repo:** Codex's native `apply_patch` is a `custom` tool whose input is that envelope (`src/control/stream.rs:244`, `src/control/profiles.rs:353`).
- **Background knowledge, not from the repo:** Claude Code uses `Read/Write/Edit/Bash` with `file_path`, `old_string`, `new_string`, `replace_all`, `command`.

### hrns shapes and what goes wrong

| Tool | hrns shape | Deviation | Evidence |
|---|---|---|---|
| read | `{path, start_line?, end_line?, byte_offset?}`; lines returned as `N: text` | Minor naming difference; a second paging mode by byte offset | 77 calls, 1 error (`unknown argument: repeat`, carried over from read_many) |
| write | `{path, content, expected_sha256?, check_argv?, check_timeout_secs?}` | Guard and check parameters on a tool every model knows as two fields | 88 calls, 8 errors: 5 `unknown argument: create`, 3 sha guard. Through Codex-MCP: 4 of 38 failed on `expected_sha256 mismatch` |
| edit | `{path, old, new, at_line?, additional?:[{old,new,at_line?}], expected_sha256?, check_argv?, check_timeout_secs?}`. Each `old` must match exactly once unless `at_line` names its starting line; `old == new` is an error; every match is against the original; one atomic write | First replacement at top level and the rest under `additional` is unique to hrns. Line and hash guards go stale after the model's own edits | 144 calls, 39 errors: 11 no-op, 10 not found, 7 not found at selected line, 6 sha guard, 4 ambiguous, 1 empty |
| edit_many | `{changes:[{path, old, new, at_line?, expected_sha256?}] (2-8), check_argv?}` | A minimum of two changes; per-change guards | 60 calls, 30 errors: 9 "paths must be distinct" (older binary, since relaxed), 4 "requires 2..8 changes", 6 sha guard, 5 not found, 3 no-op |
| apply_patch | `{path, patch, create?, check_argv?}`. `patch` must be `@@ -a,b +c,d @@` hunks with exact numbers and counts, one file, no headers, no fuzz | Same name as Codex's tool, different format | 8 calls, 8 errors: 3 count mismatch, 2 `*** End Patch`, 1 bare `@@`, 1 line-number mismatch, 1 no change. OpenCode's envelope tool: 53 calls, 0 errors |
| exec | `{argv[], timeout_secs?, observe_paths?[]}` | Array instead of a command string; no cwd, env or stdin | No argv-shape error in 141 native calls. The description's cross-reference to read_many made the Codex-MCP model run `read_many` as a command 4 times |
| plan | `{items[], finish?, finish_status?}` | Completion is a tool call, not the final message | 3 errors (2 `finish_status` enum, since widened; 1 missing status) and 27 plan-only round trips |

### Cross-cutting causes
- **Optional guards invite invented values.**
  - `expected_sha256`: 19 failures in 76 uses. Examples: the literal `"placeholder"`, and the SHA-256 of the empty string.
  - `at_line`: 8 failures in 55 uses.
- **Strict unknown-argument rejection** (`lua/core.lua:165`) turned harmless extras into six failed calls.
- **No-op edits are errors.** 11 in edit, 3 in edit_many. A failed edit also skips a later exec in the same response (`core.lua:813-815`).
- **Descriptions reference tools that may not be offered.**
  - exec names read_many and result_read.
  - edit names read_many, source_receipt and apply_patch.
  - write names read_many and source_receipt.
- **The model does not batch.** 90.9% of hrns responses carry one tool call (Pi 69.8%), despite about 680 bytes of prompt urging batching.
- **`check_argv` is the one extra that demonstrably works.** 71 uses; in 50 the edit and its check ran in one call. It is a substitute for the batching the model does not do, at the cost of two parameters on four tools and most of a 1,935-byte prompt paragraph.

### Totals for scale

| Client | Tool results | Tool errors | Edit-family |
|---|---:|---:|---|
| hrns | 874 | 106 (12.1%) | 85 of 300 (28.3%) |
| Pi | 243 | 3 (1.2%) | edit 3 of 30, write 0 of 32 |
| OpenCode | 231 | 28 (27 are a sandboxed `glob` failure in the evaluation environment) | patch 0 of 53 |

Latest default-Full sessions only (9 sessions): 8 errors in 81 results (9.9%); edit family 7 of 32 (21.9%).

### Draft lean definitions (2,125 bytes in total)
- `read {path, start_line?, end_line?}`
- `write {path, content}`
- `edit {path, edits:[{old, new}]}`: each `old` unique, all matched against the original, one atomic write.
- `exec {argv, timeout_secs?}`: one description stating the root cwd, `sh -c` for pipes, no network, scratch HOME, head-and-tail clipping.
- `result_read {id, offset?}`

---

## 5. Tool-result formats

### What each core tool returns

| Tool | Result | Source |
|---|---|---|
| read | Plain text, each line prefixed `N: `; when cut, `[truncated; request a later line range]` and `[next_line=N; unread suffix not validated]`; byte pages start with `byte_offset=… next_byte_offset=… file_bytes=… eof=…` | `src/confined.rs:873-988`; `lua/tools.lua:920-949` |
| read_many | JSON array of rows `{path, start_line, end_line?, content, next_line, page_offset, bytes_read, sha256?, read_status?, skipped_read_through?, already_read_through?, error?}` | `lua/tools.lua:1043-1187` |
| write | `{"written":path,"bytes":n}` plus `post_edit_lua_syntax` for Lua, plus `check_result`, `check_error` with check_argv | `lua/tools.lua:1204-1205, 388-426` |
| edit | `{"edited":path,"bytes":n,"changed":true,"replacements":k}` plus the same extras | `lua/tools.lua:1288-1290` |
| edit_many | `{"status","changed_paths","files","post_edit_lua_syntax_many"}` plus check extras; on a later I/O failure `status="partial"` with `uncertain_path` | `lua/tools.lua:1366-1381` |
| apply_patch | `{"patched","hunks","bytes","changed","created","post_edit_lua_syntax"}` | `lua/patch.lua:114-115` |
| exec | Text header and sections as in section 2 | `lua/tools.lua:1574-1590` |
| plan | The whole plan array as JSON | `lua/workflow.lua:208` |
| any error | `{"error":"[string \"tools\"]:1232: message"}`; host errors add `runtime error:` and a Lua stack traceback | `lua/core.lua:476` |

### Measured overhead

In the TTL cell (`four-client-protocol-v5-run-20261117/campaign/cell-000/native`):

| Call | Result bytes | Note |
|---|---:|---|
| read_many, 4 files | 3,105 | 2,318 bytes of file content; 787 overhead (34.0%): 48 line prefixes, 739 envelope and escaping. A 53-byte file became a 237-byte row |
| plan | 339 | Echo of 349 bytes of arguments |
| write | 37 and 51 | – |
| exec (`cargo test`) | 983 | About 62 bytes of envelope |

Across all hrns sessions:

| Tool | Samples | Typical result | Overhead relative to raw content |
|---|---:|---|---|
| read_many | 55 whole-file calls, 157 rows | median 1,958 bytes | +27.4% (5.0% prefixes, 22.4% envelope and escaping); median 227 bytes per row; metadata alone a median 179 bytes per row |
| read | 71 | median 845 bytes | +4.0% (line prefixes) |
| exec | 135 | median 1,021 bytes | envelope median 63, mean 189, max 1,223; `observed_paths` in 21 results at about 330 bytes per path; `test_review` note of about 420 bytes in 18 |
| edit | 105 | median 72, mean 382, max 2,095 | large values carry an embedded check result |
| edit_many | 30 | median 962 | mostly the embedded check result |
| write | 80 | median 37 | – |
| plan | 49 | median 336 | pure echo |
| errors | 106 | 12,523 bytes in total | 6,737 bytes (53.8%) are Lua chunk prefixes and stack traces; 9 carry a traceback |
| git_diff | 3 | 7,773 each | all three were git usage text |

### Two behaviours that cost more than the bytes

- **read_many dedup** (`lua/tools.lua:1008-1042`).
  - 141 of 586 rows came back empty as `already_read` or `already_read_to_eof`.
  - 20 calls returned no content at all.
  - 64 of 193 calls set `repeat=true`.
  - A refused re-read costs a whole request (about 9,400 input tokens on average in this corpus) to save a file's worth of bytes.
- **Archiving of older results** (`lua/model.lua:17-117`).
  - Once the encoded history reaches min(context_bytes/4, 24,576) bytes, every tool result over 1,024 bytes except the latest two is replaced by a 384-byte head, 384-byte tail and a `result_read` reference.
  - 70 of 87 sessions contain such a rewrite.
  - In the TTL cell it fired at the fourth request, when the whole input was about 7,400 tokens.
  - It changes earlier messages (hrns cached-input share in this corpus: 22.8%), and it produces exactly the re-reads that the dedup then refuses.

Also: the automatic `inspect_project` note was 1,875 bytes in the TTL cell, including the full README, which the model then read again.

### Leaner shapes

| Result | Proposed | Effect |
|---|---|---|
| read | Keep as is | – |
| read_many (as an opt-in module) | One text block per range, `== path (lines a-b; more from N) ==` then numbered lines; no hash or null fields; no dedup | About −20% on its output; removes the empty-row round trips |
| write, edit | `wrote p (n bytes)`, `edited p (k replacements)`; add fields only when they exist | Tens of bytes per call |
| edit_many | Omit empty `post_edit_lua_syntax_many`, `files` | About 40 bytes per call |
| exec | Keep the first line; replace the before/after hash objects with `observed: p=same` style | Up to about 1.2 KB on calls that observe four paths |
| plan | Short acknowledgement with counts. Requires changing the equality test at `lua/workflow.lua:233` that compares the latest plan result with the serialized plan | About 290 bytes per call |
| errors | `error: message` only, strip chunk prefix and traceback at `lua/core.lua:476` | 53.8% of error bytes |
| git_diff | Return stdout only; say "not a git repository" | 7.7 KB per bad call |
| older-result archive | Off by default; keep as a small-context recipe | Stable prefix; fewer re-reads |
| session orientation | Paths only, as the task-mode `h.orientation` already does (`lua/standard.lua:17-28`) | About 1.3 KB per session in the example |