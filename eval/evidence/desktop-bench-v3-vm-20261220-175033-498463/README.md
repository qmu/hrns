# hrns desktop text v3 · background · offline · vm · 2026-12-20T08:53:22.436536+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision da25e13da5aa41bdbbbb73831021ff686bbfaf76
Binary SHA-256 `4d6e3c72589dd46aac5bddfb8e2db8126ca9b10bb912ae5de1d31c0d0e1d8e1e`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | 925.03 | 1619.227 | 1769.16 | — | 15570.92 | 23 | 0 | 12 | pass |
| L3-1 | ja-JP | — | 912.204 | 1602.309 | 1754.257 | — | 15024.667 | 23 | 0 | 12 | pass |
| L3-2 | en-US | — | 767.521 | 1387.667 | 1520.472 | — | 3963.735 | 2 | 0 | 0 | fail |
| L3-2 | ja-JP | — | 452.393 | 1083.381 | 1211.139 | — | 3243.892 | 2 | 0 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 662.256 | 686.401 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 820.074 | 830.541 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | 1543.004 | 1560.759 | 0 | 1 | 1 | pass |
| L3-4 | ja-JP | — | — | — | — | 904.001 | 916.016 | 0 | 1 | 1 | pass |
| L3-5 | en-US | — | 738.531 | 1282.61 | 1430.538 | — | 4914.806 | 5 | 0 | 0 | pass |
| L3-5 | ja-JP | — | 502.647 | 1041.222 | 1185.621 | — | 4603.87 | 5 | 0 | 0 | pass |
| L3-6 | en-US | — | 476.242 | — | — | — | 487.805 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | 472.905 | — | — | — | 495.555 | 1 | 0 | 0 | pass |

- unsupported_background
