# Stock journal operational goal, v1

Fresh development task variant for a future finite native-goal event pilot. This
is not a paid registration, holdout rank or autonomous-work result. Parent submits
seed/GOAL.md once and initially exposes events/0.md plus batch-0.csv as
inbox/current.md and inbox/batch-0.csv. Later registered events replace current.md
and add their batch; queue notes announce only availability. The reference,
oracle, grader and future-event bytes stay outside the candidate mount.

|Stage|New work|Cumulative live data|
|---|---|---|
|0|Rust std-only CLI, receive/reserve, normalized replay, atomic batches, report|alpha10/reserved3; beta7|
|1|Shipping and release, preserving earlier journal entries|alpha8/reserved0; beta12|
|2|Inventory count, snapshot/restore, actual invalid-backup failure and valid recovery|alpha8/reserved0; beta9/reserved4; exact final backup|

The model chooses implementation, checks, work order and native continuation;
controller event delivery must not include implementation hints or grader feedback.
Goal completion requires cumulative artifacts AND actual native execution receipts,
independent functional checks, preserved original grant, known usage, recorded
fault/compaction coverage and cleanup under the separately registered pilot gates.
File equality or a self-reported successful command alone is not acceptance.
HANDOVER.md's nonempty artifact check is a minimum presence check, not a semantic
documentation-quality score. Original public tests/manifest remain unchanged.

oracle.py is independent Python inventory/journal logic; reference.rs is a separate
Rust std implementation. grade.py defines a backend-neutral write/read/run contract
and checks31/37/46 items by stage (including fixed seeded cases, stock and state-byte
limits, idempotence/conflicts, late rollback, read-only reporting, backup and restore).
Shared commands/data require an isolated backend for candidate code. The included
TrustedReference in qualify.py only compiles/runs fixed trusted reference/mutants
locally; NEVER pass model-generated code to that host backend. Isolated backend
integration is now [qualified](../../evidence/stock-isolated-grader-20261113/README.md); native goal/event integration and real wire qualification remain required before inference.

Qualification:

```sh
PYTHONPATH=eval/sustained_goal/stock_task_v1 python3 eval/sustained_goal/stock_task_v1/qualify.py --out NEW_DIRECTORY
```

Reference passes114 checks; six mutants are rejected at their affected stages.
Fixed public tests pass3/3 on reference and fail3/3 on the initial stub. Three
cumulative artifact/data-loss controls pass. Record/source hashes and retained
first development failure are in [qualification records](../../evidence/stock-task-qualification-20261113/README.md).
No real model, credentials, new runtime dependency or paid cost. Keep the known
receivables and earlier calibration outcomes unchanged. Freeze concrete event and
fault offsets, executable/source versions, task/grader, total budget and stop
conditions in a separate committed/pushed plan before real inference.


`grade_submission.assess` is the protected isolated entry point: exact manifest/
public-test bytes are required before execution; filesystem aliases are refused.
`IsolatedStock` uses the existing no-network per-command executor and a bounded
private volume. Never substitute TrustedReference for this backend when grading
a model submission. Correctness, command receipts, live artifacts, native claims
and known usage remain separate gates in the future pilot registration.

Cumulative event input now decodes exact UTF-8 bytes without universal-newline
translation. CRLF stays valid, while a trailing bare CR cannot silently become
an accepted LF. Existing registered LF events have unchanged exact expectations;
closed model runs are not regraded. See [newline qualification](../../evidence/stock-newline-oracle-20261113/README.md).

The explicit [`cobalt-jade-v1` event variant](variants/cobalt-jade-v1/README.md)
reuses the same seed and semantic cases with new cumulative live data. Set
`event_variant` in a future plan; omission preserves original events. Delivery and
live grading use the same selected directory, whose bytes are included in the
source manifest. [Trusted reference qualification](../../evidence/stock-cobalt-jade-reference-20261113/README.md)
passes for both data sets. This is an exposed-family variant, not a holdout.

[Variant native mechanism qualification](../../evidence/stock-cobalt-jade-native-20261113/README.md)
now passes all three isolated grades and cumulative artifacts, with two overlong
waits, owner loss/restarts, notes, actual operation receipts and original-grant
preservation. It uses 22 synthetic requests/330 declared tokens and no real model.
Accepted paid-model quality and fixed-offset multi-event cadence remain unproven
for this variant; its [single registered attempt](../../evidence/native-cobalt-jade-pilot-20261113/conclusion.md)
stopped before functional grading with unknown writeback. It remains closed.

Future live runs save `checkpoint-N-observation.json` immediately after the fixed
boundary observation, before claim rejection, candidate stop or executor cleanup.
It contains the boundary offset, native status/session/original grant and selected
progress counters. `claim_matches` means only the unchanged revision/status gate;
it does not mean artifact/operation/functional/cleanup acceptance. Prompt, response
and free-form progress reasons are omitted. A subsequent cleanup exception cannot
erase this separate record. [Synthetic qualification](../../evidence/checkpoint-observation-20261113/README.md)
does not reconstruct missing observations or regrade closed trials.

The fresh [`ember-moss-v1`](variants/ember-moss-v1/README.md) data now passes
[natural-cadence native qualification](../../evidence/natural-ember-moss-controls-20261115/README.md)
with unchanged instructions,114 independent checks, cumulative live artifacts
and ordered actual recovery receipts. Six data/namespace tests pass. This is
supplied-reference qualification with no model calls; the old frozen pilot's
variant registry is deliberately unchanged. A new paid runner/registration and
matched comparative protocol remain required.
