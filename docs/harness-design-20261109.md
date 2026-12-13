# Harness design improvements, 2026-11-09

hrns, Codex, Claude Code, opencode and Pi are all coding-agent harnesses. This plan takes six
improvements from reading the Codex, opencode and Pi sources (shallow clones, 2026-11-09), from the
public Claude Code documentation, and from the comparison suite
([comparison-suite.md](comparison-suite.md)). Each item lands in the smallest form that is useful and
testable, and states what it leaves out.

## 1. An execution-environment protocol (done)

**Others.**
- Codex runs commands and file operations through `exec-server`, local or remote, under one JSON-RPC
  contract; the loop and credentials stay with the caller.
- Pi's experimental `env` package does the same over SSH.

**hrns today.** Commands can go to an isolated executor (`executor_socket`, `executor_stdio`; Docker
behind it), but file reads and writes always touch the local workspace. Fan nodes have their own,
different API.

**Change.**
- `hrns env-serve --root DIR` speaks newline-delimited JSON on stdio. Through that environment's own
  `Confined` directory, it serves every workspace operation that file tools use: reading, paged and
  line reads, search, path finding, sha256 receipts, writes, new files, directories, removal, modes,
  and `exec` under the environment's own task sandbox.
- On the client, a `Confined` with an environment attached forwards those calls. Operations that need a
  local file descriptor (verified copies, streamed writes, inventory) fail with a clear error instead
  of touching local files.
- The config key `environment_command` (an argv, for example `["ssh","pi01","hrns","env-serve","--root","/srv/w"]`)
  starts it, and every workspace tool then goes through it. As with the executor, a configured
  environment never falls back to local.
- The model keeps running in the parent, and credentials never cross.
- Each response carries the environment's own description (host, root, sandbox kind), which takes the
  place of the free-text "execution context" lines.

**Not in this step.** Streaming output, search over a remote tree (the tools fall back to `exec`), and
Windows.

## 2. Durable fan results (done)

**Others.** Codex rollouts and Pi `durable` commit progress before showing it and resume after a crash.

**hrns today.** `hrns fan` keeps results in memory and writes `results.jsonl` at the end, so a parent
crash loses the run (`docs/native-fan.md`, Limits).

**Change.**
- Each settled job is appended to `results.jsonl` and flushed as it settles.
- `hrns fan ... --resume` reads the existing file, skips the job ids already recorded, and appends the
  rest.
- A job that never settled is run again only under `--resume`, which is the operator's explicit
  choice; workers still have to be safe to repeat.

## 3. A client protocol (Full, done)

**Others.** Codex has its app-server (JSON-RPC), opencode an HTTP server, and Pi an RPC mode, so an IDE,
a web UI or another program can drive one long-lived session.

**hrns today.** `-p` runs once, and `--json` streams events for that one run.

**Change.** `hrns --rpc` reads JSON lines on stdin (`{"id":1,"method":"turn","params":{"prompt":"..."}}`,
plus `status` and `shutdown`). It answers each request with the same events `--json` prints, followed
by `{"id":1,"result":{...}}`. The session persists between turns and uses the ordinary saved-session
code, so `--session` and `--continue` keep working. It is Full only.

**Not in this step.** Moving the TUI and Web UI onto the protocol, and approvals.

## 4. Plugins declare whether they add or replace

**Others.**
- Claude Code hooks and skills add behaviour around a fixed loop.
- Pi separates the loop library from the coding layer and lets extensions add tools.

**hrns before.** A `--plugin` file could add tools or replace any loop policy, and nothing said which.

**Change (done).**
- A plugin declares itself within its first eight lines, as `-- hrns-plugin: adds` or `-- hrns-plugin: policy`.
- For an `adds` plugin, the host snapshots the replaceable surface before loading it: `host.*`, `hrns.*`,
  `hrns.tools.*` and `hrns.config.*`. If any existing entry changed afterwards, loading stops and the
  replaced name is reported.
- Replacing is allowed only under `policy`, which makes it an explicit choice written in the file
  itself, so no separate flag is needed.
- Undeclared plugins load as before, with a warning.
- Registering hooks counts as adding. Hooks can still refuse a tool call, so `adds` limits replacement,
  not influence. Mutating the inside of a nested table, such as another plugin's hook list, is not
  detected.
- All bundled recipes are `adds`. Each was loaded under that declaration to confirm it.

## 5. A witness record

**Evaluations.** Several harnesses, hrns among them, reported more than they had done (the
claim-versus-grader findings).

**Already there.** Child tasks return Rust-observed `effects`, and the parent rejects any `changed_paths`
claim that has no observed write.

**Change (done).**
- Root sessions now get the same observation as a file. The Rust `Workspace` appends every direct write
  (path, bytes, sha256) and every command (argv, exit code or error) to `.hrns/witness.jsonl`.
- The record sits below Lua, so neither the model nor a plugin writes it.
- A failed append never blocks the effect being recorded; it reports once on stderr instead.
- Read-only sessions and children keep none.
- Commands run by the model could still write into `.hrns` through the shell, so this is a record of
  what the host did, not a tamper-proof log.

## 6. The comparison failures

The only single-task failures in the release run were in `noisy-output`, one replicate each for hrns
and Pi.
- **What happened.** In its failing run, hrns fixed the visible failure (a `v` prefix) and every visible
  test passed. The hidden case that failed is a package name containing a second `@`, which the
  visible tests do not cover. Its other run generalised to the last `@` and passed.
- **Verdict.** This is variance in the model's generalisation, not a defect in the harness.
- **Labelling.** Both hrns runs were labelled `[partial]` because the model ended with a plain reply
  after an edit. That is the intended rule: silence about status is never turned into success. It
  stays.
- **Hard set.** Failures there are investigated the same way when the run ends.
