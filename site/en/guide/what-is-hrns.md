# What is hrns?

hrns lets a model read files, edit code and run commands in a directory you choose. You can work with it in a terminal or give it a single task from a script. The model runs at the provider you connect. hrns manages the conversation and carries out tool calls.

## Try a first task

Install the Full edition and start it in a repository. Enter `/login` to choose a connection, then ask something concrete, such as “Find out how to run this project's tests.” Open `/tools` to inspect the calls and their results. See [Installation](./install) and [Connecting a model](./models).

```sh
hrns --root /path/to/project
```

## Choose how to work

- Use the [terminal interface](./tui) in Full to steer a running task or reopen a conversation.
- Use `-p` to submit a prompt from CI or another program. See [Headless runs](./headless) for exit status and event output.
- Add a trusted [Lua extension](../extend/lua) for a procedure you use repeatedly. For independent work in separate directories, you can enable [subagents](./subagents).

## Choose the scope

Set the working directory with `--root` and command access with `--access`. Add `--read-only` for an inspection task. Code and command output that the model reads go to your selected provider. Review the [security guide](./security) when working with sensitive data.
