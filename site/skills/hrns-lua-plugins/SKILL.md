---
name: hrns-lua-plugins
description: "Use when writing, reviewing or testing an hrns Lua plugin that registers tools, adds hooks or replaces loop functions."
---

# Extend hrns with Lua

For a local plugin, load the trusted file with `--plugin ./plugin.lua`.
Use `--extensions +NAME` for a bundled module. An unsigned module list replaces the defaults.

## Define the plugin

1. Put `-- hrns-plugin: adds` on its own line within the first eight lines for new tools or hooks.
   Use `-- hrns-plugin: policy` for replacements. When wrapping a loop function, save and call the original to retain its checks.
2. Check `assert(hrns.api_version == 1)`. The embedded runtime lacks `io`, `os` and `require`.
   Use `host.read(path)` for files and pass an argument array to `host.exec(argv, options)`.
3. Register a unique `name`, a `description`, `parameters` and `run(args, ctx)` with `hrns.tool`.
   `hrns.object(properties, required)` accepts extra keys. Pass only the fields you need to host operations.
4. Return a string or JSON-encodable value. Use `hrns.array({})` for an empty JSON array.
   Hooks share `ctx.state` with tools. Give saved fields distinct names and keep them JSON-encodable.
5. In `hrns.on("before_tool", fn)`, return `true` or `nil` to allow, `false` or a short reason to deny.
   Plugins share a VM and can call the host directly. Enforce access limits at invocation.
6. Keep `before_request` safe to repeat. It can run again after compaction.

## Check the tool offline

7. Inspect registration with `hrns --plugin ./plugin.lua --list-tools`. Adapt the Lua API guide's fixture
   to call the tool, then run `hrns --plugin ./plugin.lua --fixture ./fixture.json --json -p "Test the tool"`.
8. Match `tool_end` by `call_id` and check `is_error` and the returned value. For commands, inspect
   `exit_code`, `timed_out` and `truncated`. The fixture supplies the final assistant reply.

## Look up details in hrns Docs MCP

Use `list_collections` for schemas and `search_content` with `query` set to `hrns.object`, `before_tool` or `host.exec`.
Call `get_article` with `{"collection":"docs","path":"/en/extend/lua-guide"}` for the worked tool and fixture.
Other English paths for the same collection include

- `/en/extend/lua-reference` for hook signatures, host limits and edition-specific APIs
- `/en/extend/lua` for module selection and example plugins
- `/en/extend/plugins` for installation, verification and rollback
