# Lua extension API and scope map (label: plugins)

HEAD 56c897b95, branch work-20261110-213118. Markers: **[R]** read in code, **[M]** measured by me with the installed binary `~/.local/bin/hrns` (sha256 `5df31ba8…`, empty scratch HOME and workspace, offline `--fixture`, no model call), **[E]** retained evidence file, **[I]** inference. The only product-source commit after that binary's timestamp is `1d8cdd442` (compaction ranges); its tool and prompt sizes equal the HEAD capture in `eval/evidence/stable-routing-current-20261117/captures/`.

## 0. Numbers that change the baseline

| Configuration | Registered | Sent on first request | Tool JSON bytes | System prompt bytes |
| --- | ---: | ---: | ---: | ---: |
| `--preset minimum` [M] | 5 | 5 | 3,198 | 1,946 |
| minimum + Full budgets + `--plugin lua/compaction.lua` [M] | 5 | 5 | 3,200 | 1,946 |
| same + `--plugin lua/standard.lua` [M] | 10 | 10 | 5,544 | 1,946 |
| `--preset full --extensions none` [M] | 10 | 10 | 10,720 | 6,195 |
| full, `--extensions compaction,standard,patch,project` [M] | 18 | 18 | 16,305 | 6,195 |
| `--preset standard` [M] | 25 | 25 | 21,756 | 7,071 |
| `--preset full`, headless [M] | 37 | 26 | 23,948 | 7,071 |
| Full with `recoverable_compaction=true` [E] | 40 | 29 | 26,969 | 7,071 |
| **Full TUI worker (default interactive)** [M] | **44** | **33** | **29,531** | 7,071 |
| Evaluation cell, real request [E] | n/a | 25 | 22,923 | 7,071 |
| Full + scratch `policy` plugin keeping 5 tools [M] | 5 | 5 | 6,283 | 123 |

- The evaluation cell's 22,923 bytes correspond to the measured 4,111 tool tokens per request (`protocol-v5-first-eight-attribution-20261117/README.md`), i.e. 5.58 bytes per token. By that ratio the interactive default costs about 5.3k tool tokens per request and Minimum about 0.57k [I]. Pi measured 518.
- "29 of 40" comes from a capture with `recoverable_compaction=true` (`capture.py:23`). The true headless default is 26 of 37. The interactive default is 33 of 44, because the TUI always attaches a queue (section 3.1).
- hrns non-tool input was 3,282 tokens per request against Pi's 2,014 [E, arithmetic]. With Pi-sized tools hrns would still use about 1.4 times Pi's input [I], so the prompt has to shrink too.

Tool bytes sent by the interactive default, by registering module [M]:

| Module | Tools | Bytes | Share |
| --- | --- | ---: | ---: |
| `lua/tools.lua` core | read, write, edit, exec, result_read | 6,277 | 21.3% |
| `lua/tools.lua` coding-agent extras | read_many, edit_many, lua_syntax, lua_syntax_many, source_receipt | 4,432 | 15.0% |
| `lua/standard.lua` | inspect_project, search_many, search, find_paths, list, skill_load, git_diff | 4,233 | 14.4% |
| `lua/subagent.lua` | fan, delegate, subagents, subagent | 5,171 | 17.5% |
| queue tools (`pipeline.lua`, `builder.lua`) | queue_job, queue_job_result, queue_pipeline, queue_pipeline_resume, queue_repaired_pipeline, queue_repair_chain, queue_harness | 5,576 | 18.9% |
| `lua/workflow.lua` | plan, tool_discover | 1,892 | 6.4% |
| `lua/patch.lua` | apply_patch | 1,344 | 4.6% |
| `lua/memory.lua` | memory_get, memory_put | 572 | 1.9% |

The same five core tools cost 3,192 bytes in Minimum; Full's coding-agent descriptions and schema extras (`check_argv`, `expected_sha256`, `at_line`, `additional`, `observe_paths`, `find`) add 3,085 bytes. Another 9,909 bytes (11 builder, fleet and pipeline tools) are registered but hidden behind `tool_discover`.

