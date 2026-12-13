# Authority, sandbox and confirmation in hrns

All paths are relative to `/Users/user/projects/hrns` (commit `56c897b95`).

## 0. How each statement was checked

| Label | Meaning |
| --- | --- |
| code | Read in the source at the cited line. Nothing was built or run from the repository. |
| reproduced | I regenerated the macOS Seatbelt profile text from `src/task_sandbox.rs:129-182` in an inline script and ran harmless probes under `/usr/bin/sandbox-exec` on this machine (macOS 14.8.9). This is the profile, not the hrns binary: HOME, TMPDIR and CARGO_HOME pointed at one empty directory instead of the product's per-command directories. |
| codex | `codex --help` and `codex sandbox -c 'sandbox_mode="workspace-write"' -- …` with Codex CLI 0.169.0. The user's Codex config was the base, with the sandbox mode overridden. No model was called. |
| evidence | Read from files under `eval/evidence`. |
| inferred | Follows from the code but was not executed. |

Not checked at run time: the Linux boundary, the product's own exec path end to end, and the TUI interaction. A user-level hook refused writing helper files outside the repository and the task forbids writing inside it, so every probe ran inline and no file was created.

## 1. What the model can do with no confirmation (question 1)

### 1.1 The short answer

There is no confirmation anywhere, which is what `docs/product-requirements.md:29-35` asks for. But the default is not "full access". Every local `exec` goes through `task_sandbox::prepare` (`src/workspace.rs:200`), and no flag or config key turns that off or widens it. So in the default Full TUI the model:

- **can, silently:** read, create, replace and edit any regular UTF-8 file up to 1 MiB under the root (including `.git/`), run any non-set-id program with cwd at the root inside the sandbox, delete or rewrite anything in the workspace (`rm -rf`, `git reset --hard`, `git clean`), write to `/private/tmp` on macOS, start child agents within budgets, and write memory;
- **cannot, at all:** use the network, read or write outside the root (beyond a fixed toolchain list), see the user's HOME, dotfiles, credentials or environment, keep a process running after a command returns, or use sudo.

hrns therefore never asks, and for anything outside the workspace it also never does the work. The user has to do it, in the TUI through `!command` (`src/terminal/run.rs:1184-1195`, which runs outside the boundary) or in another terminal.

### 1.2 exec in detail

