# hrns desktop text v3 · background · live · vm · 2026-12-19T04:59:51.516628+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 01f4afe3f8ed1d323c96981f6f68e4e5cecdbbaa
Binary SHA-256 `5b8ca438e53db31e7d65b5850a8c15c93f149e087c89bc327c564e48e80eb9a7`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | 6454.905 | 10502.705 | 10646.255 | — | 85449.576 | 18 | 16 | 14 | fail |
| L3-1 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L3-2 | en-US | — | 3950.601 | 8502.047 | 8623.297 | — | 12372.14 | 2 | 3 | 0 | fail |
| L3-2 | ja-JP | — | 4557.607 | 8095.201 | 8220.432 | — | 12674.999 | 2 | 3 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 6497.445 | 6518.889 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 4830.547 | 4859.575 | 0 | 1 | 1 | fail |
| L3-4 | en-US | — | — | — | — | — | — | 0 | 0 | — | fail |
| L3-4 | ja-JP | — | — | — | — | — | — | 0 | 0 | — | fail |
| L3-5 | en-US | — | 4330.091 | 7163.018 | 7287.461 | — | 16033.116 | 3 | 4 | 0 | fail |
| L3-5 | ja-JP | — | 3863.274 | 8377.422 | 8499.863 | — | 21380.005 | 3 | 4 | 0 | fail |
| L3-6 | en-US | — | 658.142 | — | — | — | 670.9 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | 754.562 | — | — | — | 767.092 | 1 | 0 | 0 | pass |

- native state or operation mismatch

- unsupported_background