System prompt, 7,071 bytes, all from `lua/core.lua:207-305` [M]:
- 1,726 bytes: generic base (lines 208-219).
- 4,252 bytes: guidance for tools owned by other modules: 885 (find_paths, search_many, read_many, edit_many, apply_patch, source_receipt; line 223), 358 (round trips, subagents; 225), 1,934 (check_argv, lua_syntax, plan.finish; 226), 301 (tool_discover; 231), 431 (delegate; 264-268), 182 (plan; 287), 61 (memory_put; 285), 53 (subagent; 220), 47 (memory header).
- 1,068 bytes: coding micro-rules (test expectations 237, build profile 238).

Beyond the prompt, about 34 distinct harness-authored advisory or receipt texts can be injected during a run [R]: core.lua 9 (lines 716, 734, 760, 800, 805, 811, 814, 819, 963), model.lua 4 (125, 130, 194, 340), tools.lua 8 (69, 131, 141, 828, 1430, 1438, 1450, 1586), workflow.lua 13 (78, 124, 236, 262, 272, 284, 399, 426, 431, 436, 441, 451, 507).

## 1. Hooks and host API

### 1.1 Six Lua environments

Plugins live only in the first.
1. Agent VM (`src/runtime.rs:173-214`): table, string, math, utf8 only; `load`, `loadfile`, `dofile`, `collectgarbage` removed; one VM shared by core, modules and plugins. Globals `hrns` and `host`.
2. Live-module environment inside it (`lua/live.lua:36-127`, `src/live.rs:131-260`), only with `--live-plugin` and `--candidate-validator`.
3. Plugin-manager VM, global `store` (`src/plugin_manager.rs:363-470`).
4. Status-line VM, global `display_width` (`src/terminal/statusline.rs:13-34`).
5. Fan worker VM: `fs`, `model`, `fan`, `http`, `agent`, `json`, `html_text` (`src/fan/node.rs:77-91`).
6. Stub VMs: daemon policy (`src/daemon.rs:409`), flow validation (`src/web.rs:236-244`), pipeline preview (`src/web_pipeline.rs:125-191`), harness queue (`src/harness_queue.rs:68-91`), extension trial (`src/trial.rs:52-130`), fleet plan (`src/fleet.rs:34-37`).

### 1.2 Policy hooks (13)

Registered with `h.on(name, fn)` or by inserting into `h.hooks[name]` (`lua/core.lua:120-124`). Handlers are anonymous: `h.on` returns no handle.

| Hook | Call site | Arguments | Return and effect | Where it runs |
| --- | --- | --- | --- | --- |
| `before_tool` | `core.lua:450-452,461-463`; `tools.lua:395-398` (embedded `check_argv`) | `{name, arguments, session, depth, invoked_as}`; no state | `false` denies with the fixed error `tool denied by hook`; may mutate `arguments` | all tiers |
| `before_tool_call` | `core.lua:796-808` | `(budget, state, call)` | reason string: this and the remaining calls get `executed=false, deferred=true` and the run ends as a partial yield | root coding agent only (`core.lua:593`) |
| `before_turn` | `core.lua:637-638` | `(budget, state)` | reason: partial yield | same |
| `before_inference` | `model.lua:501-509` | `(budget, state)` | reason: yield before dispatch | same |
| `turn_limit` | `core.lua:877-885` | `(budget, state)` | reason: yield instead of the turn-limit error | same |
| `before_request` | `core.lua:645`; `model.lua:373,433,446,529` | `(request, state)`, request = `{messages, tools, options}` | mutate the request; called several times per model call, so it must be idempotent | all tiers, also research children |
| `request_ready` | `model.lua:465-471` | `(request, state)` | final decoration, once per prepared request | all tiers (worked in Minimum [M]) |
| `after_response` | `core.lua:726` | `(state, response)` | observe | all |
| `on_length` | `core.lua:698-711` | `(state, response)` | `true` retries, at most 3 | all |
| `before_finish` | `core.lua:517-532` | `(state, text)` | string is inserted as a user message and the loop continues; at most 2 deferrals | all |
| `finish_commit` | `core.lua:508-515` | `({status, source, summary}, state)` | add state before the final checkpoint | all |
| `before_save` | `core.lua:196-199` | `(state)` | mutate before each save | all |
| `catalog` | `core.lua:148-152`; `src/deployment_tools.rs:63` | `(request)` | narrow the `--list-tools` and deployment catalogue | all |

