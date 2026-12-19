# hrns desktop text v3 · background · offline · vm · 2026-12-19T20:07:53.500025+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision d1293f00715b42c2fe03a0a3c1aee8bc5c0f8733
Binary SHA-256 `789ec12a59ee0cf1407e09c29752a8c615ed99c200aba126fa9414f4aaaec863`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 967.705 | 977.9 | 1132.477 | — | 10890.212 | 24 | 1 | 0 | pass |
| L5-1 | ja-JP | — | 1479.483 | 1485.605 | 1632.145 | — | 11579.903 | 24 | 1 | 0 | fail |
| L5-2 | en-US | — | 1180.825 | 1181.154 | 1322.564 | — | 4474.622 | 8 | 1 | 0 | pass |
| L5-2 | ja-JP | — | 1136.631 | 1138.903 | 1321.332 | — | 4305.535 | 8 | 1 | 0 | pass |
| L5-3 | en-US | — | 676.378 | 683.242 | 814.05 | — | 4660.999 | 8 | 0 | 0 | pass |
| L5-3 | ja-JP | — | 591.669 | 597.894 | 728.988 | — | 4288.735 | 8 | 0 | 0 | pass |
| L5-4 | en-US | — | 509.407 | 519.913 | 677.813 | — | 7065.556 | 16 | 0 | 0 | pass |
| L5-4 | ja-JP | — | 560.347 | 572.45 | 715.383 | — | 6138.673 | 14 | 0 | 0 | pass |
| L5-5 | en-US | — | 698.313 | 704.808 | 832.965 | — | 2705.515 | 6 | 1 | 0 | pass |
| L5-5 | ja-JP | — | 710.159 | 717.155 | 846.058 | — | 2752.889 | 6 | 1 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- calculator_bypassed_or_wrong_history
