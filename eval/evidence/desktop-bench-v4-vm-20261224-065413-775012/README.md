# hrns desktop text v4 · background · offline · vm · 2026-12-23T21:54:42.110060+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 17d8f65ade79ebdcc0ab26c27ccd18bb5ba25572
Binary SHA-256 `1597e1a6c494d429d6b1e274626183d9fa9b5dba7a26ea199d2210ffd842d2a1`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 1944.967 | 2057.813 | 2453.28 | — | 4771.128 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 660.187 | 757.39 | 1151.791 | — | 3621.096 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 839.377 | 856.736 | 1028.368 | — | 6166.835 | 5 | 2 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 1011.766 | 1026.322 | 1181.121 | — | 6570.115 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 558.982 | 620.856 | 887.823 | — | 1381.443 | 2 | 1 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 507.467 | 537.071 | 824.296 | — | 1322.441 | 2 | 1 | 1 | pass | True | False |
| L4-4 | en-US | — | 448.866 | 519.847 | 748.052 | — | 3509.02 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 463.14 | 534.528 | 765.371 | — | 3572.477 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 515.253 | 526.717 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 481.452 | 492.627 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
