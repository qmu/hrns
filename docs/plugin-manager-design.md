# Plugin manager design

Status: built, 2026-11-05, for single-file plugins; see "As built" for differences. The rest records the proposal and its survey of that date.

## As built

- Files: `src/plugin_lock.rs` (format, validation, verified loading), `src/plugin_manager.rs` (store primitives),
  `lua/plugin_manager.lua` (steps and policy), `tests/plugin_manager.rs`.
- Lockfile: `~/.local/share/hrns/plugins/lock.json`, `{"version":1,"plugins":[{name,repository,commit,entry,sha256}]}`. One entry file per
  plugin rather than "selected files". The byte count comes from the file and the hash decides.
- Manifest: `hrns-plugin.json` at the repository root, exactly `{"entry":"FILE"}`. `--entry FILE` replaces it.
- Git: clone without checkout, reading the entry from the commit tree, so repository links and filters never reach the filesystem. URLs are
  https, ssh, `file:///` or scp form; `http`, `git://`, remote helpers, embedded passwords and https usernames are refused. IPv6 literal hosts are
  refused too, because any `::` is. An update keeps the locked entry path and does not re-read the manifest.
- Approval: `update`, `rollback` and `remove` need the word `yes` typed with stdin and stdout on a terminal. Without one they refuse. There
  is no `--yes`, and the Rust lockfile write rejects a changed or dropped entry without that answer. `install` needs no question: the person named the URL.
- `remove` drops the lock entry and keeps store files, so a running session is unaffected. Delete `<store>/<name>` by hand to reclaim space.
- Rollback reads `<store>/<name>/<commit>.receipt.json`, written beside each retained commit. Its default target is the version installed before the current one.
- Sessions: a process reads the lockfile once. Each TUI turn is a new process, so the TUI passes its pin to workers.
- Who reads the lockfile: root runs of the Standard and Full presets. Not `--task` or stdio children, `--preset minimum`, `hrns mcp` and tool images,
  deployments or `plugin_bindings`. Subagents get only explicit `--plugin` files, so a locked plugin's tools do not reach them. A parent can pass one by `--plugin`.
- A bad lockfile (unparseable, a link, another user's, writable by others) stops startup rather than running without its plugins. A hash mismatch skips that plugin.
  A locked plugin that raises while loading stops startup, as `--plugin` does; `hrns plugin rollback` or `remove` still works.
- `--lua-dir` is refused while entries exist, except where the lockfile is not read (the cases above).

Differences from the proposal:

- Automatic TUI checking is not built; `hrns plugin check` is manual. Per-repository automatic application is not built, by decision.
- The update view shows the diff, commits, a warning for rewritten history and a best-effort scan of `hrns.tool` names. Plugins declare no permissions, so none are shown.

Limits: a clone has a 300 second deadline but no size limit. Interrupting a command can leave its temporary clone in `TMPDIR`. A command run by an agent outside
a sandbox can still write the store as this user, so hashes detect accidental or foreign changes but do not stop same-user code. A plugin's own trust is unchanged.

## Goal

Install Lua plugins from public or private git repositories and keep them updated, with a small Rust core.

## Decision

The manager's steps are embedded Lua, run as `hrns plugin ...`, a parent command used by a person. It runs in its own Lua VM with no
user plugins loaded, and only that mode gets the store functions. Rust verifies a lockfile when loading. Git is the external
command using the machine's credentials, with prompts off. Update checks are automatic; applying needs a person's approval.

## Why the manager cannot be an ordinary plugin

All Lua shares one VM with no per-plugin isolation (`docs/lua.md`, `docs/live-modules.md`). A plugin in that VM could forge an approval
or edit the lockfile. `host.write` has no plugin-path protection inside the workspace (`src/runtime.rs:368-381`). So the store and
lockfile sit outside the workspace, and normal runs get no way to write them.

## Rust additions

Reuse `plugin_binding.rs`: it checks path, bytes and sha256, then uses the verified bytes. It is Full-only today.

- Move hash-verified loading to Standard, which already has `sha2`.
- Read the lockfile at startup and load only entries that verify. A mismatch stops loading that plugin and says why.
- Refuse `--lua-dir` while a lockfile is enforced: it replaces core modules unverified.
- Add store functions for the `hrns plugin` mode only.

Minimum stays as it is: explicit `--plugin` files and no manager. A parent or deployment pins what it runs.

## Lua manager

Commands: `install`, `list`, `check`, `update`, `rollback`, `remove`. Policy lives here: what to show and how to compare.

## Store and lockfile

- Store: `~/.local/share/hrns/plugins/<name>/<commit>/`, which keeps earlier versions for rollback.
- Lockfile entry: name, repository URL, commit SHA, selected files with sha256. The current manifest has only `version` and `files`,
  so URL and commit are new.
- Plugins load as single files, up to 256 KiB, without `require` (`src/lua_source.rs:74`). A repository names its entry files in a
  small manifest. Multi-file plugins are out of scope for the first version.
- `.git` and `.hrns` are never members.

## Updates

1. `check` fetches and reports new commits, at most daily, at the start of a TUI session and in the background. It never changes
   loaded files.
2. `update` shows the diff and any change in declared tools or permissions, then waits for a person.
3. New versions apply on the next launch. A running session keeps what it loaded.
4. `rollback` returns to a retained commit.

The owner may turn on automatic application per repository. It stays off by default.

## Compared with others

| | Claude Code | Codex | hrns (proposed) |
|---|---|---|---|
| Git and auth | Machine's git credentials | Git sources documented; private auth not documented | Machine's git credentials |
| Pinning | `ref`, `sha`; no lockfile mentioned | `ref`, `sha`; no lockfile documented | Lockfile always |
| Auto-update | On for official marketplaces, off for others; no per-update approval | Background upgrade seen in source; default not traced | Check only; apply with approval |
| Applied | Next launch | Not confirmed | Next launch |
| Rollback | No command; old versions kept 14 days | Not documented | Command |

Sources: <https://code.claude.com/docs/en/plugins/>, <https://developers.openai.com/codex/plugins/build> (read through a summarizer).
Per-update approval is stricter than Claude Code's documented behaviour. It is a choice: Lua plugins here can change agent behaviour
and tool use.

## Limits

- This protects loaded content, not behaviour: an approved plugin has the same authority as any Lua in the VM. Per-plugin isolation is
  a separate problem.
- Not designed: signatures, marketplaces, dependencies between plugins.

## Build order

1. Verified loading in Standard, lockfile format, `--lua-dir` refusal.
2. `hrns plugin install` and `list`.
3. `check`, `update`, `rollback`.
