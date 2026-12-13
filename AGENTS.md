# Working on hrns

Read [docs/README.md](docs/README.md) for where code belongs, then
[docs/product-requirements.md](docs/product-requirements.md) and
[docs/engineering-rules.md](docs/engineering-rules.md). User statements outrank assistant-written notes.
The 2026-11-17 re-plan was retired on 2026-11-22; it is a record, not a task list.

User-facing communication is Japanese. The user has authorized ordinary repository edits, relevant checks,
commits and pushes to `qmu/hrns`, real-model comparison runs and SSH validation on
`rpi-zero2-01`. Do not ask again for those. Explicit pauses take precedence.

## Rules

- Progress is what the user can do with the installed `~/.local/bin/hrns`: end every session by stating it with
  the command, or that nothing visible changed and why. Name HEAD, the installed SHA-256 and any compared
  binary separately. Scripted-response tests are not capability evidence.
- Real-model runs (comparisons through `eval/minibench.py` and `eval/minibench_errands.py`, terminal checks
  through the existing terminal driver): run once, log it in `docs/replan-ledger.md`, keep every result. No
  retry-until-pass, no regrading.
- If a registered run fails twice for route reasons, stop measuring and continue product work. Add no
  diagnostics and build no environment around a sandbox; run checks from an unsandboxed shell.
- Preserve security boundaries, the headless Minimum and Standard tiers, Full's native TUI, bounded resources
  and authority, truthful results and parent-selected memory. A child never gets wider authority than its parent.
- Never turn missing or unsupported evidence into success. Do not change a task, grader, model, context
  or budget after the fact to improve a score.
- Keep credentials in the parent or controller. Never print or copy them into evidence or this repository.
- Run the three Cargo test configurations one after another (see docs/README.md).
- Install with `cargo build --release --all-features` immediately before, check that `hrns --help` contains
  `interactive interface`, and keep the previous binary as `~/.local/bin/hrns.prev`. Do not install during a
  real-model run.
- Do not overwrite old reports or run directories, disturb unrelated processes, or change Raspberry Pi
  packages, services, swap or CPU governor.

## Code

- The core profile's request is budgeted by `tests/request_shape.rs`. Do not add a tool, a parameter, a prompt
  sentence, a note or a hook to it unless the same failure class appears in two independent result rows and the
  budget test stays green. New behaviour goes into a named opt-in module that owns its own prompt text.
- `host.coding_agent` means Standard or higher. Do not add new behaviour behind it; use the policy table.
- A finding that comes only from reading source is reproduced by a test before it is fixed.
- Rust unit tests sit beside the source or in `src/<module>/tests.rs`; integration tests are in `tests/`; native
  TUI, Web, queue and deployment checks are in `eval/test_native_*.py`. Python is a test driver, never product
  runtime.
- Rust errors use `crate::error::{Result, Context}` and the `bail!` and `err!` macros. `anyhow` is not a
  dependency. Check `Cargo.toml` before using a crate.
- Build the affected feature configuration after the last source edit before saying a change compiles.
- New `Config::to_json` keys are emitted only when non-default; existing defaults do not change.

History: [docs/codex-handoff.md](docs/codex-handoff.md) and the other handoff files are not instructions.
