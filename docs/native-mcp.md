# Native tool-only stdio MCP

Full provides a Rust stdio MCP server over the existing common Lua tools:

```sh
cargo build --release --locked --features full --bin hrns
target/release/hrns mcp --root /project
```

The command bypasses TUI, headless inference setup and the automatic broker. Model
and decision calls are disabled in Rust **before operator plugins initialize**.
No credential store or model connection is needed. The product process uses Rust
and embedded Lua; Python is only an optional test/evaluation driver.

The server exports the existing `read`, `list`, `search`, `write`, `edit`,
`result_read` schemas when available. `--read-only` narrows this set. This dedicated
common-tool interface preserves the old bridge's explicit command boundary:
`--allow-exec` requires `--config /operator/tools.json` with either a private
`executor_socket` outside the workspace or an explicit `--exec-image` selected from
the configured Docker image catalog. Docker catalog configuration alone cannot
authorize command execution or a host-command fallback. Ordinary Full's default
full access/auto approve behavior is unchanged, and no confirmation dialog is added.

Native Docker execution needs no Python executor service:

```sh
hrns mcp --root /project --config /operator/tools.json \
  --allow-exec --exec-image sha256:YOUR_INSTALLED_IMAGE_DIGEST
```

The config contains `docker.program` (an absolute trusted Docker executable outside
the workspace) and `docker.images` (allowed immutable image IDs). The selected image
must already be installed. Image selection cannot be combined with an external
executor socket or read-only mode. A Docker failure never falls back to host exec.
The existing native executor disables networking, uses a read-only container root,
masks `/workspace/.hrns`, and limits CPU, memory, processes, output and time. The
workspace remains writable; total workspace byte/inode quotas remain unfinished.
An ownership journal permits restart cleanup of this executor's containers;
interrupted command outcomes remain unknown and commands are never replayed.
The evaluation OpenCode configuration helper can select this route with its
`exec_image` argument. The actual pinned OpenCode client has completed a synthetic
provider conversation that calls native `exec`, creates a file inside Docker and
receives its stdout; the native ownership journal confirms container removal.
This is an additional transport/executor integration, not an actual-model run or
migration of all historical evaluation runners.

The public OpenCode development runner now uses this route by default for its
`docker` backend, including continuation lifetimes. It reconciles leftover native
ownership intents at shutdown without issuing a task command. Explicit
For the macOS client sandbox, the runner uses Full's native Unix executor service
outside the sandbox and grants the client its socket. `docker-external` retains
the old external service for historical conditions. Injected recovery tasks
remain unsupported on the native socket route because it lacks that evaluation
checkpoint.
Native direct execution retains 512 MiB; the native socket and old external
service use 128 MiB with separate evaluator profile labels. Their measurements
are not interchangeable.

The running MCP executable must live outside the writable workspace, retaining
the old common-tool trust boundary. Ordinary Full TUI/headless startup is unchanged.

Optional `--tool-plugin FILE` selects one bounded trusted plugin outside the
workspace. The optional config also lives outside it (each at most 16 KiB).
Inference sockets/routes, secret broker policy and competing stdio channels are
rejected in tool-server configuration. The common tool catalog stays fixed; an
operator plugin does not expose arbitrary additional tool names through MCP.
`--audit-log FILE` creates a private, new file outside the workspace containing
only bounded lifecycle and fixed method names, never arguments/results.

Each operation constructs a fresh bounded tool runtime and releases its workspace
lock afterward. Lua supplies the normal tool schemas, argument validation, execution
and result encoding. Reads/writes retain the existing confined filesystem rules;
configured executor replies must confirm cleanup. The MCP adapter never replays a
failed tool call. A local scoped runtime is not an OS sandbox; command isolation
belongs to the explicitly configured executor.

The stdio protocol uses one JSON-RPC message per newline, at most 1 MiB including
the newline, strict unique-key JSON and at most 10,000 distinct request IDs.
Initialize/initialized negotiation precedes tool operations. Notifications never
execute a tool; repeated IDs do not execute again. This de-duplication is in memory,
not durable exactly-once execution across server restarts. Oversized or incomplete
frames are not executed. SIGTERM/SIGINT stop idle input polling and request normal
native tool cancellation; an in-flight external side effect can remain unknown.

Protocol versions retained from the existing bridge are 2025-11-25, 2025-06-18,
2025-03-26 and 2024-11-05. This is a tool server, not a general MCP resource/prompt
service, remote transport or claim of compatibility with newer SDK versions.

Offline tests start the actual binary with empty PATH/private HOME and no model
credentials, exercise tool read/write and confined errors, duplicate/notification
handling, input framing, private audit and idle shutdown. A plugin verifies both
model APIs are denied during initialization, and an independent Unix executor
fixture checks exact request routing without executing a host command.
Three additional Docker controls cover explicit image authority/failure, real
command execution with private-state masking and persistent workspace output, and
SIGKILL/restart cleanup without command replay. Real-container cases require an
explicit installed test image; they make no model or coding-quality claim.
OpenCode 2.1.1 completes both a synthetic-provider tool-result conversation and a
registered real-model native HTTP/MCP read/write/verify task (4 requests, 4,416
tokens, 19.585 seconds). The old Python MCP service, its test module and external
Lua bridge have been deleted; current callers use the native Full command. Frozen
historical experiments require their original Git revision. Codex client verification,
HTTP/Codex recovery compatibility and the remaining Python gateway/executor removal
are separate work. This is transport integration, not coding-quality parity.

