# hrns desktop text v3 · background · live · vm · 2026-12-22T08:19:49.850240+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision f290a7b2b4f730e18861089a0c15546a92f85932
Binary SHA-256 `ec772aec170200ef9e12cf78e01122318ef5cbaa3a7a81351eee21573f4c00f9`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 2716.084 | 3602.459 | 4041.214 | — | 12401.212 | 6 | 3 | 0 | pass |
| L4-1 | ja-JP | — | 1275.608 | 1926.953 | 2323.95 | — | 10732.791 | 6 | 2 | 5 | pass |
| L4-2 | en-US | — | 1976.306 | 5045.154 | 5184.296 | — | 25211.35 | 8 | 9 | 0 | pass |
| L4-2 | ja-JP | — | 2463.629 | 5246.513 | 5378.785 | — | 20984.541 | 8 | 9 | 0 | pass |
| L4-3 | en-US | — | 657.069 | 1376.539 | 1628.481 | — | 2363.185 | 2 | 0 | 0 | pass |
| L4-3 | ja-JP | — | 776.421 | 1492.028 | 1748.48 | — | 2468.992 | 2 | 0 | 0 | pass |
| L4-4 | en-US | — | 1617.563 | 4739.455 | 4972.051 | — | 11699.922 | 5 | 4 | 0 | pass |
| L4-4 | ja-JP | — | 1659.073 | 4638.623 | 4863.749 | — | 11484.661 | 5 | 4 | 0 | pass |
| L4-5 | en-US | — | — | — | — | 2815.741 | 2828.912 | 0 | 1 | 0 | fail |
| L4-5 | ja-JP | — | — | — | — | 2450.516 | 2460.956 | 0 | 1 | 0 | fail |

- native state or operation mismatch
