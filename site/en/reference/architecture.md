# Architecture

The hrns executable contains a Rust host and Lua 5.4. Rust owns workspace access, permissions and resource limits. Lua defines the tools shown to the model and what happens after each response. This lets you add tools or change workflow policy in Lua. [Extending hrns with Lua](/extend/lua)

## How an instruction runs

1. hrns opens the selected workspace and session and resolves the preset, permissions and configuration. Ordinary sessions store conversation and run records under the workspace's `.hrns/` directory.
2. The runtime loads embedded Lua, the selected modules and any explicitly supplied plugins. Run `hrns --list-tools` to inspect the available tools.
3. Lua assembles a request from the conversation and tool definitions. Rust checks the remaining budget and calls the model using the selected connection.
4. When the model requests a tool, Lua checks the arguments and passes file or command operations to the host. The result becomes part of the conversation for the next request.
5. The caller receives the answer or the reason the run stopped. Inspect the diff or test output to verify what changed. [Headless runs](/guide/headless)

## Parents and workers

Full can start an inference broker when using a saved connection. Children request inference through the broker. The parent manages credentials and budgets and can narrow each child's workspace and permissions. For coding work split across directories, see [subagents](/guide/subagents). For batches of jobs that run the same worker, see [hrns fan](/ops/fan).

## Finding the implementation

| Location | What it covers |
| --- | --- |
| `src/main.rs`, `src/config.rs` | Startup, configuration validation and permissions |
| `src/runtime.rs`, `src/runtime/` | Module loading and host functions available to Lua |
| `lua/core.lua`, `lua/model.lua`, `lua/tools.lua` | Conversation loop, model requests, file and command tools |
| `src/control/`, `src/provider/` | Authentication, brokering, inference and telemetry |
| `src/workspace/`, `src/storage/` | Workspace files and session records |
| `src/terminal/`, `src/web/`, `src/daemon/`, `src/fan/` | Full interfaces, queue processing and worker distribution |
| `recipes/`, `examples/` | Plugins and example configurations you can load explicitly |

[hrns source code](https://github.com/qmu/hrns)
