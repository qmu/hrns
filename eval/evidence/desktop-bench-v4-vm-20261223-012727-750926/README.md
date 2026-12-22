# hrns desktop text v4 · background + guide · offline · vm · 2026-12-22T16:28:30.630799+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision c316acd4a1a01ad1c309fff71ae24a251692b5b9
Binary SHA-256 `9db64a4872ffb27e8358258a28dec717efae5fdb373b94d0cd6a6eba8920b374`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 4415.711 | 4577.585 | 4826.382 | — | 7769.203 | 5 | 0 | 2 | pass | True | False |
| L6-1 (background) | ja-JP | — | 873.476 | 901.034 | 1183.851 | — | 4055.197 | 5 | 0 | 2 | pass | True | False |
| L6-2 (background) | en-US | — | 1152.575 | 1254.169 | 1416.259 | — | 3130.207 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 4827.988 | 4862.987 | 5033.234 | — | 8146.041 | 3 | 0 | 0 | fail (abort_deadline_missed) | True | False |
| L6-3 (background) | en-US | — | 2768.492 | 2842.353 | 3077.609 | — | 10152.332 | 7 | 0 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 1080.774 | 1102.214 | 1352.62 | — | 5282.357 | 7 | 0 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 646.53 | 685.766 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 811.733 | 841.234 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 1431.137 | — | — | — | 8059.715 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 1386.89 | — | — | — | 6781.211 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 408.123 | — |
| L6-2 | ja-JP | 1275.877 | — |
| L6-5 | en-US | — | 1039.026 |
| L6-5 | ja-JP | — | 573.018 |

- abort_deadline_missed
