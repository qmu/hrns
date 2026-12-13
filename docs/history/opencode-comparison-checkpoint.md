# Fixed OpenCode comparison checkpoint — 2026-10-22

One registered development batch compares native OpenCode **2.1.1**, fingerprint
`2f6fe5c3cf1e7827a93b14c7b07117ef0cde776c32613b0aae70c15e4780f271`,
with frozen hrns ARM64 worker
`9b9cc585e250080f390f8e7ecb8eb712e95cbebc710b9d2bb5049e2aa26c5ad4`.
Model/effort/verbosity are gpt-6-luna / low / low. Each frontend/task gets one
attempt, 12 requests, a 48,000-token pre-request threshold and 180 seconds.

| Task | OpenCode requests / tokens | hrns requests / tokens | Normal task completion: OpenCode / hrns |
| --- | ---: | ---: | --- |
| Multi-file Rust repair | 7 / 40,239 | 12 / 28,160 | Yes / **No: request budget exhausted** |
| Faulty expiry boundary | 8 / 37,145 | 7 / 11,250 | Yes / Yes |

All four resulting artifacts pass independent grading: seven behavioral checks
for each Rust artifact and four for each boundary artifact. **Artifact acceptance
is not task completion.** hrns Rust edits correct code but makes its final edit on
the last response, then cannot verify that edit or return normal finish. The
bounded host-stop handoff reports those limits rather than claiming acceptance.
That trial remains a failure; it was not retried or relabeled after grading.

All four have matching model/route receipts, non-estimated usage and confirmed
cleanup. Aggregate spend is 34 requests / 116,794 tokens, below registered caps
of 48 requests / 192,000 sum pre-request thresholds. Terminal overshoot is retained
by the reports. Native compiler/node/search fingerprints and OpenCode binary match
the fixed historical reference. No updates were installed.

This is public development evidence, not a blinded or statistical equivalence
result. Native OpenCode runs with its native tools on the larger macOS host;
hrns uses a bounded Linux ARM64 worker and separately bounded tool containers.
Prompts, tool schemas, compilers and controllers differ. Token counts are not
prices, and wall times are not controlled speed measurements. This batch neither
measures narrow-source reads nor proves causal effects of optional artifacts,
which are disabled here. Fixed native coverage now includes three named cases
with the historical correct no-change control; five cases remain uncovered.

## Next correction

Rust's diagnostic trace repeats exact root-list arguments at requests 1 and 3,
before recorded mutations. A read repeats at requests 2 and 9 after mutations;
that later reread may be justified. Argument IDs do not prove result equality.

Standard guidance now explicitly says `list` is recursive and recommends reading
known paths directly. Verification feedback prefers documented entry points
already in context while retaining inspection when evidence is absent, clipped
or may have changed. This is one general rediscovery hypothesis, not fixture
paths, permissions, a cache or a budget increase. Normal tool behavior and honest
partial/blocked reporting remain. The changed guidance is **not model-validated**
yet; it needs a newly frozen worker. Existing success/failure records remain.

Evidence: `eval/evidence/opencode-current-comparison-{plan,interpretation}-1.json`,
`opencode-reference-expansion-development-1.json`, and
`artifact-worker-{repair,diagnostic}-development-1.json`. The source archive and
all individual preregistrations are retained alongside them.


## Guidance-only followup

New worker `218832...` was separately registered for Rust repair and the rotating
correct no-change control. Rust returns honest partial completion on request 12
but leaves required implementation work unimplemented, so artifact acceptance
also fails. The control completes without source changes. The guidance has not
met its target, and no causal quality improvement is claimed. Both observations
and the earlier artifact-correct budget failure remain retained. This was not a
fresh native OpenCode pair. See `discovery-guidance-feedback-interpretation-1.json`
and [execution context diagnosis](../execution-service-context.md).
