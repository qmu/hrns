# hrns desktop text v4 · background · offline · vm · 2026-12-22T19:28:47.126977+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4ebb6c3172e09885cdc8955e3bf3f0304449d966
Binary SHA-256 `2c2d1ee16369c0ebc47ebf4dddb707d27537c20e64a62f497e663696f0eb356c`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 708.264 | 1159.624 | 1321.031 | — | 12824.179 | 13 | 0 | 12 | pass | True | False |
| L3-1 | ja-JP | — | 945.368 | 1385.766 | 1532.352 | — | 13142.648 | 13 | 0 | 12 | pass | True | False |
| L3-2 | en-US | — | 714.928 | 1079.759 | 1215.07 | — | 3556.657 | 2 | 0 | 2 | fail | False | False |
| L3-2 | ja-JP | — | 492.531 | 873.558 | 1009.667 | — | 2763.376 | 2 | 0 | 2 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 847.523 | 859.042 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 786.755 | 800.041 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 1462.9 | 1505.468 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 1099.118 | 1110.177 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 587.334 | 879.568 | 1026.728 | — | 3961.035 | 4 | 1 | 3 | pass | True | False |
| L3-5 | ja-JP | — | 544.916 | 829.233 | 972.991 | — | 3800.136 | 4 | 1 | 3 | pass | True | False |
| L3-6 | en-US | — | 564.304 | — | — | — | 577.043 | 1 | 0 | 1 | pass | — | False |
| L3-6 | ja-JP | — | 524.651 | — | — | — | 537.119 | 1 | 0 | 1 | pass | — | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- unsupported_background
