# hrns desktop text v4 · background · offline · vm · 2026-12-23T16:19:28.357888+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3177598fa825ddc4eef7789aa91145e7e1d69f42
Binary SHA-256 `80ff9e8bd9dc6d7dd7d44609b39e5b2dfab2007c2052d37d014f29a381509759`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1339.698 | 1355.444 | 1559.335 | — | 12071.204 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 1566.319 | 1566.959 | 1754.344 | — | 12202.252 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1361.041 | 1363.312 | 1514.105 | — | 4824.201 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1243.734 | 1246.226 | 1419.261 | — | 4687.34 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 777.851 | 785.228 | 925.498 | — | 4810.827 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 597.062 | 604.796 | 745.629 | — | 4738.285 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 515.103 | 549.304 | 699.906 | — | 7359.934 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 478.706 | 518.068 | 665.135 | — | 6271.019 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 793.151 | 802.045 | 963.346 | — | 2570.992 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 867.653 | 879.723 | 1016.703 | — | 2598.156 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