Function slots read by the loop, one implementation each: `h.system_prompt`, `h.project_instructions` (`core.lua:201,207`; replaced by `project.lua:5`), `h.memory_context`, `h.skill_context` (`core.lua:296-303`), `h.orientation` (`core.lua:929`), `h.return_tools`, `h.inspection_feedback`, `h.work_progress_feedback` (`model.lua:255-259`), `h.compact`, `h.auto_compact` (`compaction.lua:262,280`), `h.resolve_tool_call`, `h.check_tool_route` (`core.lua:426-449`), `h.finish_review` (`tools.lua:871`), `h.goal_waiting` (`workflow.lua:259`), `h.memory_decay_exempt` (`memory.lua:129`), `h.research_allowed` (`subagent.lua:237`).

Registered at startup [M]: Minimum 14 hook functions (all from `model.lua` and `tools.lua`), Standard 30, Full 37 (before_request 9, tool_end 10, before_finish 6, run_start 6, assistant 2, after_response, on_length, before_tool, before_save 1 each).

### 1.3 Events (71 types through `h.emit`)

`h.on(type, fn(event, state))` observes any type; an error in an observer stops the run (`core.lua:126-129`).
- core.lua (25): run_start 946/967, user 947, turn_start 639, assistant 747, tool_start 793, tool_end 843, tool_deferred 808, done 545/562/577/588/672/689/908, finish_deferred 530, plan_incomplete 542, broker_budget_stop 559/576, iteration_yield 587, context_boundary_stop 671, length_retry 706, cut_reply_discarded 720, oversized_reply_discarded 739, empty_reply_continued 763, queue_yield 859, queue_followup_duplicate 907, harness_changed 419, subagent_token_limit 621, scratch_recovery 381, ssh_recovery 384, executor_recovery 387, secret_recovery 390.
- model.lua: retry 542/547, context_recovery 532, read_preview_archived 103. tools.lua: embedded tool_start and tool_end 405/423.
- compaction.lua: compaction 487, compaction_fallback 434, compaction_inference 423. memory.lua: memory_projection 158.
- subagent.lua: subagent_start 257, subagent_end 262, subagents_start 88, subagents_end 106, fan_start 165, fan_end 174.
- workflow.lua: verification_feedback 86, static_check_feedback 130, context_injection 238, work_progress_feedback 457, inspection_feedback 512.
- Full: resources (`resources.lua:88,100`); flow_definition 122, flow_state 96, flow_reset 82, flow_warning 156, decision 110 (`flow.lua`); harness_round, harness_deployment, harness_start, harness_start_result, harness_resume_start, harness_resume_result, repair_chain_start, repair_chain_result (`builder.lua:417-1130`); pipeline_step, pipeline_start, pipeline_start_result, pipeline_resume_start, pipeline_resume_result (`pipeline.lua:329-705`).
- boost.lua: auto_check 79, prefetch 148. Recipes: approval_needed, approval_denied, approval_resolved, catalog_enabled, finish_review, shared_read_range.
- `live_changed` goes through `host.event` only (`live.lua:260`), so Lua observers never see it.
- Printed by Rust and invisible to Lua: tool_output, tool_output_limit (`runtime.rs:524-535`), model_activity (`runtime.rs:867-876`), agent_outcome (`main.rs:406`), tui_queue_start and tui_queue_watch (`runtime/full.rs:31,486`), rpc_ready (`main.rs:493`).
- The TUI renders a fixed subset and drops every other type (`src/terminal/worker.rs:130-214`).

### 1.4 `host.*` per tier

Availability has two axes: build feature (compile time) and run conditions. A Full build run with `--preset minimum` still has the Full-only functions.

