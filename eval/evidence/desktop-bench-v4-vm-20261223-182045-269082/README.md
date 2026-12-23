# hrns desktop text v4 · background · offline · vm · 2026-12-23T09:21:18.085637+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 65126fa995489187ce94d43b27414abaad9bea1e
Binary SHA-256 `473fbc8a96c9bc10032521d859fecd4b33b1018feac1e2b4c07313be1a3ab9ed`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 3034.688 | 3155.024 | 3561.799 | — | 5932.169 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 644.843 | 748.365 | 1167.29 | — | 3479.795 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 685.605 | 697.69 | 872.575 | — | 6289.888 | 5 | 2 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 990.348 | 1004.494 | 1134.996 | — | 5805.281 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 504.907 | 562.137 | 809.91 | — | 1303.414 | 2 | 1 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 525.44 | 574.54 | 837.087 | — | 1364.662 | 2 | 1 | 1 | pass | True | False |
| L4-4 | en-US | — | 464.146 | 498.985 | 731.06 | — | 3480.938 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 516.487 | 599.807 | 837.274 | — | 3652.971 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 459.239 | 470.815 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 427.051 | 437.22 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
