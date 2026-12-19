# hrns desktop text v3 · background · offline · vm · 2026-12-19T18:29:15.640910+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 33f9f17a3af3307e08a8d1e5461f4f5612f33462
Binary SHA-256 `fa43b3226ecbc8bc7c8225a9c2627b0a99a286a85fa67a9bbbe2e9df6c53278b`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 949.301 | 960.563 | 1660.524 | — | 11287.022 | 24 | 1 | 0 | fail |
| L5-1 | ja-JP | — | 1509.251 | 1509.79 | 1657.302 | — | 11281.895 | 24 | 1 | 0 | pass |
| L5-2 | en-US | — | 1163.157 | 1165.296 | 1299.117 | — | 4459.231 | 8 | 1 | 0 | pass |
| L5-2 | ja-JP | — | 1181.992 | 1184.071 | 1320.772 | — | 4431.047 | 8 | 1 | 0 | pass |
| L5-3 | en-US | — | — | — | — | — | 676.832 | 2 | 0 | 0 | fail |
| L5-3 | ja-JP | — | — | — | — | — | 558.64 | 2 | 0 | 0 | fail |
| L5-4 | en-US | — | 511.622 | 521.878 | 666.151 | — | 7168.369 | 16 | 0 | 0 | pass |
| L5-4 | ja-JP | — | 453.042 | 465.873 | 612.013 | — | 6085.0 | 14 | 0 | 0 | pass |
| L5-5 | en-US | — | 794.901 | 801.439 | 929.363 | — | 2802.298 | 6 | 1 | 0 | pass |
| L5-5 | ja-JP | — | 712.048 | 718.758 | 849.11 | — | 2785.637 | 6 | 1 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- decision_failed

- unsupported_background
