# hrns desktop text v3 · background · offline · vm · 2026-12-19T04:14:20.472581+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 833dc32f30cd37b600163ac8c44014d4b2eb31b5
Binary SHA-256 `a6847f71861b84ba7bede582e345c5d9901c22b32445a20da2d872aa68785caa`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | 1796.584 | 2754.804 | 2921.465 | — | 19321.873 | 23 | 0 | 12 | pass |
| L3-1 | ja-JP | — | 968.657 | 1658.818 | 1819.532 | — | 18502.251 | 23 | 0 | 12 | pass |
| L3-2 | en-US | — | 1121.727 | 1758.542 | 1887.512 | — | 2929.446 | 2 | 0 | 0 | fail |
| L3-2 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L3-3 | en-US | — | — | — | — | 2098.877 | 2135.535 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 1766.909 | 1818.587 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | — | — | 0 | 0 | — | fail |
| L3-4 | ja-JP | — | — | — | — | — | — | 0 | 0 | — | fail |
| L3-5 | en-US | — | 1559.964 | 2102.434 | 2244.659 | — | 4011.75 | 3 | 0 | 0 | fail |
| L3-5 | ja-JP | — | 1269.393 | 1801.505 | 1943.879 | — | 3880.614 | 3 | 0 | 0 | fail |
| L3-6 | en-US | — | 1139.675 | — | — | — | 1178.73 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | 1383.002 | — | — | — | 1405.735 | 1 | 0 | 0 | pass |

- unsupported_background
