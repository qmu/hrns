# hrns desktop text v3 · background · offline · vm · 2026-12-19T23:41:27.686550+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 5fa2a2004aa164cc1d4a390c9f9cefc842999bd0
Binary SHA-256 `459b3f2e1021e7b2387035ee63497c355d0b765b65289030f62c6997901c7cab`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 878.921 | 891.008 | 1052.524 | — | 10852.89 | 24 | 1 | 0 | pass |
| L5-1 | ja-JP | — | 1430.948 | 1438.739 | 1583.604 | — | 11406.026 | 24 | 1 | 0 | pass |
| L5-2 | en-US | — | 1163.996 | 1164.421 | 1296.701 | — | 4374.24 | 8 | 1 | 0 | pass |
| L5-2 | ja-JP | — | 1277.815 | 1280.081 | 1413.311 | — | 4376.371 | 8 | 1 | 0 | pass |
| L5-3 | en-US | — | 632.172 | 638.041 | 769.951 | — | 4584.339 | 8 | 0 | 0 | pass |
| L5-3 | ja-JP | — | 564.518 | 569.75 | 698.537 | — | 4248.668 | 8 | 0 | 0 | pass |
| L5-4 | en-US | — | 453.722 | 454.241 | 634.461 | — | 6962.292 | 16 | 0 | 0 | pass |
| L5-4 | ja-JP | — | 543.469 | 543.999 | 690.653 | — | 5965.271 | 14 | 0 | 0 | pass |
| L5-5 | en-US | — | 676.665 | 683.45 | 814.383 | — | 2714.642 | 6 | 1 | 0 | pass |
| L5-5 | ja-JP | — | 703.118 | 708.995 | 837.205 | — | 2749.608 | 6 | 1 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
