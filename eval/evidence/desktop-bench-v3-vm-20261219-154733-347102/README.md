# hrns desktop text v3 · background · offline · vm · 2026-12-19T06:50:38.549759+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision c80e147a8526b7b01397784a77c4ee80c95d5f13
Binary SHA-256 `172e2235a5d4a8bcb18d582ebf6090ce5a5c55e05b0337dde8d115f86d9878fe`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | 1768.224 | 2704.439 | 2853.252 | — | 18112.286 | 23 | 0 | 12 | pass |
| L3-1 | ja-JP | — | 548.05 | 1240.021 | 1385.709 | — | 17183.549 | 23 | 0 | 12 | pass |
| L3-2 | en-US | — | — | — | — | — | 664.068 | 1 | 0 | 0 | fail |
| L3-2 | ja-JP | — | — | — | — | — | 429.235 | 1 | 0 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 795.106 | 805.087 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 688.165 | 700.26 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | 1480.7 | 1501.768 | 0 | 1 | 0 | pass |
| L3-4 | ja-JP | — | — | — | — | 1125.532 | 1141.871 | 0 | 1 | 1 | pass |
| L3-5 | en-US | — | 812.566 | 1355.292 | 1483.923 | — | 2889.521 | 3 | 0 | 0 | fail |
| L3-5 | ja-JP | — | 458.066 | 1000.185 | 1130.75 | — | 2542.692 | 3 | 0 | 0 | fail |
| L3-6 | en-US | — | 437.145 | — | — | — | 450.89 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | 476.106 | — | — | — | 488.875 | 1 | 0 | 0 | pass |

- focus_mismatch

- unsupported_background
