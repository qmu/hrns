# hrns desktop text v4 · background · offline · vm · 2026-12-23T16:28:26.988025+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3177598fa825ddc4eef7789aa91145e7e1d69f42
Binary SHA-256 `80ff9e8bd9dc6d7dd7d44609b39e5b2dfab2007c2052d37d014f29a381509759`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 971.846 | 1102.017 | 1540.887 | — | 3826.293 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 542.355 | 613.642 | 1006.033 | — | 3320.333 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 636.252 | 650.012 | 800.98 | — | 5856.771 | 5 | 2 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 703.729 | 714.865 | 851.552 | — | 6143.186 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 515.276 | 578.245 | 830.146 | — | 1344.765 | 2 | 1 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 559.877 | 610.856 | 872.294 | — | 1350.96 | 2 | 1 | 1 | pass | True | False |
| L4-4 | en-US | — | 546.553 | 583.463 | 814.465 | — | 3534.509 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 480.346 | 511.742 | 737.626 | — | 3558.531 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 416.56 | 427.505 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 463.846 | 478.858 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
