# hrns desktop text v4 · background · offline · vm · 2026-12-23T12:04:19.484209+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision e6a8bb511923a630b5a7979f3a6b6845b6f7a8a7
Binary SHA-256 `e3e9d98ee3e9925943d63f437ebba27663844e4b8c54ebdca76058212eda2685`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 1047.925 | 1186.681 | 1613.75 | — | 4051.361 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 594.013 | 636.967 | 1038.915 | — | 3375.853 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 659.395 | 673.937 | 972.73 | — | 5825.833 | 5 | 2 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 952.733 | 963.353 | 1096.173 | — | 6218.796 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 456.27 | 540.58 | 795.28 | — | 1256.205 | 2 | 1 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 467.898 | 505.213 | 752.114 | — | 1243.331 | 2 | 1 | 1 | pass | True | False |
| L4-4 | en-US | — | 467.441 | 498.951 | 728.552 | — | 3389.353 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 465.924 | 508.079 | 737.21 | — | 3487.543 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 451.45 | 463.311 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 478.617 | 489.318 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