| Function or value | Lines | Available | Permits |
| --- | --- | --- | --- |
| `config`, `remote_targets`, `read_only`, `allow_exec` | `runtime.rs:219-223` | all | limits and flags; no credentials or base URL. The model id is visible only as `config.elastic.default_model` (`config.rs:941,1027`) |
| `preset`, `coding_agent`, `task_mode`, `external_exec`, `delegate_exec_available`, `session`, `harness_revision` | `runtime.rs:230-243,1659` | all | `coding_agent = preset != "minimum"` (232); checked 63 times in tools, model, standard, core and workflow |
| `json_encode`, `json_decode`, `array` | 252-277 | all | bounded JSON |
| `read`, `read_page`, `read_lines`, `search_file`, `files` | 285, 327, 340, 371, 465 | all | confined workspace reads |
| `write(path, text, expected)` | 382-424 | all; `expected` guard Full build only (386-392) | atomic write; child effects recorded |
| `exec(argv, timeout)` | 488-573 | all | one bounded command (sandbox, external executor, Docker image, or broker and browser pseudo-commands in Full) |
| `environment`, `try_extension` | 428, 435 | all | environment description; read-only extension trial |
| `delegate(envelope, scope, deployment)` | 581-611 | all when `max_subagents > 0` and not `parent_stdio` (1605); scope and deployment Full only | one sequential child |
| `task_outcome`, `load`, `save`, `event` | 620, 700, 714, 745 | all | structured child outcome; private state; journal append |
| `token_budget_refused`, `budget_status`, `complete`, `decide` | 828, 834, 853, 909 | all | model call within Rust-checked `request.options` (`config.rs:1032-1059`) |
| `check`, `sleep`, `run_children`, `process_children_available` | 932, 1049, 962, 958 | all | cancellation, sleep up to 20 s, parallel child processes |
| `artifact_read` | 1067-1079 | child with `artifact_stdio` | parent artifact pages |
| `check_candidate`, `candidate_status`, `candidate_source` | 1095-1135 | with `--candidate-validator` | independent validation |
| `live_*`, `activate_candidate`, `rollback_candidate` | `live.rs:168-255` | with `--live-plugin` | managed hot swap |
| `text_sha256`, `file_receipt`, `lua_syntax` | `runtime.rs:297-323` | Standard and Full builds | digests and syntax check |
| `history_save`, `history_commit`, `history_map`, `history_search`, `history_read` | 630-697 | Standard and Full builds with `recoverable_compaction`, root, preset not minimum | recoverable history |
| `run_fan`, `fan_agents_available` | 978-1046 | Full build | fan runs |
| `has_secret_broker`, `exec_image`, `queue_followup_ids`, `approval_code` | `runtime/full.rs:202-223` | Full build | 128-bit random code |
| `workspace_owner`, `pipeline_policy` | 225-311 | Full build, not `parent_stdio` | owner epoch, policy fingerprint |
| `create_new`, `find_paths`, `inspect_artifacts`, `check_tool`, `plugin_preflight`, `plugin_placeholders` | 313-395 | Full build | exclusive create, path search, Docker artifact inspection, generated-plugin preflight |
| `queue_job_result`, `queue_job`, `queue_pipeline`, `queue_pipeline_resume`, `queue_repaired_pipeline`, `queue_repair_chain`, `queue_harness` | 397-640 | Full build with `--tui-queue-worker`; all but the first need write and exec | submit work to the always-on parent |
| `record_pipeline`, `record_harness`, `record_*_intent`, `record_repair_plan`, `native_goal_budget` | 703-738; `runtime.rs:1774` | Full daemon jobs | queue records, goal envelope |
| `parent_deployment_*`, `action_journal_id`, `pipeline_s3_effect`, `*_recovery` | `runtime/full.rs:118-200` | Full with the matching config | deployment observation, S3 effect, recovery notices |

Likely defect [R, not run]: `find_paths` and `create_new` exist only in Full builds, yet `lua/standard.lua:356-365` and `lua/patch.lua:112` use them for any coding agent, so a Standard-only build lists tools that fail when called.

## 2. Presets, modules, enabling and disabling

### 2.1 Where defaults are defined
- Module lists: `Args::selected_extensions`, `src/config.rs:434-458`.
- Load order: `load_harness`, `src/runtime.rs:1141-1283`: core, model, tools (1146-1161); selected modules in order (1162-1213); `boost` when `resource_level >= 1` (1214-1225); locked plugins (1227-1233); `--plugin` files (1234-1244); the browser recipe with a secret broker and `docker.browser` (1245-1262); the `--flow` JSON (1263-1281). `broker` is skipped without a secret broker (1194-1196).
- Budgets per preset: `Config::load`, `src/config.rs:665-703`; Minimum uses `Config::default` (545-605).
- Default preset: `standard` in a Standard build (9-13); an interactive terminal start becomes `full` (`src/main.rs:273-277`); TUI workers always get `--preset full` (`src/terminal/worker.rs:246`).

