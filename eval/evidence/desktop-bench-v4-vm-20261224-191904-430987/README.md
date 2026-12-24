# hrns desktop text v4 · background · offline · vm · 2026-12-24T10:19:33.862212+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4adb56d24254196ccbcc48554b75b7c1e3e38279
Binary SHA-256 `c911496dc68b1c83fbaae37ed7b42f61f3adcab603e08b025a5c078dded12e60`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 2122.836 | 2250.319 | 2688.331 | — | 5334.977 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 550.037 | 590.71 | 1026.923 | — | 3514.396 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 658.106 | 670.916 | 817.815 | — | 6827.665 | 5 | 2 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 1123.439 | 1139.298 | 1293.161 | — | 6141.957 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 552.545 | 613.977 | 872.834 | — | 1387.224 | 2 | 1 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 512.639 | 587.762 | 840.95 | — | 1336.964 | 2 | 1 | 1 | pass | True | False |
| L4-4 | en-US | — | 443.177 | 533.698 | 761.759 | — | 3638.548 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 459.755 | 543.164 | 770.975 | — | 3551.771 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 467.543 | 477.977 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 463.41 | 474.354 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