## 2026-11-11 client checkpoint

OpenCode v2.2.6 completed a synthetic native MCP write/result conversation with two provider requests. Its actual
request bodies passed the unchanged opencode-mcp-v2 gateway policy and reached expected empty-auth rejection.
An initial agent-only configuration also offered a native skill tool; the gateway correctly refused it before auth.
The current evaluation adapter explicitly creates a native session with the parent-selected MCP-only permissions,
verifies their retention and reuses that session in the CLI. It stops if permission binding fails, without fallback.
This narrows the client catalog rather than widening the gateway. Frozen older evaluation adapters/results remain
unchanged. This checkpoint does not demonstrate authenticated inference, Docker, Codex or other client support.
All failures and final controls are in `eval/evidence/compatibility-20261111/`.

## Local absolute file paths

The built-in `read`, `write` and `edit` tools accept an absolute path beneath the
server's canonical local workspace root as an alias for the same relative path.
The adapter converts that prefix only after the original input-size check and
before the common Rust/Lua operation. It does not canonicalize client paths or
follow client-provided symlinks. Component boundaries, parent traversal and `.hrns`
are checked; the existing no-follow confined operations, read-only mode, schemas
and output/file/command limits still apply. Other tool arguments are unchanged.

For example, a server rooted at `/workspace` accepts `/workspace/src/main.rs` as
`src/main.rs`, but refuses `/workspace-other/file`, `/workspace/../file` and private
state. Only the canonical declared root is accepted; other symlink spellings of
the root are not new aliases. Missing files still fail normally.

When `environment_command` is configured, the adapter leaves path handling to the
selected remote environment; it never maps a local-root path into remote authority
or falls back to local files. Use relative paths on that track. No model or auth
access is introduced. Historical benchmark path refusals remain unchanged.

## Using other MCP servers (client)

A root run started with `--access full --extensions +mcp_servers` starts the servers declared in
Codex's `~/.codex/config.toml` (`[mcp_servers.NAME]` with command, args and env), `~/.hrns/mcp.json` (every workspace) and the workspace's `.mcp.json` (the workspace's entry wins on the same
name), in the same shape Claude Code reads:

```json
{"mcpServers": {"files": {"command": "some-mcp-server", "args": ["--flag"], "env": {"KEY": "value"}}}}
```

