# MCP server

Full's `hrns mcp` exposes workspace file tools to an MCP client over standard input and output. The server runs without model calls or a provider login.

## Register the server with a client

Set the client's server command to `hrns` and its arguments to `mcp --root /path/to/project --read-only`. If the client's PATH does not include hrns, give it the absolute path to the installed executable. The executable must live outside the workspace.

```sh
hrns mcp --root /path/to/project --read-only
```

After initialization, the client can call `tools/list` to get the available tools and their argument schemas. Use `list` and `search` to locate files, `read` to inspect a file, and `result_read` to page through saved tool output. Omit `--read-only` to allow `write` and `edit`.

## Pass file paths

Local `read`, `write` and `edit` accept paths relative to the workspace or absolute paths under its canonical root. For a root of `/project`, both `src/main.rs` and `/project/src/main.rs` refer to the same file. The server rejects parent traversal, access through symlinks and access to private hrns state. Use relative paths for a remote environment configured with `environment_command`.

## Enable command execution and auditing

To enable commands, configure an isolated `executor_socket` in an operator configuration file outside the workspace and pass `--allow-exec`. To use Docker, select an image from the configuration's `docker.images` list with `--exec-image`. Startup fails if execution was requested without a suitable target.

```sh
hrns mcp --root /path/to/project --config /operator/tools.json --allow-exec
```

The `exec` tool accepts a `timeout_secs` up to the configured `command_timeout_secs`. Add `--audit-log /operator/mcp-run.jsonl` to record events and method names. Choose a new file outside the workspace for each audit log.

## Connect an external MCP server

Use `--access full --extensions +mcp_servers` to enable the MCP client. hrns labels text from external servers as untrusted data and escapes markup and terminal controls before displaying it or passing it to the model. Tools with unsafe or oversized argument schemas are omitted from discovery. In hrns Web, a tool with an interactive view opens its MCP App when the tool creates a view.

Long MCP tool results show the server name in the first preview and on every `result_read` page. When a server asks you to open a URL, hrns displays the entire URL and declines the request if the URL cannot fit. Structured context from MCP Apps is limited to 16 levels and 1,024 nodes.
