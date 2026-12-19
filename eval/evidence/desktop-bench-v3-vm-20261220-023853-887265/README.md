# hrns desktop text v3 · background · offline · vm · 2026-12-19T17:41:31.480220+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 29cd2bc73f4cb713d33ec9d05dfd87f83e146440
Binary SHA-256 `443fc5d3e15f37e85117e5fe9692193e3bca36ff5fddc1db3c42dc4419c1f0ee`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 963.796 | 964.251 | 1477.565 | — | 3071.351 | 5 | 0 | 0 | fail |
| L4-1 | ja-JP | — | 555.883 | 566.442 | 973.324 | — | 2391.671 | 5 | 0 | 4 | fail |
| L4-2 | en-US | — | 549.091 | 560.158 | 717.984 | — | 4920.308 | 5 | 0 | 0 | pass |
| L4-2 | ja-JP | — | 489.018 | 499.999 | 631.973 | — | 4716.236 | 5 | 0 | 0 | pass |
| L4-3 | en-US | — | 827.959 | 839.862 | 1363.848 | — | 2182.633 | 3 | 0 | 0 | pass |
| L4-3 | ja-JP | — | 527.034 | 538.782 | 767.523 | — | 1288.855 | 2 | 0 | 0 | pass |
| L4-4 | en-US | — | 455.776 | 466.48 | 698.319 | — | 3438.503 | 7 | 0 | 2 | pass |
| L4-4 | ja-JP | — | 454.045 | 464.563 | 690.898 | — | 3406.315 | 7 | 0 | 2 | pass |
| L4-5 | en-US | — | — | — | — | 395.678 | 406.958 | 0 | 1 | 0 | pass |
| L4-5 | ja-JP | — | — | — | — | 485.671 | 496.287 | 0 | 1 | 0 | pass |

- unsupported_background
