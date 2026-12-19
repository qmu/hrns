# hrns desktop text v3 · background · offline · vm · 2026-12-19T05:59:32.896756+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision c9dd04279c9f6450cec362e3efbd70dcc61202e4
Binary SHA-256 `7950acfd5b9b512e7ba4513bdcfc9b71551dfc494adaba341d73fec5862e3471`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | 675.441 | 1592.682 | — | — | 1985.708 | 1 | 0 | 0 | fail |
| L3-1 | ja-JP | — | 601.319 | 1292.197 | 1432.337 | — | 14912.765 | 23 | 0 | 12 | pass |
| L3-2 | en-US | — | — | — | — | — | 778.927 | 1 | 0 | 0 | fail |
| L3-2 | ja-JP | — | — | — | — | — | 437.371 | 1 | 0 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 789.809 | 804.756 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 714.63 | 724.687 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | — | — | 0 | 0 | — | fail |
| L3-4 | ja-JP | — | — | — | — | — | — | 0 | 0 | — | fail |
| L3-5 | en-US | — | 566.976 | 1109.084 | 1236.711 | — | 2649.664 | 3 | 0 | 0 | fail |
| L3-5 | ja-JP | — | 492.652 | 1027.512 | 1153.408 | — | 2539.317 | 3 | 0 | 0 | fail |
| L3-6 | en-US | — | 493.014 | — | — | — | 506.351 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | 472.499 | — | — | — | 485.599 | 1 | 0 | 0 | pass |

- focus_mismatch

- overlay_draw_timeout

- unsupported_background
