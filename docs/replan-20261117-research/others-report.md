# Pi 1.3.0, OpenCode 2.2.6 and Claude Code 2.1.326 as installed: design comparison for the hrns re-plan

Path shorthand used below:
- `PI` = `/Users/user/.pi/agent/install/releases/1.3.0/node_modules/@earendil-works/pi-coding-agent`
- `PIAI` = `/Users/user/.pi/agent/install/releases/1.3.0/node_modules/@earendil-works/pi-ai`
- `PICORE` = `/Users/user/.pi/agent/install/releases/1.3.0/node_modules/@earendil-works/pi-agent-core`
- `PILOT` = `/Users/user/projects/hrns/eval/evidence/four-client-coding-pilot-20261114`
- `OCBIN` = `/Users/user/.opencode/bin/opencode` (readable embedded source strings)

## 0. Method and limits

- No model request was sent. Pi's prompt and schemas were produced in memory by importing the installed package's own `buildSystemPrompt` and `createCodingToolDefinitions`.
- Wire numbers come from requests already retained in the repo. That pilot used the same Pi package and the same OpenCode version as installed (`PILOT/plan.json:7-8`), model gpt-6-luna at low effort.
- Pi ran there with `--no-extensions --no-mcp --no-skills --no-prompt-templates` plus a 15-line adapter extension that swaps the bash backend (`PILOT/00-intervals-pi/launch.json`; `/Users/user/projects/hrns/eval/sustained_goal/pi_native/extension.ts:1-15`). OpenCode ran as `opencode run --agent build --format json` with `question` and `external_directory` denied by the eval config (`/Users/user/projects/hrns/eval/native_reference.py:39-42`).
- Claude Code: help output and official docs only. Its default prompt and tool-definition sizes are unpublished and were not measured.
- A hook rejected scratch-file writes outside the repository, so nothing was written to disk except one empty scratch directory created earlier.

## 1. Side-by-side table

