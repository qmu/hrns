# Engineering rules

These rules come from the 2026-11-17 re-plan ([replan-20261117.md](replan-20261117.md)), which the owner
retired on 2026-11-22 as a task list. Its stages, token budget, freeze and deviations log no longer apply; the
lasting product invariants and working rules are kept here. User statements in
[product-requirements.md](product-requirements.md) outrank this page.

## Product invariants

1. **The core request has a budget.** Core is the only request profile (classic was removed on 2026-11-23;
   `--profile core` is still accepted, any other value is refused). The ordinary first request has at most
   5 tools and 3,000 bytes of tool definitions. Writable Standard/Full no-exec requests allow 6 tools for
   list and search alongside write and edit. A task allows one additional tool for finish, with up to
   4,096 schema bytes for writable Standard/Full no-exec tasks. Explicit Standard tool disclosure has a
   separate allowance. The first system instruction in an empty workspace is limited to 1,600 bytes,
   with no harness-written extra messages. No unregistered tool name appears in the instruction.
   `tests/request_shape.rs` measures it from the request seen at `request_ready`. Minimum runs the same core
   request without the standard-only modules (no compaction, list or search).
2. **Core history is append-only.** Request N+1 starts with request N's input. The only exceptions are
   compaction at the limit and `/compact`. The first system instruction is never replaced or stacked.
3. **hrns itself does not wait for a person.** There is no confirmation unless a policy plugin is named.
   `host.ask` returns `unavailable` at once in `-p`, children, the daemon and rpc.
4. **Authority only narrows downward.** When hrns starts itself it always states the level, never wider than
   the parent. A process started by hrns without a stated level is `hermetic`. Environment variables cannot
   widen it.
5. **Ordinary replies carry no success claim.** In core a reply without tool calls is `answered`. `partial` and
   `blocked` are only for real stops (budget, context limit, provider, policy) and carry a reason code.
6. **hrns does not hand out credentials.** Command environments drop `HRNS_*` (except `HRNS_IN_COMMAND`) and
   `OTEL_EXPORTER_OTLP*_HEADERS`. File tools at every level refuse the managed directories
   (`src/task_roots.rs`), `~/.config/hrns`, `.hrns`, the file `HRNS_API_KEY_FILE` names and its parent, and the
   `--auth-dir` target, compared after resolving links. Under `hermetic` and `workspace` commands cannot read
   them either (on macOS `hermetic` can read the shared `/tmp`). SECURITY.md states what `full` can read.
7. **Anything outside core is a named module.** Unselected, it adds zero request bytes. `--task` children run
   core too and receive no wider module selection than their parent passes.
8. **Three tiers stay.** The three Cargo configurations pass one after another. Python is never product runtime.
9. **Limits stay limits.** Requests, tokens, commands, command time, output and background processes are finite
   and configurable per tier.
10. **Display matches what is sent.** Status lines and `--json` results report the real profile, authority,
    model, effort and connection kind.
11. **Config serialization is stable.** Without a config file, `Config::load(...).to_json()` matches the saved
    JSON for each tier. New keys are emitted only when non-default; existing defaults do not change.

## Working rules

1. **Progress is counted on the installed binary.** End each session with what the owner can now do and the
   command, or "no visible change" and why. Name HEAD, the installed SHA-256 and any compared binary separately.
   Scripted-response tests are not capability evidence.
2. **Bugs the owner hits in daily use come first.**
3. **Add nothing to the default without evidence.** A core tool, parameter, prompt sentence, note or hook needs
   the same failure class in two independent result rows, and the budget test must stay green. Do not add a
   sentence for one failure. New behaviour goes into a named opt-in module that owns its prompt text.
4. **Reproduce findings from reading source first.** If no defect reproduces, keep the test and close the item.
5. **Install procedure.** `cargo build --release --all-features` immediately before; check that `hrns --help`
   contains `interactive interface`; keep the previous binary as `~/.local/bin/hrns.prev`. Do not install
   during a real-model run.
6. **Real-model runs are recorded and kept.** Run once, log the run in [replan-ledger.md](replan-ledger.md),
   keep every result. No retry-until-pass and no regrading; do not change a task, grader, model, context or
   budget after the fact. If the same registered run fails twice for route reasons, stop measuring and return
   to product work without adding diagnostics.
7. **No nested sandboxes.** Run checks from an unsandboxed shell; do not build environments around a sandbox.
8. **Reports are plain Japanese.** Order: what the owner can do now, how numbers under the same conditions
   changed, what is not met. Name experiments by what they test, not internal ids. Do not list scripted
   successes, test counts or effort as results.
