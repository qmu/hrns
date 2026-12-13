# Refactoring review, 2026-11-04

Codex was unavailable (ChatGPT usage limit until 2026-11-07 12:34), so this comes from an independent Claude
read-only audit, checked only where noted. The Codex review below is still to be obtained.

## Done

- Tests of `terminal.rs` and `daemon.rs` moved to `src/<module>/tests.rs`.
- Token-exhaustion partial record is no longer Full-only.
- CI runs all three tiers. Running the default build found three Full tests wrongly running under Standard.
- Stale `allow(dead_code)` on `coordinator` removed; the one unused method is test-only.
- [Documentation map](README.md) and a status note on `tier-design.md`.
- Agent instructions unified in `AGENTS.md`; `CLAUDE.md` removed (Claude Code reads `AGENTS.md` when no `CLAUDE.md` exists).

## Done in the second pass

- Queue-continuation prompts are in `src/queue_continuation.rs`; `terminal.rs` and `daemon.rs` are split into submodules;
  Full-only Runtime code is gathered in `src/runtime/full.rs`; `runtime` tests are in `src/runtime/tests.rs`.
- Token-budget refusal is a flag (`host.token_budget_refused`), not a text match in `core.lua`.
- Historical docs are in `docs/history/`. `--help` lists only what the build has; a broker rejection names the differing fields.

## Done in the third pass

- `terminal/run.rs` is split on a `Tui` state struct; its longest function is `idle_command` (206 lines). `Runtime::build` is
  split into per-domain registration functions on a `HostContext`; it is now 254 lines, the longest in `runtime.rs`. Registration
  order is unchanged. An `Owner` handle replaced per-closure dispatch `cfg` pairs: `cfg` lines in `runtime.rs` went from 127 to 110.
- `h.argv_name` and `h.shell_script` in `core.lua` hold the shared command mechanics. Each classifier keeps its own policy, and a
  table test in `src/runtime/tests.rs` passed on the old classifiers before the change. Fixtures with a stub `hrns` load the helpers.
- Dead `perl` branch removed, broker rejection message tidied, the `CLAUDE.md` link and a stale path in the architecture review fixed.

## Still open

- `docs/codex-handoff.md` stays in place; `eval/` scripts and `AGENTS.md` name it. `eval/make_hrns_selfhost_tui_plan_v2.py` and
  `eval/make_native_tui_six_stage_live_plan.py` name `src/terminal.rs` as plan input and need review before reuse.
- `--lua-dir` overrides must now include the two helpers if they replace `core.lua`.

## TUI check of the splits

The startup catalog lock bug is fixed (`3ea963a8`). `test_native_tui_composer` passes 8 of 8. `test_native_terminal` was run one
test at a time with a 45 s limit against both the split code and the pre-split code (7985653d plus the lock fix only):

| Build | Pass | Fail | Timeout |
|---|---|---|---|
| Pre-split | 70 | 81 | 1 |
| Split | 71 | 81 | 0 |

No test passed before and fails after. One timed out before and passes after. So the 81 failures predate the splits.

Most wait for screen text the TUI no longer prints (`MESSAGE` 16, `常時稼働親を起動し` 15, `▶ exec` 9); 10 gave no error line within
a 20 s rerun. They are not yet triaged one by one, and some may be real bugs: this suite was not being run and hid the lock bug.
Other `eval/test_native_*.py` were not run. Triage the 81 next.

## Moved to Standard (user decision, 2026-11-04)

Verification and truthful-completion behaviour, batched tools, `apply_patch` and `project` now follow `host.coding_agent`
(Standard and Full). Standard children (`--task`) keep their small system prompt and summary input, because the parent
chose their context. Standard's default budget became 2M tokens, 200 requests and 200 turns after rounds 37 and 38. Open: `activate_candidate` exists only in Standard; confirm intent.

## Request for Codex (after the limit lifts)

Run read-only: `codex exec -s read-only -C <repo> "<the text below>"`

> Review this harness for refactoring, ranked by value versus risk with file:line evidence. Read docs/README.md and
> docs/product-requirements.md first, then this file, and say where you disagree with it. Cover: features gated to Full
> that belong in Standard and the reverse; policy in Rust that belongs in Lua and mechanism in Lua that belongs in Rust;
> whether Minimum meets its purpose; module seams; stale docs; test gaps per tier. State what you verified and what you inferred.

## Native test sweep, 2026-11-05 (macOS, fixtures only)

`eval/test_native_terminal.py` passes 152/152. `eval/test_native_cloud_pipeline.py` passes 34 and skips 6 (they need a
pipeline tool image) with `HRNS_SECRET_BIN=target/debug/hrns`; its default binary path can be stale, so set it. Its Web
queue tests now hold jobs with a test policy instead of SIGSTOPping the parent, which would lose its 5 s lease. The
skipped six-step Web queue tests still SIGSTOP the parent and were not changed or run. Not exercised here: tests needing Docker images, Playwright or Chromium, a
pinned OpenCode or Codex binary, real sshd, or Linux. A file without a `__main__` guard runs nothing under
`python3 file.py`; use `python3 -m unittest`.
