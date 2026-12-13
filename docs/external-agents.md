# External harness children (prototype)

`--extensions +external_agents` (Full build) adds the `consult_agents` tool and the `/consult` command. They
start Claude Code (`claude`) and Codex (`codex`) as read-only parallel children and return one result per
request. The user page is `site/guide/subagents.md`.

## Shape

- Rust: `src/external_agents.rs` starts each CLI with fixed argv, in its own process group, with the prompt on
  stdin. It enforces the wall-clock limit (default 300 s, max 900 s) and a 64 KiB answer cap. It kills the
  group on timeout and after exit, so no descendants are left behind.
  - `claude -p --output-format text --permission-mode plan --no-session-persistence --disallowedTools Bash,Edit,Write,NotebookEdit`
  - `codex exec -s read-only --skip-git-repo-check --ephemeral --color never -C <root> -o <answer file> -`
- Host: `host.external_agents(requests, timeout)` is registered only for a parent that is not a child, runs with
  `--access full` and selected the extension. The CLIs read the user's HOME and network, which is wider than any
  confined level, so a confined parent cannot hand that authority on.
- Lua: `lua/external_agents.lua` owns the tool description and the command prompt. Nothing is added to the
  request unless the module is selected (core whitelists `consult_agents` only through the extension).

## Concurrency

Children are started one at a time under a lock, then run in parallel. macOS has no `pipe2`, so a pipe made for
one child is marked close-on-exec only after it is created; a sibling started at that moment would inherit the
other's stdin and keep it from reaching end of input. The group is killed before the leader is reaped, so the
group id cannot be reused by an unrelated process. Each call has its own scratch directory, numbered by a
counter.

## Results

Each row has `harness`, `status` (`completed`, `failed`, `timed_out`, `unavailable`), `exit_code`, `answer`,
`truncated`, `elapsed_ms` and `stderr_tail`. One side failing never hides the other. Answers are unverified
handoffs; the parent model checks them against files.

## Not yet

- The CLIs' own token use is not counted against the hrns budget, and their model traffic does not pass through
  a parent-controlled relay. Both CLIs use their own logins; hrns passes none of its credentials
  (`HRNS_*` and OTLP header variables are removed).
- `consult_agents` stays read-only. Writing roles (Codex, Antigravity) belong to the orchestrate extension and its
  team (docs/design-orchestrate.md). No queue or persistence, no nested use.

## Evidence

- Unit tests in `src/external_agents.rs` use mock CLIs to check that the children run in parallel, that a hung
  side times out without hiding the other or leaving descendants, that failures, missing programs and output
  clipping are reported truthfully, and that no `HRNS_*` variable is inherited.
- 2026-11-22, real CLIs: through the host function, both answered a one-line bug question in parallel (about
  10 s and 11 s each, about 11 s in total). End to end, `hrns --profile core --extensions +external_agents
  --access full -p` (model gpt-6.1-sol) called `consult_agents` once, read the file to check the answers and
  reported that both agreed. hrns's own model used 3,441 tokens.
