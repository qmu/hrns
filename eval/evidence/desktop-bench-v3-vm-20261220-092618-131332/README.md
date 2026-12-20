# hrns desktop text v3 · background · offline · vm · 2026-12-20T00:28:54.034677+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 1bd19dc03f08ee56bda8af0d351caf218ace64b4
Binary SHA-256 `530c179cdeba878df7e20ca22d540778ae0af83bd1d943f29f2533ca2f543cc1`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 1042.926 | 1053.664 | 1228.049 | — | 11280.825 | 24 | 1 | 0 | pass |
| L5-1 | ja-JP | — | 1545.305 | 1551.504 | 1703.617 | — | 11543.638 | 24 | 1 | 0 | pass |
| L5-2 | en-US | — | 1164.43 | 1164.857 | 1297.306 | — | 4424.24 | 8 | 1 | 0 | pass |
| L5-2 | ja-JP | — | 1281.861 | 1283.972 | 1419.205 | — | 4494.981 | 8 | 1 | 0 | pass |
| L5-3 | en-US | — | 658.043 | 664.233 | 805.005 | — | 4660.179 | 8 | 0 | 0 | pass |
| L5-3 | ja-JP | — | 553.555 | 560.105 | 684.319 | — | 4254.221 | 8 | 0 | 0 | pass |
| L5-4 | en-US | — | 481.112 | 492.2 | 633.932 | — | 7047.542 | 16 | 0 | 0 | pass |
| L5-4 | ja-JP | — | 508.726 | 518.877 | 677.664 | — | 6003.514 | 14 | 0 | 0 | pass |
| L5-5 | en-US | — | 731.365 | 739.359 | 865.585 | — | 2729.804 | 6 | 1 | 0 | pass |
| L5-5 | ja-JP | — | 711.134 | 719.231 | 849.484 | — | 2745.529 | 6 | 1 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
