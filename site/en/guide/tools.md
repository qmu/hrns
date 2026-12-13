# Built-in tools

An ordinary writable session starts with the following five tools. To inspect the tools and arguments available for a particular run, use `--list-tools` with the same preset, access settings and extensions.

| Tool | Purpose |
| --- | --- |
| `read` | Read UTF-8 text, optionally within a line range. |
| `write` | Create a file or atomically replace its full contents. |
| `edit` | Replace literal text in one file. By default, the original text must match exactly once. |
| `exec` | Run a command given as an argument array and return its status and bounded standard output and error. |
| `result_read` | Read the saved portion of a long tool result by ID and byte offset. Continue at `next_offset`. |

## How permissions affect the tool list

```sh
hrns --preset standard --list-tools
hrns --preset standard --read-only --list-tools
hrns --preset standard --no-exec --list-tools
```

In Standard and Full, the default read-only configuration offers `read`, `list`, `search` and `result_read`. With `--no-exec`, commands are disabled and file writing and editing remain available. The Minimum build does not include `list` or `search`.

## Add tools for a task

```sh
hrns --preset standard --extensions +standard,+patch --list-tools
```

| Extension | Selected tools and uses |
| --- | --- |
| `standard` | Locate paths with `list` or `find_paths`, search for text with `search`, and inspect changes with `git_diff`. |
| `patch` | Apply unified diff hunks to one file with `apply_patch`. |
| `workflow` | Track progress with `plan` and find available specialist tools with `tool_discover`. |
| `memory` | Read and write working notes with `memory_get` and `memory_put`. |
| `subagent` | Run research in a separate context or delegate work within the parent's authority and budget. |

Full also supports [pipelines and deployment](../ops/pipelines) and [running many workers](../ops/fan). Availability depends on the selected extensions, whether this is a parent or child session, and prerequisites such as a configured executor.
