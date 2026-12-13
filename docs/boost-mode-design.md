# Design ticket: opt-in boost mode

Status: features 1 and 2 implemented (2026-10-23, `lua/boost.lua`, config `"boost": true`);
features 3 and 4 remain proposed. The user approved the direction. First batch run on
2026-10-23: boost repair-compat 3/3 pass (`eval/evidence/repair-compat-boost-interpretation.json`),
default-configuration milestone eight-5 4 pass / 1 fail / 2 inconclusive / 1 not_exercised
(`milestone-eight-5-interpretation.json`).
The goal stays the same: run many hrns agents on a Raspberry Pi Zero 2 W.

## Problem

Hard tasks mostly fail because they run out of model requests. repair-compat, for
example, has a parent budget of 12 requests and often uses all of them on spread-out
reads, edits and checks. hrns cannot raise that budget. It can spend more local CPU,
memory, exec and I/O to save requests, and today it barely uses those.

Evidence that opt-in levers work:
- repair-compat passed 3/3 with `partial_reminder` and `completion_review` on
  (`eval/evidence/repair-compat-shared-review-interpretation.json`).
- Extension creation became stable at 3/3 after the common `h.fit_pair` helper was added
  (`parent-inspection-feature-fitpair-v6-interpretation.json`).

## Design

- The default (Minimum and Standard) stays as it is: lightweight, same Pi footprint, no
  new eager I/O.
- A `boost` mode is one config switch (proposed: `"boost": true`), off by default and
  inherited by children like the existing options. It is built only from common Lua API
  plugins, for example `lua/boost.lua`, loaded when the switch is on.
- Every boost feature has an explicit byte, time or count bound.

Boost features, in priority order:
1. Auto-check after edits. When exec is granted and a response changed files, re-run
   the most recent successful check command (argv recorded from the `exec` tool) before
   the next model request, and attach a bounded result as a system note.
   - Costs local exec only; saves 1–3 model requests.
   - Bound it with a timeout, an output cap and at most one auto-check per response.
   - Never invent a command; with no prior check, do nothing.
   - Hook point: `tool_end` events (`lua/core.lua`, around the `h.emit` of `tool_end`)
     plus `before_request`.
2. Reviews always on: `partial_reminder` and `completion_review`. They already go
   through the shared `h.finish_review` (`lua/tools.lua`), which also gates
   `plan.finish`.
3. Small-file prefetch: attach the contents of small text files (for example ≤2 KB each,
   ≤8 KB total) to the task orientation note.
   - This conflicts with read-minimal tasks such as narrow-context, which is why it is
     boost-only.
4. Wider output and context: larger `tool_output_bytes` and orientation limits, within a
   stated memory ceiling.

## Implementation notes (features 1 and 2)

- `src/config.rs` parses `"boost"` (boolean, default false). Children inherit the parent
  `Config` clone, so the switch propagates like the other options.
- `src/runtime.rs` loads `lua/boost.lua` after the preset modules and before `--plugin`
  files, in both builds; it enters the harness revision fingerprint. `--lua-dir` can
  override it like the other built-in texts.
- `lua/boost.lua` sets `partial_reminder` and `completion_review` on the live config
  (feature 2) and registers `tool_end`/`before_request` hooks (feature 1):
  - A successful `exec` whose argv `h.check_command` recognizes (direct runner such as
    cargo/node/npm/python/pytest/go/make/rustc/tsc, a `sh -c` script naming one, or
    `sh file.sh`) is remembered per root session. Unknown forms, including other shell
    scripts, are never rerun.
  - A successful `write`/`edit` marks the response as changing files. Before the next
    model request, when exec is granted, the remembered command runs once with a 30 s
    cap (or the model's smaller timeout) and a 2 KiB note is attached as a system
    message. The run is an ordinary `host.exec`, so it is counted in the shared command
    budget and the child effect ledger, and it emits an `auto_check` event.
  - One auto-check per response; a repeated hook pass (live boundary, compaction)
    reuses the note. Subagent states never trigger it.
- Tests: `boost_auto_check_reruns_last_check_after_file_changes` and
  `boost_without_prior_check_runs_nothing` in `tests/child.rs`.
- The evaluation harness accepts `"boost"` in `worker_options`
  (`eval/run_child_development.py`).

## Evaluation (follow CLAUDE.md)

- Each feature is a new versioned profile. Commit and push a preregistered plan before
  inference. Keep boost records separate from default-configuration records.
- Stability criterion: 3 preregistered runs, all pass.
- First batch: boost features 1+2 on repair-compat, plus a default-configuration
  regression (eight-case milestone) to show the default did not change.
- Pi Zero 2 W: measure default and boost separately with `eval/run_pi_live.py`
  (`pi-live-task-plan-3.json` is registered but not run yet). Report worker RSS and the
  number of concurrent agents that fit.

## Known limits

- The original parent-handoff stronger check is structural and boost cannot fix it. It was
  closed by user decision A
  (`eval/evidence/parent-handoff-original-stronger-closure.json`).
- Auto-check needs exec; Pi runs without exec benefit less.