`${NAME}` and `${NAME:-default}` in `env` and `headers` values are read from hrns's environment, so a token can
stay out of the file; the command, its arguments and the URL are used as written. An unset name without a
default leaves that server out. Plain `http://` is accepted only when the host is exactly `localhost` or a
loopback address. `"disabled": true` (or Codex's `enabled = false`) keeps an entry without starting it. An optional `"timeout_secs"` (1 to 3600, default 300) bounds one tool call. An optional `"tools": ["name", ...]` in a server's entry keeps only those tools, so a server with many
long-described tools does not enlarge every request. Each retained server tool is offered as `mcp__SERVER__TOOL`, with a source label in its description. hrns escapes server text before displaying it or sending it to the model. MCP tool results keep their source label in the first preview and on every saved `result_read` page. hrns omits tools with unsafe schema keys or values, or schemas beyond 16 levels, 1,024 nodes or 16 KiB. A stdio server inherits only PATH, HOME, USER, LOGNAME, SHELL, LANG, LC_ALL, LC_CTYPE, TMPDIR, TEMP, TMP
and the XDG config, data and cache directories; give anything else, including credentials, explicitly in the
entry's `env`. The command is resolved with that `PATH`, and the values take part in the connection digest. A server is an
ordinary program run with the user's authority, which is why both the extension
and `--access full` are required; a child run never starts them. A server that cannot start or list its
tools is reported on standard error (`hrns: MCP server not used: NAME: reason`) and left out. Stdio servers
and Streamable HTTP servers (`{"type":"http","url":"https://...","headers":{...}}`; plain http only on this
machine) are supported, at most 8 servers and 64 tools each; the session id a server returns is sent back,
and answers may be JSON or an event stream. Images a tool returns are kept in private state and shown to the model on routes whose tool results can
carry images (otherwise the result says an image was returned); other non-text results are shown as a
placeholder.

A server's prompts become slash commands `/mcp__SERVER__PROMPT` in the TUI and the Web (as in Claude Code).
The words after the command fill the prompt's arguments in order, the last argument taking the rest, and the
prompt's text is sent as the request.

When every declared server started, their tool list is kept in `.hrns/mcp-tools.json` with a digest of the
declarations. While the declarations are unchanged, later runs list the kept tools and start the servers only
when a tool is first called, so a turn that uses none of them does not wait for them. A changed declaration
(or a server that failed) starts them again at the beginning of the run. A call that fails while the kept list is
in use (for example a tool the server no longer has) drops the list, so the next run lists the tools again.

## Resources

With the extension on, the model gets two more tools: `mcp_resources` lists what the servers offer (optionally
one server) and `mcp_read_resource` reads one by its server and uri. Text comes back as text; binary contents
are named, not sent. As in Claude Code, `@SERVER:URI` in a request (for example `@docs:file:///guide.md`) reads
that resource first and adds its text after the request in `<mcp-resource>` (up to 5, 100 KB each).

## MCP Apps (SEP-1865)

hrns advertises the `io.modelcontextprotocol/ui` extension. A tool whose `_meta.ui.resourceUri` names a
`ui://` resource of type `text/html;profile=mcp-app` has a view: after the call, hrns reads the resource and
keeps the view (HTML, the tool's input and result) in `.hrns/mcp-app-<id>.json`, and the model is told the hrns Web shows it. The Web mounts the view from the app ID stored on the tool event:

- In an iframe at `/mcp-app?id=…`, served by hrns with the view's own CSP (only the https origins its
  `_meta.ui.csp` declares) and `sandbox allow-scripts allow-forms`, so it has an opaque origin. The address
  carries no capability: the view cannot reach the hrns API.
- It speaks JSON-RPC over `postMessage`: `ui/initialize`, then `ui/notifications/tool-input` and
  `tool-result`; `size-changed`, `ui/open-link` (http(s) only), `ui/message` (put into the composer, not
  sent), `ping`. Its `tools/call` and `resources/read` go to the server that provided the view, only for
  tools whose `_meta.ui.visibility` includes `"app"`, and only when the Web runs with `--access full` and
  `+mcp_servers`. A tool whose visibility lacks `"model"` is not offered to the model.
- `ui/request-display-mode` switches between inline and fullscreen; fullscreen has a close button, after
  which the view hears `host-context-changed` with `displayMode: "inline"`. `ui/update-model-context` is
  sent with the next ordinary request, inside `<mcp-app-context>` and marked as the views' report, not the
  user's words.
- Leaving the page sends each view `ui/resource-teardown`. hrns sends no `tool-input-partial` (tool
  arguments are not streamed to it). Redrawing the conversation reloads a view,
  which then gets its input and result again.

The TUI does not draw views; the result's text is shown as usual.

## Signing in to remote servers (OAuth)

`hrns mcp login NAME [--root DIR] [--no-browser]` signs in to a declared `"type": "http"` server that needs
it (the MCP authorization spec): it reads the server's protected resource metadata (from its 401
`WWW-Authenticate` or the well-known path), then its authorization server's metadata, registers hrns as a
public client (or uses `oauth.client_id` / `oauth.client_secret` from the entry), and signs in in the browser
with an authorization code and PKCE (S256), the callback on `127.0.0.1`. `oauth.scope` overrides the scopes.
The tokens are kept in `~/.hrns/mcp-oauth/` (0600), added as `Authorization: Bearer` to that server's
requests unless the entry sets its own Authorization header, refreshed when they expire, and never given to
the model or tools. `hrns mcp logout NAME` forgets them. A server that answers 401 is reported with the
login command.

## Serving over HTTP with OAuth (server)

`hrns mcp --root DIR [--read-only] --http 127.0.0.1:PORT` serves the same confined tools over Streamable
HTTP at `/mcp` (one `Mcp-Session-Id` per initialize, JSON answers) and is its own OAuth authorization
server: protected resource metadata, authorization server metadata, dynamic client registration (public
clients, loopback `http` redirects only), the authorization code with PKCE S256 (one use, 60 seconds), and
bearer tokens for an hour with rotating refresh tokens. Every `/mcp` request needs a valid token; otherwise
401 with `resource_metadata`. The consent page (許可 / 拒否) needs the sign-in code that the server prints on
stderr when it starts, refuses a form posted from another origin, and gives up after five wrong codes.
Clients, codes and tokens are kept in memory only, so a restart signs everyone out. Loopback addresses only.
Another hrns uses it with `{"type":"http","url":"http://127.0.0.1:PORT/mcp"}` and `hrns mcp login NAME`.

## What servers may ask

hrns advertises `roots`. While a server works it may ask:

- `roots/list` (the workspace) and `ping`.
- `elicitation/create`: in the TUI or Web the person is asked (the same prompt as command approvals) when
  the request needs no typed fields (a confirmation) or gives a URL; yes accepts with empty content, no
  declines. A request with required fields, or a run with no person (`-p`, children, services), is declined.
- `sampling/createMessage`: only with a person in the TUI or Web, asked each time with the request shown.
  On yes a separate hrns run answers it on the same connection (model, config, base url), in an empty
  workspace, read-only, without commands or MCP servers, so it never has more authority than the run that
  called the tool. Without a person it is refused.
- `notifications/tools/list_changed` drops the kept tool list.

A call that is stopped or runs out of time (`timeout_secs`) sends the server `notifications/cancelled` with the
request id, so it can stop working on it.

Tool calls carry a `progressToken`; `notifications/progress` from the server is shown on stderr (the TUI's
worker output).
