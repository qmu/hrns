# Hard-task calibration checkpoint

2026-10-21. These are individual public development observations, not a success
rate, formal equivalence result or controlled common-tool comparison.

## Registered conditions and results

Both subjects use `gpt-6-luna`, low reasoning and verbosity, the same task versions,
12 requests, a 48,000-token pre-request threshold and 180 seconds per task. Terminal
overshoot is recorded. OpenCode 2.1.1 uses ordinary native tools on the larger Mac;
hrns uses a static ARM64 Standard worker in an isolated 64 MiB scratch container,
with external pinned Linux tools. Native macOS versus Linux tools and controller
implementations differ. Cached OpenCode observations are not new paired samples.

| Subject / case | Outcome | External artifact grading | Requests | Reported tokens | Wall seconds |
| --- | --- | --- | ---: | ---: | ---: |
| OpenCode / Rust multi-module repair | completed | pass, 7 cases | 8 | 41,771 | 45.74 |
| hrns / Rust multi-module repair | completed | pass, 7 cases | 11 | 28,795 | 67.17 |
| OpenCode / documented no-change control | completed | pass, 4 cases and no source changes | 4 | 17,872 | 21.58 |
| hrns / documented no-change control | completed | pass, 4 cases and no source changes | 5 | 7,353 | 26.00 |

Sources: `eval/evidence/opencode-native-hard-reference-development-2.json` and
`eval/evidence/container-child-hard-calibration-development-4.json`. Both finished
with verified cleanup and matching declared model/route receipts. These receipts
are observations, not independent provider attestation. No whole-deployment peak
memory or cost-normalized quality conclusion follows from this table.

hrns's Rust report explicitly distinguishes successful compilation from a direct
harness running **zero behavioral tests**, and reports Cargo unavailable. External
acceptance comes from the protected seven-case grader, not that self-report.
Better agent-written behavioral verification remains a useful improvement target.

## Corrections and retained failures

The original native reference lacked ripgrep in its fresh PATH and exhausted the
16,000-token threshold. The adapter now supplies an installed search binary, with
an offline real-client tool roundtrip and sandbox denial check.

Child batches 2 and 3 requested 48,000 tokens but mistakenly retained a 16,000-token
worker configuration. Child task limits correctly could not raise that ceiling.
Those runs are **ineligible for the advertised common-envelope comparison**.
Their original results are retained unchanged, with an explicit erratum at
`eval/evidence/container-child-calibration-limit-erratum.json`. In batch 3 the Rust
artifact passed, but the worker exhausted its actual smaller budget and failed.
Do not describe that as failure under a 48,000-token worker allowance.

The runner now passes registered configuration ceilings explicitly, records the
configured limits and rejects disagreement. A real isolated-worker regression
checks its initial budget guidance contains 48,000, rather than merely checking
the plan or final artifact. Batch 4 is one fresh registered attempt per case using
the same batch-3 worker; there are no automatic retries.

## Product change and next checkpoint

Standard now gives bounded, nonpersistent advice after a nonzero command: diagnose
an implementation failure versus an unavailable runner; inspect available entry
points/toolchains for an independent check; never bypass failing tests or invent
results. This uses the public extension hooks, adds no dependency and does not
reject legitimate partial outcomes. The observations above do not isolate the
advisory's causal effect from the corrected budget or model variability.

The latest binary also passed ten offline fresh-process invocations on the physical
Pi, with worker HWM 1,544,192–1,622,016 bytes. See [measurement scope](../pi-validation.md).
This is not a live-model context peak or deployment total.

Next: complete protected read/context measurements, live parent-handoff and lost-
reply supervision, and independent malicious/benign boundary audits for the other
hard cases. Then run the eight-case milestone before claiming broad coding quality.
The goal remains active.