| Module | File and lines | Default in | Tools under default conditions |
| --- | --- | --- | --- |
| core, model, tools | `core.lua` 979, `model.lua` 556, `tools.lua` 1,642 | every preset, not deselectable | read, write, edit, exec, result_read; plus read_many, edit_many, lua_syntax, lua_syntax_many, source_receipt for coding agents; `finish` in task mode |
| memory | 163 | standard, full (not `--task`) | memory_get, memory_put; history tools with config |
| compaction | 491 | standard, full | none |
| subagent | 266 | standard, full | delegate, subagents, subagent; fan in Full |
| standard | 511 | standard, full | list, inspect_project, find_paths, search, search_many, skill_load, git_diff |
| workflow | 575 | standard, full | plan, tool_discover; 13 hooks and 3 slot functions |
| parent_artifacts, project, patch, tool_routing | 19, 88, 118, 64 | standard, full | apply_patch; `/init` and `/review` commands |
| resources, decide, flow | 102, 114, 205 | full | none; hooks only |
| fleet, builder, pipeline | 123, 1,153, 771 | full | deploy_harness; 7 harness tools; 3 pipeline tools; 7 queue tools in the TUI |

About 54% of `tools.lua` (lines 1-888) is gate and policy code, not tool implementations [R].

### 2.2 Ways to enable or disable

| Mechanism | Persisted | What it does | Evidence |
| --- | --- | --- | --- |
| `--preset` | no | module list and budgets | `config.rs:140,326-331` |
| `--extensions LIST` or `none` | no | replaces the optional list; closed set of 16 names, no add or remove syntax | `config.rs:187-231` |
| `--plugin FILE` | no | trusted Lua loaded last; `-- hrns-plugin: adds` or `policy` in the first 8 lines | `runtime.rs:1234-1244,1286-1338` |
| `hrns plugin install, list, check, update, rollback, remove` | yes, `~/.local/share/hrns/plugins/lock.json` | hash-pinned single-file plugins from a git URL (https, ssh, `file:///`); read by root Standard and Full runs; cannot toggle built-in modules | `lua/plugin_manager.lua:3-9`; `src/plugin_lock.rs:146-151,221-235,260-272` |
| `--lua-dir DIR` | no | replaces the source of every selected module including core; refused while locked plugins exist | `runtime.rs:1151-1154,1202-1205`; `plugin_lock.rs:230-233` |
| `--live-plugin` with `--candidate-validator` | no | one managed hot-swappable module | `config.rs:174-179,395-397` |
| Config JSON | file given by `--config` | no `extensions` or `plugins` key; these keys switch modules or tools: `boost`, `resource_level`, `extension_trial`, `recoverable_compaction`, `memory_decay`, `partial_reminder`, `completion_review`, `docker`, `ssh`, `secret_broker`, `elastic`, `model_options`, `plugin_bindings` | `config.rs:722-906` |
| `~/.config/hrns/statusline.lua` | yes | status line only | `statusline.rs:82-92` |
| `~/.hrns/tui-model` | yes | remembers `/model` | `run.rs:7-18` |
| Project-local | none | Lua is never auto-loaded; `.skills/*/SKILL.md` and AGENTS.md are read as text | `help.txt:74`; `standard.lua:481-499`; `project.lua:5-77` |
| TUI | session | `/model`, `/exec on` and `/exec off` only | `input.rs:143-148`; `run.rs:1265-1288,1333-1343` |

Forwarding of `--plugin` and `--extensions` to other processes [R]:
- TUI worker: both (`worker.rs:279-294`). Delegate child and queue parent: both (`supervisor.rs:342-358`; `terminal/queue.rs:133-136`).
- TUI command catalogue: plugins only (`input.rs:168-170`).
- `subagents` children: neither (`runtime/children.rs:145`). `fan` agents: neither, preset full is hard-coded (`fan/parent.rs:758`).
- A deployment selects `{plugins, preset, model, image, remote}` and resets extensions to the preset default (`deployment.rs:16,46-99`).

### 2.3 Can a recipe remove or replace default tools and prompt text?

Yes, bluntly, and only as a `policy` plugin.
- Remove tools and replace the prompt: a scratch plugin deleting all but five tools and assigning `hrns.system_prompt` gave 5 tools, 6,283 bytes, a 123-byte prompt, and the offline write-and-read loop completed [M].
- The same change in an `adds` plugin is refused at load [M] (`runtime.rs:1323-1338`).
- Hide without removing: a `before_request` filter (`recipes/coding_toolset.lua:79-97`, `coding_stable_tools.lua:51-74`). Hidden tools stay callable (`docs/lua.md:203-205`).
- Rewrite in place: `tool.description`, `.parameters`, `.run` (`concise_tool_descriptions.lua:32-37`, `compact_parameter_docs.lua:38`, `coding_shared_reads.lua:11`); the `adds` check does not see this (`runtime.rs:1300-1318`).
- Limits: no fragment-level prompt API; hooks cannot be removed individually; `h.tool` rejects duplicates (`core.lua:97`); behaviour inside `core.lua`, `model.lua` and `tools.lua` stays; only `broker_http.lua` and `browser.lua` are embedded (`runtime.rs:1186,1254`).

