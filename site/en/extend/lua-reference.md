# Lua API reference

This reference covers the functions used by ordinary plugins in API version 1. Use the `hrns` table to register tools and hooks and the `host` table to invoke Rust operations. For a complete plugin you can run locally, see the [Lua API guide](./lua-guide).

## Runtime and load order

The embedded Lua runtime includes base functions and the `table`, `string`, `math`, `utf8` and `coroutine` libraries. It has no `io`, `os`, `require`, `load`, `loadfile` or `dofile`. The host enforces `lua_memory_bytes` and `lua_instructions`. Ordinary plugins share the same VM.

The built-in `core`, `model` and `tools` load first, together with the selected extensions. Minimum defaults to no extra modules. Standard and Full normally select `compaction`, with `standard` also selected for modes such as read-only use. After resource-level `boost`, hrns loads the selected `--policy`, verified locked plugins and then each explicit `--plugin` file, in that order. Repeated `--plugin` options follow their order on the command line. Full applies `--flow` after the plugins.

## Registration and schemas

| API | Behaviour |
| --- | --- |
| `hrns.api_version` | Currently the integer 1. |
| `hrns.config` | Configuration loaded at startup. Editing the Lua table cannot enlarge host limits. |
| `hrns.tool(spec)` | Registers a unique name, description, object parameter schema and `run(args, ctx)`. Return a string or JSON-encodable value to the model. |
| `hrns.command(spec)` | Registers `name`, `description` and `prompt` for use as `/name` in the Full terminal UI. |
| `hrns.command_catalog()` | Returns commands sorted by name. |
| `hrns.schemas(allowed)` | Returns visible model-facing schemas sorted by name. The optional allowlist is keyed by name. |
| `hrns.catalog()` | Applies catalogue hooks for the list displayed by `--list-tools`. |
| `hrns.object(properties, required)` | Builds an object schema with additional properties allowed. The validator checks required keys, declared types, enums, numeric ranges, byte-length limits and array items and maximum length. |
| `hrns.array(t)` | Marks a table as a JSON array. Use `hrns.array({})` for an empty array. |
| `hrns.encode(v) / hrns.decode(text)` | Convert between Lua values and JSON text. |

## Hooks

Register callbacks with `hrns.on(name, fn)`. Callbacks for the same name run in registration order.

| API | Behaviour |
| --- | --- |
| `before_tool(call, state)` | Inspect `call.name`, `arguments`, `session` and `depth`. Return `true` or `nil` to continue, or `false` or a reason of up to 4096 bytes to deny. A callback error denies the call. |
| `before_request(request, state)` | Runs during request preparation. It can run again after compaction, so avoid repeating side effects. |
| `request_ready(request, state)` | Observes the prepared request before transport. In ordinary core sessions a matching cache marker can be carried on a request-only message copy. A transport retry reuses that request. |
| `after_response(state, response)` | Runs after receiving a response. |
| `on_length(state, response)` | Return `true` to request a retry when output was cut off by the length limit. |
| `before_finish(state, text)` | Return an instruction to append to history and continue. A run permits at most two such deferrals. |
| `before_save(state)` | Runs before session state is saved. |

## Events

Calling `hrns.emit(state, event)` records an event and calls observers registered for `event.type` as `fn(event, state)`. Follow `run_start`, `turn_start`, `assistant`, `tool_start`, `tool_end` and `done` to trace a run. Match tool calls to results by `call_id` and inspect `is_error`. For commands, also inspect the exit status in the result.

## Files and commands