| Aspect | Pi 1.3.0 | OpenCode 2.2.6 | Claude Code 2.1.326 | hrns (reference) |
|---|---|---|---|---|
| Default tools sent | 4: `read`, `bash`, `edit`, `write` (`PI/dist/core/tools/index.js:73-80`). Opt-in: `powershell`, `grep`, `find`, `ls`, `codemode`, `tool_search` (`PI/docs/cli.md:140-156`) | 11 on the wire for a GPT model in `run`: `read`, `glob`, `grep`, `patch`, `shell`, `webfetch`, `websearch`, `skill`, `subagent`, `execute`, `experimental_image_generate`. Docs list 14 (adds `edit`, `write`, `question`); `patch` is GPT-only, other models get `edit` + `write` | Official table has 46 rows, 45 current. Many conditional or deferred (`Glob`/`Grep` absent by default on macOS/Linux; MCP definitions deferred behind `ToolSearch`). Per-request default set unpublished | 26 tools in the Nov 14 pilot |
| Tool definitions per request | 2,964 B on the wire, 518 tokens (2,712 B as `{name, description, parameters}` in the package) | 12,979 B, 2,333 tokens | Not published, not measured | 24,025 B, 4,323 tokens |
| System prompt | 2,565 B / 37 lines on the wire; 2,817 B / 38 lines built here. About 1.4 KB is behavior; 1,436 B is a `<docs>` block of Pi self-documentation paths | 9,941 B / 213 lines on the wire: about 2.9 KB behavior, 7,038 B Code Mode catalog, skills, date, env | "Claude Code's system prompt isn't published"; docs' illustrative session lists 4,200 tokens | 7,040 B |
| First-request input tokens (same task and model) | 1,148 | 4,608 | Not in that pilot | 6,119 |
| Permission model and default | None for tool calls: tools run with the process's OS permissions. Only gate is project trust for loading project-local resources (`defaultProjectTrust: "ask"`) | Ordered rules `{action, resource, effect}`, last match wins, no match asks. Default: allow everything, ask on reading `*.env` | Six modes (default/Manual, acceptEdits, plan, auto, dontAsk, bypassPermissions) plus allow/ask/deny rules evaluated deny, ask, allow. Interactive default is `auto` (classifier) since v2.1.283 | Authority bounds in the host; `before_tool` hook can deny |
| Headless when approval is needed | Nothing to approve. Trust "ask" means project resources are skipped unless `--approve` | `opencode run` auto-rejects any ask with a warning unless `--auto` (approve once) | `claude -p` starts in Manual: calls needing approval are denied unless a rule, hook or callback allows them | n/a |
| Model selection | `--model <pattern or provider/id>[:thinking]`, `--provider`, `--models`, `--list-models`, `/model`, Ctrl+L, Ctrl+P cycle, Ctrl+S save. 42 provider catalogs plus `models.json` endpoints | `--model provider/model#variant`, config `model`, `/models`, per-agent model | `/model`, `--model`, `ANTHROPIC_MODEL`, settings `model`; aliases such as `fable`, `opus`, `sonnet`, `haiku`, `opusplan` | `--model NAME` (`help.txt:50`) |
| Effort selection | Seven levels off to max: `--thinking`, `:level` suffix, `/thinking`, Shift+Tab, Ctrl+S; default medium; per-model clamp | Variants (`#low`, `#high`, custom ids) generated from model capability metadata or config | `--effort`, `/effort` slider, `/model` arrows, env var, settings; per-model defaults; `ultrathink` keyword | Only through `--config` (`docs/tui-operations.md:58`) |
| Extension mechanism | In-process TypeScript extensions (41 events; register tool, command, shortcut, flag, provider, MCP server), skills, prompt templates, themes, packages, SDK, RPC | Plugins (`Plugin.define`), tool and permission hooks, agents, commands, skills, MCP through Code Mode | Hooks, skills, subagents, plugins and mods, MCP, Agent SDK | Lua plugins and hooks |
| Headless usage reporting | `--mode json`: `usage {input, output, cacheRead, cacheWrite, reasoning, totalTokens, cost}` per assistant message; `-p` prints text only | `run --format json`: `step_finish.part.tokens {input, output, reasoning, cache{read, write}}` and `part.cost`; `opencode stats --json` | `-p --output-format json`: `total_cost_usd`, `usage`, `modelUsage`, `num_turns`, `duration_ms`, `permission_denials` | `--json` events |
| Size on disk | 105.49 MiB in 14,919 files plus a Node >= 22.19 runtime (107.28 MiB here) | 221.05 MiB single binary | 336.68 MiB single binary | 8.40 MiB single binary |
| Memory | `--version` 113 MiB RSS; idle RPC process 118-124 MiB RSS | `--version` 81 MiB RSS; session not measured; shared background server by default | `--version` 34 MiB RSS; live sessions observed at 599-901 MiB RSS | `--version` 2.30 MiB RSS |

Evidence for the measured rows: `PILOT/first-input-attribution.json`, the three `native-call-0/request.json` files under `PILOT`, `ls -la` and `/usr/bin/time -l` in this session, and `/Users/user/projects/hrns/eval/evidence/installed-payload-20261113/README.md:9-15`.

Inference, not a causal measurement: the hrns first-request gap to Pi is 4,971 tokens; times hrns's 12 requests that is about 59.7k of the 65,971 input-token difference in that pilot. Fixed per-request overhead, mostly tool definitions, explains roughly nine tenths of the gap.

## 2. Pi in depth

### 2.1 System prompt

Built by `buildSystemPromptSections` (`PI/dist/core/system-prompt.js:68-121`). The order is fixed: a plain preamble, then `<tools>`, `<rules>`, `<docs>`, optional `<addendum>`, `<project_context>`, `<skills>`, `<cwd>`, then extension-defined sections. Each section after the preamble is wrapped in `<name>...</name>`.

