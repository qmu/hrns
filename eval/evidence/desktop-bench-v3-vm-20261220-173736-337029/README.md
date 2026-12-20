# hrns desktop text v3 · background · offline · vm · 2026-12-20T08:40:23.266410+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision da25e13da5aa41bdbbbb73831021ff686bbfaf76
Binary SHA-256 `4d6e3c72589dd46aac5bddfb8e2db8126ca9b10bb912ae5de1d31c0d0e1d8e1e`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 1362.676 | 1375.218 | 1544.225 | — | 12492.341 | 24 | 1 | 0 | pass |
| L5-1 | ja-JP | — | 1608.1 | 1615.092 | 1760.379 | — | 13144.371 | 24 | 1 | 0 | pass |
| L5-2 | en-US | — | 1696.704 | 1699.249 | 1829.618 | — | 5380.582 | 8 | 1 | 0 | pass |
| L5-2 | ja-JP | — | 1569.407 | 1571.833 | 1712.176 | — | 5127.637 | 8 | 1 | 0 | pass |
| L5-3 | en-US | — | 753.664 | 768.632 | 900.793 | — | 4905.34 | 8 | 0 | 0 | pass |
| L5-3 | ja-JP | — | 589.122 | 595.196 | 726.172 | — | 4338.579 | 8 | 0 | 0 | pass |
| L5-4 | en-US | — | 463.099 | 472.983 | 630.266 | — | 7099.413 | 16 | 0 | 0 | pass |
| L5-4 | ja-JP | — | 538.064 | 551.35 | 704.097 | — | 6181.983 | 14 | 0 | 0 | pass |
| L5-5 | en-US | — | 742.513 | 750.454 | 880.807 | — | 2794.333 | 6 | 1 | 0 | pass |
| L5-5 | ja-JP | — | 784.861 | 791.624 | 931.589 | — | 3008.962 | 6 | 1 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