| API | Behaviour |
| --- | --- |
| `host.read(path)` | Reads a UTF-8 file within the invocation’s access and `file_bytes` limits. |
| `host.read_page(path, offset, limit)` | Reads from a zero-based byte offset. Returns `content`, `next_byte_offset`, `file_bytes` and `eof` among other fields. Limit is capped at `min(65536, tool_output_bytes - 128)`. |
| `host.read_lines(path, first, last, allocation)` | Reads numbered lines starting at line 1. Returns numbered `content` and a `next_line` continuation. |
| `host.search_file(path, query, limit, case_sensitive)` | Searches a single file for literal text. Returns `matches`, `truncated` and `bytes_read`. |
| `host.files(path)` | Lists files recursively and returns `paths` and `truncated`. |
| `host.write(path, text, expected, options)` | Writes text. In Full, optional `expected` checks the previous SHA-256 before writing. Pass `{scope="workspace"}` to restrict the destination. |
| `host.exec(argv, options)` | Executes an argument vector. Pass a timeout in seconds or `{timeout_secs=…, access=…}`. Access cannot exceed the parent’s. Inspect `exit_code`, `stdout`, `stderr`, `timed_out` and `truncated`. |
| `host.authority()` | Reports the effective `access`, `write` and `exec` settings. |
| `host.environment()` | Returns the external execution environment’s description, or `nil` for local operation. |
| `host.ask(request)` | Accepts `command`, `reason` and `allow_session`. Returns `once`, `session`, `deny` or, when interaction is unavailable, `unavailable`. |

## State, budgets and result sizes

| API | Behaviour |
| --- | --- |
| `host.load(key) / host.save(key, value)` | Read and write JSON in the workspace’s private store. Choose keys distinct from session names. |
| `host.budget_status()` | Reports budget fields such as `requests_remaining` and `token_threshold_remaining` without making a model call. |
| `host.complete(request)` | Calls the model with `messages`, optional tools and request options. Inspect the response or reported provider error. |
| `host.check() / host.sleep(ms)` | Check cancellation or wait up to 20 seconds per call. |
| `hrns.preview(path, max_bytes)` | Returns a UTF-8 preview of up to 4096 bytes from the start, or `{unavailable=true}` if unreadable. |
| `hrns.utf8_prefix(text, limit) / hrns.truncate(text, limit)` | The first returns an exact prefix ending at a character boundary. The second marks truncation. |
| `hrns.fit(build, limit, low, high)` | For a monotonic JSON size, returns the largest fitting `n` and `build(n)`, or `nil` if even the minimum exceeds the limit. |

## Session state

The `ctx.state` in `run(args, ctx)` and the `state` passed to hooks represent the same session. The `id` is its name, `messages` contains conversation history, and `depth` is the nesting depth. Give plugin-specific fields distinct names and store JSON-encodable values. Functions and cyclic references cannot be saved.

To retain data across sessions, give `host.save` a key distinct from the session name and `memory`. Keys accept 1–80 ASCII letters, digits, hyphens and underscores. A regular value can occupy up to 2 MiB of JSON. The temporary store for a child task disappears when the child exits.

```lua
hrns.on("tool_end", function(event, state)
  if event.name == "word_count" and not event.is_error then
    state.word_count_calls = (state.word_count_calls or 0) + 1
  end
end)
```

## Edition- and module-specific functions

Host functions depend on the build and invocation. Lua APIs also depend on the selected modules. Check for the function before calling it.

| API | Behaviour |
| --- | --- |
| `host.text_sha256(text) / host.file_receipt(path, allow_missing)` | Standard and Full hash up to 512 KiB of text or return `{path,bytes,sha256}` for a file. With `allow_missing=true`, an absent file returns `{path,missing=true}`. |
| `host.lua_syntax(path)` | In Standard and Full, validates syntax without executing the Lua file. Returns `{path,bytes,sha256,syntax="valid"}` on success and raises on invalid syntax. |
| `host.create_new(path, text, options)` | In Full, creates a file and fails if the path already exists. |
| `hrns.register_tool_router(spec)` | Select `+tool_routing` in a Standard or Full parent, then register 1–128 distinct existing tools in `targets`. Use `tool_lookup` to inspect a schema and `tool_call` to invoke one tool. Existing allowances, hooks and host limits apply. |
| `hrns.resources` | Full’s `resources` module. Inspect parent grants with `ceilings()`. Use `set(options, reason)` for later requests or `once(options)` for the next request’s model, output limit or reasoning effort. |
| `hrns.decide(spec) / hrns.clef(state, questions, model)` | Full’s `decide` module. Give `decide` a question and 2–16 options. It returns the chosen ID and a record, with `fallback` or `nil` for an invalid reply. The separate `clef` function requires a parent-granted decision model. |
| `hrns.flow.define(def) / hrns.flow.load(def)` | Full’s `flow` module defines a starting state, per-state tools and effort, and transition conditions. A flow may contain up to 32 states and 64 transitions. |

