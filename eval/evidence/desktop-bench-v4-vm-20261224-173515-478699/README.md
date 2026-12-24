# hrns desktop text v4 · background · offline · vm · 2026-12-24T08:35:45.307321+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4b436c444bb798c0809670146337b2b21ab45545
Binary SHA-256 `ebd7a75dc183a8796d96ebb74f3f918d8ebbd0c562ec4f15e4eaaa0f8da7f814`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 2310.252 | 2422.539 | 2823.439 | — | 5214.645 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 543.178 | 643.349 | 1060.762 | — | 3355.347 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 697.106 | 709.843 | 872.667 | — | 1773.091 | 1 | 0 | 1 | fail | False | False |
| L4-2 | ja-JP | — | 799.728 | 807.075 | 971.134 | — | 6312.398 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 602.659 | 640.555 | 889.759 | — | 1365.303 | 2 | 1 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 490.719 | 579.257 | 848.133 | — | 1349.65 | 2 | 1 | 1 | pass | True | False |
| L4-4 | en-US | — | 534.831 | 632.265 | 864.684 | — | 3545.721 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 457.742 | 560.106 | 804.052 | — | 3629.03 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 441.852 | 453.282 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 450.087 | 461.802 | 0 | 1 | 0 | pass | True | False |

State success 9/10 measured. Verifier rejected 0/9 state successes.

- unsupported_background