## 3. Gap analysis for "tiny default core, everything else opt-in"

### 3.1 Wired in Rust
1. Unconditional load of core, model and tools (`runtime.rs:1146-1161`).
2. Closed module registry in two places (`config.rs:198-215`, `runtime.rs:1164-1191`) and hard-coded preset lists (`config.rs:442-453`).
3. The TUI forces `--preset full` (`worker.rs:246`), so the 5-tool Minimum surface is unreachable interactively.
4. The TUI always opens a queue directory and a default `flow.json` (`run.rs:182-203`, `web.rs:326-338`) and passes `--tui-queue-worker` when exec is allowed (`worker.rs:397-415`): 7 queue tools on every request. `--no-queue-autostart` is rejected without `--queue` (`config.rs:371-373`).
5. One worker process per turn with stdin null (`worker.rs:312-313`); typing during a run kills the worker (`run.rs:1160-1167`). There is no channel for a question to the user.
6. Slash commands, `/approve` and `/deny`, and event rendering are fixed in Rust (`input.rs:143-152`, `run.rs:1540-1546`, `worker.rs:130-214`).
7. Tools reach the provider only as JSON function tools in one `hrns` namespace (`src/responses.rs:98-113`; `core.lua:100`).
8. Effort is limited to low, medium, high with default low (`worker.rs:519-528`, `control/server.rs:329`).
9. `subagents` and `fan` children do not inherit Lua selections (`children.rs:145`, `fan/parent.rs:758`).

### 3.2 Wired in always-loaded Lua
1. The whole system prompt, including guidance for other modules' tools (`core.lua:207-305`).
2. `inspect_project` is run automatically on the first turn and injected as a system message of up to 4,096 bytes (`core.lua:934-943`).
3. Completion semantics. A plain reply is `answered` (`core.lua:533-535`). After a source edit it is `partial` unless `plan.finish` ran (`tools.lua:856-867`, `workflow.lua:192-200`), so the always-loaded gate needs an optional module's tool.
4. Batch rules keyed on tool names (`core.lua:809-815,836-839`) and the exec preview special case (482-491).
5. Parent-feature text in the loop: SSH, Docker, secret and scratch recovery (`core.lua:248-262,380-391`), fan interruption (406-410), queue follow-up receipts (346-373, 893-917).
6. In `model.lua`: archiving of old tool results (17-117), edit and command notices (119-210), budget notes (254-361), budget-driven compaction (399-422).
7. In `tools.lua`: five extra tools and schema extras; the source-check gate (540-720, 833-867); the Rust module test gate (722-831); the Cargo dependency note (37-76); test, fixture and sandbox notes; baseline comparison (1518-1537).
8. `tool_discover` and its prompt line are sent in Standard too, where nothing is discoverable (`workflow.lua:518-561`).
9. Prompt and tools already disagree: Minimum's prompt names `subagent` and `memory_put`; `--extensions none` names five absent tools [M].

### 3.3 API additions needed

