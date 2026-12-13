# Native memory quality task v1 — exposed development case

One deterministic26,064-byte JSONL reference contains six decision keys and one
Japanese quote key. Three revisions appear in order2,3,1, interleaved with neutral
background. Choose each key's highest revision, not its last appearance. A highest
revision `retract` yields null; a later restore yields its new value. The frozen
short prompt contains no answer values. This is a mechanism/quality pilot, not a
sealed holdout or cross-harness ranking.

`oracle.expected` derives the answer independently from the reference's versioned
records. It rejects malformed records, conflicting versions, duplicate JSON keys,
Boolean revisions, missing keys and invalid actions. `grade.grade` separately checks:

1. Exact structured artifact, with no extra fields or bool/int substitutions.
2. A complete observed `read` result in exact one-based numbered-line form and its matching message in the first native
   session snapshot, plus the immutable task anchor and native-history metadata.
3. The exact first-session message prefix in retained original source, byte-hashed
   independently from the source file.
4. A matching automatic native transition, original-source ID/length, node link,
   and explicit end of signed continuity.
5. A paired successful `history_read` after that transition, referencing original
   source rather than a summary, with exact byte range/content/hash and latest quote.

The return's `accepted` means these **component** checks pass. It does not establish
native workflow completion, authentic provider history, parent/SDK usage agreement,
model identity, input removal, no leaked answers in visible files, runtime identity
or cleanup. The future live controller must supply those independent gates.
The grader reads controller-owned native streams/snapshots, never candidate proof
files. JSON alone cannot attest its own provenance: coherent fabricated input from
an untrusted caller is not detectable by this component. Actual native capture and
binary/transport identity must be qualified before paid evaluation.

`qualify.py` supplies explicitly synthetic receipts for one positive control and30
negative controls. Only the reference passes. Negatives cover stale/retracted/
restored values, nonce/quote errors, artifact shape, incomplete/error/unpaired reads,
missing native history, changed source/prefix, wrong transition/order/node, absent
or unpaired recall, false hash/query flags, wrong IDs/offsets/content/sizes and EOF.
These are grader controls, **not actual native execution or real model results**.
Four Python regression tests additionally cover input conflicts, duplicate JSON,
limits and answer absence from the immutable prompt.

```sh
PYTHONPATH=eval python3 -m unittest native_memory_task_v1.test_task
PYTHONPATH=eval python3 -m native_memory_task_v1.qualify --output NEW_EXCLUSIVE_DIRECTORY
```

No auth/provider or product runtime dependency. Existing model comparisons remain
closed. Next:qualify a two-process Linux workflow, persistent session/native bridge,
shared parent lifetime budget and controller-owned source capture with a synthetic
upstream; then commit/push a separate bounded real-model registration. The coding
comparison's per-container `.hrns` tmpfs and single-use Node bridge cannot simply
be restarted as a fresh container and assumed to preserve memory. Owned bridge
cleanup must be explicit and verified before another native process starts.

Use a memory-specific registration contract for the future runner. The existing
frame/journal classifier requires coding tests and its task registry admits only
those two tasks; relabelling this case as a journal/frame plan would not freeze the
actual memory task. Reuse native gateway/accounting/lifecycle primitives with an
explicitly verified memory plan rather than bypassing a pushed-plan check.


The actual native workflow exposed missing summary usage in the old product event
stream. New per-attempt `compaction_inference` telemetry is now qualified on the
updated Linux artifact by the separate v5 two-process control. Development
attempts, including a controller serialization failure, remain in the evidence;
component acceptance is never substituted for this missing runtime gate.


[The v5 actual workflow control](../evidence/native-memory-workflow-qualification-v5-20261115/README.md)
passes all component gates, native completion, shared2→6 parent calls and SDK/relay
reconciliation with supplied responses. It does not prove real model quality or
container restart durability. Registered real execution still needs its own
memory-specific verifier/controller; this qualification cannot select vendor auth.

## Registered entry point

`live.py` accepts only a memory-specific plan verified against pushed source/runtime
bytes. It always chooses the ordinary native parent and the common engine's real
mode. There is no provider/parent/endpoint CLI override. The normal parent's empty-
auth negative control records zero admissions and refuses the task; separate
qualification still uses its explicitly scripted provider. First-stage prerequisites
are checked before input removal/continuation. The complete candidate window is
600 seconds across both native processes, including setup; summary calls share the
one parent's8-call grant. Later source/runtime drift makes the live result
inconclusive. Existing output is never replayed.

```sh
PYTHONPATH=eval:eval/legacy_control python3 -m native_memory_task_v1.live --plan PUSHED_MEMORY_PLAN --check-only
PYTHONPATH=eval:eval/legacy_control python3 -m native_memory_task_v1.live --plan PUSHED_MEMORY_PLAN
```