## Registries and runtime values

| API | Behaviour |
| --- | --- |
| `hrns.tools`, `hrns.hooks`, `hrns.commands` | Look up tool definitions, callback lists by event and terminal commands by name. Register entries with `hrns.tool`, `hrns.on` and `hrns.command`. |
| `host.config`, `host.profile` | The Lua configuration table (shared with `hrns.config`) and request profile. |
| `host.root`, `host.workspace_root`, `host.os`, `host.session` | The absolute workspace path (both names), operating system and session name. |
| `host.task_mode`, `host.extensions` | The flag indicates child-task mode. In Standard/Full builds, `extensions` lists the selected modules. |
| `hrns.policy` | Resolved behavior settings such as `iteration_yield` and `pace_context`. These profile rows are read-only. |
| `host.policy` | Read-only profile rows. The same rows are available through both policy views in managed live modules. |
| `host.preset`, `host.coding_agent` | Deprecated compatibility fields for external Lua plugins. Use the behavior-specific rows in `hrns.policy`. |
| `host.allow_exec`, `host.read_only`, `host.external_exec` | Check command permission, read-only mode and whether a stdio or socket executor is configured. |
| `host.delegate_exec_available`, `host.process_children_available` | Indicate whether an executor route can be granted to a child and whether local process children are permitted. |
| `host.remote_targets`, `host.harness_revision` | Configured SSH target names and the revision identifier for the loaded Lua. |
| `host.has_secret_broker`, `host.exec_image` | In Full, inspect broker availability and the configured tool container image. An absent image is `nil`. |
| `host.scratch_recovery`, `host.ssh_recovery`, `host.execution_recovery`, `host.secret_recovery` | Recovery records for the corresponding operations, available when Full finds such records at startup. |

## Output and command helpers

| API | Behaviour |
| --- | --- |
| `hrns.fit_pair(build, limit, first, second)` | Each range is `{low, high}`. With the first count at its minimum, grow the second count, then grow the first. Returns `a, b, build(a,b)`, or `nil` if the minimum pair does not fit. |
| `hrns.argv_name(argv)` | Returns the basename of the first argument, or `nil` if there is no executable string. |
| `hrns.shell_script(argv)` | Extracts the script from argument 3 of a `sh`, `bash` or `zsh` invocation with `-c`. |
| `hrns.exec_argv(args)` | Normalizes `argv` or core’s `command` for inspection. It splits simple shell words only. It is unsuitable for parsing arbitrary shell syntax. |
| `hrns.utf8_suffix(text, limit)` | Returns up to `limit` trailing bytes starting on a character boundary. |
| `host.json_encode(value)`, `host.json_decode(text)`, `host.array(t)` | Host implementations of `hrns.encode`, `hrns.decode` and `hrns.array`. |

## Replaceable loop functions

Declare `-- hrns-plugin: policy` when changing loop behaviour. Save the original function in a local variable and call it from your wrapper to keep its validation and state handling.

| API | Behaviour |
| --- | --- |
| `hrns.run(prompt)`, `hrns.resume()` | Run a new instruction in the current session or resume a saved task. |
| `hrns.agent(state, allowed, max_turns, token_limit)` | Runs the model/tool loop with the indicated tool allowlist and budgets. |
| `hrns.execute(call, state, allowed, request_finish)` | Checks visibility, permissions, arguments and hooks before running one tool call. Returns `text, is_error`. |
| `hrns.model(state, request, recover_context, allowed, summary_request)` | Prepares a request, checks its budget and calls the model with supported transient retries and context recovery. |
| `hrns.project_instructions()`, `hrns.system_prompt(project, context)` | Core reads `AGENTS.md` and builds the initial prompt with workspace context and active module instructions. The `project` module changes how instruction files are collected. |
| `hrns.new_state(id, system, project)`, `hrns.load_state()`, `hrns.save(state)` | Create, load or save state. Saving calls the registered `before_save` hooks. |
| `hrns.refresh_project_instructions(state)`, `hrns.append_history_note(request, state, content)` | The first refreshes an eligible parent’s generated prompt from the saved project instructions when the Lua revision or workspace context changes. The second appends a system note to history and includes it in the request being prepared. |
| `hrns.compact(state, target_limit, options)`, `hrns.compact_session()` | Require `compaction`. The first summarizes history towards the target size. The second requests explicit compaction of the saved session. |
| `hrns.memory_context()`, `hrns.skill_context()`, `hrns.orientation()` | With `memory`, format durable notes as prompt text. With `standard`, the latter two functions list skill definition paths and build a short workspace file listing. |

