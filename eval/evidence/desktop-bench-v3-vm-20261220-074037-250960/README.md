# hrns desktop text v3 · background · offline · vm · 2026-12-19T22:43:11.836048+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 9631631646fb8d51ae539f05794623c061e7c63c
Binary SHA-256 `219cf689e85eaba4f665b63762a93990f77e54495c01efb47f124c2b8fd0f9df`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 926.112 | 936.734 | 1081.041 | — | 11116.957 | 24 | 1 | 0 | pass |
| L5-1 | ja-JP | — | 1624.275 | 1631.873 | 1777.279 | — | 11608.009 | 24 | 1 | 0 | pass |
| L5-2 | en-US | — | 1186.201 | 1188.717 | 1322.22 | — | 4395.263 | 8 | 1 | 0 | pass |
| L5-2 | ja-JP | — | 1149.991 | 1150.438 | 1328.619 | — | 4322.961 | 8 | 1 | 0 | pass |
| L5-3 | en-US | — | 624.909 | 631.352 | 759.727 | — | 4307.897 | 8 | 0 | 0 | pass |
| L5-3 | ja-JP | — | 560.299 | 566.186 | 713.348 | — | 4294.507 | 8 | 0 | 0 | pass |
| L5-4 | en-US | — | 451.877 | 461.052 | 606.037 | — | 7065.601 | 16 | 0 | 0 | pass |
| L5-4 | ja-JP | — | 500.519 | 510.973 | 657.575 | — | 5983.466 | 14 | 0 | 0 | pass |
| L5-5 | en-US | — | 764.162 | 771.035 | 899.591 | — | 2752.459 | 6 | 1 | 0 | pass |
| L5-5 | ja-JP | — | 691.465 | 698.257 | 826.497 | — | 2730.128 | 6 | 1 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