| Section | Bytes | Content |
|---|---:|---|
| preamble | 169 | "You are an expert coding assistant operating inside pi, a coding agent harness. You help users by reading files, executing commands, editing code, and writing new files." |
| `<tools>` | 339 | One line per tool, for example "- read: Read file contents", plus one sentence that custom tools may exist |
| `<rules>` | 839 | Ten bullets |
| `<docs>` | 1,436 | Paths to Pi's own README, docs and examples, "read only when the user asks about pi itself" |
| `<cwd>` | 26 | Working directory |
| Total | 2,817 | 38 lines, 371 words (2,565 B / 37 lines on the wire in the pilot) |

The ten rules, in order: use bash for `ls`, `rg`, `find`; use read instead of `cat` or `sed`; `PI_*` environment variables may be inspected; four edit rules (exact match, one call with several `edits[]`, match against the original file, keep `oldText` minimal); use write only for new files or full rewrites; "Be concise in your responses"; "Show file paths clearly when working with files".

Design points that matter for hrns:
- **Rules are generated, not accreted.** Each tool definition carries `promptSnippet` and `promptGuidelines` (`PI/dist/core/tools/read.js:15-18`, `bash.js:32-35`, `edit.js:22-30`, `write.js:12-15`). `buildRules` collects them for the active tools and de-duplicates (`system-prompt.js:31-66`). Only two rules are hard-coded (`system-prompt.js:63-64`).
- **Nothing volatile or cautionary.** No date, OS, git status, approval, commit, plan, todo or verification text.
- **Project instructions are tagged, not merged.** `AGENTS.md` and `CLAUDE.md` go into `<project_context>` as `<project_instructions path="...">` blocks (`system-prompt.js:25-30`).
- **Prompt state is append-only.** The first request persists one system message with sections and tool declarations; later changes are appended as section patches and `toolsAdded`/`toolsRemoved`, so the cached prefix survives (`PI/docs/session-format.md:80-84`; `PI/docs/extensions.md:189`).
- **Replace or append.** `--system-prompt` or `SYSTEM.md` replaces; `--append-system-prompt` or `APPEND_SYSTEM.md` appends (`PI/docs/cli.md:229-232`).

### 2.2 Exact tool schemas

| Tool | Parameters | Description B | Schema B | Total B |
|---|---|---:|---:|---:|
| `read` | `path` (string, required), `offset` (number, 1-indexed), `limit` (number) | 303 | 304 | 653 |
| `bash` | `command` (string, required), `timeout` (number, seconds, "no default timeout") | 248 | 218 | 512 |
| `edit` | `path` (string), `edits` (array of `{oldText, newText}`), both required | 326 | 776 | 1,148 |
| `write` | `path` (string), `content` (string), both required | 127 | 225 | 399 |
| Total | | | | 2,712 |

Sources: `PI/dist/core/tools/read.js:10-14,53`; `bash.js:28-31,166`; `edit.js:10-21,85`; `write.js:8-11,25`. All four request `constrainedSampling: {type: "json_schema", strict: "prefer"}`. The provider attributed 518 tokens per request to these four definitions.

Description excerpts: read "Supports text files and images ... output is truncated to 2000 lines or 50KB ... Use offset/limit for large files"; bash "Returns stdout and stderr. Output is truncated to last 2000 lines or 50KB ... full output is saved to a temp file"; edit "Every edits[].oldText must match a unique, non-overlapping region of the original file".

### 2.3 Tool results and truncation

