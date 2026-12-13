# Lua extensions

To give the model a project-specific operation, define a tool in a Lua file and load it when you start hrns. The binary includes Lua, so plugins need no separate interpreter.

## Load a plugin for one invocation

Save this example as `project_check.lua`. The model can call `project_check` without arguments. The plugin chooses the command and its timeout.

```lua
-- hrns-plugin: adds
assert(hrns.api_version == 1)

hrns.tool {
  name = "project_check",
  description = "Run cargo check using the project's lockfile.",
  parameters = hrns.object({}),
  run = function()
    return host.exec({ "cargo", "check", "--locked" }, 60)
  end,
}
```

```sh
hrns --root . --plugin ./project_check.lua --list-tools
hrns --root . --plugin ./project_check.lua -p "Run project_check"
```

The first command lists the registered tool. The second uses a model. Run it at the root of a Rust project with Cargo and its dependencies available at the selected access level.

## Choose modules and plugins

Choose built-in modules with `--extensions`. For example, `--extensions +patch` in Standard or Full keeps the default modules and adds `apply_patch`. An unsigned list such as `compaction,patch` replaces the entire selection.

Pass your own files with `--plugin FILE`. Repeated options load in order. Ordinary plugins share one Lua environment and can call host file and command operations directly. Review the code and the access level before using a plugin. To reuse a single-file plugin across launches, pin it to a Git commit and content hash. [Plugin management](./plugins)

## Recipes

The repository includes runnable examples under `recipes/`. The paths below are relative to the repository root.

| Task | What to use |
| --- | --- |
| Read a long line in byte ranges | `--read-only --plugin ./recipes/read_byte_pages.lua` |
| Preview a file when the model gives only its path | `--plugin ./recipes/read_preview.lua` in a Standard or Full parent |
| Increase reasoning effort after a tool error | Full’s `resources` module and `recipes/effort_escalation.lua`. Grant the desired effort in the parent configuration |
| Define a flow with a review step | Full’s `resources,decide,flow` modules and `recipes/flow_with_review.lua` |
| Ask in the terminal before selected operations | [Ask when needed](./ask-when-needed) |

For a worked example and details of arguments and return values, see the [Lua API guide](./lua-guide) and [Lua API reference](./lua-reference).
