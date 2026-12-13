# Editions

Choose Full for interactive work, Standard for unattended coding, or Minimum for a small worker driven by a parent. All three build from the same Rust and Lua sources.

| Edition | Typical use | Build from source |
| --- | --- | --- |
| Minimum | A headless worker that operates on files and runs commands | `cargo build --release --locked --no-default-features` |
| Standard | CI and scripts, with conversation compaction and optional Lua modules | `cargo build --release --locked` |
| Full | Terminal and web interfaces, sign-in, inference brokering, queued jobs and child deployment | `cargo build --release --locked --features full` |

## Connect to a model

The Minimum build above sends model requests through a parent broker. Add `--features http` to call an HTTP endpoint directly. Standard includes direct HTTP by default. For a broker-only Standard build, use `--no-default-features --features standard`.

## Presets and extensions

The build determines which capabilities are available. A preset selects runtime limits and defaults from those capabilities. Starting Full interactively selects the Full preset. Select it explicitly for a headless run when you want its settings.

```sh
hrns --preset full --root . -p "Find out how to run the tests"
hrns --preset standard --extensions +workflow,+memory --list-tools
```

An ordinary writable Standard or Full session enables the `compaction` extension by default. Add planning, memory or delegation with `--extensions +NAME` when needed. Use `--extensions none` to omit the built-in extension modules. See [Built-in tools](./tools) for the tools offered to the model and [Configuration](../reference/config) for budget settings.
