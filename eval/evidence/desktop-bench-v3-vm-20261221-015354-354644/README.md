# hrns desktop text v3 · background · live · vm · 2026-12-20T16:58:26.673286+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision f10a3b16f87c6a1d5a5f529e7763a83fdbde21ea
Binary SHA-256 `6cfe1af43c268612dfc9420b52e7f56bb4e7a619614dca94bd817d74d8933b7c`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 2399.312 | 4128.23 | 4540.42 | — | 15071.919 | 6 | 2 | 0 | pass |
| L4-1 | ja-JP | — | 1335.255 | 2001.696 | 2467.897 | — | 14701.402 | 6 | 2 | 5 | pass |
| L4-2 | en-US | — | 3762.195 | 6176.496 | 6372.037 | — | 8692.662 | 1 | 2 | 0 | fail |
| L4-2 | ja-JP | — | 4030.708 | 6093.632 | 6254.508 | — | 24302.079 | 6 | 7 | 0 | pass |
| L4-3 | en-US | — | 1600.302 | 2315.969 | — | — | 3009.449 | 3 | 0 | 0 | fail |
| L4-3 | ja-JP | — | 1650.101 | 2369.551 | — | — | 3830.03 | 3 | 0 | 0 | fail |
| L4-4 | en-US | — | 2415.73 | 6566.082 | 6813.163 | — | 15814.946 | 5 | 4 | 2 | pass |
| L4-4 | ja-JP | — | 2357.461 | 6450.646 | 6683.882 | — | 14274.388 | 5 | 4 | 2 | pass |
| L4-5 | en-US | — | — | — | — | — | 2893.152 | 0 | 1 | 0 | fail |
| L4-5 | ja-JP | — | — | — | — | 2986.81 | 3031.212 | 0 | 1 | 0 | pass |

- invalid_actor_command

- unsupported_background
