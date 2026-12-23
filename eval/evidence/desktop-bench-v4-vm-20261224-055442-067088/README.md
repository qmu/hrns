# hrns desktop text v4 · background · offline · vm · 2026-12-23T20:55:11.641799+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision b27ae85e4c06cee718216ccfaf7cde55f76f94ba
Binary SHA-256 `83ef5313389db5e152009bc5b6a7e77cc994c44563ab1eb75045a834b2b9f00e`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 904.74 | 1345.333 | 1503.49 | — | 12974.795 | 13 | 0 | 12 | pass | True | False |
| L3-1 | ja-JP | — | 1083.326 | 1547.661 | 1709.106 | — | 13136.168 | 13 | 0 | 12 | pass | True | False |
| L3-2 | en-US | — | 553.551 | 919.162 | 1051.483 | — | 2831.23 | 2 | 0 | 2 | fail | False | False |
| L3-2 | ja-JP | — | 501.121 | 879.235 | 1025.249 | — | 2767.416 | 2 | 0 | 2 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 779.441 | 792.458 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 780.746 | 798.922 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 1521.091 | 1540.05 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 1013.887 | 1025.207 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 545.354 | 834.763 | 978.147 | — | 3898.162 | 4 | 1 | 3 | pass | True | False |
| L3-5 | ja-JP | — | 479.888 | 764.596 | 899.346 | — | 3734.865 | 4 | 1 | 3 | pass | True | False |
| L3-6 | en-US | — | 518.202 | — | — | — | 532.825 | 1 | 0 | 1 | pass | — | False |
| L3-6 | ja-JP | — | 563.629 | — | — | — | 578.571 | 1 | 0 | 1 | pass | — | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- unsupported_background
