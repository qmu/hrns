# hrns

hrns is a coding agent that can read project files, edit them and run commands to check its work. Its Rust executable includes a Lua runtime, so you can use or extend the agent without installing Lua separately.

## Start in a project

Follow the [installation guide](/guide/install) to build Full. Start `hrns` in the directory you want to work on, then enter `/login` in the terminal UI to choose a connection. The installation guide also includes an offline example that exercises file tools before you connect an account.

```sh
hrns --root .
hrns --root . --read-only -p "Find out how to run this project's tests"
```

The first command starts an interactive session. The second answers a single question with file edits and command execution disabled. [Connect a model](/guide/models) · [Headless runs](/guide/headless)

## Find a guide

| Task | Where to start |
| --- | --- |
| Run on a small device or in a container | [Editions](/guide/editions) and [configuration](/reference/config) |
| Choose which tools and permissions the agent gets | [Built-in tools](/guide/tools) and [security](/guide/security) |
| Work in several directories at once | [Subagents](/guide/subagents) |
| Submit a job and come back for the result | [Queue and daemon](/ops/queue-daemon) and [Web UI](/ops/web) |
| Add a project-specific tool | [Lua API guide](/extend/lua-guide) and [managing plugins](/extend/plugins) |

This site uses [plggpress](https://plggpress.qmu.co.jp/). Open the link to read the publishing guide in the next column.