## Child tasks, artifacts and extension validation

| API | Behaviour |
| --- | --- |
| `host.task_outcome(outcome)` | Selects a child task outcome. Rust validates its shape and checks consistency with recorded actions. |
| `host.delegate(envelope, scope, deployment)`, `hrns.delegate(...)` | Runs one child task and returns its result. Available with a positive `max_subagents` and without parent stdio mode. The optional scope and deployment arguments require Full. |
| `host.run_children(tasks)` | Check `host.process_children_available`, then pass a `dir`, `objective`, `max_requests` and `max_total_tokens` for each existing, non-overlapping subdirectory. The host validates the entire batch before starting children and collecting their results. |
| `host.artifact_read(id, offset, limit)` | Reads a bounded page of a parent-supplied artifact. Available to children using the artifact stdio route. |
| `host.try_extension(path, budgets, fixture)` | Tries up to 64 KiB of Lua source at one to four output budgets of 512–65536 bytes each. Optional fixture entries provide `path` and `content`. Inspect load status and tool results for each budget. |
| `host.check_candidate(path)`, `host.candidate_status()`, `host.candidate_source(id)` | Available with `--candidate-validator`. Check a candidate, inspect remaining attempts and validated entries, or retrieve the exact source accepted in this process. Activation is a separate operation. |
| `host.event(session, event)`, `host.token_budget_refused()`, `host.decide(request)` | Record an event, check for token-budget refusal or call the separate decision-model route. Use `hrns.emit` to notify observers and `hrns.clef` for typed decision questions. A child’s `host.event` does not write a journal. |

## Full operations and model controls

| API | Behaviour |
| --- | --- |
| `host.find_paths(path, query)` | Find paths by part of their name under a directory. Check `paths`, `truncated` and `listing_truncated`. |
| `host.approval_code()` | Returns 32 hexadecimal characters generated from OS randomness, for recipes that need an approval code. |
| `host.workspace_owner(expected)` | Available outside parent stdio mode. Retrieve a workspace lock owner record or compare a previous record. The status is `current_owner`, `previous_owner_absent`, `foreign_workspace` or `unavailable`. |
| `host.inspect_artifacts(image, inputs, argv, seconds)` | Runs an inspection command with parent-approved inputs through the configured container route. Available when the execution journal is active, with image and inputs checked at execution time. |
| `host.check_tool(schema)` | Checks a runtime tool definition against its deployed inventory when one exists. Normally called by `hrns.execute`. |
| `hrns.resources.ceilings()`, `get()`, `budget()`, `set(options, reason)`, `once(options)`, `reset()` | Methods of `hrns.resources`. Inspect ceilings, current values and budgets. Set a persistent change or a one-request override. Reset clears both. |
| `hrns.decide(spec)` | Pass `question` and `options={{id="a",text="…"},…}`. Optional fields include `evidence` and the granted `model`, `effort` and `max_output_tokens`. Set `feedback_bytes` (1–2048) to require an ID and a bounded explanation. |
| `hrns.clef(state, questions, model)` | Asks a model granted in `elastic.decision.models`. Each question ID carries a type (`noul`, `choice` or `score`), instructions and criteria. Returns answers and a call record. |
| `hrns.flow.validate(def)`, `hrns.flow.load(def)`, `hrns.flow.define(def)` | A version 1 definition specifies `start`, `states` and `transitions`. Each transition has one condition from `after_turns`, `used`, `exec_ok`, `exec_failed`, `decision` and `always`. The loader validates and applies a Lua table or JSON text. |

The parent configuration governs runtime authority and budgets. For child permissions, command access and external connections, see [Subagents](../guide/subagents), [Security](../guide/security) and [Configuration](../reference/config).