| Need | Today | Addition |
| --- | --- | --- |
| Prompt fragments owned by the registering module | one function plus two suffix slots | a `prompt` field on `hrns.tool` and `hrns.prompt{id, text or build, order}`; the base prompt assembles fragments of loaded modules only |
| Module identity and persisted selection | closed Rust list; per-launch flags | one module table; `--extensions +a,-b`; config keys `extensions` and `plugins`; a user-level config file and plugin directory; recipes embedded and selectable by name |
| Hook handles | anonymous lists | `hrns.on(event, fn, {id})` and `hrns.off(id)` |
| Before-tool decision | boolean, no state, fixed error; `before_tool_call` can only end the run | a decision hook `(call, state)` returning `{action = allow, deny or ask, reason, arguments}`; the reason is returned to the model |
| Ask primitive | none; approval today is deny, then `APPROVE code` next turn, then the model must reissue the identical call (`approval_gate.lua:48-67`) | `host.ask{title, detail, options, default, timeout_ms}`: the worker prints an `ask` event and waits on a reply pipe (same pattern as `runtime/full.rs:27-52` and `worker.rs:320-341`); the TUI shows a modal; headless returns `default` at once |
| Effect coverage | a name gate misses `host.exec` inside `subagents` (`subagent.lua:83`), `git_diff`, boost, fan, delegate, queue tools | an `effects` field on `hrns.tool` and a Rust-side `before_effect` callback at write (`runtime.rs:383`), exec (489), delegate (581), run_children (963), run_fan (994), create_new (`full.rs:319`) |
| Policy inheritance | children do not inherit | pass plugins and extensions to `subagents` and `fan` children, or refuse them while a policy plugin is active |
| Per-model presentation | Lua can read only `config.elastic.default_model`; function tools only | `hrns.model()` returning id, family and effort; a single tool-presentation stage; provider-native tool types would need work in `responses.rs` and `control/anthropic.rs` |
| Status line and UI | fixed fields (`render.rs:236-238`); unknown events dropped | `host.status{id, text, color}`; a generic `notice` event; Lua-handled commands |
| Model and effort choice | `/model` only; effort through `--config` | `/effort`, `--effort`, persisted choice, per-model effort values |
| Completion without a plan tool | coupled as in 3.2 item 3 | plain final message as the default; `plan.finish` and the source gate as an opt-in module |
| MCP client | server only (`src/mcp.rs`) | later; needs a long-lived subprocess primitive |

## 4. Scope map

Lines by `wc -l`, each file assigned to one area. `src/runtime/full.rs` (823 lines, counted under area 4) mixes queue, deployment, secrets and core helpers. Many files also contain inline test modules.

| Area | Rust lines (bytes) | Lua lines | On the default interactive path | Real-model evidence in docs/README.md and the two handoffs | Required by product-requirements.md |
| --- | ---: | ---: | --- | --- | --- |
| 1 Interactive coding core | 10,765 (505 KB) | 5,497 (lua/ 4,533, recipes 964) | Yes: 20 of 33 tools (18,178 B), the whole prompt, 14 and more hooks | Mixed: accepted 6/10 against 9/10 for Pi and OpenCode; hrns/Pi token ratio 1.699 (weekly handoff line 141); pilot 2/2 (README.md:122) | Yes (lines 36-39, 79-82) |
| 2 Headless task worker | 1,368 (54 KB) | 169 | No; shares the core | Historical: Oct 24 `--task` worker 6/6 at 23,480 tokens per scenario against OpenCode 57,365 and Codex 91,966 (token-efficiency-history line 9; unresolved handoff line 103) | Yes (18, 29-35, 82) |
| 3 Subagents and fan | 2,958 (164 KB) | 304 | Yes: 4 tools, 5,171 B (17.5%), about 540 B of prompt | Partly: `subagents` 80/80 and 47/50 against Claude Code 70/70 and 46/50 (docs/subagent-benchmark.md, cited by docs/README.md:53); `hrns fan` 1,000 real calls in 118 s (README.md:102); no quality-preserving speedup shown (weekly line 153) | Indirect (17: lightweight clones) |
| 4 Delegate, deployment, fleet, SSH, Docker, coordinator, builder | 9,718 (509 KB) | 1,276 | Partly: 8 tools registered but hidden (7,232 B); builder and fleet Lua parsed every start | No: fixed-response only; integrated example incomplete (weekly line 215; unresolved 76-81) | Yes (17, 21, 83-85) |
| 5 Daemon, queue, goal | 3,861 (223 KB) | 178 | Yes in the TUI: 7 queue tools, 5,576 B (18.9%) | No (unresolved 62, 83; docs/README.md:55, 99) | Yes (17, 86-87) |
| 6 Pipeline, flow, Web UI, browser | 2,156 (95 KB), plus ui/index.html 81 KB | 1,241 | Partly: pipeline and flow Lua loaded; 3 tools hidden (2,677 B); a default flow file is written and passed each turn | No (weekly 215; unresolved 76-79) | Yes (20, 21, 86-90) |
| 7 Memory, history, compaction | 413 (22 KB) | 654 | Yes: memory tools 572 B and prompt lines; compaction needed on overflow (`model.lua:439`); history tools opt-in | Negative for recoverable history: trial rejected, `history_read` never called (weekly 83, 126) | Partly (21: memory plans) |
| 8 MCP server | 373 (16 KB) | 22 | No | Only as evaluation plumbing (weekly 177) | No |
| 9 Secrets, S3, Drive | 2,427 (114 KB) | 282 | No | No; cloud accounts unverified (README.md:155) | Yes, for the v1 scenario (21) |
| 10 Plugin manager, live modules | 1,619 (71 KB) | 514 | Marginal: lock check at start; no lockfile on this machine | Live modules: one real repair (docs/live-modules.md:61-87); manager unused here | Lua plugins yes (16-17); manager not named |
| 11 Observability | 566 (30 KB) | 0 | Yes, cheap: metrics.jsonl per call (`config.rs:556`) | Mechanism only | "observable" (21) |
| 12 Control broker, OAuth | 9,661 (505 KB) | 0 | Yes: broker auto-started (`worker.rs:546-584`) | Yes, used by every real trial; provider errors unresolved (unresolved 239-248) | Yes (79-80) |
| 13 TUI | 5,456 (292 KB) | 39 | Yes | Terminal-driven with fixtures; user acceptance incomplete (weekly 154) | Yes (36-39, 79-82) |
| Elastic resources, decision models | 0 | 385 | Yes: 3 hooks, no tools or prompt | None in the three documents | "selective strong models" (21) |
| Test modules in `src/` | 6,276 (382 KB) | 0 | | | |
| Total | 57,617 (2.98 MB) | 10,561 | | | |

