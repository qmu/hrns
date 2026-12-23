# hrns desktop text v4 · background · offline · vm · 2026-12-23T03:28:43.954897+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 72b71a7244b13605db0ce98425bdebfcdd509e59
Binary SHA-256 `cef71e1d86be9c4a637d4eb9d85da2df266184c2358b86321998911f34d17dfd`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 1050.496 | 1191.564 | 1625.566 | — | 5094.927 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 538.705 | 621.303 | 1026.544 | — | 3408.829 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 1482.217 | 1500.008 | 1673.836 | — | 7256.259 | 5 | 2 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 512.864 | 525.931 | 669.008 | — | 5387.045 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 635.023 | 671.755 | 1329.989 | — | 2039.461 | 3 | 2 | 2 | pass | True | False |
| L4-3 | ja-JP | — | 546.594 | 618.04 | 867.712 | — | 1350.567 | 2 | 1 | 1 | pass | True | False |
| L4-4 | en-US | — | 509.596 | 546.292 | 782.24 | — | 3523.956 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 498.135 | 556.501 | 787.482 | — | 3766.773 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 465.345 | 476.781 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 569.46 | 584.038 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
