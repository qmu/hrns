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

On the first model request, hrns sends tool definitions directly when there are at most 10 model-visible tools and their definitions add at most 3,072 bytes. Above either threshold, the model uses `mcp_search` and passes a returned target ID to `mcp_call`. Search accepts keywords, `/regular expressions/`, and an optional server filter. Resource tools appear when a server offers resources.

hrns records the origins shown in each search result when it creates the result. The callable tools on that page become available once the model responds to a request that includes the page. If the session stops before delivery is confirmed, search again after resuming.

Set `mcp_disclosure` in the JSON passed to `--config` to `adaptive` (default), `eager` (send definitions directly), or `deferred` (search before calling). The disclosure budget also applies to eager mode. Start a new session to apply a new mode. A continued session uses the mode and tool definitions established on its first request.

hrns discovers the first eight configured entries plus servers from user and Codex settings, up to 64 in total. With a valid tool catalogue cache, the Full runtime connects to servers as needed. It holds up to 16 connections at a time, or four on hosts with at most 1 GiB of memory. At capacity it closes the least recently used idle connection. Reconnection checks the origin digest that the runtime first resolved. Start a new runtime after changing connection settings or credentials. When an HTTP session expires, the current request fails and the next operation reconnects. A failed tool call is never replayed automatically. Each stdout line and each HTTP JSON or SSE response body has a 4 MiB limit. The client closes the SSE stream once it has received the final answer.

Long MCP tool results show the server name in the first preview and on every `result_read` page. When a server asks you to open a URL, hrns displays the entire URL and declines the request if the URL cannot fit. Structured context from MCP Apps is limited to 16 levels and 1,024 nodes.


An MCP origin consists of the server name and a digest of the connection settings and credentials. After the origin changes, a tool name previously shown to the model cannot be used to call the new connection. The session also records origins whose tool schemas reach the model. To read a resource, type `@SERVER:URI` in the current turn. To fetch a prompt, use `/SERVER:PROMPT` or the command shown in the catalogue. If the session has recorded a different origin, the TUI and Web ask for approval before fetching. Headless runs refuse the fetch in that case.

Messages from a Web MCP App accompany the next ordinary message you send in the same session. Only the text you enter can trigger file references or commands. Prompt recall and `/rewind` return the original text you entered. You can remove individual App attachments from the composer. If a connection change causes the submission to be refused, the draft stays in the composer.

The client records operations in `.hrns/mcp-sessions/<session>/audit.jsonl`. Entries contain the operation, origin, target digest and outcome. If the audit cannot be written, hrns refuses the operation before sending it. Web MCP Apps are bound to the session and origin that produced the view.

Stdio servers configured by the operator inherit a limited set of environment variables for paths, home directories, locale, and temporary directories. Declare other required values in the server’s `env`. When `env.PATH` is set, hrns uses it to locate the executable and resolves relative paths from the server’s working directory. The working directory defaults to the workspace and can be set with `cwd`.

### Approve servers declared by a repository

A repository's `.mcp.json` overrides an entry of the same name in the user or Codex configuration. Before using a workspace entry, inspect its effective configuration and approve its SHA-256 digest.

```sh
hrns approvals show mcp NAME --root /path/to/project
hrns approvals approve mcp NAME --root /path/to/project
hrns approvals list --root /path/to/project
hrns approvals revoke RECORD_ID
```

Without a terminal, pass `--yes SHA256` using the full digest printed by `show`. Approval expires after 30 days by default. Set `--ttl SECONDS` to use a period from 60 seconds to 365 days. A changed binding requires a new approval. Headless discovery skips unapproved servers and prints the command to approve them. A headless request that explicitly names an unapproved server returns `unavailable` immediately. Approval is required before `hrns mcp login` contacts a workspace endpoint. Workspace URLs used for OAuth login must omit the query string. For a server name that starts with a hyphen, put options first and pass `mcp NAME` after `--`.