- **Limits:** 2,000 lines or 50 KB, whichever comes first (`PI/dist/core/tools/truncate.js:10-12`).
- **read:** raw file text, no line numbers, no header. Head truncation with `[Showing lines A-B of N. Use offset=K to continue.]`, or `[R more lines in file. Use offset=K to continue.]` when the model's own `limit` stopped early (`read.js:134-165`). Images are attached as image blocks.
- **bash:** combined stdout and stderr. Tail truncation; the full output is written to a temp file and named: `[Showing lines A-B of N. Full output: <path>]` (`bash.js:233-253`). Non-zero exit appends `Command exited with code N` and sets `isError` (`bash.js:295-302`). Timeout gives `Command timed out after N seconds`.
- **edit:** `Successfully replaced N block(s) in <path>.` The diff goes to `details` for the UI only (`edit.js:130-138`).
- **write:** `Successfully wrote to <path>`; parent directories are created (`write.js:44-50`).
- **Errors:** plain text with `isError`: `Tool X not found`, the validation message, or the blocking reason (`PICORE/dist/agent-loop.js:481-538,640-645`).
- **Tolerance:** edit falls back to whitespace-normalized matching and repairs arguments sent as a JSON string, a single object, or legacy `oldText`/`newText` (`edit-diff.js:141-175`; `edit.js:43-73`).

Wire comparison from the pilot's last requests: Pi's read of a 53-byte file returned 53 bytes and its write receipt was 32 bytes; OpenCode's read of the same file returned 98 bytes ("Read file /workspace/src/lib.rs, lines 1-1" plus a `1: ` prefix).

### 2.4 Agent loop

- The run ends when the assistant message contains no tool calls and nothing is queued. There is no finish tool and no step cap (`PICORE/dist/agent-loop.js:154-190`).
- Tool calls in one message run in parallel unless a tool declares `executionMode: "sequential"` (`agent-loop.js:368-369`).
- A message cut off by the output limit has all its tool calls failed rather than executed (`agent-loop.js:160-166`).
- Automatic retry: 3 attempts, 2 s base backoff (`PI/docs/settings.md:128-131`).
- User input during a run is queued as steering (Enter) or follow-up (Alt+Enter) instead of blocking (`PI/docs/usage.md:31-40`).

### 2.5 Compaction

- **Trigger:** `contextTokens > contextWindow - reserveTokens`, default reserve 16,384. Checked after tool results and before a new prompt; one compact-and-retry on provider overflow (`PI/dist/core/compaction/compaction.js:53-57,172-177`; `PI/docs/compaction.md:29-41`).
- **Cut:** walk backwards keeping about 20,000 recent tokens; never cut at a tool result (`compaction.md:45-49,128-136`).
- **Summary:** fixed headings (Goal, Constraints & Preferences, Progress with Done / In Progress / Blocked, Key Decisions, Next Steps, Critical Context) plus `<read-files>` and `<modified-files>` lists; a previous summary is updated rather than rewritten (`compaction.js:379-462`).
- **Input hygiene:** conversation serialized as text, thinking omitted, each tool result truncated to 2,000 characters, output capped at 0.8 x reserve, prompt-cache writes disabled (`compaction/utils.js:82-91`; `compaction.js:512`; `compaction.md:23,276-291`).
- **Extension hook:** `session_before_compact` can cancel or supply the summary (`compaction.md:297-331`).

### 2.6 Extensions: tools, commands, permission gates

- **Shape:** a TypeScript module exporting a factory that receives `ExtensionAPI`, loaded in-process through jiti with full process permissions (`PI/docs/extensions.md:3-5,38`).
- **Tools:** `pi.registerTool({name, label, description, promptSnippet, promptGuidelines, parameters, execute})`. Built-ins can be replaced: the repo's adapter does it in 15 lines with `createBashTool(cwd, {operations})`.
- **Commands and flags:** `registerCommand`, `registerShortcut`, `registerFlag`, `registerProvider`, `registerMcpServer` (`PI/dist/core/extensions/types.d.ts:1229-1402`).
- **Permission gate:** a `tool_call` handler returns `{block: true, reason}` or mutates `event.input`; a throwing handler blocks as a fail-safe (`types.d.ts:1089-1098`; `extensions.md:106,263`). `ctx.hasUI` and `ctx.ui.confirm/select` cover interactive and headless cases.
- **Shipped as examples only:** `permission-gate.ts` is 34 lines, `protected-paths.ts` 30 lines. Plan mode (394 lines), todo (297) and subagent (1,036) are also examples, not core (`PI/README.md:19`).
- **Codex-style approval recipe:** tools carry MCP-style annotations (`readOnlyHint`, `destructiveHint`, `openWorldHint`); the docs show a 10-line handler that "confirms the calls Codex asks approval for" (`extensions.md:167-179`).
- **Exposure:** `direct`, `model-only`, `codemode`, `deferred`, `hidden`. MCP tools default to `codemode`, so they cost no declaration tokens (`extensions.md:153-165`; `PI/docs/mcp.md:189-204`).
- **Skills:** only name, description and path enter the prompt; the body is loaded with `read` (`PI/docs/skills.md:43-45`).

