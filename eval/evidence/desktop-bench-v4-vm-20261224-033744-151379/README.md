# hrns desktop text v4 · background · offline · vm · 2026-12-23T18:38:12.444138+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision df0fe5a2d98b7d470154dc9dfb97d3abb5aa42dc
Binary SHA-256 `1597e1a6c494d429d6b1e274626183d9fa9b5dba7a26ea199d2210ffd842d2a1`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 3898.123 | 4023.527 | 4422.214 | — | 6894.412 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 509.514 | 584.805 | 1037.352 | — | 3381.584 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 1350.224 | 1368.202 | 1592.763 | — | 7119.657 | 5 | 2 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 513.965 | 536.47 | 679.917 | — | 5406.144 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 610.024 | 641.967 | 907.667 | — | 1395.181 | 2 | 1 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 520.761 | 575.243 | 826.952 | — | 1322.098 | 2 | 1 | 1 | pass | True | False |
| L4-4 | en-US | — | 495.016 | 558.177 | 788.602 | — | 3515.819 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 480.985 | 548.146 | 773.962 | — | 3538.696 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 463.792 | 476.639 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 489.419 | 500.159 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