During discovery, refresh, or explicit use, the TUI and Web show the same summary and full digest as `hrns approvals show` when a workspace binding needs approval. Choose `1` to approve for the session, `2` to save approval, or `3` or Esc to decline. A configuration change invalidates a pending request. Switching sessions or exiting the parent ends session approvals. Open `/approvals` in the TUI or **Approvals** in the Web session menu to see active approvals for the displayed session and persistent approvals for the workspace. With writes enabled, revoke one with `/approvals revoke RECORD_ID` or the revoke button beside its Web entry.

Workspace entries support HTTPS, loopback HTTP, and the running hrns executable with `mcp --root .`. The stdio form accepts `--read-only` and `--no-exec`, uses a fixed PATH, and starts in the exact approved workspace directory. To configure other executables, environment variables or header interpolation, use the operator-managed `~/.hrns/mcp.json` or Codex configuration. Header values and URL queries contribute to the digest and are omitted from the approval display.

Records and the approval audit live in `~/.local/share/hrns/approvals`. hrns protects this directory from its file tools at all access levels. macOS restricted commands deny access. Linux rejects restricted command startup if the writable workspace contains the store. The store trusts the operator and their OS account. Processes running under the same UID with unrestricted filesystem access, including commands at `--access full`, can bypass this boundary.

### Connect several Slack workspaces

Add a separate entry per workspace to `~/.hrns/mcp.json`, using the same Slack MCP endpoint in both entries.

```json
{
  "mcpServers": {
    "slack-work": {"type": "http", "url": "https://mcp.slack.com/mcp"},
    "slack-oss": {"type": "http", "url": "https://mcp.slack.com/mcp"}
  }
}
```

Slack uses a registered Slack app. Enable MCP in the app, register `http://127.0.0.1` as a redirect URL, and set each entry’s `oauth.client_id` and `oauth.client_secret` from the app that serves that workspace. Keep the user config private. [Slack app setup](https://docs.slack.dev/ai/slack-mcp-server/connect-to-harnesses/)

```sh
hrns mcp login slack-work
hrns mcp login slack-oss
```

Choose the matching workspace at each browser sign-in. In the TUI and Web, `/mcp` shows each entry's OAuth state, with an account or workspace label when the server supplies one and `logged in` with a short sign-in ID otherwise. Use `hrns mcp logout slack-work` to sign out of that entry. Signing in again replaces its sign-in and invalidates its previous connection bindings. Each repository's `.mcp.json` has its own sign-ins. Use `--root /path/to/project` to select the repository for login or logout.

`hrns mcp logout NAME` also clears an OAuth sign-in after you disable the entry or add an Authorization header. Logout takes precedence over pending sign-ins for that entry.

Older sign-ins were stored by URL. With one configured entry for the URL, hrns adopts the old sign-in on first use. With multiple entries on that URL, run `hrns mcp login NAME` and explicitly confirm if you want that entry to adopt the old sign-in. Decline to sign in through the browser. An old sign-in can be adopted only once.

### Inspect connections and disclosure

Run `/mcp` or `/mcp status` in the Full TUI, or choose **MCP** in the Web session menu. The view shows server status, model and App-only tool counts, tools loaded and called in the session, and the first request's MCP byte counts and savings against eager disclosure. The first request’s byte counts appear after a model response is confirmed. If the session authorization record is unreadable, the loaded count and exposure state appear as unknown. Opening the view uses saved data and starts no servers.

- Run `/mcp tools [SERVER]` to inspect tool lists, including during a turn. Press Esc to close the view.
- While idle, run `/mcp refresh` or use the Web refresh button to connect to the servers and update the catalogue.
- Use `/mcp mode adaptive|eager|deferred` or the corresponding Web buttons to choose a policy. Adaptive mode discloses tools eagerly when there are at most 10 model tools and their definitions occupy at most 3,072 bytes. Forced eager mode still enforces its safety limits. Changing policy after messages exist starts a fresh session.

With deferred disclosure, the transcript shows `mcp_search` and `mcp_call` activity. Compaction revalidates called tools and retains definitions within its byte allowance. The session keeps its tool bindings and recorded origins.