### 2.7 Thinking level

Selection: `--thinking <level>`, `--model sonnet:high`, `--models sonnet:high,haiku:low`, `/thinking`, Shift+Tab cycle, Ctrl+S to save, `defaultThinkingLevel` (default `medium`) and per-model `modelThinkingLevels`. `--thinking` overrides the suffix. Model and thinking changes are recorded in the session (`PI/docs/cli.md:63-74`; `PI/docs/keybindings.md:152-158`; `PI/dist/core/defaults.js:1-10`).

Clamping: each catalog model has a `thinkingLevelMap`. A `null` value marks a level unsupported; `xhigh` and `max` need an explicit entry. An unsupported request moves to the next higher supported level, else lower (`PIAI/dist/models.js:679-710`). Examples: `gpt-5.1` maps `off` to `"none"` and `minimal` to `null`; `claude-opus-4-7` maps `xhigh` and `max`.

| Pi level | Anthropic adaptive models | Anthropic budget models | OpenAI Responses |
|---|---|---|---|
| off | `thinking: {type: "disabled"}` | same | `reasoning.effort` = mapped off value or `"none"` |
| minimal | effort `low` | 1,024 tokens | mapped value or `minimal` |
| low | effort `low` | 2,048 | `low` |
| medium | effort `medium` | 8,192 | `medium` |
| high | effort `high` | 16,384 | `high` |
| xhigh, max | only if mapped | clamp to the high budget | only if mapped |

Sources: `PIAI/dist/api/anthropic-messages.js:732-782,978-1010`; `PIAI/dist/api/simple-options.js:45-53`; `PIAI/dist/api/openai-responses.js:282-301`. OpenAI-compatible chat endpoints use `reasoning_effort` or one of about ten provider-specific formats (`PIAI/dist/api/openai-completions.js:623-723`).

## 3. What makes it "just do the work" or "keep asking"

### Pi: nothing in the way

1. No approval layer. "It does not ask for approval before every tool call" (`PI/docs/security.md:3`); "Pi does not ask before every tool call" (`PI/docs/usage.md:27`).
2. The only prompt is project trust at startup, and headless modes skip instead of asking (`security.md:59-82`).
3. The prompt contains no caution rules, so the model is never told to ask.
4. Natural stop: no completion contract the model can fail.
5. Errors come back as short text and the model self-corrects; edit is forgiving.
6. No step cap, no default bash timeout, automatic retry and overflow recovery.

Switches toward asking: a `tool_call` extension, `--tools read,grep,find,ls` for read-only work, `--no-approve`.

### OpenCode: permissive default, a few built-in ask surfaces

1. Default policy is allow-all; only `.env` reads ask (docs and `OCBIN`).
2. `opencode run` never waits: an ask is rejected with a visible warning unless `--auto`.
3. The prompt has three short guard paragraphs (528 bytes together): Delegation ("Do not spawn subagents unless ... explicitly ask"), Destructive actions ("if the target or scope is unclear, ask first"), Autonomy ("Do not infer authorization for work beyond the user's request. Assumptions that help you make progress are fine").
4. Ask surfaces that exist by default: the permission prompt (once / always / reject), the `question` tool on the build agent, the plan agent, and a first-use web search consent form.
5. `steps` per agent bounds a run; on the last step tools are removed and the model summarizes.

