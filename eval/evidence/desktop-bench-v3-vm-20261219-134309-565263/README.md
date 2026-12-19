# hrns desktop text v3 · background · offline · vm · 2026-12-19T04:45:53.648046+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 01f4afe3f8ed1d323c96981f6f68e4e5cecdbbaa
Binary SHA-256 `5b8ca438e53db31e7d65b5850a8c15c93f149e087c89bc327c564e48e80eb9a7`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | 2120.843 | 2985.582 | 3129.495 | — | 16967.124 | 23 | 0 | 12 | pass |
| L3-1 | ja-JP | — | 527.263 | 1218.607 | 1363.482 | — | 16391.881 | 23 | 0 | 12 | pass |
| L3-2 | en-US | — | 940.811 | 1562.836 | 1697.466 | — | 2710.051 | 2 | 0 | 0 | fail |
| L3-2 | ja-JP | — | 1029.737 | 1658.483 | 1785.157 | — | 2633.097 | 2 | 0 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 1322.361 | 1358.714 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 1129.334 | 1165.752 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | — | — | 0 | 0 | — | fail |
| L3-4 | ja-JP | — | — | — | — | — | — | 0 | 0 | — | fail |
| L3-5 | en-US | — | 910.286 | 1452.062 | 1587.141 | — | 3309.532 | 3 | 0 | 0 | fail |
| L3-5 | ja-JP | — | 833.973 | 1370.081 | 1496.624 | — | 3203.728 | 3 | 0 | 0 | fail |
| L3-6 | en-US | — | 906.601 | — | — | — | 967.253 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | 782.522 | — | — | — | 824.91 | 1 | 0 | 0 | pass |

- unsupported_background