- Areas 1, 12 and 13 are 25,882 Rust lines (45%). Areas 2-11 are 25,459 lines (44%).
- Default Full parses 7,940 Lua lines (446 KB) per worker start, of which 2,916 belong to modules a lean coding session does not need. On this Mac that costs about 5 ms (35 ms Minimum, 40 ms Full) [M]. The gain from moving modules out is tokens and behaviour, not workstation startup time.
- Evaluation Python outside `eval/evidence` is 196,879 lines in 1,236 files, about 2.9 times the product code. Tests name default tools heavily (`plan` in 160 eval test files, `finish_status` in 50, `read_many` 52 times in Rust tests); `--preset full` is pinned in about 125 Rust test call sites.

## 5. Recommendation: keep, move, freeze

**Keep on the default path**
- The loop, retry and context handling; read, write, edit, exec, result_read with Minimum-shaped schemas; compaction; project instructions; the control broker; the TUI with `/model` and a new `/effort`; metrics.jsonl.
- Target: at most about 4 KB of tool JSON and about 2 KB of prompt. Minimum shows 3.2 KB and 1.9 KB today.

**Move behind opt-in modules** (working, loadable, zero bytes unless enabled)
- Coding-agent extras and all gates in `tools.lua` and `model.lua`.
- `standard` extras: inspect_project and its automatic run, find_paths, search_many, skill_load, git_diff.
- `plan` and the workflow advisories, as separate modules; `apply_patch`; `memory`.
- The subagent module. `subagents` alone costs 1,141 B and has real evidence; default-on or not should be decided by an A/B.
- `resources`, `decide`, `flow`; the parent set (`fleet`, `builder`, `pipeline`, queue tools, `tool_discover`, `tool_routing`); approval.
- Add `search`, `list`, `apply_patch`, `plan` or `subagents` back to the default only if an A/B shows a gain.

**Freeze** (keep compiling and tested, no feature work, no new evaluation infrastructure)
- Deployment, coordinator, enrollment and lease; SSH and Docker executors; fleet and harness builder; pipeline and repair chains; Web UI, flow editor, browser; secrets, S3, Drive; daemon, queue, goal.
- MCP server; live modules and candidate validation; multi-node fan; recoverable history and memory decay; decision-model recipes; the description-shortening and lookup-routing recipes.
- Areas 4, 5, 6 and 9 remain required by product-requirements.md, so freezing them is a sequencing decision for the owner.

**Sequence**
1. Run the tiny-core A/B first. Arm 1: `--preset minimum` with Full budgets and `--plugin lua/compaction.lua`. Arm 2: a small `policy` recipe inside preset full. Neither needs a core change; both start offline [M].
2. Then split the core, add prompt fragments and a lean TUI profile, user-level opt-in, effort selection, and the ask and decision API with the approval plugin on top.