Switches: `permissions` rules globally or per agent, `policies` for hard denies, `--auto`.

### Claude Code: layered approval

1. Manual mode prompts for Bash (outside a fixed read-only set), edits, WebFetch and WebSearch; edit approvals expire with the session.
2. Rules resolve deny, then ask, then allow; an allow rule cannot override an ask.
3. Protected paths prompt even in acceptEdits and are not covered by allow rules.
4. Critical-path `rm` checks apply in every mode, bypassPermissions included; the documented fallback after a denial is that "you can read the whole command and run it in your shell".
5. Auto mode, the interactive default, routes shell and network actions through a classifier model that blocks whole categories and pauses itself after 3 consecutive or 20 total blocks.
6. `claude -p` starts in Manual: anything needing approval is denied. With `--permission-prompts none` Claude is told nobody can approve and not to retry.
7. Hooks, mods and managed settings stack on top. In this session two plugin hooks blocked a scratch write and a `cd`.
8. `AskUserQuestion` and plan mode add model-initiated stops.

Switches toward doing: `--permission-mode acceptEdits | auto | bypassPermissions`, `--dangerously-skip-permissions`, `permissions.allow`, `--allowedTools`, Shift+Tab, "Yes, and don't ask again".

Observation, not proof: the two products accepted on 9 of 10 trials (Pi and OpenCode) share a natural-stop loop, no approval prompt in headless runs, and a behavior prompt under 3 KB.

## 4. What hrns should copy and avoid

### From Pi

Copy:
- The four-tool default surface and its schema budget (under 3 KB, about 520 tokens).
- Tool-owned prompt rules and a generated prompt of about 1.4 KB.
- Raw-text results, one-line receipts, truncation notices that say what to do next.
- Natural-stop completion.
- The `tool_call` contract: block with a reason, rewrite arguments, fail closed, UI-aware.
- One effort enum with a per-model map and clamping; `model:level` syntax.
- Compaction arithmetic and summarization hygiene.
- Append-only prompt and tool state for cache stability; non-declared exposure for extra tools.
- Skills as name, description and path only.

Avoid:
- The Node runtime and 105 MiB of packages, about 120 MiB idle.
- The 1,436-byte self-documentation block in every request.
- Unbounded bash and no authority bounds; hrns should keep its bounds but report them as short denials.
- In-process extensions with full process rights.
- Provider-identity mimicry for subscription tokens (`PIAI/dist/api/anthropic-messages.js:930-945`).

### From OpenCode

Copy:
- The rule shape `{action, resource, effect}` with last-match-wins, as the format for an opt-in Lua policy plugin.
- Headless semantics: reject an ask with a visible reason unless `--auto`.
- One selector string for model and effort (`provider/model#variant`).
- Per-step usage events with cache and reasoning split out.
- Choosing one edit primitive per model family instead of sending several.
- Two or three compact guard paragraphs in place of many micro-rules.

Avoid:
- 11 tools and 13 KB per request, including image generation, subagent and web tools nobody asked for.
- A 7 KB tool catalog inside the system prompt.
- A background server, SQLite state and a 221 MiB binary.
- Built-in question and consent forms.

### From Claude Code

Copy:
- `--effort` and `/effort` with per-model defaults and "highest supported at or below".
- One final JSON result object with usage, per-model usage, cost, turns, durations and denials.
- Denials reported as data, with "do not retry" semantics.
- A bare mode that sends only what the caller supplied (repo evidence shows 168 bytes of system text and 7 supplied tools in such a run: `/Users/user/projects/hrns/eval/evidence/claude-linux-headers-20261113/requests.json`).
- The bash output policy of separate inline ceilings for success and failure.

Avoid:
- Built-in permission modes, protected paths and removal heuristics as core features.
- A classifier model in the loop.
- Deny-by-default headless runs.
- 45 built-in tools, a 337 MiB binary, 0.6-0.9 GiB per session.