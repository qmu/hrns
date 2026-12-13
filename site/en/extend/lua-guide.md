# Lua API guide

This guide builds a tool that counts whitespace-separated words in a text file. Register its model-facing definition with `hrns`, and use the Rust-provided `host` table to read the file.

## Write the tool

Save the code as `word_count.lua`. The path is required. If the read fails, the caller receives a tool error.

```lua
-- hrns-plugin: adds
assert(hrns.api_version == 1)

hrns.tool {
  name = "word_count",
  description = "Count whitespace-separated words in a text file.",
  parameters = hrns.object({
    path = { type = "string", maxLength = 4096 },
  }, { "path" }),
  run = function(args)
    local text = host.read(args.path)
    local count = 0
    for _ in text:gmatch("%S+") do count = count + 1 end
    return { path = args.path, words = count }
  end,
}
```

The schema checks required fields and the types of declared properties. Additional keys are accepted, so pass only the values your tool needs to a command or host operation. The optional second argument to `run(args, ctx)` includes `ctx.state`. JSON-encodable values added there can be saved with the session.

## Try it without a model

Put the plugin and the following `fixture.json` in a scratch directory. The first scripted reply calls the tool. The second ends the run.

```json
[
  {"role":"assistant","content":null,"tool_calls":[
    {"id":"c1","type":"function","function":{"name":"word_count","arguments":"{\"path\":\"sample.txt\"}"}}
  ]},
  {"role":"assistant","content":"Done."}
]
```

```sh
printf 'red green blue\n' > sample.txt
hrns --root . --plugin ./word_count.lua --list-tools
hrns --root . --plugin ./word_count.lua --fixture ./fixture.json --json -p "Count the words"
```

Inspect the `tool_end` event and check that the result contains a word count of 3. The final “Done.” comes from the fixture. The tool event contains the result of running your code.

## Add a hook and a command

Append the following to the plugin to record each completed call. In the Full terminal UI, entering `/count_words` sends the registered prompt.

```lua
hrns.on("tool_end", function(event, state)
  if event.name == "word_count" then
    hrns.emit(state, { type = "word_count_observed", call_id = event.call_id })
  end
end)

hrns.command {
  name = "count_words",
  description = "Count the words in sample.txt.",
  prompt = "Use word_count on sample.txt and report the count.",
}
```

To check a tool call before it runs, register `hrns.on("before_tool", fn)`. Return `true` or `nil` from `fn(call, state)` to allow it, or `false` or a short reason to deny it. Other plugins can call the host directly, so use invocation-level access controls for restrictions you need to enforce.

## Declare additions and replacements

Put `-- hrns-plugin: adds` or `-- hrns-plugin: policy` on its own line within the first eight lines. Use `adds` to register new tools or hooks. Use `policy` when replacing existing functions or tools. An undeclared plugin loads with a warning.

For an `adds` plugin, hrns compares the existing direct entries in `host`, `hrns`, `hrns.tools` and `hrns.config` before and after loading. Replacing an entry fails the load. The check is shallow and does not detect every change inside a nested table. For bounded results, budgets and edition-specific functions, see the [Lua API reference](./lua-reference).
