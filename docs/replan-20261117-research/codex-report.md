# Codex CLI 0.169.0: how its execution behaviour is produced

## 0. Sources and method

| Label | What | Where |
|---|---|---|
| BIN | Installed codex-cli 0.169.0, aarch64-apple-darwin | `/Users/user/.local/bin/codex` (codex 280.7 MB, codex-code-mode-host 70.4 MB, codex-exec-server 63.2 MB) |
| SRC | openai/codex tag `rust-v0.169.0`, commit `d32063f96c2d` (2026-11-12) | https://github.com/openai/codex/tree/rust-v0.169.0 ; read-only clone at `/private/tmp/claude-501/-Users-tamurayoshiya-projects-hrns/5a6d0785-36e4-4253-834c-932e5070b615/scratchpad/codex/upstream/codex-src` |
| CAT | Bundled model catalog (`codex debug models --bundled`, offline) | byte-identical copy in the repo: `/Users/user/projects/hrns/eval/evidence/codex-linux-tools-v2-20261113/bundled-models.json` |
| CAP | Request bodies Codex really sent to the repo's synthetic gateway (no model) | `/Users/user/projects/hrns/eval/evidence/codex-openai-settings-20261116/requests.json` and sibling `codex-*/requests.json` |
| DOC | Official docs and cookbook | URLs inline (developers.openai.com/codex/* redirects to learn.chatgpt.com/docs/*) |

Caveats. CAP is Codex linux-arm64 0.167.1 launched by `eval/frontend_memory.py:23-24,224-239` with code mode off, web search off, ten features disabled (apps, plugins, multi_agent, hooks, goals, view_image and others), `--ask-for-approval never --sandbox danger-full-access` and a modified catalog. It shows the direct-mode wire shapes exactly (they match SRC byte for byte where I rebuilt them) but is smaller than a default session. DOC pages were read through a fetch summarizer; I rely on them only where SRC agrees unless marked. I did not run `codex debug prompt-input` (it starts a full thread and the configured MCP servers).

Reusable extracts (temporary files): `/private/tmp/claude-501/-Users-tamurayoshiya-projects-hrns/5a6d0785-36e4-4253-834c-932e5070b615/scratchpad/codex/artifacts/` holds `codex-direct-core-tools.json` (exact JSON of exec_command, write_stdin, apply_patch), `apply_patch.lark`, `permissions-on_request.md`, `compact-prompt.md`, `base-instructions-gpt-6.1-sol.txt`, `base-instructions-gpt-5.5.txt`, `base-instructions-gpt-5.6.txt`, `fallback-base-prompt.md`.

## 1. Tools, shapes and sizes (Q1)

### 1.1 Inventory in 0.169.0

| Tool | Wire shape | Description sent | Parameters (* required) | Default state | Source |
|---|---|---|---|---|---|
| exec_command | function | "Runs a command in a PTY, returning output or a session ID for ongoing interaction." | cmd*, workdir, tty, yield_time_ms (default 10000, range 250-30000), max_output_tokens (default 10000), shell, login (default true), sandbox_permissions (use_default / require_escalated), justification, prefix_rule[] | on | SRC `core/src/tools/handlers/shell_spec.rs:22-108,225-271` |
| write_stdin | function | "Writes characters to an existing unified exec session and returns recent output." | session_id*, chars (empty = poll), yield_time_ms, max_output_tokens | on | `shell_spec.rs:110-152` |
| apply_patch | custom (freeform), Lark grammar | "The `apply_patch` tool can be used to edit files. This is a FREEFORM tool, so do not wrap the patch in JSON." | raw text: `*** Begin Patch`, `*** Add File:` / `*** Delete File:` / `*** Update File:` (+ `*** Move to:`), `@@` context, `+`/`-`/space lines, `*** End Patch` | on for every catalog model; absent for unknown models | `handlers/apply_patch_spec.rs:9-28`, `core/assets/tools/apply_patch.lark` |
| update_plan | function | "Updates the task plan. ... At most one step can be in_progress at a time." | explanation, plan*[{step*, status*}] | OFF unless `tools.update_plan.enabled` | `handlers/plan_spec.rs:7-58`, `core/src/config/mod.rs:2832-2838` |
| view_image | function | "View a local image file from the filesystem when visual inspection is needed..." | path* (detail only without unified image budget) | on (`features.view_image`) | `handlers/view_image_spec.rs:16-52` |
| web_search | hosted Responses tool `{type: web_search, external_web_access, ...}` | none | none | mode `cached` by default, `--search` = live; not emitted for Responses-Lite models | `tools/hosted_spec.rs:14-50`, `spec_plan.rs:724-758`, `config/mod.rs:4022-4023` |
| request_user_input | function | "...This tool is only available in Plan mode." | questions[{id, header, question, options[]}] | registered, refuses outside Plan mode | `tools/src/tool_config.rs:6-15` |
| request_user_input_async, clock.curr_time, clock.sleep | functions | non-blocking question; time | - | only for models that list them in the catalog | `spec_plan.rs:1371-1457` |
| multi-agent v1 (spawn_agent, send_input, resume_agent, wait_agent, close_agent) or v2 namespace | namespace | - | - | v1 deferred behind tool_search when the model supports it | `spec_plan.rs:1502-1650` |
| MCP | one namespace per server (`mcp__<server>`) + list_mcp_resources, list_mcp_resource_templates, read_mcp_resource | - | - | deferred behind `tool_search` for capable models | `spec_plan.rs:238-312,1322-1338`; ledger capture in `codex-common-ledger-20261113/requests.json` |
| exec / wait (code mode) | custom (JS source, optional `// @exec:` pragma) / function (cell_id*, yield_time_ms, max_tokens, terminate) | 3,082-char usage text + nested tool declarations | - | catalog-selected | `code-mode-protocol/src/description.rs:24-48,290-411` |

Gone in 0.169.0: `shell`, `shell_command`, `local_shell` (now aliases of unified exec, `protocol/src/openai_models.rs:330-335`), function-form apply_patch (enum has one variant, `:338-340`), the known-safe command list (only `is_dangerous_command.rs` remains).

### 1.2 Two delivery modes

- Direct tools: gpt-5.5 in the catalog and every unknown model. Tools go in top-level `tools`, `parallel_tool_calls: true`; exec_command, write_stdin and view_image are marked parallel-safe.
- Code-mode-only: 11 of 12 bundled models including the default gpt-6.1-sol (`core/src/tools/mod.rs:67-90`). The model sees `exec` and `wait`, writes JavaScript such as `await Promise.all([tools.exec_command({...}), ...])`, and the nested tools are documented as TypeScript declarations inside the exec description. With Responses-Lite the tool list is an `additional_tools` developer item and API-level parallel calls are off (snapshot `core/tests/suite/snapshots/all__suite__scenarios__astra_settings_release_check_tool_shapes.snap:11-33`). It needs the 70 MB code-mode host.

For a model-agnostic minimal harness only the direct shapes are relevant.

### 1.3 Sizes

| Item | Size | Basis |
|---|---|---|
| exec_command / write_stdin / apply_patch | 1,564 / 784 / 846 chars | CAP `[0].body.tools` |
| Core coding surface (those three) | 3,194 chars, about 0.8k tokens | CAP |
| request_user_input / request_user_input_async / clock | 1,355 / 1,499 / 705 | CAP |
| multi_agent_v1 namespace (spawn_agent alone 5,976) | 9,287 | CAP |
| Whole tool list of the reduced capture (7 entries, 12 callable) | 16,048 chars, about 4.0k tokens | CAP |
| update_plan / view_image (when present) | 733 / 371 | rebuilt from SRC |
| Code-mode exec description for 7 core nested tools | about 10,157 chars, about 2.5k tokens | reconstruction |
| Base instructions | gpt-6.1-sol 21,769; gpt-6-astra 21,420; gpt-6-sol 18,992; gpt-6-luna 18,037; gpt-5.6 17,730; gpt-5.5 21,459 chars (about 4.3k-5.4k tokens) | CAT |
| Extra developer context in the capture | skills 1,949 + permissions 362 + collaboration mode 920 = 3,231 | CAP `[0].body.input[1]` |
| Permission text in the default interactive setup | 281 + 3,661 bytes | SRC `prompts/templates/permissions/` |
| environment_context | 339 | CAP |
| Static prefix of the reduced capture | 37,655 chars, about 9.4k tokens | CAP |

Tokens are chars/4, the estimator Codex itself uses (`utils/string/src/truncate.rs:6`).

Reading: Codex is not light. Even the reduced capture has a static prefix larger than hrns's (about 4.1k tokens of tools plus a 7 KB prompt), and Codex was the most expensive product in the repo's pilot (handoff line 71). What is small is the coding core, and what makes the large prefix affordable is caching (section 5).

## 2. Base-instruction directives (Q2)

Section sizes of the current default prompt (gpt-6.1-sol, 21,769 chars): When to ask the user for permission 2,135; Autonomy and persistence 1,736; Rules for getting work done 2,642; Working with the user + commentary 3,970; Final answer 2,325; Personality + writing + technical communication 4,346; skills/apps/plugins 4,446. The first three (6,513 chars, about 1.6k tokens) carry the execution behaviour. In gpt-5.5, 7,109 of 21,459 chars are frontend design guidance and the autonomy section is only 855 chars.

Keep going
- "persist until the user's intended goal is complete" (gpt-6.1-sol)
- "Do not stop at acknowledging capability ..., proposing a plan, or offering to continue." (gpt-6.1-sol)
- "Do not stop at analysis or half-finished fixes." and "If you hit a blocker, you try to work through it yourself before handing the problem back." (gpt-5.5)
- "Only terminate your turn when you are sure that the problem is solved." (fallback prompt.md)

When to ask
- "You don't need user permission for reversible tasks, read-only actions, reviews or fixes" (gpt-6.1-sol)
- "complete the work that is already authorized ... before asking the user for permission as a final step" (gpt-6.1-sol)
- "The user gets very frustrated when you stop and ask for confirmation or permission" followed by a duty to say why and where the requirement came from (gpt-6.1-sol)
- Unclear scope: "progress towards the user's goal with the information available and then ask ... while continuing independent work" (gpt-6.1-sol)
- Default mode: request_user_input "only for optional questions" and "Never use the `request_user_input` tool for permission requests" (catalog collaboration_modes.default)
- gpt-5.6 uses a request-type switch (answer / diagnose / change / monitor) and says a "do not stop" instruction "does not broaden the set of authorized actions".

Validation
- "Run tests appropriate to the change and complete required checks. Once those pass, broaden or repeat testing only when new changes, failures, or unresolved concerns justify it" (gpt-6.1-sol)
- "Do not write tests for reversible, low-impact changes or that mirror the implementation." (gpt-6.1-sol)
- "start as specific as possible to the code you changed" and, under never, "proactively run tests, lint and do whatever you need" (fallback)
- "If you weren't able to do something, for example run tests, you tell the user." (gpt-5.5)

Guard rails that do not ask
- "NEVER revert existing changes you did not make unless explicitly requested" (gpt-5.5)
- "Never use destructive commands like `git reset --hard` ... unless the user has clearly asked" (gpt-5.5, gpt-5.6)
- "Do not introduce unsolicited warnings, disclaimers, approval flows, or safety/compliance checklists due to hypothetical risk." (gpt-6.1-sol)

Final answer
- "The final answer must always be fully self-contained"; "Lead with the outcome"; report "what changed, why, how it was tested, and any material risks or limitations" (gpt-6.1-sol)
- File references as `[app.py](/abs/path/app.py:12)`; gpt-5.5 prefers "one or two short paragraphs plus an optional verification line" and no answer over 50-70 lines.
- "Compaction does not end the task." (gpt-6.1-sol)

The cookbook guide adds: start from the standard prompt, remove prompting for upfront plans, preambles and status updates because it can make the model stop early, and "Bias to action" (https://developers.openai.com/cookbook/examples/gpt-5/codex_prompting_guide).

## 3. Approvals, sandbox, rules (Q3)

### 3.1 Settings

| Approval value | Status in 0.169.0 | Behaviour |
|---|---|---|
| on-request | default; `-a on-request` | sandbox-contained commands run unprompted; the model asks through an escalation request |
| never | `-a never`; forced default of `codex exec` | never prompts; failures return to the model; escalation requests are refused; rm -f style commands forbidden |
| granular | config only: `approval_policy = { granular = { sandbox_approval, rules, skill_approval, request_permissions, mcp_elicitations } }` | per category: prompt or auto-reject |
| untrusted | retired as a setting (config error); the internal UnlessTrusted is applied to projects marked `trust_level = "untrusted"` | every command prompts unless an allow rule matches |
| on-failure | gone; parsed as an alias of on-request | - |

(`protocol/src/protocol.rs:1181-1222`, `utils/cli/src/approval_mode_cli_arg.rs:9-16`, `core/src/config/mod.rs:3979-3996`.)

Sandbox modes read-only / workspace-write / danger-full-access (`-s`) are now built-in permission profiles `:read-only`, `:workspace`, `:danger-full-access`; `--add-dir` and `[sandbox_workspace_write]` (writable_roots, network_access, exclude_tmpdir_env_var, exclude_slash_tmp) extend them. The `/permissions` picker offers three presets: Read Only (on-request + :read-only), Default (on-request + :workspace), Full Access (never + :danger-full-access) (`utils/approval-presets/src/lib.rs:28-61`). `approvals_reviewer = "auto_review"` (`--approve-for-me`) sends approval requests to a reviewer model instead of the user.

Defaults: trusted or undecided project gives on-request; a trust decision gives `:workspace`, no decision gives `:read-only` (`core/src/config/permissions.rs:72-84`). DOC calls the result the "Auto" preset, `--sandbox workspace-write --ask-for-approval on-request`. The local config sets neither key and marks 75 projects trusted, so this machine runs that default.

### 3.2 What the workspace sandbox allows

Read: the whole filesystem. Write: project roots, /tmp, $TMPDIR, extra writable roots; `.git`, `.agents`, `.codex`, `.aws` stay read-only. Network: off. (`protocol/src/permissions.rs:43-54,804-848`.) Environment: all variables inherited, login shell by default, plus NO_COLOR=1, TERM=dumb, PAGER=cat, GIT_PAGER=cat, GH_PAGER=cat, CODEX_CI=1 (`protocol/src/config_types.rs:261-266`, `core/src/unified_exec/process_manager.rs:90-101`). So the boundary is on writes and network, not on reads or on the user's tooling.

### 3.3 When a prompt happens

| Situation | on-request + workspace (interactive default) | never (exec default) |
|---|---|---|
| Command that stays inside the sandbox | runs, no prompt | runs, no prompt |
| Command blocked by the sandbox (network, write elsewhere, write to .git) | failure text returned to the model, no automatic retry; the model re-issues it with `sandbox_permissions: "require_escalated"` and a `justification`, which produces one prompt | failure returned; an escalation request is refused with "you cannot ask for escalated permissions..." |
| Command matching an `allow` prefix rule | runs outside the sandbox, no prompt | same |
| Command matching a `prompt` rule | prompt | refused |
| Command matching a `forbidden` rule | refused with the rule's justification | refused |
| `rm` with a force flag (also via sudo, env, trap, sh -c) | prompt, even in full access | refused: "rm -f style commands are not permitted. Use a safer approach" |
| apply_patch inside writable roots | applied | applied |
| apply_patch outside writable roots | prompt | refused |

(`core/src/exec_policy.rs:865-950,492-510`; `core/src/tools/orchestrator.rs:446-470`; `core/src/tools/handlers/unified_exec/preparation.rs:273-282`; `shell-command/src/command_safety/is_dangerous_command.rs:132-212`; `core/src/safety.rs:67-126`.)

### 3.4 The escalation request

It is ordinary tool arguments, not a chat question: `sandbox_permissions: "require_escalated"`, `justification` ("User-facing approval question"), optional `prefix_rule` such as `["npm","run","dev"]`. The 3,661-byte on-request text tells the model when to use it and adds "do not message the user before requesting approval for the command". The user can approve once, approve and save the prefix rule, approve for the session, deny with a message that goes back to the model, or abort (`protocol/src/protocol.rs:4551-4586`). Behind feature flags that are off: `with_additional_permissions` (network or specific paths, still sandboxed) and a `request_permissions` tool.

### 3.5 Rules

Starlark `prefix_rule(pattern=[...], decision="allow"|"prompt"|"forbidden", justification=..., match=[...], not_match=[...])` in `rules/*.rules` of each config layer; strictest match wins; compound shell commands joined by `&&`, `||`, `;`, `|` are split and each segment is evaluated, while redirections, substitutions and globs prevent matching. "Always allow" writes to `~/.codex/rules/default.rules` (this machine has 11 such rules). Shells, interpreters and bare `git` cannot be saved as prefixes (`core/src/exec_policy.rs:64-140`).

### 3.6 OS mechanisms

macOS: `/usr/bin/sandbox-exec -p <policy>` with a deny-default Seatbelt policy. Linux: a helper using bubblewrap (read-only bind of /, bind of writable roots, protected subpaths re-bound read-only, user and PID namespaces, network namespace when network is off) plus seccomp and no-new-privileges; bundled bwrap fallback; Landlock only as a deprecated legacy path. Denial is inferred from a non-zero exit plus keywords such as "operation not permitted" or "read-only file system" (`sandboxing/src/denial.rs:13-71`).

### 3.7 Why it feels like "asks only when truly necessary"

1. Almost everything a coding task needs (read anything, build, test, edit in the workspace) is inside the sandbox and never prompts.
2. Commands behave as in the user's terminal because the environment is real, so there are few spurious failures to ask about.
3. The only general ask path is model-initiated, carries a reason, and can be remembered as a rule.
4. There is exactly one built-in danger heuristic.
5. The blocking question tool does not exist in Default mode and the prompt tells the model that asking frustrates the user.
6. There is no per-tool confirmation layer anywhere.

## 4. Model and reasoning effort (Q4)

- Catalog per model: prompt, tool mode, shell type, apply_patch type, truncation policy, context window, supported efforts and default effort, default summary and verbosity (`protocol/src/openai_models.rs:428-560`). Effort values: none, minimal, low, medium, high, xhigh, max, ultra, persistent or any model-defined string (`:74-105`). Catalog examples: gpt-6.1-sol low/medium/high/xhigh/max/ultra with default low; gpt-6-luna up to max with default medium; gpt-5.5 up to xhigh with default medium. Ultra is described as "Maximum reasoning with automatic task delegation".
- Selection: `/model` ("choose what model and reasoning effort to use", model first, then effort); `-m/--model`; `-c model_reasoning_effort="high"`; config keys `model`, `model_reasoning_effort`, `plan_mode_reasoning_effort`, `model_reasoning_summary` (auto, concise, detailed, none), `model_verbosity`, `service_tier`; `--profile <name>` layers `$CODEX_HOME/<name>.config.toml`; legacy `[profiles.<name>]`.
- Per-turn: `turn/start` accepts model, effort, summary, approval_policy, approvals_reviewer, sandbox, cwd, output_schema "for this turn and subsequent turns" (`app-server-protocol/src/protocol/v2/turn.rs:181-290`). For models that support it an effort change is sent as a `configuration_update` item instead of rewriting the prefix.
- Persistence: the picker writes `model` and `model_reasoning_effort` to config.toml (`core/src/config/edit.rs:822-828`); a session-only selection also exists. Locally: model gpt-6-sol, effort medium.
- Reasoning summaries: all 12 bundled models default to none; `hide_agent_reasoning` and `show_raw_agent_reasoning` control display.
- Providers: the only wire API is Responses (`model_providers.<id>.wire_api = "responses"`); unknown models get generic metadata.

## 5. Context management (Q5)

| Mechanism | Detail | Source |
|---|---|---|
| Tool output limit | 10,000 tokens per output for every catalog model (bytes/10,000 for unknown models); middle truncation with a header giving original token count and total lines; exec_command and write_stdin let the model choose a smaller max_output_tokens; `tool_output_token_limit` overrides | CAT; `utils/output-truncation/src/lib.rs:21-52`; `models-manager/src/model_info.rs:32-44,127` |
| Command result envelope | Chunk ID, Wall time, exit code, Original token count, Output | capture `codex-linux-tools-v2-20261113/requests.json` |
| Auto-compaction | at min(limit, 90% of window), hard stop at 95%; summary prompt of 426 bytes plus recent user messages up to 20,000 tokens; `/compact`, `compact_prompt`, `model_auto_compact_token_limit` | `protocol/src/openai_models.rs:579-590`; `core/src/compact.rs:64,716-727` |
| Reasoning across tool calls | `store: false` with `include: ["reasoning.encrypted_content"]`; reasoning items are kept in history and replayed; for non-OpenAI providers encrypted content is stripped from everything except reasoning and compaction items | `core/src/client.rs:1232-1258,1302` |
| Cache key | `prompt_cache_key` = session id; the prefix (base instructions, tools, context messages) is never rewritten, changes are appended as new developer messages; over WebSocket only the new items are sent with previous_response_id | `core/src/client.rs:712-733,2373-2392`; CAP requests 0-2 grow 4, 6, 8 items |
| AGENTS.md | global file plus root-to-cwd chain, AGENTS.override.md first, 32 KiB budget, skipped for untrusted projects, sent as a user message | `core/src/agents_md.rs:1-18,65`; `config/src/config_toml.rs:76` |
| Resume | JSONL rollouts under `$CODEX_HOME/sessions`, `codex resume [id | --last]`, `codex fork`, `codex exec resume`, `--ephemeral` | `rollout/src/rollout_file_name.rs:67` |
| Non-interactive | `codex exec --json`: thread.started, turn.started, item.*, turn.completed with usage {input_tokens, cached_input_tokens, cache_write_input_tokens, output_tokens, reasoning_output_tokens}; `-o` last message; `--output-schema`; approval never | `exec/src/exec_events.rs:11-73`; `exec/src/lib.rs:630-632` |

DOC's example run reports 24,763 input tokens of which 24,448 were cached, which is how the large prefix stays cheap.

## 6. Ten properties to replicate, and what to skip (Q6)

Ordered by expected effect on "does the whole job, rarely asks".

1. Real environment inside a write-and-network sandbox. Whole-disk read, the user's environment and login shell, writes limited to workspace and temp, network off. Minimal form: one OS-sandbox profile with exactly these four properties for the interactive agent.
2. Escalation on demand as the only confirmation point. A tool argument (escalate + reason) that the harness routes to a decision hook; decisions can be saved as command-prefix rules; one narrow danger heuristic. Minimal form: the hook is where an opt-in plugin lives; without a plugin a static policy answers (refuse with a message, or full access).
3. Completion is the final message. No finish tool, no step cap, every tool or sandbox error is returned to the model as text, transport retries are automatic.
4. A tiny general tool surface. One shell tool taking a command string, one patch tool, optional stdin/poll; one-sentence descriptions and one-line parameter notes; everything else deferred or opt-in. 3,194 chars in Codex.
5. A short principle prompt. Persistence, when to ask, working rules, validation in proportion, truthful self-contained final report. About 1.6k tokens of Codex's prompt does this; no tool recipes.
6. Non-blocking commands. Yield after about 10 s with a handle, poll or write later, cap on live processes, pager and colour disabled.
7. A fixed output budget. 10k tokens, head and tail kept, counts reported, model may request less.
8. Cache-stable, append-only context with reasoning replay. Frozen prefix, updates appended, session cache key, cached tokens reported separately.
9. Per-model profile and explicit effort. A small table per model family (prompt variant, edit-tool shape, effort levels and default, window, output budget), a picker, flags, per-turn override, persisted choice.
10. Continuity. Auto-compaction that keeps user messages and tells the model the task continues; hierarchical project instructions with a generous budget; resume by session id.

Heavy parts a minimal harness can skip or offer as plugins

| Codex part | Cost indicator | Suggested treatment |
|---|---|---|
| Code mode (JS exec/wait, V8 host) | 70 MB extra binary; 3,082-char usage text | skip |
| Multi-agent tools | 9,287 chars for five tools in the capture | plugin |
| Auto-review (guardian) | policy prompts of 8-10K chars and extra model calls | plugin |
| Goals continuation | 6,444-byte prompt per continuation | plugin (hrns already has a goal module) |
| Apps, connectors, plugin marketplace, skills catalog, tool_search | 4,446 chars of prompt plus a skills list (1,949 chars with four system skills) | plugin |
| update_plan, request_user_input, clock/sleep, view_image, web search, image generation | 0.4-1.5K chars each | opt-in tools |
| Permission profiles with globs and denied reads, managed network proxy, Windows sandbox | large code areas | skip; keep three fixed profiles |
| Hooks engine (14 events, 4 handler types) | - | map to existing Lua hooks |
| App server, daemon, remote control, WebSocket transport and prewarm, cloud tasks, realtime voice, memories, token-budget notes/history tools | - | skip |
| Personality, visualization and frontend-design prompt sections | 4-7K chars | skip or per-project instructions |

## 7. Contrast noticed in hrns (short look, outside my scope, to be confirmed)

| Codex | hrns as read |
|---|---|
| Real env, full read, write/network sandbox | `env_clear`, temporary HOME, read allow-list (`src/task_sandbox.rs:90-190`) |
| Model may request escalation with a reason | "never network/sandbox escalation" (`lua/tools.lua:37-38`); sandbox_note tells the model not to work around denials (`lua/tools.lua:1424-1441`) |
| `cmd` string, 82-char description | `argv` array with a long description full of procedures (`lua/tools.lua:1405-1444`) |
| Context-anchored patch envelope | exact unified-diff editor (`lua/patch.lua:1`) |
| Final message ends the turn | completion API and finish gates; the handoff records correct artifacts rejected by them (handoff lines 61, 179) |
| Confirmation only at the sandbox boundary | `recipes/approval_gate.lua` denies every write, edit and command until approved |
| 32 KiB project instructions | apparently 8,192 bytes total (`lua/project.lua:27-49`) |
| Yield and poll | blocking exec with a hard timeout, long sleeps rejected (`lua/tools.lua:1447-1452`) |

Also note that the repository has never measured normal Codex: its Codex runs used a restricted common-MCP profile, which scored 6/10, the same as hrns (handoff lines 141, 177).