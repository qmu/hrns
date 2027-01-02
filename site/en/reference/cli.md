# Command line

Run `hrns --help` to see the options in your build. In Full, `hrns --root .` starts an interactive terminal session. Use `-p` in a script.

```sh
hrns --root . --session review --read-only -p "Identify the parts of the project affected by this change"
hrns --root . --session review --read-only -p "Which tests cover them?"
```

Using the same workspace and session name adds the second instruction to the first conversation.

## Running and collecting output

| Option | Use |
| --- | --- |
| `--root DIR`, `--session NAME` | Select the workspace and conversation. The defaults are `.` and `main`. |
| `-p`, `--print` | Run once and write the final answer to stdout. Omit the prompt to read it from stdin. |
| `--json` | Emit events and the final result as JSON Lines. |
| `--continue`, `--compact` | Resume saved work without a new instruction, or compact the conversation. |
| `--preset NAME` | Choose a preset included in your binary: minimum, standard or full. In a Full build, ordinary terminal startup selects full and an ordinary `-p` run selects standard. |
| `--fixture FILE` | Run offline with a JSON array of supplied responses. |
| `--rpc`, `--task FILE` | Control a Full session over standard I/O, or execute a bounded task supplied by a parent. |

## Models and permissions

| Option | Use |
| --- | --- |
| `--model NAME`, `--base-url URL` | Set the model ID and the endpoint for a Chat Completions-compatible API. |
| `--effort LEVEL` | Choose a level supported by your connection from `default`, `low`, `medium`, `high`, `xhigh` and `max`. |
| `--connection ID` | Select a saved connection for a Full `-p` run. |
| `--access LEVEL` | Set local command access to `hermetic` (default), `workspace` or `full`. |
| `--no-exec`, `--read-only` | Disable commands. Read-only mode also disables workspace and memory writes. |
| `--config FILE` | Load a [configuration file](/reference/config). |
| `--extensions LIST` | Select bundled modules. Use `+skills` to enable [Agent Skills](../extend/skills) in Standard and Full headless runs. |

## Tools and services

Use `--list-tools` to see what the selected preset, permissions and extensions expose to the model. Add a bundled module with `--extensions +name` or load a trusted Lua file with `--plugin FILE`. A [Lua policy](/extend/ask-when-needed) can require confirmation for specific actions.

For public pages in Full, set the absolute path to a trusted headless Servo shell in your config file, for example `{"servo":{"program":"/usr/local/bin/servo"}}`. Start `hrns --preset full --access full --config FILE --extensions +servo_browse`. A parent with local execution enabled can batch up to 32 navigate, fill, click, wait and snapshot steps per call. Pages connect directly from the host. Never enter credentials.

| Entry point | Use |
| --- | --- |
| `hrns control --help` | Configure authentication and the inference broker in Full. [Connecting a model](/guide/models) |
| `hrns plugin list` | Inspect installed extensions. [Managing plugins](/extend/plugins) |
| `hrns --web --root DIR` | Open a workspace in the browser. [Web UI](/ops/web) |
| `hrns --daemon DIR --root WORKSPACE`, `hrns queue DIR status` | Start a queue parent and inspect jobs. [Queue and daemon](/ops/queue-daemon) |
| `hrns fan`, `hrns fleet-plan FILE` | Distribute jobs or plan child resource allocations from JSON. [hrns fan](/ops/fan) · [Pipelines and deployment](/ops/pipelines) |
| `hrns mcp --root DIR`, `hrns env-serve --root DIR` | Serve file and command operations to an MCP client or to an hrns execution environment, respectively. [MCP server](/ops/mcp) |

## Select a bundle

Use `hrns bundle list` and `hrns bundle show standard --json` to inspect available selections.
Choose either `--bundle` or `--preset`. The request profile stays `core`. Full defaults to the
`web` bundle for Web sessions. Check the terminal status line or the Web status panel.

The list counts headless plugins and shows the edition’s available Lua extension count and
UI separately. Minimum and Standard are headless by default. Full declares `tui`, Web declares
`web`, and both offer Full extensions such as `todo`. Compare `plugins` with `ui_plugins` in
`hrns bundle show web --json` to see steering and eligible skills. `available_plugins` includes
opt-ins. `conditional_plugins` shows when defaults apply, including Web’s automatic `flow`
for a changed workflow.

The list shows active policy modules under `modules`. JSON calls this field `enabled_modules`.
Extend Standard with `"modules":["+compaction.pace_all","-core.iteration_yield"]` to apply
context pacing to tasks and disable iteration yield. Selectors apply from left to right.
Modules cannot grant permissions or remove `tools.task_sleep_limit`.

On a Full build, use `"surfaces":["web"]` or `"surfaces":["tui","web"]` to replace inherited UI
declarations. An empty array clears them. Start Web with `--web` and add `"plugins":["+flow"]`
to use workflows in a custom bundle. Declaring a UI does not start it or grant permissions.

On Standard or Full, save this as `~/.config/hrns/bundles/edge-verify.json`.

```json
{"schema_version":1,"name":"edge-verify","extends":"minimum","plugins":["+compaction","+source_gate","+verify"]}
```

```sh
hrns bundle validate edge-verify
hrns --bundle edge-verify -p "Review the changes"
```

You can also pass a trusted JSON path explicitly or set `HRNS_BUNDLE` or the `bundle` config key.
Explicit bundles override saved UI extensions. Omitted request limits keep the allowances for tasks and selected tools. Bundles cannot disable the child task sleep limit.
The loader never searches the workspace. MCP skills still require separate approval.
