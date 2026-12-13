# Plugin management

Standard and Full can install one Lua file from a Git repository for use on later launches. To try a local file once, run `hrns --plugin ./plugin.lua --list-tools`.

## Install and inspect

Place `hrns-plugin.json` at the root of the plugin repository and give the relative path to its entry file.

```json
{"entry": "src/plugin.lua"}
```

Replace `URL` below with a repository you have reviewed. An explicit `--entry` works without a manifest. Installing pins the current commit without a confirmation prompt.

```sh
hrns plugin install URL --name mytool --entry src/plugin.lua
hrns plugin list
hrns --list-tools
```

Repositories can use HTTPS, SSH, scp-style URLs or absolute `file:///` URLs. Configure Git credentials separately. hrns reads a regular file from the commit without checking out the tree, validates its syntax and enforces a 256 KiB limit.

## Update and restore

```sh
hrns plugin check mytool
hrns plugin update mytool
hrns plugin rollback mytool
hrns plugin remove mytool
```

Use `check` to inspect the remote, or omit the name to check every installed plugin. An update shows the commits and source diff and flags rewritten history. Use `rollback NAME COMMIT` to select a retained revision. To apply an update, rollback or removal, enter `yes` at the terminal prompt.

Removal drops the entry from the lockfile. Retained files stay in the store for sessions that are already running.

## Verification at startup

An ordinary Standard or Full parent reads `~/.local/share/hrns/plugins/lock.json`. The lock records the repository, commit, entry path and SHA-256. Verified source loads before explicit `--plugin` files. Child tasks and the Minimum preset skip the global lock. An active session keeps its original selection.

A file that fails verification is skipped with a reason. An invalid or insecure lockfile stops startup. While it contains entries, `--lua-dir` cannot replace the built-in Lua. The hash checks that the bytes match the selected revision. Review what the code can do before installing it.
