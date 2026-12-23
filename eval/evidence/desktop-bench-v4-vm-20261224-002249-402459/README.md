# hrns desktop text v4 · background · offline · vm · 2026-12-23T15:23:15.447877+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 29b99df2c8cbac817e41ba84520030d708fef555
Binary SHA-256 `d60485c4d733483e5aed1348ffefc318546b38f42961bc7185c932650df7efaf`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 1079.677 | 1518.746 | 1720.374 | — | 12747.518 | 13 | 0 | 12 | pass | True | False |
| L3-1 | ja-JP | — | 588.79 | 1032.403 | 1190.364 | — | 12653.217 | 13 | 0 | 12 | pass | True | False |
| L3-2 | en-US | — | 628.08 | 1029.106 | 1184.093 | — | 2892.756 | 2 | 0 | 2 | fail | False | False |
| L3-2 | ja-JP | — | 464.497 | 842.62 | 989.18 | — | 2695.829 | 2 | 0 | 2 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 729.785 | 742.921 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 719.264 | 730.926 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 1345.513 | 1364.563 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 918.148 | 929.007 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 619.595 | 908.798 | 1117.597 | — | 3813.684 | 4 | 1 | 3 | pass | True | False |
| L3-5 | ja-JP | — | 467.074 | 754.301 | 907.807 | — | 3613.077 | 4 | 1 | 3 | pass | True | False |
| L3-6 | en-US | — | 466.322 | — | — | — | 478.451 | 1 | 0 | 1 | pass | — | False |
| L3-6 | ja-JP | — | 452.045 | — | — | — | 462.949 | 1 | 0 | 1 | pass | — | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- unsupported_background
