# Native common-tool MCP

The Python MCP service, its external Lua bridge and dedicated Python test module
have been removed. Use the Full binary:

```sh
cargo build --release --locked --features full --bin hrns
target/release/hrns mcp --root /task/workspace
```

See [native MCP](../docs/native-mcp.md) for protocol, tool/authority bounds,
read-only mode, explicit isolated execution and private audit. Model/decision calls
are disabled before Lua plugin initialization; no Python or credential store is
needed by the server. It never replays failed calls or asks for mandatory approval.

Current OpenCode/Codex probe configurations and the development runner launch this
native command. The host-boundary evaluator is a protocol **client** of that native
server; it does not implement tools. OpenCode 2.1.1 completes a registered real-model
read/write/verify task via native HTTP and MCP (4 requests / 4,416 tokens). This is
not a Codex conversation, coding quality or comparative-performance result.

Frozen historical conditions remain at their original Git revisions. The removed
Python source is available at `7226079`; historical evidence is unchanged. Remaining
Python HTTP/gateway/executor services, Codex-specific native requests and recovery
requirements are still incomplete. See [migration inventory](../docs/history/native-product-migration.md).
