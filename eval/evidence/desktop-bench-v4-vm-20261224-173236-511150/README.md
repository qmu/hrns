# hrns desktop text v4 · background · offline · vm · 2026-12-24T08:33:05.080012+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4b436c444bb798c0809670146337b2b21ab45545
Binary SHA-256 `ebd7a75dc183a8796d96ebb74f3f918d8ebbd0c562ec4f15e4eaaa0f8da7f814`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 2767.051 | 2891.86 | — | — | 3044.65 | 1 | 1 | 0 | fail | False | False |
| L4-1 | ja-JP | — | 836.264 | 907.737 | 1353.352 | — | 3649.68 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 716.334 | 732.783 | 868.229 | — | 5888.317 | 5 | 2 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 498.604 | 508.622 | 653.457 | — | 5835.282 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 1213.006 | 1252.201 | 1499.209 | — | 2143.483 | 3 | 1 | 2 | pass | True | False |
| L4-3 | ja-JP | — | 569.598 | 622.978 | 1204.858 | — | 1688.439 | 3 | 2 | 4 | pass | True | False |
| L4-4 | en-US | — | 516.488 | 579.221 | 816.031 | — | 3627.538 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 520.018 | 583.011 | 812.896 | — | 3560.75 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 461.64 | 473.791 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 532.693 | 543.799 | 0 | 1 | 0 | pass | True | False |

State success 9/10 measured. Verifier rejected 0/9 state successes.

- unsupported_background
