# hrns desktop text v4 · background · offline · vm · 2026-12-26T06:36:00.648348+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision b8e1542dc6138361f73c6454c05df8e885f25774
Binary SHA-256 `9b366e7c051639b8198830dfe3c26039f6fa3cb573069d368decadc6c90e7687`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 3058.916 | 3060.365 | 4189.634 | — | 14004.293 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 1295.366 | 1301.966 | 1503.003 | — | 12135.769 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1417.037 | 1419.382 | 1562.94 | — | 5596.519 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1472.517 | 1473.115 | 1630.459 | — | 5351.186 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 1112.447 | 1120.805 | 1275.058 | — | 5969.692 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 1225.93 | 1232.052 | 1393.596 | — | 5877.79 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 827.167 | 893.778 | 1049.325 | — | 9964.723 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 945.92 | 1025.755 | 1187.854 | — | 8795.861 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 1647.847 | 1666.743 | 1862.088 | — | 4350.491 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 2766.663 | 2767.647 | 2913.966 | — | 7007.775 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
