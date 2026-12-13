# Native goal owner: remaining product gap

2026-11-11 source audit, during the frozen batch-yield comparison. No trial source, candidate or budget
is changed by this note. The nine-axis goal remains open.

## Follow-up on 2026-11-12

The isolated `native-goal-owner-20261111` branch now wires the receipt boundary into optional
native queue goal admission and same-session resume. See [implementation status](native-goal-owner-wip-20261111.md)
and `eval/evidence/native-goal-queue-integration-20261112/`. The source audit below records the preceding
state. Ordinary TUI goal creation/status is now connected by `/queue --goal` with explicit limits. Exhaustive
crash-boundary recovery qualification and registered real-model/14-day comparisons remain incomplete.
Native worker quanta now yield within the original cumulative allowance; actual broker exhaustion and
uncertain receipts remain terminal.
A parent-only completion record now permits at-most-once observation/settlement after owner loss.
The evidence separates durable transaction reload tests from actual in-flight SIGKILL coverage; the
narrow live completion/settlement kill window is not directly exercised.
A later controlled live check now exercises that window using normal output backpressure and an
actual SIGKILL, with after-death unsettled-state proof and native same-goal resume. See
`eval/evidence/native-goal-live-recovery-20261112/`; broader recovery and real-model comparisons remain open. Local scripted checks do not establish autonomous work.

## What exists

- `examples/goal.lua` keeps the initial objective and selected lifecycle in the normal Standard/Full
  session. Core checkpoints native partial outcomes at safe boundaries. It chooses neither a new
  admission nor a larger budget.
- `eval/sustained_goal/goal_continuation.py` is explicitly evaluation-only. Its `GoalContinuation.step`
  checks a candidate-selected lifecycle, an external admission guard, cumulative limits and deadlines,
  and delivers the fixed neutral continuation through the original native session. It does not choose
  implementation work. `native_goal.py` checks bounded session state, new revision, canonical outcome,
  a complete clean CLI receipt and matching done event before accepting a lifecycle claim.
- Full has a native daemon and queue. `src/daemon.rs::execute_inner` binds `args.session` to the queued
  job and dispatches general work through `runtime.run(job["prompt"])`; typed pipeline/harness resume
  paths are separate. `daemon.rs` reserves and settles request/token grants and fences owner completion.
  `docs/native-daemon.md` explicitly distinguishes returned jobs from task correctness and says incomplete
  budget-stopped work is not automatically replayed. TUI queue completion follow-up is already native.

A search for goal_v1 in production Rust found no lifecycle consumer. The native general-job dispatch
examined above does not implement the evaluation controller's active/waiting/revision admission contract.
This is a source-scope finding, not a claim that native queue recovery or foreground conversation resume
is absent. Neither a periodic queue job nor an evaluation Python loop is a finished Full goal owner.

## Required integration

Reuse the native queue's workspace ownership, cancellation, fencing and grant settlement, rather than
introducing a separate unbounded runner. Keep one goal and stable conversation identity across iterations.
Expose it through Full's ordinary parent/UI; iterations remain execution records of that goal.

The initial goal is delivered once. Subsequent admitted iterations receive a fixed neutral continuation
or a real external event. The model chooses remaining work, verifies effects and revises its plan. The
owner manages only resources, delivery, waiting and lifecycle. It must not insert solutions, summaries,
grader feedback or new work instructions to compensate for missing candidate memory.

The native owner must check clean process completion and canonical outcome against a bounded persisted
session with a new matching revision. Completed is a candidate claim; user-facing reports must distinguish
that from independently verified acceptance. Active/waiting never replenish the original token/request/
cost/deadline envelope. Unknown spend, incomplete receipts, changed policy, stale revision or unknown effects
must not silently start another iteration. Durable intent, completed receipt and observation recovery must
prevent duplicate side effects after owner loss; process existence must come from the OS, not a saved flag.
Waiting has a reason and bounded due time. No model polling while an external dependency is simply pending.

## Verification sequence

1. Native process/local-provider qualification of initial goal retention, multi-iteration selection,
   exact neutral delivery, wait delivery once, cumulative reservations, exhaustion, cancellation,
   stale/malformed claims, owner SIGKILL at each commit boundary, uncertain effects and honest recovery.
   Fixed responses qualify the mechanism only; they are not autonomous-work results.
2. A new preregistered real-model calibration using the native owner, the same task/model/resource and
   total budget contracts as comparator harnesses, independent checkpoints and all failures retained.
   Record useful changes and regression, not invocation count or elapsed time as progress.
3. After task amount and budget are calibrated, register the real 14-day trial before any calls. It
   must require useful autonomous work between events and after failure/restart/compaction. Report
   model/tool work, necessary waiting, final acceptance, regressions and full consumption separately.
   No-model uptime or a small task followed by days of waiting cannot satisfy the requirement.

Do not start a second paid campaign while the current frozen campaign is live. Use its failures and
measured consumption to determine the next bounded experiment; do not revise its envelope after outcomes.