| Property | macOS (Seatbelt through `/usr/bin/sandbox-exec`) | Linux (namespaces, chroot, seccomp) | Source |
| --- | --- | --- | --- |
| Form | argv only, at most 128 arguments and 32,768 bytes; `['sh','-c',command]` for shell syntax | same | `lua/tools.lua:1388,1406-1411`; `src/workspace.rs:149-154` |
| cwd | workspace root, fixed; no cwd parameter | same | `src/task_sandbox.rs:186`; `src/task_sandbox_linux.rs:400` |
| Environment | cleared, then HOME=`<per-command tmp>/home`, TMPDIR=`/tmp/hrns-task-XXXXXX`, CARGO_HOME=`~/Library/Caches/hrns/cargo-home/<hash of root>`, RUSTUP_HOME, LANG, LC_ALL, TERM, PATH (the parent's) | cleared, then HOME=`/tmp/home`, TMPDIR=`/tmp`, CARGO_HOME=`/tmp/cargo`, RUSTUP_HOME, PATH, LANG, LC_ALL, TERM | `src/task_sandbox.rs:93-109,186-191`; `src/workspace.rs:186-201`; `src/task_sandbox_linux.rs:412-416`; reproduced |
| Network | none. No TCP, UDP or DNS. AF_UNIX only under the root, the tmp, the cargo home and `/private/tmp`. `exec_network: "loopback"` adds outbound connections to localhost only | none. Own network namespace; seccomp returns EPERM for `socket`, `connect`, `bind`, `listen`, `accept4`, so AF_UNIX is blocked too. `exec_network` has no effect | `src/task_sandbox.rs:71,137,154-164`; `src/task_sandbox_linux.rs:271-277,353`; `site/reference/config.md:41` |
| Reads | `/System`, `/usr/lib`, `/usr/share`, `/bin`, `/usr/bin`, `/Library/Developer`, `/Applications/Xcode.app`, the timezone database, two TLS files, three devices; the root, tmp, cargo home, `/private/tmp`; `/opt/homebrew`, `/usr/local`, `/opt/local`; `~/.rustup/toolchains`, `~/.rustup/settings.toml`, `~/.cargo/bin`, `~/.cargo/registry`, `~/.nodebrew/node`, `~/.nvm/versions`, `~/.pyenv/versions`, `~/.rbenv/versions`, `~/.asdf/installs`, `~/.volta/tools`, `~/.local/share/mise/installs`; the resolved program file. Metadata (stat) is allowed everywhere | read-only binds of `/bin`, `/sbin`, `/usr/bin`, `/usr/sbin`, `/usr/lib`, `/usr/lib64`, `/usr/libexec`, `/usr/share`, `/usr/include`, `/lib`, `/lib64`, `/etc/alternatives`, `/etc/ld.so.cache`, `/etc/ssl/openssl.cnf`, `/etc/ssl/certs`, the Rust toolchain and cargo registry. No `/usr/local`, `/opt`, `/sys`; `/etc/passwd` is synthetic | `src/task_sandbox.rs:110-128,137,145-151`; `src/task_sandbox_linux.rs:50-93,373-384` |
| Writes | the root except `.hrns`, the per-command tmp, the cargo home, all of `/private/tmp` except `/private/tmp/.hrns-<uid>`, `/dev/null` | the root (`.hrns` masked by an empty read-only tmpfs) and a 128 MiB `/tmp` tmpfs that is discarded after the command | `src/task_sandbox.rs:151-163,171-182`; `src/task_sandbox_linux.rs:362-372` |
| What persists between commands | only the cargo home and `/private/tmp`. HOME and TMPDIR are deleted after every command, so `git config --global`, npm, pip, Go and Gradle caches start empty each time | nothing outside the root | `src/task_sandbox.rs:33-55`; `src/task_sandbox_linux.rs:362-365` |
| Process lifetime | own process group, SIGKILL to the group when the command returns, times out or is cancelled | PID namespace; init exit ends every descendant | `src/workspace.rs:221,240-248,312-317`; `src/task_sandbox_linux.rs:419-428` |
| Timeout | 1 to `command_timeout_secs`: 900 s in Full, 60 s in Minimum and Standard | same | `src/config.rs:584,702`; `src/workspace.rs:205` |
| Command count | 128 per process: per TUI turn, per `-p` run, per whole `--rpc` session | same | `src/task.rs:13`; `src/workspace.rs:155-158` |
| Privilege | set-id argv[0] refused; exec refused when hrns itself runs as root | same, plus capabilities dropped and no_new_privs; the command sees uid 0 mapped to the user | `src/task_sandbox.rs:75-77,83-85`; `src/task_sandbox_linux.rs:29-31,229-244,356-357` |

The profile was tuned for Rust: the cargo home is the only cache that persists and the read list names a few version managers. Go's module cache (`~/go/pkg/mod`), `~/.npm`, `~/.m2`, `~/.gradle`, pip and uv caches, Playwright browsers and anything under `~/.local/bin` are unreadable (reproduced for `~/go/pkg/mod` and `~/.npm`).

### 1.3 The requested examples, compared with Codex

| Request | hrns default Full TUI | Codex workspace-write, approvals on-request | Codex danger-full-access |
| --- | --- | --- | --- |
| Edit, build and test offline inside the repo | does it | does it | does it |
| `git commit` | `.git` is writable, but the commit fails with "Author identity unknown" unless the repo has a local `user.name` and `user.email`: `~/.gitconfig` is unreadable and HOME is replaced (reproduced; this repository has only a global identity) | `.git/HEAD` and `.git/config` are read-only in the sandbox (codex), so it asks once and then commits | commits |
| `git push`, `fetch`, `pull`, `clone` | fails: "Could not resolve host" (reproduced); no credentials, no SSH agent variable | asks, then does it | does it |
| `npm install`, `pip install`, `cargo add`, `go get` | fails, no network. The model is told not to work around it (`lua/tools.lua:69-73`) | asks, then does it | does it |
| Start a dev server and call it | TCP listen gives EPERM on macOS even with `exec_network: "loopback"` (reproduced); `socket()` gives EPERM on Linux; the process is killed when the command returns | the sandbox also denies bind (codex), so it asks and runs it unsandboxed | does it |
| `sudo …` | refused as argv[0]; "Operation not permitted" through `sh -c` (reproduced) | denied in the sandbox, so it asks | runs it |
| Read a sibling repo, a dotfile, a dependency's source in a user cache | "Operation not permitted" through exec (reproduced); file tools refuse absolute and `..` paths | reads silently (codex) | reads |
| Write outside the workspace | "Operation not permitted" (reproduced), except `/private/tmp` | asks, then does it | does it |
| Tests using Python multiprocessing | `PermissionError` on the semaphore (reproduced) | works (codex) | works |
| `rm -rf`, `git reset --hard` inside the repo | does it silently | does it silently unless `.git` is touched | does it silently |

Two things separate hrns from Codex here. First, Codex's workspace-write sandbox is looser in ways that matter for ordinary toolchains: full-disk read, the real HOME and environment (74 variables in the probe, against 7), user lookup and POSIX semaphores. Second, Codex has a way out of the sandbox, one approval or a wider mode, and hrns has none.

### 1.4 Every refusal class and the text the model receives

The model sees a refusal in one of four shapes (`lua/core.lua:476-477`):

- **A** Lua-raised: the `error` value is `[string "<chunk>"]:<line>: <message>`.
- **B** Rust error re-raised by the read tool with only its first line (`lua/tools.lua:923,943`): `[string "tools"]:<line>: runtime error: <message>`. Seen in `eval/evidence/file-only-common-clients-20261113/hrns/requests.json`.
- **C** Rust error not caught by the tool (write, edit, exec): `runtime error: <message>` followed by a Lua stack traceback. One recorded write error is 388 bytes for a 23-byte message (`eval/evidence/full-guidance-protocol-v2-run-20261117/campaign/cell-005/native/candidate.stdout`).
- **D** A denial inside a running command is not a tool error. The result is `exit_code=<n> timed_out=false truncated=false`, an optional `sandbox_note=…`, then `stdout:` and `stderr:` with the program's own message (`lua/tools.lua:1574-1590`).

Mark: **H** means hrns hands the work back where Codex would do it after at most one approval (workspace-write) or directly (danger-full-access). **H+** means hrns refuses something that even Codex's workspace-write sandbox does silently, or that Codex has no equivalent limit for. **=** means no practical difference.

| # | Class | Enforced at | Message | Shape | Mark |
| --- | --- | --- | --- | --- | --- |
| 1 | Path leaves the root: absolute path, any `..`, any `.hrns` component | `src/confined.rs:611-619` | `path must stay in workspace and outside .hrns` | B for read (evidence), C for write and edit (inferred) | H+ |
| 2 | Symlink in any component, even one pointing inside the root | `src/confined.rs:262-276,621-637` | `Too many levels of symbolic links (os error 62)` for a file symlink on macOS (40 on Linux); `Not a directory (os error 20)` for a symlinked directory | B or C | H+. A symlinked `AGENTS.md` is silently not loaded (`lua/core.lua:201-205`) |
| 3 | Hard-linked or non-regular file | `src/confined.rs:652-654,807-809,892-894,1009-1011,1248-1250` | `expected a regular file with one link` | B or C | H+ (pnpm stores, some build outputs). Listings skip such files without a message (`:233,536`) |
| 4 | Size | `src/confined.rs:657-659,810-812,895-897,1012-1014`; `src/workspace.rs:79-81`; `lua/tools.lua:1315`; `lua/patch.lua:98` | `file exceeds byte limit` for any read, including one page or line range, of a file over `file_bytes` (1 MiB); `write exceeds file size limit`; `edit_many source bytes exceed 512 KiB`; `patched file exceeds byte limit` | B, C or A | H+ (friction; exec can still read) |
| 5 | Not UTF-8 or binary | `src/confined.rs:644,851,945,1048,1054` | `file is not UTF-8 text`, `page is not UTF-8 text`, `line is not UTF-8 text`, `binary file` | B or C | = |
| 6 | Listing and search omissions | `src/confined.rs:189-217,523-526` | none: `.git`, `.hrns`, `target`, `node_modules`, `.venv` are skipped; depth 32, 20,000 entries visited, 2,000 paths, then `truncated` | – | = |
| 7 | Read-only mode | `src/workspace.rs:76-78` | `read-only mode` (the write tools are not registered, `lua/tools.lua:1191`) | C | = |
| 8 | Exec disabled | `src/workspace.rs:146-148` | `command execution disabled; start with --allow-exec` (the exec tool is not registered, `lua/tools.lua:1387`) | C | = |
| 9 | Argument list | `src/workspace.rs:149-154` | `invalid command argument list` | C | = |
| 10 | Command count | `src/workspace.rs:155-158` | `shared command budget exhausted` | C | H+ on long tasks |
| 11 | Program not found as argv[0] | `src/task_sandbox.rs:80-81` | `No such file or directory (os error 2)`, as a tool error instead of exit 127 | C | = |
| 12 | Set-id program as argv[0] | `src/task_sandbox.rs:83-85`; `src/task_sandbox_linux.rs:41-43` | `task program must be an executable regular file without set-id permissions` | C | H |
| 13 | Program inside managed state | `src/task_sandbox.rs:86-89` | `task program is in managed parent state` | C | = |
| 14 | hrns runs as root | `src/task_sandbox.rs:75-77`; `src/task_sandbox_linux.rs:29-31` | `native task command boundary requires an unprivileged user` | C | H+ (root containers, CI) |
| 15 | Boundary cannot be built | `src/task_sandbox.rs:21-24,90-92`; `src/task_sandbox_linux.rs:36-37,292-305,353-354` | `native macOS task boundary unavailable; select an isolated executor`; `native task boundary needs existing private workspace state; select an isolated executor`; `creating rootless task namespaces (an isolated executor is required if unavailable)` plus, on Ubuntu 24.04 and later, `…this host restricts unprivileged user namespaces (kernel.apparmor_restrict_unprivileged_userns=1, Ubuntu 24.04+), so the task boundary cannot be built. An administrator can install packaging/apparmor/hrns for this binary; see docs/linux-task-boundary.md`; `native task command boundary unavailable on this OS; select an isolated executor` | C | H+: every exec fails |
| 16 | Long sleep in an `sh -c` script (first `sleep N` with N over 30) | `lua/tools.lua:1447-1451` | `Do not wait with long sleeps. Run the command in the foreground with a longer timeout_secs, narrowing it to the tests that matter if it would take too long.` | A | H+ (minor) |
| 17 | Denials inside the command: network, outside reads and writes, set-id, semaphores, unlisted sysctls | Seatbelt profile or seccomp | the program's own text, for example `Could not resolve host`, `Operation not permitted`, then `sandbox_note=Some failures report 'Operation not permitted': the command sandbox denies these operations independent of your change. Compare with the same check before your edit; do not chase or work around them, and report them as environment limits. …` (`lua/tools.lua:1438-1441`) | D | H for network and outside writes; H+ for reads, identity, semaphores |
| 18 | Workspace root contains or lies inside `~/.hrns`, `~/.local/share/hrns-control`, `~/.local/share/hrns-ui`, `~/.local/share/hrns/plugins` | `src/task_roots.rs:6,57-70`; `src/main.rs:260` | startup error `workspace overlaps managed parent authentication or control state`; `--root $HOME` cannot start | – | H+ |
| 19 | Batch rules | `lua/core.lua:813-820` | `error: tool call limit of 16 per response reached; this call was not executed. Re-issue it in a later response.`; `error: preceding source edit failed; dependent check was not executed. Inspect the edit error and retry only after correcting it.` | plain text | = |
| 20 | Denied by a hook (flow or policy plugin) | `lua/core.lua:450-452,461-463` | `tool denied by hook` | A (evidence) | – |
| 21 | `check_argv` not a recognised check | `lua/tools.lua:346-371` | `check_argv must directly run a recognized check for all edited source types (…); split edits by language or omit check_argv and run separate direct checks` | A | = |
| 22 | Children | `src/supervisor.rs:252-269`; `src/runtime/children.rs:117-120` | `delegated execution requires an isolated executor with cleanup confirmation` (so `delegate` cannot have exec in a default session); `task dir must be a subdirectory of the workspace`; `task dirs must not overlap` | C | = |

Two smaller deviations found on the way: the write tool creates new files with mode 0600 and new directories with 0700 (`src/confined.rs:268-269,628`, inferred), and the model is instructed to stop at sandbox denials (`lua/tools.lua:61-76,1438-1441`; `lua/workflow.lua:262-266`).

**Measured frequency.** In the recorded evaluation runs these limits almost never fire: 286 hrns `candidate.stdout` streams, 2,097 `tool_end` events, 96 errors, none of them an authority refusal; 318 exec results, 1 containing "Operation not permitted". The tasks are small and offline. The permission model is therefore not a cause of the 6/10 acceptance figure, and no existing test measures the execution power the owner is asking for.

## 2. recipes/approval_gate.lua and the hook surface (question 2)

### 2.1 End to end

1. `before_tool` (`recipes/approval_gate.lua:48-68`) runs for `write`, `edit`, `edit_many`, `apply_patch`, `append`, `exec` (`:13`). The key is the tool name plus the JSON of the exact arguments (`:51`).
2. First sight of a key: `host.approval_code()` gives 32 hex characters (`src/runtime/full.rs:217-221`, Full builds only), `pending[code] = key`, the state is saved, an `approval_needed` event carries the tool, the code and the first 600 bytes of the key, and the hook returns `false` (`:63-67`). A retry of the same key returns `false` again without a new event (`:60-62`).
3. `h.execute` turns `false` into the fixed error `tool denied by hook` (`lua/core.lua:461-463`). The model gets no reason and no hint that a person is being asked.
4. The decision arrives only as a later user message. `before_request` (`:22-46`) matches `^(%u+) (%x+)` on the last message when its role is `user`, accepts `APPROVE` or `DENY` with exactly 32 hex characters, and moves the pending key to `granted` (a counter) or `denied` (permanent for that key).
5. On the next identical call a grant is consumed once (`:53-57`). Any change in the arguments is a new approval.

**TUI.** The event is printed as `承認待ち: <summary>` with `/approve <code> または /deny <code>` (`src/terminal/worker.rs:205-211`; replayed in `src/terminal/session.rs:244-246`). `/approve CODE` becomes the prompt `APPROVE CODE — continue the task.` (`src/terminal/run.rs:1540-1546`). Both commands exist only while idle (`src/terminal/input.rs:143-152`); typing while a turn runs stops the worker and steers (`src/terminal/run.rs:1160-1169`). The Web UI has "Approve once" and "Deny" buttons that send the same prompts (`ui/index.html:142-145`).

**Headless `-p`.** The run never waits. The call is denied, the model usually ends with a "blocked" message, and the process exits 0. With `--json` the event appears on stdout; without it only `tool_start`, `compaction` and `subagent_start` are printed (`src/runtime.rs:786-796`), so the code is visible only in the session journal. Approval is a second invocation in the same session with `APPROVE <code>` as the prompt (`tests/full.rs:446-489`).

**Timeouts and no response.** There are none. Pending entries stay in the saved session state forever, there are no reminders, and no response means the operation stays denied, which is what `docs/product-requirements.md:62-64` requires.

### 2.2 What this costs and where it leaks

| Issue | Evidence |
| --- | --- |
| Not synchronous. Each approval needs the model's turn to end and a new one to start: at least the denied call, a "waiting" reply and the re-issued call, each with the full context | `src/terminal/worker.rs:240-317` (one worker process per turn, stdin null); `lua/core.lua:461-463` |
| The human types or pastes a 32-hex code; there is no one-key answer | `src/terminal/run.rs:1540-1546` |
| "Allow once" only, for byte-identical arguments. No "allow for the session", no classes of command | `recipes/approval_gate.lua:51-57` |
| Asks for every write and every command, including reads through `exec` | `recipes/approval_gate.lua:13` |
| Unguarded tools: `subagents`, `delegate`, `delegate_docker`, `fan`, `memory_put`, pipeline and deploy tools | `recipes/approval_gate.lua:13`; `lua/subagent.lua:51-129` |
| `subagents` children get no `--plugin`, so a policy passed on the command line does not apply to them; a locked plugin does load there, but its `approval_needed` event goes to the child's own journal where nobody sees it | `src/runtime/children.rs:144-147`; `src/plugin_lock.rs:221-224` |
| Internal `host.exec` calls are gated only by the calling tool's name: the `subagents` check command and `git_diff` | `lua/subagent.lua:83`; `lua/standard.lua:508` |
| Approving a network or outside-workspace command changes nothing: the sandbox still refuses it | `src/workspace.rs:200` |

### 2.3 Hook points

`h.on(name, fn)` appends to `h.hooks[name]` (`lua/core.lua:120-124`).

| Hook | When | Signature and effect | Where |
| --- | --- | --- | --- |
| `before_tool` | before each model-issued tool call, for the router and its target, and for an embedded `check_argv` exec | `fn{name, arguments, session, depth, invoked_as}`; `false` denies with the fixed text; no state, no reason; the `arguments` table is the one the tool will receive | `lua/core.lua:450-452,461-463`; `lua/tools.lua:395-398` |
| `before_tool_call` (yield) | before each call of a batch, root coding-agent session only | `fn(budget, state, call)`; a string ends the run as `partial`, source `yield`, and answers every remaining call "not executed" | `lua/core.lua:592-600,796-808,863-869` |
| `tool_start`, `tool_end` (events) | around each call | `fn(event, state)`; observe only. `tool_end` carries `arguments`, `result`, `is_error` | `lua/core.lua:793,843` |
| `before_request` | before each model request, again after compaction | `fn(request, state)`; may edit the request. This is how a plugin sees user input (last message) | `lua/core.lua:645`; `lua/model.lua:433,446,529` |
| `request_ready`, `before_inference` (yield) | after preparation; just before dispatch | `fn(request, state)`; `fn(budget, state)` | `lua/model.lua:464-470,498-507` |
| `after_response`, `on_length` | after a reply; when it hit the output limit | `fn(state, response)`; `on_length` true retries, 3 at most | `lua/core.lua:700-711,726` |
| `before_finish` | when the model tries to finish | `fn(state, text)`; a string is added as a user message and the loop continues, twice at most | `lua/core.lua:517-532` |
| `finish_commit`, `before_save` | at the final checkpoint; before every state save | observe or edit state | `lua/core.lua:196-199,508-515` |
| `before_turn`, `turn_limit` (yield) | start of each turn; when turns run out | `fn(budget, state)`; a string yields | `lua/core.lua:637-638,877-885` |
| `run_start`, `user`, `turn_start`, `assistant`, `done`, `finish_deferred`, `tool_deferred`, `iteration_yield`, `compaction` and any other event type | `h.emit` runs the hooks named after the event type | observe only | `lua/core.lua:126-129,530,545,639,747,946-947` |
| `catalog` | `--list-tools` | `fn(request)`; may narrow the list | `lua/core.lua:148-152` |

There is no dedicated user-input hook and no hook that can change a tool result. The documented table is `site/extend/lua-reference.md:305-311`; the yield hooks, `request_ready`, `before_inference` and `finish_commit` are undocumented.

Plugins come in two declared kinds (`src/runtime.rs:1284-1338`): `adds` may only add, and `policy` may replace host functions, agent functions and tools. Core tools look up `host.exec` and `host.write` on the global table when they run (`lua/tools.lua:1203,1287,1497`), so a policy plugin that wraps those functions already covers every caller. `h.delegate` is captured earlier (`lua/core.lua:23`) and must be wrapped separately.

### 2.4 Can a plugin implement a Codex-like policy today?

No. The parts and their state:

| Needed | Today |
| --- | --- |
| Run everything inside the workspace automatically | Already forced by Rust for every command; nothing for a plugin to do |
| Ask before out-of-workspace or network actions, then do them | Impossible. Approval cannot lift the sandbox for one call, and there is no network setting beyond loopback (`src/config.rs:853-859`) |
| Ask before destructive in-workspace commands | Possible only by matching argv in Lua. Helpers: `h.argv_name`, `h.shell_script` (`lua/core.lua:6-17`); an `sh -c` script is an opaque string. Precedent for argv classification: `lua/tools.lua:149-204,731-784` |
| Allow once | Yes |
| Allow for the session | Could be written in Lua (state persists through `h.save`), not shipped |
| Deny | Yes |
| Ask synchronously | No primitive. The one worker-to-TUI request with a reply is the queue-start handshake (`src/runtime/full.rs:27-50`; `src/terminal/worker.rs:100-107,310-341`) |
| Tell the model why | No. The text is fixed |
| Headless "blocked" result | No. The yield hook gives `partial`/`yield` and only for a root coding-agent session |

Missing API, in order of importance: (1) per-call boundary selection on `host.exec`, bounded by an invocation ceiling; (2) `host.ask`; (3) `host.authority()` so the policy knows the ceiling and whether anyone can answer; (4) a deny reason that reaches the model, and `state` in the hook; (5) a blocked outcome with a reason code for headless callers; (6) a stored decision that outlives the session, kept outside the workspace; (7) policy propagation to children.

## 3. OS sandbox (question 3)

- **macOS:** yes, Seatbelt through the deprecated `/usr/bin/sandbox-exec`, one profile generated per command (`src/task_sandbox.rs:73-193`). **Linux:** yes, a fresh copy of the hrns executable builds user, mount, network, IPC, PID and UTS namespaces, a tmpfs root, a seccomp filter and drops capabilities (`src/task_sandbox_linux.rs:27-429`). No Landlock. **Other systems:** exec is refused (`src/task_sandbox.rs:21-24`).
- **An ordinary interactive TUI session:** each `exec` call is sandboxed as above. Nothing else is: the TUI, the per-turn worker, the Lua VM and the file tools run with the user's permissions under the Rust path checks ("This is not an OS process sandbox", `src/confined.rs:1`), the inference broker holds the credentials unsandboxed, and `!command` runs in the real terminal.
- **`host.environment()`:** `nil` for a local session (`src/runtime.rs:426-432`), so `host.environment().sandbox` does not exist there and the system prompt gets no environment line (`lua/core.lua:240-247`). With `environment_command` it returns what `hrns env-serve` printed, where `sandbox` is `"macos-sandbox"`, `"linux-namespaces"` or `"none"` chosen at compile time (`src/environment.rs:105-106`). It is a label, not a check: it says `linux-namespaces` on a host where the boundary cannot be built.
- **What the user is told:** nothing in the status line. `/exec on` prints "OS隔離はありません" (`src/terminal/run.rs:1338`), which is false. `SECURITY.md:20` says the same; `site/guide/security.md:22` describes the real behaviour; `docs/product-requirements.md:29` and `docs/tier-design.md:45-48,109-111` say "full access". Three documents and the code give three different answers.

## 4. Flags and configuration (question 4)

| Control | Values and default | Effect | Source |
| --- | --- | --- | --- |
| `--root DIR` | default `.`; one root only | the workspace; file tools and the sandbox are anchored to it. No additional roots | `src/config.rs:74,122` |
| `--allow-exec`, `--no-exec` | exec on by default in every tier | registers or removes the exec tool; `host.allow_exec` | `src/config.rs:100,275-276`; `src/runtime.rs:223`; `lua/tools.lua:1387` |
| `--read-only` | off by default | no workspace or memory writes, no exec; session and audit records are still written | `src/config.rs:101,277`; `src/runtime.rs:222-223` |
| `/exec on` and `/exec off` (TUI) | – | changes `allow_exec` for following turns | `src/terminal/run.rs:1333-1344` |
| `exec_network` | `"none"` (default) or `"loopback"` | macOS only: outbound to localhost. Children inherit it | `src/config.rs:853-859`; `src/runtime.rs:1601` |
| `command_timeout_secs` | 60; 900 in Full | per-command ceiling | `src/config.rs:584,702` |
| `file_bytes`, `tool_output_bytes`, `max_tool_calls` | 1 MiB; 8 KiB (16 to 48 KiB in Full); 16 | file and result bounds | `src/config.rs:579-589,645-647` |
| `executor_socket`, `executor_stdio` | unset | send exec to an external isolated executor; never falls back to local | `src/workspace.rs:163-183`; `src/executor.rs:1` |
| `environment_command` | unset | send files and commands to `hrns env-serve` | `src/config.rs:775-780`; `src/runtime.rs:1494-1499` |
| `docker` | unset | pinned images for `delegate_docker`; containers run with `--network none` | `src/docker_executor.rs:383-391`; `lua/subagent.lua:179-235` |
| `parent_artifacts` | unset, parent only | read-only grant of named files outside the root through `artifact_read` | `src/config.rs:734-739`; `lua/parent_artifacts.lua:1-20` |
| `secret_broker` | unset, Full | named HTTPS actions with credentials held by the parent; the only sanctioned network route | `src/config.rs:899-904` |
| `fan_http` | `"none"` (default), `"loopback"`, `"any"` | where `fan` workers may send HTTP GET | `src/config.rs:860-865` |
| `max_subagents` | 4; 16 in Full | number of children | `src/config.rs:586,676` |
| `--plugin FILE`, `hrns plugin install` | none | trusted Lua; a `policy` plugin may replace behaviour | `src/runtime.rs:1284-1338` |

Per tier, the authority defaults are identical; tiers differ in tools and budgets. There is no key for a writable root list, no network "on", and no sandbox mode.

One defect on this path (inferred from the code, not run): `environment_command` is absent from `Config::to_json` and `broker_worker_json` (`src/config.rs:929-942,976-987`), and with the automatic native broker both the TUI worker and headless Full reload their config from the broker's `worker.json` (`src/terminal/worker.rs:605-624`; `src/main.rs:353-361`). A configured environment is then dropped and commands run locally. The tests for it use `--fixture`, which skips the broker (`tests/harness_design.rs:303-320`).

**How a parent restricts a child**

| Child kind | Mechanism | Source |
| --- | --- | --- |
| Task envelope (`--task`, `--task-fd`) | `capabilities {write, exec}` only narrow: `read_only |= !write`, `allow_exec &= exec`. `limits` are clamped with `min` | `src/main.rs:306-309`; `src/task.rs:107-145` |
| `delegate` | cleared environment, `--read-only` unless write, `--allow-exec` only if exec and only with an isolated executor, budgets clamped to what the parent has left, `max_subagents = 0`, `docker` and `elastic` removed from its config, the parent's `--plugin` files inherited | `src/supervisor.rs:246-284,312-344` |
| `subagents` | a full hrns process with `--root <subdirectory> --allow-exec`, split budgets, `max_subagents = 0`; the directory must be a strict, non-overlapping subdirectory. Its sandbox is rooted at that subdirectory. Inherits the environment, not `--plugin` | `src/runtime/children.rs:116-131,144-147`; `src/runtime.rs:944-977` |
| `delegate_docker`, scoped | a private directory with only declared input files; outputs published only after a completed result; commands in a container without network | `src/scoped.rs:222-367` |

## 5. Recommended permission model (question 5)

### 5.1 Principle

Keep the three layers of `docs/product-requirements.md:29-35` and make the code match them:

1. **Rust enforces an explicit invocation bound.** It never prompts.
2. **The default bound for a session a person starts is full access.**
3. **Confirmation exists only when a policy plugin is installed**, and the plugin can only narrow within the bound.

Today layer 1 is an implicit bound the user never chose and cannot change, layer 2 is false, and layer 3 cannot widen what layer 1 took away.

### 5.2 The authority record (Rust)

One immutable record per process, built at startup from flags, config and the task envelope, readable from Lua as `host.authority()`:

| Field | Values | Default: started by a person (TUI, `-p`, `--web`, `--rpc`) | Default: started by a parent (task envelope, `subagents`, daemon job, fleet clone, `env-serve`, `mcp`) |
| --- | --- | --- | --- |
| `write` | true, false | true | what the parent granted |
| `exec` | `none`, `workspace` (today's boundary), `full` | `full` | `workspace` unless the parent states otherwise |
| `network` | `none`, `loopback`, `all` | `all` | `none` |
| `roots` | the root plus `--add-dir` directories | the root | the parent's choice, never wider |
| `interactive` | whether an ask channel exists | true in the TUI and Web UI | false |

Flags: `--sandbox workspace|full|none`, `--network none|loopback|all`, `--add-dir DIR`, alongside `--no-exec` and `--read-only`. A child is always the minimum of its parent and what it was given; this extends the existing rule in `src/main.rs:306-309` and `src/supervisor.rs:257-262`.

`exec = full` should still protect hrns's own secrets. On macOS that is a Seatbelt profile that allows everything by default and denies only the managed directories already listed in `src/task_roots.rs:6` and the workspace `.hrns`, with the real HOME and the inherited environment minus the `HRNS_*` and provider key variables (`help.txt:70` promises keys are not exposed to commands). `--sandbox none` runs the command with no wrapper at all; it is needed when the command itself starts a sandbox, which macOS refuses to nest (`lua/tools.lua:1429-1436`). On Linux `full` is a plain process, which also removes the user-namespace requirement that breaks exec on Ubuntu 24.04 and in root containers.

### 5.3 The plugin API: three host primitives

Policy plugins may already replace `host.exec` (`src/runtime.rs:1320-1322`), and every core caller looks it up at call time. So no new hook machinery is required; Rust needs to add only bounded primitives:

1. `host.authority()` returns the record above.
2. `host.exec(argv, options)` where `options` may contain `timeout_secs`, `sandbox = "workspace"`, `network = "none" | "loopback"`, and `cwd` (a directory inside a root). Rust rejects any option wider than the record. The result gains `boundary = {sandbox, network}`.
3. `host.ask{title, detail, choices, default}` returns `{choice = …}` or `{unavailable = true}`. In the TUI it is a modal answered with one key; the transport is the pattern already used for the queue-start handshake: a JSON frame on the worker's stdout and one reply line on its stdin (`src/runtime/full.rs:27-50`). Where nobody can answer (plain `-p`, children, the daemon) it returns `unavailable` at once and never waits. Each question and answer is appended to `.hrns/witness.jsonl` by Rust (`src/workspace.rs:26-49`) so a plugin cannot forge the record.

Small Lua additions in `lua/core.lua`: pass `state` to `before_tool` and accept a string return as "deny with this text"; wrap `h.delegate` at call time like the other primitives; add a `blocked` final status with a `reason_code`, generalising the yield path at `:592-600`, and print it as an `agent_outcome` line under `--json`.

### 5.4 The default policy recipe: ask only when truly necessary

`recipes/ask_when_needed.lua`, declared `-- hrns-plugin: policy`, opt-in. It uses the sandbox as the classifier instead of trying to understand shell text:

```lua
local run = host.exec
host.exec = function(argv, options)
  local key = command_key(argv)                  -- "git push", "npm install", "sh:<digest>"
  if session_grant[key] then return run(argv, options) end        -- allowed for this session
  local class = classify(argv)                   -- "leaves_workspace" | "destroys_work" | nil
  if class then return decide(argv, options, key, class) end      -- ask first
  local result = run(argv, narrowed(options))    -- sandbox = "workspace", network = "none"
  if denied_by_boundary(result) then return decide(argv, options, key, "leaves_workspace") end
  return result
end
```

- **Runs silently:** file tools (confined to the roots by Rust) and every command that succeeds inside the workspace boundary without network. That is all ordinary editing, building and testing.
- **Asks:** a command known to leave the workspace (`git push|fetch|pull|clone`, package managers installing or publishing, `curl`, `wget`, `ssh`, `scp`, `rsync`, `docker`, `gh`, `kubectl`, `terraform`, `sudo`); a command the boundary refused (nonzero exit with "Operation not permitted", "Could not resolve host", "Read-only file system"); and a short list the boundary cannot catch because it stays inside the workspace: `git reset --hard`, `git clean`, `git checkout -- .`, `git restore .`, `git branch -D`, `git push --force`, `rm -r` outside build directories.
- **Choices:** once, for this session (stored in the session state under a command prefix, not exact arguments), deny. Deny returns a result the model can read: "blocked by policy: the operator declined `git push`".
- **Nobody to ask:** `host.ask` returns `unavailable`; the recipe denies with "needs operator approval, not available in this run", records a `policy_blocked` event, and the run ends `blocked` with reason `approval_required`. This satisfies "`-p` must not create a human confirmation wait".

`recipes/approval_gate.lua` stays as the strict "ask for everything" recipe, rewritten on `host.ask` and extended to the tools it misses.

### 5.5 What changes for each mode

| | Today | Proposed, no plugin | Proposed, with `ask_when_needed` |
| --- | --- | --- | --- |
| Edit, build, test in the repo | silent | silent | silent |
| Commit | fails on identity | works | works silently (identity readable); asks if `.git` protection is wanted |
| Push, install a dependency | impossible | works | one question, then works |
| `rm -rf src` | silent | silent | one question |
| Plain `-p` from corpd | never waits; cannot leave the workspace | never waits; full access | never waits; returns `blocked` |
| Child agents | sandboxed | sandboxed (explicit bound from the parent) | sandboxed; never ask |

### 5.6 Order and acceptance

1. Tell the truth first (small): fix `src/terminal/run.rs:1338` and `SECURITY.md:20`, show `exec` and `network` in the TUI status line, strip tracebacks from tool errors.
2. Authority record, `--sandbox` and `--network`, default full for sessions a person starts.
3. `host.exec` options, `host.ask`, the TUI modal.
4. The recipe and the rewrite of `approval_gate`.
5. Parity fixes for the `workspace` mode so it stops producing false failures: semaphores, user lookup, readable user-global caches, a loopback listener, AF_UNIX on Linux.

Each step can be accepted with scripted provider replies (`--fixture`, as `tests/full.rs:446-489` does), with no model cost: commit in a repo with a global identity; add a dependency; start a server and call it; push to a local bare remote with and without the recipe; `rm -r` with the recipe answering once, session and deny; plain `-p` with the recipe ending `blocked` without waiting; a child never wider than its parent.

## Files

- `/Users/user/projects/hrns/src/workspace.rs` (exec routing, write checks, witness)
- `/Users/user/projects/hrns/src/task_sandbox.rs`, `/Users/user/projects/hrns/src/task_sandbox_linux.rs` (the boundary)
- `/Users/user/projects/hrns/src/confined.rs`, `/Users/user/projects/hrns/src/task_roots.rs` (file confinement, managed roots)
- `/Users/user/projects/hrns/src/config.rs`, `/Users/user/projects/hrns/src/main.rs` (flags, config, startup)
- `/Users/user/projects/hrns/src/runtime.rs`, `/Users/user/projects/hrns/src/runtime/full.rs`, `/Users/user/projects/hrns/src/runtime/children.rs`, `/Users/user/projects/hrns/src/supervisor.rs` (host API, children)
- `/Users/user/projects/hrns/src/terminal/worker.rs`, `/Users/user/projects/hrns/src/terminal/run.rs`, `/Users/user/projects/hrns/src/terminal/input.rs` (TUI)
- `/Users/user/projects/hrns/lua/core.lua`, `/Users/user/projects/hrns/lua/tools.lua`, `/Users/user/projects/hrns/lua/subagent.lua`, `/Users/user/projects/hrns/lua/workflow.lua`
- `/Users/user/projects/hrns/recipes/approval_gate.lua`
- `/Users/user/projects/hrns/SECURITY.md`, `/Users/user/projects/hrns/docs/product-requirements.md`, `/Users/user/projects/hrns/docs/tier-design.md`, `/Users/user/projects/hrns/site/guide/security.md`