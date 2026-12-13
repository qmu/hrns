# Native goal owner work in progress

Qualification worktree (removed after clean integration): ~/Library/Caches/agent-worktrees/hrns/native-goal-owner-20261111
Branch: native-goal-owner-20261111, based on 6d473310.

The receipt boundary and experimental queue integration were merged into the working branch on
2026-11-12 (0878298a). This is not a finished native Full goal workflow: further qualification and real-model comparison remain open. The receipt/session boundary compiled and passed checks only after
the frozen batch-yield comparison finished. Its binaries and source manifest were not changed.

Implemented first boundary: Full Runtime captures only its root session's finish event, resets the receipt
per run/resume, and permits a goal claim only after a successful synchronous return and dispatch-fence check.
Strict private storage reads use a 2 MiB bound, reject duplicate JSON keys/checkpoint slots and changed
metadata. The typed goal validator compares original objective, session, new revision, canonical outcome,
lifecycle and exactly one matching finish receipt. Budget stops are terminal rather than renewed authority.
Negative tests cover stale/mismatched state, duplicate receipts, invalid waiting, stale successful snapshots
after a failed run, and duplicate JSON. Focused tests passed 3/3. Sequential full configurations passed
Minimum 150, Standard 316, Full 797 with 12 ignored; a final Full build succeeded.
See eval/evidence/native-goal-receipt-boundary-20261111/. Real-model calls added by these checks: zero.

Queue integration is now under qualification (2026-11-12): optional strict `job.goal` bounds,
stable goal/session identity, native resume, cumulative main/fan/decision requests and token threshold,
bounded per-iteration deadlines, durable wait with workspace release, and conservative unknown receipts.
One local HTTP-provider end-to-end check passed: initial goal once, wait, parent replacement, side job,
then same-session resume and claimed completion within the original two-request envelope. This is scripted
mechanism evidence, not autonomous task acceptance. The first failed check is retained: generic partial
nudging overrode explicit waiting; policy now respects that waiting selection.

Ordinary Full TUI creation/status is connected by `/queue --goal` (2026-11-12); see the TUI evidence directory.
Still required: complete owner-loss boundary qualification, then preregister real-model comparison. Iterations are execution records of the
same goal, not new agents. Product token bounds are pre-request thresholds and may overshoot on the final
request; they are not a hard monetary wallet. A registered paid evaluation still needs its external shared
reservation wallet. No new real-model calls have been made for this queue integration.

A simple while-loop holding the Runtime and workspace lock for a long wait does not complete that design.
After native integration, qualify failure boundaries with local providers and then preregister real-model
comparison. Mechanism tests, the present evaluation-only controller, and cron uptime are not long-term
business-goal acceptance or multiweek evidence.

The original work/native-goal-owner-20261111 push was rejected because remote branch work conflicts with that ref directory. The branch was renamed; source implementation and unvalidated status are unchanged.

Queue integration regression (2026-11-12): sequential Minimum 150 and Standard 316 passed.
Full passed 800 with 12 ignored using `--test-threads=4`, followed by a successful Full build.
The preceding default-parallel Full run failed one unchanged enrollment test observing `in_progress`
instead of `ready`; its log is retained, and the known concurrent-fork/flock behaviour is a possible
cause, not a proven diagnosis. Earlier queue admission regressions and the partial-nudge fixture change
are also retained. See the evidence directory for Python daemon/partial-finish qualification results.

After integration, the ordinary working checkout also built Full successfully. The qualification worktree
was clean, had no remaining processes, and all commits/evidence were merged and retained before removal.

TUI integration evidence: eval/evidence/native-goal-tui-20261112/. Five explicit limits are required;
job details show cumulative usage, bounds, reason and claim status. Scripted PTY checks qualify the
ordinary startup path only, not autonomous reasoning or endurance.

Budget-quantum follow-up (2026-11-12): the native owner now installs `lua/goal_quantum.lua` only for
explicit native goal jobs. Worker request/token exhaustion yields before another provider dispatch;
turn exhaustion yields after a completed tool batch. A preparation/compaction boundary is checked too.
No budget failure is reinterpreted: actual broker budget outcomes keep their terminal blocked mapping,
and uncertain usage/effects still stop. Rust settles usage and checks the original cumulative request,
token threshold, iteration and deadline envelope before granting the next quantum. Existing standalone
and frozen evaluation policies are not opted into this native scheduling policy.

See eval/evidence/native-goal-quantum-20261112/ for checks and retained development failures. This is
mechanism qualification, not autonomous work, efficiency superiority or endurance evidence. Owner-loss
crash-boundary qualification and preregistered real-model/14-day comparisons remain required.

Native completion observation follow-up (2026-11-12): goal jobs now stage a parent-only completion
record after the synchronous Runtime/goal receipt succeeds and known usage is captured, before the
financial queue transaction. The record binds the original descriptor, cumulative progress, grants,
epoch, producer PID/generation/node and parent policy identity. New-generation observation settles
that record without running tools, retains a receipt digest/producer identity, and removes the pending
record in the same atomic transaction as settlement/lifecycle publication. Wait due time is based on
the original completion time. Missing/mismatched/uncertain records do not authorize reentry, and an
accounting fault remains unknown with no automatic continuation.

Evidence: eval/evidence/native-goal-receipt-recovery-20261112/. Durable queue transaction tests cover
recovery and at-most-once settlement; the process test kills a daemon during an in-flight inference
following an observed write. The exact live SIGKILL window between completion-record persistence and
settlement is not directly injected; do not claim that window's process-level fault test passed.
Registered real-model comparisons and actual multiweek goal pursuit remain required.

Live completion-window follow-up: eval/evidence/native-goal-live-recovery-20261112/ now directly exercises
the previously untested process window. Normal stdout backpressure pauses the parent after durable
completion staging; a real SIGKILL is followed by another snapshot proving settlement is still pending.
A replacement observes once, then resumes the same goal/session within unchanged original limits.
The controlled records retain three local HTTP exchanges, one write event, process exit and queue
pre/post states; the offline verifier reruns no candidate. Earlier unexercised-window statements describe
the preceding evidence set and are not rewritten. Broader crash/effect reconciliation and registered
real-model comparisons remain required; no autonomous task, multiweek or comparative-rank claim follows.
